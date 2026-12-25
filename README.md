# OpenBookBinder (`OBB` / `openbookbinder.com`)

[![CI](https://github.com/Framkenstein/openbookbinder/actions/workflows/ci.yml/badge.svg)](https://github.com/Framkenstein/openbookbinder/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-E5A93C.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10+-38B884.svg)](requirements.txt)
[![Bambu .3mf](https://img.shields.io/badge/3D_Export-Bambu_.3mf-E06A5E.svg)](ARCHITECTURE.md)

> **Stream it. Listen. Print it. Bind it in 3D.**

**OpenBookBinder** is an open-source, Netflix/Hulu-style discovery platform for public-domain books (**Adult Classics** & **Children's Illustrated**) that turns digital literature into clean, tactile physical hardcovers you make at home using **any normal paper printer** and **any multi-color 3D printer** (Bambu Lab A1 mini, A1, P1S, X1C, H2D, Prusa MK4/XL, and more).

---

## Features

1. **Netflix-Style Discovery & OBB Popularity Algorithm**
   - Full-bleed hero spotlight, horizontal carousels, instant filtering, and **Live Catalog** search across 70,000+ Project Gutenberg books (`Gutendex`).
   - Transparent **0–100 OBB Popularity Score** breakdown on every book: Gutenberg downloads (45) + Open Library demand (30) + LibriVox audiobook bonus (10) + illustrated edition bonus (7) + editorial weight (8).
   - Direct EPUB, TXT, HTML links and an embedded **LibriVox MP3 audiobook chapter player**.

2. **Universal Book-to-Print PDF Engine (Works on ANY Printer)**
   - Clean ReportLab typesetting with mirror margins, running headers, title page, and colophon.
   - **Sewn/Glued Signatures** (8/16/32 pp) or **Saddle-Stitch Booklets**.
   - **Manual Duplex** (`_STEP1_Fronts.pdf` + short-edge flip instructions + `_STEP2_Backs_Reversed.pdf`) AND **Auto-Duplex**.
   - **Auto-synced Spine Thickness Calculator** (paper weight + signature fold swell + glue allowance) + **1-page printable OBB Assembly Guide PDF**.

3. **Multi-Color 3D-Printable Book Cover & Spine System (`.3mf`)**
   - **2–8 AMS/MMU filament colors**, curated Bambu-style palettes, custom Front/Back cover image uploads, and editable spine title text.
   - **Flush Face-Down Inlay** (silky PEI plate finish, zero top layer lines!) or **Raised Tactile Relief**.
   - **Interlocking `1.75 mm` Filament-Pin Knuckle Hinges** (zero extra hardware or supports needed!), plus Living Flex and Flat Glue-On spine options.
   - **Small (`A1 mini 180×180`) vs. Large (`256×256+`) Bed Selector with Hidden Dovetail Auto-Split**:
     - On **Small beds (`180×180 mm`)**, full normal-size Digest (`5.5×8.5"`) and A5 covers automatically split into **6 interlocking dovetail halves** hidden inside the structural backing layer — zero seam across the hinge knuckles, reinforced by the continuous `1.75 mm` filament pin!
     - On **Large beds (`256×256 mm+`)**, covers export as **3 full uncut boards** (`Front`, `Spine`, `Back`).
   - Native Bambu Studio / OrcaSlicer / PrusaSlicer **`.3mf`** (with `extruder` slot IDs `1..N` + filament hex colors) + companion **STLs + Previews + README ZIP**.
   - **Interactive Three.js 3D Preview** with orbit, **Swing Open / Close**, and **Build Plate** layout view.

---

## Quick Start

### Windows (1-click)
Double-click **`start.bat`** (or run `.\start.ps1` in PowerShell) after creating `.venv` and installing dependencies.

### Manual Setup (Windows / macOS / Linux)

```bash
# Backend + Python dependencies
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# Frontend build
cd frontend
npm ci
npm run build
cd ..

# Launch on http://127.0.0.1:8000
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

## Run Tests

```bash
pytest -v
```

## Brand Identity (`openbookbinder.com` / `OBB`)

| Token | Hex | Role |
|---|---|---|
| Obsidian Press | `#0B0C10` | Primary cinema background |
| Charcoal Bindery | `#14161D` | Cards & panels |
| Foil Brass | `#E5A93C` | Hero CTAs, `.3mf` accents & OBB score |
| Rag Ivory | `#F5F1E8` | Editorial serif typography |
| Hinge Terracotta | `#E06A5E` | Signature `1.75 mm` filament hinge pin mark |
| Library Emerald | `#38B884` | Audiobook & bed-fit verification |

## License

Released under the [MIT License](LICENSE). Contributions welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).
