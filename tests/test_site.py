"""The site's in-browser fee schedule and bill reader, run under Node beside the Python ones."""

from __future__ import annotations

import csv
import json
import os
import random
import shutil
import subprocess
from datetime import date, timedelta
from pathlib import Path

import pytest

from futu_algo.market.costs import HKCostModel
from futu_algo.market.instrument import Instrument

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "site" / "static"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="needs Node")


def _node(script: str, tz: str = "UTC") -> object:
    assert NODE is not None
    env = {**os.environ, "TZ": tz}
    out = subprocess.run(
        [NODE, "--input-type=module", "-e", script], capture_output=True, text=True, check=True, cwd=STATIC, env=env
    )
    return json.loads(out.stdout)


def test_fee_schedule_matches_python() -> None:
    rnd = random.Random(3)
    cases = []
    for _ in range(400):
        day = date(2019, 1, 1) + timedelta(days=rnd.randrange(0, 2900))
        value = round(rnd.choice([rnd.uniform(500, 20_000), rnd.uniform(20_000, 2_000_000)]), 2)
        cases.append({"value": value, "day": day.isoformat(), "fund": rnd.random() < 0.2})
    got = _node(
        "import { statutory, broker } from './hkfees.js';"
        f"const cases = {json.dumps(cases)};"
        "console.log(JSON.stringify(cases.map((c) => ({ ...statutory(c.value, c.day, { fund: c.fund }), ...broker(c.value) }))));"
    )
    assert isinstance(got, list)
    model = HKCostModel()
    for c, js in zip(cases, got, strict=True):
        inst = Instrument("HK.02800" if c["fund"] else "HK.00700", security_type="ETF" if c["fund"] else "STOCK")
        py = model.fees("BUY", 1, c["value"], inst, date.fromisoformat(c["day"]))
        assert js["stamp"] == pytest.approx(py.stamp_duty), c
        assert js["exchange"] == pytest.approx(py.exchange), c
        assert js["levies"] == pytest.approx(py.levies), c
        assert js["settlement"] == pytest.approx(py.settlement), c
        assert js["commission"] == pytest.approx(py.commission, abs=0.011), c
        assert js["platform"] == py.platform


def test_bill_reads_the_sample_export() -> None:
    sample = ROOT / "site" / "bill" / "sample.csv"
    rows = list(csv.DictReader(sample.read_text(encoding="utf-8-sig").splitlines()))
    hk = [r for r in rows if r["币种"] == "HKD" and r["交易状态"] == "全部成交"]
    got = _node(
        "import { readFills, statement } from './bill-core.js';"
        "import { readFileSync } from 'node:fs';"
        "const text = readFileSync('../bill/sample.csv', 'utf8');"
        "const r = readFills(text); const s = statement(r.fills, 2026);"
        "console.log(JSON.stringify({ n: r.fills.length, skipped: r.skipped, from: r.feesFrom, s }));"
    )
    assert isinstance(got, dict)
    assert got["n"] == len(hk)
    assert got["skipped"] == {"foreign": 2, "dead": 1, "unreadable": 0}
    assert got["from"] == "total"
    s = got["s"]
    assert s["count"] == len(hk)
    assert s["turnover"] == pytest.approx(sum(float(r["成交金额"]) for r in hk))
    # The file's total fees are kept to the cent; the reader only splits them into lines.
    assert s["paid"]["total"] == pytest.approx(sum(float(r["合计费用"]) for r in hk), abs=0.01)
    model = HKCostModel()
    stamp = sum(
        model.fees("BUY", int(r["成交数量"]), float(r["成交价格"]),
                   Instrument(f"HK.{r['代码']}", security_type="ETF" if r["代码"] == "02800" else "STOCK"),
                   date.fromisoformat(r["成交时间"][:10].replace("/", "-"))).stamp_duty
        for r in hk
    )
    assert s["paid"]["stamp"] == pytest.approx(stamp)
    c = s["closed"]
    assert c["trips"] > 10
    assert c["net"] == pytest.approx(c["gross"] - c["costs"]["total"])


