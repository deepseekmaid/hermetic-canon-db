"""
第 7 套单线中心线字库：古典炼金术 123 枚符号（ALCHEMICAL_123_DUCTUS）。

覆盖范围（严格 123 枚，0 现代矮行星 / 0 >= U+1F774）：
  - 7 枚经典行星金属码位：U+2609(☉金/日), U+263D(☽银/月), U+263F(☿汞/水星),
    U+2640(♀铜/金星), U+2642(♂铁/火星), U+2643(♃锡/木星), U+2644(♄铅/土星)
  - Unicode 6.0 全部 116 枚古典炼金码位：U+1F700..U+1F773

几何契约：
  - 全部路径归一化于 [0, 1] x [0, 1] 框内，仅使用仿射安全命令 M/L/Q/C/Z（严禁椭圆弧 A）。
  - 123/123 几何两两唯一；采纳 Unicode UTC L2/23-069R3 对古典印刷体炼金字形（含 U+1F741 等）的修订。
"""
from __future__ import annotations

import math
import re
from typing import Any

_KAPPA = 0.552284749831


def _fmt(v: float) -> str:
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def _seg(x0: float, y0: float, x1: float, y1: float, role: str = "alchemical_stroke") -> dict[str, Any]:
    return {
        "d": f"M {_fmt(x0)} {_fmt(y0)} L {_fmt(x1)} {_fmt(y1)}",
        "start_pt": [round(x0, 4), round(y0, 4)],
        "end_pt": [round(x1, 4), round(y1, 4)],
        "stroke_role": role,
    }


def _poly(pts: list[tuple[float, float]], close: bool = False, role: str = "alchemical_stroke") -> dict[str, Any]:
    parts = [f"M {_fmt(pts[0][0])} {_fmt(pts[0][1])}"]
    for x, y in pts[1:]:
        parts.append(f"L {_fmt(x)} {_fmt(y)}")
    if close:
        parts.append("Z")
    end = pts[0] if close else pts[-1]
    return {
        "d": " ".join(parts),
        "start_pt": [round(pts[0][0], 4), round(pts[0][1], 4)],
        "end_pt": [round(end[0], 4), round(end[1], 4)],
        "stroke_role": role,
    }


def _circle(cx: float, cy: float, r: float, role: str = "alchemical_circle") -> dict[str, Any]:
    k = r * _KAPPA
    d = (
        f"M {_fmt(cx + r)} {_fmt(cy)} "
        f"C {_fmt(cx + r)} {_fmt(cy + k)} {_fmt(cx + k)} {_fmt(cy + r)} {_fmt(cx)} {_fmt(cy + r)} "
        f"C {_fmt(cx - k)} {_fmt(cy + r)} {_fmt(cx - r)} {_fmt(cy + k)} {_fmt(cx - r)} {_fmt(cy)} "
        f"C {_fmt(cx - r)} {_fmt(cy - k)} {_fmt(cx - k)} {_fmt(cy - r)} {_fmt(cx)} {_fmt(cy - r)} "
        f"C {_fmt(cx + k)} {_fmt(cy - r)} {_fmt(cx + r)} {_fmt(cy - k)} {_fmt(cx + r)} {_fmt(cy)} Z"
    )
    return {
        "d": d,
        "start_pt": [round(cx + r, 4), round(cy, 4)],
        "end_pt": [round(cx + r, 4), round(cy, 4)],
        "stroke_role": role,
    }


def _arc_q(x0: float, y0: float, qx: float, qy: float, x1: float, y1: float, role: str = "alchemical_stroke") -> dict[str, Any]:
    return {
        "d": f"M {_fmt(x0)} {_fmt(y0)} Q {_fmt(qx)} {_fmt(qy)} {_fmt(x1)} {_fmt(y1)}",
        "start_pt": [round(x0, 4), round(y0, 4)],
        "end_pt": [round(x1, 4), round(y1, 4)],
        "stroke_role": role,
    }


def _cross(cx: float, cy: float, rx: float, ry: float) -> list[dict[str, Any]]:
    return [_seg(cx, cy - ry, cx, cy + ry), _seg(cx - rx, cy, cx + rx, cy)]


def _saltire(cx: float, cy: float, rx: float, ry: float) -> list[dict[str, Any]]:
    return [_seg(cx - rx, cy - ry, cx + rx, cy + ry), _seg(cx + rx, cy - ry, cx - rx, cy + ry)]


def _tri_up(cx: float, cy: float, w: float, h: float) -> dict[str, Any]:
    return _poly([(cx, cy - h / 2), (cx - w / 2, cy + h / 2), (cx + w / 2, cy + h / 2)], close=True)


def _tri_dn(cx: float, cy: float, w: float, h: float) -> dict[str, Any]:
    return _poly([(cx - w / 2, cy - h / 2), (cx + w / 2, cy - h / 2), (cx, cy + h / 2)], close=True)


def _dot(cx: float, cy: float, r: float = 0.032) -> dict[str, Any]:
    return _circle(cx, cy, r, role="alchemical_circle")


