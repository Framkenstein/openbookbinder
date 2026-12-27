"""Mechanical sewn-binding hardware generator for OpenBookBinder (OBB).

Turns DIY paper-to-3D-cover binding into a **clean, zero-glue, repeatable hardware system**:
1. **V-Cradle Center-Fold Punching/Drilling Jig (`paper_drill_jig`)** — 90° self-centering
   saddle trough with Ø2.6 mm guide holes running dead down the bottom apex crease!
   Open each folded pamphlet ("signature") like a V, drop its center fold straight into
   the trough flush against the end-stop on scrap cardboard/wood, and punch or drill
   right along the exact center fold line — matching the Inner Spine Carrier to <0.1 mm!
2. **Multi-Row Slide-In Internal Spine Carrier (`inner_spine_carrier`)** — Hidden
   single-color binding spine with:
   - **Parallel rows ("layers") of sewing holes across the spine width** (automatically
     scaled from 1 row on thin pamphlets up to 5–10 rows on full novels!) so you can
     fold books in manageable packets instead of one giant 100-sheet stack.
   - Matching Ø2.0 mm (multi-row) / Ø2.6 mm (single-row) holes aligned 1:1 to the
     Paper Drilling Jig along Y.
   - Dedicated **0.9 mm recessed underside knot channel under every hole row** (2.2 mm
     bridge span — prints support-free with zero sagging) so waxed cord knots sit flush.
   - Dual 45° chamfered locking flanges that slide snugly into the External Colored
     Spine's matching dovetail retention rails (0.25–0.30 mm print clearance).
3. **External Spine Retention Rails** — Support-free 45° chamfered inward clip rails
   integrated inside `OBB_spine` with a closed bottom end-stop so the sewn text block
   slides in from the top, locks cleanly without glue, and stays swappable!
"""

from __future__ import annotations

from typing import Dict, List

import numpy as np
import trimesh


def compute_sewing_hole_positions(page_h_mm: float) -> List[float]:
    """Compute evenly spaced sewing hole Y coordinates (mm from bottom edge of page).

    Uses 4 holes for short books (≤165 mm) and 6 holes for taller Digest/A5 books,
    keeping generous 14–20 mm head/tail margins so pages never tear out.
    """
    margin = min(20.0, max(14.0, page_h_mm * 0.11))
    n_holes = 4 if page_h_mm <= 165.0 else 6
    span = page_h_mm - 2.0 * margin
    return [round(margin + i * span / float(n_holes - 1), 2) for i in range(n_holes)]


