"""OpenBookBinder (OBB / openbookbinder.com) FastAPI backend."""

from __future__ import annotations

import threading
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image

from backend.catalog.art import (
    get_or_generate_cover,
    render_back_cover,
    render_exact_print_labels,
    render_front_cover,
    render_spine_strip,
)
from backend.catalog.artwork_fetcher import (
    _sort_palette_by_luminance,
    extract_best_print_palette,
    fetch_real_artwork_sync,
    get_bespoke_artwork,
    get_cached_raw_artwork,
)
from backend.catalog.cover_art_generator import (
    check_rate_limit,
    generate_and_persist_cover_for_book,
    is_auto_gen_configured,
)
from backend.catalog.cover_storage import (
    download_remote_cover_sync,
    get_remote_cover_sha,
    get_storage_branch,
    get_storage_repo,
    has_remote_cover,
    is_persistent_storage_configured,
    remote_cover_count,
    sync_remote_manifest,
)
from backend.catalog.popularity import compute_shelf_weights, score_and_sort_books
from backend.catalog.sources import CatalogStore, fetch_librivox_audiobook, search_gutendex
from backend.config import (
    BRAND_INFO,
    COVERS_DIR,
    EXPORTS_DIR,
    FILAMENT_PALETTES,
    FRONTEND_DIST,
    PAPER_PRESETS,
    PRINTER_PRESETS,
    TRIM_PRESETS,
)
from backend.cover_3d.geometry import build_complete_cover_assembly
from backend.cover_3d.quantizer import decode_data_url_image, extract_palette, quantize_to_palette
from backend.cover_3d.threemf_writer import write_multicolor_3mf, write_stl_bundle_zip
from backend.models import (
    BookRecord,
    Cover3DRequest,
    Cover3DResponse,
    PrintBookRequest,
    PrintBookResponse,
    ShelfRow,
    SpineCalcRequest,
    SpineCalcResponse,
)
from backend.print_engine.fetcher import fetch_book_text
from backend.print_engine.pdf_builder import _paginate_book_to_pages, generate_print_bundle
from backend.print_engine.spine import calculate_spine
from reportlab.lib.units import mm

_PAGE_COUNT_CACHE: Dict[tuple, Dict[str, object]] = {}

app = FastAPI(
    title="OpenBookBinder (OBB)",
    description="Netflix-style open-source book discovery with universal home-print PDF imposition and Bambu multi-color 3D-printable covers.",
    version="1.0.0",
)

app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

catalog = CatalogStore()


def _decorate_cover_url(book: BookRecord) -> BookRecord:
    """Append deterministic `?bg=<sha>` when a persisted remote cover exists so browsers refresh."""
    sha = get_remote_cover_sha(book.id)
    if not sha or not book.cover_url or f"bg={sha}" in book.cover_url:
        return book
    sep = "&" if "?" in book.cover_url else "?"
    return book.model_copy(update={"cover_url": f"{book.cover_url}{sep}bg={sha}"})


@app.on_event("startup")
def _warm_remote_cover_manifest() -> None:
    threading.Thread(target=sync_remote_manifest, daemon=True).start()


@app.get("/api/health")
def health() -> Dict[str, object]:
    return {
        "status": "ok",
        "brand": BRAND_INFO["name"],
        "domain": BRAND_INFO["domain"],
        "catalog_size": len(catalog.all_books()),
    }


@app.get("/api/config")
def get_config() -> Dict[str, object]:
    return {
        "brand": BRAND_INFO,
        "printers": list(PRINTER_PRESETS.values()),
        "papers": list(PAPER_PRESETS.values()),
        "trims": list(TRIM_PRESETS.values()),
        "filament_palettes": FILAMENT_PALETTES,
        "auto_cover_gen": is_auto_gen_configured(),
        "cover_persistence": is_persistent_storage_configured(),
        "cover_storage_backend": "github_branch",
        "cover_storage_target": f"{get_storage_repo()}@{get_storage_branch()}",
        "remote_covers_count": remote_cover_count(),
    }


