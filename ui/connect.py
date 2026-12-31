"""Guided 'Connect your data' screen: why a ZIP, how to get it, upload, and what it unlocks."""
from __future__ import annotations

from datetime import date
from html import escape

import streamlit as st

from auth.linkedin_oauth import STATE_STORE, OAuthError, build_authorization_url
from config.settings import Settings
from connectors.demo_data import build_demo_dataset
from connectors.linkedin_export import ExportError, parse_export
from ui.components import card, pill
from ui.onboarding import active_dataset
from utils.validators import ValidationError, validate_upload_size

EXPORT_PAGE = "https://www.linkedin.com/mypreferences/d/download-my-data"

# What each part of the report needs from the export.
UNLOCKS = [
    ("Messages, inbox & referrals", ("messages",), "messages.csv"),
    ("Posts & engagement", ("posts", "comments", "reactions"), "Shares.csv, Comments.csv, Reactions.csv"),
    ("Network growth", ("connections", "invitations"), "Connections.csv, Invitations.csv"),
    ("Career & certifications", ("positions", "certifications", "education"), "Positions.csv, Certifications.csv"),
    ("Learning", ("learning",), "Learning.csv"),
    ("Skills & endorsements", ("skills", "endorsements"), "Skills.csv, Endorsement_Received_Info.csv"),
]


def _unlock_panel(ds) -> None:
    st.markdown("##### What your data unlocks")
    cols = st.columns(3)
    for i, (label, tables, files) in enumerate(UNLOCKS):
        ok = any(ds.has(t) for t in tables)
        mark = "\u2705" if ok else "\u2B1C"
        hint = "" if ok else f" - add {files}"
        cols[i % 3].markdown(f"{mark} **{label}**<br><span style='color:#8FA3BF;font-size:.8rem'>{escape(hint)}</span>",
                             unsafe_allow_html=True)
    if not ds.is_demo and not ds.has("messages"):
        st.caption("Tip: messages.csv is what powers the inbox, referral and 'things you might have missed' sections.")


def _why_zip() -> None:
    with st.container(border=True):
        st.markdown("#### Why do I need a ZIP file?")
        st.markdown(
            "LinkedIn does **not** allow any app to read your messages, posts or analytics through its API. "
            "The only official way to get them is **your own data archive**, a ZIP that LinkedIn prepares for you on request. "
            "You download it yourself and drop it here. It is read in memory for this session only, "
            "with no scraping and no password.")


def _tab_upload(settings: Settings) -> None:
    c = st.columns(3)
    steps = [("1. Request", "On LinkedIn: Settings & Privacy -> Data privacy -> Get a copy of your data."),
             ("2. Pick data", "Choose 'Want something in particular?' and tick Messages, Connections, Posts, Comments, "
                              "Reactions, Positions, Certifications, Skills, Learning, Invitations."),
             ("3. Upload", "LinkedIn emails a link in ~10 minutes to 24 hours. Download the ZIP and upload it below.")]
    for col, (t, b) in zip(c, steps):
        col.markdown(card(t, b), unsafe_allow_html=True)
    st.write("")
    st.link_button("Open LinkedIn's data export page", EXPORT_PAGE)
    st.caption("Already have the ZIP? Skip straight to the upload box. You can also upload individual CSVs "
               "(for example just messages.csv and Connections.csv).")

    files = st.file_uploader("Drop your LinkedIn data ZIP (or CSV files) here", type=["zip", "csv"],
                             accept_multiple_files=True, key="export_files")
    with st.expander("My name doesn't match my messages (optional)"):
        owner = st.text_input("Your name exactly as it appears in LinkedIn messages", key="owner_name_input", max_chars=120,
                              help="Normally detected automatically. Only needed if sent/received counts look swapped.")
    if st.button("Read my data", disabled=not files, type="primary", key="read_export"):
        try:
            payload = []
            for f in files:
                data = f.getvalue()
                validate_upload_size(len(data), settings.max_upload_mb)
                payload.append((f.name, data))
            with st.spinner("Reading your archive..."):
                ds, rep = parse_export(payload, owner_name=owner, max_total_mb=settings.max_zip_uncompressed_mb)
            st.session_state["ds_export"] = ds
            st.session_state.pop("ds_demo", None)
            st.session_state["parse_report"] = rep
            st.session_state.pop("_ds_cache", None)
        except (ExportError, ValidationError) as exc:
            st.error(str(exc))
    rep = st.session_state.get("parse_report")
    if rep and st.session_state.get("ds_export") is not None:
        st.success("Archive read: " + ", ".join(f"{t} ({n:,})" for t, n in rep.recognised.items()))
        if rep.ignored:
            st.caption(f"Skipped {len(rep.ignored)} file(s) this app doesn't use.")
        for w in rep.warnings:
            st.caption(f"Note: {w}")


def _tab_demo() -> None:
    st.markdown("No archive yet? Explore the full experience with **synthetic, fictional data** (a made-up person).")
    if st.button("Load demo data", key="load_demo"):
        st.session_state["ds_demo"] = build_demo_dataset(date.today())
        st.session_state.pop("ds_export", None)
        st.session_state.pop("_ds_cache", None)
    if st.session_state.get("ds_demo") is not None:
        st.success("Demo data loaded. Press Continue below.")


def _tab_signin(settings: Settings) -> None:
    from auth.linkedin_oauth import API_LIMITATIONS

    st.markdown(API_LIMITATIONS)
    if st.button("Sign in with LinkedIn", key="oauth_prepare"):
        try:
            st.session_state["oauth_url"] = build_authorization_url(settings, STATE_STORE.create())
        except OAuthError as exc:
            st.error(str(exc))
    url = st.session_state.get("oauth_url")
    if url:
        st.markdown(f'<a class="lw-btn" href="{escape(url)}" target="_self">Continue to LinkedIn &rarr;</a>',
                    unsafe_allow_html=True)
        st.caption("You will leave this page and return here. Then upload your archive to add messages and posts.")
    api = st.session_state.get("ds_api")
    if api is not None:
        st.success(f"Signed in as {api.display_name}.")


def render_connect(settings: Settings) -> None:
    st.markdown("## Connect your data")
    st.caption("Nothing is stored beyond this browser session.")
    _why_zip()

    labels = ["Upload my LinkedIn data", "Try the demo"]
    if settings.oauth_configured:  # don't show a dead tab on deployments without LinkedIn credentials
        labels.append("Sign in with LinkedIn")
    tabs = st.tabs(labels)
    with tabs[0]:
        _tab_upload(settings)
    with tabs[1]:
        _tab_demo()
    if settings.oauth_configured:
        with tabs[2]:
            _tab_signin(settings)

    ds = active_dataset()
    st.divider()
    if ds is not None:
        st.markdown("**Loaded:** " + " ".join(pill(s, True) for s in ds.sources), unsafe_allow_html=True)
        _unlock_panel(ds)
    else:
        st.markdown("**Loaded:** nothing yet")
    cols = st.columns([1, 1, 4])
    if cols[0].button("Continue", type="primary", disabled=ds is None):
        st.session_state["stage"] = "options"
        st.rerun()
    if cols[1].button("Back"):
        st.session_state["stage"] = "landing"
        st.rerun()
