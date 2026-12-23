"""Do Nothing: what it says, what it writes down, and how it keeps score."""

from __future__ import annotations

import gzip
import json
import math
import random
import re
import shutil
import subprocess
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from futu_algo import nothing
from futu_algo.cli import main
from futu_algo.i18n import LANGS, set_lang
from futu_algo.nothing import book as book_module
from futu_algo.nothing import luck, render
from futu_algo.nothing.book import NothingError, _Prices, parse
from futu_algo.nothing.odds import group, odds
from futu_algo.review import PriceTable, ReviewError, read, review
from futu_algo.review.ledger import Side
from tests.test_review import make_table

# Three in the afternoon in London, ten in the morning in New York.
EVE = datetime(2025, 12, 31, 15, tzinfo=UTC)
FIXTURE = Path(__file__).parent / "fixtures" / "review" / "prices-2025.bin"


@pytest.fixture(autouse=True)
def english() -> None:
    set_lang("en")


@pytest.fixture(scope="module")
def table() -> PriceTable:
    return PriceTable(FIXTURE.read_bytes())


def only(*tables: PriceTable) -> Callable[[int], PriceTable]:
    by = {x.year: x for x in tables}

    def load(year: int) -> PriceTable:
        if year not in by:
            raise ReviewError("table_none", year=year)
        return by[year]

    return load


def month(rows: dict[str, list[float | None]], days: list[str], closed: Sequence[str] = ()) -> PriceTable:
    """The daily closes of a month; ``closed`` are the days New York was shut."""
    head = {"v": 1, "year": int(days[0][:4]), "complete": True, "grid": days, "symbols": " ".join(rows), "scale": 2000,
            "splits": {}, "dividends": {}, "fx": {}, "index": {}, "exact": True,
            "sessions": {"US": [d for d in days if d not in closed], "HK": days}}
    closes = np.array([[math.nan if x is None else x for x in row] for row in rows.values()], dtype="<f4")
    planes = np.frombuffer(closes.tobytes(), np.uint8).reshape(-1, 4).T.tobytes()
    return PriceTable(gzip.compress(json.dumps(head).encode() + b"\n" + planes))


def daily(*tables: PriceTable) -> Callable[[int, int], PriceTable]:
    by = {(x.start.year, x.start.month): x for x in tables}

    def load(year: int, of: int) -> PriceTable:
        if (year, of) not in by:
            raise ReviewError("table_none", year=year)
        return by[year, of]

    return load


# --------------------------------------------------------------------------- the agent


def test_it_does_nothing() -> None:
    portfolio = {"NVDA": 100, "cash": 1000.0}
    assert nothing.trade(portfolio, market=object(), news="crash") is portfolio
    assert portfolio == {"NVDA": 100, "cash": 1000.0}


# --------------------------------------------------------------------------- what is asked


@pytest.mark.parametrize(("text", "side", "qty", "key", "price"), [
    ("sell 100 NVDA", -1, 100, "NVDA", None),
    ("BUY 1,500 brk.b at 480.5", 1, 1500, "BRK.B", 480.5),
    ("buy 200 shares of 00700 @610", 1, 200, "00700.HK", 610),
    ("sell 0700.HK 200", -1, 200, "00700.HK", None),
    ("卖 100股 NVDA 价 186.5", -1, 100, "NVDA", 186.5),
    ("買入 0.5 VOO", 1, 0.5, "VOO", None),
    ("sell 100 S", -1, 100, "S", None),
    ("buy 30 B at $12", 1, 30, "B", 12),
    ("sell 100 HK.00700 at HK$1,234.5", -1, 100, "00700.HK", 1234.5),
    ("buy 5 US.NVDA", 1, 5, "NVDA", None),
])
def test_an_idea_in_words(text: str, side: int, qty: float, key: str, price: float | None) -> None:
    got = parse(text.split())
    assert (got[0], got[1], got[2].key, got[3]) == (side, qty, key, price)


