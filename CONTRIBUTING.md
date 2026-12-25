# Contributing to OpenBookBinder (`OBB`)

Thank you for helping make physical, heirloom open-source books effortless to print and bind at home!

## Development Setup

```bash
# 1. Clone and create Python venv
git clone https://github.com/Framkenstein/openbookbinder.git
cd openbookbinder
python -m venv .venv
# Windows: .venv\Scripts\activate | macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# 2. Install & build frontend
cd frontend
npm ci
npm run build
cd ..

# 3. Run the app
uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

## Running Tests

```bash
pytest -v
```

## Great First Contributions

- **Printer presets** (`backend/config.py`): verified bed sizes and AMS/MMU slot counts.
- **Cover motifs** (`backend/catalog/art.py`): bold, nozzle-friendly 4-color geometric artwork.
- **Test-print reports**: share photos, layer heights, tolerances (`split_clearance_mm`), and filament brands for Bambu A1 mini, P1S, X1C, Prusa MK4/XL, etc.
- **Inline children's book illustrations**: preserve Project Gutenberg / Standard Ebooks plates inside printed PDF signatures.
- **Vector contour tracing**: convert uploaded cover art to clean SVG/polygon extrusion instead of greedy rectangles.

## Pull Request Guidelines

1. Keep PRs focused and well-scoped.
2. Add or update unit tests in `tests/` for geometry, PDF imposition, or API changes.
3. Make sure both `pytest -v` and `cd frontend && npm run build` pass cleanly.
4. Only contribute public-domain or permissively licensed assets and book data.
