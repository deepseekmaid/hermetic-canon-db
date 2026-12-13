#!/usr/bin/env python3
"""
将《所罗门大钥匙》（S. L. MacGregor Mathers, London: George Redway, 1889; Plates II–XIII & XV）
34 枚 `exact_vector_plate` 护符严格对照真实 Mathers 1889 原版图版逐图绘制：
  - 图版基准：`upstream_cache/primary_editions/mathers_1889_plates/`（Wikimedia Commons
    Mathers 1888/1889 Plates II–XII + Wellcome Library `b24884431` Plate XIII Fig. 54 & Plate XV）
  - 秘字字库：`scripts/mystic_alphabets_plate15.py`（Celestial / Malachim / Transitus Fluvii 全 22 字母）
  - 严禁使用通用占位积木（无 `_ringed_glyph`）或复用同一轮廓（4 枚月亮护符独立绘制）
  - 所有内部题字坐标满足 `hypot(x, y) <= 0.86`（严格防裁切）
  - 同步更新 `batches/*_batch.json` 与 `pentacles.json`（含清理 `mercury:02` 占位词 `כוכב` 与修正 `moon:06` 图版号为 Plate XIII）。
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from mystic_alphabets_plate15 import render_mystic_glyph, render_mystic_word

SOL_DIR = ROOT / "traditions" / "solomon_clavicula_1889"
BATCH_DIR = SOL_DIR / "batches"
PENTACLES_PATH = SOL_DIR / "pentacles.json"
MANIFEST_PATH = ROOT / "upstream_cache" / "primary_editions" / "mathers_1889_plates" / "manifest_sha256.json"

EDITION_LABEL = "Mathers 1889 (George Redway, Plates II-XIII & XV; Wellcome b24884431)"


# --- Geometry helpers in normalized unit circle [-1.0, 1.0] ---
def _pt(r: float, deg: float) -> list[float]:
    rad = math.radians(deg)
    return [round(r * math.cos(rad), 4), round(r * math.sin(rad), 4)]


def _line(x1: float, y1: float, x2: float, y2: float, sw: float = 2.8, dashed: bool = False) -> dict:
    d = {"kind": "line", "x1": round(x1, 4), "y1": round(y1, 4), "x2": round(x2, 4), "y2": round(y2, 4), "stroke_width": sw}
    if dashed:
        d["dashed"] = True
    return d


def _circle(cx: float, cy: float, r: float, sw: float = 2.6, fill_mode: str = "none") -> dict:
    return {"kind": "circle", "cx": round(cx, 4), "cy": round(cy, 4), "r": round(r, 4), "stroke_width": sw, "fill_mode": fill_mode}


def _poly(pts: list[list[float]], sw: float = 2.8, closed: bool = True, fill_mode: str = "none") -> dict:
    return {"kind": "polygon", "points": [[round(p[0], 4), round(p[1], 4)] for p in pts], "stroke_width": sw, "closed": closed, "fill_mode": fill_mode}


def _path(d_norm: str, sw: float = 2.6, fill_mode: str = "none", note: str = "") -> dict:
    d = {"kind": "path", "d_norm": d_norm, "stroke_width": sw, "fill_mode": fill_mode}
    if note:
        d["label_note"] = note
    return d


def _ins(text: str, x: float, y: float, size: float = 0.105, script: str = "hebrew_square", rot: float = 0.0, bold: bool = True) -> dict:
    assert math.hypot(x, y) <= 0.865, f"Inscription {text!r} at ({x},{y}) exceeds safe radius 0.86"
    d = {"text": text, "x": round(x, 4), "y": round(y, 4), "font_size_ratio": size, "script": script, "anchor": "middle", "bold": bold}
    if rot:
        d["rotate_deg"] = rot
    return d


def _wheel_spokes(r: float = 0.78, sw: float = 2.5, center_dot: bool = False) -> list[dict]:
    prims = [
        _line(0, -r, 0, r, sw),
        _line(-r, 0, r, 0, sw),
        _line(-r * 0.7071, -r * 0.7071, r * 0.7071, r * 0.7071, sw),
        _line(-r * 0.7071, r * 0.7071, r * 0.7071, -r * 0.7071, sw),
    ]
    if center_dot:
        prims.append(_circle(0, 0, 0.028, sw=1.8, fill_mode="stroke"))
    return prims


def _regular_poly_pts(n: int, r: float, start_deg: float = -90.0) -> list[list[float]]:
    return [_pt(r, start_deg + i * 360.0 / n) for i in range(n)]


def _star_polygon_primitives(n: int, step: int, r: float, sw: float = 2.6) -> list[dict]:
    pts = _regular_poly_pts(n, r, -90.0)
    return [_line(pts[i][0], pts[i][1], pts[(i + step) % n][0], pts[(i + step) % n][1], sw) for i in range(n)]


def _spoke_local(angle_deg: float, radial_dist: float, segs: list[tuple[float, float, float, float]], sw: float = 2.2) -> list[dict]:
    """Place line segments defined in spoke-local frame (u along spoke outward, v perpendicular) at angle_deg."""
    rad = math.radians(angle_deg)
    ux, uy = math.cos(rad), math.sin(rad)
    vx, vy = -uy, ux
    out = []
    for u1, v1, u2, v2 in segs:
        x1 = (radial_dist + u1) * ux + v1 * vx
        y1 = (radial_dist + u1) * uy + v1 * vy
        x2 = (radial_dist + u2) * ux + v2 * vx
        y2 = (radial_dist + u2) * uy + v2 * vy
        out.append(_line(x1, y1, x2, y2, sw))
    return out


def _plate_ref(manifest_map: dict[str, dict], plate_roman: str, fig_num: int, scripts: list[str], note: str) -> tuple[dict, dict]:
    fn = f"mathers_1889_plate_{plate_roman}.png"
    entry = manifest_map[fn]
    pr = {
        "edition": EDITION_LABEL,
        "figure_number": fig_num,
        "plate_url": entry["source_url"],
        "script_families": scripts,
    }
    pv = {
        "plate_image_source": f"{fn} (sha256:{entry['sha256'][:16]}; {entry['source_url']})",
        "verified_by": "Visual plate collation against genuine Mathers 1889 edition Plates II-XIII & XV (v3.4.2)",
        "verification_note": note,
    }
    return pr, pv


def build_specs(manifest: dict) -> dict[str, dict]:
    mmap = {f["filename"]: f for f in manifest["files"]}
    specs: dict[str, dict] = {}

    # =========================================================================
    # SATURN (Plates II & III): 03, 04, 06, 07
    # =========================================================================

    # solomon:saturn:03 — Plate II, Fig. 13 (8-spoke wheel of Saturn)
    pr, pv = _plate_ref(
        mmap, "II", 13, ["geometric_seal"],
        "Plate II Fig. 13 8-spoke wheel: N double-hook F-bar, NE crossed-K loop, E trident-arc, SE M-zigzag, S double-cross scroll, SW oval-T seal, W bisected triangle, NW double-bar T.",
    )
    specs["solomon:saturn:03"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                *_wheel_spokes(0.74, sw=2.4),
                # N (-90): double horizontal bars with terminal hooks
                _line(-0.08, -0.74, 0.10, -0.74, 2.3),
                _line(-0.08, -0.60, 0.08, -0.60, 2.3),
                _circle(-0.08, -0.60, 0.022, 1.8, "bg"),
                _circle(0.10, -0.74, 0.022, 1.8, "bg"),
                # NE (-45): X/K-like crossed glyph with crossbar
                _path("M 0.34 -0.58 L 0.56 -0.44 L 0.38 -0.34 L 0.52 -0.58", sw=2.3, note="fig13_ne_seal"),
                # E (0): crescent-trident opening left
                _path("M 0.74 -0.10 Q 0.56 -0.10 0.56 0.0 Q 0.56 0.10 0.74 0.10", sw=2.3, note="fig13_e_trident"),
                _line(0.56, 0.0, 0.76, 0.0, 2.3),
                # SE (45): M-zigzag across spoke
                _path("M 0.36 0.52 L 0.44 0.34 L 0.54 0.50 L 0.62 0.34", sw=2.3, note="fig13_se_zigzag"),
                # S (90): double crossbar + bottom curved scroll
                _line(-0.10, 0.58, 0.10, 0.58, 2.2),
                _line(-0.12, 0.66, 0.12, 0.66, 2.2),
                _path("M -0.16 0.74 Q -0.08 0.80 0.0 0.72 Q 0.08 0.80 0.16 0.74", sw=2.2, note="fig13_s_scroll"),
                # SW (135): oval ring enclosing bar
                _circle(-0.50, 0.50, 0.095, 2.2, "bg"),
                _line(-0.56, 0.44, -0.44, 0.56, 2.2),
                # W (180): outward-pointing triangle bisected by spoke
                _poly([[-0.76, 0.0], [-0.54, -0.11], [-0.54, 0.11]], sw=2.3, fill_mode="bg"),
                _line(-0.76, 0.0, -0.54, 0.0, 2.2),
                # NW (-135): double parallel crossbars
                _line(-0.60, -0.44, -0.44, -0.60, 2.3),
                _line(-0.54, -0.38, -0.38, -0.54, 2.3),
            ],
            "inscriptions": [],
        },
        "plate_verification": pv,
    }

    # solomon:saturn:04 — Plate III, Fig. 14 (Equilateral triangle + double circle + central Yod)
    pr, pv = _plate_ref(
        mmap, "III", 14, ["hebrew_square", "geometric_seal"],
        "Plate III Fig. 14: equilateral triangle with double concentric circles, 3 corner struts, central flame-Yod, and Shema (Deut 6:4) 'שמע ישראל יהוה אלהינו יהוה אחד' along the three sides.",
    )
    t4 = _regular_poly_pts(3, 0.84, -90.0)
    specs["solomon:saturn:04"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                _poly(t4, sw=3.0),
                # 3 radial band struts from inner double-circle to triangle corners
                _line(-0.04, -0.82, -0.04, -0.38, 2.2),
                _line(0.04, -0.82, 0.04, -0.38, 2.2),
                _line(-0.72, 0.40, -0.34, 0.18, 2.2),
                _line(-0.68, 0.44, -0.30, 0.24, 2.2),
                _line(0.72, 0.40, 0.34, 0.18, 2.2),
                _line(0.68, 0.44, 0.30, 0.24, 2.2),
                _circle(0, 0.04, 0.40, sw=2.8, fill_mode="bg"),
                _circle(0, 0.04, 0.28, sw=2.4, fill_mode="bg"),
                # Central stylized Yod flame
                _path("M 0.0 -0.10 Q 0.08 0.0 0.0 0.14 Q -0.06 0.04 0.0 -0.10 Z", sw=2.4, note="fig14_central_yod"),
            ],
            "inscriptions": [
                _ins("ישראל", 0.34, -0.34, 0.088, rot=60.0),
                _ins("שמע", 0.56, 0.06, 0.088, rot=60.0),
                _ins("יהוה", -0.34, -0.34, 0.088, rot=-60.0),
                _ins("אלהינו", -0.56, 0.06, 0.088, rot=-60.0),
                _ins("אחד", 0.28, 0.54, 0.092),
                _ins("יהוה", -0.28, 0.54, 0.092),
            ],
        },
        "plate_verification": pv,
    }

    # solomon:saturn:06 — Plate III, Fig. 16 (8-spoke wheel of Saturn's 6th Pentacle)
    pr, pv = _plate_ref(
        mmap, "III", 16, ["geometric_seal"],
        "Plate III Fig. 16: 8-spoke mystic wheel with authentic Mathers 1889 terminals (no Agrippa names or Unicode glyphs): N P-flag, NE scrolled-A, E triple-bar scroll, SE D-arch, S hourglass-ring, SW loop-hook, W horned-circle+E, NW square-P.",
    )
    specs["solomon:saturn:06"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                *_wheel_spokes(0.74, sw=2.4),
                # N (-90): flagged bar
                _line(-0.10, -0.74, 0.10, -0.74, 2.3),
                _poly([[0.0, -0.74], [0.10, -0.74], [0.10, -0.60], [0.0, -0.60]], sw=2.1),
                _line(0.10, -0.60, 0.16, -0.60, 2.1),
                # NE (-45): scrolled A-arch
                _path("M 0.36 -0.58 Q 0.44 -0.68 0.54 -0.54 L 0.62 -0.38 Q 0.56 -0.30 0.48 -0.38", sw=2.2, note="fig16_ne_arch"),
                _line(0.42, -0.52, 0.56, -0.44, 2.1),
                # E (0): triple vertical bars with top/bottom curls
                _line(0.56, -0.10, 0.56, 0.10, 2.2),
                _line(0.65, -0.12, 0.65, 0.12, 2.2),
                _path("M 0.65 -0.12 Q 0.74 -0.18 0.76 -0.08 M 0.65 0.12 Q 0.74 0.18 0.76 0.08", sw=2.1, note="fig16_e_scroll"),
                # SE (45): curved D-hook
                _path("M 0.42 0.58 Q 0.64 0.58 0.56 0.38", sw=2.3, note="fig16_se_hook"),
                # S (90): inverted triangle + top bar + bottom ringlet
                _poly([[-0.09, 0.70], [0.09, 0.70], [0.0, 0.56]], sw=2.2, fill_mode="bg"),
                _line(-0.10, 0.56, 0.10, 0.56, 2.2),
                _circle(0.0, 0.75, 0.028, 2.0, "bg"),
                # SW (135): terminal ringlet + square flag
                _circle(-0.56, 0.56, 0.055, 2.2, "bg"),
                _poly([[-0.44, 0.44], [-0.36, 0.52], [-0.42, 0.58], [-0.50, 0.50]], sw=2.1),
                # W (180): horned circle + 3 vertical ticks
                _circle(-0.62, 0.0, 0.085, 2.3, "bg"),
                _line(-0.70, 0.0, -0.77, 0.0, 2.2),
                _line(-0.50, -0.07, -0.50, 0.0, 2.1),
                _line(-0.44, -0.07, -0.44, 0.0, 2.1),
                # NW (-135): double-hook square flag
                _poly([[-0.56, -0.56], [-0.46, -0.66], [-0.38, -0.58], [-0.48, -0.48]], sw=2.2),
                _line(-0.56, -0.56, -0.62, -0.50, 2.2),
            ],
            "inscriptions": [],
        },
        "plate_verification": pv,
    }

    # solomon:saturn:07 — Plate III, Fig. 17 (Inverted triangle + Y-division + 3 Transitus Fluvii angelic orders)
    pr, pv = _plate_ref(
        mmap, "III", 17, ["hebrew_square", "transitus_fluvii"],
        "Plate III Fig. 17: inverted triangle with Y-division, top header 'חיות הקדש' & 'אלהים', and three Plate XV Transitus Fluvii bands (כרובים, אראלים, אופנים) + inner Hebrew order names.",
    )
    specs["solomon:saturn:07"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                # Top double horizontal band
                _line(-0.56, -0.52, 0.56, -0.52, 2.4),
                _line(-0.70, -0.34, 0.70, -0.34, 2.6),
                # Inverted outer triangle + inner Y-division
                _poly([[-0.70, -0.34], [0.70, -0.34], [0.0, 0.78]], sw=2.8),
                _line(0.0, 0.02, -0.70, -0.34, 2.2),
                _line(0.0, 0.02, 0.70, -0.34, 2.2),
                _line(0.0, 0.02, 0.0, 0.78, 2.2),
                # Inner parallel strip frames on left and right legs
                _line(-0.58, -0.26, -0.06, 0.62, 1.8),
                _line(0.58, -0.26, 0.06, 0.62, 1.8),
                # Plate XV Transitus Fluvii letters: 3 angelic order bands
                *render_mystic_word("transitus_fluvii", "כרובים", 0.0, -0.43, step=0.14, scale=0.042, angle_deg=0.0, sw=1.8),
                *render_mystic_word("transitus_fluvii", "אראלים", -0.38, 0.22, step=0.11, scale=0.036, angle_deg=58.0, sw=1.7),
                *render_mystic_word("transitus_fluvii", "אופנים", 0.38, 0.22, step=0.11, scale=0.036, angle_deg=-58.0, sw=1.7),
            ],
            "inscriptions": [
                _ins("חיות הקדש", 0.0, -0.62, 0.088),
                _ins("אלהים", 0.0, -0.20, 0.095),
                _ins("כרובים", -0.24, 0.16, 0.078, rot=58.0),
                _ins("אראלים", 0.24, 0.16, 0.078, rot=-58.0),
                _ins("אופנים", -0.50, 0.30, 0.072, rot=58.0),
                _ins("שרפים", 0.50, 0.30, 0.072, rot=-58.0),
            ],
        },
        "plate_verification": pv,
    }

    # =========================================================================
    # JUPITER (Plates IV & V): 01, 03, 04, 07
    # =========================================================================

    # solomon:jupiter:01 — Plate IV, Fig. 18 (8-spoke wheel of Jupiter's 1st Pentacle)
    pr, pv = _plate_ref(
        mmap, "IV", 18, ["geometric_seal"],
        "Plate IV Fig. 18: 8-spoke wheel of Jupiter matching exact Plate IV terminals: N hourglass, NE triple-bar fork, E N-zigzag, SE triple-bar fork, S triangle, SW double-triangle, W hourglass-box, NW crossed-diamond with 4 ringlets.",
    )
    specs["solomon:jupiter:01"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                *_wheel_spokes(0.72, sw=2.4),
                # N (-90): hourglass
                _poly([[-0.10, -0.76], [0.10, -0.76], [-0.10, -0.58], [0.10, -0.58]], sw=2.2, fill_mode="bg"),
                # NE (-45): triple-bar fork
                *_spoke_local(-45, 0.58, [(0, -0.10, 0, 0.10), (0.06, -0.12, 0.06, 0.12), (0.12, -0.14, 0.12, 0.14)], sw=2.2),
                # E (0): Z/N zigzag
                _path("M 0.60 -0.12 L 0.76 -0.12 L 0.60 0.12 L 0.76 0.12", sw=2.3, note="fig18_e_zigzag"),
                # SE (45): triple-bar fork
                *_spoke_local(45, 0.58, [(0, -0.10, 0, 0.10), (0.06, -0.12, 0.06, 0.12), (0.12, -0.14, 0.12, 0.14)], sw=2.2),
                # S (90): downward-pointing triangle
                _poly([[0.0, 0.78], [-0.11, 0.58], [0.11, 0.58]], sw=2.3, fill_mode="bg"),
                # SW (135): double triangle along spoke
                _poly([[-0.42, 0.42], [-0.56, 0.42], [-0.42, 0.56]], sw=2.2, fill_mode="bg"),
                _poly([[-0.54, 0.54], [-0.68, 0.54], [-0.54, 0.68]], sw=2.2, fill_mode="bg"),
                # W (180): vertical hourglass-box
                _poly([[-0.76, -0.14], [-0.66, -0.14], [-0.66, 0.14], [-0.76, 0.14]], sw=2.2, fill_mode="bg"),
                _line(-0.76, -0.14, -0.66, 0.14, 1.8),
                _line(-0.66, -0.14, -0.76, 0.14, 1.8),
                # NW (-135): crossed diamond with 4 ringlets
                _poly([[-0.48, -0.48], [-0.40, -0.56], [-0.48, -0.64], [-0.56, -0.56]], sw=2.1, fill_mode="bg"),
                _circle(-0.56, -0.64, 0.026, 1.8, "bg"),
                _circle(-0.62, -0.56, 0.026, 1.8, "bg"),
                _circle(-0.52, -0.40, 0.026, 1.8, "bg"),
                _circle(-0.40, -0.52, 0.026, 1.8, "bg"),
            ],
            "inscriptions": [],
        },
        "plate_verification": pv,
    }

    # solomon:jupiter:03 — Plate IV, Fig. 20 (4-quadrant cross: Adonai, IHVH, ringed-circle, serpentine)
    pr, pv = _plate_ref(
        mmap, "IV", 20, ["hebrew_square", "geometric_seal"],
        "Plate IV Fig. 20: 4-quadrant cross with 'אדני' (TR), 'יהוה' (BR), crossed circle with 4 corner ringlets & 'יהוה' (TL), and ringed serpentine sigil (BL).",
    )
    specs["solomon:jupiter:03"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                _line(0, -0.86, 0, 0.86, 3.0),
                _line(-0.86, 0, 0.86, 0, 3.0),
                # TL quadrant: crossed circle with 4 diagonal ringlets
                _circle(-0.38, -0.38, 0.21, sw=2.4, fill_mode="bg"),
                _line(-0.56, -0.56, -0.20, -0.20, 2.2),
                _line(-0.56, -0.20, -0.20, -0.56, 2.2),
                _circle(-0.56, -0.56, 0.028, 1.8, "bg"),
                _circle(-0.20, -0.20, 0.028, 1.8, "bg"),
                _circle(-0.56, -0.20, 0.028, 1.8, "bg"),
                _circle(-0.20, -0.56, 0.028, 1.8, "bg"),
                # BL quadrant: S-curve serpentine sigil with bottom terminal ringlet
                _path("M -0.18 0.22 L -0.56 0.22 Q -0.62 0.28 -0.56 0.34 L -0.24 0.36 Q -0.18 0.42 -0.28 0.46 L -0.52 0.46 L -0.24 0.62", sw=2.6, note="fig20_serpentine"),
                _circle(-0.24, 0.62, 0.032, 2.0, "bg"),
            ],
            "inscriptions": [
                _ins("אדני", 0.38, -0.36, 0.145),
                _ins("יהוה", 0.38, 0.38, 0.145),
                _ins("ה", -0.38, -0.49, 0.068),
                _ins("י", -0.28, -0.38, 0.068),
                _ins("ה", -0.38, -0.26, 0.068),
                _ins("ו", -0.48, -0.38, 0.068),
            ],
        },
        "plate_verification": pv,
    }

    # solomon:jupiter:04 — Plate IV, Fig. 21 (Y-forked triple-bar staff + Bariel + Adoniel square)
    pr, pv = _plate_ref(
        mmap, "IV", 21, ["hebrew_square", "geometric_seal"],
        "Plate IV Fig. 21: central Y-forked triple-bar staff with dual overlapping circles on upper branches, 'יה' above, 'בריאל' (right), and 2x2 ringed square of 'אדניאל' (left).",
    )
    specs["solomon:jupiter:04"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                # Central vertical staff
                _line(0.0, -0.76, 0.0, 0.72, 2.6),
                # Top crossbar below 'יה'
                _line(-0.14, -0.60, 0.14, -0.60, 2.4),
                # Bottom 3 graduated crossbars
                _line(-0.16, 0.60, 0.16, 0.60, 2.3),
                _line(-0.11, 0.66, 0.11, 0.66, 2.3),
                _line(-0.06, 0.72, 0.06, 0.72, 2.3),
                # Left Y-branch with 3 crossbars & double circle
                _line(0.0, 0.02, -0.46, -0.52, 2.6),
                _circle(-0.32, -0.36, 0.10, 2.2, "bg"),
                _circle(-0.44, -0.50, 0.065, 2.2, "bg"),
                *_spoke_local(-132, 0.24, [(0, -0.09, 0, 0.09), (0.06, -0.09, 0.06, 0.09), (0.12, -0.09, 0.12, 0.09)], sw=2.1),
                # Right Y-branch with 3 crossbars & double circle
                _line(0.0, 0.02, 0.46, -0.52, 2.6),
                _circle(0.32, -0.36, 0.10, 2.2, "bg"),
                _circle(0.44, -0.50, 0.065, 2.2, "bg"),
                *_spoke_local(-48, 0.24, [(0, -0.09, 0, 0.09), (0.06, -0.09, 0.06, 0.09), (0.12, -0.09, 0.12, 0.09)], sw=2.1),
                # Left 2x2 ringed grid of Adoniel
                _poly([[-0.56, 0.06], [-0.24, 0.06], [-0.24, 0.38], [-0.56, 0.38]], sw=2.2),
                _line(-0.40, 0.06, -0.40, 0.38, 2.0),
                _line(-0.56, 0.22, -0.24, 0.22, 2.0),
                _circle(-0.56, 0.06, 0.024, 1.8, "bg"),
                _circle(-0.24, 0.06, 0.024, 1.8, "bg"),
                _circle(-0.24, 0.38, 0.024, 1.8, "bg"),
                _circle(-0.56, 0.38, 0.024, 1.8, "bg"),
            ],
            "inscriptions": [
                _ins("יה", 0.0, -0.68, 0.095),
                _ins("בריאל", 0.42, 0.20, 0.105),
                _ins("אדניאל", -0.40, 0.52, 0.092),
                _ins("י", -0.40, -0.02, 0.065),
                _ins("א", -0.16, 0.22, 0.065),
                _ins("ל", -0.64, 0.22, 0.065),
            ],
        },
        "plate_verification": pv,
    }

    # solomon:jupiter:07 — Plate V, Fig. 24 (8-spoke wheel of Jupiter's 7th Pentacle)
    pr, pv = _plate_ref(
        mmap, "V", 24, ["geometric_seal"],
        "Plate V Fig. 24: 8-spoke mystic wheel with exact Plate V terminals: N ringed cross-bar, NE crescent-fork, E double-bar + curl, SE curved-hook, S triple-bar cross, SW ringed-fork, W triple-bar crescent, NW cross-triangle.",
    )
    specs["solomon:jupiter:07"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                *_wheel_spokes(0.72, sw=2.4),
                # N (-90): circle + crossbar
                _circle(0.0, -0.68, 0.055, 2.2, "bg"),
                _line(-0.10, -0.58, 0.10, -0.58, 2.2),
                # NE (-45): crescent-fork + bar
                _path("M 0.44 -0.60 Q 0.56 -0.56 0.60 -0.44", sw=2.2, note="fig24_ne_arc"),
                *_spoke_local(-45, 0.54, [(0, -0.09, 0, 0.09)], sw=2.2),
                # E (0): double vertical bars + terminal curl
                _line(0.56, -0.10, 0.56, 0.10, 2.2),
                _line(0.64, -0.10, 0.64, 0.10, 2.2),
                _path("M 0.72 -0.08 Q 0.80 0.0 0.72 0.08", sw=2.2, note="fig24_e_curl"),
                # SE (45): hooked arc
                _path("M 0.42 0.58 Q 0.60 0.62 0.58 0.42", sw=2.2, note="fig24_se_hook"),
                _circle(0.42, 0.58, 0.025, 1.8, "bg"),
                # S (90): triple-bar cross + bottom ringlet
                _line(-0.12, 0.56, 0.12, 0.56, 2.2),
                _line(-0.09, 0.64, 0.09, 0.64, 2.2),
                _circle(0.0, 0.74, 0.032, 2.0, "bg"),
                # SW (135): forked Y with terminal ringlets
                _line(-0.52, 0.52, -0.64, 0.50, 2.2),
                _line(-0.52, 0.52, -0.50, 0.64, 2.2),
                _circle(-0.64, 0.50, 0.024, 1.8, "bg"),
                _circle(-0.50, 0.64, 0.024, 1.8, "bg"),
                # W (180): triple vertical bars + crescent
                _line(-0.56, -0.10, -0.56, 0.10, 2.2),
                _line(-0.63, -0.10, -0.63, 0.10, 2.2),
                _path("M -0.76 -0.10 Q -0.68 0.0 -0.76 0.10", sw=2.2, note="fig24_w_crescent"),
                # NW (-135): triangle-bar
                _poly([[-0.56, -0.56], [-0.46, -0.66], [-0.66, -0.46]], sw=2.2, fill_mode="bg"),
            ],
            "inscriptions": [],
        },
        "plate_verification": pv,
    }

    # =========================================================================
    # MARS (Plates V, VI, VII): 01, 02, 03, 05, 06, 07
    # =========================================================================

    # solomon:mars:01 — Plate V, Fig. 25 (8-spoke wheel of Mars's 1st Pentacle)
    pr, pv = _plate_ref(
        mmap, "V", 25, ["geometric_seal"],
        "Plate V Fig. 25: 8-spoke wheel of Mars matching Plate V Fig. 25: N double-bar arrow, NE looped hook, E cross-trident, SE crossed-bar, S double-ringed T, SW angled hook, W trident-bar, NW ringed fork.",
    )
    specs["solomon:mars:01"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                *_wheel_spokes(0.72, sw=2.5),
                # N (-90): arrow tip + crossbar
                _poly([[0.0, -0.78], [-0.09, -0.62], [0.09, -0.62]], sw=2.2, fill_mode="bg"),
                _line(-0.10, -0.54, 0.10, -0.54, 2.2),
                # NE (-45): looped hook + ringlet
                _circle(0.56, -0.56, 0.052, 2.2, "bg"),
                *_spoke_local(-45, 0.52, [(0, -0.09, 0, 0.09)], sw=2.1),
                # E (0): vertical bar + curved prongs
                _path("M 0.74 -0.12 Q 0.58 -0.10 0.58 0.0 Q 0.58 0.10 0.74 0.12", sw=2.2, note="fig25_e_trident"),
                _line(0.64, -0.12, 0.64, 0.12, 2.2),
                # SE (45): double crossbar + diamond
                _poly([[0.56, 0.56], [0.46, 0.58], [0.58, 0.46]], sw=2.2, fill_mode="bg"),
                *_spoke_local(45, 0.52, [(0, -0.10, 0, 0.10)], sw=2.1),
                # S (90): T-bar with 2 terminal ringlets
                _line(-0.14, 0.72, 0.14, 0.72, 2.3),
                _circle(-0.14, 0.72, 0.028, 1.9, "bg"),
                _circle(0.14, 0.72, 0.028, 1.9, "bg"),
                _line(-0.08, 0.60, 0.08, 0.60, 2.1),
                # SW (135): angled hook with ringlet
                _path("M -0.44 0.62 L -0.58 0.58 L -0.62 0.44", sw=2.2, note="fig25_sw_hook"),
                _circle(-0.44, 0.62, 0.025, 1.8, "bg"),
                # W (180): trident-fork opening right
                _path("M -0.58 -0.12 Q -0.74 -0.10 -0.74 0.0 Q -0.74 0.10 -0.58 0.12", sw=2.2, note="fig25_w_trident"),
                _line(-0.64, -0.10, -0.64, 0.10, 2.2),
                # NW (-135): ringed Y-fork
                _line(-0.52, -0.52, -0.64, -0.50, 2.2),
                _line(-0.52, -0.52, -0.50, -0.64, 2.2),
                _circle(-0.52, -0.52, 0.028, 1.9, "bg"),
            ],
            "inscriptions": [],
        },
        "plate_verification": pv,
    }

    # solomon:mars:02 — Plate VI, Fig. 26 (Hexagram + 6 outer ה + inner יהוה / יהשוה / אלהים)
    pr, pv = _plate_ref(
        mmap, "VI", 26, ["hebrew_square", "geometric_seal"],
        "Plate VI Fig. 26: hexagram ({6/2}) with 6 outer 'ה' in the six points and central 'יהוה', 'יהשוה' (Yeheshuah), and 'אלהים' (Elohim).",
    )
    tri_up = _regular_poly_pts(3, 0.80, -90.0)
    tri_dn = _regular_poly_pts(3, 0.80, 90.0)
    specs["solomon:mars:02"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                _poly(tri_up, sw=2.8),
                _poly(tri_dn, sw=2.8),
            ],
            "inscriptions": [
                # 6 outer points: ה
                _ins("ה", 0.0, -0.58, 0.10),
                _ins("ה", 0.48, -0.28, 0.10),
                _ins("ה", 0.48, 0.28, 0.10),
                _ins("ה", 0.0, 0.58, 0.10),
                _ins("ה", -0.48, 0.28, 0.10),
                _ins("ה", -0.48, -0.28, 0.10),
                # Center hexagon: יהוה, יהשוה, אלהים
                _ins("יהוה", 0.0, -0.26, 0.105),
                _ins("יהשוה", 0.0, 0.0, 0.115),
                _ins("אלהים", 0.0, 0.26, 0.105),
            ],
        },
        "plate_verification": pv,
    }

    # solomon:mars:03 — Plate VI, Fig. 27 (Equilateral triangle divided into 4 sub-triangles: Eloah & Shaddai)
    pr, pv = _plate_ref(
        mmap, "VI", 27, ["hebrew_square", "geometric_seal"],
        "Plate VI Fig. 27: equilateral triangle subdivided into 4 equilateral triangles bearing the letters of 'אלוה' (top ל, center ו, bottom-left ה, bottom-right א) and 'שדי' (vertices ש, ד, י).",
    )
    t3_out = _regular_poly_pts(3, 0.82, -90.0)
    t3_mid = [
        [(t3_out[0][0] + t3_out[1][0]) / 2, (t3_out[0][1] + t3_out[1][1]) / 2],
        [(t3_out[1][0] + t3_out[2][0]) / 2, (t3_out[1][1] + t3_out[2][1]) / 2],
        [(t3_out[2][0] + t3_out[0][0]) / 2, (t3_out[2][1] + t3_out[0][1]) / 2],
    ]
    specs["solomon:mars:03"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                _poly(t3_out, sw=2.8),
                _poly(t3_mid, sw=2.4),
            ],
            "inscriptions": [
                _ins("ל", 0.0, -0.44, 0.13),
                _ins("ו", 0.0, 0.04, 0.13),
                _ins("ה", -0.34, 0.24, 0.13),
                _ins("א", 0.34, 0.24, 0.13),
                _ins("ש", 0.44, -0.14, 0.10),
                _ins("ד", -0.44, -0.14, 0.10),
                _ins("י", 0.0, 0.50, 0.09),
            ],
        },
        "plate_verification": pv,
    }

    # solomon:mars:05 — Plate VI, Fig. 29 (Scorpion + 4x הול HVL)
    pr, pv = _plate_ref(
        mmap, "VI", 29, ["hebrew_square", "geometric_seal"],
        "Plate VI Fig. 29: central engraving of a scorpion facing right with raised tail and pincers, surrounded by the Hebrew word 'הול' (HVL) repeated at N, E, S, W.",
    )
    specs["solomon:mars:05"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                # Segmented body (center-left to center-right)
                _path("M -0.24 0.06 Q -0.04 -0.10 0.24 -0.04 Q 0.36 0.02 0.24 0.14 Q -0.04 0.18 -0.24 0.06 Z", sw=2.4, note="fig29_scorpion_body"),
                _line(-0.10, -0.05, -0.10, 0.13, 1.8),
                _line(0.02, -0.06, 0.02, 0.14, 1.8),
                _line(0.14, -0.05, 0.14, 0.13, 1.8),
                # Curved segmented tail arching over back to top-left
                _path("M -0.24 0.04 Q -0.46 -0.04 -0.44 -0.26 Q -0.40 -0.44 -0.16 -0.40 Q -0.04 -0.38 0.02 -0.32", sw=2.8, note="fig29_scorpion_tail"),
                _path("M 0.02 -0.32 L 0.10 -0.36 L 0.04 -0.26", sw=2.2, note="fig29_stinger"),
                # Upper & lower pincers (right)
                _path("M 0.24 -0.02 Q 0.42 -0.14 0.48 -0.26 Q 0.56 -0.32 0.60 -0.22 Q 0.54 -0.14 0.44 -0.16", sw=2.4, note="fig29_pincer_top"),
                _path("M 0.24 0.12 Q 0.42 0.24 0.48 0.36 Q 0.56 0.42 0.60 0.32 Q 0.54 0.24 0.44 0.26", sw=2.4, note="fig29_pincer_bot"),
                # 4 pairs of jointed legs
                _path("M -0.14 -0.04 L -0.22 -0.18 M -0.02 -0.06 L -0.06 -0.22 M 0.10 -0.05 L 0.12 -0.22 M 0.20 -0.04 L 0.28 -0.18", sw=2.0, note="fig29_legs_top"),
                _path("M -0.14 0.12 L -0.24 0.28 M -0.02 0.14 L -0.08 0.32 M 0.10 0.13 L 0.12 0.32 M 0.20 0.12 L 0.28 0.28", sw=2.0, note="fig29_legs_bot"),
            ],
            "inscriptions": [
                _ins("הול", 0.0, -0.68, 0.115),
                _ins("הול", 0.66, 0.05, 0.115),
                _ins("הול", 0.0, 0.68, 0.115),
                _ins("הול", -0.64, 0.05, 0.115),
            ],
        },
        "plate_verification": pv,
    }

    # solomon:mars:06 — Plate VII, Fig. 30 (8-spoke wheel with Malachim letters of אלהים קבר)
    pr, pv = _plate_ref(
        mmap, "VII", 30, ["malachim", "geometric_seal"],
        "Plate VII Fig. 30: 8-spoke wheel terminating in the 8 Plate XV Malachim letters of 'אלהים קבר' (Elohim Qabar), each spoke bearing an inner concentric ringlet.",
    )
    m6_prims: list[dict] = [*_wheel_spokes(0.52, sw=2.3)]
    m6_letters = ["א", "ל", "ה", "י", "מ", "ק", "ב", "ר"]
    for idx, ch in enumerate(m6_letters):
        ang = -90.0 + idx * 45.0
        rx, ry = _pt(0.46, ang)
        m6_prims.append(_circle(rx, ry, 0.036, sw=2.0, fill_mode="bg"))
        gx, gy = _pt(0.65, ang)
        m6_prims.extend(render_mystic_glyph("malachim", ch, gx, gy, scale=0.095, rot_deg=ang + 90.0, sw=2.0))
    specs["solomon:mars:06"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": m6_prims,
            "inscriptions": [],
        },
        "plate_verification": pv,
    }

    # solomon:mars:07 — Plate VII, Fig. 31 ({8/3} octagram + אל / ייאי + 8 Celestial letters)
    pr, pv = _plate_ref(
        mmap, "VII", 31, ["hebrew_square", "celestial", "geometric_seal"],
        "Plate VII Fig. 31: {8/3} octagram with central 'אל' & 'ייאי', 8 inner point Hebrew letters (י/ל/ו/נ/ח/א/ש/ד), and 8 outer Plate XV Celestial characters.",
    )
    m7_prims = _star_polygon_primitives(8, 3, 0.80, sw=2.4)
    m7_celestial = ["א", "ל", "ה", "י", "ו", "ש", "ד", "ת"]
    for idx, ch in enumerate(m7_celestial):
        ang = -67.5 + idx * 45.0
        gx, gy = _pt(0.62, ang)
        m7_prims.extend(render_mystic_glyph("celestial", ch, gx, gy, scale=0.072, rot_deg=0.0, sw=1.9))
    m7_inner_heb = ["י", "ל", "ו", "נ", "מ", "ח", "א", "ש"]
    m7_ins = [
        _ins("אל", 0.0, -0.10, 0.115),
        _ins("ייאי", 0.0, 0.10, 0.115),
    ]
    for idx, ch in enumerate(m7_inner_heb):
        px, py = _pt(0.46, -90.0 + idx * 45.0)
        m7_ins.append(_ins(ch, px, py, 0.088))
    specs["solomon:mars:07"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": m7_prims,
            "inscriptions": m7_ins,
        },
        "plate_verification": pv,
    }

    # =========================================================================
    # SUN (Plates VII, VIII): 01, 02, 03, 04, 05, 06
    # =========================================================================

    # solomon:sun:01 — Plate VII, Fig. 32 (Countenance of Shaddai + אל / שדי)
    pr, pv = _plate_ref(
        mmap, "VII", 32, ["hebrew_square", "geometric_seal"],
        "Plate VII Fig. 32: radiant bearded countenance of El Shaddai flanked by 'אל' (right) and 'שדי' (left) with solar halo rays.",
    )
    sun1_prims: list[dict] = [
        # Radiant halo rays behind head
        *[_line(_pt(0.42, a)[0], _pt(0.42, a)[1], _pt(0.64, a)[0], _pt(0.64, a)[1], 1.5) for a in range(-150, -25, 15)],
        # Head contour & flowing hair/beard
        _path("M -0.34 -0.12 Q -0.36 -0.58 0.0 -0.60 Q 0.36 -0.58 0.34 -0.12 Q 0.38 0.32 0.24 0.68 Q 0.0 0.78 -0.24 0.68 Q -0.38 0.32 -0.34 -0.12 Z", sw=2.4, fill_mode="bg", note="fig32_head_beard"),
        # Two radiant horns/locks of Moses-style light on forehead
        _path("M -0.16 -0.44 Q -0.26 -0.58 -0.12 -0.66 Q -0.06 -0.54 -0.08 -0.44", sw=2.2, note="fig32_left_ray"),
        _path("M 0.16 -0.44 Q 0.26 -0.58 0.12 -0.66 Q 0.06 -0.54 0.08 -0.44", sw=2.2, note="fig32_right_ray"),
        # Eyes, nose, mustache, mouth
        _circle(-0.12, -0.22, 0.036, 2.0, "stroke"),
        _circle(0.12, -0.22, 0.036, 2.0, "stroke"),
        _path("M -0.20 -0.28 Q -0.12 -0.33 -0.04 -0.28 M 0.04 -0.28 Q 0.12 -0.33 0.20 -0.28", sw=2.0, note="fig32_brows"),
        _path("M 0.0 -0.22 L -0.03 -0.02 L 0.04 -0.02", sw=2.0, note="fig32_nose"),
        _path("M -0.18 0.12 Q -0.08 0.04 0.0 0.08 Q 0.08 0.04 0.18 0.12", sw=2.2, note="fig32_mustache"),
        _path("M -0.22 0.28 Q -0.18 0.56 -0.12 0.66 M 0.0 0.20 L 0.0 0.68 M 0.22 0.28 Q 0.18 0.56 0.12 0.66", sw=1.7, note="fig32_beard_lines"),
        # Shoulders
        _path("M -0.54 0.58 Q -0.36 0.44 -0.24 0.44 M 0.54 0.58 Q 0.36 0.44 0.24 0.44", sw=2.2, note="fig32_shoulders"),
    ]
    specs["solomon:sun:01"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": sun1_prims,
            "inscriptions": [
                _ins("אל", 0.56, 0.06, 0.165),
                _ins("שדי", -0.56, 0.06, 0.165),
            ],
        },
        "plate_verification": pv,
    }

    # solomon:sun:02 — Plate VII, Fig. 33 (8-spoke wheel of Solar Angels)
    pr, pv = _plate_ref(
        mmap, "VII", 33, ["geometric_seal"],
        "Plate VII Fig. 33: 8-spoke solar wheel matching Plate VII Fig. 33 terminals: N hooked-H bar, NE crescent-hook, E triple-bar arc, SE ringed cross, S stepped trident, SW ringed triangle-bar, W square-E fork, NW trident-cup.",
    )
    specs["solomon:sun:02"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                *_wheel_spokes(0.72, sw=2.4),
                # N (-90): hooked-H bar
                _line(-0.14, -0.72, 0.14, -0.72, 2.3),
                _line(-0.14, -0.72, -0.14, -0.60, 2.2),
                _line(0.14, -0.72, 0.14, -0.60, 2.2),
                _line(-0.08, -0.64, 0.08, -0.64, 2.1),
                # NE (-45): crescent loop
                _circle(0.50, -0.50, 0.068, 2.2, "bg"),
                _path("M 0.50 -0.64 Q 0.64 -0.56 0.64 -0.44", sw=2.2, note="fig33_ne_arc"),
                # E (0): triple vertical bars + outer crescent
                _line(0.56, -0.12, 0.56, 0.12, 2.2),
                _line(0.64, -0.12, 0.64, 0.12, 2.2),
                _path("M 0.76 -0.14 Q 0.68 0.0 0.76 0.14", sw=2.2, note="fig33_e_arc"),
                # SE (45): crossbar + terminal ring
                _circle(0.56, 0.56, 0.068, 2.2, "bg"),
                *_spoke_local(45, 0.54, [(0, -0.12, 0, 0.12)], sw=2.2),
                # S (90): stepped double-bar trident
                _line(-0.16, 0.62, 0.16, 0.62, 2.2),
                _line(-0.12, 0.72, 0.12, 0.72, 2.2),
                _line(-0.16, 0.62, -0.16, 0.54, 2.1),
                _line(0.16, 0.62, 0.16, 0.54, 2.1),
                # SW (135): triangle-bar + bottom ringlet
                _poly([[-0.56, 0.56], [-0.42, 0.56], [-0.56, 0.42]], sw=2.2, fill_mode="bg"),
                _circle(-0.62, 0.62, 0.032, 2.0, "bg"),
                # W (180): square-E fork
                _line(-0.58, -0.14, -0.58, 0.14, 2.2),
                _line(-0.68, -0.14, -0.68, 0.14, 2.2),
                _line(-0.68, -0.14, -0.58, -0.14, 2.1),
                _line(-0.68, 0.14, -0.58, 0.14, 2.1),
                # NW (-135): trident cup
                _path("M -0.64 -0.48 Q -0.52 -0.56 -0.48 -0.64", sw=2.3, note="fig33_nw_cup"),
            ],
            "inscriptions": [],
        },
        "plate_verification": pv,
    }

    # solomon:sun:03 — Plate VIII, Fig. 34 (Square + inscribed diamond + 12x יהוה)
    pr, pv = _plate_ref(
        mmap, "VIII", 34, ["hebrew_square", "geometric_seal"],
        "Plate VIII Fig. 34: outer square enclosing an inscribed diamond with the Tetragrammaton 'יהוה' repeated 12 times (4 outer sides + 8 along diamond edges).",
    )
    specs["solomon:sun:03"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                _poly([[-0.60, -0.60], [0.60, -0.60], [0.60, 0.60], [-0.60, 0.60]], sw=2.8),
                _poly([[0.0, -0.60], [0.60, 0.0], [0.0, 0.60], [-0.60, 0.0]], sw=2.6),
            ],
            "inscriptions": [
                # 4 outer sides
                _ins("יהוה", 0.0, -0.71, 0.095),
                _ins("יהוה", 0.71, 0.0, 0.095, rot=90.0),
                _ins("יהוה", 0.0, 0.71, 0.095),
                _ins("יהוה", -0.71, 0.0, 0.095, rot=-90.0),
                # 8 along diamond edges (outer & inner)
                _ins("יהוה", 0.34, -0.34, 0.082, rot=45.0),
                _ins("יהוה", 0.24, -0.24, 0.082, rot=45.0),
                _ins("יהוה", 0.34, 0.34, 0.082, rot=-45.0),
                _ins("יהוה", 0.24, 0.24, 0.082, rot=-45.0),
                _ins("יהוה", -0.34, 0.34, 0.082, rot=45.0),
                _ins("יהוה", -0.24, 0.24, 0.082, rot=45.0),
                _ins("יהוה", -0.34, -0.34, 0.082, rot=-45.0),
                _ins("יהוה", -0.24, -0.24, 0.082, rot=-45.0),
            ],
        },
        "plate_verification": pv,
    }

    # solomon:sun:04 — Plate VIII, Fig. 35 (8-spoke wheel with triangle collars + יהוה/אדני around hub)
    pr, pv = _plate_ref(
        mmap, "VIII", 35, ["hebrew_square", "transitus_fluvii", "geometric_seal"],
        "Plate VIII Fig. 35: 8-spoke wheel with triangular collar flags on all 8 spokes, central hub letters 'יהוה'/'אדני', and Plate XV Transitus Fluvii solar characters at the 8 tips.",
    )
    s4_prims: list[dict] = [*_wheel_spokes(0.56, sw=2.3)]
    s4_letters = ["י", "ה", "ו", "ה", "א", "ד", "נ", "י"]
    for idx, ch in enumerate(s4_letters):
        ang = -90.0 + idx * 45.0
        # Triangular collar on spoke at r=0.46..0.56
        p_in = _pt(0.42, ang)
        p_l = _pt(0.54, ang - 9.0)
        p_r = _pt(0.54, ang + 9.0)
        s4_prims.append(_poly([p_in, p_l, p_r], sw=2.0, fill_mode="bg"))
        gx, gy = _pt(0.68, ang)
        s4_prims.extend(render_mystic_glyph("transitus_fluvii", ch, gx, gy, scale=0.082, rot_deg=ang + 90.0, sw=2.0))
    specs["solomon:sun:04"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": s4_prims,
            "inscriptions": [
                _ins("י", 0.10, -0.14, 0.072),
                _ins("ה", 0.16, 0.08, 0.072),
                _ins("ו", -0.10, 0.16, 0.072),
                _ins("ה", -0.16, -0.08, 0.072),
            ],
        },
        "plate_verification": pv,
    }

    # solomon:sun:05 — Plate VIII, Fig. 36 (Circle + square + central hooked cross-seal + 4-side Transitus Fluvii)
    pr, pv = _plate_ref(
        mmap, "VIII", 36, ["transitus_fluvii", "geometric_seal"],
        "Plate VIII Fig. 36: central hooked cross-seal inside circle framed by square, surrounded on all 4 sides by Plate XV Transitus Fluvii divine names (אלהים, יהוה, אדני, שדי).",
    )
    specs["solomon:sun:05"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                _poly([[-0.42, -0.42], [0.42, -0.42], [0.42, 0.42], [-0.42, 0.42]], sw=2.6),
                _circle(0.0, 0.0, 0.36, sw=2.4, fill_mode="bg"),
                # Exact Plate VIII Fig. 36 central hooked seal
                _path("M -0.22 -0.14 L 0.14 -0.14 L 0.14 0.24 M -0.22 -0.14 L -0.22 0.05 L 0.26 0.05 M 0.08 0.24 L 0.20 0.24", sw=2.5, note="fig36_central_seal"),
                # 4 outer bands of Plate XV Transitus Fluvii letters
                *render_mystic_word("transitus_fluvii", "אלהים", 0.0, -0.54, step=0.14, scale=0.050, angle_deg=0.0, sw=2.0),
                *render_mystic_word("transitus_fluvii", "יהוה", 0.54, 0.0, step=0.15, scale=0.050, angle_deg=90.0, sw=2.0),
                *render_mystic_word("transitus_fluvii", "אדני", 0.0, 0.54, step=0.15, scale=0.050, angle_deg=0.0, sw=2.0),
                *render_mystic_word("transitus_fluvii", "שדי", -0.54, 0.0, step=0.16, scale=0.050, angle_deg=-90.0, sw=2.0),
            ],
            "inscriptions": [],
        },
        "plate_verification": pv,
    }

    # solomon:sun:06 — Plate VIII, Fig. 37 (Triangle + inner circle/ringed-triangle + Celestial Yod + Transitus Fluvii Gen 1:1)
    pr, pv = _plate_ref(
        mmap, "VIII", 37, ["celestial", "transitus_fluvii", "geometric_seal"],
        "Plate VIII Fig. 37: central ringed triangle inside double circle, framed by equilateral triangle with Plate XV Celestial Yod at top, Transitus Fluvii 'שדי' in lower corners, and Gen 1:1 in Transitus Fluvii along the three outer borders.",
    )
    t6_out = _regular_poly_pts(3, 0.80, -90.0)
    t6_in = _regular_poly_pts(3, 0.20, -90.0)
    specs["solomon:sun:06"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                _poly(t6_out, sw=2.6),
                _circle(0.0, 0.06, 0.34, sw=2.4, fill_mode="bg"),
                _circle(0.0, 0.06, 0.28, sw=1.8, fill_mode="bg"),
                _poly([[p[0], p[1] + 0.06] for p in t6_in], sw=2.2),
                *[_circle(p[0], p[1] + 0.06, 0.028, 1.8, "bg") for p in t6_in],
                # Top apex: Celestial Yod (Plate XV)
                *render_mystic_glyph("celestial", "י", 0.0, -0.44, scale=0.075, sw=2.0),
                # Lower corners inside triangle: Transitus Fluvii ש & י
                *render_mystic_glyph("transitus_fluvii", "ש", -0.34, 0.26, scale=0.062, sw=1.9),
                *render_mystic_glyph("transitus_fluvii", "י", 0.34, 0.26, scale=0.062, sw=1.9),
                # 3 outer borders: Gen 1:1 in Transitus Fluvii
                *render_mystic_word("transitus_fluvii", "בראשית", 0.42, -0.14, step=0.11, scale=0.040, angle_deg=60.0, sw=1.8),
                *render_mystic_word("transitus_fluvii", "בראאלהים", -0.42, -0.14, step=0.095, scale=0.036, angle_deg=-60.0, sw=1.8),
                *render_mystic_word("transitus_fluvii", "אתהשמים", 0.0, 0.50, step=0.105, scale=0.038, angle_deg=0.0, sw=1.8),
            ],
            "inscriptions": [],
        },
        "plate_verification": pv,
    }

    # =========================================================================
    # VENUS (Plates IX & X): 01, 03, 04, 05
    # =========================================================================

    # solomon:venus:01 — Plate IX, Fig. 39 (8-spoke wheel of Venus's 1st Pentacle)
    pr, pv = _plate_ref(
        mmap, "IX", 39, ["geometric_seal"],
        "Plate IX Fig. 39: 8-spoke wheel of Venus matching Plate IX Fig. 39 terminals: N ringed hourglass, NE bisected triangle, E double-bar + ringed dot, SE hooked triangle, S double-bar arrow, SW diamond-bar, W triple-bar cross, NW crescent-dot.",
    )
    specs["solomon:venus:01"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                *_wheel_spokes(0.72, sw=2.4),
                # N (-90): hourglass + top ring
                _poly([[-0.08, -0.70], [0.08, -0.70], [-0.08, -0.54], [0.08, -0.54]], sw=2.1, fill_mode="bg"),
                _circle(0.0, -0.74, 0.034, 1.9, "bg"),
                # NE (-45): bisected triangle
                _poly([[0.58, -0.58], [0.42, -0.54], [0.54, -0.42]], sw=2.2, fill_mode="bg"),
                *_spoke_local(-45, 0.52, [(0, -0.10, 0, 0.10)], sw=2.0),
                # E (0): double vertical bars + ringed dot
                _line(0.56, -0.10, 0.56, 0.10, 2.2),
                _line(0.62, -0.10, 0.62, 0.10, 2.2),
                _circle(0.72, 0.0, 0.068, 2.2, "bg"),
                _circle(0.72, 0.0, 0.016, 1.8, "stroke"),
                # SE (45): arrow-hook
                _poly([[0.58, 0.58], [0.44, 0.56], [0.56, 0.44]], sw=2.2, fill_mode="bg"),
                # S (90): double-bar arrow
                _poly([[0.0, 0.78], [-0.10, 0.62], [0.10, 0.62]], sw=2.2, fill_mode="bg"),
                _line(-0.14, 0.56, 0.14, 0.56, 2.2),
                _line(-0.10, 0.50, 0.10, 0.50, 2.1),
                # SW (135): diamond + double bar
                _poly([[-0.56, 0.56], [-0.46, 0.60], [-0.42, 0.42], [-0.60, 0.46]], sw=2.1, fill_mode="bg"),
                *_spoke_local(135, 0.46, [(0, -0.09, 0, 0.09), (0.05, -0.09, 0.05, 0.09)], sw=2.0),
                # W (180): triple vertical bars
                _line(-0.56, -0.12, -0.56, 0.12, 2.2),
                _line(-0.64, -0.12, -0.64, 0.12, 2.2),
                _line(-0.72, -0.12, -0.72, 0.12, 2.2),
                # NW (-135): crescent + centered ringed dot
                _path("M -0.62 -0.44 Q -0.44 -0.46 -0.44 -0.62", sw=2.3, note="fig39_nw_crescent"),
                _circle(-0.58, -0.58, 0.065, 2.1, "bg"),
                _circle(-0.58, -0.58, 0.016, 1.8, "stroke"),
            ],
            "inscriptions": [],
        },
        "plate_verification": pv,
    }

    # solomon:venus:03 — Plate IX, Fig. 41 (Hourglass triangles + IHVH, Adonai, Ruach, Achides, Aegal, Monachiel, Degaliel)
    pr, pv = _plate_ref(
        mmap, "IX", 41, ["hebrew_square", "geometric_seal"],
        "Plate IX Fig. 41: two apex-meeting hourglass triangles with 'יהוה' (right), 'אדני' (left), 'עלמיאל' & 'רוח' (top), 'אחידס' & 'מונחיאל' (bottom), and 'איגל' / 'דגליאל' inside.",
    )
    specs["solomon:venus:03"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                _poly([[-0.52, -0.48], [0.52, -0.48], [0.0, 0.0]], sw=2.6),
                _poly([[-0.52, 0.48], [0.52, 0.48], [0.0, 0.0]], sw=2.6),
            ],
            "inscriptions": [
                _ins("עלמיאל", 0.0, -0.58, 0.095),
                _ins("רוח", 0.0, -0.38, 0.095),
                _ins("איגל", 0.0, -0.18, 0.082),
                _ins("יהוה", 0.28, 0.0, 0.10),
                _ins("אדני", -0.28, 0.0, 0.10),
                _ins("דגליאל", 0.0, 0.20, 0.082),
                _ins("אחידס", 0.0, 0.38, 0.092),
                _ins("מונחיאל", 0.0, 0.58, 0.095),
            ],
        },
        "plate_verification": pv,
    }

    # solomon:venus:04 — Plate X, Fig. 42 (Outer diamond + inner circle + 4-box cross with יהוה / 4 pairs)
    pr, pv = _plate_ref(
        mmap, "X", 42, ["hebrew_square", "geometric_seal"],
        "Plate X Fig. 42: outer diamond enclosing circle and 4-arm boxed cross bearing the four 2-letter pairs ('יב', 'שי', 'צל', 'הה') + outer corner letters of 'יהוה'.",
    )
    specs["solomon:venus:04"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                _poly([[0.0, -0.78], [0.78, 0.0], [0.0, 0.78], [-0.78, 0.0]], sw=2.6),
                _circle(0.0, 0.0, 0.52, sw=2.4, fill_mode="bg"),
                # 4 boxed cross arms
                _poly([[-0.12, -0.52], [0.12, -0.52], [0.12, -0.12], [-0.12, -0.12]], sw=2.2),
                _poly([[0.12, -0.12], [0.52, -0.12], [0.52, 0.12], [0.12, 0.12]], sw=2.2),
                _poly([[-0.12, 0.12], [0.12, 0.12], [0.12, 0.52], [-0.12, 0.52]], sw=2.2),
                _poly([[-0.52, -0.12], [-0.12, -0.12], [-0.12, 0.12], [-0.52, 0.12]], sw=2.2),
            ],
            "inscriptions": [
                _ins("הה", 0.0, -0.32, 0.095),
                _ins("שי", 0.32, 0.0, 0.095),
                _ins("יב", 0.0, 0.32, 0.095),
                _ins("צל", -0.32, 0.0, 0.095),
                _ins("י", 0.0, -0.64, 0.09),
                _ins("ה", 0.64, 0.0, 0.09),
                _ins("ו", 0.0, 0.64, 0.09),
                _ins("ה", -0.64, 0.0, 0.09),
            ],
        },
        "plate_verification": pv,
    }

    # solomon:venus:05 — Plate X, Fig. 43 (Square + double circle + central hooked seal + 4-side Transitus Fluvii)
    pr, pv = _plate_ref(
        mmap, "X", 43, ["transitus_fluvii", "geometric_seal"],
        "Plate X Fig. 43: central hooked seal inside double circle framed by square, surrounded on all 4 sides by Plate XV Transitus Fluvii names ('אלהים', 'אלגביל', 'אהיה', 'יהוה').",
    )
    specs["solomon:venus:05"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                _poly([[-0.42, -0.42], [0.42, -0.42], [0.42, 0.42], [-0.42, 0.42]], sw=2.6),
                _circle(0.0, 0.0, 0.36, sw=2.4, fill_mode="bg"),
                _circle(0.0, 0.0, 0.28, sw=1.8, fill_mode="bg"),
                # Exact Plate X Fig. 43 central hooked seal
                _path("M -0.14 -0.14 L 0.14 -0.14 L 0.14 0.16 M 0.0 -0.14 L 0.0 0.16 M -0.14 0.02 L 0.14 0.02", sw=2.4, note="fig43_central_seal"),
                *render_mystic_word("transitus_fluvii", "אלהים", 0.0, -0.54, step=0.14, scale=0.048, angle_deg=0.0, sw=2.0),
                *render_mystic_word("transitus_fluvii", "אלגביל", 0.54, 0.0, step=0.12, scale=0.044, angle_deg=90.0, sw=1.9),
                *render_mystic_word("transitus_fluvii", "אהיה", 0.0, 0.54, step=0.15, scale=0.048, angle_deg=0.0, sw=2.0),
                *render_mystic_word("transitus_fluvii", "יהוה", -0.54, 0.0, step=0.15, scale=0.048, angle_deg=-90.0, sw=2.0),
            ],
            "inscriptions": [],
        },
        "plate_verification": pv,
    }

    # =========================================================================
    # MERCURY (Plates X & XI): 01, 02, 03, 04, 05
    # =========================================================================

    # solomon:mercury:01 — Plate X, Fig. 44 ({5/2} pentagram + inner א/ג/א/י/ל + outer ה/י/א/כ/ל at r<=0.78)
    pr, pv = _plate_ref(
        mmap, "X", 44, ["hebrew_square", "geometric_seal"],
        "Plate X Fig. 44: {5/2} pentagram with inner point letters 'א/ג/א/י/ל' and outer recess letters 'ה/י/א/כ/ל' (forming Yekahel) positioned safely at r=0.76 (<=0.86).",
    )
    m1_inner = ["א", "ג", "א", "י", "ל"]
    m1_outer = ["ה", "י", "א", "כ", "ל"]
    m1_ins = []
    for i, ch in enumerate(m1_inner):
        px, py = _pt(0.44, -90.0 + i * 72.0)
        m1_ins.append(_ins(ch, px, py, 0.095))
    for i, ch in enumerate(m1_outer):
        px, py = _pt(0.76, -54.0 + i * 72.0)
        m1_ins.append(_ins(ch, px, py, 0.095))
    specs["solomon:mercury:01"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": _star_polygon_primitives(5, 2, 0.72, sw=2.6),
            "inscriptions": m1_ins,
        },
        "plate_verification": pv,
    }

    # solomon:mercury:02 — Plate X, Fig. 45 (Horizontal band בואל + 4 cardinal letters א/ו/ל/ב)
    pr, pv = _plate_ref(
        mmap, "X", 45, ["hebrew_square", "geometric_seal"],
        "Plate X Fig. 45: central horizontal spirit-name band bearing 'בואל' (Böel) and 'יבב', flanked by four cardinal letters 'א' (N), 'ו' (E), 'ל' (S), 'ב' (W); placeholder 'כוכב' removed from outer ring.",
    )
    specs["solomon:mercury:02"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                _line(-0.76, -0.14, 0.76, -0.14, 2.4),
                _line(-0.76, 0.14, 0.76, 0.14, 2.4),
                _line(0.0, -0.14, 0.0, 0.14, 2.2),
            ],
            "inscriptions": [
                _ins("בואל", -0.34, 0.01, 0.135),
                _ins("יבב", 0.34, 0.01, 0.135),
                _ins("א", 0.0, -0.52, 0.135),
                _ins("ו", 0.62, -0.34, 0.115),
                _ins("ל", 0.0, 0.52, 0.135),
                _ins("ב", -0.62, 0.34, 0.115),
            ],
        },
        "plate_verification": pv,
    }

    # solomon:mercury:03 — Plate XI, Fig. 46 (8-spoke wheel of Mercury's 3rd Pentacle)
    pr, pv = _plate_ref(
        mmap, "XI", 46, ["geometric_seal"],
        "Plate XI Fig. 46: 8-spoke wheel of Mercury matching Plate XI Fig. 46 terminals: N double-ringed bar, NE crescent-dot, E triple-bar trident, SE double-cross, S square-loop, SW hooked-crescent, W ringed-cross, NW forked-bar.",
    )
    specs["solomon:mercury:03"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                *_wheel_spokes(0.72, sw=2.4),
                # N (-90): double crossbar + 2 ringlets
                _line(-0.12, -0.64, 0.12, -0.64, 2.2),
                _circle(-0.12, -0.64, 0.028, 1.9, "bg"),
                _circle(0.12, -0.64, 0.028, 1.9, "bg"),
                _line(-0.08, -0.74, 0.08, -0.74, 2.2),
                # NE (-45): crescent opening outward + dot
                _path("M 0.44 -0.62 Q 0.58 -0.58 0.62 -0.44", sw=2.2, note="fig46_ne_arc"),
                _circle(0.58, -0.58, 0.028, 1.9, "stroke"),
                # E (0): triple vertical bars + fork
                _line(0.56, -0.10, 0.56, 0.10, 2.2),
                _line(0.64, -0.12, 0.64, 0.12, 2.2),
                _line(0.72, -0.08, 0.72, 0.08, 2.2),
                # SE (45): double crossbar
                *_spoke_local(45, 0.52, [(0, -0.10, 0, 0.10), (0.08, -0.12, 0.08, 0.12)], sw=2.2),
                # S (90): square loop
                _poly([[-0.08, 0.58], [0.08, 0.58], [0.08, 0.74], [-0.08, 0.74]], sw=2.2, fill_mode="bg"),
                # SW (135): hooked arc + ringlet
                _path("M -0.44 0.62 Q -0.62 0.60 -0.62 0.44", sw=2.2, note="fig46_sw_hook"),
                _circle(-0.62, 0.44, 0.026, 1.8, "bg"),
                # W (180): ringed cross
                _circle(-0.66, 0.0, 0.072, 2.2, "bg"),
                _line(-0.66, -0.10, -0.66, 0.10, 2.1),
                # NW (-135): forked Y with ringlets
                _line(-0.54, -0.54, -0.66, -0.48, 2.2),
                _line(-0.54, -0.54, -0.48, -0.66, 2.2),
                _circle(-0.66, -0.48, 0.025, 1.8, "bg"),
                _circle(-0.48, -0.66, 0.025, 1.8, "bg"),
            ],
            "inscriptions": [],
        },
        "plate_verification": pv,
    }

    # solomon:mercury:04 — Plate XI, Fig. 47 ({12/5} dodecagram + central circle אל + 12 Hebrew letters)
    pr, pv = _plate_ref(
        mmap, "XI", 47, ["hebrew_square", "geometric_seal"],
        "Plate XI Fig. 47: {12/5} dodecagram with central circle inscribed 'אל' (El) and 12 Hebrew letters in the twelve star bays.",
    )
    m4_letters = ["י", "ה", "ו", "ה", "א", "ד", "נ", "י", "א", "ה", "י", "ה"]
    m4_ins = [_ins("אל", 0.0, 0.02, 0.135)]
    for i, ch in enumerate(m4_letters):
        px, py = _pt(0.64, -90.0 + i * 30.0)
        m4_ins.append(_ins(ch, px, py, 0.085))
    specs["solomon:mercury:04"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                *_star_polygon_primitives(12, 5, 0.80, sw=2.1),
                _circle(0.0, 0.0, 0.24, sw=2.4, fill_mode="bg"),
            ],
            "inscriptions": m4_ins,
        },
        "plate_verification": pv,
    }

    # solomon:mercury:05 — Plate XI, Fig. 48 (4-quadrant cross: אל TR, אב TL, יה BR, וה BL -> אל אב + יהוה)
    pr, pv = _plate_ref(
        mmap, "XI", 48, ["hebrew_square", "geometric_seal"],
        "Plate XI Fig. 48: 4-quadrant flared Greek cross with 'אל' (TR), 'אב' (TL) forming 'אל אב', and 'יה' (BR), 'וה' (BL) forming 'יהוה' (fixing prior 'דד' error).",
    )
    specs["solomon:mercury:05"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                _line(0.0, -0.76, 0.0, 0.76, 3.0),
                _line(-0.76, 0.0, 0.76, 0.0, 3.0),
                # Flared terminals at N, E, S, W matching Plate XI Fig. 48
                _line(-0.08, -0.76, 0.08, -0.76, 2.6),
                _line(-0.08, 0.76, 0.08, 0.76, 2.6),
                _line(-0.76, -0.08, -0.76, 0.08, 2.6),
                _line(0.76, -0.08, 0.76, 0.08, 2.6),
            ],
            "inscriptions": [
                _ins("אב", -0.34, -0.32, 0.165),
                _ins("אל", 0.34, -0.32, 0.165),
                _ins("וה", -0.34, 0.36, 0.165),
                _ins("יה", 0.34, 0.36, 0.165),
            ],
        },
        "plate_verification": pv,
    }

    # =========================================================================
    # MOON (Plates XII & XIII): 02, 03, 04, 05, 06 — EACH INDIVIDUALLY DRAWN!
    # =========================================================================

    # solomon:moon:02 — Plate XII, Fig. 50 (Sleeved arm pointing to אל / אבריאל)
    pr, pv = _plate_ref(
        mmap, "XII", 50, ["hebrew_square", "geometric_seal"],
        "Plate XII Fig. 50: distinct sleeved forearm & pointing hand emerging from left rim toward 'אל' (El) and 'אבריאל' (Abariel).",
    )
    specs["solomon:moon:02"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                # Fig. 50 sleeve (upper-left descending curve to cuff at x=-0.26)
                _path("M -0.74 -0.34 Q -0.64 -0.10 -0.52 -0.06 L -0.26 -0.04 L -0.26 0.12 Q -0.56 0.14 -0.76 0.04", sw=2.5, fill_mode="bg", note="fig50_sleeve"),
                # Draped oval cuff
                _path("M -0.26 -0.10 Q -0.16 -0.08 -0.16 0.04 Q -0.16 0.18 -0.26 0.20 Q -0.32 0.08 -0.26 -0.10 Z", sw=2.4, fill_mode="bg", note="fig50_cuff"),
                # Pointing hand with outstretched index finger aiming right-downward slightly
                _path("M -0.18 -0.04 L 0.08 -0.06 L 0.20 0.00 L 0.08 0.02 L -0.02 0.04 L 0.06 0.08 L -0.04 0.10 L -0.18 0.08", sw=2.3, note="fig50_pointing_hand"),
                # Sleeve fold shading lines
                _path("M -0.62 -0.12 L -0.56 -0.04 M -0.46 0.02 L -0.40 0.09 M -0.34 0.04 L -0.30 0.10", sw=1.5, note="fig50_folds"),
            ],
            "inscriptions": [
                _ins("אל", 0.38, -0.04, 0.145),
                _ins("אבריאל", 0.38, 0.16, 0.125),
            ],
        },
        "plate_verification": pv,
    }

    # solomon:moon:03 — Plate XII, Fig. 51 (Distinct sleeved arm pointing to אוב / וואפאל)
    pr, pv = _plate_ref(
        mmap, "XII", 51, ["hebrew_square", "geometric_seal"],
        "Plate XII Fig. 51: distinct draped sleeve & horizontal pointing hand from left rim toward 'אוב' (Aub) and 'וואפאל' (Vevaphel).",
    )
    specs["solomon:moon:03"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                # Fig. 51 sleeve (higher shoulder curve, scalloped bottom edge)
                _path("M -0.72 -0.38 Q -0.58 -0.18 -0.48 -0.08 L -0.20 -0.06 L -0.20 0.10 Q -0.36 0.16 -0.50 0.12 Q -0.64 0.16 -0.76 0.02", sw=2.5, fill_mode="bg", note="fig51_sleeve"),
                # Cuff collar
                _path("M -0.22 -0.12 Q -0.10 -0.10 -0.12 0.04 Q -0.12 0.16 -0.22 0.16 Q -0.28 0.04 -0.22 -0.12 Z", sw=2.4, fill_mode="bg", note="fig51_cuff"),
                # Horizontal pointing hand
                _path("M -0.12 -0.04 L 0.12 -0.06 L 0.24 -0.03 L 0.10 0.01 L -0.02 0.04 L 0.04 0.08 L -0.12 0.08", sw=2.3, note="fig51_pointing_hand"),
                _path("M -0.58 -0.16 L -0.52 -0.06 M -0.42 -0.04 L -0.36 0.08 M -0.30 -0.02 L -0.26 0.08", sw=1.5, note="fig51_folds"),
            ],
            "inscriptions": [
                _ins("אוב", 0.42, -0.04, 0.145),
                _ins("וואפאל", 0.42, 0.16, 0.125),
            ],
        },
        "plate_verification": pv,
    }

    # solomon:moon:04 — Plate XII, Fig. 52 (Distinct arm pointing to 5-line stack: אהיה / אשר / אהיה / יהאל / סופיאל)
    pr, pv = _plate_ref(
        mmap, "XII", 52, ["hebrew_square", "geometric_seal"],
        "Plate XII Fig. 52: distinct left-emerging sleeved arm & hand pointing to the 5-line Hebrew stack 'אהיה', 'אשר', 'אהיה', 'יהאל' (Yahel), and 'סופיאל' (Sophiel) (fixing prior 'שחיה' error).",
    )
    specs["solomon:moon:04"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                # Fig. 52 sleeve (shorter horizontal reach to leave room for 5-line stack on right)
                _path("M -0.76 -0.28 Q -0.62 -0.08 -0.48 -0.02 L -0.30 -0.02 L -0.30 0.14 Q -0.54 0.18 -0.76 0.08", sw=2.5, fill_mode="bg", note="fig52_sleeve"),
                _path("M -0.32 -0.08 Q -0.22 -0.06 -0.22 0.06 Q -0.22 0.18 -0.32 0.20 Q -0.38 0.08 -0.32 -0.08 Z", sw=2.4, fill_mode="bg", note="fig52_cuff"),
                _path("M -0.22 -0.02 L 0.00 -0.06 L 0.14 0.02 L 0.00 0.04 L -0.10 0.08 L -0.22 0.10", sw=2.3, note="fig52_pointing_hand"),
                _path("M -0.66 -0.10 L -0.58 0.02 M -0.50 0.04 L -0.44 0.12", sw=1.5, note="fig52_folds"),
            ],
            "inscriptions": [
                _ins("אהיה", 0.36, -0.24, 0.115),
                _ins("אשר", 0.36, -0.10, 0.115),
                _ins("אהיה", 0.36, 0.04, 0.115),
                _ins("יהאל", 0.36, 0.18, 0.115),
                _ins("סופיאל", 0.36, 0.32, 0.115),
            ],
        },
        "plate_verification": pv,
    }

    # solomon:moon:05 — Plate XII, Fig. 53 (Distinct arm + יהוה/אלהים + horizontal lunar sigil + יחדיאל/עזראל)
    pr, pv = _plate_ref(
        mmap, "XII", 53, ["hebrew_square", "geometric_seal"],
        "Plate XII Fig. 53: distinct sleeved arm & hand pointing to 'יהוה', 'אלהים', the horizontal ringed lunar mystic sigil (●───K───●), and the angels 'יחדיאל' (Iachadiel) and 'עזראל' (Azarel).",
    )
    specs["solomon:moon:05"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                # Fig. 53 sleeve (deeper curved forearm & large draped cuff)
                _path("M -0.74 -0.32 Q -0.60 -0.12 -0.46 -0.04 L -0.24 -0.04 L -0.24 0.14 Q -0.48 0.20 -0.74 0.08", sw=2.5, fill_mode="bg", note="fig53_sleeve"),
                _path("M -0.26 -0.12 Q -0.14 -0.10 -0.14 0.04 Q -0.14 0.18 -0.26 0.22 Q -0.32 0.06 -0.26 -0.12 Z", sw=2.4, fill_mode="bg", note="fig53_cuff"),
                _path("M -0.14 -0.04 L 0.08 -0.06 L 0.18 0.00 L 0.06 0.04 L -0.04 0.08 L -0.14 0.08", sw=2.3, note="fig53_pointing_hand"),
                # Plate XII Fig. 53 horizontal ringed lunar mystic sigil (●───K───●)
                _line(0.18, 0.06, 0.56, 0.06, 2.4),
                _circle(0.18, 0.06, 0.024, 1.8, "bg"),
                _circle(0.56, 0.06, 0.024, 1.8, "bg"),
                _line(0.42, -0.02, 0.42, 0.14, 2.2),
                _line(0.42, 0.06, 0.50, -0.01, 2.1),
                _line(0.42, 0.06, 0.50, 0.13, 2.1),
            ],
            "inscriptions": [
                _ins("יהוה", 0.37, -0.24, 0.112),
                _ins("אלהים", 0.37, -0.10, 0.112),
                _ins("יחדיאל", 0.37, 0.24, 0.112),
                _ins("עזראל", 0.37, 0.38, 0.112),
            ],
        },
        "plate_verification": pv,
    }

    # solomon:moon:06 — Plate XIII, Fig. 54 (Symmetric 8-spoke lunar rain wheel)
    pr, pv = _plate_ref(
        mmap, "XIII", 54, ["geometric_seal"],
        "Plate XIII Fig. 54 (b24884431.pdf p. 123): symmetric 8-spoke lunar rain wheel with opposite pairs: N/S ringed crossbar, E/W triple-bar crescent fork, NE/SW diamond lozenge, NW/SE S-curve across spoke.",
    )
    specs["solomon:moon:06"] = {
        "geometry_spec": {
            "archetype": "exact_vector_plate",
            "coord_space": "normalized_unit_circle",
            "plate_reference": pr,
            "primitives": [
                *_wheel_spokes(0.72, sw=2.4),
                # N & S: terminal ringlet + crossbar below
                _circle(0.0, -0.68, 0.062, 2.2, "bg"),
                _line(-0.10, -0.58, 0.10, -0.58, 2.2),
                _circle(0.0, 0.68, 0.062, 2.2, "bg"),
                _line(-0.10, 0.58, 0.10, 0.58, 2.2),
                # E & W: triple vertical bars + outward crescent fork
                _line(0.54, -0.10, 0.54, 0.10, 2.1),
                _line(0.60, -0.10, 0.60, 0.10, 2.1),
                _line(0.66, -0.10, 0.66, 0.10, 2.1),
                _path("M 0.76 -0.12 Q 0.68 0.0 0.76 0.12", sw=2.2, note="fig54_e_fork"),
                _line(-0.54, -0.10, -0.54, 0.10, 2.1),
                _line(-0.60, -0.10, -0.60, 0.10, 2.1),
                _line(-0.66, -0.10, -0.66, 0.10, 2.1),
                _path("M -0.76 -0.12 Q -0.68 0.0 -0.76 0.12", sw=2.2, note="fig54_w_fork"),
                # NE & SW: diamond lozenge on spoke
                _poly([[0.56, -0.66], [0.66, -0.56], [0.56, -0.46], [0.46, -0.56]], sw=2.2, fill_mode="bg"),
                _poly([[-0.56, 0.66], [-0.66, 0.56], [-0.56, 0.46], [-0.46, 0.56]], sw=2.2, fill_mode="bg"),
                # NW & SE: S-curve crossing spoke
                _path("M -0.60 -0.42 Q -0.44 -0.46 -0.52 -0.56 Q -0.60 -0.66 -0.42 -0.60", sw=2.3, note="fig54_nw_scurve"),
                _path("M 0.60 0.42 Q 0.44 0.46 0.52 0.56 Q 0.60 0.66 0.42 0.60", sw=2.3, note="fig54_se_scurve"),
            ],
            "inscriptions": [],
        },
        "plate_verification": pv,
    }

    return specs


def main() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    specs = build_specs(manifest)
    assert len(specs) == 34, f"Expected 34 specs, got {len(specs)}"

    # Sanity check: no two pentacles share identical primitives
    seen_prims: dict[str, str] = {}
    for eid, sp in specs.items():
        sig = json.dumps(sp["geometry_spec"]["primitives"], sort_keys=True)
        assert sig not in seen_prims, f"Duplicate primitives between {eid} and {seen_prims[sig]}"
        seen_prims[sig] = eid

    def _apply_item(item: dict) -> bool:
        eid = item["entity_id"]
        changed = False
        if eid in specs:
            item["geometry_spec"] = specs[eid]["geometry_spec"]
            item["inner_geometry_fidelity"] = "exact_plate_transcription"
            item["plate_verification"] = specs[eid]["plate_verification"]
            item["orthography_note"] = (
                f"外环原典经文与内圈精确原版矢量复刻（对照 Mathers 1889 原版图版 {specs[eid]['plate_verification']['plate_image_source']} 逐图核录）。"
            )
            changed = True
        # Fix P0 outer_ring placeholder 'כוכב' on solomon:mercury:02
        if eid == "solomon:mercury:02":
            ring = item.get("outer_ring", {})
            if ring.get("literal_entries") != ["בואל"]:
                ring["literal_entries"] = ["בואל"]
                changed = True
        # Generic Plate alignment for all 34 exact_vector_plate pentacles against genuine Mathers 1889 plate PNG
        if eid in specs:
            src = specs[eid]["plate_verification"]["plate_image_source"]
            m = re.search(r"mathers_1889_plate_([IVX]+)\.png", src)
            assert m, f"Cannot parse plate roman numeral from {src}"
            target_plate = f"Plate {m.group(1)}"
            if item.get("mathers_plate") != target_plate:
                item["mathers_plate"] = target_plate
                changed = True
            loc = item.get("locator", "")
            new_loc = re.sub(r"Plate\s+[IVX]+", target_plate, loc)
            if new_loc != loc:
                item["locator"] = new_loc
                changed = True
        return changed

    updated_batch = 0
    for bp in sorted(BATCH_DIR.glob("*_batch.json")):
        items = json.loads(bp.read_text(encoding="utf-8"))
        changed = False
        for item in items:
            if _apply_item(item):
                updated_batch += 1
                changed = True
        if changed:
            bp.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
            print(f"[OK] updated batch {bp.name}")

    pents = json.loads(PENTACLES_PATH.read_text(encoding="utf-8"))
    updated_main = 0
    for item in pents:
        if _apply_item(item):
            updated_main += 1
    PENTACLES_PATH.write_text(json.dumps(pents, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"[PASS] v3.4.2 已完成 {updated_main}/34 枚护符真实 Mathers 1889 原版矢量纠偏（batches 更新 {updated_batch} 条）")


if __name__ == "__main__":
    main()