@app.get("/api/books", response_model=List[BookRecord])
async def list_books(
    q: Optional[str] = Query(default=None, description="Search title, author, genre"),
    audience: Optional[str] = Query(default=None, description="all | adult | children | picture"),
    genre: Optional[str] = Query(default=None),
    limit: int = Query(default=120, ge=1, le=1200),
    offset: int = Query(default=0, ge=0),
    live_search: bool = Query(default=False, description="Also query Gutendex live when searching"),
) -> List[BookRecord]:
    if q and live_search:
        live = await search_gutendex(q)
        catalog.upsert_many(live)

    books = score_and_sort_books(catalog.all_books())
    if audience and audience != "all":
        if audience == "picture":
            books = [
                b for b in books
                if any("picture" in g.lower() for g in b.genres)
                or (b.audience == "children" and b.has_illustrations and b.estimated_pages <= 120)
            ]
        elif audience == "children":
            books = [b for b in books if b.audience in ("children", "all_ages")]
        else:
            books = [b for b in books if b.audience in ("adult", "all_ages")]
    if genre and genre != "all":
        gl = genre.lower()
        books = [b for b in books if any(gl in g.lower() for g in b.genres)]
    if q:
        ql = q.lower().strip()
        books = [
            b
            for b in books
            if ql in b.title.lower()
            or ql in b.author.lower()
            or any(ql in g.lower() for g in b.genres)
            or ql in b.description.lower()
        ]
    return [_decorate_cover_url(b) for b in books[offset : offset + limit]]


@app.get("/api/shelves")
def get_shelves() -> Dict[str, object]:
    """Return curated Netflix/Hulu-style home feed rows ranked by OBB popularity score."""
    all_sorted, children, audiobooks, quick_prints = compute_shelf_weights(catalog.all_books())
    picture_books = [
        b for b in all_sorted
        if any("picture" in g.lower() for g in b.genres)
        or (b.audience == "children" and b.has_illustrations and b.estimated_pages <= 110)
    ]
    scifi_mystery = [
        b for b in all_sorted if any(g in ("Sci-Fi", "Mystery", "Gothic", "Horror", "Adventure") for g in b.genres)
    ]
    philosophy = [
        b for b in all_sorted if any(g in ("Philosophy", "History", "Non-Fiction", "Strategy") for g in b.genres)
    ]
    verne_order = ("gb-164", "gb-103", "gb-83")
    verne_books = [b for bid in verne_order if (b := catalog.get(bid)) is not None]

    shelves = [
        ShelfRow(
            id="trending",
            title="Trending Now on OBB",
            subtitle=f"Top picks across {len(all_sorted):,} public-domain books ranked by the OBB popularity algorithm.",
            books=all_sorted[:16],
        ),
        ShelfRow(
            id="jules_verne",
            title="Jules Verne — Voyages Extraordinaires",
            subtitle="Bespoke 3-color collector editions of Verne's iconic science-fiction and adventure voyages.",
            books=verne_books,
        ),
        ShelfRow(
            id="picture_books",
            title="Picture Books & Bedtime Stories (Ages 2–8)",
            subtitle="Short, illustrated kids' favorites built for chunky Children's Square 32–45 lb matte printing.",
            books=picture_books[:18],
        ),
        ShelfRow(
            id="childrens",
            title="Children's & Family Classics",
            subtitle="Storybooks and chapter favorites for shared bedtime reading and wipe-clean 3D shells.",
            books=children[:16],
        ),
        ShelfRow(
            id="quick_prints",
            title="Quick Weekend Prints",
            subtitle="Under 220 pages — print, fold, glue, and snap inside a 3D cover in one afternoon.",
            books=quick_prints[:16],
        ),
        ShelfRow(
            id="adventure_scifi",
            title="Sci-Fi, Gothic & Adventure",
            subtitle="Dramatic high-contrast palettes that pop in multi-color PLA Matte & Silk.",
            books=scifi_mystery[:16],
        ),
        ShelfRow(
            id="philosophy",
            title="Philosophy, Strategy & Timeless Wisdom",
            subtitle="Pocket-sized heirloom bindings designed to live on your desk or nightstand.",
            books=philosophy[:16],
        ),
        ShelfRow(
            id="illustrated",
            title="Heirloom Classics with Audiobooks",
            subtitle="Listen free via LibriVox while your 3D cover prints.",
            books=audiobooks[:16],
        ),
    ]
    return {
        "hero": _decorate_cover_url(all_sorted[0]) if all_sorted else None,
        "shelves": [
            s.model_copy(update={"books": [_decorate_cover_url(b) for b in s.books]}).model_dump()
            for s in shelves
        ],
        "total_books": len(all_sorted),
    }


