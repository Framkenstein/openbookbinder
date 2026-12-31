"""Tests for the multi-color 3D cover & spine geometry + Bambu .3mf exporter."""

import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from backend.catalog.art import render_back_cover, render_front_cover, render_spine_strip
from backend.catalog.seed_books import get_seed_books
from backend.cover_3d.geometry import build_complete_cover_assembly
from backend.cover_3d.quantizer import quantize_to_palette
from backend.cover_3d.threemf_writer import write_multicolor_3mf


def test_multicolor_3mf_valid_structure_and_bambu_extruders(tmp_path):
    book = get_seed_books()[0]  # Alice in Wonderland (4-color iconic cover)
    pal = book.cover_palette[:4]
    f_img = render_front_cover(book, pal)
    b_img = render_back_cover(book, pal)
    s_img = render_spine_strip(book, pal)

    f_lbl, _ = quantize_to_palette(f_img, pal, 48, 70, flip_x=True)
    b_lbl, _ = quantize_to_palette(b_img, pal, 48, 70, flip_x=True)
    s_lbl, _ = quantize_to_palette(s_img, pal, 16, 70, flip_x=True)

    asm = build_complete_cover_assembly(
        front_labels=f_lbl,
        back_labels=b_lbl,
        spine_labels=s_lbl,
        cover_w_mm=108.0,
        cover_h_mm=161.0,
        spine_w_mm=16.0,
        shell_t=2.4,
        art_depth_mm=0.64,
        art_style="flush_inlay",
        hinge_type="filament_pin",
        include_binding_hardware=False,
        bed_x_mm=180.0,
        bed_y_mm=180.0,
    )
    assert asm["bed_check"]["fits_multi_plate"] is True
    assert asm["filament_pin_len_mm"] == 159.0
    assert asm["mesh_stats"]["total_triangles"] > 200

    out_3mf = tmp_path / "test_alice.3mf"
    write_multicolor_3mf(
        out_path=out_3mf,
        parts=asm["parts"],
        palette_hex=pal,
        palette_names=["Navy", "Cream", "Crimson", "Brass"],
        title=book.title,
        cover_w_mm=108.0,
        spine_w_mm=16.0,
        bed_x_mm=180.0,
        fits_single_plate=False,
    )
    assert out_3mf.exists() and out_3mf.stat().st_size > 10000

    with zipfile.ZipFile(out_3mf, "r") as zf:
        names = set(zf.namelist())
        assert "[Content_Types].xml" in names
        assert "_rels/.rels" in names
        assert "3D/3dmodel.model" in names
        assert "3D/_rels/3dmodel.model.rels" in names
        assert any(n.startswith("3D/Objects/object_") and n.endswith(".model") for n in names)
        assert "Metadata/model_settings.config" in names
        assert "Metadata/project_settings.config" in names
        import json
        ps = json.loads(zf.read("Metadata/project_settings.config").decode("utf-8"))
        assert len(ps) >= 300
        assert ps["filament_colour"] == [c.upper() for c in pal]
        assert len(ps["filament_type"]) == len(pal)

        # Verify valid XML on model + Bambu extruder assignments
        model_root = ET.fromstring(zf.read("3D/3dmodel.model"))
        assert model_root.attrib.get("unit") == "millimeter"
        ms_text = zf.read("Metadata/model_settings.config").decode("utf-8")
        assert 'key="extruder"' in ms_text
        assert "OBB_front_cover" in ms_text
        assert "OBB_spine" in ms_text
        assert "OBB_back_cover" in ms_text


def test_raised_relief_mode_builds_clean_meshes():
    book = get_seed_books()[2]  # Frankenstein
    pal = book.cover_palette[:4]
    f_lbl, _ = quantize_to_palette(render_front_cover(book, pal), pal, 36, 52, flip_x=False)
    b_lbl, _ = quantize_to_palette(render_back_cover(book, pal), pal, 36, 52, flip_x=False)
    s_lbl, _ = quantize_to_palette(render_spine_strip(book, pal), pal, 12, 52, flip_x=False)

    asm = build_complete_cover_assembly(
        front_labels=f_lbl,
        back_labels=b_lbl,
        spine_labels=s_lbl,
        cover_w_mm=108.0,
        cover_h_mm=161.0,
        spine_w_mm=18.0,
        art_style="raised_relief",
        hinge_type="living_flex",
    )
    assert asm["mesh_stats"]["art_style"] == "raised_relief"
    assert len(asm["parts"]["front_cover"]) >= 2


