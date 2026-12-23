"""The book: every trade somebody, or some agent, wanted to make, and what became of it.

It is a CSV with the columns ``futu-algo review`` and the site read, so the whole book can also be
dropped there. An idea is scored the way the review scores a trade: what it added against leaving
things as they were, dividends, splits and fees included.
"""

from __future__ import annotations

import csv
import math
import os
import re
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from futu_algo.errors import FutuAlgoError
from futu_algo.i18n import t
from futu_algo.nothing.odds import WEEKS, Odds, odds
from futu_algo.review.engine import FAR, WITHHOLDING
from futu_algo.review.fees import counter_currency, hk_fees, us_fee
from futu_algo.review.ledger import ReviewError, Security, Side
from futu_algo.review.readers import security, side_of
from futu_algo.review.table import PriceTable

Load = Callable[[int], PriceTable]
COLUMNS = ("date", "side", "symbol", "quantity", "price", "fee", "currency", "by", "note")
ME = "me"
_FILLER = {"share", "shares", "of", "股"}
# Close enough to the clocks of the exchanges: with summer time the day turns an hour late, at one in the morning.
_CLOCK = {"US": timedelta(hours=-5), "HK": timedelta(hours=8)}


class NothingError(FutuAlgoError):
    def __init__(self, code: str, **kw: object) -> None:
        super().__init__(t(f"nothing.err.{code}", None, **kw))
        self.code = code


@dataclass(frozen=True)
class Idea:
    # The day whose close ``price`` is, or on which somebody named it: what happens after it counts.
    day: date
    side: Side
    key: str
    qty: float
    price: float
    fee: float
    ccy: str
    by: str = ME
    note: str = ""

    @property
    def value(self) -> float:
        return self.qty * self.price


@dataclass(frozen=True)
class Answer:
    """What Do Nothing has to say about one idea. The advice never changes."""

    idea: Idea
    number: int
    book: Path
    priced: date
    moved: float | None
    odds: Odds | None
    # Whether the price is the last close, or one that was named.
    at_close: bool
    advice: str = "do nothing"

    def to_dict(self) -> dict[str, Any]:
        i, o = self.idea, self.odds
        return {
            "advice": self.advice, "number": self.number, "book": str(self.book),
            "idea": {**vars(i), "day": i.day.isoformat(), "side": "buy" if i.side > 0 else "sell", "value": i.value},
            "at_close": self.at_close, "price_of": self.priced.isoformat(), "moved": self.moved,
            "next_13_weeks": o and vars(o),
        }


@dataclass(frozen=True)
class Scored:
    idea: Idea
    # What doing it would have added by ``Score.end``, in the base currency.
    score: float
    price: float


@dataclass(frozen=True)
class Score:
    base: str
    end: date
    rows: list[Scored]
    unpriced: list[str] = field(default_factory=list)
    # Not traded for a while, so counted at an old price.
    stale: list[str] = field(default_factory=list)

    @property
    def total(self) -> float:
        return math.fsum(r.score for r in self.rows)

    def by(self) -> dict[str, list[Scored]]:
        out: dict[str, list[Scored]] = {}
        for r in self.rows:
            out.setdefault(r.idea.by, []).append(r)
        return dict(sorted(out.items(), key=lambda x: -len(x[1])))

    def to_dict(self) -> dict[str, Any]:
        return {
            "base": self.base, "end": self.end.isoformat(), "ideas": len(self.rows), "total": self.total,
            "ahead": "ideas" if self.total > 0 else "do nothing",
            "by": {k: {"ideas": len(v), "right": sum(r.score > 0 for r in v), "total": math.fsum(r.score for r in v)}
                   for k, v in self.by().items()},
            "rows": [{**vars(r.idea), "day": r.idea.day.isoformat(), "side": "buy" if r.idea.side > 0 else "sell",
                      "now": r.price, "score": r.score} for r in self.rows],
            "unpriced": self.unpriced, "stale": self.stale,
        }


# --------------------------------------------------------------------------- prices


