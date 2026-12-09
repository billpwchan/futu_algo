"""The verdict as a terminal statement.

It reads like a Hong Kong contract note added up over the whole run: what the strategy made
before costs, each thing taken from it, what is left, and just holding the stock, every line
drawn to one scale. No red or green, because Hong Kong and mainland readers use them in
opposite senses; vermilion marks stamp duty only, as on the share card.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Any

from rich.cells import cell_len
from rich.console import Console, RenderableType
from rich.padding import Padding
from rich.table import Table
from rich.text import Text

from futu_algo.i18n import current, is_zh, t
from futu_algo.verify.engine import Pooled, SymbolVerdict, Verdict

VERMILION = "#e0482c"
# One grey that reads on both light and dark terminal grounds.
GREY = "#8c8c90"
WIDTH = 76
VALUE_W = 8


# --------------------------------------------------------------------------- numbers


def pct(x: float | None, *, sign: bool = True) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    digits = 0 if abs(x) >= 1 else 1
    s = f"{x * 100:+.{digits}f}%" if sign else f"{x * 100:.{digits}f}%"
    return s.replace("-", "−")


def taken(x: float) -> str:
    return f"−{x * 100:.1f}%"


def money(x: float, currency: str) -> str:
    symbol = {"HKD": "HK$", "USD": "US$"}.get(currency, currency + " ")
    return f"{symbol}{x:,.0f}"


def ticket_label(n: float) -> str:
    if is_zh():
        unit = "万" if current() == "zh-Hans" else "萬"
        return f"{n / 10_000:g} {unit}"
    return f"{n / 1_000_000:g}M" if n >= 1_000_000 else f"{n / 1_000:g}k"


def ticket_money(n: float) -> str:
    return t("verify.ticket_money", amount=ticket_label(n))


# --------------------------------------------------------------------------- bars


@dataclass
class Scale:
    """Value-to-cell mapping shared by every bar in one statement, zero on a cell boundary."""

    zero: int
    k: float
    width: int

    @classmethod
    def fit(cls, values: Iterable[float], width: int) -> Scale:
        vals = list(values)
        lo, hi = min(0.0, *vals), max(0.0, *vals)
        span = (hi - lo) or 1.0
        zero = round(-lo / span * width)
        k_right = (width - zero) / hi if hi > 0 else math.inf
        k_left = zero / -lo if lo < 0 else math.inf
        k = min(k_right, k_left)
        return cls(zero, k if math.isfinite(k) else width, width)

    def x(self, v: float) -> float:
        return self.zero + v * self.k


EIGHTHS = "▏▎▍▌▋▊▉█"


def bar(scale: Scale, a: float, b: float, *, line: bool = False) -> str:
    """Cells covering a..b: right ends to an eighth of a cell, left ends to a half."""
    x0, x1 = sorted((scale.x(a), scale.x(b)))
    full, left_part, right_part = ("━", "╸", "╺") if line else ("█", "", "▐")
    cells: list[str] = []
    for i in range(scale.width):
        lo, hi = max(x0, i), min(x1, i + 1)
        cover = hi - lo
        if cover <= 1e-9:
            cells.append(" ")
        elif cover >= 0.94:
            cells.append(full)
        elif lo <= i + 1e-9:
            if line:
                cells.append(left_part if cover >= 0.35 else " ")
            else:
                cells.append(EIGHTHS[max(0, min(7, round(cover * 8) - 1))])
        elif hi >= i + 1 - 1e-9:
            cells.append(right_part if cover >= 0.3 else " ")
        else:
            cells.append(left_part if line else EIGHTHS[0])
    return "".join(cells).rstrip()


# --------------------------------------------------------------------------- text helpers


def _pad(text: str, cells: int) -> str:
    return text + " " * max(0, cells - cell_len(text))


def _rpad(text: str, cells: int) -> str:
    return " " * max(0, cells - cell_len(text)) + text


def _clip(text: str, cells: int) -> str:
    if cell_len(text) <= cells:
        return text
    out = ""
    for ch in text:
        if cell_len(out + ch) > cells - 1:
            break
        out += ch
    return out + "…"


_NO_START = set("，。、；：！？）」』》,.;:!?)%")
_NO_END = set("（「『《(")


def _units(s: str) -> list[tuple[int, int]]:
    """Spans that must stay on one line: a Latin word, one Chinese character, a run of spaces;
    closing punctuation stays with what it closes and opening punctuation with what it opens."""
    out: list[tuple[int, int]] = []
    i, n = 0, len(s)
    while i < n:
        j = i + 1
        if s[i].isspace():
            while j < n and s[j].isspace():
                j += 1
        elif s[i] in _NO_END:
            j = min(n, j + 1)
        elif cell_len(s[i]) == 1:
            while j < n and not s[j].isspace() and cell_len(s[j]) == 1 and s[j] not in _NO_END:
                j += 1
        while j < n and s[j] in _NO_START:
            j += 1
        out.append((i, j))
        i = j
    return out


def wrap(text: Text, width: int) -> Text:
    """Line-break mixed Chinese and Latin text; Rich only breaks at spaces."""
    plain = text.plain
    if cell_len(plain) <= width:
        return text
    starts: list[int] = []
    col = 0
    units = _units(plain)
    for a, b in units:
        seg = plain[a:b]
        w = cell_len(seg)
        if seg.isspace():
            col += w
        elif col and col + w > width:
            starts.append(a)
            col = w
        else:
            col += w
    # No one- or two-character last line: pull a unit down with it.
    if starts and cell_len(plain[starts[-1]:]) <= 4:
        earlier = [a for a, b in units if a < starts[-1] and not plain[a:b].isspace()]
        if len(earlier) > 1 and earlier[-1] > (starts[-2] if len(starts) > 1 else 0):
            starts[-1] = earlier[-1]
    lines = text.divide(starts)
    for line in lines:
        line.rstrip()
    return Text("\n").join(lines)


def _stock(r: SymbolVerdict) -> tuple[str, str]:
    code = r.symbol.split(".", 1)[1]
    return (r.name or code, code if r.name else "")


def _strategy_line(v: Verdict) -> str:
    if v.name:
        return v.name
    if v.strategy == "formula":
        if v.title and v.title != "Formula":
            return v.title
        body = [ln.strip() for ln in (v.formula or "").strip().splitlines() if ln.strip()]
        return "  ".join(body)
    return strategy_name(v)


def strategy_name(v: Verdict) -> str:
    """A built-in's name in the reader's language, with only the parameters the user set."""
    key = f"strategy.{v.strategy}"
    name = t(key)
    name = v.title if name == key else name
    if v.params_given:
        name += "  " + " ".join(f"{k}={g:g}" if isinstance(g, (int, float)) else f"{k}={g}"
                                for k, g in v.params_given.items())
    return name


def _plan_short(v: Verdict) -> str:
    return t(f"verify.plan.short.{v.plan}" if v.plan in ("futu", "statutory") else "verify.plan.short.custom")


def _plan_full(v: Verdict) -> str:
    if v.plan in ("futu", "statutory"):
        return t(f"verify.plan.{v.plan}")
    b = v.broker
    return t(
        "verify.plan.custom",
        rate=f"{b['commission_rate'] * 100:g}%",
        min=money(b["commission_min"], v.currency),
        platform=money(b["platform_fee"], v.currency),
    )


def _source(rows: list[SymbolVerdict]) -> str:
    out = []
    for n in sorted({r.source for r in rows}):
        key = f"verify.src.{n}"
        out.append(t(key) if t(key) != key else n)
    return "；".join(out) if is_zh() else "; ".join(out)


# --------------------------------------------------------------------------- blocks


def _meta(v: Verdict) -> list[str]:
    meta = [f"{v.start} → {v.end}"]
    if v.pooled is not None:
        meta.append(t("universe.per_year"))
    meta += [ticket_money(v.ticket), _plan_short(v), t("verify.slip", ticks=f"{v.slippage_ticks:g}")]
    if v.hold_bars:
        meta.append(t("verify.hold_bars", n=v.hold_bars))
    return meta


def _header(v: Verdict, width: int) -> list[Text]:
    lines: list[Text] = []
    if v.pooled is not None:
        lines.append(Text(t(f"universe.{v.pooled.universe}"), style="bold"))
        lines.append(Text(_clip(_strategy_line(v), width)))
    elif len(v.symbols) == 1:
        name, code = _stock(v.symbols[0])
        head = Text(name, style="bold")
        if code:
            head.append(" " + code)
        lines.append(head)
        lines.append(Text(_clip(_strategy_line(v), width)))
    else:
        lines.append(Text(_clip(_strategy_line(v), width), style="bold"))
        lines.append(Text(t("verify.n_stocks", n=len(v.symbols))))
    row = ""
    for part in _meta(v):
        joined = f"{row} · {part}" if row else part
        if row and cell_len(joined) > width:
            lines.append(Text(row, style=GREY))
            joined = part
        row = joined
    lines.append(Text(row, style=GREY))
    return lines


def _label_width(labels: Iterable[str]) -> int:
    return max(cell_len(x) for x in labels) + 2


def statement(r: SymbolVerdict | Pooled, width: int) -> list[Text]:
    """Before costs, each cost taken in turn, after costs, and holding, on one scale."""
    c = r.costs
    steps = [
        ("verify.c.stamp", c.stamp_duty, VERMILION),
        ("verify.c.other", c.statutory - c.stamp_duty, ""),
        ("verify.c.broker", c.broker, ""),
        ("verify.c.slippage", c.slippage, ""),
    ]
    labels = [t("verify.gross"), t("verify.net"), t("verify.hold")] + ["  " + t(k) for k, _, _ in steps]
    lw = _label_width(labels)
    bw = max(16, width - lw - VALUE_W - 2)
    levels = [r.gross]
    for _, x, _ in steps:
        levels.append(levels[-1] - x)
    scale = Scale.fit([*levels, r.net, r.hold], bw)

    def row(label: str, value: str, bar_text: str, label_style: str, value_style: str, bar_style: str) -> Text:
        line = Text(_pad(label, lw), style=label_style)
        line.append(_rpad(value, VALUE_W), style=value_style)
        line.append("  ")
        line.append(bar_text, style=bar_style)
        return line

    out = [row(t("verify.gross"), pct(r.gross), bar(scale, 0, r.gross), "", "", GREY)]
    level = r.gross
    for key, x, colour in steps:
        out.append(row("  " + t(key), taken(x), bar(scale, level - x, level), colour or GREY, colour or GREY,
                       colour or GREY))
        level -= x
    out.append(row(t("verify.net"), pct(r.net), bar(scale, 0, r.net), "bold", "bold", "bold"))
    out.append(row(t("verify.hold"), pct(r.hold), bar(scale, 0, r.hold, line=True), "", "", GREY))
    return out


def judgment(v: Verdict) -> str:
    if v.pooled is not None:
        p = v.pooled
        return judge(p.gross, p.net, p.hold) if p.trades_per_year > 0 else t("verify.j.no_trades")
    if len(v.symbols) > 1:
        s = v.summary()
        return t("verify.j.multi", n=s["n"], pos=s["positive"], beat=s["beat_hold"])
    return symbol_judgment(v.symbols[0])


def symbol_judgment(r: SymbolVerdict) -> str:
    if r.trades == 0 and not r.open_at_end:
        return t("verify.j.no_trades")
    fragile = r.top_removed if r.without_top is not None and r.without_top < r.hold else None
    return judge(r.gross, r.net, r.hold, fragile=fragile)


def judge(gross: float, net: float, hold: float, *, fragile: int | None = None) -> str:
    """The one sentence a statement leads with; the same rules for a backtest and a live run."""
    if gross <= 0:
        return t("verify.j.gross_loss_less" if net > hold else "verify.j.gross_loss")
    if net <= 0:
        return t("verify.j.cost_loss_less" if net > hold else "verify.j.cost_loss")
    share = (gross - net) / gross
    if net < hold:
        if share >= 0.2:
            return t("verify.j.under_hold", share=f"{share * 100:.0f}%")
        return t("verify.j.under_hold_small")
    if fragile is not None:
        return t("verify.j.fragile", k=fragile)
    return t("verify.j.beat_hold")


def _facts(rows: list[tuple[str, Text]], width: int) -> list[RenderableType]:
    """Label and value rows; a long value wraps under itself, not under the label."""
    if not rows:
        return []
    lw = max(cell_len(label) for label, _ in rows)
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style=GREY, no_wrap=True)
    grid.add_column()
    for label, value in rows:
        grid.add_row(label, wrap(value, max(12, width - lw - 2)))
    return [grid]


def evidence_rows(r: SymbolVerdict) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    if r.trades and r.edge_per_trade is not None and r.cost_per_trade is not None:
        rows.append((
            t("verify.e.trips", n=r.trades),
            t("verify.e.trips_v", edge=f"{r.edge_per_trade * 100:.2f}%", cost=f"{r.cost_per_trade * 100:.2f}%"),
        ))
    if r.without_top is not None and r.trades > 1:
        rows.append((t("verify.e.without", k=r.top_removed), pct(r.without_top)))
    if r.by_year and r.trades:
        rows.append((t("verify.e.years"), t("verify.e.years_v", a=r.years_beat_hold, b=len(r.by_year))))
    if r.trades:
        rows.append((t("verify.e.drawdown"), t("verify.e.drawdown_v", s=pct(r.max_drawdown), h=pct(r.hold_max_drawdown))))
    return rows


def basis(r: SymbolVerdict | Pooled) -> str | None:
    """What one round trip makes before costs and pays in costs: the reason under the judgment."""
    if r.edge_per_trade is None or r.cost_per_trade is None:
        return None
    gross = f"{r.edge_per_trade * 100:+.2f}%".replace("-", "\u2212")
    return t("verify.basis", gross=gross, cost=f"{r.cost_per_trade * 100:.2f}%")


def chart_titles(r: SymbolVerdict) -> dict[str, str | None]:
    """Each chart's title is what it shows."""
    if not r.trades:
        return {"curves": None, "years": None}
    return {
        "curves": t("verify.t.curves", s=pct(r.max_drawdown), h=pct(r.hold_max_drawdown)),
        "years": t("verify.t.years", a=r.years_beat_hold, b=len(r.by_year)) if r.by_year else None,
    }


