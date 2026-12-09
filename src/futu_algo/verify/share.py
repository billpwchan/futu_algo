"""The verdict as a share image: the same statement as the terminal, set as a poster.

One stock, one strategy. A headline that says what happened, then the statement as a
waterfall drawn to scale: what it made before costs, each party's take (government,
exchange, broker, market), what is left, and just holding the stock beside it.
The SVG carries explicit positions so any SVG renderer gives the same page.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

from futu_algo.i18n import current, is_zh, t
from futu_algo.verify.card import strategy_name, ticket_money
from futu_algo.verify.engine import SymbolVerdict, Verdict

W, H = 1080, 1440
PAD = 88
REPO = "github.com/billpwchan/futu_algo"


@dataclass(frozen=True)
class Theme:
    ground: str
    ink: str
    ink2: str  # secondary text
    ink3: str  # quiet text
    ghost: str  # before costs
    taken: str  # costs other than stamp duty
    hold: str
    stamp: str


PAPER = Theme("#f4f4f1", "#111111", "#5d5d5a", "#8f8f8b", "#dcdcd6", "#a3a39d", "#c4c4be", "#dc3d20")
INK = Theme("#121212", "#f2f1ec", "#b3b2ad", "#7d7c78", "#393936", "#6a6965", "#4a4a47", "#ff5533")
THEMES = {"paper": PAPER, "ink": INK}

FIGURES = "'DIN Alternate', 'futu-algo Figures', 'Helvetica Neue', Arial, sans-serif"


def _cjk_fonts() -> str:
    first = "'PingFang TC', 'PingFang SC'" if current() == "zh-Hant" else "'PingFang SC', 'PingFang TC'"
    return f"{first}, 'Hiragino Sans GB', 'Microsoft YaHei', 'Noto Sans CJK SC', 'Source Han Sans SC', sans-serif"


# Advance widths in em for the figure face (DIN 1451 proportions), used to fit the figures.
_FIG_EM = {**dict.fromkeys("0123456789", 0.556), "+": 0.6, "−": 0.6, "-": 0.6, "%": 0.83, ".": 0.27, ",": 0.27}


def fig_width(text: str, size: float) -> float:
    return sum(_FIG_EM.get(ch, 0.6) for ch in text) * size


_NARROW = {" ": 0.27, "-": 0.6, "I": 0.3, "i": 0.26, "l": 0.26, ".": 0.28, ",": 0.28, ":": 0.28, ";": 0.28, "(": 0.36, ")": 0.36, "·": 0.3}


def text_width(text: str, size: float) -> float:
    """A generous estimate for the sans faces used here; enough to place and fit text."""
    w = 0.0
    for ch in text:
        if ord(ch) > 0x2E80:
            w += 1.0
        elif ch in _NARROW:
            w += _NARROW[ch]
        elif ch in "MWmw":
            w += 1.0
        elif ch.isupper():
            w += 0.7
        elif ch.isdigit():
            w += 0.6
        else:
            w += 0.54
    return w * size


def _fig(x: float) -> str:
    return f"{x * 100:+.0f}%".replace("-", "−")


def _taken(x: float) -> str:
    return f"−{x * 100:.0f}%" if x * 100 >= 0.5 else f"−{x * 100:.1f}%"


def _wrap(text: str, size: float, width: float) -> list[str]:
    """Break a headline at the last comma that leaves a full first line, else at the last space or character."""
    if text_width(text, size) <= width:
        return [text]
    for marks in (("，", "；", ", ", "; "), (" ",)):
        cuts = [i + len(m) for m in marks for i in range(len(text)) if text.startswith(m, i)]
        fitting = [c for c in cuts if text_width(text[:c].rstrip(), size) <= width]
        if fitting:
            c = max(fitting)
            return [text[:c].rstrip(), *_wrap(text[c:].lstrip(), size, width)]
    c = len(text)
    while c > 1 and text_width(text[:c], size) > width:
        c -= 1
    return [text[:c], *_wrap(text[c:], size, width)]


def _family(kind: str) -> str:
    cjk = _cjk_fonts()
    return {
        "FIG": FIGURES,
        "SANS": f"'SF Pro Display', 'Helvetica Neue', Arial, {cjk}",
        "MONO": f"'SF Mono', Menlo, Consolas, 'DejaVu Sans Mono', monospace, {cjk}",
    }.get(kind, cjk)


def _txt(x: float, y: float, s: str, size: float, fill: str, *, weight: int = 400, anchor: str = "start",
         family: str = "CJK", spacing: float = 0.0) -> str:
    fam = escape(_family(family), {"'": "&apos;"}).replace("&apos;", "'")
    ls = f' letter-spacing="{spacing:g}"' if spacing else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{fam}" font-size="{size:g}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}"{ls}>{escape(s)}</text>')


def _stock(r: SymbolVerdict) -> tuple[str, str]:
    code = r.symbol.split(".", 1)[1]
    return (r.name or code, code if r.name else "")


def _clip(s: str, size: float, width: float, *, mono: bool = False) -> str:
    def w(x: str) -> float:
        return sum(1.0 if ord(ch) > 0x2E80 else 0.6 for ch in x) * size if mono else text_width(x, size)

    if w(s) <= width:
        return s
    while s and w(s + "…") > width:
        s = s[:-1]
    return s + "…"


def _label_lines(label: str, width: float, size: float = 28.0) -> list[str]:
    """A label that does not fit its column at full size breaks at its space."""
    if text_width(label, size) <= width or " " not in label:
        return [label]
    head, tail = label.split(" ", 1)
    return [head, tail]


def _strategy(v: Verdict) -> tuple[str, list[str]]:
    """The strategy's name, and the formula itself when there is one."""
    formula = [ln.strip() for ln in (v.formula or "").splitlines() if ln.strip()]
    if v.name:
        return v.name, formula
    if v.strategy == "formula":
        return (v.title if v.title and v.title != "Formula" else ""), formula
    return strategy_name(v), []


