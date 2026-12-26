"""Pydantic API models for OpenBookBinder (OBB)."""

from __future__ import annotations

from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class FormatLinks(BaseModel):
    epub: Optional[str] = None
    pdf: Optional[str] = None
    txt: Optional[str] = None
    html: Optional[str] = None
    audiobook_zip: Optional[str] = None
    audiobook_rss: Optional[str] = None
    gutenberg_url: Optional[str] = None
    openlibrary_url: Optional[str] = None


class AudioChapter(BaseModel):
    index: int
    title: str
    duration: str
    mp3_url: str


class PopularityBreakdown(BaseModel):
    total_score: float = Field(..., description="Composite OBB popularity score (0–100)")
    rank_tier: str = Field(..., description="e.g. Iconic, Trending, Beloved, Hidden Gem")
    downloads_score: float
    rating_signal_score: float
    audiobook_bonus: float
    illustrated_bonus: float
    editorial_bonus: float
    estimated_downloads: int
    openlibrary_want_to_read: int


class BookRecord(BaseModel):
    id: str
    gutenberg_id: Optional[int] = None
    title: str
    author: str
    year: Optional[int] = None
    audience: str = "adult"  # "adult" | "children" | "all_ages"
    genres: List[str] = Field(default_factory=list)
    description: str = ""
    language: str = "en"
    estimated_pages: int = 240
    has_illustrations: bool = False
    has_audiobook: bool = False
    audiobook_duration: Optional[str] = None
    cover_palette: List[str] = Field(default_factory=list)
    cover_motif: str = "arch"
    cover_url: Optional[str] = None
    back_blurb: str = ""
    formats: FormatLinks = Field(default_factory=FormatLinks)
    popularity: PopularityBreakdown
    source: str = "seed"  # "seed" | "gutendex" | "hybrid"
    audio_chapters: List[AudioChapter] = Field(default_factory=list)


class ShelfRow(BaseModel):
    id: str
    title: str
    subtitle: str
    books: List[BookRecord]


class SpineCalcRequest(BaseModel):
    page_count: int = Field(default=240, ge=8, le=1600)
    paper_id: str = "24lb_premium"
    trim_id: str = "pocket_a1mini"
    binding_mode: str = "signatures"  # "saddle_stitch" | "signatures"
    signature_pages: int = Field(default=16, ge=8, le=32)
    include_glue_allowance: bool = True
    clearance_mm: float = Field(default=0.6, ge=0.0, le=3.0)


class SpineCalcResponse(BaseModel):
    page_count: int
    sheets_total: int
    signature_count: int
    signature_pages: int
    paper_label: str
    leaf_thickness_mm: float
    raw_text_block_mm: float
    swell_allowance_mm: float
    glue_allowance_mm: float
    text_block_thickness_mm: float
    inner_spine_clearance_mm: float
    outer_spine_width_mm: float
    cover_height_mm: float
    cover_width_mm: float
    fits_a1_mini_parts: bool
    fits_a1_mini_spread: bool
    estimated_print_minutes_pages: int
    notes: List[str]


class PrintBookRequest(BaseModel):
    book_id: str
    trim_id: str = "pocket_a1mini"
    paper_id: str = "24lb_premium"
    imposition_mode: str = "signatures"  # "saddle_stitch" | "signatures" | "sequential"
    duplex_mode: str = "manual"  # "auto" | "manual"
    signature_pages: int = Field(default=16, ge=8, le=32)
    full_book: bool = True
    max_pages: int = Field(default=1600, ge=8, le=1600)
    font_size_pt: float = Field(default=9.5, ge=7.0, le=13.0)
    include_assembly_guide: bool = True
    include_bleed_marks: bool = True


class PrintBookResponse(BaseModel):
    job_id: str
    book_title: str
    files: Dict[str, str]  # key -> download URL
    spine: SpineCalcResponse
    pages_typeset: int
    is_sample_excerpt: bool
    duplex_instructions: List[str]


class Cover3DRequest(BaseModel):
    book_id: str
    trim_id: str = "pocket_a1mini"
    paper_id: str = "24lb_premium"
    page_count: int = Field(default=160, ge=8, le=1600)
    printer_id: str = "bambu_a1_mini"
    num_colors: int = Field(default=3, ge=2, le=8)
    cover_mode: str = "artwork_framed"  # "artwork_framed" | "artwork_fullbleed" | "geometric"
    palette_id: Optional[str] = None
    custom_palette: Optional[List[str]] = None
    art_style: str = "flush_inlay"  # "flush_inlay" (face-down smooth PEI — default!) | "raised_relief" (top-facing)
    hinge_type: str = "filament_pin"  # "filament_pin" | "living_flex" | "glue_flat"
    shell_thickness_mm: float = Field(default=2.4, ge=1.6, le=4.5)
    art_depth_mm: float = Field(default=0.64, ge=0.4, le=1.6)
    corner_radius_mm: float = Field(default=5.5, ge=0.0, le=12.0)
    edge_chamfer_mm: float = Field(default=0.55, ge=0.0, le=1.2)
    include_spine_text: bool = True
    include_text_block_lip: bool = True
    include_binding_hardware: bool = True
    auto_spine_from_book: bool = False
    auto_split_for_bed: bool = True
    split_clearance_mm: float = Field(default=0.20, ge=0.05, le=0.6)
    front_cover_data_url: Optional[str] = None
    back_cover_data_url: Optional[str] = None
    spine_title_override: Optional[str] = None


class Cover3DResponse(BaseModel):
    job_id: str
    book_title: str
    threemf_url: str
    bundle_zip_url: str
    preview_front_url: str
    preview_back_url: str
    preview_spine_url: str
    palette_hex: List[str]
    palette_names: List[str]
    dimensions: Dict[str, float]
    bed_check: Dict[str, object]
    split_info: Dict[str, object] = Field(default_factory=dict)
    binding_hardware: Dict[str, object] = Field(default_factory=dict)
    filament_hinge_pin_length_mm: float
    estimated_filament_g: float
    estimated_print_hours: float
    assembly_tips: List[str]
    mesh_stats: Dict[str, object]
