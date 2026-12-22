"""The site's Hong Kong fee schedule, run under Node beside the Python one."""

from __future__ import annotations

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
