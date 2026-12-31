"""Networking analysis: connections growth, who you connect with, invitations."""
from __future__ import annotations

import re

import pandas as pd

from analysis.content_analysis import month_range, monthly_counts
from analysis.facts import AnalysisContext, AnalysisResult, Fact
from utils.helpers import NOT_ACCESSIBLE, fmt_int, in_range

ROLE_GROUPS = {
    "Recruiting / HR": r"recruit|talent|hr\b|human resources|people",
    "Leadership": r"director|vp\b|vice president|head of|chief|cto|ceo|founder|manager|lead\b",
    "Engineering / IT": r"engineer|developer|architect|devops|software|sre|qa\b|data",
    "Product / Design": r"product|design|ux",
    "Sales / Marketing": r"sales|marketing|business development|account",
    "Consulting": r"consult",
}


def role_group(position: str) -> str:
    p = str(position).lower()
    for group, pat in ROLE_GROUPS.items():
        if re.search(pat, p):
            return group
    return "Other" if p.strip() else "Unknown"


def analyse_network(ctx: AnalysisContext) -> AnalysisResult:
    ds = ctx.ds
    res = AnalysisResult("network", "Network growth", available=False)
    if not (ds.has("connections") or ds.has("invitations") or ds.has("endorsements")):
        res.message = NOT_ACCESSIBLE
        return res
    res.available = True
    m: dict = {}
    months = month_range(ctx, ds.connections["connected_on"], ds.invitations["date"])

    if ds.has("connections"):
        allc = ds.connections
        new = in_range(allc, "connected_on", ctx.start, ctx.end)
        m["new_connections"] = len(new)
        m["total_connections_in_export"] = len(allc)
        res.tables["connections_by_month"] = monthly_counts(new["connected_on"], months)
        if not new.empty:
            peak = res.tables["connections_by_month"].sort_values("count", ascending=False).iloc[0]
            m["peak_connection_month"] = f"{peak['month']:%B %Y}"
            m["peak_connection_month_count"] = int(peak["count"])
            comp = new["company"].replace("", pd.NA).dropna().value_counts().head(8)
            res.tables["top_companies"] = comp.rename_axis("company").reset_index(name="new connections")
            groups = new["position"].map(role_group).value_counts()
            res.tables["role_mix"] = groups.rename_axis("role group").reset_index(name="connections")
        # cumulative growth over the selected months
        if months is not None and len(months):
            cum = allc["connected_on"].dropna().dt.to_period("M").value_counts()
            running = int((allc["connected_on"].dropna().dt.to_period("M") < months[0]).sum())
            rows = []
            for mo in months:
                running += int(cum.get(mo, 0))
                rows.append((mo.to_timestamp(), running))
            res.tables["cumulative"] = pd.DataFrame(rows, columns=["month", "connections"])
    if ds.has("invitations"):
        inv = in_range(ds.invitations, "date", ctx.start, ctx.end)
        d = inv["direction"].str.upper()
        m["invitations_sent"] = int((d == "OUTGOING").sum())
        m["invitations_received"] = int((d == "INCOMING").sum())
    if ds.has("endorsements"):
        e = in_range(ds.endorsements, "date", ctx.start, ctx.end)
        m["endorsements_received"] = len(e)
        if not e.empty:
            res.tables["top_endorsed_skills"] = (
                e["skill"].value_counts().head(8).rename_axis("skill").reset_index(name="endorsements"))
    res.metrics = m

    if m.get("new_connections"):
        res.facts.append(Fact("network.new", "network", "New connections",
                              f"You added {fmt_int(m['new_connections'])} new connections in {ctx.period.label}.",
                              m["new_connections"], "Connections.csv 'Connected On'"))
    if m.get("peak_connection_month"):
        res.facts.append(Fact("network.peak", "network", "Peak networking month",
                              f"{m['peak_connection_month']} was your biggest networking month with "
                              f"{m['peak_connection_month_count']} new connections.",
                              m["peak_connection_month_count"], "Connections grouped by month"))
    tc = res.tables.get("top_companies")
    if tc is not None and not tc.empty:
        res.facts.append(Fact("network.company", "network", "Top company among new connections",
                              f"{tc.iloc[0, 0]} was the most common company among new connections "
                              f"({int(tc.iloc[0, 1])}).", int(tc.iloc[0, 1]), "Connections.csv 'Company'", pii=True))
    if m.get("invitations_sent") or m.get("invitations_received"):
        res.facts.append(Fact("network.invites", "network", "Invitations",
                              f"{m.get('invitations_sent', 0)} invitations sent and "
                              f"{m.get('invitations_received', 0)} received in the period "
                              "(per the Invitations file, which may only list pending invitations).",
                              m.get("invitations_sent", 0), "Invitations.csv"))
    if m.get("endorsements_received"):
        res.facts.append(Fact("network.endorse", "network", "Endorsements received",
                              f"You received {m['endorsements_received']} skill endorsements.",
                              m["endorsements_received"], "Endorsement_Received_Info.csv"))
    return res
