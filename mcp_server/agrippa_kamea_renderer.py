"""从只读 dist/canon.sqlite 读取阿格里帕七大幻方，按希伯来 Gematria + Aiq Beker 渲染确定性 SVG 与多阶避让弧仪轨笔画序 IR（v4.0.2 / 1.0.2）。"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from ductus_glyphs import layout_hebrew_stam_word
from ritual_stroke_ir import validate_stroke_program

HEBREW_ONLY_RE = re.compile(r"^[\u05D0-\u05EA\s]+$")
HEBREW_STANDARD = {"א": 1, "ב": 2, "ג": 3, "ד": 4, "ה": 5, "ו": 6, "ז": 7, "ח": 8, "ט": 9, "י": 10, "כ": 20, "ל": 30, "מ": 40, "נ": 50, "ס": 60, "ע": 70, "פ": 80, "צ": 90, "ק": 100, "ר": 200, "ש": 300, "ת": 400, "ך": 20, "ם": 40, "ן": 50, "ף": 80, "ץ": 90}
HEBREW_GADOL = {**HEBREW_STANDARD, "ך": 500, "ם": 600, "ן": 700, "ף": 800, "ץ": 900}
PLANET_COLORS = {"saturn": "#1E1E22", "jupiter": "#1F4E8C", "mars": "#9E2A2B", "sun": "#B07D18", "venus": "#1E6B43", "mercury": "#5B3A70", "moon": "#3B4F6B"}
VALID_SIGIL_STYLES = {"hermetic_kamea_path", "agrippa_ringlet"}


def compute_hebrew_reduction(hebrew_text: str, grid_order: int, mode: str = "standard"):
    cleaned = hebrew_text.strip()
    if not cleaned or not HEBREW_ONLY_RE.match(cleaned):
        raise ValueError("阿格里帕 1533 体系严格禁止拉丁/英文字母入阵！必须输入纯希伯来辅音。")
    table, max_cell, total, steps = (HEBREW_GADOL if mode == "gadol" else HEBREW_STANDARD), grid_order * grid_order, 0, []
    for ch in cleaned:
        if ch.isspace():
            continue
        raw_v = table[ch]
        total += raw_v
        v = raw_v
        while v > max_cell and v % 10 == 0:
            v //= 10
        while v > max_cell:
            v = sum(int(d) for d in str(v))
        steps.append({"hebrew_char": ch, "raw_gematria": raw_v, "kamea_cell_number": v})
    return total, steps


def _emit_kamea_text(
    text: str,
    x: float,
    y: float,
    font_size: float,
    fill: str,
    script: str = "mono",
    bold: bool = False,
    outline_text: bool = False,
) -> str:
    if outline_text:
        from svg_text_outliner import shape_and_outline_linear

        res = shape_and_outline_linear(
            text=text,
            script=script,
            font_size=float(font_size),
            x=float(x),
            y=float(y),
            anchor="start",
            rotate_deg=0.0,
            bold=bold,
            rtl=False,
            vertical_align="baseline",
        )
        return f'  <path d="{res["d"]}" fill="{fill}" stroke="none"/>' if res["d"] else ""
    ff = "Georgia, serif" if script == "serif" else "monospace"
    wa = ' font-weight="bold"' if bold else ""
    return f'  <text x="{x:.1f}" y="{y:.1f}" font-family="{ff}" font-size="{font_size}"{wa} fill="{fill}">{escape(text)}</text>'


def _circle_cubic_path(cx: float, cy: float, r: float) -> tuple[str, list[float], list[float]]:
    """Return affine-safe 4-cubic closed circle path starting at top (cx, cy - r)."""
    k = 0.5522847498 * r
    x0, y0 = round(cx, 3), round(cy - r, 3)
    d = (
        f"M {x0:.3f} {y0:.3f} "
        f"C {cx + k:.3f} {cy - r:.3f} {cx + r:.3f} {cy - k:.3f} {cx + r:.3f} {cy:.3f} "
        f"C {cx + r:.3f} {cy + k:.3f} {cx + k:.3f} {cy + r:.3f} {cx:.3f} {cy + r:.3f} "
        f"C {cx - k:.3f} {cy + r:.3f} {cx - r:.3f} {cy + k:.3f} {cx - r:.3f} {cy:.3f} "
        f"C {cx - r:.3f} {cy - k:.3f} {cx - k:.3f} {cy - r:.3f} {x0:.3f} {y0:.3f} Z"
    )
    return d, [x0, y0], [x0, y0]


def _teardrop_self_loop_path(cx: float, cy: float, cell_px: float, loop_index: int = 0) -> tuple[str, list[float], list[float]]:
    """Build a single-line teardrop self-loop starting and ending at (cx, cy) using 2 symmetric Q curves."""
    ang = math.radians(-45.0 + loop_index * 90.0)
    ux, uy = math.cos(ang), math.sin(ang)
    px, py = -uy, ux
    reach = max(14.0, 0.34 * cell_px)
    spread = max(10.0, 0.24 * cell_px)
    tip_x, tip_y = round(cx + ux * reach, 3), round(cy + uy * reach, 3)
    c1x, c1y = round(cx + ux * (reach * 0.68) + px * spread, 3), round(cy + uy * (reach * 0.68) + py * spread, 3)
    c2x, c2y = round(cx + ux * (reach * 0.68) - px * spread, 3), round(cy + uy * (reach * 0.68) - py * spread, 3)
    sx, sy = round(cx, 3), round(cy, 3)
    d = f"M {sx:.3f} {sy:.3f} Q {c1x:.3f} {c1y:.3f} {tip_x:.3f} {tip_y:.3f} Q {c2x:.3f} {c2y:.3f} {sx:.3f} {sy:.3f}"
    return d, [sx, sy], [sx, sy]


def _build_kamea_sigil_strokes(
    pts: list[tuple[float, float]],
    stroke_steps: list[dict[str, Any]],
    cell_px: float,
    sigil_style: str = "hermetic_kamea_path",
) -> list[dict[str, Any]]:
    """Build ordered single-line strokes for a Kamea sigil with multi-order avoidance arcs and self-loops."""
    if sigil_style not in VALID_SIGIL_STYLES:
        raise ValueError(f"Unsupported sigil_style: {sigil_style!r} (allowed: {sorted(VALID_SIGIL_STYLES)})")

    # Pre-count undirected edge multiplicities for non-self transitions
    edge_totals: dict[tuple[int, int], int] = {}
    for i in range(len(stroke_steps) - 1):
        a = int(stroke_steps[i]["kamea_cell_number"])
        b = int(stroke_steps[i + 1]["kamea_cell_number"])
        if a != b:
            key = (min(a, b), max(a, b))
            edge_totals[key] = edge_totals.get(key, 0) + 1

    edge_seen: dict[tuple[int, int], int] = {}
    self_loop_seen: dict[int, int] = {}
    strokes: list[dict[str, Any]] = []
    seq = 0

    def _add(d: str, spt: list[float], ept: list[float], role: str, note: str, meta: dict[str, Any] | None = None) -> None:
        nonlocal seq
        seq += 1
        rec: dict[str, Any] = {
            "seq_id": seq,
            "d": d,
            "start_pt": spt,
            "end_pt": ept,
            "stroke_role": role,
            "ductus_provenance": "traditional_algorithmic",
            "note": note,
            "recitation_ref": None,
        }
        if meta:
            rec["_meta"] = meta
        strokes.append(rec)

    # 1. Start marker (start_circle for hermetic_kamea_path; ringlet for agrippa_ringlet)
    r_start = max(7.5, min(11.0, cell_px * 0.14))
    d_start, s_start, e_start = _circle_cubic_path(pts[0][0], pts[0][1], r_start)
    if sigil_style == "hermetic_kamea_path":
        _add(
            d_start,
            s_start,
            e_start,
            "start_circle",
            f"hermetic_kamea_path start circle at cell {stroke_steps[0]['kamea_cell_number']} ({stroke_steps[0]['hebrew_char']}); modern standardized convention, not explicit in Agrippa 1533 text",
        )
    else:
        _add(
            d_start,
            s_start,
            e_start,
            "ringlet",
            f"agrippa_ringlet opening woodcut ringlet at cell {stroke_steps[0]['kamea_cell_number']} ({stroke_steps[0]['hebrew_char']})",
        )

    # 2. Letter-to-letter transitions with multi-order avoidance arcs & self-loops
    last_vec = (1.0, 0.0)
    for i in range(len(stroke_steps) - 1):
        a = int(stroke_steps[i]["kamea_cell_number"])
        b = int(stroke_steps[i + 1]["kamea_cell_number"])
        p0, p1 = pts[i], pts[i + 1]
        ch_a, ch_b = stroke_steps[i]["hebrew_char"], stroke_steps[i + 1]["hebrew_char"]

        if a == b:
            l_idx = self_loop_seen.get(a, 0)
            self_loop_seen[a] = l_idx + 1
            d_loop, s_loop, e_loop = _teardrop_self_loop_path(p0[0], p0[1], cell_px, loop_index=l_idx)
            _add(
                d_loop,
                s_loop,
                e_loop,
                "sigil_self_loop",
                f"{sigil_style} self-loop at repeated cell {a} ({ch_a}->{ch_b}, loop #{l_idx+1})",
                meta={"edge": [a, b], "is_self_loop": True},
            )
            continue

        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        seg_len = math.hypot(dx, dy)
        if seg_len > 1e-6:
            last_vec = (dx / seg_len, dy / seg_len)

        key = (min(a, b), max(a, b))
        m_total = edge_totals[key]
        k_idx = edge_seen.get(key, 0)
        edge_seen[key] = k_idx + 1

        sx, sy = round(p0[0], 3), round(p0[1], 3)
        ex, ey = round(p1[0], 3), round(p1[1], 3)

        if m_total == 1:
            d_seg = f"M {sx:.3f} {sy:.3f} L {ex:.3f} {ey:.3f}"
            ctrl_meta = None
        else:
            # Canonical normal anchored on (min_cell -> max_cell) so symmetric slots never collide
            if a < b:
                cdx, cdy = dx, dy
            else:
                cdx, cdy = -dx, -dy
            cn_x, cn_y = -cdy / seg_len, cdx / seg_len
            max_off = min(0.34 * cell_px, 0.22 * seg_len)
            half_span = (m_total - 1) * 0.5
            slot = k_idx - half_span
            off = (slot / half_span) * max_off if half_span > 0 else 0.0
            mid_x, mid_y = (p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5
            ctrl_x = round(mid_x + 2.0 * off * cn_x, 3)
            ctrl_y = round(mid_y + 2.0 * off * cn_y, 3)
            d_seg = f"M {sx:.3f} {sy:.3f} Q {ctrl_x:.3f} {ctrl_y:.3f} {ex:.3f} {ey:.3f}"
            ctrl_meta = {"edge": [a, b], "m_total": m_total, "pass_index": k_idx, "offset_px": round(off, 4), "ctrl": [ctrl_x, ctrl_y]}

        _add(
            d_seg,
            [sx, sy],
            [ex, ey],
            "sigil_segment",
            f"{sigil_style} step {i+1}->{i+2}: {ch_a}({a})->{ch_b}({b}) [pass {k_idx+1}/{m_total}]",
            meta=ctrl_meta,
        )

    # 3. Terminal marker (perpendicular terminal_bar for hermetic_kamea_path; closing ringlet for agrippa_ringlet)
    if len(pts) >= 2:
        ang = math.atan2(last_vec[1], last_vec[0]) + math.pi * 0.5
    else:
        ang = math.pi * 0.5

    if sigil_style == "hermetic_kamea_path":
        half_bar = max(10.0, min(13.0, cell_px * 0.16))
        bx0 = round(pts[-1][0] - half_bar * math.cos(ang), 3)
        by0 = round(pts[-1][1] - half_bar * math.sin(ang), 3)
        bx1 = round(pts[-1][0] + half_bar * math.cos(ang), 3)
        by1 = round(pts[-1][1] + half_bar * math.sin(ang), 3)
        _add(
            f"M {bx0:.3f} {by0:.3f} L {bx1:.3f} {by1:.3f}",
            [bx0, by0],
            [bx1, by1],
            "terminal_bar",
            f"hermetic_kamea_path perpendicular terminal bar at cell {stroke_steps[-1]['kamea_cell_number']} ({stroke_steps[-1]['hebrew_char']}); modern standardized convention",
        )
    else:
        d_end, s_end, e_end = _circle_cubic_path(pts[-1][0], pts[-1][1], r_start * 0.92)
        _add(
            d_end,
            s_end,
            e_end,
            "ringlet",
            f"agrippa_ringlet closing woodcut ringlet at cell {stroke_steps[-1]['kamea_cell_number']} ({stroke_steps[-1]['hebrew_char']})",
        )

    return strokes


def compile_agrippa_stroke_program(
    sqlite_path: Path,
    planet: str,
    name_query: str,
    allow_custom_hebrew: bool = False,
    gematria_mode: str = "standard",
    sigil_style: str = "hermetic_kamea_path",
    include_hebrew_header_strokes: bool = True,
) -> dict[str, Any]:
    """Compile a validated Ritual Stroke Program IR for an Agrippa Kamea planetary sigil."""
    if sigil_style not in VALID_SIGIL_STYLES:
        raise ValueError(f"Unsupported sigil_style: {sigil_style!r} (allowed: {sorted(VALID_SIGIL_STYLES)})")
    planet_norm = planet.lower().strip()
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    scale_info: dict[str, Any] | None = None
    try:
        k_row = conn.execute(
            "SELECT entity_id, grid_order, magic_constant, sum_total, matrix_json, correspondences_json, witness_id, locator FROM agrippa_kameas WHERE planet = ?",
            (planet_norm,),
        ).fetchone()
        if not k_row:
            raise ValueError(f"未找到行星幻方: {planet}")
        entity_id, n, magic_const, _, mat_json, corr_json, k_wid, k_loc = k_row
        matrix = json.loads(mat_json)
        pos_map = {matrix[r][c]: (r, c) for r in range(n) for c in range(n)}
        name_rows = conn.execute(
            "SELECT role, transliteration, hebrew_consonants, gematria_mode, gematria_value, path_numbers_json, witness_id, locator FROM agrippa_canonical_names WHERE entity_id = ?",
            (entity_id,),
        ).fetchall()

        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "agrippa_divine_scales" in tables:
            s_row = conn.execute(
                "SELECT entity_id, scale_number, title, celestial_world_json, witness_id, locator "
                "FROM agrippa_divine_scales WHERE scale_number = ? LIMIT 1",
                (n,),
            ).fetchone()
            if s_row:
                scale_info = {
                    "entity_id": s_row[0],
                    "scale_number": s_row[1],
                    "title": s_row[2],
                    "celestial_world": json.loads(s_row[3]),
                    "witness_id": s_row[4],
                    "locator": s_row[5],
                }
    finally:
        conn.close()

    matched_canon = next((nr for nr in name_rows if name_query.strip().lower() == nr[1].lower() or name_query.strip() == nr[2]), None)
    if matched_canon:
        role, translit, heb_text, g_mode, _, _, n_wid, n_loc = matched_canon
        is_canonical_name = True
    else:
        if not allow_custom_hebrew:
            raise ValueError(f"'{name_query}' 不在 {planet_norm} 的阿格里帕原典名录中。")
        role, translit, heb_text, g_mode, n_wid, n_loc, is_canonical_name = (
            "custom_hebrew_phrase",
            "Custom Hebrew",
            name_query.strip(),
            gematria_mode,
            k_wid,
            "User-supplied Hebrew phrase mapped onto Agrippa II.22 Kamea",
            False,
        )

    gematria_total, stroke_steps = compute_hebrew_reduction(heb_text, n, g_mode)
    for st in stroke_steps:
        r, c = pos_map[st["kamea_cell_number"]]
        st["grid_rc"] = [r, c]

    cell_px = float(max(58, min(115, 560 // n)))
    grid_px = cell_px * n
    margin_l, margin_t = 64.0, 124.0
    canvas_w = margin_l * 2.0 + grid_px
    canvas_h = margin_t + grid_px + 64.0
    pts = [(margin_l + (st["grid_rc"][1] + 0.5) * cell_px, margin_t + (st["grid_rc"][0] + 0.5) * cell_px) for st in stroke_steps]

    raw_sigil_strokes = _build_kamea_sigil_strokes(pts, stroke_steps, cell_px, sigil_style=sigil_style)
    sigil_strokes = [{k: v for k, v in st.items() if k != "_meta"} for st in raw_sigil_strokes]
    next_seq = len(sigil_strokes) + 1

    role_classification = (
        "benefic_intelligence" if role == "intelligence" else ("daimonic_spirit" if role == "spirit" else role)
    )

    phases: list[dict[str, Any]] = [
        {
            "phase_id": "1_kamea_sigil_tracing",
            "phase_order": 1,
            "label": f"Kamea Sigil Tracing ({sigil_style}) — {translit} ({role_classification})",
            "ductus_provenance": "traditional_algorithmic",
            "recitation_refs": [f"{n_wid}: {n_loc}"],
            "units": [
                {
                    "unit_id": "unit_kamea_sigil",
                    "label": f"{planet_norm.upper()} {n}x{n} Kamea sigil ({sigil_style})",
                    "script": "sigil",
                    "writing_direction": "ltr",
                    "unit_tangent_vec": [1.0, 0.0],
                    "strokes": sigil_strokes,
                }
            ],
        }
    ]

    if include_hebrew_header_strokes:
        heb_words = [w for w in heb_text.strip().split() if w]
        heb_units: list[dict[str, Any]] = []
        # Arrange Hebrew words in RTL order across the top header
        total_chars = sum(len(w) for w in heb_words) + max(0, len(heb_words) - 1)
        heb_fs = min(30.0, max(16.0, (grid_px * 0.78) / max(1, total_chars * 1.18)))
        word_gap = heb_fs * 1.4
        word_widths = [len(w) * heb_fs * 1.18 for w in heb_words]
        total_w = sum(word_widths) + max(0, len(heb_words) - 1) * word_gap
        cur_right_x = margin_l + grid_px * 0.5 + total_w * 0.5
        for w_idx, hw in enumerate(heb_words):
            w_cx = cur_right_x - word_widths[w_idx] * 0.5
            cur_right_x -= word_widths[w_idx] + word_gap
            laid = layout_hebrew_stam_word(hw, cx=w_cx, cy=margin_t * 0.52, font_size=heb_fs, angle_deg=0.0)
            h_strokes: list[dict[str, Any]] = []
            for st in laid["strokes"]:
                h_strokes.append(
                    {
                        "seq_id": next_seq,
                        "d": st["d"],
                        "start_pt": st["start_pt"],
                        "end_pt": st["end_pt"],
                        "stroke_role": st["stroke_role"],
                        "ductus_provenance": st["ductus_provenance"],
                        "note": st["note"],
                        "recitation_ref": None,
                    }
                )
                next_seq += 1
            heb_units.append(
                {
                    "unit_id": f"unit_hebrew_header_{w_idx+1}",
                    "label": f"Hebrew STAM Header Word #{w_idx+1}: {hw}",
                    "script": "hebrew",
                    "writing_direction": "rtl",
                    "unit_tangent_vec": laid["unit_tangent_vec"],
                    "glyph_centers": laid["glyph_centers"],
                    "strokes": h_strokes,
                }
            )
        phases.append(
            {
                "phase_id": "2_hebrew_name_inscription",
                "phase_order": 2,
                "label": f"Hebrew STAM RTL Name Inscription ({heb_text})",
                "ductus_provenance": "attested_scribal_epigraphic",
                "recitation_refs": [f"{n_wid}: {n_loc}"],
                "units": heb_units,
            }
        )

    safe_nm = re.sub(r"[^a-zA-Z0-9_]+", "_", translit.lower()).strip("_") or "canonical"
    fks = [entity_id]
    if scale_info:
        fks.append(scale_info["entity_id"])

    program: dict[str, Any] = {
        "ir_version": "1.0",
        "tradition_id": "agrippa_1533",
        "entity_id": f"agrippa:sigil:{planet_norm}:{safe_nm}",
        "order_mode": "physical_fabrication_order",
        "canvas": {
            "width": round(canvas_w, 2),
            "height": round(canvas_h, 2),
            "units": "px",
            "physical_width_mm": 80.0,
        },
        "semantic_plan": {
            "intent_or_tokens": [planet_norm, translit, heb_text, role],
            "canonical_tables": ["agrippa_kameas", "agrippa_canonical_names", "agrippa_divine_scales"],
            "foreign_keys": fks,
            "historical_notes": [
                f"Entity classification: role={role} ({role_classification}); witness={n_wid} ({n_loc}).",
                f"Sigil style={sigil_style} (traditional_algorithmic: Agrippa 1533 Book II.22 provides the Kamea & canonical Hebrew names; start-circle/terminal-bar tracing is a later Hermetic standardization).",
                f"Gematria ({g_mode})={gematria_total}, Kamea order={n}x{n}, magic constant={magic_const}.",
            ],
            "recitation_refs": [f"{n_wid}: {n_loc}"],
            "entity_role": role,
            "entity_role_classification": role_classification,
            "divine_scale": scale_info,
            "path_numbers": [st["kamea_cell_number"] for st in stroke_steps],
            "is_canonical_name": is_canonical_name,
        },
        "phases": phases,
    }

    validate_stroke_program(program)
    return program


def render_agrippa_kamea(
    sqlite_path: Path,
    planet: str,
    name_query: str,
    out_dir: Path,
    allow_custom_hebrew: bool = False,
    gematria_mode: str = "standard",
    election_audit: dict[str, Any] | None = None,
    outline_text: bool = False,
    filename_suffix: str = "",
    sigil_style: str = "hermetic_kamea_path",
    emit_stroke_ir: bool = False,
) -> dict[str, Any]:
    if sigil_style not in VALID_SIGIL_STYLES:
        raise ValueError(f"Unsupported sigil_style: {sigil_style!r} (allowed: {sorted(VALID_SIGIL_STYLES)})")
    planet = planet.lower().strip()
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        k_row = conn.execute(
            "SELECT entity_id, grid_order, magic_constant, sum_total, matrix_json, correspondences_json, witness_id, locator FROM agrippa_kameas WHERE planet = ?",
            (planet,),
        ).fetchone()
        if not k_row:
            raise ValueError(f"未找到行星幻方: {planet}")
        entity_id, n, magic_const, _, mat_json, corr_json, k_wid, k_loc = k_row
        matrix = json.loads(mat_json)
        pos_map = {matrix[r][c]: (r, c) for r in range(n) for c in range(n)}
        name_rows = conn.execute(
            "SELECT role, transliteration, hebrew_consonants, gematria_mode, gematria_value, path_numbers_json, witness_id, locator FROM agrippa_canonical_names WHERE entity_id = ?",
            (entity_id,),
        ).fetchall()
    finally:
        conn.close()
    matched_canon = next((nr for nr in name_rows if name_query.strip().lower() == nr[1].lower() or name_query.strip() == nr[2]), None)
    if matched_canon:
        role, translit, heb_text, g_mode, _, _, n_wid, n_loc = matched_canon
        is_canonical_name = True
    else:
        if not allow_custom_hebrew:
            raise ValueError(f"'{name_query}' 不在 {planet} 的阿格里帕原典名录中。")
        role, translit, heb_text, g_mode, n_wid, n_loc, is_canonical_name = (
            "custom_hebrew_phrase",
            "Custom Hebrew",
            name_query.strip(),
            gematria_mode,
            k_wid,
            "User-supplied Hebrew phrase mapped onto Agrippa II.22 Kamea",
            False,
        )
    gematria_total, stroke_steps = compute_hebrew_reduction(heb_text, n, g_mode)
    for st in stroke_steps:
        r, c = pos_map[st["kamea_cell_number"]]
        st["grid_rc"] = [r, c]
    cell_px = max(58, min(115, 560 // n))
    grid_px, margin_l, margin_t, panel_w = cell_px * n, 54, 92, 430
    extra_el_h = 120 if election_audit else 0
    svg_w, svg_h, stroke_col = margin_l + grid_px + 32 + panel_w, max(680, margin_t + grid_px + 68, margin_t + 200 + len(stroke_steps) * 18 + extra_el_h), PLANET_COLORS[planet]
    pts = [(margin_l + (st["grid_rc"][1] + 0.5) * cell_px, margin_t + (st["grid_rc"][0] + 0.5) * cell_px) for st in stroke_steps]

    sigil_strokes = _build_kamea_sigil_strokes(pts, stroke_steps, float(cell_px), sigil_style=sigil_style)

    els = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" viewBox="0 0 {svg_w} {svg_h}" data-text-mode="{"outlined" if outline_text else "text"}" data-sigil-style="{escape(sigil_style)}">',
        f'  <title>Agrippa Kamea of {planet.upper()} — {escape(translit)}</title>',
        '  <rect width="100%" height="100%" fill="#FAF6EE"/>',
        _emit_kamea_text(f"Kamea of {planet.upper()} ({n}x{n}) - {translit}", margin_l, 38, 23, "#1F1A17", script="serif", bold=True, outline_text=outline_text),
        _emit_kamea_text(f"Hebrew: {heb_text} | Gematria ({g_mode}): {gematria_total} | Magic Const: {magic_const}", margin_l, 64, 12.5, "#6B6155", script="mono", bold=False, outline_text=outline_text),
    ]
    for r in range(n):
        for c in range(n):
            x, y = margin_l + c * cell_px, margin_t + r * cell_px
            els.append(f'  <rect x="{x}" y="{y}" width="{cell_px}" height="{cell_px}" fill="#FFFDF8" stroke="#B6ACA0" stroke-width="1.2"/>')
            els.append(_emit_kamea_text(str(matrix[r][c]), x + 7, y + 18, 12.5, "#8C8275", script="mono", bold=False, outline_text=outline_text))
    els.append(f'  <rect x="{margin_l}" y="{margin_t}" width="{grid_px}" height="{grid_px}" fill="none" stroke="#1F1A17" stroke-width="2.6"/>')

    # Emit sigil strokes in strict DOM order: start marker -> directed segments/arcs/self-loops -> terminal marker
    for st in sigil_strokes:
        role_s = st["stroke_role"]
        sw = 3.2 if role_s in ("start_circle", "ringlet", "terminal_bar") else 4.0
        fill_s = "#FAF6EE" if role_s == "start_circle" else "none"
        els.append(
            f'  <path d="{escape(st["d"])}" fill="{fill_s}" stroke="{stroke_col}" stroke-width="{sw}" '
            f'stroke-linecap="round" stroke-linejoin="round" data-stroke-seq="{st["seq_id"]}" '
            f'data-stroke-role="{escape(role_s)}" data-provenance="{escape(st["ductus_provenance"])}"/>'
        )
        if role_s == "sigil_segment":
            # Small directional arrowhead near midpoint
            sx, sy = st["start_pt"]
            ex, ey = st["end_pt"]
            meta = st.get("_meta")
            if meta and "ctrl" in meta:
                cx_m, cy_m = meta["ctrl"]
                mx = 0.25 * sx + 0.5 * cx_m + 0.25 * ex
                my = 0.25 * sy + 0.5 * cy_m + 0.25 * ey
                tdx, tdy = ex - sx, ey - sy
            else:
                mx, my = (sx + ex) * 0.5, (sy + ey) * 0.5
                tdx, tdy = ex - sx, ey - sy
            tlen = math.hypot(tdx, tdy)
            if tlen > 1e-6:
                ux, uy = tdx / tlen, tdy / tlen
                px_v, py_v = -uy, ux
                sz = 6.0
                tip = f"{mx + ux * sz * 0.5:.2f},{my + uy * sz * 0.5:.2f}"
                lf = f"{mx - ux * sz * 0.5 + px_v * sz * 0.45:.2f},{my - uy * sz * 0.5 + py_v * sz * 0.45:.2f}"
                rt = f"{mx - ux * sz * 0.5 - px_v * sz * 0.45:.2f},{my - uy * sz * 0.5 - py_v * sz * 0.45:.2f}"
                els.append(f'  <polygon points="{tip} {lf} {rt}" fill="{stroke_col}" data-stroke-arrow="{st["seq_id"]}"/>')

    visit_counts: dict[tuple[float, float], int] = {}
    for idx, (px, py) in enumerate(pts):
        v_idx = visit_counts.get((px, py), 0)
        visit_counts[(px, py)] = v_idx + 1
        els.append(_emit_kamea_text(str(idx + 1), px + 12, py - 10 + v_idx * 13, 11.5, stroke_col, script="mono", bold=True, outline_text=outline_text))

    px_col, py = margin_l + grid_px + 28, margin_t + 14
    for idx, st in enumerate(stroke_steps, start=1):
        els.append(_emit_kamea_text(f"{idx:02d}. {st['hebrew_char']} (val={st['raw_gematria']:>3}) -> cell {st['kamea_cell_number']:>2} @ ({st['grid_rc'][0]},{st['grid_rc'][1]})", px_col, py, 11.5, "#3A352F", script="mono", bold=False, outline_text=outline_text))
        py += 17
    if election_audit:
        py += 14
        verdict = election_audit.get("verdict", "UNKNOWN")
        el_score = election_audit.get("election_score", 0)
        v_col = "#1E6B43" if verdict == "COMPLIANT" else "#B83227"
        els.append(_emit_kamea_text(f"ELECTION: {verdict} (score={el_score})", px_col, py, 12, v_col, script="mono", bold=True, outline_text=outline_text))
        py += 17
        ph = election_audit.get("planetary_hour") or {}
        if ph:
            els.append(_emit_kamea_text(f"Day: {str(ph.get('planetary_day_ruler', '')).upper()} | Hour: {str(ph.get('planetary_hour_ruler', '')).upper()} (#{ph.get('hour_number_in_day', '')})", px_col, py, 11, "#3A352F", script="mono", bold=False, outline_text=outline_text))
            py += 16
        hs = election_audit.get("houses") or {}
        if hs.get("available"):
            els.append(_emit_kamea_text(f"WS House: #{hs['target_planet_house']} ({hs['target_planet_house_class']}) | ASC: {str(hs['ascendant_sign']).upper()}", px_col, py, 11, "#3A352F", script="mono", bold=False, outline_text=outline_text))
            py += 16
        lm = election_audit.get("lunar_mansion") or {}
        if lm.get("mansion_index"):
            els.append(_emit_kamea_text(f"Mansion: #{lm['mansion_index']} {lm.get('latin_name', '')}", px_col, py, 11, "#3A352F", script="mono", bold=False, outline_text=outline_text))
            py += 16
    els.append("</svg>")
    out_dir.mkdir(parents=True, exist_ok=True)
    if is_canonical_name:
        safe_nm = re.sub(r"[^a-zA-Z0-9_]+", "_", translit.lower()).strip("_") or "canonical"
    else:
        custom_sig = f"{heb_text}|{g_mode}"
        safe_nm = f"custom_hebrew_{g_mode}_{hashlib.sha256(custom_sig.encode('utf-8')).hexdigest()[:8]}"
    if election_audit:
        loc = election_audit.get("location", {})
        el_src = f"{election_audit.get('evaluated_utc', '')}|{loc.get('latitude', '')}|{loc.get('longitude', '')}"
        safe_nm = f"{safe_nm}_el_{hashlib.sha256(el_src.encode('utf-8')).hexdigest()[:8]}"
    style_suffix = "" if sigil_style == "hermetic_kamea_path" else f"_{sigil_style}"
    stem = f"agrippa_{planet}_{safe_nm}{style_suffix}{filename_suffix}"
    svg_text = "\n".join(els)
    svg_path, audit_path = out_dir / f"{stem}.svg", out_dir / f"{stem}.audit.json"
    svg_path.write_text(svg_text, encoding="utf-8", newline="\n")
    font_manifest_sha = None
    if outline_text:
        from svg_text_outliner import get_font_manifest_sha256

        font_manifest_sha = get_font_manifest_sha256()
    audit: dict[str, Any] = {
        "entity_id": entity_id,
        "tradition_id": "agrippa_1533",
        "planet": planet,
        "role": role,
        "transliteration": translit,
        "hebrew_consonants": heb_text,
        "is_canonical_name": is_canonical_name,
        "gematria_mode": g_mode,
        "gematria_total": gematria_total,
        "magic_constant": magic_const,
        "sigil_style": sigil_style,
        "witness_id": n_wid,
        "locator": n_loc,
        "text_mode": "outlined" if outline_text else "text",
        "font_manifest_sha256": font_manifest_sha,
        "text_element_count": svg_text.count("<text") + svg_text.count("<textPath"),
        "stroke_provenance": stroke_steps,
        "correspondences": json.loads(corr_json),
        "election_audit": election_audit,
        "svg_path": str(svg_path),
    }
    res: dict[str, Any] = {"svg_path": str(svg_path), "audit_path": str(audit_path), "audit": audit}
    if emit_stroke_ir:
        prog = compile_agrippa_stroke_program(
            sqlite_path,
            planet,
            name_query,
            allow_custom_hebrew=allow_custom_hebrew,
            gematria_mode=gematria_mode,
            sigil_style=sigil_style,
        )
        ir_path = out_dir / f"{stem}.strokes.json"
        ir_path.write_text(json.dumps(prog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        audit["strokes_ir_path"] = str(ir_path)
        res["strokes_ir_path"] = str(ir_path)
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    return res
