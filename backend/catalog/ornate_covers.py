"""Bespoke ornate 3-color vector-precision illustrations for OpenBookBinder (OBB).

Produces crisp, symmetrical, Folio-Society / Penguin-Clothbound-inspired artwork
strictly limited to 3 solid flat filament colors (bg / accent / cream) using
2x supersampled geometric drawing — ZERO muddy scans, ZERO baked-in text,
100% crisp for both the Netflix storefront AND Bambu AMS multi-color 3D printing!
"""

from __future__ import annotations

import math
from typing import Callable, Dict, List, Tuple

from PIL import Image, ImageDraw


def _rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#").strip()
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _poly_star(cx, cy, r_out, r_in, points=8, rot_deg=-90):
    pts = []
    for i in range(points * 2):
        r = r_out if i % 2 == 0 else r_in
        ang = math.radians(rot_deg + i * 180.0 / points)
        pts.append((cx + math.cos(ang) * r, cy + math.sin(ang) * r))
    return pts


def _draw_rosette(d: ImageDraw.ImageDraw, cx, cy, r, petals, color, inner_color):
    for i in range(petals):
        a = math.radians(i * 360.0 / petals)
        px = cx + math.cos(a) * r * 0.56
        py = cy + math.sin(a) * r * 0.56
        pr = r * 0.42
        d.ellipse((px - pr, py - pr, px + pr, py + pr), fill=color)
    d.ellipse((cx - r * 0.34, cy - r * 0.34, cx + r * 0.34, cy + r * 0.34), fill=inner_color)


def _draw_leaf_pair(d: ImageDraw.ImageDraw, x, y, angle_deg, length, width, color):
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    nx, ny = -sa, ca
    pts = [
        (x, y),
        (x + ca * length * 0.45 + nx * width, y + sa * length * 0.45 + ny * width),
        (x + ca * length, y + sa * length),
        (x + ca * length * 0.45 - nx * width, y + sa * length * 0.45 - ny * width),
    ]
    d.polygon(pts, fill=color)


def _draw_laurel_wreath(d: ImageDraw.ImageDraw, cx, cy, r, accent, cream, count=11):
    for side in (-1, 1):
        for i in range(count):
            t = i / float(count - 1)
            ang = math.radians(115 + t * 140) if side == -1 else math.radians(65 - t * 140)
            bx = cx + math.cos(ang) * r
            by = cy + math.sin(ang) * r
            out_a = math.degrees(ang) + (55 if side == -1 else -55)
            in_a = math.degrees(ang) + (-35 if side == -1 else 35)
            col = cream if i % 2 == 0 else accent
            _draw_leaf_pair(d, bx, by, out_a, r * 0.24, r * 0.075, col)
            _draw_leaf_pair(d, bx, by, in_a, r * 0.19, r * 0.06, accent if i % 2 == 0 else cream)
    # Stem arc hints
    d.arc((cx - r, cy - r, cx + r, cy + r), 120, 250, fill=accent, width=max(5, int(r * 0.03)))
    d.arc((cx - r, cy - r, cx + r, cy + r), 290, 420, fill=accent, width=max(5, int(r * 0.03)))


def _draw_gatsby(d: ImageDraw.ImageDraw, w, h, bg, acc, cr):
    cx, cy = w * 0.5, h * 0.58
    # Art Deco fan sunburst rays
    for i in range(-9, 10):
        a = math.radians(i * 9.5 - 90)
        x2 = cx + math.cos(a) * w * 0.62
        y2 = cy + math.sin(a) * h * 0.62
        d.line((cx, cy, x2, y2), fill=acc if i % 2 == 0 else cr, width=8 if i % 2 == 0 else 4)
    # Layered stepped Art Deco arches
    for rad, col in ((w * 0.42, bg), (w * 0.39, acc), (w * 0.355, bg), (w * 0.31, cr), (w * 0.28, bg)):
        d.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=col)
    # Stepped Chrysler-inspired geometric skyline silhouette
    towers = [
        (-0.34, 0.20, 0.09), (-0.24, 0.30, 0.08), (-0.15, 0.40, 0.085),
        (-0.06, 0.52, 0.12),
        (0.06, 0.40, 0.085), (0.15, 0.30, 0.08), (0.25, 0.20, 0.09),
    ]
    base_y = h * 0.72
    for ox, th, tw in towers:
        x0 = cx + ox * w
        d.rectangle((x0, base_y - th * h, x0 + tw * w, base_y), fill=cr if abs(ox) < 0.10 else acc)
        d.rectangle((x0 + 8, base_y - th * h + 16, x0 + tw * w - 8, base_y), fill=bg)
    # Center spire & iconic bright diamond beacon
    d.polygon([(cx, base_y - h * 0.60), (cx + 26, base_y - h * 0.45), (cx - 26, base_y - h * 0.45)], fill=cr)
    d.polygon(_poly_star(cx, h * 0.19, 34, 10, 4, 0), fill=cr)
    d.polygon(_poly_star(cx, h * 0.19, 20, 6, 4, 45), fill=acc)
    # Horizontal bay ripples beneath skyline
    d.rectangle((0, base_y, w, h), fill=bg)
    for k in range(6):
        ry = base_y + 18 + k * 34
        rw = w * (0.86 - k * 0.10)
        d.rectangle((cx - rw * 0.5, ry, cx + rw * 0.5, ry + 11), fill=acc if k % 2 == 0 else cr)
    # Outer geometric fan chevron border at bottom corners
    d.rectangle((w * 0.08, h * 0.06, w * 0.92, h * 0.94), outline=acc, width=7)


