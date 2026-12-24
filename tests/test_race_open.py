"""The open race: orders collected from forks, what luck alone would have done, and the standing with everybody in it."""

from __future__ import annotations

import base64
import importlib.util
import json
import re
import urllib.error
from collections.abc import Mapping
from datetime import date, datetime
from email.message import Message
from itertools import pairwise
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

from futu_algo.race.account import NEW_YORK, Account, Closes, Order, Season, run
from futu_algo.race.luck import Field, luck, throw
from futu_algo.race.material import build
from futu_algo.race.standing import standing, write
from futu_algo.review.table import PriceTables
from tests.test_race import DAYS, D, table, tables  # noqa: F401  (a fixture)

S = [date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)]
MEMBERS = [{"Symbol": s, "Security": f"{s} Inc.", "GICS Sector": "Tech"} for s in ("AAA", "BBB", "CCC")]


def _collector() -> ModuleType:
    at = Path(__file__).resolve().parents[1] / "scripts" / "race_players.py"
    spec = importlib.util.spec_from_file_location("race_players", at)
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


rp = _collector()


class GitHub:
    """As much of GitHub as the collector asks about: every push to a fork's branch, with its time and files."""

    def __init__(self) -> None:
        self.forks: dict[str, dict[str, Any]] = {}
        self.asked: list[str] = []
        # Whose forks it gives no answer about.
        self.down: set[str] = set()

    def push(self, login: str, at: str, files: Mapping[str, Any], *, kind: str = "push", ident: int | None = None) -> None:
        f = self.forks.setdefault(login, {"id": ident or 100 + len(self.forks), "log": []})
        sha = f"{login}-{len(f['log'])}"
        text = {k: v if isinstance(v, str) else json.dumps(v) for k, v in files.items()}
        f["log"].append({"sha": sha, "at": at, "files": text, "kind": kind})

    def rename(self, login: str, to: str) -> None:
        self.forks[to] = self.forks.pop(login)

    def __call__(self, path: str, body: Mapping[str, Any] | None = None) -> Any:
        self.asked.append(path)
        if any(f"/{login}/" in path for login in self.down):
            raise urllib.error.HTTPError(path, 403, "Repository access blocked", Message(), None)
        if path == "/graphql":
            assert body
            file = body["variables"]["file"].split(":", 1)[1]
            nodes: list[Any] = [None, {"nameWithOwner": "old/futu_algo", "owner": {"login": "old", "databaseId": 1}, "ref": None, "object": None}]
            for login, f in self.forks.items():
                tip = f["log"][-1]
                gone = tip["kind"] == "branch_deletion"
                text = tip["files"].get(file)
                nodes.append({"nameWithOwner": f"{login}/futu_algo", "owner": {"login": login, "databaseId": f["id"]},
                              "ref": None if gone else {"target": {"oid": tip["sha"]}},
                              "object": None if text is None else {"byteSize": len(text), "isTruncated": False, "text": text}})
            at = int(body["variables"]["after"] or 0)
            page = {"hasNextPage": at + 2 < len(nodes), "endCursor": str(at + 2)}
            return {"data": {"repository": {"forks": {"pageInfo": page, "nodes": nodes[at:at + 2]}}}}
        if m := re.fullmatch(r"(/repos/([\w-]+)/futu_algo/activity\?ref=refs/heads/player&per_page=100)(?:&after=(\d+))?", path):
            log, at = self.forks[m[2]]["log"][::-1], int(m[3] or 0)
            rows = [{"id": 1, "after": x["sha"], "timestamp": x["at"], "activity_type": x["kind"]} for x in log[at:at + 100]]
            return rp.Page(rows, f"{m[1]}&after={at + 100}" if at + 100 < len(log) else None)
        m = re.fullmatch(r"/repos/([\w-]+)/futu_algo/contents/(\S+)\?ref=(\S+)", path)
        assert m, path
        found = next((x["files"].get(m[2]) for x in self.forks[m[1]]["log"] if x["sha"] == m[3]), None)
        return None if found is None else {"encoding": "base64", "size": len(found), "content": base64.b64encode(found.encode()).decode()}


