"""A formula as a strategy, so it runs in backtests, verify and live trading unchanged."""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd
from pydantic import Field

from futu_algo.formula.runtime import Program, compile_formula
from futu_algo.strategy.base import PlotSpec, Strategy, StrategyParams, events, state
from futu_algo.strategy.registry import register

_BUY_COL, _SELL_COL, _HOLD_COL = "__buy", "__sell", "__hold"
_FORMULA_HINT = re.compile(r"[;:()]|:=")


def looks_like_formula(text: str) -> bool:
    """True for formula text, false for a strategy name such as ``macd``."""
    return bool(_FORMULA_HINT.search(text))


EXAMPLE = "N:=5; M:=20;\nBUY: CROSS(MA(C,N), MA(C,M));\nSELL: CROSS(MA(C,M), MA(C,N));"


class FormulaParams(StrategyParams):
    source: str = Field(EXAMPLE, min_length=1, description="通达信/富途 formula text")
    params: dict[str, float] = Field(default_factory=dict, description="Values for N, M, ...")
    title: str | None = None


@register
class FormulaStrategy(Strategy):
    name = "formula"
    title = "Formula"
    description = "A 通达信 / 富途指标 formula with BUY/SELL lines or one XG line."
    Params = FormulaParams
    params: FormulaParams

    def __init__(self, params: dict[str, Any] | StrategyParams | None = None, **kwargs: Any) -> None:
        super().__init__(params, **kwargs)
        self.program: Program = compile_formula(self.params.source, self.params.params)
        self.program.validate_signals()
        lines = [n for n in self.program.outputs if n.upper() not in self._signal_names()]
        # Plots depend on the formula, so each instance carries its own.
        self.plots = tuple(PlotSpec(n, "lower", "line", n) for n in lines[:6])  # type: ignore[misc]

    def _signal_names(self) -> set[str]:
        names = {self.program.buy_line, self.program.sell_line, self.program.hold_line}
        return {n.upper() for n in names if n}

    @property
    def display_title(self) -> str:
        return self.params.title or self.title

    @property
    def has_exit(self) -> bool:
        return self.program.hold_line is not None or self.program.sell_line is not None

    def warmup_bars(self) -> int:
        return self.program.warmup_bars()

    def indicators(self, bars: pd.DataFrame) -> pd.DataFrame:
        env = self.program.evaluate(bars)
        cols: dict[str, Any] = {}
        for name in self.program.outputs:
            value = env.get(name.upper())
            if value is not None and name.upper() not in self._signal_names():
                cols[name] = value if isinstance(value, pd.Series) else pd.Series(value, index=bars.index)

        def line(name: str | None) -> pd.Series:
            if name is None:
                return pd.Series(0.0, index=bars.index)
            v = env[name.upper()]
            return v.astype(float) if isinstance(v, pd.Series) else pd.Series(float(v), index=bars.index)

        if self.program.hold_line:
            cols[_HOLD_COL] = line(self.program.hold_line)
        else:
            cols[_BUY_COL] = line(self.program.buy_line)
            cols[_SELL_COL] = line(self.program.sell_line)
        return pd.DataFrame(cols, index=bars.index)

    def signals(self, bars: pd.DataFrame, ind: pd.DataFrame) -> pd.Series:
        if _HOLD_COL in ind:
            hold = ind[_HOLD_COL].to_numpy(dtype=float)
            return state(pd.Series(np.where(np.isnan(hold), 0.0, hold) > 0, index=bars.index))
        buy = ind[_BUY_COL].fillna(0.0) > 0
        sell = ind[_SELL_COL].fillna(0.0) > 0
        return events(buy, sell)

    def describe(self) -> dict[str, Any]:
        out = super().describe()
        out["title"] = self.display_title
        return out
