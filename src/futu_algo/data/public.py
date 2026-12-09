"""Daily bars, corporate actions and board lots from public sources, with no account.

Hong Kong comes from East Money first (reachable from mainland China, carries turnover) and
Yahoo Finance second; US from Yahoo first. Every frame carries *raw* prices, because board lots,
the tick table and stamp-duty rounding all apply to the price actually traded, plus:

* ``adj``: multiply raw prices by it to get a total-return series (dividends reinvested,
  splits removed), which is what signals are computed on;
* ``dividend``: cash per share paid to holders on the ex-date, in that day's raw terms;
* ``split``: shares held are multiplied by it on the ex-date (5.0 for a 1-to-5 split).

East Money's own adjusted series is the 通达信 kind: it subtracts dividends instead of scaling
by them, so returns computed on it drift. It is affine between two corporate actions
(``adjusted = A * raw + B``), which lets each action be recovered exactly: a dividend changes
``B`` only, a split or bonus issue changes ``A``.
"""

from __future__ import annotations

import io
import json
import logging
import re
import tarfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from futu_algo.errors import DataError
from futu_algo.market.instrument import Instrument, parse_symbol

log = logging.getLogger(__name__)

# East Money drops connections from some browser-like agents and throttles bursts per IP.
UA = "Mozilla/5.0"
COLUMNS = ("open", "high", "low", "close", "volume", "turnover", "adj", "dividend", "split")
_TZ = {"HK": "Asia/Hong_Kong", "US": "America/New_York"}


def default_cache_dir() -> Path:
    import os

    base = os.environ.get("FUTU_ALGO_CACHE") or os.environ.get("XDG_CACHE_HOME")
    return Path(base) / "futu_algo" if base else Path.home() / ".cache" / "futu_algo"


_last_call: dict[str, float] = {}
_MIN_GAP = {"push2his.eastmoney.com": 0.6, "web.ifzq.gtimg.cn": 0.4}
# Hosts that refused this process; skipped for the rest of the run instead of retried per symbol.
_refused: set[str] = set()


def _get(url: str, *, timeout: float = 20.0, retries: int = 2, referer: str | None = None) -> bytes:
    host = urllib.parse.urlsplit(url).netloc
    if host in _refused:
        raise DataError(f"{host}: refused earlier in this run")
    headers = {"User-Agent": UA, "Accept": "*/*"}
    if referer:
        headers["Referer"] = referer
    last: Exception | None = None
    for attempt in range(retries + 1):
        wait = _MIN_GAP.get(host, 0.0) - (time.monotonic() - _last_call.get(host, 0.0))
        if wait > 0:
            time.sleep(wait)
        _last_call[host] = time.monotonic()
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return bytes(resp.read())
        except Exception as exc:
            last = exc
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
    if not isinstance(last, urllib.error.HTTPError):
        _refused.add(host)
    raise DataError(f"{host}: {last}")


# --------------------------------------------------------------------------- East Money


def _em_secid(market: str, code: str) -> str:
    if market == "HK":
        return f"116.{code.zfill(5)}"
    raise DataError(f"East Money source covers HK only, not {market}")


def _em_klines(secid: str, fqt: int, start: date, end: date) -> list[list[str]]:
    q = urllib.parse.urlencode(
        {
            "secid": secid,
            "fields1": "f1,f2,f3",
            "fields2": "f51,f52,f53,f54,f55,f56,f57",
            "klt": 101,
            "fqt": fqt,
            "beg": start.strftime("%Y%m%d"),
            "end": end.strftime("%Y%m%d"),
            "lmt": 100000,
        }
    )
    payload = json.loads(
        _get(
            f"https://push2his.eastmoney.com/api/qt/stock/kline/get?{q}",
            referer="https://quote.eastmoney.com/",
            retries=1,
        )
    )
    data = payload.get("data") or {}
    return [row.split(",") for row in data.get("klines") or []]