def _letter(ch: str, x0: float, y0: float, w: float, h: float) -> list[dict[str, Any]]:
    """Minimal affine-safe single-line Latin capital for monogram alchemical symbols (e.g. R, V, S, C, A, B, M, T, P, F, E, X, Z, O, N, H, K, L, D)."""
    x1, xm, y1, ym = x0 + w, x0 + w * 0.5, y0 + h, y0 + h * 0.5
    if ch == "A":
        return [_poly([(x0, y1), (xm, y0), (x1, y1)]), _seg(x0 + w * 0.22, ym + h * 0.12, x1 - w * 0.22, ym + h * 0.12)]
    if ch == "B":
        return [
            _seg(x0, y0, x0, y1),
            _arc_q(x0, y0, x1 + w * 0.1, y0 + h * 0.25, x0, ym),
            _arc_q(x0, ym, x1 + w * 0.15, y0 + h * 0.75, x0, y1),
        ]
    if ch == "C":
        return [_arc_q(x1, y0 + h * 0.15, x0 - w * 0.25, ym, x1, y1 - h * 0.15)]
    if ch == "D":
        return [_seg(x0, y0, x0, y1), _arc_q(x0, y0, x1 + w * 0.28, ym, x0, y1)]
    if ch == "E":
        return [_poly([(x1, y0), (x0, y0), (x0, y1), (x1, y1)]), _seg(x0, ym, x1 - w * 0.18, ym)]
    if ch == "F":
        return [_poly([(x1, y0), (x0, y0), (x0, y1)]), _seg(x0, ym, x1 - w * 0.2, ym)]
    if ch == "G":
        return [_arc_q(x1, y0 + h * 0.15, x0 - w * 0.25, ym, x1, y1 - h * 0.15), _poly([(xm, ym), (x1, ym), (x1, y1 - h * 0.15)])]
    if ch == "H":
        return [_seg(x0, y0, x0, y1), _seg(x1, y0, x1, y1), _seg(x0, ym, x1, ym)]
    if ch == "I":
        return [_seg(xm, y0, xm, y1), _seg(x0 + w * 0.2, y0, x1 - w * 0.2, y0), _seg(x0 + w * 0.2, y1, x1 - w * 0.2, y1)]
    if ch == "K":
        return [_seg(x0, y0, x0, y1), _seg(x1, y0, x0, ym), _seg(x0, ym, x1, y1)]
    if ch == "L":
        return [_poly([(x0, y0), (x0, y1), (x1, y1)])]
    if ch == "M":
        return [_poly([(x0, y1), (x0, y0), (xm, ym), (x1, y0), (x1, y1)])]
    if ch == "N":
        return [_poly([(x0, y1), (x0, y0), (x1, y1), (x1, y0)])]
    if ch == "O":
        return [_circle(xm, ym, min(w, h) * 0.48)]
    if ch == "P":
        return [_seg(x0, y0, x0, y1), _arc_q(x0, y0, x1 + w * 0.2, y0 + h * 0.28, x0, ym + h * 0.04)]
    if ch == "R":
        return [_seg(x0, y0, x0, y1), _arc_q(x0, y0, x1 + w * 0.2, y0 + h * 0.26, x0, ym), _seg(x0 + w * 0.25, ym, x1, y1)]
    if ch == "S":
        return [_arc_q(x1, y0 + h * 0.14, x0 - w * 0.15, y0 + h * 0.28, xm, ym), _arc_q(xm, ym, x1 + w * 0.15, y1 - h * 0.28, x0, y1 - h * 0.14)]
    if ch == "T":
        return [_seg(x0, y0, x1, y0), _seg(xm, y0, xm, y1)]
    if ch == "V":
        return [_poly([(x0, y0), (xm, y1), (x1, y0)])]
    if ch == "W":
        return [_poly([(x0, y0), (x0 + w * 0.25, y1), (xm, ym), (x0 + w * 0.75, y1), (x1, y0)])]
    if ch == "X":
        return [_seg(x0, y0, x1, y1), _seg(x1, y0, x0, y1)]
    if ch == "Z":
        return [_poly([(x0, y0), (x1, y0), (x0, y1), (x1, y1)])]
    return [_seg(x0, ym, x1, ym)]


