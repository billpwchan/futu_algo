"""Browser tests: playing on the race's page by hand, through a model, and from a fork. GitHub and OpenRouter are
answered by the tests, and the season is invented."""

from __future__ import annotations

import base64
import json
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest

from futu_algo.race.account import Account, Season
from futu_algo.race.material import Material, prompt
from futu_algo.race.standing import write
from futu_algo.review.table import PriceTables
from tests.e2e.test_review_page import browser, site  # noqa: F401
from tests.test_race import DAYS, table

pytestmark = pytest.mark.e2e
NEXT = "2026-12-09"
MARKET: dict[str, list[float | None]] = {
    "NVDA": [100, 104, 103, 106, 99, 98], "AAPL": [200, 201, 203, 202, 206, 208], "COST": [900, 905, 910, 915, 940, 950],
    "VOO": [600, 603, 604, 602, 606, 609], "XOM": [50, 50, 51, 52, 52, 53]}
NAMES = {"NVDA": "Nvidia", "AAPL": "Apple Inc.", "COST": "Costco", "XOM": "ExxonMobil"}
CORS = {"access-control-allow-origin": "*", "access-control-allow-headers": "*"}
KEEP = "futu-algo.race.rehearsal"


@pytest.fixture(scope="module")
def data(tmp_path_factory) -> dict[str, Path]:
    """The files of the page as the site's build writes them, with players from forks and without."""
    work = tmp_path_factory.mktemp("race")
    tables, race, forks = work / "tables", work / "race" / "rehearsal", work / "players"
    tables.mkdir()
    (tables / "prices-2026.bin").write_bytes(table({s: [r[0], r[-1]] for s, r in MARKET.items()}, ["2025-12-31", DAYS[-1]]))
    (tables / "closes-2026-12.bin").write_bytes(table(MARKET, DAYS))
    (race / NEXT).mkdir(parents=True)
    (race / "season.json").write_text(json.dumps({"name": "rehearsal", "start": DAYS[0], "end": "2026-12-31", "cash": 500.0, "shares": {"NVDA": 497, "AAPL": 249},
                                                  "players": [{"id": "claude", "name": "Claude", "maker": "Anthropic"}]}))
    rows = [[s, NAMES.get(s, "S&P 500"), "Fund" if s == "VOO" else "Sector", r[-1], 0.5, w, None, None, 12.5]
            for (s, r), w in zip(MARKET.items(), (-5.8, 3.0, 4.0, 1.0, 2.0), strict=True)]
    (race / NEXT / "material.json").write_text(Material("rehearsal", date.fromisoformat(NEXT), date.fromisoformat(DAYS[-1]), "", rows, []).to_json())
    (race / NEXT / "claude.json").write_text(json.dumps({"orders": [{"side": "sell", "symbol": "NVDA", "shares": 5, "why": {"en": "It fell."}}], "note": {}}))
    (forks / "rehearsal").mkdir(parents=True)
    for i, day in enumerate(DAYS[1:]):
        players = {f"player-{n:02}": {"repo": f"player-{n:02}/futu_algo", "sha": "x", "kind": "code" if n % 2 else "model", "model": "glm-5.3",
                                      "words": "<img src=x onerror=alert(1)>" if n == 19 else "", "refused": [],
                                      "orders": [{"side": "sell", "symbol": "NVDA", "shares": 10 * n + 1}] if i == 1 else []} for n in range(20)}
        (forks / "rehearsal" / f"{day}.json").write_text(json.dumps({"session": day, "final": True, "players": players}))
    found = PriceTables(tables)
    write(race, found, work / "alone")
    write(race, found, work / "many", forks)
    return {"alone": work / "alone", "many": work / "many"}


@pytest.fixture
def play(site, browser, data):  # noqa: F811
    """Opens the page at a time, with what the visitor kept there before."""
    problems: list[str] = []
    contexts = []

    def go(kind: str = "alone", at: str = "2026-12-09T10:00:00Z", kept: dict[str, Any] | None = None, locale: str = "zh-CN", width: int = 1280, routes=()):
        c = browser.new_context(viewport={"width": width, "height": 800}, locale=locale, has_touch=width < 700)
        contexts.append(c)
        c.route("**/race/data/*", lambda r: r.fulfill(path=data[kind] / r.request.url.rsplit("/", 1)[1]))
        c.route("https://github.com/**", lambda r: r.abort())
        for pattern, answer in routes:
            c.route(pattern, answer)
        p = c.new_page()
        p.set_default_timeout(8000)
        p.on("pageerror", lambda e: problems.append(str(e)))
        p.clock.install(time=at)
        p.goto(site + "race/")
        if kept:
            p.evaluate("([k, v]) => localStorage.setItem(k, v)", [KEEP, json.dumps(kept)])
            p.reload()
        p.wait_for_selector("#you .strip")
        return p

    yield go
    for c in contexts:
        c.close()
    assert problems == []


