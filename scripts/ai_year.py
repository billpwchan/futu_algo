"""What ``docs/ai-traders-2026.md`` says about a year of AI traders in public, from their own records.

    python scripts/ai_year.py DIR [--pictures]

DIR keeps what is downloaded, about 10 MB: the records from GitHub, each at the commit it was read at, and daily prices
from Yahoo. Every account is put beside the S&P 500 over its own days. How far it is from luck is the t of what it
made beyond its share of the market's moves: between -2 and 2, the days it has cannot tell it from chance.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import time
import urllib.request
from bisect import bisect_right
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from math import sqrt
from pathlib import Path
from statistics import mean, stdev
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
ROOT = Path(__file__).resolve().parents[1]
# As in site_images.py.
INKS = {"paper": ("#f4f4f1", "#111", "#5d5d5a", "#8f8f8b"), "ink": ("#121212", "#f2f1ec", "#b3b2ad", "#7d7c78")}
READ_AT = {
    "MaxWellApexLab/llm-trading-arena": "007da2e2a308259636c2d8f3aab822d6d2208aff",
    "arinouri/ai-stock-picks-arena": "db92afc2966704cd175a7ac2354046fff0c1437e",
    "noopdude1-coder/claude-investment-trader": "f9f12a2262afbef651845196c725ae01efd79023",
    "HOSH19/Claude_Trader": "cd9010a2dc89728c26517ef62c2e032781df4729",
    "nuntipatrukpo-coder/mindx-portfolio": "e08e4a4602fb2384e65285c181878d71a567ef39",
    "ejmacor/Claude-Trader-Experiment-": "9667d4569f827f58d527c4a2cac686826558062d",
    "Vishvesh-Trivedi/LLM-Portfolio-Manager": "42b335c5d4d3e88e17276ab8be1723281c174497",
    "dandisto-TC/claude-trading-dashboard": "d35f21180e874f500e490b27dd32d30876844061",
    "madebysm/aipapertrades": "53bbeaabe5d665549aac1aa035042c6b61f94d37",
}
MONTHS = {m: i for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}
# When ai-stock-picks-arena told its AIs to pass when in doubt. Some had answered that evening, some had not.
EVENING, CHANGED = "2026-10-15", "2026-10-16T01:43"
# What was asked of GitHub's search on 24 December 2026, for repositories pushed to since January or later.
SEARCHES = (
    "ai trader", "llm trading", "chatgpt portfolio", "claude portfolio", "ai portfolio paper", "claude trading", "gpt trading live", "llm portfolio",
    "ai hedge fund live", "trading arena", "ai stock picks", "agent trading alpaca", "ai 炒股", "大模型 交易", "micro cap chatgpt", "claude paper trading",
    "gpt paper trading", "llm paper trading", "ai paper trading stocks", "claude alpaca", "llm alpaca", "autonomous trader stocks",
    "ai portfolio challenge", "ai trading journal", "ai trading bot public log", "claude stock", "gemini trading", "deepseek trading", "llm investing",
    "ai investing experiment", "ai fund public", "chatgpt trading", "chatgpt stocks", "gpt stock picks", "claude invest", "claude trader", "gemini stock",
    "grok trading", "ai trader experiment", "llm trader", "llm stock", "ai stock portfolio", "ai fund manager", "autonomous portfolio", "ai investor",
    "trading agent live", "ai vs s&p 500", "ai beat the market", "AI 选股", "AI 交易 实盘", "llm benchmark trading live",
)
Values = dict[str, float]


def fetch(url: str, path: Path) -> str:
    if not path.exists():
        for wait in (0, 2, 8):
            time.sleep(wait)
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
                    path.write_bytes(r.read())
                break
            except OSError as exc:
                print(f"{url}: {exc}", file=sys.stderr)
        else:
            raise SystemExit(f"cannot get {url}")
    return path.read_text(encoding="utf-8-sig")


class Year:
    def __init__(self, home: Path) -> None:
        self.home = home
        self.spy = self.closes("SPY")
        self.days = sorted(self.spy)

    def closes(self, symbol: str) -> Values:
        a, b = (int(datetime(*d, tzinfo=UTC).timestamp()) for d in ((2026, 1, 1), (2026, 12, 24)))
        r = json.loads(fetch(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?period1={a}&period2={b}&interval=1d",
                             self.home / f"{symbol}.json"))["chart"]["result"][0]
        rows = zip(r["timestamp"], r["indicators"]["adjclose"][0]["adjclose"], strict=True)
        return {datetime.fromtimestamp(t, NEW_YORK).date().isoformat(): c for t, c in rows if c}

    def read(self, repo: str, path: str) -> str:
        return fetch(f"https://raw.githubusercontent.com/{repo}/{READ_AT[repo]}/{path}",
                     self.home / f"{repo.split('/')[1]}-{path.replace('/', '-')}")

    def closing(self, values: Values, back: int) -> Values:
        """The account at each close, when a record of day D is of the last close at least ``back`` days before it."""
        out = {}
        for day, v in sorted(values.items()):
            i = bisect_right(self.days, (date.fromisoformat(day) - timedelta(days=back)).isoformat()) - 1
            if i >= 0:
                out[self.days[i]] = v
        return out

    def beside(self, name: str, values: Values, index: Values | None = None, lags: tuple[int, ...] = (0, 1)) -> None:
        """An account beside the index. Some write Friday's close down as Saturday's, in the time of another place."""
        index, best = index or self.spy, None
        for back in lags:
            at = self.closing(values, back)
            days = [d for d in self.days if d in at and d in index]
            steps = [(at[b] / at[a] - 1, index[b] / index[a] - 1) for a, b in pairwise(days) if at[a] > 0]
            n, my, mx = len(steps), mean(y for y, _ in steps), mean(x for _, x in steps)
            sxx, syy = sum((x - mx) ** 2 for _, x in steps), sum((y - my) ** 2 for y, _ in steps)
            sxy = sum((x - mx) * (y - my) for y, x in steps)
            beta, like = sxy / sxx, sxy / sqrt(sxx * syy) if syy else 0.0
            off = sqrt(max(syy - beta * sxy, 0) / (n - 2) * (1 / n + mx * mx / sxx))
            if best is None or like > best[0]:
                best = (like, days, at, beta, (my - beta * mx) / off if off else 0.0)
        assert best
        _, days, at, beta, t = best
        a, b = days[0], days[-1]
        print(f"  {name:34s}{a} to {b} {len(days):4d} days  account {100 * (at[b] / at[a] - 1):+6.1f}%  "
              f"S&P 500 {100 * (index[b] / index[a] - 1):+6.1f}%  moves with the market {beta:5.2f}  t {t:+.2f}")


def snapshots(text: str) -> Values:
    found = re.findall(r"### (\w{3}) (\d+) — EOD Snapshot[^\n]*\n+\*\*Portfolio:\*\* \$([\d,.]+)", text)
    return {f"2026-{MONTHS[m]:02}-{int(d):02}": float(v.replace(",", "")) for m, d, v in found}


def broker(y: Year) -> None:
    """LLM-Portfolio-Manager keeps one file and writes it over: its Alpaca account of US$100,000 is read from the file's history."""
    repo, path, name = "Vishvesh-Trivedi/LLM-Portfolio-Manager", "StockScreener/portfolio.json", "LLM-Portfolio-Manager"
    commits: dict[str, str] = {}
    for page in range(1, 20):
        url = f"https://api.github.com/repos/{repo}/commits?sha={READ_AT[repo]}&path={path}&per_page=100&page={page}"
        new = {c["sha"]: c["commit"]["committer"]["date"] for c in json.loads(fetch(url, y.home / f"{name}-commits-{page}.json"))}
        commits |= new
        if len(new) < 100:
            break
    (folder := y.home / name).mkdir(exist_ok=True)
    with ThreadPoolExecutor(8) as pool:
        texts = list(pool.map(lambda c: fetch(f"https://raw.githubusercontent.com/{repo}/{c}/{path}", folder / f"{c}.json"), commits))
    values: Values = {}
    for at, text in sorted(zip(commits.values(), texts, strict=True)):
        if worth := json.loads(text).get("broker_equity"):
            values[datetime.fromisoformat(at).astimezone(NEW_YORK).date().isoformat()] = worth
    y.beside(name, values, None, (0,))


