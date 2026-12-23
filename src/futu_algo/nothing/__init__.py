"""Do Nothing: a trading agent that does nothing, and the book that keeps score against it."""

from futu_algo.nothing.agent import trade
from futu_algo.nothing.book import Idea, NothingError, Score, ask, read_book, score

__all__ = ["Idea", "NothingError", "Score", "ask", "read_book", "score", "trade"]