def test_digest_book_auto_splits_on_a1_mini_and_stays_uncut_on_large(tmp_path):
    """A full 5.5x8.5\" Digest cover (142.7 x 221.9 mm) MUST auto-split cleanly into
    6 dovetail halves for Bambu A1 mini (180x180) and stay 3 uncut parts on 256x256."""
    book = get_seed_books()[1]  # Pride and Prejudice
    pal = book.cover_palette[:4]
    f_lbl, _ = quantize_to_palette(render_front_cover(book, pal), pal, 48, 74, flip_x=True)
    b_lbl, _ = quantize_to_palette(render_back_cover(book, pal), pal, 48, 74, flip_x=True)
    s_lbl, _ = quantize_to_palette(render_spine_strip(book, pal), pal, 16, 74, flip_x=True)

    # SMALL BED: Bambu A1 mini (180x180 mm)
    small_asm = build_complete_cover_assembly(
        front_labels=f_lbl,
        back_labels=b_lbl,
        spine_labels=s_lbl,
        cover_w_mm=142.7,
        cover_h_mm=221.9,
        spine_w_mm=20.0,
        art_style="flush_inlay",
        hinge_type="filament_pin",
        include_binding_hardware=False,
        bed_x_mm=180.0,
        bed_y_mm=180.0,
        auto_split_for_bed=True,
    )
    assert small_asm["split_info"]["is_split"] is True
    assert small_asm["split_info"]["part_count"] == 6
    assert small_asm["split_info"]["joint_type"] == "hidden_dovetail_tabs"
    assert small_asm["bed_check"]["fits_multi_plate"] is True
    assert small_asm["dimensions"]["max_part_h_mm"] < 174.0
    assert small_asm["dimensions"]["part_w_with_hinge_mm"] < 174.0

    # Verify every single split part exports cleanly in the .3mf
    out_3mf = tmp_path / "digest_a1mini_split.3mf"
    write_multicolor_3mf(
        out_path=out_3mf,
        parts=small_asm["parts"],
        palette_hex=pal,
        palette_names=["Pine", "Cream", "Brass", "Wine"],
        title=book.title,
        cover_w_mm=142.7,
        spine_w_mm=20.0,
        bed_x_mm=180.0,
        fits_single_plate=False,
    )
    with zipfile.ZipFile(out_3mf, "r") as zf:
        ms_text = zf.read("Metadata/model_settings.config").decode("utf-8")
        for expected in (
            "OBB_front_cover_bottom",
            "OBB_front_cover_top",
            "OBB_back_cover_bottom",
            "OBB_back_cover_top",
            "OBB_spine_bottom",
            "OBB_spine_top",
        ):
            assert expected in ms_text

    # LARGE BED: Bambu A1 / P1S / X1C (256x256 mm)
    large_asm = build_complete_cover_assembly(
        front_labels=f_lbl,
        back_labels=b_lbl,
        spine_labels=s_lbl,
        cover_w_mm=142.7,
        cover_h_mm=221.9,
        spine_w_mm=20.0,
        art_style="flush_inlay",
        hinge_type="filament_pin",
        include_binding_hardware=False,
        bed_x_mm=256.0,
        bed_y_mm=256.0,
        auto_split_for_bed=True,
    )
    assert large_asm["split_info"]["is_split"] is False
    assert large_asm["split_info"]["part_count"] == 3
    assert large_asm["bed_check"]["fits_multi_plate"] is True


