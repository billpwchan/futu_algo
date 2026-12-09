"""What a strategy keeps in Hong Kong after stamp duty, fees and the spread.

One run per symbol at the user's ticket, all in, orders at the next open, every position sold
at the end. Costs are taken from that same run, so the identity

    before costs = after costs + statutory + broker + slippage

holds to the cent. Buy and hold is the same stock bought at the first open, dividends kept,
sold at the last close with the same fees.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from futu_algo.backtest.runner import build_cost_model, make_feed
from futu_algo.backtest.simulator import Simulator, SymbolFeed, buy_and_hold
from futu_algo.backtest.types import Book
from futu_algo.config import CostsConfig, ExecutionConfig, ExitRules, SizingConfig
from futu_algo.data.public import PublicBars, PublicSource, default_cache_dir
from futu_algo.data.schema import signal_bars
from futu_algo.errors import ConfigError, DataError, StrategyError
from futu_algo.formula.strategy import FormulaStrategy, looks_like_formula
from futu_algo.i18n import t
from futu_algo.market.costs import HKBrokerFees
from futu_algo.market.instrument import Instrument, normalize_symbol
from futu_algo.strategy.base import Strategy
from futu_algo.strategy.lookahead import check_lookahead
from futu_algo.strategy.registry import available, create_strategy
from futu_algo.verify.universe import Window
from futu_algo.verify.universe import load as load_universe

TICKETS = (10_000, 30_000, 100_000, 300_000, 1_000_000)
MARKET_REFERENCE = "HK.02800"
STATUTORY = ("stamp_duty", "exchange", "levies", "settlement")
BROKER = ("commission", "platform")

PLANS: dict[str, HKBrokerFees] = {
    "futu": HKBrokerFees(),
    "statutory": HKBrokerFees(commission_rate=0.0, commission_min=0.0, platform_fee=0.0),
}


# --------------------------------------------------------------------------- inputs


_HK_FORMS = (
    re.compile(r"^(?:HK[.:]?)?(\d{1,5})$", re.I),
    re.compile(r"^(\d{1,5})\.HK$", re.I),
)


def user_symbol(text: str) -> str:
    """``700``, ``00700``, ``0700.HK``, ``hk00700``, ``HK.00700``, ``AAPL`` or ``US.AAPL``."""
    t = text.strip()
    for rx in _HK_FORMS:
        m = rx.match(t)
        if m:
            return f"HK.{int(m.group(1)):05d}"
    if "." in t and t.split(".", 1)[0].upper() in ("HK", "US"):
        return normalize_symbol(t)
    if re.fullmatch(r"[A-Za-z][A-Za-z.\-]{0,9}", t):
        return f"US.{t.upper()}"
    raise ConfigError(f"Not a symbol: {text!r} (try 00700, 0700.HK or AAPL)")


def resolve_strategy(text: str, params: dict[str, Any] | None = None) -> Strategy:
    """A built-in name, a formula file, or formula text."""
    spec = text.strip()
    names = available()
    if spec in names:
        return create_strategy(spec, dict(params or {}))
    path = Path(spec).expanduser()
    if len(spec) < 260 and "\n" not in spec and path.suffix and path.is_file():
        source = path.read_text(encoding="utf-8", errors="replace")
        return FormulaStrategy({"source": source, "params": dict(params or {}), "title": path.stem})
    if looks_like_formula(spec):
        return FormulaStrategy({"source": spec, "params": dict(params or {})})
    raise StrategyError(
        f"{text!r} is neither a built-in strategy ({', '.join(n for n in names if n != 'formula')}), "
        "a formula file, nor formula text"
    )


@dataclass(frozen=True)
class VerifyRequest:
    strategy: str
    symbols: tuple[str, ...]
    ticket: float = 100_000
    start: date | None = None
    end: date | None = None
    plan: str = "futu"
    broker: HKBrokerFees | None = None
    slippage_ticks: float = 1.0
    params: dict[str, Any] = field(default_factory=dict)
    hold: int | None = None
    tickets: tuple[float, ...] = TICKETS
    name: str | None = None
    # An index key such as "hsi": run on every stock while it was in the index, in place of symbols.
    universe: str | None = None


# --------------------------------------------------------------------------- outputs


@dataclass
class CostSplit:
    statutory: float = 0.0
    broker: float = 0.0
    slippage: float = 0.0
    stamp_duty: float = 0.0

    @property
    def total(self) -> float:
        return self.statutory + self.broker + self.slippage


@dataclass
class YearRow:
    year: int
    strategy: float
    hold: float


@dataclass
class Curves:
    """Account value over time, sampled weekly: after costs, after costs plus every cost paid
    so far (so the last point is the before-costs total), and buy and hold."""

    dates: list[str]
    net: list[float]
    gross: list[float]
    hold: list[float]


@dataclass
class SymbolVerdict:
    symbol: str
    name: str
    lot_size: int
    last_close: float
    source: str
    first_day: str
    last_day: str
    years: float
    gross: float
    net: float
    hold: float
    costs: CostSplit
    dividends: float
    trades: int
    open_at_end: bool
    edge_per_trade: float | None
    cost_per_trade: float | None
    exposure: float
    max_drawdown: float
    hold_max_drawdown: float
    without_top: float | None
    top_removed: int
    years_beat_hold: int
    by_year: list[YearRow]
    ticket_curve: dict[str, float]
    # Tickets at which at least one signal could not buy a single board lot.
    ticket_short: list[str]
    # Tickets that never bought anything.
    ticket_never: list[str]
    ticket_share_of_turnover: float | None
    curves: Curves | None = None
    skipped_buys: int = 0
    # Money put into closed round trips, in tickets, so per-trip figures can be pooled exactly.
    traded: float = 0.0

    @property
    def trades_per_year(self) -> float:
        return self.trades / self.years if self.years > 0 else 0.0

    @property
    def cost_share_of_gross(self) -> float | None:
        if self.gross <= 0:
            return None
        return self.costs.total / self.gross


@dataclass
class Pooled:
    """Every stock's time in an index as one account per stock-year.

    Rates compound per stock-year, so a stock held for ten years weighs ten times one held for
    one. The gap between before and after costs is split by what was actually paid.
    """

    universe: str
    stocks: int
    windows: int
    stock_years: float
    gross: float
    net: float
    hold: float
    costs: CostSplit
    trades_per_year: float
    edge_per_trade: float | None
    cost_per_trade: float | None
    beat_hold: int
    by_year: list[YearRow]
    # Members with no daily bars, and the stock-years they would have added.
    missing: list[str] = field(default_factory=list)
    missing_years: float = 0.0


def pool(universe: str, rows: list[SymbolVerdict], missing: list[str], missing_years: float) -> Pooled:
    years = sum(r.years for r in rows) or 1.0

    def rate(values: list[float]) -> float:
        return math.exp(sum(math.log1p(max(v, -0.999999)) for v in values) / years) - 1

    gross, net = rate([r.gross for r in rows]), rate([r.net for r in rows])
    paid = CostSplit(
        statutory=sum(r.costs.statutory for r in rows),
        broker=sum(r.costs.broker for r in rows),
        slippage=sum(r.costs.slippage for r in rows),
        stamp_duty=sum(r.costs.stamp_duty for r in rows),
    )
    k = (gross - net) / paid.total if paid.total > 0 else 0.0
    traded = sum(r.traded for r in rows)
    # A stock that left and rejoined the index is one stock: its stretches chain together.
    by_stock: dict[str, tuple[float, float]] = {}
    for r in rows:
        n, h = by_stock.get(r.symbol, (1.0, 1.0))
        by_stock[r.symbol] = (n * (1 + r.net), h * (1 + r.hold))
    edge = cost = None
    if traded > 0:
        edge = sum((r.edge_per_trade or 0.0) * r.traded for r in rows) / traded
        cost = sum((r.cost_per_trade or 0.0) * r.traded for r in rows) / traded
    return Pooled(
        universe=universe,
        stocks=len({r.symbol for r in rows}),
        windows=len(rows),
        stock_years=years,
        gross=gross,
        net=net,
        hold=rate([r.hold for r in rows]),
        costs=CostSplit(paid.statutory * k, paid.broker * k, paid.slippage * k, paid.stamp_duty * k),
        trades_per_year=sum(r.trades for r in rows) / years,
        edge_per_trade=edge,
        cost_per_trade=cost,
        beat_hold=sum(n > h for n, h in by_stock.values()),
        by_year=_pooled_years(rows),
        missing=missing,
        missing_years=missing_years,
    )


def _pooled_years(rows: list[SymbolVerdict]) -> list[YearRow]:
    """Each calendar year averaged over the stocks in the index that year, by days held."""
    acc: dict[int, list[float]] = {}
    for r in rows:
        first, last = date.fromisoformat(r.first_day), date.fromisoformat(r.last_day)
        for y in r.by_year:
            a, b = max(first, date(y.year, 1, 1)), min(last, date(y.year, 12, 31))
            w = max((b - a).days + 1, 1) / 365.0
            if math.isnan(y.strategy) or math.isnan(y.hold):
                continue
            s = acc.setdefault(y.year, [0.0, 0.0, 0.0])
            s[0] += w * y.strategy
            s[1] += w * y.hold
            s[2] += w
    return [YearRow(y, v[0] / v[2], v[1] / v[2]) for y, v in sorted(acc.items()) if v[2] > 0]


@dataclass
class Verdict:
    strategy: str
    title: str
    formula: str | None
    params: dict[str, Any]
    plan: str
    broker: dict[str, float]
    slippage_ticks: float
    ticket: float
    currency: str
    start: str
    end: str
    symbols: list[SymbolVerdict]
    market: dict[str, Any] | None
    lookahead_ok: bool | None
    lookahead_detail: str | None
    variants_tried: int
    warnings: list[str]
    has_exit: bool
    hold_bars: int | None
    generated_at: str
    name: str | None = None
    params_given: dict[str, Any] = field(default_factory=dict)
    universe: str | None = None
    pooled: Pooled | None = None

    @property
    def headline(self) -> SymbolVerdict | None:
        return self.symbols[0] if len(self.symbols) == 1 else None

    def summary(self) -> dict[str, Any]:
        rows = self.symbols
        if not rows:
            return {}
        net = [r.net for r in rows]
        hold = [r.hold for r in rows]
        gross = [r.gross for r in rows]
        return {
            "n": len(rows),
            "median_net": float(np.median(net)),
            "median_gross": float(np.median(gross)),
            "median_hold": float(np.median(hold)),
            "beat_hold": sum(r.net > r.hold for r in rows),
            "positive": sum(r.net > 0 for r in rows),
            "gross_positive": sum(r.gross > 0 for r in rows),
            "median_cost": float(np.median([r.costs.total for r in rows])),
            "median_trades_per_year": float(np.median([r.trades_per_year for r in rows])),
        }

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        for row, src in zip(out["symbols"], self.symbols, strict=True):
            row["costs"]["total"] = src.costs.total
            row["trades_per_year"] = src.trades_per_year
            row["cost_share_of_gross"] = src.cost_share_of_gross
        out["summary"] = self.summary()
        if self.pooled is not None:
            out["pooled"]["costs"]["total"] = self.pooled.costs.total
        return out


# --------------------------------------------------------------------------- engine


def _years(feed: SymbolFeed) -> float:
    days = (feed.bars.index[feed.last] - feed.bars.index[feed.first]).days
    return max(days / 365.25, 1 / 365.25)


def _cost_split(book: Book) -> CostSplit:
    out = CostSplit()
    for f in book.fills:
        fb = f.fees
        out.statutory += sum(getattr(fb, k) for k in STATUTORY)
        out.broker += sum(getattr(fb, k) for k in BROKER)
        out.stamp_duty += fb.stamp_duty
        out.slippage += f.slippage
    return out


def _yearly(equity: pd.Series, start_value: float) -> dict[int, float]:
    """Calendar-year returns, each year from the previous year's last value."""
    out: dict[int, float] = {}
    prev = start_value
    for year, chunk in equity.groupby(pd.DatetimeIndex(equity.index).year):
        end = float(chunk.iloc[-1])
        out[int(year)] = end / prev - 1 if prev > 0 else math.nan
        prev = end
    return out


