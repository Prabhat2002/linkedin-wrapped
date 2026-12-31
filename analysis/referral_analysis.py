"""Referral analysis (conditional module).

Runs only when referral requests genuinely exist in the messages, or the user
asked for it. It distinguishes what was *promised*, *submitted* and
*confirmed in the conversation*. Nothing here is verified against any company
referral portal - the app has no access to one - and the UI says so.

Classification is keyword-based on the text of the conversation and therefore
approximate; each thread's state is shown so users can sanity-check it.
"""
from __future__ import annotations

import re

import pandas as pd

from analysis.facts import AnalysisContext, AnalysisResult, Fact
from analysis.inbox_analysis import conversation_frame
from utils.helpers import in_range

I = re.I
REQUEST_RE = re.compile(r"refer(?:ral|\s+me|red)|\breferr?al\b|job\s*id|requisition|\bREF[-_]?\d{3,}\b", I)
SUBMITTED_RE = re.compile(
    r"(?:i\s*(?:have|'ve)\s*(?:referred|submitted|raised|done)|have referred you|referred you|"
    r"referral\s*(?:has been\s*|is\s*)?(?:submitted|done|raised|placed|completed)|"
    r"submitted\s+(?:the|your)\s+referral|done\W+(?:i\s+have\s+)?referred|"
    # Casual phrasing: a bare "referred", "referring you now / bhai / in two mins".
    r"(?<!not )(?<!be )(?<!get )(?<!to )(?<!un)\breferred\b(?!\s+(?:by|from|to)\b)|"
    r"\breferring\s+(?:you|u)\s+(?:now|bhai|bro|right\s+now|in\s+\w+\s+min\w*|today)|"
    r"\bi(?:'m|\s+am)\s+referring\s+(?:you|u)\b|"
    r"\brefer(?:red)?\s+(?:kar\s+diya|kr\s+diya|ho\s+gaya)\b)", I)
CONFIRMED_RE = re.compile(
    r"(?:(?:got|received|came|have)\s+(?:the\s+)?(?:confirmation|acknowledg\w+)|"
    r"confirmation\s+(?:email|mail)|referral\s+(?:id|confirmation|confirmed)|"
    r"(?:portal|system)\s+(?:shows|confirmed|confirms|reflects))", I)
DECLINE_RE = re.compile(
    r"(?:unable to refer|not able to refer|can'?t refer|cannot refer|not eligible|no longer (?:open|available)|"
    r"not possible to refer|sorry,? i (?:can'?t|cannot|am unable)|not\s+(?:a\s+)?referr?able|"
    r"not\s+eligible\s+to\s+refer|not\s+able\s+to\s+refer)", I)
PROMISE_RE = re.compile(
    r"(?:will\s+(?:do|refer|check|share|submit|raise|get back|try)|let me\s+(?:check|see|refer|look|get)|"
    r"i['\u2019]?ll\s+(?:refer|check|submit|raise|do)|i\s+will\s+(?:refer|check|submit|raise|do)|"
    r"forgot\s+to\s+refer|will\s+refer\s+(?:you|u)|\brefer\s+(?:you|u)\s+(?:tomorrow|today|later|soon))", I)
INFO_RE = re.compile(
    r"(?:(?:share|send|provide)\b.{0,40}\b(?:resume|cv|job\s*id|profile|details)|"
    r"need\b.{0,30}\b(?:job\s*id|resume|cv))", I)
REDIRECT_RE = re.compile(
    r"(?:apply\s+(?:directly|through|via|on)|careers?\s+(?:site|page|portal)|not\s+open\s+for\s+referral|"
    r"not\s+(?:a\s+)?referr?able|only\s+refer\s+if|if\s+there\s+is\s+any\s+opening)", I)
JOB_ID_RE = re.compile(r"\b(?:REF|JR|REQ|JOB)[-_]?\d{3,}\b|job\s*id\s*[:#-]?\s*([A-Z0-9-]{4,})", I)

STATE_ORDER = ["confirmed", "submitted", "declined", "promised", "redirected", "awaiting_info",
               "awaiting_my_reply", "other_replied", "no_reply"]
STATE_LABELS = {
    "confirmed": "Submitted + confirmation mentioned in chat",
    "submitted": "Referral submitted (per your message)",
    "declined": "Declined / unable to refer",
    "promised": "Promised - submission not stated",
    "redirected": "Redirected to apply directly",
    "awaiting_info": "Waiting for candidate's details",
    "awaiting_my_reply": "Candidate followed up - awaiting your reply",
    "other_replied": "Replied (no referral action detected)",
    "no_reply": "No reply from you",
}


