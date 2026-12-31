"""Inbox analysis from message export. Never says 'unread': LinkedIn's export does
not contain read state, so we only report 'last message was from the other person'."""
from __future__ import annotations

import pandas as pd

from analysis.facts import AnalysisContext, AnalysisResult, Fact
from utils.helpers import NOT_ACCESSIBLE, fmt_int, in_range, truncate

AWAITING_MIN_DAYS = 3
MAX_REPLY_GAP_DAYS = 14


def conversation_frame(ctx: AnalysisContext) -> pd.DataFrame:
    """Messages up to the end of the selected period (needed for context), sorted."""
    m = ctx.ds.messages
    if m.empty:
        return m
    if ctx.end is not None:
        m = m[m["date"] < pd.Timestamp(ctx.end) + pd.Timedelta(days=1)]
    return m.sort_values(["conversation_id", "date"], kind="stable")


def awaiting_reply(ctx: AnalysisContext, min_days: int = AWAITING_MIN_DAYS) -> pd.DataFrame:
    """Conversations active in the period whose LAST message came from the other person."""
    msgs = conversation_frame(ctx)
    if msgs.empty or not msgs["direction"].ne("").any():
        return pd.DataFrame(columns=["partner", "last_message_date", "days_waiting", "snippet", "conversation_id"])
    last = msgs.groupby("conversation_id", sort=False).tail(1)
    last = last[last["direction"] == "in"]
    last = in_range(last, "date", ctx.start, ctx.end)
    now = pd.Timestamp(ctx.today)
    days = (now - last["date"]).dt.days
    out = pd.DataFrame({
        "partner": last["partner"], "last_message_date": last["date"].dt.date, "days_waiting": days,
        "snippet": last["content"].map(lambda t: truncate(t, 140)), "conversation_id": last["conversation_id"]})
    out = out[out["days_waiting"] >= min_days].sort_values("days_waiting", ascending=False)
    return out.reset_index(drop=True)


def reply_times_hours(msgs: pd.DataFrame) -> list[float]:
    """Hours between the first incoming message of a burst and your next reply."""
    deltas: list[float] = []
    for _, conv in msgs.groupby("conversation_id", sort=False):
        pending: pd.Timestamp | None = None
        for d, when in zip(conv["direction"], conv["date"]):
            if d == "in" and pending is None:
                pending = when
            elif d == "out" and pending is not None:
                gap = (when - pending).total_seconds() / 3600
                if 0 <= gap <= MAX_REPLY_GAP_DAYS * 24:
                    deltas.append(gap)
                pending = None
    return deltas


def analyse_inbox(ctx: AnalysisContext) -> AnalysisResult:
    ds = ctx.ds
    res = AnalysisResult("inbox", "Messages & conversations", available=False)
    if not ds.has("messages"):
        res.message = NOT_ACCESSIBLE
        return res
    res.available = True
    msgs_all = conversation_frame(ctx)
    msgs = in_range(msgs_all, "date", ctx.start, ctx.end)
    if msgs.empty:
        res.message = f"No messages found in {ctx.period.label}."
        res.metrics = {"messages": 0}
        return res

    known_dir = msgs["direction"].ne("").any()
    m: dict = {"messages": len(msgs), "conversations": int(msgs["conversation_id"].nunique())}
    first_seen = msgs_all.groupby("conversation_id")["date"].min()
    if ctx.start is not None:
        m["new_conversations"] = int(first_seen[first_seen.index.isin(msgs["conversation_id"])].ge(pd.Timestamp(ctx.start)).sum())
    wd = msgs["date"].dt.day_name().value_counts()
    m["busiest_weekday"] = wd.index[0]
    hours = msgs["date"].dt.hour.value_counts()
    m["busiest_hour"] = int(hours.index[0])
    order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    heat = (msgs.assign(weekday=msgs["date"].dt.day_name(), hour=msgs["date"].dt.hour)
            .groupby(["weekday", "hour"]).size().unstack(fill_value=0)
            .reindex(index=order, columns=range(24), fill_value=0))
    res.tables["heatmap"] = heat
    res.tables["messages_by_month"] = (
        msgs["date"].dt.to_period("M").value_counts().sort_index().rename_axis("month").reset_index(name="count")
        .assign(month=lambda d: d["month"].dt.to_timestamp()))

    if known_dir:
        sent, recv = int((msgs["direction"] == "out").sum()), int((msgs["direction"] == "in").sum())
        m.update(sent=sent, received=recv)
        rt = reply_times_hours(msgs_all[msgs_all["conversation_id"].isin(msgs["conversation_id"])])
        if rt:
            s = pd.Series(rt)
            m["median_reply_hours"] = round(float(s.median()), 1)
            m["replied_within_24h_pct"] = round(100 * float((s <= 24).mean()))
            m["reply_samples"] = len(rt)
        partners = (msgs.groupby("partner").agg(messages=("content", "size"), last=("date", "max"))
                    .sort_values("messages", ascending=False).head(10).reset_index())
        partners["last"] = partners["last"].dt.date
        res.tables["top_partners"] = partners
        aw = awaiting_reply(ctx)
        res.tables["awaiting_reply"] = aw
        m["awaiting_reply"] = len(aw)
    else:
        m["note"] = ("Could not determine which messages are yours (no profile name available). "
                     "Sent/received splits and reply times are skipped.")
    res.metrics = m

    res.facts.append(Fact("inbox.volume", "inbox", "Message volume",
                          f"{fmt_int(m['messages'])} messages across {fmt_int(m['conversations'])} conversations "
                          f"in {ctx.period.label}.", m["messages"], "messages.csv"))
    res.facts.append(Fact("inbox.rhythm", "inbox", "Busiest messaging time",
                          f"Most of your messages happened on {m['busiest_weekday']}s, peaking around {m['busiest_hour']:02d}:00 "
                          "(times as exported by LinkedIn, UTC).", int(hours.iloc[0]), "messages.csv timestamps"))
    if "sent" in m:
        res.facts.append(Fact("inbox.split", "inbox", "Sent vs received",
                              f"You sent {fmt_int(m['sent'])} and received {fmt_int(m['received'])} messages.",
                              m["sent"], "messages.csv direction"))
    if "median_reply_hours" in m:
        res.facts.append(Fact("inbox.reply", "inbox", "Typical reply time",
                              f"Your median reply time was {m['median_reply_hours']} hours across {m['reply_samples']} replies; "
                              f"{m['replied_within_24h_pct']}% were within 24 hours.",
                              m["median_reply_hours"], "Gap between first incoming message and your next reply (<=14 days)"))
    if m.get("awaiting_reply"):
        res.facts.append(Fact("inbox.awaiting", "inbox", "Conversations waiting on you",
                              f"{m['awaiting_reply']} conversations have a last message from the other person that is "
                              f"{AWAITING_MIN_DAYS}+ days old with no reply from you (read status is not in the export).",
                              m["awaiting_reply"], "Last message direction per conversation"))
    tp = res.tables.get("top_partners")
    if tp is not None and not tp.empty:
        res.facts.append(Fact("inbox.top_partner", "inbox", "Most active conversation",
                              f"Your most active conversation had {int(tp.iloc[0]['messages'])} messages.",
                              int(tp.iloc[0]["messages"]), "messages.csv grouped by contact", pii=False))
    return res
