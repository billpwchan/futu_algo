"""The standing and the orders, for a person at a terminal."""

from __future__ import annotations

from datetime import date
from typing import Any

from rich.cells import cell_len
from rich.console import Console
from rich.text import Text

from futu_algo.i18n import current, t
from futu_algo.nothing.render import _day, _home, _table
from futu_algo.race.entry import Entry
from futu_algo.verify.card import GREY, WIDTH, _pad, wrap

_KEY = {"en": "en", "zh-Hans": "zh", "zh-Hant": "hant"}


def _said(words: dict[str, str]) -> str:
    return words.get(_KEY[current()]) or words.get("en", "")


def _pct(x: float) -> str:
    return "0.00%" if round(x, 2) == 0 else f"{'−' if x < 0 else '+'}{abs(x):.2f}%"


def _orders(out: Console, day: dict[str, Any], width: int) -> None:
    rows = [(t(f"race.{o['side']}", n=f"{o.get('filled', o['shares']):,}", symbol=o["symbol"]), _said(o["why"])) for o in day["orders"]]
    if not rows:
        out.print(Text(f"  {t('race.none')}"))
    label = max((cell_len(a) for a, _ in rows), default=0)
    for a, why in rows:
        lines = wrap(Text(why), max(20, width - label - 5)).plain.split("\n")
        out.print(Text(f"  {_pad(a, label)}   {lines[0]}"))
        for line in lines[1:]:
            out.print(Text(" " * (label + 5) + line))
    for o in day["refused"]:
        out.print(wrap(Text("  " + t("race.refused", order=t(f"race.{o['side']}", n=f"{o['shares']:,}", symbol=o["symbol"])
                                     if o["side"] in ("buy", "sell") else o["symbol"], rule=t(f"race.rule.{o['rule']}")), style=GREY), width))
    if note := _said(day["note"]):
        out.print()
        out.print(wrap(Text(note), width))


def show(e: Entry, console: Console | None = None) -> None:
    out = console or Console(highlight=False)
    width = min(out.width, WIDTH)
    d = e.public
    rows = [(t("race.nothing"), 0.0), (t("race.index"), d["index"]["ahead"][-1]), *((p["name"], p["ahead"][-1]) for p in d["players"])]
    if e.own:
        rows.append((t("race.yours", name=e.own["name"]), e.own["ahead"][-1]))
    out.print()
    out.print(Text(t("race.title", day=_day(date.fromisoformat(d["through"]))), style="bold"))
    out.print()
    for line in _table([("", t("race.ahead")), *((n, _pct(x)) for n, x in sorted(rows, key=lambda r: -r[1]))], "lr"):
        out.print(line)
    out.print()
    if e.own:
        if not e.own["days"]:
            out.print(wrap(Text(t("race.wait")), width))
            return
        day = e.own["days"][0]
        out.print(Text(t("race.orders", name=e.own["name"], day=_day(date.fromisoformat(day["session"]))), style="bold"))
        out.print()
        _orders(out, day, width)
        out.print()
        out.print(wrap(Text(t("race.kept" if e.new else "race.asked", folder=_home(e.folder) if e.folder else ""), style=GREY), width))
        return
    session = d["next"]
    for p in d["players"]:
        for day in p["days"][:1]:
            if session in (None, day["session"]):
                out.print(Text(t("race.orders", name=p["name"], day=_day(date.fromisoformat(day["session"]))), style="bold"))
                out.print()
                _orders(out, day, width)
                out.print()
    out.print(wrap(Text(t("race.enter")), width))
    out.print(Text('  futu-algo race "claude -p"'))
