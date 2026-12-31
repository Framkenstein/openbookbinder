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

from backend.catalog.artwork_fetcher import (
    extract_best_print_palette,
    get_bespoke_artwork,
    get_cached_raw_artwork,
    map_bespoke_art_to_palette,
    stylize_artwork_for_3d,
)
from backend.catalog.ornate_covers import (
    has_ornate_illustration,
    pick_ornate_for_book,
    render_ornate_illustration,
)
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
            "/usr/share/fonts/truetype/liberation2/LiberationSerif-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf",
        ]
    elif serif:
        candidates = [
            "C:/Windows/Fonts/georgia.ttf",
            "C:/Windows/Fonts/times.ttf",
            "C:/Windows/Fonts/pala.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSerif-Regular.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSerif.ttf",
        ]
    elif bold:
        candidates = [
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
        ]
    else:
        candidates = [
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
        ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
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
    cover_mode: str = "artwork_framed",
    num_colors: Optional[int] = None,
    raw_artwork_override: Optional[Image.Image] = None,
) -> Image.Image:
    """Render a crisp front cover suited for BOTH web browsing & 2–4+ color 3D AMS printing.

    Modes:
    - `artwork_framed` (default): Real public-domain cover art simplified to 2–4 colors
      inside an heirloom OpenBookBinder frame with clean legible title & author.
    - `artwork_fullbleed`: Full edge-to-edge simplified woodcut/screenprint artwork.
    - `geometric`: Clean original geometric crest motif.
    """
    w, h = size
    target_k = num_colors if num_colors is not None else (len(palette_override) if palette_override else 3)
    target_k = max(2, min(8, target_k))

    if palette_override:
        pal = list(palette_override)
    else:
        pal = extract_best_print_palette(book.cover_palette or ["#18202C", "#F3EBDC", "#C89B3C", "#8A333B"], target_k)

    while len(pal) < 2:
        pal.append("#F3EBDC")

    # Resolve bespoke illustration FIRST, then bespoke ornate 3-color vector art,
    # keeping raw vintage scan conversion only as last-resort fallback for live Gutendex finds!
    raw_art: Optional[Image.Image] = raw_artwork_override
    is_bespoke = False
    is_ornate = False
    if raw_art is None and cover_mode in ("artwork_framed", "artwork_fullbleed"):
        bespoke_path = get_bespoke_artwork(book.id)
        if bespoke_path:
            try:
                raw_art = Image.open(bespoke_path).convert("RGB")
                is_bespoke = True
            except Exception:
                raw_art = None
        if raw_art is None and cover_mode in ("artwork_framed", "artwork_fullbleed"):
            is_ornate = True
            ornate_key = pick_ornate_for_book(book)

    # FULL-BLEED ARTWORK (edge-to-edge 2/3/4-color screenprint!)
    if cover_mode == "artwork_fullbleed":
        if is_bespoke and raw_art is not None:
            return map_bespoke_art_to_palette(raw_art, pal, num_colors=target_k, target_size=(w, h))
        if is_ornate:
            return render_ornate_illustration(ornate_key, pal, size=(w, h))
        if raw_art is not None:
            return stylize_artwork_for_3d(raw_art, pal, num_colors=target_k, target_size=(w, h))

    # Color assignment sorted cleanly so contrast always pops even with 2 colors!
    from backend.catalog.artwork_fetcher import _sort_palette_by_luminance
    ordered = _sort_palette_by_luminance(pal[: max(2, target_k)])
    c_bg = _hex_to_rgb(ordered[0])
    c_ink = _hex_to_rgb(ordered[-1])
    c_accent = _hex_to_rgb(ordered[1] if len(ordered) >= 3 else ordered[-1])
    c_sec = _hex_to_rgb(ordered[2] if len(ordered) >= 4 else (ordered[1] if len(ordered) >= 3 else ordered[-1]))

    img = Image.new("RGB", (w, h), c_bg)
    draw = ImageDraw.Draw(img)

    # Outer heirloom frame
    m1 = int(w * 0.05)
    m2 = int(w * 0.078)
    draw.rectangle((m1, m1, w - m1, h - m1), outline=c_accent, width=max(6, w // 90))
    if target_k >= 3:
        draw.rectangle((m2, m2, w - m2, h - m2), outline=c_sec, width=max(3, w // 180))

    # Corner diamond studs
    cs = max(9, w // 48)
    for px, py in ((m1, m1), (w - m1, m1), (m1, h - m1), (w - m1, h - m1)):
        draw.polygon([(px, py - cs), (px + cs, py), (px, py + cs), (px - cs, py)], fill=c_accent)

    if (raw_art is not None or is_ornate) and cover_mode == "artwork_framed":
        # FRAMED COLLECTOR EDITION (bespoke screenprint or ornate 3-color vector art!)
        f_small = _load_font(max(16, w // 32), serif=False, bold=True)
        badge = f"OBB  •  {abs(book.year)} {'BCE' if (book.year or 0) < 0 else ''}".strip() if book.year else "OPENBOOKBINDER"
        bb = draw.textbbox((0, 0), badge, font=f_small)
        draw.text(((w - (bb[2] - bb[0])) // 2, int(h * 0.095)), badge, fill=c_accent, font=f_small)

        # Compact sharp title banner at top (auto-fits long titles cleanly without clipping!)
        max_tw = w * 0.80
        f_title = None
        lines: List[str] = []
        for scale, wrap_w, max_l in (
            (0.068, 20, 2),
            (0.058, 24, 2),
            (0.050, 27, 3),
            (0.042, 32, 3),
            (0.036, 36, 3),
        ):
            cand_font = _load_font(max(20, int(w * scale)), serif=True, bold=True)
            cand_lines = textwrap.wrap(book.title, width=wrap_w)
            if len(cand_lines) <= max_l and all(
                (draw.textbbox((0, 0), ln, font=cand_font)[2] - draw.textbbox((0, 0), ln, font=cand_font)[0]) <= max_tw
                for ln in cand_lines
            ):
                f_title, lines = cand_font, cand_lines
                break
        if f_title is None:
            f_title = _load_font(max(20, int(w * 0.036)), serif=True, bold=True)
            lines = textwrap.wrap(book.title, width=36)[:3]
        ty = int(h * 0.132)
        for line in lines:
            lb = draw.textbbox((0, 0), line, font=f_title)
            draw.text(((w - (lb[2] - lb[0])) // 2, ty), line, fill=c_ink, font=f_title)
            ty += int((lb[3] - lb[1]) * 1.18)

        # Illustration panel centered cleanly!
        art_top = max(ty + 14, int(h * 0.27))
        art_bot = int(h * 0.825)
        art_x = int(w * 0.115)
        art_w = w - 2 * art_x
        art_h = art_bot - art_top

        # Accent mat border around illustration
        draw.rectangle((art_x - 6, art_top - 6, art_x + art_w + 6, art_top + art_h + 6), outline=c_accent, width=6)
        if is_bespoke and raw_art is not None:
            stylized = map_bespoke_art_to_palette(raw_art, ordered, num_colors=target_k, target_size=(art_w, art_h))
        elif is_ornate:
            stylized = render_ornate_illustration(ornate_key, ordered, size=(art_w, art_h))
        else:
            stylized = stylize_artwork_for_3d(raw_art, ordered, num_colors=target_k, target_size=(art_w, art_h))
        img.paste(stylized, (art_x, art_top))

        # Author bar cleanly centered in bottom margin (website stays on back cover only!)
        f_author = _load_font(max(24, int(w * 0.048)), serif=False, bold=True)
        author_text = book.author.upper()
        ab = draw.textbbox((0, 0), author_text, font=f_author)
        aw = ab[2] - ab[0]
        if aw > w * 0.78:
            f_author = _load_font(max(20, int(w * 0.038)), serif=False, bold=True)
            ab = draw.textbbox((0, 0), author_text, font=f_author)
            aw = ab[2] - ab[0]
        draw.text(((w - aw) // 2, int(h * 0.858)), author_text, fill=c_ink, font=f_author)
        return img

    # FALLBACK / GEOMETRIC CREST MODE
    f_small = _load_font(max(18, w // 28), serif=False, bold=True)
    badge = f"OPENBOOKBINDER  •  {abs(book.year)} {'BCE' if (book.year or 0) < 0 else ''}" if book.year else "OPENBOOKBINDER EDITION"
    badge = badge.strip()
    bbox = draw.textbbox((0, 0), badge, font=f_small)
    bw = bbox[2] - bbox[0]
    draw.text(((w - bw) // 2, int(h * 0.115)), badge, fill=c_accent, font=f_small)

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

    ry = max(ty + int(h * 0.02), int(h * 0.34))
    draw.rectangle((int(w * 0.30), ry, int(w * 0.70), ry + max(4, h // 180)), fill=c_accent)

    motif_cy = int(h * 0.58)
    motif_r = int(min(w, h) * 0.25)
    _draw_motif(draw, book.cover_motif, w // 2, motif_cy, motif_r, c_accent, c_sec, c_bg)

    f_author = _load_font(max(24, int(w * 0.048)), serif=False, bold=True)
    author_text = book.author.upper()
    ab = draw.textbbox((0, 0), author_text, font=f_author)
    aw = ab[2] - ab[0]
    if aw > w * 0.76:
        f_author = _load_font(max(20, int(w * 0.038)), serif=False, bold=True)
        ab = draw.textbbox((0, 0), author_text, font=f_author)
        aw = ab[2] - ab[0]
    draw.text(((w - aw) // 2, int(h * 0.835)), author_text, fill=c_ink, font=f_author)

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
    """Render a matching back cover featuring the book's most iconic quote & OBB colophon."""
    w, h = size
    pal = palette_override or book.cover_palette or ["#18202C", "#F3EBDC", "#C89B3C", "#8A333B"]
    from backend.catalog.artwork_fetcher import _sort_palette_by_luminance
    ordered = _sort_palette_by_luminance(pal)
    c_bg = _hex_to_rgb(ordered[0])
    c_ink = _hex_to_rgb(ordered[-1])
    c_accent = _hex_to_rgb(ordered[1] if len(ordered) >= 3 else ordered[-1])
    c_sec = _hex_to_rgb(ordered[2] if len(ordered) >= 4 else (ordered[1] if len(ordered) >= 3 else ordered[-1]))
    img = Image.new("RGB", (w, h), c_bg)
    draw = ImageDraw.Draw(img)

    m1 = int(w * 0.05)
    m2 = int(w * 0.078)
    draw.rectangle((m1, m1, w - m1, h - m1), outline=c_accent, width=max(6, w // 90))
    draw.rectangle((m2, m2, w - m2, h - m2), outline=c_sec, width=max(3, w // 180))

    # Corner studs matching front cover
    cs = max(9, w // 48)
    for px, py in ((m1, m1), (w - m1, m1), (m1, h - m1), (w - m1, h - m1)):
        draw.polygon([(px, py - cs), (px + cs, py), (px, py + cs), (px - cs, py)], fill=c_accent)

    # Top OBB medallion (exact optical/bbox center via anchor="mm" — zero baseline drift!)
    med_cx, med_cy, med_r = w // 2, int(h * 0.13), 42
    draw.ellipse((med_cx - med_r, med_cy - med_r, med_cx + med_r, med_cy + med_r), fill=c_accent)
    f_logo = _load_font(26, serif=True, bold=True)
    lb = draw.textbbox((0, 0), "OBB", font=f_logo)
    draw.text((med_cx - (lb[0] + lb[2]) / 2.0, med_cy - (lb[1] + lb[3]) / 2.0), "OBB", fill=c_bg, font=f_logo)

    # Decorative giant opening quote mark
    f_qmark = _load_font(max(92, w // 7), serif=True, bold=True)
    qb = draw.textbbox((0, 0), "\u201C", font=f_qmark)
    draw.text((w // 2 - (qb[2] - qb[0]) // 2, int(h * 0.21)), "\u201C", fill=c_accent, font=f_qmark)

    # Iconic Quote centered elegantly (auto-scales font for shorter vs longer quotes!)
    raw_quote = (book.back_blurb or book.description).strip().strip('"“”')
    q_size = max(28, int(w * 0.052)) if len(raw_quote) <= 105 else max(24, int(w * 0.042))
    wrap_w = 22 if len(raw_quote) <= 105 else 27
    f_quote = _load_font(q_size, serif=True, bold=False)
    wrapped = textwrap.wrap(f"\u201C{raw_quote}\u201D", width=wrap_w)[:8]

    line_h = int(q_size * 1.48)
    total_h = len(wrapped) * line_h
    by = max(int(h * 0.34), int(h * 0.50 - total_h * 0.5))
    for line in wrapped:
        bb = draw.textbbox((0, 0), line, font=f_quote)
        draw.text(((w - (bb[2] - bb[0])) // 2, by), line, fill=c_ink, font=f_quote)
        by += line_h

    # Author attribution right below quote
    attr = f"— {book.author.upper()}"
    f_attr = _load_font(max(18, w // 30), serif=False, bold=True)
    ab = draw.textbbox((0, 0), attr, font=f_attr)
    draw.text(((w - (ab[2] - ab[0])) // 2, min(int(h * 0.72), by + 18)), attr, fill=c_accent, font=f_attr)

    # Subtle colophon rule
    draw.rectangle((int(w * 0.30), int(h * 0.79), int(w * 0.70), int(h * 0.79) + 5), fill=c_accent)

    f_col = _load_font(max(16, w // 36), serif=False, bold=True)
    col_lines = [
        "OPENBOOKBINDER.COM",
        f"PUBLIC DOMAIN  •  {book.audience.upper().replace('_', ' ')}",
        f"GENRE: {book.genres[0].upper() if book.genres else 'CLASSIC'}",
    ]
    cy = int(h * 0.825)
    for line in col_lines:
        cb = draw.textbbox((0, 0), line, font=f_col)
        draw.text(((w - (cb[2] - cb[0])) // 2, cy), line, fill=c_ink if cy < int(h * 0.85) else c_accent, font=f_col)
        cy += int(h * 0.036)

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
    from backend.catalog.artwork_fetcher import _sort_palette_by_luminance
    ordered = _sort_palette_by_luminance(pal)
    c_bg = _hex_to_rgb(ordered[0])
    c_ink = _hex_to_rgb(ordered[-1])
    c_accent = _hex_to_rgb(ordered[1] if len(ordered) >= 3 else ordered[-1])
    c_sec = _hex_to_rgb(ordered[2] if len(ordered) >= 4 else (ordered[1] if len(ordered) >= 3 else ordered[-1]))
    img = Image.new("RGB", (w, h), c_bg)
    draw = ImageDraw.Draw(img)

    # Top & bottom brass bands
    draw.rectangle((0, int(h * 0.06), w, int(h * 0.085)), fill=c_accent)
    draw.rectangle((0, int(h * 0.10), w, int(h * 0.112)), fill=c_sec)
    draw.rectangle((0, int(h * 0.888), w, int(h * 0.90)), fill=c_sec)
    draw.rectangle((0, int(h * 0.915), w, int(h * 0.94)), fill=c_accent)

    # Draw rotated text canvas (horizontal -> rotated 270 deg) — bold & high-legibility for 3D printing!
    canvas_len = int(h * 0.76)
    text_canvas = Image.new("RGB", (canvas_len, w), c_bg)
    tdraw = ImageDraw.Draw(text_canvas)

    last_name = book.author.split()[-1].upper()
    # Scale author relative to spine length too so long names never starve the title
    a_size = max(18, min(52, int(w * 0.24), int(h * 0.036)))
    f_a = _load_font(a_size, serif=False, bold=True)
    max_author_w = int(canvas_len * 0.26)
    while a_size > 16 and (tdraw.textbbox((0, 0), last_name, font=f_a)[2] - tdraw.textbbox((0, 0), last_name, font=f_a)[0]) > max_author_w:
        a_size -= 2
        f_a = _load_font(a_size, serif=False, bold=True)
    ab = tdraw.textbbox((0, 0), last_name, font=f_a)
    author_w = ab[2] - ab[0]
    author_x = canvas_len - author_w - 16

    # Reserve clean clearance gap so long titles NEVER collide with author!
    max_title_w = max(140, author_x - 48)
    title_str = (title_override or book.title).strip()
    f_size = max(24, min(76, int(w * 0.36), int(h * 0.056)))
    f_t = _load_font(f_size, serif=False, bold=True)
    while f_size > 14:
        tb = tdraw.textbbox((0, 0), title_str, font=f_t)
        if (tb[2] - tb[0]) <= max_title_w:
            break
        f_size -= 2
        f_t = _load_font(f_size, serif=False, bold=True)
    # If a very long title still overflows, step author down slightly before truncating
    if (tdraw.textbbox((0, 0), title_str, font=f_t)[2] - tdraw.textbbox((0, 0), title_str, font=f_t)[0]) > max_title_w and a_size > 18:
        a_size = max(18, int(a_size * 0.72))
        f_a = _load_font(a_size, serif=False, bold=True)
        ab = tdraw.textbbox((0, 0), last_name, font=f_a)
        author_w = ab[2] - ab[0]
        author_x = canvas_len - author_w - 16
        max_title_w = max(140, author_x - 48)
        while f_size > 12:
            tb = tdraw.textbbox((0, 0), title_str, font=f_t)
            if (tb[2] - tb[0]) <= max_title_w:
                break
            f_size -= 1
            f_t = _load_font(f_size, serif=False, bold=True)
    while len(title_str) > 10 and (tdraw.textbbox((0, 0), title_str, font=f_t)[2] - tdraw.textbbox((0, 0), title_str, font=f_t)[0]) > max_title_w:
        title_str = title_str[:-4].rstrip() + "..."

    tb = tdraw.textbbox((0, 0), title_str, font=f_t)
    tdraw.text((16, (w - (tb[3] - tb[1])) // 2 - tb[1]), title_str, fill=c_ink, font=f_t)
    # Crisp brass separator diamond between title and author
    mid_x = max(16 + (tb[2] - tb[0]) + 16, author_x - 22)
    if mid_x < author_x - 10:
        cy = w // 2
        ds = max(7, min(14, int(a_size * 0.25)))
        tdraw.polygon([(mid_x, cy - ds), (mid_x + ds, cy), (mid_x, cy + ds), (mid_x - ds, cy)], fill=c_accent)
    tdraw.text((author_x, (w - (ab[3] - ab[1])) // 2 - ab[1]), last_name, fill=c_accent, font=f_a)

    rotated = text_canvas.rotate(270, expand=True)
    img.paste(rotated, (0, int(h * 0.12)))

    # Bottom OBB dot mark
    draw.ellipse((w // 2 - 14, int(h * 0.955) - 14, w // 2 + 14, int(h * 0.955) + 14), fill=c_ink)
    return img


def render_exact_print_labels(
    book: BookRecord,
    face: str,
    palette_hex: List[str],
    size: Tuple[int, int],
    cover_mode: str = "artwork_framed",
    num_colors: int = 3,
    title_override: Optional[str] = None,
    flip_x: bool = False,
):
    """Build ZERO-HALO exact integer filament slot labels (`uint8`) for 3D printing!

    Solves the #1 cause of ugly yellow/orange speckles on cream lettering:
    instead of drawing anti-aliased RGB text and re-quantizing blended edge pixels
    into the mid-tone accent filament, every text/border/medallion shape is stamped
    directly onto its EXACT binary slot mask (`0=dark bg`, `1=accent`, `last=cream ink`)!
    """
    import numpy as np

    w, h = size
    k = max(2, min(len(palette_hex), num_colors))
    from backend.catalog.artwork_fetcher import _sort_palette_by_luminance
    ordered = _sort_palette_by_luminance(palette_hex[:k])
    bg_idx = 0
    acc_idx = 1 if k >= 3 else (k - 1)
    ink_idx = k - 1

    # Slot index map (0 = background)
    labels = np.full((h, w), bg_idx, dtype=np.uint8)

    def stamp_mask(draw_fn, slot_idx: int, threshold: int = 110):
        m = Image.new("L", (w, h), 0)
        md = ImageDraw.Draw(m)
        draw_fn(md)
        arr = np.asarray(m)
        labels[arr >= threshold] = slot_idx

    if face == "front":
        if cover_mode == "artwork_fullbleed":
            im = render_front_cover(book, palette_override=ordered, size=(w, h), cover_mode="artwork_fullbleed", num_colors=k)
            from backend.cover_3d.quantizer import quantize_to_palette
            lbl, prev = quantize_to_palette(im, ordered, w, h, flip_x=flip_x)
            return lbl, prev

        # Paste quantized center artwork FIRST (inside its mat frame, zero text in art!)
        m1 = int(w * 0.05)
        m2 = int(w * 0.078)
        cs = max(9, w // 48)

        # Render full artwork image at panel size cleanly
        art_top = int(h * 0.275)
        art_bot = int(h * 0.802)
        art_x = int(w * 0.115)
        art_w = w - 2 * art_x
        art_h = art_bot - art_top

        bespoke_path = get_bespoke_artwork(book.id)
        if cover_mode == "artwork_framed" and bespoke_path:
            raw_art = Image.open(bespoke_path).convert("RGB")
            from backend.catalog.artwork_fetcher import map_bespoke_art_to_palette
            art_im = map_bespoke_art_to_palette(raw_art, ordered, num_colors=k, target_size=(art_w, art_h))
        elif cover_mode == "artwork_framed":
            art_im = render_ornate_illustration(pick_ornate_for_book(book), ordered, size=(art_w, art_h))
        else:
            raw_full = render_front_cover(book, palette_override=ordered, size=(w, h), cover_mode=cover_mode, num_colors=k)
            art_im = raw_full.crop((art_x, art_top, art_x + art_w, art_top + art_h))

        # Quantize strictly the illustration region (zero impact on text! Per-color loop avoids
        # 133+ MB 4D broadcast arrays that OOM-crashed Render's 512 MB container on full-bleed!)
        pal_rgb = np.asarray([_hex_to_rgb(c) for c in ordered], dtype=np.float32)
        art_arr = np.asarray(art_im.convert("RGB"), dtype=np.float32)
        best_d = np.full(art_arr.shape[:2], np.inf, dtype=np.float32)
        art_lbl = np.zeros(art_arr.shape[:2], dtype=np.uint8)
        for idx in range(len(pal_rgb)):
            c = pal_rgb[idx]
            d = (
                ((art_arr[:, :, 0] - c[0]) * 0.30) ** 2
                + ((art_arr[:, :, 1] - c[1]) * 0.59) ** 2
                + ((art_arr[:, :, 2] - c[2]) * 0.11) ** 2
            )
            better = d < best_d
            best_d[better] = d[better]
            art_lbl[better] = idx
        del art_arr, best_d
        labels[art_top : art_top + art_h, art_x : art_x + art_w] = art_lbl

        # Stamp outer frame + mat border strictly onto ACCENT slot (zero halo!)
        def draw_accent_shapes(d):
            d.rectangle((m1, m1, w - m1, h - m1), outline=255, width=max(7, w // 80))
            if k >= 3:
                d.rectangle((m2, m2, w - m2, h - m2), outline=255, width=max(4, w // 150))
            for px, py in ((m1, m1), (w - m1, m1), (m1, h - m1), (w - m1, h - m1)):
                d.polygon([(px, py - cs), (px + cs, py), (px, py + cs), (px - cs, py)], fill=255)
            d.rectangle((art_x - 6, art_top - 6, art_x + art_w + 6, art_top + art_h + 6), outline=255, width=max(6, w // 100))
            f_small = _load_font(max(18, w // 30), serif=False, bold=True)
            badge = f"OBB  •  {abs(book.year)} {'BCE' if (book.year or 0) < 0 else ''}".strip() if book.year else "OPENBOOKBINDER"
            bb = d.textbbox((0, 0), badge, font=f_small)
            d.text(((w - (bb[2] - bb[0])) // 2, int(h * 0.095)), badge, fill=255, font=f_small)

        # Stamp ALL title & author letters strictly onto pure CREAM INK slot (ZERO YELLOW HALO!)
        def draw_ink_text(d):
            max_tw = w * 0.80
            f_title = None
            lines: List[str] = []
            for scale, wrap_w, max_l in (
                (0.072, 19, 2),
                (0.060, 23, 2),
                (0.052, 26, 3),
                (0.044, 31, 3),
                (0.038, 35, 3),
            ):
                cand_font = _load_font(max(22, int(w * scale)), serif=True, bold=True)
                cand_lines = textwrap.wrap(book.title, width=wrap_w)
                if len(cand_lines) <= max_l and all(
                    (d.textbbox((0, 0), ln, font=cand_font)[2] - d.textbbox((0, 0), ln, font=cand_font)[0]) <= max_tw
                    for ln in cand_lines
                ):
                    f_title, lines = cand_font, cand_lines
                    break
            if f_title is None:
                f_title = _load_font(max(22, int(w * 0.038)), serif=True, bold=True)
                lines = textwrap.wrap(book.title, width=35)[:3]
            ty = int(h * 0.130)
            for line in lines:
                lb = d.textbbox((0, 0), line, font=f_title)
                d.text(((w - (lb[2] - lb[0])) // 2, ty), line, fill=255, font=f_title)
                ty += int((lb[3] - lb[1]) * 1.18)
            f_author = _load_font(max(24, int(w * 0.048)), serif=False, bold=True)
            atxt = book.author.upper()
            ab = d.textbbox((0, 0), atxt, font=f_author)
            aw = ab[2] - ab[0]
            if aw > w * 0.78:
                f_author = _load_font(max(20, int(w * 0.038)), serif=False, bold=True)
                ab = d.textbbox((0, 0), atxt, font=f_author)
                aw = ab[2] - ab[0]
            d.text(((w - aw) // 2, int(h * 0.842)), atxt, fill=255, font=f_author)

        stamp_mask(draw_accent_shapes, acc_idx, threshold=100)
        stamp_mask(draw_ink_text, ink_idx, threshold=90)

    elif face == "back":
        m1 = int(w * 0.048)
        m2 = int(w * 0.074)
        cs = max(10, w // 46)
        med_r = int(w * 0.078)
        med_cx, med_cy = w // 2, int(h * 0.13)

        def draw_accent_shapes(d):
            d.rectangle((m1, m1, w - m1, h - m1), outline=255, width=max(8, w // 76))
            if k >= 3:
                d.rectangle((m2, m2, w - m2, h - m2), outline=255, width=max(5, w // 140))
            for px, py in ((m1, m1), (w - m1, m1), (m1, h - m1), (w - m1, h - m1)):
                d.polygon([(px, py - cs), (px + cs, py), (px, py + cs), (px - cs, py)], fill=255)
            d.ellipse((med_cx - med_r, med_cy - med_r, med_cx + med_r, med_cy + med_r), fill=255)
            f_qmark = _load_font(max(100, int(w * 0.16)), serif=True, bold=True)
            qb = d.textbbox((0, 0), "\u201C", font=f_qmark)
            d.text((w // 2 - (qb[0] + qb[2]) / 2.0, int(h * 0.21)), "\u201C", fill=255, font=f_qmark)
            attr = f"— {book.author.upper()}"
            f_attr = _load_font(max(26, int(w * 0.046)), serif=False, bold=True)
            ab = d.textbbox((0, 0), attr, font=f_attr)
            if (ab[2] - ab[0]) > w * 0.78:
                f_attr = _load_font(max(22, int(w * 0.039)), serif=False, bold=True)
                ab = d.textbbox((0, 0), attr, font=f_attr)
            d.text((w // 2 - (ab[0] + ab[2]) / 2.0, int(h * 0.722)), attr, fill=255, font=f_attr)
            d.rectangle((int(w * 0.22), int(h * 0.792), int(w * 0.78), int(h * 0.792) + max(6, h // 150)), fill=255)

        def draw_bg_cutout(d):
            f_logo = _load_font(max(30, int(w * 0.052)), serif=False, bold=True)
            lb = d.textbbox((0, 0), "OBB", font=f_logo)
            d.text((med_cx - (lb[0] + lb[2]) / 2.0, med_cy - (lb[1] + lb[3]) / 2.0), "OBB", fill=255, font=f_logo)

        def draw_ink_text(d):
            raw_quote = (book.back_blurb or book.description).strip().strip('"“”')
            q_len = len(raw_quote)
            if q_len <= 68:
                q_size = max(44, int(w * 0.074))
                wrap_w = 15
            elif q_len <= 115:
                q_size = max(38, int(w * 0.064))
                wrap_w = 18
            else:
                q_size = max(32, int(w * 0.054))
                wrap_w = 21
            f_quote = _load_font(q_size, serif=False, bold=True)
            wrapped = textwrap.wrap(f"\u201C{raw_quote}\u201D", width=wrap_w)[:7]
            # Auto-fit max line width safely inside inner frame
            max_line_w = w * 0.76
            while q_size > int(w * 0.044) and any((d.textbbox((0, 0), ln, font=f_quote)[2] - d.textbbox((0, 0), ln, font=f_quote)[0]) > max_line_w for ln in wrapped):
                q_size -= 2
                f_quote = _load_font(q_size, serif=False, bold=True)
            lh = int(q_size * 1.32)
            by = max(int(h * 0.315), int(h * 0.505 - len(wrapped) * lh * 0.5))
            for ln in wrapped:
                bb = d.textbbox((0, 0), ln, font=f_quote)
                d.text((w // 2 - (bb[0] + bb[2]) / 2.0, by), ln, fill=255, font=f_quote)
                by += lh
            f_col = _load_font(max(24, int(w * 0.042)), serif=False, bold=True)
            col_text = "OPENBOOKBINDER.COM"
            cb = d.textbbox((0, 0), col_text, font=f_col)
            if (cb[2] - cb[0]) > w * 0.78:
                f_col = _load_font(max(22, int(w * 0.037)), serif=False, bold=True)
                cb = d.textbbox((0, 0), col_text, font=f_col)
            d.text((w // 2 - (cb[0] + cb[2]) / 2.0, int(h * 0.832)), col_text, fill=255, font=f_col)

        stamp_mask(draw_accent_shapes, acc_idx, threshold=95)
        stamp_mask(draw_bg_cutout, bg_idx, threshold=95)
        stamp_mask(draw_ink_text, ink_idx, threshold=85)

    else:  # SPINE — extra-bold horizontal-then-rotated typography filling ~68% of spine width!
        def draw_accent_bands(d):
            d.rectangle((0, int(h * 0.055), w, int(h * 0.082)), fill=255)
            d.rectangle((0, int(h * 0.095), w, int(h * 0.110)), fill=255)
            d.rectangle((0, int(h * 0.890), w, int(h * 0.905)), fill=255)
            d.rectangle((0, int(h * 0.918), w, int(h * 0.945)), fill=255)

        stamp_mask(draw_accent_bands, acc_idx, threshold=100)

        # Render spine text at TRUE physical square-pixel aspect ratio (never squished!)
        # Caller may pass spine_grid_w >= physical ratio for crisp horizontal sampling;
        # we draw with true aspect height `true_w` then stretch back cleanly to `w`.
        true_w = max(24, int(round(h * (14.0 / 145.7))))  # physical ~1:10.4 aspect baseline
        if title_override and len(title_override) > 0:
            true_w = max(true_w, int(round(h * 0.098)))
        canvas_len = int(h * 0.76)
        m_ink = Image.new("L", (canvas_len, true_w), 0)
        m_acc = Image.new("L", (canvas_len, true_w), 0)
        di = ImageDraw.Draw(m_ink)
        da = ImageDraw.Draw(m_acc)

        last_name = book.author.split()[-1].upper()
        a_size = max(20, int(true_w * 0.44))
        f_a = _load_font(a_size, serif=False, bold=True)
        max_author_w = int(canvas_len * 0.26)
        while a_size > 16 and (da.textbbox((0, 0), last_name, font=f_a)[2] - da.textbbox((0, 0), last_name, font=f_a)[0]) > max_author_w:
            a_size -= 2
            f_a = _load_font(a_size, serif=False, bold=True)
        ab = da.textbbox((0, 0), last_name, font=f_a)
        author_w = ab[2] - ab[0]
        author_h = ab[3] - ab[1]
        author_x = canvas_len - author_w - 10

        max_title_w = max(120, author_x - 36)
        title_str = (title_override or book.title).strip()
        f_size = max(22, int(true_w * 0.56))
        f_t = _load_font(f_size, serif=False, bold=True)
        while f_size > 16:
            tb = di.textbbox((0, 0), title_str, font=f_t)
            if (tb[2] - tb[0]) <= max_title_w and (tb[3] - tb[1]) <= int(true_w * 0.78):
                break
            f_size -= 2
            f_t = _load_font(f_size, serif=False, bold=True)
        if (di.textbbox((0, 0), title_str, font=f_t)[2] - di.textbbox((0, 0), title_str, font=f_t)[0]) > max_title_w and a_size > 18:
            a_size = max(18, int(a_size * 0.72))
            f_a = _load_font(a_size, serif=False, bold=True)
            ab = da.textbbox((0, 0), last_name, font=f_a)
            author_w = ab[2] - ab[0]
            author_h = ab[3] - ab[1]
            author_x = canvas_len - author_w - 10
            max_title_w = max(120, author_x - 36)
            while f_size > 12:
                tb = di.textbbox((0, 0), title_str, font=f_t)
                if (tb[2] - tb[0]) <= max_title_w and (tb[3] - tb[1]) <= int(true_w * 0.78):
                    break
                f_size -= 1
                f_t = _load_font(f_size, serif=False, bold=True)
        while len(title_str) > 8 and (di.textbbox((0, 0), title_str, font=f_t)[2] - di.textbbox((0, 0), title_str, font=f_t)[0]) > max_title_w:
            title_str = title_str[:-4].rstrip() + "..."

        tb = di.textbbox((0, 0), title_str, font=f_t)
        th = tb[3] - tb[1]
        di.text((10, (true_w - th) // 2 - tb[1]), title_str, fill=255, font=f_t)

        mid_x = max(10 + (tb[2] - tb[0]) + 14, author_x - 16)
        if mid_x < author_x - 6:
            ds = max(6, int(true_w * 0.14))
            da.polygon([(mid_x, true_w // 2 - ds), (mid_x + ds, true_w // 2), (mid_x, true_w // 2 + ds), (mid_x - ds, true_w // 2)], fill=255)
        da.text((author_x, (true_w - author_h) // 2 - ab[1]), last_name, fill=255, font=f_a)

        rot_ink_im = m_ink.rotate(270, expand=True).resize((w, canvas_len), Image.Resampling.NEAREST)
        rot_acc_im = m_acc.rotate(270, expand=True).resize((w, canvas_len), Image.Resampling.NEAREST)
        rot_ink = np.asarray(rot_ink_im)
        rot_acc = np.asarray(rot_acc_im)
        y0 = int(h * 0.12)
        y1 = min(h, y0 + rot_ink.shape[0])
        labels[y0:y1, :w][rot_acc[: y1 - y0, :w] >= 90] = acc_idx
        labels[y0:y1, :w][rot_ink[: y1 - y0, :w] >= 90] = ink_idx

        # Crisp round bottom cream dot (corrected for aspect ratio!)
        dot_rx = max(8, int(w * 0.16))
        dot_ry = max(6, int(dot_rx * (true_w / float(w))))
        stamp_mask(lambda d: d.ellipse((w // 2 - dot_rx, int(h * 0.962) - dot_ry,
                                        w // 2 + dot_rx, int(h * 0.962) + dot_ry), fill=255),
                   ink_idx, threshold=90)

    # Preview image (un-mirrored for human viewing)
    pal_rgb = np.asarray([_hex_to_rgb(c) for c in ordered], dtype=np.uint8)
    preview_im = Image.fromarray(pal_rgb[labels], mode="RGB")

    # Mirror X only AFTER building preview if printing face-down!
    if flip_x:
        labels = np.ascontiguousarray(np.fliplr(labels))
    return labels, preview_im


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
