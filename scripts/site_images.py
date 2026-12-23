"""Shoot the site for the README and link previews.

    PRICES=dir site/build.sh _site && python -m http.server -d _site 8000
    FUTU_ALGO_CHROMIUM=<browser> python scripts/site_images.py http://127.0.0.1:8000/
"""

from __future__ import annotations

import os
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
.top, .ask .beside, #view { display: none !important; }
main.page { padding: 56px 64px !important; } .ask { display: block !important; padding: 0 !important; }
.ask form { font-size: 30px !important; } .ask select, .ask input, .ask form button { height: 54px !important; }
.ask form button { font-size: 20px !important; padding: 0 24px !important; }
.ask h1 { font-size: 184px !important; margin-top: 24px !important; }
.ask .lead { font-size: 25px !important; max-width: none !important; min-height: 0 !important; margin-top: 34px !important; }
"""
LINK = ASK + ".ask .lead { font-size: 27px !important; } main.page { padding: 108px 72px !important; }"


def ask(page: Page) -> None:
    page.fill("#symbol", "NVDA")
    page.press("#symbol", "Enter")
    page.evaluate("document.activeElement.blur()")
    page.wait_for_function("/\\d%/.test(document.querySelector('.ask .lead').textContent)")


def main() -> int:
    url = sys.argv[1]
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("FUTU_ALGO_CHROMIUM"))

        def open_page(lang: str, theme: str, width: int, height: int, scale: int) -> Page:
            page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=scale)
            page.add_init_script(
                f"localStorage.setItem('futu-algo.lang', '{lang}'); localStorage.setItem('futu-algo.theme', '{theme}')")
            page.goto(url)
            page.wait_for_selector(".gap-curve")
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
            page = open_page(lang, theme, 1160, 900, 2)
            ask(page)
            page.add_style_tag(content=ASK)
            page.wait_for_timeout(100)
            end = page.evaluate("document.querySelector('.ask .lead').getBoundingClientRect().bottom + scrollY + 56")
            page.screenshot(path=ROOT / name, full_page=True, clip={"x": 0, "y": 0, "width": 1160, "height": end})
            page.close()
        page = open_page("en", "paper", 1200, 630, 1)
        page.fill("#symbol", "NVDA")
        page.evaluate("document.activeElement.blur()")
        page.add_style_tag(content=LINK)
        page.wait_for_timeout(100)
        page.screenshot(path=ROOT / "site/static/og-ask.png")
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
