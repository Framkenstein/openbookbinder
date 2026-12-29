"""Fetches real public-domain book cover artwork & stylizes it into crisp 2–3 color woodcuts/posters.

Turns real classic covers (Project Gutenberg / Open Library) into gorgeous,
print-friendly heirloom covers simplified cleanly to 2, 3, or 4 filament colors:
- 2-color: Museum linocut / woodblock engraving (super crisp, ultra-fast AMS swaps!)
- 3-color: Vintage screenprint / Foil-stamped jacket (dark + accent + cream paper!)
- 4+ color: Clean posterized multi-color edition

Designed so real illustrations look genuinely *better* than minimalist icons
while remaining razor-clean for 0.4 mm FDM nozzles!
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Tuple

import httpx
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from backend.config import DATA_DIR
from backend.models import BookRecord

RAW_ART_DIR = DATA_DIR / "raw_artwork"
BESPOKE_ART_DIR = DATA_DIR / "bespoke_art"
RAW_ART_DIR.mkdir(parents=True, exist_ok=True)
BESPOKE_ART_DIR.mkdir(parents=True, exist_ok=True)


def get_bespoke_artwork(book_id: str) -> Optional[Path]:
    for ext in (".png", ".jpg", ".jpeg"):
        p = BESPOKE_ART_DIR / f"{book_id}{ext}"
        if p.exists() and p.stat().st_size > 2500:
            return p
    return None


def map_bespoke_art_to_palette(
    raw_img: Image.Image,
    palette_hex: List[str],
    num_colors: int = 3,
    target_size: Tuple[int, int] = (540, 680),
) -> Image.Image:
    """Cleanly map a bespoke flat-color screenprint illustration to exact AMS filament hexes.

    Preserves razor-sharp vector-like curves with zero muddy noise or edge artifacts!
    """
    tw, th = target_size
    img = ImageOps.fit(raw_img.convert("RGB"), (tw, th), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    ordered_pal = _sort_palette_by_luminance(palette_hex[: max(2, num_colors)])
    while len(ordered_pal) < max(2, num_colors):
        ordered_pal.append("#F4ECD8")
    n = max(2, min(num_colors, len(ordered_pal)))

    arr = np.asarray(img, dtype=np.float32)
    pal_rgb = np.asarray([_hex_to_rgb(c) for c in ordered_pal[:n]], dtype=np.float32)
    # Per-color distance loop uses ~5 MB instead of allocating a 133–180 MB 4D broadcast
    # array (which OOM-crashed Render's 512 MB container on full-bleed covers!).
    best_dist = np.full((th, tw), np.inf, dtype=np.float32)
    labels = np.zeros((th, tw), dtype=np.uint8)
    for idx in range(n):
        c = pal_rgb[idx]
        d = (
            ((arr[:, :, 0] - c[0]) * 0.30) ** 2
            + ((arr[:, :, 1] - c[1]) * 0.59) ** 2
            + ((arr[:, :, 2] - c[2]) * 0.11) ** 2
        )
        better = d < best_dist
        best_dist[better] = d[better]
        labels[better] = idx
    out = pal_rgb[labels].astype(np.uint8)
    return Image.fromarray(out, mode="RGB").filter(ImageFilter.MedianFilter(size=3))


def _hex_to_rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#").strip()
    if len(h) != 6:
        return (24, 30, 42)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _sort_palette_by_luminance(palette_hex: List[str]) -> List[str]:
    """Return palette sorted darkest -> lightest so 2/3-color woodcuts always read clearly."""
    def lum(h: str) -> float:
        r, g, b = _hex_to_rgb(h)
        return 0.299 * r + 0.587 * g + 0.114 * b

    return sorted(palette_hex, key=lum)


def get_cached_raw_artwork(book_id: str) -> Optional[Path]:
    for ext in (".jpg", ".jpeg", ".png"):
        p = RAW_ART_DIR / f"{book_id}{ext}"
        if p.exists() and p.stat().st_size > 2500:
            return p
    return None


def fetch_real_artwork_sync(book: BookRecord, timeout: float = 10.0) -> Optional[Path]:
    """Fetch & cache the real public-domain cover/illustration for a book (if available)."""
    cached = get_cached_raw_artwork(book.id)
    if cached:
        return cached

    urls: List[str] = []
    if book.gutenberg_id:
        gid = book.gutenberg_id
        # Prefer larger Gutenberg cover JPEG first
        urls.append(f"https://www.gutenberg.org/cache/epub/{gid}/pg{gid}.cover.medium.jpg")
        urls.append(f"https://www.gutenberg.org/cache/epub/{gid}/images/cover.jpg")
        urls.append(f"https://www.gutenberg.org/cache/epub/{gid}/images/frontispiece.jpg")

    headers = {"User-Agent": "OpenBookBinder/1.0 (https://openbookbinder.com)"}
    out_path = RAW_ART_DIR / f"{book.id}.jpg"

    for url in urls:
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True, headers=headers) as client:
                r = client.get(url)
                if r.status_code == 200 and len(r.content) > 3500:
                    ctype = r.headers.get("content-type", "")
                    if "image" in ctype or r.content[:2] == b"\xff\xd8" or r.content[:4] == b"\x89PNG":
                        out_path.write_bytes(r.content)
                        # Verify PIL can actually decode it cleanly
                        with Image.open(out_path) as check:
                            if check.width >= 160 and check.height >= 200:
                                return out_path
                        out_path.unlink(missing_ok=True)
        except Exception:
            continue
    return None


async def fetch_real_artwork(book: BookRecord, timeout: float = 10.0) -> Optional[Path]:
    """Async wrapper for fetching real public-domain book cover art."""
    cached = get_cached_raw_artwork(book.id)
    if cached:
        return cached

    urls: List[str] = []
    if book.gutenberg_id:
        gid = book.gutenberg_id
        urls.append(f"https://www.gutenberg.org/cache/epub/{gid}/pg{gid}.cover.medium.jpg")
        urls.append(f"https://www.gutenberg.org/cache/epub/{gid}/images/cover.jpg")
        urls.append(f"https://www.gutenberg.org/cache/epub/{gid}/images/frontispiece.jpg")

    headers = {"User-Agent": "OpenBookBinder/1.0 (https://openbookbinder.com)"}
    out_path = RAW_ART_DIR / f"{book.id}.jpg"

    for url in urls:
        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=True, headers=headers) as client:
                r = await client.get(url)
                if r.status_code == 200 and len(r.content) > 3500:
                    ctype = r.headers.get("content-type", "")
                    if "image" in ctype or r.content[:2] == b"\xff\xd8" or r.content[:4] == b"\x89PNG":
                        out_path.write_bytes(r.content)
                        with Image.open(out_path) as check:
                            if check.width >= 160 and check.height >= 200:
                                return out_path
                        out_path.unlink(missing_ok=True)
        except Exception:
            continue
    return None


def stylize_artwork_for_3d(
    raw_img: Image.Image,
    palette_hex: List[str],
    num_colors: int = 3,
    target_size: Tuple[int, int] = (540, 680),
) -> Image.Image:
    """Convert any photo/illustration/vintage cover into crisp 2, 3, or 4-color screenprint art.

    Uses:
    1. Edge-preserving denoise (eliminates textured cloth grain & scan speckles!)
    2. Subtle dark ink-line reinforcement (preserves delicate watercolor subjects like
       Beatrix Potter's Peter Rabbit inside bright inset frames!)
    3. Clean luminance-sorted palette mapping (dark ink -> mid accent -> light paper).
    """
    tw, th = target_size
    img = ImageOps.fit(raw_img.convert("RGB"), (tw, th), method=Image.Resampling.LANCZOS, centering=(0.5, 0.45))

    # Smooth subtle paper/cloth grain strongly while keeping crisp shapes
    smooth = img.filter(ImageFilter.MedianFilter(size=5))
    smooth = ImageEnhance.Contrast(smooth).enhance(1.28)
    smooth = ImageEnhance.Color(smooth).enhance(1.18)

    ordered_pal = _sort_palette_by_luminance(palette_hex[: max(2, num_colors)])
    if len(ordered_pal) < max(2, num_colors):
        while len(ordered_pal) < num_colors:
            ordered_pal.append("#F4ECD8")

    n = max(2, min(num_colors, len(ordered_pal)))

    if n in (2, 3):
        gray_img = ImageOps.grayscale(smooth)
        gray = np.asarray(gray_img, dtype=np.float32)

        # Normalize dynamic range gently (keeps dark cloth firmly dark instead of speckled mid!)
        p_lo, p_hi = np.percentile(gray, [12, 95])
        if p_hi - p_lo > 25:
            gray = np.clip((gray - p_lo) / (p_hi - p_lo) * 255.0, 0, 255)

        # Subtle edge/contour darkening so delicate watercolors (Peter Rabbit's coat/ears/outline)
        # NEVER wash out into blank cream!
        edges = np.asarray(gray_img.filter(ImageFilter.FIND_EDGES), dtype=np.float32)
        edges = np.clip((edges - 26.0) * 2.2, 0, 180)
        # Combine luminance + darkened crisp lineart
        combined = np.clip(gray - edges * 0.65, 0, 255)

        # Blend global tone with a slight local-contrast boost for bright inset illustrations
        # (e.g., watercolor bunny sitting inside a bright frame on dark cloth!)
        local_blur = np.asarray(
            Image.fromarray(gray.astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=max(12, tw // 18))),
            dtype=np.float32,
        )
        local_detail = (gray - local_blur) * 0.55
        tone = np.clip(combined + local_detail * 0.55, 0, 255)

        out_arr = np.empty((th, tw, 3), dtype=np.uint8)
        if n == 2:
            c_dark = np.array(_hex_to_rgb(ordered_pal[0]), dtype=np.uint8)
            c_light = np.array(_hex_to_rgb(ordered_pal[1]), dtype=np.uint8)
            # Crisp linocut threshold (balanced midpoint)
            thr = float(np.clip(np.median(tone) * 0.6 + 115 * 0.4, 88, 158))
            mask_light = tone >= thr
            out_arr[~mask_light] = c_dark
            out_arr[mask_light] = c_light
        else:
            # 3-color vintage screenprint with solid dark background & crisp midtone subjects!
            c_dark = np.array(_hex_to_rgb(ordered_pal[0]), dtype=np.uint8)
            c_mid = np.array(_hex_to_rgb(ordered_pal[1]), dtype=np.uint8)
            c_light = np.array(_hex_to_rgb(ordered_pal[2]), dtype=np.uint8)
            # Fixed balanced bands prevent dark cloth from bleeding into midtone speckles
            out_arr[tone < 92.0] = c_dark
            out_arr[(tone >= 92.0) & (tone < 178.0)] = c_mid
            out_arr[tone >= 178.0] = c_light

        result = Image.fromarray(out_arr, mode="RGB")
        # Crisp nozzle-friendly cleanup pass
        return result.filter(ImageFilter.MedianFilter(size=3))
    else:
        arr = np.asarray(smooth, dtype=np.float32)
        pal_rgb = np.asarray([_hex_to_rgb(c) for c in ordered_pal[:n]], dtype=np.float32)
        best_dist = np.full((th, tw), np.inf, dtype=np.float32)
        labels = np.zeros((th, tw), dtype=np.uint8)
        for idx in range(n):
            c = pal_rgb[idx]
            d = (
                ((arr[:, :, 0] - c[0]) * 0.299) ** 2
                + ((arr[:, :, 1] - c[1]) * 0.587) ** 2
                + ((arr[:, :, 2] - c[2]) * 0.114) ** 2
            )
            better = d < best_dist
            best_dist[better] = d[better]
            labels[better] = idx
        out_arr = pal_rgb[labels].astype(np.uint8)
        return Image.fromarray(out_arr, mode="RGB").filter(ImageFilter.MedianFilter(size=3))


def extract_best_print_palette(book_palette: List[str], num_colors: int = 3) -> List[str]:
    """Pick the highest-contrast subset of a book's colors for crisp 2–3 color 3D printing."""
    base = list(book_palette or ["#161B26", "#F4ECD8", "#C89B3C", "#8A333B"])
    ordered = _sort_palette_by_luminance(base)
    if num_colors == 2:
        # Maximum contrast: darkest + lightest!
        return [ordered[0], ordered[-1]]
    if num_colors == 3:
        # Darkest + most vibrant mid accent + lightest!
        dark = ordered[0]
        light = ordered[-1]
        mids = ordered[1:-1]
        if mids:
            def sat(h: str) -> int:
                r, g, b = _hex_to_rgb(h)
                return max(r, g, b) - min(r, g, b)
            accent = max(mids, key=sat)
        else:
            accent = "#C89B3C"
        return [dark, accent, light]
    return base[:num_colors]
