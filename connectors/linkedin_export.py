"""Parse a LinkedIn "Get a copy of your data" export (ZIP or individual CSVs).

Security: files are read in memory only (never extracted to disk), path names are
ignored, only ``.csv`` members are read, and zip-bomb ratios/sizes are enforced.
Email addresses are dropped at parse time - they are not needed for any analysis.
"""
from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field

import pandas as pd

from connectors.data_normalizer import Dataset, finalize_dataset, normalize_table
from utils.helpers import clean_name

FILE_TO_TABLE = {
    "connections": "connections",
    "messages": "messages",
    "shares": "posts",
    "comments": "comments",
    "reactions": "reactions",
    "positions": "positions",
    "education": "education",
    "certifications": "certifications",
    "skills": "skills",
    "learning": "learning",
    "invitations": "invitations",
    "endorsement_received_info": "endorsements",
    "profile": "profile",
}
# First header token per file, used to skip LinkedIn's "Notes:" preambles.
HEADER_HINT = {"connections": "first name", "messages": "conversation id"}

MAX_MEMBER_BYTES = 300 * 1024 * 1024
MAX_RATIO = 100  # compressed -> uncompressed


class ExportError(ValueError):
    """User-presentable export parsing problem."""


@dataclass
class ParseReport:
    recognised: dict[str, int] = field(default_factory=dict)  # table -> rows
    ignored: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _stem(filename: str) -> str:
    base = re.split(r"[\\/]", filename)[-1]
    base = re.sub(r"\.csv$", "", base, flags=re.I)
    return re.sub(r"[^a-z0-9]+", "_", base.lower()).strip("_")


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


def read_csv_bytes(data: bytes, hint: str | None = None) -> pd.DataFrame:
    text = _decode(data)
    if hint:
        lines = text.splitlines()
        for i, line in enumerate(lines[:40]):
            if line.lower().lstrip("\ufeff").startswith(hint):
                text = "\n".join(lines[i:])
                break
    if not text.strip():
        return pd.DataFrame()
    try:
        return pd.read_csv(
            io.StringIO(text), dtype=str, keep_default_na=False, on_bad_lines="skip",
            engine="python",
        )
    except (pd.errors.ParserError, pd.errors.EmptyDataError):
        return pd.DataFrame()


def _iter_zip(data: bytes, max_total_mb: int):
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ExportError("That file is not a valid ZIP archive.") from exc
    infos = [i for i in zf.infolist() if not i.is_dir()]
    total = sum(i.file_size for i in infos)
    if total > max_total_mb * 1024 * 1024:
        raise ExportError("The archive is too large once unpacked.")
    for info in infos:
        if not info.filename.lower().endswith(".csv"):
            continue
        if info.file_size > MAX_MEMBER_BYTES:
            raise ExportError(f"{_stem(info.filename)} is unreasonably large.")
        if info.compress_size and info.file_size / info.compress_size > MAX_RATIO and info.file_size > 20_000_000:
            raise ExportError("The archive looks like a decompression bomb and was rejected.")
        yield info.filename, zf.read(info)


def parse_export(
    files: list[tuple[str, bytes]], *, owner_name: str = "", max_total_mb: int = 600
) -> tuple[Dataset, ParseReport]:
    """`files` = [(filename, bytes)]; ZIPs are expanded in memory."""
    if not files:
        raise ExportError("No files were provided.")
    members: list[tuple[str, bytes]] = []
    for name, data in files:
        if name.lower().endswith(".zip") or data[:2] == b"PK":
            members.extend(_iter_zip(data, max_total_mb))
        else:
            members.append((name, data))

    ds = Dataset(owner_name=clean_name(owner_name), sources=["LinkedIn data export"])
    report = ParseReport()
    for name, data in members:
        key = _stem(name)
        table = FILE_TO_TABLE.get(key)
        if table is None:
            report.ignored.append(re.split(r"[\\/]", name)[-1])
            continue
        raw = read_csv_bytes(data, HEADER_HINT.get(key))
        if raw.empty:
            report.warnings.append(f"{key}: empty or unreadable")
            continue
        if table == "profile":
            row = raw.iloc[0]
            lowered = {re.sub(r"[^a-z]+", "", c.lower()): str(v).strip() for c, v in row.items()}
            ds.profile = {
                "first_name": lowered.get("firstname", ""),
                "last_name": lowered.get("lastname", ""),
                "headline": lowered.get("headline", ""),
                "summary": lowered.get("summary", ""),
                "industry": lowered.get("industry", ""),
                "location": lowered.get("geolocation", "") or lowered.get("address", ""),
            }
            report.recognised["profile"] = 1
            continue
        norm = normalize_table(table, raw)
        if norm.empty:
            report.warnings.append(f"{key}: no usable rows")
            continue
        existing = getattr(ds, table)
        setattr(ds, table, norm if existing.empty else pd.concat([existing, norm], ignore_index=True))
        report.recognised[table] = report.recognised.get(table, 0) + len(norm)

    if not report.recognised:
        raise ExportError(
            "No LinkedIn export files were recognised. Expected files such as Connections.csv, "
            "messages.csv, Shares.csv, Profile.csv."
        )
    return finalize_dataset(ds), report
