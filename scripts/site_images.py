"""Shoot the site for the README and link previews.

    PRICES=dir site/build.sh _site && python -m http.server -d _site 8000
    FUTU_ALGO_CHROMIUM=<browser> python scripts/site_images.py http://127.0.0.1:8000/
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS = [
    ("docs/images/review.png", "en", "paper"),
    ("docs/images/review-dark.png", "en", "ink"),
    ("docs/images/review.zh-CN.png", "zh-Hans", "paper"),
    ("docs/images/review-dark.zh-CN.png", "zh-Hans", "ink"),
]
ASKED = [(name.replace("review", "ask"), lang, theme) for name, lang, theme in SHOTS]
ASK = """
.top, .modes, .ask .beside, #view { display: none !important; }
main.page { padding: 56px 64px !important; } .ask { display: block !important; padding: 0 !important; }
.ask form { font-size: 30px !important; } .ask select, .ask input, .ask form button { height: 54px !important; }
.ask form button { font-size: 20px !important; padding: 0 24px !important; }
.ask h1 { font-size: 184px !important; margin-top: 24px !important; }
.ask .link { display: none; }
.ask .lead { font-size: 25px !important; max-width: none !important; min-height: 0 !important; margin-top: 34px !important; }
"""
LINK = ASK + ".ask .lead { font-size: 27px !important; } main.page { padding: 108px 72px !important; }"


RECORD = """<!doctype html><html lang="{lang}"><style>
body {{ margin: 0; background: {ground}; color: {ink}; font-family: {sans}; -webkit-font-smoothing: antialiased; }}
main {{ width: 1032px; padding: 60px 64px 64px; }}
h1 {{ margin: 0; font-size: {size}px; line-height: 1; font-weight: 700; letter-spacing: {track}; }}
p {{ margin: 26px 0 46px; font-size: 21px; line-height: 1.6; color: {ink2}; max-width: 960px; }}
section {{ display: grid; grid-template-columns: 190px repeat(4, 1fr); gap: 24px 30px; }}
b {{ font-size: 21px; font-weight: 600; }} small {{ font: 500 19px "DIN Alternate", sans-serif; color: {ink3}; }}
div {{ display: grid; grid-template-columns: repeat(5, 28px); gap: 7px; }}
i {{ height: 25px; border: 1.5px solid {ink}; }} i.on {{ background: {ink}; }}
</style><main><h1>{title}</h1><p>{note}</p><section>{cells}</section></main></html>"""
INKS = {"paper": ("#f4f4f1", "#111", "#5d5d5a", "#8f8f8b"), "ink": ("#121212", "#f2f1ec", "#b3b2ad", "#7d7c78")}


def record(lang: str, theme: str) -> str:
    """The fights of docs/do-nothing.md as squares, filled where doing nothing was ahead on more than half of the stocks."""
    rows = [line for line in (ROOT / "docs/do-nothing.md").read_text("utf-8").splitlines() if line.startswith("| **Ahead on more")]
    fights = [[(int(a), int(b)) for a, b in re.findall(r"(\d+) of (\d+)", row)] for row in rows]
    won, of = (sum(x[i] for row in fights for x in row) for i in (0, 1))
    zh = lang != "en"
    cells = "<b></b>" + "".join(f"<small>{year}</small>" for year in range(2023, 2027))
    for name, row in zip(("美股", "港股") if zh else ("US stocks", "Hong Kong"), fights, strict=True):
        cells += f"<b>{name}</b>" + "".join("<div>" + "".join(f'<i class="{"on" if n < a else ""}"></i>' for n in range(b)) + "</div>" for a, b in row)
    ground, ink, ink2, ink3 = INKS[theme]
    return RECORD.format(
        lang=lang, ground=ground, ink=ink, ink2=ink2, ink3=ink3, cells=cells, size=104 if zh else 132,
        track="-.02em" if zh else "-.045em",
        sans='-apple-system, BlinkMacSystemFont, "PingFang SC", sans-serif' if zh else "-apple-system, BlinkMacSystemFont, sans-serif",
        title=f"{of} 场，赢 {won} 场" if zh else f"{won} of {of}",
        note="「别动」和十条常见规则比。一格是一条规则在一年里的结果，实心表示在一半以上的股票上，一直拿着的更好。" if zh else
        "Do Nothing against ten common trading rules. One square is one rule in one year. Filled: on more than half of the stocks, leaving them alone ended higher.")


def ask(page: Page) -> None:
    page.fill("#symbol", "NVDA")
    page.press("#symbol", "Enter")
    page.evaluate("document.activeElement.blur()")
    page.wait_for_function("/\\d%/.test(document.querySelector('.ask .lead').textContent)")


def main() -> int:
    url = sys.argv[1]
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("FUTU_ALGO_CHROMIUM"))

        def open_page(lang: str, theme: str, width: int, height: int, scale: int, path: str = "", ready: str = ".gap-curve") -> Page:
            page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=scale)
            page.add_init_script(
                f"localStorage.setItem('futu-algo.lang', '{lang}'); localStorage.setItem('futu-algo.theme', '{theme}')")
            page.goto(url + path)
            page.wait_for_selector(ready)
            page.evaluate("document.fonts.ready")
            return page

        for name, lang, theme in SHOTS:
            page = open_page(lang, theme, 1160, 1000, 2)
            page.add_style_tag(content=".share { display: none; }")
            top = page.evaluate("document.querySelector('.hero').getBoundingClientRect().top + scrollY - 52")
            end = page.evaluate("document.querySelector('.gap-curve').getBoundingClientRect().bottom + scrollY + 24")
            page.screenshot(path=ROOT / name, full_page=True, clip={"x": 0, "y": top, "width": 1160, "height": end - top})
            page.close()
        for name, lang, theme in ASKED:
            page = open_page(lang, theme, 1160, 900, 2, "#ask")
            ask(page)
            page.add_style_tag(content=ASK)
            page.wait_for_timeout(100)
            end = page.evaluate("document.querySelector('.ask .lead').getBoundingClientRect().bottom + scrollY + 56")
            page.screenshot(path=ROOT / name, full_page=True, clip={"x": 0, "y": 0, "width": 1160, "height": end})
            page.close()
        for name, lang, theme in SHOTS:
            page = browser.new_page(viewport={"width": 1160, "height": 700}, device_scale_factor=2)
            page.set_content(record(lang, theme))
            page.locator("main").screenshot(path=ROOT / name.replace("review", "record"))
            page.close()
        for name, lang, theme in SHOTS:
            page = open_page(lang, theme, 1280, 880, 2, "board/", "tbody tr:nth-child(16)")
            page.wait_for_timeout(600)
            page.screenshot(path=ROOT / name.replace("review", "site-board"))
            page.close()
        page = open_page("en", "paper", 1200, 630, 1, "#ask")
        page.fill("#symbol", "NVDA")
        page.evaluate("document.activeElement.blur()")
        page.add_style_tag(content=LINK)
        page.wait_for_timeout(100)
        page.screenshot(path=ROOT / "site/static/og-ask.png")
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
