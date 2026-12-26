"""Automated on-click & batch 3-color bespoke cover art generator (Gemini API).

Uses the documented Google AI Studio / Gemini REST endpoint (`GEMINI_API_KEY`) —
supports free-tier or pay-as-you-go keys from https://aistudio.google.com/apikey.
- Never scrapes consumer logins/cookies.
- Per-book thread lock guarantees each book is generated **at most once**.
- Simple per-IP sliding-window rate limiter prevents abuse on public deploys.
- Auto-trims thin uniform outer cream margins so art sits edge-to-edge in the mat frame.
- Deletes stale cached cover PNGs/WebPs for that book so the new cover displays right away.
"""

from __future__ import annotations

import base64
import io
import os
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Dict, Tuple

import httpx
import numpy as np
from PIL import Image

from backend.catalog.artwork_fetcher import (
    BESPOKE_ART_DIR,
    _sort_palette_by_luminance,
    extract_best_print_palette,
    get_bespoke_artwork,
)
from backend.catalog.cover_storage import (
    download_remote_cover_sync,
    has_remote_cover,
    sync_remote_manifest,
    upload_bespoke_cover,
)
from backend.config import COVERS_DIR
from backend.models import BookRecord

_BOOK_LOCKS: Dict[str, threading.Lock] = {}
_LOCK_GUARD = threading.Lock()
_IP_HITS: Dict[str, deque] = defaultdict(deque)
_RATE_LOCK = threading.Lock()


def is_auto_gen_configured() -> bool:
    return bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))


