"""Profile analysis: identity, completeness checklist and user-entered stats."""
from __future__ import annotations

import pandas as pd

from analysis.facts import AnalysisContext, AnalysisResult, Fact
from utils.helpers import NOT_ACCESSIBLE, fmt_int

MANUAL_LABELS = {
    "followers": "Followers",
    "profile_views": "Profile views",
    "post_impressions": "Post impressions",
    "search_appearances": "Search appearances",
    "connections_count": "Connections (as shown on LinkedIn)",
}


def analyse_profile(ctx: AnalysisContext) -> AnalysisResult:
    ds = ctx.ds
    p = ds.profile
    res = AnalysisResult("profile", "Profile snapshot", available=bool(p or ds.manual_stats))
    if not res.available:
        res.message = NOT_ACCESSIBLE
        return res

    checks: list[tuple[str, bool | None]] = []

    def add(label: str, ok: bool, known: bool) -> None:
        checks.append((label, ok if known else None))

    add("Headline", bool(p.get("headline")), "headline" in p)
    add("About / summary", bool(p.get("summary")), "summary" in p)
    add("Location", bool(p.get("location")), "location" in p)
    add("Work experience", ds.has("positions"), ds.has("positions"))
    add("Education", ds.has("education"), ds.has("education"))
    add("Skills (3+)", len(ds.skills) >= 3, ds.has("skills"))
    add("Certifications", ds.has("certifications"), ds.has("certifications"))
    known = [c for c in checks if c[1] is not None]
    score = round(100 * sum(1 for _, ok in known if ok) / len(known)) if known else None

    stats = {MANUAL_LABELS[k]: v for k, v in ds.manual_stats.items() if v is not None and k in MANUAL_LABELS}
    res.metrics = {
        "name": ds.display_name,
        "headline": p.get("headline", ""),
        "location": p.get("location", ""),
        "completeness_pct": score,
        "checklist": checks,
        "manual_stats": stats,
        "skills_count": len(ds.skills),
    }
    res.tables["checklist"] = pd.DataFrame(
        [(label, {True: "Yes", False: "Missing", None: "Unknown (not in your data)"}[ok]) for label, ok in checks],
        columns=["Item", "Status"],
    )
    if score is not None:
        res.facts.append(Fact("profile.completeness", "profile", "Profile completeness",
                              f"{score}% of {len(known)} checkable profile items are filled in.",
                              score, "Checklist over Profile/Positions/Education/Skills/Certifications"))
    for key, label in MANUAL_LABELS.items():
        v = ds.manual_stats.get(key)
        if v is not None:
            res.facts.append(Fact(f"profile.stat.{key}", "profile", label,
                                  f"You entered {fmt_int(v)} for '{label}' (manually entered, not verified).",
                                  v, "Manual entry"))
    return res