def field(p) -> list[list[str]]:
    return [x.split("\n") for x in p.locator(".field li").all_inner_texts()]


def test_sell_by_pressing_buy_by_name_and_it_is_kept(play) -> None:
    p = play()
    assert ["你", "上场"] in field(p)
    about = p.locator("#you .deal + .about")
    p.click("#you .strip button:has-text('NVDA')")
    assert p.input_value(".deal [name=n]") == "497" and "英伟达" in about.inner_text()
    p.fill(".deal [name=n]", "210")
    p.click(".deal button")
    assert about.inner_text().startswith("还有 US$21,0")
    p.fill(".deal [name=symbol]", "好市多")
    p.press(".deal [name=symbol]", "ArrowDown")
    p.press(".deal [name=symbol]", "Enter")
    assert p.input_value(".deal [name=symbol]") == "COST" and p.input_value(".deal [name=n]") == "22"
    p.fill(".deal [name=n]", "40")
    p.click(".deal button")
    assert "wrong" in about.get_attribute("class") and about.inner_text() == "现金不够，先卖一只。" and p.input_value(".deal [name=n]") == "22"
    p.click(".deal button")
    assert p.locator("#you .strip .new").inner_text() == "COST"
    p.reload()
    p.wait_for_selector("#you .orders li")
    assert p.locator("#you .orders b.fig").all_inner_texts() == ["210 股", "22 股"] and ["你", "0.00%"] in field(p)
    p.click("#you .out >> nth=1")
    assert p.locator("#you .orders li").count() == 1
    p.click("#you .kept .link")
    assert p.locator("#you .orders li").count() == 2


def test_one_stock_is_a_quarter_at_most(play) -> None:
    p = play(kept={"orders": {NEXT: [{"side": "sell", "symbol": "NVDA", "shares": 497}]}, "said": {}})
    p.select_option(".deal [name=do]", "buy")
    p.fill(".deal [name=symbol]", "XOM")
    worth = 500 + 497 * 98 + 249 * 208
    assert p.input_value(".deal [name=n]") == str(int(worth / 4 / 53))
    p.fill(".deal [name=n]", "700")
    p.click(".deal button")
    assert p.locator("#you .about.wrong").inner_text() == "买一只股票，最多到组合的四分之一。"


def test_the_next_day_the_visitor_is_on_the_chart(play) -> None:
    p = play(kept={"orders": {DAYS[3]: [{"side": "sell", "symbol": "NVDA", "shares": 497}, {"side": "buy", "symbol": "VOO", "shares": 80}]}, "said": {}})
    names = [x[0] for x in field(p)]
    you = float(next(x[1] for x in field(p) if x[0] == "你").rstrip("%"))
    # Out of Nvidia at 106, before it fell to 98; the fund rose from 602 to 609.
    assert names.index("你") < names.index("别动") and you == pytest.approx(100 * (497 * 8 + 80 * 7) / 100000, abs=0.03)
    assert p.locator(".earlier .gist", has_text="−NVDA +VOO").count() == 1
    assert p.locator("#you .strip button.new").inner_text() == "VOO"


def test_too_late_for_this_session(play) -> None:
    p = play(at="2026-12-09T20:50:00Z", kept={"orders": {NEXT: [{"side": "sell", "symbol": "NVDA", "shares": 7}]}, "said": {}}, locale="en-US")
    p.wait_for_selector("#you .orders li")
    assert p.locator(".deal").count() == 0 and "Too late" in p.inner_text("#you") and p.locator("#you .out").count() == 0