class _Prices:
    """The tables from one year to now, as one."""

    def __init__(self, load: Load, first: int, today: date) -> None:
        self.tables: list[PriceTable] = []
        for year in range(first, today.year + 1):
            try:
                self.tables.append(load(year))
            except ReviewError as exc:
                # A new year has no table until its first close.
                if exc.code != "table_none" or year < today.year:
                    raise
        if not self.tables:
            self.tables.append(load(first - 1))

    @property
    def last(self) -> PriceTable:
        return self.tables[-1]

    def now(self, sec: Security, day: date) -> float | None:
        """What one share held since the close of ``day`` has become: price and income after tax."""
        keep = 1 - WITHHOLDING.get(sec.market or "", 0.0)
        shares, income, price = 1.0, 0.0, None
        for table in self.tables:
            if (table.year < day.year and table is not self.last) or sec.key not in table:
                continue
            start = max(day, table.start)
            held = shares * table.split_factor(sec.key, start)
            income += held * sum(a * keep for d, a in table.dividends(sec.key) if d > start)
            income += held * sum(a for d, a in table.spins(sec.key) if d > start)
            shares, price = held, table.closes(sec.key)[-1]
        return None if price is None else shares * price + income

    def moved(self, key: str) -> float | None:
        """The total return of the last thirteen weeks."""
        since = self.last.end - timedelta(weeks=WEEKS)
        table = next((x for x in self.tables if x.start <= since <= x.end), None)
        if table is None or key not in table or key in self.last.stale:
            return None
        day = min(table.grid, key=lambda d: abs((d - since).days))
        then = table.traded_near(key, day)
        now = self.now(Security(key, None, key), day)
        return None if not then or now is None else now / then - 1


# --------------------------------------------------------------------------- asking


def default_book() -> Path:
    return Path(os.environ.get("DO_NOTHING_BOOK") or Path.home() / ".do-nothing.csv")


def _number(text: str) -> float | None:
    s = text.removesuffix("股")
    x = float(s.replace(",", "")) if _FIGURE.fullmatch(s) else 0.0
    return x if math.isfinite(x) and x > 0 else None


# 1,500 is a thousand and a half; 1,5 could be either, so it is neither.
_FIGURE = re.compile(r"(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d*)?|\.\d+", re.ASCII)
_MONEY = re.compile(r"(?:US|HK)?\$(?=[\d.])", re.I)


def parse(words: Iterable[str]) -> tuple[Side, float, Security, float | None]:
    """``sell 100 NVDA``, ``buy 0700.HK 200 at 610``: in any order, the price after ``at`` or ``@``."""
    text = re.sub(r"@\s*", " at ", " ".join(words))
    price: float | None = None
    if m := re.search(r"\s(?:at|价|價|价格|價格)\s+(\S+)", text):
        price = _number(_MONEY.sub("", m[1]))
        if price is None:
            raise NothingError("price", text=m[1])
        text = text[:m.start()] + " " + text[m.end():]
    rest = [w for w in text.split() if w.lower() not in _FILLER]
    side = next((s for w in rest if (s := side_of(w)) and not w.isupper()), None) or next(
        (s for w in rest if (s := side_of(w))), None)
    if side is None:
        raise NothingError("form")
    word = next(w for w in rest if side_of(w) == side)
    rest.remove(word)
    if any(_MONEY.match(w) for w in rest):
        raise NothingError("money")
    # 00700 is a stock and 700 is a number of shares.
    codes = [w for w in rest if _number(w) is None or re.fullmatch(r"0\d{3,4}", w)]
    counts = [n for w in rest if w not in codes and (n := _number(w)) is not None]
    if len(codes) != 1 or len(counts) != 1:
        raise NothingError("form")
    sec = security(codes[0])
    if sec is None or sec.option is not None or sec.market is None:
        raise NothingError("symbol", symbol=codes[0])
    return side, counts[0], sec, price


def fee_of(side: Side, qty: float, price: float, sec: Security, ccy: str, day: date, table: PriceTable) -> float:
    if sec.market != "HK":
        return us_fee(side, qty, qty * price, day, sec.code)
    to_hkd = table.rate(ccy, "HKD", day) or 1.0
    return hk_fees(qty * price * to_hkd, day, sec.code).total / to_hkd