def classify_thread(turns: list[tuple[str, str]]) -> dict | None:
    """`turns` = [(direction, text)] in time order. Returns state info or None
    if no referral request is found."""
    req_idx = next((i for i, (d, t) in enumerate(turns) if d == "in" and REQUEST_RE.search(t)), None)
    if req_idx is None:
        return None
    # An earlier owner message already discussing a submitted referral = not a fresh request.
    if any(d == "out" and SUBMITTED_RE.search(t) for d, t in turns[:req_idx]):
        return None
    after = turns[req_idx + 1:]
    mine = [(i, t) for i, (d, t) in enumerate(after) if d == "out"]
    job = None
    for _, t in turns:
        mo = JOB_ID_RE.search(t)
        if mo:
            job = (mo.group(1) or mo.group(0)).upper()
            break

    if not mine:
        return {"state": "no_reply", "job_id": job}
    submitted_at = next((i for i, t in mine if SUBMITTED_RE.search(t)), None)
    if submitted_at is not None:
        confirmed = any(CONFIRMED_RE.search(t) for _, t in after[submitted_at + 1:]) or any(
            CONFIRMED_RE.search(t) for i, t in mine if i >= submitted_at)
        return {"state": "confirmed" if confirmed else "submitted", "job_id": job}
    texts = [t for _, t in mine]
    if any(DECLINE_RE.search(t) for t in texts):
        state = "declined"
    elif any(PROMISE_RE.search(t) for t in texts):
        state = "promised"
    elif any(REDIRECT_RE.search(t) for t in texts):
        state = "redirected"
    elif any(INFO_RE.search(t) for t in texts):
        state = "awaiting_info"
    elif turns[-1][0] == "in":
        state = "awaiting_my_reply"
    else:
        state = "other_replied"
    return {"state": state, "job_id": job}


def referral_threads(ctx: AnalysisContext) -> pd.DataFrame:
    msgs = conversation_frame(ctx)
    cols = ["conversation_id", "partner", "requested_on", "state", "status", "job_id", "last_activity", "days_since_request"]
    if msgs.empty or not msgs["direction"].ne("").any():
        return pd.DataFrame(columns=cols)
    rows = []
    for cid, conv in msgs.groupby("conversation_id", sort=False):
        turns = list(zip(conv["direction"], conv["content"]))
        info = classify_thread(turns)
        if info is None:
            continue
        req_pos = next(i for i, (d, t) in enumerate(turns) if d == "in" and REQUEST_RE.search(t))
        req_date = conv["date"].iloc[req_pos]
        rows.append([cid, conv["partner"].iloc[req_pos], req_date, info["state"], STATE_LABELS[info["state"]],
                     info["job_id"] or "", conv["date"].iloc[-1], (pd.Timestamp(ctx.today) - req_date).days])
    df = pd.DataFrame(rows, columns=cols)
    return in_range(df, "requested_on", ctx.start, ctx.end).reset_index(drop=True)


def analyse_referrals(ctx: AnalysisContext) -> AnalysisResult:
    res = AnalysisResult("referral", "Referral requests", available=False)
    threads = referral_threads(ctx)
    if threads.empty and not ctx.asked_for_referrals:
        res.message = "No referral requests detected in your messages."
        return res
    res.available = True
    if threads.empty:
        res.message = f"No referral requests detected in {ctx.period.label}."
        res.metrics = {"asked": 0}
        return res

    counts = threads["state"].value_counts().to_dict()
    n = lambda *keys: int(sum(counts.get(k, 0) for k in keys)) if keys else 0  # noqa: E731
    asked = len(threads)
    replied = asked - n("no_reply")
    m = {
        "asked": asked,
        "replied": replied,
        "promised_or_further": n("promised", "submitted", "confirmed"),
        "submitted_or_further": n("submitted", "confirmed"),
        "confirmed_in_chat": n("confirmed"),
        "declined": n("declined"),
        "no_reply": n("no_reply"),
        "needs_action": n("promised", "awaiting_my_reply", "no_reply", "awaiting_info"),
        "by_state": {s: int(counts.get(s, 0)) for s in STATE_ORDER},
        "disclaimer": ("States come from keyword analysis of your own messages. 'Confirmed' means the chat "
                       "mentions a confirmation - it is not verified against any referral portal."),
    }
    res.metrics = m
    funnel = pd.DataFrame({
        "stage": ["Asked", "You replied", "Promised or further", "Submitted or further", "Confirmation mentioned"],
        "count": [asked, replied, m["promised_or_further"], m["submitted_or_further"], m["confirmed_in_chat"]]})
    res.tables["funnel"] = funnel
    res.tables["by_state"] = pd.DataFrame(
        [(STATE_LABELS[s], int(counts.get(s, 0))) for s in STATE_ORDER if counts.get(s, 0)], columns=["status", "threads"])
    res.tables["threads"] = threads.assign(requested_on=threads["requested_on"].dt.date,
                                           last_activity=threads["last_activity"].dt.date)

    res.facts.append(Fact("referral.asked", "referral", "Referral requests received",
                          f"{asked} people asked you for a referral in {ctx.period.label}; you replied to {replied}.",
                          asked, "messages.csv keyword classification"))
    if m["submitted_or_further"]:
        res.facts.append(Fact("referral.submitted", "referral", "Referrals you say you submitted",
                              f"In {m['submitted_or_further']} threads your own message says the referral was submitted"
                              f" ({m['confirmed_in_chat']} of them also mention a confirmation in chat).",
                              m["submitted_or_further"], "Outgoing message wording"))
    if m["promised_or_further"] - m["submitted_or_further"]:
        k = m["promised_or_further"] - m["submitted_or_further"]
        res.facts.append(Fact("referral.promised", "referral", "Promised, not yet marked submitted",
                              f"{k} threads contain a promise to refer but no message saying it was submitted.",
                              k, "Outgoing message wording"))
    if m["no_reply"]:
        res.facts.append(Fact("referral.noreply", "referral", "Requests without a reply",
                              f"{m['no_reply']} referral requests have no reply from you.", m["no_reply"],
                              "No outgoing message after the request"))
    return res