def test_binding_hardware_jig_and_inner_spine_uncut_and_split(tmp_path):
    """Verify Paper Drill Jig + Slide-In Inner Spine Carrier generate with matched
    Ø2.6 mm sewing holes, external 45° clip rails, and A1 mini auto-split support."""
    book = get_seed_books()[0]
    pal = book.cover_palette[:3]
    f_lbl, _ = quantize_to_palette(render_front_cover(book, pal), pal, 48, 70, flip_x=False)
    b_lbl, _ = quantize_to_palette(render_back_cover(book, pal), pal, 48, 70, flip_x=False)
    s_lbl, _ = quantize_to_palette(render_spine_strip(book, pal), pal, 16, 70, flip_x=False)

    # Uncut Pocket book (155 mm page height) -> 4 holes, 2 hardware parts (5 total plates)
    asm = build_complete_cover_assembly(
        front_labels=f_lbl,
        back_labels=b_lbl,
        spine_labels=s_lbl,
        cover_w_mm=108.0,
        cover_h_mm=161.0,
        spine_w_mm=16.0,
        art_style="raised_relief",
        hinge_type="filament_pin",
        include_binding_hardware=True,
        page_h_mm=155.0,
        text_block_mm=12.0,
        bed_x_mm=180.0,
        bed_y_mm=180.0,
    )
    hw = asm["binding_hardware"]
    assert hw["enabled"] is True
    assert hw["hole_count"] == 4
    assert hw["row_count"] >= 2
    assert hw["total_holes"] == hw["row_count"] * hw["hole_count"]
    assert hw["hole_diameter_mm"] in (2.0, 2.6)
    assert hw["jig_hole_diameter_mm"] == 2.6
    assert hw["hole_edge_offset_mm"] == 0.0
    assert hw["hardware_split"] is False
    assert hw["clip_rails_on_spine"] is True
    assert "inner_spine_carrier" in asm["parts"]
    assert "paper_drill_jig" in asm["parts"]
    assert asm["bed_check"]["fits_single_plate"] is False

    # Confirm rail Z height rises above shell_t=2.4 on the external spine AND accent text
    # sits strictly on the outer PEI face (Z <= art_depth_mm=0.64) so rails never cover the title!
    spine_zmax = max(float(m.bounds[1][2]) for m in asm["parts"]["spine"].values())
    assert spine_zmax >= 5.5
    for slot_idx, mesh in asm["parts"]["spine"].items():
        if slot_idx != 0:
            assert float(mesh.bounds[1][2]) <= 0.70

    # Export .3mf and verify all 5 named objects exist
    out_3mf = tmp_path / "alice_with_binding_hw.3mf"
    write_multicolor_3mf(
        out_path=out_3mf,
        parts=asm["parts"],
        palette_hex=pal,
        palette_names=["Dark", "Accent", "Cream"],
        title=book.title,
        cover_w_mm=108.0,
        spine_w_mm=16.0,
        bed_x_mm=180.0,
        fits_single_plate=False,
    )
    with zipfile.ZipFile(out_3mf, "r") as zf:
        ms_text = zf.read("Metadata/model_settings.config").decode("utf-8")
        for expected in (
            "OBB_front_cover",
            "OBB_spine",
            "OBB_back_cover",
            "OBB_inner_spine_carrier",
            "OBB_paper_drill_jig",
        ):
            assert expected in ms_text

    # Split Digest book on A1 mini (215.9 mm page height) -> 6 holes, 4 split hw parts (10 total)
    split_asm = build_complete_cover_assembly(
        front_labels=f_lbl,
        back_labels=b_lbl,
        spine_labels=s_lbl,
        cover_w_mm=142.7,
        cover_h_mm=221.9,
        spine_w_mm=20.0,
        art_style="raised_relief",
        hinge_type="filament_pin",
        include_binding_hardware=True,
        page_h_mm=215.9,
        text_block_mm=16.0,
        bed_x_mm=180.0,
        bed_y_mm=180.0,
        auto_split_for_bed=True,
    )
    shw = split_asm["binding_hardware"]
    assert shw["enabled"] is True
    assert shw["hole_count"] == 6
    assert shw["hardware_split"] is True
    for k in (
        "inner_spine_carrier_bottom",
        "inner_spine_carrier_top",
        "paper_drill_jig_bottom",
        "paper_drill_jig_top",
    ):
        assert k in split_asm["parts"]
        mesh = split_asm["parts"][k][0]
        assert len(mesh.faces) > 50
        assert float(mesh.bounds[1][1] - mesh.bounds[0][1]) <= 120.0