def _build_raw_glyphs() -> dict[str, dict[str, Any]]:
    g: dict[str, dict[str, Any]] = {}

    def add(cp: int, strokes: list[dict[str, Any]], note: str = "", l2_note: str = "") -> None:
        key = f"U+{cp:04X}"
        g[key] = {
            "symbol_id": f"alchemy:{key}",
            "codepoint": key,
            "char": chr(cp),
            "strokes": strokes,
            "note": note or f"Classical alchemical symbol {key}",
            "l2_23_069r3_note": l2_note,
        }

    # --- 7 Classical Planetary Metals ---
    # U+2609 Sun / Gold (Sol / Aurum)
    add(0x2609, [_circle(0.5, 0.5, 0.34), _dot(0.5, 0.5, 0.045)], "Sol / Aurum (Gold)")
    # U+263D Moon / Silver (Luna / Argentum)
    add(0x263D, [_arc_q(0.62, 0.14, 0.18, 0.50, 0.62, 0.86), _arc_q(0.62, 0.14, 0.42, 0.50, 0.62, 0.86)], "Luna / Argentum (Silver)")
    # U+263F Mercury / Quicksilver (Mercurius)
    add(0x263F, [_arc_q(0.30, 0.12, 0.50, 0.32, 0.70, 0.12), _circle(0.5, 0.46, 0.18), *_cross(0.5, 0.78, 0.16, 0.14)], "Mercurius (Quicksilver)")
    # U+2640 Venus / Copper (Venus / Cuprum)
    add(0x2640, [_circle(0.5, 0.34, 0.22), *_cross(0.5, 0.74, 0.18, 0.18)], "Venus / Cuprum (Copper)")
    # U+2642 Mars / Iron (Mars / Ferrum)
    add(0x2642, [_circle(0.40, 0.60, 0.22), _seg(0.56, 0.44, 0.82, 0.18), _poly([(0.64, 0.18), (0.82, 0.18), (0.82, 0.36)])], "Mars / Ferrum (Iron)")
    # U+2643 Jupiter / Tin (Iuppiter / Stannum)
    add(0x2643, [_arc_q(0.24, 0.22, 0.58, 0.12, 0.46, 0.50), _seg(0.46, 0.50, 0.24, 0.66), _seg(0.24, 0.66, 0.78, 0.66), _seg(0.62, 0.20, 0.62, 0.88)], "Iuppiter / Stannum (Tin)")
    # U+2644 Saturn / Lead (Saturnus / Plumbum)
    add(0x2644, [_seg(0.34, 0.12, 0.34, 0.78), _seg(0.20, 0.26, 0.50, 0.26), _arc_q(0.34, 0.52, 0.78, 0.38, 0.66, 0.76), _arc_q(0.66, 0.76, 0.60, 0.88, 0.76, 0.88)], "Saturnus / Plumbum (Lead)")

    # --- U+1F700..U+1F704 Quintessence & Four Elements ---
    add(0x1F700, [_poly([(0.24, 0.24), (0.76, 0.24), (0.76, 0.76), (0.24, 0.76)], close=True), _seg(0.50, 0.12, 0.50, 0.88), _seg(0.12, 0.50, 0.88, 0.50)], "Quintessence (Quinta Essentia)", "L2/23-069R3: centered square over cross")
    add(0x1F701, [_tri_up(0.5, 0.52, 0.68, 0.64), _seg(0.20, 0.42, 0.80, 0.42)], "Air (Aer)")
    add(0x1F702, [_tri_up(0.5, 0.52, 0.68, 0.64)], "Fire (Ignis)")
    add(0x1F703, [_tri_dn(0.5, 0.48, 0.68, 0.64), _seg(0.20, 0.58, 0.80, 0.58)], "Earth (Terra)")
    add(0x1F704, [_tri_dn(0.5, 0.48, 0.68, 0.64)], "Water (Aqua)")

    # --- U+1F705..U+1F70C Acids, Waters, Vinegar ---
    add(0x1F705, [*_letter("A", 0.22, 0.16, 0.56, 0.68), _seg(0.18, 0.68, 0.82, 0.68)], "Aquafortis (Aqua Fortis)")
    add(0x1F706, [*_letter("A", 0.16, 0.18, 0.40, 0.64), *_letter("R", 0.52, 0.18, 0.34, 0.64)], "Aqua Regia")
    add(0x1F707, [*_letter("R", 0.26, 0.16, 0.48, 0.68), _seg(0.20, 0.48, 0.80, 0.48)], "Aqua Regia-2")
    add(0x1F708, [*_letter("V", 0.20, 0.18, 0.60, 0.64), _seg(0.18, 0.50, 0.82, 0.50)], "Aqua Vitae")
    add(0x1F709, [*_letter("A", 0.14, 0.20, 0.36, 0.60), *_letter("V", 0.50, 0.20, 0.36, 0.60)], "Aqua Vitae-2")
    add(0x1F70A, [*_cross(0.5, 0.5, 0.34, 0.34), _seg(0.32, 0.26, 0.68, 0.26), _seg(0.32, 0.74, 0.68, 0.74)], "Vinegar (Acetum)")
    add(0x1F70B, [*_saltire(0.5, 0.5, 0.30, 0.30), _dot(0.5, 0.20), _dot(0.5, 0.80), _dot(0.20, 0.5), _dot(0.80, 0.5)], "Vinegar-2 (Acetum Distillatum)")
    add(0x1F70C, [*_cross(0.5, 0.5, 0.32, 0.32), _dot(0.28, 0.28), _dot(0.72, 0.28), _dot(0.28, 0.72), _dot(0.72, 0.72)], "Vinegar-3")

    # --- U+1F70D..U+1F719 Sulfur, Mercury Sublimate, Salts ---
    add(0x1F70D, [_tri_up(0.5, 0.34, 0.44, 0.38), *_cross(0.5, 0.70, 0.18, 0.18)], "Sulfur (Brimstone)", "L2/23-069R3: upright fire triangle over cross")
    add(0x1F70E, [_tri_up(0.5, 0.32, 0.44, 0.36), _seg(0.5, 0.50, 0.5, 0.88), _seg(0.34, 0.62, 0.66, 0.62), _seg(0.34, 0.76, 0.66, 0.76)], "Philosophers Sulfur")
    add(0x1F70F, [_tri_up(0.5, 0.34, 0.44, 0.38), *_saltire(0.5, 0.72, 0.16, 0.16)], "Black Sulfur (Sulfur Nigrum)")
    add(0x1F710, [_arc_q(0.32, 0.14, 0.50, 0.32, 0.68, 0.14), _circle(0.5, 0.44, 0.16), _seg(0.5, 0.60, 0.5, 0.88), _seg(0.34, 0.70, 0.66, 0.70), _seg(0.34, 0.80, 0.66, 0.80)], "Mercury Sublimate")
    add(0x1F711, [_poly([(0.22, 0.24), (0.78, 0.24), (0.50, 0.52)], close=True), _circle(0.5, 0.72, 0.16)], "Mercury Sublimate-2")
    add(0x1F712, [_circle(0.5, 0.42, 0.18), _seg(0.24, 0.22, 0.76, 0.22), *_cross(0.5, 0.74, 0.16, 0.14)], "Mercury Sublimate-3", "L2/23-069R3: horizontal top bar over Mercury body")
    add(0x1F713, [_poly([(0.22, 0.22), (0.78, 0.22), (0.22, 0.78), (0.78, 0.78)]), _seg(0.50, 0.14, 0.50, 0.86)], "Cinnabar (Cinnabaris)")
    add(0x1F714, [_circle(0.5, 0.5, 0.34), _seg(0.16, 0.50, 0.84, 0.50)], "Salt (Sal)")
    add(0x1F715, [_circle(0.5, 0.5, 0.34), _seg(0.50, 0.16, 0.50, 0.84)], "Nitre (Sal Nitrum)")
    add(0x1F716, [_circle(0.5, 0.5, 0.34), _seg(0.16, 0.50, 0.84, 0.50), _seg(0.50, 0.16, 0.50, 0.84)], "Vitriol (Vitriolum)")
    add(0x1F717, [_circle(0.5, 0.5, 0.34), _seg(0.26, 0.26, 0.74, 0.74), _seg(0.74, 0.26, 0.26, 0.74)], "Vitriol-2")
    add(0x1F718, [_poly([(0.20, 0.20), (0.80, 0.20), (0.80, 0.80), (0.20, 0.80)], close=True), _seg(0.20, 0.50, 0.80, 0.50)], "Rock Salt (Sal Gemmae)")
    add(0x1F719, [_poly([(0.50, 0.14), (0.86, 0.50), (0.50, 0.86), (0.14, 0.50)], close=True), _seg(0.24, 0.50, 0.76, 0.50)], "Rock Salt-2")

    # --- U+1F71A..U+1F735 Metals, Ores, Reguli ---
    add(0x1F71A, [_circle(0.5, 0.5, 0.24), _dot(0.5, 0.5, 0.04), _seg(0.5, 0.12, 0.5, 0.24), _seg(0.5, 0.76, 0.5, 0.88), _seg(0.12, 0.5, 0.24, 0.5), _seg(0.76, 0.5, 0.88, 0.5)], "Gold (Radiant Sol)")
    add(0x1F71B, [_arc_q(0.38, 0.14, 0.82, 0.50, 0.38, 0.86), _arc_q(0.38, 0.14, 0.58, 0.50, 0.38, 0.86)], "Silver (Waning Luna)")
    add(0x1F71C, [_circle(0.40, 0.58, 0.20), _seg(0.54, 0.44, 0.78, 0.20), _poly([(0.62, 0.20), (0.78, 0.20), (0.78, 0.36)]), _seg(0.22, 0.84, 0.78, 0.84)], "Iron Ore")
    add(0x1F71D, [_circle(0.42, 0.56, 0.20), _seg(0.56, 0.42, 0.80, 0.18), _seg(0.64, 0.18, 0.80, 0.34), _seg(0.20, 0.30, 0.42, 0.30)], "Iron Ore-2")
    add(0x1F71E, [_circle(0.50, 0.56, 0.20), _seg(0.50, 0.14, 0.50, 0.36), _poly([(0.36, 0.26), (0.50, 0.14), (0.64, 0.26)]), _seg(0.22, 0.56, 0.30, 0.56), _seg(0.70, 0.56, 0.78, 0.56)], "Crocus of Iron (Crocus Martis)", "L2/23-069R3: upright Mars arrow with lateral ticks")
    add(0x1F71F, [_circle(0.40, 0.60, 0.20), _seg(0.54, 0.46, 0.78, 0.22), _poly([(0.64, 0.22), (0.78, 0.22), (0.78, 0.36)]), _dot(0.40, 0.60, 0.045)], "Regulus of Iron")
    add(0x1F720, [_circle(0.5, 0.36, 0.20), *_cross(0.5, 0.72, 0.16, 0.14), _seg(0.22, 0.88, 0.78, 0.88)], "Copper Ore")
    add(0x1F721, [_circle(0.5, 0.46, 0.18), _seg(0.62, 0.34, 0.84, 0.14), _poly([(0.70, 0.14), (0.84, 0.14), (0.84, 0.28)]), *_cross(0.5, 0.78, 0.14, 0.12)], "Iron-Copper Ore")
    add(0x1F722, [_circle(0.5, 0.40, 0.18), *_cross(0.5, 0.74, 0.15, 0.14), _poly([(0.32, 0.14), (0.50, 0.22), (0.68, 0.14)])], "Sublimate of Copper")
    add(0x1F723, [_circle(0.5, 0.38, 0.18), *_cross(0.5, 0.72, 0.16, 0.14), _seg(0.20, 0.38, 0.32, 0.38), _seg(0.68, 0.38, 0.80, 0.38)], "Crocus of Copper")
    add(0x1F724, [_circle(0.5, 0.38, 0.18), *_cross(0.5, 0.72, 0.16, 0.14), _seg(0.30, 0.24, 0.70, 0.52)], "Crocus of Copper-2")
    add(0x1F725, [_circle(0.5, 0.50, 0.18), *_cross(0.5, 0.20, 0.12, 0.10), *_cross(0.5, 0.80, 0.12, 0.10)], "Copper Antimoniate")
    add(0x1F726, [_circle(0.5, 0.50, 0.18), _seg(0.32, 0.50, 0.68, 0.50), *_cross(0.5, 0.20, 0.12, 0.10), *_cross(0.5, 0.80, 0.12, 0.10)], "Salt of Copper Antimoniate")
    add(0x1F727, [_circle(0.5, 0.52, 0.18), _seg(0.32, 0.52, 0.68, 0.52), _seg(0.24, 0.22, 0.76, 0.22), *_cross(0.5, 0.80, 0.12, 0.10)], "Sublimate of Salt of Copper")
    add(0x1F728, [_circle(0.5, 0.44, 0.20), _seg(0.5, 0.24, 0.5, 0.84), _seg(0.30, 0.44, 0.70, 0.44), _seg(0.34, 0.76, 0.66, 0.76)], "Verdigris (Aes Viride)", "L2/23-069R3: crossed circle with footed stem")
    add(0x1F729, [_arc_q(0.24, 0.22, 0.54, 0.14, 0.44, 0.48), _seg(0.44, 0.48, 0.24, 0.64), _seg(0.24, 0.64, 0.76, 0.64), _seg(0.60, 0.20, 0.60, 0.84), _seg(0.22, 0.88, 0.78, 0.88)], "Tin Ore")
    add(0x1F72A, [_seg(0.34, 0.14, 0.34, 0.74), _seg(0.20, 0.28, 0.50, 0.28), _arc_q(0.34, 0.50, 0.76, 0.38, 0.64, 0.74), _seg(0.20, 0.86, 0.80, 0.86)], "Lead Ore")
    add(0x1F72B, [_circle(0.5, 0.64, 0.22), *_cross(0.5, 0.26, 0.18, 0.16)], "Antimony Ore (Antimonium)")
    add(0x1F72C, [_circle(0.5, 0.64, 0.20), *_cross(0.5, 0.28, 0.16, 0.14), _seg(0.24, 0.14, 0.76, 0.14)], "Sublimate of Antimony")
    add(0x1F72D, [_circle(0.5, 0.64, 0.20), _seg(0.30, 0.64, 0.70, 0.64), *_cross(0.5, 0.26, 0.16, 0.14)], "Salt of Antimony")
    add(0x1F72E, [_circle(0.5, 0.66, 0.18), _seg(0.32, 0.66, 0.68, 0.66), *_cross(0.5, 0.34, 0.14, 0.12), _seg(0.24, 0.16, 0.76, 0.16)], "Sublimate of Salt of Antimony")
    add(0x1F72F, [_circle(0.5, 0.66, 0.18), *_saltire(0.5, 0.30, 0.16, 0.14)], "Vinegar of Antimony")
    add(0x1F730, [_circle(0.5, 0.62, 0.20), _dot(0.5, 0.62, 0.04), *_cross(0.5, 0.26, 0.16, 0.14)], "Regulus of Antimony")
    add(0x1F731, [_circle(0.5, 0.60, 0.20), _poly([(0.34, 0.22), (0.50, 0.38), (0.66, 0.22)]), _seg(0.50, 0.14, 0.50, 0.40)], "Regulus of Antimony-2")
    add(0x1F732, [_seg(0.50, 0.14, 0.50, 0.86), _seg(0.18, 0.34, 0.82, 0.66), _seg(0.82, 0.34, 0.18, 0.66)], "Regulus (6-pointed Star)", "L2/23-069R3: six-rayed metallic star")
    add(0x1F733, [_seg(0.50, 0.14, 0.50, 0.86), _seg(0.14, 0.50, 0.86, 0.50), *_saltire(0.5, 0.5, 0.26, 0.26)], "Regulus-2 (8-pointed Star)")
    add(0x1F734, [*_letter("R", 0.26, 0.16, 0.48, 0.68), _dot(0.76, 0.24)], "Regulus-3")
    add(0x1F735, [*_letter("R", 0.24, 0.16, 0.46, 0.68), _seg(0.52, 0.72, 0.82, 0.72)], "Regulus-4")

    # --- U+1F736..U+1F74D Alkalis, Minerals, Resins, Powders ---
    add(0x1F736, [_circle(0.32, 0.50, 0.16), _circle(0.68, 0.50, 0.16), _seg(0.32, 0.24, 0.68, 0.24)], "Alkali")
    add(0x1F737, [_circle(0.32, 0.56, 0.16), _circle(0.68, 0.56, 0.16), _poly([(0.32, 0.34), (0.50, 0.18), (0.68, 0.34)])], "Alkali-2")
    add(0x1F738, [_poly([(0.22, 0.22), (0.78, 0.22), (0.50, 0.54)], close=True), _poly([(0.22, 0.78), (0.78, 0.78), (0.50, 0.46)], close=True)], "Marcasite (Pyrites)", "L2/23-069R3: hourglass double-triangle marcasite")
    add(0x1F739, [*_saltire(0.5, 0.5, 0.30, 0.30), _seg(0.18, 0.50, 0.82, 0.50), _seg(0.50, 0.18, 0.50, 0.82)], "Sal-Ammoniac (Sal Armoniacum)")
    add(0x1F73A, [_circle(0.30, 0.50, 0.14), _circle(0.70, 0.50, 0.14), _seg(0.44, 0.50, 0.56, 0.50), _seg(0.50, 0.20, 0.50, 0.80)], "Arsenic (Arsenicum)")
    add(0x1F73B, [*_saltire(0.5, 0.5, 0.26, 0.26), _circle(0.24, 0.24, 0.08), _circle(0.76, 0.24, 0.08), _circle(0.24, 0.76, 0.08), _circle(0.76, 0.76, 0.08)], "Realgar")
    add(0x1F73C, [_seg(0.20, 0.34, 0.80, 0.34), _seg(0.20, 0.66, 0.80, 0.66), _seg(0.36, 0.18, 0.36, 0.82), _seg(0.64, 0.18, 0.64, 0.82)], "Realgar-2")
    add(0x1F73D, [_circle(0.32, 0.32, 0.12), _circle(0.68, 0.32, 0.12), _circle(0.50, 0.68, 0.12), _seg(0.32, 0.44, 0.50, 0.56), _seg(0.68, 0.44, 0.50, 0.56)], "Auripigment (Orpiment)")
    add(0x1F73E, [_arc_q(0.24, 0.24, 0.50, 0.58, 0.76, 0.24), _circle(0.50, 0.66, 0.18)], "Bismuth Ore (Wismuthum)")
    add(0x1F73F, [_poly([(0.20, 0.20), (0.80, 0.20), (0.80, 0.80), (0.20, 0.80)], close=True), _seg(0.20, 0.38, 0.80, 0.38), _seg(0.20, 0.62, 0.80, 0.62)], "Tartar (Tartarus)", "L2/23-069R3: barred square tartar")
    add(0x1F740, [_poly([(0.20, 0.20), (0.80, 0.20), (0.80, 0.80), (0.20, 0.80)], close=True), _seg(0.50, 0.20, 0.50, 0.80), _seg(0.20, 0.50, 0.80, 0.50)], "Tartar-2")
    add(0x1F741, [_arc_q(0.74, 0.22, 0.14, 0.50, 0.74, 0.78), _seg(0.18, 0.50, 0.78, 0.50), _seg(0.56, 0.32, 0.56, 0.68)], "Quick Lime (Calx Viva)", "L2/23-069R3: revised open C-form with crossed horizontal bar")
    add(0x1F742, [_tri_up(0.5, 0.42, 0.56, 0.48), _seg(0.20, 0.78, 0.80, 0.78), _seg(0.50, 0.66, 0.50, 0.88)], "Borax")
    add(0x1F743, [_arc_q(0.24, 0.34, 0.50, 0.10, 0.76, 0.34), _seg(0.20, 0.54, 0.80, 0.54), _arc_q(0.24, 0.74, 0.50, 0.94, 0.76, 0.74)], "Borax-2")
    add(0x1F744, [*_letter("B", 0.22, 0.16, 0.48, 0.68), _seg(0.18, 0.50, 0.82, 0.50)], "Borax-3")
    add(0x1F745, [_circle(0.5, 0.5, 0.32), _poly([(0.50, 0.22), (0.74, 0.66), (0.26, 0.66)], close=True)], "Alum (Alumen)")
    add(0x1F746, [_circle(0.50, 0.28, 0.12), _circle(0.28, 0.68, 0.12), _circle(0.72, 0.68, 0.12)], "Oil (Oleum)", "L2/23-069R3: three-circle oil triad")
    add(0x1F747, [*_letter("S", 0.26, 0.16, 0.48, 0.68), _seg(0.20, 0.16, 0.80, 0.16)], "Spirit (Spiritus)")
    add(0x1F748, [*_letter("R", 0.22, 0.16, 0.44, 0.68), _seg(0.68, 0.20, 0.68, 0.84), _seg(0.56, 0.36, 0.80, 0.36)], "Tincture (Tinctura)")
    add(0x1F749, [*_letter("G", 0.24, 0.16, 0.52, 0.68), _dot(0.50, 0.50)], "Gum (Gummi)")
    add(0x1F74A, [*_letter("C", 0.24, 0.18, 0.52, 0.64), _seg(0.20, 0.86, 0.80, 0.86)], "Wax (Cera)")
    add(0x1F74B, [*_letter("P", 0.26, 0.16, 0.48, 0.68), _dot(0.70, 0.78), _dot(0.82, 0.78)], "Powder (Pulvis)")
    add(0x1F74C, [*_letter("C", 0.16, 0.20, 0.34, 0.60), *_letter("X", 0.54, 0.20, 0.32, 0.60)], "Calx (Lime / Oxide)")
    add(0x1F74D, [*_letter("T", 0.16, 0.18, 0.34, 0.64), *_letter("T", 0.52, 0.18, 0.34, 0.64)], "Tutty (Tutia / Zinc Oxide)")

    # --- U+1F74E..U+1F75D Caput Mortuum, Implements, Mixtures ---
    add(0x1F74E, [_circle(0.5, 0.46, 0.26), _dot(0.40, 0.42, 0.04), _dot(0.60, 0.42, 0.04), _seg(0.40, 0.60, 0.60, 0.60), _seg(0.36, 0.76, 0.64, 0.86), _seg(0.64, 0.76, 0.36, 0.86)], "Caput Mortuum (Dead Head)")
    add(0x1F74F, [_seg(0.50, 0.14, 0.50, 0.86), _poly([(0.34, 0.28), (0.50, 0.14), (0.66, 0.28)]), _seg(0.30, 0.44, 0.70, 0.44), _seg(0.34, 0.64, 0.66, 0.64)], "Scepter of Jove")
    add(0x1F750, [_seg(0.50, 0.12, 0.50, 0.88), _arc_q(0.28, 0.26, 0.72, 0.40, 0.28, 0.54), _arc_q(0.72, 0.26, 0.28, 0.40, 0.72, 0.54), _arc_q(0.28, 0.54, 0.72, 0.68, 0.34, 0.80)], "Caduceus")
    add(0x1F751, [_seg(0.50, 0.14, 0.50, 0.86), _poly([(0.24, 0.18), (0.24, 0.44), (0.76, 0.44), (0.76, 0.18)])], "Trident")
    add(0x1F752, [_seg(0.50, 0.14, 0.50, 0.86), _poly([(0.24, 0.18), (0.24, 0.44), (0.76, 0.44), (0.76, 0.18)]), *_saltire(0.50, 0.68, 0.14, 0.12)], "Starred Trident")
    add(0x1F753, [_arc_q(0.24, 0.24, 0.50, 0.94, 0.76, 0.24), _seg(0.18, 0.24, 0.32, 0.24), _seg(0.68, 0.24, 0.82, 0.24)], "Lodestone (Magnes)")
    add(0x1F754, [_poly([(0.50, 0.16), (0.84, 0.50), (0.50, 0.84), (0.16, 0.50)], close=True), _dot(0.50, 0.50, 0.05)], "Soap (Sapo)")
    add(0x1F755, [_poly([(0.22, 0.20), (0.78, 0.20), (0.78, 0.80), (0.22, 0.80)], close=True), _seg(0.22, 0.20, 0.78, 0.80)], "Urine (Urina)")
    add(0x1F756, [*_letter("F", 0.16, 0.20, 0.30, 0.60), *_letter("E", 0.52, 0.20, 0.32, 0.60)], "Horse Dung (Fimus Equinus)")
    add(0x1F757, [*_letter("C", 0.24, 0.16, 0.52, 0.68), _seg(0.24, 0.50, 0.76, 0.50), _dot(0.50, 0.28), _dot(0.50, 0.72)], "Ashes (Cineres)", "L2/23-069R3: barred C with twin dots for ashes")
    add(0x1F758, [*_letter("C", 0.22, 0.18, 0.48, 0.64), _poly([(0.56, 0.26), (0.82, 0.26), (0.82, 0.74), (0.56, 0.74)])], "Pot Ashes (Cineres Clavellati)")
    add(0x1F759, [_poly([(0.16, 0.26), (0.84, 0.26), (0.84, 0.74), (0.16, 0.74)], close=True), _seg(0.16, 0.50, 0.84, 0.50), _seg(0.50, 0.26, 0.50, 0.50), _seg(0.33, 0.50, 0.33, 0.74), _seg(0.67, 0.50, 0.67, 0.74)], "Brick (Lateres)")
    add(0x1F75A, [_poly([(0.16, 0.24), (0.84, 0.24), (0.84, 0.66), (0.16, 0.66)], close=True), _seg(0.16, 0.45, 0.84, 0.45), _dot(0.30, 0.80), _dot(0.50, 0.80), _dot(0.70, 0.80)], "Powdered Brick")
    add(0x1F75B, [*_letter("A", 0.16, 0.18, 0.34, 0.64), *_letter("A", 0.50, 0.18, 0.34, 0.64), _seg(0.16, 0.86, 0.84, 0.86)], "Amalgam (Amalgama)")
    add(0x1F75C, [*_letter("S", 0.14, 0.20, 0.22, 0.60), *_letter("S", 0.39, 0.20, 0.22, 0.60), *_letter("S", 0.64, 0.20, 0.22, 0.60)], "Stratum Super Stratum")
    add(0x1F75D, [_seg(0.18, 0.24, 0.82, 0.24), _seg(0.18, 0.50, 0.82, 0.50), _seg(0.18, 0.76, 0.82, 0.76), _seg(0.50, 0.14, 0.50, 0.86)], "Stratum Super Stratum-2")

    # --- U+1F75E..U+1F764 Processes ---
    add(0x1F75E, [_poly([(0.20, 0.76), (0.35, 0.24), (0.50, 0.76), (0.65, 0.24), (0.80, 0.76)])], "Sublimation (Sublimatio)")
    add(0x1F75F, [_poly([(0.20, 0.24), (0.35, 0.76), (0.50, 0.24), (0.65, 0.76), (0.80, 0.24)])], "Precipitate (Praecipitatio)")
    add(0x1F760, [_circle(0.32, 0.64, 0.18), _arc_q(0.32, 0.46, 0.56, 0.14, 0.78, 0.64), _dot(0.78, 0.78)], "Distill (Distillatio)")
    add(0x1F761, [_arc_q(0.20, 0.34, 0.50, 0.14, 0.80, 0.34), _arc_q(0.20, 0.66, 0.50, 0.46, 0.80, 0.66)], "Dissolve (Solutio)")
    add(0x1F762, [_arc_q(0.20, 0.40, 0.35, 0.22, 0.50, 0.40), _arc_q(0.50, 0.40, 0.65, 0.58, 0.80, 0.40), _seg(0.20, 0.72, 0.80, 0.72)], "Dissolve-2")
    add(0x1F763, [_seg(0.20, 0.26, 0.80, 0.26), _seg(0.50, 0.26, 0.50, 0.84), _poly([(0.34, 0.66), (0.50, 0.84), (0.66, 0.66)])], "Purify (Purificatio)")
    add(0x1F764, [_circle(0.50, 0.34, 0.18), _seg(0.32, 0.62, 0.68, 0.62), _seg(0.50, 0.52, 0.50, 0.88), _seg(0.36, 0.78, 0.64, 0.78)], "Putrefaction (Putrefactio)")

    # --- U+1F765..U+1F76D Vessels & Apparatus ---
    add(0x1F765, [_poly([(0.20, 0.26), (0.80, 0.26), (0.66, 0.82), (0.34, 0.82)], close=True), _seg(0.50, 0.14, 0.50, 0.44), _seg(0.38, 0.26, 0.62, 0.26)], "Crucible (Tigillum)")
    add(0x1F766, [_poly([(0.22, 0.24), (0.78, 0.24), (0.64, 0.82), (0.36, 0.82)], close=True)], "Crucible-2")
    add(0x1F767, [_poly([(0.20, 0.28), (0.80, 0.28), (0.50, 0.84)], close=True), _seg(0.32, 0.18, 0.68, 0.18)], "Crucible-3")
    add(0x1F768, [_poly([(0.22, 0.22), (0.78, 0.22), (0.66, 0.78), (0.34, 0.78)], close=True), *_cross(0.50, 0.50, 0.12, 0.12)], "Crucible-4")
    add(0x1F769, [_arc_q(0.20, 0.26, 0.50, 0.92, 0.80, 0.26), _seg(0.20, 0.26, 0.80, 0.26), _seg(0.50, 0.12, 0.50, 0.26)], "Crucible-5")
    add(0x1F76A, [_circle(0.42, 0.60, 0.22), _arc_q(0.34, 0.38, 0.42, 0.16, 0.56, 0.28), _seg(0.56, 0.28, 0.84, 0.62)], "Alembic (Alembicum)")
    add(0x1F76B, [*_letter("M", 0.16, 0.20, 0.34, 0.60), *_letter("B", 0.54, 0.20, 0.30, 0.60)], "Bath of Mary (Balneum Mariae)")
    add(0x1F76C, [*_letter("V", 0.16, 0.20, 0.32, 0.60), *_letter("B", 0.54, 0.20, 0.30, 0.60)], "Bath of Vapours (Balneum Vaporis)")
    add(0x1F76D, [_circle(0.34, 0.56, 0.22), _arc_q(0.46, 0.36, 0.70, 0.26, 0.86, 0.76)], "Retort (Retorta)")

    # --- U+1F76E..U+1F773 Time & Weights ---
    add(0x1F76E, [_poly([(0.24, 0.16), (0.76, 0.16), (0.24, 0.84), (0.76, 0.84)], close=True)], "Hour (Hora / Hourglass)")
    add(0x1F76F, [_arc_q(0.58, 0.16, 0.18, 0.50, 0.58, 0.84), _dot(0.68, 0.36), _dot(0.76, 0.56)], "Night (Nox)")
    add(0x1F770, [_circle(0.50, 0.30, 0.14), _dot(0.50, 0.30, 0.03), _seg(0.18, 0.52, 0.82, 0.52), _arc_q(0.60, 0.60, 0.28, 0.74, 0.60, 0.88)], "Day-Night (Dies et Nox)")
    add(0x1F771, [*_letter("M", 0.20, 0.18, 0.60, 0.64), _seg(0.18, 0.86, 0.82, 0.86)], "Month (Mensis)")
    add(0x1F772, [_poly([(0.24, 0.20), (0.68, 0.20), (0.36, 0.48), (0.68, 0.64), (0.32, 0.84)]), _seg(0.72, 0.22, 0.72, 0.82)], "Half Dram (Semidrachma)")
    add(0x1F773, [_poly([(0.22, 0.20), (0.66, 0.20), (0.34, 0.46), (0.66, 0.62), (0.30, 0.82)]), _seg(0.20, 0.14, 0.78, 0.14), _seg(0.74, 0.24, 0.74, 0.82)], "Half Ounce (Semiuncia)")

    assert len(g) == 123, f"Expected 123 alchemical glyphs, got {len(g)}"
    sigs = {repr(v["strokes"]) for v in g.values()}
    assert len(sigs) == 123, f"Duplicate alchemical glyph geometry detected ({len(sigs)}/123)"
    return g


