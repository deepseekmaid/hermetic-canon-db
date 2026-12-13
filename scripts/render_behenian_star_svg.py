"""确定性贝赫尼恒星符印（15 Behenian Fixed Stars Characteres）矢量渲染器（v3.8.2 / 0.10.2）。"""
import argparse
import hashlib
import json
import sqlite3
import sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_SQLITE = ROOT / "dist" / "canon.sqlite"
DEFAULT_OUT_DIR = ROOT / "dist" / "svg_behenian"

PLANET_ACCENTS = {
    "saturn": "#2c2a35",
    "jupiter": "#1d3b66",
    "mars": "#8b2318",
    "sun": "#9a6c11",
    "venus": "#1e5b3a",
    "mercury": "#5a3269",
    "moon": "#354c66",
}


def _render_primitive(prim: dict, accent: str) -> str:
    ptype = prim["type"]
    sw = prim.get("stroke_width", 0.045)
    fill = prim.get("fill", "none")
    if ptype == "line":
        return (
            f'<line x1="{prim["x1"]}" y1="{prim["y1"]}" x2="{prim["x2"]}" y2="{prim["y2"]}" '
            f'stroke="{accent}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round" />'
        )
    if ptype == "circle":
        return (
            f'<circle cx="{prim["cx"]}" cy="{prim["cy"]}" r="{prim["r"]}" '
            f'fill="{fill}" stroke="{accent}" stroke-width="{sw}" />'
        )
    if ptype == "path":
        return (
            f'<path d="{escape(prim["d"])}" fill="{fill}" stroke="{accent}" '
            f'stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round" />'
        )
    if ptype == "polygon":
        pts = " ".join(f"{x},{y}" for x, y in prim["points"])
        return (
            f'<polygon points="{pts}" fill="{fill}" stroke="{accent}" '
            f'stroke-width="{sw}" stroke-linejoin="round" />'
        )
    raise ValueError(f"Unsupported primitive type: {ptype}")


