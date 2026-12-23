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
