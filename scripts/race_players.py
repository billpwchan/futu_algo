"""Collects what the players in forks answered, and keeps it on the ``players`` branch.

    python scripts/race_players.py PLAYERS RACE --tables DIR

PLAYERS and RACE are clones of the two branches. A player is a fork of this repository with a branch ``player`` that has
``<season>/<session>/orders.json``. Before New York opens the newest orders are copied, so that the page can show them.
After it has opened, the last ones GitHub logged before the open are looked up and kept for good. GITHUB_TOKEN is needed.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from futu_algo.race import material as paper
from futu_algo.race.account import MOST_ORDERS, NEW_YORK, Closes, Season, opening, orders_of, run
from futu_algo.race.player import RaceError, parse
from futu_algo.race.standing import entrants
from futu_algo.review.table import PriceTables

API = "https://api.github.com"
REPO = "billpwchan/futu_algo"
BRANCH = "player"
# Longer than any answer that keeps to the rules.
LONGEST = 60_000
# A session is settled for good within this many days, or as it was last seen.
LOOK_BACK = timedelta(days=5)
# So long after the open a fork that GitHub gives no answer about is tried again before the session is settled without it.
PATIENCE = timedelta(days=1)
# No list of a player's pushes is read further back than this many pages of a hundred.
PAGES = 10
# Orders of one player that are looked at; ten can be kept.
MOST = 50
KINDS = ("model", "code", "command", "hand")
# Nothing that sends readers somewhere, and no way to reach the writer, goes on the page. QQQ, VOO and "sell @ +10%" may.
CONTACT = re.compile(r"https?:|www\.|\w\.(com|cn|net|org|io|me|top|xyz|vip|cc)\b|\w\.[a-z]{2,}/\S|@[^\W\d]|\d{7,}|微信|薇信|威信|微❤|加我|加v(?![a-z])"
                     r"|\bv信|\bvx\b|(?<![a-z])qq(?![a-z])|扣扣|电报|電報|telegram|whatsapp|discord|私信|私聊|进群|進群|拉群|带单|帶單|荐股|薦股"
                     r"|(跟|加|找|联系|聯絡).{0,4}老[师師]", re.I)
ADDRESS = re.compile(r"https?:|www\.|\.(com|cn|net|org|top|xyz|vip|cc)\b", re.I)
Get = Callable[[str, Mapping[str, Any] | None], Any]

FORKS = """
query($owner: String!, $name: String!, $after: String, $ref: String!, $file: String!) {
  repository(owner: $owner, name: $name) {
    forks(first: 100, after: $after, orderBy: {field: CREATED_AT, direction: ASC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        nameWithOwner
        owner { login ... on User { databaseId } ... on Organization { databaseId } }
        ref(qualifiedName: $ref) { target { oid } }
        object(expression: $file) { ... on Blob { byteSize isTruncated text } }
      }
    }
  }
}"""


class Page(list[Any]):
    """One page of a list, and where the next one is."""

    def __init__(self, rows: list[Any], more: str | None) -> None:
        super().__init__(rows)
        self.more = more


class Unknown(Exception):
    """GitHub's log no longer says where a branch stood."""


def github(token: str) -> Get:
    def get(path: str, body: Mapping[str, Any] | None = None) -> Any:
        """The answer, or None for what is not there."""
        req = urllib.request.Request(API + path, headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                                          "User-Agent": "futu_algo race"}, data=json.dumps(body).encode() if body else None)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.load(r)
                more = re.search(r'<https://api\.github\.com([^>]+)>; rel="next"', r.headers.get("Link") or "")
                return Page(d, more[1] if more else None) if isinstance(d, list) else d
        except urllib.error.HTTPError as exc:
            if exc.code in (404, 409, 422, 451):
                return None
            raise
    return get


