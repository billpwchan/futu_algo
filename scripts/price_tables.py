"""Build the price tables the trade review marks trades with: one file a year, every US and HK stock.

    python scripts/price_tables.py OUT_DIR 2025 2026      # the years to write
    python scripts/price_tables.py OUT_DIR 2025 --only AAPL,00700.HK   # a small table, for tests
    python scripts/price_tables.py OUT_DIR 2026 --until 2026-12-21     # as of an earlier close
    python scripts/price_tables.py OUT_DIR --hk-year-ends 2022 2025    # once: past HK year ends

A browser downloads a whole year and looks its stocks up locally, so no server learns what
somebody holds. Layout of ``prices-YEAR.bin`` (gzip): one line of JSON, then for n symbols and
G grid days: float32 first[n], float32 last[n], and an n x G int16 matrix stored as its low
bytes followed by its high bytes. A row is the first close as round(ln(close) * 2000), then the
change from the day before in the same unit; -32768 marks days before the first close. Closes
are as traded: a split shows as a jump and is listed under ``splits``. Dividends are as paid,
in the currency the stock trades in; ``spins`` is the same for shares of another company handed
out, at what they were worth that day. Little-endian throughout.

``closes-YEAR-MONTH.bin`` has every trading day of a month for its grid, and ``sessions`` says which of
them each market was open on. After the line of JSON comes one n x G float32 matrix of closes, stored
as the first byte of every number, then the second, the third and the fourth; NaN before the first
close. ``futu-algo score`` counts an idea from the first close after it.

Prices come from Yahoo, except the Hong Kong closes at each end of a year. Yahoo misses the
closing auction of a half day, which New Year's Eve always is, and drops a day now and then, so
those come from Tencent and are kept in ``hk-closes.json``: the last close of every year so far, and
under ``days`` which day's it is.
Yahoo lists a US dividend a day or two after its ex-date; the next night's table has it.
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
from collections import Counter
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
    return day < now.date() or (day == now.date() and (now.hour, now.minute) >= (16, 15))


def sessions(where: str) -> list[date]:
    """The last few trading days of a market, today's included once it has begun. Yahoo's chart lists a day
    whose price it does not have, so this also tells a missing day from a holiday."""
    fund = {"US": "VOO", "HK": "02800.HK"}[where]
    chart = json.loads(get(f"{YAHOO}/chart/{yahoo(fund)}?range=5d&interval=1d"))["chart"]["result"][0]
    return sorted({day_of(t, fund) for t in chart["timestamp"]})


def spark(symbols: list[str], span: str) -> dict[str, dict[str, Any]]:
    """Yahoo's daily closes, twenty symbols a call."""
    back = {yahoo(s): s for s in symbols}
    names = list(back)

    def one(chunk: list[str]) -> dict[str, Any]:
        q = urllib.parse.quote(",".join(chunk), safe=",")
        out: dict[str, Any] = json.loads(get(f"{YAHOO}/spark?symbols={q}&range={span}&interval=1d"))
        return out

    with cf.ThreadPoolExecutor(WORKERS) as pool:
        parts = list(pool.map(one, [names[i:i + 20] for i in range(0, len(names), 20)]))
    return {back[name]: row for part in parts for name, row in part.items() if name in back and row}


def closes(symbols: list[str], span: str) -> dict[str, tuple[list[date], list[float]]]:
    """Daily closes of finished sessions, adjusted for later splits."""
    got: dict[str, tuple[list[date], list[float]]] = {}
    for s, row in spark(symbols, span).items():
        pairs = {day: float(c) for t, c in zip(row.get("timestamp") or (), row.get("close") or (), strict=True)
                 if c and c > 0 and over(day := day_of(t, s), market(s))}
        if pairs:
            days = sorted(pairs)
            got[s] = traded(days, [pairs[d] for d in days])
    return got


def traded(days: list[date], values: list[float]) -> tuple[list[date], list[float]]:
    """Without what Yahoo adds for a stock that has not traded: its last price again, on the newest day."""
    for i in range(len(days) - 1, 0, -1):
        if values[i] != values[i - 1]:
            break
        if (days[i] - days[i - 1]).days > STALE_DAYS:
            return days[:i], values[:i]
    return days, values


def quiet(series: dict[str, tuple[list[date], list[float]]], ends: list[date], span: str) -> int:
    """Put back the days on which a stock traded and did not move. The spark leaves them out, so by it alone
    such a stock looks halted; the chart has the volume that tells the two apart."""

    def old(seen: list[date], end: date) -> bool:
        i = bisect_right(seen, end)
        return i > 0 and (end - seen[i - 1]).days > STALE_DAYS

    def one(symbol: str) -> dict[date, float]:
        try:
            chart = json.loads(get(f"{YAHOO}/chart/{yahoo(symbol)}?range={span}&interval=1d"))["chart"]["result"][0]
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return {}
            raise
        quote = chart["indicators"]["quote"][0]
        rows = zip(chart.get("timestamp") or (), quote.get("close") or (), quote.get("volume") or (), strict=False)
        return {day: float(c) for t, c, v in rows if c and c > 0 and v and over(day := day_of(t, symbol), market(symbol))}

    todo = [s for s, (seen, _) in series.items() if any(old(seen, end) for end in ends)]
    n = 0
    with cf.ThreadPoolExecutor(WORKERS) as pool:
        for s, more in zip(todo, pool.map(one, todo), strict=True):
            days, values = series[s]
            both = {**more, **dict(zip(days, values, strict=True))}
            n += len(both) > len(days)
            series[s] = (sorted(both), [both[d] for d in sorted(both)])
    return n