def orders(*rows: tuple[str, str, int], **more: Any) -> dict[str, Any]:
    return {"kind": "model", "model": "z-ai/glm-5.3:free", "words": "Only what fell most", "orders": [
        {"side": a, "symbol": s, "shares": n} for a, s, n in rows], **more}


@pytest.fixture
def world(tmp_path: Path, tables: PriceTables) -> Any:  # noqa: F811
    """Two seasons' folders with the material of three sessions, and an empty GitHub."""
    race, players = tmp_path / "race", tmp_path / "players"
    folder = race / "rehearsal"
    folder.mkdir(parents=True)
    players.mkdir()
    (folder / "season.json").write_text(json.dumps({"name": "rehearsal", "start": DAYS[0], "end": "2026-12-31", "cash": 1000.0,
                                                    "shares": {"AAA": 10, "BBB": 20}, "players": [{"id": "claude", "name": "Claude"}]}))
    season = Season.read(folder / "season.json")
    for close, session in pairwise(D[:4]):
        here = folder / session.isoformat()
        here.mkdir()
        closes = Closes(tables.load, tables.month, season.start, close)
        (here / "material.json").write_text(build(season, session, closes, MEMBERS, []).to_json())

    class World:
        github = GitHub()
        at = players

        def collect(self, n: int, now: str) -> bool:
            closes = Closes(tables.load, tables.month, season.start, D[n - 1])
            return bool(rp.collect(players, race, season, D[n], closes, self.github, datetime.fromisoformat(now).replace(tzinfo=NEW_YORK)))

        def saw(self, n: int) -> dict[str, Any]:
            got: dict[str, Any] = json.loads((players / "rehearsal" / f"{D[n]}.json").read_text())
            return got

    w = World()
    w.folder, w.season = folder, season  # type: ignore[attr-defined]
    return w


FILE = {n: f"rehearsal/{D[n]}/orders.json" for n in (1, 2, 3)}


def test_the_last_push_before_new_york_opens_counts(world: Any) -> None:
    # 09:30 in New York is 14:30 UTC in December.
    world.github.push("ada", "2026-12-02T10:00:00Z", {FILE[1]: orders(("buy", "CCC", 5))})
    assert world.collect(1, "2026-12-02T06:00")
    seen = world.saw(1)
    assert "final" not in seen and "pushed" not in seen["players"]["ada"]
    assert not world.collect(1, "2026-12-02T07:00")  # nothing new
    world.github.push("ada", "2026-12-02T14:29:59Z", {FILE[1]: orders(("buy", "CCC", 7))})
    world.github.push("ada", "2026-12-02T14:30:00Z", {FILE[1]: orders(("buy", "CCC", 9))}, kind="force_push")
    assert world.collect(1, "2026-12-02T11:00")
    seen = world.saw(1)
    assert seen["final"] and seen["players"]["ada"] == {
        "repo": "ada/futu_algo", "sha": "ada-1", "pushed": "2026-12-02T14:29:59Z", "kind": "model", "model": "z-ai/glm-5.3:free",
        "words": "Only what fell most", "orders": [{"side": "buy", "symbol": "CCC", "shares": 7}], "refused": []}
    # For good: whatever is pushed later is not looked at again.
    asked = len(world.github.asked)
    assert not world.collect(1, "2026-12-02T18:00") and len(world.github.asked) == asked


def test_orders_after_the_open_do_not_count(world: Any) -> None:
    world.github.push("late", "2026-12-02T14:30:00Z", {FILE[1]: orders(("buy", "CCC", 5))}, kind="branch_creation")
    assert not world.collect(1, "2026-12-02T16:00")
    assert not (world.at / "rehearsal").exists()