@app.get("/api/books/{book_id}", response_model=BookRecord)
def get_book(book_id: str) -> BookRecord:
    book = catalog.get(book_id)
    if not book:
        raise HTTPException(status_code=404, detail=f"Book '{book_id}' not found")
    return _decorate_cover_url(book)


@app.get("/api/books/{book_id}/audiobook")
async def get_book_audiobook(book_id: str) -> Dict[str, object]:
    """Fetch real LibriVox MP3 chapter stream links for a book (cached)."""
    book = catalog.get(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    info = await fetch_librivox_audiobook(book.title)
    if info.get("found"):
        catalog.attach_audio(book_id, info)
    return {
        "book_id": book_id,
        "title": book.title,
        "found": bool(info.get("found")),
        "duration": info.get("duration") or book.audiobook_duration,
        "zip_url": info.get("zip_url"),
        "rss_url": info.get("rss_url"),
        "librivox_url": info.get("librivox_url"),
        "chapters": info.get("chapters") or [],
    }


@app.get("/api/books/{book_id}/cover/{face}.png")
def get_cover_png(
    book_id: str,
    face: str = "front",
    mode: str = Query(default="artwork_framed"),
    colors: int = Query(default=3, ge=2, le=8),
    thumb: int = Query(default=0, ge=0, le=1),
) -> FileResponse:
    if face not in ("front", "back", "spine"):
        raise HTTPException(status_code=400, detail="face must be front, back, or spine")
    book = catalog.get(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    cache_hdr = {"Cache-Control": "public, max-age=86400, immutable"}
    if face == "front":
        import os

        # If a persisted cover exists on the GitHub asset branch but this container
        # restarted with an empty disk, pull it once before checking/rendering COVERS_DIR.
        if get_bespoke_artwork(book.id) is None and has_remote_cover(book.id):
            download_remote_cover_sync(book.id)

        full_target = COVERS_DIR / f"{book.id}_front_{mode}_{colors}.png"
        thumb_target = COVERS_DIR / f"{book.id}_front_{mode}_{colors}_t.webp"

        if thumb and thumb_target.exists() and thumb_target.stat().st_size > 200:
            return FileResponse(thumb_target, media_type="image/webp", headers=cache_hdr)
        if not thumb and full_target.exists() and full_target.stat().st_size > 500:
            return FileResponse(full_target, media_type="image/png", headers=cache_hdr)

        # Render ONCE atomically (zero duplicate renders, zero blocking remote fetches!)
        im = None
        if not full_target.exists() or full_target.stat().st_size <= 500:
            im = render_front_cover(book, cover_mode=mode, num_colors=colors)
            tmp_png = full_target.with_suffix(f".{uuid.uuid4().hex[:6]}.tmp")
            im.save(tmp_png, format="PNG")
            os.replace(tmp_png, full_target)
        if thumb:
            if not thumb_target.exists() or thumb_target.stat().st_size <= 200:
                src_im = im if im is not None else Image.open(full_target)
                tmp_webp = thumb_target.with_suffix(f".{uuid.uuid4().hex[:6]}.tmp")
                src_im.convert("RGB").resize((300, 437), Image.Resampling.LANCZOS).save(
                    tmp_webp, format="WEBP", quality=78, method=4
                )
                os.replace(tmp_webp, thumb_target)
                if im is None:
                    src_im.close()
            return FileResponse(thumb_target, media_type="image/webp", headers=cache_hdr)
        return FileResponse(full_target, media_type="image/png", headers=cache_hdr)
    path = get_or_generate_cover(book, face=face)
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "public, max-age=3600"})


