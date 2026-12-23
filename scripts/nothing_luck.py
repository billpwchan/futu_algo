"""What ``futu-algo score`` makes of traders who know nothing, and of traders who know something.

    python scripts/nothing_luck.py TABLES_DIR [--throws 400]

TABLES_DIR holds the prices-YEAR.bin files of ``price_tables.py``. Three questions:

1. How often is a stock bought at random ahead of cash that earns nothing, and of the index, at the end of the year?
2. Of traders who pick at random, how many does the dart count take for skilled? It should be one in twenty.
3. Of traders who do know something, how many does it find, after how many ideas?
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from futu_algo.nothing import luck
from futu_algo.nothing.book import Idea, score
from futu_algo.review.ledger import ReviewError
from futu_algo.review.table import PriceTable

WEEKS = 13


def rising(table: PriceTable, market: str, rng: np.random.Generator, n: int = 20000) -> str:
    board = luck._Board([table], market, rng)
    at = rng.integers(0, len(board.days) - 4, n)
    pick = rng.integers(0, len(board.rows), n)
    keep = ~board.cheap[pick, at]
    at, pick = at[keep], pick[keep]
    grown = np.exp(board.rows[pick, -1] - board.rows[pick, at])
    fund = np.array([luck.index_growth([table], market, d) or np.nan for d in board.days])
    return f"{table.year} {market}  ahead of nothing {100 * (grown > 1).mean():3.0f}%  ahead of the index {100 * (grown > fund[at]).mean():3.0f}%"


def false_alarms(tables: list[PriceTable], market: str, rng: np.random.Generator, traders: int = 400, ideas: int = 15) -> str:
    last = tables[-1]
    board = luck._Board(tables, market, rng)
    of = {board.path(k).tobytes(): k for k in last.symbols  # type: ignore[union-attr]
          if k.endswith(".HK") == (market == "HK") and board.path(k) is not None}
    keys = [k for r in board.rows if (k := of.get(r.tobytes()))]
    middle = tables[-2]
    book = []
    for who in range(traders):
        for key in rng.choice(keys, ideas, replace=False):
            at = int(rng.integers(0, len(middle.grid) - 4))
            price = middle.closes(key)[at] or 0
            if price >= luck.FLOOR[market]:
                side = 1 if rng.random() < 0.5 else -1
                book.append(Idea(middle.grid[at], side, str(key), 1000 / price, price, 0.0, "USD", f"w{who}"))

    def load(year: int) -> PriceTable:
        for t in tables:
            if t.year == year:
                return t
        raise ReviewError("table_none", year=year)

    found = np.array([x for x in score(book, load, base="USD", today=last.end).darts.values() if x is not None])
    return (f"{market}  {len(found)} traders at random: {100 * (found <= 0.05).mean():.0f}% beat 95 darts in 100, "
            f"{100 * (found >= 0.95).mean():.0f}% lose to 95")


def power(tables: list[PriceTable], rng: np.random.Generator, throws: int, traders: int = 300) -> list[str]:
    """A trader sees the next quarter of two random stocks and buys the better one a little more often than not."""
    board = luck._Board(tables, "US", rng)
    rows, width = board.rows, len(board.days)
    out = []
    for right in (0.5, 0.6, 0.7):
        cells = []
        for n in (10, 30, 100, 300):
            hits = 0
            for _ in range(traders):
                at = rng.integers(luck.BEFORE, width - WEEKS, n)
                two = rng.integers(0, len(rows), (2, n))
                gain = np.exp(rows[two, at + WEEKS] - rows[two, at]) - 1
                better = gain.argmax(axis=0)
                mine = gain[np.where(rng.random(n) < right, better, 1 - better), np.arange(n)]
                dart = rng.integers(0, len(rows), (throws, n))
                thrown = np.exp(rows[dart, at + WEEKS] - rows[dart, at]) - 1
                hits += (thrown.sum(axis=1) >= mine.sum()).mean() <= 0.05
            cells.append(f"{n} ideas {100 * hits / traders:3.0f}%")
        out.append(f"takes the better of two {100 * right:.0f}% of the time:  " + "  ".join(cells))
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("tables", type=Path)
    p.add_argument("--throws", type=int, default=400)
    a = p.parse_args()
    tables = [PriceTable(f.read_bytes()) for f in sorted(a.tables.glob("prices-*.bin"))]
    rng = np.random.default_rng(12)
    for t in tables:
        for market in ("US", "HK"):
            print(rising(t, market, rng), flush=True)
    for market in ("US", "HK"):
        print(false_alarms(tables[-3:], market, rng), flush=True)
    for line in power(tables[-3:], rng, a.throws):
        print(line, flush=True)
    return 0


if __name__ == "__main__":
    print(f"counted on {date.today():%d %b %Y}")
    sys.exit(main())
