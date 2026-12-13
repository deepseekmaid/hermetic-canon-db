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

ROOT = Path(__file__).resolve().parent.parent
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


def render_heptarchia_artifact(
    sqlite_path: Path,
    entity_id: str,
    out_dir: Path = DEFAULT_OUT_DIR,
    outline_text: bool = True,
    theme: str = "wax_parchment",
    filename_suffix: str = "",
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
        from scripts.svg_text_outliner import (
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
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return {"svg_path": str(svg_path), "audit_path": str(audit_path), "audit": audit}


def main():
    parser = argparse.ArgumentParser(description="Render deterministic De Heptarchia Mystica sacred artifact SVGs.")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--entity-id", default="all", help="Entity ID (enochian:heptarchia:*) or 'all'")
    parser.add_argument("--outline-text", action="store_true", help="Convert all text to affine-safe vector paths (0 <text>)")
    parser.add_argument("--require-outline", action="store_true", help="Assert 0 <text>/<textPath> tags in output SVG")
    parser.add_argument("--theme", choices=("wax_parchment", "monochrome_etch"), default="wax_parchment")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--filename-suffix", default="")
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
