"""Build a real 1,000+ public-domain book catalog (`data/catalog_1000.json`)
directly from Project Gutenberg's official `pg_catalog.csv` feed (fast, zero rate limits!).

Prioritizes:
1. Curated 34 seed classics & children's picture books (with verified iconic quotes).
2. Real illustrated children's & picture books from Gutenberg bookshelves/subjects.
3. Top popular English Text books across Fiction, Sci-Fi, Mystery, Philosophy, History, Poetry.
"""

from __future__ import annotations

import csv
import io
import json
import sys
from pathlib import Path
from typing import List

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.catalog.popularity import compute_popularity
from backend.catalog.seed_books import get_seed_books
from backend.models import BookRecord, FormatLinks

OUT_PATH = ROOT / "data" / "catalog_1000.json"
FEED_URL = "https://www.gutenberg.org/cache/epub/feeds/pg_catalog.csv"

_PALETTES = [
    ["#182438", "#F4EAD5", "#C9434F", "#E3A73C"],
    ["#1F352E", "#F5ECDA", "#C99A3B", "#8D343E"],
    ["#141A26", "#EFE7D6", "#D9A13B", "#4B86A8"],
    ["#291B29", "#F3EADF", "#B58E43", "#704252"],
    ["#1E2E2B", "#F6EFE0", "#C8734A", "#6B98A8"],
    ["#13283B", "#F2E4C8", "#D9A73E", "#4B86A8"],
]
_MOTIFS = ["arch", "compass", "deco", "moon", "botanical", "diamond", "wave", "keyhole", "leaf"]


def _clean_author(raw: str) -> str:
    if not raw:
        return "Various Authors"
    first = raw.split(";")[0].strip()
    # Remove lifespan suffixes like ", 1812-1870"
    import re
    first = re.sub(r",\s*\d{3,4}[^,;]*$", "", first).strip()
    if "," in first:
        parts = [p.strip() for p in first.split(",", 1)]
        if parts[1]:
            return f"{parts[1]} {parts[0]}"
    return first or "Unknown"


