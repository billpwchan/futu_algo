"""Did this year's trading beat doing nothing?

Every trade is priced again at the end of the year. A purchase scores what the shares are worth
then, dividends included, less what they cost; a sale scores what it brought in less what the
shares went on to be worth; both less their fee. The scores add up to the account as it is minus
the same account without any of the trades.

Amounts are in the ledger's base currency at the year-end rate. Prices and quantities are put
into the shares of the year's last day, so a split between a trade and then changes nothing.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass, field, fields, replace
from datetime import date, timedelta
from typing import Any

from futu_algo.review.fees import exchange_lines, hk_fees, us_fee
from futu_algo.review.ledger import (
    Ledger,
    Market,
    Move,
    Option,
    Position,
    ReviewError,
    Security,
    Trade,
    struck,
)
from futu_algo.review.table import PriceTable

# Tax kept from dividends when the statement does not show it. Funds pay Hong Kong's net.
WITHHOLDING = {"US": 0.30, "HK": 0.0}
INDEXES = ("VOO", "02800.HK")
# A year ends on a weekend or a holiday as often as not; the statement's last day may be earlier.
SAME_END = 4
# An exercise settles into shares within days of the expiry.
SETTLED = 4
# A price this many times beyond the week's closes is not that week's; this many, not that stock's.
OFF, FAR = 1.5, 5.0
HOLDS = (("d0", 0), ("w1", 7), ("m1", 30), ("m3", 90), ("long", math.inf))
EPS = 1e-9


@dataclass
class Report:
    """The review. Every field is a key of the JSON; :meth:`to_dict` only writes the dates out."""

    year: int
    start: date
    end: date
    complete: bool
    source: str
    base: str
    counts: dict[str, int]
    total: float
    turnover: float
    per_turnover: float | None
    right: int
    parts: dict[str, float]
    curve: list[tuple[date, float]]
    index: dict[str, float | None]
    after_sell: dict[str, Any]
    holds: dict[str, dict[str, float]]
    without_worst: dict[str, float] | None
    stocks: list[dict[str, Any]]
    trades: list[dict[str, Any]]
    costs: dict[str, Any]
    account: dict[str, Any] | None
    warnings: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {f.name: _plain(getattr(self, f.name)) for f in fields(self)}


def _plain(x: Any) -> Any:
    if isinstance(x, date):
        return x.isoformat()
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    return x


@dataclass
class _Mark:
    """What one unit is worth at the end, and what it pays on the way there."""

    price: float
    by: str
    # The table's prices are this security's; otherwise its splits and dividends are not either.
    priced: bool
    income: list[tuple[date, float]]

    def paid(self, after: date, until: date) -> float:
        return sum(a for d, a in self.income if after < d <= until)


@dataclass
class _Check:
    """One price against the table's around that day."""

    # Shares at the end for one of the trade's, on the side of a split its price belongs to.
    factor: float
    # The nearest close, in the shares of the trade; None when there is none to compare with.
    near: float | None
    off: bool = False
    far: bool = False


@dataclass
class _Scored:
    i: int
    trade: Trade
    qty: float
    price: float
    mult: float
    rate: float
    fee: float
    gross: float
    after: float

    @property
    def score(self) -> float:
        return self.gross - self.fee


def _lapsed(m: Move) -> bool:
    """Whether the file says this option ran out rather than being exercised or assigned."""
    out = re.search(r"(?:^|;)\s*Ep\s*(?:;|$)|\bopt\s*exp|到期", m.note, re.I)
    return bool(out) and not re.search(r"(?:^|;)\s*(?:A|Ex)\s*(?:;|$)|\bopt\s*(?:ass|exe)|行[权權]|指派", m.note, re.I)


def years_of(ledger: Ledger) -> list[int]:
    return sorted({x.day.year for x in ledger.trades})


def review(ledger: Ledger, table: PriceTable, year: int | None = None) -> Report:
    """Review the trades of ``table``'s year; ``year``, when given, must be that one."""
    if year is not None and year != table.year:
        raise ReviewError("table_year", year=year, table=table.year)
    return _Review(ledger, table).report()


def _settled_strikes(ledger: Ledger, table: PriceTable) -> Ledger:
    """Read a strike that could be 1,100 or 1.1 as the one nearer the price of its stock."""
    settled: dict[str, Security] = {}
    for x in ledger.trades:
        option = x.security.option
        if option is None or option.plain is None or x.key in settled:
            continue
        spot = table.traded_near(option.root, x.day) if option.root in table else None
        if spot:
            plain = abs(math.log(option.plain / spot)) < abs(math.log(option.strike / spot))
        else:
            # A US root the table lacks is an index; Hong Kong's are written in thousandths.
            plain = x.security.market == "US"
        settled[x.key] = struck(x.security, option.plain if plain else option.strike)
    if not settled:
        return ledger
    return replace(ledger, trades=[replace(x, security=settled.get(x.key, x.security)) for x in ledger.trades])


