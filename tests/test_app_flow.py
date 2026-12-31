"""End-to-end Streamlit flow (no network)."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def _btn(at, label):
    return next(b for b in at.button if b.label == label or b.label.startswith(label))


def _new(demo=False, timeout=90):
    at = AppTest.from_file(APP, default_timeout=timeout)
    if demo:
        at.query_params["demo"] = "1"
    return at.run()


def _to_dashboard(at):
    _btn(at, "Load demo data").click().run()
    assert at.session_state["stage"] == "options"
    _btn(at, "Analyse").click().run()
    assert at.session_state["stage"] == "dashboard" and not at.exception
    return at


@pytest.fixture(autouse=True)
def _no_oauth_env(monkeypatch):
    for k in ("LINKEDIN_CLIENT_ID", "LINKEDIN_CLIENT_SECRET", "LINKEDIN_REDIRECT_URI"):
        monkeypatch.setenv(k, "")


def test_landing_is_the_login_page_and_has_no_demo_or_zip():
    at = _new()
    assert not at.exception and at.session_state["stage"] == "landing"
    labels = [b.label for b in at.button]
    assert not any("demo" in l.lower() for l in labels)  # demo only via ?demo=1
    assert not at.get("file_uploader")  # no ZIP upload on page 1


def test_without_oauth_user_can_continue_only_after_consent_and_needs_data():
    at = _new()
    assert _btn(at, "Continue without signing in").disabled
    at.checkbox(key="consent_privacy").check().run()
    _btn(at, "Continue without signing in").click().run()
    assert at.session_state["stage"] == "options"
    assert _btn(at, "Analyse").disabled  # nothing loaded yet


def test_oauth_configured_landing_shows_linkedin_link_only_after_consent(monkeypatch):
    monkeypatch.setenv("LINKEDIN_CLIENT_ID", "cid")
    monkeypatch.setenv("LINKEDIN_CLIENT_SECRET", "sec")
    monkeypatch.setenv("LINKEDIN_REDIRECT_URI", "https://app.example/")
    at = _new()
    assert _btn(at, "Sign in with LinkedIn").disabled
    at.checkbox(key="consent_privacy").check().run()
    html = " ".join(m.value for m in at.markdown)
    assert "linkedin.com/oauth/v2/authorization" in html and "state=" in html and 'target="_top"' in html
    assert "scope=openid+profile+email" in html and "sec" not in html.replace("scope", "").replace("secure", "")


def test_full_demo_flow_has_expected_tabs():
    at = _to_dashboard(_new(demo=True))
    assert {"Overview", "Messages", "Referrals", "Discover", "Reports"} <= {t.label for t in at.tabs}


def test_page2_has_duration_and_prompt_and_empty_prompt_means_everything():
    at = _new(demo=True)
    _btn(at, "Load demo data").click().run()
    assert at.selectbox(key="period_kind") is not None and at.text_area(key="instruction") is not None
    _btn(at, "Analyse").click().run()
    cfg = at.session_state["report_config"]
    assert cfg.analyse_all is True and cfg.instruction == ""
    assert {"inbox", "network", "content"} <= set(at.session_state["reports"][0].results)


def test_prompt_focuses_the_report():
    at = _new(demo=True)
    _btn(at, "Load demo data").click().run()
    at.text_area(key="instruction").input("which conversations did I forget to reply to?").run()
    _btn(at, "Analyse").click().run()
    res = at.session_state["reports"][0].results
    assert "inbox" in res and "network" not in res and at.session_state["report_config"].analyse_all is False


def test_followup_creates_new_version():
    at = _to_dashboard(_new(demo=True))
    at.text_area(key="followup_1").input('how many mentions of "cloud"?').run()
    _btn(at, "Discover").click().run()
    assert len(at.session_state["reports"]) == 2 and not at.exception


def test_delete_my_data_resets_session():
    at = _new(demo=True)
    _btn(at, "Load demo data").click().run()
    _btn(at, "Delete my data now").click().run()
    assert "ds_demo" not in at.session_state and at.session_state["stage"] == "landing"


def test_invalid_custom_period_blocks_analysis():
    at = _new(demo=True)
    _btn(at, "Load demo data").click().run()
    at.selectbox(key="period_kind").select("custom").run()
    at.date_input(key="cust_from").set_value(date(2026, 6, 1))
    at.date_input(key="cust_to").set_value(date(2026, 1, 1)).run()
    assert at.error and _btn(at, "Analyse").disabled


def test_oauth_error_callback_shows_message_and_no_state_leak():
    at = AppTest.from_file(APP, default_timeout=60)
    at.query_params["state"] = "forged"
    at.query_params["code"] = "abc"
    at.run()
    assert any("state check" in e.value.lower() or "invalid" in e.value.lower() for e in at.error)
    assert "code" not in at.query_params and "state" not in at.query_params
    assert at.session_state["stage"] == "landing"


def test_local_mode_landing_shows_login_button_not_oauth(monkeypatch):
    monkeypatch.setenv("LINKEDIN_RECAP_LOCAL", "1")
    at = _new()
    assert _btn(at, "Login on LinkedIn").disabled  # needs consent first
    at.checkbox(key="consent_privacy").check().run()
    assert not _btn(at, "Login on LinkedIn").disabled
    assert not any("Sign in with LinkedIn" in b.label for b in at.button)
    assert any("Forget my LinkedIn login" in b.label for b in at.sidebar.button)


def test_pdf_is_ready_on_the_dashboard():
    at = _to_dashboard(_new(demo=True))
    cache = at.session_state["_artifacts"]
    assert any(k[0] == "pdf" and v.startswith(b"%PDF") for k, v in cache.items())
