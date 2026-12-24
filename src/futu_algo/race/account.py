"""What each player holds and what it is worth, worked out from the orders alone.

Nothing here is stored. The orders are public before the market opens and the closes are public after it
shuts, so a season can be run again from the first day by anyone, and gives the same numbers.

An order fills at the close of its session, or at the price a broker's paper account got for it. Sales go
first, then the purchases in the order they were given, each cut to the whole shares the cash pays for.
"""

from __future__ import annotations

import csv
import io
import json
import math
from bisect import bisect_right
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from futu_algo.review.engine import WITHHOLDING
from futu_algo.review.fees import us_fee
from futu_algo.review.ledger import ReviewError
from futu_algo.review.table import PriceTable

NEW_YORK = ZoneInfo("America/New_York")
MOST_ORDERS = 10
# No purchase may take one stock past this share of the account. The index and bond funds are free of it.
MOST_IN_ONE = 0.25
FUNDS = {
    "VOO": "S&P 500", "QQQ": "Nasdaq-100", "IWM": "US small companies", "TLT": "long US Treasuries",
    "BIL": "US Treasury bills, like cash with interest", "GLD": "gold",
}
INDEX = "VOO"
# A stock without a close for this many sessions in a row has left the market.
GONE = 5
# Sessions that end at 13:00.
EARLY = {date(2026, 12, 24), date(2027, 11, 26)}
# Full-day closings of the New York Stock Exchange.
HOLIDAYS = {date.fromisoformat(d) for d in (
    "2026-12-25", "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18",
    "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24")}


def closing(day: date) -> datetime:
    return datetime.combine(day, time(13 if day in EARLY else 16), NEW_YORK)


def opening(day: date) -> datetime:
    return datetime.combine(day, time(9, 30), NEW_YORK)


def next_session(day: date) -> date:
    day += timedelta(days=1)
    while day.weekday() > 4 or day in HOLIDAYS:
        day += timedelta(days=1)
    return day


@dataclass(frozen=True)
class Order:
    side: str
    symbol: str
    shares: int
    why: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Fill:
    day: date
    side: str
    symbol: str
    shares: int
    price: float
    fee: float
    # "close", or the broker whose paper account filled it.
    at: str = "close"


@dataclass(frozen=True)
class Season:
    name: str
    # Everybody holds ``shares`` and ``cash`` from the close of this day.
    start: date
    end: date
    cash: float
    shares: Mapping[str, int]
    # Each with an id, a name and who made it.
    players: Sequence[Mapping[str, str]] = ()

    @classmethod
    def of(cls, d: Mapping[str, Any]) -> Season:
        return cls(d["name"], date.fromisoformat(d["start"]), date.fromisoformat(d["end"]), float(d["cash"]), d["shares"],
                   d.get("players", ()))

    @classmethod
    def read(cls, path: Path | str) -> Season:
        return cls.of(json.loads(Path(path).read_text(encoding="utf-8")))


@dataclass
class Account:
    cash: float
    shares: dict[str, int]
    fills: list[Fill] = field(default_factory=list)
    values: list[tuple[date, float]] = field(default_factory=list)

    def worth(self, price: Callable[[str], float]) -> float:
        return self.cash + math.fsum(n * price(s) for s, n in self.shares.items())


def _made(load: Callable[[], PriceTable], *, last: bool) -> PriceTable | None:
    """A table, or None for a year or month that has had no close yet; a missing one before that is an error."""
    try:
        return load()
    except ReviewError as exc:
        if last and exc.code in ("table_none", "table_folder"):
            return None
        raise