def test_what_was_taken_back_after_the_open_still_counts(world: Any) -> None:
    world.github.push("ada", "2026-12-02T10:00:00Z", {FILE[1]: orders(("buy", "CCC", 5))})
    world.collect(1, "2026-12-02T16:00")
    # Seen before the open, then the whole branch is gone.
    world.github.push("ada", "2026-12-03T10:00:00Z", {FILE[2]: orders(("sell", "CCC", 5))})
    world.collect(2, "2026-12-03T06:00")
    world.github.push("ada", "2026-12-03T15:00:00Z", {}, kind="branch_deletion")
    world.collect(2, "2026-12-03T16:00")
    assert world.saw(2)["final"] and world.saw(2)["players"]["ada"]["orders"] == [{"side": "sell", "symbol": "CCC", "shares": 5}]
    # Never seen before the open, and taken back after it.
    world.github.push("ada", "2026-12-04T10:00:00Z", {FILE[3]: orders(("buy", "CCC", 2))})
    world.github.push("ada", "2026-12-04T15:00:00Z", {})
    world.collect(3, "2026-12-04T16:00")
    assert world.saw(3)["players"]["ada"]["orders"] == [{"side": "buy", "symbol": "CCC", "shares": 2}]


BUY, SELL = ("buy", "CCC", 5), ("sell", "AAA", 10)
OPEN = "2026-12-02T09:37"


def ordered(world: Any, name: str = "ada") -> list[tuple[str, str, int]]:
    return [(o["side"], o["symbol"], o["shares"]) for o in world.saw(1)["players"][name]["orders"]]


@pytest.mark.parametrize("after", ["deleted", "renamed", "emptied", "a hundred pushes", "nothing"])
def test_nothing_done_after_the_open_changes_what_counts(world: Any, after: str) -> None:
    """Seen with one set of orders two hours before the open, replaced ten minutes before it, and regretted a minute after it."""
    git = world.github
    git.push("ada", "2026-12-02T10:00:00Z", {FILE[1]: orders(SELL)})
    world.collect(1, "2026-12-02T07:37")
    git.push("ada", "2026-12-02T14:20:00Z", {FILE[1]: orders(BUY)})
    if after == "deleted":
        git.push("ada", "2026-12-02T14:31:00Z", {}, kind="branch_deletion")
    elif after == "renamed":
        git.rename("ada", "ada2")
    elif after == "emptied":
        git.push("ada", "2026-12-02T14:31:00Z", {})
    elif after == "a hundred pushes":
        for _ in range(230):
            git.push("ada", "2026-12-02T14:31:00Z", {FILE[1]: orders()})
    world.collect(1, OPEN)
    assert world.saw(1)["final"] and [*world.saw(1)["players"]] == ["ada"] and ordered(world) == [BUY]


def test_a_fork_made_again_after_the_open_does_not_erase_what_was_seen(world: Any) -> None:
    world.github.push("ada", "2026-12-02T10:00:00Z", {FILE[1]: orders(BUY)}, ident=7)
    world.collect(1, "2026-12-02T07:37")
    del world.github.forks["ada"]
    world.github.push("ada", "2026-12-02T14:31:00Z", {FILE[1]: orders()}, kind="branch_creation", ident=7)
    world.collect(1, OPEN)
    assert world.saw(1)["final"] and ordered(world) == [BUY]


def test_whoever_leaves_before_the_open_orders_nothing(world: Any) -> None:
    world.github.push("ada", "2026-12-02T10:00:00Z", {FILE[1]: orders(BUY)})
    world.github.push("bob", "2026-12-02T10:00:00Z", {FILE[1]: orders(BUY)})
    world.collect(1, "2026-12-02T07:37")
    world.github.push("ada", "2026-12-02T14:00:00Z", {}, kind="branch_deletion")
    assert not world.collect(1, "2026-12-02T09:31")  # GitHub's log may not be complete yet
    world.collect(1, OPEN)
    assert [*world.saw(1)["players"]] == ["bob"]


def test_a_new_player_cannot_wait_for_the_open_to_decide(world: Any) -> None:
    world.github.push("new", "2026-12-02T14:00:00Z", {FILE[1]: orders(BUY)})
    world.github.push("new", "2026-12-02T14:31:00Z", {})
    world.collect(1, OPEN)
    assert ordered(world, "new") == [BUY]


