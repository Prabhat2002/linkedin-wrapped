"""The results dashboard: tabs, charts, discovery, follow-up questions and downloads."""
from __future__ import annotations

from dataclasses import replace
from html import escape

import pandas as pd
import streamlit as st

from analysis.discovery_engine import KIND_LABELS
from analysis.llm_client import LLMClient
from analysis.report_orchestrator import Report, ReportConfig, build_report
from config.settings import Settings
from connectors.data_normalizer import Dataset
from reports.infographic_generator import STYLE_NAMES, render_infographic
from reports.pdf_generator import generate_pdf
from ui.components import demo_banner, kpi_row, not_accessible
from utils import charts
from utils.helpers import fmt_int
from utils.privacy import mask_name


def create_report(ds: Dataset, cfg: ReportConfig, settings: Settings, version: int) -> Report:
    llm = LLMClient.from_settings(settings) if cfg.use_ai else None
    return build_report(ds, cfg, llm=llm, version=version)


def ensure_pdf(r: Report, ds: Dataset) -> bytes | None:
    """Build the PDF once per report version so the download is one click."""
    cache = st.session_state.setdefault("_artifacts", {})
    key = ("pdf", r.version, r.config.include_names)
    if key not in cache:
        try:
            cache[key] = generate_pdf(r, ds)
        except Exception:  # noqa: BLE001 - a PDF problem must never hide the dashboard
            return None
    return cache[key]


def _plot(fig) -> None:
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def _df(df: pd.DataFrame, **kw) -> None:
    st.dataframe(df, width="stretch", hide_index=True, **kw)


def _name(n: str, show: bool) -> str:
    return n if show else mask_name(n)


# ----------------------------------------------------------------------------- tabs
def _tab_overview(r: Report, show_names: bool) -> None:
    n = r.narrative
    st.markdown(f"### {escape(n.headline)}")
    st.markdown(f'<div class="lw-story">{escape(n.story)}</div>', unsafe_allow_html=True)
    badge = "Written by AI from computed facts (fact-checked)" if n.source == "ai" else "Rule-based summary built directly from your numbers"
    st.caption(badge)
    for note in n.notes:
        st.caption(f"Note: {note}")
    st.write("")
    if r.kpis:
        kpi_row([(label, value, "") for label, value in r.kpis[:8]])
    if n.insights:
        st.markdown("#### Key insights")
        by_id = {f.id: f for f in r.facts}
        for ins in n.insights:
            ev = ", ".join(by_id[e].evidence for e in ins.evidence_ids if e in by_id and by_id[e].evidence)
            st.markdown(f'<div class="lw-insight"><b>{escape(ins.title)}</b><br><span>{escape(ins.text)}</span></div>',
                        unsafe_allow_html=True)
            if ev:
                st.caption(f"Evidence: {ev}")
    unavailable = [x.title for x in r.results.values() if not x.available and x.module != "referral"]
    if unavailable:
        with st.expander("Sections without data"):
            for t in unavailable:
                st.markdown(f"- **{t}**")
            not_accessible()


def _tab_content(r: Report) -> None:
    res = r.results["content"]
    m = res.metrics
    if res.message and not m.get("posts") and not m.get("comments_made"):
        st.info(res.message)
    items = [("Posts", fmt_int(m.get("posts", 0)), ""), ("Comments written", fmt_int(m.get("comments_made", 0)), ""),
             ("Reactions given", fmt_int(m.get("reactions_given", 0)), "")]
    if "impressions_total" in m:
        items.append(("Impressions", fmt_int(m["impressions_total"]), "from your data"))
    elif "avg_post_chars" in m:
        items.append(("Avg post length", f"{m['avg_post_chars']} chars", ""))
    kpi_row(items)
    c1, c2 = st.columns([3, 2])
    if m.get("posts"):
        c1.plotly_chart(charts.bar_by_month(res.tables["posts_by_month"], title="Posts per month"), width="stretch",
                        config={"displayModeBar": False})
        if "categories" in res.tables:
            c2.plotly_chart(charts.donut(res.tables["categories"]["category"], res.tables["categories"]["posts"], "Post topics"),
                            width="stretch", config={"displayModeBar": False})
        if "top_posts" in res.tables:
            st.markdown("##### Top posts by impressions")
            _df(res.tables["top_posts"])
        elif m.get("impressions_note"):
            st.caption(m["impressions_note"])
        if "hashtags" in res.tables and not res.tables["hashtags"].empty:
            st.markdown("##### Hashtags you used")
            _df(res.tables["hashtags"])
    d1, d2 = st.columns(2)
    if "reactions_by_type" in res.tables:
        d1.plotly_chart(charts.donut(res.tables["reactions_by_type"]["type"], res.tables["reactions_by_type"]["count"],
                                     "Reactions you gave"), width="stretch", config={"displayModeBar": False})
    if "comments_by_month" in res.tables and m.get("comments_made"):
        d2.plotly_chart(charts.bar_by_month(res.tables["comments_by_month"], title="Comments per month", color="#F0AB00"),
                        width="stretch", config={"displayModeBar": False})


