#!/usr/bin/env python3
"""
零外链离线交互式原典溯源图鉴构建器（v4.0.2 / 1.0.2）。

功能：
  - 从只读 dist/canon.sqlite + dist/svg_outlined/*.svg (44 枚所罗门护符 + 1 枚真神之印) 生成单文件离线 HTML：
    dist/inspector/index.html
  - 严格按 cons_heb.split()[word_start:word_end] 输出 WLC 希伯来经文真实切片并标注切片索引；
  - 抽屉完整展示 traditional_purpose、仪轨金属/颜色/行星日与 plate_verification（图版文件名、SHA-256 与核校说明，严格剥离外部 URL）；
  - 严格零外部 CDN / 零外链 <script>/<link>，支持 file:// 直接双击离线打开；
  - 支持体系/行星筛选与全文检索（含用途与图版核校关键词）、画布平滑缩放/拖拽/复位、单色蚀刻切换、实时 BBox 覆盖层、
    悬停/点击任意 data-label-note 溯源以及一键复制 BibTeX。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
from pathlib import Path
from typing import Any
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from scripts.ritual_stroke_ir import iter_all_strokes, validate_stroke_program
from scripts.render_solomon_pentacle import compile_solomon_stroke_program
from scripts.render_sigillum_dei_svg import compile_sigillum_stroke_program
from scripts.render_behenian_star_svg import compile_behenian_stroke_program
from scripts.render_heptarchia_svg import compile_heptarchia_stroke_program

DEFAULT_SQLITE = ROOT / "dist" / "canon.sqlite"
DEFAULT_SVG_DIR = ROOT / "dist" / "svg_outlined"
DEFAULT_OUT_HTML = ROOT / "dist" / "inspector" / "index.html"

_URL_RE = re.compile(r"https?://\S+")


def _strip_urls(val: Any) -> str:
    if not val:
        return ""
    return _URL_RE.sub("", str(val)).strip()


_PLATE_SRC_RE = re.compile(r"^(mathers_1889_plate_[IVX]+\.png)\s*\(sha256:([0-9a-fA-F]+)")


def _sanitize_plate_verification(raw_json: str | None) -> dict[str, str]:
    if not raw_json:
        return {}
    try:
        pv = json.loads(raw_json)
    except json.JSONDecodeError:
        return {}
    if not isinstance(pv, dict):
        return {}
    raw_src = str(pv.get("plate_image_source", "") or "").strip()
    raw_sha = _strip_urls(pv.get("plate_image_sha256", ""))
    m = _PLATE_SRC_RE.match(raw_src)
    if m:
        clean_src = m.group(1)
        clean_sha = m.group(2).lower()
    else:
        clean_src = _strip_urls(raw_src).rstrip("(); ")
        clean_sha = raw_sha
    out = {
        "plate_image_source": clean_src,
        "plate_image_sha256": clean_sha,
        "verified_by": _strip_urls(pv.get("verified_by", "")),
        "verification_note": _strip_urls(pv.get("verification_note", "")),
    }
    return {k: v for k, v in out.items() if v}


def _make_bibtex(item: dict[str, Any]) -> str:
    key = item["entity_id"].replace(":", "_")
    tid = item.get("tradition_id", "")
    cat = item.get("category", "")
    wid = item.get("witness_id", "")
    eid = item["entity_id"]
    if tid == "solomon_clavicula_1889":
        return (
            f"@book{{{key},\n"
            f"  title = {{The Key of Solomon the King (Clavicula Salomonis)}},\n"
            f"  editor = {{Mathers, S. Liddell MacGregor}},\n"
            f"  year = {{1889}},\n"
            f"  publisher = {{George Redway}},\n"
            f"  address = {{London}},\n"
            f"  note = {{{eid}; {item['locator']}; Witness: {wid}}}\n"
            f"}}"
        )
    if cat == "behenian" or wid == "eebo_agrippa_1651_a26565":
        return (
            f"@book{{{key},\n"
            f"  author = {{Agrippa von Nettesheim, Heinrich Cornelius}},\n"
            f"  title = {{Three Books of Occult Philosophy (De Occulta Philosophia, Book I Ch. XXXII; Book II Ch. XLVII \\& LII)}},\n"
            f"  year = {{1651}},\n"
            f"  origdate = {{1533}},\n"
            f"  publisher = {{Gregory Moule (trans. J. F.)}},\n"
            f"  address = {{London}},\n"
            f"  note = {{{eid}; {item['locator']}; Witness: {wid}}}\n"
            f"}}"
        )
    if cat == "heptarchia" or wid == "bl_sloane_ms_3191_dee":
        return (
            f"@misc{{{key},\n"
            f"  author = {{Dee, John}},\n"
            f"  title = {{De Heptarchia Mystica}},\n"
            f"  year = {{1582--1583}},\n"
            f"  howpublished = {{British Library, Sloane MS 3191}},\n"
            f"  note = {{{eid}; {item['locator']}; Witness: {wid}}}\n"
            f"}}"
        )
    if eid == "enochian:sigillum_dei_aemeth" or wid == "bl_sloane_ms_3188_dee":
        return (
            f"@misc{{{key},\n"
            f"  author = {{Dee, John}},\n"
            f"  title = {{Mysteriorum Libri Quinque (Sigillum Dei Aemeth)}},\n"
            f"  year = {{1582}},\n"
            f"  howpublished = {{British Library, Sloane MS 3188}},\n"
            f"  note = {{{eid}; {item['locator']}; Witness: {wid}}}\n"
            f"}}"
        )
    raise ValueError(f"Unsupported BibTeX dispatch for entity_id={eid}, tradition_id={tid}, witness_id={wid}")


def collect_inspector_items(sqlite_path: Path, svg_dir: Path) -> list[dict[str, Any]]:
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    items: list[dict[str, Any]] = []
    try:
        rows = conn.execute(
            """
            SELECT p.entity_id, p.planet, p.pentacle_number, p.mathers_plate, p.locator,
                   p.inner_geometry_fidelity, p.ritual_spec_json, p.witness_id,
                   p.traditional_purpose, p.plate_verification_json,
                   w.work_title, w.archive, w.identifier, w.license
            FROM solomon_pentacles p
            JOIN witnesses w ON p.witness_id = w.witness_id
            ORDER BY CASE p.planet
                WHEN 'saturn' THEN 1 WHEN 'jupiter' THEN 2 WHEN 'mars' THEN 3
                WHEN 'sun' THEN 4 WHEN 'venus' THEN 5 WHEN 'mercury' THEN 6 WHEN 'moon' THEN 7
                ELSE 8 END, p.pentacle_number ASC
            """
        ).fetchall()
        for r in rows:
            eid, planet, p_idx, plate, loc, fidelity, rspec_j, wid, trad_purpose, pv_json, wtitle, warch, wident, wlic = r
            stem = f"solomon_{planet}_{p_idx:02d}"
            svg_p = svg_dir / f"{stem}.svg"
            aud_p = svg_dir / f"{stem}.audit.json"
            if not svg_p.exists():
                raise FileNotFoundError(f"缺少轮廓化 SVG: {svg_p}")
            aud = json.loads(aud_p.read_text(encoding="utf-8")) if aud_p.exists() else {}
            v_rows = conn.execute(
                """
                SELECT v.osis_id, v.mathers_citation, v.word_start, v.word_end, v.numbering_note, h.consonantal_hebrew
                FROM solomon_pentacle_verses v
                LEFT JOIN hebrew_verses h ON v.osis_id = h.osis_id
                WHERE v.pentacle_id = ?
                ORDER BY v.seq_order ASC
                """,
                (eid,),
            ).fetchall()
            verses_out = []
            for osis_id, citation, ws, we, num_note, cons_heb in v_rows:
                words = (cons_heb or "").split()
                if ws is not None or we is not None:
                    sliced_heb = " ".join(words[ws:we])
                    slice_label = f"[{ws if ws is not None else ''}:{we if we is not None else ''}]"
                else:
                    sliced_heb = cons_heb or ""
                    slice_label = ""
                verses_out.append(
                    {
                        "osis": osis_id,
                        "citation": citation or "",
                        "word_slice": slice_label,
                        "numbering_note": _strip_urls(num_note),
                        "hebrew": sliced_heb,
                    }
                )
            rspec = json.loads(rspec_j)
            item = {
                "entity_id": eid,
                "tradition_id": "solomon_clavicula_1889",
                "category": planet,
                "title": f"{planet.title()} #{p_idx} ({plate})",
                "locator": _strip_urls(loc),
                "fidelity": fidelity,
                "traditional_purpose": _strip_urls(trad_purpose),
                "plate_verification": _sanitize_plate_verification(pv_json),
                "color_hex": rspec.get("color_hex", "#1F1A17"),
                "color_name": rspec.get("color_name", ""),
                "metal": rspec.get("metal", ""),
                "day": rspec.get("day", ""),
                "witness_id": wid,
                "witness": {"title": _strip_urls(wtitle), "archive": _strip_urls(warch), "identifier": _strip_urls(wident), "license": _strip_urls(wlic)},
                "verses": verses_out,
                "arc_coverage_ratio": aud.get("arc_coverage_ratio"),
                "font_manifest_sha256": aud.get("font_manifest_sha256"),
                "svg": svg_p.read_text(encoding="utf-8"),
            }
            item["bibtex"] = _make_bibtex(item)
            items.append(item)

        srow = conn.execute(
            """
            SELECT s.entity_id, s.tradition_id, s.data_status, s.witness_id, s.locator,
                   w.work_title, w.archive, w.identifier, w.license
            FROM enochian_sigillum_dei s
            JOIN witnesses w ON s.witness_id = w.witness_id
            WHERE s.entity_id = 'enochian:sigillum_dei_aemeth'
            """
        ).fetchone()
        if srow:
            svg_p = svg_dir / "enochian_sigillum_dei_aemeth.svg"
            aud_p = svg_dir / "enochian_sigillum_dei_aemeth.audit.json"
            aud = json.loads(aud_p.read_text(encoding="utf-8")) if aud_p.exists() else {}
            item = {
                "entity_id": srow[0],
                "tradition_id": srow[1],
                "category": "enochian",
                "title": "Sigillum Dei Aemeth",
                "locator": _strip_urls(srow[4]),
                "fidelity": srow[2],
                "traditional_purpose": "John Dee's primary consecrated wax seal supporting the scrying crystal and table feet (Mysteriorum Libri Quinque, 1582).",
                "plate_verification": {
                    "plate_image_source": "Sloane MS 3188, fol. 30r",
                    "verified_by": "40-slot jump automaton + 7x7 Tabula Collecta deterministic verification",
                },
                "color_hex": "#9E2A2B",
                "color_name": "wax_parchment",
                "metal": "Beeswax (Purified)",
                "day": "Planetary Heptarchy",
                "witness_id": srow[3],
                "witness": {"title": _strip_urls(srow[5]), "archive": _strip_urls(srow[6]), "identifier": _strip_urls(srow[7]), "license": _strip_urls(srow[8])},
                "verses": [],
                "arc_coverage_ratio": None,
                "font_manifest_sha256": aud.get("font_manifest_sha256"),
                "svg": svg_p.read_text(encoding="utf-8"),
            }
            item["bibtex"] = _make_bibtex(item)
            items.append(item)

        # Wave 2: 15 Behenian Fixed Stars from dist/svg_behenian/
        behen_dir = svg_dir.parent / "svg_behenian"
        if behen_dir.exists():
            brows = conn.execute(
                """
                SELECT b.entity_id, b.tradition_id, b.traditional_name, b.bayer_designation,
                       b.hipparcos_id, b.planetary_nature_json, b.gemstone, b.herb,
                       b.talismanic_image_summary, b.woodcut_source, b.witness_id, b.locator,
                       w.work_title, w.archive, w.identifier, w.license
                FROM behenian_fixed_stars b
                JOIN witnesses w ON b.witness_id = w.witness_id
                ORDER BY b.star_index
                """
            ).fetchall()
            for br in brows:
                slug = br[0].replace(":", "_")
                bsvg_p = behen_dir / f"{slug}.svg"
                baud_p = behen_dir / f"{slug}.audit.json"
                if not bsvg_p.exists():
                    continue
                baud = json.loads(baud_p.read_text(encoding="utf-8")) if baud_p.exists() else {}
                planets = json.loads(br[5])
                bitem = {
                    "entity_id": br[0],
                    "tradition_id": br[1],
                    "category": "behenian",
                    "title": f"{br[2]} ({br[3]})",
                    "locator": _strip_urls(br[11]),
                    "fidelity": "exact_woodcut_transcription",
                    "traditional_purpose": br[8],
                    "plate_verification": {
                        "plate_image_source": br[9].split()[0],
                        "verified_by": f"Transcribed directly from Agrippa 1651 Book II Ch. LII woodcut ({br[9]}); HIP {br[4]}",
                    },
                    "color_hex": "#8B5A2B",
                    "color_name": "/".join(planets),
                    "metal": br[6],
                    "day": br[7],
                    "witness_id": br[10],
                    "witness": {"title": _strip_urls(br[12]), "archive": _strip_urls(br[13]), "identifier": _strip_urls(br[14]), "license": _strip_urls(br[15])},
                    "verses": [],
                    "arc_coverage_ratio": baud.get("arc_coverage_ratio"),
                    "font_manifest_sha256": baud.get("font_manifest_sha256"),
                    "svg": bsvg_p.read_text(encoding="utf-8"),
                }
                bitem["bibtex"] = _make_bibtex(bitem)
                items.append(bitem)

        # Wave 3: 9 De Heptarchia Mystica Sacred Artifacts from dist/svg_heptarchia/
        hep_dir = svg_dir.parent / "svg_heptarchia"
        if hep_dir.exists():
            hrows = conn.execute(
                """
                SELECT h.entity_id, h.tradition_id, h.artifact_type, h.name, h.planet, h.weekday,
                       h.king_name, h.prince_name, h.witness_id, h.locator,
                       h.plate_source, h.plate_sha256, h.inscription_text, h.description,
                       w.work_title, w.archive, w.identifier, w.license
                FROM enochian_heptarchia_artifacts h
                JOIN witnesses w ON h.witness_id = w.witness_id
                ORDER BY h.entity_id
                """
            ).fetchall()
            for hr in hrows:
                slug = hr[0].replace(":", "_")
                hsvg_p = hep_dir / f"{slug}.svg"
                haud_p = hep_dir / f"{slug}.audit.json"
                if not hsvg_p.exists():
                    continue
                haud = json.loads(haud_p.read_text(encoding="utf-8")) if haud_p.exists() else {}
                hitem = {
                    "entity_id": hr[0],
                    "tradition_id": hr[1],
                    "category": "heptarchia",
                    "title": hr[3],
                    "locator": _strip_urls(hr[9]),
                    "fidelity": "exact_plate_transcription",
                    "traditional_purpose": hr[13],
                    "plate_verification": {
                        "plate_image_source": hr[10],
                        "plate_image_sha256": hr[11],
                        "verified_by": f"Transcribed directly from {hr[10]} ({hr[9]}); King {hr[6]} / Prince {hr[7]}",
                    },
                    "color_hex": "#7D522D",
                    "color_name": hr[4],
                    "metal": f"{hr[6]} / {hr[7]}",
                    "day": hr[5],
                    "witness_id": hr[8],
                    "witness": {"title": _strip_urls(hr[14]), "archive": _strip_urls(hr[15]), "identifier": _strip_urls(hr[16]), "license": _strip_urls(hr[17])},
                    "verses": [],
                    "arc_coverage_ratio": haud.get("arc_coverage_ratio"),
                    "font_manifest_sha256": haud.get("font_manifest_sha256"),
                    "svg": hsvg_p.read_text(encoding="utf-8"),
                }
                hitem["bibtex"] = _make_bibtex(hitem)
                items.append(hitem)
    finally:
        conn.close()
    return items



def _entity_slug(entity_id: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_]+", "_", entity_id).strip("_")


def _compile_inspector_stroke_shard(sqlite_path: Path, entity_id: str) -> tuple[dict[str, Any], str, dict[str, Any]]:
    if entity_id.startswith("solomon:"):
        program = compile_solomon_stroke_program(sqlite_path, entity_id)
    elif entity_id == "enochian:sigillum_dei_aemeth":
        program = compile_sigillum_stroke_program(
            sqlite_path,
            order_mode="physical_fabrication_order",
            include_reverse_agla=True,
        )
    elif entity_id.startswith("picatrix:behenian:"):
        program = compile_behenian_stroke_program(sqlite_path, entity_id)
    elif entity_id.startswith("enochian:heptarchia:"):
        program = compile_heptarchia_stroke_program(sqlite_path, entity_id)
    else:
        raise ValueError(f"Unsupported entity_id for inspector stroke shard: {entity_id}")

    # Validate 69/69 standard Ritual Stroke Program IR against JSON Schema + invariants
    validate_stroke_program(program)

    slug = _entity_slug(entity_id)
    provenance_set: set[str] = set()
    stroke_count = 0
    for phase, _unit, stroke in iter_all_strokes(program):
        stroke_count += 1
        prov = str(stroke.get("ductus_provenance") or phase.get("ductus_provenance") or "")
        if prov:
            provenance_set.add(prov)

    meta = {
        "slug": slug,
        "phase_count": len(program.get("phases", [])),
        "stroke_count": stroke_count,
        "ductus_provenance_summary": sorted(provenance_set),
    }
    return program, slug, meta



HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hermetic Canon DB v4.0.2 — Offline Provenance &amp; Ritual Ductus Inspector</title>
<style>
:root {
  --bg: #141210;
  --panel: #1E1B18;
  --panel-alt: #27231E;
  --border: #3A342C;
  --text: #EDE6D8;
  --muted: #A79C8B;
  --accent: #C79A4B;
  --ok: #3B9B6B;
  --crimson: #D1495B;
}
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; height: 100%; background: var(--bg); color: var(--text); font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; font-size: 13px; overflow: hidden; }
.app { display: grid; grid-template-columns: 280px 1fr 370px; grid-template-rows: 48px 1fr; height: 100vh; }
header { grid-column: 1 / 4; background: var(--panel); border-bottom: 1px solid var(--border); display: flex; align-items: center; justify-content: space-between; padding: 0 16px; }
header h1 { margin: 0; font-size: 15px; letter-spacing: 0.4px; color: var(--accent); }
header .meta { font-size: 12px; color: var(--muted); }
.sidebar { background: var(--panel); border-right: 1px solid var(--border); display: flex; flex-direction: column; overflow: hidden; }
.search-box { padding: 10px; border-bottom: 1px solid var(--border); }
.search-box input { width: 100%; padding: 7px 10px; background: var(--bg); border: 1px solid var(--border); border-radius: 4px; color: var(--text); font-size: 12.5px; }
.pills { display: flex; flex-wrap: wrap; gap: 4px; padding: 8px 10px; border-bottom: 1px solid var(--border); }
.pill { background: var(--panel-alt); border: 1px solid var(--border); color: var(--muted); border-radius: 12px; padding: 3px 8px; font-size: 11px; cursor: pointer; }
.pill.active { background: var(--accent); color: #141210; border-color: var(--accent); font-weight: 600; }
.item-list { flex: 1; overflow-y: auto; padding: 6px; }
.item-btn { width: 100%; text-align: left; background: transparent; border: 1px solid transparent; border-radius: 4px; padding: 7px 9px; margin-bottom: 3px; color: var(--text); cursor: pointer; display: flex; align-items: center; gap: 8px; }
.item-btn:hover { background: var(--panel-alt); }
.item-btn.active { background: var(--panel-alt); border-color: var(--accent); }
.swatch { width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0; }
.item-title { font-weight: 600; font-size: 12.5px; }
.item-sub { font-size: 11px; color: var(--muted); }
.stage-wrap { position: relative; background: #0E0D0B; display: flex; flex-direction: column; overflow: hidden; }
.toolbar { background: var(--panel); border-bottom: 1px solid var(--border); padding: 6px 12px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.toolbar button { background: var(--panel-alt); border: 1px solid var(--border); color: var(--text); border-radius: 4px; padding: 4px 10px; cursor: pointer; font-size: 12px; }
.toolbar button.active { background: var(--accent); color: #141210; border-color: var(--accent); font-weight: 600; }
.toolbar .hint { margin-left: auto; font-size: 11px; color: var(--muted); }
.viewport { flex: 1; position: relative; overflow: hidden; cursor: grab; user-select: none; }
.viewport:active { cursor: grabbing; }
.canvas-layer { position: absolute; left: 50%; top: 50%; transform-origin: 0 0; }
.canvas-layer svg { display: block; max-width: none; box-shadow: 0 12px 36px rgba(0,0,0,0.55); border-radius: 4px; }
.canvas-layer.monochrome svg { filter: grayscale(1) contrast(1.45); }
.canvas-layer svg [data-label-note]:hover { opacity: 0.72; cursor: pointer; }
.ductus-bar { background: var(--panel); border-top: 1px solid var(--border); padding: 8px 12px; display: none; align-items: center; gap: 8px; flex-wrap: wrap; }
.ductus-bar.visible { display: flex; }
.ductus-bar button, .ductus-bar select { background: var(--panel-alt); border: 1px solid var(--border); color: var(--text); border-radius: 4px; padding: 4px 9px; cursor: pointer; font-size: 12px; }
.ductus-bar button.active { background: var(--accent); color: #141210; border-color: var(--accent); font-weight: 600; }
.ductus-bar input[type="range"] { flex: 1; min-width: 140px; accent-color: var(--accent); }
.ductus-bar .dp-counter { font-family: monospace; font-size: 12px; color: var(--accent); min-width: 78px; text-align: right; }
.drawer { background: var(--panel); border-left: 1px solid var(--border); overflow-y: auto; padding: 14px; }
.badge { display: inline-block; padding: 2px 7px; border-radius: 10px; font-size: 11px; font-weight: 600; background: rgba(59,155,107,0.18); color: var(--ok); border: 1px solid rgba(59,155,107,0.45); }
.slice-badge { display: inline-block; padding: 1px 5px; border-radius: 4px; font-size: 10.5px; background: rgba(199,154,75,0.2); color: var(--accent); margin-left: 4px; font-family: monospace; }
.section { margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--border); }
.section h3 { margin: 0 0 6px 0; font-size: 11.5px; text-transform: uppercase; letter-spacing: 0.6px; color: var(--accent); }
.kv { font-size: 12px; line-height: 1.5; color: var(--text); word-break: break-word; }
.kv span.k { color: var(--muted); }
.note-box { background: var(--bg); border: 1px solid var(--border); border-radius: 4px; padding: 8px; font-family: monospace; font-size: 11.5px; color: #F5E6C4; min-height: 44px; white-space: pre-wrap; }
.verse-card { background: var(--bg); border: 1px solid var(--border); border-radius: 4px; padding: 7px 9px; margin-bottom: 6px; }
.verse-heb { direction: rtl; font-size: 15px; color: #F6EFE2; margin-top: 4px; font-family: serif; }
.verse-note { font-size: 11px; color: var(--muted); margin-top: 3px; }
pre.bib { background: var(--bg); border: 1px solid var(--border); border-radius: 4px; padding: 8px; font-size: 11px; overflow-x: auto; color: var(--muted); white-space: pre-wrap; }
.copy-btn { background: var(--accent); color: #141210; border: none; border-radius: 4px; padding: 5px 10px; font-weight: 600; cursor: pointer; font-size: 11.5px; }
</style>
</head>
<body>
<div class="app">
  <header>
    <h1>Hermetic Canon DB v4.0.2 — Offline Provenance &amp; Ritual Ductus Inspector</h1>
    <div class="meta">69 Outlined Vector Seals + 69 Sharded Ritual Ductus Programs (Zero External CDN / 100% Offline)</div>
  </header>
  <aside class="sidebar">
    <div class="search-box"><input id="searchInput" type="search" placeholder="Filter by ID, planet, purpose, plate, Hebrew..."></div>
    <div class="pills" id="filterPills"></div>
    <div class="item-list" id="itemList"></div>
  </aside>
  <main class="stage-wrap">
    <div class="toolbar">
      <button id="zoomInBtn">Zoom +</button>
      <button id="zoomOutBtn">Zoom -</button>
      <button id="resetBtn">Reset View</button>
      <button id="monoBtn">Monochrome Etch</button>
      <button id="bboxBtn">BBox Overlay</button>
      <button id="ductusModeBtn">Ritual Ductus Player</button>
      <span class="hint">Wheel: zoom | Drag: pan | Hover/Click element: inspect provenance</span>
    </div>
    <div class="viewport" id="viewport">
      <div class="canvas-layer" id="canvasLayer"></div>
    </div>
    <div class="ductus-bar" id="ductusBar">
      <button id="dpPlayBtn">Play</button>
      <button id="dpResetBtn">Reset</button>
      <button id="dpPrevBtn">&lt; Prev</button>
      <button id="dpNextBtn">Next &gt;</button>
      <input type="range" id="dpScrubber" min="0" max="1" value="0">
      <span class="dp-counter" id="dpCounter">0 / 0</span>
      <select id="dpSpeed" title="Playback speed">
        <option value="0.5">0.5x</option>
        <option value="1" selected>1x</option>
        <option value="2">2x</option>
        <option value="4">4x</option>
      </select>
      <button id="dpGhostBtn" class="active">Ghost Seal</button>
    </div>
  </main>
  <aside class="drawer" id="drawer"></aside>
</div>
<script>
const ITEMS = __ITEMS_JSON__;
const CATEGORIES = ["all", "saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon", "enochian", "behenian", "heptarchia"];
const SHARD_CACHE = new Map();
const PENDING_JSONP = new Map();

function normalizeStandardIr(raw) {
  if (raw && Array.isArray(raw.strokes)) return raw;
  const flat = [];
  const phases = (raw && Array.isArray(raw.phases)) ? raw.phases : [];
  for (const ph of phases) {
    const units = Array.isArray(ph.units) ? ph.units : [];
    for (const u of units) {
      const sts = Array.isArray(u.strokes) ? u.strokes : [];
      for (const st of sts) {
        flat.push({
          seq: st.seq_id != null ? st.seq_id : (flat.length + 1),
          phase_id: ph.phase_id || "",
          phase_label: ph.label || "",
          ductus_provenance: st.ductus_provenance || ph.ductus_provenance || "",
          unit_id: u.unit_id || "",
          unit_label: u.label || "",
          glyph_or_role: st.stroke_role || "",
          direction: u.writing_direction || "",
          d: st.d || "",
          start_pt: Array.isArray(st.start_pt) ? st.start_pt : null,
          end_pt: Array.isArray(st.end_pt) ? st.end_pt : null,
          note: st.note || "",
          recitation_ref: st.recitation_ref || ""
        });
      }
    }
  }
  return {
    entity_id: raw.entity_id || "",
    tradition_id: raw.tradition_id || "",
    order_mode: raw.order_mode || "physical_fabrication_order",
    canvas: raw.canvas || { width: 1000, height: 1000 },
    phase_count: phases.length,
    stroke_count: flat.length,
    strokes: flat
  };
}

window.__HERMETIC_STROKE_CALLBACK__ = function(slug, data) {
  const norm = normalizeStandardIr(data);
  SHARD_CACHE.set(slug, norm);
  const cbs = PENDING_JSONP.get(slug) || [];
  PENDING_JSONP.delete(slug);
  cbs.forEach(fn => fn(norm));
};

function loadShardViaScript(it) {
  return new Promise((resolve, reject) => {
    const slug = it.stroke_slug;
    if (SHARD_CACHE.has(slug)) { resolve(SHARD_CACHE.get(slug)); return; }
    if (!PENDING_JSONP.has(slug)) PENDING_JSONP.set(slug, []);
    PENDING_JSONP.get(slug).push(resolve);
    const s = document.createElement("script");
    s.src = it.stroke_shard_js;
    s.async = true;
    s.onerror = () => {
      PENDING_JSONP.delete(slug);
      reject(new Error("Failed to load ductus shard script: " + it.stroke_shard_js));
    };
    document.head.appendChild(s);
  });
}

function loadStrokeShard(it) {
  const slug = it.stroke_slug;
  if (SHARD_CACHE.has(slug)) return Promise.resolve(SHARD_CACHE.get(slug));
  if (window.location.protocol === "file:") {
    return loadShardViaScript(it);
  }
  return fetch(it.stroke_shard_json)
    .then(r => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
    .then(data => { const norm = normalizeStandardIr(data); SHARD_CACHE.set(slug, norm); return norm; })
    .catch(() => loadShardViaScript(it));
}

let activeCat = "all";
let activeId = ITEMS[0].entity_id;
let scale = 0.65, panX = 0, panY = 0, dragging = false, startX = 0, startY = 0;
let monoMode = false, bboxMode = false;
let ductusMode = false, dpGhost = true, dpPlaying = false, dpTimer = null;
let dpShard = null, dpStep = 0;

const pillsEl = document.getElementById("filterPills");
const listEl = document.getElementById("itemList");
const searchEl = document.getElementById("searchInput");
const viewportEl = document.getElementById("viewport");
const canvasEl = document.getElementById("canvasLayer");
const drawerEl = document.getElementById("drawer");
const ductusModeBtn = document.getElementById("ductusModeBtn");
const ductusBarEl = document.getElementById("ductusBar");
const dpPlayBtn = document.getElementById("dpPlayBtn");
const dpResetBtn = document.getElementById("dpResetBtn");
const dpPrevBtn = document.getElementById("dpPrevBtn");
const dpNextBtn = document.getElementById("dpNextBtn");
const dpScrubber = document.getElementById("dpScrubber");
const dpCounter = document.getElementById("dpCounter");
const dpSpeed = document.getElementById("dpSpeed");
const dpGhostBtn = document.getElementById("dpGhostBtn");

function escHtml(s) {
  return String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function stopDuctusTimer() {
  dpPlaying = false;
  dpPlayBtn.textContent = "Play";
  dpPlayBtn.classList.remove("active");
  if (dpTimer) { clearInterval(dpTimer); dpTimer = null; }
}

function renderPills() {
  pillsEl.innerHTML = "";
  for (const cat of CATEGORIES) {
    const b = document.createElement("button");
    b.className = "pill" + (cat === activeCat ? " active" : "");
    b.textContent = cat.toUpperCase();
    b.onclick = () => { activeCat = cat; renderPills(); renderList(); };
    pillsEl.appendChild(b);
  }
}

function renderList() {
  const q = searchEl.value.trim().toLowerCase();
  listEl.innerHTML = "";
  const filtered = ITEMS.filter(it => {
    if (activeCat !== "all" && it.category !== activeCat) return false;
    if (!q) return true;
    const pvStr = it.plate_verification ? Object.values(it.plate_verification).join(" ") : "";
    const hay = [
      it.entity_id, it.title, it.locator, it.witness_id,
      it.traditional_purpose || "", pvStr,
      ...it.verses.map(v => v.osis + " " + v.hebrew)
    ].join(" ").toLowerCase();
    return hay.includes(q);
  });
  for (const it of filtered) {
    const btn = document.createElement("button");
    btn.className = "item-btn" + (it.entity_id === activeId ? " active" : "");
    btn.innerHTML = `<span class="swatch" style="background:${it.color_hex}"></span><div><div class="item-title">${escHtml(it.title)}</div><div class="item-sub">${escHtml(it.entity_id)} · ${it.stroke_count} strokes</div></div>`;
    btn.onclick = () => selectItem(it.entity_id);
    listEl.appendChild(btn);
  }
}

function applyTransform() {
  const svg = canvasEl.querySelector("svg");
  if (!svg) return;
  const w = parseFloat(svg.getAttribute("width")) || 1000;
  const h = parseFloat(svg.getAttribute("height")) || 1000;
  canvasEl.style.transform = `translate(${panX - (w * scale) / 2}px, ${panY - (h * scale) / 2}px) scale(${scale})`;
}

function resetView() {
  const svg = canvasEl.querySelector("svg");
  if (!svg) return;
  const w = parseFloat(svg.getAttribute("width")) || 1000;
  const h = parseFloat(svg.getAttribute("height")) || 1000;
  const vw = viewportEl.clientWidth || 800;
  const vh = viewportEl.clientHeight || 700;
  scale = Math.min((vw - 40) / w, (vh - 40) / h, 1.0);
  panX = 0; panY = 0;
  applyTransform();
}

function toggleBBoxOverlay() {
  const svg = canvasEl.querySelector("svg");
  if (!svg) return;
  const old = svg.querySelector("g.__bbox_overlay__");
  if (old) old.remove();
  if (!bboxMode || ductusMode) return;
  const ns = "http://www.w3.org/2000/svg";
  const grp = document.createElementNS(ns, "g");
  grp.setAttribute("class", "__bbox_overlay__");
  grp.setAttribute("pointer-events", "none");
  const targets = svg.querySelectorAll('[data-role="inner_inscription"], [data-role="outer_ring"], [data-role="derived_god_name"], [data-role="outer_heptagon_cross"], [data-role="behenian_character"], [data-role="behenian_inscription_arc"]');
  targets.forEach(el => {
    try {
      const b = el.getBBox();
      if (b.width <= 0 || b.height <= 0) return;
      const r = document.createElementNS(ns, "rect");
      r.setAttribute("x", b.x.toFixed(2));
      r.setAttribute("y", b.y.toFixed(2));
      r.setAttribute("width", b.width.toFixed(2));
      r.setAttribute("height", b.height.toFixed(2));
      r.setAttribute("fill", "none");
      r.setAttribute("stroke", "#FF3B30");
      r.setAttribute("stroke-width", "1.4");
      r.setAttribute("stroke-dasharray", "4,3");
      grp.appendChild(r);
    } catch (e) {}
  });
  svg.appendChild(grp);
}

function buildDuctusStageSvg(it, shard) {
  const ns = "http://www.w3.org/2000/svg";
  const cw = (shard.canvas && shard.canvas.width) || 1000;
  const ch = (shard.canvas && shard.canvas.height) || 1000;
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("xmlns", ns);
  svg.setAttribute("width", String(cw));
  svg.setAttribute("height", String(ch));
  svg.setAttribute("viewBox", `0 0 ${cw} ${ch}`);

  const bg = document.createElementNS(ns, "rect");
  bg.setAttribute("x", "0"); bg.setAttribute("y", "0");
  bg.setAttribute("width", String(cw)); bg.setAttribute("height", String(ch));
  bg.setAttribute("fill", "#F7F1E1");
  svg.appendChild(bg);

  const ghostWrap = document.createElementNS(ns, "g");
  ghostWrap.setAttribute("id", "__dp_ghost_layer__");
  ghostWrap.setAttribute("opacity", dpGhost ? "0.22" : "0");
  ghostWrap.setAttribute("pointer-events", "none");
  const parser = new DOMParser();
  const origDoc = parser.parseFromString(it.svg, "image/svg+xml");
  const origSvg = origDoc.documentElement;
  if (origSvg && origSvg.tagName.toLowerCase() === "svg") {
    const inner = document.createElementNS(ns, "svg");
    inner.setAttribute("x", "0"); inner.setAttribute("y", "0");
    inner.setAttribute("width", String(cw)); inner.setAttribute("height", String(ch));
    const origVb = origSvg.getAttribute("viewBox");
    if (origVb) {
      const vbNums = origVb.trim().split(/[\\s,]+/).map(Number);
      if (vbNums.length === 4 && vbNums.every(Number.isFinite)) {
        const [vx, vy, vw, vh] = vbNums;
        if (vw > cw && Math.abs(vh - ch) < 1e-3) {
          inner.setAttribute("viewBox", `0 0 ${cw} ${ch}`);
          inner.setAttribute("overflow", "hidden");
        } else {
          inner.setAttribute("viewBox", origVb);
        }
      } else {
        inner.setAttribute("viewBox", origVb);
      }
    }
    Array.from(origSvg.childNodes).forEach(n => inner.appendChild(document.importNode(n, true)));
    ghostWrap.appendChild(inner);
  }
  svg.appendChild(ghostWrap);

  const strokesLayer = document.createElementNS(ns, "g");
  strokesLayer.setAttribute("id", "__dp_strokes_layer__");
  strokesLayer.setAttribute("fill", "none");
  strokesLayer.setAttribute("stroke-linecap", "round");
  strokesLayer.setAttribute("stroke-linejoin", "round");
  const baseStrokeW = Math.max(1.4, cw * 0.0026);
  for (const st of shard.strokes) {
    const p = document.createElementNS(ns, "path");
    p.setAttribute("d", st.d);
    p.setAttribute("data-seq", String(st.seq));
    p.setAttribute("stroke", "#1E1B18");
    p.setAttribute("stroke-width", baseStrokeW.toFixed(2));
    p.setAttribute("visibility", "hidden");
    strokesLayer.appendChild(p);
  }
  svg.appendChild(strokesLayer);

  const nibLayer = document.createElementNS(ns, "g");
  nibLayer.setAttribute("id", "__dp_nib_layer__");
  nibLayer.setAttribute("pointer-events", "none");
  const nibR = Math.max(4.5, cw * 0.0055);
  const nibArrow = document.createElementNS(ns, "polygon");
  nibArrow.setAttribute("id", "__dp_nib_arrow__");
  nibArrow.setAttribute("fill", "#E63946");
  nibArrow.setAttribute("stroke", "#FFFFFF");
  nibArrow.setAttribute("stroke-width", "1.2");
  nibArrow.setAttribute("visibility", "hidden");
  nibLayer.appendChild(nibArrow);
  const nibDot = document.createElementNS(ns, "circle");
  nibDot.setAttribute("id", "__dp_nib_dot__");
  nibDot.setAttribute("r", nibR.toFixed(2));
  nibDot.setAttribute("fill", "#E63946");
  nibDot.setAttribute("stroke", "#FFFFFF");
  nibDot.setAttribute("stroke-width", "1.8");
  nibDot.setAttribute("visibility", "hidden");
  nibLayer.appendChild(nibDot);
  svg.appendChild(nibLayer);
  return svg;
}

function updateDuctusStep(step) {
  if (!dpShard) return;
  const total = dpShard.strokes.length;
  dpStep = Math.max(0, Math.min(total, step));
  dpScrubber.max = String(total);
  dpScrubber.value = String(dpStep);
  dpCounter.textContent = `${dpStep} / ${total}`;

  const layer = canvasEl.querySelector("#__dp_strokes_layer__");
  if (layer) {
    const paths = layer.querySelectorAll("path[data-seq]");
    const cw = (dpShard.canvas && dpShard.canvas.width) || 1000;
    const baseW = Math.max(1.4, cw * 0.0026);
    const activeW = baseW * 1.9;
    paths.forEach((p, idx) => {
      const seq = idx + 1;
      if (seq < dpStep) {
        p.setAttribute("visibility", "visible");
        p.setAttribute("stroke", "#1E1B18");
        p.setAttribute("stroke-width", baseW.toFixed(2));
      } else if (seq === dpStep) {
        p.setAttribute("visibility", "visible");
        p.setAttribute("stroke", "#C1121F");
        p.setAttribute("stroke-width", activeW.toFixed(2));
      } else {
        p.setAttribute("visibility", "hidden");
      }
    });
  }

  const nibDot = canvasEl.querySelector("#__dp_nib_dot__");
  const nibArrow = canvasEl.querySelector("#__dp_nib_arrow__");
  if (nibDot && nibArrow) {
    if (dpStep <= 0 || dpStep > total) {
      nibDot.setAttribute("visibility", "hidden");
      nibArrow.setAttribute("visibility", "hidden");
    } else {
      const st = dpShard.strokes[dpStep - 1];
      const cw = (dpShard.canvas && dpShard.canvas.width) || 1000;
      const nibR = Math.max(4.5, cw * 0.0055);
      let ex = st.end_pt ? Number(st.end_pt[0]) : NaN;
      let ey = st.end_pt ? Number(st.end_pt[1]) : NaN;
      let tx = 1, ty = 0;
      const activePath = layer ? layer.querySelector(`path[data-seq="${st.seq}"]`) : null;
      if (activePath && typeof activePath.getTotalLength === "function") {
        try {
          const L = activePath.getTotalLength();
          const pEnd = activePath.getPointAtLength(L);
          if (!Number.isFinite(ex) || !Number.isFinite(ey)) { ex = pEnd.x; ey = pEnd.y; }
          const pPrev = activePath.getPointAtLength(Math.max(0, L - Math.min(4.0, L * 0.25)));
          const dx = pEnd.x - pPrev.x, dy = pEnd.y - pPrev.y;
          const mag = Math.hypot(dx, dy);
          if (mag > 1e-4) { tx = dx / mag; ty = dy / mag; }
        } catch (e) {}
      } else if (st.start_pt && Number.isFinite(ex) && Number.isFinite(ey)) {
        const dx = ex - Number(st.start_pt[0]), dy = ey - Number(st.start_pt[1]);
        const mag = Math.hypot(dx, dy);
        if (mag > 1e-4) { tx = dx / mag; ty = dy / mag; }
      }
      if (Number.isFinite(ex) && Number.isFinite(ey)) {
        nibDot.setAttribute("cx", ex.toFixed(2));
        nibDot.setAttribute("cy", ey.toFixed(2));
        nibDot.setAttribute("visibility", "visible");
        const nx = -ty, ny = tx;
        const tipX = ex + tx * (nibR * 2.4), tipY = ey + ty * (nibR * 2.4);
        const baseX = ex + tx * (nibR * 0.6), baseY = ey + ty * (nibR * 0.6);
        const halfW = nibR * 0.95;
        const p1 = `${tipX.toFixed(2)},${tipY.toFixed(2)}`;
        const p2 = `${(baseX + nx * halfW).toFixed(2)},${(baseY + ny * halfW).toFixed(2)}`;
        const p3 = `${(baseX - nx * halfW).toFixed(2)},${(baseY - ny * halfW).toFixed(2)}`;
        nibArrow.setAttribute("points", `${p1} ${p2} ${p3}`);
        nibArrow.setAttribute("visibility", "visible");
      } else {
        nibDot.setAttribute("visibility", "hidden");
        nibArrow.setAttribute("visibility", "hidden");
      }
    }
  }

  const liveEl = document.getElementById("ductusLiveInfo");
  if (liveEl) {
    if (dpStep === 0) {
      liveEl.textContent = `Ready (${total} strokes across ${dpShard.phase_count} phases). Press Play or scrub to inspect each ritual stroke.`;
    } else {
      const st = dpShard.strokes[dpStep - 1];
      liveEl.textContent =
        `Stroke #${st.seq} / ${total}\n` +
        `Phase: ${st.phase_label} (${st.phase_id})\n` +
        `Provenance: ${st.ductus_provenance}\n` +
        `Unit: ${st.unit_label || st.unit_id}\n` +
        `Role / Dir: ${st.glyph_or_role} (${st.direction})\n` +
        (st.recitation_ref ? `Recitation: ${st.recitation_ref}\n` : "") +
        (st.note ? `Note: ${st.note}` : "");
    }
  }
}

function enterDuctusMode(it) {
  stopDuctusTimer();
  ductusBarEl.classList.add("visible");
  const liveEl = document.getElementById("ductusLiveInfo");
  if (liveEl) liveEl.textContent = "Loading ritual ductus shard (" + it.stroke_slug + ")...";
  loadStrokeShard(it).then(shard => {
    if (!ductusMode || activeId !== it.entity_id) return;
    dpShard = shard;
    canvasEl.innerHTML = "";
    canvasEl.appendChild(buildDuctusStageSvg(it, shard));
    canvasEl.classList.toggle("monochrome", monoMode);
    resetView();
    updateDuctusStep(shard.strokes.length > 0 ? 1 : 0);
  }).catch(err => {
    if (liveEl) liveEl.textContent = "Shard load error: " + String(err);
  });
}

function selectItem(eid) {
  stopDuctusTimer();
  activeId = eid;
  dpShard = null;
  renderList();
  const it = ITEMS.find(x => x.entity_id === eid) || ITEMS[0];

  const pv = it.plate_verification || {};
  const pvRows = [];
  if (pv.plate_image_source) pvRows.push(`<div class="kv"><span class="k">Plate File:</span> <code>${escHtml(pv.plate_image_source)}</code></div>`);
  if (pv.plate_image_sha256) pvRows.push(`<div class="kv"><span class="k">Plate SHA-256:</span> <code>${escHtml(pv.plate_image_sha256.slice(0, 24))}...</code></div>`);
  if (pv.verified_by) pvRows.push(`<div class="kv"><span class="k">Verified By:</span> ${escHtml(pv.verified_by)}</div>`);
  if (pv.verification_note) pvRows.push(`<div class="kv"><span class="k">Note:</span> ${escHtml(pv.verification_note)}</div>`);
  const pvHtml = pvRows.length ? pvRows.join("") : `<div class="kv"><span class="k">Archetype verified directly against primary plate/manuscript.</span></div>`;

  const versesHtml = it.verses.length
    ? it.verses.map(v => `
      <div class="verse-card">
        <div><b>${escHtml(v.osis)}</b> (${escHtml(v.citation)})${v.word_slice ? `<span class="slice-badge">${escHtml(v.word_slice)}</span>` : ""}</div>
        <div class="verse-heb">${escHtml(v.hebrew)}</div>
        ${v.numbering_note ? `<div class="verse-note">${escHtml(v.numbering_note)}</div>` : ""}
      </div>`).join("")
    : `<div class="kv"><span class="k">Non-biblical / primary manuscript witness.</span></div>`;

  drawerEl.innerHTML = `
    <h2 style="margin:0 0 6px 0;font-size:16px;color:#F5E6C4">${escHtml(it.title)}</h2>
    <div style="margin-bottom:8px"><span class="badge">${escHtml(it.fidelity)}</span></div>
    <div class="kv"><span class="k">Entity ID:</span> ${escHtml(it.entity_id)}</div>
    <div class="kv"><span class="k">Locator:</span> ${escHtml(it.locator)}</div>
    <div class="kv"><span class="k">Ritual Spec:</span> ${escHtml(it.metal || "-")} / ${escHtml(it.color_name || "-")} / ${escHtml(it.day || "-")}</div>
    <div class="kv"><span class="k">Witness:</span> ${escHtml(it.witness.title)} (${escHtml(it.witness.identifier)})</div>
    <div class="kv"><span class="k">Archive / License:</span> ${escHtml(it.witness.archive)} / ${escHtml(it.witness.license)}</div>
    <div class="kv"><span class="k">Ritual Ductus:</span> ${it.stroke_count} strokes / ${it.phase_count} phases (<code>${escHtml((it.ductus_provenance_summary || []).join(", "))}</code>)</div>
    ${it.arc_coverage_ratio != null ? `<div class="kv"><span class="k">Arc Coverage Ratio:</span> ${(it.arc_coverage_ratio * 100).toFixed(2)}%</div>` : ""}
    ${it.font_manifest_sha256 ? `<div class="kv"><span class="k">Font Manifest SHA-256:</span> <code>${escHtml(it.font_manifest_sha256.slice(0, 16))}...</code></div>` : ""}
    <div class="section">
      <h3>Ritual Ductus Playback</h3>
      <div class="note-box" id="ductusLiveInfo">Switch on "Ritual Ductus Player" in the toolbar to step through all ${it.stroke_count} canonical strokes.</div>
    </div>
    <div class="section">
      <h3>Traditional Purpose</h3>
      <div class="kv">${escHtml(it.traditional_purpose || "-")}</div>
    </div>
    <div class="section">
      <h3>Plate Verification</h3>
      ${pvHtml}
    </div>
    <div class="section">
      <h3>Active Element Provenance</h3>
      <div class="note-box" id="elementNote">Hover or click any inscribed glyph or geometry on the seal to inspect its data-label-note provenance.</div>
    </div>
    <div class="section">
      <h3>Primary Text / WLC Verses (Sliced)</h3>
      ${versesHtml}
    </div>
    <div class="section">
      <h3>BibTeX Citation</h3>
      <pre class="bib" id="bibPre"></pre>
      <button class="copy-btn" id="copyBibBtn">Copy BibTeX</button>
    </div>
  `;
  document.getElementById("bibPre").textContent = it.bibtex;
  document.getElementById("copyBibBtn").onclick = () => {
    const txt = it.bibtex;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(txt).then(() => { document.getElementById("copyBibBtn").textContent = "Copied!"; });
    } else {
      const ta = document.createElement("textarea");
      ta.value = txt; document.body.appendChild(ta); ta.select(); document.execCommand("copy"); ta.remove();
      document.getElementById("copyBibBtn").textContent = "Copied!";
    }
  };

  if (ductusMode) {
    enterDuctusMode(it);
    return;
  }

  ductusBarEl.classList.remove("visible");
  canvasEl.innerHTML = it.svg;
  canvasEl.classList.toggle("monochrome", monoMode);
  resetView();
  toggleBBoxOverlay();

  const noteEl = document.getElementById("elementNote");
  const svg = canvasEl.querySelector("svg");
  if (svg) {
    const showNote = (ev) => {
      const target = ev.target.closest("[data-label-note]");
      if (!target) return;
      const role = target.getAttribute("data-role") || "element";
      const script = target.getAttribute("data-script") || "";
      const note = target.getAttribute("data-label-note") || "";
      noteEl.textContent = `[role=${role}${script ? " | script=" + script : ""}]\n${note}`;
    };
    svg.addEventListener("mousemove", showNote);
    svg.addEventListener("click", showNote);
  }
}

viewportEl.addEventListener("wheel", (e) => {
  e.preventDefault();
  const factor = e.deltaY < 0 ? 1.12 : 0.89;
  scale = Math.max(0.15, Math.min(8.0, scale * factor));
  applyTransform();
}, { passive: false });
viewportEl.addEventListener("mousedown", (e) => { dragging = true; startX = e.clientX - panX; startY = e.clientY - panY; });
window.addEventListener("mouseup", () => { dragging = false; });
window.addEventListener("mousemove", (e) => { if (!dragging) return; panX = e.clientX - startX; panY = e.clientY - startY; applyTransform(); });

document.getElementById("zoomInBtn").onclick = () => { scale = Math.min(8.0, scale * 1.2); applyTransform(); };
document.getElementById("zoomOutBtn").onclick = () => { scale = Math.max(0.15, scale / 1.2); applyTransform(); };
document.getElementById("resetBtn").onclick = resetView;
document.getElementById("monoBtn").onclick = (e) => { monoMode = !monoMode; e.target.classList.toggle("active", monoMode); canvasEl.classList.toggle("monochrome", monoMode); };
document.getElementById("bboxBtn").onclick = (e) => { bboxMode = !bboxMode; e.target.classList.toggle("active", bboxMode); toggleBBoxOverlay(); };
ductusModeBtn.onclick = () => {
  ductusMode = !ductusMode;
  ductusModeBtn.classList.toggle("active", ductusMode);
  selectItem(activeId);
};
dpPlayBtn.onclick = () => {
  if (!dpShard || dpShard.strokes.length === 0) return;
  if (dpPlaying) { stopDuctusTimer(); return; }
  if (dpStep >= dpShard.strokes.length) updateDuctusStep(0);
  dpPlaying = true;
  dpPlayBtn.textContent = "Pause";
  dpPlayBtn.classList.add("active");
  const speed = parseFloat(dpSpeed.value) || 1.0;
  const intervalMs = Math.max(20, Math.round(140 / speed));
  dpTimer = setInterval(() => {
    if (!dpShard || dpStep >= dpShard.strokes.length) { stopDuctusTimer(); return; }
    updateDuctusStep(dpStep + 1);
  }, intervalMs);
};
dpResetBtn.onclick = () => { stopDuctusTimer(); updateDuctusStep(0); };
dpPrevBtn.onclick = () => { stopDuctusTimer(); updateDuctusStep(dpStep - 1); };
dpNextBtn.onclick = () => { stopDuctusTimer(); updateDuctusStep(dpStep + 1); };
dpScrubber.addEventListener("input", () => { stopDuctusTimer(); updateDuctusStep(parseInt(dpScrubber.value, 10) || 0); });
dpSpeed.addEventListener("change", () => { if (dpPlaying) { stopDuctusTimer(); dpPlayBtn.click(); } });
dpGhostBtn.onclick = () => {
  dpGhost = !dpGhost;
  dpGhostBtn.classList.toggle("active", dpGhost);
  const g = canvasEl.querySelector("#__dp_ghost_layer__");
  if (g) g.setAttribute("opacity", dpGhost ? "0.22" : "0");
};
searchEl.addEventListener("input", renderList);

renderPills();
selectItem(activeId);
</script>
</body>
</html>
"""


