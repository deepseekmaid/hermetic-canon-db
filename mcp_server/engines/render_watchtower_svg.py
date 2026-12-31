"""将 canon.sqlite 中的以诺瞭望塔渲染为带坐标连线的确定性 SVG。"""
import argparse, json, math
from pathlib import Path
from xml.sax.saxutils import escape
from mcp_server.engines.extract_watchtower_hierarchy import (
    DEFAULT_SQLITE,
    ROOT,
    SUBQUADRANT_SPECS,
    extract_hierarchy_from_grid,
    fetch_watchtower_provenance,
    load_watchtower_from_sqlite,
)

OUT_DIR = ROOT / "dist" / "svg"
CELL_SIZE, MARGIN_LEFT, MARGIN_TOP, PANEL_WIDTH, MARGIN_BOTTOM = 58, 56, 88, 390, 68
PALETTE = {
    "bg": "#FAF7F0",
    "grid_border": "#8B8175",
    "great_cross_fill": "#EFE4CE",
    "calvary_fill": "#F3EFE6",
    "kerubic_fill": "#E8EFF4",
    "patch_mark": "#C0392B",
    "text_main": "#1F1D1A",
    "text_muted": "#6B645B",
    "king_stroke": "#B83227",
    "senior_colors": ["#1E5B88", "#2B7A5B", "#7A4B94", "#B06A1B", "#2C6E8A", "#6D4C41"],
    "calvary_v_stroke": "#1B4F72",
    "calvary_h_stroke": "#7D3C98",
    "kerubic_stroke": "#117A65",
    "servient_stroke": "#A04000",
}
SENIOR_OFFSETS = {
    "linea_spiritus_left": (0.0, -9.0),
    "linea_spiritus_right": (0.0, 9.0),
    "linea_patris_up": (-8.0, 0.0),
    "linea_patris_down": (8.0, 0.0),
    "linea_filii_up": (-8.0, 0.0),
    "linea_filii_down": (8.0, 0.0),
}


def cell_center(row: int, col: int, dx: float = 0.0, dy: float = 0.0):
    return MARGIN_LEFT + (col + 0.5) * CELL_SIZE + dx, MARGIN_TOP + (row + 0.5) * CELL_SIZE + dy


def draw_sigil_polyline(coords, color, stroke_width=3.2, offset=(0.0, 0.0), dashed=False, label_steps=False, marker_id=None):
    if not coords:
        return []
    pts = [cell_center(r, c, offset[0], offset[1]) for r, c in coords]
    dash_attr = ' stroke-dasharray="6,4"' if dashed else ""
    marker_attr = f' marker-mid="url(#{marker_id})"' if marker_id else ""
    els = [
        f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" fill="none" stroke="{color}" stroke-width="{stroke_width}" stroke-linecap="round" stroke-linejoin="round" opacity="0.88"{dash_attr}{marker_attr}/>',
        f'<circle cx="{pts[0][0]:.1f}" cy="{pts[0][1]:.1f}" r="6.5" fill="#FAF7F0" stroke="{color}" stroke-width="2.6"/>',
    ]
    if len(pts) >= 2:
        x2, y2, x1, y1 = pts[-1][0], pts[-1][1], pts[-2][0], pts[-2][1]
        ang = math.atan2(y2 - y1, x2 - x1) + math.pi / 2.0
        els.append(
            f'<line x1="{x2 - 8.0 * math.cos(ang):.1f}" y1="{y2 - 8.0 * math.sin(ang):.1f}" x2="{x2 + 8.0 * math.cos(ang):.1f}" y2="{y2 + 8.0 * math.sin(ang):.1f}" stroke="{color}" stroke-width="2.8" stroke-linecap="round"/>'
        )
    if label_steps:
        for idx, (px, py) in enumerate(pts, start=1):
            els.append(f'<text x="{px + 10:.1f}" y="{py - 9:.1f}" font-family="monospace" font-size="11" font-weight="bold" fill="{color}">{idx}</text>')
    return els


