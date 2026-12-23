"""Was it the pick, the market or luck? The questions a desk asks of a track record.

The market's part of an idea is what the same money would have made in the index fund from the same day.
Luck is a dart: the same days, sides and amounts, with every stock swapped for a random one that moved
about as much before. A stock asked about ten times gets one dart, so asking often proves nothing.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import TYPE_CHECKING, Any

import numpy as np

from futu_algo.review.table import PriceTable

if TYPE_CHECKING:
    from futu_algo.nothing.book import Scored

Array = np.ndarray[Any, Any]

INDEX = {"US": "VOO", "HK": "02800.HK"}
FLOOR = {"US": 5.0, "HK": 1.0}
THROWS = 2000
POOL = 3000
# The swing of a stock is measured over the half year before the idea.
BEFORE = 26
# A dart lands on one of this many stocks that swung about as much.
ALIKE = 150
# Under this many different stocks, or weeks, no count of darts says anything.
FEWEST, YOUNGEST = 10, 4
# No stock triples or loses two thirds in a week often; the splits Yahoo missed do.
JUMP = 3.0


def index_growth(tables: Sequence[PriceTable], market: str, day: date, until: date | None = None) -> float | None:
    """What one unit of money in the index fund of ``market`` became from the close of ``day`` to ``until``, or now."""
    grown = 1.0
    for table in tables:
        if (table.year < day.year and table is not tables[-1]) or (until and table.start >= until):
            continue
        stop = min(until, table.end) if until else table.end
        a, b = table.level(INDEX[market], max(day, table.start)), table.level(INDEX[market], stop)
        if not a or not b:
            return None
        grown *= b / a
    return grown


def _steps(table: PriceTable, key: str) -> Array | None:
    """The growth over each step of the grid, dividends and splits included; None for a row with a gap."""
    if key not in table or key in table.stale:
        return None
    closes = table.closes(key)
    if any(c is None for c in closes):
        return None
    price = np.array([c / table.split_factor(key, d) for c, d in zip(closes, table.grid, strict=True) if c])
    paid = np.zeros(len(price))
    for day, amount in table.dividends(key) + table.spins(key):
        paid[next(i for i, d in enumerate(table.grid) if d >= day)] += amount
    step: Array = (price[1:] + paid[1:]) / price[:-1]
    return step


class _Board:
    """What the darts can land on in one market: the growth of its stocks along the grid."""

    def __init__(self, tables: Sequence[PriceTable], market: str, rng: np.random.Generator) -> None:
        self.tables = tables
        self.days = [tables[0].start, *(d for t in tables for d in t.grid[1:])]
        self.floor = FLOOR[market]
        keys = [k for k in tables[-1].symbols if k.endswith(".HK") == (market == "HK")]
        rows, traded = [], []
        for i in rng.permutation(len(keys)):
            row = self.path(keys[i])
            if row is not None and np.abs(np.diff(row)).max() < np.log(JUMP):
                rows.append(row)
                traded.append(self.traded(keys[i]))
            if len(rows) == POOL:
                break
        self.rows: Array = np.array(rows).reshape(len(rows), len(self.days))
        self.cheap: Array = np.array(traded).reshape(len(rows), len(self.days)) < self.floor

    def traded(self, key: str) -> list[float]:
        return [c or 0.0 for n, t in enumerate(self.tables) for c in t.closes(key)[n > 0:]]

    def path(self, key: str) -> Array | None:
        found = [_steps(t, key) for t in self.tables]
        steps = [s for s in found if s is not None]
        return None if len(steps) < len(found) else np.concatenate([[0.0], np.cumsum(np.log(np.concatenate(steps)))])

    def at(self, day: date) -> int:
        return min(range(len(self.days)), key=lambda i: abs((self.days[i] - day).days))

    def alike(self, key: str, at: int, price: float) -> Array:
        """The stocks that swung about as much as ``key`` in the half year before, penny stocks for a penny stock.
        When its own swing is unknown, all of them."""
        pool: Array = np.flatnonzero(self.cheap[:, at] == (price < self.floor))
        mine = self.path(key)
        a = max(0, at - BEFORE)
        if mine is None or at - a < 4 or len(pool) <= ALIKE:
            return pool
        swing = np.diff(self.rows[pool, a:at + 1], axis=1).std(axis=1)
        return pool[np.argsort(np.abs(swing - np.diff(mine[a:at + 1]).std()))[:ALIKE]]


def darts(groups: Mapping[str, Sequence[Scored]], tables: Sequence[PriceTable], end: date) -> dict[str, float | None]:
    """For each group of ideas, how often a dart does at least as well; None when it is too early to say."""
    rng = np.random.default_rng(0)
    boards: dict[str, _Board] = {}
    out: dict[str, float | None] = {}
    for who, theirs in groups.items():
        ages = sorted((end - r.idea.day).days for r in theirs)
        if len({r.idea.key for r in theirs}) < FEWEST or ages[len(ages) // 2] < 7 * YOUNGEST:
            out[who] = None
            continue
        thrown, mine = np.zeros(THROWS), 0.0
        landed: dict[str, Array] = {}
        for r in sorted(theirs, key=lambda x: x.idea.day):
            market = "HK" if r.idea.key.endswith(".HK") else "US"
            if market not in boards:
                boards[market] = _Board(tables, market, rng)
            board = boards[market]
            at = board.at(r.idea.day)
            if r.idea.key not in landed:
                alike = board.alike(r.idea.key, at, r.idea.price)
                if not len(alike):
                    break
                landed[r.idea.key] = rng.choice(alike, THROWS)
            grown = np.exp(board.rows[landed[r.idea.key], -1] - board.rows[landed[r.idea.key], at])
            thrown += r.idea.side * r.money * (grown - 1)
            mine += r.score + r.fee
        else:
            out[who] = float((thrown >= mine).mean())
            continue
        out[who] = None
    return out