def ask(words: Iterable[str], load: Load, *, by: str = ME, note: str = "", book: Path | None = None,
        today: date | None = None) -> Answer:
    """Answer an idea and write it down."""
    side, qty, sec, price = parse(words)
    today = today or (datetime.now(UTC) + _CLOCK[sec.market or "US"]).date()
    book = book or default_book()
    prices = _Prices(load, (today - timedelta(weeks=WEEKS + 3)).year, today)
    table = prices.last
    close = table.closes(sec.key)[-1] if sec.key in table else None
    if close is None:
        raise NothingError("symbol", symbol=sec.code)
    if price is not None and not 1 / FAR < price / close < FAR:
        raise NothingError("far", symbol=sec.code, price=f"{price:g}", close=f"{close:g}", day=table.end)
    if price is None and sec.key in table.stale:
        raise NothingError("stale", symbol=sec.code, day=table.stale[sec.key])
    at_close = price is None
    # A split or a dividend between that close and today is still to come for whoever takes its price.
    day, price = (table.end, close) if price is None else (today, price)
    ccy = counter_currency(sec.code) if sec.market == "HK" else "USD"
    fee = round(fee_of(side, qty, price, sec, ccy, day, table), 2)
    idea = Idea(day, side, sec.key, qty, price, fee, ccy, by.strip() or ME, " ".join(note.split()))
    moved = prices.moved(sec.key)
    number = _write(book, idea)
    return Answer(idea, number, book, table.end, moved, None if moved is None else odds(sec.market or "", sec.code, moved),
                  at_close)


def _write(path: Path, idea: Idea) -> int:
    before = len(_rows(path)) if path.exists() else 0
    path.parent.mkdir(parents=True, exist_ok=True)
    # An editor may have left the last line open.
    cut = path.exists() and not path.read_bytes().endswith((b"\n", b"\r")) and path.stat().st_size > 0
    with path.open("a", encoding="utf-8", newline="") as f:
        out = csv.writer(f)
        if cut:
            f.write("\r\n")
        if f.tell() == 0:
            out.writerow(COLUMNS)
        out.writerow([idea.day.isoformat(), "buy" if idea.side > 0 else "sell", idea.key, f"{idea.qty:.15g}",
                      f"{idea.price:.10g}", f"{idea.fee:.2f}", idea.ccy, idea.by, idea.note])
    return before + 1


# --------------------------------------------------------------------------- keeping score


def read_book(path: Path) -> list[Idea]:
    ideas = _rows(path) if path.exists() else []
    if not ideas:
        raise NothingError("empty", book=str(path))
    return ideas


def _rows(path: Path) -> list[Idea]:
    out = []
    with path.open(encoding="utf-8-sig", newline="") as f:
        for n, row in enumerate(csv.DictReader(f), 2):
            try:
                side = side_of(row["side"])
                if side is None:
                    raise ValueError(row["side"])
                out.append(Idea(date.fromisoformat(row["date"]), side, row["symbol"], float(row["quantity"]),
                                float(row["price"]), float(row["fee"] or 0), row["currency"],
                                row.get("by") or ME, row.get("note") or ""))
            except (KeyError, TypeError, ValueError) as exc:
                raise NothingError("row", line=n, book=str(path)) from exc
    return out


def score(ideas: list[Idea], load: Load, *, base: str | None = None, today: date | None = None) -> Score:
    if not ideas:
        raise NothingError("empty", book=str(default_book()))
    today = today or date.today()
    prices = _Prices(load, min(i.day for i in ideas).year, today)
    base = base or Counter(i.ccy for i in ideas).most_common(1)[0][0]
    end, rows, unpriced, stale = prices.last.end, [], [], []
    for i in ideas:
        sec = security(i.key)
        now = None if sec is None else prices.now(sec, i.day)
        if now is not None and i.day > end:
            now = i.price  # No close since: the price written down is the newest there is.
        rate = prices.last.rate(i.ccy, base, end)
        if now is None or rate is None:
            unpriced.append(i.key)
            continue
        rows.append(Scored(i, (i.side * i.qty * (now - i.price) - i.fee) * rate, now))
        if sec is not None and sec.key in prices.last.stale:
            stale.append(i.key)
    return Score(base, end, rows, list(dict.fromkeys(unpriced)), list(dict.fromkeys(stale)))
