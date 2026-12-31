from __future__ import annotations

import pandas as pd
import pytest

from connectors.data_normalizer import Dataset, combine_datasets, finalize_dataset
from connectors.linkedin_export import ExportError, parse_export
from tests.conftest import CONNECTIONS_CSV, MESSAGES_CSV, make_zip
from utils.helpers import to_datetime


def test_zip_parsing_recognises_tables_and_ignores_others(export_zip):
    ds, rep = parse_export([("x.zip", export_zip)])
    assert set(rep.recognised) >= {"connections", "messages", "posts", "profile", "positions"}
    assert "README.txt" not in rep.ignored  # non-CSV files are skipped silently
    assert ds.display_name == "Pat Example"


def test_individual_csv_upload():
    ds, rep = parse_export([("Connections.csv", CONNECTIONS_CSV.encode())])
    assert rep.recognised == {"connections": 3}
    assert len(ds.connections) == 3


def test_connections_preamble_skipped_and_email_dropped(dataset):
    assert "email" not in " ".join(dataset.connections.columns).lower()
    assert len(dataset.connections) == 3
    assert dataset.connections["connected_on"].notna().all()


def test_message_direction_and_partner(dataset):
    m = dataset.messages
    assert dataset.owner_name == "Pat Example"  # from Profile.csv
    c1 = m[m["conversation_id"] == "c1"]
    assert list(c1["direction"]) == ["in", "out"]
    assert set(c1["partner"]) == {"Sam Tester"}


def test_owner_inferred_without_profile():
    ds, _ = parse_export([("messages.csv", MESSAGES_CSV.encode())])
    assert ds.owner_name == "Pat Example"  # appears in every conversation


def test_date_formats():
    s = to_datetime(["2026-03-15 10:22:11 UTC", "15 Mar 2026", "Mar 2026", "2026", "garbage", ""])
    assert list(s.dt.strftime("%Y-%m-%d").fillna("NaT")) == ["2026-03-15", "2026-03-15", "2026-03-01", "2026-01-01", "NaT", "NaT"]


def test_missing_data_stays_missing(export_zip):
    ds, _ = parse_export([("Shares.csv", b"Date,ShareLink,ShareCommentary\n2026-01-01 00:00:00,l,hello\n")])
    assert ds.has("posts") and not ds.has("messages") and not ds.has("learning")
    assert ds.posts["impressions"].isna().all()  # never invented


def test_empty_or_unknown_files_rejected():
    with pytest.raises(ExportError):
        parse_export([("random.csv", b"a,b\n1,2\n")])
    with pytest.raises(ExportError):
        parse_export([])
    with pytest.raises(ExportError):
        parse_export([("bad.zip", b"PK\x03\x04 not really a zip")])


def test_zip_bomb_and_size_guard():
    big = make_zip({"messages.csv": "CONVERSATION ID,FROM,TO,DATE,CONTENT\n" + ("x," * 10) + "\n" * 5})
    with pytest.raises(ExportError):
        parse_export([("z.zip", big)], max_total_mb=0)


def test_zip_path_traversal_names_are_harmless():
    z = make_zip({"../../evil/Connections.csv": CONNECTIONS_CSV})
    ds, rep = parse_export([("z.zip", z)])  # read in memory only; never written to disk
    assert rep.recognised == {"connections": 3}


def test_dedupe_within_and_across_sources(export_zip):
    a, _ = parse_export([("x.zip", export_zip)])
    b, _ = parse_export([("x.zip", export_zip)])
    both = combine_datasets(a, b)
    assert len(both.messages) == len(a.messages)
    assert len(both.connections) == len(a.connections)
    assert len(both.posts) == len(a.posts)


def test_combine_api_profile_with_export(export_zip):
    from auth.linkedin_oauth import OAuthProfile
    from connectors.linkedin_api import profile_to_dataset

    api = profile_to_dataset(OAuthProfile("Pat", "Example", "https://media.licdn.com/x.jpg"))
    exp, _ = parse_export([("x.zip", export_zip)])
    both = combine_datasets(api, exp)
    assert both.display_name == "Pat Example"
    assert both.has("messages") and both.profile["picture_url"].endswith("x.jpg")
    assert len(both.sources) == 2


def test_duplicate_rows_removed_on_finalize():
    ds = Dataset()
    row = {"conversation_id": "c", "sender": "A", "recipient": "B", "date": pd.Timestamp("2026-01-01"),
           "subject": "", "content": "hi", "folder": "INBOX", "direction": "", "partner": ""}
    ds.messages = pd.DataFrame([row, row])
    ds.owner_name = "A"
    assert len(finalize_dataset(ds).messages) == 1