def _draw_mobydick(d: ImageDraw.ImageDraw, w, h, bg, acc, cr):
    cx, cy = w * 0.5, h * 0.42
    # Mariner astrolabe ring & compass star
    r = w * 0.36
    for i in range(0, 360, 15):
        a = math.radians(i)
        r0 = r * 0.98 if i % 45 == 0 else r * 1.03
        r1 = r * 1.18 if i % 45 == 0 else r * 1.10
        d.line((cx + math.cos(a) * r0, cy + math.sin(a) * r0, cx + math.cos(a) * r1, cy + math.sin(a) * r1),
               fill=acc, width=8 if i % 45 == 0 else 4)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=cr, width=10)
    d.ellipse((cx - r * 0.86, cy - r * 0.86, cx + r * 0.86, cy + r * 0.86), outline=acc, width=5)
    # Twinkling navigation stars
    for sx, sy, sr in ((0.22, 0.14, 18), (0.78, 0.16, 22), (0.50, 0.10, 26), (0.14, 0.34, 14), (0.86, 0.32, 16)):
        d.polygon(_poly_star(w * sx, h * sy, sr, sr * 0.3, 4), fill=acc if sr < 22 else cr)
    # Iconic breaching white whale tail fluke!
    fluke = [
        (cx - 26, h * 0.62), (cx - 18, h * 0.46),
        (cx - 60, h * 0.38), (cx - 185, h * 0.30), (cx - 125, h * 0.40),
        (cx - 48, h * 0.47), (cx, h * 0.43),
        (cx + 48, h * 0.47), (cx + 125, h * 0.40), (cx + 185, h * 0.30),
        (cx + 60, h * 0.38), (cx + 18, h * 0.46), (cx + 26, h * 0.62),
    ]
    d.polygon(fluke, fill=cr)
    # Bold tail spine accent
    d.polygon([(cx - 10, h * 0.62), (cx, h * 0.44), (cx + 10, h * 0.62)], fill=acc)
    # Water splash plumes
    for side in (-1, 1):
        for dx, dy, rad in ((145, -18, 12), (170, 8, 9), (112, 22, 11)):
            d.ellipse((cx + side * dx - rad, h * 0.56 + dy - rad, cx + side * dx + rad, h * 0.56 + dy + rad), fill=cr)
    # Layered curling ocean waves
    for idx, (wy, amp, col) in enumerate(((0.58, 34, acc), (0.66, 38, cr), (0.74, 32, acc), (0.82, 28, cr), (0.90, 24, bg))):
        pts = [(0, h), (0, h * wy)]
        for k in range(33):
            t = k / 32.0
            x = t * w
            y = h * wy + math.sin(t * math.pi * 4.0 + idx * 1.15) * amp
            pts.append((x, y))
        pts.append((w, h))
        d.polygon(pts, fill=col)
    # Clean bottom dark crest line
    for k in range(3):
        yy = h * (0.83 + k * 0.04)
        d.arc((w * 0.06, yy - 24, w * 0.94, yy + 24), 195, 345, fill=bg if k % 2 == 0 else acc, width=8)


def _draw_sherlock(d: ImageDraw.ImageDraw, w, h, bg, acc, cr):
    cx, cy = w * 0.5, h * 0.42
    # Gothic Baker Street arch framing the mystery
    d.rounded_rectangle((w * 0.14, h * 0.08, w * 0.86, h * 0.88), radius=int(w * 0.36), outline=acc, width=10)
    d.rounded_rectangle((w * 0.18, h * 0.11, w * 0.82, h * 0.85), radius=int(w * 0.32), outline=cr, width=5)
    # Foggy cobblestone lane
    for k in range(5):
        ly = h * (0.71 + k * 0.035)
        lw = w * (0.58 - k * 0.04)
        d.line((cx - lw * 0.5, ly, cx + lw * 0.5, ly), fill=acc if k % 2 == 0 else cr, width=7)
    # Glowing Victorian gas streetlamp behind magnifying glass
    d.rectangle((cx - 10, h * 0.30, cx + 10, h * 0.71), fill=acc)
    d.rectangle((cx - 28, h * 0.68, cx + 28, h * 0.71), fill=acc)
    d.polygon([(cx - 46, h * 0.22), (cx + 46, h * 0.22), (cx + 32, h * 0.33), (cx - 32, h * 0.33)], fill=cr)
    d.polygon([(cx - 56, h * 0.22), (cx, h * 0.15), (cx + 56, h * 0.22)], fill=acc)
    # Giant radiating magnifying glass centerpiece
    mr = w * 0.23
    d.line((cx + mr * 0.66, cy + mr * 0.66, cx + mr * 1.48, cy + mr * 1.48), fill=acc, width=38)
    d.line((cx + mr * 0.66, cy + mr * 0.66, cx + mr * 1.48, cy + mr * 1.48), fill=cr, width=14)
    d.ellipse((cx - mr - 16, cy - mr - 16, cx + mr + 16, cy + mr + 16), fill=acc)
    d.ellipse((cx - mr, cy - mr, cx + mr, cy + mr), fill=bg)
    # Inside lens: stylized keyhole / eye clue + specular sheen
    d.ellipse((cx - mr * 0.52, cy - mr * 0.52, cx + mr * 0.52, cy + mr * 0.52), outline=cr, width=7)
    d.polygon(_poly_star(cx, cy, mr * 0.38, mr * 0.12, 4), fill=cr)
    d.arc((cx - mr * 0.80, cy - mr * 0.80, cx + mr * 0.80, cy + mr * 0.80), 200, 260, fill=cr, width=10)
    # Symmetrical botanical accents at arch base
    for s in (-1, 1):
        _draw_leaf_pair(d, cx + s * w * 0.22, h * 0.78, 225 if s == -1 else -45, 76, 22, acc)
        _draw_leaf_pair(d, cx + s * w * 0.18, h * 0.81, 200 if s == -1 else -20, 62, 18, cr)