def pooled_lines(p: Pooled) -> list[str]:
    """The universe's scope, the per-trip reason, and how many stocks came out ahead."""
    out = [t("universe.scope", stocks=p.stocks, years=f"{p.stock_years:,.0f}", trips=f"{p.trades_per_year:.1f}")]
    if (b := basis(p)) is not None:
        out.append(b)
    out.append(t("universe.beat", beat=p.beat_hold, n=p.stocks))
    return out


def evidence(r: SymbolVerdict, width: int) -> list[RenderableType]:
    return _facts([(label, Text(value)) for label, value in evidence_rows(r)], width)


def caution_lines(v: Verdict, r: SymbolVerdict | None) -> list[tuple[str, bool]]:
    """Each caution and whether it is the one that voids the result."""
    out: list[tuple[str, bool]] = []
    if v.lookahead_ok is False:
        out.append((t("verify.e.lookahead_bad", detail=v.lookahead_detail or ""), True))
    if v.variants_tried >= 3:
        out.append((t("verify.e.variants", n=v.variants_tried), False))
    if r is not None and r.ticket_share_of_turnover is not None and r.ticket_share_of_turnover > 0.01:
        out.append((t("verify.e.capacity", share=f"{r.ticket_share_of_turnover * 100:.1f}%"), False))
    out += [(w, False) for w in v.warnings]
    return out