def accounts(y: Year) -> None:
    print("Accounts that publish what they are worth")
    rows = json.loads(y.read("noopdude1-coder/claude-investment-trader", "docs/equity.json"))
    y.beside("claude-investment-trader", {r["date"]: r["equity"] for r in rows})
    y.beside("Claude_Trader", snapshots(y.read("HOSH19/Claude_Trader", "memory/TRADE-LOG.md")))
    book = json.loads(y.read("nuntipatrukpo-coder/mindx-portfolio", "portfolio.json"))
    y.beside("mindx-portfolio", {r["date"]: r["total_value"] for r in book["history"]})
    line = csv.DictReader(io.StringIO(y.read("ejmacor/Claude-Trader-Experiment-", "logs/equity_curve.csv")))
    y.beside("Claude-Trader-Experiment", {r["date"]: float(r["equity"]) for r in line})
    orders = [r for r in csv.DictReader(io.StringIO(y.read("ejmacor/Claude-Trader-Experiment-", "logs/trade_log.csv")))
              if r["skipped"] == "False"]
    print(f"    {len(orders)} orders, the last on {orders[-1]['date']}")
    broker(y)
    page = re.sub(r"<[^>]+>", " ", y.read("dandisto-TC/claude-trading-dashboard", "index.html"))
    found = re.search(r"AI portfolio \(Claude\)\s+\$([\d,]+)\s+\$([\d,]+)", page)
    assert found
    a, b = (float(v.replace(",", "")) for v in found.groups())
    print(f"  {'claude-trading-dashboard':34s}2026-08-31 to 2026-12-23            account {100 * (b / a - 1):+6.1f}%  S&P 500 "
          f"{100 * (y.spy['2026-12-23'] / y.spy['2026-08-31'] - 1):+6.1f}%  from its own page")
    # These accounts are in Canadian dollars, and so is the index beside them.
    cad = y.closes("CAD=X")
    index = {d: v * cad[max(k for k in cad if k <= d)] for d, v in y.spy.items()}
    values: dict[str, Values] = defaultdict(dict)
    for r in csv.DictReader(io.StringIO(y.read("madebysm/aipapertrades", "data/values.csv"))):
        if r["race"] == "Stocks":
            at = datetime.fromisoformat(r["time_utc"]).astimezone(NEW_YORK)
            if at.hour < 18:
                values[r["ai"]][at.date().isoformat()] = float(r["value"])
    for ai, v in sorted(values.items()):
        y.beside(f"papertrades.ai stocks, {ai}", v, index, (0,))