def _draw_meditations(d: ImageDraw.ImageDraw, w, h, bg, acc, cr):
    cx, cy = w * 0.5, h * 0.45
    # Classical Stoic radiating solar disc
    for i in range(0, 360, 15):
        a = math.radians(i)
        d.line((cx + math.cos(a) * w * 0.28, cy + math.sin(a) * w * 0.28,
                cx + math.cos(a) * w * 0.44, cy + math.sin(a) * w * 0.44),
               fill=acc, width=7 if i % 30 == 0 else 4)
    # Full laurel wreath
    _draw_laurel_wreath(d, cx, cy, w * 0.34, acc, cr, count=11)
    # Fluted marble Roman column centered cleanly
    pw = w * 0.19
    d.rectangle((cx - pw * 0.78, h * 0.22, cx + pw * 0.78, h * 0.27), fill=cr)
    d.rectangle((cx - pw * 0.65, h * 0.27, cx + pw * 0.65, h * 0.30), fill=acc)
    # Volute scroll capitals
    for s in (-1, 1):
        d.ellipse((cx + s * pw * 0.68 - 22, h * 0.25 - 18, cx + s * pw * 0.68 + 22, h * 0.25 + 26), fill=cr)
        d.ellipse((cx + s * pw * 0.68 - 10, h * 0.25 - 6, cx + s * pw * 0.68 + 10, h * 0.25 + 14), fill=bg)
    # Fluted shaft
    d.rectangle((cx - pw * 0.48, h * 0.30, cx + pw * 0.48, h * 0.68), fill=cr)
    for ox in (-0.28, 0.0, 0.28):
        d.rectangle((cx + pw * ox - 7, h * 0.32, cx + pw * ox + 7, h * 0.66), fill=bg)
    # Stepped pedestal base
    d.rectangle((cx - pw * 0.66, h * 0.68, cx + pw * 0.66, h * 0.72), fill=acc)
    d.rectangle((cx - pw * 0.85, h * 0.72, cx + pw * 0.85, h * 0.77), fill=cr)
    d.rectangle((cx - pw * 1.05, h * 0.77, cx + pw * 1.05, h * 0.82), fill=acc)
    # Bottom crest diamond
    d.polygon([(cx, h * 0.85), (cx + 22, h * 0.89), (cx, h * 0.93), (cx - 22, h * 0.89)], fill=cr)


def _draw_art_of_war(d: ImageDraw.ImageDraw, w, h, bg, acc, cr):
    cx, cy = w * 0.5, h * 0.39
    # Bold crimson rising sun disc behind minimalist peaks
    sr = w * 0.29
    d.ellipse((cx - sr, cy - sr, cx + sr, cy + sr), fill=acc)
    # Concentric tactical rings
    d.ellipse((cx - sr * 1.18, cy - sr * 1.18, cx + sr * 1.18, cy + sr * 1.18), outline=cr, width=6)
    # Minimalist crisp drifting cloud bars
    for lx, ly, lw in ((0.18, 0.28, 0.26), (0.58, 0.22, 0.28), (0.64, 0.37, 0.24)):
        d.rounded_rectangle((w * lx, h * ly, w * (lx + lw), h * ly + 18), radius=9, fill=cr)
    # Layered sharp mountain range silhouettes
    d.polygon([(0, h * 0.78), (w * 0.26, h * 0.44), (w * 0.50, h * 0.68), (w * 0.74, h * 0.40), (w, h * 0.78)], fill=bg)
    d.polygon([(0, h * 0.80), (w * 0.26, h * 0.44), (w * 0.32, h * 0.52), (w * 0.20, h * 0.54), (w * 0.08, h * 0.80)], fill=cr)
    d.polygon([(w * 0.56, h * 0.74), (w * 0.74, h * 0.40), (w * 0.81, h * 0.52), (w * 0.70, h * 0.55), (w * 0.62, h * 0.74)], fill=cr)
    # Crossed geometric diagonal banners / tactical seal diamond below
    d.line((cx - 120, h * 0.62, cx + 120, h * 0.90), fill=cr, width=10)
    d.line((cx + 120, h * 0.62, cx - 120, h * 0.90), fill=cr, width=10)
    d.polygon([(cx, h * 0.66), (cx + 58, h * 0.76), (cx, h * 0.86), (cx - 58, h * 0.76)], fill=acc, outline=cr)
    d.polygon([(cx, h * 0.70), (cx + 34, h * 0.76), (cx, h * 0.82), (cx - 34, h * 0.76)], fill=bg)
    d.ellipse((cx - 12, h * 0.76 - 12, cx + 12, h * 0.76 + 12), fill=cr)


