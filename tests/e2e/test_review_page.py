"""Browser tests: the trade review on the built site, with a statement dropped in."""

from __future__ import annotations

import functools
import http.server
import os
import subprocess
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e

playwright_api = pytest.importorskip("playwright.sync_api")

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "review"
TOTAL = "−HK$338,866"


@pytest.fixture(scope="module")
def site(tmp_path_factory) -> Iterator[str]:
    work: Path = tmp_path_factory.mktemp("site")
    prices = work / "prices"
    prices.mkdir()
    (prices / "prices-2025.bin").write_bytes((FIXTURES / "prices-2025.bin").read_bytes())
    (prices / "names-hk.json").write_text('{"00700": ["TENCENT", "腾讯控股", "騰訊控股"]}', encoding="utf-8")
    subprocess.run([str(ROOT / "site" / "build.sh"), str(work / "out")], check=True, env={**os.environ, "PRICES": str(prices)})

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *_: object) -> None:
            pass

    class Server(http.server.ThreadingHTTPServer):
        request_queue_size = 128  # the page asks for a dozen modules at once; five waiting is the default

    server = Server(("127.0.0.1", 0), functools.partial(Quiet, directory=str(work / "out")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()


@pytest.fixture(scope="module")
def browser():
    with playwright_api.sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("FUTU_ALGO_CHROMIUM") or None)
        yield b
        b.close()


@pytest.fixture
def page(browser, site):
    problems: list[str] = []
    p = browser.new_page(viewport={"width": 1280, "height": 800}, locale="en-US")
    p.set_default_timeout(8000)
    p.on("pageerror", lambda e: problems.append(str(e)))
    p.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    p.goto(site)
    p.wait_for_selector(".gap-curve")
    yield p
    p.close()
    assert problems == []


def test_opens_on_the_example(page) -> None:
    assert page.locator(".hero .figure").inner_text() == TOTAL
    assert "invented" in page.locator(".which").inner_text()
    assert page.locator(".stems .stem").count() == 56


@pytest.mark.parametrize("name", ["futu-annual-2025.xlsx", "ibkr-activity-2025.csv", "futu-fills-2025.csv"])
def test_reads_a_file_and_sends_nothing(page, site, name: str) -> None:
    asked: list[tuple[str, str]] = []
    page.on("request", lambda r: asked.append((r.method, r.url.removeprefix(site))))
    page.set_input_files("input[type=file]", FIXTURES / name)
    page.wait_for_selector(".mine")
    assert page.locator(".hero .figure").inner_text() == TOTAL
    # One file for everybody's 2025, and nothing of what was dropped in.
    assert asked == [("GET", "data/prices-2025.bin")]


def test_a_stock_opens_from_its_trade(page) -> None:
    page.locator(".stems").scroll_into_view_if_needed()
    box = page.locator(".stems").bounding_box()
    page.mouse.move(box["x"] + box["width"] * 0.29, box["y"] + box["height"] * 0.8)
    assert "NVDA" in page.locator(".each .readout").inner_text()
    page.mouse.down()
    page.mouse.up()
    assert page.locator(".tile.open .tile-name").inner_text().startswith("NVDA")
    assert page.locator(".tile.open tbody tr").count() == 5


def test_language_and_names(page) -> None:
    page.click("[data-lang=zh-Hant]")
    assert page.locator(".tile-name", has_text="騰訊控股").count() == 1
    assert "帳戶" in page.locator(".hero .caption").inner_text()


def test_says_what_is_wrong_with_a_file(page, tmp_path: Path) -> None:
    bad = tmp_path / "contacts.csv"
    bad.write_text("Name,Phone\nA,1\n")
    page.set_input_files("input[type=file]", bad)
    page.wait_for_selector(".sheet-error")
    assert "Name, Phone" in page.locator(".sheet-error").inner_text()
    old = tmp_path / "old.csv"
    old.write_text("date,side,symbol,quantity,price\n2019-03-04,buy,AAPL,10,170\n")
    page.set_input_files("input[type=file]", old)
    page.wait_for_function("document.querySelector('.sheet-error')?.textContent.includes('2019')")
    mainland = tmp_path / "mainland.csv"
    mainland.write_text("成交日期,证券代码,证券名称,买卖标志,成交数量,成交价格\n2025-05-06,000001,平安银行,卖出,1000,11.2\n")
    page.set_input_files("input[type=file]", mainland)
    page.wait_for_function("document.querySelector('.sheet-error')?.textContent.includes('mainland China')")
    # The example stays on screen under the message.
    assert page.locator(".hero .figure").inner_text() == TOTAL


def test_a_gap_in_the_prices_stands_beside_the_number(page, tmp_path: Path) -> None:
    fills = tmp_path / "fills.csv"
    fills.write_text("date,side,symbol,quantity,price,fee,currency\n2025-02-10,buy,28123,200000,0.105,60,HKD\n"
                     "2025-04-08,buy,NVDA,60,97,2,USD\n,buy,AAPL,10,200,1,USD\n")
    page.set_input_files("input[type=file]", fills)
    page.wait_for_selector(".mine")
    said = page.locator(".hero .caveat").all_inner_texts()
    assert len(said) == 2 and "read 1 of" in said[0] and "28123" in said[1]


def test_many_notes_fold_into_one_line(page, tmp_path: Path) -> None:
    fills = tmp_path / "fills.csv"
    fills.write_text("date,side,symbol,quantity,price,fee,currency\n2025-02-10,buy,28123,200000,0.105,60,HKD\n"
                     "2025-04-08,buy,NVDA,60,180,2,USD\n2025-04-08,buy,NVDA,60,180,2,USD\n,buy,AAPL,10,200,1,USD\n")
    page.set_input_files("input[type=file]", fills)
    page.wait_for_selector(".mine")
    notes = page.locator(".hero .caveat")
    assert [notes.nth(i).is_visible() for i in range(notes.count())] == [True, False, False, False]
    # The two fills of one order at one price are said once.
    assert notes.nth(1).text_content().count("180") == 1
    page.locator(".hero .caveats summary").click()
    assert all(notes.nth(i).is_visible() for i in range(notes.count()))


def test_the_share_image_leaves_amounts_out(page) -> None:
    make = """async (amounts) => {
      const [{ cardSVG }, { readFile }, { readTable }, { review }] = await Promise.all([
        import('./static/home/card.js'), import('./static/review/readers.js'),
        import('./static/review/table.js'), import('./static/review/review.js')]);
      const get = async (u) => (await fetch(u)).arrayBuffer();
      const ledger = await readFile('a.xlsx', await get('samples/futu-annual-2025.xlsx'));
      const report = review(ledger, await readTable(await get('samples/prices-2025.bin')), { year: 2025 });
      return cardSVG({ report, amounts, sample: false, name: (k) => k });
    }"""
    assert "HK$" not in page.evaluate(make, False)
    assert "338,866" in page.evaluate(make, True)
    page.click(".share")
    page.wait_for_function("document.querySelector('dialog img')?.naturalWidth === 1080")
    page.keyboard.press("Escape")
    page.wait_for_function("!document.querySelector('dialog')")


@pytest.mark.parametrize("width", [320, 390, 768, 1024, 1440])
def test_nothing_runs_off_the_side(browser, site, width: int) -> None:
    p = browser.new_page(viewport={"width": width, "height": 800}, locale="en-US")
    p.set_default_timeout(8000)
    p.goto(site)
    p.wait_for_selector(".gap-curve")
    assert p.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0
    p.close()


def test_old_addresses_still_lead_somewhere(browser, site) -> None:
    p = browser.new_page()
    p.set_default_timeout(8000)
    p.goto(site + "bill/")
    p.wait_for_selector(".gap-curve")
    assert p.url == site
    p.close()


SHELL = """() => [...document.querySelectorAll('.top a, .top button, .ask label, .ask select, .ask input, .ask button, .cmd, h1, .title, .lead, .take, .which, .share, .figure, .caption, .readout')].map((el) => {
  const b = el.getBoundingClientRect();
  return [el.innerText.replace(/\\s+/g, ' ').trim(), Math.round(b.x), Math.round(b.y), Math.round(b.width), Math.round(b.height)];
})"""


@pytest.mark.parametrize("locale, scheme, width", [("en-US", "dark", 1280), ("zh-CN", "light", 390), ("zh-HK", "dark", 1280), ("en-US", "light", 390)])
def test_the_first_screen_is_there_before_the_scripts_and_stays(browser, site, locale: str, scheme: str, width: int) -> None:
    ctx = browser.new_context(viewport={"width": width, "height": 800}, locale=locale, color_scheme=scheme)
    # Everything but the small script in the head: what is drawn while the rest is on its way.
    ctx.route("**/*.js", lambda r: r.continue_() if r.request.url.endswith("/first.js") else r.abort())
    p = ctx.new_page()
    p.goto(site)
    p.evaluate("document.fonts.ready")
    before = p.evaluate(SHELL), p.title(), p.evaluate("[document.documentElement.lang, document.documentElement.dataset.theme]")
    assert before[2] == [{"en-US": "en", "zh-CN": "zh-Hans", "zh-HK": "zh-Hant"}[locale], "ink" if scheme == "dark" else "paper"]
    assert p.locator(".figure").is_visible() and p.locator(".figure").inner_text() == TOTAL
    ctx.unroute("**/*.js")
    p.goto(site)
    p.wait_for_selector(".wide svg")
    p.evaluate("document.fonts.ready")
    after = p.evaluate(SHELL)[:len(before[0])], p.title()
    assert after == before[:2]
    ctx.close()


def test_a_file_chosen_before_the_scripts_have_loaded_is_read(browser, site, tmp_path: Path) -> None:
    fills = tmp_path / "early.csv"
    fills.write_text("date,side,symbol,quantity,price,fee,currency\n2025-04-08,buy,NVDA,60,97,2,USD\n")
    p = browser.new_page(locale="en-US")
    held = []
    p.route("**/home/main.js", lambda r: held.append(r))
    p.goto(site, wait_until="commit")
    p.set_input_files("input[type=file]", fills)
    while not held:
        p.wait_for_timeout(20)
    held[0].continue_()
    p.wait_for_selector(".mine", timeout=8000)
    assert "early.csv" in p.locator(".mine .meta").inner_text()
    p.close()


def test_every_module_is_asked_for_at_once(page) -> None:
    asked, loaded = page.evaluate("""() => [
      [...document.querySelectorAll('link[rel=modulepreload], script[type=module]')].map((x) => x.href || x.src).sort(),
      performance.getEntriesByType('resource').map((x) => x.name).filter((x) => x.endsWith('.js') && !x.endsWith('/first.js')).sort()]""")
    assert asked == sorted(set(loaded))


def test_asking_changes_the_reason_and_not_the_advice(browser, site) -> None:
    p = browser.new_page(locale="en-US", viewport={"width": 390, "height": 800})
    p.set_default_timeout(8000)
    problems: list[str] = []
    p.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    p.goto(site)
    p.wait_for_selector(".gap-curve")
    lead, code = p.locator(".ask .lead"), p.locator(".ask .cmd code")
    assert p.locator("h1").inner_text() == "Do nothing."
    p.fill("#symbol", "nvda")
    p.select_option(".ask select", "buy")
    assert code.inner_text() == "uvx futu-algo ask buy 100 NVDA"
    p.press("#symbol", "Enter")
    p.wait_for_function("document.querySelector('.ask .lead').textContent.startsWith('NVDA closed at ')")
    assert "beat cash over the next 13" in lead.inner_text()
    assert p.url == site + "?buy=NVDA"
    p.fill("#symbol", "tencent")
    p.click(".ask button[type=submit]")
    p.wait_for_function("document.querySelector('.ask .lead').textContent.startsWith('TENCENT')")
    assert code.inner_text() == "uvx futu-algo ask buy 100 00700.HK"
    p.click("[data-lang=zh-Hans]")
    assert p.locator("h1").inner_text() == "别动。" and lead.inner_text().startswith("腾讯控股")
    p.fill("#symbol", "nosuch")
    p.press("#symbol", "Enter")
    p.wait_for_function("document.querySelector('.ask .lead').textContent.startsWith('没有 nosuch')")
    assert p.locator("h1").inner_text() == "别动。"
    assert problems == []
    p.close()


def test_a_link_opens_on_its_answer(browser, site) -> None:
    ctx = browser.new_context(locale="en-US", permissions=["clipboard-read", "clipboard-write"])
    p = ctx.new_page()
    p.set_default_timeout(8000)
    p.goto(site + "?sell=0700")
    p.wait_for_function("document.querySelector('.ask .lead').textContent.startsWith('TENCENT')")
    p.wait_for_selector(".gap-curve")
    assert p.input_value(".ask select") == "sell" and p.url == site + "?sell=00700"
    p.click(".ask .link")
    p.wait_for_function("document.querySelector('.ask .link').textContent === 'Copied'")
    assert p.evaluate("navigator.clipboard.readText()") == site + "?sell=00700"
    ctx.close()
