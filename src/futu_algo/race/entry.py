"""Entering a model of one's own: the public material and portfolio, a command that answers, and a folder on
this computer that has the layout of the public record."""

from __future__ import annotations

import json
import re
import shlex
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from datetime import time as clock
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from futu_algo.data.public import DataError, _get
from futu_algo.i18n import t
from futu_algo.race import material as paper
from futu_algo.race.account import Closes, Season
from futu_algo.race.player import RaceError, ask, parse
from futu_algo.race.standing import play, standing
from futu_algo.review.table import PriceTables

SITE = "https://billpwchan.github.io/futu_algo/race/data/"
NEW_YORK = ZoneInfo("America/New_York")
# A visitor may answer until shortly before the close the orders fill at.
UNTIL = clock(15, 45)
TAKEN = {"material", "fills", "season", "nothing"}


@dataclass(frozen=True)
class Entry:
    # The public standing, and the visitor's own line in one of the same form.
    public: dict[str, Any]
    own: dict[str, Any] | None = None
    # What the model answered just now; None when it had answered for this session already.
    new: bool = False
    folder: Path | None = None


def default_folder() -> Path:
    return Path.home() / ".do-nothing-race"


def named(command: str) -> str:
    """What to call the player: its model where the command names one, or the command."""
    words = shlex.split(command)
    if not words:
        raise RaceError(t("race.no_command"))
    name = Path(words[0]).name
    for i, word in enumerate(words[:-1]):
        if word in ("-m", "--model") or (name == "ollama" and word == "run"):
            name = words[i + 1]
            break
    return re.sub(r"[^\w.-]+", "-", name).strip("-.") or "player"


def public(fetch: Callable[[str], bytes] | None = None) -> dict[str, dict[str, Any]]:
    fetch = fetch or (lambda name: _get(SITE + name, timeout=60.0))
    try:
        return {k: json.loads(fetch(f"{k}.json")) for k in ("standing", "season", "material")}
    except (DataError, ValueError) as exc:
        raise RaceError(t("race.no_race", detail=exc)) from exc


def enter(command: str, *, name: str | None = None, folder: Path | None = None, tables: PriceTables | None = None,
          fetch: Callable[[str], bytes] | None = None, now: datetime | None = None,
          answer: Callable[[str, str], str] = ask) -> Entry:
    """Ask ``command`` for the orders of the next session, once, and work out how it stands."""
    who = name or named(command)
    if who in TAKEN or not re.fullmatch(r"[\w.-]+", who):
        raise RaceError(t("race.bad_name", name=who))
    given = public(fetch)
    m = paper.Material.read(json.dumps(given["material"]))
    season = Season.of(given["season"])
    root = (folder or default_folder()) / season.name
    here = root / m.session.isoformat()
    path = here / f"{who}.json"
    through = date.fromisoformat(given["standing"]["through"])
    tables = tables or PriceTables(stale_after=3600.0)
    closes = Closes(tables.load, tables.month, season.start, through)

    root.mkdir(parents=True, exist_ok=True)
    kept = root / "season.json"
    players = json.loads(kept.read_text(encoding="utf-8"))["players"] if kept.exists() else []
    if who not in [p["id"] for p in players]:
        players.append({"id": who, "name": who, "maker": ""})
    kept.write_text(json.dumps({**given["season"], "players": players}, indent=1) + "\n", encoding="utf-8")

    new = False
    moment = (now or datetime.now(UTC)).astimezone(NEW_YORK)
    if not path.exists() and moment < datetime.combine(m.session, UNTIL, NEW_YORK):
        account, said = play(root, season, closes, who)
        past = [{"session": d.isoformat(), "note": (x.get("note") or {}).get("en", "")} for d, x in sorted(said.items()) if x.get("note")]
        got = parse(answer(command, paper.prompt(m, season, account, past)), m, account)
        here.mkdir(exist_ok=True)
        (here / "material.json").write_text(m.to_json(), encoding="utf-8")
        path.write_text(json.dumps({"player": who, "answered": f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}", **got.to_dict()},
                                   ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        new = True
    own = next(p for p in standing(root, closes)["players"] if p["id"] == who)
    return Entry(given["standing"], own, new, root)
