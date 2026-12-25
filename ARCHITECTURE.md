# OpenBookBinder (`OBB`) Architecture

## 1. System Data Flow

```
Gutendex (Gutenberg) + LibriVox + Open Library  ──▶  Disk JSON Cache + Curated 24-Book Seed
                                                               │
                                                               ▼
                                              OBB Composite Popularity Algorithm (0–100)
                                                               │
                      ┌────────────────────────────────────────┴────────────────────────────────────────┐
                      ▼                                                                                 ▼
          Universal Print PDF Engine                                                      3D Multi-Color Cover Engine
  • Spine Calc (leaf × pp/2 + swell + glue)                                        • Quantizer (2–8 AMS slots + despeckle)
  • ReportLab Typesetter (mirror margins)                                          • Greedy-rect mesh extrusion (watertight)
  • Signature / Saddle-Stitch Imposition                                           • Flush Face-Down Inlay OR Raised Relief
  • Auto-Duplex & Manual Duplex PDFs                                               • 1.75 mm Filament-Pin Knuckle Hinges
  • 1-Page OBB Assembly Guide PDF                                                  • Native Bambu/Orca/Prusa `.3mf` + STL ZIP
```

## 2. OBB Popularity Algorithm (`backend/catalog/popularity.py`)

Every book receives a transparent, inspectable score from `0–100`:
- **Gutenberg Downloads (45 pts)**: log₁₀ normalized from `10¹·⁵` (~32) to `10⁵·¹` (~125k+)
- **Open Library Demand (30 pts)**: log₁₀ normalized want-to-read signal
- **Audiobook Bonus (10 pts)**: LibriVox public-domain narration available
- **Illustrated Bonus (7 pts)**: Classic plates / children's picture books
- **Editorial / Printability Weight (8 pts)**: Curated heirloom suitability

## 3. Native Multi-Color `.3mf` Format (`backend/cover_3d/threemf_writer.py`)

Generated `.3mf` archives comply with both the **3MF Core Spec (mm)** and **Bambu Studio / OrcaSlicer multi-material extensions**:
- `3D/3dmodel.model`: `<basematerials>` hex colors + composite `<object>` assemblies (`OBB_front_cover`, `OBB_spine`, `OBB_back_cover`)
- `Metadata/model_settings.config`: explicit 1-based `<metadata key="extruder" value="N"/>` mapping per color sub-part
- `Metadata/project_settings.config`: filament hex array + recommended `0.16 mm` / `3 walls` / `20% gyroid` profile hints

## 4. Exact Mechanical Sizing Bridge (`backend/print_engine/spine.py`)

- **Text block**: `(padded_pages / 2) × leaf_thickness_mm + signature_swell_mm + glue_mm`
- **Inner spine cavity**: `max(4.5, text_block_mm + clearance_mm)`
- **Outer spine width**: `inner_cavity_mm + 2 × 1.6 mm`
- **Board overhang**: `+3.0 mm` top, bottom, and fore-edge
- **Hinge pin bore**: `Ø2.15 mm` through-hole across 7 alternating knuckles → smooth slip fit for standard `1.75 mm` PLA/PETG filament!
