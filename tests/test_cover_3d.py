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
        bed_x_mm=256.0,
        bed_y_mm=256.0,
        auto_split_for_bed=True,
    )
    assert large_asm["split_info"]["is_split"] is False
    assert large_asm["split_info"]["part_count"] == 3
    assert large_asm["bed_check"]["fits_multi_plate"] is True

