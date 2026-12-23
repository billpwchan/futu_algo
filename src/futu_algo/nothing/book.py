"""The book: every trade somebody, or some agent, wanted to make, and what became of it.

It is a CSV with the columns ``futu-algo review`` and the site read, so the whole book can also be
dropped there. An idea is scored the way the review scores a trade: what it added against leaving
things as they were, dividends, splits and fees included.

It counts from the first close after it was asked about, whatever price it was had at. So nobody is
given a price from before the news, or a limit order that never filled.
"""

from __future__ import annotations

import csv
import hashlib
import math
import os
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any

from futu_algo.errors import FutuAlgoError
from futu_algo.i18n import t
from futu_algo.nothing import luck
from futu_algo.nothing.odds import WEEKS, Odds, odds
from futu_algo.review.engine import FAR, WITHHOLDING
from futu_algo.review.fees import counter_currency, hk_fees, us_fee
from futu_algo.review.ledger import ReviewError, Security, Side
from futu_algo.review.readers import read, security, side_of
from futu_algo.review.table import PriceTable

Load = Callable[[int], PriceTable]
Daily = Callable[[int, int], PriceTable]
COLUMNS = ("date", "side", "symbol", "quantity", "price", "fee", "currency", "by", "note", "asked", "seal")
ME = "me"
# Every idea is also read these many weeks after it was had, however long ago that is.
LATER = (1, 4, 13, 26)
# A price that moves more than this in a week is more often a split that went unreported.
JUMP = 5.0
_FILLER = {"share", "shares", "of", "股"}
_SHORT = {"short", "做空", "卖空", "賣空", "沽空"}
# When the closing price is set. The few half days close earlier.
_CLOSES = {"US": 16, "HK": 16}


class NothingError(FutuAlgoError):
    def __init__(self, code: str, **kw: object) -> None:
        super().__init__(t(f"nothing.err.{code}", None, **kw))
        self.code = code


@dataclass(frozen=True)
class Idea:
    # The first day whose close it can count from: the day it was had on, or the next when that one had closed.
    day: date
    side: Side
    key: str
    qty: float
    # In the book the last close, or the price that was named. In a score the close it counts from.
    price: float
    fee: float
    ccy: str
    by: str = ME
    note: str = ""
    # A trade that was made, at that price and on that day.
    done: bool = False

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
    # Sold without owning it.
    short: bool = False
    advice: str = "do nothing"

    def to_dict(self) -> dict[str, Any]:
        i, o = self.idea, self.odds
        return {
            "advice": self.advice, "number": self.number, "book": str(self.book),
            "idea": {**vars(i), "day": i.day.isoformat(), "side": "buy" if i.side > 0 else "sell", "value": i.value},
            "price_of": self.priced.isoformat(), "moved": self.moved,
            "next_13_weeks": o and vars(o),
        }


@dataclass(frozen=True)
class Scored:
    idea: Idea
    # What doing it would have added by ``Score.end``, in the base currency.
    score: float
    price: float
    # The same money in the index fund instead: the market's part of the score. None without an index level.
    market: float | None = None
    # The idea's value and its fee, in the base currency.
    money: float = 0.0
    fee: float = 0.0
    # In shares of ``Score.end``, splits counted.
    shares: float = 0.0
    # How far it was ahead of the index fund after each of ``LATER`` weeks, as a share of the money, before fees.
    # A sale is ahead when the stock did worse than the index.
    later: dict[int, float] = field(default_factory=dict)

    @property
    def pick(self) -> float | None:
        """What is left for having picked this stock, after the fee."""
        return None if self.market is None else self.score - self.market