def _affine_events(raw: np.ndarray, adjusted: np.ndarray) -> list[tuple[int, float, float]]:
    """Recover corporate actions from a 通达信-style adjusted series.

    Returns ``(i, a, b)`` per action that took effect at bar ``i``: yesterday's close, restated
    on today's basis, is ``a * raw[i-1] + b``. Walks back from the newest bar, where the
    adjusted series equals the raw one. Each segment's map is fitted on as many of its days
    as fit, because prices are rounded and a short fit lets the error compound.
    """
    n = len(raw)
    out: list[tuple[int, float, float]] = []

    def tol(a_: float, j: int) -> float:
        return 0.0012 + 0.0006 * abs(a_) + 2e-6 * abs(adjusted[j])

    def fits(j: int, a_: float, b_: float) -> bool:
        return abs(a_ * raw[j] + b_ - adjusted[j]) <= tol(a_, j)

    def grow(end: int, a0: float, b0: float, fixed_a: bool) -> tuple[float, float, int]:
        """Extend a segment back from ``end`` while its days fit, refitting as it grows.

        A ratio fitted on a few days is loose (prices move little), so the first days are
        admitted with a wider band; past 30 days the fit is tight and so is the band.
        """
        a_, b_ = a0, b0
        idx = [end]
        j = end
        while j - 1 >= 0 and len(idx) < 400:
            band = tol(a_, j - 1) * (1 if fixed_a or len(idx) >= 30 else 4)
            if abs(a_ * raw[j - 1] + b_ - adjusted[j - 1]) > band:
                break
            j -= 1
            idx.append(j)
            if fixed_a:
                if len(idx) in (3, 6, 12, 25, 50, 100, 200):
                    b_ = float(np.mean(adjusted[idx] - a_ * raw[idx]))
            elif (len(idx) <= 30 or len(idx) in (50, 100, 200, 399)) and np.ptp(raw[idx]) > 1e-9:
                a_, b_ = (float(v) for v in np.polyfit(raw[idx], adjusted[idx], 1))
        return a_, b_, len(idx)

    A, B = 1.0, 0.0
    i = n - 1
    while i > 0:
        if fits(i - 1, A, B):
            i -= 1
            continue
        # Something happened between i-1 and i. A dividend leaves A unchanged.
        b_div = adjusted[i - 1] - A * raw[i - 1]
        A2, B2, run = grow(i - 1, A, b_div, fixed_a=True)
        if run < min(4, i):
            js = list(range(i - 1, max(i - 9, -1), -1))
            if len(js) >= 2 and np.ptp(raw[js]) > 1e-9:
                a0, b0 = np.polyfit(raw[js], adjusted[js], 1)
                A3, B3, run3 = grow(i - 1, float(a0), float(b0), fixed_a=False)
                if run3 > run:
                    A2, B2 = A3, B3
        a = A2 / A
        b = (B2 - B) / A
        if not (0.01 < a < 100):
            # Unreadable: keep the day's adjusted move as a plain ratio.
            ratio = (adjusted[i] / adjusted[i - 1]) / (raw[i] / raw[i - 1]) if raw[i] and adjusted[i - 1] else 1.0
            a, b = ratio, 0.0
            A2 = A * a
            B2 = adjusted[i - 1] - A2 * raw[i - 1]
        out.append((i, float(a), float(b)))
        A, B = float(A2), float(B2)
        i -= 1
    return out