def cautions(v: Verdict, r: SymbolVerdict | None) -> list[Text]:
    return [Text(text, style="bold" if strong else "") for text, strong in caution_lines(v, r)]


def stocks(v: Verdict, width: int) -> list[Text]:
    rows = sorted(v.symbols, key=lambda r: r.net, reverse=True)
    names = [" ".join(x for x in _stock(r) if x) for r in rows]
    median = t("verify.k.median")
    nw = max(cell_len(x) for x in [*names, median]) + 2
    heads = [t("verify.gross"), t("verify.net"), t("verify.hold")]
    cw = max(VALUE_W, *(cell_len(h) + 2 for h in heads))
    bw = max(10, width - nw - 3 * cw - 2)
    scale = Scale.fit([x for r in rows for x in (r.gross, r.net)], bw)

    head = Text(" " * nw, style=GREY)
    for h in heads:
        head.append(_rpad(h, cw), style=GREY)
    out = [head]
    for name, r in zip(names, rows, strict=True):
        line = Text(_pad(name, nw))
        line.append(_rpad(pct(r.gross), cw))
        line.append(_rpad(pct(r.net), cw), style="bold")
        line.append(_rpad(pct(r.hold), cw))
        line.append("  ")
        g, n = bar(scale, 0, r.gross), bar(scale, 0, r.net)
        for i in range(max(len(g), len(n))):
            ch_n = n[i] if i < len(n) else " "
            ch_g = g[i] if i < len(g) else " "
            if ch_n != " ":
                line.append(ch_n, style="bold")
            else:
                line.append(ch_g, style=GREY)
        out.append(line)
    s = v.summary()
    foot = Text(_pad(median, nw), style=GREY)
    for x in (s["median_gross"], s["median_net"], s["median_hold"]):
        foot.append(_rpad(pct(x), cw), style=GREY)
    out.append(foot)
    return out


