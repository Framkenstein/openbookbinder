"""Transparent OpenBookBinder (OBB) multi-signal popularity ranking algorithm.

Combines:
- Project Gutenberg download counts (log10 normalized, 45 pts)
- Open Library want-to-read / reader demand signal (log10 normalized, 30 pts)
- Audiobook availability boost (LibriVox narration exists, +10 pts)
- Illustrated edition bonus (children's & classic plates, +7 pts)
- Editorial / cultural printability bonus (curated heirloom picks, +8 pts)

Every score is clamped cleanly to 0–100 and decomposed into a readable
PopularityBreakdown so users can inspect *why* any book ranks where it does.
"""

from __future__ import annotations

import math
from typing import Tuple

from backend.models import PopularityBreakdown


def _tier(score: float) -> str:
    if score >= 90:
        return "Iconic"
    if score >= 80:
        return "Trending"
    if score >= 68:
        return "Beloved"
    if score >= 52:
        return "Popular"
    return "Hidden Gem"


def compute_popularity(
    estimated_downloads: int = 1000,
    openlibrary_want_to_read: int = 200,
    has_audiobook: bool = False,
    has_illustrations: bool = False,
    editorial_weight: float = 0.75,
) -> PopularityBreakdown:
    """Compute a deterministic, inspectable 0–100 popularity score."""
    dl = max(1, int(estimated_downloads))
    wtr = max(1, int(openlibrary_want_to_read))

    # Log-scale normalization: ~100k Gutenberg downloads ~= full 45 pts
    dl_norm = min(1.0, max(0.0, (math.log10(dl) - 1.5) / (5.1 - 1.5)))
    downloads_score = round(dl_norm * 45.0, 2)

    # Open Library want-to-read: ~100k ~= full 30 pts
    wtr_norm = min(1.0, max(0.0, (math.log10(wtr) - 1.0) / (5.0 - 1.0)))
    rating_signal_score = round(wtr_norm * 30.0, 2)

    audiobook_bonus = 10.0 if has_audiobook else 0.0
    illustrated_bonus = 7.0 if has_illustrations else 0.0
    editorial_bonus = round(min(1.0, max(0.0, editorial_weight)) * 8.0, 2)

    total = round(
        min(
            100.0,
            max(
                0.0,
                downloads_score
                + rating_signal_score
                + audiobook_bonus
                + illustrated_bonus
                + editorial_bonus,
            ),
        ),
        1,
    )

    return PopularityBreakdown(
        total_score=total,
        rank_tier=_tier(total),
        downloads_score=downloads_score,
        rating_signal_score=rating_signal_score,
        audiobook_bonus=audiobook_bonus,
        illustrated_bonus=illustrated_bonus,
        editorial_bonus=editorial_bonus,
        estimated_downloads=dl,
        openlibrary_want_to_read=wtr,
    )


def score_and_sort_books(books):
    """Return books sorted descending by total OBB popularity score."""
    return sorted(
        books,
        key=lambda b: (b.popularity.total_score, b.popularity.estimated_downloads),
        reverse=True,
    )


def compute_shelf_weights(books) -> Tuple[list, list, list, list]:
    """Slice common curated carousels quickly."""
    ordered = score_and_sort_books(books)
    children = [b for b in ordered if b.audience in ("children", "all_ages")]
    audiobooks = [b for b in ordered if b.has_audiobook]
    quick_prints = sorted(
        [b for b in ordered if b.estimated_pages <= 220],
        key=lambda b: (b.estimated_pages, -b.popularity.total_score),
    )
    return ordered, children, audiobooks, quick_prints
