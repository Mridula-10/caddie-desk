"""Tests for the daily budget (OWASP LLM06). Uses a temporary file, no database or AI.

Run:  python -m pytest tests/test_budget.py -v
"""
from src.budget import take


def test_stops_after_limit(tmp_path):
    f = tmp_path / "budget.json"
    results = [take(f, max_per_day=3, today="2026-12-28") for _ in range(5)]
    assert results == [True, True, True, False, False]


def test_new_day_starts_again(tmp_path):
    f = tmp_path / "budget.json"
    for _ in range(3):
        take(f, max_per_day=3, today="2026-12-28")
    assert take(f, max_per_day=3, today="2026-12-28") is False
    assert take(f, max_per_day=3, today="2026-12-29") is True


def test_zero_means_no_limit(tmp_path):
    f = tmp_path / "budget.json"
    assert all(take(f, max_per_day=0) for _ in range(200))


def test_broken_file_is_treated_as_empty(tmp_path):
    f = tmp_path / "budget.json"
    f.write_text("not json")
    assert take(f, max_per_day=1, today="2026-12-28") is True