def forks(get: Get, file: str) -> list[dict[str, Any]]:
    """Every fork: whose it is, where its branch stands if there is a player in it, and the orders there."""
    owner, name = REPO.split("/")
    out, after = [], None
    while True:
        d = get("/graphql", {"query": FORKS, "variables": {"owner": owner, "name": name, "after": after, "ref": f"refs/heads/{BRANCH}",
                                                                  "file": f"{BRANCH}:{file}"}})
        if not d or not d.get("data"):
            raise RuntimeError(f"no list of forks: {str(d)[:300]}")
        page = d["data"]["repository"]["forks"]
        for n in page["nodes"]:
            if n:
                blob = n["object"] or {}
                out.append({"repo": n["nameWithOwner"], "login": n["owner"]["login"], "id": n["owner"]["databaseId"],
                            "sha": n["ref"]["target"]["oid"] if n["ref"] else None,
                            "text": None if blob.get("isTruncated") else blob.get("text")})
        if not page["pageInfo"]["hasNextPage"]:
            return out
        after = page["pageInfo"]["endCursor"]


def before_open(get: Get, repo: str, by: datetime) -> tuple[str, str] | None:
    """Where the branch stood when New York opened: the commit, and when GitHub logged its push. None when there was no branch."""
    path: str | None = f"/repos/{repo}/activity?ref=refs/heads/{BRANCH}&per_page=100"
    for _ in range(PAGES):
        rows = get(path, None) if path else None
        for x in rows or ():
            if datetime.fromisoformat(x["timestamp"]) < by:
                return None if x["activity_type"] == "branch_deletion" else (x["after"], x["timestamp"])
        path = getattr(rows, "more", None)
        if not path:
            break
    # Nothing before the open: the player is new, or has made the fork again and lost its log.
    raise Unknown


def at_commit(get: Get, repo: str, sha: str, file: str) -> str | None:
    d = get(f"/repos/{repo}/contents/{urllib.parse.quote(file)}?ref={sha}", None)
    if not isinstance(d, dict) or d.get("encoding") != "base64" or d["size"] > LONGEST:
        return None
    return base64.b64decode(d["content"]).decode("utf-8", "replace")


def clean(words: Any, longest: int) -> str:
    """One line of a stranger's text, or nothing when it is an advertisement."""
    text = " ".join("".join(c if c.isprintable() else " " for c in str(words or "")).split())
    # Marks are piled on a letter to run over the lines around it.
    text = re.sub(r"([\u0300-\u036f\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f]{2})[\u0300-\u036f\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f]+", r"\1", text)
    return "" if CONTACT.search(text) else text[:longest]


def named(model: Any) -> str:
    """The name of a model, or nothing when it is not one."""
    text = str(model or "")
    return text if re.fullmatch(r"[\w .:/+~-]{1,60}", text, re.ASCII) and not ADDRESS.search(text) else ""


def read(text: str | None, m: paper.Material, account: Any) -> dict[str, Any] | None:
    """The orders in a player's file that keep to the rules, on the account worked out here; None when there are none to read."""
    if not text or len(text) > LONGEST:
        return None
    try:
        d = json.loads(text)
        if not isinstance(d["orders"], list):
            return None
        # Only what an order is made of, and not thousands of them.
        given = [{k: o[k] for k in ("side", "symbol", "shares") if isinstance(o.get(k), (str, int, float))} for o in d["orders"][:MOST] if isinstance(o, dict)]
        got = parse(json.dumps({"orders": given}), m, account)
    except (ValueError, KeyError, TypeError, RecursionError, RaceError):
        return None
    return {"kind": d.get("kind") if d.get("kind") in KINDS else "command", "model": named(d.get("model")), "words": clean(d.get("words"), 280),
            "orders": [{"side": o.side, "symbol": o.symbol, "shares": o.shares} for o in got.orders], "refused": got.refused[:MOST_ORDERS]}