def _ratio(sec: Security, day: date, table: PriceTable) -> float:
    """How many contracts one held on ``day`` had become when it ran out: a stock that splits ten for one
    turns a call at 1,000 into ten at 100. Other ratios change what a contract delivers, not how many."""
    option = sec.option
    if option is None or sec.market != "US" or option.root not in table or day >= option.expiry:
        return 1.0
    n = table.split_factor(option.root, day) / table.split_factor(option.root, min(option.expiry, table.end))
    return round(n) if n > 1 and abs(n - round(n)) < EPS else 1.0


def _after_splits(ledger: Ledger, table: PriceTable) -> Ledger:
    """Every option in the contracts it had become by the end, so that both legs of a trade across a
    split are one contract, as both sides of a stock's are one stock."""
    def became(sec: Security, day: date, price: float) -> tuple[Security, float]:
        n = _ratio(sec, day, table)
        if n == 1 or sec.option is None:
            return sec, 1.0
        strike, near = sec.option.strike, table.close_near(sec.option.root, day)
        if near:
            spot = near * table.split_factor(sec.option.root, day)
            # A file written after the split may have restated it already: no such strike was near the
            # price of the day, and no such call was so cheap.
            nearer = abs(math.log(strike * n / spot)) < abs(math.log(strike / spot))
            if nearer and strike < spot / 3 and (sec.option.right == "P" or price < (spot - strike) / 2):
                return sec, 1.0
        return struck(sec, round(strike / n, 2)), n

    turned: dict[tuple[str, date], tuple[Security, float]] = {}
    trades = []
    for x in ledger.trades:
        sec, n = became(x.security, x.day, x.price)
        turned[x.key, x.day] = sec, n
        trades.append(x if n == 1 else replace(x, security=sec, qty=x.qty * n, price=x.price / n))
    opening = ledger.opening
    if opening:
        held = []
        for p in opening.positions:
            sec, n = became(p.security, table.start, p.price)
            turned[p.key, table.start] = sec, n
            held.append(p if n == 1 else replace(p, security=sec, qty=p.qty * n, price=p.price / n))
        opening = replace(opening, positions=held)
    if all(n == 1 for _, n in turned.values()):
        return ledger
    known = {x.key: x.security for x in [*ledger.trades, *(ledger.opening.positions if ledger.opening else ())]}
    moves = []
    for m in ledger.moves:
        was = known.get(m.key)
        n = _ratio(was, m.day, table) if was else 1.0
        if was and was.option and n != 1:
            m = replace(m, key=struck(was, round(was.option.strike / n, 2)).key, qty=m.qty * n)
        moves.append(m)
    return replace(ledger, trades=trades, opening=opening, moves=moves)