def _draw_willows(d: ImageDraw.ImageDraw, w, h, bg, acc, cr):
    cx = w * 0.5
    # Glowing moon over river
    d.ellipse((cx - w * 0.16, h * 0.12, cx + w * 0.16, h * 0.12 + w * 0.32), fill=cr)
    # Hanging symmetrical weeping willow curtains
    for side in (-1, 1):
        for k in range(7):
            bx = cx + side * (w * 0.11 + k * w * 0.056)
            by_end = h * (0.48 + (k % 3) * 0.09)
            d.line((cx + side * w * 0.48, h * 0.04, bx, h * 0.16), fill=acc, width=7)
            d.line((bx, h * 0.16, bx, by_end), fill=acc if k % 2 == 0 else cr, width=5)
            for yy in range(int(h * 0.20), int(by_end), 32):
                _draw_leaf_pair(d, bx, yy, 125 if side == -1 else 55, 28, 9, cr if k % 2 == 0 else acc)
    # Calm riverbank horizon & reeds
    for ry, col in ((0.64, acc), (0.71, cr), (0.79, acc), (0.87, cr)):
        pts = [(0, h * ry)]
        for k in range(25):
            t = k / 24.0
            pts.append((t * w, h * ry + math.sin(t * math.pi * 3.0 + ry * 10) * 14))
        pts.extend([(w, h), (0, h)])
        d.polygon(pts, fill=col)
    # Sweet wooden rowboat silhouette gliding center
    boat = [(cx - 140, h * 0.62), (cx + 140, h * 0.62), (cx + 100, h * 0.69), (cx - 100, h * 0.69)]
    d.polygon(boat, fill=bg)
    d.line((cx - 120, h * 0.64, cx + 120, h * 0.64), fill=cr, width=6)
    d.line((cx - 30, h * 0.60, cx + 95, h * 0.72), fill=cr, width=8)


def _draw_time_machine(d: ImageDraw.ImageDraw, w, h, bg, acc, cr):
    cx, cy = w * 0.5, h * 0.48
    # Orbit ellipses
    for ang_deg, col in ((28, acc), (-28, cr)):
        r = w * 0.42
        pts = []
        for i in range(65):
            t = i * 2 * math.pi / 64.0
            lx, ly = math.cos(t) * r, math.sin(t) * r * 0.36
            a = math.radians(ang_deg)
            rx = lx * math.cos(a) - ly * math.sin(a)
            ry = lx * math.sin(a) + ly * math.cos(a)
            pts.append((cx + rx, cy + ry))
        d.line(pts, fill=col, width=7)
    # Outer ornate brass clock dial
    r_out = w * 0.34
    d.ellipse((cx - r_out, cy - r_out, cx + r_out, cy + r_out), fill=bg, outline=acc, width=14)
    d.ellipse((cx - r_out * 0.85, cy - r_out * 0.85, cx + r_out * 0.85, cy + r_out * 0.85), outline=cr, width=5)
    # 12 crisp Roman-style dial ticks
    for i in range(12):
        a = math.radians(i * 30 - 90)
        r0 = r_out * (0.68 if i % 3 == 0 else 0.74)
        r1 = r_out * 0.83
        d.line((cx + math.cos(a) * r0, cy + math.sin(a) * r0, cx + math.cos(a) * r1, cy + math.sin(a) * r1),
               fill=cr if i % 3 == 0 else acc, width=10 if i % 3 == 0 else 6)
    # Inner gear teeth rosette
    _draw_rosette(d, cx, cy, r_out * 0.42, 12, acc, bg)
    # Dramatic clock hands
    d.line((cx, cy, cx - r_out * 0.36, cy - r_out * 0.44), fill=cr, width=14)
    d.line((cx, cy, cx + r_out * 0.56, cy - r_out * 0.24), fill=cr, width=10)
    d.ellipse((cx - 22, cy - 22, cx + 22, cy + 22), fill=acc)
    d.ellipse((cx - 9, cy - 9, cx + 9, cy + 9), fill=bg)
    # Celestial corner stars
    for sx, sy, sr in ((0.16, 0.14, 20), (0.84, 0.16, 22), (0.16, 0.84, 18), (0.84, 0.82, 20)):
        d.polygon(_poly_star(w * sx, h * sy, sr, sr * 0.3, 4), fill=cr)


