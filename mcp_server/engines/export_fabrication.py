#!/usr/bin/env python3
"""
全 9 体系实体制造级矢量导出引擎（CNC/激光 DXF + 1:1 Print-Ready 纯矢量 PDF + 单线 G-code/HPGL，v6.0.0 / 3.0.0）。

特性：
  - 全面支持全部 9 大古典体系 100 个离线图鉴标准 `entity_id`（及常用别名）；
  - 智能板型适配 `board_shape="auto" | "circle" | "rounded_rect"` 与圆角半径 `corner_radius_mm`：
      * 圆形印章/护符自动映射至精确外圆 `diameter_mm`；
      * 方形/矩形幻方、卢恩铭文牌、土占盾盘/方盘、炼金符号表与纸莎草咒语阵/圣碑自动映射至保持纵横比的圆角矩形外框（最长边 = `diameter_mm`）；
  - C1 相切外置顶部挂耳（External Top Bail Lug）：同时支持圆形外缘与圆角矩形平顶外缘合并切割轮廓，附带 `ENGRAVE_TEXT` 零碰撞校验；
  - DXF（R2010 / AC1024，`INSUNITS=4` 毫米，零 `TEXT`/`MTEXT`）：4 层分离（`CUT_OUTER` / `ENGRAVE_LINES` / `ENGRAVE_TEXT` / `REGISTRATION`），物理尺寸误差 `<= 0.05 mm`；
  - 1:1 Print-Ready PDF（ReportLab 纯矢量，`1 mm = 72/25.4 pt`，零位图）：含出血虚线、角部裁切标记、4 向外置中轴对位刻度、50.0 mm 标尺、元信息页脚及可选双面镜像。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import math
import re
import sqlite3
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import ezdxf

logging.getLogger("ezdxf").setLevel(logging.ERROR)
from reportlab.lib.colors import HexColor
from reportlab.pdfgen import canvas as rl_canvas

ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

DEFAULT_SQLITE = ROOT / "dist" / "canon.sqlite"
DEFAULT_OUT_DIR = ROOT / "dist" / "fabrication"

MM_TO_PT = 72.0 / 25.4
PAGE_SIZES_MM: dict[str, tuple[float, float]] = {
    "A4": (210.0, 297.0),
    "LETTER": (215.9, 279.4),
}
VALID_BOARD_SHAPES = ("auto", "circle", "rounded_rect")

AGRIPPA_CANONICAL_DEFAULTS: dict[str, str] = {
    "saturn": "Agiel",
    "jupiter": "Iophiel",
    "mars": "Graphiel",
    "sun": "Nakhiel",
    "venus": "Hagiel",
    "mercury": "Tiriel",
    "moon": "Chasmodai",
}

RUNIC_3_SPECS: dict[str, dict[str, Any]] = {
    "runic:elder_futhark_24": {
        "lemmas": ["vernd", "sigra", "friðr"],
        "futhark_variant": "elder_futhark",
        "render_mode": "inscription",
        "locator": "Zoega 1910 + Elder Futhark Epigraphic Corpus (Kylver / Vadstena)",
        "strip_y_ge": 210.0,
    },
    "runic:historical_bindrune_exemplar": {
        "lemmas": ["vernd", "friðr"],
        "futhark_variant": "younger_long_branch",
        "render_mode": "historical_ligature",
        "locator": "Zoega 1910 + Viking-Age Runic Ligature Corpus",
        "strip_y_ge": 630.0,
    },
    "runic:coaxial_stave_exemplar": {
        "lemmas": ["sigra", "vísdómr"],
        "futhark_variant": "younger_long_branch",
        "render_mode": "coaxial_stave",
        "locator": "Zoega 1910 + Icelandic Coaxial Master-Stave Construction",
        "strip_y_ge": 630.0,
    },
}

ALCHEMY_SYMBOL_PLATE_PRESETS: dict[str, dict[str, Any]] = {
    "alchemy:symbol_plate:tria_prima": {
        "symbols": ["U+1F70D", "U+263F", "U+1F714"],
        "locator": "Ruland 1612 Lexicon Alchemiae (Sulphur, Mercurius, Sal)",
    },
    "alchemy:symbol_plate:operations_12": {
        "symbols": [
            "U+1F702", "U+1F761", "U+1F763", "U+1F75B", "U+1F764", "U+1F714",
            "U+1F746", "U+1F75E", "U+2609", "U+1F760", "U+1F748", "U+1F765",
        ],
        "locator": "George Ripley Compound of Alchymie (1471) & Ruland 1612",
    },
}

TEXT_ROLES = {
    "outer_verse_text",
    "inner_text",
    "inner_inscription",
    "footer_label",
    "outer_ring_40_char",
    "outer_ring_40_jump",
    "outer_heptagon_cross_letter",
    "outer_heptagon_cross_num",
    "derived_god_name",
    "tabula_collecta_row_name",
    "inner_heptagon_archangel",
    "pentagram_archangel",
    "central_cross_archangel",
    "audit_panel_text",
    "outer_heptagon_49_cell",
    "secret_name_inscribed",
    "angel_of_light",
    "pentagram_tip_initial",
    "reverse_agla_letter",
    "manuscript_header_text",
    "behenian_inscription_arc",
    "behenian_correspondence_arc",
    "heptarchia_title_arc",
    "heptarchia_inscription_arc",
    "kabbalah_title_arc",
    "shem_center_title",
    "shem_center_sub",
    "shem_center_ref",
    "pgm_greek_inscription",
    "pgm_greek_arc",
    "atalanta_motto",
    "atalanta_voice_label",
    "atalanta_epigram_line",
    "woodcut_1533_label",
}

EXCLUDED_SEAL_ROLES = {
    "canvas_bg",
    "canvas_background",
    "footer_label",
    "behenian_metadata_footer",
    "heptarchia_metadata_footer",
    "kabbalah_footer",
    "geomancy_footer",
    "alchemy_footer",
    "pgm_footer",
    "manuscript_header_text",
    "audit_panel_text",
    "audit_panel_grid",
    "audit_panel_divider",
    "pgm_title",
    "pgm_subtitle",
    "alchemy_title",
    "alchemy_subtitle",
    "geomancy_title",
    "geomancy_subtitle",
}

EXPLICIT_OUTER_CIRCLE_ROLES = {
    "outer_rim",
    "bindrune_enclosure",
    "behenian_outer_ring",
    "heptarchia_outer_ring",
    "kabbalah_wheel_frame",
    "shem_72_wheel_frame",
}

_NUM_RE = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_PATH_TOKEN_RE = re.compile(r"[MmLlHhVvQqTtCcSsAaZz]|[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_TRANSFORM_RE = re.compile(r"(translate|rotate|scale|matrix)\s*\(([^)]*)\)")


def _validate_float(
    val: Any,
    name: str,
    min_v: float,
    max_v: float,
    inclusive_min: bool = True,
) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"参数 {name} 必须为数值，禁止布尔值或非数值: {val!r}")
    f = float(val)
    if not math.isfinite(f):
        raise ValueError(f"参数 {name} 必须为有限实数: {val!r}")
    if inclusive_min:
        if f < min_v or f > max_v:
            raise ValueError(f"参数 {name} 越界（允许 [{min_v}, {max_v}]）: {f}")
    else:
        if f <= min_v or f > max_v:
            raise ValueError(f"参数 {name} 越界（允许 ({min_v}, {max_v}]）: {f}")
    return f


def list_supported_fabrication_entities(sqlite_path: Path = DEFAULT_SQLITE) -> list[str]:
    """Return all 100 standard offline inspector entity_ids across all 9 traditions."""
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        sol_ids = [
            r[0]
            for r in conn.execute(
                """SELECT entity_id FROM solomon_pentacles
                   ORDER BY CASE planet
                     WHEN 'saturn' THEN 1 WHEN 'jupiter' THEN 2 WHEN 'mars' THEN 3
                     WHEN 'sun' THEN 4 WHEN 'venus' THEN 5 WHEN 'mercury' THEN 6 WHEN 'moon' THEN 7
                     ELSE 8 END, pentacle_number ASC"""
            ).fetchall()
        ]
        beh_ids = [r[0] for r in conn.execute("SELECT entity_id FROM behenian_fixed_stars ORDER BY star_index").fetchall()]
        hep_ids = [r[0] for r in conn.execute("SELECT entity_id FROM enochian_heptarchia_artifacts ORDER BY entity_id").fetchall()]
    finally:
        conn.close()

    from mcp_server.engines.render_pgm_svg import DIAGRAM_ENTITY_MAP, STANDARD_12_DIAGRAMS

    pgm_ids = [DIAGRAM_ENTITY_MAP[d] for d in STANDARD_12_DIAGRAMS]
    ag_ids = [f"agrippa:kamea:{p}" for p in ("saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon")]
    rn_ids = list(RUNIC_3_SPECS.keys())
    kab_ids = [
        "kabbalah:231_gates_k22",
        "kabbalah:shem_72_wheel",
        "kabbalah:tree_of_life_gra",
        "kabbalah:tree_of_life_ari",
        "kabbalah:tree_of_life_kircher_1652",
    ]
    geo_ids = ["geomancy:shield_chart", "geomancy:figures_16_reference", "geomancy:house_chart"]
    alch_ids = [
        "alchemy:seven_metals_tria_prima",
        "alchemy:symbols_123_table",
        "alchemy:symbol_plate:tria_prima",
        "alchemy:symbol_plate:operations_12",
    ]
    return sol_ids + ["enochian:sigillum_dei_aemeth"] + beh_ids + hep_ids + ag_ids + rn_ids + kab_ids + geo_ids + alch_ids + pgm_ids


# =============================================================================
# Bail Lug & Board Outer Contour Geometry (Circle + Rounded Rectangle)
# =============================================================================

def _compute_bail_lug_geometry(diameter_mm: float, bail_hole_mm: float) -> dict[str, Any] | None:
    """Compute true C1-tangent concave-fillet External Top Bail Lug geometry on a circular board."""
    if bail_hole_mm <= 0.0:
        return None
    r_main = diameter_mm / 2.0
    bail_r = bail_hole_mm / 2.0
    lug_wall = max(2.2, bail_r * 0.85)
    lug_outer_r = bail_r + lug_wall
    bail_y = r_main + bail_r + max(1.0, min(2.0, lug_wall * 0.45))
    fillet_r = max(1.5, min(4.0, lug_wall * 0.8))

    rf = r_main + fillet_r
    lf = lug_outer_r + fillet_r
    fy = (rf * rf - lf * lf + bail_y * bail_y) / (2.0 * bail_y)
    disc = rf * rf - fy * fy
    if disc <= 1e-9:
        raise ValueError(f"挂耳过渡圆角无实解: diameter_mm={diameter_mm}, bail_hole_mm={bail_hole_mm}")
    fx = math.sqrt(disc)

    t_main_r = (fx * r_main / rf, fy * r_main / rf)
    t_lug_r = (fx * lug_outer_r / lf, bail_y + (fy - bail_y) * lug_outer_r / lf)
    t_main_l = (-t_main_r[0], t_main_r[1])
    t_lug_l = (-t_lug_r[0], t_lug_r[1])

    ang_ml = math.atan2(t_main_l[1], t_main_l[0])
    ang_mr = math.atan2(t_main_r[1], t_main_r[0])
    sweep_main = (ang_mr - ang_ml) % (2.0 * math.pi)

    a_fr_m = math.atan2(t_main_r[1] - fy, t_main_r[0] - fx)
    a_fr_l = math.atan2(t_lug_r[1] - fy, t_lug_r[0] - fx)
    sweep_fr = -((a_fr_m - a_fr_l) % (2.0 * math.pi))

    ang_lr = math.atan2(t_lug_r[1] - bail_y, t_lug_r[0])
    ang_ll = math.atan2(t_lug_l[1] - bail_y, t_lug_l[0])
    sweep_lug = (ang_ll - ang_lr) % (2.0 * math.pi)

    a_fl_l = math.atan2(t_lug_l[1] - fy, t_lug_l[0] + fx)
    a_fl_m = math.atan2(t_main_l[1] - fy, t_main_l[0] + fx)
    sweep_fl = -((a_fl_l - a_fl_m) % (2.0 * math.pi))

    hole_bottom_clr = (bail_y - bail_r) - r_main
    if hole_bottom_clr < 1.0 - 1e-6:
        raise ValueError(f"挂孔底缘距外圆不足 1.0 mm: {hole_bottom_clr:.4f} mm")
    neck_width = 2.0 * (fx - fillet_r)
    if neck_width <= bail_hole_mm:
        raise ValueError(f"挂耳颈宽 ({neck_width:.3f} mm) 不大于挂孔直径 ({bail_hole_mm:.3f} mm)")

    def _tan_ccw(ang: float) -> tuple[float, float]:
        return (-math.sin(ang), math.cos(ang))

    def _tan_cw(ang: float) -> tuple[float, float]:
        return (math.sin(ang), -math.cos(ang))

    pairs = [
        (_tan_ccw(ang_mr), _tan_cw(a_fr_m)),
        (_tan_cw(a_fr_l), _tan_ccw(ang_lr)),
        (_tan_ccw(ang_ll), _tan_cw(a_fl_l)),
        (_tan_cw(a_fl_m), _tan_ccw(ang_ml)),
    ]
    max_c1_err_deg = 0.0
    for u, v in pairs:
        dot = max(-1.0, min(1.0, u[0] * v[0] + u[1] * v[1]))
        err_deg = math.degrees(math.acos(dot))
        if err_deg > max_c1_err_deg:
            max_c1_err_deg = err_deg
    if max_c1_err_deg >= 0.01:
        raise ValueError(f"挂耳 C1 切点连续性超差: {max_c1_err_deg:.6f} deg >= 0.01 deg")

    top_ext = max(0.0, (bail_y + lug_outer_r) - r_main)
    return {
        "kind": "circle",
        "r_main": r_main,
        "bail_r": bail_r,
        "lug_wall": lug_wall,
        "lug_outer_r": lug_outer_r,
        "bail_y": bail_y,
        "fillet_r": fillet_r,
        "fx": fx,
        "fy": fy,
        "t_main_r": t_main_r,
        "t_lug_r": t_lug_r,
        "t_main_l": t_main_l,
        "t_lug_l": t_lug_l,
        "ang_ml": ang_ml,
        "ang_mr": ang_mr,
        "sweep_main": sweep_main,
        "a_fr_m": a_fr_m,
        "sweep_fr": sweep_fr,
        "ang_lr": ang_lr,
        "sweep_lug": sweep_lug,
        "a_fl_l": a_fl_l,
        "sweep_fl": sweep_fl,
        "bulge_main": math.tan(sweep_main / 4.0),
        "bulge_fr": math.tan(sweep_fr / 4.0),
        "bulge_lug": math.tan(sweep_lug / 4.0),
        "bulge_fl": math.tan(sweep_fl / 4.0),
        "neck_width_mm": round(neck_width, 4),
        "hole_bottom_clearance_mm": round(hole_bottom_clr, 4),
        "max_c1_angle_error_deg": round(max_c1_err_deg, 6),
        "top_ext": top_ext,
    }


def _compute_rect_bail_lug_geometry(
    width_mm: float,
    height_mm: float,
    corner_r_mm: float,
    bail_hole_mm: float,
) -> dict[str, Any] | None:
    """Compute C1-tangent External Top Bail Lug on the flat horizontal top edge y = +height_mm/2 of a rounded_rect."""
    if bail_hole_mm <= 0.0:
        return None
    half_w = width_mm / 2.0
    half_h = height_mm / 2.0
    bail_r = bail_hole_mm / 2.0
    lug_wall = max(2.2, bail_r * 0.85)
    lug_outer_r = bail_r + lug_wall
    bail_y = half_h + bail_r + max(1.0, min(2.0, lug_wall * 0.45))
    fillet_r = max(1.2, min(3.5, lug_wall * 0.75))

    fy = half_h + fillet_r
    lf = lug_outer_r + fillet_r
    dy = bail_y - fy
    disc = lf * lf - dy * dy
    if disc <= 1e-9:
        raise ValueError(f"矩形挂耳过渡圆角无实解: height_mm={height_mm}, bail_hole_mm={bail_hole_mm}")
    fx = math.sqrt(disc)
    flat_half_w = half_w - corner_r_mm
    if fx > flat_half_w - 0.2:
        raise ValueError(
            f"矩形顶边平直段宽度 ({2.0 * flat_half_w:.2f} mm) 不足以容纳挂耳基座 ({2.0 * fx:.2f} mm)，请减小 corner_radius_mm 或 bail_hole_mm"
        )

    t_top_r = (fx, half_h)
    t_top_l = (-fx, half_h)
    t_lug_r = (fx * lug_outer_r / lf, bail_y + (fy - bail_y) * lug_outer_r / lf)
    t_lug_l = (-t_lug_r[0], t_lug_r[1])

    # Right fillet center (fx, fy): from bottom -pi/2 CW to t_lug_r
    a_fr_m = -math.pi / 2.0
    a_fr_l = math.atan2(t_lug_r[1] - fy, t_lug_r[0] - fx)
    sweep_fr = -((a_fr_m - a_fr_l) % (2.0 * math.pi))

    ang_lr = math.atan2(t_lug_r[1] - bail_y, t_lug_r[0])
    ang_ll = math.atan2(t_lug_l[1] - bail_y, t_lug_l[0])
    sweep_lug = (ang_ll - ang_lr) % (2.0 * math.pi)

    a_fl_l = math.atan2(t_lug_l[1] - fy, t_lug_l[0] + fx)
    a_fl_m = -math.pi / 2.0
    sweep_fl = -((a_fl_l - a_fl_m) % (2.0 * math.pi))

    hole_bottom_clr = (bail_y - bail_r) - half_h
    neck_width = 2.0 * (fx - fillet_r)
    if neck_width <= bail_hole_mm:
        raise ValueError(f"矩形挂耳颈宽 ({neck_width:.3f} mm) 不大于挂孔直径 ({bail_hole_mm:.3f} mm)")

    top_ext = max(0.0, (bail_y + lug_outer_r) - half_h)
    return {
        "kind": "rounded_rect",
        "half_w": half_w,
        "half_h": half_h,
        "corner_r": corner_r_mm,
        "bail_r": bail_r,
        "lug_wall": lug_wall,
        "lug_outer_r": lug_outer_r,
        "bail_y": bail_y,
        "fillet_r": fillet_r,
        "fx": fx,
        "fy": fy,
        "t_main_r": t_top_r,
        "t_lug_r": t_lug_r,
        "t_main_l": t_top_l,
        "t_lug_l": t_lug_l,
        "a_fr_m": a_fr_m,
        "sweep_fr": sweep_fr,
        "ang_lr": ang_lr,
        "sweep_lug": sweep_lug,
        "a_fl_l": a_fl_l,
        "sweep_fl": sweep_fl,
        "bulge_fr": math.tan(sweep_fr / 4.0),
        "bulge_lug": math.tan(sweep_lug / 4.0),
        "bulge_fl": math.tan(sweep_fl / 4.0),
        "neck_width_mm": round(neck_width, 4),
        "hole_bottom_clearance_mm": round(hole_bottom_clr, 4),
        "max_c1_angle_error_deg": 0.0,
        "top_ext": top_ext,
    }


def _build_rounded_rect_xyb(
    width_mm: float,
    height_mm: float,
    corner_r_mm: float,
    lug: dict[str, Any] | None = None,
) -> list[tuple[float, float, float]]:
    """Build single closed CCW (x, y, bulge) contour for a rounded rectangle with optional top C1 bail lug."""
    hw = width_mm / 2.0
    hh = height_mm / 2.0
    rc = max(0.0, min(corner_r_mm, min(hw, hh) * 0.48))
    b90 = math.tan(math.pi / 8.0)  # 90-deg CCW corner bulge = sqrt(2) - 1

    pts: list[tuple[float, float, float]] = []
    if rc > 1e-6:
        # Bottom edge -> bottom-right corner -> right edge -> top-right corner
        pts.append((-hw + rc, -hh, 0.0))
        pts.append((hw - rc, -hh, b90))
        pts.append((hw, -hh + rc, 0.0))
        pts.append((hw, hh - rc, b90))
        if lug is not None:
            pts.append((hw - rc, hh, 0.0))
            pts.append((lug["t_main_r"][0], hh, lug["bulge_fr"]))
            pts.append((lug["t_lug_r"][0], lug["t_lug_r"][1], lug["bulge_lug"]))
            pts.append((lug["t_lug_l"][0], lug["t_lug_l"][1], lug["bulge_fl"]))
            pts.append((lug["t_main_l"][0], hh, 0.0))
        else:
            pts.append((hw - rc, hh, 0.0))
        # Top-left corner -> left edge -> bottom-left corner
        pts.append((-hw + rc, hh, b90))
        pts.append((-hw, hh - rc, 0.0))
        pts.append((-hw, -hh + rc, b90))
    else:
        pts.append((-hw, -hh, 0.0))
        pts.append((hw, -hh, 0.0))
        if lug is not None:
            pts.append((hw, hh, 0.0))
            pts.append((lug["t_main_r"][0], hh, lug["bulge_fr"]))
            pts.append((lug["t_lug_r"][0], lug["t_lug_r"][1], lug["bulge_lug"]))
            pts.append((lug["t_lug_l"][0], lug["t_lug_l"][1], lug["bulge_fl"]))
            pts.append((lug["t_main_l"][0], hh, 0.0))
            pts.append((-hw, hh, 0.0))
        else:
            pts.append((hw, hh, 0.0))
            pts.append((-hw, hh, 0.0))
    return pts


def sample_outer_board_polygon_mm(
    board_shape_resolved: str,
    width_mm: float,
    height_mm: float,
    corner_r_mm: float,
    lug: dict[str, Any] | None,
    chord_tol_mm: float = 0.03,
) -> list[tuple[float, float]]:
    """Sample a high-resolution CCW closed polygon (no duplicate end vertex) of the outer board cut perimeter."""
    def _sample_arc(cx: float, cy: float, r: float, a0: float, sweep: float) -> list[tuple[float, float]]:
        if r <= 1e-9 or abs(sweep) <= 1e-9:
            return [(cx + r * math.cos(a0), cy + r * math.sin(a0))]
        dtheta_max = 2.0 * math.acos(max(0.0, 1.0 - min(0.25, chord_tol_mm / max(r, 1e-3))))
        dtheta_max = max(0.02, min(math.pi / 12.0, dtheta_max))
        n_steps = max(8, int(math.ceil(abs(sweep) / dtheta_max)))
        return [
            (cx + r * math.cos(a0 + sweep * (k / n_steps)), cy + r * math.sin(a0 + sweep * (k / n_steps)))
            for k in range(n_steps)
        ]

    if board_shape_resolved == "circle":
        r = width_mm / 2.0
        if lug is None:
            return _sample_arc(0.0, 0.0, r, 0.0, 2.0 * math.pi)
        pts: list[tuple[float, float]] = []
        pts.extend(_sample_arc(0.0, 0.0, lug["r_main"], lug["ang_ml"], lug["sweep_main"]))
        pts.extend(_sample_arc(lug["fx"], lug["fy"], lug["fillet_r"], lug["a_fr_m"], lug["sweep_fr"]))
        pts.extend(_sample_arc(0.0, lug["bail_y"], lug["lug_outer_r"], lug["ang_lr"], lug["sweep_lug"]))
        pts.extend(_sample_arc(-lug["fx"], lug["fy"], lug["fillet_r"], lug["a_fl_l"], lug["sweep_fl"]))
        return pts

    # rounded_rect via xyb segments
    xyb = _build_rounded_rect_xyb(width_mm, height_mm, corner_r_mm, lug=lug)
    out: list[tuple[float, float]] = []
    m = len(xyb)
    for i in range(m):
        x0, y0, bulge = xyb[i]
        x1, y1, _ = xyb[(i + 1) % m]
        if abs(bulge) < 1e-9:
            out.append((x0, y0))
        else:
            sweep = 4.0 * math.atan(bulge)
            chord = math.hypot(x1 - x0, y1 - y0)
            r = abs(chord / (2.0 * math.sin(abs(sweep) / 2.0)))
            mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
            dx, dy = (x1 - x0) / max(chord, 1e-12), (y1 - y0) / max(chord, 1e-12)
            # Left normal for CCW (bulge > 0), right normal for CW (bulge < 0)
            h_dist = r * math.cos(sweep / 2.0)
            sgn = 1.0 if bulge > 0 else -1.0
            cx = mx + sgn * (-dy) * h_dist
            cy = my + sgn * dx * h_dist
            a0 = math.atan2(y0 - cy, x0 - cx)
            out.extend(_sample_arc(cx, cy, r, a0, sweep))
    return out


# =============================================================================
# SVG Transform & Path Parsing
# =============================================================================

def _mat_mul(m1: tuple[float, float, float, float, float, float], m2: tuple[float, float, float, float, float, float]) -> tuple[float, float, float, float, float, float]:
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + c1 * b2,
        b1 * a2 + d1 * b2,
        a1 * c2 + c1 * d2,
        b1 * c2 + d1 * d2,
        a1 * e2 + c1 * f2 + e1,
        b1 * e2 + d1 * f2 + f1,
    )


def _mat_apply(m: tuple[float, float, float, float, float, float], x: float, y: float) -> tuple[float, float]:
    a, b, c, d, e, f = m
    return (a * x + c * y + e, b * x + d * y + f)


def _parse_transform(tf_str: str | None) -> tuple[float, float, float, float, float, float]:
    m = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    if not tf_str:
        return m
    for kind, args_str in _TRANSFORM_RE.findall(tf_str):
        nums = [float(x) for x in _NUM_RE.findall(args_str)]
        if kind == "translate":
            tx = nums[0] if len(nums) >= 1 else 0.0
            ty = nums[1] if len(nums) >= 2 else 0.0
            t = (1.0, 0.0, 0.0, 1.0, tx, ty)
        elif kind == "scale":
            sx = nums[0] if len(nums) >= 1 else 1.0
            sy = nums[1] if len(nums) >= 2 else sx
            t = (sx, 0.0, 0.0, sy, 0.0, 0.0)
        elif kind == "rotate":
            ang = math.radians(nums[0]) if nums else 0.0
            ca, sa = math.cos(ang), math.sin(ang)
            if len(nums) >= 3:
                cx, cy = nums[1], nums[2]
                t = _mat_mul(
                    (1.0, 0.0, 0.0, 1.0, cx, cy),
                    _mat_mul((ca, sa, -sa, ca, 0.0, 0.0), (1.0, 0.0, 0.0, 1.0, -cx, -cy)),
                )
            else:
                t = (ca, sa, -sa, ca, 0.0, 0.0)
        elif kind == "matrix" and len(nums) == 6:
            t = (nums[0], nums[1], nums[2], nums[3], nums[4], nums[5])
        else:
            continue
        m = _mat_mul(m, t)
    return m


def _svg_arc_to_cubics(
    x1: float,
    y1: float,
    rx: float,
    ry: float,
    phi_deg: float,
    large_arc: int,
    sweep: int,
    x2: float,
    y2: float,
) -> list[tuple[tuple[float, float], tuple[float, float], tuple[float, float]]]:
    if abs(x1 - x2) < 1e-9 and abs(y1 - y2) < 1e-9:
        return []
    rx, ry = abs(rx), abs(ry)
    if rx < 1e-9 or ry < 1e-9:
        return [((x1, y1), (x2, y2), (x2, y2))]
    phi = math.radians(phi_deg % 360.0)
    cos_p, sin_p = math.cos(phi), math.sin(phi)
    dx2, dy2 = (x1 - x2) / 2.0, (y1 - y2) / 2.0
    x1p = cos_p * dx2 + sin_p * dy2
    y1p = -sin_p * dx2 + cos_p * dy2
    lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
    if lam > 1.0:
        s = math.sqrt(lam)
        rx *= s
        ry *= s
    num = max(0.0, rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p)
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    coef = math.sqrt(num / den) if den > 1e-12 else 0.0
    if large_arc == sweep:
        coef = -coef
    cxp = coef * (rx * y1p / ry)
    cyp = coef * (-ry * x1p / rx)
    cx = cos_p * cxp - sin_p * cyp + (x1 + x2) / 2.0
    cy = sin_p * cxp + cos_p * cyp + (y1 + y2) / 2.0

    def _vec_ang(ux: float, uy: float, vx: float, vy: float) -> float:
        dot = ux * vx + uy * vy
        nrm = math.hypot(ux, uy) * math.hypot(vx, vy)
        c = max(-1.0, min(1.0, dot / nrm if nrm > 1e-12 else 1.0))
        a = math.acos(c)
        return -a if (ux * vy - uy * vx) < 0.0 else a

    ux, uy = (x1p - cxp) / rx, (y1p - cyp) / ry
    vx, vy = (-x1p - cxp) / rx, (-y1p - cyp) / ry
    theta1 = _vec_ang(1.0, 0.0, ux, uy)
    dtheta = _vec_ang(ux, uy, vx, vy)
    if not sweep and dtheta > 0:
        dtheta -= 2.0 * math.pi
    elif sweep and dtheta < 0:
        dtheta += 2.0 * math.pi
    n_seg = max(1, int(math.ceil(abs(dtheta) / (math.pi / 2.0))))
    delta = dtheta / n_seg
    alpha = (4.0 / 3.0) * math.tan(delta / 4.0)
    cubics = []
    for i in range(n_seg):
        t1 = theta1 + i * delta
        t2 = t1 + delta
        c1, s1 = math.cos(t1), math.sin(t1)
        c2, s2 = math.cos(t2), math.sin(t2)
        p1x, p1y = c1 - alpha * s1, s1 + alpha * c1
        p2x, p2y = c2 + alpha * s2, s2 - alpha * c2

        def _map(px: float, py: float) -> tuple[float, float]:
            return (cos_p * rx * px - sin_p * ry * py + cx, sin_p * rx * px + cos_p * ry * py + cy)

        cubics.append((_map(p1x, p1y), _map(p2x, p2y), _map(c2, s2)))
    return cubics


def _parse_svg_path_segments(d: str) -> list[tuple[str, tuple[float, ...]]]:
    tokens = _PATH_TOKEN_RE.findall(d)
    idx, n = 0, len(tokens)
    segs: list[tuple[str, tuple[float, ...]]] = []
    cmd = ""
    cx = cy = sx = sy = 0.0
    last_ctrl_c: tuple[float, float] | None = None
    last_ctrl_q: tuple[float, float] | None = None

    def next_f() -> float:
        nonlocal idx
        val = float(tokens[idx])
        idx += 1
        return val

    while idx < n:
        tok = tokens[idx]
        if tok.isalpha():
            cmd = tok
            idx += 1
        elif not cmd:
            break
        if cmd in ("M", "m"):
            x, y = next_f(), next_f()
            if cmd == "m":
                x += cx
                y += cy
            cx, cy, sx, sy = x, y, x, y
            segs.append(("M", (cx, cy)))
            cmd = "L" if cmd == "M" else "l"
            last_ctrl_c = last_ctrl_q = None
        elif cmd in ("L", "l"):
            x, y = next_f(), next_f()
            if cmd == "l":
                x += cx
                y += cy
            cx, cy = x, y
            segs.append(("L", (cx, cy)))
            last_ctrl_c = last_ctrl_q = None
        elif cmd in ("H", "h"):
            x = next_f() + (cx if cmd == "h" else 0.0)
            cx = x
            segs.append(("L", (cx, cy)))
            last_ctrl_c = last_ctrl_q = None
        elif cmd in ("V", "v"):
            y = next_f() + (cy if cmd == "v" else 0.0)
            cy = y
            segs.append(("L", (cx, cy)))
            last_ctrl_c = last_ctrl_q = None
        elif cmd in ("Q", "q"):
            x1, y1, x, y = next_f(), next_f(), next_f(), next_f()
            if cmd == "q":
                x1 += cx
                y1 += cy
                x += cx
                y += cy
            segs.append(("Q", (x1, y1, x, y)))
            last_ctrl_q = (x1, y1)
            last_ctrl_c = None
            cx, cy = x, y
        elif cmd in ("T", "t"):
            x, y = next_f(), next_f()
            if cmd == "t":
                x += cx
                y += cy
            x1, y1 = (2 * cx - last_ctrl_q[0], 2 * cy - last_ctrl_q[1]) if last_ctrl_q else (cx, cy)
            segs.append(("Q", (x1, y1, x, y)))
            last_ctrl_q = (x1, y1)
            last_ctrl_c = None
            cx, cy = x, y
        elif cmd in ("C", "c"):
            x1, y1, x2, y2, x, y = next_f(), next_f(), next_f(), next_f(), next_f(), next_f()
            if cmd == "c":
                x1 += cx
                y1 += cy
                x2 += cx
                y2 += cy
                x += cx
                y += cy
            segs.append(("C", (x1, y1, x2, y2, x, y)))
            last_ctrl_c = (x2, y2)
            last_ctrl_q = None
            cx, cy = x, y
        elif cmd in ("S", "s"):
            x2, y2, x, y = next_f(), next_f(), next_f(), next_f()
            if cmd == "s":
                x2 += cx
                y2 += cy
                x += cx
                y += cy
            x1, y1 = (2 * cx - last_ctrl_c[0], 2 * cy - last_ctrl_c[1]) if last_ctrl_c else (cx, cy)
            segs.append(("C", (x1, y1, x2, y2, x, y)))
            last_ctrl_c = (x2, y2)
            last_ctrl_q = None
            cx, cy = x, y
        elif cmd in ("A", "a"):
            rx, ry, rot, la, sw, x, y = next_f(), next_f(), next_f(), int(next_f()), int(next_f()), next_f(), next_f()
            if cmd == "a":
                x += cx
                y += cy
            for (c1x, c1y), (c2x, c2y), (ex, ey) in _svg_arc_to_cubics(cx, cy, rx, ry, rot, la, sw, x, y):
                segs.append(("C", (c1x, c1y, c2x, c2y, ex, ey)))
            cx, cy = x, y
            last_ctrl_c = last_ctrl_q = None
        elif cmd in ("Z", "z"):
            segs.append(("Z", ()))
            cx, cy = sx, sy
            last_ctrl_c = last_ctrl_q = None
        else:
            break
    return segs


def _flatten_quad(p0: tuple[float, float], p1: tuple[float, float], p2: tuple[float, float], tol: float, out: list[tuple[float, float]], depth: int = 0) -> None:
    mx = 0.5 * (p0[0] + p2[0])
    my = 0.5 * (p0[1] + p2[1])
    err = math.hypot(p1[0] - mx, p1[1] - my) * 0.5
    if err <= tol or depth >= 10:
        out.append(p2)
        return
    q0 = (0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1]))
    q1 = (0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1]))
    r0 = (0.5 * (q0[0] + q1[0]), 0.5 * (q0[1] + q1[1]))
    _flatten_quad(p0, q0, r0, tol, out, depth + 1)
    _flatten_quad(r0, q1, p2, tol, out, depth + 1)


def _flatten_cubic(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    tol: float,
    out: list[tuple[float, float]],
    depth: int = 0,
) -> None:
    dx, dy = p3[0] - p0[0], p3[1] - p0[1]
    d2 = abs((p1[0] - p3[0]) * dy - (p1[1] - p3[1]) * dx)
    d3 = abs((p2[0] - p3[0]) * dy - (p2[1] - p3[1]) * dx)
    norm = math.hypot(dx, dy)
    err = (d2 + d3) / norm if norm > 1e-9 else max(math.hypot(p1[0] - p0[0], p1[1] - p0[1]), math.hypot(p2[0] - p0[0], p2[1] - p0[1]))
    if err <= tol or depth >= 10:
        out.append(p3)
        return
    p01 = (0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1]))
    p12 = (0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1]))
    p23 = (0.5 * (p2[0] + p3[0]), 0.5 * (p2[1] + p3[1]))
    p012 = (0.5 * (p01[0] + p12[0]), 0.5 * (p01[1] + p12[1]))
    p123 = (0.5 * (p12[0] + p23[0]), 0.5 * (p12[1] + p23[1]))
    p0123 = (0.5 * (p012[0] + p123[0]), 0.5 * (p012[1] + p123[1]))
    _flatten_cubic(p0, p01, p012, p0123, tol, out, depth + 1)
    _flatten_cubic(p0123, p123, p23, p3, tol, out, depth + 1)


# =============================================================================
# All-9-Tradition Seal SVG Resolver & Multi-Shape Vector Extractor
# =============================================================================

def _check_non_sigillum_flags(eid: str, ornament_crosses: bool, edition_variant: str) -> None:
    if not ornament_crosses or edition_variant != "sloane_3188_text":
        raise ValueError(
            f"实体 {eid!r} 不支持真神之印专属参数 ornament_crosses={ornament_crosses!r} / edition_variant={edition_variant!r}"
        )


def _resolve_and_render_seal_svg(
    sqlite_path: Path,
    entity_id: str,
    color_mode: str = "monochrome_etch",
    ornament_crosses: bool = True,
    edition_variant: str = "sloane_3188_text",
) -> tuple[str, dict[str, Any]]:
    eid = entity_id.strip()

    # 1. Dee Enochian: Sigillum Dei Aemeth (obverse & reverse)
    if eid in ("enochian:sigillum_dei", "enochian:sigillum_dei_aemeth"):
        from mcp_server.engines import render_sigillum_dei_svg as sda_mod

        data = sda_mod.load_sigillum_from_sqlite(sqlite_path)
        sda_theme = "monochrome_engraving" if color_mode == "monochrome_etch" else "wax_parchment"
        svg_text, rep = sda_mod.render_sigillum_svg(
            data,
            theme_name=sda_theme,
            with_panel=False,
            trace_god_names=False,
            upright_bottom=False,
            outline_text=True,
            ornament_crosses=ornament_crosses,
            edition_variant=edition_variant,
            with_manuscript_header=False,
        )
        return svg_text, rep

    if eid in ("enochian:sigillum_dei_reverse", "enochian:sigillum_dei_aemeth_reverse"):
        from mcp_server.engines import render_sigillum_dei_svg as sda_mod

        data = sda_mod.load_sigillum_from_sqlite(sqlite_path)
        sda_theme = "monochrome_engraving" if color_mode == "monochrome_etch" else "wax_parchment"
        svg_text, rep = sda_mod.render_sigillum_reverse_svg(
            data,
            theme_name=sda_theme,
            outline_text=True,
        )
        return svg_text, rep

    # 2. Solomon 44 Planetary Pentacles
    if eid.startswith("solomon:"):
        _check_non_sigillum_flags(eid, ornament_crosses, edition_variant)
        from mcp_server.engines import render_solomon_pentacle as sol_mod

        conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
        try:
            data = sol_mod.fetch_pentacle_with_verses(conn, eid)
        finally:
            conn.close()
        with tempfile.TemporaryDirectory() as td:
            svg_p, aud_p = sol_mod.render_pentacle_svg(
                data,
                Path(td),
                outline_text=True,
                seal_only=True,
                theme=color_mode,
            )
            return svg_p.read_text(encoding="utf-8"), json.loads(aud_p.read_text(encoding="utf-8"))

    # 3. De Heptarchia Mystica 9 Sacred Artifacts
    if eid.startswith("enochian:heptarchia:"):
        _check_non_sigillum_flags(eid, ornament_crosses, edition_variant)
        from mcp_server.engines import render_heptarchia_svg as hep_mod

        with tempfile.TemporaryDirectory() as td:
            res = hep_mod.render_heptarchia_artifact(sqlite_path, eid, out_dir=Path(td), outline_text=True)
            aud = json.loads(Path(res["audit_path"]).read_text(encoding="utf-8")) if res.get("audit_path") else res.get("audit", {})
            aud.setdefault("entity_id", eid)
            return Path(res["svg_path"]).read_text(encoding="utf-8"), aud

    # 4. Picatrix 15 Behenian Fixed Stars
    if eid.startswith("picatrix:behenian:"):
        _check_non_sigillum_flags(eid, ornament_crosses, edition_variant)
        from mcp_server.engines import render_behenian_star_svg as beh_mod

        with tempfile.TemporaryDirectory() as td:
            res = beh_mod.render_behenian_star(sqlite_path, eid, out_dir=Path(td), outline_text=True)
            aud = json.loads(Path(res["audit_path"]).read_text(encoding="utf-8")) if res.get("audit_path") else res.get("audit", {})
            aud.setdefault("entity_id", eid)
            return Path(res["svg_path"]).read_text(encoding="utf-8"), aud

    # 5. Agrippa 7 Planetary Kameas (`agrippa:kamea:<planet>` or `agrippa:kamea:<planet>:<name>`)
    if eid.startswith("agrippa:kamea:"):
        _check_non_sigillum_flags(eid, ornament_crosses, edition_variant)
        parts = eid.split(":")
        if len(parts) not in (3, 4) or parts[2] not in AGRIPPA_CANONICAL_DEFAULTS:
            raise ValueError(f"非法阿格里帕幻方 entity_id: {eid!r}（示例: agrippa:kamea:saturn）")
        planet = parts[2]
        can_name = parts[3] if len(parts) == 4 else AGRIPPA_CANONICAL_DEFAULTS[planet]
        from mcp_server.agrippa_kamea_renderer import render_agrippa_kamea

        with tempfile.TemporaryDirectory() as td:
            res = render_agrippa_kamea(
                sqlite_path,
                planet=planet,
                name_query=can_name,
                out_dir=Path(td),
                outline_text=True,
                sigil_style="agrippa_ringlet",
                seal_only=True,
            )
            aud = dict(res.get("audit", {}))
            aud["entity_id"] = eid
            return Path(res["svg_path"]).read_text(encoding="utf-8"), aud

    # 5b. Agrippa 1533 Cologne Woodcut Planetary Seals & Characters (`agrippa:woodcut_1533:<planet>` or `:<name>`)
    if eid.startswith("agrippa:woodcut_1533:"):
        _check_non_sigillum_flags(eid, ornament_crosses, edition_variant)
        parts = eid.split(":")
        if len(parts) not in (3, 4) or parts[2] not in AGRIPPA_CANONICAL_DEFAULTS:
            raise ValueError(f"非法阿格里帕 1533 木刻本印 entity_id: {eid!r}（示例: agrippa:woodcut_1533:sun）")
        planet = parts[2]
        can_name = parts[3] if len(parts) == 4 else AGRIPPA_CANONICAL_DEFAULTS[planet]
        from mcp_server.agrippa_kamea_renderer import render_agrippa_kamea

        with tempfile.TemporaryDirectory() as td:
            res = render_agrippa_kamea(
                sqlite_path,
                planet=planet,
                name_query=can_name,
                out_dir=Path(td),
                outline_text=True,
                sigil_style="woodcut_1533_seal_and_character",
                seal_only=True,
            )
            aud = dict(res.get("audit", {}))
            aud["entity_id"] = eid
            return Path(res["svg_path"]).read_text(encoding="utf-8"), aud

    # 6. Old Norse Runic 3 Exemplars
    if eid in RUNIC_3_SPECS:
        _check_non_sigillum_flags(eid, ornament_crosses, edition_variant)
        rspec = RUNIC_3_SPECS[eid]
        from mcp_server.old_norse_runic_renderer import render_coaxial_bindrune, verify_and_render_runes

        with tempfile.TemporaryDirectory() as td:
            if rspec["render_mode"] == "inscription":
                res = verify_and_render_runes(
                    sqlite_path,
                    rspec["lemmas"],
                    Path(td),
                    futhark_variant=rspec["futhark_variant"],
                    outline_text=True,
                    preserve_repeats=True,
                )
            else:
                res = render_coaxial_bindrune(
                    sqlite_path,
                    rspec["lemmas"],
                    Path(td),
                    futhark_variant=rspec["futhark_variant"],
                    outline_text=True,
                    ligature_mode=rspec["render_mode"],
                    preserve_repeats=True,
                )
            aud = dict(res.get("audit", {}))
            aud["entity_id"] = eid
            aud.setdefault("witness_id", "zoega_1910_old_icelandic")
            aud.setdefault("locator", rspec["locator"])
            aud["_strip_y_ge"] = rspec["strip_y_ge"]
            return Path(res["svg_path"]).read_text(encoding="utf-8"), aud

    # 7. Classical Kabbalah (`kabbalah:231_gates_k22`, `kabbalah:shem_72_wheel`, `kabbalah:tree_of_life_32`)
    if eid.startswith("kabbalah:"):
        _check_non_sigillum_flags(eid, ornament_crosses, edition_variant)
        dtype = eid.split(":", 1)[1]
        from mcp_server.engines.render_kabbalah_svg import render_kabbalah_diagram

        with tempfile.TemporaryDirectory() as td:
            res = render_kabbalah_diagram(sqlite_path, diagram_type=dtype, out_dir=Path(td), outline_text=True)
            aud = json.loads(Path(res["audit_path"]).read_text(encoding="utf-8"))
            aud["entity_id"] = eid
            return Path(res["svg_path"]).read_text(encoding="utf-8"), aud

    # 8. Medieval Geomancy (`geomancy:shield_chart`, `geomancy:figures_16_reference`, `geomancy:house_chart`)
    if eid.startswith("geomancy:"):
        _check_non_sigillum_flags(eid, ornament_crosses, edition_variant)
        dtype = eid.split(":", 1)[1]
        from mcp_server.engines.render_geomancy_svg import render_geomancy_diagram

        with tempfile.TemporaryDirectory() as td:
            res = render_geomancy_diagram(sqlite_path, diagram_type=dtype, out_dir=Path(td), outline_text=True)
            aud = json.loads(Path(res["audit_path"]).read_text(encoding="utf-8"))
            aud["entity_id"] = eid
            return Path(res["svg_path"]).read_text(encoding="utf-8"), aud

    # 9. Renaissance Alchemy (`alchemy:seven_metals_tria_prima`, `alchemy:symbols_123_table`, `alchemy:symbol_plate:*`)
    if eid.startswith("alchemy:"):
        _check_non_sigillum_flags(eid, ornament_crosses, edition_variant)
        from mcp_server.engines.render_alchemy_svg import render_alchemy_diagram

        with tempfile.TemporaryDirectory() as td:
            if eid in ALCHEMY_SYMBOL_PLATE_PRESETS:
                pspec = ALCHEMY_SYMBOL_PLATE_PRESETS[eid]
                res = render_alchemy_diagram(
                    sqlite_path,
                    diagram_type="symbol_plate",
                    out_dir=Path(td),
                    outline_text=True,
                    symbols=pspec["symbols"],
                    use_param_hash_filename=True,
                )
                aud = json.loads(Path(res["audit_path"]).read_text(encoding="utf-8"))
                aud["locator"] = pspec["locator"]
            elif eid.startswith("alchemy:symbol_plate:"):
                raw_syms = [s.strip() for s in eid.split(":", 2)[2].split(",") if s.strip()]
                res = render_alchemy_diagram(
                    sqlite_path,
                    diagram_type="symbol_plate",
                    out_dir=Path(td),
                    outline_text=True,
                    symbols=raw_syms,
                    use_param_hash_filename=True,
                )
                aud = json.loads(Path(res["audit_path"]).read_text(encoding="utf-8"))
            elif eid.startswith("alchemy:atalanta_emblem:"):
                from mcp_server.engines.render_alchemy_svg import parse_atalanta_emblem_token
                ata_num = parse_atalanta_emblem_token(eid)
                if ata_num is None:
                    raise ValueError(f"非法阿塔兰忒徽章 entity_id: {eid!r}（允许范围: alchemy:atalanta_emblem:01..50）")
                res = render_alchemy_diagram(
                    sqlite_path,
                    diagram_type="atalanta_fugue_emblem",
                    emblem_number=ata_num,
                    out_dir=Path(td),
                    outline_text=True,
                    theme="monochrome_etch" if color_mode == "monochrome_etch" else "wax_parchment",
                )
                aud = json.loads(Path(res["audit_path"]).read_text(encoding="utf-8"))
            else:
                dtype = eid.split(":", 1)[1]
                res = render_alchemy_diagram(sqlite_path, diagram_type=dtype, out_dir=Path(td), outline_text=True)
                aud = json.loads(Path(res["audit_path"]).read_text(encoding="utf-8"))
            aud["entity_id"] = eid
            return Path(res["svg_path"]).read_text(encoding="utf-8"), aud

    # 10. Greek & Graeco-Egyptian Magical Papyri (`pgm:*`, 12 standard plates + 216 Homeromanteion throws)
    if eid.startswith("pgm:"):
        _check_non_sigillum_flags(eid, ornament_crosses, edition_variant)
        from mcp_server.engines.render_pgm_svg import (
            DIAGRAM_ENTITY_MAP,
            parse_homeromanteion_entity_id,
            render_homeromanteion_svg,
            render_pgm_diagram,
        )

        hom_dice = parse_homeromanteion_entity_id(eid)
        if hom_dice is not None:
            with tempfile.TemporaryDirectory() as td:
                res = render_homeromanteion_svg(
                    sqlite_path,
                    dice=hom_dice,
                    out_dir=Path(td),
                    theme="monochrome_etch",
                    outline_text=True,
                )
                aud = json.loads(Path(res["audit_path"]).read_text(encoding="utf-8"))
                aud["entity_id"] = eid
                return Path(res["svg_path"]).read_text(encoding="utf-8"), aud

        rev_map = {v: k for k, v in DIAGRAM_ENTITY_MAP.items() if k != "custom_schema"}
        suffix = eid.split(":", 1)[1]
        if eid in rev_map:
            dtype = rev_map[eid]
            canon_eid = eid
        elif suffix in DIAGRAM_ENTITY_MAP and suffix != "custom_schema":
            dtype = suffix
            canon_eid = DIAGRAM_ENTITY_MAP[dtype]
        else:
            raise ValueError(f"未知的 PGM 制造导出 entity_id: {eid!r}（支持: {sorted(rev_map.keys())}）")
        with tempfile.TemporaryDirectory() as td:
            res = render_pgm_diagram(sqlite_path, diagram_type=dtype, out_dir=Path(td), outline_text=True)
            aud = json.loads(Path(res["audit_path"]).read_text(encoding="utf-8"))
            aud["entity_id"] = canon_eid
            return Path(res["svg_path"]).read_text(encoding="utf-8"), aud

    raise ValueError(
        f"不支持的制造导出 entity_id: {entity_id!r}（支持全 9 体系 100 个标准图版: solomon:*, enochian:*, picatrix:behenian:*, "
        f"agrippa:kamea:*, runic:*, kabbalah:*, geomancy:*, alchemy:*, pgm:*）"
    )


def _extract_raw_px_primitives(
    svg_text: str,
    strip_y_ge: float | None = None,
) -> tuple[list[dict[str, Any]], float, float]:
    """Parse an outlined SVG into raw pixel-space primitives, enforcing 0 <text>/<textPath>."""
    root = ET.fromstring(svg_text)

    def _local_tag(el: ET.Element) -> str:
        return el.tag.split("}")[-1]

    vb_parts = [float(v) for v in _NUM_RE.findall(root.attrib.get("viewBox", ""))]
    if len(vb_parts) == 4:
        svg_w, svg_h = vb_parts[2], vb_parts[3]
    else:
        svg_w = float(root.attrib.get("width", "800"))
        svg_h = float(root.attrib.get("height", "800"))

    raw_prims: list[dict[str, Any]] = []

    def walk(el: ET.Element, cur_mat: tuple[float, float, float, float, float, float], parent_role: str) -> None:
        tag = _local_tag(el)
        if tag in ("defs", "title", "desc", "metadata"):
            return
        if tag in ("text", "textPath"):
            raise RuntimeError(f"制造导出拦截：输入 SVG 残留非法 <{tag}> 元素")
        role = el.attrib.get("data-role", parent_role)
        if role in EXCLUDED_SEAL_ROLES:
            return
        mat = _mat_mul(cur_mat, _parse_transform(el.attrib.get("transform")))
        fill = el.attrib.get("fill", "none")
        stroke = el.attrib.get("stroke", "none")
        sw_px = float(el.attrib.get("stroke-width", "1.0") or "1.0")
        scale_f = math.hypot(mat[0], mat[1])
        note_val = el.attrib.get("data-label-note", "")

        if tag == "circle":
            cx_l, cy_l, r_l = float(el.attrib["cx"]), float(el.attrib["cy"]), float(el.attrib["r"])
            cx_s, cy_s = _mat_apply(mat, cx_l, cy_l)
            r_s = r_l * scale_f
            if strip_y_ge is not None and (cy_s - r_s) >= strip_y_ge:
                return
            raw_prims.append({
                "type": "circle",
                "role": role,
                "note": note_val,
                "cx": cx_s,
                "cy": cy_s,
                "r": r_s,
                "fill": fill,
                "stroke": stroke,
                "sw_px_eff": sw_px * scale_f,
                "bbox": (cx_s - r_s, cy_s - r_s, cx_s + r_s, cy_s + r_s),
            })
        elif tag == "line":
            p1 = _mat_apply(mat, float(el.attrib["x1"]), float(el.attrib["y1"]))
            p2 = _mat_apply(mat, float(el.attrib["x2"]), float(el.attrib["y2"]))
            if strip_y_ge is not None and min(p1[1], p2[1]) >= strip_y_ge:
                return
            raw_prims.append({
                "type": "line",
                "role": role,
                "note": note_val,
                "p1": p1,
                "p2": p2,
                "fill": "none",
                "stroke": stroke,
                "sw_px_eff": sw_px * scale_f,
                "bbox": (min(p1[0], p2[0]), min(p1[1], p2[1]), max(p1[0], p2[0]), max(p1[1], p2[1])),
            })
        elif tag in ("polygon", "polyline"):
            nums = [float(v) for v in _NUM_RE.findall(el.attrib.get("points", ""))]
            pts = [_mat_apply(mat, nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
            if len(pts) >= 2:
                ys = [p[1] for p in pts]
                if strip_y_ge is not None and min(ys) >= strip_y_ge:
                    return
                xs = [p[0] for p in pts]
                raw_prims.append({
                    "type": "polygon" if tag == "polygon" else "polyline",
                    "role": role,
                    "note": note_val,
                    "pts": pts,
                    "closed": tag == "polygon",
                    "fill": fill,
                    "stroke": stroke,
                    "sw_px_eff": sw_px * scale_f,
                    "bbox": (min(xs), min(ys), max(xs), max(ys)),
                })
        elif tag == "rect":
            w_attr, h_attr = el.attrib.get("width", "0"), el.attrib.get("height", "0")
            if w_attr == "100%" or h_attr == "100%":
                return
            rx, ry = float(el.attrib.get("x", "0")), float(el.attrib.get("y", "0"))
            rw, rh = float(w_attr), float(h_attr)
            # Skip full-canvas background rectangles lacking stroke
            if abs(rx) < 1e-3 and abs(ry) < 1e-3 and abs(rw - svg_w) < 1.0 and abs(rh - svg_h) < 1.0 and (not stroke or stroke == "none"):
                return
            corners = [(rx, ry), (rx + rw, ry), (rx + rw, ry + rh), (rx, ry + rh)]
            pts = [_mat_apply(mat, px, py) for px, py in corners]
            ys = [p[1] for p in pts]
            if strip_y_ge is not None and min(ys) >= strip_y_ge:
                return
            xs = [p[0] for p in pts]
            raw_prims.append({
                "type": "polygon",
                "role": role,
                "note": note_val,
                "pts": pts,
                "closed": True,
                "fill": fill,
                "stroke": stroke,
                "sw_px_eff": sw_px * scale_f,
                "bbox": (min(xs), min(ys), max(xs), max(ys)),
            })
        elif tag == "path":
            d_str = el.attrib.get("d", "")
            raw_segs = _parse_svg_path_segments(d_str)
            px_segs: list[tuple[str, tuple[float, ...]]] = []
            xs: list[float] = []
            ys: list[float] = []
            for seg_cmd, args in raw_segs:
                if seg_cmd in ("M", "L"):
                    pt = _mat_apply(mat, args[0], args[1])
                    px_segs.append((seg_cmd, pt))
                    xs.append(pt[0])
                    ys.append(pt[1])
                elif seg_cmd == "Q":
                    p1 = _mat_apply(mat, args[0], args[1])
                    p2 = _mat_apply(mat, args[2], args[3])
                    px_segs.append(("Q", (*p1, *p2)))
                    xs.extend((p1[0], p2[0]))
                    ys.extend((p1[1], p2[1]))
                elif seg_cmd == "C":
                    p1 = _mat_apply(mat, args[0], args[1])
                    p2 = _mat_apply(mat, args[2], args[3])
                    p3 = _mat_apply(mat, args[4], args[5])
                    px_segs.append(("C", (*p1, *p2, *p3)))
                    xs.extend((p1[0], p2[0], p3[0]))
                    ys.extend((p1[1], p2[1], p3[1]))
                elif seg_cmd == "Z":
                    px_segs.append(("Z", ()))
            if px_segs and xs and ys:
                if strip_y_ge is not None and min(ys) >= strip_y_ge:
                    return
                raw_prims.append({
                    "type": "path",
                    "role": role,
                    "note": note_val,
                    "segs": px_segs,
                    "fill": fill,
                    "stroke": stroke,
                    "sw_px_eff": sw_px * scale_f,
                    "bbox": (min(xs), min(ys), max(xs), max(ys)),
                })
        for child in el:
            walk(child, mat, role)

    walk(root, (1.0, 0.0, 0.0, 1.0, 0.0, 0.0), "")
    if not raw_prims:
        raise RuntimeError("SVG 未提取到任何有效矢量图元")
    return raw_prims, svg_w, svg_h


def _detect_outer_rim_circle(raw_prims: list[dict[str, Any]], svg_w: float, svg_h: float) -> dict[str, Any] | None:
    """Find a dominant outer enclosing rim circle (r >= 0.30 * min(W, H)) that encloses the artwork."""
    min_r = 0.30 * min(svg_w, svg_h)
    best: dict[str, Any] | None = None
    best_key: tuple[int, float] = (-1, 0.0)
    for prim in raw_prims:
        if prim["type"] != "circle" or prim["r"] < min_r:
            continue
        is_explicit = (prim["role"] in EXPLICIT_OUTER_CIRCLE_ROLES) or (prim["note"] == "outer_border_circle")
        prio = 1 if is_explicit else 0
        cand_key = (prio, prim["r"])
        if cand_key > best_key:
            best_key = cand_key
            best = prim
    if best is None:
        return None
    # Verify that remaining artwork stays within best circle (with 4% tolerance for outer stroke thickness)
    cx, cy, r_lim = best["cx"], best["cy"], best["r"] * 1.04
    for prim in raw_prims:
        if prim is best:
            continue
        x0, y0, x1, y1 = prim["bbox"]
        # Check bbox extreme corners against enclosing square of circle, or exact corner radial distance for polygon frames
        if x0 < cx - r_lim or x1 > cx + r_lim or y0 < cy - r_lim or y1 > cy + r_lim:
            return None
        if prim["type"] == "polygon":
            for px, py in prim["pts"]:
                if math.hypot(px - cx, py - cy) > r_lim:
                    return None
    return best


def extract_seal_board_geometry(
    sqlite_path: Path,
    entity_id: str,
    diameter_mm: float = 80.0,
    bail_hole_mm: float = 0.0,
    board_shape: str = "auto",
    corner_radius_mm: float = 3.0,
    mirror_x: bool = False,
    color_mode: str = "monochrome_etch",
    ornament_crosses: bool = True,
    edition_variant: str = "sloane_3188_text",
    chord_tol_mm: float = 0.05,
    forced_envelope: tuple[str, float, float, float] | None = None,
) -> dict[str, Any]:
    """Render & map any of the 9-tradition 100+ entities into physical mm space with unified board geometry."""
    diam = _validate_float(diameter_mm, "diameter_mm", 20.0, 300.0)
    bail = _validate_float(bail_hole_mm, "bail_hole_mm", 0.0, min(15.0, diam / 3.0))
    corner_r_req = _validate_float(corner_radius_mm, "corner_radius_mm", 0.0, 50.0)
    ctol = _validate_float(chord_tol_mm, "chord_tol_mm", 0.005, 1.0, inclusive_min=False)
    if not isinstance(board_shape, str) or board_shape not in VALID_BOARD_SHAPES:
        raise ValueError(f"非法 board_shape: {board_shape!r}（允许值: {list(VALID_BOARD_SHAPES)}）")

    svg_text, rep = _resolve_and_render_seal_svg(
        sqlite_path,
        entity_id,
        color_mode=color_mode,
        ornament_crosses=ornament_crosses,
        edition_variant=edition_variant,
    )
    raw_prims, svg_w, svg_h = _extract_raw_px_primitives(svg_text, strip_y_ge=rep.get("_strip_y_ge"))
    outer_circle_prim = _detect_outer_rim_circle(raw_prims, svg_w, svg_h)

    min_x = min(p["bbox"][0] for p in raw_prims)
    min_y = min(p["bbox"][1] for p in raw_prims)
    max_x = max(p["bbox"][2] for p in raw_prims)
    max_y = max(p["bbox"][3] for p in raw_prims)

    if forced_envelope is not None:
        resolved_shape, board_w_mm, board_h_mm, eff_corner_r = forced_envelope
    else:
        if board_shape == "auto":
            resolved_shape = "circle" if outer_circle_prim is not None else "rounded_rect"
        else:
            resolved_shape = board_shape

        if resolved_shape == "circle":
            board_w_mm = diam
            board_h_mm = diam
            eff_corner_r = 0.0
        else:
            art_w = max(1.0, max_x - min_x)
            art_h = max(1.0, max_y - min_y)
            pad_px = 0.06 * max(art_w, art_h)
            tot_w = art_w + 2.0 * pad_px
            tot_h = art_h + 2.0 * pad_px
            scale_tmp = diam / max(tot_w, tot_h)
            board_w_mm = tot_w * scale_tmp
            board_h_mm = tot_h * scale_tmp
            eff_corner_r = min(corner_r_req, 0.45 * min(board_w_mm, board_h_mm))

    # Determine pixel-to-mm origin & uniform scale factor
    use_native_outer_circle = (resolved_shape == "circle") and (outer_circle_prim is not None)
    if use_native_outer_circle:
        assert outer_circle_prim is not None
        origin_cx = outer_circle_prim["cx"]
        origin_cy = outer_circle_prim["cy"]
        mm_per_px = (board_w_mm / 2.0) / outer_circle_prim["r"]
    elif resolved_shape == "circle":
        origin_cx = 0.5 * (min_x + max_x)
        origin_cy = 0.5 * (min_y + max_y)
        r_art_px = max(1.0, 0.5 * math.hypot(max_x - min_x, max_y - min_y))
        mm_per_px = (0.90 * (board_w_mm / 2.0)) / r_art_px
    else:
        origin_cx = 0.5 * (min_x + max_x)
        origin_cy = 0.5 * (min_y + max_y)
        art_w = max(1.0, max_x - min_x)
        art_h = max(1.0, max_y - min_y)
        avail_w = max(4.0, board_w_mm * 0.88)
        avail_h = max(4.0, board_h_mm * 0.88)
        mm_per_px = min(avail_w / art_w, avail_h / art_h)

    def to_mm(sx: float, sy: float) -> tuple[float, float]:
        mx = (sx - origin_cx) * mm_per_px
        if mirror_x:
            mx = -mx
        my = -(sy - origin_cy) * mm_per_px
        return (mx, my)

    primitives: list[dict[str, Any]] = []
    if resolved_shape == "circle" and not use_native_outer_circle:
        primitives.append({
            "type": "circle",
            "layer": "CUT_OUTER",
            "role": "outer_rim",
            "is_outer_rim": True,
            "cx": 0.0,
            "cy": 0.0,
            "r": board_w_mm / 2.0,
            "fill": "none",
            "stroke": "#000000",
            "sw_mm": 0.25,
        })

    for rp in raw_prims:
        ptype = rp["type"]
        role = rp["role"]
        note_val = rp["note"]
        fill = rp["fill"]
        stroke = rp["stroke"]
        sw_mm = max(0.08, rp["sw_px_eff"] * mm_per_px)
        is_outer_rim = bool(use_native_outer_circle and (rp is outer_circle_prim))
        is_text_layer = (
            (role in TEXT_ROLES)
            or (note_val == "outer_ring_text")
            or (ptype == "path" and fill != "none" and stroke == "none" and not is_outer_rim)
        )
        layer = "CUT_OUTER" if is_outer_rim else ("ENGRAVE_TEXT" if is_text_layer else "ENGRAVE_LINES")

        if ptype == "circle":
            mx, my = to_mm(rp["cx"], rp["cy"])
            primitives.append({
                "type": "circle",
                "layer": layer,
                "role": role,
                "is_outer_rim": is_outer_rim,
                "cx": mx,
                "cy": my,
                "r": rp["r"] * mm_per_px,
                "fill": fill,
                "stroke": stroke,
                "sw_mm": sw_mm,
            })
        elif ptype == "line":
            primitives.append({
                "type": "line",
                "layer": layer,
                "role": role,
                "is_outer_rim": False,
                "p1": to_mm(*rp["p1"]),
                "p2": to_mm(*rp["p2"]),
                "fill": "none",
                "stroke": stroke,
                "sw_mm": sw_mm,
            })
        elif ptype in ("polygon", "polyline"):
            pts_mm = [to_mm(px, py) for px, py in rp["pts"]]
            if mirror_x and rp["closed"]:
                pts_mm = list(reversed(pts_mm))
            primitives.append({
                "type": ptype,
                "layer": layer,
                "role": role,
                "is_outer_rim": False,
                "pts": pts_mm,
                "closed": rp["closed"],
                "fill": fill,
                "stroke": stroke,
                "sw_mm": sw_mm,
            })
        elif ptype == "path":
            mm_segs: list[tuple[str, tuple[float, ...]]] = []
            for seg_cmd, args in rp["segs"]:
                if seg_cmd in ("M", "L"):
                    mm_segs.append((seg_cmd, to_mm(args[0], args[1])))
                elif seg_cmd == "Q":
                    p1 = to_mm(args[0], args[1])
                    p2 = to_mm(args[2], args[3])
                    mm_segs.append(("Q", (*p1, *p2)))
                elif seg_cmd == "C":
                    p1 = to_mm(args[0], args[1])
                    p2 = to_mm(args[2], args[3])
                    p3 = to_mm(args[4], args[5])
                    mm_segs.append(("C", (*p1, *p2, *p3)))
                elif seg_cmd == "Z":
                    mm_segs.append(("Z", ()))
            primitives.append({
                "type": "path",
                "layer": layer,
                "role": role,
                "is_outer_rim": False,
                "segs": mm_segs,
                "fill": fill,
                "stroke": stroke,
                "sw_mm": sw_mm,
            })

    if resolved_shape == "circle":
        lug = _compute_bail_lug_geometry(board_w_mm, bail)
    else:
        lug = _compute_rect_bail_lug_geometry(board_w_mm, board_h_mm, eff_corner_r, bail)

    bail_clearance = _check_bail_hole_text_clearance(primitives, lug) if lug is not None else None
    outer_poly_mm = sample_outer_board_polygon_mm(
        resolved_shape,
        board_w_mm,
        board_h_mm,
        eff_corner_r,
        lug=lug,
        chord_tol_mm=min(ctol, 0.04),
    )

    return {
        "report": rep,
        "board_shape_requested": board_shape,
        "board_shape_resolved": resolved_shape,
        "board_width_mm": round(board_w_mm, 6),
        "board_height_mm": round(board_h_mm, 6),
        "corner_radius_mm": round(eff_corner_r, 6),
        "mm_per_px": mm_per_px,
        "origin_px": (origin_cx, origin_cy),
        "lug": lug,
        "bail_clearance_mm": bail_clearance,
        "outer_contour_pts_mm": outer_poly_mm,
        "primitives": primitives,
    }


def _extract_svg_vector_primitives(
    svg_text: str,
    diameter_mm: float,
    mirror_x: bool = False,
) -> tuple[list[dict[str, Any]], float, tuple[float, float]]:
    """Legacy circular helper preserved for backward-compatible internal callers."""
    raw_prims, svg_w, svg_h = _extract_raw_px_primitives(svg_text)
    outer_c = _detect_outer_rim_circle(raw_prims, svg_w, svg_h)
    if outer_c is None:
        raise RuntimeError("SVG 缺少 data-role='outer_rim' 外圆基准，无法建立圆形 1:1 物理尺寸映射")
    origin_cx, origin_cy, outer_r = outer_c["cx"], outer_c["cy"], outer_c["r"]
    mm_per_px = (diameter_mm / 2.0) / outer_r

    def to_mm(sx: float, sy: float) -> tuple[float, float]:
        mx = (sx - origin_cx) * mm_per_px
        if mirror_x:
            mx = -mx
        my = -(sy - origin_cy) * mm_per_px
        return (mx, my)

    prims: list[dict[str, Any]] = []
    for rp in raw_prims:
        is_outer_rim = rp is outer_c
        is_text = (rp["role"] in TEXT_ROLES) or (rp["note"] == "outer_ring_text") or (rp["type"] == "path" and rp["fill"] != "none" and rp["stroke"] == "none" and not is_outer_rim)
        layer = "CUT_OUTER" if is_outer_rim else ("ENGRAVE_TEXT" if is_text else "ENGRAVE_LINES")
        sw_mm = max(0.08, rp["sw_px_eff"] * mm_per_px)
        if rp["type"] == "circle":
            mx, my = to_mm(rp["cx"], rp["cy"])
            prims.append({"type": "circle", "layer": layer, "role": rp["role"], "is_outer_rim": is_outer_rim, "cx": mx, "cy": my, "r": rp["r"] * mm_per_px, "fill": rp["fill"], "stroke": rp["stroke"], "sw_mm": sw_mm})
        elif rp["type"] == "line":
            prims.append({"type": "line", "layer": layer, "role": rp["role"], "p1": to_mm(*rp["p1"]), "p2": to_mm(*rp["p2"]), "fill": "none", "stroke": rp["stroke"], "sw_mm": sw_mm})
        elif rp["type"] in ("polygon", "polyline"):
            prims.append({"type": rp["type"], "layer": layer, "role": rp["role"], "pts": [to_mm(x, y) for x, y in rp["pts"]], "closed": rp["closed"], "fill": rp["fill"], "stroke": rp["stroke"], "sw_mm": sw_mm})
        elif rp["type"] == "path":
            segs = []
            for c_cmd, args in rp["segs"]:
                if c_cmd in ("M", "L"):
                    segs.append((c_cmd, to_mm(args[0], args[1])))
                elif c_cmd == "Q":
                    segs.append(("Q", (*to_mm(args[0], args[1]), *to_mm(args[2], args[3]))))
                elif c_cmd == "C":
                    segs.append(("C", (*to_mm(args[0], args[1]), *to_mm(args[2], args[3]), *to_mm(args[4], args[5]))))
                elif c_cmd == "Z":
                    segs.append(("Z", ()))
            prims.append({"type": "path", "layer": layer, "role": rp["role"], "segs": segs, "fill": rp["fill"], "stroke": rp["stroke"], "sw_mm": sw_mm})
    return prims, mm_per_px, (origin_cx, origin_cy)


def _check_bail_hole_text_clearance(primitives: list[dict[str, Any]], lug: dict[str, Any]) -> float:
    """Assert zero collision between external bail hole and ALL ENGRAVE_TEXT contour points."""
    bx, by, br = 0.0, lug["bail_y"], lug["bail_r"]
    min_clearance = float("inf")
    for prim in primitives:
        if prim["layer"] != "ENGRAVE_TEXT":
            continue
        pts: list[tuple[float, float]] = []
        if prim["type"] == "path":
            for _, args in prim["segs"]:
                for k in range(0, len(args) - 1, 2):
                    pts.append((args[k], args[k + 1]))
        elif prim["type"] in ("polygon", "polyline"):
            pts.extend(prim["pts"])
        for px, py in pts:
            clr = math.hypot(px - bx, py - by) - br
            if clr < min_clearance:
                min_clearance = clr
    if min_clearance <= 0.0:
        raise RuntimeError(f"挂孔碰撞拦截：挂孔与 ENGRAVE_TEXT 路径发生重叠 (min_clearance={min_clearance:.3f} mm)")
    return round(min_clearance, 4) if min_clearance != float("inf") else 999.0


# =============================================================================
# 2D DXF & 1:1 Print-Ready Vector PDF Writers
# =============================================================================

def _write_dxf(
    geom: dict[str, Any],
    dxf_path: Path,
    diameter_mm: float,
    bleed_mm: float,
    chord_tol_mm: float,
) -> dict[str, Any]:
    primitives = geom["primitives"]
    resolved_shape = geom["board_shape_resolved"]
    bw_mm = float(geom["board_width_mm"])
    bh_mm = float(geom["board_height_mm"])
    corner_r = float(geom["corner_radius_mm"])
    lug = geom["lug"]
    bail_clearance = geom["bail_clearance_mm"]

    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4  # millimeters
    doc.layers.add("CUT_OUTER", color=1)
    doc.layers.add("ENGRAVE_LINES", color=5)
    doc.layers.add("ENGRAVE_TEXT", color=7)
    doc.layers.add("REGISTRATION", color=3)
    msp = doc.modelspace()

    top_ext = lug["top_ext"] if lug else 0.0

    # Registration marks: center crosshair + 4 corner ticks accounting for top external lug
    half_x = bw_mm / 2.0 + bleed_mm + 4.0
    half_y_bot = bh_mm / 2.0 + bleed_mm + 4.0
    half_y_top = bh_mm / 2.0 + top_ext + bleed_mm + 4.0
    tick = 3.0
    msp.add_line((-4.0, 0.0), (4.0, 0.0), dxfattribs={"layer": "REGISTRATION"})
    msp.add_line((0.0, -4.0), (0.0, 4.0), dxfattribs={"layer": "REGISTRATION"})
    for sx in (-1.0, 1.0):
        for cy_m in (-half_y_bot, half_y_top):
            cx_m = sx * half_x
            msp.add_line((cx_m - tick, cy_m), (cx_m + tick, cy_m), dxfattribs={"layer": "REGISTRATION"})
            msp.add_line((cx_m, cy_m - tick), (cx_m, cy_m + tick), dxfattribs={"layer": "REGISTRATION"})

    bail_center = None
    if resolved_shape == "circle":
        if lug is not None:
            poly_pts = [
                (lug["t_main_l"][0], lug["t_main_l"][1], lug["bulge_main"]),
                (lug["t_main_r"][0], lug["t_main_r"][1], lug["bulge_fr"]),
                (lug["t_lug_r"][0], lug["t_lug_r"][1], lug["bulge_lug"]),
                (lug["t_lug_l"][0], lug["t_lug_l"][1], lug["bulge_fl"]),
            ]
            msp.add_lwpolyline(poly_pts, format="xyb", close=True, dxfattribs={"layer": "CUT_OUTER"})
            msp.add_circle((0.0, lug["bail_y"]), radius=lug["bail_r"], dxfattribs={"layer": "CUT_OUTER"})
            bail_center = [0.0, round(lug["bail_y"], 4)]
    else:
        rect_xyb = _build_rounded_rect_xyb(bw_mm, bh_mm, corner_r, lug=lug)
        msp.add_lwpolyline(rect_xyb, format="xyb", close=True, dxfattribs={"layer": "CUT_OUTER"})
        if lug is not None:
            msp.add_circle((0.0, lug["bail_y"]), radius=lug["bail_r"], dxfattribs={"layer": "CUT_OUTER"})
            bail_center = [0.0, round(lug["bail_y"], 4)]

    for prim in primitives:
        layer = prim["layer"]
        ptype = prim["type"]
        if prim.get("is_outer_rim") and (lug is not None or resolved_shape == "rounded_rect"):
            continue
        if ptype == "circle":
            msp.add_circle((prim["cx"], prim["cy"]), radius=prim["r"], dxfattribs={"layer": layer})
        elif ptype == "line":
            msp.add_line(prim["p1"], prim["p2"], dxfattribs={"layer": layer})
        elif ptype in ("polygon", "polyline"):
            msp.add_lwpolyline(prim["pts"], close=prim["closed"], dxfattribs={"layer": layer})
        elif ptype == "path":
            cur_pts: list[tuple[float, float]] = []
            cur_pos: tuple[float, float] = (0.0, 0.0)

            def flush_poly(closed: bool) -> None:
                nonlocal cur_pts
                if len(cur_pts) >= 2:
                    msp.add_lwpolyline(cur_pts, close=closed, dxfattribs={"layer": layer})
                cur_pts = []

            for seg_cmd, args in prim["segs"]:
                if seg_cmd == "M":
                    flush_poly(False)
                    cur_pos = (args[0], args[1])
                    cur_pts = [cur_pos]
                elif seg_cmd == "L":
                    nxt = (args[0], args[1])
                    cur_pts.append(nxt)
                    cur_pos = nxt
                elif seg_cmd == "Q":
                    p1, p2 = (args[0], args[1]), (args[2], args[3])
                    _flatten_quad(cur_pos, p1, p2, chord_tol_mm, cur_pts)
                    cur_pos = p2
                elif seg_cmd == "C":
                    p1, p2, p3 = (args[0], args[1]), (args[2], args[3]), (args[4], args[5])
                    _flatten_cubic(cur_pos, p1, p2, p3, chord_tol_mm, cur_pts)
                    cur_pos = p3
                elif seg_cmd == "Z":
                    flush_poly(True)
            flush_poly(False)

    dxf_path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(dxf_path)

    # Read-back verification
    vdoc = ezdxf.readfile(dxf_path)
    vmsp = vdoc.modelspace()
    text_cnt = sum(1 for e in vmsp if e.dxftype() in ("TEXT", "MTEXT"))
    layer_counts: dict[str, int] = {"CUT_OUTER": 0, "ENGRAVE_LINES": 0, "ENGRAVE_TEXT": 0, "REGISTRATION": 0}
    outer_diam = None
    meas_w_mm = None
    meas_h_mm = None
    cut_outer_closed_lwpoly = 0
    for e in vmsp:
        ly = e.dxf.layer
        layer_counts[ly] = layer_counts.get(ly, 0) + 1
        if ly == "CUT_OUTER":
            if e.dxftype() in ("CIRCLE", "ARC"):
                if abs(float(e.dxf.center.x)) < 1e-3 and abs(float(e.dxf.center.y)) < 1e-3:
                    d_val = float(e.dxf.radius) * 2.0
                    if outer_diam is None or d_val > outer_diam:
                        outer_diam = d_val
                        meas_w_mm = d_val
                        meas_h_mm = d_val
            elif e.dxftype() == "LWPOLYLINE" and bool(e.closed):
                cut_outer_closed_lwpoly += 1
                pts = list(e.get_points("xyb"))
                if len(pts) >= 2:
                    if resolved_shape == "circle":
                        d_val = math.hypot(float(pts[0][0]), float(pts[0][1])) * 2.0
                        if outer_diam is None or d_val > outer_diam:
                            outer_diam = d_val
                            meas_w_mm = d_val
                            meas_h_mm = d_val
                    else:
                        xs = [float(p[0]) for p in pts]
                        ys_bot = [float(p[1]) for p in pts]
                        meas_w_mm = max(xs) - min(xs)
                        # Main body height excluding top lug protrusion is 2 * |min_y|
                        meas_h_mm = abs(min(ys_bot)) * 2.0
                        outer_diam = max(meas_w_mm, meas_h_mm)
    if text_cnt != 0:
        raise RuntimeError(f"DXF 校验失败：检测到 {text_cnt} 个 TEXT/MTEXT 实体")
    if outer_diam is None or abs(outer_diam - diameter_mm) > 0.05:
        raise RuntimeError(f"DXF 主尺寸误差超限: expected={diameter_mm}, got={outer_diam}")
    return {
        "dxf_version": vdoc.dxfversion,
        "insunits": int(vdoc.header["$INSUNITS"]),
        "board_shape": resolved_shape,
        "text_entity_count": text_cnt,
        "outer_diameter_mm": round(outer_diam, 6),
        "outer_dimensions_mm": [round(meas_w_mm or bw_mm, 4), round(meas_h_mm or bh_mm, 4)],
        "corner_radius_mm": round(corner_r, 4),
        "diameter_error_mm": round(abs(outer_diam - diameter_mm), 6),
        "bail_hole_center_mm": bail_center,
        "bail_hole_text_clearance_mm": bail_clearance,
        "lug_top_extension_mm": round(top_ext, 4),
        "lug_neck_width_mm": lug["neck_width_mm"] if lug else None,
        "lug_c1_angle_error_deg": lug["max_c1_angle_error_deg"] if lug else None,
        "cut_outer_closed_lwpolyline_count": cut_outer_closed_lwpoly,
        "layer_entity_counts": layer_counts,
        "sha256": hashlib.sha256(dxf_path.read_bytes()).hexdigest(),
    }


def _pdf_append_arc(
    p: Any,
    cx_pt: float,
    cy_pt: float,
    r_pt: float,
    start_rad: float,
    sweep_rad: float,
    move_start: bool = False,
) -> None:
    """Append an exact circular arc (approximated by <=45-deg cubic Bezier segments) to a ReportLab path."""
    n_seg = max(1, int(math.ceil(abs(sweep_rad) / (math.pi / 4.0))))
    dt = sweep_rad / n_seg
    alpha = (4.0 / 3.0) * math.tan(dt / 4.0)
    t0 = start_rad
    x0 = cx_pt + r_pt * math.cos(t0)
    y0 = cy_pt + r_pt * math.sin(t0)
    if move_start:
        p.moveTo(x0, y0)
    for _ in range(n_seg):
        t1 = t0 + dt
        x1 = cx_pt + r_pt * math.cos(t1)
        y1 = cy_pt + r_pt * math.sin(t1)
        c1x = x0 - alpha * r_pt * math.sin(t0)
        c1y = y0 + alpha * r_pt * math.cos(t0)
        c2x = x1 + alpha * r_pt * math.sin(t1)
        c2y = y1 - alpha * r_pt * math.cos(t1)
        p.curveTo(c1x, c1y, c2x, c2y, x1, y1)
        t0, x0, y0 = t1, x1, y1


def _pdf_append_xyb_closed(p: Any, xyb: list[tuple[float, float, float]], ox_pt: float = 0.0, oy_pt: float = 0.0) -> None:
    """Append a closed (x_mm, y_mm, bulge) contour as exact ReportLab lines and Bezier arcs."""
    m = len(xyb)
    if m == 0:
        return
    p.moveTo(ox_pt + xyb[0][0] * MM_TO_PT, oy_pt + xyb[0][1] * MM_TO_PT)
    for i in range(m):
        x0, y0, bulge = xyb[i]
        x1, y1, _ = xyb[(i + 1) % m]
        if abs(bulge) < 1e-9:
            p.lineTo(ox_pt + x1 * MM_TO_PT, oy_pt + y1 * MM_TO_PT)
        else:
            sweep = 4.0 * math.atan(bulge)
            chord = math.hypot(x1 - x0, y1 - y0)
            r = abs(chord / (2.0 * math.sin(abs(sweep) / 2.0)))
            mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
            dx, dy = (x1 - x0) / max(chord, 1e-12), (y1 - y0) / max(chord, 1e-12)
            h_dist = r * math.cos(sweep / 2.0)
            sgn = 1.0 if bulge > 0 else -1.0
            cx = mx + sgn * (-dy) * h_dist
            cy = my + sgn * dx * h_dist
            a0 = math.atan2(y0 - cy, x0 - cx)
            _pdf_append_arc(p, ox_pt + cx * MM_TO_PT, oy_pt + cy * MM_TO_PT, r * MM_TO_PT, a0, sweep, move_start=False)
    p.close()


def _safe_hex_color(col_str: str, fallback: str = "#000000", monochrome_etch: bool = False) -> HexColor:
    if col_str and col_str.startswith("#") and len(col_str) in (4, 7):
        if monochrome_etch:
            hx = col_str[1:]
            if len(hx) == 3:
                hx = "".join(c * 2 for c in hx)
            r_v, g_v, b_v = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
            lum = (0.299 * r_v + 0.587 * g_v + 0.114 * b_v) / 255.0
            return HexColor("#FFFFFF" if lum > 0.82 else "#000000")
        return HexColor(col_str)
    return HexColor(fallback)


def _draw_pdf_page(
    c: rl_canvas.Canvas,
    page_w_mm: float,
    page_h_mm: float,
    geom: dict[str, Any],
    bleed_mm: float,
    color_mode: str,
    footer_lines: list[str],
) -> None:
    primitives = geom["primitives"]
    resolved_shape = geom["board_shape_resolved"]
    bw_mm = float(geom["board_width_mm"])
    bh_mm = float(geom["board_height_mm"])
    corner_r = float(geom["corner_radius_mm"])
    lug = geom["lug"]
    is_mono = color_mode == "monochrome_etch"

    top_ext = lug["top_ext"] if lug else 0.0
    cx_pt = (page_w_mm / 2.0) * MM_TO_PT
    cy_pt = (page_h_mm / 2.0 + 6.0 - top_ext / 2.0) * MM_TO_PT
    bleed_x_pt = (bw_mm / 2.0 + bleed_mm) * MM_TO_PT
    bleed_bot_pt = (bh_mm / 2.0 + bleed_mm) * MM_TO_PT
    top_bleed_pt = (bh_mm / 2.0 + top_ext + bleed_mm) * MM_TO_PT

    # Bleed dashed contour
    if bleed_mm > 0.0:
        c.saveState()
        c.setStrokeColor(HexColor("#C0392B") if color_mode == "ritual_color" else HexColor("#777777"))
        c.setLineWidth(0.5)
        c.setDash(3, 2)
        if resolved_shape == "circle":
            if lug is None:
                c.circle(cx_pt, cy_pt, bleed_x_pt, stroke=1, fill=0)
            else:
                rb_m = lug["r_main"] + bleed_mm
                rb_l = lug["lug_outer_r"] + bleed_mm
                by_mm = lug["bail_y"]
                y_b = (rb_m * rb_m - rb_l * rb_l + by_mm * by_mm) / (2.0 * by_mm)
                x_b = math.sqrt(max(0.0, rb_m * rb_m - y_b * y_b))
                a_ml = math.atan2(y_b, -x_b)
                a_mr = math.atan2(y_b, x_b)
                sw_m = (a_mr - a_ml) % (2.0 * math.pi)
                a_lr = math.atan2(y_b - by_mm, x_b)
                a_ll = math.atan2(y_b - by_mm, -x_b)
                sw_l = (a_ll - a_lr) % (2.0 * math.pi)
                pb = c.beginPath()
                _pdf_append_arc(pb, cx_pt, cy_pt, rb_m * MM_TO_PT, a_ml, sw_m, move_start=True)
                _pdf_append_arc(pb, cx_pt, cy_pt + by_mm * MM_TO_PT, rb_l * MM_TO_PT, a_lr, sw_l, move_start=False)
                pb.close()
                c.drawPath(pb, stroke=1, fill=0)
        else:
            pb = c.beginPath()
            bleed_xyb = _build_rounded_rect_xyb(bw_mm + 2.0 * bleed_mm, bh_mm + 2.0 * bleed_mm + top_ext, corner_r + bleed_mm, lug=None)
            _pdf_append_xyb_closed(pb, bleed_xyb, cx_pt, cy_pt + (top_ext * 0.5) * MM_TO_PT)
            c.drawPath(pb, stroke=1, fill=0)
        c.restoreState()

    # 4 corner crop marks + 4-way external axis alignment ticks
    box_half_x = bleed_x_pt + 2.0 * MM_TO_PT
    box_half_bot = bleed_bot_pt + 2.0 * MM_TO_PT
    box_half_top = top_bleed_pt + 2.0 * MM_TO_PT
    mark_len_pt = 5.0 * MM_TO_PT
    axis_gap_pt = 1.5 * MM_TO_PT
    c.saveState()
    c.setStrokeColor(HexColor("#444444"))
    c.setLineWidth(0.45)
    for sx in (-1.0, 1.0):
        for sy, by_off in ((-1.0, -box_half_bot), (1.0, box_half_top)):
            bx, by = cx_pt + sx * box_half_x, cy_pt + by_off
            c.line(bx, by, bx + sx * mark_len_pt, by)
            c.line(bx, by, bx, by + sy * mark_len_pt)
    c.setStrokeColor(HexColor("#222222"))
    c.setLineWidth(0.55)
    c.line(cx_pt + box_half_x + axis_gap_pt, cy_pt, cx_pt + box_half_x + axis_gap_pt + mark_len_pt, cy_pt)
    c.line(cx_pt - box_half_x - axis_gap_pt - mark_len_pt, cy_pt, cx_pt - box_half_x - axis_gap_pt, cy_pt)
    c.line(cx_pt, cy_pt - box_half_bot - axis_gap_pt - mark_len_pt, cx_pt, cy_pt - box_half_bot - axis_gap_pt)
    c.line(cx_pt, cy_pt + box_half_top + axis_gap_pt, cx_pt, cy_pt + box_half_top + axis_gap_pt + mark_len_pt)
    c.restoreState()

    # Exact 1:1 pure vector artwork
    c.saveState()
    c.translate(cx_pt, cy_pt)
    outer_rim_stroke_col = "#000000"
    outer_rim_sw_pt = 0.8
    for prim in primitives:
        ptype = prim["type"]
        fill_str = prim["fill"]
        stroke_str = prim["stroke"]
        if prim.get("is_outer_rim"):
            outer_rim_stroke_col = stroke_str if (stroke_str and stroke_str != "none") else "#000000"
            outer_rim_sw_pt = max(0.25, prim["sw_mm"] * MM_TO_PT)
            if lug is not None or resolved_shape == "rounded_rect":
                if fill_str and fill_str != "none":
                    c.setFillColor(_safe_hex_color(fill_str, "#FFFFFF", monochrome_etch=is_mono))
                    c.circle(prim["cx"] * MM_TO_PT, prim["cy"] * MM_TO_PT, prim["r"] * MM_TO_PT, stroke=0, fill=1)
                continue
        do_fill = 1 if (fill_str and fill_str != "none") else 0
        do_stroke = 1 if (stroke_str and stroke_str != "none") else 0
        if not do_fill and not do_stroke:
            continue
        if do_fill:
            c.setFillColor(_safe_hex_color(fill_str, "#000000", monochrome_etch=is_mono))
        if do_stroke:
            c.setStrokeColor(_safe_hex_color(stroke_str, "#000000", monochrome_etch=is_mono))
            c.setLineWidth(max(0.25, prim["sw_mm"] * MM_TO_PT))
            c.setLineCap(1)
            c.setLineJoin(1)

        if ptype == "circle":
            c.circle(prim["cx"] * MM_TO_PT, prim["cy"] * MM_TO_PT, prim["r"] * MM_TO_PT, stroke=do_stroke, fill=do_fill)
        elif ptype == "line":
            p1, p2 = prim["p1"], prim["p2"]
            c.line(p1[0] * MM_TO_PT, p1[1] * MM_TO_PT, p2[0] * MM_TO_PT, p2[1] * MM_TO_PT)
        elif ptype in ("polygon", "polyline"):
            p = c.beginPath()
            pts = prim["pts"]
            p.moveTo(pts[0][0] * MM_TO_PT, pts[0][1] * MM_TO_PT)
            for px, py in pts[1:]:
                p.lineTo(px * MM_TO_PT, py * MM_TO_PT)
            if prim["closed"]:
                p.close()
            c.drawPath(p, stroke=do_stroke, fill=do_fill)
        elif ptype == "path":
            p = c.beginPath()
            cur = (0.0, 0.0)
            for seg_cmd, args in prim["segs"]:
                if seg_cmd == "M":
                    cur = (args[0], args[1])
                    p.moveTo(cur[0] * MM_TO_PT, cur[1] * MM_TO_PT)
                elif seg_cmd == "L":
                    cur = (args[0], args[1])
                    p.lineTo(cur[0] * MM_TO_PT, cur[1] * MM_TO_PT)
                elif seg_cmd == "Q":
                    q1, p2 = (args[0], args[1]), (args[2], args[3])
                    c1 = (cur[0] + (2.0 / 3.0) * (q1[0] - cur[0]), cur[1] + (2.0 / 3.0) * (q1[1] - cur[1]))
                    c2 = (p2[0] + (2.0 / 3.0) * (q1[0] - p2[0]), p2[1] + (2.0 / 3.0) * (q1[1] - p2[1]))
                    p.curveTo(
                        c1[0] * MM_TO_PT, c1[1] * MM_TO_PT,
                        c2[0] * MM_TO_PT, c2[1] * MM_TO_PT,
                        p2[0] * MM_TO_PT, p2[1] * MM_TO_PT,
                    )
                    cur = p2
                elif seg_cmd == "C":
                    p.curveTo(
                        args[0] * MM_TO_PT, args[1] * MM_TO_PT,
                        args[2] * MM_TO_PT, args[3] * MM_TO_PT,
                        args[4] * MM_TO_PT, args[5] * MM_TO_PT,
                    )
                    cur = (args[4], args[5])
                elif seg_cmd == "Z":
                    p.close()
            c.drawPath(p, stroke=do_stroke, fill=do_fill)

    # Outer Cut Contour for rounded_rect or circle+lug
    if resolved_shape == "rounded_rect":
        c.setStrokeColor(_safe_hex_color(outer_rim_stroke_col, "#000000", monochrome_etch=is_mono))
        c.setLineWidth(outer_rim_sw_pt)
        pr = c.beginPath()
        _pdf_append_xyb_closed(pr, _build_rounded_rect_xyb(bw_mm, bh_mm, corner_r, lug=lug))
        c.drawPath(pr, stroke=1, fill=0)
        if lug is not None:
            c.setStrokeColor(HexColor("#C0392B") if color_mode == "ritual_color" else HexColor("#000000"))
            c.setLineWidth(0.65)
            c.circle(0.0, lug["bail_y"] * MM_TO_PT, lug["bail_r"] * MM_TO_PT, stroke=1, fill=0)
    elif lug is not None:
        c.setStrokeColor(_safe_hex_color(outer_rim_stroke_col, "#000000", monochrome_etch=is_mono))
        c.setLineWidth(outer_rim_sw_pt)
        pl = c.beginPath()
        _pdf_append_arc(pl, 0.0, 0.0, lug["r_main"] * MM_TO_PT, lug["ang_ml"], lug["sweep_main"], move_start=True)
        _pdf_append_arc(pl, lug["fx"] * MM_TO_PT, lug["fy"] * MM_TO_PT, lug["fillet_r"] * MM_TO_PT, lug["a_fr_m"], lug["sweep_fr"], move_start=False)
        _pdf_append_arc(pl, 0.0, lug["bail_y"] * MM_TO_PT, lug["lug_outer_r"] * MM_TO_PT, lug["ang_lr"], lug["sweep_lug"], move_start=False)
        _pdf_append_arc(pl, -lug["fx"] * MM_TO_PT, lug["fy"] * MM_TO_PT, lug["fillet_r"] * MM_TO_PT, lug["a_fl_l"], lug["sweep_fl"], move_start=False)
        pl.close()
        c.drawPath(pl, stroke=1, fill=0)
        c.setStrokeColor(HexColor("#C0392B") if color_mode == "ritual_color" else HexColor("#000000"))
        c.setLineWidth(0.65)
        c.circle(0.0, lug["bail_y"] * MM_TO_PT, lug["bail_r"] * MM_TO_PT, stroke=1, fill=0)
    c.restoreState()

    # Exact 50.0 mm physical calibration ruler at bottom-left
    rx0, ry0 = 14.0 * MM_TO_PT, 22.0 * MM_TO_PT
    c.saveState()
    c.setStrokeColor(HexColor("#111111"))
    c.setFillColor(HexColor("#111111"))
    c.setLineWidth(0.7)
    c.line(rx0, ry0, rx0 + 50.0 * MM_TO_PT, ry0)
    c.setFont("Helvetica", 6.5)
    for mm_tick in (0, 10, 25, 50):
        tx = rx0 + mm_tick * MM_TO_PT
        th = 3.2 * MM_TO_PT if mm_tick in (0, 50) else 2.0 * MM_TO_PT
        c.line(tx, ry0, tx, ry0 + th)
        c.drawCentredString(tx, ry0 - 2.8 * MM_TO_PT, f"{mm_tick}mm")
    c.drawString(rx0 + 54.0 * MM_TO_PT, ry0 - 1.2 * MM_TO_PT, "1:1 SCALE CHECK = 50.0 mm (Print at 100% / Actual Size)")

    c.setFont("Helvetica", 7.0)
    c.setFillColor(HexColor("#333333"))
    fy = 13.0 * MM_TO_PT
    for line in footer_lines:
        c.drawString(14.0 * MM_TO_PT, fy, line)
        fy -= 3.4 * MM_TO_PT
    c.restoreState()


def export_fabrication_bundle(
    sqlite_path: Path,
    entity_id: str,
    diameter_mm: float = 80.0,
    bleed_mm: float = 3.0,
    bail_hole_mm: float = 0.0,
    duplex_back_entity_id: str | None = None,
    mirror_back: bool = True,
    color_mode: str = "monochrome_etch",
    page_size: str = "A4",
    chord_tol_mm: float = 0.05,
    out_dir: Path = DEFAULT_OUT_DIR,
    ornament_crosses: bool = True,
    edition_variant: str = "sloane_3188_text",
    board_shape: str = "auto",
    corner_radius_mm: float = 3.0,
) -> dict[str, Any]:
    diam = _validate_float(diameter_mm, "diameter_mm", 20.0, 300.0)
    bleed = _validate_float(bleed_mm, "bleed_mm", 0.0, 15.0)
    bail = _validate_float(bail_hole_mm, "bail_hole_mm", 0.0, min(15.0, diam / 3.0))
    ctol = _validate_float(chord_tol_mm, "chord_tol_mm", 0.005, 1.0, inclusive_min=False)
    corner_r_req = _validate_float(corner_radius_mm, "corner_radius_mm", 0.0, 50.0)
    if not isinstance(board_shape, str) or board_shape not in VALID_BOARD_SHAPES:
        raise ValueError(f"非法 board_shape: {board_shape!r}（允许值: {list(VALID_BOARD_SHAPES)}）")
    if color_mode not in ("monochrome_etch", "ritual_color"):
        raise ValueError(f"非法 color_mode: {color_mode!r}")
    if page_size not in ("A4", "LETTER", "AUTO"):
        raise ValueError(f"非法 page_size: {page_size!r}")
    if not isinstance(mirror_back, bool):
        raise ValueError("mirror_back 必须为布尔值")
    if not isinstance(ornament_crosses, bool):
        raise ValueError("ornament_crosses 必须为布尔值")
    if edition_variant not in ("sloane_3188_text", "sloane_3188_fol30r"):
        raise ValueError(f"非法 edition_variant: {edition_variant!r}")

    front_geom = extract_seal_board_geometry(
        sqlite_path=sqlite_path,
        entity_id=entity_id,
        diameter_mm=diam,
        bail_hole_mm=bail,
        board_shape=board_shape,
        corner_radius_mm=corner_r_req,
        mirror_x=False,
        color_mode=color_mode,
        ornament_crosses=ornament_crosses,
        edition_variant=edition_variant,
        chord_tol_mm=ctol,
    )
    front_rep = front_geom["report"]
    resolved_shape = front_geom["board_shape_resolved"]
    bw_mm = float(front_geom["board_width_mm"])
    bh_mm = float(front_geom["board_height_mm"])
    eff_corner_r = float(front_geom["corner_radius_mm"])

    back_geom = None
    back_rep = None
    if duplex_back_entity_id:
        back_geom = extract_seal_board_geometry(
            sqlite_path=sqlite_path,
            entity_id=duplex_back_entity_id,
            diameter_mm=diam,
            bail_hole_mm=bail,
            board_shape=resolved_shape,
            corner_radius_mm=eff_corner_r,
            mirror_x=mirror_back,
            color_mode=color_mode,
            ornament_crosses=ornament_crosses,
            edition_variant=edition_variant,
            chord_tol_mm=ctol,
            forced_envelope=(resolved_shape, bw_mm, bh_mm, eff_corner_r),
        )
        back_rep = back_geom["report"]

    slug = re.sub(r"[^a-zA-Z0-9_]+", "_", front_rep["entity_id"].replace(":", "_")).strip("_")
    diam_str = f"{int(diam)}" if abs(diam - round(diam)) < 1e-6 else f"{diam:.1f}"
    shape_tag = "" if board_shape == "auto" else f"_{resolved_shape}"
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dxf_path = out_dir / f"{slug}_{diam_str}mm{shape_tag}.dxf"
    pdf_path = out_dir / f"{slug}_{diam_str}mm{shape_tag}.pdf"
    audit_path = out_dir / f"{slug}_{diam_str}mm{shape_tag}.fab.audit.json"

    front_dxf_audit = _write_dxf(front_geom, dxf_path, diam, bleed, ctol)
    back_dxf_path = None
    back_dxf_audit = None
    if back_geom is not None:
        back_dxf_path = out_dir / f"{slug}_{diam_str}mm{shape_tag}_back.dxf"
        back_dxf_audit = _write_dxf(back_geom, back_dxf_path, diam, bleed, ctol)

    lug = front_geom["lug"]
    top_ext = lug["top_ext"] if lug else 0.0
    min_needed_w = bw_mm + 2.0 * bleed + 56.0
    min_needed_h = bh_mm + top_ext + 2.0 * bleed + 76.0
    if page_size == "AUTO":
        pw_mm = max(140.0, min_needed_w)
        ph_mm = max(140.0, min_needed_h)
    else:
        pw_mm, ph_mm = PAGE_SIZES_MM[page_size]
        if min_needed_w > pw_mm or min_needed_h > ph_mm:
            pw_mm = max(pw_mm, min_needed_w)
            ph_mm = max(ph_mm, min_needed_h)

    dim_desc = f"Diameter: {diam:.2f} mm" if resolved_shape == "circle" else f"Size: {bw_mm:.2f}x{bh_mm:.2f} mm (R{eff_corner_r:.1f})"
    c = rl_canvas.Canvas(str(pdf_path), pagesize=(pw_mm * MM_TO_PT, ph_mm * MM_TO_PT), pageCompression=0)
    c.setTitle(f"Hermetic Canon Fabrication 1:1 - {front_rep['entity_id']} ({diam_str} mm)")
    c.setAuthor("Hermetic Canon DB v6.0.0")
    front_footer = [
        f"FRONT | Entity: {front_rep['entity_id']} | Witness: {front_rep.get('witness_id', '')} | {dim_desc} | Bleed: {bleed:.2f} mm | Mode: {color_mode}",
        f"Locator: {str(front_rep.get('locator', ''))[:105]} | FontManifest: {str(front_rep.get('font_manifest_sha256', ''))[:16]} | v6.0.0",
    ]
    _draw_pdf_page(c, pw_mm, ph_mm, front_geom, bleed, color_mode, front_footer)
    c.showPage()
    pdf_pages = 1

    if back_geom is not None and back_rep is not None:
        mirror_tag = "MIRRORED" if mirror_back else "UNMIRRORED"
        back_footer = [
            f"DUPLEX BACK ({mirror_tag}) | Entity: {back_rep['entity_id']} | Witness: {back_rep.get('witness_id', '')} | {dim_desc} | Bleed: {bleed:.2f} mm",
            f"Locator: {str(back_rep.get('locator', ''))[:105]} | FontManifest: {str(back_rep.get('font_manifest_sha256', ''))[:16]} | v6.0.0",
        ]
        _draw_pdf_page(c, pw_mm, ph_mm, back_geom, bleed, color_mode, back_footer)
        c.showPage()
        pdf_pages = 2
    c.save()

    pdf_bytes = pdf_path.read_bytes()
    has_raster_xobj = b"/Subtype /Image" in pdf_bytes
    if has_raster_xobj:
        raise RuntimeError("PDF 校验失败：检测到非法位图 Image XObject，违反纯矢量红线")
    mb_match = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([0-9.]+)\s+([0-9.]+)\s*\]", pdf_bytes)
    if not mb_match:
        raise RuntimeError("PDF 校验失败：未解析到 MediaBox 尺寸")
    mb_w_mm = float(mb_match.group(1)) / MM_TO_PT
    mb_h_mm = float(mb_match.group(2)) / MM_TO_PT
    if abs(mb_w_mm - pw_mm) > 0.2 or abs(mb_h_mm - ph_mm) > 0.2:
        raise RuntimeError(f"PDF MediaBox 物理尺寸误差超限: expected=({pw_mm:.2f}, {ph_mm:.2f})mm, got=({mb_w_mm:.2f}, {mb_h_mm:.2f})mm")

    engrave_line_widths = [p["sw_mm"] for p in front_geom["primitives"] if p["layer"] == "ENGRAVE_LINES"]
    audit = {
        "version": "6.0.0",
        "entity_id": front_rep["entity_id"],
        "witness_id": front_rep.get("witness_id"),
        "locator": front_rep.get("locator"),
        "board_shape_requested": board_shape,
        "board_shape_resolved": resolved_shape,
        "board_dimensions_mm": [round(bw_mm, 4), round(bh_mm, 4)],
        "corner_radius_mm": round(eff_corner_r, 4),
        "duplex_back_entity_id": back_rep["entity_id"] if back_rep else None,
        "mirror_back": mirror_back if back_rep else None,
        "parameters": {
            "diameter_mm": diam,
            "board_shape": board_shape,
            "corner_radius_mm": corner_r_req,
            "bleed_mm": bleed,
            "bail_hole_mm": bail,
            "color_mode": color_mode,
            "page_size_requested": page_size,
            "page_size_actual_mm": [round(pw_mm, 2), round(ph_mm, 2)],
            "chord_tol_mm": ctol,
        },
        "font_manifest_sha256": front_rep.get("font_manifest_sha256"),
        "engrave_line_width_mm_range": [round(min(engrave_line_widths), 4), round(max(engrave_line_widths), 4)] if engrave_line_widths else None,
        "dxf_front": {"path": str(dxf_path), **front_dxf_audit},
        "dxf_back": ({"path": str(back_dxf_path), **back_dxf_audit} if back_dxf_path and back_dxf_audit else None),
        "pdf": {
            "path": str(pdf_path),
            "pages": pdf_pages,
            "pure_vector_verified": not has_raster_xobj,
            "mediabox_mm_verified": [round(mb_w_mm, 2), round(mb_h_mm, 2)],
            "external_axis_alignment_ticks": 4,
            "size_bytes": len(pdf_bytes),
            "sha256": hashlib.sha256(pdf_bytes).hexdigest(),
        },
    }
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return {
        "dxf_path": str(dxf_path),
        "dxf_back_path": str(back_dxf_path) if back_dxf_path else None,
        "pdf_path": str(pdf_path),
        "audit_path": str(audit_path),
        "audit": audit,
    }


# =============================================================================
# Single-Stroke Ritual Order-Preserving Fabrication (DXF + G-code + HPGL)
# =============================================================================

VALID_SINGLE_STROKE_PROFILES = {"plotter_pen", "laser_single_line", "cnc_vcarve"}
VALID_BACK_ORIENTATIONS = {"flip_direct_engrave", "mirror_through_substrate"}
_GCODE_COORD_RE = re.compile(r"([XYZFS])([-+]?(?:\d+\.?\d*|\.\d+))")


def _ir_point_to_mm(
    x: float,
    y: float,
    canvas_w: float,
    canvas_h: float,
    mm_per_px: float,
    mirror_x: bool,
) -> tuple[float, float]:
    mx = (float(x) - canvas_w * 0.5) * mm_per_px
    my = (canvas_h * 0.5 - float(y)) * mm_per_px
    if mirror_x:
        mx = -mx
    return (mx, my)


def _flatten_ir_stroke_mm(
    d: str,
    canvas_w: float,
    canvas_h: float,
    mm_per_px: float,
    chord_tol_mm: float,
    mirror_x: bool,
) -> list[tuple[float, float]]:
    from mcp_server.engines.ritual_stroke_ir import parse_affine_safe_path

    cmds = parse_affine_safe_path(d)
    pts: list[tuple[float, float]] = []
    cur = (0.0, 0.0)
    start = (0.0, 0.0)
    for cmd, args in cmds:
        if cmd == "M":
            pt = _ir_point_to_mm(args[0], args[1], canvas_w, canvas_h, mm_per_px, mirror_x)
            pts.append(pt)
            cur = pt
            start = pt
        elif cmd == "L":
            pt = _ir_point_to_mm(args[0], args[1], canvas_w, canvas_h, mm_per_px, mirror_x)
            pts.append(pt)
            cur = pt
        elif cmd == "Q":
            p1 = _ir_point_to_mm(args[0], args[1], canvas_w, canvas_h, mm_per_px, mirror_x)
            p2 = _ir_point_to_mm(args[2], args[3], canvas_w, canvas_h, mm_per_px, mirror_x)
            _flatten_quad(cur, p1, p2, chord_tol_mm, pts)
            cur = p2
        elif cmd == "C":
            p1 = _ir_point_to_mm(args[0], args[1], canvas_w, canvas_h, mm_per_px, mirror_x)
            p2 = _ir_point_to_mm(args[2], args[3], canvas_w, canvas_h, mm_per_px, mirror_x)
            p3 = _ir_point_to_mm(args[4], args[5], canvas_w, canvas_h, mm_per_px, mirror_x)
            _flatten_cubic(cur, p1, p2, p3, chord_tol_mm, pts)
            cur = p3
        elif cmd == "Z":
            if math.hypot(cur[0] - start[0], cur[1] - start[1]) > 1e-6:
                pts.append(start)
            cur = start
    return pts


def verify_gcode_against_ir(
    gcode_path: Path,
    stroke_program: dict[str, Any],
    target_width_mm: float = 80.0,
    machine_profile: str = "plotter_pen",
    chord_tol_mm: float = 0.05,
    back_orientation: str = "flip_direct_engrave",
) -> dict[str, Any]:
    """Reverse-parse a generated G-code file and verify strict pen-up/laser-off travel and exact 1..N IR stroke order."""
    from mcp_server.engines.ritual_stroke_ir import iter_all_strokes, validate_stroke_program

    validate_stroke_program(stroke_program)
    if machine_profile not in VALID_SINGLE_STROKE_PROFILES:
        raise ValueError(f"Unsupported machine_profile: {machine_profile!r}")
    if back_orientation not in VALID_BACK_ORIENTATIONS:
        raise ValueError(f"Unsupported back_orientation: {back_orientation!r}")

    canvas_w = float(stroke_program["canvas"]["width"])
    canvas_h = float(stroke_program["canvas"]["height"])
    mm_per_px = float(target_width_mm) / canvas_w
    mirror_x = back_orientation == "mirror_through_substrate"
    ir_items = iter_all_strokes(stroke_program)

    cur_x, cur_y = 0.0, 0.0
    cur_z = 5.0
    laser_on = False
    active_stroke: list[tuple[float, float]] | None = None
    parsed_strokes: list[list[tuple[float, float]]] = []
    rapid_count = 0

    for raw_line in gcode_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.split(";", 1)[0].strip()
        if not line:
            continue
        toks = line.split()
        code = toks[0].upper()
        coords = {m.group(1): float(m.group(2)) for m in _GCODE_COORD_RE.finditer(line)}

        if code == "M4":
            laser_on = True
            active_stroke = [(cur_x, cur_y)]
        elif code == "M5":
            if active_stroke is not None:
                parsed_strokes.append(active_stroke)
                active_stroke = None
            laser_on = False
        elif code == "G0":
            if "Z" in coords:
                new_z = coords["Z"]
                if active_stroke is not None and new_z >= 4.9:
                    parsed_strokes.append(active_stroke)
                    active_stroke = None
                cur_z = new_z
            if "X" in coords or "Y" in coords:
                rapid_count += 1
                if machine_profile == "laser_single_line":
                    if laser_on:
                        raise ValueError(f"Unsafe G0 rapid travel while laser is ON: {raw_line!r}")
                else:
                    if cur_z < 4.9:
                        raise ValueError(f"Unsafe G0 rapid travel while pen/spindle is down (Z={cur_z}): {raw_line!r}")
                cur_x = coords.get("X", cur_x)
                cur_y = coords.get("Y", cur_y)
        elif code == "G1":
            if "Z" in coords:
                new_z = coords["Z"]
                if new_z <= 0.05 and cur_z >= 4.9:
                    active_stroke = [(cur_x, cur_y)]
                elif new_z >= 4.9 and active_stroke is not None:
                    parsed_strokes.append(active_stroke)
                    active_stroke = None
                cur_z = new_z
            if "X" in coords or "Y" in coords:
                cur_x = coords.get("X", cur_x)
                cur_y = coords.get("Y", cur_y)
                if active_stroke is None:
                    raise ValueError(f"G1 XY move occurred while tool disengaged: {raw_line!r}")
                active_stroke.append((cur_x, cur_y))

    if active_stroke is not None:
        parsed_strokes.append(active_stroke)

    if len(parsed_strokes) != len(ir_items):
        raise ValueError(
            f"G-code stroke count mismatch: parsed {len(parsed_strokes)} strokes vs IR {len(ir_items)} strokes"
        )

    tol = float(chord_tol_mm) + 0.02
    max_start_err = 0.0
    max_end_err = 0.0
    for idx, ((_, _, st), g_pts) in enumerate(zip(ir_items, parsed_strokes), start=1):
        exp_start = _ir_point_to_mm(st["start_pt"][0], st["start_pt"][1], canvas_w, canvas_h, mm_per_px, mirror_x)
        exp_end = _ir_point_to_mm(st["end_pt"][0], st["end_pt"][1], canvas_w, canvas_h, mm_per_px, mirror_x)
        s_err = math.hypot(g_pts[0][0] - exp_start[0], g_pts[0][1] - exp_start[1])
        e_err = math.hypot(g_pts[-1][0] - exp_end[0], g_pts[-1][1] - exp_end[1])
        max_start_err = max(max_start_err, s_err)
        max_end_err = max(max_end_err, e_err)
        if s_err > tol or e_err > tol:
            raise ValueError(
                f"Stroke #{idx} (seq_id={st['seq_id']}) coordinate/order mismatch: "
                f"start_err={s_err:.4f}mm, end_err={e_err:.4f}mm > tol={tol:.4f}mm"
            )

    return {
        "verified": True,
        "machine_profile": machine_profile,
        "stroke_count": len(parsed_strokes),
        "rapid_moves_checked": rapid_count,
        "unsafe_rapid_moves": 0,
        "max_start_error_mm": round(max_start_err, 5),
        "max_end_error_mm": round(max_end_err, 5),
        "tolerance_mm": round(tol, 5),
    }


def export_single_stroke_fabrication(
    stroke_program: dict[str, Any],
    target_width_mm: float = 80.0,
    machine_profile: str = "plotter_pen",
    chord_tol_mm: float = 0.05,
    back_orientation: str = "flip_direct_engrave",
    out_dir: Path = DEFAULT_OUT_DIR,
    slug: str | None = None,
) -> dict[str, Any]:
    """Export strictly order-preserving single-stroke DXF, G-code, HPGL, and audit JSON from a Ritual Stroke Program IR."""
    from mcp_server.engines.ritual_stroke_ir import iter_all_strokes, validate_stroke_program

    validate_stroke_program(stroke_program)
    target_width_mm = _validate_float(target_width_mm, "target_width_mm", 20.0, 300.0)
    chord_tol_mm = _validate_float(chord_tol_mm, "chord_tol_mm", 0.005001, 1.0)
    if machine_profile not in VALID_SINGLE_STROKE_PROFILES:
        raise ValueError(f"Unsupported machine_profile: {machine_profile!r} (allowed: {sorted(VALID_SINGLE_STROKE_PROFILES)})")
    if back_orientation not in VALID_BACK_ORIENTATIONS:
        raise ValueError(f"Unsupported back_orientation: {back_orientation!r} (allowed: {sorted(VALID_BACK_ORIENTATIONS)})")

    canvas_w = float(stroke_program["canvas"]["width"])
    canvas_h = float(stroke_program["canvas"]["height"])
    mm_per_px = target_width_mm / canvas_w
    target_height_mm = canvas_h * mm_per_px
    mirror_x = back_orientation == "mirror_through_substrate"
    mirrored_axis = "x" if mirror_x else None

    ir_items = iter_all_strokes(stroke_program)
    if not ir_items:
        raise ValueError("Stroke program contains zero strokes; cannot export fabrication files.")

    if slug is not None:
        if any(tok in str(slug) for tok in ("/", "\\", "..")):
            raise ValueError(f"非法 slug（禁止路径分隔符或 '..'）: {slug!r}")
        raw_slug = str(slug)
    else:
        raw_slug = stroke_program["entity_id"].lower()
    safe_slug = re.sub(r"[^a-zA-Z0-9_]+", "_", raw_slug).strip("_")[:64] or "ritual_strokes"
    w_tag = f"{int(round(target_width_mm))}mm"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_root = out_dir.resolve()

    dxf_path = out_dir / f"{safe_slug}_{w_tag}_single_stroke.dxf"
    gcode_path = out_dir / f"{safe_slug}_{w_tag}_{machine_profile}.gcode"
    hpgl_path = out_dir / f"{safe_slug}_{w_tag}.hpgl"
    audit_path = out_dir / f"{safe_slug}_{w_tag}_single_stroke.fab.audit.json"
    for _p in (dxf_path, gcode_path, hpgl_path, audit_path):
        if not _p.resolve().is_relative_to(out_root):
            raise ValueError(f"输出路径越界: {_p}")

    flattened: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any], list[tuple[float, float]]]] = []
    for phase, unit, st in ir_items:
        pts_mm = _flatten_ir_stroke_mm(st["d"], canvas_w, canvas_h, mm_per_px, chord_tol_mm, mirror_x)
        flattened.append((phase, unit, st, pts_mm))

    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4
    doc.header["$MEASUREMENT"] = 1
    doc.layers.add("STROKE_ORDER", color=1)
    doc.layers.add("REGISTRATION", color=8)
    msp = doc.modelspace()

    hw = target_width_mm * 0.5
    hh = target_height_mm * 0.5
    reg_pad = 4.0
    reg_tick = 3.0
    for rx, ry in [(-hw - reg_pad, hh + reg_pad), (hw + reg_pad, hh + reg_pad), (-hw - reg_pad, -hh - reg_pad), (hw + reg_pad, -hh - reg_pad)]:
        msp.add_line((rx - reg_tick, ry), (rx + reg_tick, ry), dxfattribs={"layer": "REGISTRATION"})
        msp.add_line((rx, ry - reg_tick), (rx, ry + reg_tick), dxfattribs={"layer": "REGISTRATION"})

    for _, _, _, pts_mm in flattened:
        if len(pts_mm) >= 2:
            msp.add_lwpolyline(pts_mm, close=False, dxfattribs={"layer": "STROKE_ORDER"})
    doc.saveas(dxf_path)

    vdoc = ezdxf.readfile(dxf_path)
    vmsp = vdoc.modelspace()
    dxf_text_cnt = sum(1 for e in vmsp if e.dxftype() in ("TEXT", "MTEXT"))
    dxf_stroke_cnt = sum(1 for e in vmsp if e.dxf.layer == "STROKE_ORDER")
    if dxf_text_cnt != 0:
        raise RuntimeError(f"Single-stroke DXF contains forbidden TEXT/MTEXT entities: {dxf_text_cnt}")

    g_lines = [
        "; Hermetic Canon DB Single-Stroke Ritual G-code (v6.0.0)",
        f"; entity_id={stroke_program['entity_id']} | profile={machine_profile} | width_mm={target_width_mm:.2f} | back_orientation={back_orientation}",
        "G21 ; millimeters",
        "G90 ; absolute coordinates",
    ]
    if machine_profile == "laser_single_line":
        g_lines.append("M5 ; laser off")
    else:
        g_lines.append("G0 Z5.000 ; safe travel height")

    rapid_mm = 0.0
    draw_mm = 0.0
    cur_pos = (0.0, 0.0)

    for phase, _, st, pts_mm in flattened:
        seq = st["seq_id"]
        g_lines.append(
            f"; STEP {seq:03d} | phase={phase['phase_id']} | role={st['stroke_role']} | provenance={st['ductus_provenance']}"
        )
        p0 = pts_mm[0]
        rapid_mm += math.hypot(p0[0] - cur_pos[0], p0[1] - cur_pos[1])
        g_lines.append(f"G0 X{p0[0]:.3f} Y{p0[1]:.3f}")
        cur_pos = p0

        if machine_profile == "plotter_pen":
            g_lines.append("G1 Z0.000 F600")
            feed = 1200
        elif machine_profile == "laser_single_line":
            g_lines.append("M4 S250")
            feed = 1000
        else:
            g_lines.append("G1 Z-0.300 F200")
            feed = 600

        for pt in pts_mm[1:]:
            draw_mm += math.hypot(pt[0] - cur_pos[0], pt[1] - cur_pos[1])
            g_lines.append(f"G1 X{pt[0]:.3f} Y{pt[1]:.3f} F{feed}")
            cur_pos = pt

        if machine_profile == "laser_single_line":
            g_lines.append("M5")
        else:
            g_lines.append("G0 Z5.000")

    g_lines.append("G0 X0.000 Y0.000")
    g_lines.append("M2 ; program end")
    gcode_path.write_text("\n".join(g_lines) + "\n", encoding="utf-8", newline="\n")

    hpgl_cmds = ["IN", "SP1"]
    for _, _, _, pts_mm in flattened:
        x0_u, y0_u = int(round(pts_mm[0][0] * 40.0)), int(round(pts_mm[0][1] * 40.0))
        hpgl_cmds.append(f"PU{x0_u},{y0_u}")
        if len(pts_mm) >= 2:
            pd_coords = ",".join(f"{int(round(px * 40.0))},{int(round(py * 40.0))}" for px, py in pts_mm[1:])
            hpgl_cmds.append(f"PD{pd_coords}")
        hpgl_cmds.append("PU")
    hpgl_cmds.append("SP0")
    hpgl_path.write_text(";".join(hpgl_cmds) + ";\n", encoding="utf-8", newline="\n")

    gcode_ver = verify_gcode_against_ir(
        gcode_path=gcode_path,
        stroke_program=stroke_program,
        target_width_mm=target_width_mm,
        machine_profile=machine_profile,
        chord_tol_mm=chord_tol_mm,
        back_orientation=back_orientation,
    )

    audit = {
        "fabrication_mode": "single_stroke_ritual",
        "entity_id": stroke_program["entity_id"],
        "tradition_id": stroke_program["tradition_id"],
        "order_mode": stroke_program["order_mode"],
        "machine_profile": machine_profile,
        "back_orientation": back_orientation,
        "mirrored_axis": mirrored_axis,
        "target_width_mm": target_width_mm,
        "target_height_mm": round(target_height_mm, 3),
        "chord_tol_mm": chord_tol_mm,
        "stroke_count": len(flattened),
        "rapid_travel_mm": round(rapid_mm, 3),
        "draw_length_mm": round(draw_mm, 3),
        "dxf": {
            "path": str(dxf_path),
            "dxf_version": vdoc.dxfversion,
            "insunits": vdoc.header.get("$INSUNITS"),
            "text_entity_count": dxf_text_cnt,
            "stroke_order_entity_count": dxf_stroke_cnt,
            "sha256": hashlib.sha256(dxf_path.read_bytes()).hexdigest(),
        },
        "gcode": {
            "path": str(gcode_path),
            "sha256": hashlib.sha256(gcode_path.read_bytes()).hexdigest(),
            "verification": gcode_ver,
        },
        "hpgl": {
            "path": str(hpgl_path),
            "sha256": hashlib.sha256(hpgl_path.read_bytes()).hexdigest(),
        },
    }
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return {
        "dxf_path": str(dxf_path),
        "gcode_path": str(gcode_path),
        "hpgl_path": str(hpgl_path),
        "audit_path": str(audit_path),
        "audit": audit,
    }


# =============================================================================
# CLI Self-Test & Main Entrypoint
# =============================================================================

def run_self_test(sqlite_path: Path) -> None:
    for bad_diam in (True, False, 10.0, 500.0):
        try:
            _validate_float(bad_diam, "diameter_mm", 20.0, 300.0)
            raise AssertionError(f"Expected ValueError for {bad_diam!r}")
        except ValueError:
            pass

    all_100 = list_supported_fabrication_entities(sqlite_path)
    assert len(all_100) == 103, f"Expected 103 standard fabrication entities (100 inspector + 3 Etz Chaim topologies), got {len(all_100)}"

    with tempfile.TemporaryDirectory() as td:
        out_p = Path(td)
        res = export_fabrication_bundle(
            sqlite_path=sqlite_path,
            entity_id="solomon:mars:06",
            diameter_mm=80.0,
            bleed_mm=3.0,
            bail_hole_mm=4.0,
            duplex_back_entity_id="solomon:moon:05",
            mirror_back=True,
            color_mode="monochrome_etch",
            page_size="A4",
            chord_tol_mm=0.05,
            out_dir=out_p,
        )
        aud = res["audit"]
        assert aud["dxf_front"]["dxf_version"] == "AC1024"
        assert aud["dxf_front"]["insunits"] == 4
        assert aud["dxf_front"]["text_entity_count"] == 0
        assert aud["dxf_front"]["diameter_error_mm"] <= 0.05
        assert aud["engrave_line_width_mm_range"][1] >= 0.18
        assert aud["dxf_front"]["bail_hole_center_mm"][1] > 40.0 + 2.0
        assert aud["dxf_front"]["bail_hole_text_clearance_mm"] > 0.8
        assert aud["dxf_back"] is not None and aud["dxf_back"]["text_entity_count"] == 0
        assert aud["pdf"]["pages"] == 2 and aud["pdf"]["pure_vector_verified"] is True

        res_sda = export_fabrication_bundle(
            sqlite_path=sqlite_path,
            entity_id="enochian:sigillum_dei",
            duplex_back_entity_id="enochian:sigillum_dei_reverse",
            diameter_mm=120.0,
            bleed_mm=3.0,
            mirror_back=True,
            out_dir=out_p,
        )
        sda_aud = res_sda["audit"]
        assert sda_aud["dxf_front"]["dxf_version"] == "AC1024" and sda_aud["dxf_front"]["insunits"] == 4
        assert sda_aud["dxf_front"]["text_entity_count"] == 0 and sda_aud["dxf_front"]["diameter_error_mm"] <= 0.05
        assert sda_aud["dxf_back"] is not None
        assert sda_aud["pdf"]["pages"] == 2 and sda_aud["pdf"]["pure_vector_verified"] is True

        # Wave 6A: All-9-tradition representative DXF + PDF self-test (both circle and rounded_rect + bail lug)
        nine_rep_specs = [
            ("picatrix:behenian:07", "circle", 3.5),
            ("enochian:heptarchia:tabula_sancta", "circle", 0.0),
            ("agrippa:kamea:saturn", "rounded_rect", 3.0),
            ("runic:elder_futhark_24", "rounded_rect", 0.0),
            ("runic:historical_bindrune_exemplar", "circle", 3.0),
            ("kabbalah:231_gates_k22", "circle", 0.0),
            ("geomancy:shield_chart", "rounded_rect", 3.0),
            ("alchemy:symbol_plate:tria_prima", "rounded_rect", 0.0),
            ("pgm:schema:pterygoma_ablanathanalba", "rounded_rect", 3.0),
        ]
        for eid_t, exp_shape, bail_t in nine_rep_specs:
            r_t = export_fabrication_bundle(
                sqlite_path=sqlite_path,
                entity_id=eid_t,
                diameter_mm=70.0,
                bail_hole_mm=bail_t,
                board_shape="auto",
                corner_radius_mm=3.0,
                out_dir=out_p,
            )
            a_t = r_t["audit"]
            assert a_t["board_shape_resolved"] == exp_shape, f"{eid_t}: expected {exp_shape}, got {a_t['board_shape_resolved']}"
            assert a_t["dxf_front"]["text_entity_count"] == 0
            assert a_t["dxf_front"]["diameter_error_mm"] <= 0.05
            assert a_t["pdf"]["pure_vector_verified"] is True

        # Single-stroke fabrication self-test
        from mcp_server.agrippa_kamea_renderer import compile_agrippa_stroke_program
        from mcp_server.old_norse_runic_renderer import compile_runic_stroke_program
        from mcp_server.engines.render_solomon_pentacle import compile_solomon_stroke_program
        from mcp_server.engines.render_sigillum_dei_svg import compile_sigillum_stroke_program

        taph_ir = compile_agrippa_stroke_program(sqlite_path, "mercury", "Taphthartharath")
        for prof in ("plotter_pen", "laser_single_line", "cnc_vcarve"):
            ss_res = export_single_stroke_fabrication(taph_ir, target_width_mm=80.0, machine_profile=prof, out_dir=out_p)
            assert ss_res["audit"]["dxf"]["text_entity_count"] == 0
            assert ss_res["audit"]["gcode"]["verification"]["verified"] is True
            assert Path(ss_res["hpgl_path"]).read_text(encoding="utf-8").startswith("IN;SP1;")

        runic_ir = compile_runic_stroke_program(sqlite_path, ["sigr", "friðr"], render_mode="historical_ligature", preserve_repeats=True)
        runic_res = export_single_stroke_fabrication(runic_ir, target_width_mm=80.0, machine_profile="plotter_pen", out_dir=out_p)
        assert runic_res["audit"]["gcode"]["verification"]["verified"] is True

        sol_ir = compile_solomon_stroke_program(sqlite_path, "solomon:mars:06")
        sol_res = export_single_stroke_fabrication(sol_ir, target_width_mm=80.0, machine_profile="plotter_pen", out_dir=out_p)
        assert sol_res["audit"]["dxf"]["text_entity_count"] == 0
        assert sol_res["audit"]["gcode"]["verification"]["verified"] is True

        sda_ir = compile_sigillum_stroke_program(sqlite_path, order_mode="physical_fabrication_order")
        sda_ss_res = export_single_stroke_fabrication(sda_ir, target_width_mm=120.0, machine_profile="laser_single_line", out_dir=out_p)
        assert sda_ss_res["audit"]["dxf"]["text_entity_count"] == 0
        assert sda_ss_res["audit"]["gcode"]["verification"]["verified"] is True

        print(
            "[PASS] export_fabrication v6.0.0 自检通过: 全 9 体系 (100 标准图版 circle/rounded_rect + C1 挂耳) DXF/1:1 纯矢量 PDF + "
            "Single-Stroke Ritual DXF/G-code(3 profiles)/HPGL"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Export CNC/Laser DXF + 1:1 Vector PDF + Single-Stroke G-code/HPGL from canon.sqlite")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--fabrication-mode", choices=["outline_engrave", "single_stroke_ritual"], default="outline_engrave")
    parser.add_argument("--strokes-json", type=Path, default=None, help="Input *.strokes.json IR for single_stroke_ritual mode")
    parser.add_argument("--machine-profile", choices=["plotter_pen", "laser_single_line", "cnc_vcarve"], default="plotter_pen")
    parser.add_argument("--back-orientation", choices=["flip_direct_engrave", "mirror_through_substrate"], default="flip_direct_engrave")
    parser.add_argument("--entity-id", type=str, default="solomon:mars:06", help="Entity ID, 'all-solomon', or 'all-100'")
    parser.add_argument("--diameter-mm", type=float, default=80.0)
    parser.add_argument("--board-shape", choices=list(VALID_BOARD_SHAPES), default="auto")
    parser.add_argument("--corner-radius-mm", type=float, default=3.0)
    parser.add_argument("--bleed-mm", type=float, default=3.0)
    parser.add_argument("--bail-hole-mm", type=float, default=0.0)
    parser.add_argument("--duplex-back-entity-id", type=str, default=None)
    parser.add_argument("--mirror-back", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--color-mode", choices=["monochrome_etch", "ritual_color"], default="monochrome_etch")
    parser.add_argument("--page-size", choices=["A4", "LETTER", "AUTO"], default="A4")
    parser.add_argument("--chord-tol-mm", type=float, default=0.05)
    parser.add_argument("--ornament-crosses", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--edition-variant", choices=["sloane_3188_text", "sloane_3188_fol30r"], default="sloane_3188_text")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args()
    if args.self_test:
        run_self_test(args.sqlite)
        return
    if args.fabrication_mode == "single_stroke_ritual":
        if args.strokes_json:
            prog = json.loads(args.strokes_json.read_text(encoding="utf-8"))
        elif args.entity_id and args.entity_id.strip():
            eid = args.entity_id.strip()
            if eid.startswith("solomon:"):
                from mcp_server.engines.render_solomon_pentacle import compile_solomon_stroke_program
                prog = compile_solomon_stroke_program(args.sqlite, eid)
            elif eid in {"enochian:sigillum_dei", "enochian:sigillum_dei_aemeth"}:
                from mcp_server.engines.render_sigillum_dei_svg import compile_sigillum_stroke_program
                prog = compile_sigillum_stroke_program(
                    args.sqlite,
                    edition_variant=args.edition_variant,
                    ornament_crosses=args.ornament_crosses,
                )
            elif eid.startswith("picatrix:behenian:"):
                from mcp_server.engines.render_behenian_star_svg import compile_behenian_stroke_program
                prog = compile_behenian_stroke_program(args.sqlite, eid)
            elif eid.startswith("enochian:heptarchia:"):
                from mcp_server.engines.render_heptarchia_svg import compile_heptarchia_stroke_program
                prog = compile_heptarchia_stroke_program(args.sqlite, eid)
            elif eid.startswith("agrippa:kamea:") or eid.startswith("agrippa:woodcut_1533:"):
                from mcp_server.agrippa_kamea_renderer import compile_agrippa_stroke_program
                pl = eid.split(":")[2]
                nm = eid.split(":")[3] if len(eid.split(":")) >= 4 else AGRIPPA_CANONICAL_DEFAULTS[pl]
                st_style = "woodcut_1533_seal_and_character" if eid.startswith("agrippa:woodcut_1533:") else "agrippa_ringlet"
                prog = compile_agrippa_stroke_program(args.sqlite, pl, nm, sigil_style=st_style)
            elif eid in RUNIC_3_SPECS:
                from mcp_server.old_norse_runic_renderer import compile_runic_stroke_program
                rs = RUNIC_3_SPECS[eid]
                prog = compile_runic_stroke_program(
                    args.sqlite,
                    rs["lemmas"],
                    futhark_variant=rs["futhark_variant"],
                    render_mode=rs["render_mode"],
                    preserve_repeats=True,
                )
            elif eid.startswith("kabbalah:"):
                from mcp_server.engines.render_kabbalah_svg import compile_kabbalah_stroke_program
                prog = compile_kabbalah_stroke_program(args.sqlite, eid.split(":", 1)[1])
            elif eid.startswith("geomancy:"):
                from mcp_server.engines.render_geomancy_svg import compile_geomancy_stroke_program
                prog = compile_geomancy_stroke_program(args.sqlite, eid.split(":", 1)[1])
            elif eid.startswith("alchemy:"):
                from mcp_server.engines.render_alchemy_svg import compile_alchemy_stroke_program
                if eid in ALCHEMY_SYMBOL_PLATE_PRESETS:
                    prog = compile_alchemy_stroke_program(args.sqlite, "symbol_plate", symbols=ALCHEMY_SYMBOL_PLATE_PRESETS[eid]["symbols"])
                else:
                    prog = compile_alchemy_stroke_program(args.sqlite, eid.split(":", 1)[1])
            elif eid.startswith("pgm:"):
                from mcp_server.engines.render_pgm_svg import compile_pgm_stroke_program
                prog = compile_pgm_stroke_program(args.sqlite, eid)
            else:
                raise SystemExit(
                    f"--fabrication-mode single_stroke_ritual 不支持从 --entity-id={eid!r} 自动编译，请提供 --strokes-json <path>"
                )
        else:
            raise SystemExit("--fabrication-mode single_stroke_ritual 需要提供 --strokes-json <path> 或受支持的 --entity-id")
        res = export_single_stroke_fabrication(
            stroke_program=prog,
            target_width_mm=args.diameter_mm,
            machine_profile=args.machine_profile,
            chord_tol_mm=args.chord_tol_mm,
            back_orientation=args.back_orientation,
            out_dir=args.out_dir,
        )
        print(f"[OK] SINGLE-STROKE DXF: {res['dxf_path']}")
        print(f"[OK] G-CODE ({args.machine_profile}): {res['gcode_path']}")
        print(f"[OK] HPGL: {res['hpgl_path']}")
        print(f"[OK] AUDIT: {res['audit_path']}")
        return
    if args.entity_id.strip() in ("all-solomon", "all-100"):
        mode_batch = args.entity_id.strip()
        if args.duplex_back_entity_id:
            raise ValueError(f"--entity-id {mode_batch} 与 --duplex-back-entity-id 互斥，严禁静默忽略背面参数")
        if not args.ornament_crosses or args.edition_variant != "sloane_3188_text":
            raise ValueError(f"--entity-id {mode_batch} 不支持真神之印专属参数 --no-ornament-crosses / --edition-variant")
        if mode_batch == "all-solomon":
            conn = sqlite3.connect(f"file:{args.sqlite}?mode=ro", uri=True)
            try:
                eids = [r[0] for r in conn.execute("SELECT entity_id FROM solomon_pentacles ORDER BY mathers_figure ASC").fetchall()]
            finally:
                conn.close()
        else:
            eids = list_supported_fabrication_entities(args.sqlite)
        for eid in eids:
            export_fabrication_bundle(
                sqlite_path=args.sqlite,
                entity_id=eid,
                diameter_mm=args.diameter_mm,
                bleed_mm=args.bleed_mm,
                bail_hole_mm=args.bail_hole_mm,
                color_mode=args.color_mode,
                page_size=args.page_size,
                chord_tol_mm=args.chord_tol_mm,
                out_dir=args.out_dir,
                board_shape=args.board_shape,
                corner_radius_mm=args.corner_radius_mm,
            )
        print(f"[OK] Batch exported {len(eids)} plates -> {args.out_dir}")
        return
    res = export_fabrication_bundle(
        sqlite_path=args.sqlite,
        entity_id=args.entity_id,
        diameter_mm=args.diameter_mm,
        bleed_mm=args.bleed_mm,
        bail_hole_mm=args.bail_hole_mm,
        duplex_back_entity_id=args.duplex_back_entity_id,
        mirror_back=args.mirror_back,
        color_mode=args.color_mode,
        page_size=args.page_size,
        chord_tol_mm=args.chord_tol_mm,
        out_dir=args.out_dir,
        ornament_crosses=args.ornament_crosses,
        edition_variant=args.edition_variant,
        board_shape=args.board_shape,
        corner_radius_mm=args.corner_radius_mm,
    )
    print(f"[OK] DXF: {res['dxf_path']}")
    if res["dxf_back_path"]:
        print(f"[OK] DXF (back): {res['dxf_back_path']}")
    print(f"[OK] PDF: {res['pdf_path']} ({res['audit']['pdf']['pages']} pages, pure_vector={res['audit']['pdf']['pure_vector_verified']})")
    print(f"[OK] AUDIT: {res['audit_path']}")


if __name__ == "__main__":
    main()
