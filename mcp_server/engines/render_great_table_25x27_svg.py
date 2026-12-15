"""从只读 dist/canon.sqlite 组装 25x27 总大表并绘制总督符印折线 SVG 与完整溯源审计包（v3.8.2 / 0.10.2）。"""
import argparse, json, math, sqlite3
from pathlib import Path
from xml.sax.saxutils import escape
from mcp_server.engines.solve_and_audit_governors import BLACK_CROSS_20_COORDS, QUADRANT_OFFSETS, SQLITE_PATH, load_great_table_state

ROOT = Path(__file__).resolve().parent.parent.parent
OUT_DIR = ROOT / "dist" / "svg"
CELL_PX, MARGIN_LEFT, MARGIN_TOP, PANEL_WIDTH, MARGIN_BOTTOM = 34, 52, 84, 440, 60
COLORS = {"bg": "#FAF7F0", "grid_line": "#A89F91", "black_cross_bg": "#23201D", "black_cross_text": "#F5DF9B", "great_cross_bg": "#EFE4CE", "air_tint": "#FFFDF4", "water_tint": "#F4F9FC", "earth_tint": "#F7F5F0", "fire_tint": "#FDF5F3", "text_main": "#1F1D1A", "text_muted": "#6B645B", "patch_mark": "#C0392B", "uncovered_ring": "#D4AC0D", "sigil_palette": ["#B83227", "#1B5E8A", "#1E7A56", "#7D3C98", "#B9770E", "#2E4053", "#A04000", "#117A65"]}
QUADRANT_POS_LABEL = {(0, 0): "TL", (0, 13): "TR", (14, 0): "BL", (14, 13): "BR"}


def cell_xy(r: int, c: int):
    return MARGIN_LEFT + (c + 0.5) * CELL_PX, MARGIN_TOP + (r + 0.5) * CELL_PX


def assemble_25x27_matrix(towers, union_20: str, recension_id: str):
    grid, domain = [[""] * 25 for _ in range(27)], [["black_cross"] * 25 for _ in range(27)]
    for elem, (r_off, c_off) in QUADRANT_OFFSETS[recension_id].items():
        for r in range(13):
            for c in range(12):
                grid[r + r_off][c + c_off], domain[r + r_off][c + c_off] = towers[elem][r][c], elem
    for (r, c), ch in zip(BLACK_CROSS_20_COORDS, union_20):
        grid[r][c] = ch
    grid[13][12] = "✦"
    return grid, domain


def draw_governor_polyline(global_coords, color: str, show_steps: bool = True):
    if not global_coords:
        return []
    pts = [cell_xy(r, c) for r, c in global_coords]
    els = [
        f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" fill="none" stroke="{color}" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round" opacity="0.9"/>',
        f'<circle cx="{pts[0][0]:.1f}" cy="{pts[0][1]:.1f}" r="6.2" fill="#FFFFFF" stroke="{color}" stroke-width="2.6"/>',
    ]
    for idx, (px, py) in enumerate(pts):
        if 0 < idx < len(pts) - 1:
            els.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.2" fill="{color}"/>')
        if show_steps:
            els.append(f'<text x="{px + 7.5:.1f}" y="{py - 6.5:.1f}" font-family="monospace" font-size="9.5" font-weight="bold" fill="{color}">{idx + 1}</text>')
    if len(pts) >= 2:
        x2, y2, x1, y1 = pts[-1][0], pts[-1][1], pts[-2][0], pts[-2][1]
        ang = math.atan2(y2 - y1, x2 - x1) + math.pi / 2.0
        els.append(f'<line x1="{x2 - 7.5 * math.cos(ang):.1f}" y1="{y2 - 7.5 * math.sin(ang):.1f}" x2="{x2 + 7.5 * math.cos(ang):.1f}" y2="{y2 + 7.5 * math.sin(ang):.1f}" stroke="{color}" stroke-width="2.8" stroke-linecap="round"/>')
    return els


def _format_quadrant_layout(recension_id: str) -> str:
    by_pos = {QUADRANT_POS_LABEL[off]: elem.upper() for elem, off in QUADRANT_OFFSETS[recension_id].items()}
    return " | ".join(f"{pos}={by_pos[pos]}" for pos in ("TL", "TR", "BL", "BR") if pos in by_pos)