def _draw_secret_garden(d: ImageDraw.ImageDraw, w, h, bg, acc, cr):
    cx = w * 0.5
    # Ornate arched iron garden doorway
    d.rounded_rectangle((w * 0.18, h * 0.14, w * 0.82, h * 0.86), radius=int(w * 0.32), outline=cr, width=10)
    d.rounded_rectangle((w * 0.22, h * 0.18, w * 0.78, h * 0.86), radius=int(w * 0.28), outline=acc, width=6)
    # Delicate wrought-iron vertical bars inside arch
    for ox in (-0.20, -0.10, 0.0, 0.10, 0.20):
        d.line((cx + ox * w, h * 0.22, cx + ox * w, h * 0.86), fill=cr, width=5)
    # Ornate symmetrical blooming roses around arch!
    for rx, ry, rr in ((0.20, 0.32, 34), (0.80, 0.32, 34), (0.16, 0.52, 42), (0.84, 0.52, 42), (0.50, 0.12, 40), (0.28, 0.18, 28), (0.72, 0.18, 28)):
        _draw_rosette(d, w * rx, h * ry, rr, 6, acc, cr)
        _draw_leaf_pair(d, w * rx, h * ry, 160 if rx < 0.5 else 20, rr * 1.4, rr * 0.45, cr)
    # Center antique skeleton key medallion!
    d.ellipse((cx - 72, h * 0.42 - 72, cx + 72, h * 0.42 + 72), fill=bg, outline=cr, width=8)
    d.ellipse((cx - 28, h * 0.42 - 28, cx + 28, h * 0.42 + 28), outline=acc, width=12)
    d.rectangle((cx - 8, h * 0.42 + 26, cx + 8, h * 0.70), fill=acc)
    d.rectangle((cx + 8, h * 0.62, cx + 38, h * 0.64), fill=acc)
    d.rectangle((cx + 8, h * 0.66, cx + 28, h * 0.68), fill=acc)


def _draw_jungle_book(d: ImageDraw.ImageDraw, w, h, bg, acc, cr):
    cx, cy = w * 0.5, h * 0.40
    # Warm golden jungle sun behind lotus/temple silhouette
    sr = w * 0.30
    d.ellipse((cx - sr, cy - sr, cx + sr, cy + sr), fill=acc)
    # Stylized geometric lotus/temple crown
    for i in range(-3, 4):
        a = math.radians(-90 + i * 24)
        _draw_leaf_pair(d, cx, h * 0.66, math.degrees(a), w * 0.28, 22, cr if i % 2 == 0 else bg)
    # Stepped ancient jungle ruins silhouette at base
    d.rectangle((cx - w * 0.32, h * 0.70, cx + w * 0.32, h * 0.76), fill=bg)
    d.rectangle((cx - w * 0.24, h * 0.62, cx + w * 0.24, h * 0.70), fill=bg)
    d.rectangle((cx - w * 0.14, h * 0.52, cx + w * 0.14, h * 0.62), fill=bg)
    d.rounded_rectangle((cx - 28, h * 0.57, cx + 28, h * 0.76), radius=28, fill=acc)
    # Framing lush tropical palm fronds sweeping from left & right edges!
    for side in (-1, 1):
        for fy, ang, ln in ((0.18, 20, 200), (0.34, 10, 180), (0.52, -5, 165), (0.72, -18, 175)):
            base_x = 0 if side == -1 else w
            base_y = h * fy
            a_deg = ang if side == -1 else (180 - ang)
            _draw_leaf_pair(d, base_x, base_y, a_deg, ln, 38, cr if int(fy * 10) % 2 == 0 else acc)
            _draw_leaf_pair(d, base_x, base_y + 38, a_deg + (16 if side == -1 else -16), ln * 0.85, 28, bg)


def _draw_jane_eyre(d: ImageDraw.ImageDraw, w, h, bg, acc, cr):
    cx = w * 0.5
    # Pointed gothic lancet window
    pts_outer = [(w * 0.18, h * 0.82), (w * 0.18, h * 0.38), (cx, h * 0.10), (w * 0.82, h * 0.38), (w * 0.82, h * 0.82)]
    d.polygon(pts_outer, outline=acc, fill=bg)
    for off, col in ((0, acc), (18, cr)):
        pts = [(w * 0.18 + off, h * 0.82 - off), (w * 0.18 + off, h * 0.38), (cx, h * 0.10 + off * 1.4), (w * 0.82 - off, h * 0.38), (w * 0.82 - off, h * 0.82 - off)]
        d.line(pts + [pts[0]], fill=col, width=8 if off == 0 else 5)
    # Moonlit moor hills inside window
    d.ellipse((cx - 56, h * 0.28, cx + 56, h * 0.28 + 112), fill=cr)
    d.polygon([(w * 0.22, h * 0.78), (w * 0.42, h * 0.56), (w * 0.62, h * 0.66), (w * 0.78, h * 0.54), (w * 0.78, h * 0.78)], fill=acc)
    # Gothic mullions
    d.line((cx, h * 0.18, cx, h * 0.78), fill=bg, width=10)
    d.line((w * 0.22, h * 0.52, w * 0.78, h * 0.52), fill=bg, width=10)
    # Symmetrical glowing candle sconces at bottom corners
    for s in (-1, 1):
        kx = cx + s * w * 0.30
        d.rectangle((kx - 14, h * 0.66, kx + 14, h * 0.82), fill=cr)
        d.polygon([(kx, h * 0.56), (kx + 18, h * 0.64), (kx, h * 0.67), (kx - 18, h * 0.64)], fill=acc)
        _draw_rosette(d, cx + s * w * 0.28, h * 0.28, 28, 6, cr, acc)


