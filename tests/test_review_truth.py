"""Both reviews against an account lived through day by day.

A small broker keeps two accounts through the year: one makes the trades, the other makes none of
them and keeps everything else, the deposits and transfers included. The difference between the two
at the end is the answer. The broker knows nothing of how the review scores a trade; it only writes
the first account's activity statement, and the review has to find the same number from that.
"""

from __future__ import annotations

import csv
import math
import random
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import pytest

from futu_algo.review.engine import review
from futu_algo.review.readers import read
from futu_algo.review.table import PriceTable
from tests.test_review_parity import NODE, TABLE, differences, javascript

pytestmark = pytest.mark.skipif(NODE is None, reason="needs Node")

PRICES = PriceTable(TABLE.read_bytes())
START, END = PRICES.start, PRICES.end
STOCKS = {"AAPL": "USD", "MSFT": "USD", "NVDA": "USD", "NFLX": "USD", "TSLA": "USD", "QQQ": "USD",
          "00700.HK": "HKD", "00005.HK": "HKD", "01211.HK": "HKD", "09992.HK": "HKD"}
# One option runs out before NFLX splits ten for one in November, the other lives through it.
JUNE, DECEMBER = date(2025, 6, 20), date(2025, 12, 19)
Contract = tuple[str, str, float, date]


def ibkr(key: str) -> str:
    return key.removesuffix(".HK").lstrip("0") if key.endswith(".HK") else key


def option_name(o: Contract) -> str:
    return f"{o[0]} {o[3]:%d%b%y} {o[2]:g} {o[1]}".upper()


def into_shares(o: Contract, day: date) -> float:
    """What a share is worth to the option's holder on the day it runs out."""
    spot = PRICES.traded_near(o[0], day)
    assert spot is not None
    return max(spot - o[2] if o[1] == "C" else o[2] - spot, 0.0)


class Account:
    """Cash by currency, shares by symbol, and the splits and dividends that come to them."""

    def __init__(self) -> None:
        self.cash: dict[str, float] = defaultdict(float)
        self.shares: dict[str, float] = defaultdict(float)
        self.options: dict[Contract, float] = defaultdict(float)
        self.log: list[tuple[str, list[object]]] = []

    def morning(self, day: date) -> None:
        for key, ccy in STOCKS.items():
            for d, amount in PRICES.dividends(key):
                if d == day and self.shares[key]:
                    # Amounts in the table are per share of the year's end; this account holds the day's shares.
                    gross = self.shares[key] * split_after(key, day - timedelta(days=1)) * amount
                    tax = 0.3 * gross if ccy == "USD" else 0.0
                    self.cash[ccy] += gross - tax
                    self.log.append(("Dividends", [ccy, day, f"{ibkr(key)}(US0) Cash Dividend", gross]))
                    if tax:
                        self.log.append(("Withholding Tax", [ccy, day, f"{ibkr(key)}(US0) Cash Dividend", -tax]))
            ratio = split_after(key, day - timedelta(days=1)) / split_after(key, day)
            if ratio != 1:
                # The exchange turns every contract into as many more at a strike as much lower.
                self.options = defaultdict(float, {
                    (o[0], o[1], o[2] / ratio, o[3]) if o[0] == key else o: q * ratio if o[0] == key else q for o, q in self.options.items()})
            if ratio != 1 and self.shares[key]:
                more = self.shares[key] * (ratio - 1)
                self.shares[key] += more
                self.log.append(("Corporate Actions", ["Stocks", ccy, day, f"{day}, 20:25:00",
                                 f"{ibkr(key)}(US0) Split {ratio:g} for 1 ({ibkr(key)}, NAME, US0)", more, 0, 0, 0, ""]))

    def worth(self, base: str) -> float:
        total = sum(x * rate(c, base, END) for c, x in self.cash.items())
        return total + sum(q * last(k) * rate(STOCKS[k], base, END) for k, q in self.shares.items() if q)


def split_after(key: str, day: date) -> float:
    return PRICES.split_factor(key, day)


def rate(ccy: str, base: str, day: date) -> float:
    got = PRICES.rate(ccy, base, day)
    assert got is not None
    return got


def quoted(key: str, day: date) -> float:
    """The week's close in the day's own shares: the nearest close can lie across a split."""
    got = PRICES.close_near(key, day)
    assert got is not None
    return got * split_after(key, day)


def last(key: str) -> float:
    got = PRICES.traded_near(key, END)
    assert got is not None
    return got