def fill(series: dict[str, tuple[list[date], list[float]]], open_days: dict[str, list[date]]) -> tuple[int, dict[str, tuple[date, date]]]:
    """Put back the last two sessions. For hours after a close, and again once the next session has begun, Yahoo has
    no daily price for many stocks; the view of the newest day has it, as its price or as its previous close.
    Gives how many, and the days of those taken from a previous close: see ``whole``."""
    todo: dict[str, tuple[date, date, set[date]]] = {}
    for where, days in open_days.items():
        hole, newest = days[-2:]
        for s, (seen, _) in series.items():
            i = bisect_right(seen, hole)
            if market(s) == where and i and (hole - seen[i - 1]).days <= STALE_DAYS and (
                    gone := {d for d in (hole, newest) if d not in seen and over(d, where)}):
                todo[s] = (hole, newest, gone)
    n = 0
    less: dict[str, tuple[date, date]] = {}
    for s, row in (spark(list(todo), "1d") if todo else {}).items():
        hole, newest, gone = todo[s]
        stamps, now, before = row.get("timestamp"), (row.get("close") or [None])[-1], row.get("chartPreviousClose")
        seen_on = day_of(stamps[-1], s) if stamps else None
        # A stock that has not traded in the newest session shows the one before it.
        if seen_on is None:
            found = {} if over(newest, market(s)) else {hole: before}
        else:
            found = {newest: now, hole: before} if seen_on == newest else {hole: now} if seen_on == hole else {}
        for day in sorted(gone & set(found)):
            if (close := found[day]) and close > 0:
                days, values = series[s]
                i = bisect_right(days, day)
                days.insert(i, day)
                values.insert(i, float(close))
                n += 1
                if day == hole and seen_on != hole:
                    less[s] = (hole, newest)
    return n, less


def whole(series: dict[str, tuple[list[date], list[float]]], less: dict[str, tuple[date, date]], ev: dict[str, Any]) -> int:
    """Yahoo takes the dividend of an ex-date off the previous close. Add it back."""
    n = 0
    for s, (hole, newest) in less.items():
        if paid := sum(a for d, a in ev.get(s, ([], []))[1] if d == newest):
            days, values = series[s]
            values[days.index(hole)] += paid
            n += 1
    return n


def missing(series: dict[str, tuple[list[date], list[float]]], open_days: dict[str, list[date]], latest: date) -> list[str]:
    """The markets where the last session of the table has no price for many that traded the day before."""
    out = []
    for where, days in open_days.items():
        done = [d for d in days if d <= latest]
        if len(done) < 2:
            continue
        rows = [seen for s, (seen, _) in series.items() if market(s) == where and done[-2] in seen]
        have = sum(done[-1] in seen for seen in rows)
        if have < 0.8 * len(rows):
            out.append(f"{where} {done[-1]}: {have} of {len(rows)}")
    return out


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
    kept: dict[str, dict[str, Any]] = json.loads(path.read_text()) if path.exists() else {}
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


def last_session(series: dict[str, Any], end: date) -> date | None:
    """Hong Kong's last trading day by ``end``: the last one with prices for many. Yahoo lacks a day of any one
    stock now and then, the index fund's too."""
    seen = Counter(d for s, (days, _) in series.items() if market(s) == "HK"
                   for d in days[max(0, bisect_right(days, end) - 8):bisect_right(days, end)])
    return max((d for d, n in seen.items() if 2 * n >= max(seen.values())), default=None)


def official(hk_closes: dict[str, dict[str, Any]], session: date | None, end: date) -> dict[str, float]:
    """The Hong Kong closes kept for the year of ``end``, if they are those of its last session by then."""
    kept: dict[str, float] = hk_closes.get(str(end.year), {})
    day = hk_closes.get("days", {}).get(str(end.year))
    if day is None:  # From before the day was written down: past years only.
        return kept if (end.month, end.day) == (12, 31) else {}
    return kept if session and session.isoformat() == day else {}


