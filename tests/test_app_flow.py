"""End-to-end Streamlit flow in demo mode (no network)."""
from __future__ import annotations

import pytest

pytest.importorskip("streamlit")
from pathlib import Path  # noqa: E402

from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def _btn(at, label):
    return next(b for b in at.button if b.label == label or b.label.startswith(label))


@pytest.fixture
def app():
    at = AppTest.from_file(APP, default_timeout=90).run()
    assert not at.exception
    return at


def test_full_demo_flow(app):
    at = app
    assert at.session_state["stage"] == "landing"
    assert _btn(at, "Get started").disabled  # consent required first
    at.checkbox(key="consent_privacy").check().run()
    _btn(at, "Get started").click().run()
    _btn(at, "Load demo data").click().run()
    _btn(at, "Continue").click().run()
    assert at.session_state["stage"] == "options"
    assert any("DEMO MODE" in w.value for w in at.warning)
    _btn(at, "Analyse").click().run()
    assert at.session_state["stage"] == "dashboard" and not at.exception
    labels = [t.label for t in at.tabs]
    assert {"Overview", "Messages", "Referrals", "Discover", "Reports"} <= set(labels)


def test_followup_creates_new_version(app):
    at = app
    at.checkbox(key="consent_privacy").check().run()
    _btn(at, "Get started").click().run()
    _btn(at, "Load demo data").click().run()
    _btn(at, "Continue").click().run()
    _btn(at, "Analyse").click().run()
    at.text_area(key="followup_1").input('how many mentions of "cloud"?').run()
    _btn(at, "Discover").click().run()
    assert len(at.session_state["reports"]) == 2 and not at.exception


def test_delete_my_data_resets_session(app):
    at = app
    at.checkbox(key="consent_privacy").check().run()
    _btn(at, "Get started").click().run()
    _btn(at, "Load demo data").click().run()
    _btn(at, "Delete my data now").click().run()
    assert "ds_demo" not in at.session_state and at.session_state["stage"] == "landing"


def test_invalid_custom_period_blocks_analysis(app):
    at = app
    at.checkbox(key="consent_privacy").check().run()
    _btn(at, "Get started").click().run()
    _btn(at, "Load demo data").click().run()
    _btn(at, "Continue").click().run()
    at.selectbox(key="period_kind").select("custom").run()
    from datetime import date

    at.date_input(key="cust_from").set_value(date(2026, 6, 1))
    at.date_input(key="cust_to").set_value(date(2026, 1, 1)).run()
    assert at.error and _btn(at, "Analyse").disabled


def test_oauth_error_callback_shows_message_and_no_state_leak(app):
    at = AppTest.from_file(APP, default_timeout=60)
    at.query_params["state"] = "forged"
    at.query_params["code"] = "abc"
    at.run()
    assert any("state check" in e.value.lower() or "invalid" in e.value.lower() for e in at.error)
    assert "code" not in at.query_params and "state" not in at.query_params

