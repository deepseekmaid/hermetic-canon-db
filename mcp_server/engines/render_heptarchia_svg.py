#!/usr/bin/env python3
"""
确定性《神秘七王论》9 枚圣器（Tabula Sancta / Pele Ring / 7 Planetary Ensigns）矢量渲染器（v3.8.2 / 0.10.2）。

特性：
  - 仅在 --outline-text 时延迟导入 scripts.svg_text_outliner，确保无 uharfbuzz 环境亦可运行普通文本模式；
  - 严格基于 dist/canon.sqlite 只读表 enochian_heptarchia_artifacts 渲染；
  - 支持 --theme {wax_parchment, monochrome_etch}、--self-test、--require-outline；
  - 全部原语采用仿射安全几何命令（line / circle / path / polygon / rect），零 non-scaling-stroke；
  - 完整输出 data-role / data-label-note / data-script 溯源属性与配对 .audit.json。
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import tempfile
import json
import sqlite3
import sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_SQLITE = ROOT / "dist" / "canon.sqlite"
DEFAULT_OUT_DIR = ROOT / "dist" / "svg_heptarchia"

PLANET_ACCENTS = {
    "all": "#6c3f18",
    "sun": "#9a6c11",
    "moon": "#354c66",
    "mars": "#8b2318",
    "mercury": "#5a3269",
    "jupiter": "#1d3b66",
    "venus": "#1e5b3a",
    "saturn": "#2c2a35",
}


def _render_primitive(prim: dict, accent: str, bg: str) -> str:
    ptype = prim["type"]
    sw = prim.get("stroke_width", 0.036)
    fill = prim.get("fill", "none")
    if fill == "#f8f4e8" and bg == "#ffffff":
        fill = "#ffffff"
    stroke = prim.get("stroke", accent)
    note_attr = f' data-label-note="{escape(prim["note"])}"' if prim.get("note") else ""
    if ptype == "line":
        return (
            f'<line x1="{prim["x1"]}" y1="{prim["y1"]}" x2="{prim["x2"]}" y2="{prim["y2"]}" '
            f'stroke="{stroke}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"{note_attr} />'
        )
    if ptype == "circle":
        return (
            f'<circle cx="{prim["cx"]}" cy="{prim["cy"]}" r="{prim["r"]}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{note_attr} />'
        )
    if ptype == "rect":
        return (
            f'<rect x="{prim["x"]}" y="{prim["y"]}" width="{prim["width"]}" height="{prim["height"]}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round"{note_attr} />'
        )
    if ptype == "path":
        return (
            f'<path d="{escape(prim["d"])}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"{note_attr} />'
        )
    if ptype == "polygon":
        pts = " ".join(f"{x},{y}" for x, y in prim["points"])
        return (
            f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="{sw}" stroke-linejoin="round"{note_attr} />'
        )
    raise ValueError(f"Unsupported primitive type: {ptype}")




def _circle_bezier_h(cx: float, cy: float, r: float) -> tuple[str, list[float], list[float]]:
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


def _scale_path_d_h(d_norm: str, cx: float, cy: float, scale: float) -> list[tuple[str, list[float], list[float]]]:
    import re
    tokens = re.findall(r"[MLQCZmlqcz]|[-+]?(?:\d+\.\d+|\d+|\.\d+)", d_norm)
    subpaths: list[list[tuple[str, list[float]]]] = []
    cur: list[tuple[str, list[float]]] = []
    i = 0
    while i < len(tokens):
        cmd = tokens[i].upper()
        i += 1
        if cmd in ("M", "L"):
            while i + 1 < len(tokens) and not tokens[i].isalpha():
                x, y = float(tokens[i]), float(tokens[i + 1])
                i += 2
                if cmd == "M":
                    if cur:
                        subpaths.append(cur)
                        cur = []
                    cur.append(("M", [x, y]))
                    cmd = "L"
                else:
                    cur.append(("L", [x, y]))
        elif cmd == "Q":
            while i + 3 < len(tokens) and not tokens[i].isalpha():
                cur.append(("Q", [float(tokens[i + k]) for k in range(4)]))
                i += 4
        elif cmd == "C":
            while i + 5 < len(tokens) and not tokens[i].isalpha():
                cur.append(("C", [float(tokens[i + k]) for k in range(6)]))
                i += 6
        elif cmd == "Z":
            cur.append(("Z", []))
    if cur:
        subpaths.append(cur)

    out = []
    for sp_cmds in subpaths:
        if not sp_cmds or sp_cmds[0][0] != "M":
            continue
        sx, sy = round(cx + sp_cmds[0][1][0] * scale, 3), round(cy + sp_cmds[0][1][1] * scale, 3)
        ex, ey = sx, sy
        parts = []
        for op, args in sp_cmds:
            if op in ("M", "L"):
                wx, wy = round(cx + args[0] * scale, 3), round(cy + args[1] * scale, 3)
                parts.append(f"{op} {wx:.3f} {wy:.3f}")
                ex, ey = wx, wy
            elif op == "Q":
                wx1, wy1 = round(cx + args[0] * scale, 3), round(cy + args[1] * scale, 3)
                wx2, wy2 = round(cx + args[2] * scale, 3), round(cy + args[3] * scale, 3)
                parts.append(f"Q {wx1:.3f} {wy1:.3f} {wx2:.3f} {wy2:.3f}")
                ex, ey = wx2, wy2
            elif op == "C":
                wx1, wy1 = round(cx + args[0] * scale, 3), round(cy + args[1] * scale, 3)
                wx2, wy2 = round(cx + args[2] * scale, 3), round(cy + args[3] * scale, 3)
                wx3, wy3 = round(cx + args[4] * scale, 3), round(cy + args[5] * scale, 3)
                parts.append(f"C {wx1:.3f} {wy1:.3f} {wx2:.3f} {wy2:.3f} {wx3:.3f} {wy3:.3f}")
                ex, ey = wx3, wy3
            elif op == "Z":
                parts.append("Z")
                ex, ey = sx, sy
        out.append((" ".join(parts), [sx, sy], [ex, ey]))
    return out


def compile_heptarchia_stroke_program(sqlite_path: Path, entity_id: str) -> dict:
    """Compile a validated Ritual Stroke Program IR for any of the 9 De Heptarchia Mystica artifacts."""
    from mcp_server.engines.ductus_glyphs import layout_single_stroke_latin_arc
    from mcp_server.engines.ritual_stroke_ir import validate_stroke_program

    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM enochian_heptarchia_artifacts WHERE entity_id = ?", (entity_id,)).fetchone()
    if not row:
        conn.close()
        raise ValueError(f"Unknown Heptarchia artifact entity_id: {entity_id}")

    if row["planet"] == "all":
        bonorum = conn.execute(
            "SELECT DISTINCT planet, king_name, prince_name, ministers_42_json FROM enochian_heptarchia_bonorum ORDER BY planet"
        ).fetchall()
    else:
        bonorum = conn.execute(
            "SELECT DISTINCT planet, king_name, prince_name, ministers_42_json FROM enochian_heptarchia_bonorum WHERE planet = ?",
            (row["planet"],),
        ).fetchall()
    conn.close()

    primitives = json.loads(row["primitives_json"])
    cx, cy = 400.0, 400.0
    r_outer, r_band_mid, r_inner = 356.0, 324.0, 290.0
    r_scale = 200.0 if row["artifact_type"] == "holy_table" else 188.0
    ring_top = row["name"].upper()
    ring_bottom = row["inscription_text"].upper()

    seq = 0

    def _nseq() -> int:
        nonlocal seq
        seq += 1
        return seq

    c1_d, c1_s, c1_e = _circle_bezier_h(cx, cy, r_outer)
    c2_d, c2_s, c2_e = _circle_bezier_h(cx, cy, r_inner)
    top_lay = layout_single_stroke_latin_arc(
        ring_top, cx, cy, r_band_mid, font_size=19.0, start_angle_deg=-90.0, max_coverage=0.44, auto_fit=True,
        recitation_ref=row["locator"],
    )
    bot_lay = layout_single_stroke_latin_arc(
        ring_bottom, cx, cy, r_band_mid, font_size=16.0, start_angle_deg=90.0, max_coverage=0.44, auto_fit=True,
        recitation_ref=row["locator"],
    )

    p1_units = [
        {
            "unit_id": "unit_enclosure_circles",
            "label": "Heptarchia Outer & Inner Medallion Circles",
            "script": "geometry",
            "writing_direction": "clockwise",
            "unit_tangent_vec": [1.0, 0.0],
            "strokes": [
                {
                    "seq_id": _nseq(),
                    "d": c1_d,
                    "start_pt": c1_s,
                    "end_pt": c1_e,
                    "stroke_role": "compass_circle",
                    "ductus_provenance": "traditional_algorithmic",
                    "note": "Outer Heptarchia enclosure circle",
                    "recitation_ref": row["locator"],
                },
                {
                    "seq_id": _nseq(),
                    "d": c2_d,
                    "start_pt": c2_s,
                    "end_pt": c2_e,
                    "stroke_role": "compass_circle",
                    "ductus_provenance": "traditional_algorithmic",
                    "note": "Inner Heptarchia enclosure circle",
                    "recitation_ref": row["locator"],
                },
            ],
        },
        {
            "unit_id": "unit_title_arc",
            "label": f"Title Arc: {ring_top}",
            "script": "latin_hershey",
            "writing_direction": top_lay["writing_direction"],
            "unit_tangent_vec": top_lay["unit_tangent_vec"],
            "arc_center": top_lay["arc_center"],
            "glyph_centers": top_lay["glyph_centers"],
            "strokes": [
                {
                    "seq_id": _nseq(),
                    "d": s["d"],
                    "start_pt": s["start_pt"],
                    "end_pt": s["end_pt"],
                    "stroke_role": s["stroke_role"],
                    "ductus_provenance": s["ductus_provenance"],
                    "note": s["note"],
                    "recitation_ref": row["locator"],
                }
                for s in top_lay["strokes"]
            ],
        },
        {
            "unit_id": "unit_inscription_arc",
            "label": f"Inscription Arc: {ring_bottom}",
            "script": "latin_hershey",
            "writing_direction": bot_lay["writing_direction"],
            "unit_tangent_vec": bot_lay["unit_tangent_vec"],
            "arc_center": bot_lay["arc_center"],
            "glyph_centers": bot_lay["glyph_centers"],
            "strokes": [
                {
                    "seq_id": _nseq(),
                    "d": s["d"],
                    "start_pt": s["start_pt"],
                    "end_pt": s["end_pt"],
                    "stroke_role": s["stroke_role"],
                    "ductus_provenance": s["ductus_provenance"],
                    "note": s["note"],
                    "recitation_ref": row["locator"],
                }
                for s in bot_lay["strokes"]
            ],
        },
    ]

    prim_strokes = []
    circ_strokes = []
    for idx, prim in enumerate(primitives, start=1):
        ptype = prim["type"]
        pnote = prim.get("note") or f"{row['name']} {ptype} {idx}"
        if ptype == "line":
            x1, y1 = round(cx + prim["x1"] * r_scale, 3), round(cy + prim["y1"] * r_scale, 3)
            x2, y2 = round(cx + prim["x2"] * r_scale, 3), round(cy + prim["y2"] * r_scale, 3)
            prim_strokes.append({
                "seq_id": 0,
                "d": f"M {x1:.3f} {y1:.3f} L {x2:.3f} {y2:.3f}",
                "start_pt": [x1, y1],
                "end_pt": [x2, y2],
                "stroke_role": "heptarchia_stroke",
                "ductus_provenance": "traditional_algorithmic",
                "note": pnote,
                "recitation_ref": row["locator"],
            })
        elif ptype == "rect":
            x0, y0 = round(cx + prim["x"] * r_scale, 3), round(cy + prim["y"] * r_scale, 3)
            rw, rh = prim["width"] * r_scale, prim["height"] * r_scale
            d_rect = f"M {x0:.3f} {y0:.3f} L {x0+rw:.3f} {y0:.3f} L {x0+rw:.3f} {y0+rh:.3f} L {x0:.3f} {y0+rh:.3f} Z"
            prim_strokes.append({
                "seq_id": 0,
                "d": d_rect,
                "start_pt": [x0, y0],
                "end_pt": [x0, y0],
                "stroke_role": "heptarchia_stroke",
                "ductus_provenance": "traditional_algorithmic",
                "note": pnote,
                "recitation_ref": row["locator"],
            })
        elif ptype == "polygon":
            pts = [(round(cx + x * r_scale, 3), round(cy + y * r_scale, 3)) for x, y in prim["points"]]
            if pts:
                d_poly = f"M {pts[0][0]:.3f} {pts[0][1]:.3f}" + "".join(f" L {px:.3f} {py:.3f}" for px, py in pts[1:]) + " Z"
                prim_strokes.append({
                    "seq_id": 0,
                    "d": d_poly,
                    "start_pt": list(pts[0]),
                    "end_pt": list(pts[0]),
                    "stroke_role": "heptarchia_stroke",
                    "ductus_provenance": "traditional_algorithmic",
                    "note": pnote,
                    "recitation_ref": row["locator"],
                })
        elif ptype == "path":
            for s_idx, (sd, ssp, sep) in enumerate(_scale_path_d_h(prim["d"], cx, cy, r_scale), start=1):
                prim_strokes.append({
                    "seq_id": 0,
                    "d": sd,
                    "start_pt": ssp,
                    "end_pt": sep,
                    "stroke_role": "heptarchia_stroke",
                    "ductus_provenance": "traditional_algorithmic",
                    "note": f"{pnote} (sub {s_idx})",
                    "recitation_ref": row["locator"],
                })
        elif ptype == "circle":
            rx, ry, rr = cx + prim["cx"] * r_scale, cy + prim["cy"] * r_scale, prim["r"] * r_scale
            cd, csp, cep = _circle_bezier_h(rx, ry, rr)
            role = "ringlet" if prim["r"] <= 0.12 else "compass_circle"
            circ_strokes.append({
                "seq_id": 0,
                "d": cd,
                "start_pt": csp,
                "end_pt": cep,
                "stroke_role": role,
                "ductus_provenance": "traditional_algorithmic",
                "note": pnote,
                "recitation_ref": row["locator"],
            })

    for st in prim_strokes:
        st["seq_id"] = _nseq()
    for st in circ_strokes:
        st["seq_id"] = _nseq()

    p2_units = (
        [
            {
                "unit_id": "unit_heptarchia_primary_geometry",
                "label": f"{row['name']} Primary Geometry",
                "script": "enochian_sigil",
                "writing_direction": "ltr",
                "unit_tangent_vec": [1.0, 0.0],
                "strokes": prim_strokes,
            }
        ]
        if prim_strokes
        else []
    )
    p3_units = (
        [
            {
                "unit_id": "unit_heptarchia_circles_ringlets",
                "label": f"{row['name']} Circles & Ringlets",
                "script": "enochian_sigil",
                "writing_direction": "clockwise",
                "unit_tangent_vec": [1.0, 0.0],
                "strokes": circ_strokes,
            }
        ]
        if circ_strokes
        else []
    )

    bonorum_notes = []
    bonorum_fks = [row["entity_id"]]
    for b in bonorum:
        mins = json.loads(b["ministers_42_json"]) if b["ministers_42_json"] else []
        bonorum_notes.append(
            f"Heptarchia {b['planet']}: King {b['king_name']} / Prince {b['prince_name']} ({len(mins)} ministers)."
        )
        bonorum_fks.append(f"heptarchia:{b['planet']}:{b['king_name']}")

    program = {
        "ir_version": "1.0",
        "tradition_id": row["tradition_id"],
        "entity_id": row["entity_id"],
        "order_mode": "physical_fabrication_order",
        "canvas": {"width": 800.0, "height": 800.0, "units": "px", "physical_width_mm": 75.0},
        "semantic_plan": {
            "intent_or_tokens": [row["name"], row["planet"], row["king_name"] or "", row["prince_name"] or ""],
            "canonical_tables": ["enochian_heptarchia_artifacts", "enochian_heptarchia_bonorum"],
            "foreign_keys": bonorum_fks,
            "historical_notes": [
                f"John Dee, De Heptarchia Mystica ({row['witness_id']}, {row['locator']}).",
                *bonorum_notes,
            ],
            "recitation_refs": [row["locator"]],
        },
        "phases": [
            {
                "phase_id": "1_artifact_enclosure_and_titles",
                "phase_order": 1,
                "label": "Artifact Enclosure & Title/Inscription Arcs",
                "ductus_provenance": "traditional_algorithmic",
                "recitation_refs": [row["locator"]],
                "units": p1_units,
            },
            {
                "phase_id": "2_artifact_primary_geometry",
                "phase_order": 2,
                "label": f"{row['name']} Primary Geometry",
                "ductus_provenance": "traditional_algorithmic",
                "recitation_refs": [row["locator"]],
                "units": p2_units,
            },
            {
                "phase_id": "3_artifact_circles_and_ringlets",
                "phase_order": 3,
                "label": f"{row['name']} Circles & Ringlets",
                "ductus_provenance": "traditional_algorithmic",
                "recitation_refs": [row["locator"]],
                "units": p3_units,
            },
        ],
    }
    validate_stroke_program(program)
    return program


def render_heptarchia_artifact(
    sqlite_path: Path,
    entity_id: str,
    out_dir: Path = DEFAULT_OUT_DIR,
    outline_text: bool = True,
    theme: str = "wax_parchment",
    filename_suffix: str = "",
    emit_stroke_ir: bool = False,
) -> dict:
    if theme not in ("wax_parchment", "monochrome_etch"):
        raise ValueError(f"Unsupported theme: {theme}")

    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT * FROM enochian_heptarchia_artifacts WHERE entity_id = ?",
        (entity_id,),
    ).fetchone()
    conn.close()
    if not row:
        raise ValueError(f"Unknown Heptarchia artifact entity_id: {entity_id}")

    out_dir.mkdir(parents=True, exist_ok=True)
    slug = entity_id.replace(":", "_")
    svg_path = out_dir / f"{slug}{filename_suffix}.svg"
    audit_path = out_dir / f"{slug}{filename_suffix}.audit.json"

    primitives = json.loads(row["primitives_json"])
    if theme == "monochrome_etch":
        bg = "#ffffff"
        ink = "#111111"
        accent = "#111111"
        muted = "#333333"
    else:
        bg = "#f8f4e8"
        ink = "#1b140d"
        accent = PLANET_ACCENTS.get(row["planet"], "#6c3f18")
        muted = "#5a4e3c"

    cx, cy = 400.0, 400.0
    r_outer = 356.0
    r_band_mid = 324.0
    r_inner = 290.0
    r_scale = 200.0 if row["artifact_type"] == "holy_table" else 188.0

    ring_top = f"{row['name'].upper()}"
    ring_bottom = f"{row['inscription_text'].upper()}"
    footer_line = f"{row['entity_id']} | {row['witness_id']} | {row['plate_source']}"

    parts: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 800" width="800" height="800" '
        f'data-entity-id="{escape(row["entity_id"])}" data-tradition="dee_enochian_1580s" '
        f'data-witness-id="{escape(row["witness_id"])}" data-theme="{theme}" '
        f'data-outlined="{str(bool(outline_text)).lower()}">',
        f'  <rect x="0" y="0" width="800" height="800" fill="{bg}" data-role="canvas_background" />',
        f'  <g data-role="heptarchia_outer_ring" data-script="geometry" '
        f'data-label-note="De Heptarchia Mystica frame for {escape(row["name"])} ({escape(row["locator"])})">',
        f'    <circle cx="{cx}" cy="{cy}" r="{r_outer}" fill="none" stroke="{ink}" stroke-width="4.0" />',
        f'    <circle cx="{cx}" cy="{cy}" r="{r_outer - 7.0}" fill="none" stroke="{accent}" stroke-width="1.5" />',
        f'    <circle cx="{cx}" cy="{cy}" r="{r_inner}" fill="none" stroke="{ink}" stroke-width="3.2" />',
        f'    <circle cx="{cx}" cy="{cy}" r="{r_inner - 9.0}" fill="none" stroke="{accent}" stroke-width="1.0" stroke-dasharray="5 4" />',
        '  </g>',
    ]

    text_bboxes: list[dict] = []
    arc_coverage = 0.0
    font_manifest_sha256: str | None = None

    if outline_text:
        from mcp_server.engines.svg_text_outliner import (
            get_font_manifest_sha256,
            shape_and_outline_arc,
            shape_and_outline_linear,
        )

        font_manifest_sha256 = get_font_manifest_sha256()
        top_arc = shape_and_outline_arc(
            ring_top, script="latin", font_size=19.5, cx=cx, cy=cy, radius=r_band_mid,
            start_angle_deg=-90.0, bold=True, rtl=False, max_coverage=0.44, auto_fit=True,
        )
        bot_arc = shape_and_outline_arc(
            ring_bottom, script="latin", font_size=16.5, cx=cx, cy=cy, radius=r_band_mid,
            start_angle_deg=90.0, bold=False, rtl=False, max_coverage=0.44, auto_fit=True,
        )
        foot_lin = shape_and_outline_linear(
            footer_line, script="mono", font_size=10.5, x=cx, y=782.0, anchor="middle", bold=False,
        )
        arc_coverage = round(top_arc.get("arc_coverage_ratio", 0.0) + bot_arc.get("arc_coverage_ratio", 0.0), 4)
        parts.append(
            f'  <g data-role="heptarchia_title_arc" data-script="latin" data-label-note="{escape(ring_top)}">'
            f'<path d="{top_arc["d"]}" fill="{ink}" />'
            f'</g>'
        )
        parts.append(
            f'  <g data-role="heptarchia_inscription_arc" data-script="latin" data-label-note="{escape(ring_bottom)}">'
            f'<path d="{bot_arc["d"]}" fill="{accent}" />'
            f'</g>'
        )
        parts.append(
            f'  <g data-role="heptarchia_metadata_footer" data-script="mono" data-label-note="{escape(footer_line)}">'
            f'<path d="{foot_lin["d"]}" fill="{muted}" />'
            f'</g>'
        )
        text_bboxes.append({"role": "top_arc", "bbox": top_arc["bbox"], "glyph_count": top_arc["glyph_count"]})
        text_bboxes.append({"role": "bottom_arc", "bbox": bot_arc["bbox"], "glyph_count": bot_arc["glyph_count"]})
        text_bboxes.append({"role": "footer", "bbox": foot_lin["bbox"], "glyph_count": foot_lin["glyph_count"]})
    else:
        parts.extend([
            '  <defs>',
            f'    <path id="hepTopArc" d="M {cx - r_band_mid},{cy} A {r_band_mid},{r_band_mid} 0 1,1 {cx + r_band_mid},{cy}" />',
            f'    <path id="hepBotArc" d="M {cx + r_band_mid},{cy} A {r_band_mid},{r_band_mid} 0 1,1 {cx - r_band_mid},{cy}" />',
            '  </defs>',
            f'  <text font-family="EB Garamond, Georgia, serif" font-size="18" font-weight="bold" fill="{ink}" '
            f'data-role="heptarchia_title_arc" data-script="latin" data-label-note="{escape(ring_top)}">',
            f'    <textPath href="#hepTopArc" startOffset="50%" text-anchor="middle">{escape(ring_top)}</textPath>',
            '  </text>',
            f'  <text font-family="EB Garamond, Georgia, serif" font-size="15" fill="{accent}" '
            f'data-role="heptarchia_inscription_arc" data-script="latin" data-label-note="{escape(ring_bottom)}">',
            f'    <textPath href="#hepBotArc" startOffset="50%" text-anchor="middle">{escape(ring_bottom)}</textPath>',
            '  </text>',
            f'  <text x="{cx}" y="784" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="10.5" '
            f'fill="{muted}" data-role="heptarchia_metadata_footer" data-script="mono" data-label-note="{escape(footer_line)}">{escape(footer_line)}</text>',
        ])

    parts.append(
        f'  <g transform="translate({cx},{cy}) scale({r_scale})" '
        f'data-role="heptarchia_artifact_geometry" data-script="enochian_sigil" '
        f'data-label-note="{escape(row["name"])} | {escape(row["plate_source"])} | {escape(row["locator"])}">'
    )
    for prim in primitives:
        parts.append("    " + _render_primitive(prim, accent, bg))
    parts.append("  </g>")
    parts.append("</svg>")

    svg_content = "\n".join(parts) + "\n"
    svg_path.write_text(svg_content, encoding="utf-8", newline="\n")

    text_count = svg_content.count("<text") + svg_content.count("<textPath")
    audit = {
        "entity_id": row["entity_id"],
        "tradition_id": row["tradition_id"],
        "artifact_type": row["artifact_type"],
        "name": row["name"],
        "planet": row["planet"],
        "weekday": row["weekday"],
        "king_name": row["king_name"],
        "prince_name": row["prince_name"],
        "witness_id": row["witness_id"],
        "locator": row["locator"],
        "plate_source": row["plate_source"],
        "plate_sha256": row["plate_sha256"],
        "primitives_sha256": row["primitives_sha256"],
        "theme": theme,
        "outlined_text": bool(outline_text),
        "text_mode": "outlined" if outline_text else "text",
        "text_element_count": text_count,
        "font_manifest_sha256": font_manifest_sha256,
        "arc_coverage_ratio": arc_coverage,
        "text_bboxes": text_bboxes,
        "svg_file": svg_path.name,
        "svg_sha256": hashlib.sha256(svg_content.encode("utf-8")).hexdigest(),
    }
    res: dict = {"svg_path": str(svg_path), "audit_path": str(audit_path), "audit": audit}
    if emit_stroke_ir:
        prog = compile_heptarchia_stroke_program(sqlite_path, entity_id)
        ir_path = out_dir / f"{slug}{filename_suffix}.strokes.json"
        ir_path.write_text(json.dumps(prog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        audit["strokes_ir_path"] = str(ir_path)
        res["strokes_ir_path"] = str(ir_path)
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return res


def main():
    parser = argparse.ArgumentParser(description="Render deterministic De Heptarchia Mystica sacred artifact SVGs.")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--entity-id", default="all", help="Entity ID (enochian:heptarchia:*) or 'all'")
    parser.add_argument("--outline-text", action="store_true", help="Convert all text to affine-safe vector paths (0 <text>)")
    parser.add_argument("--require-outline", action="store_true", help="Assert 0 <text>/<textPath> tags in output SVG")
    parser.add_argument("--theme", choices=("wax_parchment", "monochrome_etch"), default="wax_parchment")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--filename-suffix", default="")
    parser.add_argument("--emit-stroke-ir", action="store_true")
    parser.add_argument("--self-test", action="store_true", help="Run self-test asserting all 9 SVGs render cleanly")
    args = parser.parse_args()

    if args.self_test:
        has_uhb = importlib.util.find_spec("uharfbuzz") is not None
        if args.require_outline and not has_uhb:
            raise RuntimeError("--require-outline 要求安装 uharfbuzz，但当前环境未检测到 uharfbuzz")
        st_outline = bool(has_uhb and (args.outline_text or args.require_outline or True))
        if not has_uhb:
            st_outline = False
            print("[SKIP] 未检测到 uharfbuzz，--self-test 将以普通文本模式运行（跳过轮廓化检查）")
        conn = sqlite3.connect(f"file:{args.sqlite}?mode=ro", uri=True)
        eids = [r[0] for r in conn.execute("SELECT entity_id FROM enochian_heptarchia_artifacts ORDER BY entity_id").fetchall()]
        conn.close()
        assert len(eids) == 9, f"Expected 9 Heptarchia artifacts, got {len(eids)}"
        seen_hashes = set()
        with tempfile.TemporaryDirectory(prefix="heptarchia_selftest_") as tmpdir:
            tmp_out = Path(tmpdir)
            for eid in eids:
                res = render_heptarchia_artifact(
                    args.sqlite, eid, tmp_out, outline_text=st_outline,
                    theme=args.theme, filename_suffix=args.filename_suffix,
                )
                if st_outline:
                    assert res["audit"]["text_element_count"] == 0, f"<text> leaked in {eid}"
                    assert res["audit"]["arc_coverage_ratio"] > 0.0, f"arc_coverage_ratio must be > 0 for {eid}"
                seen_hashes.add(res["audit"]["svg_sha256"])
        assert len(seen_hashes) == 9, "Duplicate Heptarchia SVG hash detected!"
        print(f"[OK] render_heptarchia_svg self-test PASSED (9/9 unique SVGs in isolated tempdir, outlined={st_outline})")
        return

    outline = bool(args.outline_text or args.require_outline)
    if args.entity_id == "all":
        conn = sqlite3.connect(f"file:{args.sqlite}?mode=ro", uri=True)
        eids = [r[0] for r in conn.execute("SELECT entity_id FROM enochian_heptarchia_artifacts ORDER BY entity_id").fetchall()]
        conn.close()
        assert len(eids) == 9, f"Expected 9 Heptarchia artifacts, got {len(eids)}"
        seen_hashes = set()
        for eid in eids:
            res = render_heptarchia_artifact(
                args.sqlite, eid, args.out_dir, outline_text=outline,
                theme=args.theme, filename_suffix=args.filename_suffix,
            )
            if args.require_outline:
                assert res["audit"]["text_element_count"] == 0, f"<text> leaked in {eid}"
            seen_hashes.add(res["audit"]["svg_sha256"])
            print(f"[OK] {eid} -> {res['svg_path']}")
        assert len(seen_hashes) == 9, "Duplicate Heptarchia SVG hash detected!"
    else:
        res = render_heptarchia_artifact(
            args.sqlite, args.entity_id, args.out_dir, outline_text=outline,
            theme=args.theme, filename_suffix=args.filename_suffix,
        )
        if args.require_outline:
            assert res["audit"]["text_element_count"] == 0, f"<text> leaked in {args.entity_id}"
        print(f"[OK] {args.entity_id} -> {res['svg_path']}")


if __name__ == "__main__":
    main()