def _tab_network(r: Report) -> None:
    res = r.results["network"]
    m = res.metrics
    items = []
    if "new_connections" in m:
        items += [("New connections", fmt_int(m["new_connections"]), ""),
                  ("Total in export", fmt_int(m["total_connections_in_export"]), "")]
    if "invitations_sent" in m:
        items += [("Invitations sent", fmt_int(m["invitations_sent"]), ""), ("Received", fmt_int(m["invitations_received"]), "")]
    if "endorsements_received" in m:
        items.append(("Endorsements", fmt_int(m["endorsements_received"]), ""))
    if items:
        kpi_row(items)
    c1, c2 = st.columns(2)
    if "cumulative" in res.tables and len(res.tables["cumulative"]):
        c1.plotly_chart(charts.line_area(res.tables["cumulative"], "connections", "Total connections"), width="stretch",
                        config={"displayModeBar": False})
    if "connections_by_month" in res.tables and m.get("new_connections"):
        c2.plotly_chart(charts.bar_by_month(res.tables["connections_by_month"], title="New connections per month"),
                        width="stretch", config={"displayModeBar": False})
    d1, d2 = st.columns(2)
    if "role_mix" in res.tables:
        d1.plotly_chart(charts.donut(res.tables["role_mix"]["role group"], res.tables["role_mix"]["connections"],
                                     "Who you connected with"), width="stretch", config={"displayModeBar": False})
    if "top_companies" in res.tables:
        d2.plotly_chart(charts.hbar(res.tables["top_companies"], "company", "new connections", "Top companies"),
                        width="stretch", config={"displayModeBar": False})
    if "top_endorsed_skills" in res.tables:
        st.markdown("##### Most endorsed skills")
        _df(res.tables["top_endorsed_skills"])


def _tab_inbox(r: Report, show_names: bool) -> None:
    res = r.results["inbox"]
    m = res.metrics
    if not m.get("messages"):
        st.info(res.message or "No messages in this period.")
        return
    items = [("Messages", fmt_int(m["messages"]), ""), ("Conversations", fmt_int(m["conversations"]), "")]
    if "sent" in m:
        items += [("Sent", fmt_int(m["sent"]), ""), ("Received", fmt_int(m["received"]), "")]
    if "median_reply_hours" in m:
        items += [("Median reply", f"{m['median_reply_hours']:g} h", f"{m['replied_within_24h_pct']}% within 24h")]
    if "awaiting_reply" in m:
        items.append(("Waiting on you", fmt_int(m["awaiting_reply"]), "last message from them"))
    kpi_row(items, per_row=3)
    if m.get("note"):
        st.caption(m["note"])
    c1, c2 = st.columns(2)
    c1.plotly_chart(charts.bar_by_month(res.tables["messages_by_month"], title="Messages per month", color="#0A6ED1"),
                    width="stretch", config={"displayModeBar": False})
    c2.plotly_chart(charts.heatmap(res.tables["heatmap"], "When you message (UTC)"), width="stretch",
                    config={"displayModeBar": False})
    if "top_partners" in res.tables:
        st.markdown("##### Most active conversations")
        tp = res.tables["top_partners"].copy()
        tp["partner"] = tp["partner"].map(lambda n: _name(n, show_names))
        _df(tp)
    aw = res.tables.get("awaiting_reply")
    if aw is not None and not aw.empty:
        st.markdown("##### Conversations where the other person wrote last")
        st.caption("LinkedIn does not export read status, so we cannot tell whether you have seen these - only that you haven't replied.")
        a = aw.drop(columns=["conversation_id"]).copy()
        a["partner"] = a["partner"].map(lambda n: _name(n, show_names))
        _df(a.head(25))