def build_watchtower_svg(grid, hierarchy, patched_coords, trace_mode="king_and_seniors") -> str:
    grid_w, grid_h = 12 * CELL_SIZE, 13 * CELL_SIZE
    svg_w, svg_h = MARGIN_LEFT + grid_w + 28 + PANEL_WIDTH, MARGIN_TOP + grid_h + MARGIN_BOTTOM
    els = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" viewBox="0 0 {svg_w} {svg_h}">',
        f'  <title>Enochian Watchtower ({hierarchy["tower"].upper()} / {hierarchy["recension_id"]})</title>',
        f'  <defs><marker id="arrowKing" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M 0 1 L 10 5 L 0 9 z" fill="{PALETTE["king_stroke"]}"/></marker></defs>',
        f'  <rect width="100%" height="100%" fill="{PALETTE["bg"]}"/>',
    ]
    badge = "VERIFIED CANON" if hierarchy["data_status"] == "verified_canon" else "SYNTHETIC SMOKE FIXTURE"
    bcol = "#1E6B43" if hierarchy["data_status"] == "verified_canon" else "#C0392B"
    holy_str = " · ".join(x["name"] for x in hierarchy["three_holy_names"])
    els.append(
        f'  <text x="{MARGIN_LEFT}" y="34" font-family="Georgia, serif" font-size="22" font-weight="bold" fill="{PALETTE["text_main"]}">Watchtower of {hierarchy["tower"].upper()} — {hierarchy["recension_id"]}</text>'
    )
    els.append(
        f'  <text x="{MARGIN_LEFT}" y="58" font-family="monospace" font-size="13" fill="{PALETTE["text_muted"]}">Three Holy Names: {escape(holy_str)}  |  Union Row: {escape(hierarchy["tablet_of_union_row"])}  |  Trace: {escape(trace_mode)}</text>'
    )
    els.append(f'  <text x="{svg_w - 24}" y="34" text-anchor="end" font-family="monospace" font-size="12" font-weight="bold" fill="{bcol}">[{badge}]</text>')
    calvary_cells, kerubic_cells = set(), set()
    for spec in SUBQUADRANT_SPECS.values():
        r0, c0 = spec["r0"], spec["c0"]
        for dr in range(6):
            calvary_cells.add((r0 + dr, c0 + 2))
        for dc in range(5):
            calvary_cells.add((r0 + 1, c0 + dc))
        for dc in (0, 1, 3, 4):
            kerubic_cells.add((r0, c0 + dc))
    for c in range(12):
        els.append(f'  <text x="{cell_center(0, c)[0]:.1f}" y="{MARGIN_TOP - 10}" text-anchor="middle" font-family="monospace" font-size="11" fill="{PALETTE["text_muted"]}">C{c}</text>')
    for r in range(13):
        els.append(f'  <text x="{MARGIN_LEFT - 12}" y="{cell_center(r, 0)[1] + 4:.1f}" text-anchor="end" font-family="monospace" font-size="11" fill="{PALETTE["text_muted"]}">R{r}</text>')
    for r in range(13):
        for c in range(12):
            x, y = MARGIN_LEFT + c * CELL_SIZE, MARGIN_TOP + r * CELL_SIZE
            fill = (
                PALETTE["great_cross_fill"]
                if (r == 6 or c in (5, 6))
                else (PALETTE["calvary_fill"] if (r, c) in calvary_cells else (PALETTE["kerubic_fill"] if (r, c) in kerubic_cells else "#FFFFFF"))
            )
            els.append(f'  <rect x="{x}" y="{y}" width="{CELL_SIZE}" height="{CELL_SIZE}" fill="{fill}" stroke="{PALETTE["grid_border"]}" stroke-width="1"/>')
            if (r, c) in patched_coords:
                els.append(f'  <polygon points="{x + CELL_SIZE - 13},{y} {x + CELL_SIZE},{y} {x + CELL_SIZE},{y + 13}" fill="{PALETTE["patch_mark"]}"/>')
            els.append(
                f'  <text x="{x + CELL_SIZE / 2:.1f}" y="{y + CELL_SIZE / 2 + 7:.1f}" text-anchor="middle" font-family="Georgia, serif" font-size="22" font-weight="bold" fill="{PALETTE["text_main"]}">{escape(grid[r][c])}</text>'
            )
    els.append(f'  <rect x="{MARGIN_LEFT}" y="{MARGIN_TOP}" width="{grid_w}" height="{grid_h}" fill="none" stroke="{PALETTE["text_main"]}" stroke-width="2.5"/>')
    trace_els = []
    if trace_mode in ("king", "king_and_seniors", "all"):
        trace_els.extend(draw_sigil_polyline([tuple(pt) for pt in hierarchy["king"]["coords"]], PALETTE["king_stroke"], 3.8, label_steps=True, marker_id="arrowKing"))
    if trace_mode in ("seniors", "king_and_seniors", "all"):
        for idx, senior in enumerate(hierarchy["seniors"]):
            trace_els.extend(draw_sigil_polyline([tuple(pt) for pt in senior["coords"]], PALETTE["senior_colors"][idx % 6], 2.6, SENIOR_OFFSETS[senior["role"]], dashed=True))
    if trace_mode.startswith("subquadrant:") or trace_mode == "all":
        for q_id in ([trace_mode.split(":", 1)[1].upper()] if trace_mode.startswith("subquadrant:") else ["TL", "TR", "BL", "BR"]):
            q = hierarchy["subquadrants"][q_id]
            trace_els.extend(draw_sigil_polyline([tuple(pt) for pt in q["calvary_cross"]["calling_name_6"]["coords"]], PALETTE["calvary_v_stroke"], 2.8, (-5.0, 0.0)))
            trace_els.extend(draw_sigil_polyline([tuple(pt) for pt in q["calvary_cross"]["commanding_name_5"]["coords"]], PALETTE["calvary_h_stroke"], 2.8, (0.0, 5.0)))
            trace_els.extend(draw_sigil_polyline([tuple(pt) for pt in q["kerubic_angels"][0]["coords"]], PALETTE["kerubic_stroke"], 2.6, (0.0, -7.0)))
    els.extend(f"  {line}" for line in trace_els)
    px, py = MARGIN_LEFT + grid_w + 26, MARGIN_TOP + 12

    def add_line(txt, size=11.5, bold=False, color=PALETTE["text_main"], dy=17):
        nonlocal py
        w = ' font-weight="bold"' if bold else ""
        els.append(f'  <text x="{px}" y="{py}" font-family="monospace" font-size="{size}"{w} fill="{color}">{escape(txt)}</text>')
        py += dy

    add_line("1. GREAT KING (8-CELL CW SPIRAL)", 12.5, True, PALETTE["king_stroke"], 19)
    add_line(f"Name: {hierarchy['king']['name']}", 11, False, PALETTE["text_main"], 18)
    add_line("2. SIX SENIORS", 12.5, True, PALETTE["text_main"], 19)
    for idx, s in enumerate(hierarchy["seniors"]):
        add_line(f"■ {s['name']:<8} {s['role']}", 11, False, PALETTE["senior_colors"][idx % 6], 16)
    py += 8
    add_line("3. SUBQUADRANTS (CALVARY / KERUB / SERVIENT)", 12.0, True, PALETTE["calvary_v_stroke"], 19)
    for q_id in ("TL", "TR", "BL", "BR"):
        q = hierarchy["subquadrants"][q_id]
        c6 = q["calvary_cross"]["calling_name_6"]["name"]
        c5 = q["calvary_cross"]["commanding_name_5"]["name"]
        k0 = q["kerubic_angels"][0]["prefixed_name"] or q["kerubic_angels"][0]["name"]
        sv = "/".join(x["name"] for x in q["servient_angels"])
        gd_sub = q.get("post_1888_gd_sub_element")
        q_badge = f"{q_id}|GD:{gd_sub.upper()}" if gd_sub else f"{q_id}|U:{q['tablet_of_union_servient_prefix']}"
        add_line(f"[{q_badge}] Calv: {c6} / {c5}", 10.5, True, PALETTE["text_main"], 15)
        add_line(f"  Kerub: {k0} | Serv: {sv}", 10.0, False, PALETTE["text_muted"], 16)
    els.append("</svg>")
    return "\n".join(els)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--tower", choices=["air", "water", "earth", "fire"], default="air")
    parser.add_argument("--recension", choices=["1584_original", "1587_raphael_recensed"], default="1584_original")
    parser.add_argument("--trace", default="king_and_seniors")
    parser.add_argument("--canonical-21", action="store_true")
    parser.add_argument("--include-post-1888-synthesis", action="store_true")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    args = parser.parse_args()
    grid, u_row, patched, status = load_watchtower_from_sqlite(args.sqlite, args.tower, args.recension, args.canonical_21)
    hierarchy = extract_hierarchy_from_grid(
        grid,
        u_row,
        args.tower,
        args.recension,
        patched,
        status,
        fetch_watchtower_provenance(args.sqlite, args.tower, args.recension),
        include_post_1888_synthesis=args.include_post_1888_synthesis,
    )
    args.out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"watchtower_{args.tower}_{args.recension}_{args.trace.replace(':', '_')}"
    (args.out_dir / f"{stem}.svg").write_text(build_watchtower_svg(grid, hierarchy, patched, args.trace), encoding="utf-8", newline="\n")
    (args.out_dir / f"{stem}.hierarchy.json").write_text(json.dumps(hierarchy, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
