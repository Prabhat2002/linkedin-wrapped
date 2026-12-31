"""Multi-page ReportLab PDF with dynamic sections (only what is available)."""
from __future__ import annotations

import io
from xml.sax.saxutils import escape

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, Image, NextPageTemplate, PageBreak, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle)

from analysis.report_orchestrator import Report
from analysis.referral_analysis import STATE_LABELS
from config.settings import GOLD, NAVY, SAP_BLUE
from connectors.data_normalizer import Dataset
from reports.imaging import FONT_BOLD, FONT_ITALIC, FONT_REGULAR, circle_photo, initials_of
from utils import charts
from utils.helpers import NOT_ACCESSIBLE, fmt_int
from utils.privacy import mask_name

pdfmetrics.registerFont(TTFont("DV", FONT_REGULAR))
pdfmetrics.registerFont(TTFont("DV-B", FONT_BOLD))
pdfmetrics.registerFont(TTFont("DV-I", FONT_ITALIC))
pdfmetrics.registerFontFamily("DV", normal="DV", bold="DV-B", italic="DV-I", boldItalic="DV-B")

C_NAVY, C_BLUE, C_GOLD = colors.HexColor(NAVY), colors.HexColor(SAP_BLUE), colors.HexColor(GOLD)
C_INK, C_MUTED, C_LINE = colors.HexColor("#1D2B3F"), colors.HexColor("#5B6B82"), colors.HexColor("#DDE4EE")
PAGE_W, PAGE_H = A4
MARGIN = 1.8 * cm
CONTENT_W = PAGE_W - 2 * MARGIN

ST = {
    "h1": ParagraphStyle("h1", fontName="DV-B", fontSize=17, leading=21, textColor=C_NAVY, spaceBefore=4, spaceAfter=6),
    "h2": ParagraphStyle("h2", fontName="DV-B", fontSize=11, leading=14, textColor=C_BLUE, spaceBefore=8, spaceAfter=4),
    "body": ParagraphStyle("body", fontName="DV", fontSize=9, leading=13, textColor=C_INK),
    "small": ParagraphStyle("small", fontName="DV", fontSize=7.5, leading=10, textColor=C_MUTED),
    "cell": ParagraphStyle("cell", fontName="DV", fontSize=7.8, leading=10, textColor=C_INK),
    "cellh": ParagraphStyle("cellh", fontName="DV-B", fontSize=7.8, leading=10, textColor=colors.white),
    "kpiv": ParagraphStyle("kpiv", fontName="DV-B", fontSize=19, leading=22, textColor=C_NAVY, alignment=1),
    "kpil": ParagraphStyle("kpil", fontName="DV", fontSize=7.5, leading=9, textColor=C_MUTED, alignment=1),
    "story": ParagraphStyle("story", fontName="DV", fontSize=10.5, leading=15.5, textColor=C_INK),
    "bullet": ParagraphStyle("bullet", fontName="DV", fontSize=9, leading=13, textColor=C_INK, leftIndent=12, bulletIndent=2),
}


def P(text: str, style: str = "body") -> Paragraph:
    return Paragraph(escape(str(text)), ST[style])


def _img(png: bytes, width: float = CONTENT_W) -> Image:
    w, h = ImageReader(io.BytesIO(png)).getSize()
    return Image(io.BytesIO(png), width=width, height=width * h / w)


