"""从只读 dist/canon.sqlite 动态 JOIN 希伯来经文，确定性渲染全部 9 类几何原语所罗门护符 SVG（v3.8.2 / 0.10.2，支持 --outline-text / --seal-only / --theme）。"""
import argparse, hashlib, json, math, re, sqlite3, sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

SQLITE_PATH, OUT_DIR, CANVAS_SIZE = ROOT / "dist" / "canon.sqlite", ROOT / "dist" / "svg", 1000
HEBREW_FONT = "'SBL Hebrew', 'Ezra SIL', 'Frank Ruhl Libre', 'David', serif"


def _emit_text(
    text: str,
    x: float,
    y: float,
    font_size: float,
    fill: str,
    *,
    script: str = "hebrew_square",
    anchor: str = "middle",
    rot: float = 0.0,
    bold: bool = False,
    outline_text: bool = False,
    data_role: str = "inner_inscription",
    data_label_note: str = "",
) -> str:
    note_attr = f' data-label-note="{escape(data_label_note)}"' if data_label_note else ""
    meta = f' data-role="{escape(data_role)}" data-script="{escape(script)}"{note_attr}'
    if outline_text:
        from svg_text_outliner import shape_and_outline_linear

        is_rtl = script in ("hebrew_square", "hebrew") or any("\u0590" <= ch <= "\u05ff" for ch in text)
        res = shape_and_outline_linear(
            text, script, font_size, x, y, anchor=anchor, rotate_deg=rot, bold=bold, rtl=is_rtl
        )
        if not res["d"]:
            return ""
        return f'<path d="{res["d"]}" fill="{fill}" stroke="none"{meta}/>'
    fam = HEBREW_FONT if script in ("hebrew_square", "hebrew") else ("monospace" if script in ("mono", "monospace") else "'EB Garamond', Georgia, serif")
    wt = ' font-weight="bold"' if bold else ""
    tf = f' transform="rotate({rot:.2f} {x:.2f} {y:.2f})"' if abs(rot) > 1e-4 else ""
    return (
        f'<text x="{x:.2f}" y="{y:.2f}"{tf} text-anchor="{anchor}" dominant-baseline="central" '
        f'font-family="{fam}" font-size="{font_size:.1f}"{wt} fill="{fill}"{meta}>{escape(text)}</text>'
    )


def fetch_pentacle_with_verses(conn: sqlite3.Connection, entity_id: str) -> dict:
    row = conn.execute(
        "SELECT entity_id, planet, pentacle_number, mathers_plate, mathers_figure, traditional_purpose, "
        "inner_geometry_fidelity, orthography_note, ritual_spec_json, outer_ring_mode, outer_ring_config_json, "
        "geometry_spec_json, plate_verification_json, witness_id, locator FROM solomon_pentacles WHERE entity_id = ?",
        (entity_id,),
    ).fetchone()
    if not row:
        raise ValueError(f"未找到所罗门护符 '{entity_id}'（请先调用 search_solomon_pentacles 检索闭集内护符 ID）。")
    verse_rows = conn.execute(
        "SELECT v.seq_order, v.osis_id, v.mathers_citation, v.word_start, v.word_end, v.numbering_note, "
        "h.consonantal_hebrew, h.witness_id FROM solomon_pentacle_verses v "
        "JOIN hebrew_verses h ON v.osis_id = h.osis_id WHERE v.pentacle_id = ? ORDER BY v.seq_order ASC",
        (entity_id,),
    ).fetchall()
    resolved_segments, provenance_verses = [], []
    for seq, oid, m_cit, ws, we, note, cons_heb, h_wid in verse_rows:
        sliced = " ".join(cons_heb.split()[ws:we])
        resolved_segments.append(sliced)
        provenance_verses.append(
            {
                "seq_order": seq,
                "osis_id": oid,
                "mathers_citation": m_cit,
                "slice": [ws, we],
                "resolved_hebrew": sliced,
                "verse_witness_id": h_wid,
                "numbering_note": note,
            }
        )
    return {
        "entity_id": row[0],
        "planet": row[1],
        "pentacle_number": row[2],
        "mathers_plate": row[3],
        "mathers_figure": row[4],
        "traditional_purpose": row[5],
        "inner_geometry_fidelity": row[6],
        "orthography_note": row[7],
        "ritual_spec": json.loads(row[8]),
        "outer_ring_mode": row[9],
        "outer_ring_config": json.loads(row[10]),
        "geometry_spec": json.loads(row[11]),
        "plate_verification": json.loads(row[12]) if row[12] else {},
        "witness_id": row[13],
        "locator": row[14],
        "resolved_outer_text": " ✦ ".join(resolved_segments),
        "provenance_verses": provenance_verses,
    }


