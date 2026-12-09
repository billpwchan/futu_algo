"""Built-in strategies; importing this package registers them."""

from futu_algo.formula import strategy as formula
from futu_algo.strategy.builtin import classic

__all__ = ["classic", "formula"]
