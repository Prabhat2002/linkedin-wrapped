"""Career, certifications and learning analysis."""
from __future__ import annotations

import pandas as pd

from analysis.facts import AnalysisContext, AnalysisResult, Fact
from utils.helpers import NOT_ACCESSIBLE, in_range


def _years(a: pd.Timestamp, b: pd.Timestamp) -> float:
    return round((b - a).days / 365.25, 1)


def analyse_career(ctx: AnalysisContext) -> AnalysisResult:
    ds = ctx.ds
    res = AnalysisResult("career", "Career journey", available=False)
    if not (ds.has("positions") or ds.has("education") or ds.has("certifications")):
        res.message = NOT_ACCESSIBLE
        return res
    res.available = True
    m: dict = {}
    now = pd.Timestamp(ctx.today)

    if ds.has("positions"):
        pos = ds.positions.copy()
        pos["is_current"] = pos["finished"].isna()
        pos["end_eff"] = pos["finished"].fillna(now)
        pos["tenure_years"] = [(_years(a, b) if pd.notna(a) else None) for a, b in zip(pos["started"], pos["end_eff"])]
        pos = pos.sort_values("started", ascending=False)
        res.tables["timeline"] = pos[["title", "company", "started", "finished", "tenure_years"]].assign(
            started=lambda d: d["started"].dt.strftime("%Y-%m-%d").fillna(""),
            finished=lambda d: d["finished"].dt.strftime("%Y-%m-%d").fillna("Present"))
        cur = pos[pos["is_current"]]
        if not cur.empty:
            c = cur.iloc[0]
            m["current_role"] = f"{c['title']} at {c['company']}"
            if pd.notna(c["started"]):
                m["current_tenure_years"] = _years(c["started"], now)
        m["positions_total"] = len(pos)
        m["companies_total"] = int(pos["company"].nunique())
        started = in_range(pos, "started", ctx.start, ctx.end)
        m["new_roles_in_period"] = len(started)
        if not started.empty:
            m["new_roles"] = [f"{r.title} at {r.company}" for r in started.itertuples()]
    if ds.has("certifications"):
        certs = in_range(ds.certifications, "started", ctx.start, ctx.end)
        m["certifications_in_period"] = len(certs)
        m["certifications_total"] = len(ds.certifications)
        if not certs.empty:
            res.tables["certifications"] = certs.assign(started=certs["started"].dt.date)[["name", "authority", "started"]]
    if ds.has("education"):
        edu = in_range(ds.education, "ended", ctx.start, ctx.end)
        m["education_completed_in_period"] = len(edu)
    if ds.has("skills"):
        m["skills_total"] = len(ds.skills)
    res.metrics = m

    if m.get("current_role"):
        extra = f", for {m['current_tenure_years']} years" if "current_tenure_years" in m else ""
        res.facts.append(Fact("career.current", "career", "Current role",
                              f"Your current role is {m['current_role']}{extra}.", m.get("current_tenure_years"),
                              "Positions.csv (no end date)"))
    if m.get("new_roles_in_period"):
        res.facts.append(Fact("career.new_roles", "career", "New roles started",
                              f"You started {m['new_roles_in_period']} new role(s) in {ctx.period.label}: "
                              + "; ".join(m["new_roles"]) + ".", m["new_roles_in_period"], "Positions.csv 'Started On'"))
    if m.get("certifications_in_period"):
        res.facts.append(Fact("career.certs", "career", "Certifications earned",
                              f"You earned {m['certifications_in_period']} certification(s) in {ctx.period.label}.",
                              m["certifications_in_period"], "Certifications.csv"))
    return res


def analyse_learning(ctx: AnalysisContext) -> AnalysisResult:
    ds = ctx.ds
    res = AnalysisResult("learning", "Learning", available=False)
    if not ds.has("learning"):
        res.message = NOT_ACCESSIBLE
        return res
    res.available = True
    lr = ds.learning
    activity = lr["last_watched"].fillna(lr["completed"])
    lr = lr.assign(activity=activity)
    lr = in_range(lr, "activity", ctx.start, ctx.end)
    if lr.empty:
        res.message = f"No LinkedIn Learning activity in {ctx.period.label}."
        res.metrics = {"items": 0}
        return res
    completed = int(lr["completed"].notna().sum())
    res.metrics = {"items": len(lr), "completed": completed,
                   "completion_rate_pct": round(100 * completed / len(lr))}
    res.tables["by_type"] = lr["type"].replace("", "Other").value_counts().rename_axis("type").reset_index(name="items")
    res.tables["by_month"] = (lr["activity"].dt.to_period("M").value_counts().sort_index()
                              .rename_axis("month").reset_index(name="items")
                              .assign(month=lambda d: d["month"].dt.to_timestamp()))
    res.facts.append(Fact("learning.items", "learning", "Learning activity",
                          f"You engaged with {len(lr)} LinkedIn Learning items and completed {completed} "
                          f"({res.metrics['completion_rate_pct']}%).", len(lr), "Learning.csv"))
    return res