def test_nobody_gets_the_name_of_somebody_who_was_there_before(world: Any) -> None:
    git = world.github
    git.push("bob", "2026-12-02T10:00:00Z", {FILE[1]: orders(BUY)}, ident=7)
    world.collect(1, OPEN)
    git.rename("bob", "robert")
    git.push("robert", "2026-12-03T10:00:00Z", {FILE[2]: orders(("sell", "CCC", 3))})
    git.push("Bob", "2026-12-03T10:00:00Z", {FILE[2]: orders(("sell", "AAA", 1), words="I am bob now")}, ident=99)
    world.collect(2, "2026-12-03T09:37")
    got = world.saw(2)["players"]
    assert {n: p["repo"] for n, p in got.items()} == {"bob": "robert/futu_algo", "Bob-99": "Bob/futu_algo"}
    assert got["bob"]["orders"] == [{"side": "sell", "symbol": "CCC", "shares": 3}]


def test_one_fork_that_cannot_be_read_stops_nobody_else(world: Any) -> None:
    for who in ("ada", "bad", "new"):
        world.github.push(who, "2026-12-02T10:00:00Z", {FILE[1]: orders(BUY)})
        if who == "bad":
            world.collect(1, "2026-12-02T07:37")
    world.github.down = {"bad", "new"}
    world.collect(1, OPEN)
    assert "final" not in world.saw(1) and [*world.saw(1)["players"]] == ["ada", "bad"]
    # It is asked again, and the session is settled when it answers or a day later without it.
    world.github.down = {"new"}
    world.collect(1, "2026-12-02T11:37")
    assert "final" not in world.saw(1)
    world.collect(1, "2026-12-03T09:37")
    assert world.saw(1)["final"] and [*world.saw(1)["players"]] == ["ada", "bad"]


def test_a_file_of_nothing_but_orders_stays_small(world: Any) -> None:
    world.github.push("ada", "2026-12-02T10:00:00Z", {FILE[1]: '{"orders":[' + "{}," * 19_000 + "{}]}"})
    world.collect(1, OPEN)
    assert len(json.dumps(world.saw(1))) < 2500


def test_the_rules_are_checked_on_the_account_worked_out_here(world: Any) -> None:
    world.github.push("ada", "2026-12-02T10:00:00Z", {FILE[1]: orders(("sell", "CCC", 5), ("sell", "AAA", 99), ("buy", "ZZZ", 1), ("buy", "CCC", 60))})
    world.collect(1, "2026-12-02T16:00")
    p = world.saw(1)["players"]["ada"]
    assert p["orders"] == [{"side": "sell", "symbol": "AAA", "shares": 10}, {"side": "buy", "symbol": "CCC", "shares": 60}]
    assert [r["rule"] for r in p["refused"]] == ["held", "symbol"]
    # The next day it has CCC and no AAA.
    world.github.push("ada", "2026-12-03T10:00:00Z", {FILE[2]: orders(("sell", "AAA", 1), ("sell", "CCC", 10))})
    world.collect(2, "2026-12-03T16:00")
    assert world.saw(2)["players"]["ada"]["orders"] == [{"side": "sell", "symbol": "CCC", "shares": 10}]


@pytest.mark.parametrize("text", ["", "[]", "{", '{"orders": 3}', '{"orders": null}', "x" * 70_000, '{"a":' * 5000, "null", '"x"'])
def test_a_file_that_cannot_be_read_is_no_answer(world: Any, text: str) -> None:
    world.github.push("odd", "2026-12-02T10:00:00Z", {FILE[1]: text})
    world.github.push("ada", "2026-12-02T10:00:00Z", {FILE[1]: orders()})
    world.collect(1, "2026-12-02T16:00")
    assert [*world.saw(1)["players"]] == ["ada"]


@pytest.mark.parametrize(("words", "shown"), [
    ("只买跌得最惨的", "只买跌得最惨的"), ("Buy  low,\n sell\u202e high", "Buy low, sell high"), ("加微信 abc 带你赚", ""), ("see https://x.y", ""),
    ("call 138001380", ""), ("me@x", ""), (None, ""), ({"a": 1}, "{'a': 1}"), ("x" * 900, "x" * 280),
    *((x, x) for x in ("Sell what rose 30% in 13 weeks", "Put everything into QQQ", "Sell when volume > 100000", "sell @ +10%", "跌了就加VOO", "老师教的：只买指数")),
    *((x, "") for x in ("加QQ 12345", "qq123456", "Follow @guru99", "bit.ly/abc", "加V领代码", "跟着王老师", "evil.dev/x")), ("a" + "\u0301" * 200, "a\u0301\u0301")])
