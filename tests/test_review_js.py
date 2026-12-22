"""The trade review that runs in the browser: its own tests under Node, and its US fees beside Python's."""

from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
from datetime import date, timedelta
from pathlib import Path

import pytest

from futu_algo.market.costs import USCostModel
from futu_algo.market.instrument import Instrument

ROOT = Path(__file__).resolve().parents[1]
SUITES = sorted((ROOT / "tests" / "js").glob("*.test.mjs"))
FIXTURES = ROOT / "tests" / "fixtures" / "review"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="needs Node")


def _run(*args: str, tz: str = "UTC") -> subprocess.CompletedProcess[str]:
    assert NODE is not None
    return subprocess.run([NODE, *args], capture_output=True, text=True, cwd=ROOT, env={**os.environ, "TZ": tz})


@pytest.mark.parametrize("suite", SUITES, ids=lambda p: p.name)
@pytest.mark.parametrize("tz", ["UTC", "Asia/Hong_Kong", "America/New_York"])
def test_suite(suite: Path, tz: str) -> None:
    out = _run("--test", "--test-reporter=spec", str(suite), tz=tz)
    assert out.returncode == 0, out.stdout + out.stderr


def test_us_fee_schedule_matches_python() -> None:
    rnd = random.Random(5)
    cases = []
    for _ in range(600):
        qty = rnd.choice([rnd.randrange(1, 50), rnd.randrange(50, 5000), rnd.randrange(5000, 200_000)])
        day = date(2022, 6, 1) + timedelta(days=rnd.randrange(0, 1900))
        cases.append({"side": rnd.choice([1, -1]), "qty": qty, "price": round(rnd.uniform(0.2, 900), 2), "day": day.isoformat()})
    out = _run(
        "--input-type=module",
        "-e",
        "import { usFees } from './site/static/usfees.js';"
        f"console.log(JSON.stringify({json.dumps(cases)}.map((c) => usFees(c.side, c.qty, c.qty * c.price, c.day))));",
    )
    assert out.returncode == 0, out.stderr
    model = USCostModel()
    for c, js in zip(cases, json.loads(out.stdout), strict=True):
        py = model.fees("BUY" if c["side"] > 0 else "SELL", c["qty"], c["price"], Instrument("US.AAPL"), date.fromisoformat(c["day"]))
        for part in ("commission", "platform", "levies", "settlement", "total"):
            assert js[part] == pytest.approx(getattr(py, part), abs=1e-9), (part, c)


def test_report_prints_json() -> None:
    out = _run("tests/js/report.mjs", str(FIXTURES / "ibkr-activity-2025.csv"), str(FIXTURES / "prices-2025.bin"), "2025")
    assert out.returncode == 0, out.stderr
    report = json.loads(out.stdout)
    assert report["counts"]["trades"] == 56
    assert sum(report["parts"].values()) == pytest.approx(report["total"])
    bad = _run("tests/js/report.mjs", str(FIXTURES / "prices-2025.bin"), str(FIXTURES / "prices-2025.bin"))
    assert bad.returncode == 1
    assert bad.stderr.startswith("columns:")
