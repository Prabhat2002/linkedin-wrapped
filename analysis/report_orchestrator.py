"""Runs the selected analysis modules and assembles a versioned Report."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from analysis.career_analysis import analyse_career, analyse_learning
from analysis.content_analysis import analyse_content
from analysis.custom_analysis import analyse_search_terms, parse_instruction
from analysis.discovery_engine import MissedItem, Narrative, build_narrative, find_missed, missed_facts
from analysis.facts import AnalysisContext, AnalysisResult, Fact
from analysis.inbox_analysis import analyse_inbox
from analysis.llm_client import LLMClient
from analysis.networking_analysis import analyse_network
from analysis.profile_analysis import analyse_profile
from analysis.referral_analysis import analyse_referrals
from connectors.data_normalizer import Dataset
from utils.helpers import fmt_int
from utils.validators import DateRange, clean_instruction

CATEGORY_MODULES = {
    "Profile": ["profile"],
    "Content & engagement": ["content"],
    "Network": ["network"],
    "Messages & inbox": ["inbox"],
    "Referrals": ["referral"],
    "Career & learning": ["career", "learning"],
}
ANALYSERS = {
    "profile": analyse_profile, "content": analyse_content, "network": analyse_network,
    "inbox": analyse_inbox, "referral": analyse_referrals, "career": analyse_career,
    "learning": analyse_learning,
}
MODULE_ORDER = ["profile", "content", "network", "inbox", "referral", "career", "learning"]


@dataclass
class ReportConfig:
    period: DateRange
    instruction: str = ""
    analyse_all: bool = True
    categories: list[str] = field(default_factory=list)
    use_ai: bool = False
    ai_snippets: bool = False
    include_names: bool = False  # contact names in PDF / PNG


@dataclass
class Report:
    version: int
    created_at: datetime
    config: ReportConfig
    results: dict[str, AnalysisResult]
    facts: list[Fact]
    missed: list[MissedItem]
    narrative: Narrative
    kpis: list[tuple[str, str]]
    title: str = ""

    def available(self, module: str) -> bool:
        r = self.results.get(module)
        return bool(r and r.available)


def select_modules(cfg: ReportConfig) -> list[str]:
    inst_mods, _, _ = parse_instruction(cfg.instruction)
    chosen = {m for c in cfg.categories for m in CATEGORY_MODULES.get(c, [])}
    if cfg.analyse_all or not (chosen or inst_mods):
        chosen = set(MODULE_ORDER)
    else:
        chosen |= inst_mods
    chosen.add("profile")
    return [m for m in MODULE_ORDER if m in chosen]


def compute_kpis(results: dict[str, AnalysisResult]) -> list[tuple[str, str]]:
    k: list[tuple[str, str]] = []
    g = lambda mod: results[mod].metrics if mod in results and results[mod].available else {}  # noqa: E731
    inbox, content, net, ref, career = g("inbox"), g("content"), g("network"), g("referral"), g("career")
    if inbox.get("messages"):
        k.append(("Messages", fmt_int(inbox["messages"])))
        k.append(("Conversations", fmt_int(inbox["conversations"])))
    if content.get("posts"):
        k.append(("Posts published", fmt_int(content["posts"])))
    if content.get("comments_made"):
        k.append(("Comments written", fmt_int(content["comments_made"])))
    if net.get("new_connections"):
        k.append(("New connections", fmt_int(net["new_connections"])))
    if ref.get("asked"):
        k.append(("Referral requests", fmt_int(ref["asked"])))
    if content.get("impressions_total"):
        k.append(("Post impressions", fmt_int(content["impressions_total"])))
    if career.get("certifications_in_period"):
        k.append(("Certifications", fmt_int(career["certifications_in_period"])))
    if inbox.get("median_reply_hours") is not None:
        k.append(("Median reply (hrs)", f"{inbox['median_reply_hours']:g}"))
    return k


def build_report(
    ds: Dataset, cfg: ReportConfig, *, today: date | None = None, llm: LLMClient | None = None,
    version: int = 1,
) -> Report:
    today = today or date.today()
    cfg.instruction = clean_instruction(cfg.instruction)
    _, asked_ref, terms = parse_instruction(cfg.instruction)
    ctx = AnalysisContext(ds=ds, period=cfg.period, today=today, instruction=cfg.instruction,
                          asked_for_referrals=asked_ref, search_terms=terms)
    results: dict[str, AnalysisResult] = {}
    for mod in select_modules(cfg):
        results[mod] = ANALYSERS[mod](ctx)
    custom = analyse_search_terms(ctx)
    if custom.available:
        results["custom"] = custom

    facts = [f for r in results.values() if r.available for f in r.facts]
    missed: list[MissedItem] = []
    if any(m in results for m in ("inbox", "referral")):
        missed = find_missed(ctx)
        facts += missed_facts(missed)

    narrative = build_narrative(facts, ctx, missed, name=ds.display_name, client=llm,
                                use_ai=cfg.use_ai, include_snippets=cfg.ai_snippets)
    return Report(version=version, created_at=datetime.now(), config=cfg, results=results, facts=facts,
                  missed=missed, narrative=narrative, kpis=compute_kpis(results),
                  title=f"{cfg.period.label}" + (f" - {cfg.instruction[:40]}" if cfg.instruction else ""))
