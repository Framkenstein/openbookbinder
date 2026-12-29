"""Smart multi-color image quantizer for AMS / MMU 3D-printed book covers.

Prepares any front/back/spine cover image (generated artwork OR user upload)
for crisp multi-color FDM printing on Bambu Lab AMS / AMS Lite / Prusa MMU:
- Supports 2 to 8 filament colors.
- Locks to a user/Bambu filament palette OR auto-extracts dominant colors.
- Removes noisy single-pixel speckles below printable feature threshold.
- Returns integer label maps (0..K-1) aligned to filament slot indices.
"""

from __future__ import annotations

import base64
import io
from typing import List, Optional, Tuple

import numpy as np
from PIL import Image


def hex_to_rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#").strip()
    if len(h) != 6:
        return (28, 32, 42)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def rgb_to_hex(rgb: Tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(int(rgb[0]), int(rgb[1]), int(rgb[2]))


def decode_data_url_image(data_url: str) -> Optional[Image.Image]:
    """Decode base64 data URL (from drag-drop cover upload) to RGB PIL Image."""
    try:
        if "," in data_url:
            _, b64 = data_url.split(",", 1)
        else:
            b64 = data_url
        raw = base64.b64decode(b64)
        return Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception:
        return None


def _majority_despeckle(labels: np.ndarray, iterations: int = 1) -> np.ndarray:
    """Replace isolated 1-pixel speckles with their dominant 4-neighbor label."""
    out = labels.copy()
    h, w = out.shape
    for _ in range(iterations):
        nxt = out.copy()
        if h >= 3 and w >= 3:
            up = out[:-2, 1:-1]
            dn = out[2:, 1:-1]
            lf = out[1:-1, :-2]
            rt = out[1:-1, 2:]
            ctr = out[1:-1, 1:-1]
            # Isolated pixel where none of 4 cardinal neighbors match center
            isolated = (ctr != up) & (ctr != dn) & (ctr != lf) & (ctr != rt)
            # Pick most common neighbor among (up, dn, lf, rt) simply: up if up==dn or up==lf else dn
            replacement = np.where((up == dn) | (up == lf) | (up == rt), up, dn)
            nxt[1:-1, 1:-1] = np.where(isolated, replacement, ctr)
        out = nxt
    return out


def extract_palette(images: List[Image.Image], num_colors: int = 4) -> List[str]:
    """Extract clean, high-contrast dominant hex colors across front/back/spine."""
    thumbs = [im.convert("RGB").resize((120, 120), Image.Resampling.BILINEAR) for im in images]
    strip = Image.new("RGB", (120 * len(thumbs), 120))
    for i, t in enumerate(thumbs):
        strip.paste(t, (120 * i, 0))
    quant = strip.quantize(colors=num_colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    pal = quant.getpalette() or []
    colors: List[str] = []
    for i in range(num_colors):
        if 3 * i + 2 < len(pal):
            colors.append(rgb_to_hex((pal[3 * i], pal[3 * i + 1], pal[3 * i + 2])))
    while len(colors) < num_colors:
        colors.append("#C89B3C")
    return colors[:num_colors]


def quantize_to_palette(
    img: Image.Image,
    palette_hex: List[str],
    grid_w: int,
    grid_h: int,
    flip_x: bool = False,
) -> Tuple[np.ndarray, Image.Image]:
    """Map an image to nearest colors in `palette_hex` at print-cell resolution.

    Args:
        img: Source RGB PIL image.
        palette_hex: Ordered filament colors (slot 0 = primary/background).
        grid_w, grid_h: Output label matrix dimensions (pixels -> greedy-meshed mm).
        flip_x: Mirror horizontally for face-down printing on build plate!

    Returns:
        (label_map[grid_h, grid_w] uint8, preview_image RGB)
    """
    src = img.convert("RGB")
    if flip_x:
        src = src.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    resized = src.resize((grid_w, grid_h), Image.Resampling.LANCZOS)
    arr = np.asarray(resized, dtype=np.float32)  # (H, W, 3)

    pal_rgb = np.asarray([hex_to_rgb(c) for c in palette_hex], dtype=np.float32)  # (K, 3)
    # Per-color distance loop uses minimal RAM instead of a 133+ MB 4D broadcast array.
    best_dist = np.full((grid_h, grid_w), np.inf, dtype=np.float32)
    labels = np.zeros((grid_h, grid_w), dtype=np.uint8)
    for idx in range(len(pal_rgb)):
        c = pal_rgb[idx]
        d = (
            ((arr[:, :, 0] - c[0]) * 0.299) ** 2
            + ((arr[:, :, 1] - c[1]) * 0.587) ** 2
            + ((arr[:, :, 2] - c[2]) * 0.114) ** 2
        )
        better = d < best_dist
        best_dist[better] = d[better]
        labels[better] = idx
    del arr, best_dist
    labels = _majority_despeckle(labels, iterations=1)

    # Preview image (un-mirrored for easy human viewing on the site)
    preview_rgb = pal_rgb[labels].astype(np.uint8)
    preview_im = Image.fromarray(preview_rgb, mode="RGB")
    if flip_x:
        preview_im = preview_im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return labels, preview_im