def test_strangers_words(words: Any, shown: str) -> None:
    assert rp.clean(words, 280) == shown


def test_a_model_and_a_kind_that_are_not_one(world: Any) -> None:
    world.github.push("odd", "2026-12-02T10:00:00Z", {FILE[1]: orders(kind="<b>", model="<script>alert(1)</script>")})
    world.collect(1, "2026-12-02T16:00")
    assert world.saw(1)["players"]["odd"]["kind"] == "command" and world.saw(1)["players"]["odd"]["model"] == ""


@pytest.mark.parametrize(("model", "shown"), [("claude-haiku-4-5-20251001", True), ("z-ai/glm-5.3:free", True), ("Qwen4 Max", True), ("trade.py", True),
                                              ("加微信abc", False), ("www.evil.com", False), ("evil.com", False), ("x" * 61, False), (None, False), (["a"], False)])
def test_a_model_has_its_date_and_no_address(model: Any, shown: bool) -> None:
    assert rp.named(model) == (model if shown else "")


def test_a_player_who_changes_their_name_stays_one_player(world: Any) -> None:
    world.github.push("ada", "2026-12-02T10:00:00Z", {FILE[1]: orders(("buy", "CCC", 5))}, ident=7)
    world.collect(1, "2026-12-02T16:00")
    del world.github.forks["ada"]
    world.github.push("lovelace", "2026-12-03T10:00:00Z", {FILE[2]: orders(("sell", "CCC", 5))}, ident=7)
    world.collect(2, "2026-12-03T16:00")
    assert world.saw(2)["players"]["ada"]["repo"] == "lovelace/futu_algo"
    assert world.saw(2)["players"]["ada"]["orders"] == [{"side": "sell", "symbol": "CCC", "shares": 5}]


def test_everybody_is_in_the_standing(world: Any, tables: PriceTables, tmp_path: Path) -> None:  # noqa: F811
    world.github.push("ada", "2026-12-02T10:00:00Z", {FILE[1]: orders(("buy", "CCC", 50))})
    world.github.push("bob", "2026-12-02T11:00:00Z", {FILE[1]: orders(("sell", "AAA", 10))})
    world.collect(1, "2026-12-02T16:00")
    d = standing(world.folder, Closes(tables.load, tables.month, world.season.start, D[-1]), world.at)
    ada, bob = d["entered"]
    assert (ada["name"], bob["name"]) == ("ada", "bob") and ada["ahead"][-1] > 0 > bob["ahead"][-1]
    alone = run(world.season, {D[1]: [Order("buy", "CCC", 50)]}, Closes(tables.load, tables.month, world.season.start, D[-1]))
    nothing = run(world.season, {}, Closes(tables.load, tables.month, world.season.start, D[-1]))
    assert ada["ahead"][-1] == pytest.approx(100 * (alone.values[-1][1] - nothing.values[-1][1]) / nothing.values[0][1], abs=1e-3)
    assert ada["trades"] == 1 and ada["since"] == DAYS[1] and ada["darts"] is None
    assert d["luck"]["players"] == 2 and len(d["luck"]["high"]) == len(d["sessions"])
    write(world.folder, tables, tmp_path / "out", world.at)
    assert [p["name"] for p in json.loads((tmp_path / "out" / "open.json").read_text())] == ["ada", "bob"]
    assert "entered" not in json.loads((tmp_path / "out" / "standing.json").read_text())


# --------------------------------------------------------------------------- luck


