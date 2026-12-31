"""Page 1: sign in with LinkedIn."""
from __future__ import annotations

import time
from html import escape

import streamlit as st

from auth.linkedin_oauth import STATE_STORE, OAuthError, build_authorization_url
from config.settings import APP_NAME, TAGLINE, Settings
from connectors.demo_data import build_demo_dataset
from ui.components import card
from ui.local_login import LocalReadError, identity_dataset, run_reader
from utils.privacy import PRIVACY_NOTICE

URL_MAX_AGE = 480  # seconds; OAuth state lives 10 min server-side


def _auth_url(settings: Settings) -> str | None:
    """Create (and reuse) the LinkedIn authorisation URL; one state per session, refreshed when stale."""
    url, ts = st.session_state.get("oauth_url"), st.session_state.get("oauth_url_ts", 0)
    if url and time.time() - ts < URL_MAX_AGE:
        return url
    try:
        url = build_authorization_url(settings, STATE_STORE.create())
    except OAuthError as exc:
        st.error(str(exc))
        return None
    st.session_state["oauth_url"], st.session_state["oauth_url_ts"] = url, time.time()
    return url


def render_landing(settings: Settings) -> None:
    st.markdown(
        f"""<div class="lw-hero"><div class="lw-eyebrow">{APP_NAME.upper()}</div>
        <div class="lw-title">{TAGLINE}</div>
        <div class="lw-sub">Log in to LinkedIn, tell us what you want to see, and get a private, evidence-backed recap
        with a PDF and a shareable infographic.</div></div>""", unsafe_allow_html=True)

    cols = st.columns(3)
    for c, (t, b) in zip(cols, [
            ("Ask in your own words", "Type what you want to see, or leave it empty for the full picture."),
            ("Numbers you can trust", "Every figure is computed in code. AI only phrases the story and is fact-checked."),
            ("Private by design", "You log in yourself in your own Chrome. Messages are read-only and stay on your computer. "
                                  "Names are hidden in shared reports.")]):
        c.markdown(card(t, b), unsafe_allow_html=True)
    st.write("")

    with st.expander("What LinkedIn sign-in shares, and privacy notice"):
        from auth.linkedin_oauth import API_LIMITATIONS
        st.markdown(API_LIMITATIONS)
        st.markdown(PRIVACY_NOTICE)

    ok = st.checkbox("I will only analyse **my own** LinkedIn data and have read the privacy notice. "
                     "I understand this is an unofficial tool.", key="consent_privacy")
    if settings.local_mode:
        if st.button("Login on LinkedIn", type="primary", disabled=not ok, key="local_login"):
            with st.status("Opening Chrome - please log in to LinkedIn there...", expanded=True) as status:
                try:
                    result = run_reader(settings, login_only=True, on_progress=lambda m: status.write(m))
                except LocalReadError as exc:
                    status.update(label="Login failed", state="error")
                    st.error(str(exc))
                else:
                    st.session_state["ds_api"] = identity_dataset(result.get("identity", {}))
                    st.session_state.pop("_ds_cache", None)
                    st.session_state["local_ready"] = True
                    status.update(label="Logged in", state="complete")
                    st.session_state["stage"] = "options"
                    st.rerun()
        st.caption("A Chrome window opens on this computer. You log in there yourself - your password never reaches this "
                   "app. Messages are only read (never sent or changed) and stay on this computer.")
    elif settings.oauth_configured:
        if ok:
            url = _auth_url(settings)
            if url:  # target=_top so the redirect leaves any embedding frame
                st.markdown(f'<a class="lw-btn" href="{escape(url)}" target="_top">Sign in with LinkedIn &rarr;</a>',
                            unsafe_allow_html=True)
        else:
            st.button("Sign in with LinkedIn", disabled=True)
        st.caption("You'll be sent to LinkedIn's own page. We never see your password and only receive your name and photo.")
    else:
        st.warning("LinkedIn login opens a Chrome window, so it only works when this app runs **on your own computer**. "
                   "This hosted copy cannot log in to LinkedIn for you.")
        st.markdown("**Run it on your computer (Windows, needs Python 3.12 + Chrome):**")
        st.code("git clone https://github.com/Prabhat2002/linkedin-wrapped\ncd linkedin-wrapped\n.\\run_local.ps1",
                language="powershell")
        st.caption("Or double-click **Start LinkedIn Recap.bat** inside the cloned folder. Your browser opens at "
                   "http://localhost:8501 - there you click **Login on LinkedIn**, pick a duration and press **Analyse**.")

    # Developer shortcut (not advertised): ?demo=1 loads clearly-labelled synthetic data.
    if st.query_params.get("demo") == "1" and st.button("Load demo data (synthetic)", key="load_demo"):
        from datetime import date
        st.session_state["ds_demo"] = build_demo_dataset(date.today())
        st.session_state["stage"] = "options"
        st.rerun()
