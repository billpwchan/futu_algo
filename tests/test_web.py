from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from futu_algo.app import wait_for
from futu_algo.backtest.runner import build_cost_model
from futu_algo.config import CostsConfig
from futu_algo.demo import build_demo_app
from futu_algo.live.statement import build_statement
from futu_algo.market.instrument import Instrument
from futu_algo.web.server import create_app

from .conftest import HK_TZ
from .test_verify import MA_CROSS, FakeSource, _bars

H = {"X-Futu-Algo": "1"}


@pytest.fixture
def demo(tmp_path, monkeypatch):
    monkeypatch.setenv("FUTU_ALGO_CACHE", str(tmp_path / "cache"))
    start = pd.Timestamp("2024-06-12 10:00", tz=HK_TZ).to_pydatetime()
    app, _opend, _clock = build_demo_app(tmp_path / "work", speed=60, start=start)
    app.start_services(scheduler=False)
    yield app
    app.shutdown()


@pytest.fixture
def source(tmp_path):
    return FakeSource({"HK.00700": _bars(), "HK.00005": _bars(seed=7, price=60), "HK.02800": _bars(seed=9, price=20)}, {}, tmp_path)


@pytest.fixture
def client(demo, source):
    return TestClient(create_app(demo, token="", allowed_hosts=["testserver"], source=source))


def _verify(client, **kw):
    body = {"strategy": MA_CROSS, "symbols": ["700"], "start": "2019-06-01", "end": "2022-06-01", "lang": "zh-Hans"}
    body.update(kw)
    return client.post("/api/verify", headers=H, json=body)


# ------------------------------------------------------------------ serving and guards


def test_page_and_static_files(client):
    page = client.get("/")
    assert page.status_code == 200 and "text/html" in page.headers["content-type"]
    assert "script-src 'self'" in page.headers["content-security-policy"]
    for path in ("/static/js/app.js", "/static/js/verify.js", "/static/js/run.js", "/static/app.css",
                 "/static/fonts/futu-algo-Figures-Bold.woff2"):
        assert client.get(path).status_code == 200, path
    st = client.get("/api/status").json()
    assert st["trading"]["env"] == "SIMULATE" and st["engine"] is None


def test_mutations_need_the_csrf_header(client):
    assert client.post("/api/engine/start").status_code == 403
    assert client.post("/api/verify", json={"strategy": "macd", "symbols": ["700"]}).status_code == 403


def test_only_local_or_configured_hosts_are_served(demo):
    c = TestClient(create_app(demo, token=""), base_url="http://127.0.0.1:8765")
    assert c.get("/api/status").status_code == 200
    for host in ("localhost:8765", "[::1]:8765", "127.0.0.1"):
        assert c.get("/api/status", headers={"Host": host}).status_code == 200, host
    for host in ("attacker.example", "attacker.example:8765", "127.0.0.1.attacker.example", ""):
        for path in ("/api/status", "/api/health", "/"):
            assert c.get(path, headers={"Host": host}).status_code == 400, (host, path)
    assert c.post("/api/engine/start", headers={**H, "Host": "attacker.example"}).status_code == 400
    assert demo.engine is None
    # The TestClient's default host is not allowed unless passed in; web.allowed_hosts adds names.
    assert TestClient(create_app(demo, token="")).get("/api/status").status_code == 400
    demo.cfg.web.allowed_hosts = ["Console.LAN"]
    assert TestClient(create_app(demo, token=""), base_url="http://console.lan:8765").get("/api/status").status_code == 200


def test_cross_site_origin_cannot_mutate(demo):
    c = TestClient(create_app(demo, token=""), base_url="http://127.0.0.1:8765")
    for origin in ("http://attacker.example", "http://127.0.0.1.attacker.example:8765", "null"):
        r = c.post("/api/engine/start", headers={**H, "Origin": origin})
        assert r.status_code == 403, origin
    assert demo.engine is None
    assert c.get("/api/status", headers={"Origin": "http://attacker.example"}).status_code == 200  # reads are not mutations
    # Same-origin requests get through the guard; halting a stopped engine is then refused on its merits.
    for origin in ("http://127.0.0.1:8765", "http://localhost:8765", "http://[::1]:8765"):
        assert c.post("/api/engine/halt", headers={**H, "Origin": origin}, json={}).status_code == 409, origin
    assert c.post("/api/engine/halt", headers=H, json={}).status_code == 409  # no Origin header