def _tab_referral(r: Report, show_names: bool) -> None:
    res = r.results["referral"]
    m = res.metrics
    if not m.get("asked"):
        st.info(res.message)
        return
    kpi_row([("Asked you", fmt_int(m["asked"]), ""), ("You replied", fmt_int(m["replied"]), ""),
             ("Promised or further", fmt_int(m["promised_or_further"]), "intent"),
             ("Submitted (your words)", fmt_int(m["submitted_or_further"]), ""),
             ("Confirmation in chat", fmt_int(m["confirmed_in_chat"]), "not portal-verified"),
             ("Needs your action", fmt_int(m["needs_action"]), "")], per_row=3)
    st.caption(m["disclaimer"])
    c1, c2 = st.columns(2)
    c1.plotly_chart(charts.funnel(res.tables["funnel"], "Referral funnel"), width="stretch", config={"displayModeBar": False})
    c2.plotly_chart(charts.hbar(res.tables["by_state"], "status", "threads", "Where each request stands"),
                    width="stretch", config={"displayModeBar": False})
    t = res.tables["threads"].drop(columns=["conversation_id", "state"]).copy()
    t["partner"] = t["partner"].map(lambda n: _name(n, show_names))
    st.markdown("##### Every request (check the classification yourself)")
    _df(t)


def _tab_career(r: Report) -> None:
    if r.available("career"):
        c = r.results["career"]
        m = c.metrics
        items = []
        if m.get("current_role"):
            items.append(("Current role", m["current_role"], f"{m.get('current_tenure_years', '')} yrs" if "current_tenure_years" in m else ""))
        for k, lab in (("new_roles_in_period", "New roles"), ("certifications_in_period", "Certifications"),
                       ("skills_total", "Skills listed")):
            if k in m:
                items.append((lab, fmt_int(m[k]), ""))
        if items:
            kpi_row(items, per_row=4)
        if "timeline" in c.tables:
            st.markdown("##### Experience timeline")
            _df(c.tables["timeline"])
        if "certifications" in c.tables:
            st.markdown("##### Certifications earned in this period")
            _df(c.tables["certifications"])
    if r.available("learning"):
        lr = r.results["learning"]
        st.markdown("##### LinkedIn Learning")
        if lr.metrics.get("items"):
            kpi_row([("Items", fmt_int(lr.metrics["items"]), ""), ("Completed", fmt_int(lr.metrics["completed"]), ""),
                     ("Completion", f"{lr.metrics['completion_rate_pct']}%", "")], per_row=3)
            c1, c2 = st.columns(2)
            c1.plotly_chart(charts.donut(lr.tables["by_type"]["type"], lr.tables["by_type"]["items"], "By type"),
                            width="stretch", config={"displayModeBar": False})
            c2.plotly_chart(charts.bar_by_month(lr.tables["by_month"].rename(columns={"items": "count"}), title="Activity per month",
                                                color="#9B8CFF"), width="stretch", config={"displayModeBar": False})
        else:
            st.info(lr.message)


def _tab_custom(r: Report) -> None:
    res = r.results["custom"]
    st.markdown("Where the quoted words from your instruction appear in your own data:")
    _df(res.tables["terms"])
    for k, df in res.tables.items():
        if k.startswith("timeline:"):
            st.plotly_chart(charts.bar_by_month(df, title=f"'{k.split(':', 1)[1]}' over time"), width="stretch",
                            config={"displayModeBar": False})


def _tab_discover(r: Report, ds: Dataset, settings: Settings, show_names: bool) -> None:
    n = r.narrative
    st.markdown("### Discover my professional story")
    st.markdown(f'<div class="lw-story">{escape(n.story)}</div>', unsafe_allow_html=True)
    st.markdown("### Things I might have missed")
    if n.missed_summary:
        st.write(n.missed_summary)
    if not r.missed:
        if ds.has("messages"):
            st.success("Nothing looks pending based on the data available.")
        else:
            not_accessible()
    else:
        st.caption("Based on who wrote last in each conversation. LinkedIn does not include read/unread status.")
        for kind, label in KIND_LABELS.items():
            group = [i for i in r.missed if i.kind == kind]
            if not group:
                continue
            with st.expander(f"{label} ({len(group)})", expanded=kind in ("referral_pending", "unanswered_request")):
                rows = [{"contact": _name(i.partner, show_names), "last message": i.last_date, "days": i.days,
                         "snippet": i.snippet if show_names else "(hidden)"} for i in group[:30]]
                _df(pd.DataFrame(rows))
    st.divider()
    render_followup(r, ds, settings)


