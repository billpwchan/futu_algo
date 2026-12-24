"""The race's orders on a Futu US paper account, through OpenD. Nothing here can reach a real account.

One paper account holds the shares of every player, and may hold others that are not the race's. What the race
has there is counted from its own orders: Futu's list says what each of them got, by the number Futu gave it and
by the remark it carries. The note of a day is written before its first order, so a day that broke off is looked
up at Futu before anything else is traded.
"""

from __future__ import annotations

import json
import logging
import math
import time
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

from futu_algo.errors import BrokerError
from futu_algo.live.futu_broker import FutuBroker
from futu_algo.live.models import OrderInfo, OrderRequest
from futu_algo.race.account import Closes, Order

log = logging.getLogger(__name__)

# By player, then by side and symbol: shares and the average price.
Got = dict[str, dict[str, tuple[int, float]]]
# The orders that bring the account to what the players hold together.
BASKET = "basket"


def paper_account(host: str = "127.0.0.1", port: int = 11111) -> FutuBroker:
    return FutuBroker(host=host, port=port, env="SIMULATE", market="US")


def net(got: Got) -> Counter[str]:
    """Shares bought less shares sold, by symbol."""
    out: Counter[str] = Counter()
    for by in got.values():
        for what, (n, _) in by.items():
            side, symbol = what.split(" ")
            out[symbol] += n if side == "buy" else -n
    return out


class Book:
    """What the race holds on the account, kept in one file."""

    def __init__(self, path: Path) -> None:
        self.path = path
        d = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        # Held after the trades of ``day``.
        self.day: str | None = d.get("day")
        self.held: Counter[str] = Counter(d.get("held", {}))
        # The day that was traded last: every order sent, and what they came to, None as long as that is not known.
        self.last: str | None = d.get("last")
        self.sent: dict[str, list[str]] = d.get("sent", {})
        self.net: dict[str, int] | None = d.get("net")

    def save(self) -> None:
        new = self.path.with_suffix(".new")
        new.write_text(json.dumps({"day": self.day, "held": {s: n for s, n in sorted(self.held.items()) if n}, "last": self.last,
                                   "sent": self.sent, "net": self.net}, indent=1), encoding="utf-8")
        new.replace(self.path)

    def close_last(self, broker: FutuBroker, players: Iterable[str], closes: Closes, before: date) -> Got | None:
        """Count the day that was traded last into ``held``, in the shares of the close of ``before``. When that day broke
        off, what its orders got is asked of Futu, and returned."""
        got = None
        if self.last:
            day = date.fromisoformat(self.last)
            if self.net is None:
                there = _ours(broker.orders_on(day), tag(day), [*players, BASKET], self.sent)
                if missing := set(self.sent) - {x.order_id for x in there.values()}:
                    raise BrokerError(f"{len(missing)} orders of {day} are not in Futu's list")
                if _open(there):
                    raise BrokerError(f"orders of {day} are still open")
                got = _filled(there)
                self.net = dict(net(got))
            self._turn(closes, day)
            self.held.update(self.net)
            self.day, self.last, self.sent, self.net = day.isoformat(), None, {}, None
        self._turn(closes, before)
        self.save()
        return got

    def _turn(self, closes: Closes, to: date) -> None:
        if self.day:
            since = date.fromisoformat(self.day)
            self.held = Counter({s: math.floor(n * closes.turned(s, since, to)[0] + 1e-9) for s, n in self.held.items()})
        self.day = to.isoformat()


def tag(day: date) -> str:
    return f"race {day}"


def trade(broker: FutuBroker, orders: Mapping[str, Sequence[Order]], book: Book, held: Mapping[str, int], *, wait: float = 240.0,
          every: float = 5.0) -> Got:
    """Send the orders at the market, sales first, and give what each got. ``held`` is what the race has: no more than that is
    sold, whatever else is in the account. What has not filled after ``wait`` seconds is cancelled. An order of the day that is
    in Futu's list already is not sent again."""
    if broker.env != "SIMULATE":
        raise BrokerError("the race only trades on paper")
    if not book.last:
        raise BrokerError("the day has not been noted")
    today = tag(date.fromisoformat(book.last))

    def there() -> dict[tuple[str, str, str], OrderInfo]:
        broker.force_refresh()
        return _ours(broker.orders(), today, orders, book.sent)

    done = there()
    left = Counter(held)
    for (_, side, symbol), x in done.items():
        left[symbol] += x.filled_qty if side == "buy" else -x.quantity
    for who, o in sorted(((w, o) for w, os in orders.items() for o in os), key=lambda x: x[1].side != "sell"):
        shares = o.shares if o.side == "buy" else min(o.shares, max(0, left[o.symbol]))
        if (who, o.side, o.symbol) in done or [who, o.side, o.symbol] in book.sent.values() or not shares:
            continue
        if o.side == "sell":
            # Also when the answer is an error: Futu may have the order all the same.
            left[o.symbol] -= shares
        try:
            x = broker.place(OrderRequest(f"US.{o.symbol}", "SELL" if o.side == "sell" else "BUY", shares, None, remark=f"{today} {who}"[:60]))
        except BrokerError as exc:
            # It counts at the close.
            log.warning("%s %s %d %s: %s", who, o.side, shares, o.symbol, exc)
            continue
        book.sent[x.order_id] = [who, o.side, o.symbol]
        book.save()
    until = time.monotonic() + wait
    done = there()
    while _open(done) and time.monotonic() < until:
        time.sleep(every)
        done = there()
    for x in _open(done):
        try:
            broker.cancel(x.order_id)
        except BrokerError as exc:
            log.warning("cancel %s: %s", x.symbol, exc)
    # One may still fill while it is being cancelled.
    until = time.monotonic() + 6 * every
    done = there()
    while _open(done):
        if time.monotonic() > until:
            raise BrokerError("orders are still open after they were cancelled")
        time.sleep(every)
        done = there()
    if missing := {i for i, (who, *_) in book.sent.items() if who in orders} - {x.order_id for x in done.values()}:
        raise BrokerError(f"{len(missing)} orders are not in Futu's list")
    return _filled(done)


def _ours(orders: Iterable[OrderInfo], today: str, players: Iterable[str], sent: Mapping[str, Sequence[str]]) -> dict[tuple[str, str, str], OrderInfo]:
    names = {f"{today} {who}"[:60]: who for who in players}
    out = {}
    for x in orders:
        who = names.get(x.remark) or next(iter(sent.get(x.order_id, ())), None)
        if who in names.values():
            out[str(who), x.side.lower(), x.symbol.removeprefix("US.")] = x
    return out


def _open(there: Mapping[Any, OrderInfo]) -> list[OrderInfo]:
    return [x for x in there.values() if x.state.is_open]


def _filled(there: Mapping[tuple[str, str, str], OrderInfo]) -> Got:
    got: dict[str, dict[str, Any]] = {}
    for (who, side, symbol), x in there.items():
        if x.filled_qty:
            got.setdefault(who, {})[f"{side} {symbol}"] = (x.filled_qty, x.avg_fill_price)
    return got
