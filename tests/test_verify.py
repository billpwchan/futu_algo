from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from rich.cells import cell_len
from rich.console import Console
from rich.text import Text

from futu_algo.backtest.simulator import Simulator, SymbolFeed, buy_and_hold
from futu_algo.cli import main
from futu_algo.config import ExecutionConfig, ExitRules, SizingConfig
from futu_algo.data import public
from futu_algo.data.public import PublicBars, PublicSource
from futu_algo.errors import StrategyError
from futu_algo.i18n import set_lang, t
from futu_algo.market.costs import (
    HKBrokerFees,
    HKCostModel,
    MarketCostModel,
    SimpleCostModel,
    USCostModel,
)
from futu_algo.market.instrument import Instrument
from futu_algo.strategy.base import Strategy, StrategyParams
from futu_algo.verify import VerifyEngine, VerifyRequest
from futu_algo.verify.card import render, wrap
from futu_algo.verify.share import card_name, save_png, share_svg
from tests.conftest import synthetic_bars

HK = "Asia/Hong_Kong"
MA_CROSS = "N:=5; M:=20;\nBUY: CROSS(MA(C,N),MA(C,M));\nSELL: CROSS(MA(C,M),MA(C,N));"


def _bars(n: int = 900, seed: int = 4, price: float = 50.0) -> pd.DataFrame:
    b = synthetic_bars(n, seed=seed, start="2019-01-02", price=price)
    b["adj"] = 1.0
    b["dividend"] = 0.0
    b["split"] = 1.0
    return b


class FakeSource(PublicSource):
    def __init__(self, frames: dict[str, pd.DataFrame], lots: dict[str, int], tmp: Path) -> None:
        super().__init__(tmp, offline=True)
        self.frames = frames
        self.lots = lots

    def daily(self, symbol: str, start: date, end: date | None = None) -> PublicBars:
        if symbol not in self.frames:
            raise public.DataError(f"{symbol}: none")
        f = self.frames[symbol]
        return PublicBars(f[f.index.date <= (end or date.max)], "eastmoney")

    def instruments(self, symbols: list[str]) -> dict[str, Instrument]:
        return {s: Instrument(s, lot_size=self.lots.get(s, 100), name="TEST", security_type="STOCK") for s in symbols}


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FUTU_ALGO_CACHE", str(tmp_path / "cache"))
    set_lang("zh-Hans")


def _engine(tmp_path: Path, **frames: pd.DataFrame) -> VerifyEngine:
    frames = {f"HK.{k[1:]}": v for k, v in frames.items()} or {"HK.00700": _bars()}
    frames.setdefault("HK.02800", _bars(seed=9, price=20))
    return VerifyEngine(FakeSource(frames, {}, tmp_path))


def _req(**kw: object) -> VerifyRequest:
    base: dict[str, object] = {"strategy": MA_CROSS, "symbols": ("00700",), "start": date(2019, 6, 1), "end": date(2022, 6, 1)}
    base.update(kw)
    return VerifyRequest(**base)  # type: ignore[arg-type]


def test_costs_close_the_gap_between_before_and_after(tmp_path: Path) -> None:
    v = _engine(tmp_path).run(_req())
    r = v.symbols[0]
    assert r.trades > 5
    assert r.gross - r.net == pytest.approx(r.costs.total, abs=1e-12)
    assert r.costs.stamp_duty > 0 and r.costs.broker > 0 and r.costs.slippage > 0
    assert r.costs.statutory > r.costs.stamp_duty
    assert r.edge_per_trade is not None and r.cost_per_trade is not None and r.cost_per_trade > 0
    assert v.lookahead_ok is True
    assert v.market is not None and v.market["symbol"] == "HK.02800"
    assert set(r.ticket_curve) == {"10000", "30000", "100000", "300000", "1000000"}
    assert r.ticket_curve["100000"] == pytest.approx(r.net)