def started(o: Contract, held: Contract | None) -> bool:
    """Whether a contract is the one held when the year began, before or after its split."""
    return held is not None and (o == held or (o[0] == "NFLX" and o == (held[0], held[1], held[2] / 10, held[3])))


def live(seed: int) -> dict[str, object]:
    rnd = random.Random(seed)
    base = ["HKD", "USD", "CNH"][seed % 3]
    fx = "CNY" if base == "CNH" else base

    def price(key: str, day: date) -> float:
        return round(quoted(key, day) * rnd.uniform(0.95, 1.05), 2)

    acting, still = Account(), Account()
    opening_shares = {k: rnd.randint(1, 9) * 50 * rnd.choice([1, 1, 1, -1]) for k in rnd.sample(list(STOCKS), rnd.randint(0, 5))}
    # An option from the year before: all, half or none of it is sold before it runs out.
    held_option: Contract | None = None
    if rnd.random() < 0.7:
        held_option = rnd.choice([("NVDA", rnd.choice("CP"), float(rnd.choice([100, 130, 160])), JUNE),
                                  ("NFLX", rnd.choice("CP"), float(rnd.choice([800, 1000, 1200])), DECEMBER)])
    held_qty, sold_qty = rnd.choice([2, 2, -2]), rnd.choice([2, 1, 0])
    opening_option = round(rnd.uniform(5, 30), 2)
    for a in (acting, still):
        a.cash["USD"] = 20_000.0
        a.cash["HKD"] = 300_000.0
        a.shares.update(opening_shares)
        if held_option:
            a.options[held_option] = held_qty
    open_worth = sum(x * rate(c, fx, START) for c, x in acting.cash.items())
    open_worth += sum(q * (PRICES.traded_near(k, START) or 0) * rate(STOCKS[k], fx, START) for k, q in opening_shares.items())
    if held_option:
        open_worth += held_qty * 100 * opening_option * rate("USD", fx, START)

    external, carried = 0.0, False
    sold_option = START + timedelta(days=rnd.randint(5, 160 if held_option and held_option[3] == JUNE else 345))
    bought: dict[Contract, int] = {
        ("NVDA", "C", float(rnd.choice([20, 60, 120, 200])), JUNE): rnd.choice([1, 3, -2]),
        ("AAPL", "P", float(rnd.choice([150, 230, 400, 1200])), JUNE): rnd.choice([-2, 2]),
        ("NFLX", rnd.choice("CP"), float(rnd.choice([700, 900, 1100, 1300])), DECEMBER): rnd.choice([1, -1, 2])}
    if held_option:
        bought.pop(held_option, None)
    option_day = {o: START + timedelta(days=rnd.randint(5, 160)) for o in bought}
    early_day = START + timedelta(days=rnd.randint(20, 165)) if rnd.random() < 0.6 else None
    # Part of the one that lives through the split is closed after it, in the contracts it has become.
    closed_day, closed = date(2025, 12, 1), rnd.choice([0, 0.5, 1])
    orders: dict[date, int] = defaultdict(int)
    for _ in range(rnd.randint(5, 60)):
        orders[START + timedelta(days=rnd.randint(1, 364))] += 1

    def trade(day: date, asset: str, symbol: str, ccy: str, qty: float, at: float, mult: float, fee: float, code: str = "") -> None:
        acting.cash[ccy] -= qty * at * mult + fee
        acting.log.append(("Trades", ["Order", asset, ccy, symbol, f"{day}, 10:{len(acting.log) % 60:02d}:00", qty, at, at,
                                      -qty * at * mult, -fee, 0, 0, 0, code]))

    day = START
    while day < END:
        day += timedelta(days=1)
        acting.morning(day)
        still.morning(day)
        if rnd.random() < 0.02:
            ccy, amount = rnd.choice(["USD", "HKD"]), float(rnd.choice([-9_000, 5_000, 20_000]))
            for a in (acting, still):
                a.cash[ccy] += amount
            acting.log.append(("Deposits & Withdrawals", [ccy, day, "Electronic Fund Transfer", amount]))
            external += amount * rate(ccy, fx, day)
        if rnd.random() < 0.008:
            key, qty = rnd.choice(list(STOCKS)), rnd.choice([30, 100])
            worth = qty * quoted(key, day)
            for a in (acting, still):
                a.shares[key] += qty
            acting.log.append(("Transfers", ["Stocks", STOCKS[key], ibkr(key), day, "ATON", "In", "--", "--", qty, "--", worth, 0, 0, ""]))
            external += worth * rate(STOCKS[key], fx, day)
        for _ in range(orders[day]):
            key = rnd.choice(list(STOCKS))
            qty = rnd.randint(1, 40) * 10 * rnd.choice([1, -1])
            acting.shares[key] += qty
            trade(day, "Stocks", ibkr(key), STOCKS[key], qty, price(key, day), 1, round(rnd.uniform(0, 40), 2))
        for o, q in bought.items():
            if day == option_day[o]:
                acting.options[o] += q
                trade(day, "Equity and Index Options", option_name(o), "USD", q, round(rnd.uniform(1, 30), 2), 100, 1.3)
        if day == closed_day:
            for o, q in list(acting.options.items()):
                if o[0] == "NFLX" and q and closed and not started(o, held_option):
                    acting.options[o] -= q * closed
                    trade(day, "Equity and Index Options", option_name(o), "USD", -q * closed, round(rnd.uniform(0.2, 9), 2), 100, 2.6)
        if held_option and day == sold_option and sold_qty:
            o = held_option
            if o not in acting.options:
                o = (o[0], o[1], o[2] / 10, o[3])
            q = math.copysign(math.ceil(abs(acting.options[o]) * sold_qty / 2), acting.options[o])
            acting.options[o] -= q
            trade(day, "Equity and Index Options", option_name(o), "USD", -q, round(rnd.uniform(1, 30), 2), 100, 2.6)
        if day == early_day:
            # One of last year's calls or puts is assigned long before the others run out.
            for o, q in list(acting.options.items()):
                if started(o, held_option) and q < 0 and still.options.get(o):
                    shares = 100 * (-1 if o[1] == "C" else 1)
                    for a in (still, acting):
                        a.options[o] += 1
                        a.shares[o[0]] += shares
                    still.cash["USD"] -= shares * o[2]
                    acting.log.append(("Trades", ["Order", "Equity and Index Options", "USD", option_name(o), f"{day}, 16:20:00", 1, 0, 0, 0, 0, 0, 0, 0, "A;C"]))
                    trade(day, "Stocks", o[0], "USD", shares, o[2], 1, 0, "A")
                    carried = True
        if day in (JUNE, DECEMBER):
            # Kept to the end, last year's option turns into shares in both accounts. Sold before, nobody
            # knows what would have come of it, and it is worth what it settled for.
            for a in (still, acting):
                for o, q in list(a.options.items()):
                    if o[3] != day:
                        continue
                    del a.options[o]
                    if not q:
                        continue
                    into = into_shares(o, day)
                    if a is still:
                        if into and acting.options.get(o):
                            shares = q * 100 * (1 if o[1] == "C" else -1)
                            a.shares[o[0]] += shares
                            a.cash["USD"] -= shares * o[2]
                        else:
                            a.cash["USD"] += q * 100 * into
                        continue
                    a.log.append(("Trades", ["Order", "Equity and Index Options", "USD", option_name(o), f"{day}, 16:20:00", -q, 0, 0, 0, 0, 0, 0, 0,
                                                "Ep" if not into else "C;Ex" if q > 0 else "A;C"]))
                    if into:
                        shares = q * 100 * (1 if o[1] == "C" else -1)
                        a.shares[o[0]] += shares
                        trade(day, "Stocks", o[0], "USD", shares, o[2], 1, 0, "Ex")
                        carried = carried or started(o, held_option)
    interest = round(rnd.uniform(-900, 300), 2)
    acting.cash["HKD"] += interest
    acting.log.append(("Interest", ["HKD", END, "Interest", interest]))
    return {"base": base, "fx": fx, "opening": opening_shares, "option": held_option, "option_price": opening_option,
            "option_qty": held_qty, "carried": carried, "open": open_worth,
            "external": external, "acting": acting, "still": still, "interest": interest * rate("HKD", fx, END)}


