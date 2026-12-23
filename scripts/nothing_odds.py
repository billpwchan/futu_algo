"""Count what stocks did in the 13 weeks after a rise or a fall, for ``futu-algo ask``.

    python scripts/nothing_odds.py TABLES_DIR        # writes src/futu_algo/nothing/odds.json

TABLES_DIR holds the prices-YEAR.bin files of ``price_tables.py``. The quarters do not overlap.
Returns include dividends and the shares of spin-offs, before tax and fees. Cash is BIL, a fund of
Treasury bills; the index is VOO in the US and 2800 in Hong Kong. Stocks under US$5 or HK$1 at the
start of a year are left out. The tables hold the stocks listed today, so those that went bust are
missing, which flatters holding.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).parent))

import price_tables as source

from futu_algo.nothing.odds import WEEKS
from futu_algo.review.table import PriceTable

OUT = Path(__file__).parents[1] / "src" / "futu_algo" / "nothing" / "odds.json"
EDGES = (None, -0.30, -0.15, -0.05, 0.05, 0.15, 0.30, None)
FLOOR = {"US": 5.0, "HK": 1.0}
INDEX = {"US": "VOO", "HK": "02800.HK"}
CASH = "BIL"
# No stock triples or loses two thirds in a week often; the table's unadjusted splits do.
JUMP = 3.0
FEWEST = 30


def funds() -> dict[str, set[str]]:
    rows = [line.split("|") for line in source.get(source.US_LIST).decode("utf-8", "replace").splitlines()[1:-1]]
    hk = {str(r[0]) for r in source.hk_list(source.HK_LIST) if r[2] != "Equity"}
    return {"US": {r[1] for r in rows if r[5] == "Y"}, "HK": hk}


def growth(table: PriceTable, key: str, falls: bool = False) -> np.ndarray[Any, Any] | None:
    """What one unit of money became over each grid step, or None when the row has a gap or a false jump.
    ``falls`` keeps the rows that lost two thirds in a week: some are splits Yahoo missed, some are crashes."""
    closes = table.closes(key)
    if key in table.stale or any(c is None for c in closes):
        return None
    price = np.array([c / table.split_factor(key, d) for c, d in zip(closes, table.grid, strict=True) if c])
    paid = np.zeros(len(price))
    for day, amount in table.dividends(key) + table.spins(key):
        paid[next(i for i, d in enumerate(table.grid) if d >= day)] += amount
    step: np.ndarray[Any, Any] = (price[1:] + paid[1:]) / price[:-1]
    return None if step.max() > JUMP or (1 / step.min() > JUMP and not falls) else step


def count(tables: list[PriceTable], fund: dict[str, set[str]]) -> dict[str, Any]:
    starts = np.cumsum([0, *(len(t.grid) - 1 for t in tables)])
    steps: dict[str, np.ndarray[Any, Any]] = {}
    low_price: dict[str, set[int]] = defaultdict(set)
    for n, table in enumerate(tables):
        for key in table.symbols:
            row = growth(table, key)
            if row is None:
                continue
            steps.setdefault(key, np.full(starts[-1], np.nan))[starts[n]:starts[n + 1]] = row
            if (table.closes(key)[0] or 0) < FLOOR["HK" if key.endswith(".HK") else "US"]:
                low_price[key].add(n)
    found: dict[tuple[str, int], list[tuple[int, bool, bool]]] = defaultdict(list)
    for at in range(WEEKS, starts[-1] - WEEKS + 1, WEEKS):
        year = int(np.searchsorted(starts, at, "right")) - 1
        cash = float(np.prod(steps[CASH][at:at + WEEKS]))
        index = {m: float(np.prod(steps[k][at:at + WEEKS])) for m, k in INDEX.items()}
        for key, row in steps.items():
            before, after = row[at - WEEKS:at], row[at:at + WEEKS]
            if year in low_price[key] or np.isnan(before).any() or np.isnan(after).any():
                continue
            market = "HK" if key.endswith(".HK") else "US"
            group = f"{market}-fund" if key.removesuffix(".HK") in fund[market] else market
            moved, then = float(np.prod(before)) - 1, float(np.prod(after))
            bucket = next(i for i, high in enumerate(EDGES[1:]) if high is None or moved < high)
            found[group, bucket].append((at, then > cash, then > index[market]))
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for (group, bucket), rows in sorted(found.items()):
        quarter: dict[int, list[bool]] = defaultdict(list)
        for at, beat, _ in rows:
            quarter[at].append(beat)
        shares = [sum(x) / len(x) for x in quarter.values() if len(x) >= FEWEST]
        if len(shares) < 8:
            continue
        groups[group].append({
            "low": EDGES[bucket], "high": EDGES[bucket + 1], "cases": len(rows),
            "cash": round(sum(r[1] for r in rows) / len(rows), 3), "index": round(sum(r[2] for r in rows) / len(rows), 3),
            "worst": round(min(shares), 3), "best": round(max(shares), 3),
        })
    return dict(groups)


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    tables = [PriceTable(p.read_bytes()) for p in sorted(Path(sys.argv[1]).glob("prices-*.bin"))]
    fund = funds()
    groups = count(tables, fund)
    listed = {"US": {k for k in tables[-1].symbols if not k.endswith(".HK")},
              "HK": {k.removesuffix(".HK") for k in tables[-1].symbols if k.endswith(".HK")}}
    OUT.write_text(json.dumps({
        "built": date.today().isoformat(), "from": tables[0].start.isoformat(), "to": tables[-1].end.isoformat(),
        "groups": groups, "funds": {m: " ".join(sorted(fund[m] & listed[m])) for m in fund},
    }, indent=1) + "\n", encoding="utf-8")
    for group, rows in groups.items():
        for r in rows:
            print(f"{group:8} {r['low'] or -1:+.2f}..{r['high'] or 9:+.2f} {r['cases']:6d}  cash {r['cash']:.1%} "
                  f"({r['worst']:.0%}-{r['best']:.0%})  index {r['index']:.1%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
