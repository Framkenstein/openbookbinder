"""Universal Book-to-Print PDF engine for OpenBookBinder (OBB).

Produces printer-friendly PDFs that work on literally ANY home printer:
1. Cleanly typeset Reader PDF (title page, copyright/public-domain notice,
   mirror margins, running headers, folio page numbers, chapters).
2. Imposed Booklet / Signature PDF:
   - Saddle-Stitch (all sheets nested in 1 fold)
   - Sewn / Glued Signatures (16-page or 32-page signatures — real bookbinding!)
3. Duplex modes:
   - Auto-Duplex: single landscape PDF (flip on short edge)
   - Manual Duplex: separate `_Fronts.pdf` + `_Backs_Reversed.pdf` so any
     non-duplex inkjet/laser printer works effortlessly!
4. 1-page printable **OBB Book Assembly Guide PDF** tying the printed paper
   block to the exact 3D-printed multi-color cover & spine hinge specs!
"""

from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Dict, List, Tuple

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

from backend.config import EXPORTS_DIR, PAPER_PRESETS, TRIM_PRESETS
from backend.models import BookRecord, PrintBookRequest, SpineCalcRequest, SpineCalcResponse
from backend.print_engine.fetcher import parse_chapters_and_paragraphs
from backend.print_engine.spine import calculate_spine


def _paginate_book_to_pages(
    book: BookRecord,
    raw_text: str,
    page_w_pt: float,
    page_h_pt: float,
    font_size_pt: float,
    max_pages: int,
) -> List[Dict]:
    """Flow text into structured logical pages (title + notice + body + colophon)."""
    gutter = 14.0 * mm
    outer = 10.0 * mm
    top_m = 13.0 * mm
    bot_m = 13.0 * mm
    usable_w = page_w_pt - gutter - outer
    usable_h = page_h_pt - top_m - bot_m

    body_style = ParagraphStyle(
        "obb_body",
        fontName="Times-Roman",
        fontSize=font_size_pt,
        leading=font_size_pt * 1.38,
        alignment=TA_JUSTIFY,
        spaceAfter=font_size_pt * 0.45,
        textColor=colors.HexColor("#1A1916"),
    )
    heading_style = ParagraphStyle(
        "obb_h1",
        fontName="Times-Bold",
        fontSize=font_size_pt + 3.0,
        leading=(font_size_pt + 3.0) * 1.3,
        alignment=TA_CENTER,
        spaceBefore=font_size_pt * 1.2,
        spaceAfter=font_size_pt * 0.9,
        textColor=colors.HexColor("#111111"),
    )

    pages: List[Dict] = [
        {"kind": "title", "items": [], "page_num": 1},
        {"kind": "notice", "items": [], "page_num": 2},
    ]

    chapters = parse_chapters_and_paragraphs(raw_text)
    current_items: List[Tuple[Paragraph, float]] = []
    used_h = 0.0

    def flush_page():
        nonlocal current_items, used_h
        if current_items:
            pages.append({"kind": "body", "items": current_items, "page_num": len(pages) + 1})
            current_items = []
            used_h = 0.0

    for heading, paras in chapters:
        if len(pages) >= max_pages - 1:
            break
        if heading:
            # Start major chapter cleanly if page already > 60% full
            if used_h > usable_h * 0.58:
                flush_page()
            safe_h = heading.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            hp = Paragraph(safe_h, heading_style)
            _, hh = hp.wrap(usable_w, usable_h)
            if used_h + hh + 12 > usable_h and current_items:
                flush_page()
            current_items.append((hp, hh + 8))
            used_h += hh + 8

        for p_text in paras:
            if len(pages) >= max_pages - 1:
                break
            safe = p_text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            para = Paragraph(safe, body_style)
            _, ph = para.wrap(usable_w, usable_h)
            if ph > usable_h:
                # Very long paragraph: clip nicely so ReportLab never loops
                safe = safe[: int(len(safe) * (usable_h / ph) * 0.85)] + "..."
                para = Paragraph(safe, body_style)
                _, ph = para.wrap(usable_w, usable_h)
            if used_h + ph + 4 > usable_h and current_items:
                flush_page()
            current_items.append((para, ph + 4))
            used_h += ph + 4

    flush_page()

    # Add crisp OBB colophon as last content page before blank padding
    pages.append({"kind": "colophon", "items": [], "page_num": len(pages) + 1})

    # Pad to multiple of 4 for clean folded sheets
    while len(pages) % 4 != 0:
        pages.append({"kind": "blank", "items": [], "page_num": len(pages) + 1})

    return pages