def _draw_dorian_gray(d: ImageDraw.ImageDraw, w, h, bg, acc, cr):
    cx, cy = w * 0.5, h * 0.48
    # Elaborate baroque oval portrait frame
    for rx, ry, col in ((w * 0.38, h * 0.40, acc), (w * 0.33, h * 0.35, bg), (w * 0.30, h * 0.32, cr), (w * 0.27, h * 0.29, bg)):
        d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=col)
    # Ornate crown & bottom acanthus medallions
    _draw_rosette(d, cx, h * 0.11, 38, 8, acc, cr)
    _draw_rosette(d, cx, h * 0.86, 36, 8, acc, cr)
    for s in (-1, 1):
        _draw_leaf_pair(d, cx + s * w * 0.34, cy - 60, 210 if s == -1 else -30, 88, 24, cr)
        _draw_leaf_pair(d, cx + s * w * 0.34, cy + 60, 150 if s == -1 else 30, 88, 24, cr)
    # Dramatic diagonal reflection crack + classic cameo silhouette inside oval
    d.ellipse((cx - 48, cy - 88, cx + 48, cy + 16), fill=cr)
    d.polygon([(cx - 88, cy + 140), (cx - 56, cy + 28), (cx + 56, cy + 28), (cx + 88, cy + 140)], fill=cr)
    d.line((cx - 95, cy - 120, cx + 28, cy + 10, cx - 22, cy + 85, cx + 92, cy + 165), fill=acc, width=10)
    d.polygon(_poly_star(cx, cy - 140, 26, 8, 4), fill=acc)


def _draw_peter_pan(d: ImageDraw.ImageDraw, w, h, bg, acc, cr):
    cx = w * 0.5
    # Giant glowing crescent moon + "second star to the right"
    d.ellipse((w * 0.18, h * 0.10, w * 0.62, h * 0.10 + w * 0.44), fill=acc)
    d.ellipse((w * 0.30, h * 0.06, w * 0.74, h * 0.06 + w * 0.44), fill=bg)
    d.polygon(_poly_star(w * 0.72, h * 0.22, 46, 13, 4), fill=cr)
    for sx, sy, sr in ((0.22, 0.24, 16), (0.80, 0.38, 18), (0.14, 0.44, 14), (0.58, 0.16, 14), (0.84, 0.12, 12)):
        d.polygon(_poly_star(w * sx, h * sy, sr, sr * 0.32, 4), fill=cr if sr > 14 else acc)
    # Magical flying pirate galleon silhouette over cloud banks!
    hull = [(cx - 120, h * 0.64), (cx + 120, h * 0.64), (cx + 84, h * 0.72), (cx - 90, h * 0.72)]
    d.polygon(hull, fill=cr)
    for mx, mh in ((-46, 0.46), (12, 0.40), (68, 0.49)):
        d.line((cx + mx, h * 0.64, cx + mx, h * mh), fill=acc, width=7)
        d.polygon([(cx + mx, h * mh + 10), (cx + mx + 44, h * (mh + 0.08)), (cx + mx - 24, h * (mh + 0.14))], fill=cr)
    # Sweeping connected storybook cloud bank at bottom
    d.rectangle((0, h * 0.80, w, h), fill=cr)
    for px, py, rad in ((0.14, 0.78, 96), (0.34, 0.75, 112), (0.54, 0.79, 98), (0.74, 0.74, 118), (0.92, 0.78, 92)):
        d.ellipse((w * px - rad, h * py - rad, w * px + rad, h * py + rad), fill=cr)
    d.rectangle((0, h * 0.88, w, h), fill=acc)
    for px, py, rad in ((0.18, 0.88, 78), (0.44, 0.85, 88), (0.68, 0.89, 82), (0.88, 0.86, 74)):
        d.ellipse((w * px - rad, h * py - rad, w * px + rad, h * py + rad), fill=acc)


