"""Test helpers. All data here is synthetic."""
from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MESSAGES_CSV = (
    "CONVERSATION ID,CONVERSATION TITLE,FROM,SENDER PROFILE URL,TO,RECIPIENT PROFILE URLS,DATE,SUBJECT,CONTENT,FOLDER\n"
    'c1,,Sam Tester,https://x/1,Pat Example,https://x/2,2026-03-02 10:00:00 UTC,,"Hi Pat, can you refer me for job ID REF1001?",INBOX\n'
    'c1,,Pat Example,https://x/2,Sam Tester,https://x/1,2026-03-02 12:00:00 UTC,,"Sure, I have referred you.",INBOX\n'
    'c2,,Lee Sample,https://x/3,Pat Example,https://x/2,2026-03-10 09:00:00 UTC,,"Could you please review my CV?",INBOX\n'
    'c3,,Pat Example,https://x/2,Kim Demo,https://x/4,2025-12-20 09:00:00 UTC,,"Thanks for connecting",INBOX\n'
)
CONNECTIONS_CSV = (
    "Notes:\n\"When exporting your connection data, you may notice that some of the email addresses are missing.\"\n\n"
    "First Name,Last Name,URL,Email Address,Company,Position,Connected On\n"
    "Sam,Tester,https://x/9,sam@example.com,Acme,Engineer,05 Jan 2026\n"
    "Lee,Sample,https://x/8,,Globex,Recruiter,12 Feb 2026\n"
    "Old,Contact,https://x/7,,Initech,Manager,03 Mar 2025\n"
)
SHARES_CSV = (
    "Date,ShareLink,ShareCommentary,SharedUrl,MediaUrl,Visibility\n"
    '2026-01-15 08:00:00,https://x/p1,"Shipping our cloud migration lessons #cloud",,,MEMBER_NETWORK\n'
    '2026-02-20 08:00:00,https://x/p2,"Excited to share my certification! #milestone",,,MEMBER_NETWORK\n'
)
PROFILE_CSV = ("First Name,Last Name,Maiden Name,Address,Birth Date,Headline,Summary,Industry,Zip Code,Geo Location,"
               "Twitter Handles,Websites,Instant Messengers\nPat,Example,,,,Test Engineer,About me,Software,,Berlin,,,\n")
POSITIONS_CSV = ("Company Name,Title,Description,Location,Started On,Finished On\n"
                 "Acme,Engineer,,Berlin,Mar 2024,\nOldCo,Junior,,Berlin,Jan 2020,Feb 2024\n")


def make_zip(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return buf.getvalue()


@pytest.fixture
def export_zip() -> bytes:
    return make_zip({"Connections.csv": CONNECTIONS_CSV, "messages.csv": MESSAGES_CSV, "Shares.csv": SHARES_CSV,
                     "Profile.csv": PROFILE_CSV, "Positions.csv": POSITIONS_CSV, "README.txt": "ignore me"})


@pytest.fixture
def dataset(export_zip):
    from connectors.linkedin_export import parse_export

    ds, _ = parse_export([("linkedin.zip", export_zip)])
    return ds
