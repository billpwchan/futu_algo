"""Files with something wrong or unusual in them, and what each comes to by hand.

The two reviews are written apart but by the same rules, so a rule that is wrong is wrong in both.
Here each case carries its own answer, worked out from the closes and never from either review.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest

from futu_algo.review.engine import review
from futu_algo.review.readers import read
from futu_algo.review.table import PriceTable
from tests.test_review_parity import NODE, TABLE, javascript

pytestmark = pytest.mark.skipif(NODE is None, reason="needs Node")

PRICES = PriceTable(TABLE.read_bytes())
SPRING, SUMMER, AUTUMN, EXPIRY = "2025-03-07", "2025-06-20", "2025-10-17", "2025-09-19"
HEAD = "date,side,symbol,quantity,price,fee,currency"


def close(key: str, day: str) -> float:
    got = PRICES.traded_near(key, date.fromisoformat(day))
    assert got is not None
    return round(got, 2)


END = close("TSLA", "2025-12-31")
A, B, C = (close("TSLA", d) for d in (SPRING, SUMMER, AUTUMN))
# NFLX split ten for one in November.
NFLX, NVDA = close("NFLX", "2025-12-31") * 10, close("NVDA", "2025-12-31")
NVDA_JUNE = close("NVDA", "2025-06-13")



def statement(option: str, held: int, shares: int, left: int, *trades: str) -> list[str]:
    """An IBKR statement that begins with some NVDA options and shares, and ends with ``left`` shares."""
    return [
        "Statement,Header,Field Name,Field Value", 'Statement,Data,Period,"January 1, 2025 - December 31, 2025"',
        "Account Information,Header,Field Name,Field Value", "Account Information,Data,Base Currency,USD",
        "Mark-to-Market Performance Summary,Header,Asset Category,Symbol,Prior Quantity,Current Quantity,Prior Price,Current Price",
        f"Mark-to-Market Performance Summary,Data,Stocks,NVDA,{shares},{left},134.29,{NVDA}",
        f"Mark-to-Market Performance Summary,Data,Equity and Index Options,{option},{held},0,9,0",
        "Cash Report,Header,Currency Summary,Currency,Total,Securities,Futures", "Cash Report,Data,Starting Cash,USD,90000,90000,0",
        "Cash Report,Data,Ending Cash,USD,90000,90000,0",
        "Open Positions,Header,DataDiscriminator,Asset Category,Currency,Symbol,Quantity,Mult,Cost Price,Cost Basis,Close Price,Value,Unrealized P/L,Code",
        f"Open Positions,Data,Summary,Stocks,USD,NVDA,{left},1,0,0,{NVDA},{left * NVDA:.2f},0,",
        "Trades,Header,DataDiscriminator,Asset Category,Currency,Symbol,Date/Time,Quantity,T. Price,C. Price,Proceeds,Comm/Fee,Basis,Realized P/L,MTM P/L,Code",
        *trades, f'Trades,Data,Order,Stocks,USD,TSLA,"{SPRING}, 10:30:00",10,{A},{A},{-A * 10:.2f},-1,0,0,0,O']


def fill(symbol: str, day: str, qty: int, price: float, code: str) -> str:
    kind, mult = ("Equity and Index Options", 100) if " " in symbol else ("Stocks", 1)
    return f'Trades,Data,Order,{kind},USD,{symbol},"{day}, 16:20:00",{qty},{price},{price},{-qty * price * mult:.2f},0,0,0,0,{code}'


CALL, PUT = "NVDA 28FEB25 130 C", "NVDA 24JAN25 125 P"

CASES: dict[str, tuple[list[str], float, list[str]]] = {
    "an extra digit in one amount": (
        [f"{HEAD},amount", f"{SPRING},buy,TSLA,10,{A},0,USD,{A * 10:.2f}", f"{AUTUMN},sell,TSLA,4,{C},0,USD,{C * 40:.2f}"],
        10 * (END - A) - 4 * (END - C), ["amount"]),
    "amounts in another currency": (
        [f"{HEAD},amount", f"{SPRING},buy,TSLA,10,{A},0,USD,{A * 78:.2f}"], 10 * (END - A), ["amount"]),
    "the amount of the whole order beside a partial fill": (
        ["date,side,symbol,filled qty,price,amount,fee,currency,status", f"{SPRING},buy,TSLA,4,{A},{A * 10:.2f},0,USD,Partially Filled"],
        4 * (END - A), ["amount"]),
    "an amount with the fee in it": (
        [f"{HEAD},amount", f"{SPRING},buy,TSLA,1,{A},2.05,USD,{A + 2.05:.2f}"], END - A - 2.05, []),
    "an amount finer than the price": (
        [f"{HEAD},amount", f"{SPRING},buy,TSLA,1000,{A:.0f},0,USD,{A * 1000:.2f}"], 1000 * (END - A), []),
    "an order and its executions in one Flex query": (
        ["CurrencyPrimary,AssetClass,Symbol,DateTime,Quantity,TradePrice,Proceeds,IBCommission,Buy/Sell,LevelOfDetail",
         f"USD,STK,TSLA,20250307;093500,10,{A},{-A * 10:.2f},-1,BUY,ORDER", f"USD,STK,TSLA,20250307;093500,6,{A},{-A * 6:.2f},-0.6,BUY,EXECUTION",
         f"USD,STK,TSLA,20250307;093501,4,{A},{-A * 4:.2f},-0.4,BUY,EXECUTION"], 10 * (END - A) - 1, []),
    "years in front with two digits": (
        [HEAD, f"25/03/07,buy,TSLA,10,{A},0,USD", f"25/06/20,buy,TSLA,10,{B},0,USD"], 10 * (END - A) + 10 * (END - B), []),
    "decimal commas": (
        [HEAD.replace(",", ";"), f"{SPRING};buy;TSLA;1,5;{A};0;USD".replace(".", ","), f"{SUMMER};buy;TSLA;1.200;{B};0;USD".replace(f"{B}", f"{B}".replace(".", ","))],
        1.5 * (END - A) + 1200 * (END - B), []),
    "one export joined to itself": (
        [HEAD, f"{SPRING},buy,TSLA,10,{A},0,USD"] * 2, 20 * (END - A), ["repeats"]),
    "a total under the fills": (
        [HEAD, f"{SPRING},buy,TSLA,10,{A},0,USD", f"Total,,,10,{A},0,USD"], 10 * (END - A), []),
    "a filled order without its number": (
        ["date,side,symbol,filled qty,quantity,price,fee,currency,status", f"{SPRING},buy,TSLA,,10,{A},0,USD,Filled",
         f"{SUMMER},buy,TSLA,10,10,{B},0,USD,Filled", f"{SUMMER},buy,TSLA,,10,{B},0,USD,Cancelled"], 10 * (END - B), ["skipped"]),
    "one wild price alone": (
        [HEAD, f"{SPRING},buy,TSLA,10,{A * 2:.2f},0,USD"], 10 * (END - round(A * 2, 2)), ["price_odd"]),
    "one impossible price among others": (
        [HEAD, f"{SPRING},buy,TSLA,10,{A * 100:.2f},0,USD", f"{SUMMER},buy,TSLA,10,{B},0,USD"], 10 * (END - B), ["price_left"]),
    "a code that is another company's now": (
        [HEAD, f"{SPRING},buy,TSLA,10,{A / 3:.2f},0,USD", f"{SUMMER},buy,TSLA,10,{B / 4:.2f},0,USD"],
        10 * (round(B / 4, 2) - round(A / 3, 2)), ["mismatch"]),
    "a call that ran out in the money": (
        [HEAD, f"{SPRING},buy,NVDA250919C100000,1,25,2,USD"], 100 * (close("NVDA", EXPIRY) - 100 - 25) - 2, ["expired"]),
    "a put that ran out in the money": (
        [HEAD, f"{SPRING},sell,NVDA250919P200000,2,30,0,USD"], -200 * (200 - close("NVDA", EXPIRY) - 30), ["expired"]),
    "a call that ran out worthless": (
        [HEAD, f"{SPRING},buy,NVDA250919C300000,1,25,2,USD"], -2502, []),
    "a call exercised far from the market": (
        [HEAD, f"{SPRING},buy,NVDA250919C20000,1,90,2,USD", f"{EXPIRY},buy,NVDA,100,20,0,USD"], 100 * (NVDA - 20 - 90) - 2, []),
    "a covered call assigned": (
        [HEAD, f"{SPRING},sell,NVDA250919C100000,1,20,0,USD", "2025-09-22,sell,NVDA,100,100,0,USD"], 100 * (20 + 100 - NVDA), []),
    "a call assigned early": (
        [HEAD, f"{SPRING},sell,NVDA251219C50000,1,70,0,USD", f"{SUMMER},sell,NVDA,100,50,0,USD", f"{SUMMER},buy,NVDA251219C50000,1,0.01,0,USD"],
        100 * (70 - 0.01 + 50 - NVDA), []),
    "a Hong Kong option with no price behind it": (
        [f"{HEAD},multiplier", f"{SPRING},buy,TCH250929C400000,1,90,10,HKD,100"], -9010, ["expired_blind"]),
    "a plain strike in the thousands": (
        [HEAD, f"{SPRING},buy,NFLX250919C1100,1,60,0,USD"], 100 * (close("NFLX", EXPIRY) - 1100 - 60), ["expired"]),
    "a plain strike by the others in the file": (
        [HEAD, f"{SPRING},buy,NFLX250919C1000,1,60,0,USD", f"{SPRING},buy,NVDA250919C300,1,1,0,USD"],
        100 * (close("NFLX", EXPIRY) - 1000 - 60) - 100, ["expired"]),
    "a call bought before a split and sold after it": (
        [HEAD, f"{SPRING},buy,NFLX251219C00900000,1,120,0,USD", "2025-12-01,sell,NFLX251219C00090000,10,18,0,USD"], 100 * (180 - 120), []),
    "a put bought before a split and sold after it": (
        [HEAD, f"{SPRING},buy,NFLX251219P01100000,1,30,0,USD", "2025-12-01,sell,NFLX251219P00110000,10,15,0,USD"], 100 * (150 - 30), []),
    "a call that ran out after a split": (
        [HEAD, f"{SPRING},buy,NFLX251219C00800000,1,190,0,USD"], 1000 * (close("NFLX", "2025-12-19") - 80) - 19000, ["expired"]),
    "a call restated by the broker before the split": (
        [HEAD, f"{SPRING},buy,NFLX251219C00090000,10,12,0,USD", "2025-12-01,sell,NFLX251219C00090000,10,18,0,USD"], 1000 * (18 - 12), []),
    "a night in New York on Singapore's clock": (
        ["Side,Symbol,Fill Qty,Fill Price,Fill Time,Platform Fees,Total,Currency", f'Buy,NVDA,10,{NVDA_JUNE},"Jun 11, 2025 03:30:00 SGT",0,0,USD',
         f'Buy,TSLA,1,{B},"Jun 20, 2025 10:30:00 ET",0,0,USD'], 10 * (NVDA + 0.03 * 0.7 - NVDA_JUNE) + END - B, []),
    "one section of an IBKR statement by itself": (
        ["Trades,Header,DataDiscriminator,Asset Category,Currency,Symbol,Date/Time,Quantity,T. Price,C. Price,Proceeds,Comm/Fee,Basis,Realized P/L,MTM P/L,Code",
         f'Trades,Data,Order,Stocks,USD,TSLA,"{SPRING}, 10:30:00",10,{A},{A},{-A * 10:.2f},-1,0,0,0,O'], 10 * (END - A) - 1, []),
    "one of three calls from last year assigned early": (
        statement(CALL, -3, 300, 200, fill(CALL, "2025-02-20", 1, 0, "A;C"), fill("NVDA", "2025-02-20", -100, 130, "A"), fill(CALL, "2025-02-28", 2, 0, "Ep")),
        10 * (END - A) - 1, ["carried", "other_large"]),
    "shares bought at the strike of a put that had run out": (
        statement(PUT, -1, 0, 100, fill(PUT, "2025-01-24", 1, 0, "Ep"), fill("NVDA", "2025-01-27", 100, 125, "O")),
        100 * (NVDA + 0.04 * 0.7 - 125) + 10 * (END - A) - 1, ["other_large"]),
    "shares bought at the strike of a put bought back later": (
        statement(PUT, -1, 0, 100, fill("NVDA", "2025-01-21", 100, 125, "O"), fill(PUT, "2025-01-23", 1, 0.5, "C")),
        100 * (NVDA + 0.04 * 0.7 - 125) + 10 * (END - A) - 1 - 50, ["other_large"]),
    "both sides of a split": (
        [HEAD, f"{EXPIRY},buy,NFLX,3,{close('NFLX', EXPIRY)},0,USD", f"2025-12-31,sell,NFLX,10,{NFLX / 10:.2f},0,USD"],
        3 * (NFLX - close("NFLX", EXPIRY)), []),
}

# Dividends of a share, after tax; the cases on TSLA and NFLX have none.
PAID = {"a call exercised far from the market": 100, "a covered call assigned": -100, "a call assigned early": -100}


def in_python(path: Path) -> dict[str, object]:
    return review(read(path.read_bytes()), PRICES, 2025).to_dict()


@pytest.mark.parametrize("engine", [in_python, javascript])
@pytest.mark.parametrize("name", CASES)
def test_a_file_comes_to_what_it_does_by_hand(name: str, engine: Callable[[Path], object], tmp_path: Path) -> None:
    lines, want, warned = CASES[name]
    path = tmp_path / "file.csv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    got = engine(path)
    assert isinstance(got, dict), got
    since = SUMMER if "early" in name else EXPIRY
    paid = 0.7 * sum(a for d, a in PRICES.dividends("NVDA") if d > date.fromisoformat(since)) * PAID.get(name, 0)
    # The table keeps weekly closes to about a fortieth of a percent.
    assert got["total"] == pytest.approx(want + paid, abs=0.02 + 0.002 * abs(want) + (15 if "expired" in warned else 0))
    assert [w["code"] for w in got["warnings"]] == warned
