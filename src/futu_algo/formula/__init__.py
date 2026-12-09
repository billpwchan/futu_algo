"""通达信 / 富途指标 formulas as strategies: parse, evaluate and trade them."""

from futu_algo.formula.runtime import Program, compile_formula
from futu_algo.formula.strategy import FormulaStrategy, looks_like_formula

__all__ = ["FormulaStrategy", "Program", "compile_formula", "looks_like_formula"]