class Closes:
    """Every close of the season, with the splits and payments of the yearly tables."""

    def __init__(self, year: Callable[[int], PriceTable], month: Callable[[int, int], PriceTable], start: date, until: date) -> None:
        self.years: dict[int, PriceTable] = {}
        for y in range(start.year, until.year + 1):
            if (table := _made(lambda y=y: year(y), last=y == until.year)) is not None:  # type: ignore[misc]
                self.years[y] = table
        self.months: dict[tuple[int, int], PriceTable] = {}
        self.sessions: list[date] = []
        at = (start.year, start.month)
        while at <= (until.year, until.month):
            if (table := _made(lambda at=at: month(*at), last=at == (until.year, until.month))) is not None:  # type: ignore[misc]
                self.months[at] = table
                self.sessions += [d for d in table.sessions["US"] if start <= d <= until]
            at = (at[0] + at[1] // 12, at[1] % 12 + 1)
        # What was worked out before: a season has the same few hundred stocks for every player. How many yearly
        # tables there were is in the key, because the host adds earlier ones.
        self._events: dict[tuple[str, int], list[tuple[date, int, float]]] = {}
        self._prices: dict[tuple[str, date, int], float | None] = {}
        self._gone: dict[tuple[str, date], bool] = {}

    def close(self, symbol: str, day: date) -> float | None:
        """The close of ``day`` itself."""
        table = self.months[day.year, day.month]
        return (table.closes(symbol)[table.grid.index(day)] or None) if symbol in table else None

    def price(self, symbol: str, day: date) -> float | None:
        """The close of ``day``, or the last one before it, in today's shares, for a stock that did not trade."""
        key = (symbol, day, len(self.years))
        if key not in self._prices:
            last = next(((d, c) for d in reversed(self._until(day)) if (c := self.close(symbol, d))), None)
            self._prices[key] = last[1] / self.turned(symbol, last[0], day)[0] if last else None
        return self._prices[key]

    def gone(self, symbol: str, day: date) -> bool:
        key = (symbol, day)
        if key not in self._gone:
            last = self._until(day)[-GONE:]
            self._gone[key] = len(last) == GONE and not any(self.close(symbol, d) for d in last)
        return self._gone[key]

    def turned(self, symbol: str, since: date, day: date) -> tuple[float, float]:
        """What one share held at the close of ``since`` was by the open of ``day``: how many shares, and the money paid on
        them after tax."""
        shares, money = 1.0, 0.0
        for d, kind, x in self._happened(symbol):
            if since < d <= day:
                if kind:
                    money += shares * x
                else:
                    shares *= x
        return shares, money

    def _until(self, day: date) -> list[date]:
        return self.sessions[:bisect_right(self.sessions, day)]

    def _happened(self, symbol: str) -> list[tuple[date, int, float]]:
        """Every split (0, the new shares for one old one) and payment (1, the money after tax) of the tables, in order."""
        key = (symbol, len(self.years))
        if key not in self._events:
            keep = 1 - WITHHOLDING["US"]
            events: list[tuple[date, int, float]] = []
            for table in self.years.values():
                events += [(d, 0, r) for d, r in table.splits(symbol)] + [(d, 1, a * keep) for d, a in table.paid(symbol)]
                events += [(d, 1, a) for d, a in table.handed(symbol)]
            self._events[key] = sorted(events)
        return self._events[key]

    def fund(self, start: date, money: float) -> list[tuple[date, float]]:
        """The same money in the index fund, its dividends taxed like everybody's and put back in: worth by session."""
        out, shares, before = [], 0.0, start
        for day in self.sessions:
            price = self.price(INDEX, day)
            if price is None:
                raise ValueError(f"no close of {INDEX} on {day}")
            if not shares:
                shares = money / price
            turned, paid = self.turned(INDEX, before, day)
            shares *= turned + paid / price
            out.append((day, shares * price))
            before = day
        return out


def settle(account: Account, orders: Sequence[Order], day: date, price: Callable[[str], float | None],
           got: Mapping[str, tuple[int, float]] | None = None, broker: str = "close") -> None:
    """Fill the orders of one session. ``got`` has what a paper account did: shares and the average price, by side and
    symbol. What it left of an order fills at the close, and the order counts at the average of the two."""
    for o in sorted(orders, key=lambda o: o.side != "sell"):
        have = account.shares.get(o.symbol, 0)
        n = min(o.shares, have) if o.side == "sell" else o.shares
        done, paid = (got or {}).get(f"{o.side} {o.symbol}", (0, 0.0))
        done, close = min(done, n), price(o.symbol)
        rest = n - done if close else 0
        if o.side == "buy":
            done = min(done, affordable(account.cash, paid, o.symbol, day)) if done else 0
            left = account.cash - done * paid - (us_fee(1, done, done * paid, day, o.symbol) if done else 0.0)
            rest = min(rest, affordable(left, close, o.symbol, day)) if close else 0
        n = done + rest
        if n <= 0:
            continue
        p, at = (done * paid + rest * (close or 0.0)) / n, broker if done else "close"
        sign = 1 if o.side == "buy" else -1
        fee = round(us_fee(sign, n, n * p, day, o.symbol), 2)
        account.cash -= sign * n * p + fee
        account.shares[o.symbol] = have + sign * n
        if not account.shares[o.symbol]:
            del account.shares[o.symbol]
        account.fills.append(Fill(day, o.side, o.symbol, n, p, fee, at))


def affordable(cash: float, price: float, symbol: str, day: date) -> int:
    n = max(0, int(cash / price))
    while n and n * price + us_fee(1, n, n * price, day, symbol) > cash:
        n -= 1
    return n


def run(season: Season, orders: Mapping[date, Sequence[Order]], closes: Closes,
        got: Mapping[date, Mapping[str, tuple[int, float]]] | None = None, broker: str = "close") -> Account:
    """One player's season so far."""
    account = Account(season.cash, dict(season.shares))
    before = season.start
    for day in closes.sessions:
        if day > season.end:
            break
        for s, n in list(account.shares.items()):
            turned, money = closes.turned(s, before, day)
            account.cash += n * money
            if turned != 1:
                whole = math.floor(n * turned + 1e-9)
                # A broker sells the fraction a split leaves.
                account.cash += (n * turned - whole) * (closes.price(s, day) or 0.0)
                account.shares[s] = whole
            if closes.gone(s, day):
                # Bought by another company, or renamed: its owner has the money.
                account.cash += account.shares.pop(s) * (closes.price(s, day) or 0.0)
        if day > season.start and orders.get(day):
            # The orders were given in the shares of the close before.
            today = [replace(o, shares=math.floor(o.shares * closes.turned(o.symbol, before, day)[0] + 1e-9)) for o in orders[day]]
            # A paper account was sent the shares of the day before, so on the day of a split the close counts.
            there = {k: x for k, x in (got or {}).get(day, {}).items() if closes.turned(k.split(" ")[1], before, day)[0] == 1}
            settle(account, today, day, lambda s, d=day: closes.close(s, d), there, broker)  # type: ignore[misc]
        account.values.append((day, account.worth(lambda s, d=day: closes.price(s, d) or 0.0)))  # type: ignore[misc]
        before = day
    return account


def log(fills: Sequence[Fill]) -> str:
    """The trades as a file that ``futu-algo score`` reads."""
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["date", "side", "symbol", "quantity", "price", "fee", "currency"])
    for f in fills:
        w.writerow([f.day.isoformat(), f.side, f.symbol, f.shares, f"{f.price:.10g}", f"{f.fee:.2f}", "USD"])
    return out.getvalue()


def orders_of(d: Mapping[str, Any]) -> list[Order]:
    return [Order(o["side"], o["symbol"], int(o["shares"]), o.get("why") or {}) for o in d.get("orders", ())]
