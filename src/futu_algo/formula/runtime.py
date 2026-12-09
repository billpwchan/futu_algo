"""Evaluate a parsed formula over a bar frame with TDX semantics.

Values are either Python floats (constants such as ``N:=20``) or float Series aligned to the
bars. Conditions are 1/0 like in TDX; a comparison involving an undefined value is 0, so a
formula is never "true" during its warm-up.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from futu_algo.errors import FormulaError
from futu_algo.formula.parser import Binary, Call, Name, Node, Num, Statement, Text, Unary, parse
from futu_algo.i18n import t
from futu_algo.indicators import tdx

Value = float | pd.Series

BAR_VARIABLES = {
    "C": "close", "CLOSE": "close", "O": "open", "OPEN": "open", "H": "high", "HIGH": "high",
    "L": "low", "LOW": "low", "V": "volume", "VOL": "volume", "VOLUME": "volume",
    "AMOUNT": "turnover", "AMO": "turnover",
    "收盘价": "close", "开盘价": "open", "最高价": "high", "最低价": "low", "成交量": "volume",
    "成交额": "turnover",
}
DATE_VARIABLES = {"YEAR", "MONTH", "DAY", "WEEKDAY", "DATE"}

# Functions that read bars after the current one. A backtest that uses them is fiction.
FUTURE_FUNCTIONS = {
    "ZIG", "PEAK", "TROUGH", "PEAKBARS", "TROUGHBARS", "BACKSET", "REFX", "REFXV", "XMA",
    "CONST", "ISLASTBAR", "CURRBARSCOUNT", "TOTALBARSCOUNT", "LASTVALUE", "FILTERX", "BARSNEXT",
    "TFILTER", "DRAWNULL",
}
# Functions that need data a K-line source does not carry.
UNAVAILABLE = {
    "CAPITAL", "FINANCE", "DYNAINFO", "INDEXC", "INDEXO", "INDEXH", "INDEXL", "INDEXV", "INDEXA",
    "ADVANCE", "DECLINE", "WINNER", "COST", "LWINNER", "PWINNER", "TOTALCAPITAL", "FINVALUE",
    "BUYVOL", "SELLVOL", "ISBUYORDER", "EXTDATA", "GPJYVALUE", "SCJYVALUE", "BKJYVALUE",
    "HYBLOCK", "DYBLOCK", "GNBLOCK", "SETCODE", "STKINDI", "DRAG", "HSL", "LTSH",
}
DRAWING = {
    "DRAWTEXT", "DRAWTEXT_FIX", "DRAWICON", "DRAWLINE", "DRAWKLINE", "STICKLINE", "DRAWNUMBER",
    "DRAWNUMBER_FIX", "POLYLINE", "PLOYLINE", "PARTLINE", "DRAWBAND", "DRAWGBK", "DRAWSL",
    "DRAWRECTREL", "DRAWBMP", "FILLRGN", "EXPLAIN", "DRAWCOLORLINE", "DRAWCOLORKLINE",
    "VERTLINE", "DRAWFLAGTEXT", "DRAWCOLORBAR", "DRAWLASTBARLINE", "DRAWLASTBARNUMBER",
}

BUY_NAMES = {"BUY", "ENTERLONG", "B", "买入", "買入", "买", "買", "BUYSIGNAL"}
SELL_NAMES = {"SELL", "EXITLONG", "S", "卖出", "賣出", "卖", "賣", "SELLSIGNAL"}
HOLD_NAMES = {"XG", "选股", "選股", "HOLD", "LONG", "持有", "持股"}


def _series(x: Value, like: pd.Series) -> pd.Series:
    return x if isinstance(x, pd.Series) else pd.Series(float(x), index=like.index)


def _truth(x: Value) -> Value:
    if isinstance(x, pd.Series):
        v = x.to_numpy(dtype=float)
        return pd.Series(np.where(np.isnan(v), 0.0, (v != 0).astype(float)), index=x.index)
    return 0.0 if (math.isnan(x) or x == 0) else 1.0


def _compare(op: str, a: Value, b: Value) -> Value:
    fn: Callable[[np.ndarray, np.ndarray], np.ndarray] = {
        "=": np.equal, "<>": np.not_equal, ">": np.greater, "<": np.less,
        ">=": np.greater_equal, "<=": np.less_equal,
    }[op]
    if not isinstance(a, pd.Series) and not isinstance(b, pd.Series):
        if math.isnan(a) or math.isnan(b):
            return 0.0
        return 1.0 if bool(fn(np.array(a), np.array(b))) else 0.0
    like = a if isinstance(a, pd.Series) else b
    assert isinstance(like, pd.Series)
    av = _series(a, like).to_numpy(dtype=float)
    bv = _series(b, like).to_numpy(dtype=float)
    with np.errstate(invalid="ignore"):
        out = np.where(np.isnan(av) | np.isnan(bv), 0.0, fn(av, bv).astype(float))
    return pd.Series(out, index=like.index)


def _arith(op: str, a: Value, b: Value) -> Value:
    if not isinstance(a, pd.Series) and not isinstance(b, pd.Series):
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        return a / b if b != 0 else math.nan
    like = a if isinstance(a, pd.Series) else b
    assert isinstance(like, pd.Series)
    av = _series(a, like).to_numpy(dtype=float)
    bv = _series(b, like).to_numpy(dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        if op == "+":
            out = av + bv
        elif op == "-":
            out = av - bv
        elif op == "*":
            out = av * bv
        else:
            out = np.where(bv == 0, np.nan, av / np.where(bv == 0, 1.0, bv))
    return pd.Series(out, index=like.index)


# --------------------------------------------------------------------------- windows


def _window_arg(name: str, n: Value, line: int) -> int | np.ndarray:
    if isinstance(n, pd.Series):
        return n.to_numpy(dtype=float)
    if math.isnan(n) or n < 0 or abs(n - round(n)) > 1e-9:
        raise FormulaError(t("formula.window", line=line, name=name, value=n), line=line)
    return round(n)


def _dynamic(x: pd.Series, n: np.ndarray, reduce: Callable[[np.ndarray], float]) -> pd.Series:
    """Apply ``reduce`` over a window whose length changes per bar (TDX allows this)."""
    v = x.to_numpy(dtype=float)
    out = np.full(len(v), np.nan)
    for i, k in enumerate(n):
        if np.isnan(k) or k < 0:
            continue
        k = int(k)
        lo = 0 if k == 0 else i - k + 1
        if lo < 0:
            continue
        out[i] = reduce(v[lo : i + 1])
    return pd.Series(out, index=x.index)


def _ref(x: pd.Series, n: int | np.ndarray) -> pd.Series:
    if isinstance(n, int):
        return x.shift(n)
    v = x.to_numpy(dtype=float)
    out = np.full(len(v), np.nan)
    for i, k in enumerate(n):
        if np.isnan(k):
            continue
        j = i - int(k)
        if 0 <= j <= i:
            out[i] = v[j]
    return pd.Series(out, index=x.index)


def _bars_since_extreme(x: pd.Series, n: int, pick: Callable[[np.ndarray], int]) -> pd.Series:
    v = x.to_numpy(dtype=float)
    out = np.full(len(v), np.nan)
    for i in range(len(v)):
        lo = 0 if n == 0 else i - n + 1
        if lo < 0:
            continue
        w = v[lo : i + 1]
        if np.isnan(w).all():
            continue
        out[i] = len(w) - 1 - pick(np.where(np.isnan(w), np.nan, w))
    return pd.Series(out, index=x.index)


def _slope(x: pd.Series, n: int) -> pd.Series:
    if n < 2:
        return pd.Series(np.nan, index=x.index)
    idx = np.arange(n, dtype=float)
    xm = idx.mean()
    denom = ((idx - xm) ** 2).sum()
    return x.rolling(n, min_periods=n).apply(lambda w: ((idx - xm) * (w - w.mean())).sum() / denom, raw=True)


def _avedev(x: pd.Series, n: int) -> pd.Series:
    return x.rolling(n, min_periods=n).apply(lambda w: np.abs(w - w.mean()).mean(), raw=True)


def _filter(cond: pd.Series, n: int) -> pd.Series:
    flags = _truth(cond).to_numpy(dtype=float) > 0  # type: ignore[union-attr]
    out = np.zeros(len(flags))
    skip_until = -1
    for i, f in enumerate(flags):
        if f and i > skip_until:
            out[i] = 1.0
            skip_until = i + n
    return pd.Series(out, index=cond.index)


def _barslastcount(cond: pd.Series) -> pd.Series:
    flags = _truth(cond).to_numpy(dtype=float) > 0  # type: ignore[union-attr]
    out = np.zeros(len(flags))
    run = 0
    for i, f in enumerate(flags):
        run = run + 1 if f else 0
        out[i] = run
    return pd.Series(out, index=cond.index)


def _barssince(cond: pd.Series) -> pd.Series:
    flags = _truth(cond).to_numpy(dtype=float) > 0  # type: ignore[union-attr]
    out = np.full(len(flags), np.nan)
    first = -1
    for i, f in enumerate(flags):
        if f and first < 0:
            first = i
        if first >= 0:
            out[i] = i - first
    return pd.Series(out, index=cond.index)


def _dma(x: pd.Series, a: Value) -> pd.Series:
    v = x.to_numpy(dtype=float)
    alpha = _series(a, x).to_numpy(dtype=float)
    out = np.full(len(v), np.nan)
    prev = np.nan
    for i in range(len(v)):
        if np.isnan(v[i]):
            out[i] = prev
            continue
        k = alpha[i]
        if np.isnan(k):
            k = 1.0
        k = min(max(k, 0.0), 1.0)
        prev = v[i] if np.isnan(prev) else k * v[i] + (1 - k) * prev
        out[i] = prev
    return pd.Series(out, index=x.index)


# --------------------------------------------------------------------------- functions


def _f1(op: Callable[[np.ndarray], np.ndarray]) -> Callable[[Value], Value]:
    def run(x: Value) -> Value:
        if isinstance(x, pd.Series):
            with np.errstate(all="ignore"):
                return pd.Series(op(x.to_numpy(dtype=float)), index=x.index)
        with np.errstate(all="ignore"):
            return float(op(np.array(float(x))))

    return run


def _need_series(x: Value, like: pd.Series) -> pd.Series:
    return _series(x, like)


class _Ctx:
    """Per-evaluation state handed to function implementations."""

    def __init__(self, bars: pd.DataFrame, line: int) -> None:
        self.bars = bars
        self.like = bars["close"]
        self.line = line


def _mk(name: str, ctx: _Ctx, args: list[Value]) -> Value:
    like = ctx.like
    line = ctx.line
    s = lambda i: _need_series(args[i], like)  # noqa: E731
    w = lambda i: _window_arg(name, args[i], line)  # noqa: E731

    def rolling(fn_static: Callable[[pd.Series, int], pd.Series], reduce: Callable[[np.ndarray], float]) -> pd.Series:
        n = w(1)
        if isinstance(n, int):
            return fn_static(s(0), n)
        return _dynamic(s(0), n, reduce)

    if name == "MA":
        return rolling(tdx.MA, np.nanmean)
    if name in ("EMA", "EXPMA", "EXPMEMA"):
        n = w(1)
        if not isinstance(n, int):
            raise FormulaError(t("formula.window", line=line, name=name, value="?"), line=line)
        return tdx.EMA(s(0), max(n, 1))
    if name == "SMA":
        n, m = w(1), w(2) if len(args) > 2 else 1
        if not isinstance(n, int) or not isinstance(m, int):
            raise FormulaError(t("formula.window", line=line, name=name, value="?"), line=line)
        return tdx.SMA(s(0), max(n, 1), max(min(m, max(n, 1)), 1))
    if name == "MEMA":
        n = w(1)
        assert isinstance(n, int)
        return tdx.SMA(s(0), max(n, 1), 1)
    if name == "WMA":
        n = w(1)
        assert isinstance(n, int)
        return tdx.WMA(s(0), max(n, 1))
    if name == "DMA":
        return _dma(s(0), args[1])
    if name == "REF":
        return _ref(s(0), w(1) if len(args) > 1 else 1)
    if name == "HHV":
        return rolling(tdx.HHV, np.nanmax)
    if name == "LLV":
        return rolling(tdx.LLV, np.nanmin)
    if name == "SUM":
        return rolling(tdx.SUM, np.nansum)
    if name == "COUNT":
        truth = _truth(s(0))
        assert isinstance(truth, pd.Series)
        n = w(1)
        if isinstance(n, int):
            return tdx.SUM(truth, n)
        return _dynamic(truth, n, np.nansum)
    if name in ("EVERY", "EXIST"):
        truth = _truth(s(0))
        assert isinstance(truth, pd.Series)
        n = w(1)
        counts = tdx.SUM(truth, n) if isinstance(n, int) else _dynamic(truth, n, np.nansum)
        if name == "EXIST":
            return _compare(">", counts, 0.0)
        span = _series(float(n) if isinstance(n, int) else pd.Series(n, index=like.index), like)
        return _compare("=", counts, span)
    if name in ("STD", "STDP", "VAR", "VARP"):
        n = w(1)
        assert isinstance(n, int)
        ddof = 0 if name.endswith("P") else 1
        sd = s(0).rolling(n, min_periods=n).std(ddof=ddof)
        return sd if name.startswith("STD") else sd**2
    if name == "AVEDEV":
        n = w(1)
        assert isinstance(n, int)
        return _avedev(s(0), n)
    if name == "SLOPE":
        n = w(1)
        assert isinstance(n, int)
        return _slope(s(0), n)
    if name == "FORCAST":
        n = w(1)
        assert isinstance(n, int)
        sl = _slope(s(0), n)
        mean = s(0).rolling(n, min_periods=n).mean()
        return mean + sl * (n - 1) / 2
    if name == "HHVBARS":
        n = w(1)
        assert isinstance(n, int)
        return _bars_since_extreme(s(0), n, lambda a: int(len(a) - 1 - np.nanargmax(a[::-1])))
    if name == "LLVBARS":
        n = w(1)
        assert isinstance(n, int)
        return _bars_since_extreme(s(0), n, lambda a: int(len(a) - 1 - np.nanargmin(a[::-1])))
    if name == "CROSS":
        return tdx.CROSS(s(0), s(1)).astype(float)
    if name == "LONGCROSS":
        n = w(2)
        assert isinstance(n, int)
        a, b = s(0), s(1)
        below = _compare("<", a, b)
        assert isinstance(below, pd.Series)
        held = tdx.SUM(below, n) == n
        return (tdx.CROSS(a, b) & held.shift(1).fillna(False).astype(bool)).astype(float)
    if name in ("UPNDAY", "DOWNNDAY"):
        n = w(1)
        assert isinstance(n, int)
        step = _compare(">" if name == "UPNDAY" else "<", s(0), _ref(s(0), 1))
        assert isinstance(step, pd.Series)
        return (tdx.SUM(step, n) == n).astype(float)
    if name == "NDAY":
        n = w(2)
        assert isinstance(n, int)
        above = _compare(">", s(0), s(1))
        assert isinstance(above, pd.Series)
        return (tdx.SUM(above, n) == n).astype(float)
    if name == "BARSLAST":
        flags = _truth(s(0))
        assert isinstance(flags, pd.Series)
        return tdx.BARSLAST(flags > 0)
    if name == "BARSLASTCOUNT":
        return _barslastcount(s(0))
    if name in ("BARSSINCE", "BARSSINCEN"):
        return _barssince(s(0))
    if name == "BARSCOUNT":
        valid = s(0).notna().to_numpy()
        first = int(np.argmax(valid)) if valid.any() else len(valid)
        out = np.where(np.arange(len(valid)) >= first, np.arange(len(valid)) - first + 1, np.nan)
        return pd.Series(out.astype(float), index=like.index)
    if name == "FILTER":
        n = w(1)
        assert isinstance(n, int)
        return _filter(s(0), n)
    if name in ("IF", "IFF"):
        cond = _truth(args[0])
        return _choose(cond, args[1], args[2], like)
    if name == "IFN":
        cond = _truth(args[0])
        return _choose(cond, args[2], args[1], like)
    if name == "NOT":
        return 1.0 - _truth(args[0])
    if name == "MAX":
        return _binary_np(np.fmax, args[0], args[1], like)
    if name == "MIN":
        return _binary_np(np.fmin, args[0], args[1], like)
    if name == "BETWEEN":
        lo = _binary_np(np.fmin, args[1], args[2], like)
        hi = _binary_np(np.fmax, args[1], args[2], like)
        above = _compare(">=", args[0], lo)
        below = _compare("<=", args[0], hi)
        return _arith("*", above, below)
    if name == "RANGE":
        return _arith("*", _compare(">", args[0], args[1]), _compare("<", args[0], args[2]))
    if name == "POW":
        return _binary_np(np.power, args[0], args[1], like)
    if name == "MOD":
        return _binary_np(np.fmod, args[0], args[1], like)
    if name == "ROUND2":
        return _binary_np(lambda a, b: np.round(a, int(np.nanmax(b)) if np.size(b) else 0), args[0], args[1], like)
    simple: dict[str, Callable[[np.ndarray], np.ndarray]] = {
        "ABS": np.abs, "SQRT": np.sqrt, "LN": np.log, "LOG": np.log10, "EXP": np.exp,
        "ROUND": np.round, "INTPART": np.trunc, "FLOOR": np.floor, "CEILING": np.ceil,
        "SIGN": np.sign, "REVERSE": np.negative, "SIN": np.sin, "COS": np.cos, "TAN": np.tan,
        "ASIN": np.arcsin, "ACOS": np.arccos, "ATAN": np.arctan,
    }
    if name in simple:
        return _f1(simple[name])(args[0])
    raise AssertionError(name)


def _binary_np(op: Callable[[np.ndarray, np.ndarray], np.ndarray], a: Value, b: Value, like: pd.Series) -> Value:
    if not isinstance(a, pd.Series) and not isinstance(b, pd.Series):
        with np.errstate(all="ignore"):
            return float(op(np.array(float(a)), np.array(float(b))))
    with np.errstate(all="ignore"):
        out = op(_series(a, like).to_numpy(dtype=float), _series(b, like).to_numpy(dtype=float))
    return pd.Series(out, index=like.index)


def _choose(cond: Value, a: Value, b: Value, like: pd.Series) -> Value:
    if not isinstance(cond, pd.Series) and not isinstance(a, pd.Series) and not isinstance(b, pd.Series):
        return a if cond else b
    c = _series(cond, like).to_numpy(dtype=float) > 0
    return pd.Series(np.where(c, _series(a, like).to_numpy(dtype=float), _series(b, like).to_numpy(dtype=float)), index=like.index)


# name: (allowed arities, index of the window arg or None, warm-up multiplier)
FUNCTIONS: dict[str, tuple[tuple[int, ...], int | None, int]] = {
    "MA": ((2,), 1, 1), "EMA": ((2,), 1, 3), "EXPMA": ((2,), 1, 3), "EXPMEMA": ((2,), 1, 3),
    "SMA": ((2, 3), 1, 3), "MEMA": ((2,), 1, 3), "WMA": ((2,), 1, 1), "DMA": ((2,), None, 1),
    "REF": ((1, 2), 1, 1), "HHV": ((2,), 1, 1), "LLV": ((2,), 1, 1), "SUM": ((2,), 1, 1),
    "COUNT": ((2,), 1, 1), "EVERY": ((2,), 1, 1), "EXIST": ((2,), 1, 1), "STD": ((2,), 1, 1),
    "STDP": ((2,), 1, 1), "VAR": ((2,), 1, 1), "VARP": ((2,), 1, 1), "AVEDEV": ((2,), 1, 1),
    "SLOPE": ((2,), 1, 1), "FORCAST": ((2,), 1, 1), "HHVBARS": ((2,), 1, 1),
    "LLVBARS": ((2,), 1, 1), "CROSS": ((2,), None, 1), "LONGCROSS": ((3,), 2, 1),
    "UPNDAY": ((2,), 1, 1), "DOWNNDAY": ((2,), 1, 1), "NDAY": ((3,), 2, 1),
    "BARSLAST": ((1,), None, 1), "BARSLASTCOUNT": ((1,), None, 1), "BARSSINCE": ((1,), None, 1),
    "BARSSINCEN": ((2,), None, 1), "BARSCOUNT": ((1,), None, 1), "FILTER": ((2,), None, 1),
    "IF": ((3,), None, 1), "IFF": ((3,), None, 1), "IFN": ((3,), None, 1), "NOT": ((1,), None, 1),
    "MAX": ((2,), None, 1), "MIN": ((2,), None, 1), "BETWEEN": ((3,), None, 1),
    "RANGE": ((3,), None, 1), "POW": ((2,), None, 1), "MOD": ((2,), None, 1),
    "ABS": ((1,), None, 1), "SQRT": ((1,), None, 1), "LN": ((1,), None, 1), "LOG": ((1,), None, 1),
    "EXP": ((1,), None, 1), "ROUND": ((1,), None, 1), "ROUND2": ((2,), None, 1),
    "INTPART": ((1,), None, 1), "FLOOR": ((1,), None, 1), "CEILING": ((1,), None, 1),
    "SIGN": ((1,), None, 1), "REVERSE": ((1,), None, 1), "SIN": ((1,), None, 1),
    "COS": ((1,), None, 1), "TAN": ((1,), None, 1), "ASIN": ((1,), None, 1),
    "ACOS": ((1,), None, 1), "ATAN": ((1,), None, 1),
}


# --------------------------------------------------------------------------- program


@dataclass
class Program:
    source: str
    statements: list[Statement]
    params: dict[str, float] = field(default_factory=dict)

    @property
    def outputs(self) -> list[str]:
        return [s.name for s in self.statements if s.output and s.name]

    def _named(self, names: set[str]) -> str | None:
        # A `:=` line is a working variable; it is read as a signal only when no output line is one.
        named = [st for st in self.statements if st.name]
        outputs = [st for st in named if st.output]
        signals = BUY_NAMES | SELL_NAMES | HOLD_NAMES
        pool = outputs if any(st.name.upper() in signals for st in outputs if st.name) else named
        for st in pool:
            if st.name and st.name.upper() in names:
                return st.name
        return None

    @property
    def buy_line(self) -> str | None:
        return self._named(BUY_NAMES)

    @property
    def sell_line(self) -> str | None:
        return self._named(SELL_NAMES)

    @property
    def hold_line(self) -> str | None:
        return self._named(HOLD_NAMES)

    def validate_signals(self) -> None:
        if self.hold_line and (self.buy_line or self.sell_line):
            raise FormulaError(t("formula.mixed_signals"))
        if not self.hold_line and not self.buy_line:
            raise FormulaError(t("formula.no_signal"))

    def check(self) -> None:
        """Raise the first name, function or arity error without needing any data."""
        known = {k.upper() for k in self.params}
        for st in self.statements:
            if isinstance(st.expr, Call) and st.expr.name in DRAWING:
                continue
            self._check(st.expr, known, st.line)
            if st.name is not None:
                known.add(st.name.upper())

    def _check(self, node: Node, known: set[str], line: int) -> None:
        if isinstance(node, Num):
            return
        if isinstance(node, Text):
            raise FormulaError(t("formula.text_value", line=line), line=line)
        if isinstance(node, Name):
            key = node.name.upper()
            if key in known or key in BAR_VARIABLES or node.name in BAR_VARIABLES or key in DATE_VARIABLES:
                return
            if key in FUTURE_FUNCTIONS:
                raise FormulaError(t("formula.future_function", line=line, name=node.name), line=line)
            if key in UNAVAILABLE:
                raise FormulaError(t("formula.unavailable_data", line=line, name=node.name), line=line)
            raise FormulaError(t("formula.unknown_name", line=line, name=node.name), line=line)
        if isinstance(node, Unary):
            self._check(node.operand, known, line)
            return
        if isinstance(node, Binary):
            self._check(node.left, known, line)
            self._check(node.right, known, line)
            return
        assert isinstance(node, Call)
        name = node.name
        if name in FUTURE_FUNCTIONS:
            raise FormulaError(t("formula.future_function", line=line, name=name), line=line)
        if name in UNAVAILABLE:
            raise FormulaError(t("formula.unavailable_data", line=line, name=name), line=line)
        if name in DRAWING or name not in FUNCTIONS:
            raise FormulaError(
                t("formula.unknown_function", line=line, name=name, supported=", ".join(sorted(FUNCTIONS))),
                line=line,
            )
        arity = FUNCTIONS[name][0]
        if len(node.args) not in arity:
            raise FormulaError(
                t("formula.arity", line=line, name=name, want="/".join(map(str, arity)), got=len(node.args)),
                line=line,
            )
        for a in node.args:
            self._check(a, known, line)

    # ---------------------------------------------------------------- evaluation

    def evaluate(self, bars: pd.DataFrame) -> dict[str, Value]:
        env: dict[str, Value] = {k.upper(): float(v) for k, v in self.params.items()}
        for st in self.statements:
            if st.name is None and isinstance(st.expr, Call) and st.expr.name in DRAWING:
                continue
            if isinstance(st.expr, Call) and st.expr.name in DRAWING:
                continue
            value = self._eval(st.expr, bars, env, st.line)
            if st.name is not None:
                if st.name.upper() in env and st.name.upper() in {k.upper() for k in self.params}:
                    continue  # a --param overrides the default written in the formula
                env[st.name.upper()] = value
        return env

    def _eval(self, node: Node, bars: pd.DataFrame, env: dict[str, Value], line: int) -> Value:
        if isinstance(node, Num):
            return node.value
        if isinstance(node, Text):
            raise FormulaError(t("formula.text_value", line=line), line=line)
        if isinstance(node, Name):
            key = node.name.upper()
            if key in env:
                return env[key]
            col = BAR_VARIABLES.get(key) or BAR_VARIABLES.get(node.name)
            if col:
                if col == "turnover" and ("turnover" not in bars or bars["turnover"].isna().all()):
                    return bars["close"] * bars["volume"]
                return bars[col].astype(float)
            if key in DATE_VARIABLES:
                return _date_variable(key, bars)
            if key in FUTURE_FUNCTIONS:
                raise FormulaError(t("formula.future_function", line=line, name=node.name), line=line)
            if key in UNAVAILABLE:
                raise FormulaError(t("formula.unavailable_data", line=line, name=node.name), line=line)
            raise FormulaError(t("formula.unknown_name", line=line, name=node.name), line=line)
        if isinstance(node, Unary):
            v = self._eval(node.operand, bars, env, line)
            if node.op == "-":
                return -v
            truth = _truth(v)
            return 1.0 - truth
        if isinstance(node, Binary):
            a = self._eval(node.left, bars, env, line)
            b = self._eval(node.right, bars, env, line)
            if node.op in ("AND", "OR"):
                ta, tb = _truth(a), _truth(b)
                return _arith("*", ta, tb) if node.op == "AND" else _truth(_arith("+", ta, tb))
            if node.op in ("+", "-", "*", "/"):
                return _arith(node.op, a, b)
            return _compare(node.op, a, b)
        assert isinstance(node, Call)
        name = node.name
        if name in FUTURE_FUNCTIONS:
            raise FormulaError(t("formula.future_function", line=line, name=name), line=line)
        if name in UNAVAILABLE:
            raise FormulaError(t("formula.unavailable_data", line=line, name=name), line=line)
        if name in DRAWING or name not in FUNCTIONS:
            raise FormulaError(
                t("formula.unknown_function", line=line, name=name, supported=", ".join(sorted(FUNCTIONS))),
                line=line,
            )
        arity = FUNCTIONS[name][0]
        if len(node.args) not in arity:
            raise FormulaError(
                t("formula.arity", line=line, name=name, want="/".join(map(str, arity)), got=len(node.args)),
                line=line,
            )
        args = [self._eval(a, bars, env, line) for a in node.args]
        return _mk(name, _Ctx(bars, line), args)

    # ---------------------------------------------------------------- warm-up

    def warmup_bars(self) -> int:
        consts: dict[str, float] = {k.upper(): float(v) for k, v in self.params.items()}
        warm: dict[str, int] = {}
        for st in self.statements:
            const = _const(st.expr, consts)
            if st.name and const is not None and st.name.upper() not in consts:
                consts[st.name.upper()] = const
            w = _warm(st.expr, consts, warm)
            if st.name:
                warm[st.name.upper()] = w
        return max(warm.values(), default=0) + 1


def _date_variable(key: str, bars: pd.DataFrame) -> pd.Series:
    idx = pd.DatetimeIndex(bars.index)
    if key == "YEAR":
        vals = idx.year
    elif key == "MONTH":
        vals = idx.month
    elif key == "DAY":
        vals = idx.day
    elif key == "WEEKDAY":
        vals = idx.weekday + 1
    else:
        vals = (idx.year - 1900) * 10000 + idx.month * 100 + idx.day
    return pd.Series(np.asarray(vals, dtype=float), index=bars.index)


def _const(node: Node, consts: dict[str, float]) -> float | None:
    if isinstance(node, Num):
        return node.value
    if isinstance(node, Name):
        return consts.get(node.name.upper())
    if isinstance(node, Unary) and node.op == "-":
        v = _const(node.operand, consts)
        return -v if v is not None else None
    if isinstance(node, Binary) and node.op in ("+", "-", "*", "/"):
        a, b = _const(node.left, consts), _const(node.right, consts)
        if a is None or b is None:
            return None
        res = _arith(node.op, a, b)
        return float(res) if not isinstance(res, pd.Series) else None
    return None


def _warm(node: Node, consts: dict[str, float], warm: dict[str, int]) -> int:
    if isinstance(node, Num | Text):
        return 0
    if isinstance(node, Name):
        return warm.get(node.name.upper(), 0)
    if isinstance(node, Unary):
        return _warm(node.operand, consts, warm)
    if isinstance(node, Binary):
        return max(_warm(node.left, consts, warm), _warm(node.right, consts, warm))
    assert isinstance(node, Call)
    base = max((_warm(a, consts, warm) for a in node.args), default=0)
    spec = FUNCTIONS.get(node.name)
    if spec is None:
        return base
    _, window, factor = spec
    if node.name in ("CROSS", "LONGCROSS"):
        base += 1
    if window is None or window >= len(node.args):
        return base
    n = _const(node.args[window], consts)
    if n is None:
        return base + 60
    return base + int(max(n, 0)) * factor


def compile_formula(source: str, params: dict[str, float] | None = None) -> Program:
    program = Program(source=source, statements=parse(source), params=dict(params or {}))
    program.check()
    return program
