"""Exact spine thickness & cover-fit calculator for OpenBookBinder (OBB).

Connects the paper-printer side directly to the 3D-printer side:
- Single leaf thickness × (page_count / 2)
- Plus signature fold swell allowance (real bookbinding physics!)
- Plus optional PVA glue / mull / endpaper allowance
- Plus clearance for easy drop-in / snap fit inside the 3D-printed spine cradle
"""

from __future__ import annotations

import math
from typing import List

from backend.config import PAPER_PRESETS, TRIM_PRESETS
from backend.models import SpineCalcRequest, SpineCalcResponse


def calculate_spine(req: SpineCalcRequest) -> SpineCalcResponse:
    paper = PAPER_PRESETS.get(req.paper_id) or PAPER_PRESETS["24lb_premium"]
    trim = TRIM_PRESETS.get(req.trim_id) or TRIM_PRESETS["pocket_a1mini"]

    # Round page count up to a multiple of 4 (required for folded sheets)
    padded_pages = int(math.ceil(req.page_count / 4.0) * 4)
    leaves = padded_pages / 2.0
    sheets_total = int(math.ceil(padded_pages / 4.0))

    if req.binding_mode == "saddle_stitch":
        sig_pages = padded_pages
        sig_count = 1
        # Saddle-stitch folds less swelling than multi-signature stacks
        swell_mm = min(1.8, 0.04 * sheets_total)
    else:
        sig_pages = max(8, min(32, (req.signature_pages // 4) * 4))
        sig_count = max(1, int(math.ceil(padded_pages / float(sig_pages))))
        # Typical Smyth-sewn / glued fold swell ~0.18 mm per signature
        swell_mm = round(0.18 * sig_count, 2)

    raw_mm = round(leaves * paper["thickness_mm"], 2)
    glue_mm = 1.0 if req.include_glue_allowance else 0.0
    text_block_mm = round(raw_mm + swell_mm + glue_mm, 2)

    # Ensure minimum practical spine cavity so knuckle hinge / text-block lip prints cleanly
    inner_clearance_mm = round(max(4.5, text_block_mm + req.clearance_mm), 2)
    shell_wall_mm = 2.4
    outer_spine_mm = round(inner_clearance_mm + 2 * 1.6, 2)

    # Hardcover board overhangs the paper by 3.0 mm top, bottom, and fore-edge
    board_overhang = 3.0
    cover_h_mm = round(trim["page_h_mm"] + 2 * board_overhang, 2)
    cover_w_mm = round(trim["page_w_mm"] + board_overhang, 2)

    # A1 mini bed is 180 x 180 mm (leave 6 mm brim/margin -> 174 mm effective)
    fits_parts = cover_w_mm <= 174.0 and cover_h_mm <= 174.0
    total_spread_w = round(2 * cover_w_mm + outer_spine_mm + 8.0, 2)
    fits_spread = total_spread_w <= 174.0 and cover_h_mm <= 174.0

    # Rough desktop inkjet/laser print time (~22 sec/sheet duplex)
    est_min = max(1, int(round(sheets_total * 0.4)))

    notes: List[str] = []
    if fits_parts:
        notes.append(f"Individual Front/Back/Spine plates ({cover_w_mm:.1f}×{cover_h_mm:.1f} mm) fit cleanly on a Bambu Lab A1 mini (180×180 mm)!")
    else:
        notes.append(f"Cover board ({cover_w_mm:.1f}×{cover_h_mm:.1f} mm) exceeds 180 mm — use a 256 mm+ bed (P1S/X1C/A1) or switch to Compact Pocket / Children's Square trim for A1 mini.")

    if req.binding_mode == "saddle_stitch" and sheets_total > 12:
        notes.append("Over 12 folded sheets — switching to 16-page Signatures will lie flatter and look much cleaner!")
    if paper["gsm"] >= 120:
        notes.append("Heavyweight paper selected — awesome opacity for children's illustrations and zero bleed-through.")

    return SpineCalcResponse(
        page_count=padded_pages,
        sheets_total=sheets_total,
        signature_count=sig_count,
        signature_pages=sig_pages,
        paper_label=paper["label"],
        leaf_thickness_mm=paper["thickness_mm"],
        raw_text_block_mm=raw_mm,
        swell_allowance_mm=round(swell_mm, 2),
        glue_allowance_mm=glue_mm,
        text_block_thickness_mm=text_block_mm,
        inner_spine_clearance_mm=inner_clearance_mm,
        outer_spine_width_mm=outer_spine_mm,
        cover_height_mm=cover_h_mm,
        cover_width_mm=cover_w_mm,
        fits_a1_mini_parts=fits_parts,
        fits_a1_mini_spread=fits_spread,
        estimated_print_minutes_pages=est_min,
        notes=notes,
    )
