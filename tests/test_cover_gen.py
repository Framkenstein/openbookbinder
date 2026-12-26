"""Tests for automated Gemini bespoke cover generation & fallback behavior."""

import asyncio
from fastapi.testclient import TestClient

from backend.catalog.cover_art_generator import (
    build_cover_prompt,
    generate_bespoke_cover_for_book,
    is_auto_gen_configured,
    trim_uniform_cream_border,
)
from backend.catalog.seed_books import get_seed_books
from backend.main import app


def test_build_cover_prompt_includes_book_palette_and_rules():
    book = get_seed_books()[0]
    prompt = build_cover_prompt(book)
    assert book.title in prompt
    assert book.author in prompt
    assert "NO TEXT" in prompt
    assert "3 flat solid colors" in prompt or "3 completely flat solid colors" in prompt


def test_trim_uniform_cream_border_removes_margin():
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (200, 260), (248, 242, 228))
    dr = ImageDraw.Draw(im)
    dr.rectangle((10, 10, 189, 249), fill=(24, 36, 56))
    trimmed = trim_uniform_cream_border(im)
    assert trimmed.size[0] < 190
    assert trimmed.size[1] < 250


def test_generate_cover_cached_and_needs_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    assert is_auto_gen_configured() is False

    # Already-cached book returns immediately without any API key
    alice = get_seed_books()[0]
    status, _ = asyncio.run(generate_bespoke_cover_for_book(alice))
    assert status == "cached"

    # Config exposes boolean flag safely (no secrets)
    client = TestClient(app)
    cfg = client.get("/api/config").json()
    assert cfg["auto_cover_gen"] is False

    # API endpoint returns cached status cleanly for gb-11
    r = client.post("/api/books/gb-11/generate_cover")
    assert r.status_code == 200
    assert r.json()["status"] == "cached"

    # Uncached book returns needs_api_key cleanly (no 500!)
    from backend.catalog.artwork_fetcher import get_bespoke_artwork
    from backend.main import catalog

    uncached = next((b for b in catalog.all_books() if get_bespoke_artwork(b.id) is None), None)
    assert uncached is not None
    r2 = client.post(f"/api/books/{uncached.id}/generate_cover")
    assert r2.status_code == 200
    assert r2.json()["status"] == "needs_api_key"
    assert r2.json()["has_bespoke_cover"] is False
    assert r2.json()["persisted"] is False


def test_cover_storage_manifest_and_url_decoration(monkeypatch):
    from backend.catalog import cover_storage
    from backend.main import _decorate_cover_url, catalog

    parsed = cover_storage._parse_tree_entries({
        "tree": [
            {"path": "README.md", "type": "blob", "sha": "aaaaaa111"},
            {"path": "bespoke_art/gb-9999.jpg", "type": "blob", "sha": "abcdef123456"},
            {"path": "bespoke_art/notes.txt", "type": "blob", "sha": "999999"},
        ]
    })
    assert parsed == {"gb-9999": "abcdef"}

    book = catalog.all_books()[0]
    cover_storage.set_remote_cover_entry(book.id, "f00bar99")
    try:
        dec = _decorate_cover_url(book)
        assert "bg=f00bar" in dec.cover_url
        assert cover_storage.has_remote_cover(book.id) is True
        # No double append when decorated twice
        dec2 = _decorate_cover_url(dec)
        assert dec2.cover_url.count("bg=f00bar") == 1
    finally:
        with cover_storage._MANIFEST_LOCK:
            cover_storage._REMOTE_COVERS.pop(book.id, None)

    monkeypatch.delenv("GITHUB_COVERS_TOKEN", raising=False)
    assert cover_storage.is_persistent_storage_configured() is False
    ok, msg = asyncio.run(cover_storage.upload_bespoke_cover("gb-9999", b"fake"))
    assert ok is False
    assert "GITHUB_COVERS_TOKEN" in msg
