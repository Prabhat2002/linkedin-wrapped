from __future__ import annotations

import io
from datetime import date

import pytest
from PIL import Image

from analysis.discovery_engine import Narrative, allowed_numbers, numbers_in, validate_narrative
from analysis.facts import Fact
from analysis.llm_client import LLMClient, LLMError
from analysis.report_orchestrator import ReportConfig, build_report, select_modules
from connectors.demo_data import build_demo_dataset
from reports.infographic_generator import STYLE_NAMES, render_infographic
from reports.pdf_generator import generate_pdf
from utils.privacy import RedactingFilter, delete_session_data, mask_name, redact
from utils.validators import resolve_period

TODAY = date(2026, 12, 31)


def _report(ds=None, instruction="", **kw):
    ds = ds or build_demo_dataset(TODAY)
    cfg = ReportConfig(period=resolve_period("calendar_year", today=TODAY, year=2026), instruction=instruction, **kw)
    return ds, build_report(ds, cfg, today=TODAY)


# ---------------------------------------------------------------- demo mode / modules
def test_demo_dataset_is_flagged_and_synthetic():
    ds = build_demo_dataset(TODAY)
    assert ds.is_demo and "DEMO" in ds.profile["headline"] and ds.owner_name == "Alex Morgan"
    assert ds.sources == ["Synthetic demo data"]


def test_demo_is_deterministic():
    a, b = build_demo_dataset(TODAY), build_demo_dataset(TODAY)
    assert a.messages["content"].tolist() == b.messages["content"].tolist()


def test_period_filtering_excludes_other_years():
    ds = build_demo_dataset(TODAY)
    cfg = ReportConfig(period=resolve_period("calendar_year", today=TODAY, year=2024))
    r = build_report(ds, cfg, today=TODAY)
    assert r.results["inbox"].metrics["messages"] == 0
    assert r.results["content"].metrics["posts"] == 0


def test_module_selection():
    p = resolve_period("calendar_year", today=TODAY, year=2026)
    assert "network" in select_modules(ReportConfig(period=p, analyse_all=True))
    only = select_modules(ReportConfig(period=p, analyse_all=False, categories=["Network"]))
    assert only == ["profile", "network"]
    by_text = select_modules(ReportConfig(period=p, analyse_all=False, instruction="which conversations did I forget to reply to"))
    assert "inbox" in by_text and "network" not in by_text


def test_unavailable_sections_say_not_accessible():
    from connectors.data_normalizer import Dataset

    ds = Dataset(profile={"first_name": "Only", "last_name": "Oauth"}, sources=["LinkedIn sign-in"])
    _, r = _report(ds)
    assert r.results["inbox"].available is False and "Not accessible" in r.results["inbox"].message
    assert r.available("profile")


def test_quoted_terms_are_counted():
    _, r = _report(instruction='mentions of "cloud" please')
    t = r.results["custom"].tables["terms"].iloc[0]
    assert t["term"] == "cloud" and t["posts"] > 0


def test_missed_items_never_say_unread():
    _, r = _report()
    assert r.missed
    text = " ".join(f.detail + f.title for f in r.facts) + " ".join(m.label for m in r.missed)
    assert "unread" not in text.lower()


def test_followup_versions_reuse_dataset():
    ds, v1 = _report()
    from dataclasses import replace

    cfg2 = replace(v1.config, instruction="referral status", analyse_all=False)
    v2 = build_report(ds, cfg2, today=TODAY, version=2)
    assert v2.version == 2 and v2.available("referral") and not v2.available("network") if "network" in v2.results else True


# ---------------------------------------------------------------- anti-hallucination guard
FACTS = [Fact("a", "inbox", "Volume", "59 messages across 28 conversations", 59), Fact("b", "content", "Posts", "22 posts", 22)]


def test_numbers_helpers():
    assert numbers_in("85,498 views, 12.50%, 7") == {"85498", "12.5", "7"}
    assert {"59", "28", "22"} <= allowed_numbers(FACTS)


def test_validate_accepts_grounded_narrative():
    raw = {"headline": "A busy year", "story": "You wrote 59 messages and 22 posts across the year.",
           "insights": [{"title": "Volume", "text": "59 messages in 28 conversations.", "evidence_ids": ["a"]}]}
    n, notes = validate_narrative(raw, FACTS)
    assert n and n.source == "ai" and len(n.insights) == 1


def test_validate_rejects_invented_number_in_story():
    raw = {"headline": "Wow", "story": "You wrote 5900 messages this year, a huge amount.", "insights": []}
    n, notes = validate_narrative(raw, FACTS)
    assert n is None and notes


def test_validate_drops_insights_with_unknown_evidence_or_numbers():
    raw = {"headline": "A busy year", "story": "You were quite active with 59 messages.",
           "insights": [{"title": "Fake", "text": "You made 400 posts overall.", "evidence_ids": ["a"]},
                        {"title": "Ghost", "text": "This cites a missing fact.", "evidence_ids": ["zzz"]},
                        {"title": "Good one", "text": "22 posts were published.", "evidence_ids": ["b"]}]}
    n, notes = validate_narrative(raw, FACTS)
    assert [i.title for i in n.insights] == ["Good one"]
    assert any("dropped" in x for x in notes)