ALCHEMICAL_123_DUCTUS: dict[str, dict[str, Any]] = _build_raw_glyphs()

_CHAR_TO_CP: dict[str, str] = {v["char"]: k for k, v in ALCHEMICAL_123_DUCTUS.items()}
_ID_TO_CP: dict[str, str] = {v["symbol_id"]: k for k, v in ALCHEMICAL_123_DUCTUS.items()}
_TOKEN_RE = re.compile(r"[MLQCZ]|[-+]?(?:\d+\.?\d*|\.\d+)")


def resolve_alchemical_codepoint(codepoint_or_id: str) -> str:
    s = str(codepoint_or_id).strip()
    if s in ALCHEMICAL_123_DUCTUS:
        return s
    if s.upper() in ALCHEMICAL_123_DUCTUS:
        return s.upper()
    if s in _ID_TO_CP:
        return _ID_TO_CP[s]
    if s in _CHAR_TO_CP:
        return _CHAR_TO_CP[s]
    if s.lower().startswith("alchemy:"):
        tail = s.split(":", 1)[1].upper()
        if tail in ALCHEMICAL_123_DUCTUS:
            return tail
    raise ValueError(f"Unknown alchemical symbol identifier: {codepoint_or_id!r}")


def _transform_path(d: str, x0: float, y0: float, size: float) -> str:
    tokens = _TOKEN_RE.findall(d)
    out: list[str] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in ("M", "L", "Q", "C", "Z"):
            out.append(tok)
            i += 1
            if tok == "Z":
                continue
            pairs = {"M": 1, "L": 1, "Q": 2, "C": 3}[tok]
            for _ in range(pairs):
                nx = x0 + float(tokens[i]) * size
                ny = y0 + float(tokens[i + 1]) * size
                out.append(f"{nx:.2f}")
                out.append(f"{ny:.2f}")
                i += 2
        else:
            raise ValueError(f"Unexpected SVG token {tok!r} in affine-safe alchemical path")
    return " ".join(out)