def _table(df: pd.DataFrame, col_widths: list[float] | None = None, max_rows: int = 12) -> Table:
    df = df.head(max_rows)
    data = [[Paragraph(escape(str(c)), ST["cellh"]) for c in df.columns]]
    for row in df.itertuples(index=False):
        data.append([Paragraph(escape("" if pd.isna(v) else str(v)), ST["cell"]) for v in row])
    t = Table(data, colWidths=col_widths, repeatRows=1, hAlign="LEFT")
    style = [("BACKGROUND", (0, 0), (-1, 0), C_NAVY), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("LINEBELOW", (0, 0), (-1, -1), 0.4, C_LINE), ("TOPPADDING", (0, 0), (-1, -1), 3),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    style += [("BACKGROUND", (0, i), (-1, i), colors.HexColor("#F4F7FB")) for i in range(2, len(data), 2)]
    t.setStyle(TableStyle(style))
    return t


def _kpi_grid(kpis: list[tuple[str, str]], per_row: int = 3) -> Table | None:
    if not kpis:
        return None
    cells = [[P(v, "kpiv"), P(l.upper(), "kpil")] for l, v in kpis]
    rows = []
    for i in range(0, len(cells), per_row):
        chunk = cells[i:i + per_row]
        rows.append([Table([[c[0]], [c[1]]], colWidths=[CONTENT_W / per_row - 8]) for c in chunk]
                    + [""] * (per_row - len(chunk)))
    t = Table(rows, colWidths=[CONTENT_W / per_row] * per_row, hAlign="LEFT")
    st = [("BOX", (0, 0), (-1, -1), 0, colors.white)]
    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            if cell != "":
                st += [("BACKGROUND", (c, r), (c, r), colors.HexColor("#F1F5FA")),
                       ("LINEABOVE", (c, r), (c, r), 2, C_GOLD), ("TOPPADDING", (c, r), (c, r), 8),
                       ("BOTTOMPADDING", (c, r), (c, r), 8)]
    st += [("INNERGRID", (0, 0), (-1, -1), 6, colors.white)]
    t.setStyle(TableStyle(st))
    return t


class _Doc(BaseDocTemplate):
    def __init__(self, buf, report: Report, ds: Dataset, **kw):
        super().__init__(buf, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=2.0 * cm,
                         bottomMargin=1.8 * cm, title="LinkedIn Wrapped", author="LinkedIn Wrapped", **kw)
        self.report, self.ds = report, ds
        cover = Frame(0, 0, PAGE_W, PAGE_H, id="cover", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
        body = Frame(MARGIN, self.bottomMargin, CONTENT_W, PAGE_H - self.topMargin - self.bottomMargin, id="body",
                     leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
        self.addPageTemplates([PageTemplate("cover", [cover], onPage=self._cover),
                               PageTemplate("body", [body], onPage=self._body)])

    def _cover(self, c, doc):
        r, ds = self.report, self.ds
        c.saveState()
        c.setFillColor(C_NAVY)
        c.rect(0, 0, PAGE_W, PAGE_H, stroke=0, fill=1)
        c.setFillColor(C_BLUE)
        c.circle(PAGE_W * 0.92, PAGE_H * 0.86, 190, stroke=0, fill=1)
        c.setFillColor(colors.HexColor("#12294A"))
        c.circle(PAGE_W * 0.1, PAGE_H * 0.12, 230, stroke=0, fill=1)
        c.setFillColor(C_GOLD)
        c.rect(MARGIN, PAGE_H - 4.2 * cm, 2.2 * cm, 3, stroke=0, fill=1)
        c.setFont("DV-B", 11)
        c.drawString(MARGIN, PAGE_H - 3.7 * cm, "LINKEDIN WRAPPED")
        c.setFillColor(colors.white)
        c.setFont("DV-B", 38)
        c.drawString(MARGIN, PAGE_H - 7.4 * cm, r.config.period.label)
        c.setFont("DV", 14)
        c.setFillColor(colors.HexColor("#B9C7DD"))
        c.drawString(MARGIN, PAGE_H - 8.5 * cm, "Your professional year, uncovered.")
        av = circle_photo(ds.photo_bytes, initials_of(ds.display_name), 360, "#0A6ED1", "#FFFFFF", ring="#F0AB00")
        buf = io.BytesIO()
        av.save(buf, "PNG")
        buf.seek(0)
        c.drawImage(ImageReader(buf), MARGIN, PAGE_H * 0.36, width=4.2 * cm, height=4.2 * cm, mask="auto")
        c.setFillColor(colors.white)
        c.setFont("DV-B", 22)
        c.drawString(MARGIN + 5 * cm, PAGE_H * 0.36 + 2.5 * cm, ds.display_name or "Your name")
        c.setFont("DV", 10.5)
        c.setFillColor(colors.HexColor("#B9C7DD"))
        head = (ds.profile.get("headline") or "")[:70]
        if head:
            c.drawString(MARGIN + 5 * cm, PAGE_H * 0.36 + 1.6 * cm, head)
        c.setFont("DV", 8.5)
        c.drawString(MARGIN, 2.2 * cm, f"Report v{r.version}  |  generated {r.created_at:%d %b %Y}  |  "
                                       "unofficial - not affiliated with LinkedIn")
        if ds.is_demo:
            c.setFillColor(C_GOLD)
            c.roundRect(MARGIN, PAGE_H * 0.27, 7.6 * cm, 0.9 * cm, 6, stroke=0, fill=1)
            c.setFillColor(C_NAVY)
            c.setFont("DV-B", 9)
            c.drawString(MARGIN + 0.4 * cm, PAGE_H * 0.27 + 0.32 * cm, "DEMO DATA - fictional person")
        c.restoreState()

    def _body(self, c, doc):
        c.saveState()
        c.setFillColor(C_NAVY)
        c.rect(0, PAGE_H - 0.9 * cm, PAGE_W, 0.9 * cm, stroke=0, fill=1)
        c.setFillColor(C_GOLD)
        c.rect(0, PAGE_H - 0.9 * cm, 2.2 * cm, 0.9 * cm, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("DV-B", 8)
        c.drawString(MARGIN, PAGE_H - 0.58 * cm, "LINKEDIN WRAPPED")
        c.setFont("DV", 8)
        c.drawRightString(PAGE_W - MARGIN, PAGE_H - 0.58 * cm, self.report.config.period.label)
        c.setFillColor(C_MUTED)
        c.setFont("DV", 7)
        c.drawString(MARGIN, 1.0 * cm, "Computed from the data you provided. Unofficial; not affiliated with LinkedIn.")
        c.drawRightString(PAGE_W - MARGIN, 1.0 * cm, f"Page {doc.page}")
        c.restoreState()


# ----------------------------------------------------------------------------- sections
def _disp(name: str, show: bool) -> str:
    return name if show else mask_name(name)


def _section_overview(r: Report) -> list:
    out: list = [P("Your year at a glance", "h1")]
    grid = _kpi_grid(r.kpis)
    if grid is not None:
        out += [grid, Spacer(1, 10)]
    n = r.narrative
    out += [P(n.headline, "h2"), P(n.story, "story"), Spacer(1, 6)]
    if n.insights:
        out.append(P("Key insights", "h2"))
        for ins in n.insights:
            out.append(Paragraph(f"<b>{escape(ins.title)}</b> - {escape(ins.text)}", ST["bullet"], bulletText="\u2022"))
            out.append(Spacer(1, 2))
    if n.source == "ai":
        out.append(P("Narrative written by an AI model from computed facts; every figure was checked against your data.", "small"))
    return out


def _section_content(r: Report) -> list:
    res = r.results["content"]
    out = [P("Content & engagement", "h1")]
    m = res.metrics
    out.append(P(f"{m.get('posts', 0)} posts, {fmt_int(m.get('comments_made', 0))} comments written and "
                 f"{fmt_int(m.get('reactions_given', 0))} reactions given in {r.config.period.label}."))
    pm = res.tables.get("posts_by_month")
    if pm is not None and m.get("posts"):
        out.append(_img(charts.mpl_monthly_bar(pm, "Posts per month")))
    if "top_posts" in res.tables:
        out += [P("Top posts by impressions", "h2"), _table(res.tables["top_posts"].rename(columns={"date": "Date", "post": "Post", "impressions": "Impressions", "category": "Topic"}), [2.2 * cm, 9.5 * cm, 2.4 * cm, 3.1 * cm])]
    elif m.get("impressions_note"):
        out.append(P(m["impressions_note"], "small"))
    cats = res.tables.get("categories")
    if cats is not None and not cats.empty:
        out.append(_img(charts.mpl_donut(cats["category"], cats["posts"], "Post topics"), width=11 * cm))
    rt = res.tables.get("reactions_by_type")
    if rt is not None and not rt.empty:
        out.append(_img(charts.mpl_hbar(rt, "type", "count", "Reactions you gave, by type", "#F0AB00"), width=12 * cm))
    return out


def _section_network(r: Report) -> list:
    res = r.results["network"]
    m = res.metrics
    out = [P("Network growth", "h1")]
    parts = []
    if "new_connections" in m:
        parts.append(f"{fmt_int(m['new_connections'])} new connections")
    if m.get("invitations_sent") is not None:
        parts.append(f"{m.get('invitations_sent', 0)} invitations sent / {m.get('invitations_received', 0)} received")
    if m.get("endorsements_received"):
        parts.append(f"{m['endorsements_received']} endorsements")
    out.append(P(" | ".join(parts) + "."))
    if "cumulative" in res.tables and len(res.tables["cumulative"]):
        out.append(_img(charts.mpl_line(res.tables["cumulative"], "connections", "Total connections over time")))
    if "connections_by_month" in res.tables and m.get("new_connections"):
        out.append(_img(charts.mpl_monthly_bar(res.tables["connections_by_month"], "New connections per month", "#4DA3FF")))
    rm = res.tables.get("role_mix")
    if rm is not None and not rm.empty:
        out.append(_img(charts.mpl_hbar(rm, "role group", "connections", "Who you connected with (by role)"), width=12 * cm))
    tc = res.tables.get("top_companies")
    if tc is not None and not tc.empty:
        out.append(_img(charts.mpl_hbar(tc, "company", "new connections", "Top companies among new connections", "#3FB68B"), width=12 * cm))
    return out


def _section_inbox(r: Report) -> list:
    res = r.results["inbox"]
    m = res.metrics
    out = [P("Messages & conversations", "h1")]
    if not m.get("messages"):
        return out + [P(res.message or "No messages in this period.")]
    line = f"{fmt_int(m['messages'])} messages across {fmt_int(m['conversations'])} conversations."
    if "sent" in m:
        line += f" You sent {fmt_int(m['sent'])} and received {fmt_int(m['received'])}."
    if "median_reply_hours" in m:
        line += f" Median reply time: {m['median_reply_hours']:g} hours ({m['replied_within_24h_pct']}% within 24h)."
    out.append(P(line))
    if "messages_by_month" in res.tables:
        d = res.tables["messages_by_month"].rename(columns={"count": "count"})
        out.append(_img(charts.mpl_monthly_bar(d, "Messages per month", "#0A6ED1")))
    if "heatmap" in res.tables:
        out.append(_img(charts.mpl_heatmap(res.tables["heatmap"], "When you message (weekday x hour, UTC)")))
    out.append(P("LinkedIn exports do not include read/unread status, so this report never claims a message is unread.", "small"))
    return out


def _section_referral(r: Report) -> list:
    res = r.results["referral"]
    m = res.metrics
    out = [P("Referral requests", "h1")]
    if not m.get("asked"):
        return out + [P(res.message or "No referral requests found.")]
    out.append(P(f"{m['asked']} people asked you for a referral; you replied to {m['replied']}. "
                 f"{m['submitted_or_further']} threads state the referral was submitted "
                 f"({m['confirmed_in_chat']} also mention a confirmation); {m['no_reply']} have no reply from you."))
    out.append(_img(charts.mpl_funnel(res.tables["funnel"], "Referral funnel")))
    out.append(P("Promised, submitted and confirmed are different things: this is based on wording in your chats and is "
                 "not verified against any company referral portal.", "small"))
    bs = res.tables["by_state"]
    out.append(_table(bs.rename(columns={"status": "Status", "threads": "Threads"}), [12.5 * cm, 3 * cm]))
    return out


def _section_career(r: Report) -> list:
    out = [P("Career & learning", "h1")]
    if r.available("career"):
        res = r.results["career"]
        m = res.metrics
        if m.get("current_role"):
            tenure = f" ({m['current_tenure_years']} years)" if "current_tenure_years" in m else ""
            out.append(P(f"Current role: {m['current_role']}{tenure}."))
        if m.get("new_roles"):
            out.append(P("New roles in this period: " + "; ".join(m["new_roles"]) + "."))
        if "certifications" in res.tables:
            out += [P("Certifications earned", "h2"), _table(res.tables["certifications"].rename(columns={"name": "Certification", "authority": "Issuer", "started": "Earned"}), [8 * cm, 6 * cm, 3 * cm])]
        if "timeline" in res.tables:
            tl = res.tables["timeline"].rename(columns={"title": "Title", "company": "Company", "started": "Started", "finished": "Finished", "tenure_years": "Years"})
            out += [P("Experience timeline", "h2"), _table(tl, [5.5 * cm, 5 * cm, 2.3 * cm, 2.3 * cm, 1.9 * cm])]
    if r.available("learning") and r.results["learning"].metrics.get("items"):
        lm = r.results["learning"].metrics
        out += [P("LinkedIn Learning", "h2"),
                P(f"{lm['items']} items, {lm['completed']} completed ({lm['completion_rate_pct']}%).")]
        bt = r.results["learning"].tables.get("by_type")
        if bt is not None and not bt.empty:
            out.append(_img(charts.mpl_hbar(bt, "type", "items", "Learning by type", "#9B8CFF"), width=11 * cm))
    return out


def _section_custom(r: Report) -> list:
    res = r.results["custom"]
    out = [P("Your custom questions", "h1")]
    if r.config.instruction:
        out.append(P(f"Instruction: {r.config.instruction[:300]}", "small"))
    out.append(_table(res.tables["terms"]))
    return out


def _section_missed(r: Report) -> list:
    show = r.config.include_names
    out = [P("Things you might have missed", "h1")]
    if r.narrative.missed_summary:
        out.append(P(r.narrative.missed_summary))
    out.append(P("Based on the last message in each conversation. LinkedIn does not export read status, so 'waiting' "
                 "means the other person wrote last - not that you have not seen it.", "small"))
    rows = [(i.label, _disp(i.partner, show), i.last_date.strftime("%d %b %Y") if i.last_date else "-", f"{i.days}d")
            for i in r.missed[:15]]
    out += [Spacer(1, 4), _table(pd.DataFrame(rows, columns=["Type", "Contact", "Last message", "Age"]),
                                 [7.2 * cm, 4 * cm, 3.4 * cm, 1.6 * cm], max_rows=15)]
    if not show:
        out.append(P("Contact names are hidden (initials only) to keep this report safe to share.", "small"))
    return out


def _section_method(r: Report, ds: Dataset) -> list:
    out = [P("About this report", "h1"),
           P("Data sources: " + (", ".join(ds.sources) or "none") + ("  (DEMO - synthetic data)" if ds.is_demo else "") + "."),
           Spacer(1, 4),
           P("All figures are computed with code from the data you supplied. An AI model, when enabled, only phrases the "
             "story and each statement it makes is checked against those figures.")]
    missing = [res.title for res in r.results.values() if not res.available and res.module != "referral"]
    if missing:
        out += [Spacer(1, 6), P("Sections not available", "h2"),
                P(", ".join(missing) + ". " + NOT_ACCESSIBLE)]
    out += [Spacer(1, 8), P("This is an unofficial tool and is not affiliated with, endorsed by or sponsored by LinkedIn.", "small")]
    return out


def generate_pdf(report: Report, ds: Dataset) -> bytes:
    buf = io.BytesIO()
    doc = _Doc(buf, report, ds)
    # Page 1 is the full-bleed cover drawn by the "cover" template; the story starts on page 2.
    story: list = [Spacer(1, 1), NextPageTemplate("body"), PageBreak()]
    story += _section_overview(report)
    builders = [("content", _section_content), ("network", _section_network), ("inbox", _section_inbox),
                ("referral", _section_referral), ("career", _section_career), ("custom", _section_custom)]
    for key, fn in builders:
        if key == "career":
            if not (report.available("career") or report.available("learning")):
                continue
        elif not report.available(key):
            continue
        story.append(PageBreak())
        story += fn(report)
    if report.missed:
        story.append(PageBreak())
        story += _section_missed(report)
    story.append(PageBreak())
    story += _section_method(report, ds)
    doc.build(story)
    return buf.getvalue()