@pytest.mark.parametrize(("text", "code"), [
    ("NVDA 100", "form"), ("sell NVDA", "form"), ("sell 100", "form"), ("sell 100 9988", "form"),
    ("sell -5 NVDA", "form"), ("sell 100 NVDA at noon", "price"), ("buy 1 600519.SH", "symbol"),
    ("buy 1 NVDA250919C200", "symbol"), ("buy $5000 NVDA", "money"), ("buy HK$5,000 0700", "money"),
    ("buy 1,5 VOO", "form"), ("buy 1,50,000 VOO", "form"), ("buy 1 VOO at 480,5", "price"), ("buy 1e3 NVDA", "form"), ("buy nan NVDA", "form"),
])
def test_what_it_does_not_take(text: str, code: str) -> None:
    with pytest.raises(NothingError) as got:
        parse(text.split())
    assert got.value.code == code


# --------------------------------------------------------------------------- asking


def test_asking_writes_it_down(table: PriceTable, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    book = tmp_path / "deep" / "book.csv"
    first = nothing.ask(["sell", "100", "NVDA"], only(table), book=book, now=EVE)
    second = nothing.ask(["buy", "200", "00700", "at", "610"], only(table), book=book, now=EVE, by="claude", note="cheap,\nnow")
    assert (first.advice, first.number, second.number) == ("do nothing", 1, 2)
    assert first.idea.price == table.closes("NVDA")[-1]
    assert first.moved is not None and first.odds is not None
    ideas = nothing.read_book(book)
    assert ideas == [first.idea, second.idea]
    assert (ideas[1].by, ideas[1].note, ideas[1].ccy) == ("claude", "cheap, now", "HKD")
    assert ideas[1].fee > 100  # stamp duty
    render.answer(first)
    assert "counts from the next close" in " ".join(capsys.readouterr().out.split())


def test_the_book_is_a_file_the_review_reads(table: PriceTable, tmp_path: Path) -> None:
    book = tmp_path / "book.csv"
    for words in ("sell 100 NVDA", "buy 200 00700 at 610"):
        nothing.ask(words.split(), only(table), book=book, now=EVE, by="agent", note="stop loss")
    ledger = read(book.read_bytes())
    assert [(x.key, x.side, x.qty, x.fee) for x in ledger.trades] == [
        (i.key, i.side, i.qty, i.fee) for i in nothing.read_book(book)]
    assert not ledger.skipped


@pytest.mark.parametrize(("words", "code"), [("buy 1 ZZZZZ", "symbol"), ("buy 1 NVDA at 1.5", "far")])
def test_nothing_is_written_when_it_makes_no_sense(table: PriceTable, tmp_path: Path, words: str, code: str) -> None:
    book = tmp_path / "book.csv"
    with pytest.raises(NothingError) as got:
        nothing.ask(words.split(), only(table), book=book, now=EVE)
    assert got.value.code == code and not book.exists()


def test_the_new_year_before_its_first_close(table: PriceTable, tmp_path: Path) -> None:
    a = nothing.ask(["buy", "1", "NVDA"], only(table), book=tmp_path / "b.csv", now=datetime(2026, 1, 1, 15, tzinfo=UTC))
    assert (a.priced, a.idea.day) == (table.end, date(2026, 1, 1))
    s = nothing.score([a.idea], only(table), today=date(2026, 1, 1))
    assert (s.rows, s.waiting) == ([], 1)


GRID = ["2025-12-31", "2026-03-06", "2026-04-02", "2026-04-10"]


def test_the_first_close_after_the_question_counts(tmp_path: Path) -> None:
    """X closed at 400 on Thursday 2 April. On Monday it split 4:1, paid 1 and closed at 90; a week later it is at 99."""
    old = PriceTable(make_table({"X": [300.0, 310.0, 320.0, 350.0, 380.0]}))
    thursday = PriceTable(make_table({"X": [380.0, 390.0, 400.0]}, year=2026, grid=GRID[:3], complete=False))
    friday = PriceTable(make_table({"X": [380.0, 390.0, 400.0, 99.0]}, year=2026, grid=GRID, complete=False,
                                   splits={"X": [["2026-04-06", 4.0]]}, dividends={"X": [["2026-04-06", 1.0], ["2026-04-08", 2.0]]}))
    april = month({"X": [400.0, 400.0, 90.0, 99.0]}, ["2026-04-01", "2026-04-02", "2026-04-06", "2026-04-10"], closed=["2026-04-02"])
    monday = datetime(2026, 4, 6, 15, tzinfo=UTC)
    # Whatever price is named, and however late the news is read.
    for words in ("buy 10 X", "buy 10 X at 101", "buy 10 X at 390"):
        i = nothing.ask(words.split(), only(old, thursday), book=tmp_path / "b.csv", now=monday).idea
        assert i.day == monday.date()
        got = nothing.score([i], only(old, friday), daily=daily(april), today=friday.end)
        assert got.rows[0].idea.price == 90.0 and got.total == pytest.approx(10 * (99 + 2 * 0.7 - 90) - i.fee)
        assert nothing.score([i], only(old, thursday), daily=daily(april), today=monday.date()).waiting == 1
    # A day on which its market was shut, and a book older than the daily closes.
    shut = nothing.Idea(date(2026, 4, 2), 1, "X", 10, 400.0, 0.0, "USD")
    assert nothing.score([shut], only(old, friday), daily=daily(april), today=friday.end).rows[0].idea.price == 90.0
    assert nothing.score([shut], only(old, friday), today=friday.end).rows[0].idea.day == date(2026, 4, 2)


@pytest.mark.parametrize(("utc", "market", "day"), [
    ("2026-12-23T20:59", "US", "2026-12-23"), ("2026-12-23T21:00", "US", "2026-12-24"),  # four in the afternoon, winter
    ("2026-07-01T19:59", "US", "2026-07-01"), ("2026-07-01T20:00", "US", "2026-07-02"),  # and summer
    ("2026-03-06T20:30", "US", "2026-03-06"), ("2026-03-09T20:30", "US", "2026-03-10"),  # the clocks change in between
    ("2026-10-30T20:30", "US", "2026-11-02"), ("2026-11-02T20:30", "US", "2026-11-02"),
    ("2026-12-18T22:00", "US", "2026-12-21"), ("2026-12-19T12:00", "US", "2026-12-21"),  # a weekend
    ("2026-12-23T07:59", "HK", "2026-12-23"), ("2026-12-23T08:00", "HK", "2026-12-24"),
    ("2026-12-23T17:00", "HK", "2026-12-24")])
def test_the_day_is_the_exchanges(utc: str, market: str, day: str) -> None:
    assert book_module.counts_from(datetime.fromisoformat(utc).replace(tzinfo=UTC), market) == date.fromisoformat(day)


def test_a_stock_that_has_not_traded(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    t, book = PriceTable(make_table({"X": [90.0, 95.0, 100.0, 105.0, 110.0]}, stale={"X": "2025-10-14"})), tmp_path / "b.csv"
    for words in ("buy 1 X", "buy 1 X at 100"):
        with pytest.raises(NothingError) as got:
            nothing.ask(words.split(), only(t), book=book, now=EVE)
        assert got.value.code == "stale" and "14" in str(got.value) and not book.exists()
    s = nothing.score([nothing.Idea(date(2025, 6, 30), 1, "X", 1, 100.0, 0.0, "USD")], only(t), today=t.end)
    render.score(s)
    assert s.stale == ["X"] and "no new price" in capsys.readouterr().out


def test_selling_what_one_does_not_own(table: PriceTable, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    a = nothing.ask(["short 100 NVDA"], only(table), book=tmp_path / "b.csv", now=EVE)
    render.answer(a)
    assert a.short and a.idea.side == -1 and "leave NVDA alone" in capsys.readouterr().out


def test_a_stock_that_left_the_market(table: PriceTable, capsys: pytest.CaptureFixture[str]) -> None:
    """Losers disappear more often than winners, so a log that is out of one is scored at the prices it traded."""
    def trade(day: date, side: Side, key: str, price: float) -> nothing.Idea:
        return nothing.Idea(day, side, key, 10, price, 1.0, "USD", done=True)

    out = [trade(date(2025, 4, 4), 1, "GONE", 9.0), trade(date(2025, 6, 6), -1, "GONE", 2.0)]
    s = nothing.score([*out, trade(date(2025, 6, 6), 1, "LEFT", 5.0)], only(table), today=table.end)
    assert s.total == pytest.approx(10 * (2 - 9) - 2) and s.unpriced == ["LEFT"]
    grown = luck.index_growth([table], "US", date(2025, 4, 4), date(2025, 6, 6)) or 0
    # Out of the index on the same day: what it did later is nobody's.
    assert sum(r.market or 0 for r in s.rows) == pytest.approx(90 * (grown - 1), abs=0.01)


def test_a_split_nobody_reported(capsys: pytest.CaptureFixture[str]) -> None:
    table = PriceTable(make_table({"X": [1.0, 1.1, 1.0, 40.0, 41.0], "Y": [1.0, 1.1, 2.0, 4.0, 5.0], "VOO": [100.0] * 5}))
    s = nothing.score([nothing.Idea(table.grid[1], 1, k, 10, 1.1, 0.0, "USD") for k in "XY"], only(table), today=table.end)
    render.score(s)
    assert s.jumped == ["X"] and "X moved more than fivefold" in capsys.readouterr().out
    late = nothing.score([nothing.Idea(table.grid[3], 1, "X", 10, 40.0, 0.0, "USD")], only(table), today=table.end)
    assert not late.jumped


def test_any_file_of_trades(table: PriceTable, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    log = tmp_path / "gpt-5.csv"
    log.write_text("date,side,symbol,quantity,price\n2025-04-04,buy,NVDA,10,95\n2025-06-06,sell,NVDA,10,140\n")
    ideas = book_module.read_file(log)
    s = nothing.score(ideas, only(table), today=table.end)
    render.score(s)
    # At the prices in the file; what NVDA did after it was sold does not matter.
    assert [i.by for i in ideas] == ["gpt-5"] * 2 and s.total == pytest.approx(450, abs=0.5)
    assert "at its own price" in capsys.readouterr().out
    book = tmp_path / "book.csv"
    nothing.ask(["buy", "1", "NVDA"], only(table), book=book, now=EVE, by="claude")
    assert [(i.by, i.done) for i in book_module.read_file(book)] == [("claude", False)]
    with pytest.raises(NothingError) as none:
        book_module.read_file(tmp_path / "none.csv")
    assert none.value.code == "file"


def test_a_book_that_was_changed(table: PriceTable, tmp_path: Path) -> None:
    book = tmp_path / "book.csv"
    book.write_text("date,side,symbol,quantity,price,fee,currency,by,note\n2025-04-04,buy,NVDA,1,94,0,USD,me,from 4.0\n")
    for n in range(5):
        nothing.ask(["buy", str(n + 1), "NVDA"], only(table), book=book, now=EVE, note="a, b")
    text = book.read_text()
    assert text.splitlines()[0] == ",".join(book_module.COLUMNS) and len(nothing.read_book(book)) == 6
    assert "2025-12-31T15:00:00Z" in text and book_module.edited(book) == []
    lines = text.splitlines(keepends=True)
    book.write_text("".join(lines).replace("buy,NVDA,3,", "buy,NVDA,30,"))
    assert book_module.edited(book) == [5]
    book.write_text("".join(lines[:4] + lines[5:]))
    assert book_module.edited(book) == [5]
    book.write_text("".join(lines[:2] + lines[3:]))
    assert book_module.edited(book) == [3]


def test_the_book_keeps_every_digit_and_every_line(table: PriceTable, tmp_path: Path) -> None:
    book = tmp_path / "book.csv"
    for qty in ("1234567", "1234.5678"):
        nothing.ask(["buy", qty, "NVDA"], only(table), book=book, now=EVE)
        book.write_bytes(book.read_bytes().rstrip())  # as some editors save it
    assert nothing.ask(["buy", "0.001", "NVDA"], only(table), book=book, now=EVE).number == 3
    assert [i.qty for i in nothing.read_book(book)] == [1234567, 1234.5678, 0.001]


# --------------------------------------------------------------------------- the odds


def test_every_move_has_odds() -> None:
    for moved in (-0.99, -0.3, -0.2, -0.05, 0.0, 0.05, 0.2, 0.3, 5.0):
        for market, code in (("US", "NVDA"), ("HK", "00700")):
            o = odds(market, code, moved)
            assert o is not None and o.cases > 500
            assert (o.low is None or moved >= o.low) and (o.high is None or moved < o.high)
            assert 0 < o.worst < o.cash < o.best < 1 and 0 < o.index < 1
    assert (group("US", "VOO"), group("US", "NVDA"), group("HK", "02800"), group("HK", "00700")) == (
        "US-fund", "US", "HK-fund", "HK")


# --------------------------------------------------------------------------- the score


@pytest.mark.parametrize("seed", range(12))
def test_an_idea_scores_what_the_review_gives_the_trade(table: PriceTable, tmp_path: Path, seed: int) -> None:
    """The review has its own tests against accounts lived through day by day; this holds the book to it."""
    rng = random.Random(seed)
    keys = [k for k in table.symbols if all(table.closes(k))]
    book = tmp_path / "book.csv"
    rows = ["date,side,symbol,quantity,price,fee,currency,by,note"]
    for _ in range(12):
        key, at = rng.choice(keys), rng.randrange(1, len(table.grid) - 1)
        price = table.closes(key)[at] or 0
        ccy = "HKD" if key.endswith(".HK") else "USD"
        rows.append(f"{table.grid[at]},{rng.choice(['buy', 'sell'])},{key},{rng.randint(1, 500)},{price},"
                    f"{rng.uniform(0, 30):.2f},{ccy},{rng.choice(['me', 'claude'])},")
    book.write_text("\n".join(rows))
    report = review(read(book.read_bytes()), table)
    got = nothing.score(nothing.read_book(book), only(table), base=report.base, today=table.end)
    assert not got.unpriced and got.total == pytest.approx(report.total, abs=1e-6)
    assert sorted(r.score for r in got.rows) == pytest.approx(sorted(x["score"] for x in report.trades), abs=1e-6)


def test_an_idea_is_followed_over_the_years() -> None:
    """Bought 10 at 100. 2024 splits it 2:1 in August and pays 1 a share in November; 2025 pays 2 before a
    1:4 reverse split in September, then 8 after it. Kept from US dividends: 70%."""
    a = PriceTable(make_table({"X": [90.0, 95.0, 100.0, 55.0, 60.0]}, year=2024,
                              splits={"X": [["2024-08-01", 2.0]]}, dividends={"X": [["2024-05-01", 5.0], ["2024-11-01", 1.0]]}))
    b = PriceTable(make_table({"X": [60.0, 62.0, 61.0, 250.0, 260.0]}, year=2025,
                              splits={"X": [["2025-09-01", 0.25]]}, dividends={"X": [["2025-04-15", 2.0], ["2025-10-01", 8.0]]}))
    paid = a.closes("X")[2] or 0
    idea = nothing.Idea(date(2024, 6, 30), 1, "X", 10, 100.0, 3.0, "USD")
    got = nothing.score([idea], only(a, b), today=date(2025, 12, 31))
    shares = 10 * 2 * 0.25
    income = 0.7 * (20 * 1.0 + 20 * 2.0 + shares * 8.0)
    assert got.end == b.end
    assert got.total == pytest.approx(shares * 260 + income - 10 * paid - 3)
    sold = nothing.score([nothing.Idea(date(2024, 6, 30), -1, "X", 10, 100.0, 3.0, "USD")], only(a, b), today=date(2025, 12, 31))
    assert sold.total == pytest.approx(-(shares * 260 + income - 10 * paid) - 3)


def test_the_score_by_who_had_the_idea(table: PriceTable) -> None:
    day = date(2025, 4, 4)
    price = table.closes("NVDA")[table.grid.index(day)] or 0
    ideas = [nothing.Idea(day, -1, "NVDA", 100, price, 0, "USD", "claude"), nothing.Idea(day, 1, "NVDA", 10, price, 0, "USD"),
             nothing.Idea(day, 1, "GONE", 10, 5.0, 0, "USD")]
    got = nothing.score(ideas, only(table), today=table.end)
    by = got.to_dict()["by"]
    assert (by["claude"]["right"], by["me"]["right"]) == (0, 1)
    assert by["claude"]["total"] == pytest.approx(-10 * by["me"]["total"])
    assert got.to_dict()["ahead"] == "do nothing" and got.unpriced == ["GONE"]


def walks(n: int = 700, weeks: int = 104, seed: int = 1) -> tuple[PriceTable, PriceTable]:
    """Two years of stocks that wander, half of them three times as wildly, with the index drifting up."""
    rng = np.random.default_rng(seed)
    swing = np.where(np.arange(n) % 2, 0.02, 0.06)[:, None]
    path = 50 * np.exp(np.cumsum(rng.normal(0.002, 1, (n, weeks)) * swing, axis=1))
    out = []
    for k, year in enumerate((2024, 2025)):
        days = [date(year - 1, 12, 31), *(date(year, 1, 5) + timedelta(weeks=w) for w in range(50)), date(year, 12, 31)]
        rows: dict[str, list[float | None]] = {f"S{i}": list(path[i, k * 52:k * 52 + 52]) for i in range(n)}
        out.append(PriceTable(make_table(rows, year=year, grid=[d.isoformat() for d in days])))
    return out[0], out[1]


def test_luck_finds_no_skill_where_there_is_none() -> None:
    """Of traders who pick at random about one in twenty lands in the best twentieth, whether they like wild stocks
    or calm ones and however often they ask about the same one."""
    a, b = walks()
    rng = random.Random(3)
    ideas = []
    for who in range(240):
        kind = [k for k in b.symbols if int(k[1:]) % 2 == who % 2]
        for key in rng.sample(kind, 12):
            for _ in range(1 + who % 3):
                at = rng.randrange(1, 40)
                price = b.closes(key)[at] or 0
                ideas.append(nothing.Idea(b.grid[at], rng.choice((1, 1, -1)), key, 1000 / price, price, 0.0, "USD", f"w{who}"))
    got = nothing.score(ideas, only(a, b), today=b.end).darts
    found = np.array([got[f"w{who}"] for who in range(240)], dtype=float)
    assert not np.isnan(found).any()
    for kind in (found[::2], found[1::2]):
        assert 0.35 < np.median(kind) < 0.65
    assert 0.01 < (found <= 0.05).mean() < 0.11 and 0.01 < (found >= 0.95).mean() < 0.11


def test_skill_shows_and_a_rising_market_does_not_count_as_skill() -> None:
    a, b = walks()
    gone = {k: (b.closes(k)[-1] or 0) / (b.closes(k)[10] or 1) for k in b.symbols}
    best = sorted(gone, key=lambda k: -gone[k])[:200:10]

    def buys(who: str, keys: Sequence[str]) -> list[nothing.Idea]:
        return [nothing.Idea(b.grid[10], 1, k, 1000 / (b.closes(k)[10] or 1), b.closes(k)[10] or 0, 0.0, "USD", who) for k in keys]

    s = nothing.score([*buys("seer", best), *buys("few", best[:9])], only(a, b), today=b.end)
    assert s.darts["few"] is None and (s.darts["seer"] or 0) < 0.001
    assert nothing.score(buys("early", best), only(a, b), today=b.grid[13]).darts["early"] is not None
    # The index itself is no pick, up or down.
    fund = PriceTable(make_table({"VOO": [100.0, 105.0, 110.0, 115.0, 120.0]}))
    for side in (1, -1):
        r = nothing.score([nothing.Idea(date(2025, 3, 31), side, "VOO", 10, 105.0, 0.0, "USD")], only(fund), today=fund.end).rows[0]
        assert r.score == pytest.approx(side * 150, abs=0.5) and r.pick == pytest.approx(0, abs=0.5)
        assert set(r.later) == {13, 26} and r.later[13] == pytest.approx(0, abs=1e-3)


def test_a_round_trip_is_over_for_the_dart_too() -> None:
    """Twelve stocks bought and sold again: what happens afterwards moves neither the trader nor the darts."""
    a, b = walks()
    keys = [f"S{i}" for i in range(12)]
    trips = [nothing.Idea(b.grid[at], side, k, 10, b.closes(k)[at] or 0, 0.0, "USD", done=True)
             for k in keys for at, side in ((5, 1), (20, -1))]
    short = PriceTable(make_table({k: b.closes(k)[:31] for k in b.symbols}, year=2025,
                                  grid=[d.isoformat() for d in b.grid[:31]], complete=False))
    now, then = (nothing.score(trips, only(a, t), today=t.end) for t in (b, short))
    made = sum(10 * ((b.closes(k)[20] or 0) - (b.closes(k)[5] or 0)) for k in keys)
    assert now.total == pytest.approx(made, abs=0.1) and then.total == pytest.approx(made, abs=0.1)
    assert now.darts["me"] == pytest.approx(then.darts["me"], abs=0.04)


def test_buys_and_sells_are_told_apart(table: PriceTable, capsys: pytest.CaptureFixture[str]) -> None:
    ideas = [nothing.Idea(date(2025, 4, 4), side, "NVDA", 10, 90.0, 0, "USD") for side in (1, 1, -1)]
    s = nothing.score(ideas, only(table), today=table.end)
    told = s.to_dict()["sides"]
    assert (told["buys"]["ideas"], told["sells"]["ideas"]) == (2, 1)
    assert told["buys"]["total"] == pytest.approx(-2 * told["sells"]["total"])
    render.score(s)
    out = capsys.readouterr().out
    assert "buys" in out and "too early" in out and "13w" in out
    assert not nothing.score(ideas[:2], only(table), today=table.end).sides()


def test_a_book_that_cannot_be_read(tmp_path: Path) -> None:
    with pytest.raises(NothingError) as none:
        nothing.read_book(tmp_path / "none.csv")
    bad = tmp_path / "bad.csv"
    bad.write_text("date,side,symbol,quantity,price,fee,currency\n2025-01-02,buy,NVDA,many,1,0,USD\n")
    with pytest.raises(NothingError) as row:
        nothing.read_book(bad)
    assert (none.value.code, row.value.code) == ("empty", "row") and "line 2" in str(row.value)


# --------------------------------------------------------------------------- the terminal


@pytest.mark.parametrize("lang", LANGS)
def test_it_reads_in_every_language(table: PriceTable, tmp_path: Path, capsys: pytest.CaptureFixture[str], lang: str) -> None:
    set_lang(lang)
    a = nothing.ask(["sell", "100", "NVDA"], only(table), book=tmp_path / "b.csv", now=EVE)
    render.answer(a)
    ideas = [a.idea, nothing.Idea(date(2025, 1, 3), 1, "00700.HK", 100, 400.0, 60.0, "HKD", "agent")]
    render.score(nothing.score(ideas, only(table), today=table.end), {"00700.HK": "TENCENT"})
    out = capsys.readouterr().out
    assert "{" not in out and not re.search(r"nothing\.[a-z]", out) and "TENCENT 00700" in out


def test_a_half_percent_reads_as_on_the_page() -> None:
    assert [render._pct(x) for x in (0.365, 0.355, 0.364, 0.3, 0.005)] == ["37%", "36%", "36%", "30%", "1%"]


def test_from_the_command_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    book = tmp_path / "book.csv"
    day = date.today()
    folder = tmp_path / "prices"
    folder.mkdir()
    end = f"{day.year}-12-31"
    (folder / f"prices-{day.year}.bin").write_bytes(make_table({"X": [90.0, 95.0, 100.0, 105.0, 110.0]}, year=day.year))
    (folder / f"prices-{day.year - 1}.bin").write_bytes(make_table({"X": [70.0, 75.0, 80.0, 85.0, 90.0]}, year=day.year - 1))
    common = ["--prices", str(folder), "--book", str(book), "--lang", "en"]
    assert main(["ask", "buy", "3", "X", "--by", "bot", "--json", *common]) == 0
    said = json.loads(capsys.readouterr().out)
    assert (said["advice"], said["idea"]["price"], said["price_of"]) == ("do nothing", 110.0, end)
    assert main(["score", "--json", *common]) == 0
    assert json.loads(capsys.readouterr().out)["by"]["bot"]["ideas"] == 1
    assert main(["score", "--by", "bto", *common]) == 2
    assert re.search(r"nothing by bto in \S+book\.csv\. The names in it: bot", capsys.readouterr().err.replace("\n", " "))
    assert main(["ask", "hold", "X", *common]) == 2
    assert "say it like" in capsys.readouterr().err


# --------------------------------------------------------------------------- the page


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_the_page_says_the_same(table: PriceTable, tmp_path: Path) -> None:
    """The site works the same two numbers out in the browser."""
    rnd = random.Random(11)
    grid = ["2025-12-31", "2026-01-09", "2026-01-23"]
    keys = [k for k in table.symbols if table.closes(k)[-1]]
    ends = {k: table.closes(k)[-1] or 0.0 for k in keys}
    split = {keys[0]: [["2026-01-05", 4.0]], keys[1]: [["2026-01-20", 0.1]]}
    new = make_table({k: [x, x * rnd.uniform(0.5, 1.5), x * rnd.uniform(0.3, 2.0)] for k, x in ends.items()}, year=2026, grid=grid,
                     splits=split, dividends={keys[0]: [["2026-01-02", 1.0], ["2026-01-12", 0.3]], keys[2]: [["2026-01-15", 0.7]]},
                     spins={keys[3]: [["2026-01-15", 2.0]]}, complete=False)
    path = tmp_path / "prices-2026.bin"
    path.write_bytes(new)
    root = Path(__file__).resolve().parents[1]
    halted = tmp_path / "halted.bin"
    halted.write_bytes(make_table({"X": [90.0, 95.0, 100.0, 105.0, 110.0]}, stale={"X": "2025-10-14"}))
    out = subprocess.run(["node", "tests/js/ask.mjs", "src/futu_algo/nothing/odds.json", "X", str(halted)],
                         capture_output=True, text=True, check=True, cwd=root)
    assert json.loads(out.stdout)["X"]["move"] is None
    for files, tables in (([FIXTURE], [table]), ([FIXTURE, path], [table, PriceTable(new)])):
        out = subprocess.run(["node", "tests/js/ask.mjs", "src/futu_algo/nothing/odds.json", ",".join(keys), *map(str, files)],
                             capture_output=True, text=True, check=True, cwd=root)
        page = json.loads(out.stdout)
        prices = _Prices(only(*tables), tables[0].year, tables[-1].end)
        for k in keys:
            move, market = prices.moved(k), "HK" if k.endswith(".HK") else "US"
            assert (page[k]["move"] is None) == (move is None), k
            if move is None:
                continue
            assert page[k]["move"] == pytest.approx(move, abs=1e-6), k
            o, got = odds(market, k.removesuffix(".HK"), move), page[k]["odds"]
            assert (got is None) == (o is None), k
            if o:
                assert {x: got[x] for x in vars(o)} == vars(o)
                assert got["kind"] == group(market, k.removesuffix(".HK"))
