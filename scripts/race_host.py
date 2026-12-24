"""Runs the race for one day: brings the closes up to date, writes the material, asks every player, and
publishes the answers on the ``race`` branch before New York opens. Run again, it does only what is missing.

    python scripts/race_host.py HOME [--dry]
    python scripts/race_host.py HOME --paper     shortly before the close: the day's orders on a Futu US paper account

HOME has ``repo`` (a clone of the ``race`` branch) and ``players.json``: for every player its id, the command
to run and the environment it needs. ``--dry`` writes the files and pushes nothing.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import fcntl
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from datetime import time as clock
from pathlib import Path
from typing import Any

from futu_algo.race import material as paper
from futu_algo.race.account import (
    HOLIDAYS,
    NEW_YORK,
    Closes,
    Order,
    Season,
    closing,
    next_session,
    opening,
    orders_of,
    settle,
)
from futu_algo.race.paper import BASKET, Book, net, paper_account, trade
from futu_algo.race.player import RaceError, ask, parse
from futu_algo.race.standing import current, play, standing
from futu_algo.review.table import PriceTables

REPO = "billpwchan/futu_algo"
MEMBERS = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
HOLDINGS = "https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/holdings-daily-us-en-spy.xlsx"
MONEY = 100_000
FIRST = 2027
# Never published, whoever writes it.
PRIVATE = re.compile(r"[\w.+-]+@[\w-]+\.\w|/Users/|billpwchan|Bill Chan", re.I)


def say(*words: object) -> None:
    print(datetime.now().strftime("%m-%d %H:%M:%S"), *words, flush=True)


def sh(*argv: str, cwd: Path | None = None) -> str:
    done = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, check=False)
    if done.returncode:
        raise RuntimeError(f"{' '.join(argv[:4])}: {done.stderr.strip()[-300:]}")
    return done.stdout.strip()


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
        blob: bytes = r.read()
    return blob


def last_close(now: datetime) -> date:
    """The newest session that is over."""
    day = now.astimezone(NEW_YORK).date()
    if now.astimezone(NEW_YORK).time() < clock(16, 15):
        day -= timedelta(days=1)
    while day.weekday() > 4 or day in HOLIDAYS:
        day -= timedelta(days=1)
    return day


def tables(home: Path, close: date, wait: float = 1800) -> PriceTables:
    """The project's own tables with the close of ``close`` in them; has them rebuilt when it is missing."""
    folder = home / "tables"
    folder.mkdir(exist_ok=True)
    asked, until = False, time.time() + wait
    while True:
        first = close.replace(day=1)
        months = [date(close.year - 1, 12, 1), *(date(close.year, m, 1) for m in range(1, close.month + 1))]
        names = [f"prices-{close.year - 1}.bin", f"prices-{close.year}.bin", *(f"closes-{m:%Y-%m}.bin" for m in months)]
        sh("gh", "release", "download", "data", "-R", REPO, "--clobber", "--dir", str(folder), *(x for n in names for x in ("--pattern", n)))
        found = PriceTables(folder)
        if (folder / f"closes-{first:%Y-%m}.bin").exists() and close in found.month(close.year, close.month).sessions["US"]:
            return found
        if not asked:
            say("no closes of", close, "yet: rebuilding")
            sh("gh", "workflow", "run", "prices.yml", "-R", REPO)
            asked = True
        if time.time() > until:
            raise RuntimeError(f"no closes of {close}")
        time.sleep(60)


def members(home: Path) -> list[dict[str, str]]:
    kept = home / "members.csv"
    try:
        blob = fetch(MEMBERS)
        if len(rows := list(csv.DictReader(io.StringIO(blob.decode())))) > 490:
            kept.write_bytes(blob)
            return rows
    except (OSError, ValueError) as exc:
        say("the S&P 500 list:", exc)
    return list(csv.DictReader(io.StringIO(kept.read_text(encoding="utf-8"))))


