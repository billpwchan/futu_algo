"""What luck alone would have done: every player's moves again, with other stocks.

A dart trades on the same days as the player. It sells the same share of a position and buys for the same share of its
cash, but each stock the player bought is another one that swung about as much before, and the ten everybody was handed
have changed places. So whatever moved everybody who traded that day, up or down, moved the dart as well.

The more players there are, the better the luckiest of them looks. The range drawn on the page holds all of them, best
and worst, nineteen times out of twenty, if every one of them threw darts.
"""

from __future__ import annotations

import zlib
from bisect import bisect_right
from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from typing import Any

import numpy as np

from futu_algo.race.account import Account, Closes, Fill, Season

Array = np.ndarray[Any, Any]

THROWS = 1000
# Throws and players together, so that a crowd does not take all day.
WORK = 100_000
FEWEST_THROWS = 200
# A dart lands on one of this many that swung about as much over this many weeks.
ALIKE = 60
BEFORE = 26
# How often everybody stays inside the range by luck.
INSIDE = 0.95
# Under this many different stocks, or days since the first trade, no count of darts says anything about one player.
FEWEST, YOUNGEST = 10, 28


class Field:
    """Everything on the list, as growth: one row for each symbol, one column for each session."""

    def __init__(self, closes: Closes, season: Season, symbols: Sequence[str]) -> None:
        self.days = [d for d in closes.sessions if d <= season.end]
        self.names = sorted({*symbols, *season.shares})
        self.row = {s: i for i, s in enumerate(self.names)}
        self.growth: Array = np.full((len(self.names), len(self.days)), np.nan)
        # What one share of the first day has become.
        self.turned: Array = np.ones((len(self.names), len(self.days)))
        for i, s in enumerate(self.names):
            level, one, before = 1.0, 1.0, None
            for t, day in enumerate(self.days):
                price = closes.price(s, day)
                if price is None:
                    continue
                if before is not None:
                    shares, money = closes.turned(s, before[0], day)
                    level, one = level * (shares * price + money) / before[1], one * shares
                before = (day, price)
                self.growth[i, t], self.turned[i, t] = level, one
        self.cash, self.shares = season.cash, {s: float(n) for s, n in season.shares.items()}
        self.handed = {s: n * (closes.price(s, season.start) or 0.0) for s, n in season.shares.items()}
        self.weeks: list[date] = []
        steps = []
        for year in sorted(closes.years):
            table = closes.years[year]
            self.weeks += table.grid[1:]
            rows = np.full((len(self.names), len(table.grid)), np.nan)
            for i, s in enumerate(self.names):
                if s in table:
                    rows[i] = [c / table.split_factor(s, d) if c else np.nan for c, d in zip(table.closes(s), table.grid, strict=True)]
            steps.append(np.diff(np.log(rows), axis=1))
        self.steps: Array = np.concatenate(steps, axis=1)
        self.pools: dict[tuple[str, int], Array] = {}

    def alike(self, symbol: str, t: int) -> Array:
        """The rows that swung about as much as ``symbol`` before session ``t``. The week under way is left out, so
        that the same dart lands on the same stock tomorrow."""
        if (symbol, t) not in self.pools:
            there = np.isfinite(self.growth[:, t])
            until = bisect_right(self.weeks, self.days[t] - timedelta(days=7))
            swing = np.full(len(self.names), np.nan)
            past = self.steps[:, max(0, until - BEFORE):until]
            known = np.isfinite(past).sum(axis=1) >= 4
            swing[known] = np.nanstd(past[known], axis=1)
            mine = swing[self.row[symbol]]
            pool = np.flatnonzero(there & np.isfinite(swing)) if np.isfinite(mine) else np.flatnonzero(there)
            if np.isfinite(mine):
                pool = pool[np.argsort(np.abs(swing[pool] - mine), kind="stable")[:ALIKE]]
            self.pools[symbol, t] = pool
        return self.pools[symbol, t]


