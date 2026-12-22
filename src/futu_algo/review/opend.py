"""The holder's own fills for one year, read from a running Futu OpenD.

Reading needs no trade password, and nothing here can use one: the connection is reached only
through :class:`_Queries`, which has the three queries and nothing else.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from futu_algo.errors import DataSourceError
from futu_algo.futu_gateway import QuoteGateway, RateLimiter, configure_futu_runtime, probe_opend
from futu_algo.review.fees import counter_currency
from futu_algo.review.ledger import (
    Ledger,
    ReviewError,
    Skipped,
    Trade,
    busiest_currency,
    in_order,
)
from futu_algo.review.readers import moment, security, side_of

log = logging.getLogger(__name__)

MARKETS = ("HK", "US")
WINDOW = 90  # days in one history request
FEE_BATCH = 400  # orders in one fee request
LIMIT = (10, 30.0)  # requests per 30 seconds, for each account and each of the two queries


class _Queries:
    """The only calls a review may make. Unlocking, placing and changing orders are not among them."""

    def __init__(self, ctx: Any) -> None:
        self.__ctx = ctx

    def get_acc_list(self) -> tuple[Any, ...]:
        return tuple(self.__ctx.get_acc_list())

    def history_deal_list_query(self, **kw: Any) -> tuple[Any, ...]:
        return tuple(self.__ctx.history_deal_list_query(**kw))

    def order_fee_query(self, **kw: Any) -> tuple[Any, ...]:
        return tuple(self.__ctx.order_fee_query(**kw))

    def close(self) -> None:
        self.__ctx.close()


def _trade_context(host: str, port: int) -> Any:
    from futu import OpenSecTradeContext, SecurityFirm, TrdMarket

    configure_futu_runtime()
    probe_opend(host, port)
    # No market filter: accounts a universal account has replaced are disabled but keep their history.
    return OpenSecTradeContext(filter_trdmarket=TrdMarket.NONE, host=host, port=port, security_firm=SecurityFirm.NONE)


def read_opend(
    year: int,
    *,
    host: str = "127.0.0.1",
    port: int = 11111,
    context_factory: Callable[[str, int], Any] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    today: date | None = None,
) -> Ledger:
    factory = context_factory or _trade_context
    last = min(date(year, 12, 31), today or date.today())
    with QuoteGateway(host, port, context_factory=lambda h, p: _Queries(factory(h, p)), sleep=sleep) as gateway:
        try:
            gateway.context()
        except DataSourceError as exc:
            log.debug("OpenD: %s", exc)
            raise ReviewError("opend_down", host=host, port=port) from exc
        rows = gateway.call("default", "get_acc_list", lambda ctx: ctx.get_acc_list())[1].to_dict("records")
        accounts = [a for a in rows if str(a.get("trd_env")) == "REAL"]
        if not accounts:
            raise ReviewError("opend_no_account")
        trades: list[Trade] = []
        skipped: list[Skipped] = []
        for a in accounts:
            for family in ("deals", "fees"):
                gateway.limiters[f"{family}:{a['acc_id']}"] = RateLimiter(*LIMIT, sleep=sleep)
            try:
                deals = _deals(gateway, a, date(year, 1, 1), last)
            except DataSourceError:
                if str(a.get("acc_status")) != "DISABLED":
                    raise
                skipped.append(Skipped("opend", None, "account"))
                continue
            _trades(deals, _fees(gateway, a["acc_id"], deals), trades, skipped)
    if not trades:
        raise ReviewError("no_trades")
    return Ledger("opend", busiest_currency(trades), in_order(trades), skipped=skipped)


def _ask(gateway: QuoteGateway, family: str, acc_id: int, query: str, **kw: Any) -> list[dict[str, Any]]:
    data = gateway.call(f"{family}:{acc_id}", query,
                        lambda ctx: getattr(ctx, query)(trd_env="REAL", acc_id=acc_id, **kw))[1]
    rows: list[dict[str, Any]] = data.to_dict("records")
    return rows


def _deals(gateway: QuoteGateway, account: dict[str, Any], first: date, last: date) -> list[dict[str, Any]]:
    acc_id = account["acc_id"]
    allowed = account.get("trdmarket_auth") or MARKETS
    found: dict[str, dict[str, Any]] = {}
    for market in MARKETS:
        if market not in allowed:
            continue
        day = first
        while day <= last:
            until = min(day + timedelta(days=WINDOW - 1), last)
            for row in _ask(gateway, "deals", acc_id, "history_deal_list_query", deal_market=market,
                            start=f"{day} 00:00:00", end=f"{until} 23:59:59"):
                found[str(row["deal_id"])] = row
            day = until + timedelta(days=1)
    return sorted(found.values(), key=lambda r: str(r["create_time"]))


def _fees(gateway: QuoteGateway, acc_id: int, deals: list[dict[str, Any]]) -> dict[str, tuple[float, dict[str, float] | None]]:
    orders = list(dict.fromkeys(str(d["order_id"]) for d in deals if d.get("order_id")))
    out: dict[str, tuple[float, dict[str, float] | None]] = {}
    for i in range(0, len(orders), FEE_BATCH):
        try:
            rows = _ask(gateway, "fees", acc_id, "order_fee_query", order_id_list=orders[i:i + FEE_BATCH])
        except DataSourceError as exc:
            # Some firms' accounts have no fee query; the review then says the fees are missing.
            log.warning("order_fee_query: %s", exc)
            break
        for row in rows:
            if isinstance(row["fee_amount"], (int, float)):
                out[str(row["order_id"])] = (float(row["fee_amount"]), _lines(row.get("fee_details")))
    return out


def _lines(details: Any) -> dict[str, float] | None:
    """Futu's fee titles, in whichever language OpenD runs, sorted into who gets the money."""
    if not isinstance(details, (list, tuple)) or not details:
        return None
    lines = {"stamp": 0.0, "exchange": 0.0, "broker": 0.0}
    for title, amount in details:
        t = str(title).lower()
        kind = "stamp" if "stamp" in t or "印花" in t else \
            "broker" if any(w in t for w in ("commission", "platform", "佣金", "平台")) else "exchange"
        lines[kind] += float(amount)
    return lines


