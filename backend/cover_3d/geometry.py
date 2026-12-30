"""Parametric watertight 3D book-cover & spine mesh builder for OpenBookBinder.

Builds real, printable, manifold multi-color meshes with:
- Fast greedy-rectangle extrusion for crisp multi-color artwork regions (tiny triangle
  count, 100% manifold, watertight, outward normals!)
- **Flush Face-Down Inlay** mode (artwork at Z=0 on PEI plate -> silky factory finish!)
- **Raised Relief / Emboss** mode (tactile raised color artwork above backing board!)
- Real interlocking **1.75 mm filament-pin knuckle hinges** (zero extra hardware!)
  plus optional `living_flex` and `glue_flat` spine styles.
- Inner spine text-block centering lips for crisp glued/sewn signature seating.
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

import numpy as np
import trimesh

from backend.cover_3d.binding_hardware import (
    build_binding_hardware_parts,
    build_external_spine_clip_rails,
)
from backend.cover_3d.vectorizer import build_smooth_vector_layer_mesh, has_vectorizer


def _make_box_mesh(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> trimesh.Trimesh:
    """Create an exact axis-aligned manifold box mesh with outward normals."""
    sx, sy, sz = x1 - x0, y1 - y0, z1 - z0
    mesh = trimesh.creation.box(extents=(sx, sy, sz))
    mesh.apply_translation(((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5))
    return mesh


def _rounded_rect_ring_ccw(
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    radii: Tuple[float, float, float, float],
    arc_segs: int = 12,
) -> List[Tuple[float, float]]:
    """Build a strictly convex CCW 2D ring for [x0..x1, y0..y1] with per-corner radii (bl, br, tr, tl).

    Every corner emits EXACTLY `arc_segs + 1` vertices (even when `r == 0` via tiny duplicate-free?
    No: when `r == 0`, repeat? Better: use `r_eff = max(0.0, r)` and emit 1 point when `r == 0` so
    there are zero degenerate triangles, pairing outer/top rings using identical corner flags!).
    """
    r_bl, r_br, r_tr, r_tl = radii
    pts: List[Tuple[float, float]] = []

    def add_arc(cx: float, cy: float, r: float, a0: float, a1: float, enabled: bool) -> None:
        if not enabled:
            pts.append((cx, cy))
            return
        for k in range(arc_segs + 1):
            t = a0 + (a1 - a0) * (k / float(arc_segs))
            pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))

    # Bottom-left (180 -> 270 deg)
    add_arc(x0 + r_bl, y0 + r_bl, r_bl, math.pi, 1.5 * math.pi, r_bl > 1e-4)
    # Bottom-right (270 -> 360 deg)
    add_arc(x1 - r_br, y0 + r_br, r_br, 1.5 * math.pi, 2.0 * math.pi, r_br > 1e-4)
    # Top-right (0 -> 90 deg)
    add_arc(x1 - r_tr, y1 - r_tr, r_tr, 0.0, 0.5 * math.pi, r_tr > 1e-4)
    # Top-left (90 -> 180 deg)
    add_arc(x0 + r_tl, y1 - r_tl, r_tl, 0.5 * math.pi, math.pi, r_tl > 1e-4)
    return pts


def _make_rounded_chamfered_box(
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    corner_radius_mm: float = 5.5,
    round_corners: Tuple[bool, bool, bool, bool] = (False, False, False, False),
    edge_chamfer_mm: float = 0.55,
    chamfer_edges: Tuple[bool, bool, bool, bool] = (False, False, False, False),
    arc_segs: int = 12,
) -> trimesh.Trimesh:
    """Build a watertight rounded-corner cover slab with optional 45° self-supporting inner bevel.

    - `round_corners` = `(bl, br, tr, tl)`
    - `chamfer_edges` = `(left, right, bottom, top)` (keep hinge edge & split seams `False` so they mate flush!)
    """
    w = x1 - x0
    h = y1 - y0
    t = z1 - z0
    max_r = max(0.0, min(w * 0.45, h * 0.45, corner_radius_mm))
    radii = tuple(max_r if flag else 0.0 for flag in round_corners)
    if max(radii) <= 1e-4 and not any(chamfer_edges):
        return _make_box_mesh(x0, x1, y0, y1, z0, z1)

    c = min(max(0.0, edge_chamfer_mm), t * 0.45) if any(chamfer_edges) else 0.0
    if c > 1e-4 and any(r > 0 for r in radii):
        # Keep top chamfer slightly smaller than radius so top_radii remain > 0 (matching vertex count!)
        c = min(c, max(r for r in radii if r > 0) * 0.55)

    pts_base = _rounded_rect_ring_ccw(x0, x1, y0, y1, radii, arc_segs=arc_segs)
    n = len(pts_base)

    # Pure extruded rounded plate (no top bevel requested)
    if c <= 1e-4:
        cx = (x0 + x1) * 0.5
        cy = (y0 + y1) * 0.5
        verts = (
            [(px, py, z0) for px, py in pts_base]
            + [(px, py, z1) for px, py in pts_base]
            + [(cx, cy, z0), (cx, cy, z1)]
        )
        cb, ct = 2 * n, 2 * n + 1
        faces = []
        for i in range(n):
            j = (i + 1) % n
            # Bottom (-Z)
            faces.append([cb, j, i])
            # Top (+Z)
            faces.append([ct, n + i, n + j])
            # Side wall
            faces.append([i, j, n + j])
            faces.append([i, n + j, n + i])
        m = trimesh.Trimesh(vertices=np.asarray(verts, dtype=np.float64), faces=np.asarray(faces, dtype=np.int64), process=True)
        if m.volume < 0:
            m.invert()
        return m

    # Lofted plate: vertical skirt [z0 -> z_mid] + 45° comfort chamfer [z_mid -> z1]
    in_l, in_r, in_b, in_t = chamfer_edges
    tx0 = x0 + (c if in_l else 0.0)
    tx1 = x1 - (c if in_r else 0.0)
    ty0 = y0 + (c if in_b else 0.0)
    ty1 = y1 - (c if in_t else 0.0)
    top_radii = tuple(max(0.05, r - c) if flag else 0.0 for r, flag in zip(radii, round_corners))
    pts_top = _rounded_rect_ring_ccw(tx0, tx1, ty0, ty1, top_radii, arc_segs=arc_segs)
    if len(pts_top) != n:
        # Fallback if a radius clamped weirdly
        return _make_rounded_chamfered_box(x0, x1, y0, y1, z0, z1, max_r, round_corners, 0.0, (False, False, False, False), arc_segs)

    z_mid = z1 - c
    cx = (x0 + x1) * 0.5
    cy = (y0 + y1) * 0.5
    verts = (
        [(px, py, z0) for px, py in pts_base]
        + [(px, py, z_mid) for px, py in pts_base]
        + [(px, py, z1) for px, py in pts_top]
        + [(cx, cy, z0), (cx, cy, z1)]
    )
    cb, ct = 3 * n, 3 * n + 1
    faces = []
    for i in range(n):
        j = (i + 1) % n
        # Bottom (-Z)
        faces.append([cb, j, i])
        # Lower vertical skirt
        faces.append([i, j, n + j])
        faces.append([i, n + j, n + i])
        # 45° bevel chamfer
        faces.append([n + i, n + j, 2 * n + j])
        faces.append([n + i, 2 * n + j, 2 * n + i])
        # Top (+Z)
        faces.append([ct, 2 * n + i, 2 * n + j])
    m = trimesh.Trimesh(vertices=np.asarray(verts, dtype=np.float64), faces=np.asarray(faces, dtype=np.int64), process=True)
    if m.volume < 0:
        m.invert()
    return m


def _clip_labels_outer_corners(
    labels: np.ndarray,
    width_mm: float,
    height_mm: float,
    corner_radius_mm: float,
    round_corners: Tuple[bool, bool, bool, bool],
) -> np.ndarray:
    """Mask out artwork label pixels outside rounded outer corners (set to -1) so Z=0..art_d matches the backing."""
    if corner_radius_mm <= 0.05 or not any(round_corners):
        return labels
    gh, gw = labels.shape
    r = max(0.0, min(width_mm * 0.45, height_mm * 0.45, corner_radius_mm))
    xs = (np.arange(gw, dtype=np.float32) + 0.5) * (width_mm / float(gw))
    # Image row 0 is at TOP (+Y = height_mm), row gh-1 is at BOTTOM (y = 0)
    ys = (gh - (np.arange(gh, dtype=np.float32) + 0.5)) * (height_mm / float(gh))
    XX, YY = np.meshgrid(xs, ys)
    outside = np.zeros((gh, gw), dtype=bool)
    r_bl, r_br, r_tr, r_tl = round_corners
    if r_bl:
        outside |= (XX < r) & (YY < r) & (((XX - r) ** 2 + (YY - r) ** 2) > (r * r))
    if r_br:
        outside |= (XX > width_mm - r) & (YY < r) & (((XX - (width_mm - r)) ** 2 + (YY - r) ** 2) > (r * r))
    if r_tr:
        outside |= (XX > width_mm - r) & (YY > height_mm - r) & (((XX - (width_mm - r)) ** 2 + (YY - (height_mm - r)) ** 2) > (r * r))
    if r_tl:
        outside |= (XX < r) & (YY > height_mm - r) & (((XX - r) ** 2 + (YY - (height_mm - r)) ** 2) > (r * r))
    if not np.any(outside):
        return labels
    clipped = labels.astype(np.int16, copy=True)
    clipped[outside] = -1
    return clipped


def _greedy_rects(mask: np.ndarray) -> List[Tuple[int, int, int, int]]:
    """Compress a 2D boolean mask into minimal non-overlapping (x0, y0, x1, y1) rectangles."""
    h, w = mask.shape
    visited = np.zeros_like(mask, dtype=bool)
    rects: List[Tuple[int, int, int, int]] = []
    for y in range(h):
        x = 0
        while x < w:
            if mask[y, x] and not visited[y, x]:
                # Extend right
                x1 = x + 1
                while x1 < w and mask[y, x1] and not visited[y, x1]:
                    x1 += 1
                # Extend down while full row segment is unvisited True
                y1 = y + 1
                while y1 < h:
                    seg_ok = np.all(mask[y1, x:x1] & ~visited[y1, x:x1])
                    if not seg_ok:
                        break
                    y1 += 1
                visited[y:y1, x:x1] = True
                rects.append((x, y, x1, y1))
                x = x1
            else:
                x += 1
    return rects


def _build_rects_layer_mesh(
    rects: List[Tuple[int, int, int, int]],
    grid_w: int,
    grid_h: int,
    width_mm: float,
    height_mm: float,
    z0: float,
    z1: float,
    x_offset: float = 0.0,
    y_offset: float = 0.0,
) -> trimesh.Trimesh:
    """Emit one combined mesh of axis-aligned extruded rectangles (zero overhead)."""
    if not rects:
        return trimesh.Trimesh()

    sx = width_mm / float(grid_w)
    sy = height_mm / float(grid_h)
    n = len(rects)

    verts = np.empty((n * 8, 3), dtype=np.float64)
    # Standard outward-facing box faces (12 triangles per box)
    base_faces = np.array(
        [
            [0, 2, 1], [1, 2, 3],  # bottom (-Z)
            [4, 5, 6], [5, 7, 6],  # top (+Z)
            [0, 1, 4], [1, 5, 4],  # front (-Y)
            [2, 6, 3], [3, 6, 7],  # back (+Y)
            [0, 4, 2], [2, 4, 6],  # left (-X)
            [1, 3, 5], [3, 7, 5],  # right (+X)
        ],
        dtype=np.int64,
    )
    faces = np.empty((n * 12, 3), dtype=np.int64)

    for i, (ix0, iy0, ix1, iy1) in enumerate(rects):
        px0 = x_offset + ix0 * sx
        px1 = x_offset + ix1 * sx
        # Flip Y so image top matches +Y on the build plate
        py0 = y_offset + (grid_h - iy1) * sy
        py1 = y_offset + (grid_h - iy0) * sy
        vi = i * 8
        verts[vi : vi + 8] = [
            [px0, py0, z0],
            [px1, py0, z0],
            [px0, py1, z0],
            [px1, py1, z0],
            [px0, py0, z1],
            [px1, py0, z1],
            [px0, py1, z1],
            [px1, py1, z1],
        ]
        faces[i * 12 : (i + 1) * 12] = base_faces + vi

    mesh = trimesh.Trimesh(vertices=verts, faces=faces, process=False)
    return mesh


def _make_knuckle_tube(
    cx: float,
    y0: float,
    y1: float,
    cz: float,
    outer_r: float,
    inner_r: float,
    sections: int = 24,
) -> trimesh.Trimesh:
    """Build a hollow cylindrical hinge knuckle running along the Y axis (book height)."""
    length = y1 - y0
    angles = np.linspace(0.0, 2.0 * math.pi, sections, endpoint=False)
    ca = np.cos(angles)
    sa = np.sin(angles)

    # Ring vertices: outer_y0, outer_y1, inner_y0, inner_y1
    verts = []
    for rad, yy in ((outer_r, y0), (outer_r, y1), (inner_r, y0), (inner_r, y1)):
        for c, s in zip(ca, sa):
            verts.append((cx + rad * c, yy, cz + rad * s))
    verts_arr = np.asarray(verts, dtype=np.float64)

    n = sections
    faces = []
    for i in range(n):
        j = (i + 1) % n
        o0i, o0j = i, j
        o1i, o1j = n + i, n + j
        i0i, i0j = 2 * n + i, 2 * n + j
        i1i, i1j = 3 * n + i, 3 * n + j
        # Outer wall
        faces.append([o0i, o1i, o0j])
        faces.append([o0j, o1i, o1j])
        # Inner wall (reversed winding)
        faces.append([i0i, i0j, i1i])
        faces.append([i0j, i1j, i1i])
        # Bottom cap (y0)
        faces.append([o0i, o0j, i0i])
        faces.append([o0j, i0j, i0i])
        # Top cap (y1)
        faces.append([o1i, i1i, o1j])
        faces.append([o1j, i1i, i1j])

    mesh = trimesh.Trimesh(vertices=verts_arr, faces=np.asarray(faces, dtype=np.int64), process=True)
    if mesh.volume < 0:
        mesh.invert()
    return mesh


def _make_dovetail_prism(
    cx: float,
    y_base: float,
    neck_w: float,
    head_w: float,
    tab_depth: float,
    z0: float,
    z1: float,
) -> trimesh.Trimesh:
    """Create an extruded keystone dovetail tab extending in +Y from `y_base`."""
    verts = np.array(
        [
            [cx - neck_w * 0.5, y_base, z0],
            [cx + neck_w * 0.5, y_base, z0],
            [cx + head_w * 0.5, y_base + tab_depth, z0],
            [cx - head_w * 0.5, y_base + tab_depth, z0],
            [cx - neck_w * 0.5, y_base, z1],
            [cx + neck_w * 0.5, y_base, z1],
            [cx + head_w * 0.5, y_base + tab_depth, z1],
            [cx - head_w * 0.5, y_base + tab_depth, z1],
        ],
        dtype=np.float64,
    )
    faces = np.array(
        [
            [0, 2, 1], [0, 3, 2],  # bottom (-Z)
            [4, 5, 6], [4, 6, 7],  # top (+Z)
            [0, 1, 5], [0, 5, 4],  # base (-Y)
            [1, 2, 6], [1, 6, 5],  # right (+X)
            [2, 3, 7], [2, 7, 6],  # tip (+Y)
            [3, 0, 4], [3, 4, 7],  # left (-X)
        ],
        dtype=np.int64,
    )
    m = trimesh.Trimesh(vertices=verts, faces=faces, process=True)
    if m.volume < 0:
        m.invert()
    return m


def _build_hinge_knuckles(
    edge_x: float,
    y_start: float,
    y_end: float,
    shell_t: float,
    is_cover_side: bool,
    side_sign: float,
    num_segments: int = 8,
    seg_offset: int = 0,
    gap_mm: float = 0.45,
) -> trimesh.Trimesh:
    """Create alternating knuckle tubes along a vertical edge segment [y_start..y_end].

    With an even `num_segments` (e.g. 8 total: 4 on bottom half, 4 on top half),
    a horizontal auto-split at mid-height lands cleanly in the gap BETWEEN knuckles
    so ZERO knuckles get cut in half and the full-length 1.75 mm filament pin
    mechanically bridges both halves!
    """
    outer_r = max(2.85, shell_t * 1.15)
    inner_r = 1.35  # Ø2.70 mm CAD bore (prints ~Ø2.3–2.4 mm after FDM shrinkage — easy slide for 1.75 mm filament!)
    outer_r = max(outer_r, inner_r + 1.50)  # Keep >= 1.50 mm solid wall around the enlarged bore!
    cz = outer_r  # Rests cleanly on the build plate (Z >= 0) — zero supports!
    seg_len = (y_end - y_start) / float(num_segments)
    # Keep bore wall safely clear of the cover/spine edge (0.95 * outer_r = ~2.71 mm vs inner_r = 1.35 mm)
    cx = edge_x + side_sign * (outer_r * 0.95)
    # Web box stops strictly outside the bore (min 0.40 mm radial wall margin from inner_r!)
    web_end_x = cx - side_sign * (inner_r + 0.40)
    web_start_x = edge_x - side_sign * 0.15

    parts: List[trimesh.Trimesh] = []
    for s in range(num_segments):
        global_idx = seg_offset + s
        keep = (global_idx % 2 == 0) if is_cover_side else (global_idx % 2 == 1)
        if not keep:
            continue
        y0 = y_start + s * seg_len + (gap_mm * 0.5 if global_idx > 0 else 0.0)
        y1 = y_start + (s + 1) * seg_len - (gap_mm * 0.5)
        if y1 - y0 > 2.0:
            parts.append(_make_knuckle_tube(cx, y0, y1, cz, outer_r, inner_r))
            wx0 = min(web_start_x, web_end_x)
            wx1 = max(web_start_x, web_end_x)
            if wx1 - wx0 > 0.1:
                parts.append(_make_box_mesh(wx0, wx1, y0, y1, 0.0, shell_t))
    return trimesh.util.concatenate(parts) if parts else trimesh.Trimesh()


def _dovetail_centers(width_mm: float, is_spine: bool = False) -> List[float]:
    if is_spine or width_mm < 50.0:
        return [width_mm * 0.5]
    if width_mm < 110.0:
        return [width_mm * 0.30, width_mm * 0.70]
    return [width_mm * 0.22, width_mm * 0.50, width_mm * 0.78]


def _build_split_backing_with_tabs(
    width_mm: float,
    half_h_mm: float,
    z0: float,
    z1: float,
    is_bottom_half: bool,
    is_spine: bool = False,
    clearance_mm: float = 0.20,
    corner_radius_mm: float = 0.0,
    round_corners: Tuple[bool, bool, bool, bool] = (False, False, False, False),
    edge_chamfer_mm: float = 0.0,
    chamfer_edges: Tuple[bool, bool, bool, bool] = (False, False, False, False),
) -> trimesh.Trimesh:
    """Build the structural backing plate of a top/bottom half with hidden dovetails!

    - Bottom half carries positive keystone tabs extending in +Y from its top edge.
    - Top half cuts matching recessed slots cleanly into its bottom edge using segmented
      backing strips (100% manifold, ZERO flaky CSG booleans!).
    - In `flush_inlay` mode this sits entirely behind the artwork layer (Z=art_d..shell_t),
      so the visible cover face meets seamlessly flush with no jagged puzzle line on the art!
    """
    centers = _dovetail_centers(width_mm, is_spine=is_spine)
    tab_depth = 5.5 if not is_spine else min(4.5, max(3.0, width_mm * 0.25))
    neck_w = 8.0 if not is_spine else min(5.0, width_mm * 0.30)
    head_w = 12.0 if not is_spine else min(7.6, width_mm * 0.46)

    if is_bottom_half:
        # Full bottom backing rectangle (outer bottom corner rounded & chamfered!) + positive tabs on straight top seam
        parts = [
            _make_rounded_chamfered_box(
                0.0, width_mm, 0.0, half_h_mm, z0, z1,
                corner_radius_mm=corner_radius_mm,
                round_corners=round_corners,
                edge_chamfer_mm=edge_chamfer_mm,
                chamfer_edges=chamfer_edges,
            )
        ]
        for cx in centers:
            parts.append(_make_dovetail_prism(cx, half_h_mm - 0.05, neck_w, head_w, tab_depth + 0.05, z0, z1))
        return trimesh.util.concatenate(parts)
    else:
        # Top half: upper solid strip (outer top corner rounded & chamfered!) + slotted lower collar on straight bottom seam
        slot_depth = tab_depth + clearance_mm
        slot_w = head_w + 2.0 * clearance_mm
        parts = [
            _make_rounded_chamfered_box(
                0.0, width_mm, slot_depth, half_h_mm, z0, z1,
                corner_radius_mm=corner_radius_mm,
                round_corners=round_corners,
                edge_chamfer_mm=edge_chamfer_mm,
                chamfer_edges=(chamfer_edges[0], chamfer_edges[1], False, chamfer_edges[3]),
            )
        ]
        # Fill segments between sockets along Y = [0 .. slot_depth]
        cursor_x = 0.0
        for cx in sorted(centers):
            sx0 = max(0.0, cx - slot_w * 0.5)
            sx1 = min(width_mm, cx + slot_w * 0.5)
            if sx0 - cursor_x > 0.2:
                parts.append(_make_box_mesh(cursor_x, sx0, 0.0, slot_depth, z0, z1))
            cursor_x = max(cursor_x, sx1)
        if width_mm - cursor_x > 0.2:
            parts.append(_make_box_mesh(cursor_x, width_mm, 0.0, slot_depth, z0, z1))
        # Subtle inner retention ribs flanking the neck create positive snap-lock wedge!
        rib_d = 1.4
        for cx in sorted(centers):
            nx0 = max(0.0, cx - (neck_w + 2.0 * clearance_mm) * 0.5)
            nx1 = min(width_mm, cx + (neck_w + 2.0 * clearance_mm) * 0.5)
            sx0 = max(0.0, cx - slot_w * 0.5)
            sx1 = min(width_mm, cx + slot_w * 0.5)
            if nx0 - sx0 > 0.2:
                parts.append(_make_box_mesh(sx0, nx0, 0.0, rib_d, z0, z1))
            if sx1 - nx1 > 0.2:
                parts.append(_make_box_mesh(nx1, sx1, 0.0, rib_d, z0, z1))
        return trimesh.util.concatenate(parts)


def build_colored_panel(
    labels: np.ndarray,
    width_mm: float,
    height_mm: float,
    shell_t: float,
    art_depth_mm: float,
    art_style: str = "flush_inlay",
    bg_slot: int = 0,
    x_offset: float = 0.0,
    y_offset: float = 0.0,
    extra_base_meshes: List[trimesh.Trimesh] | None = None,
    custom_backing: trimesh.Trimesh | None = None,
    corner_radius_mm: float = 0.0,
    round_corners: Tuple[bool, bool, bool, bool] = (False, False, False, False),
    edge_chamfer_mm: float = 0.0,
    chamfer_edges: Tuple[bool, bool, bool, bool] = (False, False, False, False),
) -> Dict[int, trimesh.Trimesh]:
    """Convert a quantized 2D label map into per-filament-slot 3D meshes.

    Returns dict `{slot_index: trimesh.Trimesh}` containing solid printable geometry.
    """
    eff_labels = _clip_labels_outer_corners(labels, width_mm, height_mm, corner_radius_mm, round_corners)
    gh, gw = eff_labels.shape
    art_d = min(art_depth_mm, shell_t - 0.8)
    result: Dict[int, trimesh.Trimesh] = {}

    use_vector = has_vectorizer() and max(gw, gh) >= 180

    if art_style == "raised_relief":
        base_t = shell_t
        backing = custom_backing if custom_backing is not None else _make_rounded_chamfered_box(
            x_offset, x_offset + width_mm, y_offset, y_offset + height_mm, 0.0, base_t,
            corner_radius_mm=corner_radius_mm,
            round_corners=round_corners,
            edge_chamfer_mm=0.0,
            chamfer_edges=(False, False, False, False),
        )
        base_parts = [backing] + (extra_base_meshes or [])
        result[bg_slot] = trimesh.util.concatenate(base_parts)

        for slot in sorted(np.unique(eff_labels)):
            slot_i = int(slot)
            if slot_i < 0 or slot_i == bg_slot:
                continue
            mask = eff_labels == slot_i
            mesh = None
            if use_vector:
                mesh = build_smooth_vector_layer_mesh(
                    mask, width_mm, height_mm, base_t, base_t + art_d, x_offset, y_offset
                )
            if mesh is None:
                rects = _greedy_rects(mask)
                if rects:
                    mesh = _build_rects_layer_mesh(rects, gw, gh, width_mm, height_mm, base_t, base_t + art_d, x_offset, y_offset)
            if mesh is not None and len(mesh.faces) > 0:
                result[slot_i] = mesh
    else:
        # Bambu-native FLUSH INLAY architecture:
        # 1) Full-thickness solid backing (Z=0..shell_t, `normal_part`, bg_slot) — 1 clean watertight slab!
        # 2) Accent/ink artwork volumes (Z=0..art_d, `modifier_part` in threemf_writer, slot != bg_slot)
        #    cut seamlessly into Layers 1..4 without coplanar Z=0.64 kissing faces that stall Bambu Studio!
        for slot in sorted(np.unique(eff_labels)):
            slot_i = int(slot)
            if slot_i < 0 or slot_i == bg_slot:
                continue
            mask = eff_labels == slot_i
            mesh = None
            if use_vector:
                mesh = build_smooth_vector_layer_mesh(
                    mask, width_mm, height_mm, 0.0, art_d, x_offset, y_offset
                )
            if mesh is None:
                rects = _greedy_rects(mask)
                if rects:
                    mesh = _build_rects_layer_mesh(rects, gw, gh, width_mm, height_mm, 0.0, art_d, x_offset, y_offset)
            if mesh is not None and len(mesh.faces) > 0:
                result[slot_i] = mesh

        backing = custom_backing if custom_backing is not None else _make_rounded_chamfered_box(
            x_offset, x_offset + width_mm, y_offset, y_offset + height_mm, 0.0, shell_t,
            corner_radius_mm=corner_radius_mm,
            round_corners=round_corners,
            edge_chamfer_mm=edge_chamfer_mm,
            chamfer_edges=chamfer_edges,
        )
        base_parts = [backing] + (extra_base_meshes or [])
        result[bg_slot] = trimesh.util.concatenate(base_parts)

    return result


def build_complete_cover_assembly(
    front_labels: np.ndarray,
    back_labels: np.ndarray,
    spine_labels: np.ndarray,
    cover_w_mm: float,
    cover_h_mm: float,
    spine_w_mm: float,
    shell_t: float = 2.4,
    art_depth_mm: float = 0.64,
    art_style: str = "flush_inlay",
    hinge_type: str = "filament_pin",
    include_text_block_lip: bool = True,
    include_binding_hardware: bool = True,
    page_h_mm: float | None = None,
    text_block_mm: float | None = None,
    signature_count: int | None = None,
    bg_slot: int = 0,
    bed_x_mm: float = 180.0,
    bed_y_mm: float = 180.0,
    auto_split_for_bed: bool = True,
    split_clearance_mm: float = 0.20,
    corner_radius_mm: float = 5.5,
    edge_chamfer_mm: float = 0.55,
) -> Dict:
    """Build Front Cover, Spine, and Back Cover as named multi-color mesh dicts + bed-fit metrics.

    When `auto_split_for_bed=True` and `cover_h_mm` exceeds the target printer's bed
    (e.g. a full 5.5×8.5\" Digest or A5 book on a 180×180 mm Bambu Lab A1 mini!),
    automatically slices Front, Spine, and Back horizontally at mid-height into Top +
    Bottom halves with **hidden interlocking keystone dovetails** in the backing layer
    and **clean between-knuckle hinge spacing** so the continuous 1.75 mm filament pin
    bridges both halves!
    """
    hinge_extra_per_board = 5.6 if hinge_type == "filament_pin" else 0.0
    max_usable_x = bed_x_mm - 6.0
    max_usable_y = bed_y_mm - 6.0

    needs_height_split = cover_h_mm > max_usable_y
    do_split = bool(auto_split_for_bed and needs_height_split)
    art_d = min(art_depth_mm, shell_t - 0.8)
    back_z0 = 0.0 if art_style == "raised_relief" else art_d
    back_z1 = shell_t

    # Face-down `flush_inlay` prints mirrored across X (`flip_x=True`), so when the
    # printed board is flipped 180° around Y to face outward on the book:
    # - `front_cover` hinge belongs on RIGHT (+X) on the plate -> LEFT spine edge on the book!
    # - `back_cover`  hinge belongs on LEFT  (0)  on the plate -> RIGHT spine edge on the book!
    is_face_down = art_style == "flush_inlay"
    front_hinge_x = cover_w_mm if is_face_down else 0.0
    front_side_sign = 1.0 if is_face_down else -1.0
    back_hinge_x = 0.0 if is_face_down else cover_w_mm
    back_side_sign = -1.0 if is_face_down else 1.0

    parts: Dict[str, Dict[int, trimesh.Trimesh]] = {}

    if not do_split:
        back_extras: List[trimesh.Trimesh] = []
        front_extras: List[trimesh.Trimesh] = []
        spine_extras: List[trimesh.Trimesh] = []

        if hinge_type == "filament_pin":
            back_extras.append(_build_hinge_knuckles(back_hinge_x, 0.0, cover_h_mm, shell_t, is_cover_side=True, side_sign=back_side_sign, num_segments=8))
            front_extras.append(_build_hinge_knuckles(front_hinge_x, 0.0, cover_h_mm, shell_t, is_cover_side=True, side_sign=front_side_sign, num_segments=8))
            spine_extras.append(_build_hinge_knuckles(0.0, 0.0, cover_h_mm, shell_t, is_cover_side=False, side_sign=-1.0, num_segments=8))
            spine_extras.append(_build_hinge_knuckles(spine_w_mm, 0.0, cover_h_mm, shell_t, is_cover_side=False, side_sign=1.0, num_segments=8))

        if include_binding_hardware and spine_w_mm >= 8.5:
            spine_extras.extend(
                build_external_spine_clip_rails(
                    spine_w_mm=spine_w_mm,
                    y0=0.0,
                    y1=cover_h_mm,
                    shell_t=shell_t,
                    is_bottom_split=False,
                    is_top_split=False,
                )
            )
        elif include_text_block_lip and spine_w_mm >= 8.0:
            lip_h = min(4.2, shell_t + 1.8)
            lip_w = 1.4
            spine_extras.append(_make_box_mesh(0.2, 0.2 + lip_w, 4.0, cover_h_mm - 4.0, shell_t, lip_h))
            spine_extras.append(_make_box_mesh(spine_w_mm - 0.2 - lip_w, spine_w_mm - 0.2, 4.0, cover_h_mm - 4.0, shell_t, lip_h))

        if hinge_type == "living_flex":
            spine_extras.append(_make_box_mesh(-5.0, 0.0, 2.0, cover_h_mm - 2.0, 0.0, 0.64))
            spine_extras.append(_make_box_mesh(spine_w_mm, spine_w_mm + 5.0, 2.0, cover_h_mm - 2.0, 0.0, 0.64))

        # Round & chamfer the OUTER edge (opposite the hinge edge!)
        if is_face_down:
            front_rc, front_ce = (True, False, False, True), (True, False, True, True)
            back_rc, back_ce = (False, True, True, False), (False, True, True, True)
        else:
            front_rc, front_ce = (False, True, True, False), (False, True, True, True)
            back_rc, back_ce = (True, False, False, True), (True, False, True, True)

        parts["front_cover"] = build_colored_panel(
            front_labels, cover_w_mm, cover_h_mm, shell_t, art_depth_mm, art_style, bg_slot, 0.0, 0.0, front_extras,
            corner_radius_mm=corner_radius_mm,
            round_corners=front_rc,
            edge_chamfer_mm=edge_chamfer_mm,
            chamfer_edges=front_ce,
        )
        spine_style = "flush_inlay" if (include_binding_hardware and spine_w_mm >= 8.5) else art_style
        parts["spine"] = build_colored_panel(spine_labels, spine_w_mm, cover_h_mm, shell_t, art_depth_mm, spine_style, bg_slot, 0.0, 0.0, spine_extras)
        parts["back_cover"] = build_colored_panel(
            back_labels, cover_w_mm, cover_h_mm, shell_t, art_depth_mm, art_style, bg_slot, 0.0, 0.0, back_extras,
            corner_radius_mm=corner_radius_mm,
            round_corners=back_rc,
            edge_chamfer_mm=edge_chamfer_mm,
            chamfer_edges=back_ce,
        )
        max_part_h = cover_h_mm
    else:
        # AUTO-SPLIT MID-HEIGHT (Top row of image = index [:split_row], Bottom row = [split_row:])
        # Note: in our mesh coordinates, image Y=0 is at the TOP (+Y on build plate).
        gh = front_labels.shape[0]
        split_row = gh // 2
        top_h_mm = cover_h_mm * (split_row / float(gh))
        bot_h_mm = cover_h_mm - top_h_mm

        for base_name, labels, w_mm, is_spine in (
            ("back_cover", back_labels, cover_w_mm, False),
            ("spine", spine_labels, spine_w_mm, True),
            ("front_cover", front_labels, cover_w_mm, False),
        ):
            top_lbl = labels[:split_row, :]
            bot_lbl = labels[split_row:, :]

            bot_extras: List[trimesh.Trimesh] = []
            top_extras: List[trimesh.Trimesh] = []

            if hinge_type == "filament_pin":
                if base_name == "back_cover":
                    bot_extras.append(_build_hinge_knuckles(back_hinge_x, 0.0, bot_h_mm, shell_t, True, back_side_sign, num_segments=4, seg_offset=0))
                    top_extras.append(_build_hinge_knuckles(back_hinge_x, 0.0, top_h_mm, shell_t, True, back_side_sign, num_segments=4, seg_offset=4))
                elif base_name == "front_cover":
                    bot_extras.append(_build_hinge_knuckles(front_hinge_x, 0.0, bot_h_mm, shell_t, True, front_side_sign, num_segments=4, seg_offset=0))
                    top_extras.append(_build_hinge_knuckles(front_hinge_x, 0.0, top_h_mm, shell_t, True, front_side_sign, num_segments=4, seg_offset=4))
                else:  # spine
                    bot_extras.append(_build_hinge_knuckles(0.0, 0.0, bot_h_mm, shell_t, False, -1.0, num_segments=4, seg_offset=0))
                    bot_extras.append(_build_hinge_knuckles(w_mm, 0.0, bot_h_mm, shell_t, False, 1.0, num_segments=4, seg_offset=0))
                    top_extras.append(_build_hinge_knuckles(0.0, 0.0, top_h_mm, shell_t, False, -1.0, num_segments=4, seg_offset=4))
                    top_extras.append(_build_hinge_knuckles(w_mm, 0.0, top_h_mm, shell_t, False, 1.0, num_segments=4, seg_offset=4))

            if is_spine and include_binding_hardware and w_mm >= 8.5:
                bot_extras.extend(
                    build_external_spine_clip_rails(
                        spine_w_mm=w_mm, y0=0.0, y1=bot_h_mm, shell_t=shell_t,
                        is_bottom_split=True, is_top_split=False,
                    )
                )
                top_extras.extend(
                    build_external_spine_clip_rails(
                        spine_w_mm=w_mm, y0=0.0, y1=top_h_mm, shell_t=shell_t,
                        is_bottom_split=False, is_top_split=True,
                    )
                )
            elif is_spine and include_text_block_lip and w_mm >= 8.0:
                lip_h = min(4.2, shell_t + 1.8)
                lip_w = 1.4
                bot_extras.append(_make_box_mesh(0.2, 0.2 + lip_w, 4.0, bot_h_mm, shell_t, lip_h))
                bot_extras.append(_make_box_mesh(w_mm - 0.2 - lip_w, w_mm - 0.2, 4.0, bot_h_mm, shell_t, lip_h))
                top_extras.append(_make_box_mesh(0.2, 0.2 + lip_w, 0.0, top_h_mm - 4.0, shell_t, lip_h))
                top_extras.append(_make_box_mesh(w_mm - 0.2 - lip_w, w_mm - 0.2, 0.0, top_h_mm - 4.0, shell_t, lip_h))

            if is_spine and hinge_type == "living_flex":
                bot_extras.append(_make_box_mesh(-5.0, 0.0, 2.0, bot_h_mm, 0.0, 0.64))
                bot_extras.append(_make_box_mesh(w_mm, w_mm + 5.0, 2.0, bot_h_mm, 0.0, 0.64))
                top_extras.append(_make_box_mesh(-5.0, 0.0, 0.0, top_h_mm - 2.0, 0.0, 0.64))
                top_extras.append(_make_box_mesh(w_mm, w_mm + 5.0, 0.0, top_h_mm - 2.0, 0.0, 0.64))

            panel_style = "flush_inlay" if (is_spine and include_binding_hardware and w_mm >= 8.5) else art_style
            panel_back_z0 = 0.0
            panel_chamfer = 0.0 if panel_style == "raised_relief" else edge_chamfer_mm
            if base_name == "front_cover":
                if is_face_down:
                    bot_rc, top_rc = (True, False, False, False), (False, False, False, True)
                    bot_ce, top_ce = (True, False, True, False), (True, False, False, True)
                else:
                    bot_rc, top_rc = (False, True, False, False), (False, False, True, False)
                    bot_ce, top_ce = (False, True, True, False), (False, True, False, True)
                cr = corner_radius_mm
            elif base_name == "back_cover":
                if is_face_down:
                    bot_rc, top_rc = (False, True, False, False), (False, False, True, False)
                    bot_ce, top_ce = (False, True, True, False), (False, True, False, True)
                else:
                    bot_rc, top_rc = (True, False, False, False), (False, False, False, True)
                    bot_ce, top_ce = (True, False, True, False), (True, False, False, True)
                cr = corner_radius_mm
            else:
                bot_rc = top_rc = (False, False, False, False)
                bot_ce = top_ce = (False, False, False, False)
                cr = 0.0

            bot_backing = _build_split_backing_with_tabs(
                w_mm, bot_h_mm, panel_back_z0, back_z1, is_bottom_half=True, is_spine=is_spine,
                clearance_mm=split_clearance_mm,
                corner_radius_mm=cr, round_corners=bot_rc,
                edge_chamfer_mm=panel_chamfer, chamfer_edges=bot_ce,
            )
            top_backing = _build_split_backing_with_tabs(
                w_mm, top_h_mm, panel_back_z0, back_z1, is_bottom_half=False, is_spine=is_spine,
                clearance_mm=split_clearance_mm,
                corner_radius_mm=cr, round_corners=top_rc,
                edge_chamfer_mm=panel_chamfer, chamfer_edges=top_ce,
            )

            parts[f"{base_name}_bottom"] = build_colored_panel(
                bot_lbl, w_mm, bot_h_mm, shell_t, art_depth_mm, panel_style, bg_slot, 0.0, 0.0, bot_extras,
                custom_backing=bot_backing, corner_radius_mm=cr, round_corners=bot_rc,
            )
            parts[f"{base_name}_top"] = build_colored_panel(
                top_lbl, w_mm, top_h_mm, shell_t, art_depth_mm, panel_style, bg_slot, 0.0, 0.0, top_extras,
                custom_backing=top_backing, corner_radius_mm=cr, round_corners=top_rc,
            )

        max_part_h = max(top_h_mm, bot_h_mm) + 6.0  # includes male dovetail tab protrusion

    binding_hw_info: Dict[str, object] = {
        "enabled": False,
        "hole_count": 0,
        "row_count": 0,
        "row_positions_mm": [],
        "total_holes": 0,
        "hole_positions_mm": [],
        "hole_diameter_mm": 0.0,
        "jig_hole_diameter_mm": 0.0,
        "hole_edge_offset_mm": 0.0,
        "hardware_split": False,
        "part_names": [],
        "clip_rails_on_spine": False,
    }
    if include_binding_hardware and spine_w_mm >= 8.5:
        eff_page_h = float(page_h_mm) if page_h_mm is not None else max(40.0, cover_h_mm - 6.0)
        eff_block_mm = float(text_block_mm) if text_block_mm is not None else max(4.0, spine_w_mm - 4.0)
        hw = build_binding_hardware_parts(
            outer_spine_w_mm=spine_w_mm,
            page_h_mm=eff_page_h,
            text_block_mm=eff_block_mm,
            bed_x_mm=bed_x_mm,
            bed_y_mm=bed_y_mm,
            auto_split=auto_split_for_bed,
            signature_count=signature_count,
        )
        parts.update(hw["parts"])
        binding_hw_info = {
            "enabled": True,
            "hole_count": hw["hole_count"],
            "row_count": hw["row_count"],
            "row_positions_mm": hw["row_positions_mm"],
            "total_holes": hw["total_holes"],
            "hole_positions_mm": hw["hole_positions_mm"],
            "hole_diameter_mm": hw["hole_diameter_mm"],
            "jig_hole_diameter_mm": hw["jig_hole_diameter_mm"],
            "hole_edge_offset_mm": hw["hole_edge_offset_mm"],
            "hardware_split": hw["hardware_split"],
            "part_names": hw["part_names"],
            "clip_rails_on_spine": True,
        }

    hinge_extra = 11.2 if hinge_type == "filament_pin" else (10.0 if hinge_type == "living_flex" else 0.0)
    part_w_with_hinge = cover_w_mm + hinge_extra_per_board
    single_plate_w = 2 * cover_w_mm + spine_w_mm + 16.0 + hinge_extra
    has_hw = bool(binding_hw_info["enabled"])
    fits_single_plate = (not do_split) and (not has_hw) and (single_plate_w <= max_usable_x) and (cover_h_mm <= max_usable_y)
    fits_multi_plate = (part_w_with_hinge <= max_usable_x) and (max_part_h <= max_usable_y)

    total_vol_mm3 = 0.0
    total_tris = 0
    for pm in parts.values():
        for m in pm.values():
            total_tris += len(m.faces)
            try:
                total_vol_mm3 += abs(float(m.volume))
            except Exception:
                pass
    est_g = round((total_vol_mm3 / 1000.0) * 1.24 * 0.62, 1)
    est_hours = round(max(0.6, est_g / 22.0 + (0.55 if do_split else 0.35)), 1)

    hw_suffix = f" + Drill Jig & Inner Spine ({len(binding_hw_info['part_names'])} hw parts)" if has_hw else ""
    if fits_single_plate:
        status = "Fits uncut on 1 build plate!"
    elif do_split and fits_multi_plate:
        status = f"Auto-split with hidden dovetails into 6 cover halves{hw_suffix} (each ≤ {part_w_with_hinge:.0f}×{max_part_h:.0f} mm — fits your bed!)"
    elif fits_multi_plate:
        status = f"Fits uncut: 3 cover parts{hw_suffix} ({len(parts)} plates)!"
    else:
        status = "Oversized for selected bed — enable Auto-Split or choose smaller trim/larger printer."

    return {
        "parts": parts,
        "dimensions": {
            "cover_w_mm": round(cover_w_mm, 2),
            "cover_h_mm": round(cover_h_mm, 2),
            "spine_w_mm": round(spine_w_mm, 2),
            "shell_t_mm": round(shell_t, 2),
            "art_depth_mm": round(art_depth_mm, 2),
            "corner_radius_mm": round(corner_radius_mm, 2),
            "edge_chamfer_mm": round(edge_chamfer_mm, 2),
            "single_plate_spread_w_mm": round(single_plate_w, 2),
            "part_w_with_hinge_mm": round(part_w_with_hinge, 2),
            "max_part_h_mm": round(max_part_h, 2),
        },
        "bed_check": {
            "bed_x_mm": bed_x_mm,
            "bed_y_mm": bed_y_mm,
            "fits_single_plate": fits_single_plate,
            "fits_multi_plate": fits_multi_plate,
            "recommended_plates": 1 if fits_single_plate else (len(parts)),
            "auto_split_used": do_split,
            "status": status,
        },
        "split_info": {
            "is_split": do_split,
            "part_count": len(parts),
            "joint_type": "hidden_dovetail_tabs" if do_split else "none_uncut",
            "dovetail_clearance_mm": split_clearance_mm if do_split else 0.0,
            "split_y_mm": round(cover_h_mm * 0.5, 1) if do_split else 0.0,
            "knuckles_preserved": bool(hinge_type == "filament_pin"),
            "max_piece_mm": f"{part_w_with_hinge:.1f} × {max_part_h:.1f} mm",
        },
        "binding_hardware": binding_hw_info,
        "filament_pin_len_mm": round(cover_h_mm - 2.0, 1) if hinge_type == "filament_pin" else 0.0,
        "estimated_filament_g": est_g,
        "estimated_print_hours": est_hours,
        "mesh_stats": {
            "total_triangles": total_tris,
            "part_count": len(parts),
            "art_style": art_style,
            "hinge_type": hinge_type,
            "is_split": do_split,
            "includes_binding_hardware": has_hw,
        },
    }