def test_token_is_enforced(demo):
    c = TestClient(create_app(demo, token="s3cret", allowed_hosts=["testserver"]))
    assert c.get("/api/status").status_code == 401
    assert c.get("/api/verify/strategies").status_code == 401
    assert c.get("/api/status", headers={"Authorization": "Bearer s3cret"}).status_code == 200
    assert c.get("/api/health").status_code == 200
    r = c.get("/?token=s3cret")
    assert "futu_algo_token" in r.headers.get("set-cookie", "")


# ------------------------------------------------------------------ verify


def test_strategies_are_listed_in_the_asked_language(client):
    zh = client.get("/api/verify/strategies?lang=zh-Hans").json()
    en = client.get("/api/verify/strategies?lang=en").json()
    names = {s["name"] for s in zh}
    assert {"macd", "kdj", "ma_cross"} <= names and "formula" not in names
    macd_zh = next(s for s in zh if s["name"] == "macd")
    macd_en = next(s for s in en if s["name"] == "macd")
    assert macd_zh["title"] != macd_en["title"]
    assert macd_zh["params"] and all(p["label"] and isinstance(p["value"], (int, float)) for p in macd_zh["params"])


def test_stock_codes_resolve(client):
    found = client.get("/api/verify/stocks", params={"codes": "700，hk.5 AAPL 12x"}).json()
    assert [f["symbol"] for f in found] == ["HK.00700", "HK.00005", None, None]
    assert [f["reason"] for f in found] == [None, None, "hk_only", "unknown"]


def test_verify_returns_the_statement_and_its_view(client):
    r = _verify(client)
    assert r.status_code == 200, r.text
    out = r.json()
    row = out["verdict"]["symbols"][0]
    assert row["symbol"] == "HK.00700" and row["trades"] > 0
    costs = row["costs"]
    assert row["gross"] - row["net"] == pytest.approx(costs["total"], abs=1e-9)
    stock = out["view"]["stocks"][0]
    assert stock["hero"]["figure"] and stock["hero"]["caption"] and stock["judgment"]
    assert stock["basis"].startswith("平均每个来回")
    assert stock["titles"]["curves"].startswith("最大回撤") and "跑赢拿着不动" in stock["titles"]["years"]
    assert out["view"]["labels"]["stamp"] == "印花税"
    assert _verify(client, lang="en").json()["view"]["labels"]["stamp"] == "Stamp duty"


def test_verify_with_my_broker_costs_more_when_the_broker_does(client):
    futu = _verify(client).json()["verdict"]["symbols"][0]
    dear = _verify(client, plan="custom", commission=0.25, min_commission=50, platform_fee=30).json()["verdict"]["symbols"][0]
    assert dear["costs"]["broker"] > futu["costs"]["broker"]
    assert dear["net"] < futu["net"]


def test_formula_errors_come_back_as_422(client):
    r = _verify(client, strategy="BUY: CROSS(MA(C,5);\nSELL: 1;")
    assert r.status_code == 422 and r.json()["detail"]
    assert r.json()["field"] == "formula"
    assert _verify(client, symbols=[]).status_code == 422
    missing = _verify(client, symbols=["9999"])
    assert missing.status_code == 422 and "field" not in missing.json()
    assert missing.json()["detail"].startswith("09999 在这段期间没有日线")
    assert _verify(client, slippage_ticks=50).status_code == 422


def test_share_card_is_a_png_named_for_the_stock(client):
    out = _verify(client).json()
    url = f"/api/verify/{out['id']}/card.png"
    for theme in ("paper", "ink"):
        r = client.get(url, params={"symbol": "HK.00700", "theme": theme, "lang": "zh-Hant"})
        assert r.status_code == 200 and r.headers["content-type"] == "image/png"
        assert r.content[:8] == b"\x89PNG\r\n\x1a\n"
        assert "filename*=UTF-8''" in r.headers["content-disposition"]
    assert client.get(url, params={"theme": "neon"}).status_code == 404
    assert client.get(url, params={"symbol": "HK.09988"}).status_code == 404
    assert client.get("/api/verify/nope/card.png").status_code == 404


# ------------------------------------------------------------------ run