def render_geometry(
    g: dict,
    cx: float,
    cy: float,
    r_base: float,
    stroke: str,
    *,
    bg_color: str = "#FAF6EE",
    outline_text: bool = False,
) -> list[str]:
    arch, els = g["archetype"], []
    if arch == "letter_grid":
        n, side = g["grid_size"], 2.0 * r_base * g["box_scale"]
        x0, y0, cell = cx - side / 2.0, cy - side / 2.0, side / n
        els.append(f'<rect x="{x0:.2f}" y="{y0:.2f}" width="{side:.2f}" height="{side:.2f}" fill="none" stroke="{stroke}" stroke-width="5" data-role="inner_primitive"/>')
        for i in range(1, n):
            els.append(f'<line x1="{x0 + i * cell:.2f}" y1="{y0:.2f}" x2="{x0 + i * cell:.2f}" y2="{y0 + side:.2f}" stroke="{stroke}" stroke-width="3" data-role="inner_primitive"/>')
            els.append(f'<line x1="{x0:.2f}" y1="{y0 + i * cell:.2f}" x2="{x0 + side:.2f}" y2="{y0 + i * cell:.2f}" stroke="{stroke}" stroke-width="3" data-role="inner_primitive"/>')
        for r in range(n):
            for c in range(n):
                col_pos = (n - 1 - c) if g["reading_direction"] == "rtl" else c
                els.append(
                    _emit_text(
                        g["cells"][r][c],
                        x0 + (col_pos + 0.5) * cell,
                        y0 + (r + 0.52) * cell,
                        cell * 0.56,
                        stroke,
                        script="hebrew_square",
                        outline_text=outline_text,
                        data_label_note=f"grid:{r},{c}:{g['cells'][r][c]}",
                    )
                )
    elif arch == "hexagram":
        R = r_base * g["radius_ratio"]
        for rot in (-90.0, 90.0):
            pts = [(cx + R * math.cos(math.radians(rot + 120 * k)), cy + R * math.sin(math.radians(rot + 120 * k))) for k in range(3)]
            els.append(f'<polygon points="{" ".join(f"{x:.2f},{y:.2f}" for x, y in pts)}" fill="none" stroke="{stroke}" stroke-width="5" stroke-linejoin="miter" data-role="inner_primitive"/>')
        els.append(_emit_text(g["center_text"], cx, cy, 44.0, stroke, bold=True, outline_text=outline_text, data_label_note=f"hexagram_center:{g['center_text']}"))
        for k, lbl in enumerate(g["outer_vertex_labels"]):
            ang = math.radians(-90 + 60 * k)
            els.append(_emit_text(lbl, cx + R * 0.78 * math.cos(ang), cy + R * 0.78 * math.sin(ang), 28.0, stroke, outline_text=outline_text, data_label_note=f"hexagram_outer:{lbl}"))
        for k, lbl in enumerate(g["inner_angle_labels"]):
            ang = math.radians(-60 + 60 * k)
            els.append(_emit_text(lbl, cx + R * 0.86 * math.cos(ang), cy + R * 0.86 * math.sin(ang), 26.0, stroke, outline_text=outline_text, data_label_note=f"hexagram_inner:{lbl}"))
    elif arch == "cross_in_square":
        side = 2.0 * r_base * g["square_scale"]
        half, arm = side / 2.0, (side / 2.0) * g["cross_arm_ratio"]
        els.append(f'<rect x="{cx - half:.2f}" y="{cy - half:.2f}" width="{side:.2f}" height="{side:.2f}" fill="none" stroke="{stroke}" stroke-width="5" data-role="inner_primitive"/>')
        els.append(f'<line x1="{cx - arm:.2f}" y1="{cy:.2f}" x2="{cx + arm:.2f}" y2="{cy:.2f}" stroke="{stroke}" stroke-width="6" data-role="inner_primitive"/>')
        els.append(f'<line x1="{cx:.2f}" y1="{cy - arm:.2f}" x2="{cx:.2f}" y2="{cy + arm:.2f}" stroke="{stroke}" stroke-width="6" data-role="inner_primitive"/>')
        for (ox, oy), lbl in zip([(-0.50, -0.50), (0.50, -0.50), (0.50, 0.50), (-0.50, 0.50)], g["cross_quadrant_labels"]):
            q_fs = min(40.0, max(18.0, (half * 0.84) / max(1.0, len(lbl) * 0.46)))
            els.append(_emit_text(lbl, cx + ox * half, cy + oy * half, q_fs, stroke, outline_text=outline_text, data_label_note=f"quadrant:{lbl}"))
        for (ox, oy), lbl in zip([(-1.12, -1.12), (1.12, -1.12), (1.12, 1.12), (-1.12, 1.12)], g["square_corner_labels"]):
            els.append(_emit_text(lbl, cx + ox * half, cy + oy * half, 32.0, stroke, outline_text=outline_text, data_label_note=f"corner:{lbl}"))
    elif arch == "cardinal_cross":
        L, W = r_base * g["arm_length_ratio"], r_base * g["arm_width_ratio"] / 2.0
        pts = [(cx - W, cy - L), (cx + W, cy - L), (cx + W, cy - W), (cx + L, cy - W), (cx + L, cy + W), (cx + W, cy + W), (cx + W, cy + L), (cx - W, cy + L), (cx - W, cy + W), (cx - L, cy + W), (cx - L, cy - W), (cx - W, cy - W)]
        els.append(f'<polygon points="{" ".join(f"{x:.2f},{y:.2f}" for x, y in pts)}" fill="none" stroke="{stroke}" stroke-width="5" data-role="inner_primitive"/>')
        for (tx, ty), lbl in zip([(cx, cy - (L + W) / 2), (cx + (L + W) / 2, cy), (cx, cy + (L + W) / 2), (cx - (L + W) / 2, cy)], g["arm_labels"]):
            els.append(_emit_text(lbl, tx, ty, 30.0, stroke, outline_text=outline_text, data_label_note=f"arm:{lbl}"))
        if g["center_symbol"]:
            sc = "hebrew_square" if any("\u0590" <= c <= "\u05ff" for c in g["center_symbol"]) else "latin"
            els.append(_emit_text(g["center_symbol"], cx, cy, 24.0, stroke, script=sc, bold=True, outline_text=outline_text, data_label_note=f"center:{g['center_symbol']}"))
    elif arch == "pentagram":
        R = r_base * g["radius_ratio"]
        pts = [(cx + R * math.cos(math.radians(-90 + 72 * idx)), cy + R * math.sin(math.radians(-90 + 72 * idx))) for idx in (0, 2, 4, 1, 3)]
        els.append(f'<polygon points="{" ".join(f"{x:.2f},{y:.2f}" for x, y in pts)}" fill="none" stroke="{stroke}" stroke-width="5" stroke-linejoin="miter" data-role="inner_primitive"/>')
        els.append(_emit_text(g["center_text"], cx, cy, 40.0, stroke, outline_text=outline_text, data_label_note=f"pentagram_center:{g['center_text']}"))
        for k, lbl in enumerate(g["vertex_labels"]):
            ang = math.radians(-90 + 72 * k)
            els.append(_emit_text(lbl, cx + R * 0.72 * math.cos(ang), cy + R * 0.72 * math.sin(ang), 28.0, stroke, outline_text=outline_text, data_label_note=f"pentagram_vertex:{lbl}"))
        for k, lbl in enumerate(g["reentrant_labels"]):
            ang = math.radians(-54 + 72 * k)
            els.append(_emit_text(lbl, cx + R * 0.64 * math.cos(ang), cy + R * 0.64 * math.sin(ang), 26.0, stroke, outline_text=outline_text, data_label_note=f"pentagram_reentrant:{lbl}"))
    elif arch == "concentric_rings":
        ratios, texts = g["ring_ratios"], g["ring_texts"]
        if g["radial_spokes"] > 0 and ratios:
            r_sp = r_base * ratios[0]
            for k in range(g["radial_spokes"]):
                ang = math.radians(-90.0 + k * (360.0 / g["radial_spokes"]))
                els.append(f'<line x1="{cx:.2f}" y1="{cy:.2f}" x2="{cx + r_sp * math.cos(ang):.2f}" y2="{cy + r_sp * math.sin(ang):.2f}" stroke="{stroke}" stroke-width="2.5" data-role="inner_primitive"/>')
        for idx, (rr, txt) in enumerate(zip(ratios, texts)):
            rad = r_base * rr
            els.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{rad:.2f}" fill="{bg_color}" stroke="{stroke}" stroke-width="4" data-role="inner_primitive"/>')
            r_txt = rad - 22.0
            if r_txt > 24.0 and txt:
                if outline_text:
                    from svg_text_outliner import shape_and_outline_arc

                    is_heb = any("\u0590" <= ch <= "\u05ff" for ch in txt)
                    arc_res = shape_and_outline_arc(txt, "hebrew_square" if is_heb else "latin", 22.0, cx, cy, r_txt, rtl=is_heb)
                    if arc_res["d"]:
                        els.append(f'<path d="{arc_res["d"]}" fill="{stroke}" stroke="none" data-role="inner_inscription" data-script="{"hebrew_square" if is_heb else "latin"}" data-label-note="inner_ring_{idx}:{escape(txt)}"/>')
                else:
                    arc_id = f"innerConcentricArc_{idx}"
                    arc_d = f"M {cx:.2f},{cy - r_txt:.2f} A {r_txt:.2f},{r_txt:.2f} 0 1,1 {cx - 0.01:.2f},{cy - r_txt:.2f}"
                    els.append(f'<defs><path id="{arc_id}" d="{arc_d}"/></defs>')
                    els.append(f'<text font-family="{HEBREW_FONT}" font-size="22" fill="{stroke}" data-role="inner_inscription" data-label-note="inner_ring_{idx}"><textPath href="#{arc_id}" startOffset="50%" text-anchor="middle">{escape(txt)}</textPath></text>')
        if g["center_text"]:
            els.append(_emit_text(g["center_text"], cx, cy, 36.0, stroke, bold=True, outline_text=outline_text, data_label_note=f"concentric_center:{g['center_text']}"))
    elif arch == "geometric_star":
        pts_n, step, R = g["points"], g["step"], r_base * g["radius_ratio"]
        verts = [(cx + R * math.cos(math.radians(-90.0 + k * (360.0 / pts_n))), cy + R * math.sin(math.radians(-90.0 + k * (360.0 / pts_n)))) for k in range(pts_n)]
        for k in range(pts_n):
            p1, p2 = verts[k], verts[(k + step) % pts_n]
            els.append(f'<line x1="{p1[0]:.2f}" y1="{p1[1]:.2f}" x2="{p2[0]:.2f}" y2="{p2[1]:.2f}" stroke="{stroke}" stroke-width="4.5" stroke-linecap="round" data-role="inner_primitive"/>')
        if g["center_text"]:
            els.append(_emit_text(g["center_text"], cx, cy, 36.0, stroke, bold=True, outline_text=outline_text, data_label_note=f"star_center:{g['center_text']}"))
        for k, lbl in enumerate(g["vertex_labels"][:pts_n]):
            ang = math.radians(-90.0 + k * (360.0 / pts_n))
            els.append(_emit_text(lbl, cx + R * 0.82 * math.cos(ang), cy + R * 0.82 * math.sin(ang), 24.0, stroke, outline_text=outline_text, data_label_note=f"star_vertex:{lbl}"))
    elif arch == "mystic_characters":
        R, frame = r_base * g["scale_ratio"], g["frame_shape"]
        if frame == "square":
            els.append(f'<rect x="{cx - R:.2f}" y="{cy - R:.2f}" width="{2 * R:.2f}" height="{2 * R:.2f}" fill="none" stroke="{stroke}" stroke-width="4.5" data-role="inner_primitive"/>')
        elif frame == "octagon":
            oct_pts = [(cx + R * math.cos(math.radians(-67.5 + 45 * k)), cy + R * math.sin(math.radians(-67.5 + 45 * k))) for k in range(8)]
            els.append(f'<polygon points="{" ".join(f"{x:.2f},{y:.2f}" for x, y in oct_pts)}" fill="none" stroke="{stroke}" stroke-width="4.5" data-role="inner_primitive"/>')
        else:
            els.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{R:.2f}" fill="none" stroke="{stroke}" stroke-width="4.5" data-role="inner_primitive"/>')
        if g["center_text"]:
            els.append(_emit_text(g["center_text"], cx, cy, 34.0, stroke, bold=True, outline_text=outline_text, data_label_note=f"mystic_center:{g['center_text']}"))
        for k, lbl in enumerate(g["sector_labels"]):
            ang = math.radians(-90.0 + k * (360.0 / max(1, len(g["sector_labels"]))))
            els.append(_emit_text(lbl, cx + R * 0.78 * math.cos(ang), cy + R * 0.78 * math.sin(ang), 22.0, stroke, outline_text=outline_text, data_label_note=f"mystic_sector:{lbl}"))
        for node in g["sigil_nodes"]:
            nx, ny = cx + node["x_norm"] * R * 0.65, cy + node["y_norm"] * R * 0.65
            if node.get("has_terminal_ring"):
                els.append(f'<circle cx="{nx:.2f}" cy="{ny:.2f}" r="14" fill="none" stroke="{stroke}" stroke-width="2.2" data-role="inner_primitive"/>')
            els.append(_emit_text(node["glyph_label"], nx, ny, 22.0, stroke, outline_text=outline_text, data_label_note=f"sigil_node:{node['glyph_label']}"))
    elif arch == "exact_vector_plate":
        safe_path_re = re.compile(r"^[MmLlHhVvCcSsQqTtAaZz0-9\s,\.\-\+]+$")
        els.append(f'<g transform="translate({cx:.2f},{cy:.2f}) scale({r_base:.4f})">')
        for pr in g["primitives"]:
            kind = pr["kind"]
            sw = float(pr.get("stroke_width", 3.6))
            sw_s = sw / r_base
            ln = pr.get("label_note", "")
            note_attr = f' data-label-note="{escape(ln)}"' if ln else ""
            if kind == "line":
                dash = f' stroke-dasharray="{6.0 / r_base:.6f},{4.0 / r_base:.6f}"' if pr.get("dashed") else ""
                els.append(
                    f'  <line x1="{pr["x1"]:.4f}" y1="{pr["y1"]:.4f}" x2="{pr["x2"]:.4f}" y2="{pr["y2"]:.4f}" '
                    f'stroke="{stroke}" stroke-width="{sw_s:.6f}" stroke-linecap="round"{dash} data-role="inner_primitive"{note_attr}/>'
                )
            elif kind == "circle":
                fm = pr.get("fill_mode", "none")
                fill_col = bg_color if fm == "bg" else (stroke if fm == "stroke" else "none")
                els.append(
                    f'  <circle cx="{pr["cx"]:.4f}" cy="{pr["cy"]:.4f}" r="{pr["r"]:.4f}" '
                    f'fill="{fill_col}" stroke="{stroke}" stroke-width="{sw_s:.6f}" data-role="inner_primitive"{note_attr}/>'
                )
            elif kind == "polygon":
                pts_str = " ".join(f"{pt[0]:.4f},{pt[1]:.4f}" for pt in pr["points"])
                fm = pr.get("fill_mode", "none")
                fill_col = bg_color if fm == "bg" else "none"
                tag = "polygon" if pr.get("closed", True) else "polyline"
                els.append(
                    f'  <{tag} points="{pts_str}" fill="{fill_col}" stroke="{stroke}" '
                    f'stroke-width="{sw_s:.6f}" stroke-linejoin="miter" data-role="inner_primitive"{note_attr}/>'
                )
            elif kind == "path":
                d_val = pr["d_norm"].strip()
                if not safe_path_re.match(d_val):
                    raise ValueError(f"非法 exact_vector_plate SVG path: {d_val!r}")
                fm = pr.get("fill_mode", "none")
                fill_col = bg_color if fm == "bg" else (stroke if fm == "stroke" else "none")
                els.append(
                    f'  <path d="{escape(d_val)}" fill="{fill_col}" stroke="{stroke}" '
                    f'stroke-width="{sw_s:.6f}" stroke-linecap="round" stroke-linejoin="round" data-role="inner_primitive"{note_attr}/>'
                )
        els.append("</g>")
        for ins in g.get("inscriptions", []):
            tx, ty = cx + ins["x"] * r_base, cy + ins["y"] * r_base
            rot = float(ins.get("rotate_deg", 0.0))
            fs = r_base * float(ins.get("font_size_ratio", 0.085))
            sc = ins.get("script", "hebrew_square")
            anc = ins.get("anchor", "middle")
            els.append(
                _emit_text(
                    ins["text"],
                    tx,
                    ty,
                    fs,
                    stroke,
                    script=sc,
                    anchor=anc,
                    rot=rot,
                    bold=bool(ins.get("bold")),
                    outline_text=outline_text,
                    data_role="inner_inscription",
                    data_label_note=f"inscription:{ins['text']}",
                )
            )
    return [e for e in els if e]


