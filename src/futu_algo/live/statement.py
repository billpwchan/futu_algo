"""The running strategy's statement, itemised like the verify statement.

Fills are priced with the same Hong Kong cost model as a verify run. Slippage is what each fill
paid against the close of the bar whose signal sent it. Just holding buys each stock once, with
the money the strategy first put into it, at that first signal's close, and keeps it.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any, Literal

from futu_algo.market.costs import CostModel
from futu_algo.market.instrument import Instrument


@dataclass
class Holding:
    symbol: str
    quantity: int
    cost: float
    last: float | None
    net: float


@dataclass
class Trade:
    time: str
    symbol: str
    side: str
    quantity: int
    price: float
    reference: float | None
    fees: float


@dataclass
class RunStatement:
    since: str | None
    invested: float
    gross: float
    stamp: float
    exchange: float
    broker: float
    slippage: float
    net: float
    hold: float
    round_trips: int
    holdings: list[Holding] = field(default_factory=list)
    trades: list[Trade] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _day(iso: str) -> date:
    return datetime.fromisoformat(iso).date()


def build_statement(
    fills: list[dict[str, Any]],
    costs: CostModel,
    instrument: Any,
    last_prices: dict[str, float],
) -> RunStatement:
    """``fills`` oldest first, each with ``reference`` (the signal's close, or None)."""
    qty: dict[str, int] = {}
    cash: dict[str, float] = {}
    spent: dict[str, float] = {}
    first: dict[str, tuple[float, float]] = {}
    stamp = exchange = broker = slippage = 0.0
    round_trips = 0
    trades: list[Trade] = []
    for f in fills:
        side: Literal["BUY", "SELL"] = "BUY" if str(f["side"]).upper() == "BUY" else "SELL"
        sym, n, price = f["symbol"], int(f["quantity"]), float(f["price"])
        inst: Instrument = instrument(sym)
        fee = costs.fees(side, n, price, inst, _day(f["time"]))
        stamp += fee.stamp_duty
        exchange += fee.exchange + fee.levies + fee.settlement
        broker += fee.commission + fee.platform
        ref = f.get("reference")
        sign = 1 if side == "BUY" else -1
        if ref:
            slippage += sign * (price - float(ref)) * n
        before = qty.get(sym, 0)
        qty[sym] = before + sign * n
        cash[sym] = cash.get(sym, 0.0) - sign * price * n
        if side == "BUY":
            spent[sym] = spent.get(sym, 0.0) + price * n
            first.setdefault(sym, (float(ref or price), float(ref or price) * n))
        elif before > 0 and qty[sym] <= 0:
            round_trips += 1
        trades.append(Trade(f["time"], sym, side, n, price, float(ref) if ref else None, fee.total))
    holdings: list[Holding] = []
    market = 0.0
    for sym, q in qty.items():
        last = last_prices.get(sym)
        if q and last:
            market += q * last
        if q > 0:
            holdings.append(Holding(sym, q, spent.get(sym, 0.0), last, cash[sym] + q * (last or 0.0)))
    fees = stamp + exchange + broker
    net = sum(cash.values()) + market - fees
    gross = net + fees + slippage
    hold = 0.0
    for sym, (p0, notional) in first.items():
        last = last_prices.get(sym)
        if last and p0:
            hold += notional * (last / p0 - 1)
    return RunStatement(
        since=fills[0]["time"] if fills else None,
        invested=sum(n for _, n in first.values()),
        gross=gross,
        stamp=stamp,
        exchange=exchange,
        broker=broker,
        slippage=slippage,
        net=net,
        hold=hold,
        round_trips=round_trips,
        holdings=holdings,
        trades=list(reversed(trades)),
    )