def details(v: Verdict, r: SymbolVerdict | None, width: int) -> list[RenderableType]:
    out: list[RenderableType] = []
    years = v.pooled.by_year if v.pooled is not None else (r.by_year if r is not None else [])
    if years:
        out.append(Text(t("verify.d.years"), style="bold"))
        head = Text(_pad("", 8), style=GREY)
        head.append(_rpad(t("verify.y.strategy"), 10), style=GREY)
        head.append(_rpad(t("verify.hold"), 12), style=GREY)
        out.append(head)
        for y in years:
            partial = r is not None and _partial_year(r, y.year)
            line = Text(_pad(str(y.year), 8), style=GREY)
            line.append(_rpad(pct(y.strategy), 10), style="bold" if y.strategy > y.hold else "")
            line.append(_rpad(pct(y.hold), 12))
            if partial:
                line.append("  " + t("verify.y.partial"), style=GREY)
            out.append(line)
        out.append(Text())
    if r is not None and r.ticket_curve:
        out.append(Text(t("verify.d.tickets"), style="bold"))
        short, never = set(r.ticket_short), set(r.ticket_never)
        line = Text()
        for i, (k, x) in enumerate(r.ticket_curve.items()):
            if i:
                line.append("   ")
            mine = math.isclose(float(k), v.ticket)
            line.append(ticket_label(float(k)) + " ", style=GREY)
            if k in never:
                line.append(t("verify.tk.none"), style=GREY)
            else:
                line.append(pct(x) + ("*" if k in short else ""), style="bold" if mine else "")
        out.append(line)
        if short - never:
            out.append(Text(t("verify.tk.short"), style=GREY))
        out.append(Text())
    return out + _facts([(label, Text(value)) for label, value in detail_rows(v, r)], width)