def market(tmp_path: Path, names: int, weeks: int, seed: int = 0) -> tuple[Season, Closes, list[str]]:
    """Random walks, one close a week, half of them wild."""
    rng = np.random.default_rng(seed)
    days = [str(date(2025, 12, 31) + (date(2026, 1, 7) - date(2025, 12, 31)) * i) for i in range(weeks)]
    swing = np.where(np.arange(names) % 2, .02, .08)
    paths = 100 * np.exp(np.cumsum(rng.normal(0, 1, (weeks, names)) * swing, axis=0)).T
    rows: dict[str, list[float | None]] = {f"S{i}": [float(x) for x in p] for i, p in enumerate(paths)}
    folder = tmp_path / f"market{seed}"
    folder.mkdir()
    (folder / "prices-2026.bin").write_bytes(table(rows, days, year=2026))
    market = PriceTables(folder)

    class Weekly(Closes):
        def __init__(self) -> None:
            t = market.load(2026)
            self.years, self.sessions = {2026: t}, t.grid[30:]
            self._events: dict[Any, Any] = {}
            self.known = {s: dict(zip(t.grid, t.closes(s), strict=True)) for s in rows}

        def close(self, symbol: str, day: date) -> float | None:
            return self.known[symbol][day]

        def price(self, symbol: str, day: date) -> float | None:
            return self.close(symbol, day)

        def gone(self, symbol: str, day: date) -> bool:
            return False

    closes = Weekly()
    first = closes.sessions[0]
    shares = {f"S{i}": int(10_000 / (closes.close(f"S{i}", first) or 1)) for i in range(10)}
    return Season("x", first, closes.sessions[-1], 1000.0, shares), closes, list(rows)


def swaps(season: Season, closes: Closes, rng: np.random.Generator, names: list[str]) -> Account:
    """A player who swaps one whole holding for a random stock now and then."""
    held, given = dict(season.shares), {}
    for day in closes.sessions[1:]:
        if rng.random() < .6:
            out, into = str(rng.choice(list(held))), str(rng.choice([n for n in names if n not in held]))
            n = held.pop(out)
            m = int(n * (closes.close(out, day) or 0) * .99 / (closes.close(into, day) or 1))
            if m:
                held[into] = m
                given[day] = [Order("sell", out, n), Order("buy", into, m)]
    return run(season, given, closes)


def test_players_who_pick_at_random_stay_inside_the_range(tmp_path: Path) -> None:
    rng = np.random.default_rng(1)
    inside, darts = [], []
    for seed in range(8):
        season, closes, names = market(tmp_path, 120, 50, seed)
        nothing = run(season, {}, closes)
        for k in range(3):
            players = {f"{k}-{i}": swaps(season, closes, rng, names) for i in range(8)}
            got = luck(players, nothing, season, closes, names)
            assert got
            ahead = [100 * (a.values[-1][1] - nothing.values[-1][1]) / nothing.values[0][1] for a in players.values()]
            inside.append(got["low"][-1] <= min(ahead) and max(ahead) <= got["high"][-1])
            darts += got["share"].values()
    assert np.mean(inside) >= .85 and .35 < np.mean(darts) < .65 and np.mean(np.array(darts) < .1) < .2


def test_the_range_grows_with_the_players_and_is_the_same_tomorrow(tmp_path: Path) -> None:
    season, closes, names = market(tmp_path, 60, 45)
    rng = np.random.default_rng(2)
    nothing = run(season, {}, closes)
    players = {str(i): swaps(season, closes, rng, names) for i in range(20)}
    all_, few = (luck(p, nothing, season, closes, names) for p in (players, {k: players[k] for k in ("0", "1")}))
    assert all_ and few and all_["high"][-1] > few["high"][-1] and all_["low"][-1] < few["low"][-1]
    assert luck({}, nothing, season, closes, names) is None
    assert luck({"idle": run(season, {}, closes)}, nothing, season, closes, names) is None
    # A dart lands where it landed the day before.
    whole = throw("0", players["0"], Field(closes, season, names), 50)
    closes.sessions = closes.sessions[:-1]
    kept = Account(0, {}, [f for f in players["0"].fills if f.day <= closes.sessions[-1]])
    assert np.allclose(throw("0", kept, Field(closes, season, names), 50), whole[:, :-1])


def test_a_dart_does_what_the_player_does(tmp_path: Path) -> None:
    """Selling everything into cash leaves every dart in cash as well, and doing nothing leaves none ahead."""
    season, closes, names = market(tmp_path, 40, 40)
    day = closes.sessions[3]
    sold = run(season, {day: [Order("sell", s, n) for s, n in season.shares.items()]}, closes)
    nothing = run(season, {}, closes)
    got = throw("x", sold, Field(closes, season, names), 30)
    mine = [v - n for (_, v), (_, n) in zip(sold.values, nothing.values, strict=True)]
    assert np.allclose(got, mine, atol=.02) and np.allclose(got[:, :3], 0)
