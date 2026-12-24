"""Browser tests: the page of the race, on the standing of its first evening."""

from __future__ import annotations

import json

import pytest

from tests.e2e.test_review_page import ROOT, browser, site  # noqa: F401

pytestmark = pytest.mark.e2e
STANDING = ROOT / "tests" / "fixtures" / "race" / "standing.json"


@pytest.fixture
def race(site, browser):  # noqa: F811
    """Opens the page with a standing, or without one."""
    problems: list[str] = []
    pages = []

    def go(d: dict | None, width: int = 1280, locale: str = "en-US"):
        p = browser.new_page(viewport={"width": width, "height": 800}, locale=locale)
        p.set_default_timeout(8000)
        p.on("pageerror", lambda e: problems.append(str(e)))
        p.route("**/race/data/standing.json", lambda r: r.fulfill(json=d) if d else r.fulfill(status=404))
        p.goto(site + "race/")
        p.wait_for_selector(".track" if d else ".none")
        pages.append(p)
        return p

    yield go
    for p in pages:
        p.close()
    assert problems == []


def test_the_first_evening(race) -> None:
    p = race(json.loads(STANDING.read_text(encoding="utf-8")))
    assert p.locator(".field li").all_inner_texts()[0].split("\n") == ["Do Nothing", "0.00%"]
    assert p.locator(".tonight h2").first.inner_text() == "Orders for 24 Dec"
    gpt = p.locator(".player", has_text="GPT-6.3-Astra")
    assert gpt.locator(".orders li").count() == 6 and gpt.locator(".strip .new").count() == 3
    assert p.locator(".player").first.locator(".strip .new").count() == 0
    p.click("[data-lang=zh-Hans]")
    assert p.locator("h1").inner_text() == "模型每天交易，别动不动。"
    assert "微软" in gpt.inner_text() and "Microsoft has" not in gpt.inner_text()


def test_later_in_the_season(race) -> None:
    d = json.loads(STANDING.read_text(encoding="utf-8"))
    d["sessions"] = ["2026-12-23", "2026-12-24", "2026-12-28"]
    d["index"]["ahead"], ahead = [0, -0.2, -0.4], {"claude": [0, 0.1, 0.02], "gpt": [0, -1.5, 1.25]}
    for player in d["players"]:
        player["ahead"] = ahead[player["id"]]
        player["days"] = [{**player["days"][0], "session": "2026-12-29"}, *player["days"]]
    d["next"] = "2026-12-29"
    p = race(d)
    assert [x.split("\n")[0] for x in p.locator(".field li").all_inner_texts()] == ["GPT-6.3-Astra", "Claude Opus 5.6", "Do Nothing", "S&P 500", "You"]
    box = p.locator(".track").bounding_box()
    p.mouse.move(box["x"] + 5, box["y"] + 100)
    assert "23 Dec" in p.locator(".when").inner_text() and p.locator(".field li .fig").first.inner_text() == "0.00%"
    p.mouse.move(box["x"] + 5, box["y"] - 60)
    assert p.locator(".field li .fig").first.inner_text() == "+1.25%"
    p.click(".earlier summary")
    assert p.locator(".earlier .orders li").first.is_visible()


@pytest.mark.parametrize("width", [320, 390, 768, 1024, 1440])
def test_nothing_runs_off_the_side(race, width: int) -> None:
    p = race(json.loads(STANDING.read_text(encoding="utf-8")), width, "zh-HK")
    assert p.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0


def test_without_a_standing_it_says_where_to_look(race) -> None:
    assert "GitHub" in race(None).locator(".none").inner_text()
