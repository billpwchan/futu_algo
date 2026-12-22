"""The review as a terminal statement, drawn with the verdict card's bars and rules."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Any

from rich.cells import cell_len
from rich.console import Console, RenderableType
from rich.padding import Padding
from rich.text import Text

from futu_algo.i18n import is_zh, t
from futu_algo.review.engine import HOLDS, INDEXES, Report
from futu_algo.verify.card import (
    GREY,
    VALUE_W,
    WIDTH,
    Scale,
    _clip,
    _facts,
    _label_width,
    _pad,
    _rpad,
    bar,
    money,
    pct,
    wrap,
)

PARTS = ("trips_won", "trips_lost", "kept", "sold", "fees")
SHOWN = 3
NAMED = 8  # stocks one warning spells out
# These change the headline number, so they are read with it.
ON_THE_TOTAL = ("unpriced", "stale", "after_table", "no_rate", "skipped", "dates", "price_left", "price_odd", "spin",
                "mismatch", "expired", "expired_blind", "amount", "repeats", "carried")
# A sentence for each trade, not one for all the stocks.
BY_TRADE = ("price_left", "price_odd")


# --------------------------------------------------------------------------- numbers


def signed(x: float) -> str:
    n = round(x)
    return f"{n:+,}".replace("-", "−") if n else "0"


def _price(x: float) -> str:
    return f"{x:,.2f}" if abs(x - round(x, 2)) < 5e-5 else f"{x:,.4f}".rstrip("0")


def _qty(x: float) -> str:
    return f"{x:,.0f}" if abs(x - round(x)) < 5e-5 else f"{x:,.4f}".rstrip("0")


def _listed(names: Sequence[str]) -> str:
    rest = "…" if len(names) > NAMED else ""
    return ("、" if is_zh() else ", ").join(names[:NAMED]) + rest


# --------------------------------------------------------------------------- blocks


class _Statement:
    def __init__(self, r: Report, width: int, names: dict[str, str]) -> None:
        self.r = r
        self.width = width
        self.names = {x["key"]: x["name"] for x in r.stocks if x["name"]} | {k: v for k, v in names.items() if v}

    def label(self, key: str) -> str:
        code = key.removesuffix(".HK")
        name = self.names.get(key)
        return f"{name} {code}" if name and name != code else code

    def money(self, x: float) -> str:
        return money(abs(x), self.r.base)

    def signed_money(self, x: float) -> str:
        return ("−" if round(x) < 0 else "+" if round(x) > 0 else "") + self.money(x)

    def table(self, rows: list[list[str]], align: str, *, head: bool = False, bold: int | None = None) -> list[Text]:
        """Rows in columns two cells apart. The first left-aligned column gives way when they do not
        fit: it holds the stock's name, and the code after it goes last."""
        widths = [max(cell_len(x) for x in col) for col in zip(*rows, strict=True)]
        flex = widths.index(max(w for w, a in zip(widths, align, strict=True) if a == "l"))
        widths[flex] = max(8, widths[flex] - max(0, sum(widths) + 2 * (len(widths) - 1) - self.width))
        out = []
        for i, row in enumerate(rows):
            line = Text()
            for j, (x, w, a) in enumerate(zip(row, widths, align, strict=True)):
                cell = _clip(x, w)
                style = GREY if head and i == 0 else "bold" if j == bold else ""
                line.append(("  " if j else "") + (_rpad(cell, w) if a == "r" else _pad(cell, w)), style=style)
            line.rstrip()
            out.append(line)
        return out

    # ------------------------------------------------------------------- what was read, and the answer

    def read(self) -> list[RenderableType]:
        r = self.r
        parts = (t(f"review.src.{r.source}"), f"{r.year}-01-01 → {r.end}", t("review.n_trades", n=r.counts["trades"]))
        return [Text(" · ".join(parts), style=GREY)]

    def headline(self) -> list[RenderableType]:
        r = self.r
        way = "same" if round(r.total) == 0 else "more" if r.total > 0 else "less"
        out: list[RenderableType] = [Text(t(f"review.head.{way}", year=r.year, x=self.money(r.total)), style="bold")]
        out.append(Text(t("review.right", a=r.right, n=r.counts["trades"])))
        if not r.complete:
            out.append(Text(t("review.head.so_far", end=r.end)))
        return out

    # ------------------------------------------------------------------- bars

    def _bars(self, rows: list[tuple[str, str, Callable[[Scale], str], str]], values: Iterable[float]) -> list[RenderableType]:
        lw = _label_width(label for label, *_ in rows)
        vw = max(VALUE_W, *(cell_len(value) for _, value, _, _ in rows))
        scale = Scale.fit(values, max(16, self.width - lw - vw - 2))
        out: list[RenderableType] = []
        for label, value, draw, style in rows:
            plain = "" if style == GREY else style
            line = Text(_pad(label, lw) + _rpad(value, vw) + "  ", style=plain)
            line.append(draw(scale), style=style)
            out.append(line)
        return out

    def parts(self) -> list[RenderableType]:
        r = self.r
        rows: list[tuple[str, str, Callable[[Scale], str], str]] = []
        levels = [0.0]
        for k in PARTS:
            a, b = levels[-1], levels[-1] + r.parts[k]
            levels.append(b)
            rows.append((t(f"review.p.{k}"), signed(r.parts[k]), lambda s, a=a, b=b: bar(s, a, b), GREY))  # type: ignore[misc]
        rows.append((t("review.p.total"), signed(r.total), lambda s: bar(s, 0, r.total), "bold"))
        return self._bars(rows, [*levels, r.total])

    def account(self) -> list[RenderableType]:
        a = self.r.account
        if a is None:
            return []
        if a["pct"] is None:
            return [Text(t("review.a.no_pct"))]
        shown: dict[str, float | None] = a["pct"]
        rows: list[tuple[str, str, Callable[[Scale], str], str]] = []
        for k, x in shown.items():
            mine = k == "you"
            rows.append((t(f"review.a.{k}"), pct(x),
                         lambda s, x=x, mine=mine: "" if x is None else bar(s, 0, x, line=not mine),  # type: ignore[misc]
                         "bold" if mine else GREY))
        return [Text(t("review.a.title"), style="bold"), *self._bars(rows, [x for x in shown.values() if x is not None])]

    # ------------------------------------------------------------------- trades

    def _trade(self, x: dict[str, Any], amount: float) -> list[str]:
        side = t("review.buy" if x["side"] > 0 else "review.sell")
        return [f"{x['day']:%m-%d}", side, self.label(x["key"]), _qty(x["qty"]), _price(x["price"]), pct(x["after"]),
                signed(amount)]

    def _trades(self, rows: list[tuple[dict[str, Any], float]], amount: str) -> list[Text]:
        head = ["", "", "", t("review.d.qty"), t("review.d.price"), t("review.d.after"), amount]
        return self.table([head, *(self._trade(x, v) for x, v in rows)], "lllrrrr", head=True, bold=6)

    def after_selling(self) -> list[RenderableType]:
        r, s = self.r, self.r.after_sell
        if not s["n"]:
            return []
        out: list[RenderableType] = [Text(t("review.s.title"), style="bold")]
        down = sum(x["later"] < 0 for x in s["rows"])
        if s["up"]:
            words = t("review.s.up", up=s["up"], n=s["n"], end=r.end, x=self.money(s["missed"]))
        else:
            words = t("review.s.none", n=s["n"], end=r.end)
        if down:
            words += ("" if is_zh() else " ") + t("review.s.down" if s["up"] else "review.s.all_down", n=down,
                                                  x=self.money(s["dodged"]))
        out.append(Text(words))
        top = [(r.trades[x["i"]], x["later"]) for x in s["rows"][:SHOWN] if x["later"] > 0]
        return [*out, *(self._trades(top, t("review.d.later")) if top else [])]

    def holding(self) -> list[RenderableType]:
        rows = [[t(f"review.h.{k}"), t("review.h.won_v", won=h["won"], n=h["trips"]), signed(h["pnl"])]
                for k, _ in HOLDS if (h := self.r.holds[k])["trips"]]
        if not rows:
            return []
        head = ["", t("review.h.won"), t("review.h.pnl")]
        return [Text(t("review.h.title"), style="bold"), *self.table([head, *rows], "lrr", head=True, bold=2)]

    def extremes(self) -> list[RenderableType]:
        ranked = sorted(((x, x["score"]) for x in self.r.trades), key=lambda p: -p[1])
        best = [p for p in ranked[:SHOWN] if p[1] > 0]
        worst = [p for p in ranked[:-SHOWN - 1:-1] if p[1] < 0]
        out: list[RenderableType] = []
        for title, rows in (("best", best), ("worst", worst)):
            if rows:
                out += [Text()] if out else []
                out += [Text(t(f"review.t.{title}"), style="bold"), *self._trades(rows, t("review.d.score"))]
        if self.r.without_worst:
            w = self.r.without_worst
            out.append(Text(t("review.t.without", k=w["k"], x=self.money(w["total"]))))
        return out

    # ------------------------------------------------------------------- warnings, detail, foot

    def warnings(self, *, on_the_total: bool) -> list[RenderableType]:
        out: list[RenderableType] = []
        stocks: dict[str, list[str]] = {}
        for w in (w for i, w in enumerate(self.r.warnings) if w not in self.r.warnings[:i]):
            if "key" in w:
                stocks.setdefault(w["code"], []).append(self.label(w["key"]))
        said = set()
        told: dict[str, int] = {}
        for w in (w for i, w in enumerate(self.r.warnings) if w not in self.r.warnings[:i]):
            if (w["code"] in ON_THE_TOTAL) != on_the_total:
                continue
            kw: dict[str, Any] = {k: v for k, v in w.items() if k not in ("code", "key")} | {"year": self.r.year}
            kw.setdefault("end", self.r.end)
            if w["code"] in BY_TRADE:
                told[w["code"]] = told.get(w["code"], 0) + 1
                if told[w["code"]] > SHOWN:
                    if told[w["code"]] == len(stocks[w["code"]]):
                        out.append(Text(t("review.w.more", n=told[w["code"]] - SHOWN)))
                    continue
                kw |= {"name": self.label(w["key"]), "price": _price(w["price"]), "near": _price(round(w["near"], 2 if w["near"] >= 1 else 4))}
            elif "key" in w:
                # One warning a stock in the report, one sentence for all of them here.
                if w["code"] in said:
                    continue
                said.add(w["code"])
                kw["names"] = _listed(stocks[w["code"]])
            if w["code"] == "dates":
                kw["order"] = t(f"review.dates.{w['read']}")
            if "ccy" in kw:
                kw["ccy"] = _listed(kw["ccy"])
            if w["code"] == "other_large" and self.r.account:
                kw["x"] = self.signed_money(self.r.account["other"])
            if "why" in kw:
                kw["why"] = _listed([t("review.why.n", why=t(f"review.why.{k}"), n=n) for k, n in kw["why"].items()])
            out.append(Text(t(f"review.w.{w['code']}", None, **kw)))
        return out

    def detail(self) -> list[RenderableType]:
        r = self.r
        facts: list[tuple[str, str]] = []
        if r.costs["rate"] is not None:
            facts.append((t("review.d.fees"), t("review.d.fees_v", x=self.money(r.costs["total"]),
                                                rate=f"{r.costs['rate'] * 100:.2f}%")))
        if hk := r.costs["hk"]:
            facts.append((t("review.d.hk"), t("review.d.hk_v", None, **{k: self.money(x) for k, x in hk.items()})))
        facts += [(t("review.d.index", index=t(f"review.a.{k}")), self.signed_money(x))
                  for k in INDEXES if (x := r.index[k]) is not None]
        if a := r.account:
            facts += [(t(f"review.d.{k}"), self.money(a[k])) for k in ("open", "close")]
            facts += [(t(f"review.d.{k}"), self.signed_money(x)) for k, x in (
                ("external", a["external"]), ("profit", a["profit"]), ("nothing", a["nothing"]), ("trading", r.total),
                ("other", a["other"]))]
        stocks = [["", t("review.d.n"), t("review.d.mark"), t("review.d.score")]]
        stocks += [[self.label(x["key"]), str(x["trades"]), _price(x["end_mark"]), signed(x["score"])] for x in r.stocks]
        return [
            *_facts([(label, Text(value)) for label, value in facts], self.width), Text(),
            Text(t("review.d.stocks"), style="bold"), *self.table(stocks, "lrrr", head=True, bold=3), Text(),
            Text(t("review.d.trades"), style="bold"),
            *self._trades([(x, x["score"]) for x in r.trades], t("review.d.score")),
        ]

    def foot(self) -> list[RenderableType]:
        return [Text(x, style=GREY) for x in (
            t("review.foot.nothing"), t("review.foot.prices", end=self.r.end),
            t("review.foot.money", ccy=self.r.base, end=self.r.end), t("review.hints"))]


def render(r: Report, console: Console | None = None, *, detail: bool = False, names: dict[str, str] | None = None) -> None:
    """``names`` gives stocks a name in the reader's language; the file's own is used otherwise."""
    console = console or Console(highlight=False)
    width = min(console.width - 2, WIDTH)
    s = _Statement(r, width, names or {})
    blocks = [s.read(), s.headline(), s.warnings(on_the_total=True), s.parts(), s.account(), s.after_selling(), s.holding(),
              s.extremes(), s.warnings(on_the_total=False), s.detail() if detail else [], s.foot()]
    console.print()
    for i, block in enumerate(b for b in blocks if b):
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
