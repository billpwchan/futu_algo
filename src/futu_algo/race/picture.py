"""The race as a picture for places without scripts, such as the README: SVG, light and dark."""

from __future__ import annotations

import math
from datetime import date, timedelta
from html import escape
from typing import Any

WIDTH = 880
ROW = 48
# How many of the players from forks are named, from the top.
LEADERS = 2
PLOT = 590
# The page's colours, in the order the players joined.
LIGHT = {"ink": "#111111", "ink2": "#57564f", "ghost": "#dcdcd6", "index": "#a3a39d", "luck": "#eaeae6",
         "players": ("#c4573a", "#0e8f74", "#a87400", "#b8428a", "#5b6b1f")}
DARK = {"ink": "#f2f1ec", "ink2": "#b3b2ad", "ghost": "#393936", "index": "#6a6965", "luck": "#1e232b",
        "players": ("#e0704f", "#1fa587", "#c39128", "#d8679f", "#93a548")}
WORDS = {
    "en": ("Do Nothing", "S&P 500", "Ahead of doing nothing, {}", "its trades for the whole season: none", "no orders",
           "Grey: as far as luck takes {} players"),
    "zh": ("别动", "标普 500", "比不动多赚多少，{}收盘", "它整个赛季的买卖：没有", "不买不卖",
           "灰色：{} 位选手靠运气能走多远"),
}


def _pct(x: float, digits: int = 2) -> str:
    body = f"{abs(x):.{digits}f}"
    return f"{'' if float(body) == 0 else '−' if x < 0 else '+'}{body}%"


def _gist(p: dict[str, Any], session: str | None, none: str, room: int) -> str:
    """The player's next orders, or the last ones, as far as they fit."""
    day = next((x for x in p["days"] if session in (None, x["session"])), None)
    if day is None:
        return ""
    words = [("−" if o["side"] == "sell" else "+") + o["symbol"] for o in day["orders"]] or [none]
    while len(" ".join(words)) > room:
        words = [*words[:-2], "…"] if words[-1] == "…" else [*words[:-1], "…"]
    return " ".join(words)


