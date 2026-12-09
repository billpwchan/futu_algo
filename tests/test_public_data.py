from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from futu_algo.data import public
from futu_algo.data.public import PublicSource, _affine_events, _frame_from_events
from futu_algo.data.schema import signal_bars
from futu_algo.verify.engine import user_symbol

HK = "Asia/Hong_Kong"


def _tdx_adjusted(raw: np.ndarray, actions: list[tuple[int, float, float]]) -> np.ndarray:
    """通达信-style 前复权: each earlier price p becomes a*p + b, for every later action in order."""
    out = raw.astype(float).copy()
    for j in range(len(raw)):
        p = raw[j]
        for i, a, b in actions:
            if j < i:
                p = a * p + b
        out[j] = p
    return np.round(out, 3)


def _walk(n: int, seed: int = 3, start: float = 50.0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return np.round(start * np.exp(np.cumsum(rng.normal(0, 0.015, n))), 2)


def test_recovers_dividend_split_and_in_specie_distribution() -> None:
    n = 400
    raw = _walk(n)
    raw[150:] = np.round(raw[150:] - 1.2, 2)  # cash dividend of 1.20 goes ex on day 150
    raw[250:] = np.round(raw[250:] / 5, 2)  # 1 share becomes 5 on day 250
    # Distribution worth 3% of the price, which East Money writes as a ratio, not a cash amount.
    actions = [(150, 1.0, -1.2), (250, 0.2, 0.0), (330, 0.97, 0.0)]
    adjusted = _tdx_adjusted(raw, actions)
    events = _affine_events(raw, adjusted)
    days = sorted(i for i, _, _ in events)
    assert days == [150, 250, 330]

    idx = pd.date_range("2020-01-01", periods=n, freq="B", tz=HK, name="time")
    ohlcv = np.column_stack([raw, raw, raw, raw, np.full(n, 1e6), raw * 1e6])
    frame = _frame_from_events(idx, ohlcv, events)
    assert frame["split"].iloc[250] == pytest.approx(5.0, rel=1e-3)
    assert frame["dividend"].iloc[150] == pytest.approx(1.2, abs=0.01)
    assert frame["dividend"].iloc[330] == pytest.approx(0.03 * raw[329], rel=0.02)
    assert (frame["split"].drop(frame.index[250]) == 1.0).all()
    # The adjusted series is continuous across every action.
    total = frame["close"] * frame["adj"]
    for i in (150, 250, 330):
        expected = (raw[i] * frame["split"].iloc[i] + frame["dividend"].iloc[i] * frame["split"].iloc[i]) / raw[i - 1]
        assert total.iloc[i] / total.iloc[i - 1] == pytest.approx(expected, rel=2e-3)


def test_signal_bars_apply_the_factor() -> None:
    idx = pd.date_range("2024-01-01", periods=3, freq="B", tz=HK, name="time")
    bars = pd.DataFrame(
        {"open": [10.0, 10, 10], "high": [10.0, 10, 10], "low": [10.0, 10, 10], "close": [10.0, 10, 10],
         "volume": [100.0, 100, 100], "turnover": [1000.0, 1000, 1000], "adj": [0.5, 0.5, 1.0],
         "dividend": [0.0, 0, 0], "split": [1.0, 1, 1]},
        index=idx,
    )
    sig = signal_bars(bars)
    assert list(sig["close"]) == [5.0, 5.0, 10.0]
    assert list(sig["volume"]) == [200.0, 200.0, 100.0]
    assert "adj" not in sig


def _yahoo_payload() -> dict:
    ts = [int(pd.Timestamp(d, tz=HK).tz_convert("UTC").timestamp()) + 3600 * 1 for d in ("2024-06-03", "2024-06-04", "2024-06-05")]
    split_ts = ts[1]
    return {
        "chart": {
            "result": [
                {
                    "timestamp": ts,
                    "events": {
                        "splits": {str(split_ts): {"date": split_ts, "numerator": 2, "denominator": 1}},
                        "dividends": {str(ts[2]): {"date": ts[2], "amount": 0.5}},
                    },
                    "indicators": {
                        # Yahoo restates pre-split prices: 20 traded becomes 10.
                        "quote": [{"open": [10.0, 10.0, 10.0], "high": [10.0, 10.0, 10.0], "low": [10.0, 10.0, 10.0],
                                   "close": [10.0, 10.0, 10.0], "volume": [200.0, 100.0, 100.0]}],
                        "adjclose": [{"adjclose": [9.5, 9.5, 10.0]}],
                    },
                }
            ]
        }
    }


def test_yahoo_restores_traded_prices(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(public, "_get", lambda url, **kw: json.dumps(_yahoo_payload()).encode())
    f = public.yahoo_daily("HK", "00700", date(2024, 6, 1), date(2024, 6, 6))
    assert list(f["close"]) == [20.0, 10.0, 10.0]
    assert list(f["volume"]) == [100.0, 100.0, 100.0]
    assert list(f["split"]) == [1.0, 2.0, 1.0]
    assert list(f["dividend"]) == [0.0, 0.0, 0.5]


def test_source_caches_and_falls_back(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[str] = []
    idx = pd.date_range("2020-01-01", periods=5, freq="B", tz=HK, name="time")
    frame = pd.DataFrame({c: 1.0 for c in public.COLUMNS}, index=idx)

    def em(*a: object) -> pd.DataFrame:
        calls.append("em")
        raise public.DataError("refused")

    def yahoo(*a: object) -> pd.DataFrame:
        calls.append("yahoo")
        return frame.copy()

    def qq(*a: object) -> pd.DataFrame:
        calls.append("tencent")
        raise public.DataError("refused")

    monkeypatch.setattr(public, "east_money_daily", em)
    monkeypatch.setattr(public, "tencent_daily", qq)
    monkeypatch.setattr(public, "yahoo_daily", yahoo)
    src = PublicSource(tmp_path)
    got = src.daily("HK.00700", date(2020, 1, 1), date(2020, 1, 31))
    assert got.source == "yahoo" and len(got.bars) == 5
    again = src.daily("HK.00700", date(2020, 1, 1), date(2020, 1, 31))
    assert again.source == "yahoo" and calls == ["em", "tencent", "yahoo"]


def test_tencent_pages_back_and_reads_actions(monkeypatch: pytest.MonkeyPatch) -> None:
    n = 1500
    raw = _walk(n, seed=5)
    raw[900:] = np.round(raw[900:] - 1.2, 2)
    adjusted = _tdx_adjusted(raw, [(900, 1.0, -1.2)])
    days = [d.date().isoformat() for d in pd.bdate_range("2015-01-01", periods=n)]
    seen: list[tuple[str, int]] = []

    def fake_get(url: str, **kw: object) -> bytes:
        endpoint = url.split("/app/")[1].split("/")[0]
        symbol, _, _, end, count, _ = url.split("param=")[1].split(",")
        seen.append((endpoint, int(count)))
        series, key = (raw, "day") if endpoint == "fqkline" else (adjusted, "qfqday")
        # Like Tencent: the last `count` bars up to `end`, whatever the start.
        upto = [i for i, d in enumerate(days) if d <= end][-int(count):]
        rows = [[days[i], f"{raw[i]:.3f}", f"{series[i]:.3f}", f"{raw[i]:.3f}", f"{raw[i]:.3f}", "1000.000"] for i in upto]
        return json.dumps({"code": 0, "data": {symbol: {key: rows}}}).encode()

    monkeypatch.setattr(public, "_get", fake_get)
    f = public.tencent_daily("HK", "11", date(2015, 1, 1), date(2026, 12, 31))
    assert seen == [("fqkline", 2000), ("hkfqkline", 640), ("hkfqkline", 640), ("hkfqkline", 640)]
    assert len(f) == n and f["close"].iloc[-1] == raw[-1]
    assert f["dividend"].iloc[900] == pytest.approx(1.2, abs=0.01)
    assert (f["dividend"].drop(f.index[900]) == 0).all() and (f["split"] == 1).all()


@pytest.mark.parametrize(
    ("text", "symbol"),
    [("700", "HK.00700"), ("00700", "HK.00700"), ("0700.HK", "HK.00700"), ("hk00700", "HK.00700"),
     ("HK.00700", "HK.00700"), ("aapl", "US.AAPL"), ("US.AAPL", "US.AAPL"), ("BRK.B", "US.BRK.B")],
)
def test_user_symbol(text: str, symbol: str) -> None:
    assert user_symbol(text) == symbol


def _hkex_xlsx(rows: list[tuple[str, str, str, str, str]], title: str) -> bytes:
    import io

    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append([title])
    ws.append(["Updated as at 09/12/2026"])
    ws.append(["Stock Code", "Name of Securities", "Category", "Sub-Category", "Board Lot", "ISIN"])
    for r in rows:
        ws.append([*r, "X"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_board_lots_and_names_come_from_hkex(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    en = _hkex_xlsx(
        [("00700", "TENCENT", "Equity", "Equity Securities (Main Board)", "100"),
         ("02800", "TRACKER FUND", "Exchange Traded Products", "Exchange Traded Funds", "500"),
         ("12345", "XX#TENCTRC2701A", "Callable Bull/Bear Contracts", "CBBC", "10,000")],
        "List of Securities",
    )
    hant = _hkex_xlsx([("00700", "騰訊控股", "股本", "股本證券(主板)", "100")], "證券名單")

    def fake_get(url: str, **kw: object) -> bytes:
        if "ListOfSecurities.xlsx" in url:
            return en
        if "ListOfSecurities_c.xlsx" in url:
            return hant
        raise public.DataError("offline")

    monkeypatch.setattr(public, "_get", fake_get)
    src = PublicSource(tmp_path)
    info = src.info(["HK.00700", "HK.02800", "HK.12345", "US.AAPL"])
    assert info["HK.00700"].lot_size == 100 and info["HK.00700"].name("zh-Hant") == "騰訊控股"
    assert info["HK.00700"].name("en") == "TENCENT"
    assert info["HK.02800"].security_type == "ETF" and info["HK.02800"].lot_size == 500
    assert "HK.12345" not in info
    assert info["US.AAPL"].lot_size == 1
    # Cached for the day: no network on the second call.
    monkeypatch.setattr(public, "_get", lambda url, **kw: (_ for _ in ()).throw(AssertionError(url)))
    src.offline = True
    assert src.info(["HK.00700"])["HK.00700"].lot_size == 100