def test_hinge_knuckle_bores_completely_clear():
    """Ensure NO cover/spine board or connecting web extends inside the Ø2.15 mm
    filament-pin hinge bore (regression test for blocked knuckle loops)."""
    import numpy as np

    book = get_seed_books()[0]
    pal = book.cover_palette[:3]
    f_lbl, _ = quantize_to_palette(render_front_cover(book, pal), pal, 36, 52, flip_x=False)
    b_lbl, _ = quantize_to_palette(render_back_cover(book, pal), pal, 36, 52, flip_x=False)
    s_lbl, _ = quantize_to_palette(render_spine_strip(book, pal), pal, 12, 52, flip_x=False)

    shell_t = 2.4
    cover_w = 108.0
    spine_w = 16.0
    inner_r = 1.35
    outer_r = max(2.85, shell_t * 1.15, inner_r + 1.50)
    cz = outer_r

    asm = build_complete_cover_assembly(
        front_labels=f_lbl,
        back_labels=b_lbl,
        spine_labels=s_lbl,
        cover_w_mm=cover_w,
        cover_h_mm=161.0,
        spine_w_mm=spine_w,
        shell_t=shell_t,
        art_style="flush_inlay",
        hinge_type="filament_pin",
        include_binding_hardware=True,
    )

    # flush_inlay prints face-DOWN (mirrored across X), so:
    # - front_cover hinge is on RIGHT (+X = cover_w) -> LEFT spine edge when flipped over!
    # - back_cover  hinge is on LEFT  (0.0)            -> RIGHT spine edge when flipped over!
    checks = [
        ("front_cover", cover_w + outer_r * 0.95),
        ("back_cover", 0.0 - outer_r * 0.95),
        ("spine", 0.0 - outer_r * 0.95),
        ("spine", spine_w + outer_r * 0.95),
    ]
    for pname, cx in checks:
        mesh = asm["parts"][pname][0]
        verts = mesh.vertices
        dist = np.hypot(verts[:, 0] - cx, verts[:, 2] - cz)
        # No vertex may sit strictly inside the enlarged Ø2.70 mm bore cylinder
        assert float(dist.min()) >= inner_r - 0.02, f"{pname} bore blocked! min_r={dist.min():.3f} < {inner_r}"
        # Sample every triangle's centroid & edge midpoints in XZ — nothing inside the Ø2.50 mm clearance bore!
        tris = mesh.triangles
        samples = np.concatenate([
            tris.mean(axis=1),
            (tris[:, 0] + tris[:, 1]) * 0.5,
            (tris[:, 1] + tris[:, 2]) * 0.5,
            (tris[:, 2] + tris[:, 0]) * 0.5,
        ], axis=0)
        s_dist = np.hypot(samples[:, 0] - cx, samples[:, 2] - cz)
        assert float(s_dist.min()) >= 1.25, f"{pname} triangle face passes inside bore! min_r={s_dist.min():.3f}"


def test_default_flush_inlay_and_page_estimate_api():
    """Verify Cover3DRequest defaults to face-down flush_inlay and page_estimate returns real counts."""
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend.models import Cover3DRequest

    req = Cover3DRequest(book_id="gb-84")
    assert req.art_style == "flush_inlay"

    client = TestClient(app)
    r_pocket = client.get("/api/books/gb-84/page_estimate?trim_id=pocket_a1mini")
    assert r_pocket.status_code == 200
    d_p = r_pocket.json()
    assert d_p["page_count"] >= 300

    r_digest = client.get("/api/books/gb-84/page_estimate?trim_id=digest_letter")
    assert r_digest.status_code == 200
    d_d = r_digest.json()
    assert d_d["page_count"] < d_p["page_count"]