def render_25x27_svg(grid, domain, recension_id, title_sub, governor_traces, patched_global, data_status, highlight_uncovered=False) -> str:
    gw, gh = 25 * CELL_PX, 27 * CELL_PX
    svg_w, svg_h = MARGIN_LEFT + gw + 26 + PANEL_WIDTH, MARGIN_TOP + gh + MARGIN_BOTTOM
    badge = "VERIFIED CANON" if data_status == "verified_canon" else "SMOKE / DEMO FIXTURE"
    bcol = "#1E6B43" if data_status == "verified_canon" else "#C0392B"
    layout_str = _format_quadrant_layout(recension_id)
    els = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" viewBox="0 0 {svg_w} {svg_h}">',
        f'  <title>Enochian 25x27 Great Table — {escape(title_sub)}</title>',
        f'  <rect width="100%" height="100%" fill="{COLORS["bg"]}"/>',
        f'  <text x="{MARGIN_LEFT}" y="34" font-family="Georgia, serif" font-size="22" font-weight="bold" fill="{COLORS["text_main"]}">Enochian Great Table (25×27) — {escape(title_sub)}</text>',
        f'  <text x="{MARGIN_LEFT}" y="58" font-family="monospace" font-size="12.5" fill="{COLORS["text_muted"]}">Recension: {escape(recension_id)}  |  Active Governor Sigils: {len(governor_traces)}</text>',
        f'  <text x="{svg_w - 22}" y="34" text-anchor="end" font-family="monospace" font-size="12" font-weight="bold" fill="{bcol}">[{badge}]</text>',
    ]
    covered_global = {tuple(pt) for g in governor_traces for pt in g["global_coords"]}
    for r in range(27):
        for c in range(25):
            x, y, dom = MARGIN_LEFT + c * CELL_PX, MARGIN_TOP + r * CELL_PX, domain[r][c]
            if dom == "black_cross":
                fill, txt_col = COLORS["black_cross_bg"], COLORS["black_cross_text"]
            else:
                r_off, c_off = QUADRANT_OFFSETS[recension_id][dom]
                fill, txt_col = (COLORS["great_cross_bg"] if ((r - r_off) == 6 or (c - c_off) in (5, 6)) else COLORS[f"{dom}_tint"]), COLORS["text_main"]
            els.append(f'  <rect x="{x}" y="{y}" width="{CELL_PX}" height="{CELL_PX}" fill="{fill}" stroke="{COLORS["grid_line"]}" stroke-width="0.8"/>')
            if (r, c) in patched_global:
                els.append(f'  <polygon points="{x + CELL_PX - 8},{y} {x + CELL_PX},{y} {x + CELL_PX},{y + 8}" fill="{COLORS["patch_mark"]}"/>')
            if highlight_uncovered and dom != "black_cross" and (r, c) not in covered_global:
                els.append(f'  <rect x="{x + 2}" y="{y + 2}" width="{CELL_PX - 4}" height="{CELL_PX - 4}" fill="none" stroke="{COLORS["uncovered_ring"]}" stroke-width="2.2"/>')
            if grid[r][c]:
                els.append(f'  <text x="{x + CELL_PX / 2:.1f}" y="{y + CELL_PX / 2 + 5:.1f}" text-anchor="middle" font-family="Georgia, serif" font-size="14.5" font-weight="bold" fill="{txt_col}">{escape(grid[r][c])}</text>')
    show_steps = len(governor_traces) <= 6
    for idx, g in enumerate(governor_traces):
        col = COLORS["sigil_palette"][idx % len(COLORS["sigil_palette"])]
        for line in draw_governor_polyline([tuple(p) for p in g["global_coords"]], col, show_steps=show_steps):
            els.append(f"  {line}")
    px, py = MARGIN_LEFT + gw + 22, MARGIN_TOP + 12
    els.append(f'  <text x="{px}" y="{py}" font-family="monospace" font-size="13" font-weight="bold" fill="{COLORS["text_main"]}">GOVERNOR SIGIL PROVENANCE AUDIT</text>')
    py += 18
    els.append(f'  <text x="{px}" y="{py}" font-family="monospace" font-size="10.5" fill="{COLORS["text_muted"]}">Quadrants ({escape(recension_id)}): {escape(layout_str)}</text>')
    py += 20
    for idx, g in enumerate(governor_traces[:26]):
        col = COLORS["sigil_palette"][idx % len(COLORS["sigil_palette"])]
        var_suffix = f" ({g['table_spelling_variant']})" if g.get("table_spelling_variant") else ""
        prov_tag = g.get("coords_provenance") or "black_cross"
        els.append(f'  <text x="{px}" y="{py}" font-family="monospace" font-size="11" font-weight="bold" fill="{col}">■ #{g["governor_number"]:02d} {escape(g["name"])}{escape(var_suffix)} [{escape(g["aethyr_name"])}] · {escape(prov_tag)}</text>')
        py += 16
    if len(governor_traces) > 26:
        extra = len(governor_traces) - 26
        py += 4
        els.append(f'  <text x="{px}" y="{py}" font-family="monospace" font-size="11" font-style="italic" fill="{COLORS["text_muted"]}">... (+{extra} more governors; see .audit.json)</text>')
    els.append("</svg>")
    return "\n".join(els)