def render_pentacle_svg(
    data: dict,
    out_dir: Path,
    *,
    outline_text: bool = False,
    seal_only: bool = False,
    theme: str = "ritual_color",
    filename_suffix: str = "",
) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    cx = cy = CANVAS_SIZE / 2.0
    r_max, ring = CANVAS_SIZE * 0.46, data["outer_ring_config"]
    r_out, r_in = r_max * ring["ring_ratio_outer"], r_max * ring["ring_ratio_inner"]
    r_text = (r_out + r_in) / 2.0
    if theme == "monochrome_etch":
        stroke, bg_color, footer_col = "#111111", "#FFFFFF", "#333333"
    else:
        stroke, bg_color, footer_col = data["ritual_spec"]["color_hex"], "#FAF6EE", "#6B6155"

    inner_svg = render_geometry(data["geometry_spec"], cx, cy, r_in, stroke, bg_color=bg_color, outline_text=outline_text)
    outer_text = data["resolved_outer_text"] or " · ".join(ring.get("literal_entries", []))
    ring_font_sz = max(20.0, min(36.0, (2 * math.pi * r_text * 0.85) / max(18, len(outer_text) * 0.62)))
    is_hebrew_ring = (data["outer_ring_mode"] == "biblical_osis") or any("\u05d0" <= ch <= "\u05ea" for ch in outer_text)
    ring_script = "hebrew_square" if is_hebrew_ring else "latin"

    defs_line = ""
    arc_coverage_ratio = None
    if outline_text:
        from svg_text_outliner import get_font_manifest_sha256, shape_and_outline_arc

        arc_res = shape_and_outline_arc(
            outer_text,
            ring_script,
            ring_font_sz,
            cx,
            cy,
            r_text,
            start_angle_deg=float(ring.get("start_angle_deg", -90.0)),
            bold=False,
            rtl=is_hebrew_ring,
            max_coverage=0.92,
            auto_fit=True,
        )
        arc_coverage_ratio = arc_res["arc_coverage_ratio"]
        outer_ring_el = (
            f'  <path d="{arc_res["d"]}" fill="{stroke}" stroke="none" '
            f'data-role="outer_ring" data-script="{ring_script}" data-label-note="outer_ring_text"/>'
            if arc_res["d"]
            else ""
        )
    else:
        text_arc_d = f"M {cx:.2f},{cy - r_text:.2f} A {r_text:.2f},{r_text:.2f} 0 1,1 {cx - 0.01:.2f},{cy - r_text:.2f}"
        defs_line = f'  <defs><path id="outerVerseArc" d="{text_arc_d}"/></defs>'
        dir_attrs = ' direction="rtl" unicode-bidi="embed"' if is_hebrew_ring else ""
        outer_ring_el = (
            f'  <text font-family="{HEBREW_FONT}" font-size="{ring_font_sz:.1f}" fill="{stroke}"{dir_attrs} '
            f'data-role="outer_ring" data-script="{ring_script}" data-label-note="outer_ring_text">'
            f'<textPath href="#outerVerseArc" startOffset="50%" text-anchor="middle">{escape(outer_text)}</textPath></text>'
        )

    fidelity = data.get("inner_geometry_fidelity", "exact_plate_transcription")
    subtitle_el = ""
    if not seal_only:
        sub_txt = (
            "外环原典经文 / 内圈示意构图 (Outer: Attested Text | Inner: Schematic Placeholder)"
            if fidelity == "schematic_placeholder"
            else f'{data["entity_id"]} | {data["locator"]} [{fidelity}]'
        )
        if outline_text:
            subtitle_el = "  " + _emit_text(
                sub_txt, cx, CANVAS_SIZE - 16.0, 11.5, footer_col, script="mono", outline_text=True, data_role="footer_label"
            )
        else:
            subtitle_el = f'  <text x="{cx:.2f}" y="{CANVAS_SIZE - 16:.2f}" text-anchor="middle" font-family="monospace" font-size="12" fill="{footer_col}" data-role="footer_label">{escape(sub_txt)}</text>'

    svg_lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{CANVAS_SIZE}" height="{CANVAS_SIZE}" viewBox="0 0 {CANVAS_SIZE} {CANVAS_SIZE}">',
        f'  <title>{escape(data["entity_id"])} ({escape(data["locator"])}) [{escape(fidelity)}]</title>',
    ]
    if defs_line:
        svg_lines.append(defs_line)
    svg_lines.extend(
        [
            f'  <rect width="100%" height="100%" fill="{bg_color}"/>',
            f'  <circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r_out:.2f}" fill="none" stroke="{stroke}" stroke-width="6" data-role="outer_ring" data-label-note="outer_border_circle"/>',
            f'  <circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r_in:.2f}" fill="none" stroke="{stroke}" stroke-width="5" data-role="outer_ring" data-label-note="inner_border_circle"/>',
        ]
    )
    if outer_ring_el:
        svg_lines.append(outer_ring_el)
    svg_lines.extend([f"  {line}" for line in inner_svg])
    if subtitle_el:
        svg_lines.append(subtitle_el)
    svg_lines.append("</svg>")

    safe_name = data["entity_id"].replace(":", "_")
    ev = data.get("election_audit")
    if ev:
        loc = ev.get("location", {})
        tag_src = f"{ev.get('evaluated_utc','')}|{loc.get('latitude','')}|{loc.get('longitude','')}"
        safe_name = f"{safe_name}_el_{hashlib.sha256(tag_src.encode('utf-8')).hexdigest()[:8]}"
    svg_path, audit_path = out_dir / f"{safe_name}{filename_suffix}.svg", out_dir / f"{safe_name}{filename_suffix}.audit.json"
    svg_content = "\n".join(svg_lines)
    svg_path.write_text(svg_content, encoding="utf-8", newline="\n")

    audit_payload = dict(data)
    audit_payload["theme"] = theme
    audit_payload["seal_only"] = seal_only
    if outline_text:
        from svg_text_outliner import get_font_manifest_sha256

        audit_payload["text_mode"] = "outlined"
        audit_payload["font_manifest_sha256"] = get_font_manifest_sha256()
        audit_payload["text_element_count"] = svg_content.count("<text")
        audit_payload["arc_coverage_ratio"] = arc_coverage_ratio
    else:
        audit_payload["text_mode"] = "text"
    audit_path.write_text(json.dumps(audit_payload, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    return svg_path, audit_path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sqlite", type=Path, default=SQLITE_PATH)
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--entity-id", default="all")
    parser.add_argument("--outline-text", action="store_true")
    parser.add_argument("--seal-only", action="store_true")
    parser.add_argument("--theme", choices=["ritual_color", "monochrome_etch"], default="ritual_color")
    args = parser.parse_args()
    conn = sqlite3.connect(f"file:{args.sqlite}?mode=ro", uri=True)
    ids = (
        [r[0] for r in conn.execute("SELECT entity_id FROM solomon_pentacles ORDER BY mathers_figure").fetchall()]
        if args.entity_id == "all"
        else [args.entity_id]
    )
    for eid in ids:
        svg_p, _ = render_pentacle_svg(
            fetch_pentacle_with_verses(conn, eid),
            args.out_dir,
            outline_text=args.outline_text,
            seal_only=args.seal_only,
            theme=args.theme,
        )
        print(f"[OK] {eid} -> {svg_p}")
    conn.close()


if __name__ == "__main__":
    main()