def test_multirow_inner_spine_carrier_scales_with_book_thickness():
    """Thick novels (Frankenstein 364 pp Pocket, 29.3 mm spine) must get 5–10
    parallel signature hole rows across the inner spine carrier."""
    from backend.cover_3d.binding_hardware import build_binding_hardware_parts

    thin = build_binding_hardware_parts(outer_spine_w_mm=10.0, page_h_mm=155.0, text_block_mm=6.2, signature_count=2)
    assert thin["row_count"] == 1
    assert thin["total_holes"] == 4

    med = build_binding_hardware_parts(outer_spine_w_mm=16.5, page_h_mm=155.0, text_block_mm=12.7, signature_count=8)
    assert 3 <= med["row_count"] <= 4
    assert med["total_holes"] == med["row_count"] * 4

    frank = build_binding_hardware_parts(outer_spine_w_mm=29.3, page_h_mm=155.0, text_block_mm=25.5, signature_count=23)
    assert 5 <= frank["row_count"] <= 10
    assert frank["total_holes"] == frank["row_count"] * 4
    assert len(frank["row_positions_mm"]) == frank["row_count"]
    # Verify spacing between neighboring rows leaves >= 1.15 mm solid wall!
    xs = sorted(frank["row_positions_mm"])
    for a, b in zip(xs, xs[1:]):
        assert (b - a) >= 3.15


def test_load_font_is_scalable_truetype_never_tiny_bitmap():
    """Ensure cover typography NEVER falls back to Pillow's 10px default bitmap font
    (regression test for tiny text on Linux/Render Docker deploys)."""
    from backend.catalog.art import _load_font

    for serif, bold in ((True, True), (True, False), (False, True), (False, False)):
        f = _load_font(48, serif=serif, bold=bold)
        bb = f.getbbox("Alice")
        assert (bb[3] - bb[1]) >= 28, f"Font fallback too small! serif={serif} bold={bold} bbox={bb}"


def test_rounded_outer_corners_and_chamfer_uncut_and_split():
    """Verify outer cover corners are genuinely rounded (hinge edge stays crisp 90°),
    chamfered backing slabs are watertight, and split seams stay straight."""
    from backend.cover_3d.geometry import _make_rounded_chamfered_box, build_complete_cover_assembly

    slab = _make_rounded_chamfered_box(
        0.0, 108.0, 0.0, 161.0, 0.64, 2.4,
        corner_radius_mm=5.5, round_corners=(False, True, True, False),
        edge_chamfer_mm=0.55, chamfer_edges=(False, True, True, True),
    )
    assert slab.is_watertight
    assert slab.volume > 0
    # Hinge edge x=0 corners remain crisp (0, 0) and (0, 161); outer corner (108, 0) is cut back!
    verts = slab.vertices
    assert any(v[0] < 0.01 and v[1] < 0.01 for v in verts)
    assert not any(v[0] > 107.9 and v[1] < 0.1 for v in verts)
    # Inner face (z=2.4) is chamfered inward by 0.55 mm along outer edge x=108
    top_x_max = float(verts[verts[:, 2] > 2.39, 0].max())
    assert abs(top_x_max - (108.0 - 0.55)) < 0.02

    # Full assembly uncut + auto-split checks (realistic resolution so rounded art mask resolves cleanly)
    import numpy as np
    f_lbl = np.zeros((320, 220), dtype=np.uint8)
    f_lbl[40:280, 35:185] = 1
    b_lbl = f_lbl.copy()
    s_lbl = np.zeros((320, 48), dtype=np.uint8)

    asm_u = build_complete_cover_assembly(
        f_lbl, b_lbl, s_lbl, cover_w_mm=108.0, cover_h_mm=161.0, spine_w_mm=16.0,
        art_style="flush_inlay", corner_radius_mm=5.5, edge_chamfer_mm=0.55,
    )
    assert asm_u["dimensions"]["corner_radius_mm"] == 5.5
    # flush_inlay prints face-down (flipped X):
    # - front_cover hinge is RIGHT (x=108), outer rounded edge is LEFT (x=0 -> no vertex at (0, 0))
    # - back_cover  hinge is LEFT  (x=0),   outer rounded edge is RIGHT (x=108 -> no vertex at (108, 0))
    fv = asm_u["parts"]["front_cover"][0].vertices
    assert not any(v[0] < 0.1 and v[1] < 0.1 and v[2] < 2.35 for v in fv)
    assert float(fv[:, 0].max()) > 108.0 + 3.0  # hinge knuckles protrude RIGHT on build plate
    bv = asm_u["parts"]["back_cover"][0].vertices
    assert not any(v[0] > 107.9 and v[1] < 0.1 and v[2] < 2.35 for v in bv)
    assert float(bv[:, 0].min()) < -3.0  # hinge knuckles protrude LEFT on build plate

    # Auto-split Digest on A1 mini (flush_inlay): bottom keeps outer-bottom-LEFT rounded & top seam straight!
    asm_s = build_complete_cover_assembly(
        f_lbl, b_lbl, s_lbl, cover_w_mm=142.0, cover_h_mm=222.0, spine_w_mm=18.0,
        art_style="flush_inlay", bed_x_mm=180.0, bed_y_mm=180.0, auto_split_for_bed=True,
        corner_radius_mm=5.5, edge_chamfer_mm=0.55,
    )
    assert asm_s["split_info"]["is_split"] is True
    fbv = asm_s["parts"]["front_cover_bottom"][0].vertices
    # Outer-bottom-left rounded (no vertex at (0, 0))
    assert not any(v[0] < 0.1 and v[1] < 0.1 and v[2] < 2.35 for v in fbv)
    # Split seam at y=111 stays crisp on outer left edge (vertex at x≈0, y≈111)
    assert any(v[0] < 0.1 and 110.5 < v[1] < 111.5 for v in fbv)
    # Hinge protrudes RIGHT (+X)
    assert float(fbv[:, 0].max()) > 142.0 + 3.0

    # Verify raised_relief (face-UP, unmirrored) keeps front hinge LEFT & back hinge RIGHT
    asm_r = build_complete_cover_assembly(
        f_lbl, b_lbl, s_lbl, cover_w_mm=108.0, cover_h_mm=161.0, spine_w_mm=16.0,
        art_style="raised_relief", corner_radius_mm=5.5, edge_chamfer_mm=0.55,
    )
    assert float(asm_r["parts"]["front_cover"][0].vertices[:, 0].min()) < -3.0
    assert float(asm_r["parts"]["back_cover"][0].vertices[:, 0].max()) > 108.0 + 3.0


