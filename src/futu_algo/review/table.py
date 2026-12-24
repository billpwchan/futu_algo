"""The year's prices: weekly closes, splits, dividends, exchange rates and two index levels.

One file a year holds every US and Hong Kong stock, so fetching it says nothing about which ones
somebody owns. ``scripts/price_tables.py`` writes the files and describes their layout.
"""

from __future__ import annotations

import gzip
import json
import logging
import math
import os
import time
import zlib
from bisect import bisect_right
from collections.abc import Callable
from datetime import date
from pathlib import Path

import numpy as np

from futu_algo.data.public import _get, default_cache_dir
from futu_algo.errors import DataError
from futu_algo.i18n import LANGS, Lang
from futu_algo.review.ledger import ReviewError

log = logging.getLogger(__name__)

SITE = "https://billpwchan.github.io/futu_algo/data/"
STALE_AFTER = 20 * 3600.0
NAMES_FOR = 30 * 86400.0
NONE = -32768
FORMAT = 1
# The offshore yuan has no rate of its own in the table; the two differ by a few tenths of a percent.
_SAME_RATE = {"CNH": "CNY", "RMB": "CNY"}


class PriceTable:
    """One year's table. Prices are as traded; :meth:`split_factor` turns them into the shares of ``end``."""

    def __init__(self, blob: bytes) -> None:
        try:
            raw = gzip.decompress(blob)
            head, _, body = raw.partition(b"\n")
            h = json.loads(head)
            if h["v"] != FORMAT:
                raise ReviewError("table_format")
            self.year = int(h["year"])
            self.complete = bool(h["complete"])
            # Late dividends still come in during the first half of January.
            self.settled = bool(h.get("settled", self.complete and h.get("built", "9999") >= f"{self.year + 1}-01-15"))
            self.grid = [date.fromisoformat(d) for d in h["grid"]]
            # In a month's table, the grid days on which each market was open.
            self.sessions = {m: [date.fromisoformat(d) for d in days] for m, days in h.get("sessions", {}).items()}
            symbols = h["symbols"].split()
            n, g = len(symbols), len(self.grid)
            self._exact = None
            if h.get("exact"):
                self._exact = np.frombuffer(body, np.uint8, 4 * n * g).reshape(4, n * g).T.copy().view("<f4").reshape(n, g)
                body = b"\0" * (8 * n + 2 * n * g)
            self._first = np.frombuffer(body, "<f4", n, 0)
            self._last = np.frombuffer(body, "<f4", n, 4 * n)
            low = np.frombuffer(body, np.uint8, n * g, 8 * n).astype(np.uint16)
            high = np.frombuffer(body, np.uint8, n * g, 8 * n + n * g).astype(np.uint16)
            self._codes = (low | (high << 8)).astype(np.int16).reshape(n, g)
            self._scale = float(h["scale"])
            self._row = {s: i for i, s in enumerate(symbols)}
            self._splits = {s: [(date.fromisoformat(d), float(r)) for d, r in x] for s, x in h["splits"].items()}
            self._dividends = {s: [(date.fromisoformat(d), float(a)) for d, a in x] for s, x in h["dividends"].items()}
            self._spins = {s: [(date.fromisoformat(d), float(a)) for d, a in x] for s, x in h.get("spins", {}).items()}
            self._fx: dict[str, list[float]] = h["fx"]
            self._index = {s: ([date.fromisoformat(d) for d in x["days"]], x["level"]) for s, x in h["index"].items()}
            self.stale = {s: date.fromisoformat(d) for s, d in h.get("stale", {}).items()}
        except (OSError, EOFError, zlib.error, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ReviewError("table_bad") from exc
        self._closes: dict[str, list[float | None]] = {}

    @property
    def start(self) -> date:
        """The last day of the year before: holdings are compared from its close."""
        return self.grid[0]

    @property
    def end(self) -> date:
        return self.grid[-1]

    def __contains__(self, key: str) -> bool:
        return key in self._row

    @property
    def symbols(self) -> list[str]:
        return list(self._row)

    def closes(self, key: str) -> list[float | None]:
        """As-traded closes on the grid days, None before the first one; exact at both ends."""
        if key not in self._closes and self._exact is not None:
            self._closes[key] = [float(str(x)) if np.isfinite(x) else None for x in self._exact[self._row[key]]]
        if key not in self._closes:
            i = self._row[key]
            out: list[float | None] = []
            level: int | None = None
            for code in self._codes[i].tolist():
                level = None if code == NONE else code if level is None else level + code
                out.append(None if level is None else math.exp(level / self._scale))
            for at, exact in ((0, self._first[i]), (-1, self._last[i])):
                if out[at] is not None and np.isfinite(exact):
                    # 95.35 is stored as 95.3499985: the shortest decimal is the price that was quoted.
                    out[at] = float(str(np.float32(exact)))
            self._closes[key] = out
        return self._closes[key]

    def split_factor(self, key: str, day: date) -> float:
        """Shares at ``end`` for one share held on ``day``; on the split date it is a new share already."""
        return math.prod(r for d, r in self._splits.get(key, ()) if day < d <= self.end)

    def dividends(self, key: str) -> list[tuple[date, float]]:
        """Ex-dates and amounts per share of ``end``, before tax."""
        return self._income(self._dividends, key)

    def spins(self, key: str) -> list[tuple[date, float]]:
        """Days and values per share of ``end`` of the shares in other companies handed out."""
        return self._income(self._spins, key)

    def splits(self, key: str) -> list[tuple[date, float]]:
        """Split days, and the new shares for one old one."""
        return [x for x in self._splits.get(key, ()) if self.start < x[0] <= self.end]

    def paid(self, key: str) -> list[tuple[date, float]]:
        """Ex-dates and amounts per share of that day, before tax."""
        return [x for x in self._dividends.get(key, ()) if self.start < x[0] <= self.end]

    def handed(self, key: str) -> list[tuple[date, float]]:
        """Days and values, per share of that day, of the shares in other companies handed out."""
        return [x for x in self._spins.get(key, ()) if self.start < x[0] <= self.end]

    def _income(self, paid: dict[str, list[tuple[date, float]]], key: str) -> list[tuple[date, float]]:
        return [(d, a / self.split_factor(key, d)) for d, a in paid.get(key, ()) if self.start < d <= self.end]

    def closes_around(self, key: str, day: date) -> list[float]:
        """Closes per share of ``end``: the one nearest to ``day`` first, then those a grid day either
        side of it, where there are any."""
        closes = {i: c / self.split_factor(key, self.grid[i]) for i, c in enumerate(self.closes(key)) if c is not None}
        if not closes:
            return []
        at = min(closes, key=lambda i: abs((self.grid[i] - day).days))
        return [closes[i] for i in (at, at - 1, at + 1) if i in closes]

    def close_near(self, key: str, day: date) -> float | None:
        """The close on the nearest grid day that has one, per share of ``end``."""
        return next(iter(self.closes_around(key, day)), None)

    def traded_near(self, key: str, day: date) -> float | None:
        """The close as traded on the grid day nearest to ``day``."""
        return self.closes(key)[self._nearest(day)]

    def _nearest(self, day: date) -> int:
        return min(range(len(self.grid)), key=lambda i: abs((self.grid[i] - day).days))

    def fx(self, ccy: str, day: date) -> float | None:
        """Units of ``ccy`` per US dollar on the grid day nearest to ``day``."""
        if ccy == "USD":
            return 1.0
        rates = self._fx.get(_SAME_RATE.get(ccy, ccy))
        known = [i for i, r in enumerate(rates or ()) if r > 0]
        if not rates or not known:
            return None
        return float(rates[min(known, key=lambda i: abs((self.grid[i] - day).days))])

    def rate(self, ccy: str, base: str, day: date) -> float | None:
        """What one unit of ``ccy`` is worth in ``base``."""
        if ccy == base:
            return 1.0
        a, b = self.fx(ccy, day), self.fx(base, day)
        return None if a is None or b is None else b / a

    def level(self, index: str, day: date) -> float | None:
        """Total-return level of an index fund at the last close on or before ``day``."""
        if index not in self._index:
            return None
        days, levels = self._index[index]
        i = bisect_right(days, day)
        return float(levels[i - 1]) if i else None


class PriceTables:
    """Tables by year, from a folder or from the project's site through the package's cache."""

    def __init__(self, folder: Path | None = None, *, offline: bool = False, cache: Path | None = None,
                 stale_after: float = STALE_AFTER, fetch: Callable[[str], bytes] | None = None) -> None:
        self.folder = folder
        self.offline = offline
        self.stale_after = stale_after
        self.cache = cache or default_cache_dir() / "prices"
        self._fetch = fetch or (lambda url: _get(url, timeout=60.0))

    def load(self, year: int) -> PriceTable:
        return self._load(f"prices-{year}.bin", year)

    def month(self, year: int, month: int) -> PriceTable:
        """Every close of one month, as traded."""
        return self._load(f"closes-{year}-{month:02d}.bin", year)

    def _load(self, name: str, year: int) -> PriceTable:
        if self.folder is not None:
            path = self.folder / name
            if not path.is_file():
                raise ReviewError("table_folder", file=name, folder=str(self.folder))
            return PriceTable(path.read_bytes())
        path = self.cache / name
        kept = self._kept(path)
        if kept is not None and (self.offline or kept.settled or time.time() - path.stat().st_mtime < self.stale_after):
            return kept
        if self.offline:
            raise ReviewError("table_offline", year=year)
        try:
            blob = self._fetch(SITE + name)
            table = PriceTable(blob)
        except (DataError, ReviewError) as exc:
            if kept is not None:
                log.warning("%s: using the cached copy (%s)", name, exc)
                return kept
            if "HTTP Error 404" in str(exc):
                raise ReviewError("table_none", year=year) from exc
            raise ReviewError("table_fetch", year=year, detail=str(exc)) from exc
        self._keep(path, blob)
        return table

    def hk_names(self, lang: Lang) -> dict[str, str]:
        """Short names of all Hong Kong stocks, for statements that print only codes; empty when
        they cannot be had."""
        path = (self.folder or self.cache) / "names-hk.json"
        blob = path.read_bytes() if path.is_file() else None
        old = blob is None or time.time() - path.stat().st_mtime > NAMES_FOR
        try:
            if old and self.folder is None and not self.offline:
                try:
                    fresh = self._fetch(SITE + path.name)
                    json.loads(fresh)
                    self._keep(path, fresh)
                    blob = fresh
                except (DataError, ValueError) as exc:
                    log.info("names-hk.json: %s", exc)
            return {f"{code}.HK": names[LANGS.index(lang)] for code, names in json.loads(blob or b"{}").items()}
        except (ValueError, AttributeError, LookupError, TypeError):
            return {}

    @staticmethod
    def _keep(path: Path, blob: bytes) -> None:
        # Written beside the target first, so that an interrupted run never leaves half a file.
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(f".{os.getpid()}.part")
        part.write_bytes(blob)
        part.replace(path)

    @staticmethod
    def _kept(path: Path) -> PriceTable | None:
        if not path.is_file():
            return None
        try:
            return PriceTable(path.read_bytes())
        except ReviewError:
            return None
