"""Mechanical sewn-binding hardware generator for OpenBookBinder (OBB).

Turns DIY paper-to-3D-cover binding into a **clean, zero-glue, repeatable hardware system**:
1. **Paper Drilling & Sewing Jig (`paper_drill_jig`)** — L-shaped corner alignment
   cradle with Ø2.6 mm bushing guide holes placed 4.5 mm from the spine edge so you can
   clamp your printed paper stack, drill/awl straight through dead square, and match the
   Inner Spine Carrier to <0.1 mm.
2. **Slide-In Internal Spine Carrier (`inner_spine_carrier`)** — Hidden single-color
   binding spine with:
   - Exact matching Ø2.6 mm sewing holes aligned 1:1 to the Paper Drilling Jig
   - Recessed underside knot/thread channel (0.9 mm deep) so waxed cord sits 100% flush
   - Dual 45° chamfered locking flanges that slide snugly into the External Colored
     Spine's matching dovetail retention rails (0.25–0.30 mm print clearance)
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
    # extrude_polygon builds in XY with extrusion along +Z -> rotate to XZ extruded along +Y
    verts = mesh.vertices.copy()
    new_verts = np.column_stack([verts[:, 0], y0 + verts[:, 2], verts[:, 1]])
    out = trimesh.Trimesh(vertices=new_verts, faces=mesh.faces, process=True)
    if out.volume < 0:
        out.invert()
    return out


def _slotted_plate_with_holes(
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    hole_ys: List[float],
    hole_x: float,
    hole_r: float,
) -> trimesh.Trimesh:
    """Build a 100% manifold solid plate with true circular through-holes along Y.

    Uses shapely polygon difference + earcut triangulation (zero flaky CSG booleans).
    """
    from shapely.geometry import Point, box as sbox

    outer = sbox(x0, y0, x1, y1)
    for hy in hole_ys:
        if y0 + hole_r + 0.6 < hy < y1 - hole_r - 0.6:
            outer = outer.difference(Point(hole_x, hy).buffer(hole_r, resolution=16))
    h = z1 - z0
    mesh = trimesh.creation.extrude_polygon(outer, height=h, engine="earcut")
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
) -> List[trimesh.Trimesh]:
    """Build support-free 45° chamfered retention rails inside the External Spine.

    Cross-section creates a clean undercut pocket along X:
    - Outer inset: 0.2 mm from spine edge
    - Wall base width: 1.2 mm (straight vertical pocket height: 1.5 mm)
    - 45° inward chamfer overhang: +0.9 mm over 0.9 mm height (zero-support FDM print!)
    - Top lip thickness: 0.8 mm (total rail height: 3.2 mm above `shell_t`)
    - Closed bottom stop rib (2.5 mm tall in Y) stops the carrier flush from the top!
    """
    if spine_w_mm < 8.5:
        return []

    has_bottom_stop = not is_top_split
    ry0 = y0 + (2.5 if has_bottom_stop else 0.0)
    ry1 = y1 - (0.0 if is_bottom_split else 0.5)
    if ry1 - ry0 < 8.0:
        return []

    z_base = shell_t - 0.1  # slight embed so rail fuses watertightly into backing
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

    extras = [
        _extrude_xz_profile_along_y(left_profile, ry0, ry1),
        _extrude_xz_profile_along_y(right_profile, ry0, ry1),
    ]

    if has_bottom_stop:
        # Solid bottom end-stop rib so the sewn inner spine stops flush at y = 2.5 mm
        extras.append(_box(inset, spine_w_mm - inset, y0 + 0.2, y0 + 2.6, z_base, z_top))

    return extras


def build_inner_spine_carrier(
    outer_spine_w_mm: float,
    page_h_mm: float,
    hole_ys: List[float],
    clearance_mm: float = 0.25,
) -> trimesh.Trimesh:
    """Build the hidden Slide-In Internal Spine Carrier that pages get sewn onto.

    Features:
    - Fits cleanly inside the External Spine's 45° dovetail rails (0.25 mm/side flange
      clearance, 0.30 mm/side upper neck clearance).
    - Matching Ø2.6 mm sewing holes aligned 1:1 with the Paper Drilling Jig.
    - Recessed underside knot/thread groove (0.9 mm deep) so waxed cord sits flush and
      never snags while sliding into the External Spine!
    """
    # External rail cavity between vertical walls (inset 0.2 + wall 1.2 = 1.4 mm each side)
    cavity_w = max(5.7, outer_spine_w_mm - 2.8)
    flange_w = max(5.1, cavity_w - 2.0 * clearance_mm)
    # Upper neck clears the inward 0.9 mm overhang lips with 0.30 mm/side clearance
    opening_w = max(3.9, outer_spine_w_mm - 4.6)
    neck_w = max(3.3, min(flange_w - 1.6, opening_w - 0.6))
    hole_r = 1.3  # Ø2.6 mm needle / waxed cord bore

    x_center = flange_w * 0.5
    groove_w = min(3.4, max(0.0, flange_w - 2.6))
    groove_depth = 0.9
    base_t = 1.45  # Straight flange height (clears 1.5 mm pocket height + chamfer)
    neck_t = 2.35  # Total carrier height = 3.8 mm (proud of 3.2 mm external rail tops!)

    parts: List[trimesh.Trimesh] = []

    # Underside rail glide strips leaving a centered knot channel (z = 0.0 .. 0.9 mm)
    if groove_w >= 1.8:
        side_w = (flange_w - groove_w) * 0.5
        parts.append(_box(0.0, side_w, 0.0, page_h_mm, 0.0, groove_depth + 0.05))
        parts.append(_box(flange_w - side_w, flange_w, 0.0, page_h_mm, 0.0, groove_depth + 0.05))
        plate_z0 = groove_depth
    else:
        plate_z0 = 0.0

    # Full-width locking flange (z = plate_z0 .. base_t) with sewing holes
    parts.append(
        _slotted_plate_with_holes(
            0.0, flange_w, 0.0, page_h_mm,
            plate_z0, base_t,
            hole_ys, x_center, hole_r,
        )
    )

    # Narrower upper sewing body (sits proud between the external spine's clip lips!)
    nx0 = (flange_w - neck_w) * 0.5
    nx1 = nx0 + neck_w
    parts.append(
        _slotted_plate_with_holes(
            nx0, nx1, 0.0, page_h_mm,
            base_t - 0.05, base_t + neck_t,
            hole_ys, x_center, hole_r,
        )
    )

    return trimesh.util.concatenate(parts)


def build_paper_drill_jig(
    outer_spine_w_mm: float,
    page_h_mm: float,
    hole_ys: List[float],
    text_block_mm: float,
    register_edge: str = "bottom",
) -> trimesh.Trimesh:
    """Build the L-shaped Paper Drilling & Sewing Alignment Jig.

    Prints flat on the build plate (`Z = 0`, guide bar down, zero supports).
    To use: flip upside down onto your stacked pages so the fence hugs the spine edge
    and the end-stop registers against the bottom edge (or top edge for split `_top`
    half), clamp with binder clips, and drill straight through every Ø2.6 mm bore!
    """
    bar_w = max(18.0, outer_spine_w_mm + 2.0)
    bar_t = 4.6  # Thick drill bushing guide keeps bit dead vertical
    hole_r = 1.3  # Ø2.6 mm guide bore
    hole_x = 4.5  # Standard 4.5 mm margin from folded/cut spine edge

    top_bar = _slotted_plate_with_holes(
        0.0, bar_w, 0.0, page_h_mm,
        0.0, bar_t,
        hole_ys, hole_x, hole_r,
    )

    fence_h = min(22.0, max(12.0, text_block_mm + 6.0))
    fence_t = 3.2
    # Spine fence wall runs along X = [-3.2 .. 0.1] (paper butts flush at X = 0)
    fence_wall = _box(-fence_t, 0.1, 0.0, page_h_mm, 0.0, fence_h)

    parts = [top_bar, fence_wall]
    if register_edge == "top":
        # Registers precisely against top edge (Y = page_h_mm) for split top half
        parts.append(_box(-fence_t, bar_w, page_h_mm - 0.1, page_h_mm + 3.2, 0.0, fence_h))
    else:
        # Standard L-cradle registers cleanly against bottom edge (Y = 0)
        parts.append(_box(-fence_t, bar_w, -3.2, 0.1, 0.0, fence_h))

    return trimesh.util.concatenate(parts)


def build_binding_hardware_parts(
    outer_spine_w_mm: float,
    page_h_mm: float,
    text_block_mm: float,
    bed_x_mm: float = 180.0,
    bed_y_mm: float = 180.0,
    auto_split: bool = True,
) -> Dict[str, object]:
    """Generate the Paper Drilling Jig + Slide-In Internal Spine Carrier.

    Automatically splits long Digest/A5 hardware (> bed_y - 12 mm) into Top + Bottom
    halves so even a full 5.5×8.5" book's drill jig & carrier fit a Bambu Lab A1 mini!
    """
    hole_ys = compute_sewing_hole_positions(page_h_mm)
    max_len = bed_y_mm - 12.0
    do_split = bool(auto_split and (page_h_mm + 4.0 > max_len))

    parts: Dict[str, Dict[int, trimesh.Trimesh]] = {}

    if not do_split:
        parts["inner_spine_carrier"] = {0: build_inner_spine_carrier(outer_spine_w_mm, page_h_mm, hole_ys)}
        parts["paper_drill_jig"] = {
            0: build_paper_drill_jig(outer_spine_w_mm, page_h_mm, hole_ys, text_block_mm, register_edge="bottom")
        }
    else:
        mid = page_h_mm * 0.5
        bot_holes = [y for y in hole_ys if y < mid - 2.0]
        top_holes = [round(y - mid, 2) for y in hole_ys if y >= mid + 2.0]

        parts["inner_spine_carrier_bottom"] = {
            0: build_inner_spine_carrier(outer_spine_w_mm, mid, bot_holes)
        }
        parts["inner_spine_carrier_top"] = {
            0: build_inner_spine_carrier(outer_spine_w_mm, page_h_mm - mid, top_holes)
        }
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
        "hole_diameter_mm": 2.6,
        "hole_edge_offset_mm": 4.5,
        "hardware_split": do_split,
        "part_names": list(parts.keys()),
    }