def _frame_from_events(
    index: pd.DatetimeIndex,
    ohlcv: np.ndarray,
    events: list[tuple[int, float, float]],
) -> pd.DataFrame:
    n = len(index)
    o, h, lo, c, v, amt = (ohlcv[:, k] for k in range(6))
    dividend = np.zeros(n)
    split = np.ones(n)
    step = np.ones(n)  # multiplicative factor applied to bars before i
    for i, a, b in events:
        prev = c[i - 1]
        if prev <= 0:
            continue
        mult = a + b / prev
        if not (0.05 < mult < 1.5):
            log.debug("ignoring implausible action at %s: a=%s b=%s", index[i], a, b)
            continue
        step[i] = mult
        if a < 0.8 or a > 1.25:
            # A split, consolidation or large bonus issue: holders' share count changes.
            split[i] = 1.0 / a
            d = -b / a
        else:
            # Cash, an in-specie distribution or a small bonus issue: credit its value as cash,
            # which is what the adjusted series assumes the holder reinvests.
            d = (1.0 - mult) * prev
        if d > 1e-6:
            dividend[i] = d
    adj = np.ones(n)
    acc = 1.0
    for i in range(n - 1, -1, -1):
        adj[i] = acc
        acc *= step[i]
    return pd.DataFrame(
        {"open": o, "high": h, "low": lo, "close": c, "volume": v, "turnover": amt,
         "adj": adj, "dividend": dividend, "split": split},
        index=index,
    )


def east_money_daily(market: str, code: str, start: date, end: date) -> pd.DataFrame:
    secid = _em_secid(market, code)
    raw_rows = _em_klines(secid, 0, start, end)
    if not raw_rows:
        raise DataError(f"East Money has no bars for {market}.{code}")
    adj_rows = _em_klines(secid, 1, start, end)
    raw_map = {r[0]: r for r in raw_rows}
    adj_map = {r[0]: float(r[2]) for r in adj_rows}
    days = [d for d in sorted(raw_map) if d in adj_map]
    ohlcv = np.array(
        [[float(raw_map[d][k]) for k in (1, 3, 4, 2, 5, 6)] for d in days], dtype=float
    )
    raw_close = ohlcv[:, 3]
    adjusted = np.array([adj_map[d] for d in days])
    events = _affine_events(raw_close, adjusted)
    index = pd.DatetimeIndex(pd.to_datetime(days), name="time").tz_localize(_TZ[market])
    frame = _frame_from_events(index, ohlcv, events)
    return frame[(frame["volume"] > 0) | (frame["close"] > 0)]


# --------------------------------------------------------------------------- Yahoo


def _yahoo_ticker(market: str, code: str) -> str:
    if market == "HK":
        return f"{int(code):04d}.HK"
    return code.replace(".", "-")


def yahoo_daily(market: str, code: str, start: date, end: date) -> pd.DataFrame:
    p1 = int(datetime(start.year, start.month, start.day).timestamp()) - 86400
    p2 = int(datetime(end.year, end.month, end.day).timestamp()) + 2 * 86400
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{_yahoo_ticker(market, code)}"
        f"?period1={p1}&period2={p2}&interval=1d&events=div%2Csplit"
    )
    payload = json.loads(_get(url))
    result = (payload.get("chart") or {}).get("result") or []
    if not result:
        raise DataError(f"Yahoo has no bars for {market}.{code}")
    r = result[0]
    q = r["indicators"]["quote"][0]
    adjclose = np.array(r["indicators"].get("adjclose", [{}])[0].get("adjclose", q["close"]), float)
    tz = _TZ[market]
    idx = pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert(tz).normalize()
    f = pd.DataFrame(
        {k: np.array(q[k], float) for k in ("open", "high", "low", "close", "volume")}, index=idx
    )
    f["adjclose"] = adjclose
    f = f.dropna(subset=["open", "close"])
    f = f[~f.index.duplicated(keep="last")]
    events = r.get("events") or {}
    # Yahoo restates prices and dividends for later splits; undo that to get traded prices.
    splits = sorted(
        (pd.Timestamp(int(e["date"]), unit="s", tz="UTC").tz_convert(tz).normalize(), e["numerator"] / e["denominator"])
        for e in (events.get("splits") or {}).values()
        if e.get("denominator")
    )
    later = np.ones(len(f))
    split_col = np.ones(len(f))
    for when, ratio in splits:
        later[f.index < when] *= ratio
        pos = f.index.searchsorted(when)
        if pos < len(f):
            split_col[pos] *= ratio
    for k in ("open", "high", "low", "close"):
        f[k] = f[k] * later
    f["volume"] = f["volume"] / later
    div_col = np.zeros(len(f))
    for e in (events.get("dividends") or {}).values():
        when = pd.Timestamp(int(e["date"]), unit="s", tz="UTC").tz_convert(tz).normalize()
        pos = f.index.searchsorted(when)
        if pos < len(f):
            div_col[pos] += float(e["amount"]) * later[pos]
    out = pd.DataFrame(index=pd.DatetimeIndex(f.index, name="time"))
    for k in ("open", "high", "low", "close", "volume"):
        out[k] = f[k].to_numpy()
    out["turnover"] = out["close"] * out["volume"]
    out["adj"] = (f["adjclose"] / f["close"]).to_numpy()
    out["dividend"] = div_col
    out["split"] = split_col
    return out