def render_behenian_star(
    sqlite_path: Path,
    entity_id: str,
    out_dir: Path = DEFAULT_OUT_DIR,
    outline_text: bool = True,
    filename_suffix: str = "",
) -> dict:
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM behenian_fixed_stars WHERE entity_id = ?", (entity_id,)).fetchone()
    conn.close()
    if not row:
        raise ValueError(f"Unknown Behenian star entity_id: {entity_id}")

    out_dir.mkdir(parents=True, exist_ok=True)
    slug = entity_id.replace(":", "_")
    svg_path = out_dir / f"{slug}{filename_suffix}.svg"
    audit_path = out_dir / f"{slug}{filename_suffix}.audit.json"

    planets = json.loads(row["planetary_nature_json"])
    primitives = json.loads(row["character_primitives_json"])
    accent = PLANET_ACCENTS.get(planets[0], "#1b140d")
    ink = "#1b140d"
    bg = "#f8f4e8"

    cx, cy = 400.0, 400.0
    r_outer = 356.0
    r_band_mid = 324.0
    r_inner = 290.0
    r_sigil_scale = 178.0

    ring_top = f"{row['traditional_name'].upper()} · {row['bayer_designation'].upper()} · HIP {row['hipparcos_id']}"
    ring_bottom = f"{' / '.join(p.upper() for p in planets)} · {row['gemstone'].upper()} · {row['herb'].upper()}"
    footer_line = f"{row['entity_id']} | {row['witness_id']} | {row['woodcut_source']}"

    parts: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 800" width="800" height="800" '
        f'data-entity-id="{escape(row["entity_id"])}" data-tradition="picatrix_latin_ms" '
        f'data-witness-id="{escape(row["witness_id"])}" data-outlined="{str(bool(outline_text)).lower()}">',
        f'  <rect x="0" y="0" width="800" height="800" fill="{bg}" data-role="canvas_background" />',
        f'  <g data-role="behenian_outer_ring" data-label-note="Concentric talismanic medallion for {escape(row["traditional_name"])}">',
        f'    <circle cx="{cx}" cy="{cy}" r="{r_outer}" fill="none" stroke="{ink}" stroke-width="4.0" />',
        f'    <circle cx="{cx}" cy="{cy}" r="{r_outer - 7.0}" fill="none" stroke="{accent}" stroke-width="1.5" />',
        f'    <circle cx="{cx}" cy="{cy}" r="{r_inner}" fill="none" stroke="{ink}" stroke-width="3.2" />',
        f'    <circle cx="{cx}" cy="{cy}" r="{r_inner - 10.0}" fill="none" stroke="{accent}" stroke-width="1.0" stroke-dasharray="4 4" />',
        '  </g>',
    ]

    text_bboxes: list[dict] = []
    arc_coverage = 0.0
    font_manifest_sha256: str | None = None
    if outline_text:
        from scripts.svg_text_outliner import (
            get_font_manifest_sha256,
            shape_and_outline_arc,
            shape_and_outline_linear,
        )

        font_manifest_sha256 = get_font_manifest_sha256()
        top_arc = shape_and_outline_arc(
            ring_top, script="latin", font_size=21.0, cx=cx, cy=cy, radius=r_band_mid,
            start_angle_deg=-90.0, bold=True, rtl=False, max_coverage=0.44, auto_fit=True,
        )
        bot_arc = shape_and_outline_arc(
            ring_bottom, script="latin", font_size=18.0, cx=cx, cy=cy, radius=r_band_mid,
            start_angle_deg=90.0, bold=False, rtl=False, max_coverage=0.44, auto_fit=True,
        )
        foot_lin = shape_and_outline_linear(
            footer_line, script="mono", font_size=10.5, x=cx, y=782.0, anchor="middle", bold=False,
        )
        arc_coverage = round(top_arc.get("coverage", 0.0) + bot_arc.get("coverage", 0.0), 4)
        parts.append(
            f'  <g data-role="behenian_inscription_arc" data-label-note="{escape(ring_top)}">'
            f'<path d="{top_arc["d"]}" fill="{ink}" />'
            f'</g>'
        )
        parts.append(
            f'  <g data-role="behenian_correspondence_arc" data-label-note="{escape(ring_bottom)}">'
            f'<path d="{bot_arc["d"]}" fill="{accent}" />'
            f'</g>'
        )
        parts.append(
            f'  <g data-role="behenian_metadata_footer" data-label-note="{escape(footer_line)}">'
            f'<path d="{foot_lin["d"]}" fill="#5a4e3c" />'
            f'</g>'
        )
        text_bboxes.append({"role": "top_arc", "bbox": top_arc["bbox"], "glyph_count": top_arc["glyph_count"]})
        text_bboxes.append({"role": "bottom_arc", "bbox": bot_arc["bbox"], "glyph_count": bot_arc["glyph_count"]})
        text_bboxes.append({"role": "footer", "bbox": foot_lin["bbox"], "glyph_count": foot_lin["glyph_count"]})
    else:
        parts.extend([
            '  <defs>',
            f'    <path id="behenTopArc" d="M {cx - r_band_mid},{cy} A {r_band_mid},{r_band_mid} 0 1,1 {cx + r_band_mid},{cy}" />',
            f'    <path id="behenBotArc" d="M {cx + r_band_mid},{cy} A {r_band_mid},{r_band_mid} 0 1,1 {cx - r_band_mid},{cy}" />',
            '  </defs>',
            f'  <text font-family="EB Garamond, Georgia, serif" font-size="20" font-weight="bold" fill="{ink}" data-role="behenian_inscription_arc">',
            f'    <textPath href="#behenTopArc" startOffset="50%" text-anchor="middle">{escape(ring_top)}</textPath>',
            '  </text>',
            f'  <text font-family="EB Garamond, Georgia, serif" font-size="16" fill="{accent}" data-role="behenian_correspondence_arc">',
            f'    <textPath href="#behenBotArc" startOffset="50%" text-anchor="middle">{escape(ring_bottom)}</textPath>',
            '  </text>',
            f'  <text x="{cx}" y="784" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="10.5" fill="#5a4e3c" data-role="behenian_metadata_footer">{escape(footer_line)}</text>',
        ])

    # Central authentic Agrippa 1533/1651 Behenian Character primitives
    parts.append(
        f'  <g transform="translate({cx},{cy}) scale({r_sigil_scale})" '
        f'data-role="behenian_character" data-label-note="{escape(row["woodcut_source"])}">'
    )
    for prim in primitives:
        parts.append("    " + _render_primitive(prim, accent))
    parts.append("  </g>")
    parts.append("</svg>")

    svg_content = "\n".join(parts) + "\n"
    svg_path.write_text(svg_content, encoding="utf-8", newline="\n")

    audit = {
        "entity_id": row["entity_id"],
        "tradition_id": row["tradition_id"],
        "traditional_name": row["traditional_name"],
        "bayer_designation": row["bayer_designation"],
        "hipparcos_id": row["hipparcos_id"],
        "planetary_nature": planets,
        "gemstone": row["gemstone"],
        "herb": row["herb"],
        "woodcut_source": row["woodcut_source"],
        "witness_id": row["witness_id"],
        "locator": row["locator"],
        "character_sha256": row["character_sha256"],
        "outlined_text": bool(outline_text),
        "text_mode": "outlined" if outline_text else "text",
        "text_element_count": svg_content.count("<text") + svg_content.count("<textPath"),
        "font_manifest_sha256": font_manifest_sha256,
        "arc_coverage_ratio": arc_coverage,
        "text_bboxes": text_bboxes,
        "svg_file": svg_path.name,
        "svg_sha256": hashlib.sha256(svg_content.encode("utf-8")).hexdigest(),
    }
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return {"svg_path": str(svg_path), "audit_path": str(audit_path), "audit": audit}


def main():
    parser = argparse.ArgumentParser(description="Render deterministic Behenian fixed star sigil SVGs.")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--entity-id", default="all", help="Entity ID (picatrix:behenian:01..15) or 'all'")
    parser.add_argument("--outline-text", action="store_true", help="Convert all text to affine-safe vector paths (0 <text>)")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--filename-suffix", default="")
    args = parser.parse_args()

    if args.entity_id == "all":
        conn = sqlite3.connect(f"file:{args.sqlite}?mode=ro", uri=True)
        eids = [r[0] for r in conn.execute("SELECT entity_id FROM behenian_fixed_stars ORDER BY star_index").fetchall()]
        conn.close()
        for eid in eids:
            res = render_behenian_star(args.sqlite, eid, args.out_dir, outline_text=args.outline_text, filename_suffix=args.filename_suffix)
            print(f"[OK] {eid} -> {res['svg_path']}")
    else:
        res = render_behenian_star(args.sqlite, args.entity_id, args.out_dir, outline_text=args.outline_text, filename_suffix=args.filename_suffix)
        print(f"[OK] {args.entity_id} -> {res['svg_path']}")


if __name__ == "__main__":
    main()
