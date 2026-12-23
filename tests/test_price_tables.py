"""The builder of the price tables: what it asks Yahoo for, and when it refuses to write."""

from __future__ import annotations

import importlib.util
import json
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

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
