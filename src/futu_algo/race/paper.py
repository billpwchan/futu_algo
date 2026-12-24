"""The race's orders on a Futu US paper account, through OpenD. Nothing here can reach a real account.

One paper account holds the shares of every player. Each order carries its player's name in the remark, so
what a player got is read back from Futu's own list of orders.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Mapping, Sequence

from futu_algo.errors import BrokerError
from futu_algo.live.futu_broker import FutuBroker
from futu_algo.live.models import OrderInfo, OrderRequest
from futu_algo.race.account import Order

log = logging.getLogger(__name__)

Got = dict[str, dict[str, tuple[int, float]]]


def paper_account(host: str = "127.0.0.1", port: int = 11111) -> FutuBroker:
    return FutuBroker(host=host, port=port, env="SIMULATE", market="US")


def remark(tag: str, player: str) -> str:
    return f"{tag} {player}"[:60]


def trade(broker: FutuBroker, orders: Mapping[str, Sequence[Order]], tag: str, *, wait: float = 240.0, every: float = 5.0) -> Got:
    """Send every player's orders at the market, sales first, and give what each got: shares and average price, by
    side and symbol. What has not filled after ``wait`` seconds is cancelled. ``tag`` names the session: an order that is
    in Futu's list for it already is not sent again."""
    if broker.env != "SIMULATE":
        raise BrokerError("the race only trades on paper")
    broker.force_refresh()
    there = _ours(broker, tag, orders)
    # A paper account would sell short.
    left = {s: p.can_sell for s, p in broker.positions().items()}
    for who, o in sorted(((w, o) for w, os in orders.items() for o in os), key=lambda x: x[1].side != "sell"):
        if (who, o.side, o.symbol) in there:
            continue
        code, shares = f"US.{o.symbol}", o.shares
        if o.side == "sell":
            shares = min(shares, left.get(code, 0))
            left[code] = left.get(code, 0) - shares
        if not shares:
            continue
        try:
            broker.place(OrderRequest(code, "SELL" if o.side == "sell" else "BUY", shares, None, remark=remark(tag, who)))
        except BrokerError as exc:
            # It fills at the close like any order the broker did not take.
            log.warning("%s %s %d %s: %s", who, o.side, o.shares, o.symbol, exc)
    until = time.monotonic() + wait
    while True:
        broker.force_refresh()
        there = _ours(broker, tag, orders)
        waiting = [x for x in there.values() if x.state.is_open]
        if not waiting or time.monotonic() > until:
            break
        time.sleep(every)
    for x in waiting:
        try:
            broker.cancel(x.order_id)
        except BrokerError as exc:
            log.warning("cancel %s: %s", x.symbol, exc)
    if waiting:
        broker.force_refresh()
        there = _ours(broker, tag, orders)
    got: Got = {}
    for (who, side, symbol), x in there.items():
        if x.filled_qty:
            got.setdefault(who, {})[f"{side} {symbol}"] = (x.filled_qty, x.avg_fill_price)
    return got


def _ours(broker: FutuBroker, tag: str, players: Mapping[str, object]) -> dict[tuple[str, str, str], OrderInfo]:
    names = {remark(tag, who): who for who in players}
    return {(names[x.remark], x.side.lower(), x.symbol.removeprefix("US.")): x for x in broker.orders() if x.remark in names}