def test_statutory_plan_charges_no_broker_fees(tmp_path: Path) -> None:
    v = _engine(tmp_path).run(_req(plan="statutory"))
    assert v.symbols[0].costs.broker == 0
    futu = _engine(tmp_path).run(_req())
    assert v.symbols[0].net > futu.symbols[0].net


def test_without_top_trades_compounds_the_rest(tmp_path: Path) -> None:
    r = _engine(tmp_path).run(_req()).symbols[0]
    assert r.without_top is not None and r.without_top > -1
    assert r.without_top <= r.net


def test_tickets_that_cannot_buy_a_lot_are_marked(tmp_path: Path) -> None:
    bars = _bars(price=400.0)  # one lot of 100 costs about HK$40,000
    r = _engine(tmp_path, _00700=bars).run(_req()).symbols[0]
    assert "10000" in r.ticket_never and "30000" in r.ticket_never
    assert "100000" not in r.ticket_never


def test_formula_without_sell_needs_hold(tmp_path: Path) -> None:
    eng = _engine(tmp_path)
    with pytest.raises(StrategyError, match="--hold"):
        eng.run(_req(strategy="BUY: CROSS(MA(C,5),MA(C,20));"))
    r = eng.run(_req(strategy="BUY: CROSS(MA(C,5),MA(C,20));", hold=5)).symbols[0]
    assert r.trades > 0


def test_variants_are_counted_per_universe(tmp_path: Path) -> None:
    eng = _engine(tmp_path)
    assert eng.run(_req()).variants_tried == 1
    assert eng.run(_req()).variants_tried == 1
    assert eng.run(_req(params={"N": 8})).variants_tried == 2


def test_several_stocks(tmp_path: Path) -> None:
    eng = _engine(tmp_path, _00700=_bars(seed=1), _00005=_bars(seed=2), _00939=_bars(seed=3))
    v = eng.run(_req(symbols=("700", "0005.HK", "HK.00939")))
    assert [r.symbol for r in v.symbols] == ["HK.00700", "HK.00005", "HK.00939"]
    s = v.summary()
    assert s["n"] == 3 and 0 <= s["beat_hold"] <= 3


@pytest.mark.parametrize("lang", ["en", "zh-Hans", "zh-Hant"])
def test_card_renders(tmp_path: Path, lang: str) -> None:
    set_lang(lang)
    v = _engine(tmp_path).run(_req())
    console = Console(record=True, width=88)
    render(v, console)
    text = console.export_text()
    words = {"en": ("Stamp duty", "Just holding"), "zh-Hans": ("印花税", "拿着不动"), "zh-Hant": ("印花稅", "拿著不動")}
    assert all(w in text for w in words[lang])
    assert "−" in text or "+" in text


@pytest.mark.parametrize("lang", ["en", "zh-Hans", "zh-Hant"])
def test_statement_bars_share_one_scale(tmp_path: Path, lang: str) -> None:
    set_lang(lang)
    v = _engine(tmp_path).run(_req())
    console = Console(record=True, width=80)
    render(v, console, detail=True)
    lines = console.export_text().splitlines()
    assert max(cell_len(line.rstrip()) for line in lines) <= 78
    assert any(t("verify.d.years") in line for line in lines)


def test_wrap_breaks_chinese_between_characters() -> None:
    text = Text("数据：Yahoo Finance，含分红和拆股。收盘出信号，次日开盘成交，最后一天全部卖出。")
    lines = wrap(text, 30).plain.split("\n")
    assert len(lines) > 1 and all(cell_len(x) <= 30 for x in lines)
    assert not any(x.startswith(("，", "。")) for x in lines)
    assert "Yahoo Finance" in wrap(text, 30).plain.replace("\n", "")


def test_share_image_draws_every_cost(tmp_path: Path) -> None:
    v = _engine(tmp_path).run(_req())
    svg = share_svg(v)
    assert svg.startswith("<svg") and "印花税" in svg and "拿着不动" in svg
    out = save_png(v, tmp_path / card_name(v))
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert card_name(v).startswith("00700")


