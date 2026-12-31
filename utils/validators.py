"""Input validation: date ranges, free text, uploads."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

from config.settings import EARLIEST_YEAR

PERIOD_LABELS = {
    "calendar_year": "Calendar year",
    "last_30": "Last 30 days",
    "last_90": "Last 90 days",
    "last_6_months": "Last 6 months",
    "custom": "Custom range",
    "all_time": "Entire history",
}
PERIOD_KINDS = list(PERIOD_LABELS)


class ValidationError(ValueError):
    """Raised with a user-presentable message."""


@dataclass(frozen=True)
class DateRange:
    start: date | None  # None = unbounded (entire history)
    end: date | None
    label: str

    def contains(self, d: date) -> bool:
        return (self.start is None or d >= self.start) and (self.end is None or d <= self.end)


def resolve_period(
    kind: str,
    *,
    today: date | None = None,
    year: int | None = None,
    custom_start: date | None = None,
    custom_end: date | None = None,
) -> DateRange:
    today = today or date.today()
    if kind not in PERIOD_LABELS:
        raise ValidationError(f"Unknown period type: {kind!r}")

    if kind == "calendar_year":
        year = year if year is not None else today.year
        if not (EARLIEST_YEAR <= year <= today.year):
            raise ValidationError(f"Year must be between {EARLIEST_YEAR} and {today.year}.")
        end = min(date(year, 12, 31), today)
        return DateRange(date(year, 1, 1), end, str(year))
    if kind == "last_30":
        return DateRange(today - timedelta(days=29), today, "Last 30 days")
    if kind == "last_90":
        return DateRange(today - timedelta(days=89), today, "Last 90 days")
    if kind == "last_6_months":
        start = (pd.Timestamp(today) - pd.DateOffset(months=6) + pd.Timedelta(days=1)).date()
        return DateRange(start, today, "Last 6 months")
    if kind == "all_time":
        return DateRange(None, None, "Entire history")

    # custom
    if custom_start is None or custom_end is None:
        raise ValidationError("Please choose both a start and an end date.")
    if custom_start > custom_end:
        raise ValidationError("Start date must be on or before the end date.")
    if custom_start < date(EARLIEST_YEAR, 1, 1):
        raise ValidationError(f"Start date cannot be before {EARLIEST_YEAR}.")
    if custom_start > today:
        raise ValidationError("Start date cannot be in the future.")
    end = min(custom_end, today)
    return DateRange(custom_start, end, f"{custom_start:%d %b %Y} - {end:%d %b %Y}")


def clean_instruction(text: str | None, max_len: int = 4000) -> str:
    """Strip control characters and cap length of free-text instructions."""
    if not text:
        return ""
    cleaned = "".join(ch for ch in text if ch == "\n" or ch == "\t" or ord(ch) >= 32)
    return cleaned.strip()[:max_len]


def validate_manual_stat(value) -> int | None:
    """Manual stats: blank -> None; otherwise a non-negative integer."""
    if value is None or str(value).strip() == "":
        return None
    try:
        n = int(float(str(value).replace(",", "").strip()))
    except ValueError as exc:
        raise ValidationError(f"{value!r} is not a number.") from exc
    if n < 0 or n > 10_000_000_000:
        raise ValidationError("Statistics must be between 0 and 10 billion.")
    return n


def validate_upload_size(size_bytes: int, max_mb: int) -> None:
    if size_bytes > max_mb * 1024 * 1024:
        raise ValidationError(f"File is larger than the {max_mb} MB limit.")
