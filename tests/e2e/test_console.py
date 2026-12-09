"""Browser tests: the web console against the simulated OpenD.

Run with ``pytest -m e2e`` (needs ``pip install -e .[e2e]`` and a Chromium for Playwright;
set ``FUTU_ALGO_CHROMIUM`` to use a specific browser binary).
"""

from __future__ import annotations

import os
import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pandas as pd
import pytest

pytestmark = pytest.mark.e2e

playwright_api = pytest.importorskip("playwright.sync_api")



def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def console(tmp_path_factory) -> Iterator[str]:
    import uvicorn

    from futu_algo.demo import build_demo_app
    from futu_algo.logging_setup import setup_logging
    from futu_algo.web.server import create_app
    from tests.test_verify import FakeSource, _bars

    work: Path = tmp_path_factory.mktemp("console")
    start = pd.Timestamp("2024-06-12 10:05", tz="Asia/Hong_Kong").to_pydatetime()
    app, _opend, _clock = build_demo_app(work, speed=60, start=start)
    setup_logging("WARNING", None, app.bus)
    app.start_services(scheduler=False)
    app.start_engine()
    port = _free_port()
    frames = {"HK.00700": _bars(), "HK.00005": _bars(seed=7, price=60), "HK.02800": _bars(seed=9, price=20)}
    web = create_app(app, token="", source=FakeSource(frames, {}, work))
    server = uvicorn.Server(uvicorn.Config(web, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                break
        except OSError:
            time.sleep(0.1)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(10)
    app.shutdown()


@pytest.fixture(scope="module")
def browser():
    with playwright_api.sync_playwright() as p:
        exe = os.environ.get("FUTU_ALGO_CHROMIUM")
        if not exe and Path("/opt/pw-browsers/chromium-1194/chrome-linux/chrome").exists():
            exe = "/opt/pw-browsers/chromium-1194/chrome-linux/chrome"
        try:
            b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        except Exception as exc:  # pragma: no cover - environment without a browser
            pytest.skip(f"Chromium not available: {exc}")
        yield b
        b.close()


def _open(browser, url: str, width: int = 1440, height: int = 900, lang: str = "en"):
    ctx = browser.new_context(viewport={"width": width, "height": height})
    ctx.add_init_script(f"localStorage.setItem('futu-algo.lang', '{lang}')")
    page = ctx.new_page()
    errors: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    return ctx, page, errors


VIEWS = {"verify": ".hero .figure", "run": ".state"}


@pytest.mark.parametrize("width,height", [(1440, 900), (390, 844)])
@pytest.mark.parametrize("view", VIEWS)
def test_each_view_renders_without_errors_or_sideways_scroll(console, browser, view, width, height):
    ctx, page, errors = _open(browser, f"{console}/#/{view}", width, height)
    page.wait_for_selector(VIEWS[view], timeout=60_000)
    page.wait_for_timeout(600)
    assert len(page.inner_text("main").strip()) > 50, f"{view} rendered almost nothing"
    overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    assert overflow <= 1, f"{view} at {width}px scrolls sideways by {overflow}px"
    assert not errors, f"{view}: {errors}"
    ctx.close()


def test_verify_from_the_slip_and_switch_language(console, browser):
    ctx, page, errors = _open(browser, f"{console}/#/verify")
    page.wait_for_selector(".hero .figure", timeout=60_000)
    page.get_by_role("button", name="MACD cross").click()
    page.get_by_label("Stocks").fill("700 5")
    page.get_by_role("button", name="Verify").click()
    page.wait_for_selector(".rank", timeout=60_000)
    assert page.locator(".rank tbody tr").count() == 2
    assert "Stamp duty" in page.inner_text(".sheet")
    page.locator("[data-lang='zh-Hans']").click()
    playwright_api.expect(page.locator(".sheet")).to_contain_text("印花税", timeout=60_000)
    assert page.evaluate("document.documentElement.lang") == "zh-Hans"
    page.locator("#theme").click()
    assert page.evaluate("document.documentElement.dataset.theme") in ("ink", "paper")
    assert not errors, errors
    ctx.close()


def test_errors_sit_where_they_can_be_fixed(console, browser):
    ctx, page, errors = _open(browser, f"{console}/#/verify")
    page.wait_for_selector(".hero .figure", timeout=60_000)
    stocks = page.get_by_label("Stocks")
    stocks.fill("")
    page.get_by_role("button", name="Verify").click()
    playwright_api.expect(page.locator(".slip [role=alert]")).to_have_text("Add at least one stock.")
    assert page.evaluate("document.activeElement.name") == "codes"
    assert page.locator(".sheet-error").count() == 0  # the statement stays as it was
    stocks.fill("12x")
    playwright_api.expect(page.locator(".slip [role=alert]")).to_have_count(0)
    assert not errors, errors
    ctx.close()


def test_run_shows_the_demo_statement(console, browser):
    ctx, page, errors = _open(browser, f"{console}/#/run")
    page.wait_for_selector(".state", timeout=60_000)
    text = page.inner_text("main")
    assert "Demo" in text and "Running" in text
    assert page.locator(".views a[data-view='run'].live").count() == 1
    page.get_by_role("button", name="Stop").click()
    assert page.locator(".confirm").count() == 1  # asks before stopping
    page.get_by_role("button", name="Cancel").click()
    assert page.locator(".confirm").count() == 0
    assert not errors, errors
    ctx.close()