@app.post("/api/books/{book_id}/generate_cover")
async def generate_book_cover_endpoint(book_id: str, request: Request) -> Dict[str, object]:
    """Generate a unique bespoke 3-color cover on click and save it permanently."""
    import time

    book = catalog.get(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    if get_bespoke_artwork(book.id) is not None:
        return {
            "status": "cached",
            "book_id": book.id,
            "has_bespoke_cover": True,
            "persisted": True,
            "cover_url": _decorate_cover_url(book).cover_url,
        }
    sync_remote_manifest()
    if has_remote_cover(book.id):
        pulled = download_remote_cover_sync(book.id)
        if pulled is not None:
            return {
                "status": "cached",
                "book_id": book.id,
                "has_bespoke_cover": True,
                "persisted": True,
                "cover_url": _decorate_cover_url(book).cover_url,
            }
    if not is_auto_gen_configured():
        return {
            "status": "needs_api_key",
            "book_id": book.id,
            "has_bespoke_cover": False,
            "persisted": False,
            "message": "Set GEMINI_API_KEY (free tier at https://aistudio.google.com/apikey) in Render env vars to enable automatic on-click unique covers.",
        }
    xff = request.headers.get("x-forwarded-for", "")
    client_ip = xff.split(",")[0].strip() if xff else (request.client.host if request.client else "unknown")
    if not check_rate_limit(client_ip, max_per_min=6):
        raise HTTPException(status_code=429, detail="Too many cover generations per minute — please wait a moment.")

    res = await generate_and_persist_cover_for_book(book)
    status = str(res["status"])
    detail = str(res["detail"])
    persisted = bool(res["persisted"])
    p_detail = str(res["persistence_detail"])
    if status == "generated":
        decorated = _decorate_cover_url(book).cover_url or f"/api/books/{book.id}/cover/front.png"
        if not get_remote_cover_sha(book.id):
            ts = int(time.time())
            sep = "&" if "?" in decorated else "?"
            decorated = f"{decorated}{sep}g={ts}"
        return {
            "status": "generated",
            "book_id": book.id,
            "has_bespoke_cover": True,
            "persisted": persisted,
            "persistence_message": None if persisted else p_detail,
            "cover_url": decorated,
        }
    return {
        "status": status,
        "book_id": book.id,
        "has_bespoke_cover": status == "cached",
        "persisted": persisted,
        "message": detail,
    }


@app.get("/api/books/{book_id}/page_estimate")
async def get_book_page_estimate(
    book_id: str,
    trim_id: str = Query(default="pocket_a1mini"),
    font_size_pt: float = Query(default=9.5, ge=7.0, le=13.0),
) -> Dict[str, object]:
    """Compute the exact typeset page count for a book at the given trim size.

    Caches results by (book_id, trim_id, font_size_pt) so switching trims or opening
    a book automatically syncs the exact spine thickness to the 3D cover generator!
    """
    book = catalog.get(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    trim = TRIM_PRESETS.get(trim_id) or TRIM_PRESETS["pocket_a1mini"]
    cache_key = (book_id, trim["id"], round(font_size_pt, 1))
    if cache_key in _PAGE_COUNT_CACHE:
        return _PAGE_COUNT_CACHE[cache_key]

    raw_text, is_sample = await fetch_book_text(book)
    if not is_sample and len(raw_text) > 1000:
        pages = _paginate_book_to_pages(
            book=book,
            raw_text=raw_text,
            page_w_pt=trim["page_w_mm"] * mm,
            page_h_pt=trim["page_h_mm"] * mm,
            font_size_pt=font_size_pt,
            max_pages=1600,
        )
        exact_pages = len(pages)
        res: Dict[str, object] = {
            "book_id": book_id,
            "trim_id": trim["id"],
            "page_count": exact_pages,
            "sheets_per_side": exact_pages // 4,
            "word_count": len(raw_text.split()),
            "is_exact": True,
        }
    else:
        # Offline fallback: scale catalog estimate using measured trim area density ratios
        area_ratios = {
            "pocket_a1mini": 1.65,
            "childrens_square": 1.35,
            "digest_letter": 0.78,
            "a5_classic": 0.74,
        }
        ratio = area_ratios.get(trim["id"], 1.0)
        est = max(16, int(round((book.estimated_pages * ratio) / 4.0) * 4))
        res = {
            "book_id": book_id,
            "trim_id": trim["id"],
            "page_count": est,
            "sheets_per_side": est // 4,
            "word_count": 0,
            "is_exact": False,
        }
    _PAGE_COUNT_CACHE[cache_key] = res
    return res


@app.post("/api/spine/calculate", response_model=SpineCalcResponse)
def spine_calculate(req: SpineCalcRequest) -> SpineCalcResponse:
    return calculate_spine(req)


@app.post("/api/print/generate", response_model=PrintBookResponse)
async def generate_print_pdfs(req: PrintBookRequest) -> PrintBookResponse:
    book = catalog.get(req.book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    raw_text, is_sample = await fetch_book_text(book)
    job_id = f"print_{uuid.uuid4().hex[:10]}"
    file_paths, spine, pages_count, instructions = generate_print_bundle(job_id, book, raw_text, req)

    urls = {k: f"/api/exports/{job_id}/{Path(v).name}" for k, v in file_paths.items()}
    return PrintBookResponse(
        job_id=job_id,
        book_title=book.title,
        files=urls,
        spine=spine,
        pages_typeset=pages_count,
        is_sample_excerpt=is_sample,
        duplex_instructions=instructions,
    )


@app.post("/api/cover3d/generate", response_model=Cover3DResponse)
async def generate_cover_3d(req: Cover3DRequest) -> Cover3DResponse:
    book = catalog.get(req.book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")

    printer = PRINTER_PRESETS.get(req.printer_id) or PRINTER_PRESETS["bambu_a1_mini"]
    effective_page_count = req.page_count
    if req.auto_spine_from_book:
        est = await get_book_page_estimate(req.book_id, trim_id=req.trim_id, font_size_pt=9.5)
        effective_page_count = int(est["page_count"])

    spine_info = calculate_spine(
        SpineCalcRequest(
            page_count=effective_page_count,
            paper_id=req.paper_id,
            trim_id=req.trim_id,
            binding_mode="signatures",
            signature_pages=16,
        )
    )

    # Resolve color palette (auto-picks highest-contrast 2–3 colors for woodcut/screenprint!)
    palette_names: List[str] = []
    if req.custom_palette and len(req.custom_palette) >= 2:
        palette_hex = [c.upper() for c in req.custom_palette[: req.num_colors]]
        palette_names = [f"Custom Slot {i+1}" for i in range(len(palette_hex))]
    elif req.palette_id and req.palette_id in FILAMENT_PALETTES:
        pal_objs = FILAMENT_PALETTES[req.palette_id]
        if req.num_colors in (2, 3):
            picked = extract_best_print_palette([p["hex"].upper() for p in pal_objs], req.num_colors)
            hex_to_name = {p["hex"].upper(): p["name"] for p in pal_objs}
            palette_hex = picked
            palette_names = [hex_to_name.get(h, f"AMS Slot {i+1}") for i, h in enumerate(picked)]
        else:
            palette_hex = [p["hex"].upper() for p in pal_objs[: req.num_colors]]
            palette_names = [p["name"] for p in pal_objs[: req.num_colors]]
    else:
        palette_hex = extract_best_print_palette(
            list(book.cover_palette or ["#18202C", "#F3EBDC", "#C89B3C", "#8A333B"]),
            req.num_colors,
        )
        palette_names = [f"AMS Slot {i+1}" for i in range(len(palette_hex))]

    # Load user-uploaded cover images only when provided (avoid throwing away 3 full PIL renders!)
    front_img: Optional[Image.Image] = decode_data_url_image(req.front_cover_data_url) if req.front_cover_data_url else None
    back_img: Optional[Image.Image] = decode_data_url_image(req.back_cover_data_url) if req.back_cover_data_url else None

    if front_img is None and req.cover_mode in ("artwork_framed", "artwork_fullbleed"):
        if get_bespoke_artwork(book.id) is None and get_cached_raw_artwork(book.id) is None:
            fetch_real_artwork_sync(book)

    # If user uploaded custom art and requested > palette length, auto-extract dominant colors
    if req.front_cover_data_url and not req.palette_id and not req.custom_palette:
        tmp_imgs = [im for im in (front_img, back_img) if im is not None]
        if tmp_imgs:
            palette_hex = extract_palette(tmp_imgs, num_colors=req.num_colors)
            palette_names = [f"Extracted Slot {i+1}" for i in range(len(palette_hex))]
    else:
        while len(palette_hex) < req.num_colors and req.num_colors <= 8:
            palette_hex.append(["#D8D2C5", "#6B7280", "#C89B3C", "#4A7A58"][len(palette_hex) % 4])
            palette_names.append(f"AMS Slot {len(palette_hex)}")

    # Sort palette darkest -> lightest so Slot 1=dark bg, Slot 2=accent, Slot N=pure cream ink
    # (prevents mismatched slot colors across Front / Spine / Back!)
    if not req.front_cover_data_url:
        name_map = {h.upper(): n for h, n in zip(palette_hex, palette_names)}
        palette_hex = _sort_palette_by_luminance(palette_hex)
        palette_names = [name_map.get(h.upper(), f"AMS Slot {i+1}") for i, h in enumerate(palette_hex)]

    # High-definition vector tracing (960 px framed for crisp small lettering; 680 px full-bleed
    # keeps intricate edge-to-edge illustrations fast & safely inside Render's 512 MB RAM ceiling!)
    grid_w = 680 if req.cover_mode == "artwork_fullbleed" else 960
    grid_h = max(720, int(round(grid_w * (spine_info.cover_height_mm / max(10.0, spine_info.cover_width_mm)))))
    spine_grid_w = max(160, min(320, int(round(spine_info.outer_spine_width_mm * 9.0))))

    # Flip X on flush_inlay because it prints face-DOWN on the build plate!
    flip_face_down = req.art_style == "flush_inlay"

    if front_img is None or not req.front_cover_data_url:
        front_labels, front_prev = render_exact_print_labels(
            book, "front", palette_hex, (grid_w, grid_h),
            cover_mode=req.cover_mode, num_colors=req.num_colors, flip_x=flip_face_down,
        )
    else:
        front_labels, front_prev = quantize_to_palette(front_img, palette_hex, grid_w, grid_h, flip_x=flip_face_down)

    if back_img is None or not req.back_cover_data_url:
        back_labels, back_prev = render_exact_print_labels(
            book, "back", palette_hex, (grid_w, grid_h),
            cover_mode=req.cover_mode, num_colors=req.num_colors, flip_x=flip_face_down,
        )
    else:
        back_labels, back_prev = quantize_to_palette(back_img, palette_hex, grid_w, grid_h, flip_x=flip_face_down)

    if req.include_spine_text:
        flip_spine_x = bool(
            flip_face_down or (req.include_binding_hardware and spine_info.outer_spine_width_mm >= 8.5)
        )
        spine_labels, spine_prev = render_exact_print_labels(
            book, "spine", palette_hex, (spine_grid_w, grid_h),
            cover_mode=req.cover_mode, num_colors=req.num_colors,
            title_override=req.spine_title_override, flip_x=flip_spine_x,
        )
    else:
        import numpy as np
        spine_labels = np.zeros((grid_h, spine_grid_w), dtype=np.uint8)
        spine_prev = Image.new("RGB", (spine_grid_w, grid_h), palette_hex[0])

    trim_cfg = TRIM_PRESETS.get(req.trim_id) or TRIM_PRESETS["pocket_a1mini"]
    assembly = build_complete_cover_assembly(
        front_labels=front_labels,
        back_labels=back_labels,
        spine_labels=spine_labels,
        cover_w_mm=spine_info.cover_width_mm,
        cover_h_mm=spine_info.cover_height_mm,
        spine_w_mm=spine_info.outer_spine_width_mm,
        shell_t=req.shell_thickness_mm,
        art_depth_mm=req.art_depth_mm,
        art_style=req.art_style,
        hinge_type=req.hinge_type,
        include_text_block_lip=req.include_text_block_lip,
        include_binding_hardware=req.include_binding_hardware,
        page_h_mm=trim_cfg["page_h_mm"],
        text_block_mm=spine_info.text_block_thickness_mm,
        signature_count=spine_info.signature_count,
        bg_slot=0,
        bed_x_mm=printer["bed_x_mm"],
        bed_y_mm=printer["bed_y_mm"],
        auto_split_for_bed=req.auto_split_for_bed,
        split_clearance_mm=req.split_clearance_mm,
        corner_radius_mm=req.corner_radius_mm,
        edge_chamfer_mm=req.edge_chamfer_mm,
    )

    del front_labels, back_labels, spine_labels, front_img, back_img
    import gc

    job_id = f"cover_{uuid.uuid4().hex[:10]}"
    job_dir = EXPORTS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    safe_slug = "".join(ch if ch.isalnum() else "_" for ch in book.title)[:28].strip("_")

    prev_front = job_dir / "preview_front.png"
    prev_back = job_dir / "preview_back.png"
    prev_spine = job_dir / "preview_spine.png"
    front_prev.resize((360, int(360 * grid_h / grid_w)), Image.Resampling.NEAREST).save(prev_front)
    back_prev.resize((360, int(360 * grid_h / grid_w)), Image.Resampling.NEAREST).save(prev_back)
    spine_prev.resize((120, int(360 * grid_h / grid_w)), Image.Resampling.NEAREST).save(prev_spine)

    threemf_path = job_dir / f"OBB_{safe_slug}_{printer['id']}.3mf"
    write_multicolor_3mf(
        out_path=threemf_path,
        parts=assembly["parts"],
        palette_hex=palette_hex,
        palette_names=palette_names,
        title=book.title,
        cover_w_mm=spine_info.cover_width_mm,
        spine_w_mm=spine_info.outer_spine_width_mm,
        bed_x_mm=printer["bed_x_mm"],
        fits_single_plate=bool(assembly["bed_check"]["fits_single_plate"]),
    )

    readme = (
        f"OpenBookBinder (openbookbinder.com) — 3D Print Sheet\n"
        f"Book: {book.title} by {book.author}\n"
        f"Target Printer: {printer['name']} ({printer['bed_x_mm']}×{printer['bed_y_mm']} mm)\n"
        f"Cover Dimensions: {assembly['dimensions']['cover_w_mm']} × {assembly['dimensions']['cover_h_mm']} mm\n"
        f"Spine Outer Width: {assembly['dimensions']['spine_w_mm']} mm (fits {spine_info.text_block_thickness_mm:.2f} mm text block)\n"
        f"Art Mode: {req.art_style} | Hinge: {req.hinge_type}\n"
        f"Filament Slots ({len(palette_hex)} colors):\n"
        + "\n".join(f"  Slot {i+1}: {palette_names[i]} ({palette_hex[i]})" for i in range(len(palette_hex)))
        + f"\n\nRecommended Slicer Settings:\n"
        f"- Layer Height: 0.16 mm (0.20 mm first layer)\n"
        f"- Wall Loops: 3 | Infill: 20% Gyroid | Supports: NONE\n"
        f"- {'Hinge Pins: Cut 2 straight pieces of 1.75 mm filament to ' + str(assembly['filament_pin_len_mm']) + ' mm (enlarged Ø2.70 mm easy-slide CAD bore).' if req.hinge_type == 'filament_pin' else 'Attach spine & boards using cloth/PVA/TPU hinge.'}\n"
        + (
            f"- No-Glue Binding Hardware: {assembly['binding_hardware']['row_count']} signature row(s) × "
            f"{assembly['binding_hardware']['hole_count']} holes ({assembly['binding_hardware']['total_holes']} total, "
            f"Ø{assembly['binding_hardware']['hole_diameter_mm']} mm carrier / Ø{assembly['binding_hardware']['jig_hole_diameter_mm']} mm V-cradle center-fold jig). "
            f"Sort printed sheets by their faint 'SIG X/Y' margin tag into small folded pamphlets, open each like a V inside OBB_paper_drill_jig "
            f"(on scrap cardboard), punch/drill straight down the center fold crease (0.0 mm offset for 180° lie-flat pages!), "
            f"sew onto OBB_inner_spine_carrier's parallel rows, then slide into OBB_spine's 45° clip rails!\n"
            if assembly["binding_hardware"].get("enabled")
            else ""
        )
    )

    bundle_zip = job_dir / f"OBB_{safe_slug}_Bundle.zip"
    write_stl_bundle_zip(
        out_zip=bundle_zip,
        parts=assembly["parts"],
        palette_hex=palette_hex,
        palette_names=palette_names,
        preview_paths={"front": prev_front, "back": prev_back, "spine": prev_spine},
        threemf_path=threemf_path,
        readme_text=readme,
    )
    assembly["parts"].clear()
    gc.collect()
    try:
        import ctypes

        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:
        pass

    tips = [
        f"Load these {len(palette_hex)} filaments into your AMS / AMS Lite / MMU slots in order: " + ", ".join(palette_names) + ".",
        "Flush Face-Down Inlay prints artwork directly on your PEI build plate for a silky, factory-printed look!"
        if req.art_style == "flush_inlay"
        else "Raised Relief mode extrudes tactile multi-layer color artwork upward — zero mirroring needed!",
    ]
    if assembly["split_info"]["is_split"]:
        tips.append(
            f"Auto-Split Dovetail Joinery: Slide each Bottom half's hidden dovetail tabs into its matching Top half ({assembly['split_info']['dovetail_clearance_mm']:.2f} mm clearance) + 1 tiny drop of CA glue. Zero cut hinge knuckles!"
        )
    tips.append(
        f"Hinge Assembly: Push 2 straight lengths of 1.75 mm filament ({assembly['filament_pin_len_mm']:.0f} mm each) through the enlarged Ø2.70 mm easy-slide knuckles and snip flush."
        if req.hinge_type == "filament_pin"
        else "Flex / Glue Spine: Press your glued text block into the inner spine cradle and weight flat for 1 hour."
    )
    if assembly["binding_hardware"].get("enabled"):
        hw = assembly["binding_hardware"]
        tips.append(
            f"No-Glue Multi-Row Sewn Binding Included ({hw['row_count']} signature rows × {hw['hole_count']} holes = {hw['total_holes']} total): "
            f"1) Sort your printed sheets by their faint 'SIG X/Y' bottom-margin tag into neat folded pamphlets. "
            f"2) Open each pamphlet like a V inside the 90° V-cradle OBB_paper_drill_jig (on scrap cardboard) and punch/drill straight down the EXACT center fold crease (Ø{hw['jig_hole_diameter_mm']} mm holes, 180° lie-flat!). "
            f"3) Sew each pamphlet onto OBB_inner_spine_carrier's parallel rows (Ø{hw['hole_diameter_mm']} mm bores; knots hide flush in per-row underside grooves), slide it down OBB_spine's 45° clip rails until the dual top snap-latch tabs CLICK into the lock pockets (pinch lightly to release/swap)!"
        )
    tips.append(str(assembly["bed_check"]["status"]))

    return Cover3DResponse(
        job_id=job_id,
        book_title=book.title,
        threemf_url=f"/api/exports/{job_id}/{threemf_path.name}",
        bundle_zip_url=f"/api/exports/{job_id}/{bundle_zip.name}",
        preview_front_url=f"/api/exports/{job_id}/{prev_front.name}",
        preview_back_url=f"/api/exports/{job_id}/{prev_back.name}",
        preview_spine_url=f"/api/exports/{job_id}/{prev_spine.name}",
        palette_hex=palette_hex,
        palette_names=palette_names,
        dimensions=assembly["dimensions"],
        bed_check=assembly["bed_check"],
        split_info=assembly["split_info"],
        binding_hardware=assembly["binding_hardware"],
        filament_hinge_pin_length_mm=float(assembly["filament_pin_len_mm"]),
        estimated_filament_g=float(assembly["estimated_filament_g"]),
        estimated_print_hours=float(assembly["estimated_print_hours"]),
        assembly_tips=tips,
        mesh_stats=assembly["mesh_stats"],
    )


@app.get("/api/exports/{job_id}/{filename}")
def download_export(job_id: str, filename: str) -> FileResponse:
    # Prevent path traversal strictly
    safe_job = Path(job_id).name
    safe_file = Path(filename).name
    target = (EXPORTS_DIR / safe_job / safe_file).resolve()
    if not str(target).startswith(str(EXPORTS_DIR.resolve())) or not target.exists():
        raise HTTPException(status_code=404, detail="Export file not found")
    return FileResponse(target, filename=safe_file)


# Serve built React frontend in production / 1-click launch mode
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        candidate = (FRONTEND_DIST / full_path).resolve()
        if full_path and candidate.is_file() and str(candidate).startswith(str(FRONTEND_DIST.resolve())):
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")
else:
    @app.get("/")
    def root_info():
        return JSONResponse(
            {
                "name": "OpenBookBinder (OBB)",
                "domain": "openbookbinder.com",
                "message": "Backend running! Build frontend (`npm run build` in frontend/) or run Vite dev server.",
                "docs": "/docs",
            }
        )