HEADS = {
    "Trades": "DataDiscriminator,Asset Category,Currency,Symbol,Date/Time,Quantity,T. Price,C. Price,Proceeds,Comm/Fee,Basis,Realized P/L,MTM P/L,Code",
    "Deposits & Withdrawals": "Currency,Settle Date,Description,Amount",
    "Dividends": "Currency,Date,Description,Amount", "Withholding Tax": "Currency,Date,Description,Amount",
    "Interest": "Currency,Date,Description,Amount",
    "Corporate Actions": "Asset Category,Currency,Report Date,Date/Time,Description,Quantity,Proceeds,Value,Realized P/L,Code",
    "Transfers": "Asset Category,Currency,Symbol,Date,Type,Direction,Xfer Company,Xfer Account,Qty,Xfer Price,Market Value,Realized P/L,Cash Amount,Code",
}


def statement(life: dict[str, object], path: Path) -> None:
    acting = life["acting"]
    assert isinstance(acting, Account)
    opening, option = life["opening"], life["option"]
    assert isinstance(opening, dict)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)

        def section(name: str, head: str, rows: list[list[object]]) -> None:
            if rows:
                w.writerow([name, "Header", *head.split(",")])
                w.writerows([name, "Data", *r] for r in rows)

        section("Statement", "Field Name,Field Value", [["Title", "Activity Statement"], ["Period", "January 1, 2025 - December 31, 2025"]])
        section("Account Information", "Field Name,Field Value", [["Base Currency", life["base"]]])
        # IBKR lists every symbol of the year here, with 0 for what was not held when it began.
        held = [["Stocks", ibkr(k), opening.get(k, 0), acting.shares[k], PRICES.traded_near(k, START), last(k)] for k in STOCKS]
        if option:
            held.append(["Equity and Index Options", option_name(option), life["option_qty"], 0, life["option_price"], 0])  # type: ignore[arg-type]
        section("Mark-to-Market Performance Summary", "Asset Category,Symbol,Prior Quantity,Current Quantity,Prior Price,Current Price", held)
        section("Cash Report", "Currency Summary,Currency,Total,Securities,Futures",
                [["Starting Cash", "USD", 20_000, 20_000, 0], ["Starting Cash", "HKD", 300_000, 300_000, 0],
                 *(["Ending Cash", c, x, x, 0] for c, x in acting.cash.items())])
        section("Open Positions", "DataDiscriminator,Asset Category,Currency,Symbol,Quantity,Mult,Cost Price,Cost Basis,Close Price,Value,Unrealized P/L,Code",
                [["Summary", "Stocks", STOCKS[k], ibkr(k), q, 1, 0, 0, last(k), q * last(k), 0, ""] for k, q in acting.shares.items() if q])
        for name, head in HEADS.items():
            section(name, head, [r for n, r in acting.log if n == name])


