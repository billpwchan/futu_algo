"""The review is written twice, in JavaScript for the page and in Python for the terminal.
Both must say the same of the same file, number for number."""

from __future__ import annotations

import csv
import json
import random
import shutil
import subprocess
from datetime import date, timedelta
from pathlib import Path

import pytest

from futu_algo.review.engine import review
from futu_algo.review.readers import read
from futu_algo.review.table import PriceTable

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "review"
TABLE = FIXTURES / "prices-2025.bin"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="needs Node")


def javascript(path: Path) -> object:
    assert NODE is not None
    out = subprocess.run([NODE, str(ROOT / "tests" / "js" / "report.mjs"), str(path), str(TABLE), "2025"],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def python(path: Path) -> object:
    report = review(read(path.read_bytes()), PriceTable(TABLE.read_bytes()), 2025)
    return json.loads(json.dumps(report.to_dict()))


def differences(a: object, b: object, at: str = "") -> list[str]:
    if isinstance(a, dict) and isinstance(b, dict):
        return [d for k in sorted({*a, *b})
                for d in (differences(a[k], b[k], f"{at}.{k}") if k in a and k in b else [f"{at}.{k}: only in one"])]
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{at}: {len(a)} and {len(b)} items"]
        return [d for i, (x, y) in enumerate(zip(a, b, strict=True)) for d in differences(x, y, f"{at}[{i}]")]
    if isinstance(a, int | float) and isinstance(b, int | float) and not isinstance(a, bool):
        return [] if a == pytest.approx(b, rel=1e-7, abs=1e-4) else [f"{at}: {a} and {b}"]
    return [] if a == b else [f"{at}: {a!r} and {b!r}"]


@pytest.mark.parametrize("name", ["futu-annual-2025.xlsx", "ibkr-activity-2025.csv", "futu-fills-2025.csv"])
def test_the_example_account(name: str) -> None:
    assert differences(javascript(FIXTURES / name), python(FIXTURES / name)) == []


@pytest.mark.parametrize("seed", range(12))
def test_random_fills(seed: int, tmp_path: Path) -> None:
    rnd = random.Random(seed)
    near = {"AAPL": 230, "NFLX": 1000, "NVDA": 130, "TSLA": 330, "PLTR": 120, "0700.HK": 480, "9992.HK": 180,
            "1211.HK": 330, "0005.HK": 85, "UNLISTED": 12, "AAPL 250620 C 200": 14, "NVDA 260116 P 100": 6}
    rows = []
    for _ in range(rnd.randint(1, 90)):
        symbol = rnd.choice(list(near))
        option = " " in symbol
        day = date(2025, 1, 2) + timedelta(days=rnd.randrange(0, 160 if option else 363))
        price = round(near[symbol] * rnd.uniform(0.9, 1.1), 2)
        fee = "" if seed % 3 == 0 else round(rnd.uniform(1, 60), 2)
        rows.append([day.isoformat(), rnd.choice(["buy", "sell"]), symbol, rnd.randint(1, 9) * (1 if option else 100),
                     price, fee, "HKD" if symbol.endswith(".HK") else "USD"])
    rows.sort(key=lambda r: str(r[0]), reverse=seed % 2 == 0)
    path = tmp_path / "fills.csv"
    with path.open("w", newline="") as f:
        csv.writer(f).writerows([["date", "side", "symbol", "quantity", "price", "fee", "currency"], *rows])
    assert differences(javascript(path), python(path)) == []


def test_rows_that_cannot_be_read_are_counted_alike(tmp_path: Path) -> None:
    path = tmp_path / "fills.csv"
    path.write_text(
        "date,side,symbol,quantity,price,fee,currency,status\n"
        "2025-02-03,buy,AAPL,10,230,1,USD,Filled\n"
        "2025-02-04,buy,AAPL,10,231,1,USD,Cancelled\n"
        ",buy,NVDA,10,120,1,USD,Filled\n"
        "2025-02-05,transfer,NVDA,10,120,1,USD,Filled\n"
        "2025-02-06,buy,NVDA,10,,1,USD,Filled\n"
        "2025-02-07,sell,28123,1000,0.2,1,HKD,Filled\n")
    js, py = javascript(path), python(path)
    # Each names the reasons in its own words; how many rows are missing is the same.
    for report in (js, py):
        assert isinstance(report, dict)
        assert [w.pop("why", None) and w["n"] for w in report["warnings"]] == [None, 3]
    assert differences(js, py) == []
