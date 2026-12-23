"""The builder of the price tables: what it asks Yahoo for, and when it refuses to write."""

from __future__ import annotations

import importlib.util
import json
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from futu_algo.review.table import PriceTable

pytest.importorskip("openpyxl")


@pytest.fixture(scope="module")
def tables() -> ModuleType:
    spec = importlib.util.spec_from_file_location("price_tables", Path(__file__).parents[1] / "scripts" / "price_tables.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def monthly(year: int, months: range) -> list[tuple[date, float]]:
    return [(date(year, m, 1), 0.3) for m in months]


def test_events_are_asked_for_by_the_week(tables: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    """Yahoo drops monthly dividends from quarterly candles and weekly ones from monthly candles."""
    asked = []

    def get(url: str, **_: Any) -> bytes:
        asked.append(url)
        paid = {str(i): {"date": int(datetime(2025, m, 3, 15, tzinfo=UTC).timestamp()), "amount": 0.25}
                for i, m in enumerate(range(1, 13))}
        return json.dumps({"chart": {"result": [{"events": {"dividends": paid}}]}}).encode()

    monkeypatch.setattr(tables, "get", get)
    assert len(tables.events(["O"], "5y")["O"][1]) == 12
    assert "interval=1wk" in asked[0]


def test_a_year_short_of_monthly_dividends_is_not_written(tables: ModuleType) -> None:
    full = {"O": ([], monthly(2025, range(1, 13))), "TLT": ([], monthly(2025, range(2, 13)))}
    assert tables.short_of_dividends(full, 2025, date(2026, 12, 22)) == []
    gone = {"O": ([], monthly(2026, range(11, 12))), "TLT": ([], monthly(2025, range(1, 13)))}
    assert tables.short_of_dividends(gone, 2025, date(2026, 12, 22)) == ["O 0"]


def test_the_year_so_far_is_held_to_its_own_months(tables: ModuleType) -> None:
    ev = {"BIL": ([], monthly(2026, range(2, 4)))}
    assert tables.short_of_dividends(ev, 2026, date(2026, 4, 10)) == []
    assert tables.short_of_dividends(ev, 2026, date(2026, 8, 10)) == ["BIL 2"]
    assert tables.short_of_dividends({"BIL": ([], [])}, 2026, date(2026, 1, 9)) == []


def test_new_years_day_writes_last_year_only(tables: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    days = [date(2025, 12, 31), date(2026, 6, 30), date(2026, 12, 31)]
    keys = [*tables.INDEXES, "BIL"]
    series = {k: (days, [100.0, 110.0, 120.0]) for k in keys}
    events: dict[str, Any] = {k: ([], monthly(2026, range(1, 13))) for k in keys}
    monkeypatch.setattr(tables, "universe", lambda: keys)
    monkeypatch.setattr(tables, "closes", lambda *_: series)
    monkeypatch.setattr(tables, "events", lambda *_: events)
    monkeypatch.setattr(tables, "fx", lambda *_: {"HKD": (days, [7.8, 7.8, 7.8])})
    monkeypatch.setattr(tables, "sessions", lambda _: [date(2026, 12, 29), date(2026, 12, 30), date(2026, 12, 31)])
    monkeypatch.setattr(tables, "over", lambda *_: True)
    monkeypatch.setattr(tables, "hk_last", lambda *_: {})
    monkeypatch.setattr(tables, "hk_list", lambda *_: [])
    monkeypatch.setattr("sys.argv", ["price_tables.py", str(tmp_path), "2026", "2027"])
    assert tables.main() == 0
    assert sorted(p.name for p in tmp_path.glob("prices-*")) == ["prices-2026.bin"]


@pytest.mark.parametrize(("clock", "days"), [("2026-12-23T11:30", [22]), ("2026-12-23T16:14", [22]), ("2026-12-23T16:20", [22, 23])])
def test_a_session_still_open_has_no_close(tables: ModuleType, monkeypatch: pytest.MonkeyPatch, clock: str, days: list[int]) -> None:
    zone = tables.TZ["US"]

    class Clock(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> datetime:
            return datetime.fromisoformat(clock).replace(tzinfo=zone).astimezone(tz)

    stamps = [int(datetime(2026, 12, d, 9, 30, tzinfo=zone).timestamp()) for d in (22, 23)]
    monkeypatch.setattr(tables, "datetime", Clock)
    monkeypatch.setattr(tables, "get", lambda *_: json.dumps({"NVDA": {"timestamp": stamps, "close": [1.0, 2.0]}}).encode())
    assert tables.closes(["NVDA"], "1y")["NVDA"][0] == [date(2026, 12, d) for d in days]


def test_yahoos_missing_day_is_put_back(tables: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    """While a session runs, Yahoo has no daily price for the one before, only a previous close."""
    mon, tue, wed = days = [date(2026, 12, d) for d in (21, 22, 23)]
    noon = int(datetime(2026, 12, 23, 12, tzinfo=tables.TZ["US"]).timestamp())
    said = {"NVDA": {"timestamp": [noon], "chartPreviousClose": 134.93}, "BRK-B": {"timestamp": None, "chartPreviousClose": 480.0},
            "OLD": {"timestamp": [noon - 9 * 86400], "chartPreviousClose": 7.0},
            "QUIET": {"timestamp": [noon - 86400], "close": [2.05], "chartPreviousClose": 2.28}}
    monkeypatch.setattr(tables, "get", lambda *_: json.dumps(said).encode())
    series = {"NVDA": ([mon, wed], [141.44, 135.9]), "BRK.B": ([mon], [479.0]), "OLD": ([mon], [6.0]), "HAS": (days, [1.0, 2.0, 3.0]),
              "QUIET": ([mon], [2.28]),
              "GONE": ([date(2026, 11, 20)], [5.0])}
    assert tables.missing(series, {"US": days}, tue) == ["US 2026-12-22: 1 of 5"]
    assert tables.fill(series, {"US": days}) == 3
    assert series["QUIET"] == ([mon, tue], [2.28, 2.05])
    assert series["NVDA"] == (days, [141.44, 134.93, 135.9]) and series["BRK.B"] == ([mon, tue], [479.0, 480.0])
    assert series["OLD"][0] == [mon] and series["GONE"][0] == [date(2026, 11, 20)]


def test_a_table_without_its_last_session_is_not_written(tables: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    days = [date(2026, 12, 21), date(2026, 12, 22)]
    keys = [*tables.INDEXES, "BIL"]
    series = {k: ((days, [1.0, 2.0]) if k.endswith(".HK") else (days[:1], [1.0])) for k in keys}
    monkeypatch.setattr(tables, "universe", lambda: keys)
    monkeypatch.setattr(tables, "closes", lambda *_: series)
    monkeypatch.setattr(tables, "sessions", lambda _: [date(2026, 12, 18), *days])
    monkeypatch.setattr(tables, "over", lambda *_: True)
    monkeypatch.setattr("sys.argv", ["price_tables.py", str(tmp_path), "2026"])
    with pytest.raises(SystemExit, match="US 2026-12-22: 0 of 3"):
        tables.main()
    assert not list(tmp_path.glob("prices-*"))


def test_hong_kong_closes_of_another_day_are_left_alone(tables: ModuleType) -> None:
    hk = [date(2025, 12, 31), date(2026, 12, 21), date(2026, 12, 22)]
    old = {"2025": {"00700.HK": 600.0}, "2026": {"00700.HK": 350.0}}
    assert tables.official(old, hk, date(2025, 12, 31)) == {"00700.HK": 600.0}
    assert tables.official(old, hk, hk[2]) == {}  # no day written down, and the year is not over
    assert tables.official({**old, "days": {"2026": "2026-12-21"}}, hk, hk[2]) == {}
    assert tables.official({**old, "days": {"2026": "2026-12-22"}}, hk, hk[2]) == {"00700.HK": 350.0}
    # New York may trade on when Hong Kong has a holiday.
    assert tables.official({**old, "days": {"2026": "2026-12-22"}}, hk, date(2026, 12, 25)) == {"00700.HK": 350.0}


def test_a_halted_stock_is_not_traded_today(tables: ModuleType) -> None:
    """Yahoo repeats the last price of a halted stock on the newest day or two."""
    last, now = date(2025, 11, 17), date(2026, 12, 22)
    assert tables.traded([date(2025, 11, 14), last, now], [7.4, 7.51, 7.51]) == ([date(2025, 11, 14), last], [7.4, 7.51])
    assert tables.traded([last, date(2026, 12, 21), now], [7.51, 7.51, 7.51]) == ([last], [7.51])
    back = [last, date(2026, 12, 21), now], [7.51, 6.2, 6.2]
    assert tables.traded(*back) == back
    flat = [date(2026, 12, 18), date(2026, 12, 21), now], [1.0, 1.0, 1.0]
    assert tables.traded(*flat) == flat
    keys = [*tables.INDEXES, "00115.HK"]
    series = {k: ([last], [7.51]) if k == "00115.HK" else ([date(2025, 12, 31), now], [1.0, 1.1]) for k in keys}
    blob = tables.table(2026, series, {k: ([], []) for k in keys}, {"HKD": ([last], [7.8])}, {}, now)
    t = PriceTable(blob)
    assert t.closes("00115.HK")[-1] == 7.51 and t.stale == {"00115.HK": last}