def test_cli_prints_card_and_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    frames = {"HK.00700": _bars(), "HK.02800": _bars(seed=9, price=20)}
    monkeypatch.setattr(public, "PublicSource", lambda offline=False: FakeSource(frames, {}, tmp_path))
    assert main(["verify", MA_CROSS, "00700", "--start", "2019-06-01", "--end", "2022-06-01", "--lang", "en"]) == 0
    assert "Before costs" in capsys.readouterr().out
    card = tmp_path / "card.png"
    assert main(["verify", MA_CROSS, "00700", "--start", "2019-06-01", "--end", "2022-06-01", "--card", str(card)]) == 0
    assert card.exists() and str(card) in capsys.readouterr().out
    out = tmp_path / "v.json"
    assert main(["verify", "macd", "00700", "--start", "2019-06-01", "--end", "2022-06-01", "--json", "--out", str(out)]) == 0
    assert '"symbols"' in capsys.readouterr().out and out.exists()
    assert main(["verify", "X: ZIG(3,5); BUY: X>0; SELL: X<0;", "00700", "--lang", "en"]) == 2
    assert "future" in capsys.readouterr().err


# --------------------------------------------------------------------------- simulator


class _AlwaysLong(Strategy):
    name = "always_long_test"
    params_model = StrategyParams

    def indicators(self, bars: pd.DataFrame) -> pd.DataFrame:
        return pd.DataFrame(index=bars.index)

    def signals(self, bars: pd.DataFrame, ind: pd.DataFrame) -> pd.Series:
        return pd.Series(1.0, index=bars.index)


def _flat(n: int = 10, price: float = 10.0) -> pd.DataFrame:
    idx = pd.date_range("2024-01-02", periods=n, freq="B", tz=HK, name="time")
    f = pd.DataFrame({"open": price, "high": price, "low": price, "close": price, "volume": 1e6, "turnover": 1e7,
                      "adj": 1.0, "dividend": 0.0, "split": 1.0}, index=idx)
    return f


def _feed(bars: pd.DataFrame) -> SymbolFeed:
    strat = _AlwaysLong()
    ind, sig = strat.run(bars)
    return SymbolFeed(Instrument("HK.00700", 100), bars, ind, sig.to_numpy(float), 0, len(bars) - 1)


def _free() -> MarketCostModel:
    return MarketCostModel(SimpleCostModel(0.0, 0.0), USCostModel())


def test_dividends_are_paid_to_holders_and_splits_change_shares() -> None:
    bars = _flat()
    bars.loc[bars.index[4], "dividend"] = 0.5
    # A 2-for-1 split on day 7: the traded price halves, the holding doubles.
    bars.loc[bars.index[7]:, ["open", "high", "low", "close"]] = 5.0
    bars.loc[bars.index[7], "split"] = 2.0
    feed = _feed(bars)
    ex = ExecutionConfig(slippage_ticks=0, entry_requires_fresh_signal=False)
    book = Simulator([feed], _AlwaysLong(), _free(), capital=10_000, execution=ex, exits=ExitRules(),
                     sizing=SizingConfig(method="all_in", max_positions=1), name="t").run()
    # Bought 1,000 shares (10 lots) at 10 on day 1; dividend 0.5 x 1,000; then 2,000 shares at 5.
    assert book.equity.iloc[-1] == pytest.approx(10_000 + 500)
    assert book.equity.iloc[6] == pytest.approx(book.equity.iloc[8])
    hold = buy_and_hold([feed], _free(), 10_000, ex, pd.DatetimeIndex(book.equity.index))
    assert hold.iloc[-1] == pytest.approx(10_500)