def fills(life: dict[str, object], path: Path) -> None:
    """The same trades as a plain list: no holdings, no dividends or splits, and no word on options that ran out."""
    acting = life["acting"]
    assert isinstance(acting, Account)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Symbol", "Side", "Quantity", "Price", "Amount", "Fee", "Currency", "Date"])
        for name, row in acting.log:
            if name == "Trades" and row[6]:
                _, _, ccy, symbol, when, qty, at, _, amount, fee, *_ = row
                assert isinstance(qty, (int, float)) and isinstance(amount, (int, float)) and isinstance(fee, (int, float))
                w.writerow([symbol, "Buy" if qty > 0 else "Sell", abs(qty), at, abs(amount), -fee, ccy, str(when)[:10]])


@pytest.mark.parametrize("seed", range(24))
def test_the_difference_two_accounts_end_the_year_with(seed: int, tmp_path: Path) -> None:
    life = live(seed)
    path = tmp_path / "activity.csv"
    statement(life, path)
    fx, acting, still = life["fx"], life["acting"], life["still"]
    assert isinstance(fx, str) and isinstance(acting, Account) and isinstance(still, Account)
    close, untouched = acting.worth(fx), still.worth(fx)
    interest, opened, external = life["interest"], life["open"], life["external"]
    assert isinstance(interest, float) and isinstance(opened, float) and isinstance(external, float)
    want = {"total": close - interest - untouched, "open": opened, "close": close, "external": external,
            "nothing": untouched - opened - external, "other": interest}

    plain = tmp_path / "fills.csv"
    fills(life, plain)
    for got in (javascript(plain), review(read(plain.read_bytes()), PRICES, 2025).to_dict()):
        assert isinstance(got, dict)
        if life["carried"]:
            break  # a bare list cannot say that the option behind these shares was last year's
        assert got["total"] * rate(got["base"], fx, END) == pytest.approx(want["total"], abs=max(1.0, 2e-6 * abs(opened)))
        assert {w["code"] for w in got["warnings"]} <= {"expired"}

    js = javascript(path)
    py = review(read(path.read_bytes()), PRICES, 2025).to_dict()
    assert isinstance(js, dict)
    for got in (js, py):
        assert got["account"] is not None, got["warnings"]
        said = {"total": got["total"], **{k: got["account"][k] for k in ("open", "close", "external", "nothing", "other")}}
        assert said == {k: pytest.approx(v, abs=max(1.0, 2e-6 * abs(opened))) for k, v in want.items()}
        assert got["curve"][-1][1] == pytest.approx(got["total"])
        assert sum(got["parts"].values()) == pytest.approx(got["total"], abs=0.01)
    assert differences(js, py) == []