def fetch_governor_traces_from_sqlite(sqlite_path: Path, recension_id: str, aethyr=None, governor=None):
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        sql = (
            "SELECT g.governor_number, g.name, g.table_spelling_variant, g.coords_provenance, a.name, "
            "g.home_domain, g.earth_region, g.ministers, p.solve_status, p.match_tier, "
            "p.global_coords_json, p.local_coords_json, p.mismatches_json, g.witness_id "
            "FROM enochian_governors g "
            "JOIN enochian_aethyrs a ON g.aethyr_number = a.aethyr_number "
            "JOIN enochian_governor_paths p ON g.governor_number = p.governor_number "
            "WHERE p.recension_id = ? AND p.match_tier != 'unmatched'"
        )
        params = [recension_id]
        if aethyr:
            sql += " AND UPPER(a.name) = ?"
            params.append(aethyr.strip().upper())
        if governor:
            gov_up = governor.strip().upper()
            sql += " AND (UPPER(g.name) = ? OR UPPER(COALESCE(g.table_spelling_variant, '')) = ?)"
            params.extend([gov_up, gov_up])
        sql += " ORDER BY g.governor_number ASC"
        traces = [
            {
                "governor_number": r[0],
                "name": r[1],
                "manuscript_name": r[1],
                "table_spelling_variant": r[2],
                "coords_provenance": r[3],
                "aethyr_name": r[4],
                "home_domain": r[5],
                "earth_region": r[6],
                "ministers": r[7],
                "solve_status": r[8],
                "match_tier": r[9],
                "global_coords": json.loads(r[10]),
                "local_coords": json.loads(r[11]),
                "mismatches": json.loads(r[12]),
                "witness_id": r[13],
            }
            for r in conn.execute(sql, params).fetchall()
        ]
        patched_global = (
            {(r + QUADRANT_OFFSETS[recension_id][t][0], c + QUADRANT_OFFSETS[recension_id][t][1]) for t, r, c in conn.execute("SELECT tower, row_idx, col_idx FROM enochian_recension_patches").fetchall()}
            if recension_id == "1587_raphael_recensed"
            else set()
        )
        return traces, patched_global
    finally:
        conn.close()


def build_great_table_audit(sqlite_path: Path, recension_id: str, data_status: str, traces: list[dict], patched_global: set, aethyr=None, governor=None) -> dict:
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        meta = dict(conn.execute("SELECT meta_key, meta_value FROM build_metadata").fetchall())
        union_wids = [r[0] for r in conn.execute("SELECT DISTINCT witness_id FROM enochian_tablet_of_union").fetchall()]
        patch_wids = [r[0] for r in conn.execute("SELECT DISTINCT witness_id FROM enochian_recension_patches").fetchall()] if recension_id == "1587_raphael_recensed" else []
    finally:
        conn.close()
    base_wid = meta.get("enochian_1584_witness_id", "bl_sloane_ms_3191_dee")
    primary_wid = meta.get("enochian_1587_witness_id", "eebo_casaubon_1659_a37357") if recension_id == "1587_raphael_recensed" else base_wid
    locator = meta.get("enochian_1587_locator", "Tabula Recensa (1587)") if recension_id == "1587_raphael_recensed" else meta.get("enochian_1584_locator", "Liber Scientiae (1584)")
    return {
        "entity_id": "enochian:great_table:25x27",
        "tradition_id": "dee_enochian_1580s",
        "recension_id": recension_id,
        "quadrant_layout": _format_quadrant_layout(recension_id),
        "data_status": data_status,
        "witness_id": primary_wid,
        "locator": locator,
        "witness_ids": list(dict.fromkeys([primary_wid, base_wid, *union_wids, *patch_wids, *(t["witness_id"] for t in traces if t.get("witness_id"))])),
        "filter": {"aethyr": aethyr.strip().upper() if aethyr else None, "governor": governor.strip().upper() if governor else None},
        "patched_global_cells": sorted([list(pt) for pt in patched_global]),
        "matched_count": len(traces),
        "governor_traces": traces,
    }


def main():
    parser = argparse.ArgumentParser(description="渲染 25×27 以诺总大表与总督路径 SVG 及审计 JSON")
    parser.add_argument("--sqlite", type=Path, default=SQLITE_PATH)
    parser.add_argument("--recension", choices=["1584_original", "1587_raphael_recensed"], default="1587_raphael_recensed")
    parser.add_argument("--aethyr", type=str, default=None)
    parser.add_argument("--governor", type=str, default=None)
    parser.add_argument("--all-tiling", action="store_true")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    args = parser.parse_args()

    towers, union_str, gt_status = load_great_table_state(args.sqlite, args.recension)
    grid25, dom25 = assemble_25x27_matrix(towers, union_str, args.recension)
    traces, patched_g = fetch_governor_traces_from_sqlite(args.sqlite, args.recension, args.aethyr, args.governor)
    label = args.governor or args.aethyr or ("all_tiling" if args.all_tiling else "all_solved")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"great_table_25x27_{args.recension}_{label.strip().lower()}"
    svg_p, aud_p = args.out_dir / f"{stem}.svg", args.out_dir / f"{stem}.audit.json"
    svg_p.write_text(render_25x27_svg(grid25, dom25, args.recension, f"Filter: {label.strip().upper()}", traces, patched_g, gt_status, args.all_tiling), encoding="utf-8", newline="\n")
    audit = build_great_table_audit(args.sqlite, args.recension, gt_status, traces, patched_g, args.aethyr, args.governor)
    aud_p.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    print(f"[OK] {svg_p} ({svg_p.stat().st_size:,} B, matched={len(traces)}) + {aud_p.name}")


if __name__ == "__main__":
    main()
