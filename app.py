"""LinkedIn Recap - Your professional year, uncovered.

Entry point:  streamlit run app.py
"""
from __future__ import annotations

import streamlit as st

from auth.linkedin_oauth import OAuthError, handle_callback
from config.settings import APP_NAME, TAGLINE, get_settings
from connectors.linkedin_api import fetch_photo, profile_to_dataset
from ui.components import inject_css
from ui.dashboard import create_report, render_dashboard
from ui.landing import render_landing
from ui.onboarding import render_options
from ui.session import active_dataset
from ui.local_login import forget_login
from utils.privacy import PRIVACY_NOTICE, delete_session_data, get_logger

log = get_logger()

st.set_page_config(page_title=f"{APP_NAME} - {TAGLINE}", page_icon="\U0001F4BC", layout="wide",
                   initial_sidebar_state="collapsed")
inject_css()
settings = get_settings()
ss = st.session_state
ss.setdefault("stage", "landing")


def handle_oauth_return() -> None:
    """LinkedIn redirects back with ?code=...&state=... (or ?error=...)."""
    qp = st.query_params
    if "state" not in qp and "error" not in qp:
        return
    params = {k: qp.get(k) for k in ("code", "state", "error")}
    st.query_params.clear()  # never leave code/state in the URL or history
    try:
        profile = handle_callback({k: v for k, v in params.items() if v}, settings)
    except OAuthError as exc:
        ss["stage"] = "landing"
        ss["flash_error"] = str(exc)
        return
    ds = profile_to_dataset(profile)
    ds.photo_bytes = fetch_photo(profile.picture_url)
    ss["ds_api"] = ds
    ss.pop("ds_demo", None)
    ss.pop("_ds_cache", None)
    ss["stage"] = "options"  # page 2: duration + what to see


def sidebar() -> None:
    with st.sidebar:
        st.markdown(f"### {APP_NAME}")
        st.caption(TAGLINE)
        ds = active_dataset()
        if ds is not None:
            st.markdown("**Data loaded**")
            for s in ds.sources:
                st.caption(f"- {s}")
        st.caption("AI: " + ("configured (opt-in per report)" if settings.llm_configured else "not configured - rule-based summaries"))
        with st.expander("Privacy notice"):
            st.markdown(PRIVACY_NOTICE)
        if st.button("Delete my data now", help="Clears everything this app holds for your session."):
            delete_session_data(ss)
            st.rerun()
        if settings.local_mode and st.button("Forget my LinkedIn login on this computer"):
            forget_login(settings)
            delete_session_data(ss)
            st.rerun()
        if ss.get("stage") not in ("landing",):
            if st.button("Start over"):
                delete_session_data(ss)
                st.rerun()


handle_oauth_return()
sidebar()

if ss.get("flash_error"):
    st.error(ss.pop("flash_error"))

stage = ss["stage"]
if stage == "landing":
    render_landing(settings)
elif stage == "options":
    render_options(settings)
elif stage == "analyse":
    ds = active_dataset()
    if ds is None or "report_config" not in ss:
        ss["stage"] = "landing"
        st.rerun()
    with st.spinner("Analysing your data..."):
        report = create_report(ds, ss["report_config"], settings, version=1)
    ss["reports"] = [report]
    ss["active_report"] = 0
    ss["stage"] = "dashboard"
    st.rerun()
elif stage == "dashboard":
    ds = active_dataset()
    if ds is None or not ss.get("reports"):
        ss["stage"] = "landing"
        st.rerun()
    render_dashboard(ds, settings)
else:
    ss["stage"] = "landing"
    st.rerun()
