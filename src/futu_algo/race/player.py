"""Asking a player. It is any command that reads the question on its standard input and prints the answer:
``claude -p``, ``codex exec -``, ``ollama run qwen3``, or a script of your own."""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import tempfile
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from futu_algo.errors import FutuAlgoError
from futu_algo.race.account import FUNDS, MOST_IN_ONE, MOST_ORDERS, Account, Order
from futu_algo.race.material import Material

LANGS = ("en", "zh", "hant")
LONGEST = 400
MOST_SHARES = 1_000_000


class RaceError(FutuAlgoError):
    pass


@dataclass(frozen=True)
class Answer:
    orders: list[Order]
    note: dict[str, str]
    # Orders that broke a rule, as they were given, and which: see race.rule.* in i18n.py.
    refused: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"orders": [{"side": o.side, "symbol": o.symbol, "shares": o.shares, "why": dict(o.why)} for o in self.orders],
                "note": self.note, "refused": self.refused}


def clean(text: Any, longest: int = LONGEST) -> str:
    """One line without control characters or invisible ones: nobody's words move the cursor or hide others."""
    text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", str(text))
    kept = (" " if c in "\t\n\r" else "" if unicodedata.category(c)[0] == "C" else c for c in text)
    return " ".join("".join(kept).split())[:longest]


def ask(command: str | Sequence[str], question: str, *, timeout: float = 900, env: Mapping[str, str] | None = None) -> str:
    """Run the command in an empty folder, so that it finds nobody's files or instructions there."""
    argv = shlex.split(command) if isinstance(command, str) else list(command)
    with tempfile.TemporaryDirectory(prefix="race-") as empty:
        try:
            done = subprocess.run(argv, input=question, capture_output=True, text=True, timeout=timeout, cwd=empty,
                                  env={**os.environ, **(env or {})}, check=False)
        except FileNotFoundError as exc:
            raise RaceError(f"{argv[0]}: no such command") from exc
        except subprocess.TimeoutExpired as exc:
            raise RaceError(f"{argv[0]} did not answer within {timeout / 60:.0f} minutes") from exc
    if done.returncode:
        last = (done.stderr.strip() or done.stdout.strip()).splitlines()[-1:] or ["no message"]
        raise RaceError(f"{argv[0]} ended with {done.returncode}: {clean(last[0], 300)}")
    return done.stdout


def _object(text: str) -> dict[str, Any]:
    """The last JSON object in the text that has orders."""
    text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)
    decoder = json.JSONDecoder()
    found = None
    for m in re.finditer(r"\{", text):
        try:
            d, _ = decoder.raw_decode(text, m.start())
        except (ValueError, RecursionError):
            continue
        if isinstance(d, dict) and isinstance(d.get("orders"), list):
            found = d
    if found is None:
        raise RaceError("the answer has no JSON object with orders")
    return found


def _words(x: Any) -> dict[str, str]:
    if isinstance(x, str):
        x = dict.fromkeys(LANGS, x)
    if not isinstance(x, dict):
        return {}
    return {k: said for k in LANGS if x.get(k) and (said := clean(x[k]))}


def parse(text: str, m: Material, account: Account) -> Answer:
    """The orders in an answer that keep to the rules, at the prices of the material."""
    d = _object(text)
    prices = {r[0]: float(r[3]) for r in m.stocks}
    held = dict(account.shares)
    worth = account.worth(lambda s: prices.get(s, 0.0))
    kept: list[Order] = []
    refused: list[dict[str, Any]] = []
    for raw in sorted((o for o in d["orders"] if isinstance(o, dict)), key=lambda o: str(o.get("side")).lower() != "sell"):
        side, symbol = str(raw.get("side")).lower(), str(raw.get("symbol")).upper().strip()
        try:
            # More than anybody can pay for is that much, before a split multiplies it.
            shares = min(int(float(raw["shares"])), MOST_SHARES)
        except (KeyError, TypeError, ValueError, OverflowError):
            shares = 0
        have = held.get(symbol, 0)
        if side not in ("buy", "sell"):
            rule = "side"
        elif symbol not in prices:
            rule = "symbol"
        elif shares <= 0:
            rule = "shares"
        elif side == "sell" and not have:
            rule = "held"
        elif any(o.symbol == symbol for o in kept):
            rule = "twice"
        elif len(kept) == MOST_ORDERS:
            rule = "many"
        elif side == "buy" and symbol not in FUNDS and (have + shares) * prices[symbol] > MOST_IN_ONE * worth:
            rule = "quarter"
        else:
            shares = min(shares, have) if side == "sell" else shares
            held[symbol] = have + (shares if side == "buy" else -shares)
            kept.append(Order(side, symbol, shares, _words(raw.get("why"))))
            continue
        refused.append({"side": clean(side, 8), "symbol": clean(symbol, 12), "shares": shares, "rule": rule})
    return Answer(kept, _words(d.get("note")), refused)