def arena(y: Year) -> None:
    print("llm-trading-arena, US stocks: US$100,000 each, and the rules allow no borrowing")
    for name, a in json.loads(y.read("MaxWellApexLab/llm-trading-arena", "data/arena/ledger.json")).items():
        nav = {r["date"]: r["nav"] for r in a["nav_history"]}
        fills = sorted(t["date"] for t in a["trades"] if t["status"] == "filled")
        failed = sorted({r["date"] for r in a["rejected"] if "Error code" in str(r["reason"])})
        now = list(nav.values())[-1]
        print(f"  {name:15s}{min(nav)} to {max(nav)}  now {now:9,.0f}  holds {(now - a['cash']) / now:4.1f} times its money  "
              f"{len(fills):4d} orders filled, the last {fills[-1] if fills else 'never'}  "
              f"model did not answer on {len(failed)} days{f' from {failed[0]}' if failed else ''}  "
              f"wiped out {a.get('liquidations', 0)}")


def picks(y: Year) -> None:
    print("ai-stock-picks-arena: each pick beside the S&P 500 over the same days, in points, a night of picks as one")
    rows = [r for r in csv.DictReader(io.StringIO(y.read("arinouri/ai-stock-picks-arena", "site/data/export.csv")))
            if r["status"] != "void"]
    for who in ("claude", "chatgpt", "grok", "momentum", "fly"):
        mine = [r for r in rows if r["model"] == who]
        nights: dict[str, list[float]] = defaultdict(list)
        for r in mine:
            if r["status"] == "closed" and r["return"] and r["spy_return"]:
                nights[r["entry_date"]].append(100 * (float(r["return"]) - float(r["spy_return"])))
        each = [mean(v) for v in nights.values()]
        print(f"  {who:9s}{sum(map(len, nights.values())):4d} picks on {len(each):2d} nights  {mean(each):+5.2f} a night, "
              f"give or take {1.96 * stdev(each) / sqrt(len(each)):.2f}  last pick {max(r['entry_date'] for r in mine)}")


def passing(y: Year) -> dict[str, list[tuple[str, bool, int]]]:
    """How many new picks each AI handed in, night by night, and whether the rule had changed by then."""
    repo = "arinouri/ai-stock-picks-arena"
    tree = json.loads(fetch(f"https://api.github.com/repos/{repo}/git/trees/{READ_AT[repo]}?recursive=1", y.home / "picks-tree.json"))
    paths = [f["path"] for f in tree["tree"] if re.fullmatch(r"inbox/(claude|chatgpt|grok)/2026-\d\d-\d\d\.json", f["path"])]
    with ThreadPoolExecutor(8) as pool:
        texts = list(pool.map(lambda p: y.read(repo, p), paths))
    evening = {}
    for who in ("claude", "chatgpt", "grok"):
        url = f"https://api.github.com/repos/{repo}/commits?path=inbox/{who}/{EVENING}.json"
        evening[who] = json.loads(fetch(url, y.home / f"picks-{who}-{EVENING}.json"))[0]["commit"]["committer"]["date"] > CHANGED
    out: dict[str, list[tuple[str, bool, int]]] = defaultdict(list)
    for path, text in sorted(zip(paths, texts, strict=True)):
        d, who, day = json.loads(text), path.split("/")[1], path[-15:-5]
        picked = sum(len(d.get(k) or []) for k in ("moonshot", "catalyst", "compounder"))
        out[who].append((day, day > EVENING or (day == EVENING and evening[who]), picked))
    print("New picks an AI handed in, while fewer than ten was an error, and since it is told to pass when in doubt")
    for who, nights in out.items():
        for word, some in (("before", [n for _, late, n in nights if not late]), ("since", [n for _, late, n in nights if late])):
            print(f"  {who:9s}{word:8s}{sum(some):3d} picks on {len(some):2d} nights, {sum(some) / len(some):4.1f} a night")
    return out