def render_followup(r: Report, ds: Dataset, settings: Settings) -> None:
    st.markdown("### Want to discover something more?")
    st.caption("Ask a follow-up. It reuses the data you already loaded and creates a new report version (v"
               f"{len(st.session_state['reports']) + 1}).")
    q = st.text_area("Your question", key=f"followup_{r.version}", height=110, max_chars=2000,
                     placeholder='e.g. "Which recruiters messaged me and did I reply?" or mentions of "SAP" in my posts')
    if st.button("Discover", key=f"followup_btn_{r.version}", disabled=not q.strip(), type="primary"):
        cfg = replace(r.config, instruction=q, analyse_all=False, categories=[])
        with st.spinner("Analysing..."):
            new = create_report(ds, cfg, settings, version=len(st.session_state["reports"]) + 1)
        st.session_state["reports"].append(new)
        st.session_state["active_report"] = len(st.session_state["reports"]) - 1
        st.rerun()


def _tab_reports(r: Report, ds: Dataset) -> None:
    st.markdown("### Download your recap")
    cache = st.session_state.setdefault("_artifacts", {})
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### PDF report")
        st.caption("Multi-page, sections adapt to the data you have. Names are hidden unless you chose to show them.")
        key = ("pdf", r.version, r.config.include_names)
        if st.button("Build PDF", key="build_pdf"):
            with st.spinner("Building PDF..."):
                cache[key] = generate_pdf(r, ds)
        if key in cache:
            st.download_button("Download PDF", cache[key], file_name=f"linkedin_recap_v{r.version}.pdf",
                               mime="application/pdf", width="stretch")
    with c2:
        st.markdown("#### Infographic (PNG)")
        style = st.selectbox("Style", STYLE_NAMES, key="info_style")
        show_name = st.checkbox("Show my name & headline", value=True, key="info_name")
        key = ("png", r.version, style, show_name)
        if st.button("Build infographic", key="build_png"):
            with st.spinner("Rendering..."):
                cache[key] = render_infographic(r, ds, style, scale=2, show_name=show_name)
        if key in cache:
            st.image(cache[key], width=320)
            st.download_button("Download PNG (2160x3840)", cache[key], file_name=f"linkedin_recap_v{r.version}.png",
                               mime="image/png", width="stretch")


# ----------------------------------------------------------------------------- entry
def render_dashboard(ds: Dataset, settings: Settings) -> None:
    reports: list[Report] = st.session_state["reports"]
    idx = min(st.session_state.get("active_report", len(reports) - 1), len(reports) - 1)
    if ds.is_demo:
        demo_banner()
    head = st.columns([1, 6, 3])
    if ds.photo_bytes:
        head[0].image(ds.photo_bytes, width=72)
    head[1].markdown(f"## {escape(ds.display_name or 'Your')} - {escape(reports[idx].config.period.label)}")
    if len(reports) > 1:
        idx = head[2].selectbox("Report version", range(len(reports)), index=idx,
                                format_func=lambda i: f"v{reports[i].version}: {reports[i].title[:40]}")
        st.session_state["active_report"] = idx
    r = reports[idx]
    pdf = ensure_pdf(r, ds)
    if pdf:
        st.download_button("Download PDF report", pdf, file_name=f"linkedin_recap_v{r.version}.pdf", mime="application/pdf",
                           type="primary", key=f"pdf_top_{r.version}")
    show_names = st.toggle("Show contact names on this screen", value=not ds.is_demo, key="dash_names",
                           help="Turn off before screen-sharing. PDF/PNG use their own setting from the options screen.")

    tabs: list[tuple[str, callable]] = [("Overview", lambda: _tab_overview(r, show_names))]
    for key, label, fn in [
        ("content", "Content", lambda: _tab_content(r)), ("network", "Network", lambda: _tab_network(r)),
        ("inbox", "Messages", lambda: _tab_inbox(r, show_names)), ("referral", "Referrals", lambda: _tab_referral(r, show_names)),
    ]:
        if key in r.results and r.results[key].available:
            tabs.append((label, fn))
        elif key in r.results and key != "referral":
            tabs.append((label, lambda k=key: (st.markdown(f"#### {r.results[k].title}"), not_accessible(r.results[k].message or None))))
    if r.available("career") or r.available("learning"):
        tabs.append(("Career & Learning", lambda: _tab_career(r)))
    if r.available("custom"):
        tabs.append(("Your questions", lambda: _tab_custom(r)))
    tabs += [("Discover", lambda: _tab_discover(r, ds, settings, show_names)), ("Reports", lambda: _tab_reports(r, ds))]

    for tab, (_, fn) in zip(st.tabs([t[0] for t in tabs]), tabs):
        with tab:
            fn()

    st.divider()
    if st.button("Change period or options"):
        st.session_state["stage"] = "options"
        st.rerun()