def detail_rows(v: Verdict, r: SymbolVerdict | None) -> list[tuple[str, str]]:
    rows = [(t("verify.d.plan"), _plan_full(v)), (t("verify.d.stamp"), t("verify.d.stamp_v"))]
    if r is not None:
        if r.lot_size > 1:
            rows.append((t("verify.d.lot"), t("verify.d.lot_v", n=r.lot_size, value=money(r.lot_size * r.last_close, v.currency))))
        rows.append((t("verify.d.exposure"), pct(r.exposure, sign=False)))
        if r.ticket_share_of_turnover is not None:
            rows.append((t("verify.d.capacity"), f"{r.ticket_share_of_turnover * 100:.3g}%"))
    if v.market is not None:
        if v.pooled is not None:
            rows.append((t("verify.d.market_year"), pct(v.market["hold_per_year"])))
        else:
            rows.append((t("verify.d.market"), pct(v.market["hold"])))
    if v.lookahead_ok:
        rows.append((t("verify.d.lookahead"), t("verify.d.lookahead_ok")))
    rows.append((t("verify.d.variants"), t("verify.d.variants_v", n=v.variants_tried)))
    return rows


def present(v: Verdict) -> dict[str, Any]:
    """Every word the statement shows, in the current language, for a page that draws it."""
    from futu_algo.verify.share import hero

    stocks = []
    for r in v.symbols:
        name, code = _stock(r)
        figure, caption = hero(r)
        stocks.append({
            "symbol": r.symbol,
            "name": name,
            "code": code,
            "judgment": symbol_judgment(r),
            "hero": {"figure": figure, "caption": caption},
            "trips": t("share.trips", n=r.trades),
            "basis": basis(r),
            "titles": chart_titles(r),
            "cautions": caution_lines(v, r),
            "details": detail_rows(v, r),
            "partial_years": [y.year for y in r.by_year if _partial_year(r, y.year)],
        })
    meta = _meta(v)
    pooled = None
    if v.pooled is not None:
        p = v.pooled
        pooled = {
            "universe": t(f"universe.{p.universe}"),
            "lines": pooled_lines(p),
            "rule": t("universe.rule"),
            "years_title": t("verify.t.years", a=sum(y.strategy > y.hold for y in p.by_year), b=len(p.by_year)),
        }
    return {
        "pooled": pooled,
        "labels": chart_labels(),
        "strategy": _strategy_line(v),
        "formula": v.formula,
        "meta": meta,
        "judgment": judgment(v),
        "cautions": caution_lines(v, None),
        "source": t("verify.foot", source=_source(v.symbols)),
        "fills": t("verify.fills"),
        "stocks": stocks,
    }


