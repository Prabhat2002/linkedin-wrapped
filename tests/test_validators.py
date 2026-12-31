from __future__ import annotations

from datetime import date

import pytest

from utils.validators import (ValidationError, clean_instruction, resolve_period, validate_manual_stat,
                              validate_upload_size)

TODAY = date(2026, 12, 31)


def test_calendar_year_default_is_current_year():
    r = resolve_period("calendar_year", today=TODAY)
    assert (r.start, r.end, r.label) == (date(2026, 1, 1), date(2026, 12, 31), "2026")


def test_calendar_year_in_progress_is_capped_at_today():
    r = resolve_period("calendar_year", today=date(2026, 5, 10), year=2026)
    assert r.end == date(2026, 5, 10)


@pytest.mark.parametrize("year", [1999, 2027])
def test_calendar_year_out_of_range(year):
    with pytest.raises(ValidationError):
        resolve_period("calendar_year", today=TODAY, year=year)


def test_rolling_windows():
    assert resolve_period("last_30", today=TODAY).start == date(2026, 12, 2)
    assert resolve_period("last_90", today=TODAY).start == date(2026, 10, 3)
    assert resolve_period("last_6_months", today=TODAY).start == date(2026, 7, 1)


def test_all_time_is_unbounded():
    r = resolve_period("all_time", today=TODAY)
    assert r.start is None and r.end is None and r.contains(date(2010, 1, 1))


def test_custom_valid_and_clamped_to_today():
    r = resolve_period("custom", today=TODAY, custom_start=date(2026, 3, 1), custom_end=date(2027, 3, 1))
    assert r.end == TODAY


@pytest.mark.parametrize("s,e", [(date(2026, 5, 2), date(2026, 5, 1)), (None, date(2026, 5, 1)),
                                 (date(2001, 1, 1), date(2026, 5, 1)), (date(2027, 1, 1), date(2027, 2, 1))])
def test_custom_invalid(s, e):
    with pytest.raises(ValidationError):
        resolve_period("custom", today=TODAY, custom_start=s, custom_end=e)


def test_unknown_period_kind():
    with pytest.raises(ValidationError):
        resolve_period("fortnight", today=TODAY)


def test_instruction_cleaning_strips_control_chars_and_caps_length():
    assert clean_instruction("hi\x00 there\x07") == "hi there"
    assert len(clean_instruction("a" * 9000)) == 4000
    assert clean_instruction(None) == ""


def test_manual_stats():
    assert validate_manual_stat("") is None
    assert validate_manual_stat("1,234") == 1234
    for bad in ("abc", "-5"):
        with pytest.raises(ValidationError):
            validate_manual_stat(bad)


def test_upload_size_limit():
    validate_upload_size(1024, 1)
    with pytest.raises(ValidationError):
        validate_upload_size(2 * 1024 * 1024, 1)
