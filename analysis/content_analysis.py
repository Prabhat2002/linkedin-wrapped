"""Content analysis: posts, comments and reactions."""
from __future__ import annotations

import re
from collections import Counter

import pandas as pd

from analysis.facts import AnalysisContext, AnalysisResult, Fact
from utils.helpers import NOT_ACCESSIBLE, fmt_int, in_range, truncate

CATEGORY_KEYWORDS = {
    "Tech & AI": ["ai", "cloud", "data", "engineering", "code", "software", "api", "devops", "kubernetes",
                  "python", "architecture", "latency", "machine learning", "llm", "observability"],
    "Milestones": ["milestone", "certification", "certified", "anniversary", "promotion", "excited to share",
                   "new role", "joined", "celebrating", "completed", "grateful"],
    "Events": ["summit", "conference", "event", "webinar", "panel", "meetup", "hackathon", "keynote", "join us"],
    "Learning": ["learned", "lesson", "learning", "course", "reading", "book", "takeaways", "tips"],
}
_HASHTAG = re.compile(r"#(\w{2,40})")


def categorise(text: str) -> str:
    t = f" {str(text).lower()} "
    best, best_score = "Other", 0
    for cat, words in CATEGORY_KEYWORDS.items():
        score = sum(1 for w in words if re.search(rf"\b{re.escape(w)}\b", t))
        if score > best_score:
            best, best_score = cat, score
    return best


def month_range(ctx: AnalysisContext, *series: pd.Series) -> pd.PeriodIndex | None:
    """Months covered by the selected period (or by the data for 'entire history')."""
    start, end = ctx.start, ctx.end
    if start is None or end is None:
        vals = pd.concat([s.dropna() for s in series]) if series else pd.Series(dtype="datetime64[ns]")
        if vals.empty:
            return None
        start = start or vals.min()
        end = end or vals.max()
    return pd.period_range(pd.Timestamp(start), pd.Timestamp(end), freq="M")


def monthly_counts(dates: pd.Series, months: pd.PeriodIndex | None) -> pd.DataFrame:
    if months is None:
        return pd.DataFrame({"month": [], "count": []})
    counts = dates.dropna().dt.to_period("M").value_counts()
    return pd.DataFrame({"month": months.to_timestamp(), "count": [int(counts.get(m, 0)) for m in months]})


def analyse_content(ctx: AnalysisContext) -> AnalysisResult:
    ds = ctx.ds
    res = AnalysisResult("content", "Content & engagement", available=False)
    posts = in_range(ds.posts, "date", ctx.start, ctx.end)
    comments = in_range(ds.comments, "date", ctx.start, ctx.end)
    reactions = in_range(ds.reactions, "date", ctx.start, ctx.end)
    if not (ds.has("posts") or ds.has("comments") or ds.has("reactions")):
        res.message = NOT_ACCESSIBLE
        return res
    res.available = True
    months = month_range(ctx, ds.posts["date"], ds.comments["date"], ds.reactions["date"])

    m: dict = {"posts": len(posts), "comments_made": len(comments), "reactions_given": len(reactions)}
    res.tables["posts_by_month"] = monthly_counts(posts["date"], months)

    if not posts.empty:
        lengths = posts["text"].str.len()
        m["avg_post_chars"] = int(round(lengths.mean()))
        tags = Counter(t.lower() for txt in posts["text"] for t in _HASHTAG.findall(txt))
        res.tables["hashtags"] = pd.DataFrame(tags.most_common(10), columns=["hashtag", "posts"])
        cats = posts["text"].map(categorise)
        cat_df = cats.value_counts().rename_axis("category").reset_index(name="posts")
        res.tables["categories"] = cat_df
        wd = posts["date"].dt.day_name().value_counts()
        m["best_weekday_by_volume"] = wd.index[0]
        peak = res.tables["posts_by_month"].sort_values("count", ascending=False).iloc[0]
        m["busiest_month"] = f"{peak['month']:%B %Y}"
        m["busiest_month_posts"] = int(peak["count"])

        if posts["impressions"].notna().any():
            imp = posts.assign(category=cats)
            m["impressions_total"] = int(imp["impressions"].sum())
            top = imp.sort_values("impressions", ascending=False).head(5)
            res.tables["top_posts"] = pd.DataFrame({
                "date": top["date"].dt.date, "post": top["text"].map(lambda t: truncate(t, 90)),
                "impressions": top["impressions"].astype(int), "category": top["category"]})
            by_cat = imp.groupby("category")["impressions"].mean().round().astype(int)
            res.tables["impressions_by_category"] = by_cat.rename("avg_impressions").reset_index()
        else:
            m["impressions_note"] = ("Post impressions are not included in LinkedIn's data export. "
                                     "Enter them manually on the options screen if you want them shown.")

    if not reactions.empty:
        rt = reactions["type"].replace("", "UNKNOWN").value_counts().rename_axis("type").reset_index(name="count")
        res.tables["reactions_by_type"] = rt
        res.tables["reactions_by_month"] = monthly_counts(reactions["date"], months)
    if not comments.empty:
        res.tables["comments_by_month"] = monthly_counts(comments["date"], months)

    res.metrics = m
    if m["posts"]:
        res.facts.append(Fact("content.posts", "content", "Posts published",
                              f"You published {m['posts']} posts in {ctx.period.label}.", m["posts"], "Shares.csv"))
        if "busiest_month" in m:
            res.facts.append(Fact("content.busiest_month", "content", "Busiest posting month",
                                  f"{m['busiest_month']} was your most active posting month with {m['busiest_month_posts']} posts.",
                                  m["busiest_month_posts"], "Shares.csv grouped by month"))
        if "impressions_total" in m:
            res.facts.append(Fact("content.impressions", "content", "Post impressions (from your data)",
                                  f"Your posts recorded {fmt_int(m['impressions_total'])} impressions.",
                                  m["impressions_total"], "Impressions column"))
    if m["comments_made"]:
        res.facts.append(Fact("content.comments", "content", "Comments written",
                              f"You wrote {fmt_int(m['comments_made'])} comments on other people's content.",
                              m["comments_made"], "Comments.csv"))
    if m["reactions_given"]:
        res.facts.append(Fact("content.reactions", "content", "Reactions given",
                              f"You gave {fmt_int(m['reactions_given'])} reactions.", m["reactions_given"], "Reactions.csv"))
    if not (m["posts"] or m["comments_made"] or m["reactions_given"]):
        res.message = f"No posts, comments or reactions found in {ctx.period.label}."
    return res
