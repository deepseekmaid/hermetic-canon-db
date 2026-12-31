#!/usr/bin/env python3
"""
确定性古典卡巴拉矢量与单线笔顺渲染器（kabbalah_sefer_yetzirah，v6.0.0 / 3.0.0）。

支持 5 种确定性原典图版（默认 CLI --diagram all 仅渲染前 2 幅以保持 dist/svg_kabbalah/ 视觉基线零漂移）：
  - 231_gates_k22 (kabbalah:231_gates_k22): 《形成之书》22 字母完全图 K_22（231 条连弦 gate_chord）
  - shem_72_wheel (kabbalah:shem_72_wheel): WLC《出埃及记》14:19-21 派生 72 神名辐射轮盘
  - tree_of_life_gra (kabbalah:tree_of_life_gra): 维尔纳天才本 Gra 生命之树（3 母横径 / 7 双竖径 / 12 单斜径）
  - tree_of_life_ari (kabbalah:tree_of_life_ari): 卢里亚 / 维塔尔 1573 Etz Chaim 生命之树
  - tree_of_life_kircher_1652 (kabbalah:tree_of_life_kircher_1652): 基歇尔 1652 Oedipus Aegyptiacus 铜版生命之树

特性：
  - 仅在 outline_text=True 时延迟导入 mcp_server.engines.svg_text_outliner，零 <text> 节点；
  - 完整支持 emit_stroke_ir=True 与 compile_kabbalah_stroke_program()，通过 validate_stroke_program() 强校验；
  - 支持 theme ∈ {wax_parchment, monochrome_etch} 与离线/无库 Wheel --self-test。
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp_server.engines.build_hebrew_gematria import BASE_22

_DEFAULT_BASE_DIR = ROOT if (ROOT / "pyproject.toml").is_file() else Path.cwd()
DEFAULT_SQLITE = _DEFAULT_BASE_DIR / "dist" / "canon.sqlite"
DEFAULT_OUT_DIR = ROOT / "dist" / "svg_kabbalah"

DIAGRAM_ENTITY_MAP = {
    "231_gates_k22": "kabbalah:231_gates_k22",
    "shem_72_wheel": "kabbalah:shem_72_wheel",
    "tree_of_life_gra": "kabbalah:tree_of_life_gra",
    "tree_of_life_ari": "kabbalah:tree_of_life_ari",
    "tree_of_life_kircher_1652": "kabbalah:tree_of_life_kircher_1652",
}

TREE_TOPOLOGY_META: dict[str, dict[str, str]] = {
    "tree_of_life_gra": {
        "from_col": "gra_from_sephirah",
        "to_col": "gra_to_sephirah",
        "witness_id": "sefer_yetzirah_pd_hebrew",
        "title_arc": "ETZ CHAIM — VILNA GAON (GRA) TOPOLOGY",
        "locator": "Sefer Yetzirah Warsaw 1884 Gra Diagram (3 Horizontal Mothers, 7 Vertical Doubles, 12 Diagonal Simples)",
    },
    "tree_of_life_ari": {
        "from_col": "ari_from_sephirah",
        "to_col": "ari_to_sephirah",
        "witness_id": "sefer_yetzirah_pd_hebrew",
        "title_arc": "ETZ CHAIM — ARI LURIANIC (1573) TOPOLOGY",
        "locator": "Chaim Vital / Isaac Luria 1573 Etz Chaim Classical Lurianic 22-Path Topology",
    },
    "tree_of_life_kircher_1652": {
        "from_col": "kircher_from_sephirah",
        "to_col": "kircher_to_sephirah",
        "witness_id": "kircher_1652_oedipus_aegyptiacus",
        "title_arc": "ARBOR SEPHIROTHICA — KIRCHER (1652)",
        "locator": "Athanasius Kircher 1652 Oedipus Aegyptiacus Tom. II, Classis IV, p. 289",
    },
}

_FALLBACK_SEPHIROTH_10: tuple[dict[str, Any], ...] = (
    {"sephirah_number": 1, "hebrew_name": "כתר", "latin_transliteration": "Keter", "norm_x": 0.0, "norm_y": -0.82, "sy_verse_ref": "SY.1.9"},
    {"sephirah_number": 2, "hebrew_name": "חכמה", "latin_transliteration": "Chokhmah", "norm_x": 0.52, "norm_y": -0.56, "sy_verse_ref": "SY.1.10"},
    {"sephirah_number": 3, "hebrew_name": "בינה", "latin_transliteration": "Binah", "norm_x": -0.52, "norm_y": -0.56, "sy_verse_ref": "SY.1.11"},
    {"sephirah_number": 4, "hebrew_name": "חסד", "latin_transliteration": "Chesed", "norm_x": 0.52, "norm_y": -0.16, "sy_verse_ref": "SY.1.12"},
    {"sephirah_number": 5, "hebrew_name": "גבורה", "latin_transliteration": "Gevurah", "norm_x": -0.52, "norm_y": -0.16, "sy_verse_ref": "SY.1.13"},
    {"sephirah_number": 6, "hebrew_name": "תפארת", "latin_transliteration": "Tiferet", "norm_x": 0.0, "norm_y": 0.04, "sy_verse_ref": "SY.1.13"},
    {"sephirah_number": 7, "hebrew_name": "נצח", "latin_transliteration": "Netzach", "norm_x": 0.52, "norm_y": 0.28, "sy_verse_ref": "SY.1.13"},
    {"sephirah_number": 8, "hebrew_name": "הוד", "latin_transliteration": "Hod", "norm_x": -0.52, "norm_y": 0.28, "sy_verse_ref": "SY.1.13"},
    {"sephirah_number": 9, "hebrew_name": "יסוד", "latin_transliteration": "Yesod", "norm_x": 0.0, "norm_y": 0.52, "sy_verse_ref": "SY.1.13"},
    {"sephirah_number": 10, "hebrew_name": "מלכות", "latin_transliteration": "Malkuth", "norm_x": 0.0, "norm_y": 0.82, "sy_verse_ref": "SY.1.14"},
)

_FALLBACK_TREE_PATHS_22: tuple[dict[str, Any], ...] = (
    {"path_number_32": 11, "hebrew_letter": "א", "gra_from_sephirah": 4, "gra_to_sephirah": 5, "ari_from_sephirah": 2, "ari_to_sephirah": 3, "kircher_from_sephirah": 1, "kircher_to_sephirah": 2},
    {"path_number_32": 12, "hebrew_letter": "ב", "gra_from_sephirah": 2, "gra_to_sephirah": 4, "ari_from_sephirah": 1, "ari_to_sephirah": 6, "kircher_from_sephirah": 1, "kircher_to_sephirah": 3},
    {"path_number_32": 13, "hebrew_letter": "ג", "gra_from_sephirah": 3, "gra_to_sephirah": 5, "ari_from_sephirah": 2, "ari_to_sephirah": 4, "kircher_from_sephirah": 1, "kircher_to_sephirah": 6},
    {"path_number_32": 14, "hebrew_letter": "ד", "gra_from_sephirah": 1, "gra_to_sephirah": 6, "ari_from_sephirah": 3, "ari_to_sephirah": 5, "kircher_from_sephirah": 2, "kircher_to_sephirah": 3},
    {"path_number_32": 15, "hebrew_letter": "ה", "gra_from_sephirah": 1, "gra_to_sephirah": 2, "ari_from_sephirah": 1, "ari_to_sephirah": 2, "kircher_from_sephirah": 2, "kircher_to_sephirah": 6},
    {"path_number_32": 16, "hebrew_letter": "ו", "gra_from_sephirah": 1, "gra_to_sephirah": 3, "ari_from_sephirah": 2, "ari_to_sephirah": 6, "kircher_from_sephirah": 2, "kircher_to_sephirah": 4},
    {"path_number_32": 17, "hebrew_letter": "ז", "gra_from_sephirah": 2, "gra_to_sephirah": 6, "ari_from_sephirah": 1, "ari_to_sephirah": 3, "kircher_from_sephirah": 3, "kircher_to_sephirah": 6},
    {"path_number_32": 18, "hebrew_letter": "ח", "gra_from_sephirah": 3, "gra_to_sephirah": 6, "ari_from_sephirah": 3, "ari_to_sephirah": 6, "kircher_from_sephirah": 3, "kircher_to_sephirah": 5},
    {"path_number_32": 19, "hebrew_letter": "ט", "gra_from_sephirah": 2, "gra_to_sephirah": 5, "ari_from_sephirah": 2, "ari_to_sephirah": 5, "kircher_from_sephirah": 4, "kircher_to_sephirah": 5},
    {"path_number_32": 20, "hebrew_letter": "י", "gra_from_sephirah": 3, "gra_to_sephirah": 4, "ari_from_sephirah": 4, "ari_to_sephirah": 6, "kircher_from_sephirah": 4, "kircher_to_sephirah": 6},
    {"path_number_32": 21, "hebrew_letter": "כ", "gra_from_sephirah": 4, "gra_to_sephirah": 7, "ari_from_sephirah": 4, "ari_to_sephirah": 7, "kircher_from_sephirah": 4, "kircher_to_sephirah": 7},
    {"path_number_32": 22, "hebrew_letter": "ל", "gra_from_sephirah": 4, "gra_to_sephirah": 6, "ari_from_sephirah": 3, "ari_to_sephirah": 4, "kircher_from_sephirah": 5, "kircher_to_sephirah": 6},
    {"path_number_32": 23, "hebrew_letter": "מ", "gra_from_sephirah": 2, "gra_to_sephirah": 3, "ari_from_sephirah": 4, "ari_to_sephirah": 5, "kircher_from_sephirah": 5, "kircher_to_sephirah": 8},
    {"path_number_32": 24, "hebrew_letter": "נ", "gra_from_sephirah": 5, "gra_to_sephirah": 6, "ari_from_sephirah": 5, "ari_to_sephirah": 6, "kircher_from_sephirah": 6, "kircher_to_sephirah": 7},
    {"path_number_32": 25, "hebrew_letter": "ס", "gra_from_sephirah": 6, "gra_to_sephirah": 7, "ari_from_sephirah": 6, "ari_to_sephirah": 7, "kircher_from_sephirah": 6, "kircher_to_sephirah": 9},
    {"path_number_32": 26, "hebrew_letter": "ע", "gra_from_sephirah": 6, "gra_to_sephirah": 8, "ari_from_sephirah": 7, "ari_to_sephirah": 9, "kircher_from_sephirah": 6, "kircher_to_sephirah": 8},
    {"path_number_32": 27, "hebrew_letter": "פ", "gra_from_sephirah": 5, "gra_to_sephirah": 8, "ari_from_sephirah": 5, "ari_to_sephirah": 8, "kircher_from_sephirah": 7, "kircher_to_sephirah": 8},
    {"path_number_32": 28, "hebrew_letter": "צ", "gra_from_sephirah": 7, "gra_to_sephirah": 9, "ari_from_sephirah": 6, "ari_to_sephirah": 8, "kircher_from_sephirah": 7, "kircher_to_sephirah": 9},
    {"path_number_32": 29, "hebrew_letter": "ק", "gra_from_sephirah": 8, "gra_to_sephirah": 9, "ari_from_sephirah": 8, "ari_to_sephirah": 9, "kircher_from_sephirah": 7, "kircher_to_sephirah": 10},
    {"path_number_32": 30, "hebrew_letter": "ר", "gra_from_sephirah": 6, "gra_to_sephirah": 9, "ari_from_sephirah": 6, "ari_to_sephirah": 9, "kircher_from_sephirah": 8, "kircher_to_sephirah": 9},
    {"path_number_32": 31, "hebrew_letter": "ש", "gra_from_sephirah": 7, "gra_to_sephirah": 8, "ari_from_sephirah": 7, "ari_to_sephirah": 8, "kircher_from_sephirah": 8, "kircher_to_sephirah": 10},
    {"path_number_32": 32, "hebrew_letter": "ת", "gra_from_sephirah": 9, "gra_to_sephirah": 10, "ari_from_sephirah": 9, "ari_to_sephirah": 10, "kircher_from_sephirah": 9, "kircher_to_sephirah": 10},
)


def _circle_bezier(cx: float, cy: float, r: float) -> tuple[str, list[float], list[float]]:
    k = 0.5522847498 * r
    x0, y0 = round(cx + r, 3), round(cy, 3)
    d = (
        f"M {x0:.3f} {y0:.3f} "
        f"C {cx + r:.3f} {cy + k:.3f} {cx + k:.3f} {cy + r:.3f} {cx:.3f} {cy + r:.3f} "
        f"C {cx - k:.3f} {cy + r:.3f} {cx - r:.3f} {cy + k:.3f} {cx - r:.3f} {cy:.3f} "
        f"C {cx - r:.3f} {cy - k:.3f} {cx - k:.3f} {cy - r:.3f} {cx:.3f} {cy - r:.3f} "
        f"C {cx + k:.3f} {cy - r:.3f} {cx + r:.3f} {cy - k:.3f} {x0:.3f} {y0:.3f} Z"
    )
    return d, [x0, y0], [x0, y0]


def _load_shem_72_rows(sqlite_path: Path) -> list[dict[str, Any]]:
    if sqlite_path.is_file():
        conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            has_tbl = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='kabbalah_shem_72_names'"
            ).fetchone()
            if has_tbl:
                rows = conn.execute(
                    "SELECT name_index, raw_wlc_triplet, orthographic_triplet, latin_transliteration, psalm_osis_id "
                    "FROM kabbalah_shem_72_names ORDER BY name_index ASC"
                ).fetchall()
                if rows:
                    return [dict(r) for r in rows]
        finally:
            conn.close()
    from mcp_server.engines.build_hebrew_gematria import derive_shem_72_from_wlc
    v19 = "ויסע מלאך האלהים ההלך לפני מחנה ישראל וילך מאחריהם ויסע עמוד הענן מפניהם ויעמד מאחריהם"
    v20 = "ויבא בין מחנה מצרים ובין מחנה ישראל ויהי הענן והחשך ויאר את הלילה ולא קרב זה אל זה כל הלילה"
    v21 = "ויט משה את ידו על הים ויולך יהוה את הים ברוח קדים עזה כל הלילה וישם את הים לחרבה ויבקעו המים"
    return [
        {**d, "latin_transliteration": f"Shem{d['name_index']:02d}", "psalm_osis_id": "Exod.14.19"}
        for d in derive_shem_72_from_wlc(v19, v20, v21)
    ]


def _load_tree_of_life_data(sqlite_path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if sqlite_path.is_file():
        conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            has_s = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='kabbalah_sephiroth_10'").fetchone()
            has_p = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='kabbalah_tree_paths_22'").fetchone()
            if has_s and has_p:
                s_rows = [dict(r) for r in conn.execute("SELECT * FROM kabbalah_sephiroth_10 ORDER BY sephirah_number ASC").fetchall()]
                p_rows = [dict(r) for r in conn.execute("SELECT * FROM kabbalah_tree_paths_22 ORDER BY path_number_32 ASC").fetchall()]
                if len(s_rows) == 10 and len(p_rows) == 22:
                    return s_rows, p_rows
        finally:
            conn.close()
    s_json = ROOT / "traditions/kabbalah_sefer_yetzirah/sephiroth_10.json"
    p_json = ROOT / "traditions/kabbalah_sefer_yetzirah/tree_paths_22.json"
    if s_json.is_file() and p_json.is_file():
        return json.loads(s_json.read_text(encoding="utf-8")), json.loads(p_json.read_text(encoding="utf-8"))
    return [dict(x) for x in _FALLBACK_SEPHIROTH_10], [dict(x) for x in _FALLBACK_TREE_PATHS_22]


def _compute_tree_geometry(
    sephiroth: list[dict[str, Any]],
    tree_paths: list[dict[str, Any]],
    diagram_type: str,
) -> tuple[dict[int, tuple[float, float, dict[str, Any]]], list[dict[str, Any]]]:
    """Deterministically compute homologous Sephirah centers and 22 trimmed double-line channels."""
    tmeta = TREE_TOPOLOGY_META[diagram_type]
    f_col, t_col = tmeta["from_col"], tmeta["to_col"]
    r_seph = 30.0
    rail_half_gap = 3.2

    centers: dict[int, tuple[float, float, dict[str, Any]]] = {}
    for s in sephiroth:
        sn = int(s["sephirah_number"])
        sx = round(400.0 + float(s["norm_x"]) * 232.0, 3)
        sy = round(406.0 + float(s["norm_y"]) * 268.0, 3)
        centers[sn] = (sx, sy, s)

    # Disambiguate label t-parameter along crossing channels so no two Hebrew path letters overlap
    t_param_overrides: dict[tuple[int, int], float] = {
        (1, 6): 0.64,
        (2, 3): 0.36,
        (4, 5): 0.36,
        (6, 9): 0.42,
        (7, 8): 0.64,
        (2, 5): 0.33,
        (3, 4): 0.33,
        (2, 6): 0.54,
        (3, 6): 0.54,
        (4, 6): 0.56,
        (5, 6): 0.56,
    }

    channels: list[dict[str, Any]] = []
    for p in tree_paths:
        u = int(p[f_col])
        v = int(p[t_col])
        x1, y1, _ = centers[u]
        x2, y2, _ = centers[v]
        dx, dy = x2 - x1, y2 - y1
        dist = math.hypot(dx, dy)
        tx, ty = dx / dist, dy / dist
        nx, ny = -ty, tx

        sx1, sy1 = x1 + r_seph * tx, y1 + r_seph * ty
        ex2, ey2 = x2 - r_seph * tx, y2 - r_seph * ty

        r1_s = [round(sx1 + rail_half_gap * nx, 3), round(sy1 + rail_half_gap * ny, 3)]
        r1_e = [round(ex2 + rail_half_gap * nx, 3), round(ey2 + rail_half_gap * ny, 3)]
        r2_s = [round(sx1 - rail_half_gap * nx, 3), round(sy1 - rail_half_gap * ny, 3)]
        r2_e = [round(ex2 - rail_half_gap * nx, 3), round(ey2 - rail_half_gap * ny, 3)]

        edge_key = (min(u, v), max(u, v))
        t_lbl = t_param_overrides.get(edge_key, 0.5)
        # Offset label slightly perpendicular to the double rail so letter sits beside/centered cleanly
        lx = round(sx1 + (ex2 - sx1) * t_lbl + 11.5 * nx, 3)
        ly = round(sy1 + (ey2 - sy1) * t_lbl + 11.5 * ny, 3)

        channels.append(
            {
                "path_number_32": int(p["path_number_32"]),
                "hebrew_letter": p["hebrew_letter"],
                "from_sephirah": u,
                "to_sephirah": v,
                "rail_a": (r1_s, r1_e),
                "rail_b": (r2_s, r2_e),
                "label_pt": (lx, ly),
            }
        )
    return centers, channels


def compile_kabbalah_stroke_program(
    sqlite_path: Path,
    diagram_type: str = "231_gates_k22",
) -> dict[str, Any]:
    """Compile a canonical Classical Kabbalah diagram into a validated Ritual Stroke-IR program."""
    if diagram_type not in DIAGRAM_ENTITY_MAP:
        raise ValueError(f"Unsupported Kabbalah diagram_type: {diagram_type!r}. Must be one of {list(DIAGRAM_ENTITY_MAP)}")

    from mcp_server.engines.ductus_glyphs import layout_hebrew_stam_word, layout_single_stroke_latin_arc
    from mcp_server.engines.ritual_stroke_ir import validate_stroke_program

    entity_id = DIAGRAM_ENTITY_MAP[diagram_type]
    cx, cy = 400.0, 400.0
    seq = 0

    def _nseq() -> int:
        nonlocal seq
        seq += 1
        return seq

    if diagram_type == "231_gates_k22":
        r_outer, r_vertex = 362.0, 276.0
        c1_d, c1_s, c1_e = _circle_bezier(cx, cy, r_outer)
        c2_d, c2_s, c2_e = _circle_bezier(cx, cy, r_vertex)
        title_lay = layout_single_stroke_latin_arc(
            "SEFER YETZIRAH 231 GATES", cx, cy, 343.0, font_size=14.0,
            start_angle_deg=-90.0, max_coverage=0.44, auto_fit=True, recitation_ref="SY 2:4-5",
        )
        p1_units = [
            {
                "unit_id": "unit_kabbalah_enclosure",
                "label": "231 Gates Outer & Vertex Circles",
                "script": "geometry",
                "writing_direction": "clockwise",
                "unit_tangent_vec": [1.0, 0.0],
                "strokes": [
                    {
                        "seq_id": _nseq(), "d": c1_d, "start_pt": c1_s, "end_pt": c1_e,
                        "stroke_role": "compass_circle", "ductus_provenance": "traditional_algorithmic",
                        "note": "Outer wheel circle", "recitation_ref": "SY 2:4",
                    },
                    {
                        "seq_id": _nseq(), "d": c2_d, "start_pt": c2_s, "end_pt": c2_e,
                        "stroke_role": "compass_circle", "ductus_provenance": "traditional_algorithmic",
                        "note": "22-letter vertex circle", "recitation_ref": "SY 2:4",
                    },
                ],
            },
            {
                "unit_id": "unit_kabbalah_title_arc",
                "label": "Title Arc: SEFER YETZIRAH 231 GATES",
                "script": "latin_hershey",
                "writing_direction": title_lay["writing_direction"],
                "unit_tangent_vec": title_lay["unit_tangent_vec"],
                "arc_center": title_lay["arc_center"],
                "glyph_centers": title_lay["glyph_centers"],
                "strokes": [
                    {
                        "seq_id": _nseq(), "d": s["d"], "start_pt": s["start_pt"], "end_pt": s["end_pt"],
                        "stroke_role": "latin_stroke", "ductus_provenance": "attested_scribal_epigraphic",
                        "note": s["note"], "recitation_ref": "SY 2:4-5",
                    }
                    for s in title_lay["strokes"]
                ],
            },
        ]

        pts = []
        for i in range(22):
            ang = -math.pi / 2.0 + (2.0 * math.pi * i) / 22.0
            pts.append((round(cx + r_vertex * math.cos(ang), 3), round(cy + r_vertex * math.sin(ang), 3)))

        chord_strokes = []
        for i in range(22):
            for j in range(i + 1, 22):
                x1, y1 = pts[i]
                x2, y2 = pts[j]
                chord_strokes.append(
                    {
                        "seq_id": _nseq(),
                        "d": f"M {x1:.3f} {y1:.3f} L {x2:.3f} {y2:.3f}",
                        "start_pt": [x1, y1],
                        "end_pt": [x2, y2],
                        "stroke_role": "gate_chord",
                        "ductus_provenance": "traditional_algorithmic",
                        "note": f"Gate {BASE_22[i]}{BASE_22[j]} ({i+1}-{j+1})",
                        "recitation_ref": "SY 2:4-5",
                    }
                )
        p2_units = [
            {
                "unit_id": "unit_231_gate_chords",
                "label": "Complete Graph K_22 — 231 Gates of Sefer Yetzirah",
                "script": "geometry",
                "writing_direction": "clockwise",
                "unit_tangent_vec": [1.0, 0.0],
                "strokes": chord_strokes,
            }
        ]

        p3_units = []
        r_label_ir = 310.0
        for i, letter in enumerate(BASE_22):
            ang = -math.pi / 2.0 + (2.0 * math.pi * i) / 22.0
            lx = cx + r_label_ir * math.cos(ang)
            ly = cy + r_label_ir * math.sin(ang)
            h_lay = layout_hebrew_stam_word(letter, cx=lx, cy=ly, font_size=18.0)
            p3_units.append(
                {
                    "unit_id": f"unit_hebrew_foundation_{i+1:02d}_{letter}",
                    "label": f"Foundation Letter #{i+1}: {letter}",
                    "script": "hebrew_stam",
                    "writing_direction": h_lay["writing_direction"],
                    "unit_tangent_vec": h_lay["unit_tangent_vec"],
                    "glyph_centers": h_lay["glyph_centers"],
                    "strokes": [
                        {
                            "seq_id": _nseq(),
                            "d": s["d"],
                            "start_pt": s["start_pt"],
                            "end_pt": s["end_pt"],
                            "stroke_role": s["stroke_role"],
                            "ductus_provenance": "attested_scribal_epigraphic",
                            "note": s["note"],
                            "recitation_ref": "SY 2:4",
                        }
                        for s in h_lay["strokes"]
                    ],
                }
            )

        program = {
            "ir_version": "1.0",
            "tradition_id": "kabbalah_sefer_yetzirah",
            "entity_id": entity_id,
            "order_mode": "physical_fabrication_order",
            "canvas": {"width": 800.0, "height": 800.0, "units": "px", "physical_width_mm": 90.0},
            "semantic_plan": {
                "intent_or_tokens": ["Sefer Yetzirah", "231 Gates", "K_22", "22 Hebrew Foundation Letters"],
                "canonical_tables": ["kabbalah_231_gates", "kabbalah_letter_correspondences", "kabbalah_sefer_yetzirah_verses"],
                "foreign_keys": ["SY.2.4", "SY.2.5"],
                "historical_notes": [
                    "Sefer Yetzirah 2:4-5: 22 foundation letters set in a wheel of C(22,2)=231 gates.",
                    "Witness: sefer_yetzirah_pd_hebrew (Mantua 1562 / Warsaw 1884 PD).",
                ],
                "recitation_refs": ["SY 2:4", "SY 2:5"],
            },
            "phases": [
                {
                    "phase_id": "1_wheel_enclosure_and_title",
                    "phase_order": 1,
                    "label": "231 Gates Wheel Enclosure & Title",
                    "ductus_provenance": "traditional_algorithmic",
                    "recitation_refs": ["SY 2:4"],
                    "units": p1_units,
                },
                {
                    "phase_id": "2_complete_graph_231_chords",
                    "phase_order": 2,
                    "label": "231 Gate Chords (Complete Graph K_22)",
                    "ductus_provenance": "traditional_algorithmic",
                    "recitation_refs": ["SY 2:4-5"],
                    "units": p2_units,
                },
                {
                    "phase_id": "3_hebrew_22_foundation_letters",
                    "phase_order": 3,
                    "label": "22 Hebrew STAM Foundation Letters on Perimeter",
                    "ductus_provenance": "attested_scribal_epigraphic",
                    "recitation_refs": ["SY 2:2", "SY 2:4"],
                    "units": p3_units,
                },
            ],
        }
    elif diagram_type == "shem_72_wheel":
        rows = _load_shem_72_rows(sqlite_path)
        r_outer, r_mid, r_inner = 360.0, 272.0, 182.0
        circles = [_circle_bezier(cx, cy, r) for r in (r_outer, r_mid, r_inner)]
        title_lay = layout_single_stroke_latin_arc(
            "SHEM HAMEPHORASH 72 NAMES", cx, cy, 148.0, font_size=12.5,
            start_angle_deg=-90.0, max_coverage=0.58, auto_fit=True, recitation_ref="Exod.14.19-21",
        )
        p1_units = [
            {
                "unit_id": "unit_shem_72_circles",
                "label": "72 Shem HaMephorash Concentric Wheel Rings",
                "script": "geometry",
                "writing_direction": "clockwise",
                "unit_tangent_vec": [1.0, 0.0],
                "strokes": [
                    {
                        "seq_id": _nseq(), "d": cd, "start_pt": cs, "end_pt": ce,
                        "stroke_role": "compass_circle", "ductus_provenance": "traditional_algorithmic",
                        "note": f"Wheel ring {idx+1}", "recitation_ref": "Exod.14.19-21",
                    }
                    for idx, (cd, cs, ce) in enumerate(circles)
                ],
            },
            {
                "unit_id": "unit_shem_72_title_arc",
                "label": "Title Arc: SHEM HAMEPHORASH 72 NAMES",
                "script": "latin_hershey",
                "writing_direction": title_lay["writing_direction"],
                "unit_tangent_vec": title_lay["unit_tangent_vec"],
                "arc_center": title_lay["arc_center"],
                "glyph_centers": title_lay["glyph_centers"],
                "strokes": [
                    {
                        "seq_id": _nseq(), "d": s["d"], "start_pt": s["start_pt"], "end_pt": s["end_pt"],
                        "stroke_role": "latin_stroke", "ductus_provenance": "attested_scribal_epigraphic",
                        "note": s["note"], "recitation_ref": "Exod.14.19-21",
                    }
                    for s in title_lay["strokes"]
                ],
            },
        ]
        spoke_strokes = []
        for i in range(72):
            ang = -math.pi / 2.0 + (2.0 * math.pi * i) / 72.0
            x1 = round(cx + r_inner * math.cos(ang), 3)
            y1 = round(cy + r_inner * math.sin(ang), 3)
            x2 = round(cx + r_outer * math.cos(ang), 3)
            y2 = round(cy + r_outer * math.sin(ang), 3)
            label = rows[i]["orthographic_triplet"] if i < len(rows) else f"#{i+1}"
            spoke_strokes.append(
                {
                    "seq_id": _nseq(),
                    "d": f"M {x1:.3f} {y1:.3f} L {x2:.3f} {y2:.3f}",
                    "start_pt": [x1, y1],
                    "end_pt": [x2, y2],
                    "stroke_role": "frame_line",
                    "ductus_provenance": "traditional_algorithmic",
                    "note": f"Sector #{i+1} divider ({label})",
                    "recitation_ref": "Exod.14.19-21",
                }
            )
        p2_units = [
            {
                "unit_id": "unit_shem_72_spokes",
                "label": "72 Radial Sector Dividers",
                "script": "geometry",
                "writing_direction": "clockwise",
                "unit_tangent_vec": [1.0, 0.0],
                "strokes": spoke_strokes,
            }
        ]

        p3_shem_units = []
        for i, row in enumerate(rows):
            ang = -math.pi / 2.0 + (2.0 * math.pi * (i + 0.5)) / 72.0
            rx_h = cx + 316.0 * math.cos(ang)
            ry_h = cy + 316.0 * math.sin(ang)
            triplet = row["orthographic_triplet"]
            p_osis = row["psalm_osis_id"]
            h_lay = layout_hebrew_stam_word(triplet, cx=rx_h, cy=ry_h, font_size=7.0)
            p3_shem_units.append(
                {
                    "unit_id": f"unit_shem_72_{row['name_index']:02d}",
                    "label": f"Shem #{row['name_index']:02d}: {triplet} ({row['latin_transliteration']})",
                    "script": "hebrew_stam",
                    "writing_direction": h_lay["writing_direction"],
                    "unit_tangent_vec": h_lay["unit_tangent_vec"],
                    "glyph_centers": h_lay["glyph_centers"],
                    "strokes": [
                        {
                            "seq_id": _nseq(),
                            "d": s["d"],
                            "start_pt": s["start_pt"],
                            "end_pt": s["end_pt"],
                            "stroke_role": s["stroke_role"],
                            "ductus_provenance": "attested_scribal_epigraphic",
                            "note": f"Shem #{row['name_index']:02d} {s['note']}",
                            "recitation_ref": p_osis,
                        }
                        for s in h_lay["strokes"]
                    ],
                }
            )
        program = {
            "ir_version": "1.0",
            "tradition_id": "kabbalah_sefer_yetzirah",
            "entity_id": entity_id,
            "order_mode": "physical_fabrication_order",
            "canvas": {"width": 800.0, "height": 800.0, "units": "px", "physical_width_mm": 90.0},
            "semantic_plan": {
                "intent_or_tokens": ["Shem HaMephorash", "72 Three-Letter Names", "Exod.14.19-21"],
                "canonical_tables": ["kabbalah_shem_72_names", "hebrew_verses"],
                "foreign_keys": ["Exod.14.19", "Exod.14.20", "Exod.14.21"],
                "historical_notes": [
                    "72 three-letter names derived deterministically via boustrophedon from WLC Exod.14.19-21.",
                    "Strictly distinguishes primary 3-letter WLC triplets from later 5-letter angelic expansions.",
                ],
                "recitation_refs": ["Exod.14.19", "Exod.14.20", "Exod.14.21"],
            },
            "phases": [
                {
                    "phase_id": "1_wheel_rings_and_title",
                    "phase_order": 1,
                    "label": "Concentric Wheel Rings & Title",
                    "ductus_provenance": "traditional_algorithmic",
                    "recitation_refs": ["Exod.14.19-21"],
                    "units": p1_units,
                },
                {
                    "phase_id": "2_radial_72_sectors",
                    "phase_order": 2,
                    "label": "72 Radial Sector Dividers",
                    "ductus_provenance": "traditional_algorithmic",
                    "recitation_refs": ["Exod.14.19-21"],
                    "units": p2_units,
                },
                *(
                    [
                        {
                            "phase_id": "3_shem_72_hebrew_triplets",
                            "phase_order": 3,
                            "label": "72 Three-Letter Shem HaMephorash Hebrew STAM Names",
                            "ductus_provenance": "attested_scribal_epigraphic",
                            "recitation_refs": ["Exod.14.19-21"],
                            "units": p3_shem_units,
                        }
                    ]
                    if p3_shem_units
                    else []
                ),
            ],
        }
    else:
        # Three historical Etz Chaim Tree of Life topologies: tree_of_life_gra, tree_of_life_ari, tree_of_life_kircher_1652
        tmeta = TREE_TOPOLOGY_META[diagram_type]
        sephiroth, tree_paths = _load_tree_of_life_data(sqlite_path)
        centers, channels = _compute_tree_geometry(sephiroth, tree_paths, diagram_type)
        r_outer, r_inner_rim, r_seph = 364.0, 354.0, 30.0

        c_out_d, c_out_s, c_out_e = _circle_bezier(cx, cy, r_outer)
        c_in_d, c_in_s, c_in_e = _circle_bezier(cx, cy, r_inner_rim)
        title_lay = layout_single_stroke_latin_arc(
            tmeta["title_arc"], cx, cy, 336.0, font_size=12.5,
            start_angle_deg=-90.0, max_coverage=0.46, auto_fit=True, recitation_ref="SY 1:1-2",
        )
        p1_units = [
            {
                "unit_id": "unit_tree_enclosure_and_pillars",
                "label": "Etz Chaim Medallion Frame & Three Pillars Axis",
                "script": "geometry",
                "writing_direction": "clockwise",
                "unit_tangent_vec": [1.0, 0.0],
                "strokes": [
                    {
                        "seq_id": _nseq(), "d": c_out_d, "start_pt": c_out_s, "end_pt": c_out_e,
                        "stroke_role": "compass_circle", "ductus_provenance": "traditional_algorithmic",
                        "note": "Outer medallion rim", "recitation_ref": "SY 1:1",
                    },
                    {
                        "seq_id": _nseq(), "d": c_in_d, "start_pt": c_in_s, "end_pt": c_in_e,
                        "stroke_role": "compass_circle", "ductus_provenance": "traditional_algorithmic",
                        "note": "Inner medallion rim", "recitation_ref": "SY 1:1",
                    },
                ],
            },
            {
                "unit_id": "unit_tree_title_arc",
                "label": f"Title Arc: {tmeta['title_arc']}",
                "script": "latin_hershey",
                "writing_direction": title_lay["writing_direction"],
                "unit_tangent_vec": title_lay["unit_tangent_vec"],
                "arc_center": title_lay["arc_center"],
                "glyph_centers": title_lay["glyph_centers"],
                "strokes": [
                    {
                        "seq_id": _nseq(), "d": s["d"], "start_pt": s["start_pt"], "end_pt": s["end_pt"],
                        "stroke_role": "latin_stroke", "ductus_provenance": "attested_scribal_epigraphic",
                        "note": s["note"], "recitation_ref": "SY 1:1-2",
                    }
                    for s in title_lay["strokes"]
                ],
            },
        ]

        # Phase 2: All 22 double-line channels (tree_path_channel) first, then 22 Hebrew STAM letters
        channel_strokes = []
        for ch_info in channels:
            pnum = ch_info["path_number_32"]
            hlet = ch_info["hebrew_letter"]
            u, v = ch_info["from_sephirah"], ch_info["to_sephirah"]
            (r1s, r1e), (r2s, r2e) = ch_info["rail_a"], ch_info["rail_b"]
            channel_strokes.append(
                {
                    "seq_id": _nseq(),
                    "d": f"M {r1s[0]:.3f} {r1s[1]:.3f} L {r1e[0]:.3f} {r1e[1]:.3f}",
                    "start_pt": r1s,
                    "end_pt": r1e,
                    "stroke_role": "tree_path_channel",
                    "ductus_provenance": "traditional_algorithmic",
                    "note": f"Path {pnum} ({hlet}) rail A: Sephirah {u}->{v}",
                    "recitation_ref": "SY 1:2",
                }
            )
            channel_strokes.append(
                {
                    "seq_id": _nseq(),
                    "d": f"M {r2s[0]:.3f} {r2s[1]:.3f} L {r2e[0]:.3f} {r2e[1]:.3f}",
                    "start_pt": r2s,
                    "end_pt": r2e,
                    "stroke_role": "tree_path_channel",
                    "ductus_provenance": "traditional_algorithmic",
                    "note": f"Path {pnum} ({hlet}) rail B: Sephirah {u}->{v}",
                    "recitation_ref": "SY 1:2",
                }
            )

        p2_letter_units = []
        for ch_info in channels:
            pnum = ch_info["path_number_32"]
            hlet = ch_info["hebrew_letter"]
            u, v = ch_info["from_sephirah"], ch_info["to_sephirah"]
            lx, ly = ch_info["label_pt"]
            h_lay = layout_hebrew_stam_word(hlet, cx=lx, cy=ly, font_size=12.0)
            p2_letter_units.append(
                {
                    "unit_id": f"unit_tree_path_{pnum:02d}_{hlet}",
                    "label": f"Path #{pnum} ({u}->{v}): {hlet}",
                    "script": "hebrew_stam",
                    "writing_direction": h_lay["writing_direction"],
                    "unit_tangent_vec": h_lay["unit_tangent_vec"],
                    "glyph_centers": h_lay["glyph_centers"],
                    "strokes": [
                        {
                            "seq_id": _nseq(),
                            "d": s["d"],
                            "start_pt": s["start_pt"],
                            "end_pt": s["end_pt"],
                            "stroke_role": s["stroke_role"],
                            "ductus_provenance": "attested_scribal_epigraphic",
                            "note": f"Path {pnum} ({hlet}) {s['note']}",
                            "recitation_ref": "SY 1:2",
                        }
                        for s in h_lay["strokes"]
                    ],
                }
            )

        p2_units = [
            {
                "unit_id": "unit_tree_22_double_channels",
                "label": f"22 Double-Line Channels ({diagram_type})",
                "script": "geometry",
                "writing_direction": "top_to_bottom",
                "unit_tangent_vec": [0.0, 1.0],
                "strokes": channel_strokes,
            },
            *p2_letter_units,
        ]

        # Phase 3: 10 Sephiroth circles (sephirah_circle) & Hebrew STAM names in emanation order 1 -> 10
        p3_units = []
        for sn in range(1, 11):
            sx, sy, s_rec = centers[sn]
            sc_out_d, sc_out_s, sc_out_e = _circle_bezier(sx, sy, r_seph)
            sc_in_d, sc_in_s, sc_in_e = _circle_bezier(sx, sy, r_seph - 3.5)
            s_ref = s_rec.get("sy_verse_ref", "SY.1.2")
            p3_units.append(
                {
                    "unit_id": f"unit_sephirah_{sn:02d}_ring",
                    "label": f"Sephirah #{sn} Circle: {s_rec['latin_transliteration']}",
                    "script": "geometry",
                    "writing_direction": "clockwise",
                    "unit_tangent_vec": [1.0, 0.0],
                    "strokes": [
                        {
                            "seq_id": _nseq(),
                            "d": sc_out_d,
                            "start_pt": sc_out_s,
                            "end_pt": sc_out_e,
                            "stroke_role": "sephirah_circle",
                            "ductus_provenance": "traditional_algorithmic",
                            "note": f"Sephirah #{sn} ({s_rec['latin_transliteration']}) outer circle",
                            "recitation_ref": s_ref,
                        },
                        {
                            "seq_id": _nseq(),
                            "d": sc_in_d,
                            "start_pt": sc_in_s,
                            "end_pt": sc_in_e,
                            "stroke_role": "sephirah_circle",
                            "ductus_provenance": "traditional_algorithmic",
                            "note": f"Sephirah #{sn} ({s_rec['latin_transliteration']}) inner circle",
                            "recitation_ref": s_ref,
                        },
                    ],
                }
            )
            h_name = s_rec["hebrew_name"]
            h_lay = layout_hebrew_stam_word(h_name, cx=sx, cy=sy, font_size=9.2)
            p3_units.append(
                {
                    "unit_id": f"unit_sephirah_{sn:02d}_hebrew",
                    "label": f"Sephirah #{sn} Name: {h_name} ({s_rec['latin_transliteration']})",
                    "script": "hebrew_stam",
                    "writing_direction": h_lay["writing_direction"],
                    "unit_tangent_vec": h_lay["unit_tangent_vec"],
                    "glyph_centers": h_lay["glyph_centers"],
                    "strokes": [
                        {
                            "seq_id": _nseq(),
                            "d": s["d"],
                            "start_pt": s["start_pt"],
                            "end_pt": s["end_pt"],
                            "stroke_role": s["stroke_role"],
                            "ductus_provenance": "attested_scribal_epigraphic",
                            "note": f"Sephirah #{sn} {s['note']}",
                            "recitation_ref": s_ref,
                        }
                        for s in h_lay["strokes"]
                    ],
                }
            )

        program = {
            "ir_version": "1.0",
            "tradition_id": "kabbalah_sefer_yetzirah",
            "entity_id": entity_id,
            "order_mode": "physical_fabrication_order",
            "canvas": {"width": 800.0, "height": 800.0, "units": "px", "physical_width_mm": 90.0},
            "semantic_plan": {
                "intent_or_tokens": ["Etz Chaim", "Tree of Life", diagram_type, "10 Sephiroth", "22 Paths"],
                "canonical_tables": ["kabbalah_sephiroth_10", "kabbalah_tree_paths_22", "kabbalah_sefer_yetzirah_verses"],
                "foreign_keys": ["SY.1.1", "SY.1.2", "SY.1.9", "SY.1.14"],
                "historical_notes": [
                    f"Classical Etz Chaim 32 Paths of Wisdom (10 Sephiroth + 22 letter-channels) rendered under {diagram_type}.",
                    f"Primary source locator: {tmeta['locator']}.",
                ],
                "recitation_refs": ["SY 1:1", "SY 1:2"],
            },
            "phases": [
                {
                    "phase_id": "1_medallion_enclosure_and_title",
                    "phase_order": 1,
                    "label": "Medallion Enclosure & Topology Title Arc",
                    "ductus_provenance": "traditional_algorithmic",
                    "recitation_refs": ["SY 1:1"],
                    "units": p1_units,
                },
                {
                    "phase_id": "2_twenty_two_tree_channels_and_letters",
                    "phase_order": 2,
                    "label": "22 Double-Line Channels & Hebrew STAM Path Letters",
                    "ductus_provenance": "traditional_algorithmic",
                    "recitation_refs": ["SY 1:2"],
                    "units": p2_units,
                },
                {
                    "phase_id": "3_ten_sephiroth_emanation_1_to_10",
                    "phase_order": 3,
                    "label": "10 Sephiroth Circles & Hebrew Names in Emanation Order (1->10)",
                    "ductus_provenance": "traditional_algorithmic",
                    "recitation_refs": ["SY 1:9-14"],
                    "units": p3_units,
                },
            ],
        }

    validate_stroke_program(program)
    return program


def render_kabbalah_diagram(
    sqlite_path: Path,
    diagram_type: str = "231_gates_k22",
    out_dir: Path = DEFAULT_OUT_DIR,
    outline_text: bool = True,
    theme: str = "wax_parchment",
    emit_stroke_ir: bool = False,
    use_param_hash_filename: bool = False,
) -> dict[str, Any]:
    if diagram_type not in DIAGRAM_ENTITY_MAP:
        raise ValueError(f"Unsupported Kabbalah diagram_type: {diagram_type!r}")
    if theme not in ("wax_parchment", "monochrome_etch"):
        raise ValueError(f"Unsupported theme: {theme!r}")

    entity_id = DIAGRAM_ENTITY_MAP[diagram_type]
    out_dir.mkdir(parents=True, exist_ok=True)
    base_slug = entity_id.replace(":", "_")
    if use_param_hash_filename:
        h8 = hashlib.sha256(f"{diagram_type}|{theme}|{bool(outline_text)}".encode("utf-8")).hexdigest()[:8]
        slug = f"{base_slug}_{h8}{'_outlined' if outline_text else ''}"
    else:
        slug = base_slug
    svg_path = out_dir / f"{slug}.svg"
    audit_path = out_dir / f"{slug}.audit.json"

    if theme == "monochrome_etch":
        bg, ink, accent, muted, chord_col = "#ffffff", "#111111", "#111111", "#333333", "#444444"
    else:
        bg, ink, accent, muted, chord_col = "#f8f4e8", "#1b140d", "#1e3a5f", "#5a4e3c", "#8c6d46"

    cx, cy = 400.0, 400.0
    if diagram_type == "231_gates_k22":
        witness_id = "sefer_yetzirah_pd_hebrew"
    elif diagram_type == "shem_72_wheel":
        witness_id = "openscriptures_morphhb_wlc"
    else:
        witness_id = TREE_TOPOLOGY_META[diagram_type]["witness_id"]

    parts: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 800" width="800" height="800" '
        f'data-entity-id="{escape(entity_id)}" data-tradition="kabbalah_sefer_yetzirah" '
        f'data-witness-id="{escape(witness_id)}" data-theme="{theme}" '
        f'data-outlined="{str(bool(outline_text)).lower()}">',
        f'  <rect x="0" y="0" width="800" height="800" fill="{bg}" data-role="canvas_background" />',
    ]

    font_manifest_sha256: str | None = None
    shape_arc = shape_lin = None
    if outline_text:
        from mcp_server.engines.svg_text_outliner import (
            get_font_manifest_sha256,
            shape_and_outline_arc,
            shape_and_outline_linear,
        )
        font_manifest_sha256 = get_font_manifest_sha256()
        shape_arc = shape_and_outline_arc
        shape_lin = shape_and_outline_linear

    def _emit_linear_text(text: str, script: str, font_size: float, x: float, y: float, fill: str, role: str, bold: bool = False) -> None:
        if outline_text and shape_lin is not None:
            res = shape_lin(text, script=script, font_size=font_size, x=x, y=y, anchor="middle", bold=bold)
            parts.append(f'  <g data-role="{role}" data-script="{script}" data-label-note="{escape(text)}"><path d="{res["d"]}" fill="{fill}" /></g>')
        else:
            parts.append(
                f'  <text x="{x:.2f}" y="{y:.2f}" text-anchor="middle" dominant-baseline="central" '
                f'font-size="{font_size}" fill="{fill}" data-role="{role}" data-script="{script}">{escape(text)}</text>'
            )

    if diagram_type == "231_gates_k22":
        r_outer, r_label, r_vertex = 362.0, 310.0, 276.0
        parts.append('  <g data-role="kabbalah_wheel_frame" data-script="geometry">')
        parts.append(f'    <circle cx="{cx}" cy="{cy}" r="{r_outer}" fill="none" stroke="{ink}" stroke-width="3.6" />')
        parts.append(f'    <circle cx="{cx}" cy="{cy}" r="{r_outer - 7}" fill="none" stroke="{accent}" stroke-width="1.2" />')
        parts.append(f'    <circle cx="{cx}" cy="{cy}" r="{r_vertex}" fill="none" stroke="{ink}" stroke-width="2.4" />')
        parts.append('  </g>')

        pts = []
        for i in range(22):
            ang = -math.pi / 2.0 + (2.0 * math.pi * i) / 22.0
            pts.append((cx + r_vertex * math.cos(ang), cy + r_vertex * math.sin(ang)))

        parts.append('  <g data-role="kabbalah_231_chords" data-script="geometry">')
        for i in range(22):
            for j in range(i + 1, 22):
                parts.append(
                    f'    <line x1="{pts[i][0]:.2f}" y1="{pts[i][1]:.2f}" x2="{pts[j][0]:.2f}" y2="{pts[j][1]:.2f}" '
                    f'stroke="{chord_col}" stroke-width="0.75" stroke-opacity="0.62" />'
                )
        parts.append('  </g>')

        parts.append('  <g data-role="kabbalah_22_nodes" data-script="geometry">')
        for i, (vx, vy) in enumerate(pts):
            parts.append(f'    <circle cx="{vx:.2f}" cy="{vy:.2f}" r="4.0" fill="{accent}" stroke="{ink}" stroke-width="1.0" />')
        parts.append('  </g>')

        for i, letter in enumerate(BASE_22):
            ang = -math.pi / 2.0 + (2.0 * math.pi * i) / 22.0
            lx = cx + r_label * math.cos(ang)
            ly = cy + r_label * math.sin(ang)
            _emit_linear_text(letter, "hebrew", 22.0, lx, ly, ink, f"letter_node_{i+1}", bold=True)

        if outline_text and shape_arc is not None:
            top_arc = shape_arc("SEFER YETZIRAH — 231 GATES (K22)", script="latin", font_size=15.0, cx=cx, cy=cy, radius=342.0, start_angle_deg=-90.0, bold=True, rtl=False, max_coverage=0.45, auto_fit=True)
            parts.append(f'  <g data-role="kabbalah_title_arc" data-script="latin"><path d="{top_arc["d"]}" fill="{ink}" /></g>')
        else:
            _emit_linear_text("SEFER YETZIRAH — 231 GATES (K22)", "latin", 16.0, cx, 26.0, ink, "kabbalah_title")

        footer = f"{entity_id} | {witness_id} | C(22,2)=231 Gates"
        _emit_linear_text(footer, "mono", 10.5, cx, 784.0, muted, "kabbalah_footer")
        meta_extra = {"vertex_count": 22, "chord_count": 231}
    elif diagram_type == "shem_72_wheel":
        rows = _load_shem_72_rows(sqlite_path)
        r_outer, r_mid, r_inner = 360.0, 272.0, 182.0
        parts.append('  <g data-role="shem_72_wheel_frame" data-script="geometry">')
        parts.append(f'    <circle cx="{cx}" cy="{cy}" r="{r_outer}" fill="none" stroke="{ink}" stroke-width="3.6" />')
        parts.append(f'    <circle cx="{cx}" cy="{cy}" r="{r_mid}" fill="none" stroke="{accent}" stroke-width="1.6" />')
        parts.append(f'    <circle cx="{cx}" cy="{cy}" r="{r_inner}" fill="none" stroke="{ink}" stroke-width="2.6" />')
        parts.append(f'    <circle cx="{cx}" cy="{cy}" r="96.0" fill="none" stroke="{accent}" stroke-width="1.2" stroke-dasharray="4 3" />')
        for i in range(72):
            ang = -math.pi / 2.0 + (2.0 * math.pi * i) / 72.0
            x1, y1 = cx + r_inner * math.cos(ang), cy + r_inner * math.sin(ang)
            x2, y2 = cx + r_outer * math.cos(ang), cy + r_outer * math.sin(ang)
            parts.append(f'    <line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke="{chord_col}" stroke-width="0.9" />')
        parts.append('  </g>')

        for i, row in enumerate(rows):
            ang = -math.pi / 2.0 + (2.0 * math.pi * (i + 0.5)) / 72.0
            rx_h = cx + 316.0 * math.cos(ang)
            ry_h = cy + 316.0 * math.sin(ang)
            rx_n = cx + 228.0 * math.cos(ang)
            ry_n = cy + 228.0 * math.sin(ang)
            _emit_linear_text(row["orthographic_triplet"], "hebrew", 11.0, rx_h, ry_h, ink, f"shem_triplet_{i+1}", bold=True)
            _emit_linear_text(str(row["name_index"]), "mono", 8.0, rx_n, ry_n, accent, f"shem_idx_{i+1}")

        _emit_linear_text("72 SHEM HAMEPHORASH", "latin", 15.0, cx, cy - 22.0, ink, "shem_center_title", bold=True)
        _emit_linear_text("WLC EXOD. 14:19-21", "mono", 11.0, cx, cy + 4.0, accent, "shem_center_ref")
        _emit_linear_text("BOUSTROPHEDON 3-LETTER", "mono", 9.5, cx, cy + 24.0, muted, "shem_center_sub")
        footer = f"{entity_id} | {witness_id} | {len(rows)} Names"
        _emit_linear_text(footer, "mono", 10.5, cx, 784.0, muted, "kabbalah_footer")
        meta_extra = {"shem_72_count": len(rows)}
    else:
        # Three historical Etz Chaim Tree of Life topologies
        tmeta = TREE_TOPOLOGY_META[diagram_type]
        sephiroth, tree_paths = _load_tree_of_life_data(sqlite_path)
        centers, channels = _compute_tree_geometry(sephiroth, tree_paths, diagram_type)
        r_outer, r_inner_rim, r_seph = 364.0, 354.0, 30.0

        parts.append('  <g data-role="kabbalah_wheel_frame" data-script="geometry">')
        parts.append(f'    <circle cx="{cx}" cy="{cy}" r="{r_outer}" fill="none" stroke="{ink}" stroke-width="3.6" />')
        parts.append(f'    <circle cx="{cx}" cy="{cy}" r="{r_inner_rim}" fill="none" stroke="{accent}" stroke-width="1.4" />')
        parts.append('  </g>')

        # 22 Double-line channels
        parts.append('  <g data-role="tree_of_life_channels_22" data-script="geometry">')
        for ch_info in channels:
            (r1s, r1e), (r2s, r2e) = ch_info["rail_a"], ch_info["rail_b"]
            pnum = ch_info["path_number_32"]
            parts.append(
                f'    <line x1="{r1s[0]:.2f}" y1="{r1s[1]:.2f}" x2="{r1e[0]:.2f}" y2="{r1e[1]:.2f}" '
                f'stroke="{chord_col}" stroke-width="1.5" data-path-number="{pnum}" />'
            )
            parts.append(
                f'    <line x1="{r2s[0]:.2f}" y1="{r2s[1]:.2f}" x2="{r2e[0]:.2f}" y2="{r2e[1]:.2f}" '
                f'stroke="{chord_col}" stroke-width="1.5" data-path-number="{pnum}" />'
            )
        parts.append('  </g>')

        # 22 Hebrew channel letters
        for ch_info in channels:
            lx, ly = ch_info["label_pt"]
            pnum = ch_info["path_number_32"]
            _emit_linear_text(ch_info["hebrew_letter"], "hebrew", 15.0, lx, ly, accent, f"tree_path_letter_{pnum}", bold=True)

        # 10 Sephiroth circles (1 -> 10) + Hebrew names
        parts.append('  <g data-role="tree_of_life_sephiroth_10" data-script="geometry">')
        for sn in range(1, 11):
            sx, sy, _ = centers[sn]
            parts.append(f'    <circle cx="{sx:.2f}" cy="{sy:.2f}" r="{r_seph:.2f}" fill="{bg}" stroke="{ink}" stroke-width="2.6" />')
            parts.append(f'    <circle cx="{sx:.2f}" cy="{sy:.2f}" r="{r_seph - 3.8:.2f}" fill="none" stroke="{accent}" stroke-width="1.1" />')
        parts.append('  </g>')

        for sn in range(1, 11):
            sx, sy, s_rec = centers[sn]
            _emit_linear_text(s_rec["hebrew_name"], "hebrew", 13.5, sx, sy - 4.0, ink, f"sephirah_hebrew_{sn}", bold=True)
            _emit_linear_text(str(sn), "mono", 9.0, sx, sy + 13.0, muted, f"sephirah_num_{sn}")

        if outline_text and shape_arc is not None:
            top_arc = shape_arc(tmeta["title_arc"], script="latin", font_size=13.5, cx=cx, cy=cy, radius=336.0, start_angle_deg=-90.0, bold=True, rtl=False, max_coverage=0.46, auto_fit=True)
            parts.append(f'  <g data-role="kabbalah_title_arc" data-script="latin"><path d="{top_arc["d"]}" fill="{ink}" /></g>')
        else:
            _emit_linear_text(tmeta["title_arc"], "latin", 15.0, cx, 26.0, ink, "kabbalah_title")

        footer = f"{entity_id} | {witness_id} | 10 Sephiroth + 22 Paths"
        _emit_linear_text(footer, "mono", 10.5, cx, 784.0, muted, "kabbalah_footer")
        meta_extra = {
            "sephiroth_count": 10,
            "tree_paths_count": 22,
            "locator": tmeta["locator"],
        }

    parts.append("</svg>")
    svg_text = "\n".join(parts) + "\n"
    if outline_text and "<text" in svg_text:
        raise RuntimeError(f"Outline mode violation: <text> detected in {svg_path.name}")

    svg_path.write_text(svg_text, encoding="utf-8")
    svg_sha = hashlib.sha256(svg_text.encode("utf-8")).hexdigest()

    stroke_ir_path: Path | None = None
    stroke_ir_summary: dict[str, Any] | None = None
    if emit_stroke_ir:
        prog = compile_kabbalah_stroke_program(sqlite_path, diagram_type=diagram_type)
        stroke_ir_path = out_dir / f"{slug}.strokes.json"
        stroke_ir_path.write_text(json.dumps(prog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        total_strokes = sum(len(u["strokes"]) for p in prog["phases"] for u in p["units"])
        stroke_ir_summary = {"path": str(stroke_ir_path), "phases": len(prog["phases"]), "total_strokes": total_strokes}

    audit = {
        "entity_id": entity_id,
        "tradition_id": "kabbalah_sefer_yetzirah",
        "diagram_type": diagram_type,
        "witness_id": witness_id,
        "theme": theme,
        "outlined": bool(outline_text),
        "text_mode": "outlined" if outline_text else "text",
        "text_element_count": svg_text.count("<text"),
        "text_tag_count": svg_text.count("<text"),
        "text_bboxes": [],
        "arc_coverage_ratio": 0.0,
        "svg_sha256": svg_sha,
        "font_manifest_sha256": font_manifest_sha256,
        **meta_extra,
    }
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "entity_id": entity_id,
        "svg_path": str(svg_path),
        "audit_path": str(audit_path),
        "svg_sha256": svg_sha,
        "stroke_ir": stroke_ir_summary,
    }


def run_self_test(sqlite_path: Path | None = None, require_outline: bool = False) -> None:
    target_db = sqlite_path if sqlite_path is not None else DEFAULT_SQLITE
    has_uharfbuzz = importlib.util.find_spec("uharfbuzz") is not None
    use_outline = True if require_outline else has_uharfbuzz
    tree_shas: dict[str, str] = {}
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        for dtype in DIAGRAM_ENTITY_MAP:
            res = render_kabbalah_diagram(
                target_db, diagram_type=dtype, out_dir=td_path,
                outline_text=use_outline, theme="wax_parchment", emit_stroke_ir=True,
            )
            svg_txt = Path(res["svg_path"]).read_text(encoding="utf-8")
            assert "<svg" in svg_txt and "</svg>" in svg_txt, f"Invalid SVG XML in {dtype}"
            if use_outline:
                assert "<text" not in svg_txt, f"Unexpected <text> in {dtype}"
            assert res["stroke_ir"] is not None and res["stroke_ir"]["total_strokes"] > 0
            ir = json.loads(Path(res["stroke_ir"]["path"]).read_text(encoding="utf-8"))
            if dtype == "231_gates_k22":
                chord_cnt = sum(1 for p in ir["phases"] for u in p["units"] for s in u["strokes"] if s["stroke_role"] == "gate_chord")
                assert chord_cnt == 231, f"Expected 231 gate_chords, got {chord_cnt}"
            elif dtype in TREE_TOPOLOGY_META:
                tree_shas[dtype] = res["svg_sha256"]
                ch_cnt = sum(1 for p in ir["phases"] for u in p["units"] for s in u["strokes"] if s["stroke_role"] == "tree_path_channel")
                sp_cnt = sum(1 for p in ir["phases"] for u in p["units"] for s in u["strokes"] if s["stroke_role"] == "sephirah_circle")
                assert ch_cnt == 44, f"Expected 44 tree_path_channel rails (22 double channels) in {dtype}, got {ch_cnt}"
                assert sp_cnt == 20, f"Expected 20 sephirah_circle rings (10 double circles) in {dtype}, got {sp_cnt}"
    assert len(set(tree_shas.values())) == 3, f"Expected 3 distinct Tree of Life SVGs across Gra/Ari/Kircher, got {tree_shas}"
    mode_tag = "outlined (0 <text>)" if use_outline else "fallback text-mode (no uharfbuzz)"
    print(f"[PASS] render_kabbalah_svg 自检通过 ({mode_tag}, 5 图版含三传本生命之树 & Stroke-IR 校验通过)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Render Classical Kabbalah SVGs & Stroke-IR (v6.0.0)")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument(
        "--diagram",
        choices=["231_gates_k22", "shem_72_wheel", "tree_of_life_gra", "tree_of_life_ari", "tree_of_life_kircher_1652", "all", "all_5"],
        default="all",
    )
    parser.add_argument("--theme", choices=["wax_parchment", "monochrome_etch"], default="wax_parchment")
    parser.add_argument("--outline-text", action="store_true")
    parser.add_argument("--emit-stroke-ir", action="store_true")
    parser.add_argument("--require-outline", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        run_self_test(args.sqlite, require_outline=args.require_outline)
        return

    if args.diagram == "all":
        # Preserve frozen 2-plate visual baseline in dist/svg_kabbalah/!
        targets = ["231_gates_k22", "shem_72_wheel"]
    elif args.diagram == "all_5":
        targets = list(DIAGRAM_ENTITY_MAP.keys())
    else:
        targets = [args.diagram]

    for dt in targets:
        res = render_kabbalah_diagram(
            args.sqlite, diagram_type=dt, out_dir=args.out_dir,
            outline_text=args.outline_text, theme=args.theme, emit_stroke_ir=args.emit_stroke_ir,
        )
        print(f"[OK] {res['entity_id']} -> {res['svg_path']} (sha256={res['svg_sha256'][:12]})")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[KABBALAH RENDER FAILED] {exc}", file=sys.stderr)
        sys.exit(1)
