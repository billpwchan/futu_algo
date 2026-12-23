"""Build the price tables the trade review marks trades with: one file a year, every US and HK stock.

    python scripts/price_tables.py OUT_DIR 2025 2026      # the years to write
    python scripts/price_tables.py OUT_DIR 2025 --only AAPL,00700.HK   # a small table, for tests
    python scripts/price_tables.py OUT_DIR --hk-year-ends 2022 2025    # once: past HK year ends

A browser downloads a whole year and looks its stocks up locally, so no server learns what
somebody holds. Layout of ``prices-YEAR.bin`` (gzip): one line of JSON, then for n symbols and
G grid days: float32 first[n], float32 last[n], and an n x G int16 matrix stored as its low
bytes followed by its high bytes. A row is the first close as round(ln(close) * 2000), then the
change from the day before in the same unit; -32768 marks days before the first close. Closes
are as traded: a split shows as a jump and is listed under ``splits``. Dividends are as paid,
in the currency the stock trades in; ``spins`` is the same for shares of another company handed
out, at what they were worth that day. Little-endian throughout.

Prices come from Yahoo, except the Hong Kong closes at each end of a year. Yahoo misses the
closing auction of a half day, which New Year's Eve always is, and drops a day now and then, so
those come from Tencent and are kept in ``hk-closes.json``: the last close of every year so far.
``names-hk.json`` has the short name of each Hong Kong stock in English, Simplified and Traditional.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import gzip
import io
import json
import math
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from bisect import bisect_right
from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import openpyxl

UA = "Mozilla/5.0"
YAHOO = "https://query1.finance.yahoo.com/v8/finance"
US_LIST = "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqtraded.txt"
HK_LIST = "https://www.hkex.com.hk/eng/services/trading/securities/securitieslists/ListOfSecurities.xlsx"
HK_LIST_ZH = "https://www.hkex.com.hk/chi/services/trading/securities/securitieslists/ListOfSecurities_c.xlsx"
QQ_QUOTE = "https://qt.gtimg.cn/q="
QQ_MONTHS = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=hk{code},month,{a}-12-01,{b}-12-31,{n},"
HK_KINDS = {"Equity", "Exchange Traded Products", "Real Estate Investment Trusts"}
INDEXES = ["VOO", "QQQ", "02800.HK"]
CURRENCIES = ["HKD", "CNY", "SGD", "JPY", "AUD", "CAD", "EUR", "GBP", "MYR"]
SCALE = 2000
NONE = -32768
STALE_DAYS = 10
WORKERS = 6
# Funds and stocks that pay every month, year after year: how a table shows that dividends went missing.
MONTHLY = ("BIL", "BND", "HYG", "O", "TLT")
TZ = {"HK": ZoneInfo("Asia/Hong_Kong"), "US": ZoneInfo("America/New_York")}


def get(url: str, tries: int = 4) -> bytes:
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read()
                return gzip.decompress(body) if r.headers.get("Content-Encoding") == "gzip" else body
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise
            if k == tries - 1:
                raise
            time.sleep(2 ** (k + 1))
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if k == tries - 1:
                raise
            time.sleep(2 ** (k + 1))
    raise AssertionError


def hk_list(url: str) -> list[tuple[Any, ...]]:
    ws = openpyxl.load_workbook(io.BytesIO(get(url)), read_only=True).active
    ws.reset_dimensions()
    return [r for r in ws.iter_rows(values_only=True) if r and re.fullmatch(r"\d{5}", str(r[0]))]


def universe() -> list[str]:
    """Every US listing with a plain ticker and every HK stock, ETF and REIT: AAPL, BRK.B, 00700.HK."""
    rows = [line.split("|") for line in get(US_LIST).decode("utf-8", "replace").splitlines()[1:-1]]
    us = [r[1] for r in rows if r[7] != "Y" and re.fullmatch(r"[A-Z]+(\.[A-Z])?", r[1])]
    hk = [f"{r[0]}.HK" for r in hk_list(HK_LIST) if r[2] in HK_KINDS]
    if len(us) < 8000 or len(hk) < 2000:
        raise SystemExit(f"listing files look wrong: {len(us)} US, {len(hk)} HK")
    return sorted(set(us)) + sorted(set(hk))


def yahoo(symbol: str) -> str:
    return f"{int(symbol[:5]):04d}.HK" if symbol.endswith(".HK") else symbol.replace(".", "-")


def market(symbol: str) -> str:
    return "HK" if symbol.endswith(".HK") else "US"


def day_of(ts: int, symbol: str) -> date:
    return datetime.fromtimestamp(ts, UTC).astimezone(TZ[market(symbol)]).date()


def over(day: date, where: str) -> bool:
    """Whether that day's session has ended. Until then its last price is no close."""
    now = datetime.now(TZ[where])
    return day < now.date() or (now.hour, now.minute) >= (16, 15)


