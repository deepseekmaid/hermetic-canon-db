"""从只读 dist/canon.sqlite 读取阿格里帕七大幻方，按希伯来 Gematria + Aiq Beker 渲染确定性 SVG（v3.8.2 / 0.10.2，支持 outline_text）。"""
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

HEBREW_ONLY_RE = re.compile(r"^[\u05D0-\u05EA\s]+$")
HEBREW_STANDARD = {"א": 1, "ב": 2, "ג": 3, "ד": 4, "ה": 5, "ו": 6, "ז": 7, "ח": 8, "ט": 9, "י": 10, "כ": 20, "ל": 30, "מ": 40, "נ": 50, "ס": 60, "ע": 70, "פ": 80, "צ": 90, "ק": 100, "ר": 200, "ש": 300, "ת": 400, "ך": 20, "ם": 40, "ן": 50, "ף": 80, "ץ": 90}
HEBREW_GADOL = {**HEBREW_STANDARD, "ך": 500, "ם": 600, "ן": 700, "ף": 800, "ץ": 900}
PLANET_COLORS = {"saturn": "#1E1E22", "jupiter": "#1F4E8C", "mars": "#9E2A2B", "sun": "#B07D18", "venus": "#1E6B43", "mercury": "#5B3A70", "moon": "#3B4F6B"}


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


def render_agrippa_kamea(
    sqlite_path: Path,
    planet: str,
    name_query: str,
    out_dir: Path,
    allow_custom_hebrew=False,
    gematria_mode="standard",
    election_audit=None,
    outline_text: bool = False,
    filename_suffix: str = "",
) -> dict[str, Any]:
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
    els = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" viewBox="0 0 {svg_w} {svg_h}" data-text-mode="{"outlined" if outline_text else "text"}">',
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
    els.append(f'  <polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" fill="none" stroke="{stroke_col}" stroke-width="4.2" stroke-linecap="round" stroke-linejoin="round"/>')
    els.append(f'  <circle cx="{pts[0][0]:.1f}" cy="{pts[0][1]:.1f}" r="10.5" fill="#FAF6EE" stroke="{stroke_col}" stroke-width="3.2"/>')
    visit_counts = {}
    for idx, (px, py) in enumerate(pts):
        if idx > 0 and pts[idx] == pts[idx - 1]:
            els.append(f'  <circle cx="{px:.1f}" cy="{py:.1f}" r="16" fill="none" stroke="{stroke_col}" stroke-width="2.6"/>')
        v_idx = visit_counts.get((px, py), 0)
        visit_counts[(px, py)] = v_idx + 1
        els.append(_emit_kamea_text(str(idx + 1), px + 12, py - 10 + v_idx * 13, 11.5, stroke_col, script="mono", bold=True, outline_text=outline_text))
    if len(pts) >= 2:
        prev_pt = next((p for p in reversed(pts[:-1]) if p != pts[-1]), (pts[-1][0] - 1, pts[-1][1]))
        ang = math.atan2(pts[-1][1] - prev_pt[1], pts[-1][0] - prev_pt[0]) + math.pi / 2.0
        els.append(f'  <line x1="{pts[-1][0] - 12.0 * math.cos(ang):.1f}" y1="{pts[-1][1] - 12.0 * math.sin(ang):.1f}" x2="{pts[-1][0] + 12.0 * math.cos(ang):.1f}" y2="{pts[-1][1] + 12.0 * math.sin(ang):.1f}" stroke="{stroke_col}" stroke-width="3.4" stroke-linecap="round"/>')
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
    svg_text = "\n".join(els)
    svg_path, audit_path = out_dir / f"agrippa_{planet}_{safe_nm}{filename_suffix}.svg", out_dir / f"agrippa_{planet}_{safe_nm}{filename_suffix}.audit.json"
    svg_path.write_text(svg_text, encoding="utf-8", newline="\n")
    font_manifest_sha = None
    if outline_text:
        from svg_text_outliner import get_font_manifest_sha256

        font_manifest_sha = get_font_manifest_sha256()
    audit = {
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
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    return {"svg_path": str(svg_path), "audit_path": str(audit_path), "audit": audit}
