"""Connect-your-data screen and the analysis options (onboarding) screen."""
from __future__ import annotations

from datetime import date

import streamlit as st

from analysis.report_orchestrator import CATEGORY_MODULES, ReportConfig
from config.settings import Settings
from connectors.data_normalizer import Dataset, combine_datasets
from ui.components import demo_banner
from utils.helpers import first_name
from utils.privacy import AI_FACTS_CONSENT, AI_SNIPPET_CONSENT
from utils.validators import (PERIOD_KINDS, PERIOD_LABELS, ValidationError, clean_instruction, resolve_period,
                              validate_manual_stat, validate_upload_size)

EXPORT_HOWTO = (
    "LinkedIn -> **Settings & Privacy -> Data privacy -> Get a copy of your data** -> choose "
    "*Want something in particular?* and tick Connections, Messages, Posts (Shares), Comments, Reactions, Positions, "
    "Skills, Certifications, Learning, Invitations -> **Request archive**. LinkedIn emails you a ZIP, usually within minutes "
    "to ~24 hours. Impressions/analytics are **not** part of the export."
)


def active_dataset() -> Dataset | None:
    parts = [st.session_state.get(k) for k in ("ds_api", "ds_export", "ds_demo")]
    parts = [p for p in parts if p is not None]
    if not parts:
        return None
    key = tuple(id(p) for p in parts)
    cached = st.session_state.get("_ds_cache")
    if cached and cached[0] == key:
        return cached[1]
    ds = combine_datasets(*parts) if len(parts) > 1 else parts[0]
    st.session_state["_ds_cache"] = (key, ds)
    return ds


# ----------------------------------------------------------------------------- options
def _data_years(ds: Dataset) -> list[int]:
    years = set()
    for t in ("messages", "posts", "connections", "comments", "reactions"):
        df = getattr(ds, t)
        col = "connected_on" if t == "connections" else "date"
        if not df.empty:
            years |= set(df[col].dropna().dt.year.astype(int))
    this = date.today().year
    return sorted({y for y in years if 2003 <= y <= this} | {this}, reverse=True)


def render_options(settings: Settings) -> None:
    ds = active_dataset()
    if ds is None:
        st.session_state["stage"] = "connect"
        st.rerun()
        return
    if ds.is_demo:
        demo_banner()
    name = first_name(ds.display_name)
    st.markdown(f"## Welcome{', ' + name if name else ''}! Let's uncover your professional journey")
    st.caption("Tell us what to look at. Everything is optional - the defaults analyse your calendar year.")

    st.markdown("#### 1. Period")
    kind = st.selectbox("Time period", PERIOD_KINDS, format_func=PERIOD_LABELS.get, key="period_kind")
    year, cs, ce = None, None, None
    if kind == "calendar_year":
        year = st.selectbox("Year", _data_years(ds), key="period_year")
    elif kind == "custom":
        c1, c2 = st.columns(2)
        cs = c1.date_input("From", value=date(date.today().year, 1, 1), min_value=date(2003, 1, 1), key="cust_from")
        ce = c2.date_input("To", value=date.today(), min_value=date(2003, 1, 1), key="cust_to")
    period, period_error = None, None
    try:
        period = resolve_period(kind, year=year, custom_start=cs, custom_end=ce)
    except ValidationError as exc:
        period_error = str(exc)
        st.error(period_error)

    st.markdown("#### 2. What would you like to know?")
    instruction = st.text_area(
        "Tell us in your own words (optional)", height=180, max_chars=4000, key="instruction",
        placeholder="Examples:\n- How many people asked me for referrals and which ones are still pending?\n"
                    "- Which conversations did I forget to reply to?\n- Mentions of \"AI\" and \"cloud\" in my posts and messages\n"
                    "- How did my network grow after I changed jobs?\n\nTip: put words in quotes to count how often they appear.")
    analyse_all = st.checkbox("Analyse Everything", value=True, key="analyse_all")
    categories = st.multiselect("...or focus on specific categories", list(CATEGORY_MODULES), key="categories",
                                disabled=analyse_all)

    with st.expander("3. Add numbers LinkedIn doesn't export (optional)"):
        st.caption("These are shown as 'manually entered, not verified'. Leave blank to skip.")
        fields = {"followers": "Followers", "profile_views": "Profile views (last 90 days)",
                  "post_impressions": "Post impressions (total)", "search_appearances": "Search appearances",
                  "connections_count": "Connections shown on LinkedIn"}
        cols = st.columns(3)
        manual_inputs = {k: cols[i % 3].text_input(label, key=f"man_{k}", max_chars=14)
                         for i, (k, label) in enumerate(fields.items())}
        photo = st.file_uploader("Profile photo for the report (optional, PNG/JPG)", type=["png", "jpg", "jpeg"], key="photo_up")

    st.markdown("#### 4. AI & sharing")
    llm_ok = settings.llm_configured
    use_ai = st.toggle("Use AI to write the story (Groq)", value=False, key="use_ai", disabled=not llm_ok,
                       help="Numbers are always computed in code. AI only phrases the narrative from those facts.")
    if not llm_ok:
        st.caption("AI is not configured on this deployment (no GROQ_API_KEY). A rule-based summary is used instead.")
    facts_consent = snippet_consent = False
    if use_ai:
        facts_consent = st.checkbox(AI_FACTS_CONSENT, key="ai_facts_consent")
        snippet_consent = st.checkbox(AI_SNIPPET_CONSENT, key="ai_snippet_consent")
    include_names = st.checkbox("Show contact names in the PDF / infographic (off = initials only)", value=False,
                                key="include_names")

    ready = period is not None and (not use_ai or facts_consent)
    if use_ai and not facts_consent:
        st.info("Tick the first AI consent box to use AI, or switch AI off.")
    c1, c2, _ = st.columns([1.3, 1, 4])
    if c1.button("Analyse Everything" if analyse_all else "Analyse", type="primary", disabled=not ready):
        try:
            for k in fields:
                v = validate_manual_stat(manual_inputs[k])
                if v is not None:
                    ds.manual_stats[k] = v
                else:
                    ds.manual_stats.pop(k, None)
            if photo is not None:
                validate_upload_size(photo.size, 5)
                ds.photo_bytes = photo.getvalue()
        except ValidationError as exc:
            st.error(str(exc))
            return
        st.session_state["report_config"] = ReportConfig(
            period=period, instruction=clean_instruction(instruction), analyse_all=analyse_all,
            categories=[] if analyse_all else categories, use_ai=bool(use_ai and facts_consent),
            ai_snippets=bool(use_ai and facts_consent and snippet_consent), include_names=include_names)
        st.session_state["reports"] = []
        st.session_state["stage"] = "analyse"
        st.rerun()
    if c2.button("Back"):
        st.session_state["stage"] = "connect"
        st.rerun()
