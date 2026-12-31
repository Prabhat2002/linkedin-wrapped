"""Shared analysis types. Every number shown to the user is computed
deterministically in code and registered as a Fact with evidence."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import pandas as pd

from connectors.data_normalizer import Dataset
from utils.validators import DateRange


@dataclass
class Fact:
    id: str
    module: str
    title: str
    detail: str
    value: float | int | None = None
    evidence: str = ""  # how it was computed / which table
    pii: bool = False  # contains person names -> never sent to an LLM


@dataclass
class AnalysisResult:
    module: str
    title: str
    available: bool
    message: str = ""
    metrics: dict = field(default_factory=dict)
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    facts: list[Fact] = field(default_factory=list)


@dataclass
class AnalysisContext:
    ds: Dataset
    period: DateRange
    today: date
    instruction: str = ""
    asked_for_referrals: bool = False
    search_terms: list[str] = field(default_factory=list)

    @property
    def start(self):
        return self.period.start

    @property
    def end(self):
        return self.period.end