def build_static_inspector(sqlite_path: Path, svg_dir: Path, out_html: Path) -> dict[str, Any]:
    items = collect_inspector_items(sqlite_path, svg_dir)
    if len(items) != 69:
        raise RuntimeError(f"期望 69 枚图鉴实体（44 所罗门 + 1 真神之印 + 15 贝赫尼恒星 + 9 七王论圣器），实际为 {len(items)}")

    out_html.parent.mkdir(parents=True, exist_ok=True)
    strokes_dir = out_html.parent / "strokes"
    strokes_dir.mkdir(parents=True, exist_ok=True)
    # 清理旧分片文件，确保严格 139 个确定性文件（69 json + 69 js + 1 manifest）
    for old_f in list(strokes_dir.iterdir()):
        if old_f.is_file():
            old_f.unlink()

    shard_hashes: dict[str, str] = {}
    total_strokes_all = 0
    for it in items:
        program, slug, meta = _compile_inspector_stroke_shard(sqlite_path, it["entity_id"])
        shard_json_str = json.dumps(program, ensure_ascii=False, separators=(",", ":"))
        scrubbed_shard = shard_json_str.replace("http://www.w3.org/2000/svg", "")
        if "http://" in scrubbed_shard or "https://" in scrubbed_shard:
            raise RuntimeError(f"笔画序分片 {slug} 检测到非法外部 URL，违反零外链红线")

        json_name = f"{slug}.strokes.json"
        js_name = f"{slug}.strokes.js"
        json_path = strokes_dir / json_name
        js_path = strokes_dir / js_name

        json_bytes = (shard_json_str + "\n").encode("utf-8")
        json_path.write_bytes(json_bytes)
        shard_hashes[json_name] = hashlib.sha256(json_bytes).hexdigest()

        safe_js_payload = shard_json_str.replace("</", "<\\/")
        js_bytes = f'window.__HERMETIC_STROKE_CALLBACK__("{slug}",{safe_js_payload});\n'.encode("utf-8")
        js_path.write_bytes(js_bytes)
        shard_hashes[js_name] = hashlib.sha256(js_bytes).hexdigest()

        it["stroke_slug"] = slug
        it["stroke_count"] = meta["stroke_count"]
        it["phase_count"] = meta["phase_count"]
        it["stroke_shard_json"] = f"strokes/{json_name}"
        it["stroke_shard_js"] = f"strokes/{js_name}"
        it["ductus_provenance_summary"] = meta["ductus_provenance_summary"]
        total_strokes_all += meta["stroke_count"]

    manifest_obj = {
        "schema_version": "4.0.2",
        "entity_count": len(items),
        "shard_file_count": len(shard_hashes),
        "total_strokes": total_strokes_all,
        "files": dict(sorted(shard_hashes.items())),
    }
    manifest_path = strokes_dir / "manifest_sha256.json"
    manifest_bytes = (json.dumps(manifest_obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    manifest_path.write_bytes(manifest_bytes)
    manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()

    items_json = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
    html = HTML_TEMPLATE.replace("__ITEMS_JSON__", items_json)
    scrubbed = html.replace("http://www.w3.org/2000/svg", "")
    if "http://" in scrubbed or "https://" in scrubbed:
        raise RuntimeError("离线图鉴 HTML 检测到非法外部 URL，违反零外链红线")
    out_html.write_text(html, encoding="utf-8", newline="\n")
    return {
        "out_html": str(out_html),
        "item_count": len(items),
        "size_bytes": len(html.encode("utf-8")),
        "sha256": hashlib.sha256(out_html.read_bytes()).hexdigest(),
        "strokes_dir": str(strokes_dir),
        "shard_file_count": len(shard_hashes) + 1,
        "total_strokes": total_strokes_all,
        "strokes_manifest_sha256": manifest_sha,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build zero-CDN offline interactive provenance & ritual ductus inspector HTML (v4.0.2)")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--svg-dir", type=Path, default=DEFAULT_SVG_DIR)
    parser.add_argument("--out-html", type=Path, default=DEFAULT_OUT_HTML)
    args = parser.parse_args()
    res = build_static_inspector(args.sqlite, args.svg_dir, args.out_html)
    print(
        f"[OK] Offline Inspector -> {res['out_html']} "
        f"({res['item_count']} items, {res['size_bytes']:,} B, sha256={res['sha256'][:16]}..., "
        f"strokes={res['shard_file_count']} files / {res['total_strokes']} total strokes, "
        f"manifest_sha256={res['strokes_manifest_sha256'][:16]}...)"
    )


if __name__ == "__main__":
    main()
