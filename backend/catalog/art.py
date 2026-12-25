"""Procedural heirloom cover-art generator for OpenBookBinder (OBB).

Generates crisp, high-contrast 4-color posterized Front Cover, Back Cover, and
Spine PNG images designed specifically for *clean multi-color 3D printing*
(zero muddy gradients, crisp geometry, generous print-safe margins, bold motif,
legible typography) — AND doubles as gorgeous streaming-style poster cards!
"""

from __future__ import annotations

import math
import textwrap
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from backend.config import COVERS_DIR
from backend.models import BookRecord


def _hex_to_rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    if len(h) != 6:
        return (28, 32, 42)
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _load_font(size: int, serif: bool = True, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = []
    if serif and bold:
        candidates = [
            "C:/Windows/Fonts/georgiab.ttf",
            "C:/Windows/Fonts/timesbd.ttf",
            "C:/Windows/Fonts/palab.ttf",
        ]
    elif serif:
        candidates = [
            "C:/Windows/Fonts/georgia.ttf",
            "C:/Windows/Fonts/times.ttf",
            "C:/Windows/Fonts/pala.ttf",
        ]
    elif bold:
        candidates = [
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ]
    else:
        candidates = [
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                pass
    return ImageFont.load_default()


def _draw_motif(
    draw: ImageDraw.ImageDraw,
    motif: str,
    cx: int,
    cy: int,
    r: int,
    accent: Tuple[int, int, int],
    secondary: Tuple[int, int, int],
    bg: Tuple[int, int, int],
) -> None:
    """Draw bold, print-friendly geometric book motifs (no tiny thin hairs)."""
    stroke = max(6, r // 20)

    if motif == "keyhole":
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=accent, width=stroke)
        draw.ellipse((cx - r * 0.42, cy - r * 0.48, cx + r * 0.42, cy + r * 0.36), fill=secondary)
        draw.polygon(
            [
                (cx - r * 0.22, cy + r * 0.1),
                (cx + r * 0.22, cy + r * 0.1),
                (cx + r * 0.36, cy + r * 0.72),
                (cx - r * 0.36, cy + r * 0.72),
            ],
            fill=secondary,
        )
        draw.ellipse((cx - r * 0.16, cy - r * 0.22, cx + r * 0.16, cy + r * 0.1), fill=bg)
    elif motif == "deco":
        for i in range(-5, 6):
            ang = math.radians(i * 15 - 90)
            x2 = cx + int(math.cos(ang) * r)
            y2 = cy + int(math.sin(ang) * r)
            draw.line((cx, cy + int(r * 0.45), x2, y2), fill=accent, width=stroke)
        draw.ellipse((cx - r * 0.55, cy - r * 0.1, cx + r * 0.55, cy + r * 1.0), fill=secondary)
        draw.ellipse((cx - r * 0.30, cy + r * 0.15, cx + r * 0.30, cy + r * 0.75), fill=bg)
        draw.polygon(
            [(cx, cy - r * 0.85), (cx + r * 0.28, cy - r * 0.35), (cx, cy + r * 0.1), (cx - r * 0.28, cy - r * 0.35)],
            fill=secondary,
        )
    elif motif == "moon":
        draw.ellipse((cx - r * 0.78, cy - r * 0.78, cx + r * 0.78, cy + r * 0.78), fill=accent)
        draw.ellipse((cx - r * 0.35, cy - r * 0.92, cx + r * 1.05, cy + r * 0.48), fill=bg)
        for sx, sy, sr in [(-0.55, -0.25, 0.12), (-0.15, -0.62, 0.09), (0.35, 0.48, 0.10), (-0.3, 0.55, 0.07)]:
            px, py, pr = cx + int(sx * r), cy + int(sy * r), int(sr * r)
            draw.polygon(
                [(px, py - pr), (px + pr * 0.4, py - pr * 0.4), (px + pr, py), (px + pr * 0.4, py + pr * 0.4),
                 (px, py + pr), (px - pr * 0.4, py + pr * 0.4), (px - pr, py), (px - pr * 0.4, py - pr * 0.4)],
                fill=secondary,
            )
    elif motif == "compass":
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=accent, width=stroke)
        draw.ellipse((cx - r * 0.72, cy - r * 0.72, cx + r * 0.72, cy + r * 0.72), outline=secondary, width=max(4, stroke // 2))
        for deg in (0, 90, 180, 270):
            a = math.radians(deg)
            p1 = (cx + math.cos(a) * r * 0.95, cy + math.sin(a) * r * 0.95)
            p2 = (cx + math.cos(a + 0.45) * r * 0.25, cy + math.sin(a + 0.45) * r * 0.25)
            p3 = (cx + math.cos(a - 0.45) * r * 0.25, cy + math.sin(a - 0.45) * r * 0.25)
            draw.polygon([p1, p2, p3], fill=accent if deg in (90, 270) else secondary)
        draw.ellipse((cx - r * 0.16, cy - r * 0.16, cx + r * 0.16, cy + r * 0.16), fill=bg, outline=accent, width=stroke)
    elif motif == "emerald":
        pts = [
            (cx - r * 0.45, cy - r * 0.85),
            (cx + r * 0.45, cy - r * 0.85),
            (cx + r * 0.85, cy - r * 0.35),
            (cx + r * 0.85, cy + r * 0.35),
            (cx + r * 0.45, cy + r * 0.85),
            (cx - r * 0.45, cy + r * 0.85),
            (cx - r * 0.85, cy + r * 0.35),
            (cx - r * 0.85, cy - r * 0.35),
        ]
        draw.polygon(pts, fill=secondary, outline=accent)
        pts_in = [(cx + (x - cx) * 0.62, cy + (y - cy) * 0.62) for x, y in pts]
        draw.polygon(pts_in, fill=accent)
        pts_core = [(cx + (x - cx) * 0.3, cy + (y - cy) * 0.3) for x, y in pts]
        draw.polygon(pts_core, fill=bg)
    elif motif == "wave":
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=accent, width=stroke)
        for idx, offset in enumerate((-0.25, 0.15, 0.52)):
            color = secondary if idx % 2 == 0 else accent
            points = []
            for k in range(25):
                t = k / 24.0
                x = cx - r * 0.85 + t * r * 1.7
                y = cy + r * offset + math.sin(t * math.pi * 2.5 + idx) * r * 0.16
                points.append((x, y))
            draw.line(points, fill=color, width=max(10, stroke + 4))
    elif motif == "bolt":
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=secondary, width=stroke)
        draw.polygon(
            [
                (cx + r * 0.12, cy - r * 0.92),
                (cx - r * 0.46, cy + r * 0.08),
                (cx - r * 0.02, cy + r * 0.08),
                (cx - r * 0.18, cy + r * 0.92),
                (cx + r * 0.48, cy - r * 0.10),
                (cx + r * 0.04, cy - r * 0.10),
            ],
            fill=accent,
        )
    elif motif in ("leaf", "botanical", "forest"):
        draw.ellipse((cx - r * 0.9, cy - r * 0.9, cx + r * 0.9, cy + r * 0.9), outline=accent, width=stroke)
        # Central stylized tree/leaf silhouette
        draw.polygon(
            [
                (cx, cy - r * 0.72),
                (cx + r * 0.52, cy + r * 0.15),
                (cx + r * 0.12, cy + r * 0.52),
                (cx - r * 0.12, cy + r * 0.52),
                (cx - r * 0.52, cy + r * 0.15),
            ],
            fill=secondary,
        )
        draw.line((cx, cy - r * 0.48, cx, cy + r * 0.68), fill=accent, width=stroke)
        draw.line((cx, cy - r * 0.05, cx - r * 0.28, cy - r * 0.22), fill=bg, width=max(4, stroke // 2))
        draw.line((cx, cy + r * 0.14, cx + r * 0.28, cy - r * 0.05), fill=bg, width=max(4, stroke // 2))
    elif motif == "honeypot":
        draw.rounded_rectangle((cx - r * 0.55, cy - r * 0.35, cx + r * 0.55, cy + r * 0.72), radius=int(r * 0.32), fill=accent)
        draw.rounded_rectangle((cx - r * 0.44, cy - r * 0.58, cx + r * 0.44, cy - r * 0.30), radius=int(r * 0.12), fill=secondary)
        draw.ellipse((cx - r * 0.32, cy - r * 0.08, cx + r * 0.32, cy + r * 0.42), fill=bg)
        draw.ellipse((cx - r * 0.14, cy + r * 0.06, cx + r * 0.14, cy + r * 0.28), fill=secondary)
    elif motif == "pillar":
        draw.rectangle((cx - r * 0.62, cy - r * 0.68, cx + r * 0.62, cy - r * 0.48), fill=accent)
        draw.rectangle((cx - r * 0.62, cy + r * 0.48, cx + r * 0.62, cy + r * 0.68), fill=accent)
        for ox in (-0.36, 0.0, 0.36):
            draw.rectangle((cx + r * (ox - 0.11), cy - r * 0.44, cx + r * (ox + 0.11), cy + r * 0.44), fill=secondary)
    elif motif == "diamond":
        outer = [(cx, cy - r * 0.9), (cx + r * 0.9, cy), (cx, cy + r * 0.9), (cx - r * 0.9, cy)]
        mid = [(cx, cy - r * 0.62), (cx + r * 0.62, cy), (cx, cy + r * 0.62), (cx - r * 0.62, cy)]
        inner = [(cx, cy - r * 0.32), (cx + r * 0.32, cy), (cx, cy + r * 0.32), (cx - r * 0.32, cy)]
        draw.polygon(outer, fill=secondary)
        draw.polygon(mid, fill=accent)
        draw.polygon(inner, fill=bg)
    else:  # arch
        draw.rounded_rectangle((cx - r * 0.72, cy - r * 0.85, cx + r * 0.72, cy + r * 0.85), radius=int(r * 0.72), outline=accent, width=stroke)
        draw.rounded_rectangle((cx - r * 0.46, cy - r * 0.56, cx + r * 0.46, cy + r * 0.85), radius=int(r * 0.46), fill=secondary)
        draw.ellipse((cx - r * 0.22, cy - r * 0.30, cx + r * 0.22, cy + r * 0.14), fill=bg)


def render_front_cover(
    book: BookRecord,
    palette_override: Optional[List[str]] = None,
    size: Tuple[int, int] = (700, 1020),
) -> Image.Image:
    """Render a crisp 4-color posterized front cover suited for both web & 3D AMS print."""
    w, h = size
    pal = palette_override or book.cover_palette or ["#18202C", "#F3EBDC", "#C89B3C", "#8A333B"]
    while len(pal) < 4:
        pal.append("#C89B3C")

    c_bg = _hex_to_rgb(pal[0])
    c_ink = _hex_to_rgb(pal[1])
    c_accent = _hex_to_rgb(pal[2])
    c_sec = _hex_to_rgb(pal[3])

    img = Image.new("RGB", (w, h), c_bg)
    draw = ImageDraw.Draw(img)

    # Outer heirloom frame
    m1 = int(w * 0.055)
    m2 = int(w * 0.088)
    draw.rectangle((m1, m1, w - m1, h - m1), outline=c_accent, width=max(6, w // 90))
    draw.rectangle((m2, m2, w - m2, h - m2), outline=c_sec, width=max(4, w // 140))

    # Corner diamond studs
    cs = max(10, w // 42)
    for px, py in ((m1, m1), (w - m1, m1), (m1, h - m1), (w - m1, h - m1)):
        draw.polygon([(px, py - cs), (px + cs, py), (px, py + cs), (px - cs, py)], fill=c_accent)

    # Top badge / year
    f_small = _load_font(max(18, w // 28), serif=False, bold=True)
    badge = f"OPENBOOKBINDER  •  {abs(book.year)} {'BCE' if (book.year or 0) < 0 else ''}" if book.year else "OPENBOOKBINDER EDITION"
    badge = badge.strip()
    bbox = draw.textbbox((0, 0), badge, font=f_small)
    bw = bbox[2] - bbox[0]
    draw.text(((w - bw) // 2, int(h * 0.115)), badge, fill=c_accent, font=f_small)

    # Title block
    f_title = _load_font(max(36, int(w * 0.086)), serif=True, bold=True)
    lines = textwrap.wrap(book.title, width=16)
    if len(lines) > 3:
        f_title = _load_font(max(30, int(w * 0.068)), serif=True, bold=True)
        lines = textwrap.wrap(book.title, width=19)[:4]

    ty = int(h * 0.175)
    for line in lines:
        bb = draw.textbbox((0, 0), line, font=f_title)
        lw, lh = bb[2] - bb[0], bb[3] - bb[1]
        draw.text(((w - lw) // 2, ty), line, fill=c_ink, font=f_title)
        ty += int(lh * 1.18)

    # Divider rule
    ry = max(ty + int(h * 0.02), int(h * 0.34))
    draw.rectangle((int(w * 0.30), ry, int(w * 0.70), ry + max(4, h // 180)), fill=c_accent)

    # Central geometric motif
    motif_cy = int(h * 0.58)
    motif_r = int(min(w, h) * 0.25)
    _draw_motif(draw, book.cover_motif, w // 2, motif_cy, motif_r, c_accent, c_sec, c_bg)

    # Author name at bottom
    f_author = _load_font(max(24, int(w * 0.048)), serif=False, bold=True)
    author_text = book.author.upper()
    ab = draw.textbbox((0, 0), author_text, font=f_author)
    aw = ab[2] - ab[0]
    if aw > w * 0.76:
        f_author = _load_font(max(20, int(w * 0.038)), serif=False, bold=True)
        ab = draw.textbbox((0, 0), author_text, font=f_author)
        aw = ab[2] - ab[0]
    draw.text(((w - aw) // 2, int(h * 0.835)), author_text, fill=c_ink, font=f_author)

    # Tiny OBB imprint bottom mark
    f_imp = _load_font(max(16, w // 36), serif=False, bold=True)
    imp = "OBB PRESS"
    ib = draw.textbbox((0, 0), imp, font=f_imp)
    draw.text(((w - (ib[2] - ib[0])) // 2, int(h * 0.895)), imp, fill=c_accent, font=f_imp)

    return img


def render_back_cover(
    book: BookRecord,
    palette_override: Optional[List[str]] = None,
    size: Tuple[int, int] = (700, 1020),
) -> Image.Image:
    """Render a matching back cover with crisp blurb, edition emblem, and barcode block."""
    w, h = size
    pal = palette_override or book.cover_palette or ["#18202C", "#F3EBDC", "#C89B3C", "#8A333B"]
    while len(pal) < 4:
        pal.append("#C89B3C")

    c_bg, c_ink, c_accent, c_sec = [_hex_to_rgb(c) for c in pal[:4]]
    img = Image.new("RGB", (w, h), c_bg)
    draw = ImageDraw.Draw(img)

    m1 = int(w * 0.055)
    m2 = int(w * 0.088)
    draw.rectangle((m1, m1, w - m1, h - m1), outline=c_accent, width=max(6, w // 90))
    draw.rectangle((m2, m2, w - m2, h - m2), outline=c_sec, width=max(4, w // 140))

    # Emblem medallion at top
    draw.ellipse((w // 2 - 44, int(h * 0.14) - 44, w // 2 + 44, int(h * 0.14) + 44), fill=c_accent)
    f_logo = _load_font(28, serif=True, bold=True)
    lb = draw.textbbox((0, 0), "OBB", font=f_logo)
    draw.text((w // 2 - (lb[2] - lb[0]) // 2, int(h * 0.14) - (lb[3] - lb[1]) // 2 - 3), "OBB", fill=c_bg, font=f_logo)

    # Back cover blurb
    f_blurb = _load_font(max(24, w // 24), serif=True, bold=False)
    blurb = book.back_blurb or book.description
    wrapped = textwrap.wrap(blurb, width=30)[:8]
    by = int(h * 0.28)
    for line in wrapped:
        bb = draw.textbbox((0, 0), line, font=f_blurb)
        draw.text(((w - (bb[2] - bb[0])) // 2, by), line, fill=c_ink, font=f_blurb)
        by += int((bb[3] - bb[1]) * 1.45)

    # Subtle colophon rule
    draw.rectangle((int(w * 0.30), int(h * 0.72), int(w * 0.70), int(h * 0.72) + 5), fill=c_accent)

    f_col = _load_font(max(18, w // 32), serif=False, bold=True)
    col_lines = [
        "OPENBOOKBINDER.COM",
        f"PUBLIC DOMAIN  •  {book.audience.upper().replace('_', ' ')}",
        f"GENRE: {book.genres[0].upper() if book.genres else 'CLASSIC'}",
    ]
    cy = int(h * 0.77)
    for line in col_lines:
        cb = draw.textbbox((0, 0), line, font=f_col)
        draw.text(((w - (cb[2] - cb[0])) // 2, cy), line, fill=c_sec if cy > int(h * 0.8) else c_ink, font=f_col)
        cy += int(h * 0.042)

    return img


def render_spine_strip(
    book: BookRecord,
    palette_override: Optional[List[str]] = None,
    size: Tuple[int, int] = (240, 1020),
    title_override: Optional[str] = None,
) -> Image.Image:
    """Render a vertical spine strip with rotated title, author, and OBB colophon."""
    w, h = size
    pal = palette_override or book.cover_palette or ["#18202C", "#F3EBDC", "#C89B3C", "#8A333B"]
    while len(pal) < 4:
        pal.append("#C89B3C")

    c_bg, c_ink, c_accent, c_sec = [_hex_to_rgb(c) for c in pal[:4]]
    img = Image.new("RGB", (w, h), c_bg)
    draw = ImageDraw.Draw(img)

    # Top & bottom brass bands
    draw.rectangle((0, int(h * 0.06), w, int(h * 0.085)), fill=c_accent)
    draw.rectangle((0, int(h * 0.10), w, int(h * 0.112)), fill=c_sec)
    draw.rectangle((0, int(h * 0.888), w, int(h * 0.90)), fill=c_sec)
    draw.rectangle((0, int(h * 0.915), w, int(h * 0.94)), fill=c_accent)

    # Draw rotated text canvas (horizontal -> rotated 270 deg)
    canvas_len = int(h * 0.72)
    text_canvas = Image.new("RGB", (canvas_len, w), c_bg)
    tdraw = ImageDraw.Draw(text_canvas)

    last_name = book.author.split()[-1].upper()
    f_a = _load_font(max(18, min(30, int(w * 0.17))), serif=False, bold=True)
    ab = tdraw.textbbox((0, 0), last_name, font=f_a)
    author_w = ab[2] - ab[0]
    author_x = canvas_len - author_w - 18

    # Reserve generous clearance gap so long titles NEVER collide with author!
    max_title_w = max(140, author_x - 54)
    title_str = (title_override or book.title).strip()
    f_size = max(22, min(42, int(w * 0.24)))
    f_t = _load_font(f_size, serif=True, bold=True)
    while f_size > 20:
        tb = tdraw.textbbox((0, 0), title_str, font=f_t)
        if (tb[2] - tb[0]) <= max_title_w:
            break
        f_size -= 2
        f_t = _load_font(f_size, serif=True, bold=True)
    # If still slightly wide at min font, gracefully ellipsize
    while len(title_str) > 10 and (tdraw.textbbox((0, 0), title_str, font=f_t)[2] - tdraw.textbbox((0, 0), title_str, font=f_t)[0]) > max_title_w:
        title_str = title_str[:-4].rstrip() + "..."

    tb = tdraw.textbbox((0, 0), title_str, font=f_t)
    tdraw.text((18, (w - (tb[3] - tb[1])) // 2 - 4), title_str, fill=c_ink, font=f_t)
    # Tiny brass separator diamond between title and author
    mid_x = max(18 + (tb[2] - tb[0]) + 18, author_x - 22)
    if mid_x < author_x - 10:
        cy = w // 2
        tdraw.polygon([(mid_x, cy - 6), (mid_x + 6, cy), (mid_x, cy + 6), (mid_x - 6, cy)], fill=c_accent)
    tdraw.text((author_x, (w - (ab[3] - ab[1])) // 2 - 2), last_name, fill=c_accent, font=f_a)

    rotated = text_canvas.rotate(270, expand=True)
    img.paste(rotated, (0, int(h * 0.14)))

    # Bottom OBB dot mark
    draw.ellipse((w // 2 - 14, int(h * 0.955) - 14, w // 2 + 14, int(h * 0.955) + 14), fill=c_ink)
    return img


def get_or_generate_cover(book: BookRecord, face: str = "front", force: bool = False) -> Path:
    """Cache generated cover PNG on disk and return its Path."""
    out = COVERS_DIR / f"{book.id}_{face}.png"
    if out.exists() and not force:
        return out
    if face == "back":
        img = render_back_cover(book)
    elif face == "spine":
        img = render_spine_strip(book)
    else:
        img = render_front_cover(book)
    img.save(out, format="PNG")
    return out
