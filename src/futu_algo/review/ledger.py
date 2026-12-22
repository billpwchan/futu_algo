"""What a broker file says, in one shape: every reader returns a :class:`Ledger`.

Symbols are the price table's: ``AAPL``, ``BRK.B``, ``00700.HK``; an option is
``ROOT yymmdd C|P strike``. A listing the table does not cover (a Shanghai share, say) keeps its
currency in the key, ``600519.CNY``, so that it can never pick up a US ticker's prices.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date
from itertools import pairwise
from typing import Literal

from futu_algo.errors import FutuAlgoError
from futu_algo.i18n import t

Market = Literal["HK", "US"]
Side = Literal[1, -1]
FlowKind = Literal["external", "dividend", "tax", "interest", "other"]
MoveKind = Literal["external", "expiry", "corporate", "ipo"]


class ReviewError(FutuAlgoError):
    """The review cannot go on; the message says what to do instead."""

    def __init__(self, code: str, **kw: object) -> None:
        super().__init__(t(f"review.err.{code}", None, **kw))
        self.code = code


@dataclass(frozen=True)
class Option:
    root: str
    expiry: date
    right: Literal["C", "P"]
    strike: float
    # NFLX250919C1100 is a strike of 1,100 to some and of 1.1 in OCC's thousandths; this is the plain one.
    plain: float | None = field(default=None, compare=False)

    @property
    def key(self) -> str:
        return f"{self.root} {self.expiry:%y%m%d} {self.right} {self.strike:.10g}"


@dataclass(frozen=True)
class Security:
    key: str
    market: Market | None
    code: str
    name: str = ""
    option: Option | None = None


def struck(sec: Security, strike: float) -> Security:
    """The same contract with its strike settled."""
    if sec.option is None:
        return sec
    option = replace(sec.option, strike=strike, plain=None)
    return replace(sec, key=option.key, code=option.key, option=option)


@dataclass
class Trade:
    day: date
    time: str
    security: Security
    side: Side
    qty: float
    price: float
    mult: float
    value: float
    fee: float | None
    ccy: str
    # Hong Kong fee lines when the file itemises them: stamp, exchange, broker.
    items: dict[str, float] | None = None
    # Fills of one order share a number: a broker's minimum and platform fee are charged per order.
    order: int | None = None

    @property
    def key(self) -> str:
        return self.security.key


@dataclass
class Position:
    security: Security
    qty: float
    price: float
    mult: float
    value: float
    ccy: str
    # Held at the statement's value rather than quantity times price: funds, bonds, notes.
    fund: bool = False

    @property
    def key(self) -> str:
        return self.security.key


@dataclass
class Book:
    """Cash and holdings on one day."""

    cash: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    positions: list[Position] = field(default_factory=list)


@dataclass
class Flow:
    day: date
    ccy: str
    amount: float
    kind: FlowKind
    key: str | None = None
    note: str = ""


@dataclass
class Move:
    day: date
    key: str
    qty: float
    kind: MoveKind
    note: str = ""


@dataclass
class Skipped:
    where: str
    row: int | None
    why: str


@dataclass
class Ledger:
    source: str
    base: str
    trades: list[Trade]
    start: date | None = None
    end: date | None = None
    opening: Book | None = None
    closing: Book | None = None
    flows: list[Flow] = field(default_factory=list)
    moves: list[Move] = field(default_factory=list)
    skipped: list[Skipped] = field(default_factory=list)
    # How dates like 05/11/2025 were read, when nothing in the file settles it: read, example.
    dates: dict[str, str] | None = None
    # Rows that are another counted row over again, cell for cell.
    repeats: int = 0
    # Fills whose amount is not what their quantity and price come to, and was not used.
    amounts: int = 0


def in_order(trades: list[Trade]) -> list[Trade]:
    """Oldest first. A file that lists the newest first is turned over before the stable sort, so
    trades at the same moment keep the order they happened in."""
    if len(trades) > 1:
        down = sum((a.day > b.day) - (a.day < b.day) for a, b in pairwise(trades))
        if down > 0 or (down == 0 and trades[0].time > trades[-1].time):
            trades = trades[::-1]
    return sorted(trades, key=lambda x: (x.day, x.time))


# Units per US dollar, only to weigh one currency's turnover against another's before a table is open.
_ROUGH = {"HKD": 7.8, "CNY": 7.2, "CNH": 7.2, "SGD": 1.3, "JPY": 150.0, "AUD": 1.5, "CAD": 1.4, "EUR": 0.9,
          "GBP": 0.8, "MYR": 4.3}


def busiest_currency(trades: list[Trade]) -> str:
    total: dict[str, float] = defaultdict(float)
    for x in trades:
        total[x.ccy] += x.value / _ROUGH.get(x.ccy, 1.0)
    return max(total, key=lambda c: total[c]) if total else "HKD"
