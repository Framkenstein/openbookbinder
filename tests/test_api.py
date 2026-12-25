"""End-to-end FastAPI integration tests for OpenBookBinder (OBB)."""

from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def test_health_and_config():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["brand"] == "OpenBookBinder"
    assert r.json()["domain"] == "openbookbinder.com"

    c = client.get("/api/config")
    assert c.status_code == 200
    ids = [p["id"] for p in c.json()["printers"]]
    assert "bambu_a1_mini" in ids


def test_shelves_and_filtering():
    r = client.get("/api/shelves")
    assert r.status_code == 200
    data = r.json()
    assert data["hero"] is not None
    assert len(data["shelves"]) >= 5

    kids = client.get("/api/books?audience=children")
    assert kids.status_code == 200
    assert any("Alice" in b["title"] for b in kids.json())


def test_cover_png_and_spine_api():
    img = client.get("/api/books/gb-11/cover/front.png")
    assert img.status_code == 200
    assert img.headers["content-type"] == "image/png"

    sp = client.post(
        "/api/spine/calculate",
        json={"page_count": 128, "paper_id": "32lb_illustrated", "trim_id": "childrens_square"},
    )
    assert sp.status_code == 200
    assert sp.json()["fits_a1_mini_parts"] is True


def test_generate_cover3d_endpoint_and_download():
    r = client.post(
        "/api/cover3d/generate",
        json={
            "book_id": "gb-14838",
            "trim_id": "childrens_square",
            "paper_id": "32lb_illustrated",
            "page_count": 64,
            "printer_id": "bambu_a1_mini",
            "num_colors": 4,
            "art_style": "flush_inlay",
            "hinge_type": "filament_pin",
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["bed_check"]["fits_multi_plate"] is True
    dl = client.get(data["threemf_url"])
    assert dl.status_code == 200
    assert len(dl.content) > 10000
