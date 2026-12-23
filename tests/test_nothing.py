"""Do Nothing: what it says, what it writes down, and how it keeps score."""

from __future__ import annotations

import json
import random
import re
import shutil
import subprocess
from collections.abc import Callable
from datetime import UTC, date, datetime, tzinfo
from pathlib import Path

import pytest

from futu_algo import nothing
from futu_algo.cli import main
from futu_algo.i18n import LANGS, set_lang
from futu_algo.nothing import book as book_module
from futu_algo.nothing import render
from futu_algo.nothing.book import NothingError, _Prices, parse
from futu_algo.nothing.odds import group, odds
from futu_algo.review import PriceTable, ReviewError, read, review
from tests.test_review import make_table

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
    book, day = tmp_path / "deep" / "book.csv", date(2025, 12, 31)
    first = nothing.ask(["sell", "100", "NVDA"], only(table), book=book, today=day)
    second = nothing.ask(["buy", "200", "00700", "at", "610"], only(table), book=book, today=day, by="claude", note="cheap,\nnow")
    assert (first.advice, first.number, second.number) == ("do nothing", 1, 2)
    assert first.idea.price == table.closes("NVDA")[-1]
    assert first.moved is not None and first.odds is not None
    ideas = nothing.read_book(book)
    assert ideas == [first.idea, second.idea]
    assert (ideas[1].by, ideas[1].note, ideas[1].ccy) == ("claude", "cheap, now", "HKD")
    assert ideas[1].fee > 100  # stamp duty
    assert (first.at_close, second.at_close) == (True, False)
    render.answer(second)
    assert "at the close of" not in " ".join(capsys.readouterr().out.split())


def test_the_book_is_a_file_the_review_reads(table: PriceTable, tmp_path: Path) -> None:
    book = tmp_path / "book.csv"
    for words in ("sell 100 NVDA", "buy 200 00700 at 610"):
        nothing.ask(words.split(), only(table), book=book, today=table.end, by="agent", note="stop loss")
    ledger = read(book.read_bytes())
    assert [(x.key, x.side, x.qty, x.fee) for x in ledger.trades] == [
        (i.key, i.side, i.qty, i.fee) for i in nothing.read_book(book)]
    assert not ledger.skipped


@pytest.mark.parametrize(("words", "code"), [("buy 1 ZZZZZ", "symbol"), ("buy 1 NVDA at 1.5", "far")])
def test_nothing_is_written_when_it_makes_no_sense(table: PriceTable, tmp_path: Path, words: str, code: str) -> None:
    book = tmp_path / "book.csv"
    with pytest.raises(NothingError) as got:
        nothing.ask(words.split(), only(table), book=book, today=date(2025, 12, 31))
    assert got.value.code == code and not book.exists()


def test_the_new_year_before_its_first_close(table: PriceTable, tmp_path: Path) -> None:
    a = nothing.ask(["buy", "1", "NVDA"], only(table), book=tmp_path / "b.csv", today=date(2026, 1, 1))
    assert (a.priced, a.idea.day) == (table.end, table.end)
    assert nothing.score([a.idea], only(table), today=date(2026, 1, 1)).total == pytest.approx(-a.idea.fee)


GRID = ["2025-12-31", "2026-03-06", "2026-04-02", "2026-04-10"]


def around_a_split() -> tuple[PriceTable, PriceTable]:
    """X on the Thursday it closed at 400, and the week after, split 4:1 on the Monday with a dividend of 1."""
    before = PriceTable(make_table({"X": [380.0, 390.0, 400.0]}, year=2026, grid=GRID[:3], complete=False))
    after = PriceTable(make_table({"X": [380.0, 390.0, 400.0, 99.0]}, year=2026, grid=GRID, complete=False,
                                  splits={"X": [["2026-04-06", 4.0]]}, dividends={"X": [["2026-04-06", 1.0]]}))
    return before, after


