"""Small shared helpers (dates, names, text)."""
from __future__ import annotations

import re
from typing import Any

import pandas as pd

NOT_ACCESSIBLE = (
    "Not accessible through your current LinkedIn permissions. "
    "Upload the relevant LinkedIn data export to analyse this section."
)

_MONTH_YEAR = r"^([A-Za-z]{3,9})\.?\s+(\d{4})$"
_YEAR_ONLY = r"^(\d{4})$"


def to_datetime(values: Any) -> pd.Series:
    """Parse messy LinkedIn date strings into tz-naive UTC timestamps.

    Handles '2026-03-15 10:22:11 UTC', '15 Mar 2026', 'Mar 2026' and '2026'.
    Unparseable values become NaT (never invented).
    """
    s = pd.Series(values).astype("string").str.strip()
    s = s.replace("", pd.NA)
    s = s.str.replace(_MONTH_YEAR, r"1 \1 \2", regex=True)
    s = s.str.replace(_YEAR_ONLY, r"\1-01-01", regex=True)
    out = pd.to_datetime(s, errors="coerce", utc=True, format="mixed")
    return out.dt.tz_convert(None)


def to_number(values: Any) -> pd.Series:
    s = pd.Series(values).astype("string").str.replace(",", "", regex=False).str.strip()
    return pd.to_numeric(s, errors="coerce")


def clean_name(name: Any) -> str:
    return re.sub(r"\s+", " ", str(name or "")).strip()


def name_key(name: Any) -> str:
    return clean_name(name).casefold()


def first_name(full: str) -> str:
    parts = clean_name(full).split(" ")
    return parts[0] if parts and parts[0] else ""


def truncate(text: Any, n: int = 120) -> str:
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    return t if len(t) <= n else t[: n - 1].rstrip() + "\u2026"


def fmt_int(n: Any) -> str:
    try:
        return f"{int(round(float(n))):,}"
    except (TypeError, ValueError):
        return "-"


def in_range(df: pd.DataFrame, col: str, start, end) -> pd.DataFrame:
    """Rows whose `col` falls in [start, end] (inclusive of the end day)."""
    if df.empty or col not in df.columns:
        return df.iloc[0:0] if col in df.columns else df
    mask = df[col].notna()
    if start is not None:
        mask &= df[col] >= pd.Timestamp(start)
    if end is not None:
        mask &= df[col] < pd.Timestamp(end) + pd.Timedelta(days=1)
    return df[mask]


def month_index(start, end) -> pd.PeriodIndex:
    return pd.period_range(pd.Timestamp(start), pd.Timestamp(end), freq="M")