def test_bill_reads_fills_under_their_order() -> None:
    text = (
        "Side,Symbol,Name,Status,Fill Qty,Fill Price,Fill Time,Commission,Platform Fees,Stamp Duty,Trading Fees,"
        "Transaction Levy,Settlement Fee\n"
        "Buy,00700.HK,TENCENT,Filled,,,,3.00,15.00,,,,\n"
        ",,,,100,400,2026-03-02 10:00:00,,,40,2.26,1.14,1.68\n"
        ",,,,100,401,2026-03-02 10:01:00,,,41,2.27,1.14,1.68\n"
        "Sell,00700.HK,TENCENT,Filled,200,420,2026-04-01 11:00:00,25.20,15.00,84,4.75,2.39,3.53\n"
        "Buy,AAPL,APPLE,Filled,10,200,2026-04-02 22:00:00,1,1,,,,\n"
        "Sell,00005,HSBC,Cancelled,,,,,,,,,\n"
    )
    got = _node(
        "import { readFills, statement } from './bill-core.js';"
        f"const r = readFills({json.dumps(text)}); const s = statement(r.fills);"
        "console.log(JSON.stringify({ fills: r.fills, skipped: r.skipped, s }));"
    )
    assert isinstance(got, dict)
    fills = got["fills"]
    assert [f["qty"] for f in fills] == [100, 100, 200]
    # The order row's commission and platform fee are spread over its two fills by value.
    assert sum(f["fees"]["broker"] for f in fills[:2]) == pytest.approx(18.0)
    assert fills[0]["fees"]["stamp"] == 40
    assert got["skipped"] == {"foreign": 1, "dead": 1, "unreadable": 0}
    c = got["s"]["closed"]
    assert c["trips"] == 1
    assert c["gross"] == pytest.approx(200 * 420 - 100 * 400 - 100 * 401)


def test_bill_pairs_a_same_day_round_trip_listed_newest_first() -> None:
    text = (
        "方向,代码,名称,成交数量,成交价格,成交金额,成交时间,合计费用,交易状态\n"
        "卖出,00700,腾讯控股,100,410,41000,2026/03/02 14:00:00,60,全部成交\n"
        "买入,00700,腾讯控股,100,400,40000,2026/03/02 10:00:00,60,全部成交\n"
        "卖出,00005,汇丰控股,400,100,40000,2026/03/01 11:00:00,60,部分成交已撤单\n"
        "买入,00005,汇丰控股,400,95,38000,2026/02/27 11:00:00,60,全部成交\n"
        "买入,00388,香港交易所,0,300,0,2026/02/26 11:00:00,0,已撤单\n"
    )
    got = _node(
        "import { readFills, statement } from './bill-core.js';"
        f"const r = readFills({json.dumps(text)}); const s = statement(r.fills);"
        "console.log(JSON.stringify({ sides: r.fills.map((f) => f.side + f.code), skipped: r.skipped, s }));"
    )
    assert isinstance(got, dict)
    assert got["sides"] == ["BUY00005", "SELL00005", "BUY00700", "SELL00700"]
    assert got["skipped"]["dead"] == 1
    c = got["s"]["closed"]
    assert c["trips"] == 2 and got["s"]["unmatched"] == 0
    assert c["gross"] == pytest.approx(1000 + 2000)


def test_bill_reads_big5_and_dates_without_shifting_them() -> None:
    header = "買賣方向,代碼,名稱,成交數量,成交價格,成交金額,成交時間\n"
    rows = "買入,00700,騰訊控股,100,400,40000,Jan 2 2026\n"
    data = list((header + rows).encode("big5"))
    got = _node(
        "import { decode, readFills } from './bill-core.js';"
        f"const text = decode(new Uint8Array({json.dumps(data)}));"
        "const r = readFills(text);"
        "console.log(JSON.stringify({ head: text.slice(0, 4), day: r.fills[0].day, broker: r.fills[0].fees.broker }));",
        tz="Asia/Hong_Kong",
    )
    assert isinstance(got, dict)
    assert got["head"] == "買賣方向"
    assert got["day"] == "2026-01-02"
    # No fee columns: Futu's plan, its minimum and platform fee charged once for the order.
    assert got["broker"] == pytest.approx(12 + 15)