def closes(symbols: list[str], span: str) -> dict[str, tuple[list[date], list[float]]]:
    """Daily closes, adjusted for later splits (Yahoo's spark gives twenty symbols a call)."""
    back = {yahoo(s): s for s in symbols}
    names = list(back)
    chunks = [names[i:i + 20] for i in range(0, len(names), 20)]

    def one(chunk: list[str]) -> dict[str, Any]:
        q = urllib.parse.quote(",".join(chunk), safe=",")
        out: dict[str, Any] = json.loads(get(f"{YAHOO}/spark?symbols={q}&range={span}&interval=1d"))
        return out

    got: dict[str, tuple[list[date], list[float]]] = {}
    with cf.ThreadPoolExecutor(WORKERS) as pool:
        for part in pool.map(one, chunks):
            for name, row in part.items():
                s = back.get(name)
                if s is None or not row or not row.get("close"):
                    continue
                pairs = {day: float(c) for t, c in zip(row["timestamp"], row["close"], strict=True)
                         if c and c > 0 and over(day := day_of(t, s), market(s))}
                if pairs:
                    days = sorted(pairs)
                    got[s] = (days, [pairs[d] for d in days])
    return got


def hk_last(symbols: list[str]) -> dict[str, tuple[date, float, str, float]]:
    """The latest HK close as traded, closing auction included, with name and turnover, sixty a call."""
    codes = [s[:5] for s in symbols if s.endswith(".HK")]
    out = {}
    for i in range(0, len(codes), 60):
        text = get(QQ_QUOTE + ",".join(f"hk{c}" for c in codes[i:i + 60])).decode("gbk", "replace")
        for code, body in re.findall(r'v_hk(\d{5})="([^"]*)"', text):
            f = body.split("~")
            if len(f) > 30 and re.match(r"\d{4}/\d\d/\d\d", f[30]) and float(f[3]) > 0:
                out[f"{code}.HK"] = (date(*map(int, f[30][:10].split("/"))), float(f[3]), f[1].strip(), float(f[37] or 0))
        time.sleep(0.2)
    return out


def hk_year_ends(symbols: list[str], a: int, b: int, path: Path) -> None:
    """Fill hk-closes.json for the years a to b, one call a stock, most traded first: Tencent rests
    after a couple of hundred, and what is missing keeps Yahoo's close, within a percent or so."""
    kept: dict[str, dict[str, float]] = json.loads(path.read_text()) if path.exists() else {}
    done = set(json.loads(path.with_suffix(".done").read_text())) if path.with_suffix(".done").exists() else set()
    rest = 60
    traded = {s: x[3] for s, x in hk_last(symbols).items()}
    todo = sorted((s for s in symbols if s.endswith(".HK") and s not in done), key=lambda s: -traded.get(s, 0))
    while todo:
        s = todo.pop(0)
        try:
            url = QQ_MONTHS.format(code=s[:5], a=a, b=b, n=12 * (b - a) + 2)
            data = json.loads(get(url, tries=1))["data"]
            rows = (data[f"hk{s[:5]}"].get("month") or []) if data else []
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError, KeyError) as e:
            print(f"{s}: {e}; {len(todo)} left, resting {rest}s", flush=True)
            todo.insert(0, s)
            time.sleep(rest)
            rest = min(rest * 2, 600)
            continue
        rest = 60
        for r in rows:
            if r[0][5:7] == "12" and a <= int(r[0][:4]) <= b:
                kept.setdefault(r[0][:4], {})[s] = float(r[2])
        done.add(s)
        if len(done) % 20 == 0 or not todo:
            path.write_text(json.dumps(kept, separators=(",", ":"), sort_keys=True))
            path.with_suffix(".done").write_text(json.dumps(sorted(done)))
        time.sleep(0.3)


