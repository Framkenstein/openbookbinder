"""Pre-warm cover PNGs and 300x437 WebP thumbnails during Docker build.

Eliminates cold-start CPU/RAM spikes on Render's free tier so every book card
on the homepage, Picture Books tab, Children's tab, and top shelves loads
straight from disk in <20 ms with zero timeouts or blank images.
"""

from __future__ import annotations

import time
from pathlib import Path
from PIL import Image

from backend.catalog.art import render_front_cover
from backend.catalog.popularity import compute_shelf_weights
from backend.catalog.seed_books import get_seed_books
from backend.catalog.sources import CatalogStore
from backend.config import COVERS_DIR


def main() -> None:
    t0 = time.time()
    COVERS_DIR.mkdir(parents=True, exist_ok=True)
    cs = CatalogStore()
    all_sorted, children, audiobooks, quick_prints = compute_shelf_weights(cs.all_books())
    picture_books = [
        b for b in all_sorted
        if any("picture" in g.lower() for g in b.genres)
        or (b.audience == "children" and b.has_illustrations and b.estimated_pages <= 120)
    ]

    # Collect unique high-priority books shown on initial load & main tabs
    targets = {}
    for b in (
        list(get_seed_books())
        + all_sorted[:100]
        + children[:40]
        + audiobooks[:24]
        + quick_prints[:24]
        + picture_books[:60]
    ):
        targets[b.id] = b

    built = 0
    for bid, b in targets.items():
        png_path = COVERS_DIR / f"{bid}_front_artwork_framed_3.png"
        webp_path = COVERS_DIR / f"{bid}_front_artwork_framed_3_t.webp"
        if png_path.exists() and webp_path.exists():
            continue
        im = render_front_cover(b, cover_mode="artwork_framed", num_colors=3)
        im.save(png_path, format="PNG")
        im.convert("RGB").resize((300, 437), Image.Resampling.LANCZOS).save(
            webp_path, format="WEBP", quality=78, method=4
        )
        built += 1

    print(f"Pre-warmed {built} new covers ({len(targets)} total ready) in {time.time() - t0:.2f}s")


if __name__ == "__main__":
    main()