def harvest_from_pg_catalog(target_total: int = 1050) -> None:
    print(f"Downloading official Project Gutenberg catalog feed: {FEED_URL}", flush=True)
    headers = {"User-Agent": "OpenBookBinder/1.0 (https://openbookbinder.com)"}
    with httpx.Client(timeout=45.0, follow_redirects=True, headers=headers) as client:
        r = client.get(FEED_URL)
        r.raise_for_status()
        csv_text = r.text
    print(f"Downloaded {len(csv_text):,} bytes!", flush=True)

    seen = {b.id: b.model_dump() for b in get_seed_books()}
    picture_candidates: List[dict] = []
    children_candidates: List[dict] = []
    general_candidates: List[dict] = []

    reader = csv.DictReader(io.StringIO(csv_text))
    for row in reader:
        if row.get("Type") != "Text":
            continue
        if (row.get("Language") or "").strip() != "en":
            continue
        raw_id = (row.get("Text#") or "").strip()
        if not raw_id.isdigit():
            continue
        gid = int(raw_id)
        bid = f"gb-{gid}"
        if bid in seen:
            continue
        title = (row.get("Title") or "").splitlines()[0].split(";")[0].strip()
        if not title or len(title) < 2 or len(title) > 95:
            continue
        # Skip noisy encyclopedia/index/dictionary volumes
        tl = title.lower()
        if any(skip in tl for skip in ("index of", "encyclopaedia", "dictionary of", "punch, or the london", "notes and queries", "harper's", "atlantic monthly")):
            continue

        subj = (row.get("Subjects") or "").strip()
        shelves = (row.get("Bookshelves") or "").strip()
        joined = f"{subj} {shelves}".lower()
        author = _clean_author(row.get("Authors") or "")
        issued = (row.get("Issued") or "")[:4]
        year_val = int(issued) if issued.isdigit() else 1900

        is_picture = any(k in joined for k in ("picture book", "nursery rhyme", "stories in rhyme", "beatrix potter", "caldecott", "kate greenaway", "board book", "alphabet"))
        is_child = is_picture or any(k in joined for k in ("children", "juvenile", "fairy tale", "fables"))
        is_ill = is_picture or ("illustr" in joined)

        genres = []
        if is_picture:
            genres.append("Picture Book")
        if is_child:
            genres.append("Children's")
        if is_ill:
            genres.append("Illustrated")
        for g_kw, g_lbl in (
            ("science fiction", "Sci-Fi"),
            ("mystery", "Mystery"),
            ("detective", "Mystery"),
            ("horror", "Horror"),
            ("gothic", "Gothic"),
            ("fantasy", "Fantasy"),
            ("adventure", "Adventure"),
            ("romance", "Romance"),
            ("philosophy", "Philosophy"),
            ("history", "History"),
            ("poetry", "Poetry"),
            ("drama", "Drama"),
            ("animals", "Animals"),
            ("humor", "Humor"),
        ):
            if g_kw in joined and g_lbl not in genres:
                genres.append(g_lbl)
        if not genres:
            genres = ["Classic"]

        # Deterministic proxy download score emphasizing classic low Gutenberg IDs + curated shelves
        dl_proxy = max(600, int(65000 / (1.0 + (gid / 1800.0))))
        if is_picture:
            dl_proxy = int(dl_proxy * 1.4)
        wtr_proxy = max(250, int(dl_proxy * 0.78))

        pop = compute_popularity(
            estimated_downloads=dl_proxy,
            openlibrary_want_to_read=wtr_proxy,
            has_audiobook=(gid < 2500),
            has_illustrations=is_ill,
            editorial_weight=0.72 if is_picture else (0.64 if is_child else 0.56),
        )

        # Clean estimated page count heuristic (picture books shorter!)
        est_pages = 48 if is_picture else (128 if is_child else 224)

        rec = BookRecord(
            id=bid,
            gutenberg_id=gid,
            title=title,
            author=author,
            year=year_val,
            audience="children" if is_child else "adult",
            genres=genres[:4],
            description=f"Public-domain edition of {title} by {author} from Project Gutenberg, ready for print-to-paper formatting and 3D multi-color hardcover binding.",
            back_blurb=f"{title} — {author}.",
            estimated_pages=est_pages,
            has_illustrations=is_ill,
            has_audiobook=(gid < 2500),
            cover_palette=_PALETTES[gid % len(_PALETTES)],
            cover_motif=_MOTIFS[gid % len(_MOTIFS)],
            cover_url=f"/api/books/{bid}/cover/front.png?v=6&mode=artwork_framed&colors=3",
            formats=FormatLinks(
                epub=f"https://www.gutenberg.org/ebooks/{gid}.epub.images",
                txt=f"https://www.gutenberg.org/ebooks/{gid}.txt.utf-8",
                html=f"https://www.gutenberg.org/ebooks/{gid}.html.images",
                gutenberg_url=f"https://www.gutenberg.org/ebooks/{gid}",
            ),
            popularity=pop,
            source="gutendex",
        ).model_dump()

        if is_picture:
            picture_candidates.append(rec)
        elif is_child:
            children_candidates.append(rec)
        elif gid <= 12000:
            general_candidates.append(rec)

    # Sort each bucket by lowest Gutenberg ID (most iconic / earliest digitized classics!)
    picture_candidates.sort(key=lambda x: x["gutenberg_id"])
    children_candidates.sort(key=lambda x: x["gutenberg_id"])
    general_candidates.sort(key=lambda x: x["gutenberg_id"])

    print(f"Found candidates -> picture: {len(picture_candidates)}, children: {len(children_candidates)}, general: {len(general_candidates)}", flush=True)

    # Add up to 120 real Picture Books, 220 Children's Illustrated, rest Classic/General until >= 1,050!
    for bucket, cap in ((picture_candidates, 120), (children_candidates, 220), (general_candidates, 1000)):
        for rec in bucket[:cap]:
            if len(seen) >= target_total:
                break
            if rec["id"] not in seen:
                seen[rec["id"]] = rec

    out_items = list(seen.values())
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(out_items, ensure_ascii=False), encoding="utf-8")
    print(f"DONE: Saved {len(out_items)} public-domain books -> {OUT_PATH} ({OUT_PATH.stat().st_size:,} bytes)", flush=True)


if __name__ == "__main__":
    harvest_from_pg_catalog(target_total=1050)