def _get_api_key() -> str:
    return (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()


def _get_model() -> str:
    return (os.getenv("GEMINI_IMAGE_MODEL") or "gemini-nano-banana-3").strip()


def _book_lock(book_id: str) -> threading.Lock:
    with _LOCK_GUARD:
        if book_id not in _BOOK_LOCKS:
            _BOOK_LOCKS[book_id] = threading.Lock()
        return _BOOK_LOCKS[book_id]


def check_rate_limit(client_ip: str, max_per_min: int = 6) -> bool:
    now = time.time()
    with _RATE_LOCK:
        dq = _IP_HITS[client_ip or "local"]
        while dq and now - dq[0] > 60.0:
            dq.popleft()
        if len(dq) >= max_per_min:
            return False
        dq.append(now)
        return True


def build_cover_prompt(book: BookRecord) -> str:
    """Build a crisp flat 3-color linocut prompt matched to the book's exact AMS palette."""
    pal = extract_best_print_palette(
        list(book.cover_palette or ["#182438", "#F4EAD5", "#C99A3B"]), 3
    )
    ordered = _sort_palette_by_luminance(pal)
    c_bg, c_acc, c_ink = ordered[0], ordered[1], ordered[-1]
    genre_str = ", ".join((book.genres or ["Classic"])[:3])
    desc = (book.description or "").strip()[:220]
    hint = f"Context: {genre_str}. {desc}" if desc else f"Genre: {genre_str}."
    return (
        f'Generate a single portrait (3:4 aspect ratio) flat 3-color collector-edition '
        f'linocut / woodblock screenprint illustration for "{book.title}" by {book.author}. '
        f"{hint} "
        f"Depict an iconic, evocative central scene or symbol from the book. "
        f"STRICT STYLE RULES: Use ONLY 3 completely flat solid colors (NO gradients, "
        f"NO halftone, NO textures, NO drop shadows, NO paper grain): "
        f"1) Dark background/silhouettes ({c_bg}), "
        f"2) Mid-tone accent ({c_acc}), "
        f"3) Warm highlight ({c_ink}). "
        f"Bold crisp shapes suitable for 3-color 3D printing. "
        f"ABSOLUTELY NO TEXT, NO LETTERS, NO TITLE, NO AUTHOR, NO WATERMARKS, NO OUTER BORDER FRAME."
    )


def trim_uniform_cream_border(im: Image.Image) -> Image.Image:
    """Trim thin uniform cream outer margins (~1–6%) so art fills the mat frame edge-to-edge."""
    arr = np.asarray(im)
    if arr.ndim != 3:
        return im
    h, w, _ = arr.shape

    def is_uniform_light(strip: np.ndarray) -> bool:
        return float(np.std(strip)) < 14.0 and float(np.mean(strip)) > 205.0

    top = 0
    while top < int(h * 0.06) and is_uniform_light(arr[top, :, :]):
        top += 1
    bot = h
    while h - bot < int(h * 0.06) and is_uniform_light(arr[bot - 1, :, :]):
        bot -= 1
    left = 0
    while left < int(w * 0.06) and is_uniform_light(arr[:, left, :]):
        left += 1
    right = w
    while w - right < int(w * 0.06) and is_uniform_light(arr[:, right - 1, :]):
        right -= 1
    if top > 2 or left > 2 or (h - bot) > 2 or (w - right) > 2:
        return im.crop((left, top, right, bot))
    return im


def save_bespoke_image_bytes(book_id: str, raw_bytes: bytes) -> Path:
    """Normalize, trim, save bespoke cover JPEG, and clear stale rendered cover caches."""
    BESPOKE_ART_DIR.mkdir(parents=True, exist_ok=True)
    im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
    im = trim_uniform_cream_border(im)
    im.thumbnail((880, 1180), Image.Resampling.LANCZOS)
    out = BESPOKE_ART_DIR / f"{book_id}.jpg"
    tmp = out.with_suffix(".tmp")
    im.save(tmp, format="JPEG", quality=88)
    os.replace(tmp, out)

    # Clear stale rendered cover PNGs / WebP thumbs so new art appears immediately!
    for stale in COVERS_DIR.glob(f"{book_id}_front*"):
        try:
            stale.unlink()
        except OSError:
            pass
    return out


async def generate_and_persist_cover_for_book(
    book: BookRecord,
    timeout: float = 45.0,
) -> Dict[str, object]:
    """Generate a unique 3-color bespoke cover and persist it to permanent storage.

    Returns a dict with keys: `status`, `detail`, `persisted`, `persistence_detail`.
    """
    existing = get_bespoke_artwork(book.id)
    if existing is not None:
        return {"status": "cached", "detail": str(existing), "persisted": True, "persistence_detail": "local"}

    # Check if another instance/previous deploy already saved this cover permanently!
    sync_remote_manifest()
    if has_remote_cover(book.id):
        pulled = download_remote_cover_sync(book.id)
        if pulled is not None:
            return {"status": "cached", "detail": str(pulled), "persisted": True, "persistence_detail": "remote"}

    api_key = _get_api_key()
    if not api_key:
        return {
            "status": "needs_api_key",
            "detail": "Set GEMINI_API_KEY from https://aistudio.google.com/apikey",
            "persisted": False,
            "persistence_detail": "",
        }

    lock = _book_lock(book.id)
    if not lock.acquire(blocking=False):
        return {
            "status": "error",
            "detail": "Cover generation already in progress for this book",
            "persisted": False,
            "persistence_detail": "",
        }

    try:
        # Re-check after acquiring lock
        existing = get_bespoke_artwork(book.id)
        if existing is not None:
            return {"status": "cached", "detail": str(existing), "persisted": True, "persistence_detail": "local"}

        model = _get_model()
        prompt = build_cover_prompt(book)
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["IMAGE"]},
        }
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, headers={"x-goog-api-key": api_key}, json=payload)

        if resp.status_code != 200:
            msg = resp.text[:240]
            return {
                "status": "error",
                "detail": f"Gemini API HTTP {resp.status_code}: {msg}",
                "persisted": False,
                "persistence_detail": "",
            }

        data = resp.json()
        img_b64 = None
        for cand in data.get("candidates") or []:
            for part in (cand.get("content") or {}).get("parts") or []:
                inline = part.get("inlineData") or part.get("inline_data")
                if inline and inline.get("data"):
                    img_b64 = inline["data"]
                    break
            if img_b64:
                break

        if not img_b64:
            return {
                "status": "error",
                "detail": "Gemini response did not contain an image payload",
                "persisted": False,
                "persistence_detail": "",
            }

        raw_bytes = base64.b64decode(img_b64)
        saved_path = save_bespoke_image_bytes(book.id, raw_bytes)
        persisted, p_detail = await upload_bespoke_cover(book.id, saved_path.read_bytes())
        return {
            "status": "generated",
            "detail": str(saved_path),
            "persisted": persisted,
            "persistence_detail": p_detail,
        }
    except Exception as exc:
        return {"status": "error", "detail": str(exc)[:240], "persisted": False, "persistence_detail": ""}
    finally:
        lock.release()


async def generate_bespoke_cover_for_book(
    book: BookRecord,
    timeout: float = 45.0,
) -> Tuple[str, str]:
    """Backwards-compatible tuple wrapper returning `(status, detail)`."""
    res = await generate_and_persist_cover_for_book(book, timeout=timeout)
    return str(res["status"]), str(res["detail"])