def draw(d: dict[str, Any], lang: str = "en", dark: bool = False) -> str:
    c: dict[str, Any] = DARK if dark else LIGHT
    nothing, index, ahead, none, quiet, blind = WORDS[lang]
    luck = d.get("luck") if len(d["sessions"]) > 1 else None
    height = max(300, 52 + ROW * (2 + len(d["players"]) + len(d.get("entered", [])[:LEADERS])))
    days = [date.fromisoformat(x) for x in d["sessions"]]
    start, end = date.fromisoformat(d["start"]), date.fromisoformat(d["end"])
    lines = [(index, c["index"], 2.0, d["index"]["ahead"])]
    entered = d.get("entered", [])
    lines += [(p["name"], c["players"][i % len(c["players"])], 2.5, p["ahead"]) for i, p in enumerate([*d["players"], *entered[:LEADERS]])]
    crowd = [p["ahead"] for p in entered[LEADERS:]]
    every = [v for *_, values in lines for v in values] + [v for values in crowd for v in values if v is not None]
    every += [*luck["high"], *luck["low"]] if luck else []
    reach = max(1.0, *map(abs, every))
    hi, lo = max(*every, reach * .35) + reach * .12, min(*every, -reach * .35) - reach * .12
    # The season as far as it has gone, with room for what comes; not the empty year.
    to = min(end, start + timedelta(days=max(28, round((days[-1] - start).days * 1.6))))
    x = lambda day: 4 + (day - start).days / max((to - start).days, 1) * (PLOT - 8)  # noqa: E731
    y = lambda v: 14 + (hi - v) / (hi - lo) * (height - 48)  # noqa: E731
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}" '
           'font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,PingFang SC,Microsoft YaHei,sans-serif">']
    line = lambda values: " ".join(f"{x(a):.1f},{y(v):.1f}" for a, v in zip(days, values, strict=True) if v is not None)  # noqa: E731
    now = x(days[-1])
    if luck:
        out.append(f'<polygon points="{line(luck["high"])} {" ".join(reversed(line(luck["low"]).split()))}" fill="{c["luck"]}"/>')
    raw = (hi - lo) / 5
    mag = 10 ** math.floor(math.log10(raw))
    step = next(n * mag for n in (1, 2, 5, 10) if n * mag >= raw)
    for i in range(math.ceil(lo / step), math.floor(hi / step) + 1):
        at = y(i * step)
        if i and not y(0) < at < y(0) + 34:  # The words under the level line are there.
            out.append(f'<text x="{PLOT}" y="{at + 4:.1f}" text-anchor="end" font-size="11" fill="{c["ink2"]}">'
                       f'{_pct(i * step, 1 if step < 1 else 0)}</text>')
    # Mondays while the picture shows weeks, the first of the month after that.
    short, last = (to - start).days < 75, -99.0
    for n in range(1, (to - start).days):
        day = start + timedelta(days=n)
        if (day.weekday() == 0 if short else day.day == 1) and last + 84 <= x(day) < PLOT - 60:
            last = x(day)
            name = (f"{day.month} 月 {day.day} 日" if short else f"{day.month} 月") if lang == "zh" else (f"{day.day} {day:%b}" if short else f"{day:%b}")
            out.append(f'<text x="{last:.1f}" y="{height - 8}" font-size="12" fill="{c["ink2"]}">{name}</text>')
    out += [f'<polyline points="{line(values)}" fill="none" stroke="{c["index"]}" stroke-opacity=".6"/>' for values in crowd]
    out.append(f'<path d="M0 {y(0):.1f}H{PLOT}" stroke="{c["ink"]}" stroke-width="4"/>')
    if len(days) < 3 or PLOT - now > 250:
        out.append(f'<text x="{PLOT}" y="{y(0) + 20:.1f}" text-anchor="end" font-size="13" fill="{c["ink"]}">{none}</text>')
    if luck:
        # Under the ground, or over it when the field has gone up.
        under = y(luck["low"][-1]) + 18 < height - 26
        out.append(f'<text x="{min(now, PLOT - 8):.1f}" y="{y(luck["low"][-1]) + 16 if under else y(luck["high"][-1]) - 7:.1f}" text-anchor="end" '
                   f'font-size="12" fill="{c["ink2"]}">{blind.format(luck["players"])}</text>')
    for _, color, wide, values in lines:
        out.append(f'<polyline points="{line(values)}" fill="none" stroke="{color}" stroke-width="{wide}" stroke-linejoin="round" stroke-linecap="round"/>'
                   f'<circle cx="{now:.1f}" cy="{y(values[-1]):.1f}" r="{wide + 2}" fill="{color}"/>')
    left = PLOT + 44
    through = f"{days[-1].month} 月 {days[-1].day} 日" if lang == "zh" else f"{days[-1].day} {days[-1]:%b}"
    out.append(f'<text x="{left}" y="24" font-size="13" fill="{c["ink2"]}">{ahead.format(through)}</text>')
    gists = {p["name"]: _gist(p, d["next"], quiet, 28) for p in d["players"]} | {nothing: quiet} | {
        p["name"]: _gist({"days": [{"session": d["next"], "orders": p["orders"]}]}, d["next"], quiet, 28) for p in entered[:LEADERS] if p.get("orders") is not None}
    field = sorted([(nothing, c["ink"], 4.0, [0.0]), *lines], key=lambda r: -r[3][-1])
    for i, (name, color, wide, values) in enumerate(field):
        at = 58 + i * ROW
        out.append(f'<path d="M{left} {at - 5}h18" stroke="{color}" stroke-width="{wide}"/>'
                   f'<text x="{left + 28}" y="{at}" font-size="15" fill="{c["ink"]}"{" font-weight=" + chr(34) + "600" + chr(34) if name == nothing else ""}>'
                   f'{escape(name)}</text><text x="{WIDTH}" y="{at}" text-anchor="end" font-size="17" font-weight="600" fill="{c["ink"]}">{_pct(values[-1])}</text>'
                   f'<text x="{left + 28}" y="{at + 18}" font-size="12" fill="{c["ink2"]}">{escape(gists.get(name, ""))}</text>')
    return "".join(out) + "</svg>\n"
