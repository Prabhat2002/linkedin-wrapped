"""Turn the user's free-text instruction into deterministic analysis choices."""
from __future__ import annotations

import re

import pandas as pd

from analysis.facts import AnalysisContext, AnalysisResult, Fact
from analysis.content_analysis import month_range, monthly_counts
from utils.helpers import in_range

MODULE_KEYWORDS = {
    "profile": r"profile|headline|about section|completeness|followers|profile views",
    "content": r"post|content|comment|reaction|impression|engagement|hashtag|viral",
    "network": r"network|connection|invitation|endorse|follower growth",
    "inbox": r"message|inbox|conversation|reply|response|dm\b|chat|follow[- ]?up|pending|missed",
    "referral": r"referr?al|refer me|job id|opening",
    "career": r"career|role|job change|promotion|position|certification|experience",
    "learning": r"learn|course|training|skill",
}
MAX_TERMS = 5
_QUOTED = re.compile(r"\"([^\"]{2,60})\"|'([^']{2,60})'|\u201c([^\u201d]{2,60})\u201d")


def parse_instruction(text: str) -> tuple[set[str], bool, list[str]]:
    """-> (modules mentioned, asked_for_referrals, quoted search terms)."""
    t = (text or "").lower()
    mods = {m for m, pat in MODULE_KEYWORDS.items() if re.search(pat, t)}
    terms: list[str] = []
    for mo in _QUOTED.finditer(text or ""):
        term = next(g for g in mo.groups() if g).strip()
        if term and term.lower() not in (x.lower() for x in terms):
            terms.append(term)
    return mods, "referral" in mods, terms[:MAX_TERMS]


def analyse_search_terms(ctx: AnalysisContext) -> AnalysisResult:
    """Count where quoted phrases from the instruction appear (messages, posts, comments)."""
    res = AnalysisResult("custom", "Your custom questions", available=False)
    if not ctx.search_terms:
        return res
    ds = ctx.ds
    sources = {
        "messages": in_range(ds.messages, "date", ctx.start, ctx.end).rename(columns={"content": "text"}),
        "posts": in_range(ds.posts, "date", ctx.start, ctx.end),
        "comments": in_range(ds.comments, "date", ctx.start, ctx.end),
    }
    if all(df.empty for df in sources.values()):
        res.message = "No messages, posts or comments are available to search."
        return res
    res.available = True
    months = month_range(ctx, *(df["date"] for df in sources.values() if not df.empty))
    rows = []
    for term in ctx.search_terms:
        pat = re.compile(re.escape(term), re.I)
        row = {"term": term}
        hit_dates = []
        for name, df in sources.items():
            if df.empty:
                row[name] = 0
                continue
            mask = df["text"].astype(str).map(lambda x: bool(pat.search(x)))
            row[name] = int(mask.sum())
            hit_dates.append(df.loc[mask, "date"])
        total = sum(row[n] for n in sources)
        row["total"] = total
        rows.append(row)
        if total:
            res.tables[f"timeline:{term}"] = monthly_counts(pd.concat(hit_dates), months)
        res.facts.append(Fact(f"custom.term.{len(rows)}", "custom", f"Mentions of '{term}'",
                              f"'{term}' appears in {row['messages']} messages, {row['posts']} posts and "
                              f"{row['comments']} comments in {ctx.period.label}.", total,
                              "Case-insensitive text search of your own data"))
    res.tables["terms"] = pd.DataFrame(rows)
    res.metrics = {"terms": ctx.search_terms}
    return res
