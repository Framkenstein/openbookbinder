"""Batch generator for OpenBookBinder bespoke 3-color AI covers via Gemini API.

Usage (requires GEMINI_API_KEY from https://aistudio.google.com/apikey):
  $env:GEMINI_API_KEY = "AIza..."
  .\\.venv\\Scripts\\python.exe -m scripts.generate_all_covers --limit 25 --delay 4.0
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from backend.catalog.artwork_fetcher import get_bespoke_artwork
from backend.catalog.cover_art_generator import generate_bespoke_cover_for_book, is_auto_gen_configured
from backend.catalog.popularity import compute_shelf_weights
from backend.catalog.sources import CatalogStore


async def main() -> int:
    parser = argparse.ArgumentParser(description="Generate missing bespoke 3-color covers via Gemini API")
    parser.add_argument("--limit", type=int, default=20, help="Max covers to generate this run")
    parser.add_argument("--delay", type=float, default=3.5, help="Seconds to wait between API calls")
    parser.add_argument("--all", action="store_true", help="Process all missing books (ignores --limit)")
    args = parser.parse_args()

    if not is_auto_gen_configured():
        print("ERROR: Set GEMINI_API_KEY (from https://aistudio.google.com/apikey) first.")
        return 1

    cs = CatalogStore()
    all_sorted, children, audiobooks, quick_prints = compute_shelf_weights(cs.all_books())
    picture = [
        b for b in all_sorted
        if any("picture" in g.lower() for g in b.genres)
        or (b.audience == "children" and b.has_illustrations and b.estimated_pages <= 120)
    ]

    # Prioritize home-feed books first, then rest by popularity score!
    ordered = []
    seen = set()
    for grp in (all_sorted[:16], picture[:18], children[:16], quick_prints[:16], all_sorted):
        for b in grp:
            if b.id not in seen and get_bespoke_artwork(b.id) is None:
                seen.add(b.id)
                ordered.append(b)

    targets = ordered if args.all else ordered[: max(1, args.limit)]
    print(f"Missing bespoke covers: {len(ordered)} | Generating this run: {len(targets)}")

    ok = 0
    for idx, b in enumerate(targets, start=1):
        status, detail = await generate_bespoke_cover_for_book(b)
        print(f"[{idx}/{len(targets)}] {b.id:10s} {b.title[:38]:38s} -> {status} ({detail[:90]})")
        if status == "generated":
            ok += 1
        elif status == "error" and "429" in detail:
            print("Rate limit hit (HTTP 429) — stopping cleanly. Re-run later to resume!")
            break
        if idx < len(targets) and args.delay > 0:
            await asyncio.sleep(args.delay)

    print(f"Done. Generated {ok} new bespoke covers.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