def table(year: int, series: dict[str, Any], ev: dict[str, Any], rates: dict[str, Any],
          hk_closes: dict[str, dict[str, Any]], latest: date, old: bytes | None = None) -> bytes:
    grid = grid_of(year, latest)
    start, end = grid[0], grid[-1]
    at_start, at_end = (official(hk_closes, last_session(series, d), d) for d in (start, end))
    names, rows = [], []
    stale: dict[str, str] = {}
    splits_out: dict[str, Any] = {}
    divs_out: dict[str, Any] = {}
    spins_out: dict[str, Any] = {}

    def add(s: str, row: list[float | None]) -> None:
        names.append(s)
        rows.append(row)

    for s in series:
        splits, divs = ev.get(s, ([], []))
        days, values = as_traded(s, series, splits)
        if days[0] > end:
            continue
        row = [at(days, values, d) for d in grid]
        if s.endswith(".HK"):
            if row[0] is not None:
                row[0] = at_start.get(s, row[0])
            if row[-1] is not None:
                row[-1] = at_end.get(s, row[-1])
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
    return pack(header, rows)


def month(first: date, series: dict[str, Any], ev: dict[str, Any], open_days: dict[str, list[date]], latest: date) -> bytes:
    """Every close of the month that begins on ``first``."""
    end = min(date(first.year + first.month // 12, first.month % 12 + 1, 1) - timedelta(days=1), latest)
    held: dict[str, Counter[date]] = {where: Counter() for where in TZ}
    size: Counter[str] = Counter()
    for s, (days, _) in series.items():
        size[market(s)] += 1
        held[market(s)].update(days[bisect_right(days, first - timedelta(days=1)):bisect_right(days, end)])
    # The spark leaves a stock's quiet days out, so a day a fifth of the market has is a trading day.
    was_open = {where: sorted({d for d, n in held[where].items() if n > size[where] / 5}
                              | {d for d in open_days[where] if first <= d <= end}) for where in TZ}
    grid = sorted({d for days in was_open.values() for d in days})
    names, rows = [], []
    for s in series:
        days, values = as_traded(s, series, ev.get(s, ([], []))[0])
        row = [at(days, values, d) for d in grid]
        if any(v is not None for v in row):
            names.append(s)
            rows.append(row)
    header = {
        "v": 1, "year": first.year, "built": date.today().isoformat(), "scale": SCALE, "grid": [d.isoformat() for d in grid],
        "complete": end < latest, "settled": (latest - end).days > 7, "symbols": " ".join(names),
        "sessions": {where: [d.isoformat() for d in days] for where, days in was_open.items()},
        "splits": {}, "dividends": {}, "fx": {}, "index": {}, "exact": True,
    }
    exact = np.array([[math.nan if v is None else v for v in row] for row in rows], dtype="<f4")
    planes = np.frombuffer(exact.tobytes(), np.uint8).reshape(-1, 4).T.tobytes()
    return gzip.compress(json.dumps(header, separators=(",", ":")).encode() + b"\n" + planes, 9, mtime=0)


def pack(header: dict[str, Any], rows: list[list[float | None]]) -> bytes:
    codes = []
    for row in rows:
        q = [NONE if v is None else round(math.log(v) * SCALE) for v in row]
        codes.append([b if a == NONE or b == NONE else b - a for a, b in zip([NONE, *q[:-1]], q, strict=True)])
    raw = np.array(codes, dtype="<i2").tobytes()
    ends = [np.array([row[i] or math.nan for row in rows], dtype="<f4").tobytes() for i in (0, -1)]
    body = json.dumps(header, separators=(",", ":")).encode() + b"\n" + ends[0] + ends[1] + raw[0::2] + raw[1::2]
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
    p.add_argument("--until", type=date.fromisoformat, default=date.max, metavar="DATE")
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
    open_days = {where: sessions(where) for where in TZ}
    put, less = fill(series, open_days)
    print(f"{put} closes of the last two sessions put back", flush=True)
    # Hong Kong is done hours before New York. The table ends on a day that is over in both.
    latest = max(d for where, days in open_days.items() for d in days if over(d, where) and over(d, "US") and d <= a.until)
    ends = [min(date(y, 12, 31), latest) for y in a.years]
    print(f"{quiet(series, ends, span)} stocks that traded without moving, {time.time() - t:.0f}s", flush=True)
    if not a.only and (gone := missing(series, open_days, latest)):
        raise SystemExit(f"the last session is missing ({'; '.join(gone)}); keeping the old tables")
    ev = events(list(series), span)
    print(f"splits and dividends, {time.time() - t:.0f}s; {whole(series, less, ev)} previous closes made whole", flush=True)
    rates = fx(span)
    hk_closes: dict[str, dict[str, Any]] = json.loads(kept.read_text()) if kept.exists() else {}
    now = hk_last(list(series))
    day = max((x[0] for x in now.values()), default=None)
    if day and day <= latest:
        # Written on every run after both have closed, so the year's last run leaves its last close here for good.
        hk_closes[str(day.year)] = {s: x[1] for s, x in now.items()}
        hk_closes.setdefault("days", {})[str(day.year)] = day.isoformat()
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
    # Last month's again while its last days may still be corrected.
    this = latest.replace(day=1)
    for first in {this, (latest - timedelta(days=10)).replace(day=1)}:
        path = a.out / f"closes-{first:%Y-%m}.bin"
        path.write_bytes(month(first, series, ev, open_days, latest))
        print(f"{path} {path.stat().st_size / 1e6:.2f} MB", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