def _trades(deals: list[dict[str, Any]], fees: dict[str, tuple[float, dict[str, float] | None]],
            trades: list[Trade], skipped: list[Skipped]) -> None:
    whole: dict[str, float] = {}
    good = []
    for d in deals:
        if str(d.get("status")) == "CANCELLED":
            skipped.append(Skipped("opend", None, "cancelled"))
            continue
        code = str(d["code"])
        sec = security(code, name=d.get("stock_name", ""))
        side, at = side_of(d.get("trd_side")), moment(d.get("create_time"))
        qty, price = float(d.get("qty") or 0), float(d.get("price") or 0)
        # A fill does not say how many shares a contract covers; in the US it is always 100.
        why = "code" if sec is None else "side" if side is None else "date" if at is None else \
            "quantity" if qty <= 0 else "price" if price <= 0 else \
            "multiplier" if sec.option and sec.market != "US" else ""
        if why or sec is None or side is None or at is None:
            skipped.append(Skipped("opend", None, why))
            continue
        mult = 100.0 if sec.option else 1.0
        order = str(d.get("order_id") or d["deal_id"])
        whole[order] = whole.get(order, 0.0) + qty * price * mult
        good.append((order, sec, side, at, qty, price, mult))
    numbers = {order: len(trades) + i for i, order in enumerate(whole)}
    for order, sec, side, at, qty, price, mult in good:
        value = qty * price * mult
        share = value / whole[order]
        fee, lines = fees.get(order, (None, None))
        trades.append(Trade(
            at[0], at[1], sec, side, qty, price, mult, value, None if fee is None else fee * share,
            counter_currency(sec.code) if sec.market == "HK" else "USD",
            {k: v * share for k, v in lines.items()} if lines else None, numbers[order]))
