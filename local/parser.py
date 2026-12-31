"""Parse the text of a LinkedIn messaging thread (as shown in the web UI) into dated messages,
and turn read threads into a Dataset. Pure functions - no browser needed - so they are testable.

Thread text looks like:

    DEC 29
    Jane Doe sent the following message at 3:41 PM
    View Jane's profile
    Jane Doe  3:41 PM
    Hi, could you refer me ...
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

import pandas as pd

from connectors.data_normalizer import SCHEMA, Dataset, finalize_dataset, infer_owner
from utils.helpers import clean_name

WEEKDAYS = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
SEP_RE = re.compile(
    r"^(TODAY|YESTERDAY|" + "|".join(WEEKDAYS) + r"|(?:" + "|".join(MONTHS) + r")[A-Z]*\.?\s+\d{1,2}(?:,\s*\d{4})?)$", re.I)
SENDER_RE = re.compile(r"^(.+?)\s+sent the following messages?\s+at\s+(.+)$", re.I)
SKIP_RES = [
    re.compile(r"^View .+ profile$", re.I),
    re.compile(r"^.+?\s+\d{1,2}:\d{2}\s?(AM|PM)$", re.I),  # "Name  3:41 PM" / "Name (She/Her)  3:41 PM"
]


def resolve_separator(sep: str, today: date) -> date | None:
    s = sep.strip().upper().rstrip(".")
    if s == "TODAY":
        return today
    if s == "YESTERDAY":
        return today - timedelta(days=1)
    if s in WEEKDAYS:
        delta = (today.weekday() - WEEKDAYS.index(s)) % 7 or 7
        return today - timedelta(days=delta)
    m = re.match(r"^([A-Z]{3})[A-Z]*\.?\s+(\d{1,2})(?:,\s*(\d{4}))?$", s)
    if not m or m.group(1) not in MONTHS:
        return None
    month, day = MONTHS.index(m.group(1)) + 1, int(m.group(2))
    year = int(m.group(3)) if m.group(3) else today.year
    try:
        d = date(year, month, day)
    except ValueError:
        return None
    if not m.group(3) and d > today:  # no year shown => most recent past occurrence
        d = date(year - 1, month, day)
    return d


def _parse_time(text: str) -> tuple[int, int] | None:
    t = re.sub(r"\s+", " ", text.replace("\u202f", " ").replace("\xa0", " ")).strip().upper()
    for fmt in ("%I:%M %p", "%H:%M"):
        try:
            dt = datetime.strptime(t, fmt)
            return dt.hour, dt.minute
        except ValueError:
            continue
    return None


def parse_thread_text(text: str, today: date) -> list[dict]:
    """-> [{"sender", "dt", "content"}] in order. Messages with no resolvable date are dropped."""
    out: list[dict] = []
    cur: dict | None = None
    day: date | None = None
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if SEP_RE.match(line):
            day, cur = resolve_separator(line, today), None
            continue
        m = SENDER_RE.match(line)
        if m:
            hm = _parse_time(m.group(2))
            if day is None or hm is None:
                cur = None
                continue
            cur = {"sender": clean_name(m.group(1)), "dt": datetime(day.year, day.month, day.day, hm[0], hm[1]), "content": ""}
            out.append(cur)
            continue
        if cur is None or any(r.match(line) for r in SKIP_RES):
            continue
        cur["content"] += line + " "
    for m in out:
        m["content"] = m["content"].strip()
    return [m for m in out if m["content"]]


def _list_name(list_text: str) -> str:
    """Conversation-list entry text starts with the contact's name, followed by a date/preview."""
    head = re.split(r"\s(?:" + "|".join(m.title() for m in MONTHS) + r")\b|\s\d{1,2}:\d{2}|\s(?:Today|Yesterday)\b", list_text or "")[0]
    return clean_name(head)[:60]


def threads_to_dataset(threads: list[dict], today: date, *, owner_hint: str = "") -> Dataset:
    """threads: [{"index", "list", "thread"}] as saved by the reader."""
    rows: list[dict] = []
    names: dict[str, str] = {}
    for t in threads:
        if not t.get("thread"):
            continue
        cid = f"local-{t.get('index')}"
        names[cid] = _list_name(t.get("list", ""))
        for m in parse_thread_text(t["thread"], today):
            rows.append({"conversation_id": cid, "sender": m["sender"], "recipient": "", "date": pd.Timestamp(m["dt"]),
                         "subject": "", "content": m["content"], "folder": "INBOX", "direction": "", "partner": ""})
    cols = SCHEMA["messages"]["cols"]
    df = pd.DataFrame(rows, columns=cols) if rows else pd.DataFrame({c: [] for c in cols})
    owner = clean_name(owner_hint) or infer_owner(df)
    if not df.empty and owner:
        key = owner.casefold()
        other = df[df["sender"].str.casefold() != key].groupby("conversation_id")["sender"].first().to_dict()

        def recipient(r):
            if r["sender"].casefold() == key:
                return other.get(r["conversation_id"]) or names.get(r["conversation_id"]) or ""
            return owner

        df["recipient"] = df.apply(recipient, axis=1)
    parts = owner.split(" ", 1)
    ds = Dataset(profile={"first_name": parts[0], "last_name": parts[1] if len(parts) > 1 else ""} if owner else {},
                 sources=["LinkedIn messages (read on this computer with your own login)"], owner_name=owner, messages=df)
    return finalize_dataset(ds)