@dataclass(frozen=True)
class Score:
    base: str
    end: date
    rows: list[Scored]
    unpriced: list[str] = field(default_factory=list)
    # Not traded for a while, so counted at an old price.
    stale: list[str] = field(default_factory=list)
    # Moved over fivefold within a week, which is more often a split nobody told us about than a price.
    jumped: list[str] = field(default_factory=list)
    # Had since the last close, so there is nothing to score yet.
    waiting: int = 0
    # Lines of the book that are not as they were written.
    edited: list[int] = field(default_factory=list)
    # For each name, and for ":buys" and ":sells", how often a dart does at least as well; None when it is too early.
    darts: dict[str, float | None] = field(default_factory=dict)

    @property
    def total(self) -> float:
        return math.fsum(r.score for r in self.rows)

    def by(self) -> dict[str, list[Scored]]:
        out: dict[str, list[Scored]] = {}
        for r in self.rows:
            out.setdefault(r.idea.by, []).append(r)
        return dict(sorted(out.items(), key=lambda x: -len(x[1])))

    def sides(self) -> dict[str, list[Scored]]:
        """The buys and the sells, when all the ideas are one's and there are both: they are different skills."""
        out = {"buys": [r for r in self.rows if r.idea.side > 0], "sells": [r for r in self.rows if r.idea.side < 0]}
        return out if len(self.by()) == 1 and all(out.values()) else {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "base": self.base, "end": self.end.isoformat(), "ideas": len(self.rows), "total": self.total,
            "ahead": "ideas" if self.total > 0 else "do nothing",
            "by": {k: self._group(k, v) for k, v in self.by().items()},
            "sides": {k: self._group(f":{k}", v) for k, v in self.sides().items()},
            "rows": [{**vars(r.idea), "day": r.idea.day.isoformat(), "side": "buy" if r.idea.side > 0 else "sell",
                      "now": r.price, "score": r.score, "market": r.market, "pick": r.pick, "later": r.later} for r in self.rows],
            "unpriced": self.unpriced, "stale": self.stale, "jumped": self.jumped,
            "waiting": self.waiting, "edited_lines": self.edited,
        }

    def _group(self, name: str, rows: list[Scored]) -> dict[str, Any]:
        return {
            "ideas": len(rows), "right": sum(r.score > 0 for r in rows), "total": math.fsum(r.score for r in rows),
            "market": total([r.market for r in rows]), "pick": total([r.pick for r in rows]), "dart": self.darts.get(name),
            "later": {w: {"ideas": n, "mean": m} for w, (n, m) in later(rows).items()},
        }


def later(rows: Sequence[Scored]) -> dict[int, tuple[int, float]]:
    """How many ideas are that old, and how far the average one was ahead of the index then."""
    out = {}
    for w in LATER:
        known = [r.later[w] for r in rows if w in r.later]
        if known:
            out[w] = len(known), math.fsum(known) / len(known)
    return out


def total(parts: Sequence[float | None]) -> float | None:
    known = [x for x in parts if x is not None]
    return math.fsum(known) if len(known) == len(parts) else None


# --------------------------------------------------------------------------- prices


