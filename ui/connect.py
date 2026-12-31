"""Optional archive upload panel (used inside the options screen) and the 'what it unlocks' panel."""
from __future__ import annotations

from html import escape

import streamlit as st

from config.settings import Settings
from connectors.linkedin_export import ExportError, parse_export
from ui.components import card
from utils.validators import ValidationError, validate_upload_size

EXPORT_PAGE = "https://www.linkedin.com/mypreferences/d/download-my-data"

# What each part of the report needs from the archive.
UNLOCKS = [
    ("Messages, inbox & referrals", ("messages",), "messages.csv"),
    ("Posts & engagement", ("posts", "comments", "reactions"), "Shares.csv, Comments.csv, Reactions.csv"),
    ("Network growth", ("connections", "invitations"), "Connections.csv, Invitations.csv"),
    ("Career & certifications", ("positions", "certifications", "education"), "Positions.csv, Certifications.csv"),
    ("Learning", ("learning",), "Learning.csv"),
    ("Skills & endorsements", ("skills", "endorsements"), "Skills.csv, Endorsement_Received_Info.csv"),
]


def unlock_panel(ds) -> None:
    cols = st.columns(3)
    for i, (label, tables, files) in enumerate(UNLOCKS):
        ok = any(ds.has(t) for t in tables)
        hint = "" if ok else f"add {files}"
        cols[i % 3].markdown(
            f"{'\u2705' if ok else '\u2B1C'} **{label}**<br><span style='color:#8FA3BF;font-size:.8rem'>{escape(hint)}</span>",
            unsafe_allow_html=True)


def render_archive_uploader(settings: Settings) -> None:
    st.markdown(
        "LinkedIn does **not** let any app read your messages, posts or analytics through its API, so those parts of "
        "your recap come from **your own data archive** (a ZIP LinkedIn prepares for you). It is read in memory for this "
        "session only - no scraping, no password.")
    c = st.columns(3)
    steps = [("1. Request", "LinkedIn: Settings & Privacy -> Data privacy -> Get a copy of your data."),
             ("2. Pick data", "'Want something in particular?' - tick Messages, Connections, Posts, Comments, Reactions, "
                              "Positions, Certifications, Skills, Learning, Invitations."),
             ("3. Upload", "LinkedIn emails a link in ~10 min to 24 h. Download the ZIP and drop it below.")]
    for col, (t, b) in zip(c, steps):
        col.markdown(card(t, b), unsafe_allow_html=True)
    st.write("")
    st.link_button("Open LinkedIn's data export page", EXPORT_PAGE)

    files = st.file_uploader("Your LinkedIn data ZIP (or CSV files such as messages.csv)", type=["zip", "csv"],
                             accept_multiple_files=True, key="export_files")
    owner = st.text_input("Your name exactly as in LinkedIn messages (optional - detected automatically)",
                          key="owner_name_input", max_chars=120)
    if st.button("Read my data", disabled=not files, key="read_export"):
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
        for w in rep.warnings:
            st.caption(f"Note: {w}")
