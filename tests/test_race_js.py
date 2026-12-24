"""The race's bookkeeping also runs in the browser, for a visitor who plays: the same random seasons in Python and
under Node, which have to agree on every share, fill and value to the last digit."""

from __future__ import annotations

import json
import math
import random
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

from futu_algo.race import web
from futu_algo.race.account import (
    FUNDS,
    MOST_IN_ONE,
    MOST_ORDERS,
    Account,
    Closes,
    Order,
    Season,
    affordable,
    next_session,
    run,
    settle,
)
from futu_algo.race.material import Material
from futu_algo.race.player import parse
from futu_algo.review.table import PriceTable
from tests.test_race import table
from tests.test_review_js import NODE, _run

needs_node = pytest.mark.skipif(NODE is None, reason="needs Node")
SYMBOLS = ["AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "BRK-B", "VOO"]
RATIOS = [2.0, 3.0, 4.0, 10.0, 20.0, 1.5, 1.25, 1.15, 7 / 3, 1.0471, 0.5, 0.1, 0.05, 1 / 3, 0.6667]


@dataclass
class Case:
    season: Season
    orders: dict[date, list[Order]]
    closes: Closes


def javascript(tmp_path: Path, body: str, cases: Any) -> Any:
    """What ``body``, a function of a case ``c`` with the module as ``race``, makes of each case."""
    (tmp_path / "cases.json").write_text(json.dumps(cases))
    out = _run("--input-type=module", "-e", f"""import {{ readFileSync }} from 'node:fs';
        import * as race from './site/static/race/account.js';
        const cases = JSON.parse(readFileSync({json.dumps(str(tmp_path / "cases.json"))}, 'utf8'));
        console.log(JSON.stringify(cases.map((c) => {{ {body} }})));""")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def plain(orders: Iterable[Order]) -> list[dict[str, Any]]:
    return [{"side": o.side, "symbol": o.symbol, "shares": o.shares} for o in orders]


def told(a: Account) -> dict[str, Any]:
    """An account as JSON has it. The order of the holdings counts too: it is the order the money comes in."""
    return {"cash": a.cash, "shares": [*map(list, a.shares.items())], "values": [[d.isoformat(), v] for d, v in a.values],
            "fills": [{"day": f.day.isoformat(), "side": f.side, "symbol": f.symbol, "shares": f.shares, "price": f.price, "fee": f.fee}
                      for f in a.fills]}


TOLD = "const told = (a) => ({ ...a, shares: Object.entries(a.shares) });"


def tables(days: Sequence[date], rows: dict[str, list[float | None]], events: dict[str, dict[str, list[list[Any]]]]) -> Closes:
    """The project's own tables, by month and year."""
    months = {}
    for ym in sorted({(d.year, d.month) for d in days}):
        at = [i for i, d in enumerate(days) if (d.year, d.month) == ym]
        months[ym] = PriceTable(table({s: [r[i] for i in at] for s, r in rows.items()}, [days[i].isoformat() for i in at]))
    years = {y: PriceTable(table({s: [1.0, 1.0] for s in rows}, [f"{y - 1}-12-31", f"{y}-12-31"], **events)) for y in {d.year for d in days}}
    return Closes(lambda y: years[y], lambda y, m: months[y, m], days[0], days[-1])


def made(rnd: random.Random) -> Case:
    """A season in which everything happens too often."""
    days = [next_session(date(2026, 12, 1) + timedelta(days=rnd.randrange(90)))]
    while len(days) < rnd.randint(2, 45):
        days.append(next_session(days[-1]))
    rows: dict[str, list[float | None]] = {}
    events: dict[str, dict[str, list[list[Any]]]] = {"splits": {}, "dividends": {}, "spins": {}}
    # Weekends, and days before and after the season too.
    some_day = lambda: days[0] + timedelta(days=rnd.randint(-5, (days[-1] - days[0]).days + 5))  # noqa: E731
    for s in SYMBOLS:
        price = rnd.choice([rnd.uniform(2, 60), rnd.uniform(60, 1500)])
        for kind, most in (("splits", 2), ("dividends", 3), ("spins", 1)):
            for _ in range(rnd.randint(0, most) if rnd.random() < .6 else 0):
                amount = rnd.choice(RATIOS) if kind == "splits" else round(price * rnd.uniform(.001, .1), 4)
                events[kind].setdefault(s, []).append([some_day().isoformat(), amount])
        if events["splits"].get(s) and rnd.random() < .3:
            events["dividends"].setdefault(s, []).append([events["splits"][s][0][0], round(price / 50, 3)])
        holes, first, last = rnd.choice([0, 0, .1, .5]), 0, len(days)
        if rnd.random() < .35:
            # Not listed yet, halted from the first day, or gone.
            first, last = rnd.choice([(rnd.randrange(len(days)), last), (0, rnd.randrange(len(days))), (last, last)])
        rows[s] = []
        for i, d in enumerate(days):
            since = days[i - 1] if i else d
            price = max(1.0, price * rnd.uniform(.94, 1.06) / math.prod(r for x, r in events["splits"].get(s, ()) if since.isoformat() < x <= d.isoformat()))
            rows[s].append(round(price, rnd.choice([0, 2, 2, 2, 4])) if first <= i < last and rnd.random() >= holes else None)
    # A share nobody has a table for is in some portfolios.
    known = [*SYMBOLS, "ZZZ"]
    size = lambda: rnd.choice([rnd.randint(1, 9), 100, rnd.randint(10, 400), rnd.randint(1000, 90_000)])  # noqa: E731
    orders = {d: [Order(rnd.choice(["buy", "sell"]), rnd.choice(known), size()) for _ in range(rnd.randint(0, 12))]
              for d in [*days, days[-1] + timedelta(days=1), days[-1] + timedelta(days=4), days[0] + timedelta(days=5)] if rnd.random() < .7}
    held = rnd.sample(known, rnd.randint(0, 6))
    season = Season("trial", days[0], max(days[0], days[-1] - timedelta(days=rnd.choice([0, 0, 0, 3]))), round(rnd.uniform(0, 100_000), 2),
                    {s: rnd.choice([rnd.randint(1, 20), rnd.randint(50, 900), 100, 200]) for s in held})
    return Case(season, orders, tables(days, rows, events))


def happened(c: Case, a: Account) -> Counter[str]:
    """What a season put to the test."""
    out: Counter[str] = Counter()
    bought = Counter((f.day, f.side, f.symbol, f.shares) for f in a.fills)
    through = a.values[-1][0]
    days = [d for d, _ in a.values]
    for before, d in pairwise(days):
        for o in c.orders.get(d, ()):
            shares, _ = c.closes.turned(o.symbol, before, d)
            out["order on the day of a split"] += shares != 1
            out["order without a close"] += c.closes.close(o.symbol, d) is None
            out["cut to the cash or the holding"] += not bought[d, o.side, o.symbol, math.floor(o.shares * shares + 1e-9)]
    out["nothing left after a split"] += 0 in a.shares.values()
    out["gone"] += any(c.closes.gone(s, d) for s in {*c.season.shares, *(f.symbol for f in a.fills)} for d in days)
    out["at a price of another day"] += any(c.closes.close(s, through) is None and c.closes.price(s, through) for s in a.shares)
    out["over the new year"] += days[0].year != through.year
    out["orders that wait"] += any(d > through and o for d, o in c.orders.items())
    return out


@needs_node
def test_random_seasons(tmp_path: Path) -> None:
    rnd = random.Random(20261224)
    cases = [made(rnd) for _ in range(400)]
    given = [{"season": {"name": c.season.name, "start": c.season.start.isoformat(), "end": c.season.end.isoformat(), "cash": c.season.cash,
                         "shares": c.season.shares},
              "orders": {d.isoformat(): plain(o) for d, o in c.orders.items()}, "closes": web.closes(c.closes, c.season, [*SYMBOLS, "ZZZ"])} for c in cases]
    got = javascript(tmp_path, TOLD + """
        const account = race.run(c.season, c.orders, c.closes);
        const prices = Object.keys(c.closes.closes).map((s) => c.closes.sessions.map((d) => race.price(c.closes, s, d)));
        return { account: told(account), after: told(race.after(account, c.orders, c.closes)), prices };""", given)
    met: Counter[str] = Counter()
    for n, (c, js) in enumerate(zip(cases, got, strict=True)):
        a = run(c.season, c.orders, c.closes)
        assert js["account"] == told(a), n
        days = [d for d, _ in a.values]
        assert js["prices"] == [[c.closes.price(s, d) for d in days] for s in sorted([*SYMBOLS, "ZZZ"])], n
        then = Account(a.cash, dict(a.shares))
        for day in sorted(d for d in c.orders if d > days[-1]):
            settle(then, c.orders[day], day, lambda s, c=c, d=days[-1]: c.closes.price(s, d))  # type: ignore[misc]
        assert js["after"] == told(then), n
        met.update({k: x > 0 for k, x in happened(c, a).items()})
    assert len(met) == 8 and min(met.values()) >= 10, met


@needs_node
def test_random_answers(tmp_path: Path) -> None:
    rnd = random.Random(7)
    names = [*(f"S{i}" for i in range(30)), "VOO", "TLT"]
    cases = []
    for _ in range(600):
        stocks = [[s, s, "", round(rnd.uniform(1, 400), 2)] for s in names]
        shares = {s: rnd.randint(0, 300) for s in rnd.sample([*names, "LEFT"], rnd.randint(0, 9))}
        cash = float(rnd.randint(0, 100_000))
        worth = Account(cash, shares).worth(lambda s, p={r[0]: r[3] for r in stocks}: p.get(s, 0.0))  # type: ignore[misc]
        orders = []
        # Half of the players know the rules better than the other half.
        sides, extra = rnd.choice([(["buy", "buy", "sell"], []), (["buy", "sell", "BUY", "Sell", "short", "sell everything", None],
                                                                 ["LEFT", "TSLA", "A STOCK WITH A LONG NAME", None])])
        for _ in range(rnd.randint(0, 24)):
            s, _, _, price = rnd.choice(stocks)
            most = max(0, int(MOST_IN_ONE * worth / price) - shares.get(s, 0))
            n = rnd.choice([*[rnd.randint(1, 60)] * 9, most, most + 1, rnd.randint(1, 9) + .7, str(rnd.randint(1, 50)), " 12 ", "7.9", 0, -4, -.4, "ten", None, "", 1e300])
            orders.append({"side": rnd.choice(sides),
                           "symbol": rnd.choice([s, s, s, s.lower(), f" {s} ", *extra]), "shares": n})
            if rnd.random() < .05:
                del orders[-1][rnd.choice(["side", "symbol", "shares"])]
        cases.append({"stocks": stocks, "account": {"cash": cash, "shares": shares}, "orders": orders})
    got = javascript(tmp_path, "return race.check(c.orders, c.stocks, c.account);", cases)
    rules: Counter[str] = Counter()
    for c, js in zip(cases, got, strict=True):
        m = Material("trial", date(2027, 1, 5), date(2027, 1, 4), "", c["stocks"], [])
        answer = parse(json.dumps({"orders": c["orders"]}), m, Account(**c["account"]))
        assert js == {"orders": plain(answer.orders), "refused": answer.refused}
        rules.update(x["rule"] for x in answer.refused)
    assert set(rules) == {"side", "symbol", "shares", "held", "twice", "many", "quarter"} and min(rules.values()) >= 10, rules


@needs_node
def test_what_the_cash_pays_for(tmp_path: Path) -> None:
    rnd = random.Random(3)
    cases = []
    for _ in range(1500):
        price, n = round(rnd.uniform(.5, 900), rnd.choice([0, 2, 4])) or 1.0, rnd.randint(0, 700)
        day = rnd.choice(["2026-12-28", "2027-01-04"])
        cases.append([rnd.choice([round(rnd.uniform(0, 100_000), 2), n * price, round(n * price + 2.5, 2), 0.0]), price, day])
    got = javascript(tmp_path, "return race.affordable(...c);", cases)
    assert got == [affordable(cash, price, "AAA", date.fromisoformat(day)) for cash, price, day in cases]


@needs_node
def test_the_same_limits(tmp_path: Path) -> None:
    assert javascript(tmp_path, "return [race.MOST_ORDERS, race.MOST_IN_ONE, race.FUNDS];", [0]) == [[MOST_ORDERS, MOST_IN_ONE, list(FUNDS)]]


def test_the_closes_a_browser_gets() -> None:
    days = [date(2026, 12, 30), date(2026, 12, 31), date(2027, 1, 4), date(2027, 1, 5)]
    # The split is on New Year's Day, when nobody trades: it counts from the next session.
    found = tables(days, {"AAA": [100, 101.35, None, 26], "BBB": [50, 0, 49, 48], "CCC": [1, 1, 1, 1]},
                   {"splits": {"AAA": [["2027-01-01", 4.0]]}, "dividends": {"AAA": [["2026-12-30", 9.0], ["2027-01-04", .5]], "BBB": [["2027-01-05", 1.0]]}})
    d = web.closes(found, Season("trial", days[0], date(2027, 12, 31), 1.0, {}), ["BBB", "AAA", "ZZZ", "AAA"])
    assert json.loads(json.dumps(d)) == {
        "season": "trial", "sessions": ["2026-12-30", "2026-12-31", "2027-01-04", "2027-01-05"],
        "closes": {"AAA": [100, 101.35, None, 26], "BBB": [50, None, 49, 48], "ZZZ": [None] * 4},
        "turned": {"AAA": [[2, 4, 4 * .5 * .7]], "BBB": [[3, 1, .7]]}}
    assert web.closes(found, Season("trial", days[0], days[1], 1.0, {}), ["AAA"])["sessions"] == ["2026-12-30", "2026-12-31"]