# --------------------------------------------------------------------------- Tencent


def _qq_rows(endpoint: str, key: str, symbol: str, start: date, end: date, page: int, fq: str) -> dict[str, list[str]]:
    # Tencent answers with the last `page` bars up to `end`, so walk back a page at a time.
    rows: dict[str, list[str]] = {}
    while end >= start:
        payload = json.loads(_get(
            f"https://web.ifzq.gtimg.cn/appstock/app/{endpoint}/get?param={symbol},day,{start},{end},{page},{fq}",
            referer="https://gu.qq.com/",
        ))
        data = payload.get("data")
        block = data.get(symbol) if isinstance(data, dict) else None
        batch = [r for r in (block or {}).get(key) or [] if isinstance(r, list) and len(r) >= 6]
        fresh = [r for r in batch if r[0] not in rows and r[0] >= start.isoformat()]
        for r in fresh:
            rows[r[0]] = r
        if len(batch) < page or not fresh:
            break
        end = date.fromisoformat(min(r[0] for r in batch)) - timedelta(days=1)
    return rows


def tencent_daily(market: str, code: str, start: date, end: date) -> pd.DataFrame:
    """Traded prices and every distribution, delisted stocks included.

    Yahoo folds rights issues and in-specie distributions into its historical prices, so its
    traded prices before such an event are off (Tencent 2021: 421 instead of 456.8), and it
    drops delisted stocks.
    """
    if market != "HK":
        raise DataError(f"Tencent source covers HK only, not {market}")
    symbol = f"hk{code.zfill(5)}"
    raw = _qq_rows("fqkline", "day", symbol, start, end, 2000, "")
    if not raw:
        raise DataError(f"Tencent has no bars for {market}.{code}")
    adjusted = _qq_rows("hkfqkline", "qfqday", symbol, start, end, 640, "qfq")
    days = [d for d in sorted(raw) if d in adjusted]
    if not days:
        raise DataError(f"Tencent has no adjusted bars for {market}.{code}")
    # Rows are date, open, close, high, low, volume; turnover is not given.
    ohlc = np.array([[float(raw[d][k]) for k in (1, 3, 4, 2, 5)] for d in days], dtype=float)
    ohlcv = np.column_stack([ohlc, ohlc[:, 3] * ohlc[:, 4]])
    events = _affine_events(ohlcv[:, 3], np.array([float(adjusted[d][2]) for d in days]))
    index = pd.DatetimeIndex(pd.to_datetime(days), name="time").tz_localize(_TZ[market])
    frame = _frame_from_events(index, ohlcv, events)
    return frame[(frame["volume"] > 0) | (frame["close"] > 0)]


# --------------------------------------------------------------------------- lots and names


@dataclass(frozen=True)
class SecurityInfo:
    symbol: str
    lot_size: int
    name_en: str = ""
    name_hant: str = ""
    name_hans: str = ""
    security_type: str = "STOCK"

    def name(self, lang: str) -> str:
        order = {
            "zh-Hant": (self.name_hant, self.name_hans, self.name_en),
            "zh-Hans": (self.name_hans, self.name_hant, self.name_en),
        }.get(lang, (self.name_en, self.name_hant, self.name_hans))
        # HKEX writes the share-class suffix with a full-width hyphen in Chinese names.
        return next((n for n in order if n), "").replace("\uff0d", "-")


