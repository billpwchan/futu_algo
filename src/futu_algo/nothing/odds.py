"""What stocks went on to do after a rise or a fall like this one.

``odds.json`` is counted by ``scripts/nothing_odds.py`` from the project's own price tables.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from functools import cache
from importlib.resources import files
from typing import Any

WEEKS = 13


@dataclass(frozen=True)
class Odds:
    """The next 13 weeks of the stocks that had moved between ``low`` and ``high`` in the last 13."""

    low: float | None
    high: float | None
    cases: int
    # Shares of the cases that ended ahead of Treasury bills, and of the index fund.
    cash: float
    index: float
    # The first of the two in the worst and in the best quarter.
    worst: float
    best: float


@cache
def _data() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(files("futu_algo.nothing").joinpath("odds.json").read_text("utf-8"))
    return data


def since() -> int:
    """The first year counted; the tables start from the last close of the year before."""
    return date.fromisoformat(_data()["from"]).year + 1


def group(market: str, code: str) -> str:
    """Funds move less than single stocks, so they are counted apart."""
    return f"{market}-fund" if code in _data()["funds"][market].split() else market


def odds(market: str, code: str, moved: float) -> Odds | None:
    for row in _data()["groups"].get(group(market, code), ()):
        low, high = row["low"], row["high"]
        if (low is None or moved >= low) and (high is None or moved < high):
            return Odds(**row)
    return None
