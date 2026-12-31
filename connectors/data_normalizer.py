"""Canonical dataset + normalisation of LinkedIn export tables.

Everything downstream (analysis, reports, UI) only ever sees ``Dataset``.
Missing data stays missing: columns that do not exist are empty, never invented.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

from utils.helpers import clean_name, name_key, to_datetime, to_number

# table -> schema. `cols` is the canonical column order; `dates`/`nums` are typed columns;
# `dedupe` are the columns that identify a duplicate row.
SCHEMA: dict[str, dict] = {
    "connections": dict(
        cols=["first_name", "last_name", "company", "position", "connected_on"],
        dates=["connected_on"], nums=[],
        dedupe=["first_name", "last_name", "company", "connected_on"],
    ),
    "messages": dict(
        cols=["conversation_id", "sender", "recipient", "date", "subject", "content", "folder",
              "direction", "partner"],
        dates=["date"], nums=[],
        dedupe=["conversation_id", "date", "sender", "content"],
    ),
    "posts": dict(
        cols=["date", "text", "link", "visibility", "impressions", "reactions", "comments"],
        dates=["date"], nums=["impressions", "reactions", "comments"],
        dedupe=["date", "text"],
    ),
    "comments": dict(
        cols=["date", "link", "text"], dates=["date"], nums=[], dedupe=["date", "link", "text"]
    ),
    "reactions": dict(
        cols=["date", "type", "link"], dates=["date"], nums=[], dedupe=["date", "type", "link"]
    ),
    "positions": dict(
        cols=["company", "title", "description", "location", "started", "finished"],
        dates=["started", "finished"], nums=[], dedupe=["company", "title", "started"],
    ),
    "education": dict(
        cols=["school", "degree", "started", "ended"], dates=["started", "ended"], nums=[],
        dedupe=["school", "degree", "started"],
    ),
    "certifications": dict(
        cols=["name", "authority", "started", "finished"], dates=["started", "finished"],
        nums=[], dedupe=["name", "authority", "started"],
    ),
    "skills": dict(cols=["name"], dates=[], nums=[], dedupe=["name"]),
    "learning": dict(
        cols=["title", "type", "last_watched", "completed", "saved"],
        dates=["last_watched", "completed"], nums=[], dedupe=["title", "last_watched"],
    ),
    "invitations": dict(
        cols=["sender", "recipient", "date", "message", "direction"], dates=["date"], nums=[],
        dedupe=["sender", "recipient", "date"],
    ),
    "endorsements": dict(
        cols=["date", "skill", "endorser_first", "endorser_last"], dates=["date"], nums=[],
        dedupe=["date", "skill", "endorser_first", "endorser_last"],
    ),
}
TABLES = list(SCHEMA)

# canonical column -> accepted (normalised) header names, per table
ALIASES: dict[str, dict[str, list[str]]] = {
    "connections": {"first_name": ["first name"], "last_name": ["last name"],
                    "company": ["company"], "position": ["position"],
                    "connected_on": ["connected on"]},
    "messages": {"conversation_id": ["conversation id"], "sender": ["from"], "recipient": ["to"],
                 "date": ["date"], "subject": ["subject"], "content": ["content"],
                 "folder": ["folder"]},
    "posts": {"date": ["date"], "link": ["sharelink", "share link"],
              "text": ["sharecommentary", "share commentary"], "visibility": ["visibility"],
              "impressions": ["impressions"], "reactions": ["reactions", "likes"],
              "comments": ["comments"]},
    "comments": {"date": ["date"], "link": ["link"], "text": ["message"]},
    "reactions": {"date": ["date"], "type": ["type"], "link": ["link"]},
    "positions": {"company": ["company name"], "title": ["title"], "description": ["description"],
                  "location": ["location"], "started": ["started on"], "finished": ["finished on"]},
    "education": {"school": ["school name"], "degree": ["degree name"],
                  "started": ["start date"], "ended": ["end date"]},
    "certifications": {"name": ["name"], "authority": ["authority"], "started": ["started on"],
                       "finished": ["finished on"]},
    "skills": {"name": ["name"]},
    "learning": {"title": ["content title"], "type": ["content type"],
                 "last_watched": ["content last watched date"],
                 "completed": ["content completed at"], "saved": ["content saved"]},
    "invitations": {"sender": ["from"], "recipient": ["to"], "date": ["sent at"],
                    "message": ["message"], "direction": ["direction"]},
    "endorsements": {"date": ["endorsement date"], "skill": ["skill name"],
                     "endorser_first": ["endorser first name"],
                     "endorser_last": ["endorser last name"]},
}


def empty_frame(table: str) -> pd.DataFrame:
    spec = SCHEMA[table]
    data = {}
    for c in spec["cols"]:
        if c in spec["dates"]:
            data[c] = pd.Series(dtype="datetime64[ns]")
        elif c in spec["nums"]:
            data[c] = pd.Series(dtype="float64")
        else:
            data[c] = pd.Series(dtype="object")
    return pd.DataFrame(data)


@dataclass
class Dataset:
    profile: dict = field(default_factory=dict)
    manual_stats: dict = field(default_factory=dict)
    sources: list[str] = field(default_factory=list)
    is_demo: bool = False
    owner_name: str = ""
    photo_bytes: bytes | None = None
    connections: pd.DataFrame = field(default_factory=lambda: empty_frame("connections"))
    messages: pd.DataFrame = field(default_factory=lambda: empty_frame("messages"))
    posts: pd.DataFrame = field(default_factory=lambda: empty_frame("posts"))
    comments: pd.DataFrame = field(default_factory=lambda: empty_frame("comments"))
    reactions: pd.DataFrame = field(default_factory=lambda: empty_frame("reactions"))
    positions: pd.DataFrame = field(default_factory=lambda: empty_frame("positions"))
    education: pd.DataFrame = field(default_factory=lambda: empty_frame("education"))
    certifications: pd.DataFrame = field(default_factory=lambda: empty_frame("certifications"))
    skills: pd.DataFrame = field(default_factory=lambda: empty_frame("skills"))
    learning: pd.DataFrame = field(default_factory=lambda: empty_frame("learning"))
    invitations: pd.DataFrame = field(default_factory=lambda: empty_frame("invitations"))
    endorsements: pd.DataFrame = field(default_factory=lambda: empty_frame("endorsements"))

    def has(self, table: str) -> bool:
        return not getattr(self, table).empty

    @property
    def display_name(self) -> str:
        p = self.profile
        full = f"{p.get('first_name', '')} {p.get('last_name', '')}".strip()
        return full or self.owner_name

    def summary(self) -> dict[str, int]:
        return {t: len(getattr(self, t)) for t in TABLES if self.has(t)}


# --------------------------------------------------------------------------- normalisation
def _norm_header(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(h).lower()).strip()


def normalize_table(table: str, raw: pd.DataFrame) -> pd.DataFrame:
    """Map a raw LinkedIn CSV frame onto the canonical schema."""
    spec = SCHEMA[table]
    out = pd.DataFrame(index=raw.index)
    headers = {_norm_header(c): c for c in raw.columns}
    for canon, names in ALIASES[table].items():
        src = next((headers[n] for n in names if n in headers), None)
        if src is None:  # tolerate 'Content Last Watched Date (if viewed)' style suffixes
            src = next(
                (orig for norm, orig in headers.items() if any(norm.startswith(n) for n in names)),
                None,
            )
        out[canon] = raw[src] if src is not None else pd.NA

    for c in spec["cols"]:
        if c not in out.columns:
            out[c] = pd.NA
    for c in spec["dates"]:
        out[c] = to_datetime(out[c])
    for c in spec["nums"]:
        out[c] = to_number(out[c]).astype("float64")
    for c in spec["cols"]:
        if c not in spec["dates"] and c not in spec["nums"]:
            out[c] = out[c].astype("object").where(out[c].notna(), "").map(
                lambda v: re.sub(r"[ \t]+", " ", str(v)).strip() if v != "" else ""
            )
    out = out[spec["cols"]].reset_index(drop=True)

    if table == "messages":
        out = out[out["date"].notna()]
    if table == "posts":
        out = out[out["date"].notna()]
    return out.reset_index(drop=True)


# --------------------------------------------------------------------------- dataset assembly
def infer_owner(messages: pd.DataFrame) -> str:
    """The account owner appears in (nearly) every conversation: pick the most
    widespread sender. Returns '' if there is no clear winner."""
    if messages.empty:
        return ""
    per = messages.groupby("sender")["conversation_id"].nunique().sort_values(ascending=False)
    if per.empty:
        return ""
    total = messages["conversation_id"].nunique()
    top, cnt = per.index[0], int(per.iloc[0])
    if total and cnt / total >= 0.5 and (len(per) == 1 or cnt > per.iloc[1]):
        return clean_name(top)
    return ""


def _set_direction(ds: Dataset) -> None:
    owner = name_key(ds.owner_name)
    m = ds.messages
    if not m.empty and owner:
        is_out = m["sender"].map(name_key) == owner
        m = m.copy()
        m["direction"] = is_out.map({True: "out", False: "in"})
        m["partner"] = [
            (r if d == "out" else s) for s, r, d in zip(m["sender"], m["recipient"], m["direction"])
        ]
        m["partner"] = m["partner"].map(clean_name)
        ds.messages = m
    inv = ds.invitations
    if not inv.empty and owner and inv["direction"].eq("").all():
        inv = inv.copy()
        inv["direction"] = (inv["sender"].map(name_key) == owner).map(
            {True: "OUTGOING", False: "INCOMING"}
        )
        ds.invitations = inv


def finalize_dataset(ds: Dataset) -> Dataset:
    """Resolve owner, direction/partner, dedupe and sort every table."""
    if not ds.owner_name:
        p = ds.profile
        ds.owner_name = clean_name(f"{p.get('first_name', '')} {p.get('last_name', '')}")
    if not ds.owner_name:
        ds.owner_name = infer_owner(ds.messages)
    _set_direction(ds)
    for t in TABLES:
        df = getattr(ds, t)
        if df.empty:
            continue
        keys = [k for k in SCHEMA[t]["dedupe"] if k in df.columns]
        df = df.drop_duplicates(subset=keys, keep="first")
        sort_col = next((c for c in SCHEMA[t]["dates"]), None)
        if sort_col:
            df = df.sort_values(sort_col, kind="stable")
        setattr(ds, t, df.reset_index(drop=True))
    return ds


def combine_datasets(*parts: Dataset) -> Dataset:
    """Merge several datasets (e.g. OAuth profile + export) and de-duplicate."""
    merged = Dataset()
    for p in parts:
        if p is None:
            continue
        for k, v in p.profile.items():
            if v and not merged.profile.get(k):
                merged.profile[k] = v
        merged.manual_stats.update({k: v for k, v in p.manual_stats.items() if v is not None})
        merged.sources += [s for s in p.sources if s not in merged.sources]
        merged.is_demo = merged.is_demo or p.is_demo
        merged.owner_name = merged.owner_name or p.owner_name
        merged.photo_bytes = merged.photo_bytes or p.photo_bytes
        for t in TABLES:
            cur, new = getattr(merged, t), getattr(p, t)
            if new.empty:
                continue
            setattr(merged, t, new.copy() if cur.empty else pd.concat([cur, new], ignore_index=True))
    return finalize_dataset(merged)
