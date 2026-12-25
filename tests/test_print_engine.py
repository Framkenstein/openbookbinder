"""Unit tests for the spine calculator & universal print PDF imposition engine."""

from pathlib import Path

from backend.catalog.seed_books import get_seed_books
from backend.models import PrintBookRequest, SpineCalcRequest
from backend.print_engine.fetcher import _build_fallback_text
from backend.print_engine.pdf_builder import _compute_sheet_imposition, generate_print_bundle
from backend.print_engine.spine import calculate_spine


def test_spine_calculator_physics():
    thin = calculate_spine(SpineCalcRequest(page_count=64, paper_id="20lb_bond", trim_id="pocket_a1mini"))
    thick = calculate_spine(SpineCalcRequest(page_count=320, paper_id="32lb_illustrated", trim_id="pocket_a1mini"))
    assert thick.text_block_thickness_mm > thin.text_block_thickness_mm
    assert thick.outer_spine_width_mm > thick.inner_spine_clearance_mm > thick.text_block_thickness_mm
    assert thin.fits_a1_mini_parts is True


def test_signature_imposition_covers_every_page_once():
    sheets = _compute_sheet_imposition(total_pages=32, mode="signatures", sig_pages=16)
    assert len(sheets) == 8
    seen = []
    for (fl, fr), (bl, br) in sheets:
        seen.extend([fl, fr, bl, br])
    assert sorted(seen) == list(range(1, 33))


def test_manual_duplex_pdf_bundle_generation(tmp_path):
    book = get_seed_books()[0]
    raw = _build_fallback_text(book)
    req = PrintBookRequest(
        book_id=book.id,
        trim_id="pocket_a1mini",
        paper_id="24lb_premium",
        imposition_mode="signatures",
        duplex_mode="manual",
        signature_pages=16,
        max_pages=24,
        include_assembly_guide=True,
    )
    files, spine, pages_count, instructions = generate_print_bundle("test_pdf_job", book, raw, req)
    assert pages_count % 4 == 0
    assert "fronts_pdf" in files
    assert "backs_pdf" in files
    assert "reader_pdf" in files
    assert "assembly_guide_pdf" in files
    for p in files.values():
        fp = Path(p)
        assert fp.exists() and fp.stat().st_size > 1500
    assert spine.outer_spine_width_mm >= 6.0
    assert len(instructions) >= 3