def throw(who: str, account: Account, field: Field, throws: int) -> Array:
    """How far each dart is ahead of doing nothing at every session, in US$: throws by sessions."""
    growth = np.nan_to_num(field.growth)
    handed = [field.row[s] for s in field.handed]
    nothing = np.array(list(field.handed.values())) @ growth[handed]
    places = np.random.default_rng(zlib.crc32(who.encode())).random((throws, len(handed))).argsort(axis=1)
    # For every stock of the player: the shares they hold, in those of the first day, and the dart's own stock and units.
    shares = dict(field.shares)
    row = {s: np.array(handed)[places[:, i]] for i, s in enumerate(field.handed)}
    units = {s: np.array(list(field.handed.values()))[places[:, i]] for i, s in enumerate(field.handed)}
    cash, theirs = np.zeros(throws) + field.cash, field.cash
    at = {d: t for t, d in enumerate(field.days)}
    by_day: dict[int, list[Fill]] = {}
    for f in account.fills:
        by_day.setdefault(at[f.day], []).append(f)
    days = sorted(by_day)
    out: Array = np.zeros((throws, len(field.days)))
    for t, until in zip(days, [*days[1:], len(field.days)], strict=True):
        for f in by_day[t]:
            s, money, n = f.symbol, f.shares * f.price, f.shares / field.turned[field.row[f.symbol], t]
            if f.side == "sell":
                part = n / shares[s]
                part = 1.0 if part > 0.999 else part
                cash += units[s] * part * growth[row[s], t]
                units[s] = units[s] * (1 - part)
                shares[s] = shares[s] * (1 - part)
                theirs += money
            else:
                if s not in row:
                    pool = field.alike(s, t)
                    row[s] = pool[(np.random.default_rng(zlib.crc32(f"{who} {s}".encode())).random(throws) * len(pool)).astype(int)]
                    units[s], shares[s] = np.zeros(throws), 0.0
                spent = cash * (min(1.0, money / theirs) if theirs > 0 else 1.0)
                units[s] = units[s] + spent / growth[row[s], t]
                shares[s] += n
                cash, theirs = cash - spent, theirs - money
            cash, theirs = cash - f.fee, theirs - f.fee
        worth = cash[:, None] - nothing[t:until] - field.cash
        for s, held in units.items():
            if shares[s]:
                worth = worth + held[:, None] * growth[row[s], t:until]
        out[:, t:until] = worth
    return out


def luck(players: Mapping[str, Account], nothing: Account, season: Season, closes: Closes,
         symbols: Sequence[str]) -> dict[str, Any] | None:
    """The range that holds everybody by luck, by session and in percent of the money everybody began with, and for each
    player how many darts of a hundred did at least as well as they did."""
    playing = {who: a for who, a in players.items() if a.fills}
    if not playing:
        return None
    began = nothing.values[0][1]
    field = Field(closes, season, [*symbols, *(f.symbol for a in playing.values() for f in a.fills)])
    throws = max(FEWEST_THROWS, min(THROWS, WORK // len(playing)))
    best, worst = np.full((throws, len(field.days)), -np.inf), np.full((throws, len(field.days)), np.inf)
    share: dict[str, float] = {}
    for who, account in playing.items():
        got = throw(who, account, field, throws)
        np.maximum(best, got, out=best)
        np.minimum(worst, got, out=worst)
        first = account.fills[0].day
        if len({f.symbol for f in account.fills}) >= FEWEST and (field.days[-1] - first).days >= YOUNGEST:
            share[who] = float((got[:, -1] >= account.values[-1][1] - nothing.values[-1][1]).mean())
    edge = (1 - INSIDE) / 2
    return {"players": len(playing),
            "high": [round(100 * float(x) / began, 3) for x in np.quantile(best, 1 - edge, axis=0)],
            "low": [round(100 * float(x) / began, 3) for x in np.quantile(worst, edge, axis=0)],
            "share": share}
