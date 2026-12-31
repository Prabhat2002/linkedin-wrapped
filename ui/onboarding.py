"""Page 2: duration + 'what do you want to see?' prompt."""
from __future__ import annotations

from datetime import date

import streamlit as st

from analysis.report_orchestrator import ReportConfig
from config.settings import Settings
from connectors.data_normalizer import Dataset
from ui.components import demo_banner
from ui.local_login import LocalReadError, messages_dataset, run_reader
from ui.session import active_dataset
from utils.helpers import first_name
from utils.privacy import AI_FACTS_CONSENT, AI_SNIPPET_CONSENT
from utils.validators import PERIOD_KINDS, PERIOD_LABELS, ValidationError, clean_instruction, resolve_period

PLACEHOLDER = (
    "Examples:\n- How many people asked me for referrals and which are still pending?\n"
    "- Which conversations did I forget to reply to?\n- Mentions of \"AI\" and \"cloud\" in my posts and messages\n"
    "- How did my network grow this year?\n\nLeave this empty to see everything.")


def _data_years(ds: Dataset | None) -> list[int]:
    this = date.today().year
    years: set[int] = set()
    if ds is not None:
        for t in ("messages", "posts", "connections", "comments", "reactions"):
            df = getattr(ds, t)
            col = "connected_on" if t == "connections" else "date"
            if not df.empty:
                years |= set(df[col].dropna().dt.year.astype(int))
    return sorted({y for y in years if 2003 <= y <= this} | {this}, reverse=True)


def _has_any_data(ds: Dataset | None) -> bool:
    return ds is not None and (bool(ds.profile) or bool(ds.summary()))


def render_options(settings: Settings) -> None:
    api = st.session_state.get("ds_api")
    name = first_name(api.display_name) if api is not None else ""
    title = f"## Welcome{', ' + name if name else ''}! What should your recap cover?"
    if api is not None and api.photo_bytes:
        head = st.columns([1, 8])
        head[0].image(api.photo_bytes, width=72)
        head[1].markdown(title)
    else:
        st.markdown(title)

    # ---- 1. duration (top)
    c1, c2 = st.columns([2, 3])
    kind = c1.selectbox("Duration", PERIOD_KINDS, format_func=PERIOD_LABELS.get, key="period_kind")
    year, cs, ce = None, None, None
    if kind == "calendar_year":
        year = c2.selectbox("Year", _data_years(active_dataset()), key="period_year")
    elif kind == "custom":
        a, b = c2.columns(2)
        cs = a.date_input("From", value=date(date.today().year, 1, 1), min_value=date(2003, 1, 1), key="cust_from")
        ce = b.date_input("To", value=date.today(), min_value=date(2003, 1, 1), key="cust_to")
    period = None
    try:
        period = resolve_period(kind, year=year, custom_start=cs, custom_end=ce)
    except ValidationError as exc:
        st.error(str(exc))

    # ---- 2. prompt
    instruction = st.text_area("What do you want to see in your recap?", height=170, max_chars=4000,
                               key="instruction", placeholder=PLACEHOLDER)
    st.caption("Empty = everything. Tip: put words in quotes to count how often they appear.")

    ds = active_dataset()
    if ds is not None and ds.is_demo:
        demo_banner()

    with st.expander("AI & sharing options"):
        llm_ok = settings.llm_configured
        use_ai = st.checkbox("Let AI write my story (Groq)", value=False, key="use_ai", disabled=not llm_ok,
                             help="Numbers are always computed in code; AI only phrases them and is fact-checked.")
        if not llm_ok:
            st.caption("AI isn't configured here, so a rule-based summary is used.")
        facts_consent = snippet_consent = False
        if use_ai:
            facts_consent = st.checkbox(AI_FACTS_CONSENT, key="ai_facts_consent")
            snippet_consent = st.checkbox(AI_SNIPPET_CONSENT, key="ai_snippet_consent")
        include_names = st.checkbox("Show contact names in the PDF / infographic (off = initials only)", value=False,
                                    key="include_names")

    can_run = period is not None and _has_any_data(ds) and (not use_ai or facts_consent)
    if not _has_any_data(ds):
        st.info("Log in with LinkedIn on page 1 to continue.")
    if use_ai and not facts_consent:
        st.info("Tick the first AI consent box to use AI, or untick 'Let AI write my story'.")

    b1, b2, _ = st.columns([1.4, 1, 4])
    if b1.button("Analyse", type="primary", disabled=not can_run):
        if settings.local_mode and st.session_state.get("local_ready"):
            since = period.start
            have = st.session_state.get("local_since", "none")
            stale = have == "none" or (have is not None and (since is None or since < have))
            if stale:
                with st.status("Reading your LinkedIn messages (read-only)...", expanded=True) as status:
                    try:
                        owner = (st.session_state.get("ds_api").display_name if st.session_state.get("ds_api") else "")
                        result = run_reader(settings, login_only=False, since=since, on_progress=lambda m: status.write(m))
                        st.session_state["ds_local"] = messages_dataset(result, owner)
                        st.session_state["local_since"] = since
                        st.session_state.pop("_ds_cache", None)
                        status.update(label="Messages read", state="complete")
                    except LocalReadError as exc:
                        status.update(label="Could not read messages", state="error")
                        st.error(str(exc))
                        return
            ds = active_dataset()
        text = clean_instruction(instruction)
        st.session_state["report_config"] = ReportConfig(
            period=period, instruction=text, analyse_all=not text, categories=[],
            use_ai=bool(use_ai and facts_consent), ai_snippets=bool(use_ai and facts_consent and snippet_consent),
            include_names=include_names)
        st.session_state["reports"] = []
        st.session_state["stage"] = "analyse"
        st.rerun()
    if b2.button("Back"):
        st.session_state["stage"] = "landing"
        st.rerun()
