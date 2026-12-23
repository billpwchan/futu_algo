"""What ``docs/ai-traders.md`` says about AI traders whose trades are public, from the logs themselves.

    python scripts/ai_traders.py DIR [--throws 20000] [--tables TABLES_DIR]

DIR keeps what is downloaded, about 5 MB: the logs from GitHub and hourly prices from Yahoo, which has them for two
years. The six models of AI-Trader ended up trading by the hour, so their darts are thrown on hourly prices here;
ChatGPT's account goes through ``futu-algo score`` as any file does.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from itertools import pairwise
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from futu_algo.nothing import score
from futu_algo.nothing.book import read_file
from futu_algo.nothing.luck import Swap
from futu_algo.review import PriceTables

NEW_YORK = ZoneInfo("America/New_York")
RAW = "https://raw.githubusercontent.com"
CONTEST = f"{RAW}/HKUDS/AI-Trader/c8b24a00b106279ec17f434421b8978e0b5e341d/data/agent_data"
MODELS = ("MiniMax-M2", "deepseek-chat-v3.1", "claude-3.7-sonnet", "gpt-5", "gemini-2.5-flash", "qwen3-max")
MICROCAP = f"{RAW}/LuckyOne7777/LLM-Trading-Lab/main/Experiments/chatgpt_micro-cap/csv_files/Trade%20Log.csv"
STARTED, ENDED = date(2025, 10, 1), date(2025, 11, 7)
# Until this day the contest was daily: its orders were filled at the open, whatever hour the log was given later.
DAILY = date(2025, 10, 30)
# When the logs were committed (UTC), and the last day in them. MiniMax-M2's came with the second line of 28 October.
PUBLISHED = (("2025-10-23T18:24", "2025-10-22"), ("2025-10-24T14:51", "2025-10-23"), ("2025-10-25T13:16", "2025-10-24"),
             ("2025-10-28T03:32", "2025-10-27"), ("2025-10-28T13:47", "2025-10-27"), ("2025-10-29T04:05", "2025-10-28"),
             ("2025-10-30T02:46", "2025-10-29"), ("2025-10-31T01:40", "2025-10-30"), ("2025-11-01T03:01", "2025-10-31"),
             ("2025-11-04T16:07", "2025-11-03"), ("2025-11-06T05:07", "2025-11-04"), ("2025-11-07T08:20", "2025-11-06"))
LATER = {"MiniMax-M2": "2025-10-28T13:47"}
CASH = 10_000.0
# A dart lands on one of this many of the hundred stocks, those that swung about as much.
ALIKE = 25


def fetch(url: str, path: Path) -> bytes:
    if not path.exists():
        for wait in (0, 2, 8):
            time.sleep(wait)
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
                    path.write_bytes(r.read())
                break
            except urllib.error.HTTPError as exc:
                if exc.code in (400, 404):
                    path.write_bytes(b"")
                    break
        else:
            raise SystemExit(f"cannot get {url}")
    return path.read_bytes()


def bars(symbol: str, home: Path) -> dict[int, tuple[float, float, float]]:
    a, b = (int(datetime(d.year, d.month, d.day, tzinfo=UTC).timestamp()) for d in (date(2025, 7, 1), date(2025, 11, 9)))
    body = fetch(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?period1={a}&period2={b}&interval=60m",
                 home / f"{symbol}.json")
    if not body:
        return {}
    r = json.loads(body)["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    return {t: (o, c, o * (v or 0)) for t, o, c, v in zip(r["timestamp"], q["open"], q["close"], q["volume"], strict=True)
            if o and c}


class Hours:
    """The price of every stock at the start of every hour, and at the last close."""

    def __init__(self, symbols: list[str], home: Path) -> None:
        with ThreadPoolExecutor(4) as pool:
            found = dict(zip([*symbols, "QQQ"], pool.map(lambda s: bars(s, home), [*symbols, "QQQ"]), strict=True))
        self.missing = [s for s, b in found.items() if not b]
        self.grid = np.array(sorted(found["QQQ"]))
        self.symbols = [s for s in symbols if found[s]]
        self.rows = np.array([self._row(found[s]) for s in self.symbols])
        self.index = self._row(found["QQQ"])
        before = self.grid.searchsorted(self.stamp(STARTED))
        self.swing = np.diff(np.log(self.rows[:, :before]), axis=1).std(axis=1)
        traded = np.array([sum(b[2] for t, b in found[s].items() if t < self.grid[before]) for s in self.symbols])
        self.traded = traded / traded.sum()

    def _row(self, found: dict[int, tuple[float, float, float]]) -> np.ndarray[Any, Any]:
        out, last = [], next(iter(found.values()))[0]
        for t in self.grid:
            if int(t) in found:
                out.append(found[int(t)][0])
                last = found[int(t)][1]
            else:
                out.append(last)
        return np.array([*out, last])

    @staticmethod
    def stamp(day: date, hour: int = 0) -> float:
        return datetime(day.year, day.month, day.day, hour, tzinfo=NEW_YORK).timestamp()

    def at(self, when: str) -> int:
        """The hour of an order in a log."""
        if when[:10] <= DAILY.isoformat():
            when = f"{when[:10]} 09:30:00"
        return int(np.abs(self.grid - datetime.fromisoformat(when).replace(tzinfo=NEW_YORK).timestamp()).argmin())

    def after(self, commit: str) -> int:
        """The first hour that begins after a commit."""
        return int(self.grid.searchsorted(datetime.fromisoformat(commit).replace(tzinfo=UTC).timestamp()))

    def alike(self, symbol: str) -> np.ndarray[Any, Any]:
        if symbol not in self.symbols:
            return np.arange(len(self.symbols))
        return np.abs(self.swing - self.swing[self.symbols.index(symbol)]).argsort()[:ALIKE]


Trade = tuple[int, str, int, float, float]


def as_logged(log: list[dict[str, Any]], hours: Hours) -> list[Trade]:
    """The orders of a log at the prices in it."""
    out = []
    for before, after in pairwise(log):
        act = after["this_action"]
        if act["action"] == "no_trade" or before["positions"].get(act["symbol"], 0) == after["positions"].get(act["symbol"], 0):
            continue
        price = abs(after["positions"]["CASH"] - before["positions"]["CASH"]) / act["amount"]
        out.append((hours.at(after["date"]), act["symbol"], 1 if act["action"] == "buy" else -1, act["amount"], price))
    return out


def followed(model: str, log: list[dict[str, Any]], hours: Hours) -> list[Trade]:
    """What somebody would have traded who copied the log's holdings in the first hour after every commit."""
    out: list[Trade] = []
    have: dict[str, float] = {}
    for commit, last in PUBLISHED:
        if commit < LATER.get(model, ""):
            continue
        at, want = hours.after(commit), [r for r in log if r["date"][:10] <= last][-1]["positions"]
        for s in hours.symbols:
            if change := want.get(s, 0) - have.get(s, 0):
                price = float(hours.rows[hours.symbols.index(s), at])
                out.append((at, s, 1 if change > 0 else -1, abs(change), price))
        have = want
    return out