def test_llm_failure_falls_back_to_rules():
    class Boom:
        def post(self, *a, **k):
            raise __import__("requests").ConnectionError("boom key=gsk_abc")

    ds = build_demo_dataset(TODAY)
    cfg = ReportConfig(period=resolve_period("calendar_year", today=TODAY, year=2026), use_ai=True)
    client = LLMClient("https://x", "gsk_secret", "m", http=Boom())
    r = build_report(ds, cfg, today=TODAY, llm=client)
    assert r.narrative.source == "rules" and any("unavailable" in n.lower() for n in r.narrative.notes)
    assert "gsk_secret" not in repr(client) and "gsk_secret" not in " ".join(r.narrative.notes)


def test_llm_payload_excludes_pii_facts_and_snippets_without_consent():
    from analysis.discovery_engine import build_llm_payload
    from analysis.facts import AnalysisContext

    ds, r = _report()
    ctx = AnalysisContext(ds=ds, period=r.config.period, today=TODAY)
    payload = build_llm_payload(r.facts, ctx, r.missed, include_snippets=False)
    assert "snippets" not in payload
    assert all(f["id"] not in ("network.company",) for f in payload["facts"])
    with_s = build_llm_payload(r.facts, ctx, r.missed, include_snippets=True)
    assert "Alex" not in str(with_s) and all(s["contact"].startswith("Contact") for s in with_s["snippets"])


def test_ai_path_with_valid_response_is_used():
    class Http:
        def post(self, *a, **k):
            import json

            class R:
                status_code = 200

                def json(self_inner):
                    return {"choices": [{"message": {"content": json.dumps({
                        "headline": "Your 2026 in motion", "story": "A year full of conversations and posts to be proud of.",
                        "insights": [{"title": "Messaging", "text": "Messages were your main channel.", "evidence_ids": ["inbox.volume"]},
                                     {"title": "Posting", "text": "You kept posting consistently.", "evidence_ids": ["content.posts"]}],
                        "missed_summary": "Some conversations are waiting."})}}]}
            return R()

    ds = build_demo_dataset(TODAY)
    cfg = ReportConfig(period=resolve_period("calendar_year", today=TODAY, year=2026), use_ai=True)
    r = build_report(ds, cfg, today=TODAY, llm=LLMClient("https://x", "k", "m", http=Http()))
    assert r.narrative.source == "ai" and r.narrative.headline == "Your 2026 in motion"


# ---------------------------------------------------------------- reports
def test_pdf_generation_multi_page_and_valid():
    ds, r = _report(instruction='referral and "cloud"')
    pdf = generate_pdf(r, ds)
    assert pdf.startswith(b"%PDF") and len(pdf) > 20_000
    assert pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page ") >= 5


def test_pdf_hides_names_by_default():
    ds, r = _report()
    pdf = generate_pdf(r, ds)
    first = ds.messages.loc[ds.messages["direction"] == "in", "partner"].iloc[0]
    assert first.split()[0].encode() not in pdf  # names are never embedded in plain text streams unless shown
    # initials only
    assert mask_name("Priya Shah") == "P. S."


def test_pdf_with_sparse_data_still_builds():
    from connectors.data_normalizer import Dataset

    ds = Dataset(profile={"first_name": "Only", "last_name": "Oauth"}, sources=["LinkedIn sign-in"])
    ds, r = _report(ds)
    assert generate_pdf(r, ds).startswith(b"%PDF")


@pytest.mark.parametrize("style", STYLE_NAMES)
def test_infographic_png_is_high_res_portrait(style):
    ds, r = _report()
    png = render_infographic(r, ds, style, scale=2)
    im = Image.open(io.BytesIO(png))
    assert im.size == (2160, 3840) and im.size[1] > im.size[0]


def test_infographic_uses_photo_and_survives_bad_photo():
    ds, r = _report()
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), "#ff0000").save(buf, "PNG")
    ds.photo_bytes = buf.getvalue()
    assert render_infographic(r, ds, scale=1)
    ds.photo_bytes = b"not an image"
    assert render_infographic(r, ds, scale=1)  # falls back to initials


# ---------------------------------------------------------------- privacy / session
def test_redaction():
    out = redact("mail me at a.b@example.com or +91 98765 43210 see https://x.io/y")
    assert "example.com" not in out and "98765" not in out and "x.io" not in out


def test_log_filter_scrubs_secrets():
    import logging

    rec = logging.LogRecord("t", logging.INFO, "", 0, "Authorization: Bearer abc.def code=XYZ key gsk_ABC123", None, None)
    RedactingFilter().filter(rec)
    assert "abc.def" not in rec.msg and "XYZ" not in rec.msg and "gsk_ABC123" not in rec.msg


def test_delete_session_data():
    state = {"ds_api": 1, "reports": [1], "stage": "dashboard"}
    assert delete_session_data(state) == 3 and state == {}


def test_llm_client_error_text_has_no_key():
    class Http:
        def post(self, *a, **k):
            class R:
                status_code = 401

            return R()

    with pytest.raises(LLMError) as e:
        LLMClient("https://x", "gsk_supersecret", "m", http=Http()).chat_json("s", "u")
    assert "gsk_supersecret" not in str(e.value)
