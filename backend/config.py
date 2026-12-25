"""OpenBookBinder (OBB / openbookbinder.com) configuration & hardware presets."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, TypedDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
CACHE_DIR = DATA_DIR / "cache"
COVERS_DIR = DATA_DIR / "covers"
BOOKS_TEXT_DIR = DATA_DIR / "texts"
EXPORTS_DIR = DATA_DIR / "exports"
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"

for _d in (DATA_DIR, CACHE_DIR, COVERS_DIR, BOOKS_TEXT_DIR, EXPORTS_DIR):
    _d.mkdir(parents=True, exist_ok=True)


class PrinterPreset(TypedDict):
    id: str
    name: str
    brand: str
    bed_x_mm: float
    bed_y_mm: float
    bed_z_mm: float
    ams_slots: int
    recommended_nozzle_mm: float
    recommended_layer_mm: float


PRINTER_PRESETS: Dict[str, PrinterPreset] = {
    "bambu_a1_mini": {
        "id": "bambu_a1_mini",
        "name": "Bambu Lab A1 mini",
        "brand": "Bambu Lab",
        "bed_x_mm": 180.0,
        "bed_y_mm": 180.0,
        "bed_z_mm": 180.0,
        "ams_slots": 4,
        "recommended_nozzle_mm": 0.4,
        "recommended_layer_mm": 0.16,
    },
    "bambu_a1_p1s_x1c": {
        "id": "bambu_a1_p1s_x1c",
        "name": "Bambu Lab A1 / P1S / X1C",
        "brand": "Bambu Lab",
        "bed_x_mm": 256.0,
        "bed_y_mm": 256.0,
        "bed_z_mm": 256.0,
        "ams_slots": 4,
        "recommended_nozzle_mm": 0.4,
        "recommended_layer_mm": 0.16,
    },
    "bambu_h2d": {
        "id": "bambu_h2d",
        "name": "Bambu Lab H2D / Large",
        "brand": "Bambu Lab",
        "bed_x_mm": 350.0,
        "bed_y_mm": 320.0,
        "bed_z_mm": 325.0,
        "ams_slots": 8,
        "recommended_nozzle_mm": 0.4,
        "recommended_layer_mm": 0.16,
    },
    "prusa_mk4": {
        "id": "prusa_mk4",
        "name": "Prusa MK4 / MK4S (MMU3)",
        "brand": "Prusa",
        "bed_x_mm": 250.0,
        "bed_y_mm": 210.0,
        "bed_z_mm": 220.0,
        "ams_slots": 5,
        "recommended_nozzle_mm": 0.4,
        "recommended_layer_mm": 0.15,
    },
    "prusa_xl": {
        "id": "prusa_xl",
        "name": "Prusa XL (5-Toolhead)",
        "brand": "Prusa",
        "bed_x_mm": 360.0,
        "bed_y_mm": 360.0,
        "bed_z_mm": 360.0,
        "ams_slots": 5,
        "recommended_nozzle_mm": 0.4,
        "recommended_layer_mm": 0.20,
    },
    "generic_220": {
        "id": "generic_220",
        "name": "Generic 220×220 (Ender / Neptune)",
        "brand": "Generic",
        "bed_x_mm": 220.0,
        "bed_y_mm": 220.0,
        "bed_z_mm": 250.0,
        "ams_slots": 4,
        "recommended_nozzle_mm": 0.4,
        "recommended_layer_mm": 0.20,
    },
}


class PaperPreset(TypedDict):
    id: str
    label: str
    gsm: int
    thickness_mm: float  # single leaf (2 printed pages) thickness
    recommended_for: str


PAPER_PRESETS: Dict[str, PaperPreset] = {
    "20lb_bond": {
        "id": "20lb_bond",
        "label": "20 lb Copy / 75 gsm",
        "gsm": 75,
        "thickness_mm": 0.097,
        "recommended_for": "Novels & long classics",
    },
    "24lb_premium": {
        "id": "24lb_premium",
        "label": "24 lb Laser / 90 gsm",
        "gsm": 90,
        "thickness_mm": 0.112,
        "recommended_for": "Everyday crisp books (Recommended)",
    },
    "28lb_cream": {
        "id": "28lb_cream",
        "label": "28 lb Cream Text / 105 gsm",
        "gsm": 105,
        "thickness_mm": 0.128,
        "recommended_for": "Heirloom fiction & gifts",
    },
    "32lb_illustrated": {
        "id": "32lb_illustrated",
        "label": "32 lb Matte / 120 gsm",
        "gsm": 120,
        "thickness_mm": 0.145,
        "recommended_for": "Children's illustrated books",
    },
    "45lb_card": {
        "id": "45lb_card",
        "label": "45 lb Heavy Matte / 165 gsm",
        "gsm": 165,
        "thickness_mm": 0.200,
        "recommended_for": "Picture books & keepsakes",
    },
}


class TrimPreset(TypedDict):
    id: str
    label: str
    sheet_name: str
    sheet_w_mm: float
    sheet_h_mm: float
    page_w_mm: float
    page_h_mm: float
    description: str


TRIM_PRESETS: Dict[str, TrimPreset] = {
    "pocket_a1mini": {
        "id": "pocket_a1mini",
        "label": "Compact Pocket (105 × 155 mm)",
        "sheet_name": "US Letter (8.5×11\") — trimmed",
        "sheet_w_mm": 279.4,
        "sheet_h_mm": 215.9,
        "page_w_mm": 105.0,
        "page_h_mm": 155.0,
        "description": "Fits effortlessly on Bambu Lab A1 mini (180×180 mm) beds with zero split!",
    },
    "digest_letter": {
        "id": "digest_letter",
        "label": "Half-Letter Digest (139.7 × 215.9 mm)",
        "sheet_name": "US Letter (8.5×11\") — 2-up landscape fold",
        "sheet_w_mm": 279.4,
        "sheet_h_mm": 215.9,
        "page_w_mm": 139.7,
        "page_h_mm": 215.9,
        "description": "Classic 5.5×8.5\" trade paperback feel on standard US Letter.",
    },
    "a5_classic": {
        "id": "a5_classic",
        "label": "A5 International (148 × 210 mm)",
        "sheet_name": "A4 (210×297 mm) — 2-up landscape fold",
        "sheet_w_mm": 297.0,
        "sheet_h_mm": 210.0,
        "page_w_mm": 148.0,
        "page_h_mm": 210.0,
        "description": "Standard A4 folded once in half — crisp worldwide sizing.",
    },
    "childrens_square": {
        "id": "childrens_square",
        "label": "Children's Square (139.7 × 139.7 mm)",
        "sheet_name": "US Letter (8.5×11\") — trimmed square fold",
        "sheet_w_mm": 279.4,
        "sheet_h_mm": 215.9,
        "page_w_mm": 139.7,
        "page_h_mm": 139.7,
        "description": "Chunky 5.5×5.5\" board-style format — fits A1 mini beds perfectly!",
    },
}


# Curated Bambu Lab PLA Matte / Basic inspired filament swatch library
FILAMENT_PALETTES: Dict[str, List[Dict[str, str]]] = {
    "heirloom_brass": [
        {"name": "Charcoal Matte", "hex": "#1E222A", "material": "PLA Matte"},
        {"name": "Ivory Cream", "hex": "#F3EBDC", "material": "PLA Matte"},
        {"name": "Antique Brass", "hex": "#C89B3C", "material": "PLA Silk"},
        {"name": "Burgundy Wine", "hex": "#7A2832", "material": "PLA Matte"},
    ],
    "storybook_forest": [
        {"name": "Deep Pine", "hex": "#1F3B2E", "material": "PLA Matte"},
        {"name": "Warm Parchment", "hex": "#F4ECD8", "material": "PLA Matte"},
        {"name": "Terracotta Gold", "hex": "#D4843E", "material": "PLA Matte"},
        {"name": "Sky Mist", "hex": "#6CA0B8", "material": "PLA Matte"},
    ],
    "midnight_cobalt": [
        {"name": "Obsidian Blue", "hex": "#162133", "material": "PLA Matte"},
        {"name": "Silver Mist", "hex": "#DCE2E8", "material": "PLA Basic"},
        {"name": "Royal Cobalt", "hex": "#2E5B9A", "material": "PLA Basic"},
        {"name": "Amber Gold", "hex": "#E3A72F", "material": "PLA Silk"},
    ],
    "pastel_nursery": [
        {"name": "Soft Cream", "hex": "#FAF3E6", "material": "PLA Matte"},
        {"name": "Dusty Rose", "hex": "#C97B84", "material": "PLA Matte"},
        {"name": "Sage Leaf", "hex": "#739E82", "material": "PLA Matte"},
        {"name": "Cocoa Espresso", "hex": "#4A362C", "material": "PLA Matte"},
    ],
}

BRAND_INFO = {
    "name": "OpenBookBinder",
    "short_name": "OBB",
    "domain": "openbookbinder.com",
    "tagline": "Stream it. Listen. Print it. Bind it in 3D.",
    "colors": {
        "obsidian": "#0B0C10",
        "charcoal": "#14161D",
        "surface": "#1C1F29",
        "brass": "#E5A93C",
        "brass_dark": "#B88122",
        "ivory": "#F5F1E8",
        "muted": "#9AA0AC",
        "emerald": "#38B884",
        "coral": "#E06A5E",
    },
}