def hero(r: SymbolVerdict) -> tuple[str, str]:
    """The figure the page leads with and the words that finish its sentence."""
    net = _fig(r.net)
    if r.trades == 0 and not r.open_at_end:
        return "0", t("share.h.no_trades")
    if r.gross <= 0:
        return net, t("share.h.gross_loss_less" if r.net > r.hold else "share.h.gross_loss")
    if r.net <= 0:
        made = f"{r.gross * 100:.0f}%"
        return net, t("share.h.cost_loss_less" if r.net > r.hold else "share.h.cost_loss", gross=made)
    share = r.cost_share_of_gross or 0.0
    if r.net < r.hold:
        if share >= 0.2:
            return f"{share * 100:.0f}%", t("share.h.eaten")
        return net, t("share.h.under_hold")
    if r.without_top is not None and r.without_top < r.hold:
        return net, t("share.h.fragile", k=r.top_removed)
    return net, t("share.h.beat_hold")


def share_svg(v: Verdict, theme: str = "paper") -> str:
    if len(v.symbols) != 1:
        raise ValueError("a share image shows one stock")
    th = THEMES[theme]
    r = v.symbols[0]
    parts: list[str] = []
    add = parts.append
    cw = W - 2 * PAD

    # Masthead: the tool and what this page is.
    add(_txt(PAD, 120, "futu-algo", 30, th.ink, weight=600, family="SANS"))
    add(_txt(W - PAD, 120, t("share.kind"), 28, th.ink3, anchor="end"))

    # Which stock, which rule, on which terms.
    name, code = _stock(r)
    y = 236.0
    name = _clip(name, 60, cw - (text_width(code, 60) + 22 if code else 0))
    add(_txt(PAD, y, name, 60, th.ink, weight=600))
    if code:
        add(_txt(PAD + text_width(name, 60) + 22, y, code, 60, th.ink3, weight=300, family="SANS"))
    title, formula = _strategy(v)
    if title:
        y += 54
        add(_txt(PAD, y, _clip(title, 30, cw), 30, th.ink2))
    if formula:
        shown = formula[:3]
        if len(formula) > 3:
            shown[-1] = shown[-1] + " …"
        y += 14
        for line in shown:
            y += 34
            add(_txt(PAD, y, _clip(line, 23, cw, mono=True), 23, th.ink2, family="MONO"))
    y += 48
    years = f"{r.first_day[:4]}–{r.last_day[:4]}"
    plan = t(f"share.plan.{v.plan}") if v.plan in ("futu", "statutory") else t("share.plan.custom")
    add(_txt(PAD, y, " · ".join([years, ticket_money(v.ticket), t("share.trips", n=r.trades), plan]), 26, th.ink3))

    # The one figure, and what it means.
    figure_text, caption = hero(r)
    size = min(200.0, cw / max(fig_width(figure_text, 1.0), 0.1))
    y += 72 + size * 0.74
    add(_txt(PAD - size * 0.04, y, figure_text, size, th.ink, weight=700, family="FIG", spacing=-size * 0.01))
    y += 30
    for line in _wrap(caption, 42, cw):
        y += 56
        add(_txt(PAD, y, line, 42, th.ink, weight=600, spacing=-0.4))

    # The statement as a waterfall.
    c = r.costs
    steps = [
        ("share.c.stamp", c.stamp_duty, th.stamp),
        ("share.c.exchange", c.statutory - c.stamp_duty, th.taken),
        ("share.c.broker", c.broker, th.taken),
        ("share.c.slippage", c.slippage, th.taken),
    ]
    labels = [t("share.gross"), *(t(key) for key, _, _ in steps), t("share.net"), t("share.hold")]
    basis = t("share.basis", ticks=f"{v.slippage_ticks:g}")
    basis_inline = text_width(REPO, 28) + text_width(basis, 24) + 48 <= cw
    footer_top = H - 96 - 28 - (0 if basis_inline else 44)
    # The kept column is widest: it carries the figure the page is about.
    units = [1.0, 0.8, 0.8, 0.8, 0.8, 1.45, 1.0]
    gap_hold, col_gap = 44, 18
    unit = (cw - gap_hold - col_gap * 5) / sum(units)
    widths = [u * unit for u in units]
    xs: list[float] = []
    x = float(PAD)
    for i, w_ in enumerate(widths):
        xs.append(x)
        x += w_ + (gap_hold if i == 5 else col_gap)
    n_label_lines = max(len(_label_lines(lb, widths[i] + col_gap * 0.6)) for i, lb in enumerate(labels))
    top, base = y + 40, footer_top - 64 - 50 - (n_label_lines - 1) * 32
    levels = [r.gross]
    for _, x, _ in steps:
        levels.append(levels[-1] - x)
    hi = max(0.0, r.gross, r.hold, *levels)
    lo = min(0.0, r.net, r.hold, *levels)
    head_room = 70
    foot_room = 92 if lo < 0 else 0
    span = (hi - lo) or 1.0
    k = (base - top - head_room - foot_room) / span
    y0 = base - foot_room - (-lo) * k

    def Y(val: float) -> float:
        return y0 - val * k

    def column(i: int, a: float, b: float, fill: str) -> None:
        y_top, y_bot = sorted((Y(a), Y(b)))
        add(f'<rect x="{xs[i]:.1f}" y="{y_top:.1f}" width="{widths[i]:.1f}" height="{max(y_bot - y_top, 2):.1f}" '
            f'fill="{fill}"/>')

    def connector(i: int, level: float) -> None:
        add(f'<line x1="{xs[i] + widths[i]:.1f}" x2="{xs[i + 1]:.1f}" y1="{Y(level):.1f}" y2="{Y(level):.1f}" '
            f'stroke="{th.ink3}" stroke-width="1.5"/>')

    def figure(i: int, text: str, a: float, b: float, size: float, fill: str) -> None:
        """Above a column that rises, below one that falls."""
        cx = xs[i] + widths[i] / 2
        size = min(size, (widths[i] + col_gap) / (fig_width(text, 1.0) or 1.0))
        rising = b >= a
        y = min(Y(a), Y(b)) - 16 if rising else max(Y(a), Y(b)) + size * 0.74 + 14
        add(_txt(cx, y, text, size, fill, weight=700, anchor="middle", family="FIG"))

    add(f'<line x1="{PAD:.1f}" x2="{xs[5] + widths[5]:.1f}" y1="{y0:.1f}" y2="{y0:.1f}" stroke="{th.ink3}" '
        f'stroke-width="1.5"/>')
    column(0, 0, r.gross, th.ghost)
    figure(0, _fig(r.gross), 0, r.gross, 40, th.ink2)
    level = r.gross
    connector(0, level)
    for j, (_, amount, fill) in enumerate(steps, start=1):
        column(j, level, level - amount, fill)
        figure(j, _taken(amount), level, level - amount, 32, fill if fill == th.stamp else th.ink2)
        level -= amount
        connector(j, level)
    column(5, 0, r.net, th.ink)
    figure(5, _fig(r.net), 0, r.net, 56, th.ink)
    add(f'<line x1="{xs[6] - gap_hold / 2:.1f}" x2="{xs[6] - gap_hold / 2:.1f}" y1="{top:.1f}" y2="{base:.1f}" '
        f'stroke="{th.ink3}" stroke-width="1.5" stroke-dasharray="1.5 7" stroke-linecap="round"/>')
    add(f'<line x1="{xs[6]:.1f}" x2="{xs[6] + widths[6]:.1f}" y1="{y0:.1f}" y2="{y0:.1f}" stroke="{th.ink3}" '
        f'stroke-width="1.5"/>')
    column(6, 0, r.hold, th.hold)
    figure(6, _fig(r.hold), 0, r.hold, 40, th.ink2)

    rows = [_label_lines(lb, widths[i] + col_gap * 0.6) for i, lb in enumerate(labels)]
    label_size = min(28.0, *((widths[i] + col_gap * 0.6) / max(max(text_width(x, 1.0) for x in r_), 0.1)
                             for i, r_ in enumerate(rows)))
    for i, lines_ in enumerate(rows):
        colour = th.stamp if i == 1 else (th.ink if i == 5 else th.ink2)
        for j, line in enumerate(lines_):
            add(_txt(xs[i] + widths[i] / 2, base + 50 + j * label_size * 1.2, line, label_size, colour,
                     weight=600 if i == 5 else 400, anchor="middle"))

    # Where it came from and where to run it.
    add(_txt(PAD, H - 96, REPO, 28, th.ink2, family="SANS"))
    if basis_inline:
        add(_txt(W - PAD, H - 96, basis, 24, th.ink3, anchor="end"))
    else:
        add(_txt(PAD, H - 140, basis, 24, th.ink3))

    lang = current() if is_zh() else "en"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" lang="{lang}">'
            f'<rect width="{W}" height="{H}" fill="{th.ground}"/>' + "".join(parts) + "</svg>")


def card_name(v: Verdict) -> str:
    """``00700-腾讯控股-策略账单.png``: the file says what it is."""
    r = v.symbols[0]
    name, code = _stock(r)
    bits = [code or name, name if code else "", t("share.kind").replace(" ", "-")]
    return "-".join(b for b in bits if b).replace("/", "-") + ".png"


def png(v: Verdict, theme: str = "paper") -> bytes:
    import resvg_py

    return bytes(resvg_py.svg_to_bytes(svg_string=share_svg(v, theme), font_dirs=[str(d) for d in font_dirs()]))


def save_png(v: Verdict, path: Path, *, theme: str = "paper") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png(v, theme))
    return path


FONTS = Path(__file__).resolve().parent.parent / "web" / "static" / "fonts"


def font_dirs() -> list[Path]:
    """The bundled figures face, for machines without DIN Alternate, which on macOS lives in
    Supplemental, a folder the renderer does not scan by itself."""
    return [d for d in (FONTS, Path("/System/Library/Fonts/Supplemental")) if d.is_dir()]