def _draw_christmas_carol(d: ImageDraw.ImageDraw, w, h, bg, acc, cr):
    cx, cy = w * 0.5, h * 0.48
    # Falling bold geometric snowflakes
    for sx, sy, sr in ((0.16, 0.14, 24), (0.84, 0.16, 22), (0.14, 0.80, 26), (0.86, 0.78, 22), (0.50, 0.10, 18)):
        for deg in (0, 60, 120):
            a = math.radians(deg)
            d.line((w * sx - math.cos(a) * sr, h * sy - math.sin(a) * sr,
                    w * sx + math.cos(a) * sr, h * sy + math.sin(a) * sr), fill=cr, width=6)
    # Rich symmetrical holly & pine wreath
    _draw_laurel_wreath(d, cx, cy, w * 0.34, acc, cr, count=12)
    # Holly berries dotted around wreath
    for i in range(0, 360, 45):
        a = math.radians(i)
        bx, by = cx + math.cos(a) * w * 0.34, cy + math.sin(a) * w * 0.34
        d.ellipse((bx - 13, by - 13, bx + 13, by + 13), fill=cr)
    # Glowing Victorian pillar candle inside wreath!
    d.ellipse((cx - 72, cy + 72, cx + 72, cy + 104), fill=acc)
    d.rectangle((cx - 32, cy - 30, cx + 32, cy + 84), fill=cr)
    d.line((cx, cy - 30, cx, cy - 52), fill=acc, width=5)
    # Layered warm glowing flame
    d.polygon([(cx, cy - 122), (cx + 32, cy - 62), (cx, cy - 46), (cx - 32, cy - 62)], fill=acc)
    d.polygon([(cx, cy - 102), (cx + 15, cy - 64), (cx, cy - 54), (cx - 15, cy - 64)], fill=cr)
    # Crisp ribbon bow at bottom of wreath
    d.polygon([(cx, h * 0.80), (cx - 90, h * 0.74), (cx - 66, h * 0.86)], fill=acc)
    d.polygon([(cx, h * 0.80), (cx + 90, h * 0.74), (cx + 66, h * 0.86)], fill=acc)
    d.ellipse((cx - 18, h * 0.80 - 18, cx + 18, h * 0.80 + 18), fill=cr)


def _draw_zarathustra(d: ImageDraw.ImageDraw, w, h, bg, acc, cr):
    cx, cy = w * 0.5, h * 0.34
    # Blazing geometric solar mandala
    for i in range(0, 360, 15):
        a = math.radians(i)
        ln = w * (0.42 if i % 30 == 0 else 0.30)
        d.line((cx + math.cos(a) * w * 0.14, cy + math.sin(a) * w * 0.14,
                cx + math.cos(a) * ln, cy + math.sin(a) * ln),
               fill=acc if i % 30 == 0 else cr, width=10 if i % 30 == 0 else 5)
    d.ellipse((cx - w * 0.15, cy - w * 0.15, cx + w * 0.15, cy + w * 0.15), fill=cr)
    d.ellipse((cx - w * 0.08, cy - w * 0.08, cx + w * 0.08, cy + w * 0.08), fill=acc)
    # Minimalist soaring eagle silhouette above peak
    eagle = [(cx - 110, h * 0.48), (cx - 42, h * 0.43), (cx, h * 0.49), (cx + 42, h * 0.43),
             (cx + 110, h * 0.48), (cx + 50, h * 0.50), (cx, h * 0.55), (cx - 50, h * 0.50)]
    d.polygon(eagle, fill=bg)
    d.line(eagle + [eagle[0]], fill=cr, width=5)
    # Towering alpine peaks in crisp geometric facets
    d.polygon([(0, h), (w * 0.28, h * 0.58), (w * 0.52, h * 0.80), (w * 0.72, h * 0.54), (w, h)], fill=cr)
    d.polygon([(0, h), (w * 0.28, h * 0.58), (w * 0.32, h * 0.76), (w * 0.20, h)], fill=acc)
    d.polygon([(w * 0.36, h), (w * 0.50, h * 0.62), (w * 0.72, h * 0.54), (w * 0.68, h * 0.84), (w * 0.60, h)], fill=bg)
    d.polygon([(w * 0.50, h * 0.62), (w * 0.72, h * 0.54), (w * 0.62, h * 0.72)], fill=acc)


def _draw_romeo_juliet(d: ImageDraw.ImageDraw, w, h, bg, acc, cr):
    cx = w * 0.5
    # Romantic Verona gothic balcony arch
    d.rounded_rectangle((w * 0.16, h * 0.10, w * 0.84, h * 0.88), radius=int(w * 0.34), outline=acc, width=10)
    d.rounded_rectangle((w * 0.21, h * 0.14, w * 0.79, h * 0.88), radius=int(w * 0.29), outline=cr, width=5)
    # Crescent moon inside arch top
    d.ellipse((cx - 54, h * 0.20, cx + 54, h * 0.20 + 108), fill=cr)
    d.ellipse((cx - 26, h * 0.17, cx + 82, h * 0.17 + 108), fill=bg)
    # Balcony railing balustrade
    d.rectangle((w * 0.21, h * 0.56, w * 0.79, h * 0.59), fill=acc)
    d.rectangle((w * 0.21, h * 0.74, w * 0.79, h * 0.78), fill=acc)
    for ox in (-0.22, -0.11, 0.0, 0.11, 0.22):
        d.rectangle((cx + ox * w - 7, h * 0.59, cx + ox * w + 7, h * 0.74), fill=cr)
    # Dramatic twin blooming roses + crossed geometric thorns
    _draw_rosette(d, cx - 80, h * 0.45, 42, 6, acc, cr)
    _draw_rosette(d, cx + 80, h * 0.45, 42, 6, cr, acc)
    for s in (-1, 1):
        _draw_leaf_pair(d, cx + s * 110, h * 0.48, 220 if s == -1 else -40, 74, 20, acc)
        _draw_leaf_pair(d, cx + s * 90, h * 0.78, 150 if s == -1 else 30, 70, 20, cr)
    # Central heart/star medallion beneath balcony
    d.polygon(_poly_star(cx, h * 0.45, 24, 8, 4), fill=cr)
    _draw_rosette(d, cx, h * 0.84, 30, 6, acc, cr)


