#!/usr/bin/env python3
"""
确定性中世纪土占术矢量与单线笔顺渲染器（medieval_geomancy，v5.0.0 / 2.0.0）。

支持 3 种确定性图版：
  - shield_chart (geomancy:shield_chart): 15 宫盾形图（4 母 + 4 女 + 4 侄 + 2 证人 + 1 裁判官）
  - house_chart (geomancy:house_chart): 文艺复兴传统方形十二宫图（含中庭裁判官摘要）
  - figures_16_reference (geomancy:figures_16_reference): 16 卦象 4×4 权威对照图版

特性：
  - 单线笔顺复用 mcp_server.engines.ductus_glyphs.layout_geomantic_figure（geomantic_dot + geomantic_frame）；
  - outline_text=True 时零 <text> 节点；
  - 完整支持 emit_stroke_ir=True 与 compile_geomancy_stroke_program()，通过 validate_stroke_program() 强校验。
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
import tempfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp_server.engines.ductus_glyphs import GEOMANCY_16_ROWS, layout_geomantic_figure
from mcp_server.geomancy_engine import cast_geomantic_chart

_DEFAULT_BASE_DIR = ROOT if (ROOT / "pyproject.toml").is_file() else Path.cwd()
DEFAULT_SQLITE = _DEFAULT_BASE_DIR / "dist" / "canon.sqlite"
DEFAULT_OUT_DIR = ROOT / "dist" / "svg_geomancy"

DIAGRAM_ENTITY_MAP = {
    "shield_chart": "geomancy:shield_chart",
    "house_chart": "geomancy:house_chart",
    "figures_16_reference": "geomancy:figures_16_reference",
}

DEFAULT_DEMO_MOTHERS = ["fortuna_major", "acquisitio", "via", "puella"]


def _rect_strokes(x: float, y: float, w: float, h: float) -> list[tuple[str, list[float], list[float]]]:
    x2, y2 = round(x + w, 3), round(y + h, 3)
    x, y = round(x, 3), round(y, 3)
    return [
        (f"M {x:.3f} {y:.3f} L {x2:.3f} {y:.3f}", [x, y], [x2, y]),
        (f"M {x2:.3f} {y:.3f} L {x2:.3f} {y2:.3f}", [x2, y], [x2, y2]),
        (f"M {x2:.3f} {y2:.3f} L {x:.3f} {y2:.3f}", [x2, y2], [x, y2]),
        (f"M {x:.3f} {y2:.3f} L {x:.3f} {y:.3f}", [x, y2], [x, y]),
    ]


def _draw_svg_dots(slug: str, cx: float, cy: float, box_w: float, box_h: float, fill: str, stroke: str) -> list[str]:
    rows = GEOMANCY_16_ROWS[slug]
    dot_r = min(box_w, box_h) * 0.085
    dx = box_w * 0.24
    out = [f'  <g data-role="geomantic_figure" data-figure="{escape(slug)}">']
    for r_idx, count in enumerate(rows):
        ry = cy - box_h * 0.36 + r_idx * (box_h * 0.24)
        xs = [cx] if count == 1 else [cx - dx, cx + dx]
        for x in xs:
            out.append(f'    <circle cx="{x:.2f}" cy="{ry:.2f}" r="{dot_r:.2f}" fill="{fill}" stroke="{stroke}" stroke-width="1.0" />')
    out.append("  </g>")
    return out


def compile_geomancy_stroke_program(
    sqlite_path: Path,
    diagram_type: str = "shield_chart",
    chart_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if diagram_type not in DIAGRAM_ENTITY_MAP:
        raise ValueError(f"Unsupported Geomancy diagram_type: {diagram_type!r}")

    from mcp_server.engines.ritual_stroke_ir import validate_stroke_program

    entity_id = DIAGRAM_ENTITY_MAP[diagram_type]
    if chart_data is None and diagram_type in ("shield_chart", "house_chart"):
        chart_data = cast_geomantic_chart(mothers=DEFAULT_DEMO_MOTHERS, sqlite_path=sqlite_path)

    seq = 0

    def _nseq() -> int:
        nonlocal seq
        seq += 1
        return seq

    frame_strokes: list[dict[str, Any]] = []
    fig_units: list[dict[str, Any]] = []

    if diagram_type == "shield_chart":
        assert chart_data is not None
        # Tier 1: 8 boxes (x=40..760, w=90, y=90, h=140) right-to-left pos 1..8
        # Tier 2: 4 boxes (w=180, y=230, h=140) right-to-left pos 9..12
        # Tier 3: 2 boxes (w=360, y=370, h=140) right-to-left pos 13..14
        # Tier 4: 1 box (w=720, y=510, h=150) pos 15
        tiers = [
            (90.0, 140.0, 90.0, [8, 7, 6, 5, 4, 3, 2, 1]),
            (230.0, 140.0, 180.0, [12, 11, 10, 9]),
            (370.0, 140.0, 360.0, [14, 13]),
            (510.0, 150.0, 720.0, [15]),
        ]
        for y, h, w, positions in tiers:
            for col_i, pos in enumerate(positions):
                x = 40.0 + col_i * w
                for d_str, sp, ep in _rect_strokes(x, y, w, h):
                    frame_strokes.append({
                        "seq_id": _nseq(), "d": d_str, "start_pt": sp, "end_pt": ep,
                        "stroke_role": "geomantic_frame", "ductus_provenance": "traditional_algorithmic",
                        "note": f"Shield cell #{pos}", "recitation_ref": "Pseudo-Agrippa 1655",
                    })
                slug = chart_data["shield_chart"][str(pos)]["figure_slug"]
                lay = layout_geomantic_figure(slug, cx=x + w / 2.0, cy=y + h / 2.0, box_w=min(w * 0.6, 56.0), box_h=h * 0.62)
                fig_units.append({
                    "unit_id": f"unit_shield_pos_{pos}_{slug}",
                    "label": f"Shield Position #{pos}: {slug}",
                    "script": "geometry",
                    "writing_direction": "top_to_bottom",
                    "unit_tangent_vec": [0.0, 1.0],
                    "strokes": [
                        {
                            "seq_id": _nseq(), "d": s["d"], "start_pt": s["start_pt"], "end_pt": s["end_pt"],
                            "stroke_role": "geomantic_dot", "ductus_provenance": "traditional_algorithmic",
                            "note": s["note"], "recitation_ref": "Pseudo-Agrippa 1655",
                        }
                        for s in lay["strokes"]
                    ],
                })
    elif diagram_type == "house_chart":
        assert chart_data is not None
        # Outer square 80..720, Inner square 240..560
        for (x, y, w, h, label) in (
            (80.0, 80.0, 640.0, 640.0, "Outer House Square"),
            (240.0, 240.0, 320.0, 320.0, "Inner Court Square"),
        ):
            for d_str, sp, ep in _rect_strokes(x, y, w, h):
                frame_strokes.append({
                    "seq_id": _nseq(), "d": d_str, "start_pt": sp, "end_pt": ep,
                    "stroke_role": "geomantic_frame", "ductus_provenance": "traditional_algorithmic",
                    "note": label, "recitation_ref": "Cattan 1591",
                })
        # 12 classical diagonal house dividers connecting outer & inner squares
        for (x1, y1, x2, y2) in (
            (80.0, 80.0, 240.0, 240.0), (720.0, 80.0, 560.0, 240.0),
            (80.0, 720.0, 240.0, 560.0), (720.0, 720.0, 560.0, 560.0),
            (400.0, 80.0, 240.0, 240.0), (400.0, 80.0, 560.0, 240.0),
            (80.0, 400.0, 240.0, 240.0), (80.0, 400.0, 240.0, 560.0),
            (720.0, 400.0, 560.0, 240.0), (720.0, 400.0, 560.0, 560.0),
            (400.0, 720.0, 240.0, 560.0), (400.0, 720.0, 560.0, 560.0),
        ):
            frame_strokes.append({
                "seq_id": _nseq(),
                "d": f"M {x1:.3f} {y1:.3f} L {x2:.3f} {y2:.3f}",
                "start_pt": [x1, y1],
                "end_pt": [x2, y2],
                "stroke_role": "geomantic_frame",
                "ductus_provenance": "traditional_algorithmic",
                "note": "House diagonal divider",
                "recitation_ref": "Cattan 1591",
            })
        # 12 house anchor centers around the square perimeter
        house_centers = {
            1: (160.0, 400.0), 2: (140.0, 560.0), 3: (240.0, 660.0),
            4: (400.0, 640.0), 5: (560.0, 660.0), 6: (660.0, 560.0),
            7: (640.0, 400.0), 8: (660.0, 240.0), 9: (560.0, 140.0),
            10: (400.0, 160.0), 11: (240.0, 140.0), 12: (140.0, 240.0),
        }
        for h_num in range(1, 13):
            slug = chart_data["house_chart"][str(h_num)]["figure_slug"]
            hx, hy = house_centers[h_num]
            lay = layout_geomantic_figure(slug, cx=hx, cy=hy, box_w=48.0, box_h=72.0)
            fig_units.append({
                "unit_id": f"unit_house_{h_num}_{slug}",
                "label": f"House {h_num}: {slug}",
                "script": "geometry",
                "writing_direction": "top_to_bottom",
                "unit_tangent_vec": [0.0, 1.0],
                "strokes": [
                    {
                        "seq_id": _nseq(), "d": s["d"], "start_pt": s["start_pt"], "end_pt": s["end_pt"],
                        "stroke_role": "geomantic_dot", "ductus_provenance": "traditional_algorithmic",
                        "note": s["note"], "recitation_ref": "Cattan 1591",
                    }
                    for s in lay["strokes"]
                ],
            })
        j_slug = chart_data["court_summary"]["judge"]["figure_slug"]
        j_lay = layout_geomantic_figure(j_slug, cx=400.0, cy=415.0, box_w=52.0, box_h=74.0)
        fig_units.append({
            "unit_id": f"unit_house_court_judge_{j_slug}",
            "label": f"Central Court Judge: {j_slug}",
            "script": "geometry",
            "writing_direction": "top_to_bottom",
            "unit_tangent_vec": [0.0, 1.0],
            "strokes": [
                {
                    "seq_id": _nseq(), "d": s["d"], "start_pt": s["start_pt"], "end_pt": s["end_pt"],
                    "stroke_role": "geomantic_dot", "ductus_provenance": "traditional_algorithmic",
                    "note": f"Court Judge {s['note']}", "recitation_ref": "Cattan 1591",
                }
                for s in j_lay["strokes"]
            ],
        })
    else:
        # figures_16_reference (4x4 grid)
        slugs = list(GEOMANCY_16_ROWS.keys())
        for idx, slug in enumerate(slugs):
            row, col = divmod(idx, 4)
            x, y, w, h = 60.0 + col * 170.0, 90.0 + row * 165.0, 160.0, 155.0
            for d_str, sp, ep in _rect_strokes(x, y, w, h):
                frame_strokes.append({
                    "seq_id": _nseq(), "d": d_str, "start_pt": sp, "end_pt": ep,
                    "stroke_role": "geomantic_frame", "ductus_provenance": "traditional_algorithmic",
                    "note": f"Cell {slug}", "recitation_ref": "Pseudo-Agrippa 1655",
                })
            lay = layout_geomantic_figure(slug, cx=x + w / 2.0, cy=y + h * 0.45, box_w=54.0, box_h=82.0)
            fig_units.append({
                "unit_id": f"unit_ref_{idx+1}_{slug}",
                "label": f"Canonical Figure #{idx+1}: {slug}",
                "script": "geometry",
                "writing_direction": "top_to_bottom",
                "unit_tangent_vec": [0.0, 1.0],
                "strokes": [
                    {
                        "seq_id": _nseq(), "d": s["d"], "start_pt": s["start_pt"], "end_pt": s["end_pt"],
                        "stroke_role": "geomantic_dot", "ductus_provenance": "traditional_algorithmic",
                        "note": s["note"], "recitation_ref": "Pseudo-Agrippa 1655",
                    }
                    for s in lay["strokes"]
                ],
            })

    program = {
        "ir_version": "1.0",
        "tradition_id": "medieval_geomancy",
        "entity_id": entity_id,
        "order_mode": "physical_fabrication_order",
        "canvas": {"width": 800.0, "height": 800.0, "units": "px", "physical_width_mm": 90.0},
        "semantic_plan": {
            "intent_or_tokens": ["Medieval Geomancy", diagram_type, "16 Figures", "F_2^4 Shield Chart"],
            "canonical_tables": ["geomancy_figures_16", "geomancy_house_significations", "geomancy_figure_in_house_rules"],
            "foreign_keys": ["eebo_pseudo_agrippa_1655_a26563", "cattan_1591_geomancie"],
            "historical_notes": [
                "Medieval & Renaissance Geomancy (Pseudo-Agrippa 1655 Of Geomancy & Christopher Cattan 1591).",
                "Every figure follows strict 4-row Fire->Air->Water->Earth top-to-bottom parity order.",
            ],
            "recitation_refs": ["Pseudo-Agrippa 1655", "Cattan 1591"],
        },
        "phases": [
            {
                "phase_id": "1_geomantic_chart_frames",
                "phase_order": 1,
                "label": f"Geomancy {diagram_type} Frame Geometry",
                "ductus_provenance": "traditional_algorithmic",
                "recitation_refs": ["Pseudo-Agrippa 1655", "Cattan 1591"],
                "units": [
                    {
                        "unit_id": "unit_geomancy_frames",
                        "label": "Geomantic Chart Frames",
                        "script": "geometry",
                        "writing_direction": "clockwise",
                        "unit_tangent_vec": [1.0, 0.0],
                        "strokes": frame_strokes,
                    }
                ],
            },
            {
                "phase_id": "2_geomantic_figures_dots",
                "phase_order": 2,
                "label": "Geomantic Figures (Fire->Air->Water->Earth Micro-Circles)",
                "ductus_provenance": "traditional_algorithmic",
                "recitation_refs": ["Pseudo-Agrippa 1655"],
                "units": fig_units,
            },
        ],
    }
    # Renumber seq_id strictly contiguously 1..N across phases/units
    global_seq = 0
    for phase in program["phases"]:
        for unit in phase["units"]:
            for st in unit["strokes"]:
                global_seq += 1
                st["seq_id"] = global_seq
    validate_stroke_program(program)
    return program


def render_geomancy_diagram(
    sqlite_path: Path,
    diagram_type: str = "shield_chart",
    out_dir: Path = DEFAULT_OUT_DIR,
    outline_text: bool = True,
    theme: str = "wax_parchment",
    emit_stroke_ir: bool = False,
    chart_data: dict[str, Any] | None = None,
    use_param_hash_filename: bool = False,
) -> dict[str, Any]:
    if diagram_type not in DIAGRAM_ENTITY_MAP:
        raise ValueError(f"Unsupported Geomancy diagram_type: {diagram_type!r}")
    if theme not in ("wax_parchment", "monochrome_etch"):
        raise ValueError(f"Unsupported theme: {theme!r}")

    entity_id = DIAGRAM_ENTITY_MAP[diagram_type]
    if chart_data is None and diagram_type in ("shield_chart", "house_chart"):
        chart_data = cast_geomantic_chart(mothers=DEFAULT_DEMO_MOTHERS, sqlite_path=sqlite_path)

    out_dir.mkdir(parents=True, exist_ok=True)
    base_slug = entity_id.replace(":", "_")
    if use_param_hash_filename:
        chart_sig = ""
        if chart_data is not None:
            m_sig = [chart_data["shield_chart"][str(i)]["figure_slug"] for i in range(1, 5)]
            chart_sig = f"{m_sig}|{chart_data.get('house_mapping_mode')}|{chart_data.get('querent_house', 1)}|{chart_data.get('quesited_house', 7)}"
        h8 = hashlib.sha256(f"{diagram_type}|{theme}|{bool(outline_text)}|{chart_sig}".encode("utf-8")).hexdigest()[:8]
        slug_file = f"{base_slug}_{h8}{'_outlined' if outline_text else ''}"
    else:
        slug_file = base_slug
    svg_path = out_dir / f"{slug_file}.svg"
    audit_path = out_dir / f"{slug_file}.audit.json"

    if theme == "monochrome_etch":
        bg, ink, accent, muted, cell_bg = "#ffffff", "#111111", "#111111", "#333333", "#ffffff"
    else:
        bg, ink, accent, muted, cell_bg = "#f8f4e8", "#1b140d", "#7a3019", "#5a4e3c", "#fcf9f0"

    parts: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 800" width="800" height="800" '
        f'data-entity-id="{escape(entity_id)}" data-tradition="medieval_geomancy" '
        f'data-witness-id="eebo_pseudo_agrippa_1655_a26563" data-theme="{theme}" '
        f'data-outlined="{str(bool(outline_text)).lower()}">',
        f'  <rect x="0" y="0" width="800" height="800" fill="{bg}" data-role="canvas_background" />',
    ]

    font_manifest_sha256: str | None = None
    shape_lin = None
    if outline_text:
        from mcp_server.engines.svg_text_outliner import get_font_manifest_sha256, shape_and_outline_linear
        font_manifest_sha256 = get_font_manifest_sha256()
        shape_lin = shape_and_outline_linear

    def _emit_text(text: str, script: str, font_size: float, x: float, y: float, fill: str, role: str, bold: bool = False) -> None:
        if outline_text and shape_lin is not None:
            res = shape_lin(text, script=script, font_size=font_size, x=x, y=y, anchor="middle", bold=bold)
            parts.append(f'  <g data-role="{role}" data-script="{script}" data-label-note="{escape(text)}"><path d="{res["d"]}" fill="{fill}" /></g>')
        else:
            parts.append(
                f'  <text x="{x:.2f}" y="{y:.2f}" text-anchor="middle" dominant-baseline="central" '
                f'font-size="{font_size}" fill="{fill}" data-role="{role}" data-script="{script}">{escape(text)}</text>'
            )

    if diagram_type == "shield_chart":
        assert chart_data is not None
        _emit_text("MEDIEVAL GEOMANCY — SHIELD CHART (F2^4)", "latin", 18.0, 400.0, 36.0, ink, "geomancy_title", bold=True)
        _emit_text("RIGHT-TO-LEFT: M1-M4 -> D1-D4 -> N1-N4 -> WITNESSES -> JUDGE", "mono", 10.5, 400.0, 62.0, muted, "geomancy_subtitle")
        tiers = [
            (90.0, 140.0, 90.0, [8, 7, 6, 5, 4, 3, 2, 1], "M/D"),
            (230.0, 140.0, 180.0, [12, 11, 10, 9], "N"),
            (370.0, 140.0, 360.0, [14, 13], "W"),
            (510.0, 150.0, 720.0, [15], "J"),
        ]
        for y, h, w, positions, _tag in tiers:
            for col_i, pos in enumerate(positions):
                x = 40.0 + col_i * w
                ent = chart_data["shield_chart"][str(pos)]
                parts.append(f'  <rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{cell_bg}" stroke="{ink}" stroke-width="2.0" />')
                _emit_text(f"#{pos}", "mono", 9.5, x + 16.0, y + 14.0, accent, f"cell_num_{pos}")
                parts.extend(_draw_svg_dots(ent["figure_slug"], x + w / 2.0, y + h * 0.48, min(w * 0.56, 52.0), h * 0.54, ink, ink))
                _emit_text(ent["latin_name"].upper(), "latin", 8.5 if w < 120 else 11.0, x + w / 2.0, y + h - 14.0, ink, f"cell_lbl_{pos}", bold=(pos == 15))
        rec = chart_data["court_summary"]["reconciler"]
        _emit_text(f"RECONCILER (#16): {rec['latin_name'].upper()} ({rec['bit_code']}) | JUDGE EVEN PARITY VERIFIED", "mono", 11.0, 400.0, 696.0, accent, "reconciler_note")
    elif diagram_type == "house_chart":
        assert chart_data is not None
        _emit_text("RENAISSANCE GEOMANCY — TWELVE HOUSES", "latin", 18.0, 400.0, 36.0, ink, "geomancy_title", bold=True)
        _emit_text(f"MODE: {chart_data['house_mapping_mode'].upper()} | CATTAN 1591 / PSEUDO-AGRIPPA 1655", "mono", 10.0, 400.0, 60.0, muted, "geomancy_subtitle")
        parts.append('  <g data-role="house_square_geometry" data-script="geometry">')
        parts.append(f'    <rect x="80" y="80" width="640" height="640" fill="{cell_bg}" stroke="{ink}" stroke-width="2.8" />')
        parts.append(f'    <rect x="240" y="240" width="320" height="320" fill="{bg}" stroke="{ink}" stroke-width="2.2" />')
        # Classical diagonal divisions connecting outer corners/midpoints to inner square
        for (x1, y1, x2, y2) in (
            (80, 80, 240, 240), (720, 80, 560, 240), (80, 720, 240, 560), (720, 720, 560, 560),
            (400, 80, 240, 240), (400, 80, 560, 240), (80, 400, 240, 240), (80, 400, 240, 560),
            (720, 400, 560, 240), (720, 400, 560, 560), (400, 720, 240, 560), (400, 720, 560, 560),
        ):
            parts.append(f'    <line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{ink}" stroke-width="1.5" />')
        parts.append("  </g>")
        house_centers = {
            1: (160.0, 400.0), 2: (140.0, 560.0), 3: (240.0, 660.0),
            4: (400.0, 640.0), 5: (560.0, 660.0), 6: (660.0, 560.0),
            7: (640.0, 400.0), 8: (660.0, 240.0), 9: (560.0, 140.0),
            10: (400.0, 160.0), 11: (240.0, 140.0), 12: (140.0, 240.0),
        }
        for h_num in range(1, 13):
            ent = chart_data["house_chart"][str(h_num)]
            hx, hy = house_centers[h_num]
            _emit_text(f"H{h_num}", "mono", 9.5, hx, hy - 42.0, accent, f"house_num_{h_num}")
            parts.extend(_draw_svg_dots(ent["figure_slug"], hx, hy, 42.0, 58.0, ink, ink))
            _emit_text(ent["latin_name"].upper(), "latin", 8.0, hx, hy + 40.0, ink, f"house_lbl_{h_num}")
        j = chart_data["court_summary"]["judge"]
        rw = chart_data["court_summary"]["right_witness"]
        lw = chart_data["court_summary"]["left_witness"]
        _emit_text("COURT VERDICT", "latin", 14.0, 400.0, 315.0, accent, "court_hdr", bold=True)
        _emit_text(f"RW: {rw['latin_name'].upper()} | LW: {lw['latin_name'].upper()}", "mono", 10.0, 400.0, 345.0, ink, "court_wit")
        parts.extend(_draw_svg_dots(j["figure_slug"], 400.0, 415.0, 52.0, 74.0, accent, ink))
        _emit_text(f"JUDGE: {j['latin_name'].upper()}", "latin", 13.0, 400.0, 480.0, ink, "court_judge", bold=True)
    else:
        # figures_16_reference
        _emit_text("SIXTEEN CANONICAL GEOMANTIC FIGURES", "latin", 18.0, 400.0, 36.0, ink, "geomancy_title", bold=True)
        _emit_text("PSEUDO-AGRIPPA (1655) & CATTAN (1591) | FIRE -> AIR -> WATER -> EARTH", "mono", 10.0, 400.0, 62.0, muted, "geomancy_subtitle")
        for idx, (slug, rows) in enumerate(GEOMANCY_16_ROWS.items()):
            row, col = divmod(idx, 4)
            x, y, w, h = 60.0 + col * 170.0, 90.0 + row * 165.0, 160.0, 155.0
            is_judge = (sum(rows) % 2 == 0)
            parts.append(f'  <rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{cell_bg}" stroke="{accent if is_judge else ink}" stroke-width="{2.0 if is_judge else 1.4}" />')
            parts.extend(_draw_svg_dots(slug, x + w / 2.0, y + h * 0.44, 52.0, 78.0, ink, ink))
            _emit_text(slug.replace("_", " ").upper(), "latin", 10.0, x + w / 2.0, y + h - 28.0, ink, f"ref_lbl_{idx+1}", bold=True)
            _emit_text(f"{''.join(str(r) for r in rows)} | {'EVEN/JUDGE' if is_judge else 'ODD'}", "mono", 8.5, x + w / 2.0, y + h - 12.0, accent if is_judge else muted, f"ref_meta_{idx+1}")

    footer = f"{entity_id} | eebo_pseudo_agrippa_1655_a26563 (Pseudo-Agrippa) & cattan_1591_geomancie"
    _emit_text(footer, "mono", 9.5, 400.0, 784.0, muted, "geomancy_footer")
    parts.append("</svg>")

    svg_text = "\n".join(parts) + "\n"
    if outline_text and "<text" in svg_text:
        raise RuntimeError(f"Outline mode violation: <text> detected in {svg_path.name}")

    svg_path.write_text(svg_text, encoding="utf-8")
    svg_sha = hashlib.sha256(svg_text.encode("utf-8")).hexdigest()

    stroke_ir_summary: dict[str, Any] | None = None
    if emit_stroke_ir:
        prog = compile_geomancy_stroke_program(sqlite_path, diagram_type=diagram_type, chart_data=chart_data)
        ir_path = out_dir / f"{slug_file}.strokes.json"
        ir_path.write_text(json.dumps(prog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        total_strokes = sum(len(u["strokes"]) for p in prog["phases"] for u in p["units"])
        stroke_ir_summary = {"path": str(ir_path), "phases": len(prog["phases"]), "total_strokes": total_strokes}

    audit = {
        "entity_id": entity_id,
        "tradition_id": "medieval_geomancy",
        "diagram_type": diagram_type,
        "witness_id": "eebo_pseudo_agrippa_1655_a26563",
        "theme": theme,
        "outlined": bool(outline_text),
        "text_mode": "outlined" if outline_text else "text",
        "text_element_count": svg_text.count("<text"),
        "text_tag_count": svg_text.count("<text"),
        "text_bboxes": [],
        "arc_coverage_ratio": 0.0,
        "svg_sha256": svg_sha,
        "font_manifest_sha256": font_manifest_sha256,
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
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        for dtype in ("shield_chart", "house_chart", "figures_16_reference"):
            res = render_geomancy_diagram(
                target_db, diagram_type=dtype, out_dir=td_path,
                outline_text=use_outline, theme="wax_parchment", emit_stroke_ir=True,
            )
            svg_txt = Path(res["svg_path"]).read_text(encoding="utf-8")
            assert "<svg" in svg_txt and "</svg>" in svg_txt, f"Invalid SVG XML in {dtype}"
            if use_outline:
                assert "<text" not in svg_txt, f"Unexpected <text> in {dtype}"
            assert res["stroke_ir"] is not None and res["stroke_ir"]["total_strokes"] > 0
            ir = json.loads(Path(res["stroke_ir"]["path"]).read_text(encoding="utf-8"))
            dot_cnt = sum(1 for p in ir["phases"] for u in p["units"] for s in u["strokes"] if s["stroke_role"] == "geomantic_dot")
            assert dot_cnt > 0, f"Expected geomantic_dot strokes in {dtype}"
    mode_tag = "outlined (0 <text>)" if use_outline else "fallback text-mode (no uharfbuzz)"
    print(f"[PASS] render_geomancy_svg 自检通过 ({mode_tag}, Stroke-IR 校验通过)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Render Medieval Geomancy SVGs & Stroke-IR")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--diagram", choices=["shield_chart", "house_chart", "figures_16_reference", "all"], default="all")
    parser.add_argument("--theme", choices=["wax_parchment", "monochrome_etch"], default="wax_parchment")
    parser.add_argument("--outline-text", action="store_true")
    parser.add_argument("--emit-stroke-ir", action="store_true")
    parser.add_argument("--require-outline", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        run_self_test(args.sqlite, require_outline=args.require_outline)
        return

    targets = ["shield_chart", "figures_16_reference"] if args.diagram == "all" else [args.diagram]
    for dt in targets:
        res = render_geomancy_diagram(
            args.sqlite, diagram_type=dt, out_dir=args.out_dir,
            outline_text=args.outline_text, theme=args.theme, emit_stroke_ir=args.emit_stroke_ir,
        )
        print(f"[OK] {res['entity_id']} -> {res['svg_path']} (sha256={res['svg_sha256'][:12]})")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[GEOMANCY RENDER FAILED] {exc}", file=sys.stderr)
        sys.exit(1)