def test_a_model_decides_on_the_visitors_own_account(play, data) -> None:
    seen: dict[str, Any] = {"asked": []}

    def auth(r) -> None:
        seen["auth"] = {k: v[0] for k, v in parse_qs(urlparse(r.request.url).query).items()}
        r.fulfill(status=302, headers={"location": f"{seen['auth']['callback_url']}?code=once&state={seen['auth']['state']}"})

    def api(r) -> None:
        if r.request.method == "OPTIONS":
            r.fulfill(status=204, headers=CORS)
        elif r.request.url.endswith("/auth/keys"):
            seen["exchange"] = r.request.post_data_json
            r.fulfill(json={"key": "for-this-test"}, headers=CORS)
        else:
            seen["asked"].append(r.request.post_data_json)
            if len(seen["asked"]) == 1:
                r.fulfill(status=429, json={"error": {"code": 429, "message": "free-models-per-day"}}, headers=CORS)
                return
            said = {"orders": [{"side": "sell", "symbol": "nvda", "shares": 497, "why": {"zh": "跌得最多。"}}, {"side": "buy", "symbol": "ZZZ", "shares": 1}],
                    "note": {"zh": "照你说的办。"}}
            text = f"Well {{...}}\n```json\n{json.dumps(said)}\n```"
            r.fulfill(json={"model": "z-ai/glm-5.3:free", "choices": [{"message": {"content": text}}]}, headers=CORS)

    p = play(routes=[("https://openrouter.ai/auth**", auth), ("https://openrouter.ai/api/**", api)])
    p.fill(".talk textarea", "只买跌得最惨的")
    p.click(".talk button[type=submit]")
    p.wait_for_selector("#you .about.wrong")
    assert "?" not in p.url and p.input_value(".talk textarea") == "只买跌得最惨的" and "免费次数" in p.inner_text("#you .about.wrong")
    assert seen["exchange"]["code"] == "once" and seen["auth"]["code_challenge_method"] == "S256"
    p.click(".talk button[type=submit]")
    p.wait_for_selector("#you .orders li")
    you = p.inner_text("#you")
    assert "GLM 5.3" in you and "跌得最多。" in you and "照你说的办。" in you and "没有照做" in you
    season = Season.of(json.loads((data["alone"] / "season.json").read_text(encoding="utf-8")))
    paper = Material.read((data["alone"] / "material.json").read_text(encoding="utf-8"))
    assert seen["asked"][1]["messages"][0]["content"] == prompt(paper, season, Account(season.cash, dict(season.shares)), words="只买跌得最惨的")


def test_a_code_nobody_asked_for_is_not_used(play, site) -> None:  # noqa: F811
    p = play()
    p.goto(site + "race/?code=somebody-elses&state=x")
    p.wait_for_selector(".deal")
    assert "?" not in p.url and p.evaluate("localStorage.getItem('futu-algo.openrouter')") is None


def test_everybody_around_do_nothing(play) -> None:
    p = play("many", locale="en-US")
    rows = p.locator(".everybody tbody tr")
    assert rows.count() < 21 and p.locator(".everybody .nothing").count() == 1 and "players are ahead" in p.inner_text(".everybody h2")
    p.click(".everybody .link")
    assert rows.count() == 22 and "<img src=x" in p.inner_text(".everybody") and p.locator(".track .luck").count() == 1
    assert len(field(p)) == 6 and p.locator(".track .one").count() == 18


@pytest.mark.parametrize("width", [320, 375, 768])
def test_nothing_runs_off_the_side(play, width: int) -> None:
    p = play("many", width=width, locale="zh-HK")
    p.click("#you .strip button >> nth=0")
    p.click(".deal button")
    p.click(".deal [name=symbol]")
    assert p.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0
    assert p.locator(".deal button").bounding_box()["y"] == pytest.approx(p.locator(".deal [name=symbol]").bounding_box()["y"], abs=8)


@pytest.mark.parametrize("step", [0, 1, 2, 3])
def test_the_steps_of_a_fork_are_ticked_off(play, step: int) -> None:
    answer = {"model": "gemini-helium", "orders": [{"side": "buy", "symbol": "VOO", "shares": 3, "why": {"zh": "现金太多。"}}]}

    def github(r) -> None:
        if r.request.url.endswith("/futu_algo"):
            r.fulfill(status=200 if step else 404, json={"fork": True, "source": {"full_name": "billpwchan/futu_algo"}}, headers=CORS)
        elif r.request.url.endswith("/workflows"):
            r.fulfill(json={"workflows": [{"path": ".github/workflows/play.yml", "state": "active" if step > 1 else "disabled_fork"}]}, headers=CORS)
        elif step == 3:
            r.fulfill(json={"content": base64.encodebytes(json.dumps(answer).encode()).decode()}, headers=CORS)
        else:
            r.fulfill(status=404, json={}, headers=CORS)

    p = play(routes=[("https://api.github.com/**", github)])
    p.fill(".login input", "https://github.com/octo-lin/futu_algo")
    p.click(".login button")
    p.wait_for_selector(".todo a[href^='https://github.com/octo-lin/']")
    p.wait_for_function("n => document.querySelectorAll('.todo .done').length === n", arg=[0, 1, 2, 4][step])
    assert p.locator(".todo a[href^='https://github.com/octo-lin/futu_algo/']").count() == 4
    assert ("现金太多。" in p.inner_text(".enter")) == (step == 3) and ("还没有" in p.inner_text(".enter")) == (step == 0)