HKEX_LISTS = (
    "https://www.hkex.com.hk/eng/services/trading/securities/securitieslists/ListOfSecurities.xlsx",
    "https://www.hkex.com.hk/chi/services/trading/securities/securitieslists/ListOfSecurities_c.xlsx",
)


# Warrants, CBBCs and bonds make up most of the list and are not what anyone verifies here.
KEPT_CATEGORIES = frozenset({"Equity", "Exchange Traded Products", "Real Estate Investment Trusts"})


def _read_hkex(content: bytes) -> pd.DataFrame:
    # Columns by position, the same in both languages: code, name, category, sub-category, lot.
    frame = pd.read_excel(io.BytesIO(content), header=2, dtype=str, engine="openpyxl")
    frame = frame.iloc[:, :5]
    frame.columns = ["code", "name", "category", "sub", "lot"]
    return frame.dropna(subset=["code", "lot"])


def hkex_securities() -> dict[str, SecurityInfo]:
    """Every security listed on HKEX today, from the exchange's own list (about 1.4 MB each)."""
    en = _read_hkex(_get(HKEX_LISTS[0], timeout=60))
    hant: dict[str, str] = {}
    try:
        cn = _read_hkex(_get(HKEX_LISTS[1], timeout=60))
        hant = {str(c).strip().zfill(5): str(n) for c, n in zip(cn["code"], cn["name"], strict=True)}
    except DataError:
        pass
    out: dict[str, SecurityInfo] = {}
    for code, name, category, _sub, lot in en.itertuples(index=False):
        if str(category) not in KEPT_CATEGORIES:
            continue
        try:
            lot_size = int(str(lot).replace(",", ""))
        except ValueError:
            continue
        code = str(code).strip().zfill(5)
        kind = "ETF" if "Exchange Traded" in str(category) else "STOCK"
        sym = f"HK.{code}"
        # HKEX sets Latin letters in the Chinese names full-width (阿里巴巴－Ｗ).
        name_hant = unicodedata.normalize("NFKC", hant.get(code, "")).strip()
        out[sym] = SecurityInfo(sym, max(lot_size, 1), str(name).strip(), name_hant, "", kind)
    return out


def tencent_info(symbols: list[str]) -> dict[str, SecurityInfo]:
    """Board lot and simplified-Chinese name for HK symbols, one request per 60 symbols."""
    out: dict[str, SecurityInfo] = {}
    hk = [s for s in symbols if parse_symbol(s)[0] == "HK"]
    for k in range(0, len(hk), 60):
        batch = hk[k : k + 60]
        q = ",".join(f"r_hk{parse_symbol(s)[1].zfill(5)}" for s in batch)
        text = _get(f"https://qt.gtimg.cn/q={q}").decode("gbk", errors="replace")
        for line in text.split(";"):
            if "~" not in line:
                continue
            f = line.split("~")
            code = f[2].strip()
            sym = f"HK.{code.zfill(5)}"
            try:
                lot = int(float(f[60]))
            except (ValueError, IndexError):
                continue
            kind = "ETF" if "基金" in f[1] or "ETF" in f[1].upper() else "STOCK"
            name_en = f[46].strip() if len(f) > 46 else ""
            out[sym] = SecurityInfo(sym, max(lot, 1), name_en, "", f[1].strip(), kind)
    return out


# --------------------------------------------------------------------------- the source


@dataclass
class PublicBars:
    bars: pd.DataFrame
    source: str


BUNDLE_URL = "https://github.com/billpwchan/futu_algo/releases/download/data/{name}"
_BUNDLE_MEMBER = re.compile(r"^HK_\d{5}\.parquet$")