def _curves(book: Book, hold: pd.Series, cap: float, step: int = 5) -> Curves:
    eq = book.equity
    paid = pd.Series(0.0, index=eq.index)
    if book.fills:
        per_fill = pd.Series(
            [f.fees.total + f.slippage for f in book.fills],
            index=pd.DatetimeIndex([f.time for f in book.fills]).normalize(),
        )
        per_day = per_fill.groupby(level=0).sum()
        paid = per_day.reindex(eq.index, fill_value=0.0).cumsum()
    picks = list(range(0, len(eq), step))
    if picks[-1] != len(eq) - 1:
        picks.append(len(eq) - 1)
    hold_v = hold.reindex(eq.index).ffill().fillna(cap)
    return Curves(
        dates=[str(eq.index[i].date()) for i in picks],
        net=[round(float(eq.iloc[i]) / cap - 1, 5) for i in picks],
        gross=[round((float(eq.iloc[i]) + float(paid.iloc[i])) / cap - 1, 5) for i in picks],
        hold=[round(float(hold_v.iloc[i]) / cap - 1, 5) for i in picks],
    )


def _drawdown(series: pd.Series) -> float:
    v = series.to_numpy(float)
    if len(v) == 0:
        return 0.0
    peak = np.maximum.accumulate(v)
    return float(np.min(v / peak - 1))


