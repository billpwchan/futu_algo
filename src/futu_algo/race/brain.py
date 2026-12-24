"""Who answers for a player: a command, a model with its owner's key, or a function of their own."""

from __future__ import annotations

import ast
import contextlib
import importlib.util
import inspect
import json
import os
import re
import shlex
import sys
import traceback
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from futu_algo.i18n import t
from futu_algo.race.account import Account, Season
from futu_algo.race.material import SPANS, Material, prompt
from futu_algo.race.models import PROVIDERS, Provider, ask_model
from futu_algo.race.player import RaceError, ask, clean

# What a folder has for whoever plays: a function, or words for a model.
CODE, WORDS = "trade.py", "trade.md"
COLUMNS = ("name", "sector", "close", "1d", "1w", "4w", "13w", "52w")
assert len(COLUMNS) == 3 + len(SPANS)


@dataclass(frozen=True)
class Question:
    material: Material
    season: Season
    account: Account
    # The player's own notes, oldest first.
    past: Sequence[Mapping[str, Any]] = ()

    def text(self, words: str = "") -> str:
        return prompt(self.material, self.season, self.account, self.past, words)


@dataclass(frozen=True)
class Brain:
    # "command", "model" or "code", as the public record has it.
    kind: str
    # What the player is called unless it is given a name.
    name: str
    # What its owner tells it.
    words: str
    # The answer, and what gave it.
    answer: Callable[[Question], tuple[str, str]]


def brain_of(player: str, words: str = "", *, env: Mapping[str, str] | None = None, ask: Callable[[str, str], str] = ask) -> Brain | None:
    """Whoever ``player`` names. None for a folder in which nothing has been set up yet."""
    env = os.environ if env is None else env
    player, words = player.strip(), words.strip()
    # os.path, because a long command is no path and Path.is_file would raise.
    if player.endswith(".py") and os.path.isfile(player):
        return _code(Path(player), words)
    first, _, model = player.partition("/")
    if first.lower() in PROVIDERS and not re.search(r"\s", player):
        return _model(PROVIDERS[first.lower()], model, words, env, model.rpartition("/")[2] or first)
    if player and any(os.path.isfile(os.path.join(player, f)) for f in (CODE, WORDS)):
        return _folder(Path(player), words, env)
    name = named(player)
    return Brain("command", name, words, lambda q: (ask(player, q.text(words)), name))


def named(command: str) -> str:
    """What to call the player: its model where the command names one, or the command."""
    try:
        words = shlex.split(command)
    except ValueError as exc:
        raise RaceError(f"{clean(command, 80)}: {exc}") from exc
    if not words:
        raise RaceError(t("race.no_command"))
    name = Path(words[0]).name
    for i, word in enumerate(words[:-1]):
        if word in ("-m", "--model") or (name == "ollama" and word == "run"):
            name = words[i + 1]
            break
    return _plain(name)


def _plain(name: str) -> str:
    return re.sub(r"[^\w.-]+", "-", name).strip("-.") or "player"


def _model(p: Provider, model: str, words: str, env: Mapping[str, str], name: str) -> Brain:
    return Brain("model", _plain(name), words, lambda q: ask_model(p, model, q.text(words), env))


def _folder(folder: Path, words: str, env: Mapping[str, str]) -> Brain | None:
    code, name = folder / CODE, folder.resolve().name
    if code.is_file() and not idle(code):
        return _code(code, words, name)
    said = (folder / WORDS).read_text(encoding="utf-8-sig", errors="replace") if (folder / WORDS).is_file() else ""
    # A comment that is never closed runs to the end, as on a web page.
    words = words or re.sub(r"<!--.*?(-->|\Z)", "", said, flags=re.S).strip()
    for p in PROVIDERS.values():
        if env.get(p.env, "").strip():
            return _model(p, env.get("MODEL", "").strip(), words, env, name)
    return None


# --------------------------------------------------------------------------- code


def idle(path: Path) -> bool:
    """Whether trade() is still the one that does nothing: ``return portfolio``, whatever is written around it."""
    try:
        tree = ast.parse(path.read_bytes())
    except (SyntaxError, ValueError):
        return False
    found = [f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == "trade"]
    if not found or found[-1].decorator_list:
        return False
    body = [x for x in found[-1].body if not (isinstance(x, ast.Expr) and isinstance(x.value, ast.Constant))]
    names = [a.arg for a in found[-1].args.posonlyargs + found[-1].args.args][:1]
    return len(body) == 1 and isinstance(body[0], ast.Return) and isinstance(body[0].value, ast.Name) and [body[0].value.id] == names


def _code(path: Path, words: str, name: str = "") -> Brain:
    if words:
        raise RaceError(t("race.words_code", file=path.name))
    return Brain("code", _plain(name or path.stem), "", lambda q: (_run(path.resolve(), q), path.name))


def _run(path: Path, q: Question) -> str:
    """Call ``trade`` with what everybody is given, and put what it wants to hold as orders."""
    m = q.material
    given = {"market": {r[0]: dict(zip(COLUMNS, r[1:], strict=True)) for r in m.stocks}, "news": m.news or []}
    try:
        # What it prints is for its owner, and not part of the answer.
        with contextlib.redirect_stdout(sys.stderr):
            trade = _load(path)
            takes = inspect.signature(trade).parameters.values()
            anything = any(p.kind is p.VAR_KEYWORD for p in takes)
            wanted = trade({**q.account.shares, "cash": round(q.account.cash, 2)},
                           **{k: v for k, v in given.items() if anything or k in [p.name for p in takes]})
    except RaceError:
        raise
    except (Exception, SystemExit) as exc:
        lines = [f.lineno for f in traceback.extract_tb(exc.__traceback__) if f.filename == str(path)]
        line = exc.lineno if isinstance(exc, SyntaxError) else lines[-1] if lines else None
        where = t("race.line", file=path.name, n=line) if line else path.name
        raise RaceError(t("race.code", where=where, detail=clean(f"{type(exc).__name__}: {exc}", 300))) from exc
    if not isinstance(wanted, Mapping):
        raise RaceError(t("race.code_returned", file=path.name, what=type(wanted).__name__))
    return json.dumps({"orders": orders(q.account, wanted, m)})


def _load(path: Path) -> Callable[..., Any]:
    # Under a name of its own, so that a file called json.py is not taken for the module.
    name = f"player_{path.stem}"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    if str(path.parent) not in sys.path:
        sys.path.append(str(path.parent))
    spec.loader.exec_module(module)
    trade: Callable[..., Any] | None = getattr(module, "trade", None)
    if not callable(trade):
        raise RaceError(t("race.code_none", file=path.name))
    return trade


def orders(account: Account, wanted: Mapping[Any, Any], m: Material) -> list[dict[str, Any]]:
    """What leads from the account to the portfolio that is wanted: sales first, and the larger ones first."""
    want: dict[str, int] = {}
    for symbol, shares in wanted.items():
        if str(symbol).lower() != "cash":
            try:
                want[str(symbol).upper().strip()] = max(0, int(shares))
            except (TypeError, ValueError, OverflowError):
                raise RaceError(t("race.code_shares", symbol=clean(symbol, 12), shares=clean(shares, 40))) from None
    more = {s: want.get(s, 0) - account.shares.get(s, 0) for s in {**account.shares, **want}}
    rows = sorted(((s, n) for s, n in more.items() if n), key=lambda x: (x[1] > 0, -abs(x[1]) * (m.price(x[0]) or 0.0)))
    return [{"side": "buy" if n > 0 else "sell", "symbol": s, "shares": abs(n)} for s, n in rows]
