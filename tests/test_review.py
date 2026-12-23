"""The trade review: the worked example, three formats of one account, every reader's odd rows, the
sums that must hold for any trades at all, the terminal statement and the OpenD route."""

from __future__ import annotations

import csv
import gzip
import io
import json
import logging
import math
import os
import re
import time
from collections import defaultdict
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import openpyxl
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from rich.cells import cell_len
from rich.console import Console

from futu_algo.cli import main
from futu_algo.errors import DataError
from futu_algo.i18n import LANGS, MESSAGES, set_lang, t
from futu_algo.market.costs import HKCostModel, USCostModel
from futu_algo.market.instrument import Instrument
from futu_algo.review import (
    PriceTable,
    PriceTables,
    Report,
    ReviewError,
    read,
    read_file,
    review,
    review_year,
)
from futu_algo.review import opend as opend_module
from futu_algo.review.fees import counter_currency, hk_fees, is_fund
from futu_algo.review.ledger import Ledger, Security, Trade
from futu_algo.review.opend import _Queries, read_opend
from futu_algo.review.render import render

FIXTURES = Path(__file__).parent / "fixtures" / "review"
FILES = ("futu-annual-2025.xlsx", "ibkr-activity-2025.csv", "futu-fills-2025.csv")


@pytest.fixture(autouse=True)
def english():
    set_lang("en")
    yield
    set_lang(None)


@pytest.fixture(scope="module")
def table() -> PriceTable:
    return PriceTable((FIXTURES / "prices-2025.bin").read_bytes())


@pytest.fixture(scope="module")
def reports(table: PriceTable) -> dict[str, Report]:
    return {name: review(read_file(FIXTURES / name), table) for name in FILES}


# --------------------------------------------------------------------------- helpers


def make_table(rows: dict[str, list[float | None]], *, year: int = 2025, grid: list[str] | None = None,
               splits: dict[str, Any] | None = None, dividends: dict[str, Any] | None = None,
               complete: bool = True, stale: dict[str, str] | None = None, spins: dict[str, Any] | None = None,
               built: str = "2099-01-01") -> bytes:
    """A small price table in the layout scripts/price_tables.py documents."""
    grid = grid or [f"{year - 1}-12-31", f"{year}-03-31", f"{year}-06-30", f"{year}-09-30", f"{year}-12-31"]
    n, g = len(rows), len(grid)
    codes = np.full((n, g), -32768, dtype="<i2")
    for i, row in enumerate(rows.values()):
        level = None
        for j, x in enumerate(row):
            if x is not None:
                now = round(math.log(x) * 2000)
                codes[i, j] = now if level is None else now - level
                level = now
    head = {
        "v": 1, "year": year, "built": built, "complete": complete, "grid": grid, "symbols": " ".join(rows), "scale": 2000,
        "splits": splits or {}, "dividends": dividends or {}, "stale": stale or {}, "spins": spins or {},
        "fx": {"HKD": [7.8] * g, "CNY": [7.2] * g},
        "index": {k: {"days": grid, "level": [100.0 + 5 * i for i in range(g)]} for k in ("VOO", "02800.HK")},
    }
    ends = [np.array([row[k] or math.nan for row in rows.values()], dtype="<f4").tobytes() for k in (0, -1)]
    raw = codes.astype("<u2")
    body = (raw & 255).astype(np.uint8).tobytes() + (raw >> 8).astype(np.uint8).tobytes()
    return gzip.compress(json.dumps(head).encode() + b"\n" + ends[0] + ends[1] + body)


def fills(*rows: str, head: str = "side,symbol,quantity,price,time,currency,total fees") -> Ledger:
    return read("\n".join([head, *rows]).encode())


def trade(key: str, side: int, qty: float, price: float, day: date, fee: float | None = 0.0) -> Trade:
    return Trade(day, "", Security(key, "US", key), 1 if side > 0 else -1, qty, price, 1.0, qty * price, fee, "USD")


ANNUAL = {
    "账户信息": ["姓名", "牛牛号", "账户号码", "账户名称", "年份"],
    "证券-持仓总览": ["时期类型", "日期", "品类", "账户名称", "账户号码", "代码名称", "交易所/市场", "币种", "数量/面值", "价格", "乘数",
                "应计利息", "市值"],
    "证券-资金总览": ["时期类型", "日期", "账户名称", "账户号码", "币种", "金额"],
    "证券-交易流水": ["成交时间", "账户名称", "账户号码", "品类", "代码名称", "交易所/市场", "方向", "交收日期", "币种", "数量/面值",
                "价格", "成交金额", "总费用", "变动金额"],
    "证券-资产进出": ["日期", "账户名称", "账户号码", "类型", "代码名称", "交易所/市场", "方向", "数量", "备注"],
    "证券-资金进出": ["日期", "账户名称", "账户号码", "类型", "方向", "币种", "变动金额", "备注"],
}


