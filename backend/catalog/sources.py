"""Live public-domain integrations: Gutendex (Project Gutenberg), LibriVox & Open Library.

Designed to be resilient:
- Uses local JSON disk cache so repeated loads are instant.
- Gracefully degrades to curated seed catalog when offline or rate-limited.
- Merges live search results and real LibriVox audiobook chapter streams!
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional

import httpx

from backend.catalog.popularity import compute_popularity
from backend.catalog.seed_books import get_seed_books
from backend.config import CACHE_DIR
from backend.models import AudioChapter, BookRecord, FormatLinks

GUTENDEX_BASE = "https://gutendex.com/books"
LIBRIVOX_BASE = "https://librivox.org/api/feed/audiobooks"
OPENLIBRARY_SEARCH = "https://openlibrary.org/search.json"

_PALETTES = [
    ["#182438", "#F4EAD5", "#C9434F", "#E3A73C"],
    ["#1F352E", "#F5ECDA", "#C99A3B", "#8D343E"],
    ["#141A26", "#EFE7D6", "#D9A13B", "#4B86A8"],
    ["#291B29", "#F3EADF", "#B58E43", "#704252"],
    ["#1E2E2B", "#F6EFE0", "#C8734A", "#6B98A8"],
]
_MOTIFS = ["arch", "compass", "deco", "moon", "botanical", "diamond", "wave", "keyhole", "leaf"]


def _cache_path(key: str) -> Path:
    safe = re.sub(r"[^a-zA-Z0-9_-]", "_", key)[:80]
    return CACHE_DIR / f"{safe}.json"


def _read_cache(key: str) -> Optional[dict]:
    p = _cache_path(key)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None


def _write_cache(key: str, data: dict) -> None:
    try:
        _cache_path(key).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _infer_audience(subjects: List[str], bookshelves: List[str]) -> str:
    joined = " ".join(subjects + bookshelves).lower()
    if any(k in joined for k in ("children", "juvenile", "fairy", "nursery", "picture book")):
        return "children"
    return "adult"


def _gutendex_to_book(item: dict) -> BookRecord:
    gid = int(item["id"])
    title = item.get("title", f"Book {gid}").split(";")[0].split(":")[0].strip()
    authors = item.get("authors") or []
    author_name = authors[0].get("name", "Unknown") if authors else "Unknown"
    if "," in author_name:
        parts = [p.strip() for p in author_name.split(",", 1)]
        author_name = f"{parts[1]} {parts[0]}"

    subjects = item.get("subjects") or []
    bookshelves = item.get("bookshelves") or []
    audience = _infer_audience(subjects, bookshelves)
    has_ill = any("illustrated" in s.lower() or "picture" in s.lower() for s in subjects + bookshelves)
    downloads = int(item.get("download_count") or 500)
    fmts = item.get("formats") or {}

    genres = []
    for raw in subjects[:4]:
        g = raw.split("--")[0].strip()
        if g and len(g) < 22 and g not in genres:
            genres.append(g)
    if audience == "children" and "Children's" not in genres:
        genres.insert(0, "Children's")
    if not genres:
        genres = ["Classic"]

    birth = authors[0].get("birth_year") if authors else None
    year_est = (birth + 32) if isinstance(birth, int) else 1900

    pop = compute_popularity(
        estimated_downloads=downloads,
        openlibrary_want_to_read=max(100, int(downloads * 0.72)),
        has_audiobook=False,
        has_illustrations=has_ill,
        editorial_weight=0.62,
    )

    cover_img = fmts.get("image/jpeg")
    return BookRecord(
        id=f"gb-{gid}",
        gutenberg_id=gid,
        title=title,
        author=author_name,
        year=year_est,
        audience=audience,
        genres=genres[:4],
        description=f"Public-domain edition of {title} by {author_name}, streamed live from Project Gutenberg and ready for print-to-paper formatting and 3D multi-color hardcover binding.",
        back_blurb=f"A classic {genres[0].lower()} work by {author_name}. Format for any home printer and bind inside a custom 3D-printed OpenBookBinder cover.",
        estimated_pages=220,
        has_illustrations=has_ill,
        has_audiobook=False,
        cover_palette=_PALETTES[gid % len(_PALETTES)],
        cover_motif=_MOTIFS[gid % len(_MOTIFS)],
        cover_url=cover_img or f"/api/books/gb-{gid}/cover/front.png",
        formats=FormatLinks(
            epub=fmts.get("application/epub+zip") or f"https://www.gutenberg.org/ebooks/{gid}.epub.images",
            txt=fmts.get("text/plain; charset=utf-8") or fmts.get("text/plain") or f"https://www.gutenberg.org/ebooks/{gid}.txt.utf-8",
            html=fmts.get("text/html") or f"https://www.gutenberg.org/ebooks/{gid}.html.images",
            gutenberg_url=f"https://www.gutenberg.org/ebooks/{gid}",
        ),
        popularity=pop,
        source="gutendex",
    )


async def search_gutendex(query: str, timeout: float = 8.0) -> List[BookRecord]:
    """Query Gutendex live for public-domain books beyond the seed catalog."""
    q = query.strip()
    if not q:
        return []
    ck = f"gutendex_{q.lower()}"
    cached = _read_cache(ck)
    if cached and "results" in cached:
        return [_gutendex_to_book(r) for r in cached["results"][:16]]
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            resp = await client.get(GUTENDEX_BASE, params={"search": q, "languages": "en"})
            resp.raise_for_status()
            data = resp.json()
            _write_cache(ck, data)
            return [_gutendex_to_book(r) for r in (data.get("results") or [])[:16]]
    except Exception:
        return []


async def fetch_librivox_audiobook(title: str, timeout: float = 8.0) -> Dict:
    """Look up real LibriVox audiobook metadata + MP3 chapter streams for a book."""
    ck = f"librivox_{title.lower()}"
    cached = _read_cache(ck)
    if cached is not None:
        return cached

    result = {"found": False, "duration": None, "zip_url": None, "rss_url": None, "chapters": []}
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            resp = await client.get(
                LIBRIVOX_BASE,
                params={"title": title, "format": "json", "extended": 1},
            )
            resp.raise_for_status()
            data = resp.json()
            books = data.get("books") or []
            if books:
                match = books[0]
                chapters: List[dict] = []
                for idx, sec in enumerate(match.get("sections") or []):
                    mp3 = sec.get("listen_url")
                    if mp3:
                        chapters.append(
                            {
                                "index": idx + 1,
                                "title": sec.get("title") or f"Chapter {idx + 1}",
                                "duration": sec.get("playtime") or "",
                                "mp3_url": mp3,
                            }
                        )
                result = {
                    "found": True,
                    "duration": match.get("totaltime"),
                    "zip_url": match.get("url_zip_file"),
                    "rss_url": match.get("url_rss"),
                    "librivox_url": match.get("url_librivox"),
                    "chapters": chapters[:40],
                }
        _write_cache(ck, result)
    except Exception:
        pass
    return result


class CatalogStore:
    """In-memory + persistent catalog uniting curated iconic-quote seeds,
    the bulk-harvested 1,000+ book Gutendex snapshot (`data/catalog_1000.json`),
    and live search results."""

    def __init__(self) -> None:
        self._books: Dict[str, BookRecord] = {b.id: b for b in get_seed_books()}
        snap = CACHE_DIR.parent / "catalog_1000.json"
        if snap.exists():
            try:
                raw_list = json.loads(snap.read_text(encoding="utf-8"))
                for item in raw_list:
                    bid = item.get("id")
                    if bid and bid not in self._books:
                        self._books[bid] = BookRecord(**item)
            except Exception:
                pass

    def all_books(self) -> List[BookRecord]:
        return list(self._books.values())

    def get(self, book_id: str) -> Optional[BookRecord]:
        return self._books.get(book_id)

    def upsert_many(self, books: List[BookRecord]) -> None:
        for b in books:
            if b.id not in self._books:
                self._books[b.id] = b

    def attach_audio(self, book_id: str, audio_info: dict) -> Optional[BookRecord]:
        book = self._books.get(book_id)
        if not book or not audio_info.get("found"):
            return book
        book.has_audiobook = True
        if audio_info.get("duration"):
            book.audiobook_duration = audio_info["duration"]
        if audio_info.get("zip_url"):
            book.formats.audiobook_zip = audio_info["zip_url"]
        if audio_info.get("rss_url"):
            book.formats.audiobook_rss = audio_info["rss_url"]
        if audio_info.get("chapters"):
            book.audio_chapters = [AudioChapter(**c) for c in audio_info["chapters"]]
        return book
