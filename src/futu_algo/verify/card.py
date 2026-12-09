"""The verdict as a terminal card.

No red or green: Hong Kong and mainland readers use them in opposite senses, so signs carry
direction and weight carries emphasis.
"""

from __future__ import annotations

import math
from datetime import date

from rich.console import Console, Group, RenderableType
from rich.padding import Padding
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

from futu_algo.i18n import current, is_zh, t
from futu_algo.verify.engine import SymbolVerdict, Verdict

MUTED = "grey50"
RULE = "grey30"


def pct(x: float | None, *, sign: bool = True) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    digits = 0 if abs(x) >= 1 else 1
    s = f"{x * 100:+.{digits}f}%" if sign else f"{x * 100:.{digits}f}%"
    return s.replace("-", "−")


def small_pct(x: float) -> str:
    return f"{x * 100:.2f}%" if abs(x) < 0.01 else f"{x * 100:.1f}%"


def outcome(x: float) -> str:
    """"made 12%" / "lost 12%" in the reader's language."""
    return t("verify.w.gain" if x >= 0 else "verify.w.loss", x=pct(abs(x), sign=False))


def money(x: float, currency: str) -> str:
    symbol = {"HKD": "HK$", "USD": "US$"}.get(currency, currency + " ")
    return f"{symbol}{x:,.0f}"


def ticket_label(n: float) -> str:
    if is_zh():
        return f"{n / 10_000:g}万" if current() == "zh-Hans" else f"{n / 10_000:g}萬"
    return f"{n / 1_000_000:g}M" if n >= 1_000_000 else f"{n / 1_000:g}k"


def _title(v: Verdict) -> str:
    if v.strategy == "formula":
        if v.title and v.title != "Formula":
            return v.title
        params = ", ".join(f"{k}={g:g}" for k, g in v.params.items()) if v.params else ""
        return t("strategy.formula") + (f" ({params})" if params else "")
    key = f"strategy.{v.strategy}"
    name = t(key)
    return v.title if name == key else name


def _stock(r: SymbolVerdict) -> str:
    code = r.symbol.split(".", 1)[1]
    return f"{r.name} {code}" if r.name else code


def _plan(v: Verdict) -> str:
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
    names = sorted({r.source for r in rows})
    return "; ".join(t(f"verify.src.{n}") if t(f"verify.src.{n}") != f"verify.src.{n}" else n for n in names)


def _header(v: Verdict) -> Group:
    lines: list[Text] = []
    head = Text(_title(v), style="bold")
    if len(v.symbols) == 1:
        head.append("  ·  " + _stock(v.symbols[0]), style="bold")
    lines.append(head)
    meta = f"{v.start} → {v.end}  ·  {t('verify.ticket', ticket=money(v.ticket, v.currency))}"
    if len(v.symbols) == 1 and v.symbols[0].lot_size > 1:
        r = v.symbols[0]
        meta += "  ·  " + t("verify.lot", n=r.lot_size, value=money(r.lot_size * r.last_close, v.currency))
    if v.hold_bars:
        meta += "  ·  " + t("verify.hold_bars", n=v.hold_bars)
    lines.append(Text(meta, style=MUTED))
    lines.append(Text(_plan(v), style=MUTED))
    if v.formula:
        body = [ln.strip() for ln in v.formula.strip().splitlines() if ln.strip()]
        shown = body[:4] + (["…"] if len(body) > 4 else [])
        for ln in shown:
            lines.append(Text("  " + ln, style=MUTED))
    return Group(*lines)


def _numbers(v: Verdict) -> Table:
    table = Table.grid(padding=(0, 3))
    table.add_column(style=MUTED)
    table.add_column(justify="right")
    table.add_column(style=MUTED)
    if len(v.symbols) == 1:
        r = v.symbols[0]
        gross, net, hold = r.gross, r.net, r.hold
    else:
        s = v.summary()
        gross, net, hold = s["median_gross"], s["median_net"], s["median_hold"]
    market = ""
    if v.market is not None:
        market = f"{t('verify.market')} {pct(v.market['hold'])}"
    table.add_row(t("verify.gross"), Text(pct(gross)), "")
    table.add_row(t("verify.net"), Text(pct(net), style="bold"), "")
    table.add_row(t("verify.hold"), Text(pct(hold)), market)
    return table