def biggest(n: int = 10) -> list[str]:
    """The largest companies of the S&P 500 by weight, one line of stock each."""
    import openpyxl

    rows = list(openpyxl.load_workbook(io.BytesIO(fetch(HOLDINGS)), read_only=True).active.iter_rows(values_only=True))
    at = next(i for i, r in enumerate(rows) if r and r[0] == "Name")
    head = [str(x) for x in rows[at]]
    out, seen = [], set()
    for r in sorted((r for r in rows[at + 1:] if r[0] and r[head.index("Weight")]), key=lambda r: -float(r[head.index("Weight")])):
        company = str(r[0]).split(" CL ")[0].split("-CL")[0]
        if company not in seen:
            seen.add(company)
            out.append(str(r[head.index("Ticker")]))
        if len(out) == n:
            break
    return out


def keep_largest(home: Path) -> None:
    """The ten a season begins with, kept every day of December, so that a season can begin later than its day."""
    try:
        (home / "largest.json").write_text(json.dumps(biggest()), encoding="utf-8")
    except Exception as exc:  # Whatever a page that is down sends instead of the workbook.
        say("the largest companies:", repr(exc))


def begin(repo: Path, year: int, prices: PriceTables, ten: list[str], players: list[dict[str, str]]) -> None:
    """The season of ``year``, from the last close of the year before, whatever day it is now."""
    name, start, end = str(year), date(year - 1, 12, 31), date(year, 12, 31)
    while start.weekday() > 4 or start in HOLIDAYS:
        start -= timedelta(days=1)
    o = paper.opening_portfolio(ten, Closes(prices.load, prices.month, start, start), start, MONEY)
    folder = repo / name
    folder.mkdir()
    (folder / "season.json").write_text(json.dumps(
        {"name": name, "start": start.isoformat(), "end": end.isoformat(), **o, "players": players}, indent=1) + "\n", encoding="utf-8")
    say("a new season:", name, o)


def public(d: dict[str, Any]) -> dict[str, Any]:
    if found := PRIVATE.search(json.dumps(d, ensure_ascii=False)):
        raise RaceError(f"the answer has something private in it ({found[0][:3]}…)")
    return d