def test_run_view_before_and_after_the_engine_starts(client, demo):
    view = client.get("/api/run?lang=en").json()
    assert view["configured"] and view["demo"] and view["engine"] is None
    assert view["judgment"] is None and view["statement"]["trades"] == []
    assert view["strategy"]["title"] and view["labels"]["net"] == "After costs"
    assert set(view["symbols"]) == set(demo.cfg.trading.symbols)

    assert client.post("/api/engine/halt", headers=H, json={}).status_code == 409  # not running
    assert client.post("/api/engine/start", headers=H).json()["state"] == "running"
    assert wait_for(lambda: client.get("/api/account").json()["account"] is not None, 10)
    assert client.post("/api/engine/halt", headers=H, json={"reason": "paused from the console"}).json()["halted"]
    view = client.get("/api/run?lang=zh-Hans").json()
    assert view["engine"]["halted"] and view["halt"] == "在控制台暂停"
    assert view["working"] == client.get("/api/orders", params={"open_only": True}).json()
    client.post("/api/engine/resume", headers=H)
    assert client.post("/api/engine/flatten", headers=H, json={}).status_code == 200
    assert client.post("/api/engine/cancel-all", headers=H).status_code == 200
    for path in ("/api/orders", "/api/fills", "/api/signals?actions_only=true", "/api/intents", "/api/equity", "/api/events"):
        assert client.get(path).status_code == 200, path
    st = client.get("/api/run").json()["statement"]
    assert st["net"] == pytest.approx(st["gross"] - st["stamp"] - st["exchange"] - st["broker"] - st["slippage"], abs=1e-6)
    client.post("/api/engine/stop", headers=H)
    assert demo.engine.state == "stopped"


def test_run_statement_reconciles_with_its_fills():
    inst = Instrument("HK.00700", lot_size=100, name="T", security_type="STOCK")
    fills = [
        {"time": "2024-06-12T10:01:00+08:00", "symbol": "HK.00700", "side": "BUY", "quantity": 100, "price": 10.1, "reference": 10.0},
        {"time": "2024-06-13T10:01:00+08:00", "symbol": "HK.00700", "side": "SELL", "quantity": 100, "price": 10.9, "reference": 11.0},
        {"time": "2024-06-13T11:00:00+08:00", "symbol": "HK.00700", "side": "BUY", "quantity": 200, "price": 11.0, "reference": None},
    ]
    st = build_statement(fills, build_cost_model(CostsConfig()), lambda s: inst, {"HK.00700": 11.5})
    # Paid 0.1 over each signal's close on the way in and got 0.1 under it on the way out.
    assert st.slippage == pytest.approx(20.0)
    fees = st.stamp + st.exchange + st.broker
    assert st.stamp > 0 and st.exchange > 0 and st.broker > 0
    assert st.net == pytest.approx(-1010 + 1090 - 2200 + 200 * 11.5 - fees)
    assert st.gross == pytest.approx(st.net + fees + st.slippage)
    assert st.hold == pytest.approx(1000 * (11.5 / 10.0 - 1))
    assert st.invested == pytest.approx(1000)
    assert st.round_trips == 1 and st.since == fills[0]["time"]
    assert [h.quantity for h in st.holdings] == [200]
    assert [t.side for t in st.trades] == ["BUY", "SELL", "BUY"]  # newest first
    assert st.trades[0].reference is None


def test_console_opens_without_a_config(tmp_path, monkeypatch, source):
    from futu_algo.app import App
    from futu_algo.config import parse_config

    monkeypatch.setenv("FUTU_ALGO_CACHE", str(tmp_path / "cache"))
    app = App(parse_config({}, base_dir=tmp_path))
    c = TestClient(create_app(app, token="", allowed_hosts=["testserver"], source=source))
    view = c.get("/api/run").json()
    assert not view["configured"] and not view["demo"] and view["statement"]["trades"] == []
    assert _verify(c).status_code == 200
    app.shutdown()


def test_dates_default_to_ten_years(client):
    r = client.post("/api/verify", headers=H, json={"strategy": MA_CROSS, "symbols": ["700"], "end": str(date(2022, 6, 1))})
    assert r.status_code == 200, r.text
    # Ten years back from 2022 reaches past the first bar, so the run starts with the data.
    assert r.json()["verdict"]["start"] < "2019-03-01"