def test_slippage_is_recorded_on_fills() -> None:
    bars = _flat(6)
    bars["high"], bars["low"] = 10.5, 9.5  # room for the fill to slip inside the bar
    feed = _feed(bars)
    ex = ExecutionConfig(slippage_ticks=1, liquidate_at_end=True, entry_requires_fresh_signal=False)
    costs = MarketCostModel(HKCostModel(HKBrokerFees()), USCostModel())
    book = Simulator([feed], _AlwaysLong(), costs, capital=10_000, execution=ex, exits=ExitRules(),
                     sizing=SizingConfig(method="all_in", max_positions=1), name="t").run()
    buy, sell = book.fills
    tick = 0.01  # HK spread table: HK$0.50 to HK$10.00 trades in 0.01 steps
    assert buy.price == pytest.approx(10 + tick) and buy.slippage == pytest.approx(tick * buy.quantity)
    assert sell.price == pytest.approx(10 - tick) and sell.slippage == pytest.approx(tick * sell.quantity)
    trade = book.trades[0]
    assert trade.slippage == pytest.approx(buy.slippage + sell.slippage)
    total = book.total_fees + trade.slippage
    assert 10_000 - book.equity.iloc[-1] == pytest.approx(total)
    assert np.isfinite(total)


def test_us_symbols_are_refused_for_now(tmp_path: Path) -> None:
    from futu_algo.errors import ConfigError

    with pytest.raises(ConfigError, match="AAPL"):
        _engine(tmp_path).run(_req(symbols=("AAPL",)))


# --------------------------------------------------------------------------- universes


def _members(monkeypatch: pytest.MonkeyPatch) -> None:
    from futu_algo.verify import board
    from futu_algo.verify import engine as eng
    from futu_algo.verify.universe import Universe, Window

    u = Universe(
        "hsi",
        (
            Window("HK.00700", date(2019, 1, 1), date(2022, 6, 30), 100, "Tencent", "騰訊控股", "腾讯控股"),
            Window("HK.00005", date(2020, 3, 9), date(2021, 6, 4), 400, "HSBC", "滙豐控股", "汇丰控股"),
            Window("HK.01999", date(2019, 1, 1), date(2020, 9, 4), 500, "Gone Co", "已退", "已退"),
        ),
        date(2019, 1, 1),
        date(2022, 6, 30),
    )
    monkeypatch.setattr(eng, "load_universe", lambda key: u)
    monkeypatch.setattr(board, "load_universe", lambda key: u)


def test_universe_trades_each_stock_only_while_in_the_index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _members(monkeypatch)
    eng = _engine(tmp_path, _00700=_bars(seed=1), _00005=_bars(seed=2), _01999=_bars(seed=3))
    v = eng.run(VerifyRequest(strategy=MA_CROSS, symbols=(), universe="hsi",
                              start=date(2019, 6, 1), end=date(2022, 6, 1)))
    p = v.pooled
    assert p is not None and p.stocks == 3 and p.windows == 3
    hsbc = next(r for r in v.symbols if r.symbol == "HK.00005")
    assert hsbc.first_day >= "2020-03-09" and hsbc.last_day <= "2021-06-04"
    gone = next(r for r in v.symbols if r.symbol == "HK.01999")
    assert gone.last_day <= "2020-09-04"
    assert p.stock_years == pytest.approx(sum(r.years for r in v.symbols))
    assert p.gross - p.net == pytest.approx(p.costs.total, abs=1e-12)
    assert p.costs.stamp_duty > 0 and p.trades_per_year > 0
    assert 0 <= p.beat_hold <= 3
    assert v.to_dict()["pooled"]["costs"]["total"] == pytest.approx(p.costs.total)


def test_universe_statement_renders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _members(monkeypatch)
    v = _engine(tmp_path, _00700=_bars(seed=1), _00005=_bars(seed=2), _01999=_bars(seed=3)).run(
        VerifyRequest(strategy=MA_CROSS, symbols=(), universe="hsi"))
    out = Console(width=90, record=True, color_system=None)
    render(v, out, detail=True)
    text = out.export_text()
    assert "恒生指数成分股，按当时的名单" in text and "年化" in text
    assert "3 只股票" in text and "被剔除前一天全部卖出" in text


