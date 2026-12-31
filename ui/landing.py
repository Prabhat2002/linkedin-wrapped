"""Landing screen: pitch, honest capability statement, consent."""
from __future__ import annotations

import streamlit as st

from config.settings import APP_NAME, TAGLINE
from ui.components import card, inject_css
from utils.privacy import PRIVACY_NOTICE


def render_landing() -> None:
    st.markdown(
        f"""<div class="lw-hero"><div class="lw-eyebrow">{APP_NAME.upper()}</div>
        <div class="lw-title">{TAGLINE}</div>
        <div class="lw-sub">Turn your LinkedIn data into a private, evidence-backed recap: messages, posts, network,
        referrals, career moves - plus the follow-ups you might have missed.</div></div>""",
        unsafe_allow_html=True)

    cols = st.columns(4)
    items = [
        ("Your data, your export", "Upload LinkedIn's official 'Get a copy of your data' archive. No scraping, no passwords."),
        ("Numbers you can trust", "Every figure is computed in code. AI only phrases the story - and is fact-checked."),
        ("Things you missed", "Conversations waiting on you and follow-ups you promised, surfaced from your own inbox."),
        ("Shareable results", "A multi-page PDF and a portrait infographic. Contact names are hidden by default."),
    ]
    for c, (t, b) in zip(cols, items):
        c.markdown(card(t, b), unsafe_allow_html=True)

    st.write("")
    with st.expander("What LinkedIn's official sign-in can and cannot do", expanded=False):
        from auth.linkedin_oauth import API_LIMITATIONS
        st.markdown(API_LIMITATIONS)
    with st.expander("Privacy notice", expanded=False):
        st.markdown(PRIVACY_NOTICE)

    st.subheader("Before we start")
    ok = st.checkbox(
        "I will only analyse **my own** LinkedIn data, and I have read the privacy notice above. "
        "I understand this is an unofficial tool.", key="consent_privacy")
    if st.button("Get started", type="primary", disabled=not ok):
        st.session_state["stage"] = "connect"
        st.rerun()
    st.caption("No account needed. You can try the clearly-labelled demo with fictional data on the next screen.")