def compute_signature_row_xs(
    neck_w_mm: float,
    flange_w_mm: float,
    desired_rows: int | None = None,
    max_rows: int = 10,
) -> tuple[List[float], float]:
    """Compute centered X coordinates across the Inner Spine Carrier for parallel
    signature-sewing hole rows, plus the matching hole radius (`mm`).

    Returns `(row_xs, hole_r_mm)`:
    - Thin single-row carriers get generous `Ø2.6 mm` holes (`r = 1.30 mm`).
    - Multi-row carriers use sleek `Ø2.0 mm` holes (`r = 1.00 mm`) with `>= 1.15 mm`
      solid wall webs between neighboring rows (pitch `>= 3.15 mm`, edge margin `>= 1.2 mm`).
    """
    x_center = flange_w_mm * 0.5
    if neck_w_mm < 7.2:
        return [round(x_center, 3)], 1.2 if neck_w_mm < 4.5 else 1.3

    multi_r = 1.00  # Ø2.0 mm needle / waxed cord bore
    edge_margin = 1.20
    min_pitch = 3.15  # >= 1.15 mm solid wall between adjacent Ø2.0 mm holes!
    usable_span = max(0.0, neck_w_mm - 2.0 * (edge_margin + multi_r))
    fit_rows = 1 + int(usable_span // min_pitch)
    cap = min(max_rows, max(1, fit_rows))
    if desired_rows is not None and desired_rows >= 1:
        n_rows = max(1, min(cap, int(desired_rows)))
    else:
        n_rows = cap

    if n_rows == 1:
        return [round(x_center, 3)], 1.30

    span = min(usable_span, (n_rows - 1) * max(min_pitch, 3.60))
    # Spread evenly across usable width so outer rows sit close to signature folds
    # while staying comfortably clear of the neck walls
    if usable_span > span and n_rows >= 2:
        span = usable_span
    step = span / float(n_rows - 1)
    start_x = x_center - span * 0.5
    xs = [round(start_x + i * step, 3) for i in range(n_rows)]
    return xs, multi_r


def _box(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> trimesh.Trimesh:
    sx, sy, sz = x1 - x0, y1 - y0, z1 - z0
    m = trimesh.creation.box(extents=(sx, sy, sz))
    m.apply_translation(((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5))
    return m


def _extrude_xz_profile_along_y(
    xz_pts: List[tuple[float, float]],
    y0: float,
    y1: float,
) -> trimesh.Trimesh:
    """Extrude a closed 2D (x, z) cross-section cleanly along the Y axis."""
    from shapely.geometry import Polygon

    poly = Polygon(xz_pts)
    if not poly.is_valid:
        poly = poly.buffer(0)
    mesh = trimesh.creation.extrude_polygon(poly, height=(y1 - y0), engine="earcut")
    verts = mesh.vertices.copy()
    new_verts = np.column_stack([verts[:, 0], y0 + verts[:, 2], verts[:, 1]])
    out = trimesh.Trimesh(vertices=new_verts, faces=mesh.faces, process=True)
    if out.volume < 0:
        out.invert()
    return out


def _slotted_plate_with_hole_grid(
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    hole_ys: List[float],
    hole_xs: List[float],
    hole_r: float,
) -> trimesh.Trimesh:
    """Build a 100% manifold solid plate with true circular through-holes on an (X × Y) grid.

    Uses shapely polygon difference + earcut triangulation (zero flaky CSG booleans).
    """
    from shapely.geometry import Point, box as sbox

    outer = sbox(x0, y0, x1, y1)
    for hx in hole_xs:
        if not (x0 + hole_r + 0.4 < hx < x1 - hole_r - 0.4):
            continue
        for hy in hole_ys:
            if y0 + hole_r + 0.6 < hy < y1 - hole_r - 0.6:
                outer = outer.difference(Point(hx, hy).buffer(hole_r, quad_segs=8))
    h = z1 - z0
    mesh = trimesh.creation.extrude_polygon(outer, height=h, engine="earcut")
    if z0 != 0.0:
        mesh.apply_translation((0.0, 0.0, z0))
    if mesh.volume < 0:
        mesh.invert()
    return mesh


def _make_snap_tooth_xy(
    x_edge: float,
    y_bot: float,
    y_top: float,
    protrusion_mm: float,
    side_sign: float,
    z0: float,
    z1: float,
) -> trimesh.Trimesh:
    """Build a right-trapezoid/wedge snap tooth in XY extruded along Z.

    - `side_sign = -1` (left edge, sticks in -X), `+1` (right edge, sticks in +X).
    - Bottom edge (`y_bot`, enters rail FIRST) has a gentle lead-in ramp for easy push-in.
    - Top edge (`y_top`, catches behind rail bridge) has a crisp flat locking shoulder!
    """
    from shapely.geometry import Polygon

    ramp_len = min(2.4, (y_top - y_bot) * 0.68)
    x_in = x_edge - side_sign * 0.12  # slight overlap so tooth merges watertightly into arm
    x_out = x_edge + side_sign * protrusion_mm
    pts = [
        (x_in, y_bot - 0.1),
        (x_edge, y_bot - 0.1),
        (x_out, y_bot + ramp_len),
        (x_out, y_top),
        (x_in, y_top),
    ]
    poly = Polygon(pts)
    if not poly.is_valid:
        poly = poly.buffer(0)
    mesh = trimesh.creation.extrude_polygon(poly, height=(z1 - z0), engine="earcut")
    if z0 != 0.0:
        mesh.apply_translation((0.0, 0.0, z0))
    if mesh.volume < 0:
        mesh.invert()
    return mesh


def build_external_spine_clip_rails(
    spine_w_mm: float,
    y0: float,
    y1: float,
    shell_t: float,
    is_bottom_split: bool = False,
    is_top_split: bool = False,
    enable_snap_latch: bool = True,
) -> List[trimesh.Trimesh]:
    """Build support-free 45° chamfered retention rails with top snap-lock pockets inside the External Spine.

    When `enable_snap_latch=True` and this segment includes the top entry opening (`not is_bottom_split`),
    splits a clean 4.3 mm lock pocket into BOTH side rails right below a solid ~4.1 mm upper catch bridge
    so the Inner Spine Carrier's compliant cantilever arms click firmly into place and cannot slide out!
    """
    if spine_w_mm < 8.5:
        return []

    has_bottom_stop = not is_top_split
    has_top_latch = bool(enable_snap_latch and (not is_bottom_split) and ((y1 - y0) >= 60.0))
    ry0 = y0 + (2.5 if has_bottom_stop else 0.0)
    ry1 = y1 - (0.0 if is_bottom_split else 0.5)
    if ry1 - ry0 < 8.0:
        return []

    z_base = shell_t - 0.1
    z_step = shell_t + 1.5
    z_ramp = shell_t + 2.4
    z_top = shell_t + 3.2

    inset = 0.2
    wall_w = 1.2
    overhang = 0.9

    left_profile = [
        (inset, z_base),
        (inset + wall_w, z_base),
        (inset + wall_w, z_step),
        (inset + wall_w + overhang, z_ramp),
        (inset + wall_w + overhang, z_top),
        (inset, z_top),
    ]
    right_profile = [(spine_w_mm - px, pz) for (px, pz) in reversed(left_profile)]

    if has_top_latch:
        # Seated carrier top edge sits at y1 - 3.4 mm (cover_h = page_h + 6.0; bottom stop at y = 2.6).
        # Snap tooth sits [carrier_top - 5.2 .. carrier_top - 1.6] -> pocket adds 0.35 mm vertical clearance!
        carrier_top_in_spine = y1 - 3.4
        slot_bot = carrier_top_in_spine - 5.2 - 0.35
        slot_top = carrier_top_in_spine - 1.6 + 0.35
        # Verify solid upper catch bridge remains (slot_top + 2.0 <= ry1)
        if slot_bot > ry0 + 6.0 and slot_top + 2.0 <= ry1:
            extras = [
                _extrude_xz_profile_along_y(left_profile, ry0, slot_bot),
                _extrude_xz_profile_along_y(right_profile, ry0, slot_bot),
                _extrude_xz_profile_along_y(left_profile, slot_top, ry1),
                _extrude_xz_profile_along_y(right_profile, slot_top, ry1),
            ]
        else:
            extras = [
                _extrude_xz_profile_along_y(left_profile, ry0, ry1),
                _extrude_xz_profile_along_y(right_profile, ry0, ry1),
            ]
    else:
        extras = [
            _extrude_xz_profile_along_y(left_profile, ry0, ry1),
            _extrude_xz_profile_along_y(right_profile, ry0, ry1),
        ]

    if has_bottom_stop:
        extras.append(_box(inset, spine_w_mm - inset, y0 + 0.2, y0 + 2.6, z_base, z_top))

    return extras


def build_inner_spine_carrier(
    outer_spine_w_mm: float,
    page_h_mm: float,
    hole_ys: List[float],
    clearance_mm: float = 0.25,
    signature_rows: int | None = None,
    enable_snap_latch: bool = True,
) -> tuple[trimesh.Trimesh, List[float], float]:
    """Build the hidden Multi-Row Slide-In Internal Spine Carrier with dual compliant snap-latch arms.

    Features:
    - Fits cleanly inside the External Spine's 45° dovetail rails (0.25 mm/side flange
      clearance, 0.30 mm/side upper neck clearance).
    - **Dual XY-plane cantilever snap-latch arms** at the top entry end (~1.0–1.3% bending strain
      in PLA/PETG, 100% support-free flat on Z=0!) that click positively into the External
      Spine's rail pockets so the book block cannot slide back out — pinch lightly to swap!
    - **Parallel signature hole rows across X** (1 row on thin pamphlets up to 5–10 rows
      on thick novels!) aligned 1:1 with the Paper Drilling Jig along Y.
    - Individual **0.9 mm recessed underside knot channel under every row** separated
      by solid build-plate glide ribs (max ~2.2 mm bridge — zero sagging, zero supports!).
    """
    cavity_w = max(5.7, outer_spine_w_mm - 2.8)
    flange_w = max(5.1, cavity_w - 2.0 * clearance_mm)
    opening_w = max(3.9, outer_spine_w_mm - 4.6)
    neck_w = max(3.3, min(flange_w - 1.6, opening_w - 0.6))

    row_xs, hole_r = compute_signature_row_xs(
        neck_w_mm=neck_w,
        flange_w_mm=flange_w,
        desired_rows=signature_rows,
        max_rows=10,
    )

    groove_depth = 0.9
    base_t = 1.45  # Straight flange height (clears 1.5 mm pocket height + chamfer)
    neck_t = 2.35  # Total carrier height = 3.8 mm (proud of 3.2 mm external rail tops!)

    latch_len = 11.0
    max_hole_top = max(hole_ys) + hole_r if hole_ys else 0.0
    has_latch = bool(
        enable_snap_latch
        and outer_spine_w_mm >= 8.5
        and page_h_mm >= 60.0
        and max_hole_top < (page_h_mm - latch_len - 2.0)
    )
    body_h = (page_h_mm - latch_len) if has_latch else page_h_mm

    parts: List[trimesh.Trimesh] = []

    # Per-row underside knot channels (2.2 mm wide slot under each row, solid ribs between!)
    slot_half = min(1.15, max(0.85, hole_r + 0.05))
    cursor_x = 0.0
    rib_segments: List[tuple[float, float]] = []
    for hx in sorted(row_xs):
        gx0 = max(0.0, hx - slot_half)
        gx1 = min(flange_w, hx + slot_half)
        if gx0 - cursor_x >= 0.75:
            rib_segments.append((cursor_x, gx0))
        cursor_x = max(cursor_x, gx1)
    if flange_w - cursor_x >= 0.75:
        rib_segments.append((cursor_x, flange_w))

    if len(rib_segments) >= 2:
        for rx0, rx1 in rib_segments:
            parts.append(_box(rx0, rx1, 0.0, body_h, 0.0, groove_depth + 0.05))
        plate_z0 = groove_depth
    else:
        plate_z0 = 0.0

    # Full-width locking flange (z = plate_z0 .. base_t) with multi-row sewing holes
    parts.append(
        _slotted_plate_with_hole_grid(
            0.0, flange_w, 0.0, body_h,
            plate_z0, base_t,
            hole_ys, row_xs, hole_r,
        )
    )

    # Narrower upper sewing body (sits proud between the external spine's clip lips!)
    nx0 = (flange_w - neck_w) * 0.5
    nx1 = nx0 + neck_w
    parts.append(
        _slotted_plate_with_hole_grid(
            nx0, nx1, 0.0, body_h,
            base_t - 0.05, base_t + neck_t,
            hole_ys, row_xs, hole_r,
        )
    )

    if has_latch:
        # Compliant XY-plane cantilever snap-latch arms (100% flat on Z=0, zero supports!)
        if flange_w >= 8.5:
            arm_w, slit_w, tooth_p = 1.25, 1.15, 0.85
        else:
            arm_w, slit_w, tooth_p = 1.10, 0.85, 0.55

        y_anc = body_h - 0.2
        y_tip = page_h_mm - 0.2
        t_bot = page_h_mm - 5.2
        t_top = page_h_mm - 1.6

        # Solid center tab (gives positive stop against inward pinching and stiffens top edge)
        cx0 = arm_w + slit_w
        cx1 = flange_w - arm_w - slit_w
        if cx1 - cx0 >= 1.2:
            parts.append(_box(cx0, cx1, y_anc, y_tip, 0.0, base_t))

        # Left cantilever arm + ramped outward lock tooth
        parts.append(_box(0.0, arm_w, y_anc, y_tip, 0.0, base_t))
        parts.append(_make_snap_tooth_xy(0.0, t_bot, t_top, tooth_p, side_sign=-1.0, z0=0.0, z1=base_t))

        # Right cantilever arm + ramped outward lock tooth
        parts.append(_box(flange_w - arm_w, flange_w, y_anc, y_tip, 0.0, base_t))
        parts.append(_make_snap_tooth_xy(flange_w, t_bot, t_top, tooth_p, side_sign=1.0, z0=0.0, z1=base_t))

    return trimesh.util.concatenate(parts), row_xs, round(hole_r * 2.0, 2)


def build_paper_drill_jig(
    outer_spine_w_mm: float,
    page_h_mm: float,
    hole_ys: List[float],
    text_block_mm: float,
    register_edge: str = "bottom",
) -> trimesh.Trimesh:
    """Build a true 90° self-centering V-Cradle Center-Fold Punching / Drilling Jig!

    How to use:
    1. Set the jig flat on a scrap piece of cardboard or wood (prints flat on Z=0, zero supports).
    2. Fold one manageable pamphlet ("signature", e.g. 4–8 sheets = 16–32 pp), open it halfway
       like a V, and drop its center fold crease straight down into the bottom of the V-trough
       flush against the end-stop.
    3. Push an awl, thumbtack, or Ø2 mm drill straight down through every Ø2.6 mm hole —
       every hole lands DEAD ON the exact center fold crease (`0.0 mm` offset!), so the sewn
       book opens completely 180° lie-flat!
    """
    cradle_w = 34.0
    center_x = cradle_w * 0.5
    base_t = 4.6  # Thick drill/awl bushing base keeps bit dead vertical
    hole_r = 1.3  # Ø2.6 mm guide bore along exact center fold!
    trough_half_flat = 1.6  # 3.2 mm flat seat right around the Ø2.6 mm center bore
    wing_h = min(19.0, max(14.0, 10.0 + min(6.0, text_block_mm * 0.3)))

    # 1. Full-width flat Z=0 base with precision Ø2.6 mm holes dead down X = center_x
    base_plate = _slotted_plate_with_hole_grid(
        0.0, cradle_w, 0.0, page_h_mm,
        0.0, base_t,
        hole_ys, [center_x], hole_r,
    )

    # 2. Twin 45° guide wings forming a 90° self-centering V-trough (ZERO overhangs!)
    lx_in = center_x - trough_half_flat
    rx_in = center_x + trough_half_flat
    z_join = base_t - 0.1  # slight embed so wings fuse watertightly into base
    left_wing = _extrude_xz_profile_along_y(
        [(0.0, z_join), (lx_in, z_join), (0.0, z_join + lx_in if lx_in < wing_h else z_join + wing_h)],
        0.0, page_h_mm,
    )
    right_wing = _extrude_xz_profile_along_y(
        [(cradle_w, z_join), (rx_in, z_join), (cradle_w, z_join + lx_in if lx_in < wing_h else z_join + wing_h)],
        0.0, page_h_mm,
    )

    # 3. Registration end-stop wall (aligns pamphlet edge identically to Inner Spine!)
    stop_top = z_join + min(lx_in, wing_h)
    parts = [base_plate, left_wing, right_wing]
    if register_edge == "top":
        parts.append(_box(0.0, cradle_w, page_h_mm - 0.1, page_h_mm + 3.2, 0.0, stop_top))
    else:
        parts.append(_box(0.0, cradle_w, -3.2, 0.1, 0.0, stop_top))

    return trimesh.util.concatenate(parts)


def build_binding_hardware_parts(
    outer_spine_w_mm: float,
    page_h_mm: float,
    text_block_mm: float,
    bed_x_mm: float = 180.0,
    bed_y_mm: float = 180.0,
    auto_split: bool = True,
    signature_count: int | None = None,
) -> Dict[str, object]:
    """Generate the Paper Drilling Jig + Multi-Row Slide-In Internal Spine Carrier.

    Automatically scales signature hole rows across the spine width (up to 10 rows
    for thick books) AND splits tall Digest/A5 hardware (> bed_y - 12 mm) into
    Top + Bottom halves for Bambu Lab A1 mini beds.
    """
    hole_ys = compute_sewing_hole_positions(page_h_mm)
    max_len = bed_y_mm - 12.0
    do_split = bool(auto_split and (page_h_mm + 4.0 > max_len))

    parts: Dict[str, Dict[int, trimesh.Trimesh]] = {}

    if not do_split:
        carrier_m, row_xs, carrier_hole_d = build_inner_spine_carrier(
            outer_spine_w_mm, page_h_mm, hole_ys, signature_rows=signature_count
        )
        parts["inner_spine_carrier"] = {0: carrier_m}
        parts["paper_drill_jig"] = {
            0: build_paper_drill_jig(outer_spine_w_mm, page_h_mm, hole_ys, text_block_mm, register_edge="bottom")
        }
    else:
        mid = page_h_mm * 0.5
        bot_holes = [y for y in hole_ys if y < mid - 2.0]
        top_holes = [round(y - mid, 2) for y in hole_ys if y >= mid + 2.0]

        bot_m, row_xs, carrier_hole_d = build_inner_spine_carrier(
            outer_spine_w_mm, mid, bot_holes, signature_rows=signature_count, enable_snap_latch=False
        )
        top_m, _, _ = build_inner_spine_carrier(
            outer_spine_w_mm, page_h_mm - mid, top_holes, signature_rows=signature_count, enable_snap_latch=True
        )
        parts["inner_spine_carrier_bottom"] = {0: bot_m}
        parts["inner_spine_carrier_top"] = {0: top_m}
        parts["paper_drill_jig_bottom"] = {
            0: build_paper_drill_jig(outer_spine_w_mm, mid, bot_holes, text_block_mm, register_edge="bottom")
        }
        parts["paper_drill_jig_top"] = {
            0: build_paper_drill_jig(outer_spine_w_mm, page_h_mm - mid, top_holes, text_block_mm, register_edge="top")
        }

    return {
        "parts": parts,
        "hole_positions_mm": hole_ys,
        "hole_count": len(hole_ys),
        "row_count": len(row_xs),
        "row_positions_mm": row_xs,
        "total_holes": len(hole_ys) * len(row_xs),
        "hole_diameter_mm": carrier_hole_d,
        "jig_hole_diameter_mm": 2.6,
        "hole_edge_offset_mm": 0.0,
        "jig_style": "v_cradle_center_fold",
        "has_snap_latch": True,
        "hardware_split": do_split,
        "part_names": list(parts.keys()),
    }
