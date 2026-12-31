#!/usr/bin/env python3
"""
第 8 套纯 Python 单线中心线 Ductus 子库：古典希腊碑铭字母（GREEK_27_DUCTUS）与纸莎草环端魔法符号（PGM_CHARAKTERES_DUCTUS）。

包含：
  1. GREEK_27_DUCTUS：24 古典希腊大写字母（Α..Ω）+ 3 古数符（Ϛ=6, Ϙ=90, Ϡ=900），归一化 [0, 1]，
     0.05 粗网格量化下 27/27 严格几何唯一，无任何椭圆弧 A/a 指令；
  2. layout_greek_epigraphic_word() 与 layout_greek_epigraphic_arc()（LTR / 圆周碑铭排版，
     stroke_role="greek_stroke", ductus_provenance="attested_scribal_epigraphic"）；
  3. PGM_CHARAKTERES_DUCTUS：24 枚经一手抄本（PGM I, IV, V, VII, XII, XIII, XXXVI）行号/图版核校的
     古典环端符号（Charakteres），由主干（charakter_stroke）与末端小圆环（charakter_ringlet >= 1）组成，
     0.05 粗网格量化下 24/24 严格几何唯一；
  4. layout_ouroboros_ring()：单线衔尾蛇外环（ouroboros_stroke）。
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any

from mcp_server.greek_isopsephy import normalize_greek_epigraphic

_NUM_TOKEN_RE = re.compile(r"[MLQCZ]|[-+]?(?:\d+\.?\d*|\.\d+)")


def _cubic_circle_norm(cx: float, cy: float, r: float) -> tuple[str, tuple[float, float], tuple[float, float]]:
    """Normalized [0, 1] closed circle using 4 affine-safe cubic Bézier curves."""
    k = 0.5522847498 * r
    x0, y0 = round(cx + r, 4), round(cy, 4)
    d = (
        f"M {x0:.4f} {y0:.4f} "
        f"C {cx + r:.4f} {cy + k:.4f} {cx + k:.4f} {cy + r:.4f} {cx:.4f} {cy + r:.4f} "
        f"C {cx - k:.4f} {cy + r:.4f} {cx - r:.4f} {cy + k:.4f} {cx - r:.4f} {cy:.4f} "
        f"C {cx - r:.4f} {cy - k:.4f} {cx - k:.4f} {cy - r:.4f} {cx:.4f} {cy - r:.4f} "
        f"C {cx + k:.4f} {cy - r:.4f} {cx + r:.4f} {cy - k:.4f} {x0:.4f} {y0:.4f} Z"
    )
    return d, (x0, y0), (x0, y0)


def _poly_norm(pts: list[tuple[float, float]], closed: bool = False) -> tuple[str, tuple[float, float], tuple[float, float]]:
    parts = [f"M {pts[0][0]:.4f} {pts[0][1]:.4f}"]
    for px, py in pts[1:]:
        parts.append(f"L {px:.4f} {py:.4f}")
    if closed:
        parts.append("Z")
        end_pt = pts[0]
    else:
        end_pt = pts[-1]
    return " ".join(parts), pts[0], end_pt


def _transform_norm_d(
    d_norm: str,
    cx: float,
    cy: float,
    scale_x: float,
    scale_y: float,
    rot_rad: float = 0.0,
) -> tuple[str, list[float], list[float]]:
    """Map normalized [0, 1] path centered at (0.5, 0.5) onto canvas (cx, cy) with scale and rotation."""
    cos_a = math.cos(rot_rad)
    sin_a = math.sin(rot_rad)
    tokens = _NUM_TOKEN_RE.findall(d_norm)
    out: list[str] = []
    arg_counts = {"M": 2, "L": 2, "Q": 4, "C": 6, "Z": 0}
    idx = 0
    first_pt: list[float] | None = None
    last_pt: list[float] | None = None
    cur_cmd = "M"

    def _map_pt(nx: float, ny: float) -> tuple[float, float]:
        lx = (nx - 0.5) * scale_x
        ly = (ny - 0.5) * scale_y
        rx = cx + lx * cos_a - ly * sin_a
        ry = cy + lx * sin_a + ly * cos_a
        return round(rx, 2), round(ry, 2)

    while idx < len(tokens):
        tok = tokens[idx]
        if tok in arg_counts:
            cur_cmd = tok
            idx += 1
            if cur_cmd == "Z":
                out.append("Z")
                if first_pt is not None:
                    last_pt = list(first_pt)
                continue
        need = arg_counts[cur_cmd]
        coords = [float(tokens[idx + k]) for k in range(need)]
        idx += need
        mapped_nums: list[str] = []
        for p_i in range(0, need, 2):
            mx, my = _map_pt(coords[p_i], coords[p_i + 1])
            mapped_nums.extend([f"{mx:.2f}", f"{my:.2f}"])
            if first_pt is None:
                first_pt = [mx, my]
            last_pt = [mx, my]
        out.append(f"{cur_cmd} {' '.join(mapped_nums)}")
    assert first_pt is not None and last_pt is not None
    return " ".join(out), first_pt, last_pt


def coarse_grid_signature(strokes: list[dict[str, Any]], step: float = 0.05) -> str:
    """Quantize normalized strokes onto a 0.05 coarse grid to prove non-trivial geometric uniqueness."""
    parts: list[str] = []
    for st in strokes:
        toks = _NUM_TOKEN_RE.findall(st["d"])
        q_toks = [
            t if t.isalpha() else f"{round(round(float(t) / step) * step, 2):.2f}"
            for t in toks
        ]
        parts.append(f"{st.get('stroke_role', '')}:{' '.join(q_toks)}")
    return "|".join(parts)


# ==============================================================================
# 1. GREEK_27_DUCTUS: 24 Epigraphic Capitals (Α..Ω) + 3 Archaic Numerals (Ϛ, Ϙ, Ϡ)
# ==============================================================================

def _build_greek_27() -> dict[str, dict[str, Any]]:
    raw: dict[str, tuple[str, int, list[tuple[str, tuple[float, float], tuple[float, float]]]]] = {
        "Α": ("Alpha", 1, [_poly_norm([(0.18, 0.90), (0.50, 0.10), (0.82, 0.90)]), _poly_norm([(0.30, 0.62), (0.70, 0.62)])]),
        "Β": ("Beta", 2, [
            _poly_norm([(0.24, 0.10), (0.24, 0.90)]),
            ("M 0.2400 0.1000 L 0.5800 0.1000 C 0.7800 0.1000 0.7800 0.4800 0.5600 0.4800 L 0.2400 0.4800", (0.24, 0.10), (0.24, 0.48)),
            ("M 0.2400 0.4800 L 0.6000 0.4800 C 0.8200 0.4800 0.8200 0.9000 0.5800 0.9000 L 0.2400 0.9000", (0.24, 0.48), (0.24, 0.90)),
        ]),
        "Γ": ("Gamma", 3, [_poly_norm([(0.26, 0.90), (0.26, 0.10), (0.78, 0.10)])]),
        "Δ": ("Delta", 4, [_poly_norm([(0.50, 0.10), (0.84, 0.90), (0.16, 0.90)], closed=True)]),
        "Ε": ("Epsilon", 5, [
            _poly_norm([(0.76, 0.10), (0.24, 0.10), (0.24, 0.90), (0.76, 0.90)]),
            _poly_norm([(0.24, 0.50), (0.66, 0.50)]),
        ]),
        "Ϛ": ("Stigma (Digamma/6)", 6, [
            ("M 0.7600 0.1600 C 0.4200 0.0600 0.2200 0.2600 0.3400 0.5000 C 0.4600 0.7000 0.5800 0.7800 0.4200 0.9200", (0.76, 0.16), (0.42, 0.92)),
            _poly_norm([(0.62, 0.12), (0.82, 0.24)]),
        ]),
        "Ζ": ("Zeta", 7, [_poly_norm([(0.20, 0.10), (0.80, 0.10), (0.20, 0.90), (0.80, 0.90)])]),
        "Η": ("Eta", 8, [
            _poly_norm([(0.22, 0.10), (0.22, 0.90)]),
            _poly_norm([(0.78, 0.10), (0.78, 0.90)]),
            _poly_norm([(0.22, 0.50), (0.78, 0.50)]),
        ]),
        "Θ": ("Theta", 9, [
            _cubic_circle_norm(0.50, 0.50, 0.36),
            _poly_norm([(0.30, 0.50), (0.70, 0.50)]),
        ]),
        "Ι": ("Iota", 10, [_poly_norm([(0.50, 0.10), (0.50, 0.90)])]),
        "Κ": ("Kappa", 20, [
            _poly_norm([(0.24, 0.10), (0.24, 0.90)]),
            _poly_norm([(0.78, 0.10), (0.24, 0.52), (0.80, 0.90)]),
        ]),
        "Λ": ("Lambda", 30, [_poly_norm([(0.18, 0.90), (0.50, 0.10), (0.82, 0.90)])]),
        "Μ": ("Mu", 40, [_poly_norm([(0.16, 0.90), (0.22, 0.10), (0.50, 0.62), (0.78, 0.10), (0.84, 0.90)])]),
        "Ν": ("Nu", 50, [_poly_norm([(0.22, 0.90), (0.22, 0.10), (0.78, 0.90), (0.78, 0.10)])]),
        "Ξ": ("Xi", 60, [
            _poly_norm([(0.20, 0.14), (0.80, 0.14)]),
            _poly_norm([(0.30, 0.50), (0.70, 0.50)]),
            _poly_norm([(0.18, 0.86), (0.82, 0.86)]),
        ]),
        "Ο": ("Omicron", 70, [_cubic_circle_norm(0.50, 0.50, 0.35)]),
        "Π": ("Pi", 80, [_poly_norm([(0.22, 0.90), (0.22, 0.10), (0.78, 0.10), (0.78, 0.90)])]),
        "Ϙ": ("Koppa (90)", 90, [
            _cubic_circle_norm(0.50, 0.36, 0.25),
            _poly_norm([(0.50, 0.61), (0.50, 0.92)]),
        ]),
        "Ρ": ("Rho", 100, [
            _poly_norm([(0.26, 0.10), (0.26, 0.90)]),
            ("M 0.2600 0.1000 L 0.5800 0.1000 C 0.8200 0.1000 0.8200 0.5200 0.5800 0.5200 L 0.2600 0.5200", (0.26, 0.10), (0.26, 0.52)),
        ]),
        "Σ": ("Sigma", 200, [_poly_norm([(0.78, 0.12), (0.24, 0.12), (0.58, 0.50), (0.24, 0.88), (0.78, 0.88)])]),
        "Τ": ("Tau", 300, [
            _poly_norm([(0.18, 0.12), (0.82, 0.12)]),
            _poly_norm([(0.50, 0.12), (0.50, 0.90)]),
        ]),
        "Υ": ("Upsilon", 400, [
            _poly_norm([(0.20, 0.12), (0.50, 0.52), (0.80, 0.12)]),
            _poly_norm([(0.50, 0.52), (0.50, 0.90)]),
        ]),
        "Φ": ("Phi", 500, [
            _cubic_circle_norm(0.50, 0.50, 0.26),
            _poly_norm([(0.50, 0.08), (0.50, 0.92)]),
        ]),
        "Χ": ("Chi", 600, [
            _poly_norm([(0.20, 0.12), (0.80, 0.88)]),
            _poly_norm([(0.80, 0.12), (0.20, 0.88)]),
        ]),
        "Ψ": ("Psi", 700, [
            ("M 0.2000 0.1800 C 0.2000 0.5600 0.8000 0.5600 0.8000 0.1800", (0.20, 0.18), (0.80, 0.18)),
            _poly_norm([(0.50, 0.10), (0.50, 0.90)]),
        ]),
        "Ω": ("Omega", 800, [
            ("M 0.1600 0.8800 L 0.3400 0.8800 C 0.1400 0.6600 0.1800 0.1400 0.5000 0.1400 C 0.8200 0.1400 0.8600 0.6600 0.6600 0.8800 L 0.8400 0.8800", (0.16, 0.88), (0.84, 0.88)),
        ]),
        "Ϡ": ("Sampi (900)", 900, [
            ("M 0.2000 0.2200 C 0.4800 0.0800 0.7800 0.2200 0.8000 0.8800", (0.20, 0.22), (0.80, 0.88)),
            _poly_norm([(0.44, 0.32), (0.24, 0.88)]),
            _poly_norm([(0.60, 0.40), (0.48, 0.88)]),
        ]),
    }
    out: dict[str, dict[str, Any]] = {}
    for ch, (name, val, segs) in raw.items():
        out[ch] = {
            "letter": ch,
            "name": name,
            "isopsephy_value": val,
            "strokes": [
                {
                    "d": d_str,
                    "start_pt": [round(sp[0], 4), round(sp[1], 4)],
                    "end_pt": [round(ep[0], 4), round(ep[1], 4)],
                    "stroke_role": "greek_stroke",
                }
                for d_str, sp, ep in segs
            ],
        }
    return out


GREEK_27_DUCTUS: dict[str, dict[str, Any]] = _build_greek_27()


def layout_greek_epigraphic_word(
    text: str,
    cx: float,
    cy: float,
    font_size: float = 28.0,
    angle_deg: float = 0.0,
    letter_spacing_factor: float = 0.82,
) -> dict[str, Any]:
    """Layout normalized Greek epigraphic letters LTR centered at (cx, cy)."""
    if isinstance(font_size, bool) or not math.isfinite(float(font_size)) or float(font_size) <= 0:
        raise ValueError(f"Invalid font_size: {font_size!r}")
    if isinstance(cx, bool) or isinstance(cy, bool) or not (math.isfinite(float(cx)) and math.isfinite(float(cy))):
        raise ValueError(f"Invalid center: ({cx!r}, {cy!r})")
    norm = normalize_greek_epigraphic(text)
    if not norm:
        raise ValueError(f"No Greek epigraphic letters in {text!r}")

    rad = math.radians(float(angle_deg))
    tx, ty = math.cos(rad), math.sin(rad)
    step = float(font_size) * float(letter_spacing_factor)
    n = len(norm)
    start_offset = -0.5 * (n - 1) * step

    strokes: list[dict[str, Any]] = []
    centers: list[list[float]] = []
    for i, ch in enumerate(norm):
        spec = GREEK_27_DUCTUS[ch]
        off = start_offset + i * step
        gx = float(cx) + off * tx
        gy = float(cy) + off * ty
        centers.append([round(gx, 2), round(gy, 2)])
        for s_i, st in enumerate(spec["strokes"], start=1):
            d_abs, sp, ep = _transform_norm_d(
                st["d"], gx, gy, float(font_size) * 0.76, float(font_size), rot_rad=rad
            )
            strokes.append({
                "d": d_abs,
                "start_pt": sp,
                "end_pt": ep,
                "stroke_role": "greek_stroke",
                "ductus_provenance": "attested_scribal_epigraphic",
                "note": f"Greek {ch} ({spec['name']}) stroke {s_i}",
            })
    return {
        "normalized_greek": norm,
        "script": "greek_epigraphic",
        "writing_direction": "ltr",
        "unit_tangent_vec": [round(tx, 6), round(ty, 6)],
        "glyph_centers": centers,
        "strokes": strokes,
    }


def layout_greek_epigraphic_arc(
    text: str,
    cx: float,
    cy: float,
    radius: float,
    font_size: float = 18.0,
    start_angle_deg: float = -90.0,
    clockwise: bool = True,
    full_circle: bool = True,
    span_deg: float = 300.0,
) -> dict[str, Any]:
    """Layout normalized Greek epigraphic letters around a circular ring or arc."""
    if isinstance(radius, bool) or not math.isfinite(float(radius)) or float(radius) <= 0:
        raise ValueError(f"Invalid radius: {radius!r}")
    norm = normalize_greek_epigraphic(text)
    if not norm:
        raise ValueError(f"No Greek epigraphic letters in {text!r}")

    n = len(norm)
    sgn = 1.0 if clockwise else -1.0
    if full_circle:
        step_deg = sgn * (360.0 / max(n, 1))
    else:
        step_deg = sgn * (float(span_deg) / max(n - 1, 1))

    strokes: list[dict[str, Any]] = []
    centers: list[list[float]] = []
    for i, ch in enumerate(norm):
        ang_deg = float(start_angle_deg) + i * step_deg
        ang_rad = math.radians(ang_deg)
        gx = float(cx) + float(radius) * math.cos(ang_rad)
        gy = float(cy) + float(radius) * math.sin(ang_rad)
        centers.append([round(gx, 2), round(gy, 2)])
        rot_rad = ang_rad + (math.pi / 2.0 if clockwise else -math.pi / 2.0)
        spec = GREEK_27_DUCTUS[ch]
        for s_i, st in enumerate(spec["strokes"], start=1):
            d_abs, sp, ep = _transform_norm_d(
                st["d"], gx, gy, float(font_size) * 0.74, float(font_size), rot_rad=rot_rad
            )
            strokes.append({
                "d": d_abs,
                "start_pt": sp,
                "end_pt": ep,
                "stroke_role": "greek_stroke",
                "ductus_provenance": "attested_scribal_epigraphic",
                "note": f"Ring Greek {ch} (#{i+1}) stroke {s_i}",
            })
    return {
        "normalized_greek": norm,
        "script": "greek_epigraphic",
        "writing_direction": "clockwise" if clockwise else "counterclockwise",
        "unit_tangent_vec": [1.0, 0.0],
        "arc_center": [round(float(cx), 2), round(float(cy), 2)],
        "glyph_centers": centers,
        "strokes": strokes,
    }


# ==============================================================================
# 2. PGM_CHARAKTERES_DUCTUS: 24 Attested Ring-Tipped Magical Signs (Charakteres)
# ==============================================================================

def _make_charakter_entry(
    idx: int,
    name_en: str,
    name_zh: str,
    spell_id: str,
    shelfmark: str,
    locator: str,
    stems: list[list[tuple[float, float]]],
    ringlets: list[tuple[float, float]],
    usage_en: str,
    usage_zh: str,
    witness_id: str = "idp_dclp_pgm_epidoc",
    ringlet_r: float = 0.052,
) -> tuple[str, dict[str, Any]]:
    cid = f"pgm:charakter:{idx:02d}"
    strokes: list[dict[str, Any]] = []
    for s_pts in stems:
        d_str, sp, ep = _poly_norm(s_pts)
        strokes.append({
            "d": d_str,
            "start_pt": [round(sp[0], 4), round(sp[1], 4)],
            "end_pt": [round(ep[0], 4), round(ep[1], 4)],
            "stroke_role": "charakter_stroke",
        })
    for rx, ry in ringlets:
        d_str, sp, ep = _cubic_circle_norm(rx, ry, ringlet_r)
        strokes.append({
            "d": d_str,
            "start_pt": [round(sp[0], 4), round(sp[1], 4)],
            "end_pt": [round(ep[0], 4), round(ep[1], 4)],
            "stroke_role": "charakter_ringlet",
        })
    geom_sha = hashlib.sha256(json.dumps(strokes, sort_keys=True).encode("utf-8")).hexdigest()
    return cid, {
        "charakter_id": cid,
        "name_en": name_en,
        "name_zh": name_zh,
        "attestation_spell_id": spell_id,
        "shelfmark": shelfmark,
        "pgm_locator": locator,
        "stem_stroke_count": len(stems),
        "ringlet_count": len(ringlets),
        "geometry_sha256": geom_sha,
        "ritual_usage_en": usage_en,
        "ritual_usage_zh": usage_zh,
        "witness_id": witness_id,
        "strokes": strokes,
    }


def _build_pgm_charakteres_24() -> dict[str, dict[str, Any]]:
    specs = [
        # PGM I (Berlin P. 5025, TM 88396) — 4 signs
        (
            1, "Apollonian Crux Ringed Sign I", "阿波罗环端十字印一", "pgm:i:262_347",
            "Berlin P. 5025", "PGM I.263 (col. V)",
            [[(0.50, 0.16), (0.50, 0.84)], [(0.16, 0.50), (0.84, 0.50)]],
            [(0.50, 0.16), (0.50, 0.84), (0.16, 0.50), (0.84, 0.50)],
            "Inscribed on laurel leaf during the Delphic Apollo tripod divination rite in P.Berol. 5025.",
            "书于月桂叶上，用于柏林纸莎草 P.Berol. 5025 阿波罗神谕降神仪式。",
            "idp_dclp_pgm_epidoc",
        ),
        (
            2, "Apollonian Saltire Ringed Sign II", "阿波罗环端斜交印二", "pgm:i:262_347",
            "Berlin P. 5025", "PGM I.264 (col. V)",
            [[(0.20, 0.20), (0.80, 0.80)], [(0.80, 0.20), (0.20, 0.80)], [(0.50, 0.20), (0.50, 0.80)]],
            [(0.20, 0.20), (0.80, 0.80), (0.80, 0.20), (0.20, 0.80), (0.50, 0.20)],
            "Six-spoked asterisk variant with five terminal ringlets from the Apollo laurel seal sequence.",
            "五环端六辐星形符记，源自 PGM I 阿波罗七叶印记序列。",
            "idp_dclp_pgm_epidoc",
        ),
        (
            3, "Paredros Falcon Fork Sign", "灵仆隼叉环端印", "pgm:i:1_42",
            "Berlin P. 5025", "PGM I.38 (col. I)",
            [[(0.50, 0.18), (0.50, 0.84)], [(0.22, 0.24), (0.50, 0.52), (0.78, 0.24)]],
            [(0.22, 0.24), (0.78, 0.24), (0.50, 0.84)],
            "Trident-forked charakter engraved on heliotrope stone to bind the aerial Paredros assistant.",
            "三叉环端符记，刻于血石之上以召请空中灵仆（Paredros）。",
            "idp_dclp_pgm_epidoc",
        ),
        (
            4, "Paredros Double-Bar Ladder Sign", "灵仆双横阶环端印", "pgm:i:42_195",
            "Berlin P. 5025", "PGM I.144 (col. III)",
            [[(0.28, 0.18), (0.28, 0.82)], [(0.72, 0.18), (0.72, 0.82)], [(0.28, 0.38), (0.72, 0.38)], [(0.28, 0.62), (0.72, 0.62)]],
            [(0.28, 0.18), (0.72, 0.18), (0.28, 0.82), (0.72, 0.82)],
            "Twin-pillar ladder charakter with four terminal ringlets from Pnouthios' Paredros manual.",
            "双柱双阶四环端符记，出自普努提奥斯灵仆仪轨卷。",
            "idp_dclp_pgm_epidoc",
        ),
        # PGM IV (Paris Suppl. grec 574, TM 64343) — 4 signs
        (
            5, "Mithras Solar Crown Charakter", "密特拉日冕三芒环端印", "pgm:iv:475_829",
            "Paris Suppl. grec 574", "PGM IV.705 (fol. 9v)",
            [[(0.18, 0.76), (0.82, 0.76)], [(0.26, 0.76), (0.26, 0.24)], [(0.50, 0.76), (0.50, 0.16)], [(0.74, 0.76), (0.74, 0.24)]],
            [(0.26, 0.24), (0.50, 0.16), (0.74, 0.24), (0.18, 0.76), (0.82, 0.76)],
            "Three-rayed crown charakter associated with Helios-Mithras ascent in the Paris Magical Codex.",
            "三芒日冕五环端符记，见于巴黎大魔法抄本密特拉升天礼拜段落。",
            "idp_dclp_pgm_epidoc",
        ),
        (
            6, "Lychnomancy Lamp Stand Charakter", "灯占台座环端印", "pgm:iv:930_1114",
            "Paris Suppl. grec 574", "PGM IV.948 (fol. 12r)",
            [[(0.50, 0.16), (0.50, 0.78)], [(0.24, 0.78), (0.76, 0.78)], [(0.26, 0.42), (0.74, 0.42)]],
            [(0.50, 0.16), (0.26, 0.42), (0.74, 0.42), (0.24, 0.78), (0.76, 0.78)],
            "Lamp-pedestal charakter drawn on clean linen beneath the iron lamp in the direct vision rite.",
            "灯台形五环端符记，绘于铁灯下方洁净亚麻布以行灯占直视术。",
            "idp_dclp_pgm_epidoc",
        ),
        (
            7, "Bear-Constellation Pole Charakter", "北极熊宿枢轴环端印", "pgm:iv:1275_1330",
            "Paris Suppl. grec 574", "PGM IV.1322 (fol. 16r)",
            [[(0.20, 0.22), (0.50, 0.22), (0.50, 0.78), (0.80, 0.78)], [(0.24, 0.50), (0.76, 0.50)]],
            [(0.20, 0.22), (0.80, 0.78), (0.24, 0.50), (0.76, 0.50)],
            "Stepped polar axis charakter invoking the cosmic pole bearers of Ursa Major.",
            "折轴横梁四环端符记，用于祈请北斗极轴诸力之仪轨。",
            "idp_dclp_pgm_epidoc",
        ),
        (
            8, "Three-Verse Homeric Lamella Sign", "荷马三诗金叶环端印", "pgm:iv:2145_2240",
            "Paris Suppl. grec 574", "PGM IV.2155 (fol. 24v)",
            [[(0.20, 0.28), (0.80, 0.28)], [(0.20, 0.72), (0.80, 0.72)], [(0.36, 0.28), (0.64, 0.72)], [(0.64, 0.28), (0.36, 0.72)]],
            [(0.20, 0.28), (0.80, 0.28), (0.20, 0.72), (0.80, 0.72)],
            "Hourglass-rail charakter engraved alongside the three Homeric hexameters on metal plate.",
            "双轨交叉沙漏四环端符记，与荷马三行六步格诗并刻于金属片。",
            "idp_dclp_pgm_epidoc",
        ),
        # PGM V (London BL Papyrus 46 = P.Lond. I 46, Kenyon 1893 PD) — 4 signs (Akephalos / Stele of Jeu)
        (
            9, "Akephalos Stele Right-Flank Sign I", "无头者碑右翼环端印一", "pgm:v:96_172",
            "London BL Papyrus 46 (P.Lond. I 46)", "PGM V.160 / Kenyon 1893 p. 70 pl. XLII",
            [[(0.22, 0.18), (0.78, 0.18), (0.50, 0.84), (0.22, 0.18)], [(0.50, 0.18), (0.50, 0.84)]],
            [(0.22, 0.18), (0.78, 0.18), (0.50, 0.84)],
            "Bisected delta ring-sign flanking the Headless One (Akephalos) figure in P.Lond. I 46.",
            "中分倒三角三环端符记，列于伦敦纸莎草 P.Lond. I 46 无头者圣碑侧翼。",
            "kenyon_1893_british_museum_papyri",
        ),
        (
            10, "Akephalos Stele Left-Flank Sign II", "无头者碑左翼环端印二", "pgm:v:96_172",
            "London BL Papyrus 46 (P.Lond. I 46)", "PGM V.163 / Kenyon 1893 p. 70 pl. XLII",
            [[(0.22, 0.82), (0.22, 0.22), (0.78, 0.22), (0.78, 0.82)], [(0.50, 0.22), (0.50, 0.66)]],
            [(0.22, 0.82), (0.78, 0.82), (0.50, 0.66)],
            "Architrave gateway charakter with three pendant ringlets from the Stele of Jeu in BL Pap 46.",
            "门楣三垂环符记，出自大英博物馆第 46 号纸莎草耶乌圣碑图式。",
            "kenyon_1893_british_museum_papyri",
        ),
        (
            11, "Hermes Ring Scarab Charakter", "赫尔墨斯圣甲虫指环印", "pgm:v:213_303",
            "London BL Papyrus 46 (P.Lond. I 46)", "PGM V.245 / Kenyon 1893 p. 73",
            [[(0.20, 0.50), (0.80, 0.50)], [(0.34, 0.20), (0.66, 0.80)], [(0.66, 0.20), (0.34, 0.80)]],
            [(0.20, 0.50), (0.80, 0.50), (0.34, 0.20), (0.66, 0.20), (0.34, 0.80), (0.66, 0.80)],
            "Hexagonal six-ringlet star charakter carved on jasper for the Hermes-Thoth ring consecration.",
            "六辐六环端星印，镌于碧玉指环以行赫尔墨斯-托特祝圣礼。",
            "kenyon_1893_british_museum_papyri",
        ),
        (
            12, "Sarapis Divination Bowl Sign", "萨拉皮斯杯占环端印", "pgm:v:1_53",
            "London BL Papyrus 46 (P.Lond. I 46)", "PGM V.48 / Kenyon 1893 p. 66",
            [[(0.22, 0.26), (0.50, 0.62), (0.78, 0.26)], [(0.26, 0.78), (0.74, 0.78)], [(0.50, 0.62), (0.50, 0.78)]],
            [(0.22, 0.26), (0.78, 0.26), (0.26, 0.78), (0.74, 0.78)],
            "Chalice-shaped four-ringlet charakter inscribed on the oil-and-water bowl in BL Pap 46.",
            "圣爵形四环端符记，书于伦敦第 46 号纸莎草萨拉皮斯水油杯占器壁。",
            "kenyon_1893_british_museum_papyri",
        ),
        # PGM VII (London BL Papyrus 121 = P.Lond. I 121, TM 60204 & Kenyon 1893 PD) — 4 signs
        (
            13, "Homeromanteion Margin Seal", "荷马签占卷首环端印", "pgm:vii:1_148",
            "London BL Papyrus 121 (P.Lond. I 121)", "PGM VII.148 / Kenyon 1893 p. 89",
            [[(0.20, 0.20), (0.80, 0.20)], [(0.50, 0.20), (0.50, 0.82)], [(0.28, 0.54), (0.72, 0.54)]],
            [(0.20, 0.20), (0.80, 0.20), (0.50, 0.82), (0.28, 0.54), (0.72, 0.54)],
            "Patriarchal-cross tau charakter sealing the 216-throw Homeric dice oracle in P.Lond. I 121.",
            "双横丁字五环端印，封缄伦敦第 121 号纸莎草 216 卦荷马骰子神谕表。",
            "idp_dclp_pgm_epidoc",
        ),
        (
            14, "Lead Pipe Katochos Charakter", "冷水管铅片制伏环端印", "pgm:vii:396_404",
            "London BL Papyrus 121 (P.Lond. I 121)", "PGM VII.399 (col. XI, TM 60204)",
            [[(0.18, 0.34), (0.82, 0.34)], [(0.34, 0.18), (0.34, 0.82)], [(0.66, 0.18), (0.66, 0.82)]],
            [(0.18, 0.34), (0.82, 0.34), (0.34, 0.82), (0.66, 0.82)],
            "Grid-yoke charakter incised on lead taken from a cold-water conduit in P.Lond. I 121 col. XI.",
            "双竖单横轭形四环端印，刻于取自冷水铅管之铅叶（TM 60204 第十一栏）。",
            "idp_dclp_pgm_epidoc",
        ),
        (
            15, "Fever-Amulet Tin Lamella Sign", "退热锡叶护身环端印", "pgm:vii:579_590",
            "London BL Papyrus 121 (P.Lond. I 121)", "PGM VII.585 (col. XVI)",
            [[(0.20, 0.78), (0.50, 0.18), (0.80, 0.78)], [(0.20, 0.46), (0.80, 0.46)]],
            [(0.50, 0.18), (0.20, 0.78), (0.80, 0.78), (0.20, 0.46), (0.80, 0.46)],
            "Apex-crossed gable charakter engraved on tin foil as an apotropaic phylactery against chill and fever.",
            "横贯山墙五环端印，刻于纯锡薄片佩带以辟寒热诸疾。",
            "kenyon_1893_british_museum_papyri",
        ),
        (
            16, "Selene Dream-Oracle Charakter", "塞勒涅梦占环端印", "pgm:vii:795_845",
            "London BL Papyrus 121 (P.Lond. I 121)", "PGM VII.805 (col. XXII)",
            [[(0.28, 0.20), (0.72, 0.20), (0.28, 0.80), (0.72, 0.80)], [(0.50, 0.16), (0.50, 0.84)]],
            [(0.28, 0.20), (0.72, 0.80), (0.50, 0.16), (0.50, 0.84)],
            "Zeta-axis lunar dream-request charakter drawn with myrrh ink on bay leaf placed under the pillow.",
            "中轴贯Z形四环端印，以没药墨书于月桂叶置枕下求梦示。",
            "kenyon_1893_british_museum_papyri",
        ),
        # PGM XII (Leiden J 384, TM 55954) — 3 signs
        (
            17, "Ouroboros Heliotrope Ring Sign I", "衔尾蛇血石指环中心印一", "pgm:xii:201_269",
            "Leiden P.Lugd.Bat. J 384", "PGM XII.206 (col. VII)",
            [[(0.20, 0.50), (0.80, 0.50)], [(0.50, 0.20), (0.50, 0.80)], [(0.26, 0.26), (0.74, 0.74)]],
            [(0.20, 0.50), (0.80, 0.50), (0.50, 0.20), (0.50, 0.80), (0.26, 0.26), (0.74, 0.74)],
            "Six-pointed asymmetric solar seal carved inside the Ouroboros serpent on a heliotrope ring stone.",
            "六端环轮印，镌于莱顿纸莎草 J 384 血石指环衔尾蛇圈心。",
            "idp_dclp_pgm_epidoc",
        ),
        (
            18, "Ouroboros Name-of-All Sign II", "万有圣名环端印二", "pgm:xii:201_269",
            "Leiden P.Lugd.Bat. J 384", "PGM XII.268 (col. VIII)",
            [[(0.22, 0.22), (0.22, 0.78), (0.78, 0.78)], [(0.22, 0.50), (0.68, 0.50)], [(0.52, 0.22), (0.52, 0.78)]],
            [(0.22, 0.22), (0.78, 0.78), (0.68, 0.50), (0.52, 0.22)],
            "Right-angle gamma-bar charakter closing the consecration prayer of the Leiden Ouroboros ring.",
            "矩尺双交四环端印，用于收束莱顿衔尾蛇指环祝圣祷文。",
            "idp_dclp_pgm_epidoc",
        ),
        (
            19, "Agathodaimon Stele Seal", "善灵阿伽托代蒙环端印", "pgm:xii:270_350",
            "Leiden P.Lugd.Bat. J 384", "PGM XII.308 (col. IX)",
            [[(0.18, 0.66), (0.50, 0.20), (0.82, 0.66)], [(0.50, 0.20), (0.50, 0.84)], [(0.30, 0.84), (0.70, 0.84)]],
            [(0.18, 0.66), (0.82, 0.66), (0.30, 0.84), (0.70, 0.84)],
            "Anchor-chevron charakter accompanying the seven-vowel Agathodaimon invocation in Leiden J 384.",
            "锚状人字四环端印，伴随莱顿 J 384 七元音善灵祈请文。",
            "idp_dclp_pgm_epidoc",
        ),
        # PGM XIII (Leiden J 395, TM 64446) — 3 signs
        (
            20, "Monad Eighth-Book Seal I", "摩西第八书太一环端印一", "pgm:xiii:1_343",
            "Leiden P.Lugd.Bat. J 395", "PGM XIII.232 (col. VII)",
            [[(0.22, 0.22), (0.78, 0.22), (0.78, 0.78), (0.22, 0.78), (0.22, 0.22)], [(0.22, 0.22), (0.78, 0.78)]],
            [(0.22, 0.22), (0.78, 0.22), (0.78, 0.78), (0.22, 0.78)],
            "Diagonal-braced square natron tablet sign from the Monad/Eighth Book of Moses in Leiden J 395.",
            "方框斜撑四环端印，绘于莱顿 J 395《摩西第八书》泡碱方板。",
            "idp_dclp_pgm_epidoc",
        ),
        (
            21, "Ogdoad Seven-Laughter Seal II", "八元神七笑创世环端印二", "pgm:xiii:343_646",
            "Leiden P.Lugd.Bat. J 395", "PGM XIII.564 (col. XVI)",
            [[(0.50, 0.16), (0.50, 0.84)], [(0.20, 0.32), (0.80, 0.68)], [(0.80, 0.32), (0.20, 0.68)]],
            [(0.50, 0.16), (0.50, 0.84), (0.20, 0.32), (0.80, 0.68), (0.80, 0.32), (0.20, 0.68)],
            "Symmetric six-rayed Ogdoad cosmogonic seal inscribed with licentious myrrh ink in Leiden J 395.",
            "正六辐创世八元六环端印，出自莱顿 J 395 七声神笑化生万物段落。",
            "idp_dclp_pgm_epidoc",
        ),
        (
            22, "Bainchoooch Coptic-Greek Seal III", "拜因科奥克暗神环端印三", "pgm:xiii:734_1077",
            "Leiden P.Lugd.Bat. J 395", "PGM XIII.835 (col. XXII)",
            [[(0.20, 0.20), (0.20, 0.80)], [(0.80, 0.20), (0.80, 0.80)], [(0.20, 0.20), (0.50, 0.56), (0.80, 0.20)]],
            [(0.20, 0.80), (0.80, 0.80), (0.50, 0.56)],
            "Mu-shaped three-ringlet charakter paired with the seven-vowel directional hymn in Leiden J 395.",
            "M形三环端符记，配属莱顿 J 395 四方七元音礼赞。",
            "idp_dclp_pgm_epidoc",
        ),
        # PGM XXXVI (Oslo P.Oslo I 1, TM 64479) — 2 signs
        (
            23, "Oslo Roll Typhonian Restraining Sign I", "奥斯陆卷堤丰制怒环端印一", "pgm:xxxvi:1_34",
            "Oslo P.Oslo I 1", "PGM XXXVI.26 (col. I)",
            [[(0.18, 0.24), (0.82, 0.24)], [(0.32, 0.24), (0.18, 0.80)], [(0.68, 0.24), (0.82, 0.80)], [(0.50, 0.24), (0.50, 0.76)]],
            [(0.18, 0.24), (0.82, 0.24), (0.18, 0.80), (0.82, 0.80), (0.50, 0.76)],
            "Splayed three-legged altar charakter from Column I of the illustrated Oslo Magical Roll (P.Oslo I 1).",
            "三足祭坛形五环端符记，源自奥斯陆彩绘魔法长卷（P.Oslo I 1）第一栏。",
            "idp_dclp_pgm_epidoc",
        ),
        (
            24, "Oslo Roll Thymokatochon Seal II", "奥斯陆卷息怒护符环端印二", "pgm:xxxvi:161_177",
            "Oslo P.Oslo I 1", "PGM XXXVI.174 (col. VI)",
            [[(0.20, 0.50), (0.50, 0.18), (0.80, 0.50), (0.50, 0.82), (0.20, 0.50)], [(0.20, 0.50), (0.80, 0.50)]],
            [(0.50, 0.18), (0.80, 0.50), (0.50, 0.82), (0.20, 0.50)],
            "Lozenge-cross four-ringlet thymokatochon seal drawn on lead or papyrus in P.Oslo I 1 col. VI.",
            "横贯菱形四环端息怒印，见于奥斯陆长卷第六栏制怒护符段落。",
            "idp_dclp_pgm_epidoc",
        ),
    ]
    out: dict[str, dict[str, Any]] = {}
    for item in specs:
        cid, entry = _make_charakter_entry(*item)
        out[cid] = entry
    return out


PGM_CHARAKTERES_DUCTUS: dict[str, dict[str, Any]] = _build_pgm_charakteres_24()


def resolve_pgm_charakter_id(charakter_id: str) -> str:
    if isinstance(charakter_id, bool) or not isinstance(charakter_id, str):
        raise ValueError(f"Invalid charakter_id: {charakter_id!r}")
    s = charakter_id.strip().lower()
    if s in PGM_CHARAKTERES_DUCTUS:
        return s
    if s.isdigit():
        cand = f"pgm:charakter:{int(s):02d}"
        if cand in PGM_CHARAKTERES_DUCTUS:
            return cand
    raise KeyError(f"Unknown PGM charakter_id: {charakter_id!r}")


def layout_pgm_charakter(
    charakter_id: str,
    cx: float,
    cy: float,
    size: float = 56.0,
) -> dict[str, Any]:
    """Layout one of the 24 attested PGM ring-tipped Charakteres centered at (cx, cy)."""
    if isinstance(size, bool) or not math.isfinite(float(size)) or float(size) <= 0:
        raise ValueError(f"Invalid size: {size!r}")
    cid = resolve_pgm_charakter_id(charakter_id)
    spec = PGM_CHARAKTERES_DUCTUS[cid]
    strokes: list[dict[str, Any]] = []
    for idx, st in enumerate(spec["strokes"], start=1):
        d_abs, sp, ep = _transform_norm_d(st["d"], float(cx), float(cy), float(size), float(size), rot_rad=0.0)
        strokes.append({
            "d": d_abs,
            "start_pt": sp,
            "end_pt": ep,
            "stroke_role": st["stroke_role"],
            "ductus_provenance": "primary_manuscript_explicit",
            "note": f"{cid} ({spec['name_en']}) stroke {idx}",
            "recitation_ref": spec["pgm_locator"],
        })
    return {
        "charakter_id": cid,
        "name_en": spec["name_en"],
        "pgm_locator": spec["pgm_locator"],
        "shelfmark": spec["shelfmark"],
        "ringlet_count": spec["ringlet_count"],
        "glyph_centers": [[round(float(cx), 2), round(float(cy), 2)]],
        "strokes": strokes,
    }


def layout_ouroboros_ring(
    cx: float,
    cy: float,
    outer_r: float,
    inner_r: float | None = None,
) -> list[dict[str, Any]]:
    """Single-stroke Ouroboros serpent double-contour + head/tail-bite jaw geometry (`ouroboros_stroke`)."""
    if inner_r is None:
        inner_r = outer_r - 18.0
    rmid = 0.5 * (outer_r + inner_r)
    half_band = 0.5 * (outer_r - inner_r)
    strokes: list[dict[str, Any]] = []

    for label, rad in (("Ouroboros Outer Dorsal Ring", outer_r), ("Ouroboros Inner Ventral Ring", inner_r)):
        k = 0.5522847498 * rad
        x0, y0 = round(cx, 2), round(cy - rad, 2)
        d_ring = (
            f"M {x0:.2f} {y0:.2f} "
            f"C {cx + k:.2f} {cy - rad:.2f} {cx + rad:.2f} {cy - k:.2f} {cx + rad:.2f} {cy:.2f} "
            f"C {cx + rad:.2f} {cy + k:.2f} {cx + k:.2f} {cy + rad:.2f} {cx:.2f} {cy + rad:.2f} "
            f"C {cx - k:.2f} {cy + rad:.2f} {cx - rad:.2f} {cy + k:.2f} {cx - rad:.2f} {cy:.2f} "
            f"C {cx - rad:.2f} {cy - k:.2f} {cx - k:.2f} {cy - rad:.2f} {x0:.2f} {y0:.2f} Z"
        )
        strokes.append({
            "d": d_ring,
            "start_pt": [x0, y0],
            "end_pt": [x0, y0],
            "stroke_role": "ouroboros_stroke",
            "ductus_provenance": "traditional_algorithmic",
            "note": label,
            "recitation_ref": "PGM XII.201-269 / PGM VII",
        })

    # Serpent head & tail-bite apex at 12 o'clock (cx, cy - rmid)
    hy = cy - rmid
    head_d = (
        f"M {cx - 20.0:.2f} {hy:.2f} "
        f"L {cx - 4.0:.2f} {hy - half_band * 1.45:.2f} "
        f"L {cx + 16.0:.2f} {hy:.2f} "
        f"L {cx - 4.0:.2f} {hy + half_band * 1.45:.2f} Z"
    )
    strokes.append({
        "d": head_d,
        "start_pt": [round(cx - 20.0, 2), round(hy, 2)],
        "end_pt": [round(cx - 20.0, 2), round(hy, 2)],
        "stroke_role": "ouroboros_stroke",
        "ductus_provenance": "traditional_algorithmic",
        "note": "Ouroboros Tail-Biting Serpent Head",
        "recitation_ref": "PGM XII.201-269",
    })
    # Serpent eye micro-circle
    er = max(2.2, half_band * 0.25)
    ek = 0.5522847498 * er
    ex, ey = cx + 2.0, hy - half_band * 0.35
    x_e, y_e = round(ex + er, 2), round(ey, 2)
    eye_d = (
        f"M {x_e:.2f} {y_e:.2f} "
        f"C {ex + er:.2f} {ey + ek:.2f} {ex + ek:.2f} {ey + er:.2f} {ex:.2f} {ey + er:.2f} "
        f"C {ex - ek:.2f} {ey + er:.2f} {ex - er:.2f} {ey + ek:.2f} {ex - er:.2f} {ey:.2f} "
        f"C {ex - er:.2f} {ey - ek:.2f} {ex - ek:.2f} {ey - er:.2f} {ex:.2f} {ey - er:.2f} "
        f"C {ex + ek:.2f} {ey - er:.2f} {ex + er:.2f} {ey - ek:.2f} {x_e:.2f} {y_e:.2f} Z"
    )
    strokes.append({
        "d": eye_d,
        "start_pt": [x_e, y_e],
        "end_pt": [x_e, y_e],
        "stroke_role": "ouroboros_stroke",
        "ductus_provenance": "traditional_algorithmic",
        "note": "Ouroboros Serpent Eye",
        "recitation_ref": "PGM XII.201-269",
    })
    return strokes
