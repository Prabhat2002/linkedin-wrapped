"""High-resolution portrait PNG infographic (Pillow). Three visual styles."""
from __future__ import annotations

import io

from PIL import Image, ImageDraw

from analysis.report_orchestrator import Report
from connectors.data_normalizer import Dataset
from reports.imaging import circle_photo, initials_of, load_font, wrap_text
from utils.helpers import truncate

W, H = 1080, 1920
STYLES = {
    "Navy & Gold": dict(top="#0B1F3A", bottom="#12294A", panel="#17335C", text="#F3F6FB", muted="#9FB2CE",
                        accent="#F0AB00", accent2="#4DA3FF", on_accent="#0B1F3A"),
    "SAP Blue": dict(top="#0A6ED1", bottom="#07407A", panel="#0F5CAD", text="#FFFFFF", muted="#CFE3F8",
                     accent="#FFD166", accent2="#FFFFFF", on_accent="#07407A"),
    "Light Minimal": dict(top="#F7F9FC", bottom="#E8EEF7", panel="#FFFFFF", text="#0B1F3A", muted="#5B6B82",
                          accent="#0A6ED1", accent2="#F0AB00", on_accent="#FFFFFF"),
}
STYLE_NAMES = list(STYLES)


def _lerp(c1: str, c2: str, t: float) -> tuple[int, int, int]:
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))  # type: ignore[return-value]


def _spaced(d: ImageDraw.ImageDraw, xy, text, font, fill, spacing: int, center_w: int | None = None) -> None:
    total = sum(d.textlength(ch, font=font) + spacing for ch in text) - spacing
    x, y = xy
    if center_w:
        x = (center_w - total) / 2
    for ch in text:
        d.text((x, y), ch, font=font, fill=fill)
        x += d.textlength(ch, font=font) + spacing


def render_infographic(report: Report, ds: Dataset, style: str = "Navy & Gold", scale: int = 2,
                       show_name: bool = True) -> bytes:
    s = STYLES.get(style, STYLES["Navy & Gold"])
    k = scale
    img = Image.new("RGB", (W * k, H * k), s["top"])
    d = ImageDraw.Draw(img)
    for y in range(H * k):  # vertical gradient
        d.line([(0, y), (W * k, y)], fill=_lerp(s["top"], s["bottom"], y / (H * k)))

    # soft decorative circles
    over = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(over)
    od.ellipse(((W - 260) * k, -200 * k, (W + 340) * k, 400 * k), fill=(*_lerp(s["accent2"], s["accent2"], 0), 46))
    od.ellipse((-300 * k, (H - 420) * k, 340 * k, (H + 220) * k), fill=(*_lerp(s["accent"], s["accent"], 0), 26))
    img = Image.alpha_composite(img.convert("RGBA"), over).convert("RGB")
    d = ImageDraw.Draw(img)

    def F(bold: bool, size: int):
        return load_font(bold, size * k)

    # header
    _spaced(d, (0, 70 * k), "LINKEDIN WRAPPED", F(True, 30), s["accent"], 6 * k, center_w=W * k)
    label = report.config.period.label
    f_big = F(True, 112 if len(label) <= 6 else 64)
    d.text(((W * k - d.textlength(label, font=f_big)) / 2, 120 * k), label, font=f_big, fill=s["text"])

    # avatar + name
    av = circle_photo(ds.photo_bytes, initials_of(ds.display_name), 250 * k, s["accent2"], s["on_accent"], ring=s["accent"])
    img.paste(av, ((W * k - 250 * k) // 2, 300 * k), av)
    d = ImageDraw.Draw(img)
    y = 575
    if show_name and ds.display_name:
        f = F(True, 52)
        d.text(((W * k - d.textlength(ds.display_name, font=f)) / 2, y * k), ds.display_name, font=f, fill=s["text"])
        y += 70
        head = ds.profile.get("headline", "")
        if head:
            f = F(False, 26)
            for line in wrap_text(d, head, f, 860 * k, 2):
                d.text(((W * k - d.textlength(line, font=f)) / 2, y * k), line, font=f, fill=s["muted"])
                y += 36
    y = max(y + 20, 745)

    # KPI tiles (max 6, two columns)
    kpis = report.kpis[:6]
    tile_w, tile_h, gap = 470, 158, 24
    x0 = (W - (2 * tile_w + gap)) // 2
    for i, (lab, val) in enumerate(kpis):
        r, c = divmod(i, 2)
        x, ty = x0 + c * (tile_w + gap), y + r * (tile_h + gap)
        d.rounded_rectangle((x * k, ty * k, (x + tile_w) * k, (ty + tile_h) * k), radius=26 * k, fill=s["panel"])
        d.rounded_rectangle((x * k, (ty + 26) * k, (x + 8) * k, (ty + tile_h - 26) * k), radius=4 * k, fill=s["accent"])
        fv = F(True, 64 if len(val) <= 7 else 48)
        d.text(((x + 38) * k, (ty + 22) * k), val, font=fv, fill=s["text"])
        d.text(((x + 38) * k, (ty + 108) * k), lab.upper(), font=F(True, 22), fill=s["muted"])
    rows = (len(kpis) + 1) // 2
    y += rows * (tile_h + gap) + 24 if kpis else 0

    # highlights
    n = report.narrative
    d.text((70 * k, y * k), "HIGHLIGHTS", font=F(True, 26), fill=s["accent"])
    y += 52
    shown = 0
    for ins in n.insights:
        if y > H - 230 or shown >= 3:
            break
        d.rounded_rectangle((70 * k, y * k, (70 + 8) * k, (y + 112) * k), radius=4 * k, fill=s["accent2"])
        d.text((100 * k, y * k), truncate(ins.title, 44), font=F(True, 30), fill=s["text"])
        for j, line in enumerate(wrap_text(d, ins.text, F(False, 24), 880 * k, 2)):
            d.text((100 * k, (y + 44 + j * 32) * k), line, font=F(False, 24), fill=s["muted"])
        y += 140
        shown += 1
    if shown == 0 and n.story:
        for j, line in enumerate(wrap_text(d, n.story, F(False, 28), 900 * k, 5)):
            d.text((70 * k, (y + j * 40) * k), line, font=F(False, 28), fill=s["muted"])

    # footer
    foot = "DEMO DATA - fictional person" if ds.is_demo else "Made with LinkedIn Wrapped"
    sub = "Unofficial - not affiliated with LinkedIn"
    ff = F(True, 26)
    d.text(((W * k - d.textlength(foot, font=ff)) / 2, (H - 110) * k), foot, font=ff, fill=s["accent"])
    fs = F(False, 20)
    d.text(((W * k - d.textlength(sub, font=fs)) / 2, (H - 70) * k), sub, font=fs, fill=s["muted"])

    buf = io.BytesIO()
    img.save(buf, "PNG", dpi=(144 * k // 2, 144 * k // 2), optimize=True)
    return buf.getvalue()
