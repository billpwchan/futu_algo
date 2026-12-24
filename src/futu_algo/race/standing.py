"""The standing, worked out from the public folder of a season and the public closes.

    python -m futu_algo.race.standing FOLDER [--players DIR] [--tables DIR] [--out DIR]

A folder has ``season.json``, and for every session a folder with what the players were given
(``material.json``), what each of them answered (``<player>.json``) and, when a paper account filled the
orders, its prices (``fills.json``). Given the folder of all seasons, the last one is taken. ``--players`` is the record
of everybody who entered from a fork (scripts/race_players.py). ``--out`` writes what the page shows, and each player's
trades as a log that ``futu-algo score`` reads.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, date, timedelta
from pathlib import Path
from typing import Any

from futu_algo.race import material, web
from futu_algo.race.account import (
    FUNDS,
    Account,
    Closes,
    Season,
    closing,
    log,
    orders_of,
    run,
    settle,
)
from futu_algo.race.luck import luck
from futu_algo.race.picture import draw
from futu_algo.review.table import PriceTables

# A visitor may answer until shortly before the close the orders fill at.
UNTIL = timedelta(minutes=15)
NOTHING = {"id": "nothing", "name": "Do Nothing", "maker": ""}


def answers(folder: Path, player: str) -> dict[date, dict[str, Any]]:
    """What a player answered, by session."""
    return {date.fromisoformat(p.parent.name): json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob(f"20*/{player}.json"))}


def fills(folder: Path) -> dict[date, dict[str, dict[str, tuple[int, float]]]]:
    return {date.fromisoformat(p.parent.name): json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("20*/fills.json"))}


def entrants(folder: Path | None, before: date | None = None) -> dict[str, dict[date, dict[str, Any]]]:
    """What everybody from a fork answered in a season, by player and session."""
    out: dict[str, dict[date, dict[str, Any]]] = {}
    for p in sorted(folder.glob("20*.json")) if folder else ():
        if before is None or date.fromisoformat(p.stem) < before:
            for name, d in json.loads(p.read_text(encoding="utf-8"))["players"].items():
                out.setdefault(name, {})[date.fromisoformat(p.stem)] = d
    return out


def play(folder: Path, season: Season, closes: Closes, player: str) -> tuple[Account, dict[date, dict[str, Any]]]:
    said = answers(folder, player)
    got = {day: by.get(player, {}) for day, by in fills(folder).items()}
    return run(season, {day: orders_of(d) for day, d in said.items()}, closes, got, "futu"), said


def current(root: Path) -> Path:
    """The folder of the season that began last, or ``root`` itself when it is one."""
    if (root / "season.json").exists():
        return root
    seasons = [p.parent for p in root.glob("*/season.json") if any(p.parent.glob("20*/material.json"))]
    if not seasons:
        raise ValueError(f"no season in {root}")
    return max(seasons, key=lambda f: Season.read(f / "season.json").start)


def standing(folder: Path, closes: Closes, forks: Path | None = None) -> dict[str, Any]:
    season = Season.read(folder / "season.json")
    nothing = run(season, {}, closes)
    if not nothing.values:
        raise ValueError(f"no close since {season.start}")
    through = nothing.values[-1][0]
    began = nothing.values[0][1]
    names = dict(FUNDS)
    materials = sorted(folder.glob("20*/material.json"))
    if materials:
        names = {r[0]: r[1] for r in json.loads(materials[-1].read_text(encoding="utf-8"))["stocks"]}

    def ahead(values: list[tuple[date, float]]) -> list[float]:
        """In percent of the money everybody began with."""
        return [round(100 * (v - n) / began, 3) for (_, v), (_, n) in zip(values, nothing.values, strict=True)]

    def holding(a: Account) -> list[list[Any]]:
        price = {s: closes.price(s, through) or 0.0 for s in a.shares}
        return sorted(([s, names.get(s, s), n, round(n * price[s], 2)] for s, n in a.shares.items()), key=lambda r: -float(r[3]))

    fund = closes.fund(season.start, began)[:len(nothing.values)]
    players = []
    accounts: dict[str, Account] = {}
    for p in season.players:
        account, said = play(folder, season, closes, p["id"])
        accounts[p["id"]] = account
        # What it will hold once the orders that wait have filled, at the last closes.
        after = Account(account.cash, dict(account.shares))
        for day in sorted(d for d in said if d > through):
            settle(after, orders_of(said[day]), day, lambda s: closes.price(s, through))
        filled = {(f.day, f.side, f.symbol): f for f in account.fills}
        days = []
        for day, d in sorted(said.items(), reverse=True):
            rows = []
            for o in orders_of(d):
                f = filled.get((day, o.side, o.symbol))
                rows.append({"side": o.side, "symbol": o.symbol, "name": names.get(o.symbol, o.symbol), "shares": o.shares, "why": dict(o.why),
                             **({"filled": f.shares, "price": f.price, "at": f.at} if f else {})})
            days.append({"session": day.isoformat(), "orders": rows, "note": d.get("note") or {}, "refused": d.get("refused") or [],
                         **({"absent": True} if d.get("absent") else {})})
        players.append({"id": p["id"], "name": p["name"], "maker": p.get("maker", ""), "worth": round(account.values[-1][1], 2),
                        "ahead": ahead(account.values), "trades": len(account.fills), "fees": round(sum(f.fee for f in account.fills), 2),
                        "cash": round(after.cash, 2), "holds": holding(after), "days": days})
    entered = []
    for name, by in entrants(forks / season.name if forks else None).items():
        account = run(season, {d: orders_of(x) for d, x in by.items()}, closes)
        accounts["/" + name] = account
        now = by[max(by)]
        entered.append({"name": name, "repo": now["repo"], "kind": now["kind"], "model": now["model"], "words": now["words"],
                        "since": min(by).isoformat(), "last": max(by).isoformat(), "ahead": ahead(account.values), "trades": len(account.fills),
                        "orders": now["orders"], "holds": [r[0] for r in holding(account)]})
    chance = luck(accounts, nothing, season, closes, list(names))
    for key, row in [(p["id"], p) for p in players] + [("/" + p["name"], p) for p in entered]:
        row["darts"] = chance["share"].get(key) if chance else None
    waiting = [m.parent.name for m in materials if date.fromisoformat(m.parent.name) > through]
    return {"season": season.name, "start": season.start.isoformat(), "end": season.end.isoformat(), "began": round(began, 2),
            "through": through.isoformat(), "next": waiting[-1] if waiting else None,
            # Until when a visitor may still change their mind.
            "until": (closing(date.fromisoformat(waiting[-1])) - UNTIL).astimezone(UTC).isoformat() if waiting else None,
            "sessions": [d.isoformat() for d, _ in nothing.values],
            "nothing": {"worth": round(nothing.values[-1][1], 2), "cash": round(nothing.cash, 2), "holds": holding(nothing),
                        "made": [round(100 * (v / began - 1), 3) for _, v in nothing.values]},
            "index": {"worth": round(fund[-1][1], 2), "ahead": ahead(fund)},
            "luck": {k: chance[k] for k in ("players", "high", "low")} if chance else None,
            "players": players, "entered": sorted(entered, key=lambda p: (-p["ahead"][-1], p["since"], p["name"]))}


def write(folder: Path, tables: PriceTables, out: Path, forks: Path | None = None) -> dict[str, Any]:
    season = Season.read(folder / "season.json")
    closes = Closes(tables.load, tables.month, season.start, min(season.end, date.today()))
    d = standing(folder, closes, forks)
    out.mkdir(parents=True, exist_ok=True)
    (out / "open.json").write_text(json.dumps(d["entered"], ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (out / "standing.json").write_text(json.dumps({k: v for k, v in d.items() if k != "entered"}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (out / "season.json").write_text((folder / "season.json").read_text(encoding="utf-8"), encoding="utf-8")
    if materials := sorted(folder.glob("20*/material.json")):
        # For the visitors who play on the page: what they are asked, and the closes their own account is worked out from.
        last = material.load(materials[-1])
        sold = {r[0] for p in materials for r in material.load(p).stocks} | set(season.shares)
        (out / "material.json").write_text(last.to_json(), encoding="utf-8")
        (out / "question.json").write_text(json.dumps(material.question(last, season), ensure_ascii=False), encoding="utf-8")
        (out / "closes.json").write_text(json.dumps(web.closes(closes, season, sold), separators=(",", ":")), encoding="utf-8")
    for lang in ("en", "zh"):
        for dark in (False, True):
            (out / f"standing-{lang}{'-dark' if dark else ''}.svg").write_text(draw(d, lang, dark), encoding="utf-8")
    for p in season.players:
        account, _ = play(folder, season, closes, p["id"])
        (out / f"{p['id']}.csv").write_text(log(account.fills), encoding="utf-8")
    return d


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("folder", type=Path)
    a.add_argument("--players", type=Path, help="a clone of the branch players: everybody who entered from a fork")
    a.add_argument("--tables", type=Path, help="a folder with the price tables (default: the project's site)")
    a.add_argument("--out", type=Path)
    x = a.parse_args()
    x.folder = current(x.folder)
    d = write(x.folder, PriceTables(x.tables), x.out, x.players) if x.out else None
    if d is None:
        season, tables = Season.read(x.folder / "season.json"), PriceTables(x.tables)
        d = standing(x.folder, Closes(tables.load, tables.month, season.start, min(season.end, date.today())), x.players)
    print(f"{d['season']}, through {d['through']}. Do Nothing: US${d['nothing']['worth']:,.0f}")
    rows = [("S&P 500", d["index"]["ahead"][-1], None), *((p["name"], p["ahead"][-1], p["trades"]) for p in d["players"] + d["entered"])]
    for name, ahead, trades in sorted(rows, key=lambda r: -r[1]):
        print(f"  {name:20s} {ahead:+7.2f}%" + ("" if trades is None else f"  {trades} trades"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