class VerifyEngine:
    def __init__(self, source: PublicSource | None = None) -> None:
        self.source = source or PublicSource()

    def _sim(
        self,
        feed: SymbolFeed,
        strategy: Strategy,
        capital: float,
        costs_cfg: CostsConfig,
        execution: ExecutionConfig,
        exits: ExitRules,
    ) -> tuple[Book, pd.Series]:
        costs = build_cost_model(costs_cfg)
        sizing = SizingConfig(method="all_in", max_positions=1)
        book = Simulator(
            [feed], strategy, costs, capital=capital, execution=execution, exits=exits,
            sizing=sizing, name=feed.symbol,
        ).run()
        hold = buy_and_hold([feed], costs, capital, execution, pd.DatetimeIndex(book.equity.index))
        return book, hold

    def run(self, req: VerifyRequest) -> Verdict:
        strategy = resolve_strategy(req.strategy, req.params)
        has_exit = not isinstance(strategy, FormulaStrategy) or strategy.has_exit
        if not has_exit and not req.hold:
            raise StrategyError(t("formula.no_exit"))
        windows: list[Window] | None = None
        if req.universe:
            members = load_universe(req.universe)
            first, last = members.default_period()
            start, end = req.start or first, req.end or last
            windows = members.between(start, end)
            symbols = sorted({w.symbol for w in windows})
        else:
            end = req.end or date.today()
            start = req.start or date(end.year - 10, end.month, min(end.day, 28))
            symbols = [user_symbol(s) for s in req.symbols]
        broker = req.broker or PLANS.get(req.plan)
        if broker is None:
            raise ConfigError(f"Unknown plan {req.plan!r}; use futu, statutory or custom")
        costs_cfg = CostsConfig(model="market", hk=broker)
        execution = ExecutionConfig(
            fill="next_open", slippage_ticks=req.slippage_ticks, liquidate_at_end=True,
            entry_requires_fresh_signal=True,
        )
        exits = ExitRules(max_holding_bars=req.hold) if req.hold else ExitRules()

        foreign = [s for s in symbols if not s.startswith("HK.")]
        if foreign:
            # The card's cost lines are Hong Kong's (stamp duty, SFC levy, ...).
            raise ConfigError(t("verify.hk_only", symbols=", ".join(foreign)))
        if windows is not None:
            self.source.seed(f"{req.universe}-daily.tar.gz", [*symbols, MARKET_REFERENCE], date(2005, 1, 1), end)
            # The universe file carries each member's lot and name, including members gone from
            # today's lists, so a run gives the same answer anywhere and needs no quote lookups.
            instruments = self.source.instruments([MARKET_REFERENCE])
            for w in windows:
                instruments.setdefault(w.symbol, Instrument(w.symbol, lot_size=w.lot or 1, name=w.name()))
        else:
            instruments = self.source.instruments([*symbols, MARKET_REFERENCE])
        warnings = list(strategy.warnings())
        rows: list[SymbolVerdict] = []
        lookahead_ok: bool | None = None
        lookahead_detail: str | None = None
        currency = instruments[symbols[0]].currency if symbols else "HKD"

        jobs = (
            [(w.symbol, w.start, w.end, w) for w in windows] if windows is not None
            else [(sym, start, end, None) for sym in symbols]
        )
        missing: list[str] = []
        missing_years = 0.0
        frames: dict[str, PublicBars | DataError] = {}
        for sym, a, b, win in jobs:
            inst = instruments[sym]
            if sym not in frames:
                try:
                    frames[sym] = self.source.daily(sym, date(2005, 1, 1), end)
                except DataError as exc:
                    frames[sym] = exc
            pb = frames[sym]
            # Per-window notes (warm-up, gaps) would bury the statement under a hundred lines.
            notes: list[str] = [] if win is not None else warnings
            # A member's prices must reach back to its first day in the window: Hong Kong reuses
            # codes, and a later company under the same code would splice in other prices.
            reused = (
                win is not None and not isinstance(pb, DataError)
                and (pb.bars.empty or pb.bars.index[0].date() > a + timedelta(days=7))
            )
            if isinstance(pb, DataError) or reused:
                if win is None:
                    warnings.append(f"{sym}: {pb}")
                if sym not in missing:
                    missing.append(sym)
                missing_years += ((b - a).days + 1) / 365.25
                continue
            feed = make_feed(strategy, pb.bars, inst, a, b, notes)
            if feed is None:
                if win is None:
                    missing.append(sym)
                continue
            if win is None and inst.market.code == "HK" and not inst.name:
                warnings.append(t("verify.lot_unknown", symbol=sym))
            if lookahead_ok is None:
                report = check_lookahead(strategy, signal_bars(feed.bars), checkpoints=6)
                lookahead_ok = report.ok
                lookahead_detail = None if report.ok else report.summary()
            rows.append(self._verdict(feed, inst, pb.source, strategy, req, costs_cfg, execution, exits,
                                      tickets=(req.ticket,) if win is not None else req.tickets))

        if not rows:
            raise DataError(t("verify.no_data", symbols=", ".join(m.split(".", 1)[-1] for m in missing)))

        pooled = None
        if req.universe:
            pooled = pool(req.universe, rows, missing, missing_years)
            if missing:
                share = missing_years / (pooled.stock_years + missing_years)
                warnings.append(t("universe.missing", n=len(missing), share=f"{share:.0%}"))
        first_day = min(r.first_day for r in rows)
        last_day = max(r.last_day for r in rows)
        market = (
            self._market(first_day, last_day, req, costs_cfg, execution, instruments, end)
            if req.universe or rows[0].symbol != MARKET_REFERENCE else None
        )
        variants = _record_variant(strategy, [f"universe:{req.universe}"] if req.universe else symbols)
        title = getattr(strategy, "display_title", None) or strategy.title
        formula = strategy.params.source if isinstance(strategy, FormulaStrategy) else None
        params = (
            dict(strategy.program.params) if isinstance(strategy, FormulaStrategy)
            else strategy.params.model_dump()
        )
        return Verdict(
            strategy=strategy.name,
            title=title,
            formula=formula,
            params=params,
            plan=req.plan if req.broker is None else "custom",
            broker=broker.model_dump(exclude={"include_statutory"}),
            slippage_ticks=req.slippage_ticks,
            ticket=req.ticket,
            currency=currency,
            start=first_day,
            end=last_day,
            symbols=rows,
            market=market,
            lookahead_ok=lookahead_ok,
            lookahead_detail=lookahead_detail,
            variants_tried=variants,
            warnings=warnings,
            has_exit=has_exit,
            hold_bars=req.hold,
            generated_at=datetime.now().isoformat(timespec="seconds"),
            name=req.name,
            params_given=dict(req.params),
            universe=req.universe,
            pooled=pooled,
        )

    def _verdict(
        self,
        feed: SymbolFeed,
        inst: Instrument,
        source: str,
        strategy: Strategy,
        req: VerifyRequest,
        costs_cfg: CostsConfig,
        execution: ExecutionConfig,
        exits: ExitRules,
        *,
        tickets: tuple[float, ...],
    ) -> SymbolVerdict:
        cap = float(req.ticket)
        book, hold = self._sim(feed, strategy, cap, costs_cfg, execution, exits)
        split = _cost_split(book)
        final = float(book.equity.iloc[-1])
        net_pnl = final - cap
        net = net_pnl / cap
        gross = (net_pnl + split.total) / cap
        hold_ret = float(hold.iloc[-1]) / cap - 1
        dividends = sum(t.dividends for t in book.trades)

        closed = [t for t in book.trades if not t.is_open]
        edge = cost = None
        traded = 0.0
        if closed:
            basis = np.array([t.entry_value for t in closed])
            trade_costs = np.array([t.fees + t.slippage for t in closed])
            gross_pnl = np.array([t.pnl for t in closed]) + trade_costs
            # Per dollar traded, weighted by size, so it agrees with the account's totals.
            edge = float(np.sum(gross_pnl) / np.sum(basis))
            cost = float(np.sum(trade_costs) / np.sum(basis))
            traded = float(np.sum(basis)) / cap

        # All in, one position at a time: the account compounds trade by trade, so "without
        # the best trades" multiplies the other trades' returns on the account.
        without_top: float | None = None
        top_n = 0
        if len(closed) >= 2:
            eq = book.equity.to_numpy(float)
            growth = []
            for trade in closed:
                k = trade.entry_index - feed.first - 1
                before = eq[k] if k >= 0 else cap
                growth.append(trade.pnl / before if before > 0 else 0.0)
            top_n = max(1, math.ceil(len(closed) * 0.05))
            rest = sorted(growth)[: len(growth) - top_n]
            without_top = float(np.prod([1 + g for g in rest]) - 1)

        s_year = _yearly(book.equity, cap)
        h_year = _yearly(hold, cap)
        by_year = [YearRow(y, s_year[y], h_year.get(y, math.nan)) for y in sorted(s_year)]
        beat = sum(1 for r in by_year if r.strategy > r.hold)

        curve: dict[str, float] = {}
        short: list[str] = []
        never: list[str] = []
        for ticket in tickets:
            key = str(int(ticket))
            b = book if math.isclose(ticket, cap) else self._sim(
                feed, strategy, float(ticket), costs_cfg, execution, exits
            )[0]
            curve[key] = float(b.equity.iloc[-1]) / ticket - 1
            if b.event_counts.get("buy_skipped", 0):
                short.append(key)
            if not b.fills:
                never.append(key)

        window = feed.bars.iloc[feed.first : feed.last + 1]
        turnover = window["turnover"].to_numpy(float) if "turnover" in window else np.array([])
        turnover = turnover[turnover > 0]
        share = float(cap / np.median(turnover)) if len(turnover) else None

        return SymbolVerdict(
            curves=_curves(book, hold, cap),
            symbol=inst.symbol,
            name=inst.name,
            lot_size=inst.lot_size,
            last_close=float(feed.c[feed.last]),
            source=source,
            first_day=str(feed.dates[feed.first]),
            last_day=str(feed.dates[feed.last]),
            years=_years(feed),
            gross=gross,
            net=net,
            hold=hold_ret,
            costs=CostSplit(
                statutory=split.statutory / cap,
                broker=split.broker / cap,
                slippage=split.slippage / cap,
                stamp_duty=split.stamp_duty / cap,
            ),
            dividends=dividends / cap,
            trades=len(closed),
            open_at_end=any(t.is_open for t in book.trades),
            edge_per_trade=edge,
            cost_per_trade=cost,
            exposure=float(book.exposure.mean()) if len(book.exposure) else 0.0,
            max_drawdown=_drawdown(book.equity),
            hold_max_drawdown=_drawdown(hold),
            without_top=without_top,
            top_removed=top_n,
            years_beat_hold=beat,
            by_year=by_year,
            ticket_curve=curve,
            ticket_short=short,
            ticket_never=never,
            ticket_share_of_turnover=share,
            skipped_buys=book.event_counts.get("buy_skipped", 0),
            traded=traded,
        )

    def _market(
        self,
        first_day: str,
        last_day: str,
        req: VerifyRequest,
        costs_cfg: CostsConfig,
        execution: ExecutionConfig,
        instruments: dict[str, Instrument],
        end: date,
    ) -> dict[str, Any] | None:
        """Buy and hold of the Tracker Fund (2800) over the same days: the market's return."""
        try:
            pb = self.source.daily(MARKET_REFERENCE, date(2005, 1, 1), end)
        except DataError:
            return None
        start = date.fromisoformat(first_day)
        bars = pb.bars
        d = pd.DatetimeIndex(bars.index).date
        idx = np.flatnonzero((d >= start) & (d <= date.fromisoformat(last_day)))
        if len(idx) < 2:
            return None
        feed = SymbolFeed(
            instruments[MARKET_REFERENCE], bars.iloc[: idx[-1] + 1], pd.DataFrame(index=bars.index[: idx[-1] + 1]),
            np.zeros(idx[-1] + 1), int(idx[0]), int(idx[-1]),
        )
        costs = build_cost_model(costs_cfg)
        hold = buy_and_hold([feed], costs, req.ticket, execution, pd.DatetimeIndex(bars.index[idx]).normalize())
        total = float(hold.iloc[-1]) / req.ticket - 1
        years = max((d[idx[-1]] - d[idx[0]]).days / 365.25, 1 / 365.25)
        return {
            "symbol": MARKET_REFERENCE,
            "name": instruments[MARKET_REFERENCE].name,
            "hold": total,
            "hold_per_year": (1 + total) ** (1 / years) - 1,
        }