class _Prices:
    """The tables from one year to now, as one."""

    def __init__(self, load: Load, first: int, today: date, before: bool = False, daily: Daily | None = None) -> None:
        self.daily = daily
        self.tables: list[PriceTable] = []
        if before:
            # How much the stocks swung before the first ideas; without it the darts are matched on less.
            with suppress(ReviewError):
                self.tables.append(load(first - 1))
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

    def now(self, sec: Security, day: date, until: date | None = None) -> float | None:
        """What one share held since the close of ``day`` has become by ``until``, a day of the grid, or by the
        last close: price and income after tax."""
        keep = 1 - WITHHOLDING.get(sec.market or "", 0.0)
        shares, income, price = 1.0, 0.0, None
        for table in self.tables:
            if (table.year < day.year and table is not self.last) or sec.key not in table:
                continue
            if until and table.start >= until:
                break
            start, stop = max(day, table.start), min(until or table.end, table.end)
            held = shares * table.split_factor(sec.key, start)
            income += held * sum(a * keep for d, a in table.dividends(sec.key) if start < d <= stop)
            income += held * sum(a for d, a in table.spins(sec.key) if start < d <= stop)
            shares = held
            if stop == table.end:
                price = table.closes(sec.key)[-1]
            else:
                # Per share of the table's end, as ``held`` counts them.
                close = table.closes(sec.key)[table.grid.index(stop)]
                price = None if close is None else close / table.split_factor(sec.key, stop)
        return None if price is None else shares * price + income

    def split(self, sec: Security, day: date) -> float:
        """How many shares of today one share of ``day`` has become."""
        return math.prod(t.split_factor(sec.key, max(day, t.start)) for t in self.tables
                         if sec.key in t and (t.year >= day.year or t is self.last))

    def first_close(self, sec: Security, day: date) -> tuple[date, float] | None:
        """The first close on or after ``day``. Without the closes of that month, the next one the tables have."""
        month, end = (day.year, day.month), self.last.end
        while self.daily is not None and month <= (end.year, end.month):
            try:
                table = self.daily(*month)
            except ReviewError:
                break
            for d in table.sessions.get(sec.market or "", ()):
                if day <= d <= end and sec.key in table and (close := table.closes(sec.key)[table.grid.index(d)]):
                    return d, close
            month = (month[0] + month[1] // 12, month[1] % 12 + 1)
        for table in self.tables:
            for d, close in zip(table.grid, table.closes(sec.key) if sec.key in table else (), strict=False):
                if d >= day and close is not None:
                    return d, close
        return None

    def jumped(self, sec: Security, day: date) -> bool:
        for table in self.tables:
            closes = table.closes(sec.key) if sec.key in table and table.end > day else ()
            held = [c / table.split_factor(sec.key, d) for d, c in zip(table.grid, closes, strict=False) if c and d >= day]
            if any(max(a, b) > JUMP * min(a, b) for a, b in pairwise(held)):
                return True
        return False

    def after(self, day: date, weeks: int) -> date | None:
        """The day of the grid nearest to ``weeks`` after ``day``; None while it is still to come."""
        want = day + timedelta(weeks=weeks)
        grid = [d for t in self.tables for d in t.grid]
        return None if want > self.last.end else min(grid, key=lambda d: abs((d - want).days))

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


def counts_from(now: datetime, market: str) -> date:
    """The first weekday that closes after ``now`` in ``market``."""
    if market == "HK":
        hours = 8
    else:
        # New York is an hour ahead from the second Sunday of March to the first of November.
        march, november = date(now.year, 3, 8), date(now.year, 11, 1)
        a, b = (d + timedelta(days=6 - d.weekday()) for d in (march, november))
        hours = -4 if a <= (now - timedelta(hours=7)).date() < b else -5
    there = now + timedelta(hours=hours)
    day = there.date() + timedelta(days=there.hour >= _CLOSES[market])
    return day + timedelta(days=max(0, 7 - day.weekday()) if day.weekday() > 4 else 0)


def ask(words: Iterable[str], load: Load, *, by: str = ME, note: str = "", book: Path | None = None,
        now: datetime | None = None) -> Answer:
    """Answer an idea and write it down."""
    words = [w for word in words for w in word.split()]
    side, qty, sec, price = parse(words)
    now = now or datetime.now(UTC)
    today = counts_from(now, sec.market or "US")
    book = book or default_book()
    prices = _Prices(load, (today - timedelta(weeks=WEEKS + 3)).year, today)
    table = prices.last
    close = table.closes(sec.key)[-1] if sec.key in table else None
    if close is None:
        raise NothingError("symbol", symbol=sec.code)
    if price is not None and not 1 / FAR < price / close < FAR:
        raise NothingError("far", symbol=sec.code, price=f"{price:g}", close=f"{close:g}", day=table.end)
    if sec.key in table.stale:
        raise NothingError("stale", symbol=sec.code, day=table.stale[sec.key])
    price = close if price is None else price
    ccy = counter_currency(sec.code) if sec.market == "HK" else "USD"
    fee = round(fee_of(side, qty, price, sec, ccy, today, table), 2)
    idea = Idea(today, side, sec.key, qty, price, fee, ccy, by.strip() or ME, " ".join(note.split()))
    moved = prices.moved(sec.key)
    number = _write(book, idea, now)
    return Answer(idea, number, book, table.end, moved, None if moved is None else odds(sec.market or "", sec.code, moved),
                  any(w.lower() in _SHORT for w in words))


def _write(path: Path, idea: Idea, now: datetime) -> int:
    before = len(_rows(path)) if path.exists() else 0
    path.parent.mkdir(parents=True, exist_ok=True)
    head, rows = _cells(path)
    row = dict(zip(COLUMNS, (
        idea.day.isoformat(), "buy" if idea.side > 0 else "sell", idea.key, f"{idea.qty:.15g}", f"{idea.price:.10g}",
        f"{idea.fee:.2f}", idea.ccy, idea.by, idea.note, now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")), strict=False))
    row["seal"] = _seal(next((r["seal"] for r in reversed(rows) if r.get("seal")), ""), row)
    if head != (full := [*head, *(c for c in COLUMNS if c not in head)]):
        # A new book, or one from before these columns.
        part = path.with_suffix(".part")
        with part.open("w", encoding="utf-8", newline="") as f:
            old = csv.DictWriter(f, full, restval="", extrasaction="ignore")
            old.writeheader()
            old.writerows(rows)
        part.replace(path)
    # An editor may have left the last line open.
    cut = not path.read_bytes().endswith((b"\n", b"\r"))
    with path.open("a", encoding="utf-8", newline="") as f:
        if cut:
            f.write("\r\n")
        csv.DictWriter(f, full, restval="").writerow(row)
    return before + 1


def _cells(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    if not path.exists():
        return [], []
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, restval="")
        return list(reader.fieldnames or ()), list(reader)


def _seal(before: str, row: Mapping[str, str]) -> str:
    """A line's own words and the seal of the line before it, in twelve letters."""
    return hashlib.sha256("\x1f".join([before, *(row.get(c) or "" for c in COLUMNS[:-1])]).encode()).hexdigest()[:12]


def edited(path: Path) -> list[int]:
    """The lines that are not as they were written, or that follow one that was taken out. It catches a
    change, not a forger: whoever can write the file can seal it again."""
    out, before = [], ""
    for n, row in enumerate(_cells(path)[1], 2):
        seal = row.get("seal") or ""
        if (seal or before) and seal != _seal(before, row):
            out.append(n)
        before = seal or before
    return out


# --------------------------------------------------------------------------- keeping score


def read_book(path: Path) -> list[Idea]:
    ideas = _rows(path) if path.exists() else []
    if not ideas:
        raise NothingError("empty", book=str(path))
    return ideas


def read_file(path: Path, by: str | None = None) -> list[Idea]:
    """The ideas in a book, or the trades in a broker's file or a bot's log, under the file's name."""
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise NothingError("file", file=str(path)) from exc
    head = data[:2000].decode("utf-8-sig", "replace").partition("\n")[0].strip().split(",")
    if {"by", "fee", *COLUMNS[:5]} <= set(head):
        return read_book(path)
    trades = [x for x in read(data).trades if x.security.option is None and x.mult == 1]
    if not trades:
        raise NothingError("file", file=str(path))
    return [Idea(x.day, x.side, x.key, x.qty, x.price, x.fee or 0.0, x.ccy, by or path.stem, done=True) for x in trades]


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


def _later(i: Idea, sec: Security | None, prices: _Prices) -> dict[int, float]:
    out: dict[int, float] = {}
    for w in LATER if sec is not None and sec.market else ():
        assert sec is not None and sec.market
        day = prices.after(i.day, w)
        if day is None or day <= i.day:
            continue
        then, index = prices.now(sec, i.day, day), luck.index_growth(prices.tables, sec.market, i.day, day)
        if then is not None and index is not None:
            out[w] = i.side * (then / i.price - index)
    return out


def _over(ideas: Sequence[Idea]) -> dict[tuple[str, str], float]:
    """The last price of every stock that a log bought and sold again in full."""
    held: defaultdict[tuple[str, str], float] = defaultdict(float)
    last: dict[tuple[str, str], float] = {}
    for i in sorted((i for i in ideas if i.done), key=lambda i: i.day):
        held[i.by, i.key] += i.side * i.qty
        last[i.by, i.key] = i.price
    return {k: p for k, p in last.items() if abs(held[k]) < 1e-6}


def score(ideas: list[Idea], load: Load, *, daily: Daily | None = None, base: str | None = None,
          today: date | None = None) -> Score:
    if not ideas:
        raise NothingError("empty", book=str(default_book()))
    today = today or date.today()
    prices = _Prices(load, min(i.day for i in ideas).year, today, before=True, daily=daily)
    base = base or Counter(i.ccy for i in ideas).most_common(1)[0][0]
    end, waiting = prices.last.end, 0
    rows: list[Scored] = []
    unpriced: list[str] = []
    stale: list[str] = []
    jumped: list[str] = []
    over = _over(ideas)
    index: dict[int, float] = {}
    for i in ideas:
        sec = security(i.key)
        if i.day > end and sec is not None and sec.key in prices.last:
            waiting += 1
            continue
        first = (i.day, i.price) if i.done else None if sec is None else prices.first_close(sec, i.day)
        now = None
        if sec is not None and first is not None:
            i = replace(i, day=first[0], price=first[1])
            now = prices.now(sec, i.day)
        # Out of it again by its own log: a stock that has since left the market still counts, at the prices it traded.
        gone = sec is None or sec.key not in prices.last
        if gone and (i.by, i.key) in over:
            now = over[i.by, i.key]
        rate = prices.last.rate(i.ccy, base, end)
        if now is None or rate is None:
            unpriced.append(i.key)
            continue
        money = i.value * rate
        grown = luck.index_growth(prices.tables, sec.market, i.day) if sec is not None and sec.market else None
        if grown is not None:
            index[len(rows)] = 1 / grown
        rows.append(Scored(i, (i.side * i.qty * (now - i.price) - i.fee) * rate, now, None, money, i.fee * rate,
                           i.qty * (prices.split(sec, i.day) if sec is not None else 1.0),
                           _later(i, sec, prices)))
        if (i.by, i.key) in over:
            continue
        if sec is not None and (gone or sec.key in prices.last.stale):
            stale.append(i.key)
        if sec is not None and prices.jumped(sec, i.day):
            jumped.append(i.key)
    swaps: defaultdict[tuple[str, str], luck.Swap] = defaultdict(luck.Swap)
    for n in sorted(index, key=lambda n: rows[n].idea.day):
        r = rows[n]
        rows[n] = replace(r, market=swaps[r.idea.by, r.idea.key].gain(r.idea.side, r.shares, r.money, index[n], 1.0))
    result = Score(base, end, rows, list(dict.fromkeys(unpriced)), list(dict.fromkeys(stale)), list(dict.fromkeys(jumped)),
                   waiting)
    groups = result.by() | {f":{k}": v for k, v in result.sides().items()}
    return replace(result, darts=luck.darts(groups, prices.tables, end))