PAGE = """<!doctype html><html lang="{lang}"><style>
body {{ margin: 0; background: {ground}; color: {ink}; font-family: {sans}; -webkit-font-smoothing: antialiased; }}
main {{ width: 1032px; padding: 56px 64px 60px; }}
h1 {{ margin: 0 0 14px; font-size: {size}px; line-height: 1.06; font-weight: 700; letter-spacing: {track}; }}
p {{ margin: 0 0 40px; font-size: 21px; line-height: 1.6; color: {ink2}; }}
svg {{ display: block; width: 1032px; }} text {{ fill: {ink}; font-size: 22px; font-weight: 600; }}
.s {{ fill: {ink3}; font-size: 18px; font-weight: 500; }} .r {{ stroke: {ink3}; stroke-width: 1.5; }}
</style><main><h1>{title}</h1><p>{note}</p>{svg}</main></html>"""
NAMES = {"claude": "Claude", "chatgpt": "ChatGPT", "grok": "Grok"}


def picture(nights: dict[str, list[tuple[str, bool, int]]], lang: str, theme: str) -> str:
    """A square for every new pick, a column for every night, and the night the rule changed."""
    zh, (ground, ink, ink2, ink3) = lang != "en", INKS[theme]
    dates = sorted({(late, d) for rows in nights.values() for d, late, _ in rows})
    step, side, left, low = 15.2, 11, 118, 176
    x = {k: left + i * step + (26 if k[0] else 0) for i, k in enumerate(dates)}
    split, out = left + sum(not late for late, _ in dates) * step + 11, []
    for row, who in enumerate(NAMES):
        base = 40 + low + row * (low + 34)
        out.append(f'<text x="0" y="{base}">{NAMES[who]}</text>')
        for d, late, n in nights[who]:
            out += [f'<rect x="{x[late, d]:.1f}" y="{base - side - k * (side + 1.4):.1f}" width="{side}" height="{side}" fill="{ink}"/>' for k in range(n)]
            if not n:
                out.append(f'<rect x="{x[late, d]:.1f}" y="{base - 2}" width="{side}" height="2" fill="{ink3}"/>')
    high = 40 + 3 * low + 2 * 34 + 8
    words = ("少于十笔算错", "没把握就放弃") if zh else ("Told to pick ten", "Told to pass when in doubt")
    out.append(f'<line class="r" x1="{split}" x2="{split}" y1="0" y2="{high}"/>'
               f'<text class="s" x="{split - 12}" y="16" text-anchor="end">{words[0]}</text><text class="s" x="{split + 12}" y="16">{words[1]}</text>')
    svg = f'<svg viewBox="0 0 1032 {high}" height="{high}">{"".join(out)}</svg>'
    return PAGE.format(
        lang=lang, ground=ground, ink=ink, ink2=ink2, ink3=ink3, svg=svg, size=62 if zh else 64, track="0" if zh else "-0.02em",
        sans='"PingFang SC", sans-serif' if zh else '"Helvetica Neue", Arial, sans-serif',
        title="不再强求交易，三个 AI 就很少出手" if zh else "Three AIs traded while they had to",
        note="每一列是一晚，每个方块是一笔新选股。细横线表示那晚交了卷，但一笔都没选。" if zh else
             "A column is a night, a square is a new pick. A thin line is an answer with no pick in it.")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("home", type=Path)
    p.add_argument("--pictures", action="store_true", help="draw docs/images/pass*.png, with the browser FUTU_ALGO_CHROMIUM names")
    a = p.parse_args()
    a.home.mkdir(parents=True, exist_ok=True)
    y = Year(a.home)
    accounts(y)
    arena(y)
    picks(y)
    nights = passing(y)
    if a.pictures:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ.get("FUTU_ALGO_CHROMIUM"))
            page = browser.new_page(viewport={"width": 1160, "height": 800}, device_scale_factor=2)
            for lang, end in (("en", ""), ("zh-Hans", ".zh-CN")):
                for theme, dark in (("paper", ""), ("ink", "-dark")):
                    page.set_content(picture(nights, lang, theme))
                    page.locator("html").screenshot(path=ROOT / f"docs/images/pass{dark}{end}.png")
            browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
