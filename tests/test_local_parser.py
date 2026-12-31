from __future__ import annotations

from datetime import date, datetime

import pytest

from local.parser import _list_name, parse_thread_text, resolve_separator, threads_to_dataset

TODAY = date(2026, 12, 31)  # a Thursday

THREAD = """DEC 29
Jane Roe sent the following message at 3:41 PM
View Jane's profile
Jane Roe  3:41 PM
Hi Sam, could you please refer me for job ID REF1001?
Sam Tester sent the following messages at 4:05 PM
View Sam's profile
Sam Tester (He/Him)  4:05 PM
Sure, please share your resume.
I will check this today.
YESTERDAY
Jane Roe sent the following message at 9:10 AM
Shared the resume, thank you!
TODAY
Sam Tester sent the following message at 12:00 PM
I have referred you, referral submitted."""


def test_separator_resolution():
    assert resolve_separator("TODAY", TODAY) == date(2026, 12, 31)
    assert resolve_separator("YESTERDAY", TODAY) == date(2026, 12, 30)
    assert resolve_separator("DEC 29", TODAY) == date(2026, 12, 29)
    assert resolve_separator("SATURDAY", TODAY) == date(2026, 12, 26)
    assert resolve_separator("THURSDAY", TODAY) == date(2026, 12, 24)  # same weekday => a week ago
    assert resolve_separator("NOV 3, 2025", TODAY) == date(2025, 11, 3)
    assert resolve_separator("DEC 31", date(2026, 1, 5)) == date(2025, 12, 31)  # no year, future => last year
    assert resolve_separator("FEB 30", TODAY) is None


def test_parse_thread_dates_senders_and_bodies():
    msgs = parse_thread_text(THREAD, TODAY)
    assert [m["sender"] for m in msgs] == ["Jane Roe", "Sam Tester", "Jane Roe", "Sam Tester"]
    assert msgs[0]["dt"] == datetime(2026, 12, 29, 15, 41)
    assert msgs[1]["dt"] == datetime(2026, 12, 29, 16, 5)
    assert msgs[1]["content"] == "Sure, please share your resume. I will check this today."
    assert msgs[2]["dt"] == datetime(2026, 12, 30, 9, 10)
    assert msgs[3]["dt"] == datetime(2026, 12, 31, 12, 0)
    assert "profile" not in " ".join(m["content"] for m in msgs).lower()  # UI noise skipped


def test_narrow_nbsp_in_time_and_missing_separator():
    t = "Jane Roe sent the following message at 3:41\u202fPM\nHello"
    assert parse_thread_text(t, TODAY) == []  # no date separator => cannot be placed => dropped
    t2 = "DEC 29\nJane Roe sent the following message at 3:41\u202fPM\nHello"
    assert parse_thread_text(t2, TODAY)[0]["dt"].hour == 15


def test_list_name_extraction():
    assert _list_name("Jane Roe Dec 29 Could you please refer me") == "Jane Roe"
    assert _list_name("Jane Roe 3:41 PM Hello") == "Jane Roe"


def test_threads_to_dataset_infers_owner_and_directions():
    threads = [{"index": 0, "list": "Jane Roe Dec 29 Hi", "thread": THREAD},
               {"index": 1, "list": "Kim Lee Dec 20 Hello",
                "thread": "DEC 20\nKim Lee sent the following message at 8:00 AM\nHello!\nSam Tester sent the following message at 9:00 AM\nHi Kim"}]
    ds = threads_to_dataset(threads, TODAY)
    assert ds.owner_name == "Sam Tester" and ds.display_name == "Sam Tester"
    m = ds.messages
    assert set(m["direction"]) == {"in", "out"} and len(m) == 6
    assert set(m.loc[m["conversation_id"] == "local-0", "partner"]) == {"Jane Roe"}
    assert ds.sources[0].startswith("LinkedIn messages")


def test_dataset_feeds_the_analysis():
    from analysis.report_orchestrator import ReportConfig, build_report
    from utils.validators import resolve_period

    ds = threads_to_dataset([{"index": 0, "list": "Jane Roe Dec 29", "thread": THREAD}], TODAY, owner_hint="Sam Tester")
    r = build_report(ds, ReportConfig(period=resolve_period("calendar_year", today=TODAY, year=2026)), today=TODAY)
    assert r.results["inbox"].metrics["messages"] == 4
    assert r.results["referral"].metrics["asked"] == 1
    assert r.results["referral"].metrics["by_state"]["submitted"] == 1


def test_empty_and_error_threads_are_ignored():
    ds = threads_to_dataset([{"index": 0, "error": "TimeoutError"}, {"index": 1, "list": "x", "thread": ""}], TODAY)
    assert ds.messages.empty