def collect(players: Path, race: Path, season: Season, session: date, closes: Closes, get: Get, now: datetime) -> bool:
    """One session of one season. True when something new was written."""
    at = players / season.name / f"{session}.json"
    was = json.loads(at.read_text(encoding="utf-8")) if at.exists() else {"players": {}}
    by = opening(session)
    # What is pushed around the open may not be in GitHub's log yet.
    if was.get("final") or now > by + LOOK_BACK or by <= now <= by + timedelta(minutes=2):
        return False
    final = settled = now > by
    file = f"{season.name}/{session}/orders.json"
    given = paper.load(race / season.name / session.isoformat() / "material.json")
    who = players / "players.json"
    known: dict[str, dict[str, Any]] = json.loads(who.read_text(encoding="utf-8")) if who.exists() else {}
    names = {p["id"]: name for name, p in known.items()}
    taken = {name.lower() for name in known}
    history = entrants(players / season.name, before=session)
    found: dict[str, Any] = {}
    looked = set()

    def orders(f: Mapping[str, Any], name: str, kept: dict[str, Any] | None) -> dict[str, Any] | None:
        sha, pushed, text = f["sha"], None, f["text"]
        if final:
            # Whatever the branch holds now, or whether there is one: what counts is where it stood at the open.
            try:
                stood = before_open(get, f["repo"], by)
            except Unknown:
                return kept
            if stood is None:
                return None
            sha, pushed = stood
            if kept and kept["sha"] == sha:
                return {**kept, "pushed": pushed}
            text = text if f["sha"] == sha else at_commit(get, f["repo"], sha, file)
        elif kept and kept["sha"] == sha:
            return kept
        account = run(season, {d: orders_of(x) for d, x in history.get(name, {}).items()}, closes)
        got = read(text, paper.with_held(given, account.shares, closes), account)
        return None if got is None else {"repo": f["repo"], "sha": sha, **({"pushed": pushed} if pushed else {}), **got}

    for f in forks(get, file):
        if not f["sha"] and f["id"] not in names:
            continue
        # A name belongs to the account that first played under it, whoever is called so today.
        name = names.get(f["id"]) or (f["login"] if f["login"].lower() not in taken else f"{f['login']}-{f['id']}")
        kept = was["players"].get(name)
        try:
            got = orders(f, name, kept)
        except (OSError, LookupError, ValueError, TypeError) as exc:
            # One fork that cannot be read stops nobody else.
            print(f["repo"], "could not be read:", type(exc).__name__, exc)
            got, settled = kept, settled and now > by + PATIENCE
        looked.add(name)
        if got is not None:
            found[name] = got
            known.setdefault(name, {"id": f["id"], "since": session.isoformat()})
            taken.add(name.lower())
    # A fork that is gone, or private now, leaves what was seen of it before the open.
    found.update({name: p for name, p in was["players"].items() if name not in looked})
    d = {"session": session.isoformat(), **({"final": True} if settled else {}), "players": dict(sorted(found.items()))}
    if d == was or (not found and not at.exists()):
        return False
    at.parent.mkdir(parents=True, exist_ok=True)
    rows = ",\n".join(f"  {json.dumps(n)}: {json.dumps(p, ensure_ascii=False)}" for n, p in d["players"].items())  # type: ignore[attr-defined]
    head = json.dumps({k: v for k, v in d.items() if k != "players"})[:-1]
    at.write_text(f'{head}, "players": {{\n{rows}\n}}}}\n', encoding="utf-8")
    who.write_text(json.dumps(dict(sorted(known.items())), indent=1) + "\n", encoding="utf-8")
    print(season.name, session, len(found), "players", "for good" if settled else "so far")
    return True


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("players", type=Path)
    a.add_argument("race", type=Path)
    a.add_argument("--tables", type=Path, required=True)
    x = a.parse_args()
    now, tables, get = datetime.now(UTC), PriceTables(x.tables), github(os.environ["GITHUB_TOKEN"])
    for at in sorted(x.race.glob("*/season.json")):
        season = Season.read(at)
        for m in sorted(at.parent.glob("20*/material.json")):
            given, session = paper.load(m), date.fromisoformat(m.parent.name)
            if now <= opening(session) + LOOK_BACK:
                closes = Closes(tables.load, tables.month, season.start, given.close)
                if closes.sessions[-1:] != [given.close]:
                    print("no closes of", given.close, "yet")
                    continue
                collect(x.players, x.race, season, session, closes, get, now.astimezone(NEW_YORK))
    return 0


if __name__ == "__main__":
    sys.exit(main())