def verdict_text(v: Verdict) -> str:
    if len(v.symbols) > 1:
        s = v.summary()
        return t(
            "verify.v.multi", n=s["n"], beat=s["beat_hold"], pos=s["positive"],
            net=pct(s["median_net"]), hold=pct(s["median_hold"]),
        )
    r = v.symbols[0]
    if r.trades == 0 and not r.open_at_end:
        return t("verify.v.no_trades")
    parts: list[str] = []
    if r.gross <= 0:
        parts.append(t("verify.v.gross_loss", gross=pct(-r.gross, sign=False)))
        return " ".join(parts)
    if r.net <= 0:
        parts.append(t("verify.v.cost_loss", gross=pct(r.gross, sign=False), net=pct(-r.net, sign=False)))
        return " ".join(parts)
    if r.net < r.hold:
        parts.append(t("verify.v.under_hold", net=outcome(r.net), hold=outcome(r.hold)))
    else:
        parts.append(t("verify.v.beat_hold", net=outcome(r.net), hold=outcome(r.hold)))
    share = r.cost_share_of_gross
    if share is not None and share >= 0.2:
        parts.append(t("verify.v.cost_share", share=f"{share * 100:.0f}%"))
    if r.net >= r.hold and r.without_top is not None and r.without_top < r.hold:
        parts.append(t("verify.v.fragile", k=r.top_removed, without=pct(r.without_top)))
    sep = "" if is_zh() else " "
    return sep.join(parts)


def _costs(v: Verdict, r: SymbolVerdict) -> Table:
    c = r.costs
    rows = [
        (t("verify.c.stamp"), c.stamp_duty),
        (t("verify.c.other"), c.statutory - c.stamp_duty),
        (t("verify.c.broker"), c.broker),
        (t("verify.c.slippage", ticks=f"{v.slippage_ticks:g}"), c.slippage),
    ]
    biggest = max((x for _, x in rows), default=0.0) or 1.0
    table = Table.grid(padding=(0, 2))
    table.add_column()
    table.add_column(justify="right")
    table.add_column()
    for label, x in rows:
        bar = "█" * max(0, round(18 * x / biggest)) if x > 0 else ""
        table.add_row(label, small_pct(x), Text(bar, style=MUTED))
    per_year = c.total / r.years if r.years > 0 else 0.0
    table.add_row(
        Text(t("verify.c.total"), style="bold"),
        Text(small_pct(c.total), style="bold"),
        Text(t("verify.c.per_year", pct=small_pct(per_year)), style=MUTED),
    )
    return table


def _trades(r: SymbolVerdict, currency: str) -> Group:
    lines = [
        Text(
            t(
                "verify.t.count", n=r.trades, per_year=f"{r.trades_per_year:.1f}",
                exposure=pct(r.exposure, sign=False),
            )
        )
    ]
    if r.edge_per_trade is not None and r.cost_per_trade is not None:
        unit = 100
        kept = r.edge_per_trade - r.cost_per_trade
        line = Text(t("verify.t.per100", unit=money(unit, currency)) + "  ", style=MUTED)
        for key, x, style in (
            ("verify.t.edge", r.edge_per_trade, ""),
            ("verify.t.cost", r.cost_per_trade, ""),
            ("verify.t.kept", kept, "bold"),
        ):
            line.append(t(key) + " ", style=MUTED)
            line.append(f"{x * unit:+.2f}".replace("-", "−") if key != "verify.t.cost" else f"{x * unit:.2f}", style=style)
            line.append("   ")
        lines.append(line)
    return Group(*lines)


def _tickets(v: Verdict, curve: dict[str, float], short: set[str], never: set[str]) -> Group:
    table = Table.grid(padding=(0, 3))
    keys = list(curve)
    for _ in keys:
        table.add_column(justify="right")
    heads, vals = [], []
    for k in keys:
        mine = math.isclose(float(k), v.ticket)
        heads.append(Text(ticket_label(float(k)), style="bold" if mine else MUTED))
        if k in never:
            vals.append(Text(t("verify.tk.none"), style=MUTED))
        else:
            vals.append(Text(pct(curve[k]) + ("*" if k in short else ""), style="bold" if mine else ""))
    table.add_row(*heads)
    table.add_row(*vals)
    parts: list[Table | Text] = [table]
    if short - never:
        parts.append(Text(t("verify.tk.short"), style=MUTED))
    return Group(*parts)


def _years(r: SymbolVerdict) -> Table:
    table = Table.grid(padding=(0, 3))
    table.add_column(style=MUTED)
    table.add_column(justify="right")
    table.add_column(justify="right")
    table.add_column(style=MUTED)
    table.add_row("", Text(t("verify.y.strategy"), style=MUTED), Text(t("verify.hold"), style=MUTED), "")
    first, last = date.fromisoformat(r.first_day), date.fromisoformat(r.last_day)
    for y in r.by_year:
        partial = (y.year == first.year and (first.month, first.day) > (1, 10)) or (
            y.year == last.year and (last.month, last.day) < (12, 20)
        )
        mark = t("verify.y.beat") if y.strategy > y.hold else ""
        note = t("verify.y.partial") if partial else ""
        strat = Text(pct(y.strategy), style="bold" if y.strategy > y.hold else "")
        table.add_row(str(y.year), strat, pct(y.hold), "  ".join(x for x in (mark, note) if x))
    return table