def events(symbols: list[str], span: str) -> dict[str, tuple[list[tuple[date, float]], list[tuple[date, float]]]]:
    """Splits as new shares per old share, and dividends as paid per share then held.

    Weekly candles, though the candles are not used: with monthly or quarterly ones Yahoo leaves out
    most dividends of whatever pays more often than that.
    """

    def one(symbol: str) -> tuple[str, list[tuple[date, float]], list[tuple[date, float]]]:
        try:
            raw = json.loads(get(f"{YAHOO}/chart/{yahoo(symbol)}?range={span}&interval=1wk&events=div,split"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return symbol, [], []
            raise
        ev = ((raw["chart"]["result"] or [{}])[0]).get("events", {})
        splits = sorted((day_of(v["date"], symbol), v["numerator"] / v["denominator"])
                        for v in ev.get("splits", {}).values() if v.get("denominator") and v.get("numerator"))
        divs = []
        for v in ev.get("dividends", {}).values():
            d = day_of(v["date"], symbol)
            later = math.prod(r for day, r in splits if day > d)
            divs.append((d, float(v["amount"]) * later))
        return symbol, splits, sorted(divs)

    with cf.ThreadPoolExecutor(WORKERS) as pool:
        return {s: (a, b) for s, a, b in pool.map(one, symbols)}


def fx(span: str) -> dict[str, tuple[list[date], list[float]]]:
    """Units of each currency per US dollar."""
    out = {}
    for c in CURRENCIES:
        r = json.loads(get(f"{YAHOO}/chart/{c}=X?range={span}&interval=1d"))["chart"]["result"][0]
        pairs = {datetime.fromtimestamp(t, UTC).date(): float(x)
                 for t, x in zip(r["timestamp"], r["indicators"]["quote"][0]["close"], strict=True) if x}
        days = sorted(pairs)
        out[c] = (days, [pairs[d] for d in days])
    return out


def at(days: list[date], values: list[float], day: date) -> float | None:
    i = bisect_right(days, day)
    return values[i - 1] if i else None


def grid_of(year: int, latest: date) -> list[date]:
    """The last day of the year before, every Friday, and the year's last day or the latest close."""
    end = min(date(year, 12, 31), latest)
    d = date(year, 1, 1)
    d += timedelta(days=(4 - d.weekday()) % 7)
    days = [date(year - 1, 12, 31)]
    while d < end:
        days.append(d)
        d += timedelta(days=7)
    return [*days, end]


def spun_off(ratio: float) -> bool:
    """Whether a split is really another company's shares handed out. Yahoo writes GE Vernova leaving GE
    as 1253:1000, the fall in GE's price, though nobody was given 0.253 of a GE share."""
    return ratio > 1 and Fraction(ratio).limit_denominator(1000).denominator > 20


def handed_out(days: list[date], values: list[float], splits: list[tuple[date, float]]) -> list[tuple[date, float]]:
    """What each spin-off was worth per share held: the part of the last close that left with it."""
    out = []
    for day, ratio in splits:
        i = bisect_right(days, day - timedelta(days=1)) - 1
        if spun_off(ratio) and i >= 0:
            out.append((day, values[i] * (1 - 1 / ratio)))
    return out


def as_traded(symbol: str, series: dict[str, Any], splits: list[tuple[date, float]]) -> tuple[list[date], list[float]]:
    days, values = series[symbol]
    return days, [v * math.prod(r for day, r in splits if day > d) for d, v in zip(days, values, strict=True)]


def carried(old: bytes, have: set[str]) -> dict[str, tuple[list[date], list[float], dict[str, Any]]]:
    """The rows of an earlier table for symbols Yahoo has since dropped: delisted, merged, renamed."""
    body = gzip.decompress(old)
    cut = body.index(b"\n")
    h, body = json.loads(body[:cut]), body[cut + 1:]
    names, grid = h["symbols"].split(), [date.fromisoformat(d) for d in h["grid"]]
    n, g = len(names), len(grid)
    last = np.frombuffer(body, "<f4", n, 4 * n)
    raw = np.frombuffer(body, "u1", 2 * n * g, 8 * n).reshape(2, n, g)
    codes = (raw[0] | (raw[1].astype("<u2") << 8)).astype("<i2")
    out = {}
    for i, s in enumerate(names):
        if s in have:
            continue
        known = [j for j in range(g) if codes[i, j] != NONE]
        values = np.exp(np.cumsum(codes[i, known].astype(int)) / SCALE)
        if not known:
            continue
        kept = {"splits": h["splits"].get(s), "dividends": h["dividends"].get(s), "spins": h.get("spins", {}).get(s),
                "stale": h["stale"].get(s, h["grid"][-1])}
        out[s] = ([grid[j] for j in known], [*map(float, values[:-1]), float(last[i])], kept)
    return out


def table(year: int, series: dict[str, Any], ev: dict[str, Any], rates: dict[str, Any],
          hk_closes: dict[str, dict[str, float]], latest: date, old: bytes | None = None) -> bytes:
    grid = grid_of(year, latest)
    start, end = grid[0], grid[-1]
    names, first, last, rows = [], [], [], []
    stale: dict[str, str] = {}
    splits_out: dict[str, Any] = {}
    divs_out: dict[str, Any] = {}
    spins_out: dict[str, Any] = {}

    def add(s: str, row: list[float | None]) -> None:
        q = [NONE if v is None else round(math.log(v) * SCALE) for v in row]
        names.append(s)
        first.append(row[0] or math.nan)
        last.append(row[-1] or math.nan)
        rows.append([b if a == NONE or b == NONE else b - a for a, b in zip([NONE, *q[:-1]], q, strict=True)])

    for s in series:
        splits, divs = ev.get(s, ([], []))
        days, values = as_traded(s, series, splits)
        if days[0] > end or days[-1] <= start:
            continue
        row = [at(days, values, d) for d in grid]
        if s.endswith(".HK"):
            if row[0] is not None:
                row[0] = hk_closes.get(str(year - 1), {}).get(s, row[0])
            if row[-1] is not None:
                row[-1] = hk_closes.get(str(year), {}).get(s, row[-1])
        add(s, row)
        seen = days[bisect_right(days, end) - 1]
        if (end - seen).days > STALE_DAYS:
            stale[s] = seen.isoformat()
        if inside := [[d.isoformat(), round(r, 8)] for d, r in splits if start < d <= end and not spun_off(r)]:
            splits_out[s] = inside
        if inside := [[d.isoformat(), round(a, 6)] for d, a in handed_out(days, values, splits) if start < d <= end]:
            spins_out[s] = inside
        if inside := [[d.isoformat(), round(a, 6)] for d, a in divs if start < d <= end]:
            divs_out[s] = inside
    for s, (days, values, was) in (carried(old, set(names)) if old else {}).items():
        add(s, [at(days, values, d) for d in grid])
        stale[s] = was["stale"]
        if was["splits"]:
            splits_out[s] = was["splits"]
        if was["dividends"]:
            divs_out[s] = was["dividends"]
        if was["spins"]:
            spins_out[s] = was["spins"]
    index = {}
    for s in INDEXES:
        if s not in series:
            continue
        splits, divs = ev[s]
        days, values = as_traded(s, series, splits)
        level, out_days, out = 1.0, [], []
        prev: float | None = None
        for d, v in zip(days, values, strict=True):
            if prev is not None:
                ratio = math.prod(r for day, r in splits if day == d)
                level *= (v * ratio + sum(a for day, a in divs if day == d)) / prev
            prev = v
            if d <= end and (d > start or (d + timedelta(days=7)) > start):
                out_days.append(d.isoformat())
                out.append(round(level, 6))
        index[s] = {"days": out_days, "level": out}
    header = {
        "v": 1, "year": year, "built": date.today().isoformat(), "scale": SCALE,
        "grid": [d.isoformat() for d in grid], "complete": end == date(year, 12, 31),
        "symbols": " ".join(names), "splits": splits_out, "dividends": divs_out, "spins": spins_out, "stale": stale,
        "fx": {c: [round(at(*rates[c], d) or 0, 6) for d in grid] for c in rates}, "index": index,
    }
    m = np.array(rows, dtype="<i2")
    raw = m.tobytes()
    body = (json.dumps(header, separators=(",", ":")).encode() + b"\n"
            + np.array(first, dtype="<f4").tobytes() + np.array(last, dtype="<f4").tobytes() + raw[0::2] + raw[1::2])
    return gzip.compress(body, 9, mtime=0)


def short_of_dividends(ev: dict[str, Any], year: int, latest: date) -> list[str]:
    """The monthly payers with fewer dividends in ``year`` than its months allow for, two forgiven."""
    months = 12 if latest.year > year else latest.month
    paid = {s: sum(d.year == year for d, _ in ev[s][1]) for s in MONTHLY if s in ev}
    return [f"{s} {n}" for s, n in paid.items() if n < months - 2]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("out", type=Path)
    p.add_argument("years", type=int, nargs="*")
    p.add_argument("--only", default="")
    p.add_argument("--hk-year-ends", type=int, nargs=2, metavar=("FROM", "TO"))
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    symbols = sorted({*a.only.split(","), *INDEXES}) if a.only else universe()
    kept = a.out / "hk-closes.json"
    if a.hk_year_ends:
        hk_year_ends(symbols, *a.hk_year_ends, kept)
        return 0
    back = date.today().year - min(a.years) + 1
    span = next(f"{n}y" for n in (1, 2, 5, 10) if n >= back)
    t = time.time()
    series = closes(symbols, span)
    print(f"{len(series)} of {len(symbols)} symbols with prices, {time.time() - t:.0f}s", flush=True)
    if len(series) < 0.8 * len(symbols):
        raise SystemExit("too many symbols without prices; keeping the old tables")
    ev = events(list(series), span)
    print(f"splits and dividends, {time.time() - t:.0f}s", flush=True)
    rates = fx(span)
    # Hong Kong is done hours before New York. The table ends on a day that both have finished.
    latest = max(d for days, _ in series.values() for d in days[-2:] if over(d, "US"))
    hk_closes: dict[str, dict[str, float]] = json.loads(kept.read_text()) if kept.exists() else {}
    now = hk_last(list(series))
    day = max((x[0] for x in now.values()), default=None)
    if day and day <= latest:
        # Written on every run after both have closed, so the year's last run leaves its last close here for good.
        hk_closes[str(day.year)] = {s: x[1] for s, x in now.items()}
        if not a.only:
            kept.write_text(json.dumps(hk_closes, separators=(",", ":"), sort_keys=True))
    en, zh = ({str(r[0]): unicodedata.normalize("NFKC", " ".join(str(r[1]).split())) for r in hk_list(u)} for u in (HK_LIST, HK_LIST_ZH))
    names = {s[:5]: [en.get(s[:5], ""), x[2], zh.get(s[:5], x[2])] for s, x in sorted(now.items())}
    (a.out / "names-hk.json").write_text(json.dumps(names, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    # On New Year's Day the year has no close yet, and so no table.
    years = [y for y in a.years if y <= latest.year]
    for y in years:
        if short := short_of_dividends(ev, y, latest):
            raise SystemExit(f"{y}: monthly dividends are missing ({', '.join(short)}); keeping the old tables")
    for y in years:
        path = a.out / f"prices-{y}.bin"
        old = path.read_bytes() if path.exists() and not a.only else None
        blob = table(y, series, ev, rates, hk_closes, latest, old)
        path.write_bytes(blob)
        print(f"{path} {len(blob) / 1e6:.2f} MB", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