def annual(rows: dict[str, list[dict[str, Any]]], owner: str = "陳大文") -> bytes:
    """A Futu annual statement holding ``rows``, each naming only the columns it fills."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title, heads in ANNUAL.items():
        ws = wb.create_sheet(title)
        ws.append(heads)
        for row in rows.get(title, [{"姓名": owner, "年份": "2025"}] if title == "账户信息" else []):
            assert set(row) <= set(heads), set(row) - set(heads)
            ws.append([row.get(h) for h in heads])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def deal(when: str, code: str, side: str, qty: float, price: float, amount: float, fee: float = 0.0, *, kind: str = "证券",
         market: str = "US", ccy: str = "USD", account: str = "1") -> dict[str, Any]:
    return {"成交时间": when, "账户号码": account, "品类": kind, "代码名称": code, "交易所/市场": market, "方向": side, "币种": ccy,
            "数量/面值": qty, "价格": price, "成交金额": amount, "总费用": fee}


def held(which: str, code: str, qty: float, price: float, *, kind: str = "证券", market: str = "US", ccy: str = "USD",
         mult: float = 1, account: str = "1") -> dict[str, Any]:
    return {"时期类型": which, "日期": "20241231" if which == "期初" else "20251231", "品类": kind, "账户号码": account,
            "代码名称": code, "交易所/市场": market, "币种": ccy, "数量/面值": qty, "价格": price, "乘数": mult, "市值": qty * price * mult}


def cash(which: str, amount: float, ccy: str = "USD", account: str = "1") -> dict[str, Any]:
    return {"时期类型": which, "日期": "20241231" if which == "期初" else "20251231", "账户号码": account, "币种": ccy,
            "金额": amount}


def codes(r: Report) -> list[str]:
    return [w["code"] for w in r.warnings]


def adds_up(r: Report) -> None:
    near = {"abs": 1e-6 * (1 + r.turnover)}
    assert math.fsum(x["score"] for x in r.trades) == pytest.approx(r.total, **near)
    assert math.fsum(r.parts.values()) == pytest.approx(r.total, **near)
    assert math.fsum(x["score"] for x in r.stocks) == pytest.approx(r.total, **near)
    assert r.curve[0][1] == 0
    assert r.curve[-1][1] == pytest.approx(r.total, **near)


# --------------------------------------------------------------------------- the numbers


def test_worked_example(table):
    r = review(fills("SELL,01211.HK,1000,380,2025-05-20 10:00:00,HKD,500", "BUY,01211.HK,3000,120,2025-07-15 10:00:00,HKD,480"),
               table)
    assert r.base == "HKD"
    sell, buy = r.trades
    assert sell["score"] == pytest.approx(89_114.04, abs=0.005)
    assert buy["score"] == pytest.approx(-74_430, abs=0.005)
    assert r.total == pytest.approx(14_684.04, abs=0.005)
    assert r.parts["trips_won"] == pytest.approx(15_664.04, abs=0.005)
    assert r.parts["fees"] == -980
    assert (r.parts["trips_lost"], r.parts["kept"], r.parts["sold"]) == (0, 0, 0)
    assert r.holds["m3"] == {"trips": 1, "won": 1, "pnl": pytest.approx(14_684.04, abs=0.005)}
    adds_up(r)


def test_the_three_formats_of_one_account_agree(reports):
    first, *others = reports.values()
    for r in others:
        assert r.counts == first.counts
        assert r.total == pytest.approx(first.total, abs=0.01)
        assert r.parts == pytest.approx(first.parts, abs=0.01)
        assert r.index == pytest.approx(first.index, abs=0.01)
        assert [d for d, _ in r.curve] == [d for d, _ in first.curve]
        assert [g for _, g in r.curve] == pytest.approx([g for _, g in first.curve], abs=0.01)
        for a, b in zip(r.trades, first.trades, strict=True):
            same = ("day", "time", "key", "side", "qty", "price", "ccy")
            assert [a[k] for k in same] == [b[k] for k in same]
            assert a["score"] == pytest.approx(b["score"], abs=0.01)
    assert first.total == pytest.approx(-338_865.99, abs=0.01)
    assert first.counts == {"trades": 56, "buys": 26, "sells": 30, "stocks": 11, "options": 3, "skipped": 0}
    for r in reports.values():
        adds_up(r)
        assert r.warnings == []


def test_the_two_statements_agree_on_the_account(reports):
    futu, ibkr = (reports[k].account for k in FILES[:2])
    assert reports[FILES[2]].account is None
    assert futu is not None and ibkr is not None
    for k in ("open", "close", "external", "profit", "nothing", "other", "capital"):
        assert futu[k] == pytest.approx(ibkr[k], abs=1)
    assert futu["pct"] == pytest.approx(ibkr["pct"], abs=1e-6)
    assert futu["profit"] == pytest.approx(futu["nothing"] + reports[FILES[0]].total + futu["other"], abs=1e-6)


def test_the_rest_of_the_account_is_interest_and_handling_charges(reports, table):
    ledger = read_file(FIXTURES / FILES[0])
    known = sum(f.amount * (table.rate(f.ccy, "HKD", table.end) or 0) for f in ledger.flows if f.kind in ("interest", "other"))
    account = reports[FILES[0]].account
    assert account is not None
    assert account["other"] == pytest.approx(known, abs=1)


def test_json_has_the_fields_the_site_uses(reports):
    d = reports[FILES[0]].to_dict()
    assert list(d) == ["year", "start", "end", "complete", "source", "base", "counts", "total", "turnover", "per_turnover",
                       "right", "parts", "curve", "index", "after_sell", "holds", "without_worst", "stocks", "trades",
                       "costs", "account", "warnings"]
    assert (d["year"], d["start"], d["end"], d["source"]) == (2025, "2024-12-31", "2025-12-31", "futu-annual")
    assert set(d["parts"]) == {"trips_won", "trips_lost", "kept", "sold", "fees"}
    assert set(d["after_sell"]) == {"n", "up", "missed", "dodged", "rows"}
    assert set(d["stocks"][0]) == {"key", "name", "trades", "score", "fees", "turnover", "end_mark", "marked_by"}
    assert set(d["trades"][0]) == {"i", "day", "time", "key", "name", "side", "qty", "price", "ccy", "value", "fee", "score",
                                   "after"}
    assert set(d["account"]) == {"open", "close", "external", "profit", "nothing", "other", "capital", "pct"}
    assert set(d["account"]["pct"]) == {"you", "nothing", "VOO", "02800.HK"}
    json.dumps(d, allow_nan=False)


def test_after_sell_and_without_worst(reports):
    r = reports[FILES[0]]
    s = r.after_sell
    assert s["n"] == 28  # the thirty sales less two of options
    assert s["missed"] - s["dodged"] == pytest.approx(sum(x["later"] for x in s["rows"]))
    assert [x["later"] for x in s["rows"]] == sorted((x["later"] for x in s["rows"]), reverse=True)
    worst = sorted(x["score"] for x in r.trades)
    assert r.without_worst is not None
    k = r.without_worst["k"]
    assert r.without_worst["total"] == pytest.approx(r.total - sum(worst[:k]))
    assert r.total - sum(worst[:k - 1]) < 0 <= r.without_worst["total"]


# --------------------------------------------------------------------------- sums that hold for any trades

SPLITS = {"AAA": [["2025-05-05", 4.0]], "BBB": [["2025-04-01", 0.1], ["2025-10-10", 2.0]]}
DIVIDENDS = {"AAA": [["2025-02-10", 0.8], ["2025-05-05", 0.2], ["2025-11-11", 0.25]], "CCC": [["2025-08-08", 1.5]]}
BIG = PriceTable(make_table(
    {"AAA": [100.0, 120.0, 33.0, 35.0, 31.5], "BBB": [2.0, 1.5, 18.0, 22.0, 9.75], "CCC": [None, None, 50.0, 48.0, 61.25]},
    splits=SPLITS, dividends=DIVIDENDS))

some_trades = st.lists(
    st.tuples(st.sampled_from(["AAA", "BBB", "CCC", "ZZZ"]), st.sampled_from([1, -1]), st.integers(1, 500),
              st.integers(20, 300), st.integers(1, 365), st.integers(0, 2000)),
    min_size=1, max_size=25,
)


def _from(drawn: list[tuple[str, int, int, int, int, int]]) -> Ledger:
    trades = [trade(k, side, qty, price / 2, date(2024, 12, 31) + timedelta(days=d), fee / 100)
              for k, side, qty, price, d, fee in drawn]
    return Ledger("fills", "USD", sorted(trades, key=lambda x: x.day))


@settings(max_examples=150, deadline=None)
@given(some_trades)
def test_every_way_of_adding_it_up_gives_the_total(drawn):
    adds_up(review(_from(drawn), BIG))


@settings(max_examples=150, deadline=None)
@given(some_trades)
def test_the_total_is_the_account_with_the_trades_less_the_account_without(drawn):
    """Replay the trades as cash and shares, day by day, with the splits and dividends as they fell.
    Trades a day from a split are left to a test of their own: their price says which side they are on."""
    beside = {(k, (date.fromisoformat(d) - date(2024, 12, 31)).days + n) for k in SPLITS for d, _ in SPLITS[k] for n in (-1, 0, 1)}
    drawn = [x for x in drawn if (x[0], x[4]) not in beside]
    if not drawn:
        return
    ledger = _from(drawn)
    r = review(ledger, BIG)
    left = {(w["key"], w["day"], w["price"]) for w in r.warnings if w["code"] == "price_left"}
    marks = {x["key"]: x["end_mark"] for x in r.stocks}
    matched = marks.keys() - {w["key"] for w in r.warnings if w["code"] == "mismatch"}
    money = 0.0
    shares: dict[str, float] = defaultdict(float)
    for n in range(1, 366):
        day = date(2024, 12, 31) + timedelta(days=n)
        for k in matched:
            for d, ratio in SPLITS.get(k, []):
                shares[k] *= ratio if d == day.isoformat() else 1
            for d, amount in DIVIDENDS.get(k, []):
                money += shares[k] * amount * 0.7 if d == day.isoformat() else 0
        for x in ledger.trades:
            if x.day == day and (x.key, x.day, x.price) not in left:
                money -= x.side * x.value + (x.fee or 0)
                shares[x.key] += x.side * x.qty
    ended = money + sum(q * marks[k] for k, q in shares.items() if q)
    assert r.total == pytest.approx(ended, abs=1e-6 * (1 + r.turnover))


@settings(max_examples=60, deadline=None)
@given(some_trades)
def test_trip_counts_and_sales_are_consistent(drawn):
    r = review(_from(drawn), BIG)
    assert r.after_sell["n"] <= r.counts["sells"]
    assert all(h["won"] <= h["trips"] for h in r.holds.values())
    assert r.counts["buys"] + r.counts["sells"] == r.counts["trades"] == len(drawn) - codes(r).count("price_left")
    assert r.parts["trips_won"] >= 0 >= r.parts["trips_lost"]


# --------------------------------------------------------------------------- marks


def test_a_split_between_two_trades_changes_nothing():
    r = review(fills("BUY,AAA,10,120,2025-04-01,USD,0", "SELL,AAA,40,33,2025-06-30,USD,0"), BIG)
    assert r.parts["trips_won"] == pytest.approx(40 * (33 - 30) + 40 * 0.2 * 0.7)
    assert r.parts["kept"] == r.parts["sold"] == 0


def test_a_trade_on_the_split_date_is_in_new_shares():
    r = review(fills("BUY,AAA,40,30,2025-05-05,USD,0"), BIG)
    assert r.total == pytest.approx(40 * (31.5 - 30 + 0.25 * 0.7))


def test_a_stock_the_table_does_not_know_uses_the_last_trade_price():
    r = review(fills("BUY,ZZZ,10,5,2025-02-03,USD,0", "BUY,ZZZ,10,7,2025-05-05,USD,0"), BIG)
    assert r.total == pytest.approx(20)
    assert r.stocks[0]["marked_by"] == "last"
    assert r.warnings == [{"code": "unpriced", "key": "ZZZ"}]
    # Sold in full, the end price is not needed and there is nothing to warn about.
    flat = review(fills("BUY,ZZZ,10,5,2025-02-03,USD,0", "SELL,ZZZ,10,7,2025-05-05,USD,0"), BIG)
    assert flat.total == pytest.approx(20)
    assert flat.warnings == []


def test_warnings_about_stocks_are_one_for_each():
    r = review(fills("BUY,ZZZ,10,5,2025-02-03,USD,0", "BUY,AAA,10,3,2025-02-03,USD,0",
                     "BUY,TSLA260116C00300000,1,5,2025-02-03,USD,0"), BIG)
    assert r.warnings == [
        {"code": "mismatch", "key": "AAA"}, {"code": "unpriced", "key": "ZZZ"},
        {"code": "unpriced", "key": "TSLA 260116 C 300"}]
    said = [x for x in " ".join(printed(r).split()).split(". ") if "No price at the end" in x]
    assert len(said) == 1
    assert "ZZZ, TSLA 260116 C 300" in said[0]


def test_after_is_empty_when_the_only_mark_is_the_last_trade():
    r = review(fills("BUY,ZZZ,10,5,2025-02-03,USD,0", "BUY,ZZZ,10,7,2025-05-05,USD,0", "BUY,CCC,10,49,2025-07-07,USD,0",
                     "BUY,AAA250321C00110000,1,3.5,2025-02-03,USD,0"), BIG)
    after = {(x["key"], x["price"]): x["after"] for x in r.trades}
    assert after[("ZZZ", 5)] is None and after[("ZZZ", 7)] is None
    assert after[("CCC", 49)] == pytest.approx((61.25 + 1.5 * 0.7 - 49) / 49)
    # 120 at the close nearest the expiry.
    assert after[("AAA 250321 C 110", 3.5)] == pytest.approx((10 - 3.5) / 3.5, abs=0.02)


def test_a_code_that_means_something_else_is_not_marked_with_the_table():
    r = review(fills("BUY,AAA,10,3,2025-02-03,USD,0"), BIG)
    assert codes(r) == ["mismatch"]
    assert r.total == 0


def test_short_selling_scores_the_fall():
    r = review(fills("Sell Short,CCC,100,60,2025-07-01,USD,1", "Buy to Cover,CCC,100,50,2025-07-21,USD,1"), BIG)
    assert r.total == pytest.approx(998)
    assert r.parts["trips_won"] == pytest.approx(1000)
    assert r.holds["m1"]["trips"] == 1
    short = review(fills("Sell Short,CCC,100,60,2025-07-01,USD,1"), BIG)
    # The short pays the dividend that falls while it is open.
    assert short.total == pytest.approx(100 * (60 - 61.25 - 1.5 * 0.7) - 1)
    assert short.parts["sold"] == pytest.approx(short.total + 1)


def test_an_option_past_expiry_is_worth_what_its_stock_says():
    r = review(fills("BUY,AAA250321C00110000,2,3.5,2025-02-03,USD,1"), BIG)
    assert r.trades[0]["key"] == "AAA 250321 C 110"
    assert r.total == pytest.approx(-701 + 2000, abs=2)
    assert codes(r) == ["expired"]
    out = review(fills("BUY,AAA250321C00150000,2,3.5,2025-02-03,USD,1"), BIG)
    assert (out.total, codes(out)) == (pytest.approx(-701), [])
    assert r.stocks[0]["marked_by"] == "expired"
    assert r.after_sell["n"] == 0
    adds_up(r)


def test_trades_after_the_table_ends_are_left_out():
    half = PriceTable(make_table({"AAA": [100.0, 120.0]}, grid=["2024-12-31", "2025-03-28"], complete=False))
    r = review(fills("BUY,AAA,1,110,2025-02-03,USD,0", "BUY,AAA,1,110,2025-04-03,USD,0"), half)
    assert r.counts["trades"] == 1
    assert r.warnings == [{"code": "after_table", "n": 1}]
    assert "Trades after 2025-03-28 are not counted (1)" in printed(r)


def test_a_stopped_stock_is_named():
    blob = make_table({"AAA": [10.0, 9.0, 8.0, 8.0, 8.0]}, stale={"AAA": "2025-06-30"})
    r = review(fills("BUY,AAA,1,9,2025-02-03,USD,0"), PriceTable(blob))
    assert r.warnings == [{"code": "stale", "key": "AAA"}]


def test_the_year_is_the_latest_with_trades():
    ledger = fills("BUY,AAA,1,110,2024-02-03,USD,0", "BUY,AAA,1,110,2025-05-06,USD,0")
    asked: list[int] = []

    def load(year: int) -> PriceTable:
        asked.append(year)
        return PriceTable(make_table({"AAA": [100.0] * 5}, year=year))

    assert review_year(ledger, load).year == 2025
    assert review_year(ledger, load, 2024).counts["trades"] == 1
    assert asked == [2025, 2024]
    with pytest.raises(ReviewError, match="2024, 2025") as e:
        review_year(ledger, load, 2023)
    assert e.value.code == "no_trades_year"
    with pytest.raises(ReviewError):
        review(ledger, BIG, 2024)


# --------------------------------------------------------------------------- the price table


def test_the_table_reads_back_what_was_written(table):
    assert (table.year, table.start, table.end, table.complete) == (2025, date(2024, 12, 31), date(2025, 12, 31), True)
    assert table.closes("01211.HK")[-1] == 95.35
    assert table.split_factor("01211.HK", date(2025, 6, 9)) == 3
    assert table.split_factor("01211.HK", date(2025, 6, 10)) == 1
    assert dict(table.dividends("01211.HK"))[date(2025, 6, 10)] == pytest.approx(1.44532)
    small = PriceTable(make_table({"CCC": [None, None, 50.0, 48.0, 61.25]}))
    assert small.closes("CCC") == [None, None, pytest.approx(50, rel=1e-3), pytest.approx(48, rel=1e-3), 61.25]


@pytest.mark.parametrize("blob", [b"", b"nonsense", gzip.compress(b"{}\n"), make_table({"A": [1.0] * 5})[:-30]])
def test_a_damaged_table_says_so(blob):
    with pytest.raises(ReviewError) as e:
        PriceTable(blob)
    assert e.value.code == "table_bad"


def test_a_table_in_a_newer_format_asks_for_an_update():
    head, _, body = gzip.decompress(make_table({"A": [1.0] * 5})).partition(b"\n")
    with pytest.raises(ReviewError) as e:
        PriceTable(gzip.compress(json.dumps({**json.loads(head), "v": 2}).encode() + b"\n" + body))
    assert e.value.code == "table_format"


def test_tables_are_fetched_once_and_the_current_year_again_after_a_day(tmp_path):
    asked: list[str] = []
    blobs = {2024: make_table({"AAA": [1.0] * 5}, year=2024), 2025: make_table({"AAA": [1.0] * 5}, complete=False)}

    def fetch(url: str) -> bytes:
        asked.append(url.rsplit("/", 1)[1])
        return blobs[int(url[-8:-4])]

    tables = PriceTables(cache=tmp_path, fetch=fetch)
    for _ in range(2):
        assert tables.load(2024).year == 2024
        assert tables.load(2025).year == 2025
    assert asked == ["prices-2024.bin", "prices-2025.bin"]
    old = time.time() - 21 * 3600
    for year in blobs:
        os.utime(tmp_path / f"prices-{year}.bin", (old, old))
    tables.load(2024)
    tables.load(2025)
    assert asked[2:] == ["prices-2025.bin"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["prices-2024.bin", "prices-2025.bin"]


def test_last_years_table_is_fetched_again_until_the_middle_of_january(tmp_path):
    built = "2026-01-02"
    tables = PriceTables(cache=tmp_path, fetch=lambda url: make_table({"AAA": [1.0] * 5}, built=built))
    assert not tables.load(2025).settled
    os.utime(tmp_path / "prices-2025.bin", (0, 0))
    built = "2026-01-15"
    assert tables.load(2025).settled


def test_without_a_year_january_opens_on_the_one_just_finished():
    def opened(*days: str) -> int:
        ledger = fills(*(f"BUY,AAA,1,10,{d} 10:00:00,USD,0" for d in days))
        return review_year(ledger, lambda y: PriceTable(make_table({"AAA": [10.0] * 5}, year=y))).year

    assert opened("2024-05-06", "2025-01-06") == 2024
    assert opened("2024-05-06", "2025-02-27") == 2024
    assert opened("2024-05-06", "2025-03-03") == 2025
    assert opened("2025-01-06") == 2025
    assert opened("2023-05-08", "2025-01-06") == 2025


def test_without_a_connection_the_cached_table_is_used(tmp_path):
    def down(url: str) -> bytes:
        raise DataError("no route")

    with pytest.raises(ReviewError) as e:
        PriceTables(cache=tmp_path, fetch=down).load(2025)
    assert e.value.code == "table_fetch"

    def absent(url: str) -> bytes:
        raise DataError("billpwchan.github.io: HTTP Error 404: Not Found")

    with pytest.raises(ReviewError) as e:
        PriceTables(cache=tmp_path, fetch=absent).load(2015)
    assert e.value.code == "table_none"
    with pytest.raises(ReviewError) as e:
        PriceTables(cache=tmp_path, offline=True).load(2025)
    assert e.value.code == "table_offline"
    path = tmp_path / "prices-2025.bin"
    path.write_bytes(make_table({"AAA": [1.0] * 5}, complete=False))
    os.utime(path, (0, 0))
    assert PriceTables(cache=tmp_path, fetch=down).load(2025).year == 2025
    assert PriceTables(cache=tmp_path, offline=True, fetch=down).load(2025).year == 2025
    with pytest.raises(ReviewError) as e:
        PriceTables(tmp_path / "elsewhere").load(2025)
    assert e.value.code == "table_folder"


def test_hong_kong_names_come_in_the_readers_language(tmp_path):
    names = json.dumps({"00700": ["TENCENT", "腾讯控股", "騰訊控股"]}).encode()
    tables = PriceTables(cache=tmp_path, fetch=lambda url: names)
    assert [tables.hk_names(x)["00700.HK"] for x in LANGS] == ["TENCENT", "腾讯控股", "騰訊控股"]
    (tmp_path / "names-hk.json").write_text("<html>")
    assert PriceTables(cache=tmp_path, offline=True).hk_names("en") == {}


# --------------------------------------------------------------------------- lists of fills


def test_newest_first_is_turned_over():
    rows = ["SELL,AAA,1,3,2025-03-03,USD,0", "BUY,AAA,1,2,2025-03-03,USD,0", "BUY,AAA,1,1,2025-02-03,USD,0"]
    assert [x.price for x in fills(*rows).trades] == [1, 2, 3]
    assert [x.price for x in fills(*rows[::-1]).trades] == [1, 2, 3]


@pytest.mark.parametrize("codec", ["utf-8", "utf-8-sig", "gb18030", "utf-16"])
def test_simplified_exports_in_any_encoding(codec):
    text = "方向,代码,名称,交易状态,成交数量,成交价格,成交时间,币种\n买入,00700,腾讯控股,全部成交,100,500,2025-03-03 10:00:00,港元\n"
    x = read(text.encode(codec)).trades[0]
    assert (x.key, x.security.name, x.side, x.ccy, x.fee) == ("00700.HK", "腾讯控股", 1, "HKD", None)


def test_traditional_exports_in_big5():
    text = "方向,代碼,名稱,交易狀態,成交數量,成交價格,成交時間,幣種\n賣出,00700,騰訊控股,全部成交,100,500,2025-03-03 10:00:00,港元\n"
    x = read(text.encode("big5hkscs")).trades[0]
    assert (x.key, x.security.name, x.side) == ("00700.HK", "騰訊控股", -1)


def test_cancelled_orders_are_not_trades():
    led = fills("BUY,AAA,Cancelled,10,110,2025-02-03", "BUY,AAA,Filled,5,110,2025-02-03",
                "BUY,AAA,Partially cancelled,3,110,2025-02-04", "BUY,AAA,Cancelled,0,0,2025-02-05",
                head="side,symbol,status,filled qty,price,time")
    # That column counts what was filled, whatever became of the rest of the order.
    assert [x.qty for x in led.trades] == [10, 5, 3]
    assert [s.why for s in led.skipped] == ["cancelled"]
    led = fills("BUY,AAA,Cancelled,10,110,2025-02-03", "BUY,AAA,Filled,5,110,2025-02-03",
                head="side,symbol,status,quantity,price,time")
    assert [x.qty for x in led.trades] == [5]
    assert [s.why for s in led.skipped] == ["cancelled"]


def test_the_skipped_warning_is_only_about_rows_that_were_not_read():
    head = "side,symbol,status,quantity,price,time,total fees"
    kept, cancelled, bad = "BUY,AAA,Filled,5,110,2025-02-03,0", "BUY,AAA,Cancelled,10,110,2025-02-03,0", "HOLD,AAA,Filled,5,110,2025-02-03,0"
    assert review(fills(kept, cancelled, head=head), BIG).warnings == []
    r = review(fills(kept, cancelled, bad, head=head), BIG)
    assert r.warnings == [{"code": "skipped", "n": 1, "why": {"side": 1}}]


def test_an_order_with_its_fills_underneath_counts_by_the_fills():
    led = fills("买入,00700,腾讯控股,全部成交,300,500,2025-03-03 10:00:00,30", ",,,,100,499,2025-03-03 10:00:01,",
                ",,,,200,500.5,2025-03-03 10:00:02,", head="方向,代码,名称,交易状态,成交数量,成交价格,成交时间,合计费用")
    assert [(x.qty, x.price) for x in led.trades] == [(100, 499), (200, 500.5)]
    assert sum(x.fee or 0 for x in led.trades) == pytest.approx(30)
    assert len({x.order for x in led.trades}) == 1


def test_without_a_fee_column_stocks_pay_futus_plan_and_options_nothing(table):
    led = fills("BUY,700,100,500,2025-03-03 10:00:00", "BUY,NVDA,10,120,2025-03-03 11:00:00",
                "SELL,NVDA,30,120,2025-03-04 11:00:00", "BUY,NVDA250516P00095000,1,5,2025-03-05 11:00:00",
                head="side,symbol,quantity,price,time")
    r = review(led, table)
    law = HKCostModel().fees("BUY", 1, 50_000, Instrument("HK.00700"), date(2025, 3, 3))
    assert r.trades[0]["fee"] == pytest.approx(law.total)
    assert r.costs["hk"]["stamp"] == pytest.approx(50)
    usd = table.rate("USD", r.base, table.end)
    nvda = Instrument("US.NVDA")
    assert r.trades[1]["fee"] == pytest.approx(USCostModel().fees("BUY", 10, 120, nvda, date(2025, 3, 3)).total * usd)
    assert r.trades[2]["fee"] == pytest.approx(USCostModel().fees("SELL", 30, 120, nvda, date(2025, 3, 4)).total * usd)
    assert r.trades[3]["fee"] == 0
    assert {"code": "fees_missing", "n": 4} in r.warnings


def test_a_us_order_is_charged_once_however_many_fills_it_took(table):
    head = "side,symbol,name,status,filled qty,price,time"
    led = fills("BUY,NVDA,,Filled,30,120,2025-03-03 10:00:00", ",,,,10,120,2025-03-03 10:00:00", ",,,,20,120,2025-03-03 10:00:01",
                head=head)
    r = review(led, table)
    usd = table.rate("USD", r.base, table.end)
    whole = USCostModel().fees("BUY", 30, 120, Instrument("US.NVDA"), date(2025, 3, 3)).total * usd
    assert [x["fee"] for x in r.trades] == pytest.approx([whole / 3, whole * 2 / 3])


def test_a_blank_fee_is_a_missing_fee():
    led = fills("BUY,AAA,1,110,2025-02-03,USD,", "BUY,AAA,1,110,2025-02-04,USD,0")
    assert [x.fee for x in led.trades] == [None, 0]


def test_the_minimum_fee_is_charged_once_an_order(table):
    head = "方向,代码,名称,交易状态,成交数量,成交价格,成交时间"
    one = review(fills("买入,700,,全部成交,200,500,2025-03-03 10:00:00", head=head), table)
    two = review(fills("买入,700,,全部成交,200,500,2025-03-03 10:00:00", ",,,,100,500,2025-03-03 10:00:00",
                       ",,,,100,500,2025-03-03 10:00:01", head=head), table)
    assert two.counts["trades"] == 2
    assert two.costs["hk"]["broker"] == pytest.approx(one.costs["hk"]["broker"])


@pytest.mark.parametrize(("cell", "ccy", "key"), [
    ("700", "HKD", "00700.HK"), ("00700", "", "00700.HK"), ("0700.HK", "", "00700.HK"), ("HK.00700", "", "00700.HK"),
    ("00700(腾讯控股)", "HKD", "00700.HK"), ("00700 腾讯控股", "HKD", "00700.HK"), ("US.AAPL", "", "AAPL"), ("AAPL.US", "", "AAPL"),
    ("BRK B", "USD", "BRK.B"), ("BRK/B", "USD", "BRK.B"), ("BRK.B", "USD", "BRK.B"), ("AAPL250117C00200000", "USD", "AAPL 250117 C 200"),
    ("US.AAPL250117C200000", "", "AAPL 250117 C 200"), ("AAPL 17JAN25 200 C", "USD", "AAPL 250117 C 200"),
    ("AAPL 01/17/2025 200.00 C", "USD", "AAPL 250117 C 200"), ("600519", "CNH", "600519.CNY"), ("AAPL", "HKD", "AAPL.HKD"),
    ("HKEX:700", "", "00700.HK"), ("NASDAQ:AAPL", "", "AAPL"),
])
def test_symbols(cell, ccy, key):
    assert fills(f"BUY,{cell},1,1,2025-02-03,{ccy},0").trades[0].key == key


def test_a_hong_kong_option_needs_an_amount_to_show_its_contract_size():
    head = "side,symbol,quantity,price,amount,time,currency"
    x = fills("BUY,TCH250128C400000,2,5,1000,2025-01-03,HKD", head=head).trades[0]
    assert (x.key, x.security.market, x.mult) == ("TCH 250128 C 400", "HK", 100)
    led = fills("BUY,TCH250128C400000,2,5,,2025-01-03,HKD", "BUY,AAPL,1,200,,2025-01-03,USD", head=head)
    assert [s.why for s in led.skipped] == ["multiplier"]


def test_other_brokers_sides_and_dates():
    led = fills("YOU BOUGHT,AAPL,10,200,13/02/2025", "YOU SOLD,AAPL,5,210,03/03/2025", "Dividend,AAPL,1,1,04/03/2025",
                head="Action,Symbol,Quantity,Price,Trade Date")
    assert [(x.side, x.day) for x in led.trades] == [(1, date(2025, 2, 13)), (-1, date(2025, 3, 3))]
    assert [s.why for s in led.skipped] == ["side"]
    signed = fills("AAPL,-5,210,2025-03-03", "AAPL,10,200,2025-02-03", head="Symbol,Quantity,Price,Date")
    assert [(x.side, x.qty) for x in signed.trades] == [(1, 10), (-1, 5)]


def test_an_amount_net_of_fees_is_not_the_gross_amount():
    x = fills("BUY,AAPL,10,200,2001.5,1.5,2025-02-03", head="side,symbol,quantity,price,amount,fees,date").trades[0]
    assert (x.value, x.fee) == (2000, 1.5)


def test_quotes_thousands_and_written_out_dates():
    out = io.StringIO()
    csv.writer(out).writerows([["Side", "Symbol", "Quantity", "Price", "Amount", "Date"],
                               ["Buy", "AAPL", "1,000", "$200.50", "$200,500.00", "Feb 3, 2025"]])
    x = read(out.getvalue().encode()).trades[0]
    assert (x.qty, x.price, x.value, x.day) == (1000, 200.5, 200_500, date(2025, 2, 3))


def test_counters_and_funds():
    assert [counter_currency(c) for c in ("00700", "80700", "09001", "09834", "09988")] == ["HKD", "CNY", "USD", "USD", "HKD"]
    assert is_fund("02800") and not is_fund("00700")


# --------------------------------------------------------------------------- what must not slip into the total

PLAIN = "date,side,symbol,quantity,price,fee,currency"


def test_totals_and_notes_under_the_fills_are_not_fills():
    led = fills("2025-02-03,buy,AAPL,10,230,1,USD", "Total,,,10,,1,USD", "合计：,,,10,,1,USD", "2025-02-28,,Grand Total,10,230,1,USD",
                "小計,,,10,230,1,USD", "Exported for you,,,,,,", "something,,,odd,,,", head=PLAIN)
    assert [x.qty for x in led.trades] == [10]
    assert [(s.row, s.why) for s in led.skipped] == [(8, "row")]


@pytest.mark.parametrize(("rows", "qty"), [
    ((",,,60,201,2025-02-03 10:01:00,",), [40, 60]),  # the order's own row holds its first fill
    ((",,,15,200,2025-02-03 10:00:00,", ",,,25,200,2025-02-03 10:01:00,"), [15, 25]),  # or adds up the ones below
    ((",,,40,201,2025-02-03 10:01:00,80@200.5",), [40]),
])
def test_the_orders_own_row_is_a_fill_unless_it_adds_up_the_others(rows, qty):
    head = "side,symbol,order qty,filled qty,fill price,fill time,total fees"
    led = fills("BUY,AAPL,100,40,200,2025-02-03 10:00:00,2", *rows, head=head)
    assert [x.qty for x in led.trades] == qty
    assert math.fsum(x.fee or 0 for x in led.trades) == pytest.approx(2)


def test_a_partly_filled_order_counts_its_fills_and_not_what_it_asked_for():
    led = fills("2025-02-03,buy,AAPL,100,210,2,USD,Partially Filled", "2025-02-03,,,60,209,,,", head=PLAIN + ",status")
    assert [(x.qty, x.price) for x in led.trades] == [(60, 209)]


def test_the_filled_count_beside_the_average_price_says_what_was_filled():
    row = "BUY,AAPL,100,210,2025-02-03,USD,2,{},{}"
    led = fills(row.format("Cancelled", "40@200.5"), row.format("Filled", "100@209"), row.format("Cancelled", "0@0.00"),
                head="side,symbol,quantity,price,time,currency,total fees,status,Filled@Avg Price")
    assert [(x.qty, x.price) for x in led.trades] == [(40, 200.5), (100, 209)]
    assert [s.why for s in led.skipped] == ["cancelled"]


@pytest.mark.parametrize(("status", "why"), [
    ("Filled", None), ("全部成交", None), ("已成交", None), ("", None), ("Executed", None), ("已失效", "cancelled"), ("已刪除", "cancelled"),
    ("Not Filled", "cancelled"), ("Inactive", "cancelled"), ("Withdrawn", "cancelled"), ("Open", "cancelled"), ("已提交", "cancelled"),
    ("Partially Filled", "status"), ("部成部撤", "status"), ("部分成交已撤单", "status"), ("Whatever", "status"),
])
def test_without_a_filled_quantity_only_a_known_status_counts(status, why):
    asked = fills(f"2025-02-03,buy,AAPL,10,230,1,USD,{status}", head=PLAIN + ",status") if why is None else fills(
        f"2025-02-03,buy,AAPL,10,230,1,USD,{status}", "2025-02-03,buy,MSFT,1,400,1,USD,Filled", head=PLAIN + ",status")
    assert [s.why for s in asked.skipped] == ([] if why is None else [why])
    filled = fills(f"2025-02-03,buy,AAPL,10,230,1,USD,{status}", head=PLAIN.replace("quantity", "filled qty") + ",status")
    assert len(filled.trades) == 1


def test_a_traditional_status_column_is_read():
    row = "2025-02-03,buy,AAPL,10,230,1,USD,{}"
    led = fills(row.format("已撤單"), row.format("全部成交"), head=PLAIN + ",訂單狀態")
    assert (len(led.trades), [s.why for s in led.skipped]) == (1, ["cancelled"])


@pytest.mark.parametrize("name", ["费用", "費用", "交易费用", "交易費用", "手续费", "手續費", "总费用", "總費用"])
def test_every_name_of_the_fee_column(name):
    assert fills("2025-02-03,buy,700,100,500,9", head=f"date,side,symbol,quantity,price,{name}").trades[0].fee == 9


def test_a_hong_kong_code_says_its_currency():
    led = fills("2025-02-03,buy,80700,100,350", "2025-02-03,buy,09834,100,30", "2025-02-03,buy,700,100,500",
                head="date,side,symbol,quantity,price")
    assert [x.ccy for x in led.trades] == ["CNY", "USD", "HKD"]


def test_us_trades_on_a_hong_kong_clock_go_back_to_new_yorks_day():
    led = fills("2025-03-04 02:00:00,buy,AAPL,10,230,1,USD", "2025-03-04 22:30:00,sell,AAPL,10,231,1,USD",
                "2025-03-04 10:00:00,buy,700,100,500,1,HKD", head=PLAIN)
    assert [(x.key, x.day.isoformat(), x.time) for x in led.trades] == [
        ("AAPL", "2025-03-03", "14:00:00"), ("00700.HK", "2025-03-04", "10:00:00"), ("AAPL", "2025-03-04", "10:30:00")]
    late = "2025-03-04 02:00:00{},buy,AAPL,10,230,1,USD"
    there = fills(late.format(""), *(f"2025-03-0{d} 11:30:00,sell,AAPL,5,231,1,USD" for d in (4, 5)), head=PLAIN)
    assert there.trades[0].day == date(2025, 3, 4)
    for said in (" EST", "Z", " +08:00", " 美东"):
        assert fills(late.format(said), head=PLAIN).trades[0].day == date(2025, 3, 4)
    midnight = fills("2025-03-04 00:00:00,buy,AAPL,10,230,1,USD", head=PLAIN)  # a date, not a time of day
    assert midnight.trades[0].day == date(2025, 3, 4)
    statement = read(annual({"证券-交易流水": [deal("2025-03-04 02:00:00", "AAPL", "买入", 10, 230, -2300)]}))
    assert statement.trades[0].day == date(2025, 3, 3)


def test_dates_that_could_be_either_way_round_are_pointed_out():
    row = "{},buy,AAPL,10,230,1,USD"
    assert fills(row.format("05/05/2025"), row.format("05/11/2025 10:30:00"), head=PLAIN).dates == {
        "read": "mdy", "example": "05/11/2025"}
    for other in ("25/11/2025", "11/25/2025"):
        assert fills(row.format("05/11/2025"), row.format(other), head=PLAIN).dates is None
    assert fills(row.format("05/05/2025"), row.format("2025-11-05"), head=PLAIN).dates is None


def test_rows_that_repeat_another_are_counted_and_said():
    row = "2025-02-03,buy,AAPL,10,230,1,USD"
    led = fills(row, row, row, "2025-02-04,buy,AAPL,10,230,1,USD", "Total,,,40,,,", "Total,,,40,,,", head=PLAIN)
    assert (len(led.trades), led.repeats) == (4, 2)


def warned(r: Report, code: str) -> list[dict[str, Any]]:
    return [{k: v for k, v in w.items() if k != "code"} for w in r.warnings if w["code"] == code]


def test_a_price_far_from_the_market_is_left_out_and_an_odd_one_is_said():
    rows = ["BUY,AAA,10,34,2025-09-30,USD,0", "SELL,AAA,10,3500,2025-09-30,USD,0", "BUY,AAA,10,70,2025-09-29,USD,0"]
    r = review(fills(*rows), BIG)
    assert warned(r, "price_left") == [{"key": "AAA", "day": date(2025, 9, 30), "price": 3500, "near": pytest.approx(35, rel=1e-3)}]
    assert warned(r, "price_odd") == [{"key": "AAA", "day": date(2025, 9, 29), "price": 70, "near": pytest.approx(35, rel=1e-3)}]
    assert r.total == pytest.approx(review(fills(rows[0], rows[2]), BIG).total)
    before = review(fills("BUY,AAA,1,120,2025-03-31,USD,0", "BUY,AAA,1,9,2025-03-31,USD,0"), BIG)
    assert warned(before, "price_left")[0]["near"] == pytest.approx(120, rel=1e-3)  # in the shares of that day


def test_when_no_price_is_near_the_code_is_another_stock():
    r = review(fills("BUY,AAA,10,3500,2025-09-30,USD,0", "SELL,AAA,10,70,2025-10-01,USD,0"), BIG)
    assert codes(r) == ["mismatch"]
    assert r.counts["trades"] == 2


@pytest.mark.parametrize(("day", "price", "now"), [
    ("2025-05-04", 33, 1), ("2025-05-04", 132, 4), ("2025-05-05", 33, 1), ("2025-05-05", 132, 4), ("2025-05-06", 33, 1),
])
def test_a_trade_beside_a_split_is_on_the_side_its_price_is(day, price, now):
    table = PriceTable(make_table({"AAA": [130.0, 131.0, 33.0, 33.0, 33.0]}, splits={"AAA": [["2025-05-05", 4.0]]}))
    r = review(fills(f"BUY,AAA,1,{price},{day},USD,0"), table)
    assert r.total == pytest.approx(33 * now - price)


def test_an_option_the_file_does_not_show_ending_is_pointed_out():
    sold = "SELL,AAA250930C10,1,20,2025-08-01,USD,0"
    assert warned(review(fills(sold), BIG), "expired") == [{"key": "AAA 250930 C 10"}]
    assert "expired" in codes(review(fills(sold, "BUY,AAA250930C10,2,15,2025-08-02,USD,0"), BIG))
    for others in (("BUY,AAA250930C10,1,15,2025-07-01,USD,0",), ("SELL,AAA,100,10,2025-09-30,USD,0",)):
        assert codes(review(fills(sold, *others), BIG)) == []
    assert codes(review(fills("SELL,AAA250930C90,1,20,2025-08-01,USD,0"), BIG)) == []
    assert codes(review(fills("BUY,QQQQ250919C10,1,2,2025-05-02,USD,0"), BIG)) == ["expired_blind"]


def test_a_spin_off_is_income_without_tax_and_is_said():
    rows = {"AAA": [100.0, 100.0, 50.0, 50.0, 50.0]}
    split = {"AAA": [["2025-05-05", 2.0]]}
    table = PriceTable(make_table(rows, splits=split, spins={"AAA": [["2025-04-10", 8.0]]}, dividends={"AAA": [["2025-04-10", 1.0]]}))
    r = review(fills("BUY,AAA,10,100,2025-03-31,USD,0"), table)
    assert r.total == pytest.approx(10 * (8 + 0.7))
    assert warned(r, "spin") == [{"key": "AAA"}]
    assert "spin" not in codes(review(fills("BUY,AAA,10,100,2025-04-10,USD,0"), table))


def test_warrants_pay_no_stamp_duty():
    day = date(2025, 3, 3)
    assert hk_fees(20_000, day, "00700").stamp_duty == 20
    assert [hk_fees(20_000, day, c).stamp_duty for c in ("28123", "55123", "10000", "79999")] == [0, 0, 0, 0]
    assert hk_fees(20_000, day, "28123").exchange == hk_fees(20_000, day, "00700").exchange


def test_a_year_only_traded_after_the_prices_end_says_so():
    grid = ["2024-12-31", "2025-01-31", "2025-02-28"]
    early = PriceTable(make_table({"AAA": [30.0, 31.0, 32.0]}, grid=grid, complete=False))
    with pytest.raises(ReviewError) as e:
        review(fills("BUY,AAA,1,32,2025-03-03,USD,0"), early)
    assert e.value.code == "after"
    assert "2025-02-28" in str(e.value)


def test_the_order_of_the_warnings():
    table = PriceTable(make_table({"AAA": [100.0, 100.0, 50.0, 50.0, 50.0]}, spins={"AAA": [["2025-04-10", 8.0]]}, stale={"AAA": "2025-06-30"}))
    row = "09/02/2025,buy,AAA,1,{},{},{}"
    led = fills(row.format(50, "", "USD"), row.format(50, "", "USD"), row.format(100, 1, "USD"), row.format(5000, 1, "USD"),
                "03/03/2025,buy,AAA,1,100,1,USD", "03/03/2025,buy,ZZZ,1,1,1,USD", "03/03/2025,sell,AAA250930C10,1,20,1,USD",
                "03/03/2025,buy,YYY,1,1,1,XXX", "x,,,y,,,", head=PLAIN)
    r = review(led, table)
    assert codes(r) == ["no_rate", "dates", "price_left", "price_odd", "fees_missing", "unpriced", "stale", "spin", "expired",
                        "skipped", "repeats"]
    text = printed(r)
    beside, below = text.index("Dates such as 09/02/2025 are read as month first."), text.index("Rows that repeat another row")
    assert text.index("Your trades") < beside < below
    assert "AAA at 5,000.00 on 2025-09-02 is left out: the market was near 50.0" in " ".join(text.split())


# --------------------------------------------------------------------------- Futu's annual statement


def test_annual_rows_of_every_kind(table):
    led = read(annual({"证券-交易流水": [
        deal("2025-02-03 10:00:00", "NVDA", "买入开仓", 10, 120, -1200, 1),
        deal("2025-02-04 10:00:00", "NVDA", "*卖出平仓", 10, 110, 1100, 1),
        deal("2025-02-05 10:00:00", "NVDA250516P00095000", "卖出开仓", 1, 5, 500, 2, kind="期权"),
        deal("2025-02-06 10:00:00", "3110", "买入", 100, 10, -1000, 0, kind="基金", ccy="HKD", market="HKFUND"),
        deal("2025-02-07 10:00:00", "", "买入", 100, 10, -1000, 0),
        deal("2025-02-08 10:00:00", "00700 腾讯控股", "買入開倉", 100, 400, -40000, 60, market="SEHK", ccy="HKD"),
    ]}))
    assert [(x.key, x.side, x.mult, x.value) for x in led.trades] == [
        ("NVDA", 1, 1, 1200), ("NVDA", -1, 1, 1100), ("NVDA 250516 P 95", -1, 100, 500), ("00700.HK", 1, 1, 40000)]
    assert [s.why for s in led.skipped] == ["code"]
    assert "陳大文" not in repr(led)
    r = review(led, table)
    assert r.counts["options"] == 1
    assert {"code": "skipped", "n": 1, "why": {"code": 1}} in r.warnings


def test_several_accounts_in_one_statement_are_one():
    led = read(annual({
        "证券-交易流水": [deal("2025-02-12 10:00:00", "AAA", "买入", 10, 110, -1100, account="1"),
                    deal("2025-02-13 10:00:00", "AAA", "卖出", 10, 115, 1150, account="2")],
        "证券-持仓总览": [held("期初", "AAA", 10, 100, account="1"), held("期初", "AAA", 5, 100, account="2"),
                    held("期末", "AAA", 60, 31.5, account="1")],
        "证券-资金总览": [cash("期初", 1000, account="1"), cash("期初", 500, account="2"), cash("期末", 1550)],
    }))
    r = review(led, BIG)
    assert led.opening is not None and led.opening.cash["USD"] == 1500
    assert r.total == pytest.approx(50)
    assert r.account is not None
    assert r.account["open"] == pytest.approx(3000)
    # 15 old shares are 60 new ones; dividends of 0.8 on 15, then 0.2 and 0.25 on 60, taxed at 30%.
    assert r.account["nothing"] == pytest.approx(60 * 31.5 - 1500 + (15 * 0.8 + 60 * 0.45) * 0.7)


def test_shares_moved_in_are_money_from_outside():
    led = read(annual({
        "证券-交易流水": [deal("2025-08-01 10:00:00", "AAA", "卖出", 10, 34, 340)],
        "证券-持仓总览": [held("期末", "AAA", 90, 31.5)],
        "证券-资金总览": [cash("期初", 1000), cash("期末", 1340)],
        "证券-资产进出": [{"日期": "20250630", "代码名称": "AAA", "交易所/市场": "US", "方向": "In", "数量": 100, "备注": "TRANSFER IN"}],
        "证券-资金进出": [{"日期": "20250930", "类型": "出入金", "方向": "In", "币种": "USD", "变动金额": 200, "备注": "DEPOSIT"},
                    {"日期": "20250930", "类型": "出入金", "方向": "Out", "币种": "USD", "变动金额": 200, "备注": "WITHDRAWAL"}],
    }))
    assert [m.kind for m in led.moves] == ["external"]
    assert [f.amount for f in led.flows] == [200, -200]
    r = review(led, BIG)
    a = r.account
    assert a is not None
    assert a["external"] == pytest.approx(100 * 33, rel=1e-3)
    assert a["profit"] == pytest.approx(a["close"] - a["open"] - a["external"])
    # Left alone, the shares go from 33 to 31.5 and pay one dividend.
    assert a["nothing"] == pytest.approx(100 * (31.5 + 0.25 * 0.7) - a["external"])
    # The file has no dividend row, so the one on the shares kept is all that is left over.
    assert a["other"] == pytest.approx(-90 * 0.25 * 0.7)


def test_shares_nobody_has_a_price_for_are_carried_at_the_days_value():
    led = read(annual({
        "证券-交易流水": [deal("2025-08-01 10:00:00", "AAA", "卖出", 10, 34, 340)],
        "证券-资金总览": [cash("期初", 100_000), cash("期末", 100_340)],
        "证券-资产进出": [{"日期": "20250630", "代码名称": "QQQQ", "交易所/市场": "US", "方向": "In", "数量": 100, "备注": "TRANSFER IN"}],
    }))
    r = review(led, BIG)
    assert {"code": "move_unpriced", "key": "QQQQ"} in r.warnings
    assert r.account is not None and r.account["external"] == r.account["nothing"] == 0


@pytest.mark.parametrize("part", ["cash", "flow", "holding"])
def test_money_without_a_rate_leaves_the_account_out(part):
    rows = {
        "证券-交易流水": [deal("2025-08-01 10:00:00", "CCC", "买入", 1, 50, -50)],
        "证券-持仓总览": [held("期末", "CCC", 1, 61.25)],
        "证券-资金总览": [cash("期初", 10_000), cash("期末", 9_950 + 1.5 * 0.7)],
    }
    assert review(read(annual(rows)), BIG).account is not None
    if part == "cash":
        rows["证券-资金总览"].append(cash("期初", 5_000, "THB"))
    elif part == "flow":
        rows["证券-资金进出"] = [{"日期": "20250930", "类型": "出入金", "方向": "In", "币种": "THB", "变动金额": 200, "备注": "DEPOSIT"}]
    else:
        rows["证券-持仓总览"].append(held("期末", "PTT", 10, 30, market="SET", ccy="THB"))
    r = review(read(annual(rows)), BIG)
    assert r.account is None
    assert r.warnings == [{"code": "no_rate", "ccy": ["THB"]}]
    # Nothing in a currency is nothing in any other.
    rows["证券-持仓总览"] = rows["证券-持仓总览"][:1]
    rows["证券-资金进出"] = []
    rows["证券-资金总览"] = [*rows["证券-资金总览"][:2], cash("期初", 0, "THB")]
    assert review(read(annual(rows)), BIG).account is not None


def test_what_the_trades_do_not_explain_is_warned_about_when_there_is_capital_to_compare():
    def of(opening: float, interest: float) -> Report:
        return review(read(annual({
            "证券-交易流水": [deal("2025-08-01 10:00:00", "CCC", "买入", 1, 50, -50)],
            "证券-持仓总览": [held("期末", "CCC", 1, 61.25)],
            "证券-资金总览": [cash("期初", opening), cash("期末", opening - 50 + 1.5 * 0.7 + interest)],
        })), BIG)

    large = of(10_000, -900)
    assert large.warnings == [{"code": "other_large", "share": pytest.approx(-0.09)}]
    assert "−US$900 of the account's result" in " ".join(printed(large).split())
    assert of(10_000, -20).warnings == []
    assert of(-10_000, -900).warnings == []  # borrowed money: the capital is below zero


def test_moves_that_are_not_money_from_outside():
    notes = {"Opt EXP-AAPL": "expiry", "Opt ASS-AAPL": "expiry", "STOCK SPLIT 1:4": "corporate", "IPO Allotment": "ipo",
             "激励授予": "external"}
    led = read(annual({
        "证券-交易流水": [deal("2025-02-03 10:00:00", "AAA", "买入", 10, 110, -1100)],
        "证券-资产进出": [{"日期": "20250630", "代码名称": "AAA", "交易所/市场": "US", "方向": "In", "数量": 1, "备注": n} for n in notes],
    }))
    assert [m.kind for m in led.moves] == list(notes.values())


def test_an_assigned_option_and_the_shares_it_brings():
    """A put assigned at 130 with the stock near 120: the option ends at nothing, the shares cost the strike."""
    led = read(annual({
        "证券-交易流水": [deal("2025-02-03 10:00:00", "AAA250328P00130000", "卖出开仓", 1, 4, 400, 1, kind="期权"),
                    deal("2025-03-28 16:00:00", "AAA", "买入", 100, 130, -13000)],
        "证券-资产进出": [{"日期": "20250328", "代码名称": "AAA250328P00130000", "交易所/市场": "US", "方向": "In", "数量": 1,
                      "备注": "Opt ASS-AAA250328P00130000"}],
    }))
    r = review(led, BIG)
    option, shares = r.trades
    assert option["score"] == pytest.approx(399)
    assert shares["score"] == pytest.approx(400 * 31.5 + (400 * 0.2 + 400 * 0.25) * 0.7 - 13000)
    adds_up(r)


def call_from_last_year(*trades: dict[str, Any], moves: tuple[dict[str, Any], ...] = (), left: float = 0,
                        code: str = "TSLA250321C00200000") -> Ledger:
    """One contract held since before the year at 200.00, and no cash."""
    return read(annual({
        "证券-交易流水": list(trades), "证券-资产进出": list(moves),
        "证券-持仓总览": [held("期初", code, 1, 200, kind="期权", mult=100)],
        "证券-资金总览": [cash("期末", left)],
    }))


def test_an_option_sold_early_is_compared_with_holding_it_to_expiry(table):
    led = call_from_last_year(deal("2025-02-03 10:00:00", "TSLA250321C00200000", "卖出平仓", 1, 190, 19000, kind="期权"), left=19000)
    r = review(led, table)
    spot = table.closes("TSLA")[table.grid.index(date(2025, 3, 21))]
    worth = (spot - 200) * 100
    assert worth > 0
    assert r.total == pytest.approx(19000 - worth)
    assert (r.stocks[0]["marked_by"], r.stocks[0]["end_mark"]) == ("expired", pytest.approx(spot - 200))
    assert r.account is not None
    assert r.account["nothing"] == pytest.approx(worth - 20000)
    assert r.account["profit"] == pytest.approx(-1000)
    assert r.account["other"] == pytest.approx(0, abs=1e-6)
    curve = dict(r.curve)
    assert curve[date(2025, 3, 14)] == 0  # at its last trade until it ends
    assert curve[date(2025, 3, 21)] == pytest.approx(19000 - worth)
    adds_up(r)


def test_an_option_from_last_year_goes_on_in_the_shares_it_turned_into(table):
    more = deal("2025-02-03 10:00:00", "TSLA", "买入开仓", 1, 380, -380)
    gone = {"日期": "20250321", "代码名称": "TSLA250321C00200000", "交易所/市场": "US", "方向": "Out", "数量": 1, "备注": "Opt EXE-TSLA"}
    shares = deal("2025-03-24 09:30:00", "TSLA", "买入开仓", 100, 200, -20000)
    last = table.closes("TSLA")[-1]
    r = review(call_from_last_year(more, shares, moves=(gone,)), table)
    # The hundred shares are in both accounts; the one bought beside them is the year's only trade.
    assert "carried" in codes(r) and r.counts["trades"] == 1
    assert r.total == pytest.approx(last - 380)
    assert r.account is not None and r.account["nothing"] == pytest.approx(100 * (last - 200) - 20000)
    with pytest.raises(ReviewError) as e:
        review(call_from_last_year(shares, moves=(gone,)), table)
    assert e.value.code == "only_carried"
    # It was worth 48 a share and the file has no shares for it: nobody can say what it came to.
    r = review(call_from_last_year(more, moves=(gone,)), table)
    assert "expired_blind" in codes(r)
    assert r.account is not None and r.account["nothing"] == -20000
    # Bought this year, an option was never part of doing nothing.
    fresh = review(fills("BUY,TSLA250321C00200000,1,50,2025-02-03,USD,0"), table)
    assert -5000 < fresh.total < 0 and codes(fresh) == ["expired"]


def test_a_put_and_a_split_are_read_in_the_shares_of_the_expiry():
    def of(code: str) -> float:
        led = call_from_last_year(deal("2025-02-03 10:00:00", code, "卖出平仓", 1, 5, 500, kind="期权"), left=500, code=code)
        return review(led, BIG).stocks[0]["end_mark"]

    assert of("AAA250328P00130000") == pytest.approx(130 - 120, rel=0.01)  # before the split, 120 a share
    assert of("AAA250630C00025000") == pytest.approx(33 - 25, rel=0.01)  # after it, 33 a new share
    assert of("AAA250328C00130000") == 0
    assert of("QQQQ250328P00130000") == 0  # no price for the stock


def test_an_account_that_was_empty_all_year_gets_no_percentages():
    led = read(annual({
        "证券-交易流水": [deal("2025-12-30 10:00:00", "AAA", "买入", 10, 31, -310)],
        "证券-持仓总览": [held("期末", "AAA", 10, 31.5)],
        "证券-资金总览": [cash("期末", 9690)],
        "证券-资金进出": [{"日期": "20251231", "类型": "出入金", "方向": "In", "币种": "USD", "变动金额": 10000, "备注": "DEPOSIT"}],
    }))
    r = review(led, BIG)
    assert r.account is not None and r.account["pct"] is None
    assert r.account["profit"] == pytest.approx(5)
    assert r.account["capital"] == 0 and r.warnings == []
    assert "percentages would mean little" in " ".join(printed(r).split())


def test_a_statement_of_part_of_the_year_has_no_account(table):
    text = (FIXTURES / FILES[1]).read_text(encoding="utf-8-sig")
    whole = "January 1, 2025 - December 31, 2025"
    assert whole in text
    r = review(read(text.replace(whole, "January 1, 2025 - June 30, 2025").encode()), table)
    assert r.account is None
    assert "period" in codes(r)
    assert "The statement covers 2024-12-31" not in printed(r)
    assert "The statement covers 2025-01-01 to 2025-06-30" in " ".join(printed(r).split())


# --------------------------------------------------------------------------- IBKR


def ibkr(*lines: str) -> Ledger:
    head = ["Statement,Header,Field Name,Field Value", 'Statement,Data,Period,"January 1, 2025 - December 31, 2025"',
            "Account Information,Header,Field Name,Field Value", "Account Information,Data,Name,CHAN TAI MAN",
            "Account Information,Data,Base Currency,USD",
            "Trades,Header,DataDiscriminator,Asset Category,Currency,Symbol,Date/Time,Quantity,T. Price,C. Price,Proceeds,Comm/Fee,"
            "Basis,Realized P/L,MTM P/L,Code"]
    return read("\n".join([*head, *lines]).encode("utf-8-sig"))


def test_ibkr_rows_of_every_kind():
    led = ibkr(
        'Trades,Data,Order,Stocks,USD,BRK B,"2025-01-15, 10:32:10",-10,450.5,450,4505,-1.1,0,0,0,C',
        'Trades,Data,Trade,Stocks,USD,BRK B,"2025-01-15, 10:32:10",-10,450.5,450,4505,-1.1,0,0,0,C',
        "Trades,SubTotal,,Stocks,USD,BRK B,,-10,,,4505,-1.1,0,0,0,",
        'Trades,Data,Order,Stocks,HKD,700,"2025-01-16, 10:00:00","1,000",400,401,"-400,000",0.5,0,0,0,O',
        'Trades,Data,Order,Equity and Index Options,USD,AAPL 17JAN25 200 C,"2025-01-10, 10:00:00",1,2.5,2.4,-250,-0.65,0,0,0,O',
        'Trades,Data,Order,Equity and Index Options,USD,AAPL 17JAN25 200 C,"2025-01-17, 16:20:00",-1,0,0,0,0,0,0,0,C;Ep',
        'Trades,Data,Order,Forex,USD,USD.HKD,"2025-01-10, 10:00:00",1000,7.8,7.8,-7800,-2,0,0,0,',
        'Trades,Data,Order,Forex,USD,USD.HKD,"2025-01-11, 10:00:00",1000,7.8,7.8,-7800,-2,0,0,0,',
        'Trades,Data,Order,Futures,USD,ESH5,"2025-01-11, 10:00:00",1,6000,6000,0,-2,0,0,0,',
    )
    assert led.base == "USD"
    assert [(x.key, x.side, x.qty, x.mult, x.value, x.fee) for x in led.trades] == [
        ("AAPL 250117 C 200", 1, 1, 100, 250, 0.65), ("BRK.B", -1, 10, 1, 4505, 1.1),
        ("00700.HK", 1, 1000, 1, 400_000, 0.0)]  # a rebate is not a negative fee
    assert [(m.key, m.kind) for m in led.moves] == [("AAPL 250117 C 200", "expiry")]
    assert [s.why for s in led.skipped] == ["forex", "kind"]
    assert "CHAN" not in repr(led)
    r = review(led, PriceTable(make_table({"BRK.B": [450.0] * 5, "00700.HK": [400.0] * 5})))
    assert "forex" in codes(r)
    assert {"code": "skipped", "n": 1, "why": {"kind": 1}} in r.warnings
    assert {x["key"]: x["marked_by"] for x in r.stocks}["AAPL 250117 C 200"] == "expired"


# --------------------------------------------------------------------------- files that cannot be read


@pytest.mark.parametrize(("data", "code"), [
    (b"", "empty"), (b"%PDF-1.7 ...", "pdf"), (b"\xd0\xcf\x11\xe0 ...", "xls"), (b"PK\x03\x04 broken", "xlsx"),
    (b"side,symbol,quantity,price,time\n", "no_trades"),
    ("报表,Header,域名称,域值\n".encode() + "交易,Data,Order,股票,USD,AAPL\n".encode() * 8, "ibkr_language"),
])
def test_unreadable_files(data, code):
    with pytest.raises(ReviewError) as e:
        read(data)
    assert e.value.code == code


def test_an_unreadable_file_names_its_columns_and_never_its_rows():
    with pytest.raises(ReviewError) as e:
        read(b"Ticker,Units,Note\nAAPL,1234,secret\n")
    assert e.value.code == "columns"
    assert "Ticker, Units, Note" in str(e.value)
    with pytest.raises(ReviewError) as e:
        read(b"AAPL,1234,56.78\nTSLA,99,12.5\n")
    assert e.value.code == "no_header"
    assert "AAPL" not in str(e.value) and "1234" not in str(e.value)


def test_one_bad_row_does_not_stop_the_file():
    led = fills("BUY,AAA,ten,110,2025-02-03,USD,0", "BUY,AAA,10,,2025-02-03,USD,0", "BUY,AAA,10,110,someday,USD,0",
                "HOLD,AAA,10,110,2025-02-03,USD,0", "BUY,AAA,10,110,2025-02-03,USD,0")
    assert len(led.trades) == 1
    assert [s.why for s in led.skipped] == ["quantity", "price", "date", "side"]


def test_every_code_has_words():
    source = "".join(p.read_text(encoding="utf-8") for p in Path(opend_module.__file__).parent.glob("*.py"))
    raised = set(re.findall(r'ReviewError\(\s*"(\w+)"', source))
    warned = set(re.findall(r'_warn\(\s*"(\w+)"', source)) | {"mismatch", "unpriced", "stale", "spin", "expired", "expired_blind"}
    why = set(re.findall(r'Skipped\([^)\n]*?"(\w+)"\)', source)) | set(re.findall(r'"(\w+)" if \w+ is None', source))
    assert len(raised) >= 15 and len(warned) >= 11 and len(why) >= 6
    wanted = [f"review.err.{x}" for x in raised] + [f"review.w.{x}" for x in warned]
    wanted += [f"review.why.{x}" for x in why - {"forex", "cancelled"}]
    assert [k for k in wanted if k not in MESSAGES] == []


# --------------------------------------------------------------------------- the statement


def printed(r: Report, width: int = 80, **kw: Any) -> str:
    out = io.StringIO()
    render(r, Console(file=out, width=width, highlight=False), **kw)
    return out.getvalue()


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("width", [60, 80, 120])
def test_the_statement_fits_and_is_fully_translated(reports, lang, width):
    set_lang(lang)
    for r in reports.values():
        text = printed(r, width, detail=True)
        assert max(cell_len(line) for line in text.splitlines()) <= min(width, 78)
        assert "review." not in text
        assert "{" not in text


def test_the_statement_says_things_in_order(reports):
    set_lang("zh-Hans")
    text = printed(reports[FILES[0]], names={"01211.HK": "比亚迪股份"})
    order = ["富途年度账单", "让你比什么都不动少了 HK$338,866", "一买一卖，赚的", "合计", "你的账户", "标普 500", "卖飞", "按持有时间",
             "最好的几笔", "最差的几笔", "--detail"]
    at = [text.index(x) for x in order]
    assert at == sorted(at)
    assert "比亚迪股份 01211" in text
    assert "每笔成交\n" not in text


def test_a_year_that_added_reads_as_one_that_added():
    text = printed(review(fills("BUY,CCC,100,50,2025-07-01,USD,1"), BIG))
    assert "ahead of doing nothing" in text
    assert "The account over the year" not in text
    assert "Sold too early" not in text


def test_no_sale_was_too_early():
    text = " ".join(printed(review(fills("SELL,AAA,10,130,2025-04-01,USD,1"), BIG)).split())
    assert t("review.s.none", n=1, end="2025-12-31") in text
    assert "Selling avoided a fall of" in text


def test_every_warning_prints():
    r = review(fills("BUY,ZZZ,1,1,2025-02-03,USD,", "BUY,AAA,1,1,2025-02-03,USD,", "BUY,AAA,1,1,2025-02-03,XYZ,",
                     "HOLD,AAA,1,1,2025-02-03,USD,"), BIG)
    text = " ".join(printed(r).split())
    assert set(codes(r)) == {"no_rate", "mismatch", "unpriced", "fees_missing", "skipped"}
    assert "No exchange rate for XYZ" in text
    # What changes the headline number is read with it; the rest comes after the trades.
    at = {k: text.index(x) for k, x in {
        "head": "doing nothing.", "unpriced": "No price at the end", "rate": "No exchange rate", "skipped": "Rows that could not be read",
        "parts": "Round trips that made money", "mismatch": "nowhere near yours", "fees": "Trades with no fee", "foot": "Doing nothing: hold"}.items()}
    assert at["head"] < min(at["unpriced"], at["rate"], at["skipped"])
    assert max(at["unpriced"], at["rate"], at["skipped"], at["mismatch"]) < at["parts"] < at["fees"] < at["foot"]
    assert "neither a purchase nor a sale (1)" in text


# --------------------------------------------------------------------------- the command


def test_cli_prints_the_statement(capsys):
    assert main(["review", str(FIXTURES / FILES[0]), "--prices", str(FIXTURES), "--lang", "zh-Hant"]) == 0
    out = capsys.readouterr()
    assert "讓你比什麼都不動少了 HK$338,866" in out.out
    assert out.err == ""


def test_cli_json_out_and_stdin(capsys, tmp_path, monkeypatch):
    out = tmp_path / "review.json"
    args = ["--prices", str(FIXTURES), "--json", "--out", str(out)]
    assert main(["review", str(FIXTURES / FILES[1]), *args]) == 0
    first = json.loads(capsys.readouterr().out)
    assert json.loads(out.read_text(encoding="utf-8")) == first
    assert first["total"] == pytest.approx(-338_865.99, abs=0.01)
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO((FIXTURES / FILES[2]).read_bytes())))
    assert main(["review", "-", *args]) == 0
    assert json.loads(capsys.readouterr().out)["total"] == pytest.approx(first["total"], abs=0.01)


@pytest.mark.parametrize(("args", "words"), [
    ([], "give one file, or --opend"),
    (["x.csv", "--opend"], "give one file, or --opend"),
    (["nowhere.csv"], "there is no file at nowhere.csv"),
    ([str(FIXTURES / FILES[2]), "--year", "2020"], "the trades are from 2025"),
])
def test_cli_errors_are_one_sentence_on_stderr(capsys, args, words):
    assert main(["review", *args, "--prices", str(FIXTURES), "--lang", "en"]) == 2
    out = capsys.readouterr()
    assert out.out == ""
    assert words in out.err
    assert len(out.err.splitlines()) == 1


# --------------------------------------------------------------------------- OpenD


def a_deal(n: int, when: str, code: str, side: str, qty: float, price: float, order: str, **kw: Any) -> dict[str, Any]:
    return {"code": code, "stock_name": code, "deal_market": code[:2], "deal_id": str(n), "order_id": order, "qty": qty,
            "price": price, "trd_side": side, "create_time": when, "status": "OK", **kw}


def many_deals(n: int) -> list[dict[str, Any]]:
    return [a_deal(i, f"2025-02-03 {10 + i // 3600}:{i // 60 % 60:02d}:{i % 60:02d}", "HK.00700", "BUY", 100, 400, str(i))
            for i in range(n)]


@pytest.fixture
def account(fake_opend):
    trade = fake_opend.trade
    trade.deals = [
        a_deal(1, "2025-01-02 09:30:01.500", "HK.00700", "BUY", 100, 400, "a"),
        a_deal(2, "2025-01-02 09:30:02", "HK.00700", "BUY", 300, 400, "a"),
        a_deal(3, "2025-03-31 15:59:59", "US.AAPL", "SELL_SHORT", 10, 220, "b"),
        a_deal(4, "2025-04-01 09:30:00", "US.AAPL", "BUY_BACK", 10, 210, "c"),
        a_deal(5, "2025-04-02 09:30:00", "US.AAPL250417C200000", "BUY", 1, 20, "d"),
        a_deal(6, "2025-04-02 09:30:00", "HK.TCH250429C400000", "BUY", 1, 20, "e"),
        a_deal(7, "2025-12-31 10:00:00", "HK.00700", "SELL", 100, 600, "f"),
        a_deal(8, "2025-12-31 11:00:00", "HK.00700", "SELL", 100, 600, "g", status="CANCELLED"),
        a_deal(9, "2024-12-31 11:00:00", "HK.00700", "BUY", 100, 400, "h"),
        a_deal(10, "2025-05-05 11:00:00", "US.TSLA", "BUY", 100, 280, "i", acc_id=1001),
    ]
    trade.order_fees = {
        "a": (240.0, [("Commission", 0.0), ("Platform Fee", 15.0), ("Stamp Duty", 160.0), ("Trading Fee", 65.0)]),
        "b": (1.5, [("Commission", 1.5)]), "c": (1.5, [("Commission", 1.5)]), "d": (2.0, []), "f": (90.0, []),
    }
    return trade


def opened(trade: Any, **kw: Any) -> Ledger:
    given_ = {"sleep": lambda s: None, "today": date(2026, 1, 5)} | kw
    return read_opend(2025, context_factory=lambda host, port: trade, **given_)


def test_opend_reads_the_holders_fills(account):
    led = opened(account)
    assert [(x.key, x.side, x.qty) for x in led.trades] == [
        ("00700.HK", 1, 100), ("00700.HK", 1, 300), ("AAPL", -1, 10), ("AAPL", 1, 10), ("AAPL 250417 C 200", 1, 1),
        ("00700.HK", -1, 100)]
    a, b = led.trades[:2]
    assert (a.fee, b.fee) == (60, 180)
    assert a.items == {"stamp": 40, "exchange": 16.25, "broker": 3.75}
    assert led.trades[4].value == 2000
    assert sorted(s.why for s in led.skipped) == ["cancelled", "multiplier"]
    assert (led.source, led.base) == ("opend", "HKD")


def test_opend_asks_only_for_deals_and_fees_of_the_real_account(account):
    opened(account)
    assert account.closed
    assert {c.split(":")[0] for c in account.calls} == {"deals", "fees"}
    assert {c.split(":")[1] for c in account.calls} == {"9999"}
    windows = [c.split(":")[2:] for c in account.calls if c.startswith("deals")]
    for market in ("HK", "US"):
        mine = [(date.fromisoformat(a), date.fromisoformat(b)) for m, a, b in windows if m == market]
        assert mine[0][0] == date(2025, 1, 1) and mine[-1][1] == date(2025, 12, 31)
        assert all((b - a).days < 90 for a, b in mine)
        assert all(y[0] - x[1] == timedelta(days=1) for x, y in pairwise(mine))


def test_nothing_in_the_opend_route_can_reach_an_order_function(account):
    gate = _Queries(account)
    assert {n for n in dir(gate) if not n.startswith("_")} == {
        "get_acc_list", "history_deal_list_query", "order_fee_query", "close"}
    for name in ("unlock_trade", "place_order", "modify_order", "cancel_all_order"):
        with pytest.raises(AttributeError):
            getattr(gate, name)


def test_opend_asks_for_fees_four_hundred_orders_at_a_time(account):
    account.deals = many_deals(901)
    assert len(opened(account).trades) == 901
    assert [c for c in account.calls if c.startswith("fees")] == ["fees:9999:400", "fees:9999:400", "fees:9999:101"]


def test_opend_waits_rather_than_ask_eleven_times_in_thirty_seconds(account, monkeypatch):
    account.deals = many_deals(4401)
    now, asked = [0.0], []

    def sleep(seconds: float) -> None:
        now[0] += seconds

    real, query = opend_module.RateLimiter, account.order_fee_query
    monkeypatch.setattr(opend_module, "RateLimiter", lambda n, w, sleep: real(n, w, clock=lambda: now[0], sleep=sleep))
    monkeypatch.setattr(account, "order_fee_query", lambda **kw: asked.append(now[0]) or query(**kw))
    opened(account, sleep=sleep)
    assert len(asked) == 12
    assert asked[10] - asked[0] >= 30


def test_opend_without_a_fee_query_still_reads_the_fills(account, monkeypatch, table):
    monkeypatch.setattr(account, "order_fee_query", lambda **kw: (-1, "not supported for this account"))
    led = opened(account)
    assert all(x.fee is None for x in led.trades)
    assert "fees_missing" in codes(review(led, table))


def test_opend_without_a_real_account(account, monkeypatch):
    ret, rows = account.get_acc_list()
    monkeypatch.setattr(account, "get_acc_list", lambda: (ret, rows[rows.trd_env != "REAL"]))
    with pytest.raises(ReviewError) as e:
        opened(account)
    assert e.value.code == "opend_no_account"


def test_opend_that_is_not_running_says_what_to_do(capsys, monkeypatch):
    # Commands run by other tests leave log handlers behind that write to their closed streams.
    monkeypatch.setattr(logging.getLogger(), "handlers", [])
    assert main(["review", "--opend", "--port", "1", "--lang", "en"]) == 2
    err = capsys.readouterr().err
    assert "no Futu OpenD answers at 127.0.0.1:1; start OpenD" in err
    assert len(err.strip().splitlines()) == 1


def test_cli_reviews_the_account_in_opend(capsys, account, monkeypatch):
    monkeypatch.setattr(opend_module, "_trade_context", lambda host, port: account)
    assert main(["review", "--opend", "--year", "2025", "--prices", str(FIXTURES), "--lang", "en"]) == 0
    out = capsys.readouterr().out
    assert "Fills from Futu OpenD" in out
    assert "6 trades" in out


def test_a_file_of_mainland_stocks_is_told_apart(tmp_path: Path) -> None:
    head = "成交日期,证券代码,证券名称,买卖标志,成交数量,成交价格\n"
    path = tmp_path / "a.csv"
    path.write_text(head + "2025-05-06,000001,平安银行,卖出,1000,11.2\n2025-05-07,600519.SH,贵州茅台,买入,100,1400\n")
    ledger = read_file(path)
    assert [(x.key, x.security.market, x.ccy) for x in ledger.trades] == [("000001.?", None, "CNY"), ("600519.SH", None, "CNY")]
    with pytest.raises(ReviewError) as e:
        review_year(ledger, lambda year: pytest.fail("no table is needed"))
    assert e.value.code == "market"