def test_missing_members_are_named(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _members(monkeypatch)
    v = _engine(tmp_path, _00700=_bars(seed=1), _00005=_bars(seed=2)).run(
        VerifyRequest(strategy=MA_CROSS, symbols=(), universe="hsi"))
    assert v.pooled is not None and v.pooled.missing == ["HK.01999"]
    assert any("1 只成分股在公开数据里没有日线" in w for w in v.warnings)


def test_a_code_given_to_a_later_company_counts_as_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _members(monkeypatch)
    later = synthetic_bars(600, seed=3, start="2021-01-04", price=30.0)
    later["adj"], later["dividend"], later["split"] = 1.0, 0.0, 1.0
    v = _engine(tmp_path, _00700=_bars(seed=1), _00005=_bars(seed=2), _01999=later).run(
        VerifyRequest(strategy=MA_CROSS, symbols=(), universe="hsi"))
    assert v.pooled is not None and v.pooled.missing == ["HK.01999"]
    assert all(r.symbol != "HK.01999" for r in v.symbols)


def test_board_ranks_entries_and_writes_the_page(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from futu_algo.verify import board

    _members(monkeypatch)
    folder = tmp_path / "board"
    (folder / "strategies").mkdir(parents=True)
    (folder / "board.yaml").write_text("universe: hsi\nstart: 2019-06-01\nend: 2022-06-01\n")
    (folder / "strategies" / "ma.yaml").write_text(
        "name: 均线\nauthor: someone\nformula: |\n  BUY: CROSS(MA(C,5),MA(C,20));\n  SELL: CROSS(MA(C,20),MA(C,5));\n"
    )
    (folder / "strategies" / "rsi.yaml").write_text("name: RSI\nauthor: futu-algo\nstrategy: rsi\n")
    (folder / "strategies" / "bad.yaml").write_text("name: 坏的\nauthor: x\nformula: 'BUY: FOO(C);'\n")
    frames = {"HK.00700": _bars(seed=1), "HK.00005": _bars(seed=2), "HK.01999": _bars(seed=3),
              "HK.02800": _bars(seed=9, price=20)}
    results = board.run(folder, FakeSource(frames, {}, tmp_path))
    assert [r["slug"] for r in results["entries"]] == sorted(
        ["ma", "rsi"], key=lambda s: -next(r["net"] for r in results["entries"] if r["slug"] == s))
    assert "bad" in results["failed"]
    top = results["entries"][0]
    assert top["gross"] - top["net"] == pytest.approx(top["costs"]["total"], abs=1e-12)
    assert set(top["judgment"]) == {"zh-Hans", "zh-Hant", "en"}
    board.write(folder, results)
    page = (folder / "README.md").read_text()
    assert "# 港股策略榜" in page and "[均线](strategies/ma.yaml)" in page
    assert '"entries"' in (folder / "results.json").read_text()


def test_board_entries_are_checked(tmp_path: Path) -> None:
    from futu_algo.errors import ConfigError
    from futu_algo.verify.board import load_entry

    bad = tmp_path / "x.yaml"
    bad.write_text("name: x\nauthor: y\nformula: 'BUY: C>1;'\nstrategy: macd\n")
    with pytest.raises(ConfigError, match="exactly one"):
        load_entry(bad)
    bad.write_text("name: x\nformula: 'BUY: C>1;'\n")
    with pytest.raises(ConfigError, match="author"):
        load_entry(bad)


def test_cli_wants_symbols_or_a_universe(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["verify", "macd"]) == 2
    assert "--universe hsi" in capsys.readouterr().err
    assert main(["verify", "macd", "700", "--universe", "hsi"]) == 2


def test_hsi_membership_file_is_consistent() -> None:
    from futu_algo.verify.universe import load

    u = load("hsi")
    assert u.known_from <= date(2016, 1, 1)
    for day in (date(2016, 1, 4), date(2020, 6, 1), date(2025, 12, 31)):
        live = [w for w in u.windows if w.start <= day <= w.end]
        assert len({w.symbol for w in live}) == len(live)
    start, end = u.default_period()
    assert end.month == 12 and end.day == 31 and (end.year - start.year) == 9