# --------------------------------------------------------------------------- variants


def _skeleton(strategy: Strategy) -> str:
    if isinstance(strategy, FormulaStrategy):
        text = re.sub(r"\d+(?:\.\d+)?", "#", strategy.params.source)
        return "formula:" + re.sub(r"\s+", "", text)
    return "builtin:" + strategy.name


def _record_variant(strategy: Strategy, symbols: list[str]) -> int:
    """How many distinct parameter sets of this strategy were verified on these symbols."""
    path = default_cache_dir() / "variants.jsonl"
    if isinstance(strategy, FormulaStrategy):
        values = {"source": strategy.params.source, **strategy.program.params}
    else:
        values = strategy.params.model_dump()
    key = hashlib.sha1(_skeleton(strategy).encode(), usedforsecurity=False).hexdigest()[:16]
    universe = ",".join(sorted(symbols))
    variant = hashlib.sha1(json.dumps(values, sort_keys=True, default=str).encode(), usedforsecurity=False).hexdigest()[:16]
    seen: set[str] = set()
    try:
        for line in path.read_text().splitlines():
            rec = json.loads(line)
            if rec.get("k") == key and rec.get("u") == universe:
                seen.add(rec.get("v", ""))
    except (OSError, ValueError):
        pass
    if variant not in seen:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a") as fh:
                fh.write(json.dumps({"k": key, "u": universe, "v": variant}) + "\n")
        except OSError:
            pass
        seen.add(variant)
    return len(seen)
