"""Fetches and cleans public-domain text from Project Gutenberg for printing.

Includes an offline fallback excerpt generator so printing & testing always
succeed cleanly even without internet access.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import List, Tuple

import httpx

from backend.config import BOOKS_TEXT_DIR
from backend.models import BookRecord


def _strip_gutenberg_boilerplate(raw: str) -> str:
    start_markers = [
        r"\*\*\*\s*START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK.*?\*\*\*",
    ]
    end_markers = [
        r"\*\*\*\s*END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK.*?\*\*\*",
        r"End of (?:the )?Project Gutenberg",
    ]
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    for pat in start_markers:
        m = re.search(pat, text, flags=re.IGNORECASE | re.DOTALL)
        if m:
            text = text[m.end() :]
            break
    for pat in end_markers:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            text = text[: m.start()]
            break
    return text.strip()


def _build_fallback_text(book: BookRecord) -> str:
    """High-quality structured demo manuscript used only if offline."""
    chapters = []
    intro = (
        f"{book.description}\n\n"
        f"This OpenBookBinder demonstration edition of {book.title} by {book.author} "
        f"was prepared locally because the live Project Gutenberg text mirror could not be reached. "
        f"When online, OpenBookBinder downloads the complete public-domain UTF-8 manuscript automatically "
        f"and typesets every chapter with mirror margins, running headers, signature imposition, and "
        f"an exact 3D-printed cover & spine file."
    )
    chapters.append(f"CHAPTER I\n\n{intro}")
    sample_paras = [
        "Every great book deserves a life beyond glass screens. When ink meets crisp matte paper and snaps inside a custom multi-color 3D-printed hardcover shell, reading slows down into something tactile, durable, and worth sharing across generations.",
        "Fold each printed sheet neatly along the center crop ticks using a bone folder, ruler, or the back of a butter knife. Align the folded edges flush on the spine side so your text block stacks flat and square before gluing or sewing.",
        "Notice the mirror margins on alternating left and right pages: the inner gutter margin is intentionally wider than the outer margin so words never disappear into the crease once bound into signatures.",
        "For children's illustrated volumes, choose 32 lb or 45 lb matte paper so colors stay luminous with zero show-through. Pair with our Rounded Corner PLA Matte cover printed face-down on a smooth PEI plate for a joyful, wipe-clean heirloom book.",
        f"{book.back_blurb or book.description}",
    ]
    for i in range(2, 6):
        body = "\n\n".join(sample_paras[(i + j) % len(sample_paras)] for j in range(4))
        chapters.append(f"CHAPTER {['II', 'III', 'IV', 'V'][i - 2]}\n\n{body}")
    return "\n\n\n".join(chapters)


async def fetch_book_text(book: BookRecord, timeout: float = 12.0) -> Tuple[str, bool]:
    """Return (clean_text, is_sample_excerpt). Caches real downloads locally."""
    cache_file: Path = BOOKS_TEXT_DIR / f"{book.id}.txt"
    if cache_file.exists():
        txt = cache_file.read_text(encoding="utf-8", errors="ignore").strip()
        if len(txt) > 500:
            return txt, False

    urls = []
    if book.formats.txt:
        urls.append(book.formats.txt)
    if book.gutenberg_id:
        gid = book.gutenberg_id
        urls.append(f"https://www.gutenberg.org/cache/epub/{gid}/pg{gid}.txt")
        urls.append(f"https://www.gutenberg.org/ebooks/{gid}.txt.utf-8")

    headers = {"User-Agent": "OpenBookBinder/1.0 (https://openbookbinder.com)"}
    for url in urls:
        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=True, headers=headers) as client:
                resp = await client.get(url)
                if resp.status_code == 200 and len(resp.text) > 1500:
                    cleaned = _strip_gutenberg_boilerplate(resp.text)
                    if len(cleaned) > 800:
                        cache_file.write_text(cleaned, encoding="utf-8")
                        return cleaned, False
        except Exception:
            continue

    return _build_fallback_text(book), True


def parse_chapters_and_paragraphs(text: str, max_chars: int = 3_000_000) -> List[Tuple[str, List[str]]]:
    """Split cleaned text into [(chapter_heading, [paragraphs...]), ...]."""
    clipped = text[:max_chars] if max_chars else text
    blocks = re.split(r"\n{2,}", clipped)
    chapter_re = re.compile(
        r"^(?:CHAPTER|BOOK|PART|ACT|SCENE|STAVE|LETTER)\s+[IVXLCDM0-9]+[^\n]{0,60}$",
        re.IGNORECASE,
    )
    chapters: List[Tuple[str, List[str]]] = []
    current_heading = ""
    current_paras: List[str] = []

    for blk in blocks:
        clean = " ".join(line.strip() for line in blk.splitlines() if line.strip())
        if not clean:
            continue
        if len(clean) < 72 and chapter_re.match(clean):
            if current_paras or current_heading:
                chapters.append((current_heading, current_paras))
            current_heading = clean.upper()
            current_paras = []
        else:
            current_paras.append(clean)

    if current_paras or current_heading:
        chapters.append((current_heading, current_paras))

    if not chapters:
        chapters = [("", [clipped[:2000]])]
    return chapters
