from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from futu_algo.errors import FormulaError
from futu_algo.formula import FormulaStrategy, compile_formula, looks_like_formula
from futu_algo.i18n import set_lang
from futu_algo.indicators import tdx
from futu_algo.strategy.lookahead import check_lookahead
from tests.conftest import synthetic_bars


@pytest.fixture(autouse=True)
def english() -> None:
    set_lang("en")


def _run(source: str, bars: pd.DataFrame, **params: float) -> dict[str, np.ndarray]:
    program = compile_formula(source, params or None)
    out = program.evaluate(bars)
    return {k: np.broadcast_to(np.asarray(v, dtype=float), len(bars)) for k, v in out.items()}


def test_ma_cross_matches_hand_written_indicators() -> None:
    bars = synthetic_bars(300)
    src = "N:=5; M:=20;\nMA1: MA(C,N);\nMA2: MA(C,M);\nBUY: CROSS(MA1,MA2) AND V>MA(V,5);\nSELL: CROSS(MA2,MA1);"
    out = _run(src, bars)
    c, v = bars["close"], bars["volume"]
    ma5, ma20 = tdx.MA(c, 5), tdx.MA(c, 20)
    buy = tdx.CROSS(ma5, ma20) & (v > tdx.MA(v, 5))
    np.testing.assert_allclose(out["MA1"], ma5.to_numpy(), equal_nan=True)
    np.testing.assert_array_equal(out["BUY"].astype(bool), buy.to_numpy())
    np.testing.assert_array_equal(out["SELL"].astype(bool), tdx.CROSS(ma20, ma5).to_numpy())


def test_params_override_in_formula_defaults() -> None:
    bars = synthetic_bars(200)
    a = _run("N:=5; X: MA(C,N); BUY: C>X; SELL: C<X;", bars)
    b = _run("N:=5; X: MA(C,N); BUY: C>X; SELL: C<X;", bars, N=10)
    np.testing.assert_allclose(b["X"], tdx.MA(bars["close"], 10).to_numpy(), equal_nan=True)
    assert not np.allclose(a["X"][20:], b["X"][20:])


def test_full_width_punctuation_comments_and_drawing_attributes() -> None:
    bars = synthetic_bars(120)
    src = "{均线} 短线：MA(CLOSE，5)，COLORRED，LINETHICK2；// note\n长线：MA(收盘价,10)；\nBUY：CROSS(短线,长线)；SELL：CROSS(长线,短线)；"
    out = _run(src, bars)
    np.testing.assert_allclose(out["短线"], tdx.MA(bars["close"], 5).to_numpy(), equal_nan=True)
    np.testing.assert_allclose(out["长线"], tdx.MA(bars["close"], 10).to_numpy(), equal_nan=True)


def test_operator_precedence() -> None:
    bars = synthetic_bars(30)
    out = _run("X: 1+2*3-4/2; Y: 2>1 AND 3>4 OR 1; BUY: X>0; SELL: X<0;", bars)
    assert out["X"][-1] == 5
    assert out["Y"][-1] == 1


def test_xg_line_is_a_holding_state() -> None:
    bars = synthetic_bars(200)
    strat = FormulaStrategy({"source": "XG: C > MA(C, 20);"})
    _, sig = strat.run(bars)
    expected = (bars["close"] > tdx.MA(bars["close"], 20)).astype(float)
    valid = sig.notna()
    np.testing.assert_array_equal(sig[valid].to_numpy(), expected[valid].to_numpy())
    assert strat.has_exit


def test_working_variable_named_like_a_signal_is_not_one() -> None:
    program = compile_formula("HOLD:=C>MA(C,20);\nBUY: CROSS(HOLD,0.5);\nSELL: CROSS(0.5,HOLD);")
    program.validate_signals()
    assert (program.buy_line, program.sell_line, program.hold_line) == ("BUY", "SELL", None)
    assert compile_formula("BUY:=C>MA(C,5);\nSELL:=C<MA(C,5);").buy_line == "BUY"


def test_formula_strategy_is_causal() -> None:
    bars = synthetic_bars(260)
    strat = FormulaStrategy({"source": "DIF:EMA(C,12)-EMA(C,26); DEA:EMA(DIF,9); BUY:CROSS(DIF,DEA); SELL:CROSS(DEA,DIF);"})
    assert check_lookahead(strat, bars, checkpoints=5).ok


@pytest.mark.parametrize(
    ("source", "fragment"),
    [
        ("BUY: CROSS(C, MA(C, N)); SELL: C<0;", "N"),
        ("X: ZIG(3, 5); BUY: X>0; SELL: X<0;", "ZIG"),
        ("X: FINANCE(1); BUY: X>0; SELL: X<0;", "FINANCE"),
        ("X: MA(C, 5);", "BUY"),
        ("BUY: MA(C); SELL: C<0;", "MA"),
        ("BUY: C > ; SELL: C<0;", "1"),
    ],
)
def test_errors_name_the_problem(source: str, fragment: str) -> None:
    with pytest.raises(FormulaError) as info:
        FormulaStrategy({"source": source})
    assert fragment in str(info.value)


def test_errors_speak_chinese() -> None:
    set_lang("zh-Hans")
    with pytest.raises(FormulaError) as info:
        FormulaStrategy({"source": "X: ZIG(3, 5); BUY: X>0; SELL: X<0;"})
    assert "未来" in str(info.value)


def test_buy_without_sell_is_flagged() -> None:
    strat = FormulaStrategy({"source": "BUY: CROSS(C, MA(C,5));"})
    assert not strat.has_exit


def test_warmup_covers_nested_windows() -> None:
    program = compile_formula("A: MA(C, 20); B: REF(A, 10); BUY: CROSS(C, B); SELL: CROSS(B, C);")
    assert program.warmup_bars() >= 30


def test_looks_like_formula() -> None:
    assert looks_like_formula("BUY: CROSS(C, MA(C,5))")
    assert looks_like_formula("XG:C>MA(C,20)")
    assert not looks_like_formula("macd")