class PublicSource:
    """Cached public daily data. Cached frames are refreshed once a day."""

    def __init__(self, cache_dir: Path | None = None, *, offline: bool = False) -> None:
        self.cache_dir = (cache_dir or default_cache_dir()) / "public"
        self.offline = offline

    def _path(self, symbol: str) -> Path:
        return self.cache_dir / f"{symbol.replace('.', '_')}.parquet"

    def _fresh(self, path: Path) -> bool:
        if not path.exists():
            return False
        if self.offline:
            return True
        age = time.time() - path.stat().st_mtime
        return age < 6 * 3600

    def daily(self, symbol: str, start: date, end: date | None = None) -> PublicBars:
        market, code = parse_symbol(symbol)
        end = end or date.today()
        path = self._path(symbol)
        cached: pd.DataFrame | None = None
        if path.exists():
            cached = pd.read_parquet(path)
            if self._usable(cached, path, start, end):
                return PublicBars(self._clip(cached, start, end), str(cached.attrs.get("source", "cache")))
        if self.offline:
            raise DataError(f"No cached bars for {symbol} (offline)")
        fetch_start = date(min(start.year, 2005), 1, 1)
        attempts: list[tuple[str, Callable[[str, str, date, date], pd.DataFrame]]] = (
            [("eastmoney", east_money_daily), ("tencent", tencent_daily), ("yahoo", yahoo_daily)]
            if market == "HK"
            else [("yahoo", yahoo_daily)]
        )
        errors: list[str] = []
        for name, fn in attempts:
            try:
                frame = fn(market, code, fetch_start, date.today())
            except DataError as exc:
                errors.append(str(exc))
                continue
            frame = self.store(symbol, frame, name, fetch_start)
            return PublicBars(self._clip(frame, start, end), name)
        if cached is not None and len(cached):
            # Every source refused; yesterday's copy beats no answer.
            log.warning("%s: using cached bars (%s)", symbol, "; ".join(errors))
            return PublicBars(self._clip(cached, start, end), str(cached.attrs.get("source", "cache")))
        raise DataError(f"{symbol}: " + "; ".join(errors))

    def store(self, symbol: str, frame: pd.DataFrame, source: str, fetched_from: date) -> pd.DataFrame:
        """Keep freshly fetched bars in the cache, marked with where and when they came from."""
        market, _ = parse_symbol(symbol)
        frame = self._drop_unfinished(frame, market)
        frame.attrs["source"] = source
        frame.attrs["fetched_from"] = fetched_from.isoformat()
        frame.attrs["fetched_on"] = date.today().isoformat()
        path = self._path(symbol)
        path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(path)
        return frame

    def seed(self, bundle: str, symbols: list[str], start: date, end: date) -> int:
        """Fill the cache for ``symbols`` from one published archive instead of a request per
        stock; anything still missing is fetched stock by stock as usual. Returns files added."""
        need = []
        for s in symbols:
            path = self._path(s)
            try:
                if path.exists() and self._usable(pd.read_parquet(path), path, start, end):
                    continue
            except (OSError, ValueError):
                pass
            need.append(s)
        if not need or self.offline:
            return 0
        try:
            content = _get(BUNDLE_URL.format(name=bundle), timeout=120, retries=1)
        except DataError as exc:
            log.warning("data bundle %s unavailable: %s", bundle, exc)
            return 0
        wanted = {self._path(s).name for s in need}
        added = 0
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(content), mode="r:gz") as tar:
            for member in tar.getmembers():
                name = Path(member.name).name
                if not member.isfile() or not _BUNDLE_MEMBER.match(name) or name not in wanted:
                    continue
                data = tar.extractfile(member)
                if data is None:
                    continue
                (self.cache_dir / name).write_bytes(data.read())
                added += 1
        return added

    def _usable(self, cached: pd.DataFrame, path: Path, start: date, end: date) -> bool:
        """Fresh enough, or a past period the copy already covers in full."""
        if not len(cached):
            return False
        fetched_from = cached.attrs.get("fetched_from")
        covers_start = (fetched_from is not None and date.fromisoformat(fetched_from) <= start) or (
            cached.index[0].date() <= start + timedelta(days=7)
        )
        if not covers_start:
            return False
        if self._fresh(path):
            return True
        on = cached.attrs.get("fetched_on")
        fetched_on = date.fromisoformat(on) if on else datetime.fromtimestamp(path.stat().st_mtime).date()
        # Bars up to a day before the fetch are final; later corporate actions only rescale ``adj``.
        return end < fetched_on

    @staticmethod
    def _drop_unfinished(frame: pd.DataFrame, market: str) -> pd.DataFrame:
        if frame.empty:
            return frame
        # Today's bar is unfinished until the close auction is done (HK 16:10, US 16:00).
        now = pd.Timestamp.now(tz=_TZ[market])
        if frame.index[-1].date() == now.date() and now.hour < 17:
            return frame.iloc[:-1]
        return frame

    @staticmethod
    def _clip(frame: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
        d = pd.DatetimeIndex(frame.index).date
        return frame[(d >= start) & (d <= end)]

    def instruments(self, symbols: list[str]) -> dict[str, Instrument]:
        from futu_algo.i18n import current

        info = self.info(symbols)
        out = {}
        for s in symbols:
            i = info.get(s)
            out[s] = Instrument(
                s,
                lot_size=i.lot_size if i else 1,
                name=i.name(current()) if i else "",
                security_type=i.security_type if i else "STOCK",
            )
        return out

    def _cached_json(self, name: str) -> dict[str, Any]:
        path = self.cache_dir / name
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_json(self, name: str, data: dict[str, Any]) -> None:
        path = self.cache_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def _hkex(self) -> dict[str, dict[str, Any]]:
        cached = self._cached_json("hkex.json")
        today = date.today().isoformat()
        if cached.get("_day") == today or self.offline:
            return {k: v for k, v in cached.items() if isinstance(v, dict)}
        try:
            fresh = hkex_securities()
        except Exception as exc:
            log.warning("HKEX securities list unavailable: %s", exc)
            return {k: v for k, v in cached.items() if isinstance(v, dict)}
        data: dict[str, Any] = {k: asdict(v) for k, v in fresh.items()}
        data["_day"] = today
        self._write_json("hkex.json", data)
        return {k: v for k, v in data.items() if isinstance(v, dict)}

    def has_listing(self) -> bool:
        """Whether HKEX's securities list is at hand, so a code missing from it is not listed."""
        return bool(self._hkex())

    def info(self, symbols: list[str]) -> dict[str, SecurityInfo]:
        """Board lots and names: HKEX's list first; Tencent adds simplified names and fills gaps."""
        out: dict[str, SecurityInfo] = {}
        hk = [s for s in symbols if parse_symbol(s)[0] == "HK"]
        if hk:
            table = self._hkex()
            extra = self._cached_json("tencent.json")
            today = date.today().isoformat()
            need = [s for s in hk if s not in extra or extra.get("_day") != today]
            if need and not self.offline:
                try:
                    fresh = tencent_info(need)
                except DataError as exc:
                    log.warning("Tencent quote unavailable: %s", exc)
                    fresh = {}
                if fresh:
                    for k, v in fresh.items():
                        extra[k] = asdict(v)
                    extra["_day"] = today
                    self._write_json("tencent.json", extra)
            for s in hk:
                base, tq = table.get(s), extra.get(s)
                if base:
                    info = SecurityInfo(**base)
                    if isinstance(tq, dict):
                        info = replace(info, name_hans=tq.get("name_hans", ""))
                    out[s] = info
                elif isinstance(tq, dict):
                    out[s] = SecurityInfo(**tq)
        for s in symbols:
            if parse_symbol(s)[0] == "US":
                out[s] = SecurityInfo(s, 1, parse_symbol(s)[1])
        return out
