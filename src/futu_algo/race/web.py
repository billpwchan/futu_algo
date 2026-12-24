"""The closes a visitor's browser needs to keep an account of its own: see site/static/race/account.js."""

from __future__ import annotations

from collections.abc import Iterable
from itertools import pairwise
from typing import Any

from futu_algo.race.account import Closes, Season


def closes(closes: Closes, season: Season, symbols: Iterable[str]) -> dict[str, Any]:
    """The season so far: each stock's closes as traded, None where it has none, and what a share became between two sessions."""
    days = [d for d in closes.sessions if season.start <= d <= season.end]
    names = sorted(set(symbols))
    turned = {}
    for s in names:
        between = [closes.turned(s, before, day) for before, day in pairwise([season.start, *days])]
        if changed := [[i, shares, money] for i, (shares, money) in enumerate(between) if (shares, money) != (1, 0)]:
            turned[s] = changed
    return {"season": season.name, "sessions": [d.isoformat() for d in days],
            "closes": {s: [closes.close(s, d) for d in days] for s in names}, "turned": turned}