def _draw_logical_page(
    c: canvas.Canvas,
    page_data: Dict,
    book: BookRecord,
    x0: float,
    y0: float,
    page_w: float,
    page_h: float,
    is_verso: bool,
    trim_marks: bool = True,
) -> None:
    """Render one logical book page onto a canvas rectangle (x0, y0, w, h)."""
    c.saveState()
    c.translate(x0, y0)

    # Optional subtle trim guide ticks at corners
    if trim_marks:
        c.setStrokeColor(colors.HexColor("#BBBBBB"))
        c.setLineWidth(0.35)
        tick = 3.5 * mm
        for cx, cy, dx, dy in (
            (0, 0, tick, 0), (0, 0, 0, tick),
            (page_w, 0, -tick, 0), (page_w, 0, 0, tick),
            (0, page_h, tick, 0), (0, page_h, 0, -tick),
            (page_w, page_h, -tick, 0), (page_w, page_h, 0, -tick),
        ):
            c.line(cx, cy, cx + dx, cy + dy)

    kind = page_data["kind"]
    page_num = page_data["page_num"]

    if kind == "blank":
        c.restoreState()
        return

    if kind == "title":
        c.setStrokeColor(colors.HexColor("#C89B3C"))
        c.setLineWidth(1.0)
        m = 10 * mm
        c.rect(m, m, page_w - 2 * m, page_h - 2 * m)
        c.setFillColor(colors.HexColor("#1A1916"))
        c.setFont("Times-Bold", 17)
        title_lines = _wrap_simple(book.title, 20)
        ty = page_h * 0.64
        for line in title_lines:
            c.drawCentredString(page_w / 2, ty, line)
            ty -= 21
        c.setStrokeColor(colors.HexColor("#C89B3C"))
        c.line(page_w * 0.34, ty + 4, page_w * 0.66, ty + 4)
        c.setFont("Times-Italic", 11)
        c.drawCentredString(page_w / 2, ty - 18, book.author)
        c.setFont("Helvetica-Bold", 7.2)
        c.setFillColor(colors.HexColor("#777777"))
        c.drawCentredString(page_w / 2, 18 * mm, "OPENBOOKBINDER  •  HOME-PRINTED HEIRLOOM EDITION")
        c.restoreState()
        return

    if kind == "notice":
        c.setFillColor(colors.HexColor("#555555"))
        c.setFont("Helvetica-Bold", 7.5)
        c.drawCentredString(page_w / 2, page_h * 0.30, "OPENBOOKBINDER EDITION")
        c.setFont("Times-Roman", 7.8)
        lines = [
            f"Title: {book.title}",
            f"Author: {book.author}",
            "Source: Public Domain (Project Gutenberg / OBB)",
            "Formatted & Imposed via openbookbinder.com",
            "Print on any printer • Bind in a 3D-printed OBB cover",
        ]
        ny = page_h * 0.25
        for ln in lines:
            c.drawCentredString(page_w / 2, ny, ln)
            ny -= 11
        c.restoreState()
        return

    if kind == "colophon":
        c.setFillColor(colors.HexColor("#333333"))
        c.setFont("Times-Bold", 10)
        c.drawCentredString(page_w / 2, page_h * 0.54, "COLOPHON")
        c.setFont("Times-Italic", 8.2)
        c.drawCentredString(page_w / 2, page_h * 0.48, "Printed by you, bound with OpenBookBinder.")
        c.setFont("Helvetica", 7)
        c.setFillColor(colors.HexColor("#777777"))
        c.drawCentredString(page_w / 2, page_h * 0.43, "openbookbinder.com  •  Stream. Listen. Print. Bind in 3D.")
        c.restoreState()
        return

    # Body page with mirror margins!
    gutter = 14.0 * mm
    outer = 10.0 * mm
    left_m = outer if is_verso else gutter
    top_m = 13.0 * mm
    usable_w = page_w - gutter - outer

    # Running header
    c.setFont("Helvetica", 6.2)
    c.setFillColor(colors.HexColor("#888888"))
    hdr = book.author.upper() if is_verso else book.title.upper()[:34]
    c.drawCentredString(left_m + usable_w / 2, page_h - 8.2 * mm, hdr)

    # Content items
    cursor_y = page_h - top_m
    for para, h_alloc in page_data["items"]:
        _, ph = para.wrap(usable_w, page_h)
        para.drawOn(c, left_m, cursor_y - ph)
        cursor_y -= h_alloc

    # Page number footer
    c.setFont("Times-Roman", 7.8)
    c.setFillColor(colors.HexColor("#555555"))
    c.drawCentredString(left_m + usable_w / 2, 7.0 * mm, str(page_num))
    c.restoreState()