_DRAWERS: Dict[str, Callable] = {
    "gb-64317": _draw_gatsby,
    "gb-2701": _draw_mobydick,
    "gb-1661": _draw_sherlock,
    "gb-2680": _draw_meditations,
    "gb-132": _draw_art_of_war,
    "gb-289": _draw_willows,
    "gb-35": _draw_time_machine,
    "gb-113": _draw_secret_garden,
    "gb-236": _draw_jungle_book,
    "gb-1260": _draw_jane_eyre,
    "gb-174": _draw_dorian_gray,
    "gb-16": _draw_peter_pan,
    "gb-46": _draw_christmas_carol,
    "gb-1998": _draw_zarathustra,
    "gb-1513": _draw_romeo_juliet,
}


def has_ornate_illustration(book_id: str) -> bool:
    return book_id in _DRAWERS


def pick_ornate_for_book(book) -> str:
    """Smartly match ANY of the 1,050+ books to the richest matching ornate 3-color illustration."""
    import re

    if book.id in _DRAWERS:
        return book.id
    text = f"{book.title} {' '.join(book.genres or [])} {book.description or ''}".lower()

    def has_word(*words: str) -> bool:
        return any(re.search(rf"\b{re.escape(w)}\b", text) for w in words)

    # Cozy children's picture books / Beatrix Potter never get whales or gothic mansions
    is_picture = (
        any("picture" in g.lower() for g in (book.genres or []))
        or has_word("bunny", "rabbit", "hedgehog", "squirrel", "duck", "mice", "mouse", "kitten", "puppy", "nursery")
    )
    if is_picture:
        if has_word("duck", "pond", "river", "willow", "frog", "brook", "lake"):
            return "gb-289"
        if has_word("moon", "star", "night", "mother goose", "nursery", "sleep", "bedtime", "dream", "owl"):
            return "gb-16"
        if has_word("aesop", "fable", "jungle", "lion", "tiger", "fox", "bear", "wolf"):
            return "gb-236"
        if has_word("christmas", "winter", "snow", "holiday", "santa"):
            return "gb-46"
        return "gb-113"

    if has_word("sea", "ocean", "whale", "ship", "pirate", "voyage", "sailor", "mariner", "navy"):
        return "gb-2701"
    if has_word("garden", "rose", "flower", "botanical", "blossom", "meadow"):
        return "gb-113"
    if has_word("christmas", "winter", "snow", "holiday", "carol", "santa"):
        return "gb-46"
    if has_word("jungle", "tiger", "wolf", "lion", "fable", "aesop", "safari", "elephant"):
        return "gb-236"
    if has_word("river", "willow", "duck", "pond", "lake", "brook", "frog", "boat"):
        return "gb-289"
    if has_word("moon", "star", "night", "mother goose", "nursery", "sleep", "bedtime", "dream", "owl", "sky"):
        return "gb-16"
    if has_word("time", "clock", "science", "machine", "future", "space", "mars", "planet", "astronomy"):
        return "gb-35"
    if has_word("mystery", "detective", "murder", "crime", "clue", "police", "spy"):
        return "gb-1661"
    if has_word("war", "battle", "sword", "army", "soldier", "knight", "military", "history", "empire", "strategy"):
        return "gb-132"
    if has_word("philosophy", "rome", "greek", "republic", "ethics", "stoic", "wisdom", "essay", "plato", "seneca"):
        return "gb-2680"
    if has_word("love", "romance", "marriage", "bride", "heart", "sonnet", "verse", "poet", "romeo", "juliet"):
        return "gb-1513"
    if has_word("gothic", "ghost", "haunt", "castle", "manor", "horror", "terror", "vampire"):
        return "gb-1260"
    if has_word("portrait", "mirror", "beauty", "vanity", "theater", "drama", "play", "comedy", "tragedy"):
        return "gb-174"
    if has_word("jazz", "city", "york", "america", "wealth", "society", "modern"):
        return "gb-64317"
    if has_word("mountain", "eagle", "dawn", "sun", "journey", "quest", "pilgrim", "spirit"):
        return "gb-1998"
    # Deterministic rich fallback rotation (NEVER a bare empty circle!)
    pool = list(_DRAWERS.keys())
    return pool[sum(ord(c) for c in book.id) % len(pool)]


def render_ornate_illustration(
    book_id: str,
    palette_hex: List[str],
    size: Tuple[int, int] = (540, 640),
) -> Image.Image:
    """Render a crisp 2x supersampled flat 3-color illustration for `book_id`."""
    tw, th = size
    sw, sh = tw * 2, th * 2
    bg = _rgb(palette_hex[0])
    acc = _rgb(palette_hex[1] if len(palette_hex) >= 3 else palette_hex[-1])
    cr = _rgb(palette_hex[-1])

    img = Image.new("RGB", (sw, sh), bg)
    draw = ImageDraw.Draw(img)
    fn = _DRAWERS.get(book_id)
    if fn:
        fn(draw, sw, sh, bg, acc, cr)
    return img.resize((tw, th), Image.Resampling.LANCZOS)