def chart_labels() -> dict[str, str]:
    """The waterfall's column names, short enough for a column, as on the share image."""
    return {
        "gross": t("share.gross"), "stamp": t("share.c.stamp"), "other": t("share.c.exchange"),
        "broker": t("share.c.broker"), "slippage": t("share.c.slippage"), "net": t("share.net"),
        "hold": t("share.hold"),
    }


def _partial_year(r: SymbolVerdict, year: int) -> bool:
    first, last = date.fromisoformat(r.first_day), date.fromisoformat(r.last_day)
    return (year == first.year and (first.month, first.day) > (1, 10)) or (
        year == last.year and (last.month, last.day) < (12, 20)
    )


def render(v: Verdict, console: Console | None = None, *, detail: bool = False) -> None:
    console = console or Console(highlight=False)
    width = min(console.width - 2, WIDTH)
    pooled = v.pooled
    one = v.symbols[0] if len(v.symbols) == 1 and pooled is None else None
    blocks: list[list[RenderableType]] = [list(_header(v, width))]
    if pooled is not None:
        blocks.append(list(statement(pooled, width)))
        blocks.append([Text(judgment(v), style="bold"), *[Text(x) for x in pooled_lines(pooled)]])
        if notes := cautions(v, None):
            blocks.append(list(notes))
    else:
        blocks.append(list(statement(one, width) if one is not None else stocks(v, width)))
        blocks.append([Text(judgment(v), style="bold"), *cautions(v, one)])
        if one is not None and (facts := evidence(one, width)):
            blocks.append(facts)
    if detail:
        blocks.append(details(v, one, width))
    foot: list[RenderableType] = [Text(t("verify.foot", source=_source(v.symbols)), style=GREY)]
    if pooled is not None:
        foot.append(Text(t("universe.rule"), style=GREY))
    foot += [Text(t("verify.fills"), style=GREY), Text(t("verify.hints"), style=GREY)]
    blocks.append(foot)
    console.print()
    for i, block in enumerate(blocks):
        if i:
            console.print()
        for line in block:
            if isinstance(line, Text):
                if not line.plain:
                    console.print()
                    continue
                line = wrap(line, width)
            console.print(Padding(line, (0, 0, 0, 2), expand=False), width=width + 2)
    console.print()