def judge(trades: list[Trade], hours: Hours, throws: int) -> str:
    """Trades against cash, the index and the darts."""
    rng = np.random.default_rng(1)
    mine, fund, darts, heavy = 0.0, 0.0, np.zeros(throws), np.zeros(throws)
    for symbol in sorted({s for _, s, *_ in trades}):
        spots, thrown, big = Swap(), Swap(), Swap()
        land = hours.rows[rng.choice(hours.alike(symbol), throws)]
        large = hours.rows[rng.choice(len(hours.symbols), throws, p=hours.traded)]
        # A stock that has left the market since has no price but those it was traded at; no log still held one at the end.
        last = float(hours.rows[hours.symbols.index(symbol), -1]) if symbol in hours.symbols else 0.0
        for at, s, side, q, p in trades:
            if s == symbol:
                mine += side * q * (last - p)
                fund += spots.gain(side, q, q * p, hours.index[at], hours.index[-1])
                darts += thrown.gain(side, q, q * p, land[:, at], land[:, -1])
                heavy += big.gain(side, q, q * p, large[:, at], large[:, -1])
    return (f"{len(trades):4d} trades  against nothing {mine:+7.0f}  against the index {mine - fund:+7.0f}  "
            f"a dart does as well {100 * (darts >= mine).mean():3.0f} in 100, one that prefers what trades most "
            f"{100 * (heavy >= mine).mean():3.0f}")


def contest(home: Path, throws: int) -> None:
    logs = {m: [json.loads(x) for x in fetch(f"{CONTEST}/{m}/position/position.jsonl", home / f"{m}.jsonl").splitlines() if x]
            for m in MODELS}
    symbols = sorted({s for log in logs.values() for s in log[0]["positions"]} - {"CASH"})
    hours = Hours(symbols, home)
    start = hours.at(f"{STARTED} 09:30:00")
    print(f"AI-Trader, US${CASH:,.0f} each, {STARTED} to {ENDED}. No prices: {', '.join(hours.missing) or 'none'}. "
          f"All in QQQ from the first hour: {CASH * (hours.index[-1] / hours.index[start] - 1):+.0f}")
    print("  as logged")
    for model, log in logs.items():
        print(f"    {model:20s}{judge(as_logged(log, hours), hours, throws)}")
    print("  copied from the first hour after every commit")
    for model, log in logs.items():
        print(f"    {model:20s}{judge(followed(model, log, hours), hours, throws)}")


def microcap(home: Path, tables: Path | None) -> None:
    """The log has three lines twice, which would sell shares that were not there."""
    rows = list(csv.reader(io.StringIO(fetch(MICROCAP, home / "microcap.csv").decode("utf-8-sig"))))
    body = [dict(zip(rows[0], r, strict=True)) for r in dict.fromkeys(map(tuple, rows[1:]))]
    path = home / "chatgpt.csv"
    with path.open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["date", "side", "symbol", "quantity", "price"])
        for r in body:
            buy = bool(r["Shares Bought"])
            out.writerow([r["Date"], "buy" if buy else "sell", r["Ticker"], r["Shares Bought" if buy else "Shares Sold"],
                          r["Buy Price" if buy else "Sell Price"]])
    s = score(read_file(path), PriceTables(tables).load).to_dict()
    g = s["by"]["chatgpt"]
    print(f"ChatGPT's US$100 of small companies, 30 June to 26 December 2025, {len(rows) - 1 - len(body)} repeated lines "
          f"left out. Prices of {s['end']}\n    {g['ideas']} trades  against nothing {g['total']:+.2f}  "
          f"against the index {g['pick']:+.2f}  a dart does as well {100 * g['dart']:.0f} in 100")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("home", type=Path)
    p.add_argument("--throws", type=int, default=20_000)
    p.add_argument("--tables", type=Path, help="folder with prices-YEAR.bin, instead of downloading them")
    a = p.parse_args()
    a.home.mkdir(parents=True, exist_ok=True)
    contest(a.home, a.throws)
    microcap(a.home, a.tables)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