def test_spine_snap_latch_geometry_and_alignment():
    """Verify dual cantilever snap-latch arms protrude on carrier top and align 1:1
    with the split lock pockets + upper catch bridge inside OBB_spine (uncut & split)."""
    import numpy as np
    from backend.cover_3d.binding_hardware import (
        build_binding_hardware_parts,
        build_external_spine_clip_rails,
    )

    outer_w = 29.3
    page_h = 155.0
    cover_h = page_h + 6.0  # 161.0 mm
    shell_t = 2.4

    hw = build_binding_hardware_parts(outer_w, page_h, text_block_mm=25.5, auto_split=False)
    assert hw["has_snap_latch"] is True
    carrier = hw["parts"]["inner_spine_carrier"][0]
    cv = carrier.vertices

    # Normal body flange width = outer_w - 2.8 - 0.5 = 26.0 mm; teeth protrude +0.85 mm per side -> 27.7 mm!
    flange_w = outer_w - 3.3
    assert float(cv[:, 0].min()) < -0.75, "Left snap tooth missing!"
    assert float(cv[:, 0].max()) > flange_w + 0.75, "Right snap tooth missing!"

    # Verify teeth sit cleanly in top empty zone [page_h - 5.2 .. page_h - 1.6]
    tooth_verts = cv[cv[:, 0] < -0.1]
    assert float(tooth_verts[:, 1].min()) >= page_h - 5.5
    assert float(tooth_verts[:, 1].max()) <= page_h - 1.4

    # Verify OBB_spine rails split into 4 segments (2 lower + 2 upper catch bridges) + 1 bottom stop = 5 meshes!
    rails = build_external_spine_clip_rails(outer_w, 0.0, cover_h, shell_t, is_bottom_split=False, is_top_split=False)
    assert len(rails) == 5, f"Expected 5 rail/stop meshes with snap pockets, got {len(rails)}"

    # Confirm the pocket gap inside the rail clears the seated tooth [2.6 + page_h - 5.2 .. 2.6 + page_h - 1.6]
    seat_tooth_bot = 2.6 + page_h - 5.2
    seat_tooth_top = 2.6 + page_h - 1.6
    left_lower = rails[0]
    left_upper = rails[2]
    assert float(left_lower.vertices[:, 1].max()) < seat_tooth_bot - 0.15
    assert float(left_upper.vertices[:, 1].min()) > seat_tooth_top + 0.15
    # Solid upper catch bridge >= 3.0 mm long!
    assert (float(left_upper.vertices[:, 1].max()) - float(left_upper.vertices[:, 1].min())) >= 3.0

    # Confirm auto-split top half also gets snap pockets + matching top carrier teeth!
    hw_split = build_binding_hardware_parts(18.0, 215.9, text_block_mm=14.0, bed_y_mm=180.0, auto_split=True)
    assert hw_split["hardware_split"] is True
    assert float(hw_split["parts"]["inner_spine_carrier_bottom"][0].vertices[:, 0].min()) >= -0.01
    assert float(hw_split["parts"]["inner_spine_carrier_top"][0].vertices[:, 0].min()) < -0.75
    top_rails = build_external_spine_clip_rails(18.0, 0.0, 111.0, shell_t, is_bottom_split=False, is_top_split=True)
    assert len(top_rails) == 4  # 2 lower + 2 upper catch bridges (no bottom stop on top half!)


