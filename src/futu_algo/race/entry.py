"""Entering a player of one's own: the public material and portfolio, somebody who answers, and a folder that has
the layout of the public record. It stays on this computer, unless fork.py makes it public."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from futu_algo.data.public import DataError, _get
from futu_algo.i18n import t
from futu_algo.race import material as paper
from futu_algo.race.account import NEW_YORK, Closes, Season, closing
from futu_algo.race.brain import Brain, Question, brain_of, named
from futu_algo.race.player import RaceError, ask, clean, parse
from futu_algo.race.standing import play, standing
from futu_algo.review.table import PriceTables

SITE = "https://billpwchan.github.io/futu_algo/race/data/"
# A visitor may answer until shortly before the close the orders fill at.
UNTIL = timedelta(minutes=15)
# Letters of the owner's words that the record keeps.
MOST_WORDS = 280
TAKEN = {"material", "fills", "season", "nothing"}


@dataclass(frozen=True)
class Entry:
    # The public standing, and the visitor's own line in one of the same form.
    public: dict[str, Any]
    own: dict[str, Any] | None = None
    # What the model answered just now; None when it had answered for this session already.
    new: bool = False
    folder: Path | None = None
    # The session of the material, and whether it is too late to answer for it.
    session: date | None = None
    late: bool = False
    # The fork that has the record in public, as owner/name.
    repo: str = ""


def default_folder() -> Path:
    return Path.home() / ".do-nothing-race"


def public(fetch: Callable[[str], bytes] | None = None) -> dict[str, dict[str, Any]]:
    fetch = fetch or (lambda name: _get(SITE + name, timeout=60.0))
    try:
        return {k: json.loads(fetch(f"{k}.json")) for k in ("standing", "season", "material")}
    except (DataError, ValueError) as exc:
        raise RaceError(t("race.no_race", detail=exc)) from exc


def _until(day: date) -> datetime:
    return closing(day) - UNTIL


def enter(player: str | Brain, *, name: str | None = None, folder: Path | None = None, tables: PriceTables | None = None,
          fetch: Callable[[str], bytes] | None = None, now: datetime | None = None, answer: Callable[[str, str], str] = ask,
          again: bool = False, file: str = "", until: Callable[[date], datetime] = _until) -> Entry:
    """Ask ``player``, a command or anybody else, for the orders of the next session, and work out how it stands.

    It is asked once a session, or ``again`` as long as there is time. ``file`` is what its answers are called, where that is not
    its name."""
    brain = brain_of(player, ask=answer) if isinstance(player, str) else player
    if brain is None:
        raise RaceError(t("race.nobody"))
    who = name or brain.name
    file = file or who
    if file in TAKEN or not re.fullmatch(r"[\w.-]+", who):
        raise RaceError(t("race.bad_name", name=who))
    given = public(fetch)
    m = paper.Material.read(json.dumps(given["material"]))
    season = Season.of(given["season"])
    root = (folder or default_folder()) / season.name
    here = root / m.session.isoformat()
    path = here / f"{file}.json"
    through = date.fromisoformat(given["standing"]["through"])
    tables = tables or PriceTables(stale_after=3600.0)
    closes = Closes(tables.load, tables.month, season.start, through)

    root.mkdir(parents=True, exist_ok=True)
    kept = root / "season.json"
    players = json.loads(kept.read_text(encoding="utf-8"))["players"] if kept.exists() else []
    if file not in [p["id"] for p in players]:
        players.append({"id": file, "name": who, "maker": ""})
    kept.write_text(json.dumps({**given["season"], "players": players}, indent=1) + "\n", encoding="utf-8")

    new = False
    late = (now or datetime.now(UTC)).astimezone(NEW_YORK) >= until(m.session)
    if not late and (again or not path.exists()):
        account, said = play(root, season, closes, file)
        m = paper.with_held(m, account.shares, closes)
        past = [{"session": d.isoformat(), "note": (x.get("note") or {}).get("en", "")} for d, x in sorted(said.items())
                if x.get("note") and d < m.session]
        text, model = brain.answer(Question(m, season, account, past))
        got = parse(text, m, account)
        here.mkdir(exist_ok=True)
        (here / "material.json").write_text(m.to_json(), encoding="utf-8")
        head = {"answered": f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}", "kind": brain.kind, "model": clean(model, 80),
                "words": clean(brain.words, MOST_WORDS)}
        path.write_text(json.dumps({**({"player": who} if file == who else {}), **head, **got.to_dict()}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        new = True
    own = next(p for p in standing(root, closes)["players"] if p["id"] == file)
    return Entry(given["standing"], own, new, root, m.session, late)


__all__ = ["SITE", "Entry", "default_folder", "enter", "named", "public"]