def test_a_split_between_the_close_and_the_question(tmp_path: Path) -> None:
    before, after = around_a_split()
    old = PriceTable(make_table({"X": [300.0, 310.0, 320.0, 350.0, 380.0]}))
    monday = date(2026, 4, 6)
    at_close = nothing.ask(["buy", "10", "X"], only(old, before), book=tmp_path / "a.csv", today=monday).idea
    assert (at_close.day, at_close.price) == (before.end, 400.0)
    named = nothing.ask(["buy", "40", "X", "at", "100"], only(old, before), book=tmp_path / "b.csv", today=monday).idea
    assert (named.day, named.price) == (monday, 100.0)
    # Ten at 400 are forty at 99 with a dividend; forty bought on the day itself came without it.
    got = [nothing.score([i], only(old, after), today=after.end).total + i.fee for i in (at_close, named)]
    assert got == pytest.approx([40 * 99 + 40 * 1.0 * 0.7 - 4000, 40 * 99 - 4000])
    # Until a table has that day, the price named is the newest there is.
    assert nothing.score([named], only(old, before), today=monday).total == pytest.approx(-named.fee)


@pytest.mark.parametrize(("utc", "words", "day"), [
    ("2026-12-23T17:00", "buy 1 X at 101", 23), ("2026-12-24T04:00", "buy 1 X at 101", 23),
    ("2026-12-23T17:00", "buy 1 00005 at 101", 24)])
def test_the_day_is_the_exchanges(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, utc: str, words: str, day: int) -> None:
    class Clock(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> Clock:
            return cls.fromisoformat(utc).replace(tzinfo=UTC)

    monkeypatch.setattr(book_module, "datetime", Clock)
    t = PriceTable(make_table({"X": [90.0, 100.0, 100.0], "00005.HK": [90.0, 100.0, 100.0]}, year=2026,
                              grid=["2025-12-31", "2026-09-18", "2026-12-22"], complete=False))
    assert nothing.ask(words.split(), only(t), book=tmp_path / "b.csv").idea.day == date(2026, 12, day)


def test_a_stock_that_has_not_traded(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    t, book = PriceTable(make_table({"X": [90.0, 95.0, 100.0, 105.0, 110.0]}, stale={"X": "2025-10-14"})), tmp_path / "b.csv"
    with pytest.raises(NothingError) as got:
        nothing.ask(["buy", "1", "X"], only(t), book=book, today=t.end)
    assert got.value.code == "stale" and "14" in str(got.value) and not book.exists()
    a = nothing.ask(["buy", "1", "X", "at", "100"], only(t), book=book, today=t.end)
    assert a.moved is None and a.odds is None
    s = nothing.score([a.idea], only(t), today=t.end)
    render.score(s)
    assert s.stale == ["X"] and "no new price" in capsys.readouterr().out


def test_the_book_keeps_every_digit_and_every_line(table: PriceTable, tmp_path: Path) -> None:
    book = tmp_path / "book.csv"
    for qty in ("1234567", "1234.5678"):
        nothing.ask(["buy", qty, "NVDA"], only(table), book=book, today=table.end)
        book.write_bytes(book.read_bytes().rstrip())  # as some editors save it
    assert nothing.ask(["buy", "0.001", "NVDA"], only(table), book=book, today=table.end).number == 3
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
        price = (table.closes(key)[at] or 0) * rng.uniform(0.98, 1.02)
        ccy = "HKD" if key.endswith(".HK") else "USD"
        rows.append(f"{table.grid[at]},{rng.choice(['buy', 'sell'])},{key},{rng.randint(1, 500)},{price:.4f},"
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
    idea = nothing.Idea(date(2024, 6, 30), 1, "X", 10, 100.0, 3.0, "USD")
    got = nothing.score([idea], only(a, b), today=date(2025, 12, 31))
    shares = 10 * 2 * 0.25
    income = 0.7 * (20 * 1.0 + 20 * 2.0 + shares * 8.0)
    assert got.end == b.end
    assert got.total == pytest.approx(shares * 260 + income - 1000 - 3)
    sold = nothing.score([nothing.Idea(date(2024, 6, 30), -1, "X", 10, 100.0, 3.0, "USD")], only(a, b), today=date(2025, 12, 31))
    assert sold.total == pytest.approx(-(shares * 260 + income - 1000) - 3)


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
    a = nothing.ask(["sell", "100", "NVDA"], only(table), book=tmp_path / "b.csv", today=table.end)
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
