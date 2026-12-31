from __future__ import annotations

from datetime import date

import pytest

from analysis.referral_analysis import classify_thread
from analysis.report_orchestrator import ReportConfig, build_report
from connectors.demo_data import REFERRAL_THREADS, build_demo_dataset
from utils.validators import resolve_period

TODAY = date(2026, 12, 31)


@pytest.mark.parametrize("state,turns", REFERRAL_THREADS)
def test_demo_threads_classified_as_designed(state, turns):
    info = classify_thread([(d, t) for d, t, _ in turns])
    assert info is not None and info["state"] == state


def test_job_id_extracted():
    assert classify_thread([("in", "Please refer me for REF4821")])["job_id"] == "REF4821"


def test_promise_is_not_submission():
    info = classify_thread([("in", "Referral for REF1 please"), ("out", "Will do, let me check")])
    assert info["state"] == "promised"


def test_submitted_without_confirmation_is_not_confirmed():
    info = classify_thread([("in", "refer me please"), ("out", "I have referred you"), ("in", "thanks!")])
    assert info["state"] == "submitted"


def test_confirmation_requires_submission():
    # a confirmation mention with no submitted referral must not count as confirmed
    info = classify_thread([("in", "refer me please"), ("out", "Will do"), ("in", "got the confirmation email")])
    assert info["state"] == "promised"


@pytest.mark.parametrize("reply,state", [
    ("referred", "submitted"),
    ("i will refer you tomorrow referred", "submitted"),
    ("referring you now", "submitted"),
    ("referring you bhai", "submitted"),
    ("referring you in two mins", "submitted"),
    ("refer kar diya bhai", "submitted"),
    ("sure i will refer you", "promised"),
    ("i will refer you tomorrow", "promised"),
    ("sorry i forgot to refer", "promised"),
    ("this role is not referrable", "declined"),
    ("jobs of this type are not eligible to refer in my system", "declined"),
    ("i can only refer if there is any opening", "redirected"),
    ("you will not be referred by me", "other_replied"),
])
def test_casual_phrasing_is_classified(reply, state):
    turns = [("in", "Hi, can you refer me? Job ID 12345"), ("out", reply)]
    assert classify_thread(turns)["state"] == state


def test_non_referral_conversation_ignored():
    assert classify_thread([("in", "Loved your post!"), ("out", "Thanks")]) is None


def test_earlier_owner_referral_message_means_not_a_fresh_request():
    assert classify_thread([("out", "I have referred you earlier"), ("in", "thanks for the referral")]) is None


def _report(instruction="", **kw):
    ds = build_demo_dataset(TODAY)
    cfg = ReportConfig(period=resolve_period("calendar_year", today=TODAY, year=2026), instruction=instruction, **kw)
    return ds, build_report(ds, cfg, today=TODAY)


def test_referral_funnel_counts_are_consistent():
    _, r = _report()
    m = r.results["referral"].metrics
    assert m["asked"] == 10
    assert m["asked"] >= m["replied"] >= m["promised_or_further"] >= m["submitted_or_further"] >= m["confirmed_in_chat"]
    assert sum(m["by_state"].values()) == m["asked"]


def test_referral_module_hidden_when_no_requests_and_not_asked():
    ds = build_demo_dataset(TODAY)
    ds.messages = ds.messages[~ds.messages["content"].str.contains("refer|job ID|REF", case=False)]
    cfg = ReportConfig(period=resolve_period("calendar_year", today=TODAY, year=2026))
    r = build_report(ds, cfg, today=TODAY)
    assert not r.available("referral")


def test_referral_shown_with_zero_results_when_user_asks():
    ds = build_demo_dataset(TODAY)
    ds.messages = ds.messages[~ds.messages["content"].str.contains("refer|job ID|REF", case=False)]
    cfg = ReportConfig(period=resolve_period("calendar_year", today=TODAY, year=2026), instruction="how many referral requests?")
    r = build_report(ds, cfg, today=TODAY)
    assert r.available("referral") and r.results["referral"].metrics["asked"] == 0
