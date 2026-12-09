"""Index membership over time.

Testing a strategy on today's index members quietly drops every stock that fell out along the
way, and the ones that fell out are mostly the ones that fell. A universe here is each stock's
time in the index, so a run trades a stock only while an investor could have picked it from the
index, and sells it on the day it left.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, timedelta
from importlib import resources

from futu_algo.errors import ConfigError
from futu_algo.i18n import current, t

UNIVERSES = ("hsi",)


@dataclass(frozen=True)
class Window:
    """One continuous stretch of a stock in the index; ``end`` is its last day in it."""

    symbol: str
    start: date
    end: date
    lot: int | None
    name_en: str
    name_hant: str
    name_hans: str

    def name(self) -> str:
        lang = current()
        if lang == "zh-Hant":
            return self.name_hant or self.name_en
        if lang == "zh-Hans":
            return self.name_hans or self.name_hant or self.name_en
        return self.name_en or self.name_hant


@dataclass(frozen=True)
class Universe:
    key: str
    windows: tuple[Window, ...]
    # The membership is known for these days; runs outside them would guess.
    known_from: date
    known_until: date

    def between(self, start: date, end: date) -> list[Window]:
        if start < self.known_from or start > self.known_until:
            raise ConfigError(t("universe.range", start=self.known_from, end=self.known_until))
        end = min(end, self.known_until)
        out = []
        for w in self.windows:
            a, b = max(w.start, start), min(w.end, end)
            if a <= b:
                out.append(Window(w.symbol, a, b, w.lot, w.name_en, w.name_hant, w.name_hans))
        return out

    def default_period(self) -> tuple[date, date]:
        """The last ten full calendar years the membership covers."""
        last = self.known_until.year if self.known_until.month == 12 and self.known_until.day >= 31 else (
            self.known_until.year - 1
        )
        return max(date(last - 9, 1, 1), self.known_from), date(last, 12, 31)


def load(key: str) -> Universe:
    key = key.strip().lower()
    if key not in UNIVERSES:
        raise ConfigError(f"Unknown universe {key!r}; available: {', '.join(UNIVERSES)}")
    text = resources.files("futu_algo.verify").joinpath("universes", f"{key}.csv").read_text("utf-8")
    rows = [r for r in csv.DictReader(line for line in text.splitlines() if not line.startswith("#"))]
    known = date.fromisoformat(_meta(text, "known_until"))
    since = date.fromisoformat(_meta(text, "known_from"))
    windows = []
    for r in rows:
        # A review takes effect before the open, so the leaver's last day is the day before.
        left = date.fromisoformat(r["left"]) - timedelta(days=1) if r["left"] else known
        windows.append(Window(
            symbol=f"HK.{int(r['code']):05d}",
            start=date.fromisoformat(r["joined"]),
            end=left,
            lot=int(r["lot"]) if r.get("lot") else None,
            name_en=r.get("name_en", ""),
            name_hant=r.get("name_hant", ""),
            name_hans=r.get("name_hans", ""),
        ))
    return Universe(key, tuple(windows), since, known)


def _meta(text: str, field: str) -> str:
    for line in text.splitlines():
        if line.startswith(f"# {field}:"):
            return line.split(":", 1)[1].strip()
    raise ConfigError(f"universe file has no '# {field}:' line")
