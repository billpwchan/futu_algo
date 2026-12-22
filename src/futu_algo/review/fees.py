"""What a trade is charged when the file does not say, and Hong Kong's charges split the way the
review shows them. The rates live in :mod:`futu_algo.market.costs`.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

from futu_algo.market.costs import FeeBreakdown, HKCostModel, USCostModel
from futu_algo.market.instrument import Instrument

_MODEL = HKCostModel()
_US = USCostModel()
# HKEX allocates codes by product type; exchange-traded funds pay no stamp duty.
_FUNDS = ((2800, 2849), (3000, 3199), (7200, 7399), (7500, 7599), (9000, 9199), (9800, 9849),
          (82800, 82849), (83000, 83199))


def is_fund(code: str) -> bool:
    return code.isdigit() and any(a <= int(code) <= b for a, b in _FUNDS)


def is_warrant(code: str) -> bool:
    """Warrants, inline warrants and callable bull/bear contracts: no stamp duty either."""
    return code.isdigit() and 10000 <= int(code) <= 79999


def hk_fees(value: float, day: date, code: str) -> FeeBreakdown:
    """Statutory lines plus Futu's fixed plan for one order of ``value`` Hong Kong dollars."""
    stock = Instrument(f"HK.{code}", security_type="ETF" if is_fund(code) else "STOCK")
    fees = _MODEL.fees("BUY", 1, value, stock, day)
    return replace(fees, stamp_duty=0.0) if is_warrant(code) else fees


def us_fee(side: int, qty: float, value: float, day: date, code: str) -> float:
    """Futu's US plan and the regulators' charges on sales, for one order in US dollars."""
    # The model multiplies the two back together, so a fraction of a share is charged as it is.
    return _US.fees("BUY" if side > 0 else "SELL", qty, value / qty, Instrument(f"US.{code}"), day).total  # type: ignore[arg-type]


def exchange_lines(f: FeeBreakdown) -> float:
    return f.exchange + f.levies + f.settlement


def counter_currency(code: str) -> str:
    """The currency a Hong Kong code trades in, for a file that does not say: a leading 8 is the
    yuan counter, and 9000-9199 and 9800-9849 are the US dollar counters of funds."""
    n = int(code) if code.isdigit() else 0
    if 80000 <= n <= 89999:
        return "CNY"
    return "USD" if 9000 <= n <= 9199 or 9800 <= n <= 9849 else "HKD"
