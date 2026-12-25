"""Unit tests for the OpenBookBinder (OBB) popularity ranking algorithm."""

from backend.catalog.popularity import compute_popularity, score_and_sort_books
from backend.catalog.seed_books import get_seed_books


def test_popularity_bounds_and_decomposition():
    p = compute_popularity(
        estimated_downloads=95000,
        openlibrary_want_to_read=80000,
        has_audiobook=True,
        has_illustrations=True,
        editorial_weight=0.95,
    )
    assert 0 <= p.total_score <= 100
    assert p.rank_tier == "Iconic"
    assert p.audiobook_bonus == 10.0
    assert p.illustrated_bonus == 7.0
    expected = round(
        min(
            100.0,
            p.downloads_score
            + p.rating_signal_score
            + p.audiobook_bonus
            + p.illustrated_bonus
            + p.editorial_bonus,
        ),
        1,
    )
    assert p.total_score == expected


def test_popularity_orders_popular_above_obscure():
    high = compute_popularity(100000, 90000, True, True, 1.0)
    low = compute_popularity(150, 20, False, False, 0.2)
    assert high.total_score > low.total_score
    assert low.rank_tier in ("Hidden Gem", "Popular")


def test_seed_catalog_sorted_and_has_both_audiences():
    books = score_and_sort_books(get_seed_books())
    assert len(books) >= 20
    scores = [b.popularity.total_score for b in books]
    assert scores == sorted(scores, reverse=True)
    assert any(b.audience == "children" for b in books)
    assert any(b.audience == "adult" for b in books)