def _robust(v: Verdict, r: SymbolVerdict | None) -> Table:
    table = Table.grid(padding=(0, 3))
    table.add_column(style=MUTED)
    table.add_column()
    if r is not None:
        if r.without_top is not None:
            table.add_row(t("verify.r.without_top", k=r.top_removed), pct(r.without_top))
        table.add_row(t("verify.r.years_beat"), f"{r.years_beat_hold}/{len(r.by_year)}")
        table.add_row(
            t("verify.r.drawdown"),
            t("verify.r.drawdown_v", s=pct(r.max_drawdown), h=pct(r.hold_max_drawdown)),
        )
        if r.ticket_share_of_turnover is not None:
            share = r.ticket_share_of_turnover
            text = Text(f"{share * 100:.3g}%")
            if share > 0.01:
                text.append("  " + t("verify.r.capacity_warn"), style="bold")
            table.add_row(t("verify.r.capacity"), text)
    if v.lookahead_ok is not None:
        look = (
            Text(t("verify.r.lookahead_ok"))
            if v.lookahead_ok
            else Text(t("verify.r.lookahead_bad", detail=v.lookahead_detail or ""), style="bold")
        )
        table.add_row(t("verify.r.lookahead"), look)
    tried = Text(t("verify.r.variants_v", n=v.variants_tried))
    if v.variants_tried > 1:
        tried.append("  " + t("verify.r.variants_warn"), style=MUTED)
    table.add_row(t("verify.r.variants"), tried)
    return table


def _stocks(v: Verdict) -> Table:
    table = Table(box=None, padding=(0, 2), show_edge=False, header_style=MUTED)
    table.add_column(t("verify.k.stock"))
    table.add_column(t("verify.gross"), justify="right")
    table.add_column(t("verify.net"), justify="right")
    table.add_column(t("verify.hold"), justify="right")
    table.add_column(t("verify.k.per_year"), justify="right")
    table.add_column(t("verify.k.costs"), justify="right")
    for r in sorted(v.symbols, key=lambda r: r.net - r.hold, reverse=True):
        table.add_row(
            _stock(r), pct(r.gross), Text(pct(r.net), style="bold" if r.net > r.hold else ""),
            pct(r.hold), f"{r.trades_per_year:.1f}", small_pct(r.costs.total),
        )
    return table


def _section(title: str) -> Rule:
    return Rule(Text(title, style=MUTED), align="left", style=RULE)


def render(v: Verdict, console: Console | None = None) -> None:
    console = console or Console(highlight=False)
    if console.width > 92:
        console.width = 92
    one = v.symbols[0] if len(v.symbols) == 1 else None
    blocks: list[RenderableType] = [
        Padding(_header(v), (1, 0, 0, 0)),
        Padding(_numbers(v), (1, 0, 1, 2)),
        Padding(Text(verdict_text(v), style="bold"), (0, 0, 1, 0)),
    ]
    if one is not None:
        blocks += [_section(t("verify.s.costs")), Padding(_costs(v, one), (0, 0, 1, 2))]
        blocks += [_section(t("verify.s.trades")), Padding(_trades(one, v.currency), (0, 0, 1, 2))]
        blocks += [
            _section(t("verify.s.tickets")),
            Padding(_tickets(v, one.ticket_curve, set(one.ticket_short), set(one.ticket_never)), (0, 0, 1, 2)),
        ]
        blocks += [_section(t("verify.s.years")), Padding(_years(one), (0, 0, 1, 2))]
    else:
        blocks += [_section(t("verify.s.stocks")), Padding(_stocks(v), (0, 0, 1, 0))]
        keys = list(v.symbols[0].ticket_curve)
        curve = {k: float(_median([r.ticket_curve[k] for r in v.symbols])) for k in keys}
        short = {k for r in v.symbols for k in r.ticket_short}
        never = {k for k in keys if all(k in r.ticket_never for r in v.symbols)}
        blocks += [_section(t("verify.s.tickets")), Padding(_tickets(v, curve, short, never), (0, 0, 1, 2))]
    blocks += [_section(t("verify.s.robust")), Padding(_robust(v, one), (0, 0, 1, 2))]
    tail: list[RenderableType] = [Text(t("verify.foot", source=_source(v.symbols)), style=MUTED)]
    tail += [Text("! " + w) for w in v.warnings]
    tail.append(Text(t("verify.more"), style=MUTED))
    blocks.append(Group(*tail))
    console.print(Group(*blocks))
    console.print()


def _median(xs: list[float]) -> float:
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2