class _Review:
    def __init__(self, ledger: Ledger, table: PriceTable) -> None:
        ledger = _settled_strikes(ledger, table) if ledger.source == "fills" else ledger
        self.ledger = ledger = _after_splits(ledger, table)
        self.table = table
        self.start, self.end = table.start, table.end
        self.warned: list[dict[str, Any]] = []
        self.unrated: dict[str, None] = {}
        # The rates are the onshore yuan's, so that is what the amounts are in.
        self.base = "CNY" if ledger.base in ("CNH", "RMB") else ledger.base
        if table.fx(self.base, self.end) is None:
            self._warn("no_rate", ccy=[self.base])
            self.base = "USD"

        inside = [x for x in ledger.trades if self.start < x.day <= self.end]
        later = sum(x.day > self.end and x.day.year == table.year for x in ledger.trades)
        if later and not inside:
            raise ReviewError("after", year=table.year, end=self.end)
        if later:
            self._warn("after_table", n=later)
        self.trades = [x for x in inside if self._rate(x.ccy) is not None]
        if lost := sorted({x.ccy for x in inside} - {x.ccy for x in self.trades}):
            self._warn("no_rate", ccy=lost, n=len(inside) - len(self.trades))
        if not self.trades:
            years = ", ".join(map(str, years_of(ledger)))
            raise ReviewError("no_trades_year", year=table.year, years=years)
        if ledger.dates:
            self._warn("dates", **ledger.dates)

        self.held = self._held_at_end()
        self.left: dict[str, date] = {}
        for m in ledger.moves:
            if m.kind == "expiry" and m.day <= self.end:
                self.left[m.key] = max(m.day, self.left.get(m.key, m.day))
        # The moves that turned options into shares: one lot of them can go on several days.
        self.settling: dict[str, list[Move]] = defaultdict(list)
        for m in ledger.moves:
            if m.key in self.left and m.kind == "expiry" and not _lapsed(m):
                self.settling[m.key].append(m)
        self.opened = {p.key: p for p in ledger.opening.positions} if ledger.opening else {}
        self.securities = {x.key: x.security for x in self.trades}
        for book in (ledger.opening, ledger.closing):
            for p in book.positions if book else ():
                self.securities.setdefault(p.key, p.security)
        for m in ledger.moves:
            market: Market | None = "HK" if m.key.endswith(".HK") else "US" if m.key in table else None
            self.securities.setdefault(m.key, Security(m.key, market, m.key))
        known: list[Trade | Position] = [*(self.ledger.opening.positions if self.ledger.opening else ()), *self.trades]
        self.contracts = {x.key: x for x in known if x.security.option}
        self._check_prices()
        self.delivered = self._deliveries()
        # What an option held since last year turned into would have come without a single trade.
        carried = {id(x) for k, rows in self.delivered.items() if k in self.opened for x in rows}
        if carried:
            self.trades = [x for x in self.trades if id(x) not in carried]
            self._warn("carried", n=len(carried))
            if not self.trades:
                raise ReviewError("only_carried", year=table.year)
        self.by_key: dict[str, list[Trade]] = defaultdict(list)
        for x in self.trades:
            self.by_key[x.key].append(x)
        self.tax = self._withholding()
        self.mults = {k: self._mult(k) for k in self.by_key}
        self.marks = {k: self._mark(k) for k in self.by_key}
        self.fees, self.hk_lines = self._fees()
        self.scored = [self._score(i, x) for i, x in enumerate(self.trades)]
        self.scores: dict[str, list[_Scored]] = defaultdict(list)
        for s in self.scored:
            self.scores[s.trade.key].append(s)
        self.open = {k for k in self.by_key if self._uneven(k)}

    def _warn(self, code: str, **detail: Any) -> None:
        self.warned.append({"code": code, **detail})

    def _rate(self, ccy: str, day: date | None = None) -> float | None:
        return self.table.rate(ccy, self.base, day or self.end)

    def _worth(self, amount: float, ccy: str, day: date) -> float:
        rate = self._rate(ccy, day)
        if rate is None:
            if amount:
                self.unrated.setdefault(ccy)
            return 0.0
        return amount * rate

    # ------------------------------------------------------------------- marks

    def _covers_end(self) -> bool:
        return self.ledger.end is not None and abs((self.ledger.end - self.end).days) <= SAME_END

    def _held_at_end(self) -> dict[str, Position]:
        if self.ledger.closing is None or not self._covers_end():
            return {}
        return {p.key: p for p in self.ledger.closing.positions if p.qty and p.price > 0 and not p.fund}

    def _withholding(self) -> dict[str, float]:
        """The rate the statement itself shows for US stocks, else the usual one."""
        paid = {"dividend": 0.0, "tax": 0.0}
        for f in self.ledger.flows:
            if f.kind in paid and (f.ccy == "USD" if f.key is None else not f.key.endswith(".HK")):
                paid[f.kind] += self._worth(f.amount, f.ccy, self.end)
        self.unrated.clear()  # a dividend in some other currency says nothing about the US rate
        if paid["dividend"] > 0 and paid["tax"] < 0:
            return {**WITHHOLDING, "US": min(-paid["tax"] / paid["dividend"], 0.3)}
        return WITHHOLDING

    def _mult(self, key: str) -> float:
        if key in self.held:
            return self.held[key].mult
        return Counter(x.mult for x in self.by_key[key]).most_common(1)[0][0]

    def _in_table(self, sec: Security) -> bool:
        return sec.market is not None and sec.option is None and sec.key in self.table

    def _check_prices(self) -> None:
        """Hold every stock's prices against the table's. With none of them near, the code stands for
        something else there and the table is not used for it; one far out among others is a slip in
        the file and cannot count."""
        checks: dict[int, _Check] = {}
        by_key: dict[str, list[tuple[date, _Check]]] = defaultdict(list)
        for i, x in enumerate(self.trades):
            if self._in_table(x.security):
                if any(self._lots(x, c, early=True) for c in self.contracts.values()):
                    # A strike is what was agreed and not what the market paid.
                    checks[i] = _Check(self.table.split_factor(x.key, x.day), None)
                    continue
                checks[i] = self._check(x.key, x.price, x.day)
                by_key[x.key].append((x.day, checks[i]))
        for p in self.ledger.opening.positions if self.ledger.opening else ():
            if p.price > 0 and not p.fund and self._in_table(p.security):
                c = self._check(p.key, p.price, self.start)
                # The statement's price and the table's are of the same evening, so there is no wild day to blame.
                by_key[p.key].append((self.start, _Check(c.factor, c.near, c.off, c.off)))
        # A list and not a set: the warnings follow it.
        self.mismatched = [
            k for k, mine in by_key.items()
            if all(c.off for _, c in mine) and (any(c.far for _, c in mine) or len({d for d, _ in mine}) > 1)]
        self.factors: dict[int, float] = {}
        kept = []
        for code in ("price_left", "price_odd"):
            for i, x in enumerate(self.trades):
                v = checks.get(i)
                if v and v.off and x.key not in self.mismatched and v.far == (code == "price_left"):
                    self._warn(code, key=x.key, day=x.day, price=x.price, near=v.near)
        for i, x in enumerate(self.trades):
            v = checks.get(i)
            if v and x.key not in self.mismatched:
                if v.far:
                    continue
                self.factors[id(x)] = v.factor
            kept.append(x)
        self.trades = kept

    def _lots(self, x: Trade, contract: Trade | Position, *, early: bool = False) -> float:
        """The contracts a stock trade would settle, 0 when it is no exercise or assignment: whole ones, at
        the strike, around the day the option ended or, with ``early``, any time before."""
        option, sec = contract.security.option, x.security
        if option is None or sec.option:
            return 0.0
        n = _ratio(contract.security, x.day, self.table)
        lots = x.qty * n / contract.mult
        if abs(x.price - option.strike * n) >= 0.005 * n or lots < 0.5 or abs(lots - round(lots)) > EPS:
            return 0.0
        late = (x.day - option.expiry).days
        near = -SETTLED <= late <= SETTLED
        if contract.key in self.left:
            # The file's own word on when it was settled leaves less to guess than the expiry does.
            near = any(-1 <= (x.day - m.day).days <= SETTLED for m in self.settling.get(contract.key, ()))
        if contract.security.market == "HK" and not option.root.isdigit():
            # Hong Kong's contracts name their stock by letters, so only the date can vouch for it.
            return lots if sec.market == "HK" and near else 0.0
        same = sec.key.removesuffix(".HK").lstrip("0") == option.root.removesuffix(".HK").lstrip("0")
        return lots if same and (near or (early and late < 0)) else 0.0

    def _deliveries(self) -> dict[str, list[Trade]]:
        """The stock trades each option was settled by, on the side its position asks for and for no more of
        it than there was. Well before the expiry, only a price the market did not pay gives one away."""
        out: dict[str, list[Trade]] = defaultdict(list)
        taken: set[int] = set()
        for key, contract in self.contracts.items():
            option = contract.security.option
            assert option is not None
            mine = [x for x in self.trades if x.key == key]
            begun = self.opened[key].qty if key in self.opened else 0.0
            most = math.inf
            if key in self.left:
                most = math.fsum(abs(m.qty) for m in self.settling.get(key, ()))
            elif abs(begun + math.fsum(o.side * o.qty for o in mine)) < EPS:
                continue  # trades alone closed it, so there was nothing left to deliver
            settled = 0.0
            for x in self.trades:
                if id(x) in taken or not (lots := self._lots(x, contract, early=True)):
                    continue
                off = key not in self.left and self._in_table(x.security) and self._check(x.key, x.price, x.day).off
                if not off and not self._lots(x, contract):
                    continue
                held = begun + math.fsum(o.side * o.qty for o in mine if o.day <= x.day)
                if x.side * held * (1 if option.right == "C" else -1) > 0 and settled + lots <= min(abs(held), most) + EPS:
                    out[key].append(x)
                    taken.add(id(x))
                    settled += lots
        return dict(out)

    def _check(self, key: str, price: float, day: date) -> _Check:
        around = self.table.closes_around(key, day)
        # The day itself, the day before and the day after: a trade by a split may be dated by another
        # clock, and its price shows which shares it was in.
        factors = [self.table.split_factor(key, day + timedelta(days=n)) for n in (0, -1, 1)]
        if not around:
            return _Check(factors[0], None)
        if price <= 0:
            return _Check(factors[0], around[0] * factors[0])
        factor = min(factors, key=lambda f: abs(math.log(price / f / around[0])))
        own = price / factor
        return _Check(factor, around[0] * factor, own > OFF * max(around) or own < min(around) / OFF,
                      own > FAR * max(around) or own < min(around) / FAR)

    def _priced(self, key: str) -> bool:
        return self._in_table(self.securities[key]) and key not in self.mismatched

    def _split(self, key: str, day: date) -> float:
        return self.table.split_factor(key, day) if self._priced(key) else 1.0

    def _own_price(self, x: Trade) -> float:
        """The trade's price per unit in end-of-year shares, from its gross amount."""
        return x.value / (x.qty * self.factors.get(id(x), 1.0) * self.mults[x.key])

    def _ended(self, key: str) -> date | None:
        """When an option stopped existing: at expiry, or earlier when the last of it was assigned."""
        option = self.securities[key].option
        if option is None or key in self.held:
            return None
        day = min(option.expiry, self.left.get(key, option.expiry))
        if any(x.day > day for x in self.by_key.get(key, ())):
            day = option.expiry
        return day if day <= self.end else None

    def _at_expiry(self, key: str) -> float | None:
        """What one unit of an option kept to its last day was worth; None when that cannot be told.

        One bought or sold this year and exercised is worth nothing: the shares it turned into are a trade
        of their own at the strike. One held since last year would have turned into them without any trade,
        so it is worth what they went on to be. Where the file shows no end, it is the stock's close that
        day; bought and sold within the year, it has no end to price."""
        option = self.securities[key].option
        rows, left = self.delivered.get(key, []), key in self.left
        if option is None:
            return 0.0
        if key not in self.opened:
            return 0.0 if rows or left or not self._uneven(key) else self._intrinsic(key, option)
        contract = self.contracts[key]
        early = [x for x in rows if (x.day - option.expiry).days < -SETTLED]
        gone = math.fsum(self._lots(x, contract, early=True) * x.side for x in early) * (1 if option.right == "C" else -1)
        kept = self.opened[key].qty + self._traded(key) - gone
        if len(early) < len(rows):
            got = self._as_shares([x for x in rows if x not in early])
            return got if got is None else got / (kept * contract.mult)
        worth = self._intrinsic(key, option)
        if not left or (early and abs(kept) < EPS):
            return worth
        # The file has it ending and no shares for it, which fits only one that was worth nothing.
        lapsed = any(_lapsed(m) for m in self.ledger.moves if m.key == key)
        return 0.0 if lapsed or worth is None or worth < 0.02 * option.strike else None

    def _untouched(self, p: Position) -> float | None:
        """What an option held since last year came to without a trade: the shares it is known to have turned
        into, but for what the year's own trades in it put there."""
        worth, rows = self._at_expiry(p.key), self.delivered.get(p.key)
        if not rows:
            return worth and p.qty * p.mult * worth
        got, traded = self._as_shares(rows), self._traded(p.key)
        if got is None or (worth is None and traded):
            return None
        return got - traded * p.mult * (worth or 0.0)

    def _traded(self, key: str) -> float:
        return math.fsum(x.side * x.qty for x in self.by_key.get(key, ()))

    def _as_shares(self, rows: list[Trade]) -> float | None:
        """What the shares of an exercise or assignment were worth at the end beyond the strike."""
        got = 0.0
        for x in rows:
            mark = self._mark(x.key)
            if mark.by == "last" and x.key not in self.by_key:
                return None
            worth = self.factors.get(id(x), 1.0) * (mark.price + mark.paid(x.day, self.end))
            got += x.side * x.qty * (worth - x.price)
        return got

    def _intrinsic(self, key: str, option: Option) -> float | None:
        """By its stock's close on the last day; None when the stock has no price."""
        market = self.securities[key].market
        stock = f"{option.root:0>5}.HK" if option.root.isdigit() else option.root
        if (market != "US" and not option.root.isdigit()) or stock not in self.table:
            return None
        first = self.start if key in self.opened else min(x.day for x in self.by_key[key])
        ratio = self.table.split_factor(stock, first) / self.table.split_factor(stock, option.expiry)
        if abs(ratio - 1) > EPS and _ratio(self.securities[key], first, self.table) == 1:
            return None  # an odd split changes what the contract delivers
        spot = self.table.traded_near(stock, option.expiry)
        if spot is None:
            return None
        return max(spot - option.strike if option.right == "C" else option.strike - spot, 0.0)

    def _uneven(self, key: str) -> bool:
        """Whether the year bought and sold different amounts, so that the end price matters."""
        mine = [x.side * x.qty * self.factors.get(id(x), 1.0) for x in self.by_key.get(key, ())]
        return abs(math.fsum(mine)) > EPS * math.fsum(map(abs, mine))

    def _mark(self, key: str) -> _Mark:
        priced = self._priced(key)
        keep = 1 - self.tax.get(self.securities[key].market or "", 0.0)
        income = [(d, a * keep) for d, a in self.table.dividends(key)] + self.table.spins(key) if priced else []
        if key in self.held:
            return _Mark(self.held[key].price, "statement", priced, income)
        if self._ended(key):
            return _Mark(self._at_expiry(key) or 0.0, "expired", False, [])
        if priced and (last := self.table.closes(key)[-1]) is not None:
            return _Mark(last, "table", True, income)
        trades = self.by_key.get(key)
        return _Mark(self._own_price(trades[-1]) if trades else 0.0, "last", priced, income)

    # ------------------------------------------------------------------- fees

    def _fees(self) -> tuple[list[float], list[dict[str, float] | None]]:
        """Each trade's fee, and for Hong Kong stocks its lines, in the trade's currency."""
        orders: dict[Any, float] = defaultdict(float)
        shares: dict[Any, float] = defaultdict(float)
        missing = 0
        for i, x in enumerate(self.trades):
            order = i if x.order is None else (x.order, x.key)
            orders[order] += x.value
            shares[order] += x.qty
        fees: list[float] = []
        lines: list[dict[str, float] | None] = []
        for i, x in enumerate(self.trades):
            missing += x.fee is None
            sec = x.security
            order = i if x.order is None else (x.order, x.key)
            whole = orders[order]
            if sec.market != "HK" or sec.option is not None:
                fee = x.fee
                if fee is None and sec.market == "US" and sec.option is None:
                    fee = us_fee(x.side, shares[order], whole, x.day, sec.code) * x.value / whole
                fees.append(fee or 0.0)
                lines.append(None)
                continue
            # The schedules are in Hong Kong dollars, whatever the counter trades in.
            to_hkd = self.table.rate(x.ccy, "HKD", x.day) or 1.0
            law = hk_fees(x.value * to_hkd, x.day, sec.code)
            stamp, exchange = law.stamp_duty / to_hkd, exchange_lines(law) / to_hkd
            if x.fee is None:
                plan = hk_fees(whole * to_hkd, x.day, sec.code)
                broker = (plan.commission + plan.platform) / to_hkd * x.value / whole
                fees.append(stamp + exchange + broker)
                lines.append({"stamp": stamp, "exchange": exchange, "broker": broker})
            else:
                fees.append(x.fee)
                lines.append(x.items or {"stamp": stamp, "exchange": exchange,
                                         "broker": max(x.fee - stamp - exchange, 0.0)})
        if missing:
            self._warn("fees_missing", n=missing)
        return fees, lines

    def _score(self, i: int, x: Trade) -> _Scored:
        mark, mult = self.marks[x.key], self.mults[x.key]
        qty, price = x.qty * self.factors.get(id(x), 1.0), self._own_price(x)
        rate = self._rate(x.ccy) or 0.0
        gain = mark.price + mark.paid(x.day, self.end) - price
        return _Scored(i, x, qty, price, mult, rate, self.fees[i] * rate, x.side * qty * mult * gain * rate, gain)

    # ------------------------------------------------------------------- the report

    def report(self) -> Report:
        total = math.fsum(s.score for s in self.scored)
        turnover = math.fsum(s.trade.value * s.rate for s in self.scored)
        parts, holds = self._parts()
        unpriced = {k for k in self.open if self.marks[k].by == "last" and k not in self.mismatched}
        # Still open at a price the market has not confirmed for a while: halted or delisted.
        stale = {k for k in self.open if self.marks[k].by == "table" and k in self.table.stale}
        # The shares handed out count at what they were worth that day, not at the end.
        spun = {k for k in self.by_key if self._priced(k)
                and any(x.day < d for x in self.by_key[k] for d, _ in self.table.spins(k))}
        # Options that ran out and the file does not say how.
        ran_out = {k: self._at_expiry(k) for k in self.open if self.marks[k].by == "expired"}
        worth = {k for k, x in ran_out.items() if x and k not in self.opened}
        blind = {k for k, x in ran_out.items() if x is None}
        blind |= {k for k, p in self.opened.items() if self._ended(k) and self._untouched(p) is None}
        for code, found in (("mismatch", self.mismatched), ("unpriced", unpriced), ("stale", stale), ("spin", spun),
                            ("expired", worth), ("expired_blind", blind)):
            for key in dict.fromkeys([*self.by_key, *self.opened]):
                if key in found:
                    self._warn(code, key=key)
        account = self._account(total)
        # A cancelled order was read and is rightly not a trade; the warning is for rows that were not read.
        why = Counter(s.why for s in self.ledger.skipped if s.why != "cancelled")
        if why.pop("forex", 0):
            self._warn("forex")
        if why:
            self._warn("skipped", n=sum(why.values()), why=dict(why))
        if self.ledger.amounts:
            self._warn("amount", n=self.ledger.amounts)
        if self.ledger.repeats:
            self._warn("repeats", n=self.ledger.repeats)
        options = sum(self.securities[k].option is not None for k in self.by_key)
        return Report(
            year=self.table.year, start=self.start, end=self.end, complete=self.table.complete,
            source=self.ledger.source, base=self.base,
            counts={
                "trades": len(self.trades),
                "buys": sum(x.side > 0 for x in self.trades),
                "sells": sum(x.side < 0 for x in self.trades),
                "stocks": len(self.by_key) - options,
                "options": options,
                "skipped": len(self.ledger.skipped),
            },
            total=total, turnover=turnover, per_turnover=total / turnover if turnover else None,
            right=sum(s.score > 0 for s in self.scored),
            parts=parts, curve=self._curve(), index={k: self._same_money(k) for k in INDEXES},
            after_sell=self._after_sell(), holds=holds, without_worst=self._without_worst(total),
            stocks=self._stocks(), trades=[self._row(s) for s in self.scored], costs=self._costs(turnover),
            account=account, warnings=self.warned,
        )

    def _parts(self) -> tuple[dict[str, float], dict[str, dict[str, float]]]:
        """Match each trade against the open lots on the other side, first in first out."""
        parts = dict.fromkeys(("trips_won", "trips_lost", "kept", "sold", "fees"), 0.0)
        holds: dict[str, dict[str, float]] = {k: {"trips": 0, "won": 0, "pnl": 0.0} for k, _ in HOLDS}
        lots: dict[str, deque[tuple[_Scored, float]]] = defaultdict(deque)
        for s in self.scored:
            parts["fees"] -= s.fee
            left, open_lots = s.qty, lots[s.trade.key]
            while left > EPS * s.qty and open_lots and open_lots[0][0].trade.side != s.trade.side:
                lot, had = open_lots.popleft()
                q = min(left, had)
                left -= q
                if had - q > EPS * lot.qty:
                    open_lots.appendleft((lot, had - q))
                paid = self.marks[s.trade.key].paid(lot.trade.day, s.trade.day)
                pnl = lot.trade.side * q * s.mult * (s.price + paid - lot.price) * s.rate
                parts["trips_won" if pnl > 0 else "trips_lost"] += pnl
                days = (s.trade.day - lot.trade.day).days
                hold = holds[next(k for k, most in HOLDS if days <= most)]
                net = pnl - lot.fee * q / lot.qty - s.fee * q / s.qty
                hold["trips"] += 1
                hold["won"] += net > 0
                hold["pnl"] += net
            if left > EPS * s.qty:
                open_lots.append((s, left))
        for rest in lots.values():
            for lot, left in rest:
                parts["kept" if lot.trade.side > 0 else "sold"] += lot.gross * left / lot.qty
        return parts, holds

    def _curve(self) -> list[tuple[date, float]]:
        gaps = [0.0] * len(self.table.grid)
        for key in self.by_key:
            mark, ended = self.marks[key], self._ended(key)
            closes = self.table.closes(key) if mark.priced else [None] * len(gaps)
            mine = self.scores[key]
            # Running position and what it cost, a dividend counted from the day after each trade.
            units = cost = 0.0
            last, at = 0.0, 0
            for w, day in enumerate(self.table.grid):
                while at < len(mine) and mine[at].trade.day <= day:
                    s = mine[at]
                    signed = s.trade.side * s.qty * s.mult * s.rate
                    units += signed
                    cost += signed * (s.price + mark.paid(self.start, s.trade.day)) + s.fee
                    last, at = s.price, at + 1
                close = closes[w]
                if day == self.end:
                    price = mark.price
                elif close is not None:
                    price = close / self.table.split_factor(key, day)
                else:
                    price = mark.price if ended and ended <= day else last
                gaps[w] += units * (price + mark.paid(self.start, day)) - cost
        return list(zip(self.table.grid, gaps, strict=True))

    def _growth(self, index: str, day: date) -> float | None:
        a, b = self.table.level(index, day), self.table.level(index, self.end)
        return None if not a or b is None else b / a - 1

    def _same_money(self, index: str) -> float | None:
        out = 0.0
        for s in self.scored:
            growth = self._growth(index, s.trade.day)
            if growth is None:
                return None
            out += s.trade.side * s.trade.value * s.rate * growth
        return out

    def _after_sell(self) -> dict[str, Any]:
        rows = [{"i": s.i, "later": -s.gross} for s in self.scored
                if s.trade.side < 0 and s.trade.security.option is None
                and self.marks[s.trade.key].by in ("table", "statement")]
        rows.sort(key=lambda r: -r["later"])
        return {
            "n": len(rows), "up": sum(r["later"] > 0 for r in rows),
            "missed": math.fsum(max(r["later"], 0.0) for r in rows),
            "dodged": math.fsum(max(-r["later"], 0.0) for r in rows), "rows": rows,
        }

    def _without_worst(self, total: float) -> dict[str, float] | None:
        """How few trades the loss hangs on."""
        if total >= 0:
            return None
        rest = total
        worst = sorted(s.score for s in self.scored)
        for k, x in enumerate(worst[:min(10, int(0.2 * len(worst) + EPS))], 1):
            rest -= x
            if rest >= 0:
                return {"k": k, "total": rest}
        return None

    def _stocks(self) -> list[dict[str, Any]]:
        out = []
        for key, mine in self.scores.items():
            out.append({
                "key": key, "name": self._name(key), "trades": len(mine), "score": math.fsum(s.score for s in mine),
                "fees": math.fsum(s.fee for s in mine), "turnover": math.fsum(s.trade.value * s.rate for s in mine),
                "end_mark": self.marks[key].price, "marked_by": self.marks[key].by,
            })
        return sorted(out, key=lambda r: -r["score"])

    def _name(self, key: str) -> str:
        return next((x.security.name for x in self.by_key[key] if x.security.name), self.securities[key].name)

    def _row(self, s: _Scored) -> dict[str, Any]:
        x = s.trade
        # Marked at the last trade itself, a trade has nothing to be compared with.
        known = s.price and self.marks[x.key].by != "last"
        return {
            "i": s.i, "day": x.day, "time": x.time, "key": x.key, "name": self._name(x.key), "side": x.side,
            "qty": x.qty, "price": x.price, "ccy": x.ccy, "value": x.value, "fee": s.fee, "score": s.score,
            "after": s.after / s.price if known else None,
        }

    def _costs(self, turnover: float) -> dict[str, Any]:
        total = math.fsum(s.fee for s in self.scored)
        hk = [(s, lines) for s, lines in zip(self.scored, self.hk_lines, strict=True) if lines is not None]
        return {
            "total": total, "turnover": turnover, "rate": total / turnover if turnover else None,
            "hk": {k: math.fsum(lines[k] * s.rate for s, lines in hk) for k in ("stamp", "exchange", "broker")} if hk else None,
        }

    # ------------------------------------------------------------------- the account

    def _account(self, total: float) -> dict[str, Any] | None:
        led = self.ledger
        if led.opening is None or led.closing is None:
            return None
        if not self._covers_end() or led.start is None or abs((led.start - self.start).days) > SAME_END:
            self._warn("period", start=led.start, end=led.end)
            return None

        def nav(cash: dict[str, float], positions: list[Position], day: date) -> float:
            return math.fsum([*(self._worth(x, c, day) for c, x in cash.items()),
                              *(self._worth(p.value, p.ccy, day) for p in positions)])

        opened = nav(led.opening.cash, led.opening.positions, self.start)
        closed = nav(led.closing.cash, led.closing.positions, self.end)
        brought = self._external()
        paid_in = [(d, x) for d, x, _ in brought]
        external = math.fsum(x for _, x in paid_in)
        profit = closed - opened - external
        span = (self.end - self.start).days
        capital = opened + math.fsum(x * (self.end - d).days / span for d, x in paid_in)

        kept = [self._worth(x, c, self.end) for c, x in led.opening.cash.items()]
        kept += [self._worth(self._if_kept(p), p.ccy, self.end) for p in led.opening.positions]
        # What came in would have been left alone too, and gained or lost from that day on.
        nothing = math.fsum(kept) - opened + math.fsum(later for _, _, later in brought)
        other = profit - nothing - total

        if self.unrated:
            # Leaving money out would make every percentage wrong, so there is no account at all.
            told = {c for w in self.warned if w["code"] == "no_rate" for c in w["ccy"]}
            if new := [c for c in self.unrated if c not in told]:
                self._warn("no_rate", ccy=new)
            return None

        pct: dict[str, float | None] | None = None
        if capital > 0 and capital >= 0.01 * max(opened, closed):
            pct = {"you": profit / capital, "nothing": nothing / capital}
            for k in INDEXES:
                grown = [(x, self._growth(k, d)) for d, x in [(self.start, opened), *paid_in]]
                pct[k] = None if any(g is None for _, g in grown) else math.fsum(x * (g or 0.0) for x, g in grown) / capital
            if abs(other) > 0.03 * capital:
                self._warn("other_large", share=other / capital)
        return {"open": opened, "close": closed, "external": external, "profit": profit, "nothing": nothing,
                "other": other, "capital": capital, "pct": pct}

    def _external(self) -> list[tuple[date, float, float]]:
        """Money and shares that came in from outside or left: the day, what they were worth then,
        and how much more they are worth at the end, left alone."""
        led = self.ledger
        out: list[tuple[date, float, float]] = []

        def add(day: date, then: float, now: float, ccy: str) -> None:
            worth = self._worth(then, ccy, day)
            out.append((day, worth, self._worth(now, ccy, self.end) - worth))

        for f in led.flows:
            if f.kind == "external" and self.start < f.day <= self.end:
                add(f.day, f.amount, f.amount, f.ccy)
        guessed = []
        books = [p for b in (led.closing, led.opening) if b for p in b.positions]
        for m in led.moves:
            if m.kind != "external" or not self.start < m.day <= self.end:
                continue
            known = next((p for p in books if p.key == m.key), None)
            trades = self.by_key.get(m.key, [])
            ccy = known.ccy if known else trades[0].ccy if trades else "HKD" if m.key.endswith(".HK") else "USD"
            mult = known.mult if known else trades[0].mult if trades else 1.0
            price = None
            if (m.key in self.table and m.key not in self.mismatched
                    and (m.key not in self.securities or self._in_table(self.securities[m.key]))):
                price = self.table.close_near(m.key, m.day)
                price = price and price * self.table.split_factor(m.key, m.day)
            if price is None:
                guessed.append(m.key)
                price = known.price if known else trades[-1].price if trades else 0.0
            then = now = m.qty * mult * price
            mark = self.marks.get(m.key) or self._mark(m.key)
            if mark.by != "last" or trades:
                now = m.qty * mult * self._split(m.key, m.day) * (mark.price + mark.paid(m.day, self.end))
            add(m.day, then, now, ccy)
        for key in dict.fromkeys(guessed):
            self._warn("move_unpriced", key=key)
        return out

    def _if_kept(self, p: Position) -> float:
        """What an opening holding would be worth at the end, untouched."""
        if p.fund:
            return p.value
        if self._ended(p.key):
            return self._untouched(p) or 0.0
        mark = self.marks.get(p.key) or self._mark(p.key)
        price = mark.price
        if mark.by == "last" and p.key not in self.by_key:
            price = p.price / self._split(p.key, self.start)
        return p.qty * p.mult * self._split(p.key, self.start) * (price + mark.paid(self.start, self.end))


def review_year(ledger: Ledger, load: Callable[[int], PriceTable], year: int | None = None) -> Report:
    """Review ``year`` on the table ``load`` finds for it. Without one, the latest year the file has
    trades in, or in January and February the one just finished, when the file has both."""
    if not any(x.security.market for x in ledger.trades):
        raise ReviewError("market")
    years = years_of(ledger)
    last = years[-1]
    early = not any(x.day >= date(last, 3, 1) for x in ledger.trades)
    chosen = year or (last - 1 if early and last - 1 in years else last)
    if chosen not in years:
        raise ReviewError("no_trades_year", year=chosen, years=", ".join(map(str, years)))
    return review(ledger, load(chosen), chosen)