def _wrap_simple(text: str, width: int) -> List[str]:
    words = text.split()
    lines, cur = [], ""
    for w in words:
        if len(cur) + len(w) + 1 <= width:
            cur = f"{cur} {w}".strip()
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines or [text]


def _compute_sheet_imposition(total_pages: int, mode: str, sig_pages: int) -> List[Tuple[Tuple[int, int], Tuple[int, int]]]:
    """Return list of sheets: [((front_left, front_right), (back_left, back_right)), ...] 1-indexed."""
    return [item[0] for item in _compute_sheet_imposition_with_meta(total_pages, mode, sig_pages)]


def _compute_sheet_imposition_with_meta(
    total_pages: int,
    mode: str,
    sig_pages: int,
) -> List[Tuple[Tuple[Tuple[int, int], Tuple[int, int]], Dict[str, int]]]:
    """Return imposed sheets paired with signature packet metadata for clear sorting labels."""
    assert total_pages % 4 == 0
    if mode == "saddle_stitch":
        sig_size = total_pages
    else:
        sig_size = max(8, min(32, (sig_pages // 4) * 4))

    # Count total signatures first
    sig_chunks: List[Tuple[int, int]] = []
    off = 0
    while off < total_pages:
        chk = min(sig_size, total_pages - off)
        while chk % 4 != 0:
            chk += 1
        sig_chunks.append((off, chk))
        off += chk

    sig_total = len(sig_chunks)
    out: List[Tuple[Tuple[Tuple[int, int], Tuple[int, int]], Dict[str, int]]] = []
    for sig_idx, (offset, chunk) in enumerate(sig_chunks, start=1):
        num_sheets = chunk // 4
        for s in range(num_sheets):
            fl = offset + chunk - 2 * s
            fr = offset + 1 + 2 * s
            bl = offset + 2 + 2 * s
            br = offset + chunk - 1 - 2 * s
            meta = {
                "sig_idx": sig_idx,
                "sig_total": sig_total,
                "sheet_idx": s + 1,
                "sheet_total": num_sheets,
                "p_start": offset + 1,
                "p_end": min(total_pages, offset + chunk),
            }
            out.append((((fl, fr), (bl, br)), meta))
    return out


def _render_assembly_guide_pdf(
    out_path: Path,
    book: BookRecord,
    spine: SpineCalcResponse,
    duplex_mode: str,
    trim_label: str,
) -> None:
    """Create a clean 1-page printable Book Assembly & 3D Cover Binding Guide."""
    w, h = 215.9 * mm, 279.4 * mm  # US Letter portrait
    c = canvas.Canvas(str(out_path), pagesize=(w, h))

    # Top header banner
    c.setFillColor(colors.HexColor("#0B0C10"))
    c.rect(0, h - 42 * mm, w, 42 * mm, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#E5A93C"))
    c.setFont("Helvetica-Bold", 9)
    c.drawString(16 * mm, h - 15 * mm, "OPENBOOKBINDER.COM  •  BOOK ASSEMBLY & 3D BINDING GUIDE")
    c.setFillColor(colors.HexColor("#F5F1E8"))
    c.setFont("Times-Bold", 20)
    c.drawString(16 * mm, h - 26 * mm, book.title[:48])
    c.setFont("Helvetica", 10.5)
    c.setFillColor(colors.HexColor("#B8BCC6"))
    c.drawString(16 * mm, h - 34 * mm, f"by {book.author}   |   Trim: {trim_label}   |   Paper: {spine.paper_label}")

    # Quick Spec Grid
    y = h - 56 * mm
    c.setFillColor(colors.HexColor("#181A20"))
    c.setFont("Helvetica-Bold", 11)
    c.drawString(16 * mm, y, "1. EXACT BUILD SPECIFICATIONS (AUTO-SYNCED TO YOUR 3D .3MF)")
    y -= 6 * mm
    specs = [
        ("Pages / Folded Sheets", f"{spine.page_count} pages  ({spine.sheets_total} sheets)"),
        ("Binding Style", f"{spine.signature_count} signature(s) × {spine.signature_pages} pages"),
        ("Text Block Thickness", f"{spine.text_block_thickness_mm:.2f} mm (incl. swell + glue)"),
        ("3D Cover Outer Size", f"{spine.cover_width_mm:.1f} × {spine.cover_height_mm:.1f} mm"),
        ("3D Spine Outer Width", f"{spine.outer_spine_width_mm:.1f} mm (cavity {spine.inner_spine_clearance_mm:.1f} mm)"),
        ("Hinge Pins Needed", f"2 × straight pieces of 1.75 mm filament, {spine.cover_height_mm - 2.0:.0f} mm long"),
    ]
    box_w = (w - 32 * mm - 8 * mm) / 2
    for idx, (label, val) in enumerate(specs):
        col = idx % 2
        row = idx // 2
        bx = 16 * mm + col * (box_w + 8 * mm)
        by = y - row * 17 * mm - 13 * mm
        c.setFillColor(colors.HexColor("#F5F1E8"))
        c.roundRect(bx, by, box_w, 13 * mm, 2 * mm, fill=1, stroke=0)
        c.setFillColor(colors.HexColor("#777268"))
        c.setFont("Helvetica-Bold", 7)
        c.drawString(bx + 4 * mm, by + 8.5 * mm, label.upper())
        c.setFillColor(colors.HexColor("#14161D"))
        c.setFont("Helvetica-Bold", 9.5)
        c.drawString(bx + 4 * mm, by + 3.2 * mm, val)

    # Step-by-step instructions
    y = y - 62 * mm
    c.setFillColor(colors.HexColor("#181A20"))
    c.setFont("Helvetica-Bold", 11)
    c.drawString(16 * mm, y, "2. PAPER PRINTING & FOLDING")
    y -= 7 * mm
    c.setFont("Helvetica", 9.2)
    steps_paper = [
        f"• Print Scale: ALWAYS select 100% / Actual Size (disable 'Fit to Page').",
        f"• Duplex Mode: {'MANUAL — Print _Fronts.pdf first, flip stack along SHORT edge, then print _Backs_Reversed.pdf.' if duplex_mode == 'manual' else 'AUTO-DUPLEX — Print single PDF, flip on SHORT edge (tablet/landscape flip).'}",
        "• Trim along the faint corner crop ticks with a ruler + craft knife or guillotine (if using Pocket / Square trim).",
        "• Fold each sheet in half cleanly (crease firmly with a bone folder or card edge).",
        "• Group sheets by the faint bottom-fold label (e.g. 'SIG 1/12 • SHT 1/8 • p.1-32'). Fold each signature's sheets nested together along the center dashed line so pages read in exact order!",
        "• Open each folded signature like a V, drop its center crease straight into OBB_paper_drill_jig (on scrap cardboard/wood) flush against the end-stop, and punch/drill straight through every Ø2.6 mm center-fold hole.",
    ]
    for st in steps_paper:
        c.drawString(18 * mm, y, st[:108])
        y -= 6.2 * mm
        if len(st) > 108:
            c.drawString(21 * mm, y, st[108:])
            y -= 5.8 * mm

    y -= 5 * mm
    c.setFont("Helvetica-Bold", 11)
    c.drawString(16 * mm, y, "3. 3D COVER PRINTING (BAMBU STUDIO / ORCASLICER / PRUSASLICER)")
    y -= 7 * mm
    c.setFont("Helvetica", 9.2)
    steps_3d = [
        "• Open the generated .3mf file — Front Cover, Spine, and Back Cover load pre-colored & pre-arranged.",
        "• Flush Face-Down Inlay (Recommended): Keep artwork facing DOWN on a smooth or textured PEI build plate for a gorgeous, factory-flat finish with zero top layer lines!",
        "• Recommended Settings: 0.4 mm nozzle, 0.16 mm layer height (0.20 mm first layer), 3 walls, 20% gyroid infill, PLA Matte.",
        "• No supports needed on standard 1.75 mm filament-pin knuckle hinges!",
    ]
    for st in steps_3d:
        c.drawString(18 * mm, y, st[:108])
        y -= 6.2 * mm
        if len(st) > 108:
            c.drawString(21 * mm, y, st[108:])
            y -= 5.8 * mm

    y -= 5 * mm
    c.setFont("Helvetica-Bold", 11)
    c.drawString(16 * mm, y, "4. FINAL ASSEMBLY (5 MINUTES)")
    y -= 7 * mm
    c.setFont("Helvetica", 9.2)
    steps_asm = [
        "• Align Front Cover knuckles to the left side of the Spine knuckles and push one straight piece of 1.75 mm PLA/PETG filament through the hinge bore (snip flush + tiny dot of CA glue on end).",
        "• Repeat on the right side for the Back Cover.",
        "• Sew each folded signature pamphlet onto OBB_inner_spine_carrier's parallel hole rows (1 signature per row, or group 2–3 thin pamphlets per row — knots sit flush inside the per-row underside grooves!).",
        "• Slide the sewn OBB_inner_spine_carrier straight down into OBB_spine's inward 45° clip rails until it seats flush against the bottom stop — zero glue needed and covers stay swappable! (Or glue optionally for a permanent bond.)",
    ]
    for st in steps_asm:
        c.drawString(18 * mm, y, st[:108])
        y -= 6.2 * mm
        if len(st) > 108:
            c.drawString(21 * mm, y, st[108:])
            y -= 5.8 * mm

    # Visual fold & flip diagram at bottom
    dy = 22 * mm
    c.setFillColor(colors.HexColor("#F5F1E8"))
    c.roundRect(16 * mm, dy, w - 32 * mm, 36 * mm, 3 * mm, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#14161D"))
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(22 * mm, dy + 28 * mm, "QUICK VISUAL: SHORT-EDGE FLIP & HINGE PIN ALIGNMENT")
    # Mini sheet diagram
    sx, sy = 26 * mm, dy + 7 * mm
    c.setStrokeColor(colors.HexColor("#14161D"))
    c.setLineWidth(1.0)
    c.rect(sx, sy, 34 * mm, 16 * mm, fill=0)
    c.line(sx + 17 * mm, sy, sx + 17 * mm, sy + 16 * mm)
    c.setFont("Helvetica-Bold", 7)
    c.drawCentredString(sx + 8.5 * mm, sy + 7 * mm, "BACK (p.4)")
    c.drawCentredString(sx + 25.5 * mm, sy + 7 * mm, "FRONT (p.1)")
    c.drawString(sx + 39 * mm, sy + 6.5 * mm, "──▶  Fold on center line  ──▶  Insert 1.75 mm pin")

    # Mini 3D cover hinge sketch
    hx = 136 * mm
    c.setFillColor(colors.HexColor("#C89B3C"))
    c.rect(hx, sy + 2 * mm, 16 * mm, 13 * mm, fill=1, stroke=0)
    c.rect(hx + 24 * mm, sy + 2 * mm, 16 * mm, 13 * mm, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#1F352E"))
    c.rect(hx + 17.5 * mm, sy + 2 * mm, 5 * mm, 13 * mm, fill=1, stroke=0)
    c.setStrokeColor(colors.HexColor("#E06A5E"))
    c.setLineWidth(1.4)
    c.line(hx + 16.75 * mm, sy - 0.5 * mm, hx + 16.75 * mm, sy + 17.5 * mm)
    c.line(hx + 23.25 * mm, sy - 0.5 * mm, hx + 23.25 * mm, sy + 17.5 * mm)
    c.setFillColor(colors.HexColor("#555555"))
    c.setFont("Helvetica", 6.2)
    c.drawCentredString(hx + 20 * mm, sy - 4 * mm, "1.75 mm filament pins")

    c.save()


def generate_print_bundle(
    job_id: str,
    book: BookRecord,
    raw_text: str,
    req: PrintBookRequest,
) -> Tuple[Dict[str, str], SpineCalcResponse, int, List[str]]:
    """Build print-ready PDFs + Assembly Guide and return (file_paths, spine, pages_count, instructions)."""
    trim = TRIM_PRESETS.get(req.trim_id) or TRIM_PRESETS["pocket_a1mini"]
    page_w_pt = trim["page_w_mm"] * mm
    page_h_pt = trim["page_h_mm"] * mm
    sheet_w_pt = trim["sheet_w_mm"] * mm
    sheet_h_pt = trim["sheet_h_mm"] * mm

    effective_max_pages = 1600 if req.full_book else req.max_pages
    logical_pages = _paginate_book_to_pages(
        book=book,
        raw_text=raw_text,
        page_w_pt=page_w_pt,
        page_h_pt=page_h_pt,
        font_size_pt=req.font_size_pt,
        max_pages=effective_max_pages,
    )
    total_pages = len(logical_pages)

    spine = calculate_spine(
        SpineCalcRequest(
            page_count=total_pages,
            paper_id=req.paper_id,
            trim_id=req.trim_id,
            binding_mode="saddle_stitch" if req.imposition_mode == "saddle_stitch" else "signatures",
            signature_pages=req.signature_pages,
        )
    )

    job_dir = EXPORTS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    files: Dict[str, str] = {}
    safe_slug = "".join(ch if ch.isalnum() else "_" for ch in book.title)[:28].strip("_")

    # Always write a clean single-page sequential Reader PDF
    reader_path = job_dir / f"{safe_slug}_Reader.pdf"
    rc = canvas.Canvas(str(reader_path), pagesize=(page_w_pt, page_h_pt))
    for i, lp in enumerate(logical_pages):
        _draw_logical_page(rc, lp, book, 0, 0, page_w_pt, page_h_pt, is_verso=(i % 2 == 1), trim_marks=False)
        rc.showPage()
    rc.save()
    files["reader_pdf"] = str(reader_path)

    # Calculate center placement of the 2-up spread on the sheet
    spread_w = 2 * page_w_pt
    x_off = max(0.0, (sheet_w_pt - spread_w) / 2.0)
    y_off = max(0.0, (sheet_h_pt - page_h_pt) / 2.0)

    def draw_spread(c: canvas.Canvas, left_num: int, right_num: int, meta: Dict[str, int] | None = None, side_tag: str = ""):
        # Light center fold line
        c.setStrokeColor(colors.HexColor("#DDDDDD"))
        c.setDash(3, 3)
        c.line(sheet_w_pt / 2.0, 4 * mm, sheet_w_pt / 2.0, sheet_h_pt - 4 * mm)
        c.setDash()
        if meta:
            # Faint sorting label right along the bottom fold margin so multi-signature stacks sort effortlessly!
            tag = (
                f"SIG {meta['sig_idx']}/{meta['sig_total']}  •  "
                f"SHT {meta['sheet_idx']}/{meta['sheet_total']} ({'OUTER' if meta['sheet_idx'] == 1 else ('INNER' if meta['sheet_idx'] == meta['sheet_total'] else 'MID')})  •  "
                f"p.{meta['p_start']}–{meta['p_end']}"
                + (f"  •  {side_tag}" if side_tag else "")
            )
            c.setFillColor(colors.HexColor("#9E9E9E"))
            c.setFont("Helvetica", 5.8)
            c.drawCentredString(sheet_w_pt / 2.0, 2.6 * mm, tag)
        if 1 <= left_num <= total_pages:
            _draw_logical_page(c, logical_pages[left_num - 1], book, x_off, y_off, page_w_pt, page_h_pt, is_verso=True, trim_marks=req.include_bleed_marks)
        if 1 <= right_num <= total_pages:
            _draw_logical_page(c, logical_pages[right_num - 1], book, x_off + page_w_pt, y_off, page_w_pt, page_h_pt, is_verso=False, trim_marks=req.include_bleed_marks)

    sheets_with_meta = _compute_sheet_imposition_with_meta(total_pages, req.imposition_mode, req.signature_pages)

    if req.duplex_mode == "manual":
        fronts_path = job_dir / f"{safe_slug}_STEP1_Fronts.pdf"
        backs_path = job_dir / f"{safe_slug}_STEP2_Backs_Reversed.pdf"
        fc = canvas.Canvas(str(fronts_path), pagesize=(sheet_w_pt, sheet_h_pt))
        for ((fl, fr), _), meta in sheets_with_meta:
            draw_spread(fc, fl, fr, meta=meta, side_tag="FRONT")
            fc.showPage()
        fc.save()

        bc = canvas.Canvas(str(backs_path), pagesize=(sheet_w_pt, sheet_h_pt))
        for (_, (bl, br)), meta in sheets_with_meta:
            draw_spread(bc, bl, br, meta=meta, side_tag="BACK")
            bc.showPage()
        bc.save()
        files["fronts_pdf"] = str(fronts_path)
        files["backs_pdf"] = str(backs_path)
        instructions = [
            f"Full layout: {total_pages} book pages imposed into {spine.signature_count} folded pamphlet(s) ({spine.signature_pages} pp each) across {len(sheets_with_meta)} sheets per side.",
            f"Each sheet prints a faint bottom-margin label ('SIG X/Y • SHT A/B • p.N–M') so you can sort and nest each pamphlet in seconds!",
            f"Step 1: Print '{fronts_path.name}' at 100% scale (Actual Size, Landscape).",
            "Step 2: Take the printed stack straight out, flip it over like turning a book page (short edge), and place it back in your printer tray.",
            f"Step 3: Print '{backs_path.name}' at 100% scale. Done — zero auto-duplex hardware required!",
            f"Step 4: Open each folded pamphlet like a V in OBB_paper_drill_jig (on scrap cardboard), punch/drill straight down the center fold crease, sew onto OBB_inner_spine_carrier rows, and slide into your 3D cover ({spine.outer_spine_width_mm:.1f} mm spine).",
        ]
    else:
        auto_path = job_dir / f"{safe_slug}_AutoDuplex_Booklet.pdf"
        ac = canvas.Canvas(str(auto_path), pagesize=(sheet_w_pt, sheet_h_pt))
        for ((fl, fr), (bl, br)), meta in sheets_with_meta:
            draw_spread(ac, fl, fr, meta=meta, side_tag="FRONT")
            ac.showPage()
            draw_spread(ac, bl, br, meta=meta, side_tag="BACK")
            ac.showPage()
        ac.save()
        files["booklet_pdf"] = str(auto_path)
        instructions = [
            f"Full layout: {total_pages} book pages imposed into {spine.signature_count} folded pamphlet(s) ({spine.signature_pages} pp each) across {len(sheets_with_meta)} sheets per side.",
            f"Print '{auto_path.name}' at 100% scale (Actual Size, Landscape) -> Duplex FLIP ON SHORT EDGE.",
            "Sort sheets using the faint bottom-margin 'SIG X/Y • SHT A/B' tag, nest & fold each pamphlet, punch center-fold holes in OBB_paper_drill_jig, and sew onto OBB_inner_spine_carrier.",
            f"Your exact 3D cover spine width is {spine.outer_spine_width_mm:.1f} mm (cavity {spine.inner_spine_clearance_mm:.1f} mm).",
        ]

    if req.include_assembly_guide:
        guide_path = job_dir / f"{safe_slug}_OBB_Assembly_Guide.pdf"
        _render_assembly_guide_pdf(guide_path, book, spine, req.duplex_mode, trim["label"])
        files["assembly_guide_pdf"] = str(guide_path)

    return files, spine, total_pages, instructions