def answer(player: dict[str, Any], question: str, m: paper.Material, account: Any) -> dict[str, Any]:
    """One player's answer, or that there was none. A player who fails gets two more tries."""
    asked = datetime.now(UTC)
    for n in range(3):
        try:
            text = ask(player["command"], question, env=player.get("env"))
            return public({"player": player["id"], "asked": f"{asked:%Y-%m-%dT%H:%M:%SZ}",
                           "answered": f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}", **parse(text, m, account).to_dict()})
        except RaceError as exc:
            say(player["id"], "try", n + 1, "-", exc)
            time.sleep(20 * (n + 1))
    return {"player": player["id"], "asked": f"{asked:%Y-%m-%dT%H:%M:%SZ}", "absent": True, "orders": [], "note": {}}


def day(home: Path, repo: Path, name: str, contact: str, commands: dict[str, dict[str, Any]], prices: PriceTables, close: date) -> bool:
    """One session of one season. True when something new was written."""
    folder = repo / name
    season = Season.read(folder / "season.json")
    session = next_session(close)
    if not season.start <= close < season.end:
        return False
    left = opening(session) - datetime.now(NEW_YORK)
    if left < timedelta(minutes=5):
        say(name, session, "has begun; too late")
        return False
    closes = Closes(prices.load, prices.month, season.start, close)
    # For the returns over a year, and the close before the first one.
    for y in (close.year - 1, close.year):
        closes.years.setdefault(y, prices.load(y))
    m = close.replace(day=1) - timedelta(days=1)
    if (home / "tables" / f"closes-{m:%Y-%m}.bin").exists():
        closes.months.setdefault((m.year, m.month), prices.month(m.year, m.month))
    here = folder / session.isoformat()
    at = here / "material.json"
    new = False
    if not at.exists():
        rows = members(home)
        before = [paper.load(p) for p in sorted(folder.glob("20*/material.json")) if p.parent.name < session.isoformat()]
        since = next((datetime.fromisoformat(b.built) for b in reversed(before) if b.news is not None), opening(close))
        news = None
        try:
            news = paper.filings(rows, since, contact)
        except (OSError, ValueError, TypeError) as exc:
            say("the SEC:", exc)
            if left > timedelta(hours=6):
                raise  # A later run today tries again.
        made = paper.build(season, session, closes, rows, news)
        if len(made.stocks) < 495:
            raise RuntimeError(f"only {len(made.stocks)} stocks have a price")
        held = {s for p in season.players for s in play(folder, season, closes, p["id"])[0].shares}
        made = paper.with_held(made, held, closes, {r[0]: r[1] for b in before for r in b.stocks})
        here.mkdir(exist_ok=True)
        at.write_text(made.to_json(), encoding="utf-8")
        say(name, session, len(made.stocks), "stocks,", "no filings read" if made.news is None else f"{len(made.news)} filings")
        new = True
    given = paper.load(at)
    todo = []
    for p in season.players:
        path = here / f"{p['id']}.json"
        if p["id"] in commands and (not path.exists() or json.loads(path.read_text(encoding="utf-8")).get("absent")):
            account, said = play(folder, season, closes, p["id"])
            past = [{"session": d.isoformat(), "note": (x.get("note") or {}).get("en", "")} for d, x in sorted(said.items()) if x.get("note")]
            todo.append((path, commands[p["id"]], paper.prompt(given, season, account, past), account))
    with cf.ThreadPoolExecutor(4) as pool:
        for (path, *_), d in zip(todo, pool.map(lambda t: answer(t[1], t[2], given, t[3]), todo), strict=True):
            was = path.read_text(encoding="utf-8") if path.exists() else ""
            if not (d.get("absent") and was):
                path.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                new = True
            say(name, session, d["player"], "absent" if d.get("absent") else f"{len(d['orders'])} orders, {len(d['refused'])} refused")
    standing(folder, closes)
    return new


def on_paper(home: Path, repo: Path, prices: PriceTables, now: datetime, broker: Any = None) -> bool:
    """Trade today's orders on the paper account. What they got is written beside them, and counts instead of the close."""
    today = now.astimezone(NEW_YORK).date()
    left = (closing(today) - now).total_seconds() / 60
    folder = current(repo)
    here = folder / today.isoformat()
    season = Season.read(folder / "season.json")
    if not 6 <= left <= 25 or not here.exists() or (here / "fills.json").exists():
        return False
    before = last_close(now)
    closes = Closes(prices.load, prices.month, season.start, before)
    book = Book(home / "paper.json")
    broker = broker or paper_account()
    broker.connect()
    try:
        if book.last != today.isoformat():
            was = book.last
            if (late := book.close_last(broker, [p["id"] for p in season.players], closes, before)) is not None:
                # That day broke off: what its orders got is known only now.
                late.pop(BASKET, None)
                for at in repo.glob(f"*/{was}"):
                    if not (at / "fills.json").exists():
                        (at / "fills.json").write_text(json.dumps(late, indent=1) + "\n", encoding="utf-8")
            book.last, book.sent, book.net = today.isoformat(), {}, None
            book.save()
        orders, want = {}, Counter[str]()
        for p in season.players:
            account, said = play(folder, season, closes, p["id"])
            want.update(account.shares)
            # As far as the cash goes, at the last closes.
            had = len(account.fills)
            settle(account, orders_of(said.get(today, {})), today, lambda s: closes.price(s, before))
            orders[p["id"]] = [Order(f.side, f.symbol, f.shares) for f in account.fills[had:]]
        # A price this far from the last close is a split: the shares here are still those of yesterday, so the close counts.
        split = {s.removeprefix("US.") for s, p in broker.positions().items()
                 if p.last_price and (c := closes.price(s.removeprefix("US."), before)) and not .6 < p.last_price / c < 1.6}
        orders = {who: [o for o in given if o.symbol not in split] for who, given in orders.items()}
        held = book.held
        level = [Order("buy" if want[s] > held[s] else "sell", s, abs(want[s] - held[s])) for s in sorted({*want, *held} - split) if want[s] != held[s]]
        put = trade(broker, {BASKET: level}, book, held) if level else {}
        have = Counter(held)
        have.update(net(put))
        got = trade(broker, orders, book, have)
    finally:
        broker.close()
    (here / "fills.json").write_text(json.dumps(got, indent=1) + "\n", encoding="utf-8")
    book.net = dict(net({**put, **got}))
    book.save()
    say("on paper:", sum(map(len, got.values())), "of", sum(map(len, orders.values())), "orders filled;", len(level), "to level the basket")
    return True


def void(repo: Path, now: datetime) -> None:
    """What was not public when its session opened does not count: such a player was absent."""
    new = sh("git", "diff", "--name-only", "origin/race", cwd=repo) + "\n" + sh("git", "ls-files", "--others", "--exclude-standard", cwd=repo)
    for name in sorted({*new.split()}):
        found = re.fullmatch(r"[\w-]+/(20\d\d-\d\d-\d\d)/([\w.-]+)\.json", name)
        if not found or found[2] in ("material", "fills") or not (repo / name).exists() or now < opening(date.fromisoformat(found[1])):
            continue
        d = json.loads((repo / name).read_text(encoding="utf-8"))
        if not d.get("absent"):
            say(name, "was not public before the open: void")
            (repo / name).write_text(json.dumps({"player": d["player"], "asked": d.get("asked"), "absent": True, "late": True, "orders": [], "note": {}},
                                                indent=1) + "\n", encoding="utf-8")


def push(repo: Path, words: str) -> bool:
    void(repo, datetime.now(UTC) + timedelta(minutes=1))
    if sh("git", "status", "--porcelain", cwd=repo):
        sh("git", "add", "-A", cwd=repo)
        sh("git", "commit", "-qm", words, cwd=repo)
    if not sh("git", "log", "--oneline", "origin/race..HEAD", cwd=repo):
        return False
    sh("git", "push", "-q", "origin", "HEAD:race", cwd=repo)
    say("pushed", sh("git", "rev-parse", "--short", "HEAD", cwd=repo))
    return True


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("home", type=Path)
    a.add_argument("--dry", action="store_true")
    a.add_argument("--paper", action="store_true")
    x = a.parse_args()
    if x.dry and x.paper:
        a.error("--paper has no dry run: it sends orders to the paper account")
    home: Path = x.home.expanduser()
    lock = (home / "lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    repo = home / "repo"
    config = json.loads((home / "players.json").read_text(encoding="utf-8"))
    commands = {p["id"]: p for p in config["players"]}
    public_players = [{k: p[k] for k in ("id", "name", "maker", "model") if k in p} for p in config["players"]]
    if x.dry:
        repo = Path(shutil.copytree(repo, Path(tempfile.mkdtemp(prefix="race-")) / "repo", ignore=shutil.ignore_patterns(".git")))
        say("a dry run in", repo)
    else:
        sh("git", "pull", "--ff-only", "-q", cwd=repo)
        void(repo, datetime.now(UTC))
    if x.paper:
        now = datetime.now(UTC)
        if on_paper(home, repo, PriceTables(home / "tables"), now):
            push(repo, f"{now.astimezone(NEW_YORK).date()}: what the orders got on the paper account")
        return 0
    close = last_close(datetime.now(UTC))
    prices = tables(home, close)
    if close.month == 12 or not (home / "largest.json").exists():
        keep_largest(home)
    year = next_session(close).year
    if year >= FIRST and not (repo / str(year)).exists():
        begin(repo, year, prices, json.loads((home / "largest.json").read_text(encoding="utf-8")), public_players)
    new = False
    for season in sorted(p.parent for p in repo.glob("*/season.json")):
        new |= day(home, repo, season.name, config["contact"], commands, prices, close)
    if x.dry:
        return 0
    if push(repo, f"{next_session(close)}: the orders for this session"):
        sh("gh", "workflow", "run", "pages.yml", "-R", REPO)
    elif not new:
        say("nothing to do")
    return 0


if __name__ == "__main__":
    sys.exit(main())
