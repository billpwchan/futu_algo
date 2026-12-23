"""Do Nothing against ten common trading rules, year by year, for ``docs/do-nothing.md``.

    python scripts/nothing_record.py TABLES_DIR      # prints the tables of the page
    python scripts/nothing_record.py TABLES_DIR --falls   # the same with stocks that lost two thirds in a week

TABLES_DIR holds the prices-YEAR.bin files of ``price_tables.py``. Every US and Hong Kong stock is held
as each year starts. Do Nothing keeps it. A rule looks at weekly closes and acts at the same close;
while it is out, the money is in Treasury bills. A stock counts for a rule when the rule touched it. Funds, and stocks under US$5 or HK$1 at
the start of the year, are left out. Rules pay no fees and no spread, which flatters them. The tables
hold the stocks listed today, which flatters holding.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
from nothing_odds import CASH, FLOOR, funds, growth

from futu_algo.review.table import PriceTable

Line = np.ndarray[Any, Any]
# These sell once and stay out: the year's path, worth 1 at its start, to the weeks that say sell.
ONCE: dict[str, Callable[[Line], Line]] = {
    "Take profit at +10%": lambda x: x >= 1.10,
    "Take profit at +20%": lambda x: x >= 1.20,
    "Take profit at +50%": lambda x: x >= 1.50,
    "Stop loss at −8%": lambda x: x <= 0.92,
    "Stop loss at −20%": lambda x: x <= 0.80,
    "Trailing stop, 15% off the high": lambda x: x <= 0.85 * np.maximum.accumulate(x),
}
# These hold only while the week before said so, and need the year before for their averages.
WHILE: dict[str, Callable[[Line], bool]] = {
    "Hold above the 10-week average": lambda x: bool(x[-1] > x[-10:].mean()),
    "Hold above the 40-week average": lambda x: bool(x[-1] > x[-40:].mean()),
    "Hold what rose in the last 13 weeks": lambda x: bool(x[-1] > x[-14]),
}
MAY = "Sell in May, back in November"


def play(step: Line, cash: Line, months: list[int], before: Line | None) -> dict[str, tuple[float, bool]]:
    """What each rule ends the year with, and whether it ever differed from holding."""
    n = len(step)
    value = np.concatenate([[1.0], np.cumprod(step)])
    out: dict[str, tuple[float, bool]] = {}

    def run(held: Line) -> tuple[float, bool]:
        return float(np.prod(np.where(held, step, cash))), not held.all()

    for name, test in ONCE.items():
        hits = np.flatnonzero(test(value)[1:n]) + 1
        out[name] = run(np.arange(n) < (int(hits[0]) if len(hits) else n))
    out[MAY] = run(np.array([not 5 <= m <= 10 for m in months]))
    if before is not None and len(before) >= 52:
        past = np.concatenate([[1.0], np.cumprod(before)])
        line = np.concatenate([past / past[-1], value[1:]])
        k = len(past)
        for name, on in WHILE.items():
            out[name] = run(np.array([on(line[:k + i]) for i in range(n)]))
    return out


def main() -> int:
    falls = sys.argv[2:] == ["--falls"]
    if len(sys.argv) != 2 + falls:
        print(__doc__)
        return 2
    tables = [PriceTable(p.read_bytes()) for p in sorted(Path(sys.argv[1]).glob("prices-*.bin"))]
    fund, rules, total, near = funds(), [*ONCE, MAY, *WHILE], [0, 0, 0], [0, 0]
    grown = [{k: g for k in t.symbols if (g := growth(t, k, falls)) is not None} for t in tables]
    for market in FLOOR:
        cells: dict[str, list[str]] = {r: [] for r in rules}
        won, by_mean = [0] * len(tables), [0] * len(tables)
        fought = [0] * len(tables)
        for y, table in enumerate(tables):
            cash, months = grown[y][CASH], [d.month for d in table.grid[1:]]
            leads: dict[str, list[float]] = {r: [] for r in rules}
            for key, step in grown[y].items():
                if key.endswith(".HK") != (market == "HK") or key.removesuffix(".HK") in fund[market]:
                    continue
                if (table.closes(key)[0] or 0) < FLOOR[market]:
                    continue
                hold = float(np.prod(step))
                for name, (end, acted) in play(step, cash, months, grown[y - 1].get(key) if y else None).items():
                    if acted:
                        leads[name].append(hold - end)
            for name, lead in leads.items():
                if not lead:
                    cells[name].append("")
                    continue
                share, mean = float(np.mean(np.array(lead) > 0)), float(np.mean(lead))
                fought[y] += 1
                won[y] += share > 0.5
                near[share > 0.5] += abs(share - 0.5) < 0.015
                by_mean[y] += mean > 0
                cells[name].append(f"{share:.0%}, {mean * 100:+.1f}".replace("-", "−"))
        years = [str(t.year) for t in tables]
        print(f"\n{market}, prices to {tables[-1].end}\n\n| Rule | " + " | ".join(years) + " |\n|:--|" + "--:|" * len(years))
        for name in rules:
            print(f"| {name} | " + " | ".join(cells[name]) + " |")
        for title, x in (("Ahead on more than half of the stocks", won), ("Ahead on average", by_mean)):
            print(f"| **{title}** | " + " | ".join(f"{a} of {b}" for a, b in zip(x, fought, strict=True)) + " |")
        total = [a + b for a, b in zip(total, (sum(won), sum(by_mean), sum(fought)), strict=True)]
    print(f"\nIn all: ahead on more than half of the stocks {total[0]}, ahead on average {total[1]}, of {total[2]}")
    print(f"Within 1.5 points of half: {near[1]} ahead, {near[0]} behind")
    return 0


if __name__ == "__main__":
    sys.exit(main())