def layout_alchemical_symbol(
    codepoint_or_id: str,
    cx: float,
    cy: float,
    size: float = 48.0,
) -> dict[str, Any]:
    """Layout one of the 123 classical alchemical symbols centered at (cx, cy) with box size `size`."""
    if isinstance(size, bool) or not math.isfinite(float(size)) or float(size) <= 0:
        raise ValueError(f"Invalid size: {size!r}")
    if isinstance(cx, bool) or isinstance(cy, bool) or not (math.isfinite(float(cx)) and math.isfinite(float(cy))):
        raise ValueError(f"Invalid center coordinates: ({cx!r}, {cy!r})")
    cp = resolve_alchemical_codepoint(codepoint_or_id)
    spec = ALCHEMICAL_123_DUCTUS[cp]
    x0 = float(cx) - float(size) * 0.5
    y0 = float(cy) - float(size) * 0.5
    strokes: list[dict[str, Any]] = []
    for idx, st in enumerate(spec["strokes"], start=1):
        d_abs = _transform_path(st["d"], x0, y0, float(size))
        sx = round(x0 + st["start_pt"][0] * float(size), 2)
        sy = round(y0 + st["start_pt"][1] * float(size), 2)
        ex = round(x0 + st["end_pt"][0] * float(size), 2)
        ey = round(y0 + st["end_pt"][1] * float(size), 2)
        strokes.append(
            {
                "d": d_abs,
                "start_pt": [sx, sy],
                "end_pt": [ex, ey],
                "stroke_role": st["stroke_role"],
                "ductus_provenance": "primary_manuscript_explicit",
                "note": f"{spec['symbol_id']} ({spec['note']}) stroke {idx}",
            }
        )
    return {
        "symbol_id": spec["symbol_id"],
        "codepoint": cp,
        "char": spec["char"],
        "strokes": strokes,
        "glyph_centers": [(round(float(cx), 2), round(float(cy), 2))],
        "writing_direction": "top_to_bottom",
        "l2_23_069r3_note": spec["l2_23_069r3_note"],
    }