def test_gb164_nautilus_cover_zero_nonmanifold_edges():
    """Regression test: intricate covers (gb-164 Twenty Thousand Leagues) must emit
    100% watertight, zero non-manifold-edge meshes so Bambu Studio never stalls at 25%."""
    import numpy as np
    from backend.catalog.art import render_exact_print_labels
    from backend.catalog.artwork_fetcher import extract_best_print_palette
    from backend.cover_3d.vectorizer import build_smooth_vector_layer_mesh
    from backend.main import catalog

    book = catalog.get("gb-164")
    pal = extract_best_print_palette(book.cover_palette, 3)
    labels, _ = render_exact_print_labels(book, "front", pal, (960, 1430), cover_mode="artwork_framed", num_colors=3, flip_x=False)
    for slot in (0, 1, 2):
        m = build_smooth_vector_layer_mesh(labels == slot, 108.0, 161.0, 0.0, 0.64)
        assert m is not None and len(m.faces) > 1000
        assert m.is_watertight, f"gb-164 slot {slot} not watertight!"
        es = np.sort(m.edges, axis=1)
        _, cnt = np.unique(es, axis=0, return_counts=True)
        nm = int(np.sum(cnt != 2))
        assert nm == 0, f"gb-164 slot {slot} has {nm} non-manifold edges!"


def test_spine_long_titles_not_truncated(monkeypatch):
    """Ensure long titles (especially gb-164 Twenty Thousand Leagues Under the Seas)
    fit on both the spine preview strip and the 3D-print spine labels without '...'."""
    from PIL import ImageDraw
    from backend.catalog import art as art_mod
    from backend.main import catalog

    drawn_texts = []
    orig_text = ImageDraw.ImageDraw.text

    def spy_text(self, xy, text, *args, **kwargs):
        drawn_texts.append(text)
        return orig_text(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", spy_text)

    for book_id in ("gb-164", "gb-11", "gb-1513"):
        book = catalog.get(book_id)
        assert book is not None
        pal = book.cover_palette[:3]

        drawn_texts.clear()
        art_mod.render_spine_strip(book, pal)
        assert book.title in drawn_texts, f"Spine strip truncated {book_id}: {drawn_texts}"
        assert not any("..." in t for t in drawn_texts), f"Ellipsis found in {book_id} strip: {drawn_texts}"

        drawn_texts.clear()
        art_mod.render_exact_print_labels(book, "spine", pal, (160, 1430), num_colors=3, flip_x=False)
        assert book.title in drawn_texts, f"3D spine truncated {book_id}: {drawn_texts}"
        assert not any("..." in t for t in drawn_texts), f"Ellipsis found in {book_id} 3D spine: {drawn_texts}"







