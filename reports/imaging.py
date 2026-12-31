"""Shared image helpers for the PDF and the infographic (Pillow)."""
from __future__ import annotations

import io
import os

import matplotlib
from PIL import Image, ImageDraw, ImageFont, ImageOps

_FONT_DIR = os.path.join(matplotlib.get_data_path(), "fonts", "ttf")
FONT_REGULAR = os.path.join(_FONT_DIR, "DejaVuSans.ttf")
FONT_BOLD = os.path.join(_FONT_DIR, "DejaVuSans-Bold.ttf")
FONT_ITALIC = os.path.join(_FONT_DIR, "DejaVuSans-Oblique.ttf")


def load_font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REGULAR, size)


def circle_photo(photo: bytes | None, initials: str, size: int, bg: str, fg: str, ring: str | None = None) -> Image.Image:
    """Square RGBA avatar: the user's photo cropped to a circle, or initials on a disc."""
    ss = 3  # supersample for smooth edges
    big = size * ss
    avatar: Image.Image
    if photo:
        try:
            im = Image.open(io.BytesIO(photo))
            im.load()
            avatar = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGBA"), (big, big), Image.LANCZOS)
        except Exception:  # corrupt / unsupported image -> fall back to initials
            avatar = _initials(initials, big, bg, fg)
    else:
        avatar = _initials(initials, big, bg, fg)
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, big - 1, big - 1), fill=255)
    avatar.putalpha(mask)
    if ring:
        d = ImageDraw.Draw(avatar)
        w = max(2, big // 40)
        d.ellipse((w // 2, w // 2, big - 1 - w // 2, big - 1 - w // 2), outline=ring, width=w)
    return avatar.resize((size, size), Image.LANCZOS)


def _initials(text: str, size: int, bg: str, fg: str) -> Image.Image:
    img = Image.new("RGBA", (size, size), bg)
    d = ImageDraw.Draw(img)
    font = load_font(True, int(size * 0.42))
    w = d.textlength(text, font=font)
    d.text(((size - w) / 2, size * 0.27), text, font=font, fill=fg)
    return img


def initials_of(name: str) -> str:
    parts = [p for p in (name or "").split() if p]
    return ("".join(p[0] for p in parts[:2]) or "?").upper()


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int, max_lines: int | None = None) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=font) <= max_width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and draw.textlength(last + "\u2026", font=font) > max_width:
            last = last[:-1]
        lines[-1] = last.rstrip() + "\u2026"
    return lines
