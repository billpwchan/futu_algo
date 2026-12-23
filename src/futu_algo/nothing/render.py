"""The answer and the score, for a person at a terminal."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path

from rich.cells import cell_len
from rich.console import Console
from rich.text import Text

from futu_algo.i18n import is_zh, t
from futu_algo.nothing.book import LATER, ME, Answer, Idea, Score, Scored, later, total
from futu_algo.nothing.odds import Odds, group, since
from futu_algo.verify.card import GREY, WIDTH, _pad, _rpad, money, wrap

SHOWN = 3


def _signed(x: float, ccy: str) -> str:
    return ("−" if round(x) < 0 else "+" if round(x) > 0 else "") + money(abs(x), ccy)


def _amount(x: float, ccy: str) -> str:
    """Small money to the cent, the rest without."""
    return money(x, ccy) if x >= 1000 else money(0, ccy)[:-1] + f"{x:,.2f}"


def _pct(x: float) -> str:
    """Whole percent, a half rounded up as the page does it."""
    return f"{math.floor(round(x * 100, 6) + 0.5)}%"


def _qty(x: float) -> str:
    return f"{x:,.0f}" if abs(x - round(x)) < 5e-5 else f"{x:,.4f}".rstrip("0")


def _price(x: float) -> str:
    return f"{x:,.2f}" if abs(x - round(x, 2)) < 5e-5 else f"{x:,.4f}".rstrip("0")


def _name(key: str, names: Mapping[str, str]) -> str:
    code = key.removesuffix(".HK")
    return f"{names[key]} {code}" if names.get(key) else code


def _home(path: Path) -> str:
    try:
        return f"~/{path.relative_to(Path.home())}"
    except ValueError:
        return str(path)


def _day(d: date) -> str:
    return f"{d.year} 年 {d.month} 月 {d.day} 日" if is_zh() else f"{d.day} {d:%b %Y}"


def _moves(o: Odds) -> str:
    """The bucket in words: rose 5 to 15%, fell more than 30%, moved less than 5%."""
    low, high = o.low, o.high
    if low is None:
        return t("nothing.fell_over", x=_pct(-(high or 0)))
    if high is None:
        return t("nothing.rose_over", x=_pct(low))
    if low < 0 < high:
        return t("nothing.flat", x=_pct(high))
    a, b = sorted((abs(low), abs(high)))
    return t("nothing.rose" if low > 0 else "nothing.fell", a=f"{a * 100:.0f}", b=_pct(b))


def answer(a: Answer, names: Mapping[str, str] | None = None, console: Console | None = None) -> None:
    out = console or Console(highlight=False)
    width = min(out.width, WIDTH)
    i, name = a.idea, _name(a.idea.key, names or {})
    say = lambda s: out.print(wrap(Text(s), width))  # noqa: E731
    out.print()
    out.print(Text(t("nothing.says"), style="bold"))
    out.print()
    side = "buy" if i.side > 0 else "sell"
    rows = [(t("nothing.you"), t(f"nothing.do_{side}", qty=_qty(i.qty), name=name, price=_price(i.price),
                                 value=_amount(i.value, i.ccy))),
            (t("nothing.name"), t(f"nothing.keep_{'short' if a.short else side}", qty=_qty(i.qty), name=name, value=_amount(i.value, i.ccy)))]
    label = max(cell_len(x) for x, _ in rows)
    for k, v in rows:
        out.print(Text(f"  {_pad(k, label)}   {v}"))
    out.print()
    if a.moved is not None:
        way = "same" if abs(a.moved) < 0.005 else "up" if a.moved > 0 else "down"
        said = t(f"nothing.moved_{way}", name=name, x=_pct(abs(a.moved)))
        if o := a.odds:
            market = "HK" if i.key.endswith(".HK") else "US"
            kind = group(market, i.key.removesuffix(".HK"))
            said += (" " if not is_zh() else "") + t(
                "nothing.odds", kind=t(f"nothing.kind.{kind}"), moved=_moves(o), cash=_pct(o.cash),
                index=_pct(o.index), fund=t(f"nothing.fund.{market}"), n=f"{o.cases:,}", year=since())
            say(said)
            say(t("nothing.spread", a=_pct(o.worst), b=_pct(o.best)))
        else:
            say(said)
    say(t("nothing.fee", fee=_amount(i.fee, i.ccy)))
    out.print()
    out.print(wrap(Text(t("nothing.written", n=a.number, book=_home(a.book)), style=GREY), width))


def _table(rows: Sequence[Sequence[str]], align: str) -> list[Text]:
    widths = [max(cell_len(x) for x in col) for col in zip(*rows, strict=True)]
    return [Text("  " + "   ".join((_rpad if a == "r" else _pad)(x, w) for x, w, a in zip(row, widths, align, strict=True)).rstrip(),
                 style=GREY if n == 0 else "") for n, row in enumerate(rows)]


def _line(i: Idea, name: str) -> str:
    return t("nothing.line_buy" if i.side > 0 else "nothing.line_sell", qty=_qty(i.qty), name=name, price=_price(i.price))


def score(s: Score, names: Mapping[str, str] | None = None, console: Console | None = None) -> None:
    out = console or Console(highlight=False)
    width = min(out.width, WIDTH)
    names = names or {}
    who = lambda x: t("nothing.me") if x == ME else x  # noqa: E731
    out.print()
    if s.rows:
        done = "_done" if all(r.idea.done for r in s.rows) else ""
        whole = round(s.total)
        way = "level" if whole == 0 else f"ideas{done}" if whole > 0 else "nothing"
        out.print(Text(t(f"nothing.ahead_{way}", x=money(abs(s.total), s.base)), style="bold"))
        pick = total([r.pick for r in s.rows])
        if pick is not None:
            out.print(Text(t(f"nothing.index_{'ideas' if round(pick) > 0 else 'index'}", x=money(abs(pick), s.base)), style="bold"))
            rest = pick - max(r.pick or 0 for r in s.rows)
            if len(s.rows) > 1 and round(pick) > 0:
                out.print(Text(t(f"nothing.rest_{'ahead' if rest > 0 else 'behind'}", x=money(abs(rest), s.base)), style="bold"))
        days = [r.idea.day for r in s.rows]
        out.print(wrap(Text(t(f"nothing.counted{done}", n=len(s.rows), a=_day(min(days)), end=_day(s.end),
                              right=sum(r.score > 0 for r in s.rows), beat=sum((r.pick or 0) > 0 for r in s.rows))), width))
        out.print()
        rows = [["", t(f"nothing.h_ideas{done}"), t("nothing.h_total"), t("nothing.h_pick"), t("nothing.h_dart")]]
        groups = [(who(k), v, s.darts.get(k)) for k, v in s.by().items()]
        groups += [("  " + t(f"nothing.{k}"), v, s.darts.get(f":{k}")) for k, v in s.sides().items()]
        rows += [[name, str(len(v)), _signed(math.fsum(r.score for r in v), s.base), _part([r.pick for r in v], s.base), _dart(dart)]
                 for name, v, dart in groups]
        for line in _table(rows, "lrrrr"):
            out.print(line)
        out.print()
        aged = [(name, later(v)) for name, v, _ in groups]
        if any(x for _, x in aged):
            head = [t(f"nothing.later{done}"), *(t("nothing.weeks", n=w) for w in LATER)]
            for line in _table([head, *([name, *(_points(x.get(w)) for w in LATER)] for name, x in aged)], "lrrrr"):
                out.print(line)
            out.print()
        out.print(wrap(Text(t("nothing.parts"), style=GREY), width))
        ranked = sorted(s.rows, key=lambda r: r.score)
        worst = [r for r in ranked[:SHOWN] if r.score < 0]
        best = [r for r in ranked[::-1][:SHOWN] if r.score > 0]
        for title, found in (("nothing.worst", worst), ("nothing.best", best)):
            if found:
                out.print()
                for line in _table([[t(title), "", "", ""], *(_row(r, names, who(r.idea.by), s.base) for r in found)], "lllr"):
                    out.print(line)
        out.print()
        out.print(wrap(Text(t(f"nothing.how{done}"), style=GREY), width))
    if s.waiting:
        out.print(wrap(Text(t("nothing.waiting" if s.waiting > 1 else "nothing.waiting_one", n=s.waiting)), width))
    if s.edited:
        out.print(wrap(Text(t("nothing.edited", lines=", ".join(map(str, s.edited)))), width))
    if s.stale:
        out.print(wrap(Text(t("nothing.stale", names=", ".join(_name(k, names) for k in s.stale), end=_day(s.end)), style=GREY), width))
    if s.jumped:
        out.print(wrap(Text(t("nothing.jumped", names=", ".join(_name(k, names) for k in s.jumped))), width))
    if s.unpriced:
        out.print(wrap(Text(t("nothing.unpriced", names=", ".join(_name(k, names) for k in s.unpriced)), style=GREY), width))


def _part(parts: Sequence[float | None], base: str) -> str:
    x = total(parts)
    return "–" if x is None else _signed(x, base)


def _points(found: tuple[int, float] | None) -> str:
    if found is None:
        return "–"
    x = round(found[1] * 100, 1)
    return f"{'+' if x > 0 else '−' if x < 0 else ''}{abs(x):.1f}%"


def _dart(share: float | None) -> str:
    return t("nothing.early") if share is None else t("nothing.dart", n=math.floor(share * 100 + 0.5))


def _row(r: Scored, names: Mapping[str, str], who: str, base: str) -> list[str]:
    return [r.idea.day.isoformat(), who, _line(r.idea, _name(r.idea.key, names)), _signed(r.score, base)]
