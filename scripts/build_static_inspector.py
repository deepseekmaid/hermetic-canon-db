#!/usr/bin/env python3
"""
零外链离线交互式原典溯源、单线笔顺与 SQLite-WASM 68 表全库检索工作台构建器（v6.0.0 / 3.0.0）。

功能：
  - 覆盖全部 9 大古典体系共 100 枚轮廓化矢量印章 / 纸莎草图版 + 100 对分片笔顺程序（共 202 个确定性离线文件）：
      1. solomon_clavicula_1889 (44): 所罗门 44 枚行星护符 (dist/svg_outlined/)
      2. dee_enochian_1580s     (10): 真神之印 (1) + 《神秘七王论》9 枚圣器 (dist/svg_heptarchia/)
      3. picatrix_latin_ms      (15): 15 颗贝赫尼恒星护符 (dist/svg_behenian/)
      4. agrippa_1533            (7): 阿格里帕七行星幻方原典天使符印 (agrippa:kamea:saturn..moon)
      5. old_norse_runic         (3): 古弗萨克直书铭文 + 历史合体卢恩 + 同轴主干束符
      6. kabbalah_sefer_yetzirah (2): 231 门完全图 K_22 + 72 神名圆轮 (dist/svg_kabbalah/)
      7. medieval_geomancy       (3): 十五宫盾盘 + 十六卦总表 + 十二宫方盘
      8. renaissance_alchemy     (4): 七曜三要素总图 + 123 符号全表 + 三要素印版 + 十二工序印版
      9. pgm_ancient_papyri     (12): 12 幅希腊魔法纸莎草图形咒语阵、无头者圣碑与环端符号图版 (dist/svg_pgm/)
  - 辅助动态轮廓化图版统一渲染至 gitignore 目录 dist/mcp_outputs/inspector_aux/，既有冻结 SVG 目录 100% 字节级零触碰；
  - 严格零外部 CDN / 零外链 <script>/<link>/URL，支持 file:// (JSONP) 与 http(s):// (fetch) 双协议离线回放。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sqlite3
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from mcp_server.agrippa_kamea_renderer import compile_agrippa_stroke_program, render_agrippa_kamea
from mcp_server.engines.render_alchemy_svg import compile_alchemy_stroke_program, render_alchemy_diagram
from mcp_server.engines.render_geomancy_svg import compile_geomancy_stroke_program, render_geomancy_diagram
from mcp_server.engines.render_kabbalah_svg import compile_kabbalah_stroke_program, render_kabbalah_diagram
from mcp_server.engines.render_pgm_svg import (
    DIAGRAM_METADATA as PGM_DIAGRAM_METADATA,
    STANDARD_12_DIAGRAMS as PGM_STANDARD_12_DIAGRAMS,
    compile_pgm_stroke_program,
    render_pgm_diagram,
)
from mcp_server.old_norse_runic_renderer import (
    compile_runic_stroke_program,
    render_coaxial_bindrune,
    verify_and_render_runes,
)
from scripts.render_behenian_star_svg import compile_behenian_stroke_program
from scripts.render_heptarchia_svg import compile_heptarchia_stroke_program
from scripts.render_sigillum_dei_svg import compile_sigillum_stroke_program
from scripts.render_solomon_pentacle import compile_solomon_stroke_program
from scripts.ritual_stroke_ir import iter_all_strokes, validate_stroke_program

DEFAULT_SQLITE = ROOT / "dist" / "canon.sqlite"
DEFAULT_SVG_DIR = ROOT / "dist" / "svg_outlined"
DEFAULT_OUT_HTML = ROOT / "dist" / "inspector" / "index.html"

AGRIPPA_7_SPECS: tuple[tuple[str, str, str, str], ...] = (
    ("saturn", "Agiel", "Lead", "Saturday"),
    ("jupiter", "Iophiel", "Tin", "Thursday"),
    ("mars", "Graphiel", "Iron", "Tuesday"),
    ("sun", "Nakhiel", "Gold", "Sunday"),
    ("venus", "Hagiel", "Copper", "Friday"),
    ("mercury", "Tiriel", "Quicksilver / Alloy", "Wednesday"),
    ("moon", "Chasmodai", "Silver", "Monday"),
)

RUNIC_3_SPECS: dict[str, dict[str, Any]] = {
    "runic:elder_futhark_24": {
        "title": "Elder Futhark Linear Epigraphic Formula (vernd · sigra · friðr)",
        "lemmas": ["vernd", "sigra", "friðr"],
        "futhark_variant": "elder_futhark",
        "render_mode": "inscription",
        "locator": "Zoëga 1910 + Elder Futhark Epigraphic Corpus (Kylver / Vadstena)",
        "purpose": "Verified Old Icelandic closed-corpus protection, victory, and peace formula transliterated into linear Elder Futhark.",
    },
    "runic:historical_bindrune_exemplar": {
        "title": "Historical Adjacent Ligature Bindrune (vernd · friðr)",
        "lemmas": ["vernd", "friðr"],
        "futhark_variant": "younger_long_branch",
        "render_mode": "historical_ligature",
        "locator": "Zoëga 1910 + Viking-Age Runic Ligature Corpus (Samnordisk Runtextdatabas)",
        "purpose": "Historically attested adjacent stave-sharing runic ligature carved according to Hávamál 144 four-phase carving verbs.",
    },
    "runic:coaxial_stave_exemplar": {
        "title": "Coaxial Master-Stave Bindrune (sigra · vísdómr)",
        "lemmas": ["sigra", "vísdómr"],
        "futhark_variant": "younger_long_branch",
        "render_mode": "coaxial_stave",
        "locator": "Zoëga 1910 + Icelandic Galdrastafir / Coaxial Stave Algorithmic Construction",
        "purpose": "Single vertical master-stave coaxial bindrune combining verified Old Icelandic victory and wisdom lemmas.",
    },
}

ALCHEMY_EXTRA_PLATES: dict[str, dict[str, Any]] = {
    "alchemy:symbol_plate:tria_prima": {
        "title": "Paracelsian Tria Prima Seal Plate (Sulphur · Mercurius · Sal)",
        "symbols": ["U+1F70D", "U+263F", "U+1F714"],
        "locator": "Ruland 1612 Lexicon Alchemiae (Sulphur, Mercurius, Sal)",
        "purpose": "Single-stroke centerline Ductus plate of the three Paracelsian philosophical principles: Sulphur, Mercury, and Salt.",
    },
    "alchemy:symbol_plate:operations_12": {
        "title": "Ripley Twelve Gates Alchemical Operations Plate",
        "symbols": [
            "U+1F702", "U+1F761", "U+1F763", "U+1F75B", "U+1F764", "U+1F714",
            "U+1F746", "U+1F75E", "U+2609", "U+1F760", "U+1F748", "U+1F765",
        ],
        "locator": "George Ripley Compound of Alchymie (1471) & Ruland 1612",
        "purpose": "Twelve canonical symbols corresponding to George Ripley's Twelve Gates from Calcination to Projection.",
    },
}

_URL_RE = re.compile(r"https?://\S+")


def _clean_plate_src(val: Any) -> str:
    return _strip_urls(val).replace("(", "- ").replace(")", "").strip(" -;")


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
    if tid == "agrippa_1533" or cat == "behenian" or wid == "eebo_agrippa_1651_a26565":
        return (
            f"@book{{{key},\n"
            f"  author = {{Agrippa von Nettesheim, Heinrich Cornelius}},\n"
            f"  title = {{Three Books of Occult Philosophy (De Occulta Philosophia, Book I Ch. XXXII; Book II Ch. XXII, XLVII \\& LII)}},\n"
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
    if tid == "old_norse_runic" or wid == "zoega_1910_old_icelandic":
        return (
            f"@book{{{key},\n"
            f"  author = {{Zo{{\\\"e}}ga, Geir T.}},\n"
            f"  title = {{A Concise Dictionary of Old Icelandic}},\n"
            f"  year = {{1910}},\n"
            f"  publisher = {{Clarendon Press}},\n"
            f"  address = {{Oxford}},\n"
            f"  note = {{{eid}; {item['locator']}; Witness: {wid}}}\n"
            f"}}"
        )
    if tid == "kabbalah_sefer_yetzirah":
        if wid == "openscriptures_morphhb_wlc":
            return (
                f"@book{{{key},\n"
                f"  author = {{Kircher, Athanasius}},\n"
                f"  title = {{Oedipus Aegyptiacus, Tomus II, Classis IV (Kabbalah Hebraeorum)}},\n"
                f"  year = {{1653}},\n"
                f"  publisher = {{Vitalis Mascardi}},\n"
                f"  address = {{Rome}},\n"
                f"  note = {{{eid}; {item['locator']}; Witness: {wid}}}\n"
                f"}}"
            )
        return (
            f"@book{{{key},\n"
            f"  title = {{Sefer Yetzirah (Book of Formation: Gra \\& Short Recensions)}},\n"
            f"  year = {{1562}},\n"
            f"  publisher = {{Mantua Editio Princeps / Warsaw 1884}},\n"
            f"  note = {{{eid}; {item['locator']}; Witness: {wid}}}\n"
            f"}}"
        )
    if tid == "medieval_geomancy":
        return (
            f"@book{{{key},\n"
            f"  author = {{Cattan, Christopher and Gerard of Cremona (Pseudo-Agrippa)}},\n"
            f"  title = {{The Geomancie of Maister Christopher Cattan (1591) \\& Astronomical Geomancy (1655)}},\n"
            f"  year = {{1591--1655}},\n"
            f"  address = {{London}},\n"
            f"  note = {{{eid}; {item['locator']}; Witness: {wid}}}\n"
            f"}}"
        )
    if tid == "renaissance_alchemy":
        return (
            f"@book{{{key},\n"
            f"  author = {{Ruland, Martin and Sommerhoff, Johann Christoph}},\n"
            f"  title = {{Lexicon Alchemiae (1612) \\& Lexicon Pharmaceutico-Chymicum (1701)}},\n"
            f"  year = {{1612--1701}},\n"
            f"  address = {{Frankfurt \\& Nuremberg}},\n"
            f"  note = {{{eid}; {item['locator']}; Witness: {wid}}}\n"
            f"}}"
        )
    if tid == "pgm_ancient_papyri":
        if wid == "kenyon_1893_british_museum_papyri":
            return (
                f"@book{{{key},\n"
                f"  editor = {{Kenyon, Frederic G.}},\n"
                f"  title = {{Greek Papyri in the British Museum: Catalogue, with Texts, Vol. I}},\n"
                f"  year = {{1893}},\n"
                f"  publisher = {{British Museum}},\n"
                f"  address = {{London}},\n"
                f"  note = {{{eid}; {item['locator']}; Witness: {wid}}}\n"
                f"}}"
            )
        return (
            f"@misc{{{key},\n"
            f"  author = {{Digital Corpus of Literary Papyri (DCLP)}},\n"
            f"  title = {{Graeco-Egyptian Magical Papyri EpiDoc Edition (after Preisendanz, Papyri Graecae Magicae)}},\n"
            f"  year = {{2016--2026}},\n"
            f"  howpublished = {{Papyri.info / Heidelberg University (CC-BY-3.0)}},\n"
            f"  note = {{{eid}; {item['locator']}; Witness: {wid}}}\n"
            f"}}"
        )
    raise ValueError(f"Unsupported BibTeX dispatch for entity_id={eid}, tradition_id={tid}, witness_id={wid}")


def _load_witness_map(conn: sqlite3.Connection) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for wid, wtitle, warch, wident, wlic in conn.execute(
        "SELECT witness_id, work_title, archive, identifier, license FROM witnesses"
    ).fetchall():
        out[wid] = {
            "title": _strip_urls(wtitle),
            "archive": _strip_urls(warch),
            "identifier": _strip_urls(wident),
            "license": _strip_urls(wlic),
        }
    return out


def collect_inspector_items(sqlite_path: Path, svg_dir: Path) -> list[dict[str, Any]]:
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    items: list[dict[str, Any]] = []
    aux_root = ROOT / "dist" / "mcp_outputs" / "inspector_aux"
    aux_root.mkdir(parents=True, exist_ok=True)
    try:
        witness_map = _load_witness_map(conn)

        # 1. Solomon 44 Planetary Pentacles (44)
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

        # 2. Enochian Sigillum Dei Aemeth (1)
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

        # 3. Picatrix / Agrippa 15 Behenian Fixed Stars (15)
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

        # 4. De Heptarchia Mystica 9 Sacred Artifacts (9)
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

        # 5. Agrippa 1533 Seven Planetary Kamea Sigils (7)
        ag_aux = aux_root / "agrippa"
        ag_aux.mkdir(parents=True, exist_ok=True)
        ag_wit = witness_map["eebo_agrippa_1651_a26565"]
        for planet, can_name, metal, day in AGRIPPA_7_SPECS:
            eid = f"agrippa:kamea:{planet}"
            ag_res = render_agrippa_kamea(
                sqlite_path,
                planet=planet,
                name_query=can_name,
                out_dir=ag_aux,
                outline_text=True,
                sigil_style="agrippa_ringlet",
            )
            ag_aud = ag_res.get("audit", {})
            ag_item = {
                "entity_id": eid,
                "tradition_id": "agrippa_1533",
                "category": "agrippa",
                "title": f"Agrippa Kamea of {planet.title()} ({can_name})",
                "locator": "De Occulta Philosophia, Book II, Ch. XXII",
                "fidelity": "verified_magic_square_sigil",
                "traditional_purpose": f"Planetary magic square (Kamea) of {planet.title()} with Aiq Beker decimal-reduced ringlet sigil of {can_name}.",
                "plate_verification": {
                    "plate_image_source": f"Agrippa 1533/1651 Book II Ch. XXII - {planet.title()}",
                    "verified_by": f"Magic constant & Aiq Beker cell trace verified ({can_name})",
                },
                "color_hex": "#A67C37",
                "color_name": planet,
                "metal": metal,
                "day": day,
                "witness_id": "eebo_agrippa_1651_a26565",
                "witness": ag_wit,
                "verses": [],
                "arc_coverage_ratio": None,
                "font_manifest_sha256": ag_aud.get("font_manifest_sha256"),
                "svg": Path(ag_res["svg_path"]).read_text(encoding="utf-8"),
            }
            ag_item["bibtex"] = _make_bibtex(ag_item)
            items.append(ag_item)

        # 6. Old Norse Runic 3 Exemplar Plates (3)
        rn_aux = aux_root / "runic"
        rn_aux.mkdir(parents=True, exist_ok=True)
        rn_wit = witness_map["zoega_1910_old_icelandic"]
        for eid, rspec in RUNIC_3_SPECS.items():
            if rspec["render_mode"] == "inscription":
                rn_res = verify_and_render_runes(
                    sqlite_path,
                    rspec["lemmas"],
                    rn_aux,
                    futhark_variant=rspec["futhark_variant"],
                    outline_text=True,
                    preserve_repeats=True,
                )
            else:
                rn_res = render_coaxial_bindrune(
                    sqlite_path,
                    rspec["lemmas"],
                    rn_aux,
                    futhark_variant=rspec["futhark_variant"],
                    outline_text=True,
                    ligature_mode=rspec["render_mode"],
                    preserve_repeats=True,
                )
            rn_aud = rn_res.get("audit", {})
            rn_item = {
                "entity_id": eid,
                "tradition_id": "old_norse_runic",
                "category": "runic",
                "title": rspec["title"],
                "locator": rspec["locator"],
                "fidelity": "closed_lexicon_verified",
                "traditional_purpose": rspec["purpose"],
                "plate_verification": {
                    "plate_image_source": "Zoega 1910 & Samnordisk Runtextdatabas",
                    "verified_by": f"Zero-hallucination Zoega closed-corpus lemma gate ({', '.join(rspec['lemmas'])})",
                },
                "color_hex": "#5B7B7A",
                "color_name": rspec["render_mode"],
                "metal": "Ash / Yew / Cut Stone",
                "day": "Havamal 144 Carving Protocol",
                "witness_id": "zoega_1910_old_icelandic",
                "witness": rn_wit,
                "verses": [],
                "arc_coverage_ratio": None,
                "font_manifest_sha256": rn_aud.get("font_manifest_sha256"),
                "svg": Path(rn_res["svg_path"]).read_text(encoding="utf-8"),
            }
            rn_item["bibtex"] = _make_bibtex(rn_item)
            items.append(rn_item)

        # 7. Classical Kabbalah 2 Plates (2)
        kab_dir = svg_dir.parent / "svg_kabbalah"
        kab_aux = aux_root / "kabbalah"
        kab_specs = (
            (
                "231_gates_k22",
                "kabbalah:231_gates_k22",
                "Sefer Yetzirah — 231 Gates Complete Graph (K_22)",
                "Sefer Yetzirah Ch. 2:4-5 (22 Letters & C(22,2)=231 Bidirectional Gates)",
                "sefer_yetzirah_pd_hebrew",
                "Combinatorial wheel of the 22 Hebrew foundation letters connected by all 231 two-letter gates of creation.",
            ),
            (
                "shem_72_wheel",
                "kabbalah:shem_72_wheel",
                "Shem HaMephorash — 72 Tri-Literal Divine Names Wheel",
                "Exodus 14:19-21 Boustrophedon & Kircher 1653 Oedipus Aegyptiacus",
                "openscriptures_morphhb_wlc",
                "Concentric wheel of the 72 three-letter divine names derived boustrophedon from the three 72-letter verses of Exodus 14:19-21.",
            ),
        )
        for dtype, eid, title, loc, wid, purpose in kab_specs:
            slug = eid.replace(":", "_")
            ksvg_p = kab_dir / f"{slug}.svg"
            kaud_p = kab_dir / f"{slug}.audit.json"
            if not ksvg_p.exists():
                kab_aux.mkdir(parents=True, exist_ok=True)
                kres = render_kabbalah_diagram(sqlite_path, diagram_type=dtype, out_dir=kab_aux, outline_text=True)
                ksvg_p = Path(kres["svg_path"])
                kaud_p = Path(kres["audit_path"])
            kaud = json.loads(kaud_p.read_text(encoding="utf-8")) if kaud_p.exists() else {}
            kitem = {
                "entity_id": eid,
                "tradition_id": "kabbalah_sefer_yetzirah",
                "category": "kabbalah",
                "title": title,
                "locator": loc,
                "fidelity": "combinatorial_exact",
                "traditional_purpose": purpose,
                "plate_verification": {
                    "plate_image_source": _clean_plate_src(loc),
                    "verified_by": "C(22,2)=231 exact graph & Exodus 14:19-21 WLC boustrophedon verification",
                },
                "color_hex": "#3B6E8C",
                "color_name": dtype,
                "metal": "Parchment (Vellum)",
                "day": "Sabbath / Contemplative",
                "witness_id": wid,
                "witness": witness_map[wid],
                "verses": [],
                "arc_coverage_ratio": None,
                "font_manifest_sha256": kaud.get("font_manifest_sha256"),
                "svg": ksvg_p.read_text(encoding="utf-8"),
            }
            kitem["bibtex"] = _make_bibtex(kitem)
            items.append(kitem)

        # 8. Medieval Geomancy 3 Plates (3)
        geo_dir = svg_dir.parent / "svg_geomancy"
        geo_aux = aux_root / "geomancy"
        geo_aux.mkdir(parents=True, exist_ok=True)
        geo_specs = (
            (
                "shield_chart",
                "geomancy:shield_chart",
                "Medieval Geomancy — 15-Slot Tripartite Shield Chart",
                "Cattan 1591 Book I & Gerard of Cremona 1655",
                "cattan_1591_geomancie",
                "Fifteen-figure geomantic shield chart showing 4 Mothers, 4 Daughters, 4 Nieces, 2 Witnesses, and the even-parity Judge.",
                True,
            ),
            (
                "figures_16_reference",
                "geomancy:figures_16_reference",
                "Medieval Geomancy — 16 Canonical Figures Corpus",
                "Cattan 1591 & Pseudo-Agrippa 1655 (Of Astronomical Geomancy)",
                "eebo_pseudo_agrippa_1655_a26563",
                "Complete 4x4 reference matrix of the 16 GF(2)^4 geomantic figures with planetary, elemental, and judge-parity attributes.",
                True,
            ),
            (
                "house_chart",
                "geomancy:house_chart",
                "Medieval Geomancy — 12 Astrological Houses Square Chart",
                "Cattan 1591 Book II & Gerard of Cremona 1655",
                "cattan_1591_geomancie",
                "Renaissance square astrological Domus chart mapping the 12 derived geomantic figures + Witnesses and Judge into houses I-XII.",
                False,
            ),
        )
        for dtype, eid, title, loc, wid, purpose, in_frozen in geo_specs:
            slug = eid.replace(":", "_")
            gsvg_p = (geo_dir / f"{slug}.svg") if (in_frozen and (geo_dir / f"{slug}.svg").exists()) else None
            if gsvg_p is None:
                gres = render_geomancy_diagram(sqlite_path, diagram_type=dtype, out_dir=geo_aux, outline_text=True)
                gsvg_p = Path(gres["svg_path"])
                gaud_p = Path(gres["audit_path"])
            else:
                gaud_p = geo_dir / f"{slug}.audit.json"
            gaud = json.loads(gaud_p.read_text(encoding="utf-8")) if gaud_p.exists() else {}
            gitem = {
                "entity_id": eid,
                "tradition_id": "medieval_geomancy",
                "category": "geomancy",
                "title": title,
                "locator": loc,
                "fidelity": "gf2_parity_verified",
                "traditional_purpose": purpose,
                "plate_verification": {
                    "plate_image_source": _clean_plate_src(loc),
                    "verified_by": "GF(2)^4 XOR addition invariant (Right+Left=Judge, even Judge parity)",
                },
                "color_hex": "#8C6D46",
                "color_name": dtype,
                "metal": "Fine Sand / Parchment",
                "day": "Planetary Ruler of Judge",
                "witness_id": wid,
                "witness": witness_map[wid],
                "verses": [],
                "arc_coverage_ratio": None,
                "font_manifest_sha256": gaud.get("font_manifest_sha256"),
                "svg": gsvg_p.read_text(encoding="utf-8"),
            }
            gitem["bibtex"] = _make_bibtex(gitem)
            items.append(gitem)

        # 9. Renaissance Alchemy 4 Plates (4)
        alch_dir = svg_dir.parent / "svg_alchemy"
        alch_aux = aux_root / "alchemy"
        alch_aux.mkdir(parents=True, exist_ok=True)
        alch_wit = witness_map["ruland_1612_lexicon_alchemiae"]
        alch_base_specs = (
            (
                "seven_metals_tria_prima",
                "alchemy:seven_metals_tria_prima",
                "Renaissance Alchemy — Seven Planetary Metals & Tria Prima",
                "Ruland 1612 Lexicon Alchemiae & Sommerhoff 1701 Lexicon Chymicum",
                "Cosmological diagram uniting the seven planetary metals, the Paracelsian Tria Prima triangle, and the four classical elements.",
            ),
            (
                "symbols_123_table",
                "alchemy:symbols_123_table",
                "Classical Alchemical Symbols (123 Single-Stroke Ductus Corpus)",
                "Sommerhoff 1701 & Classical Unicode U+1F700..U+1F773 (UTC L2/23-069R3)",
                "Complete 123-symbol Renaissance alchemical glyph table rendered strictly via pure Python centerline Ductus (zero modern dwarf planets).",
            ),
        )
        for dtype, eid, title, loc, purpose in alch_base_specs:
            slug = eid.replace(":", "_")
            asvg_p = alch_dir / f"{slug}.svg"
            aaud_p = alch_dir / f"{slug}.audit.json"
            if not asvg_p.exists():
                ares = render_alchemy_diagram(sqlite_path, diagram_type=dtype, out_dir=alch_aux, outline_text=True)
                asvg_p = Path(ares["svg_path"])
                aaud_p = Path(ares["audit_path"])
            aaud = json.loads(aaud_p.read_text(encoding="utf-8")) if aaud_p.exists() else {}
            aitem = {
                "entity_id": eid,
                "tradition_id": "renaissance_alchemy",
                "category": "alchemy",
                "title": title,
                "locator": loc,
                "fidelity": "single_stroke_ductus_123",
                "traditional_purpose": purpose,
                "plate_verification": {
                    "plate_image_source": "Sommerhoff 1701 & Ruland 1612",
                    "verified_by": "ALCHEMICAL_123_DUCTUS 0.05 coarse-grid uniqueness & CC-BY-SA single-table isolation",
                },
                "color_hex": "#B5651D",
                "color_name": dtype,
                "metal": "Seven Planetary Metals",
                "day": "Opus Magnum",
                "witness_id": "ruland_1612_lexicon_alchemiae",
                "witness": alch_wit,
                "verses": [],
                "arc_coverage_ratio": None,
                "font_manifest_sha256": aaud.get("font_manifest_sha256"),
                "svg": asvg_p.read_text(encoding="utf-8"),
            }
            aitem["bibtex"] = _make_bibtex(aitem)
            items.append(aitem)

        for eid, pspec in ALCHEMY_EXTRA_PLATES.items():
            ares = render_alchemy_diagram(
                sqlite_path,
                diagram_type="symbol_plate",
                out_dir=alch_aux,
                outline_text=True,
                symbols=pspec["symbols"],
                use_param_hash_filename=True,
            )
            aaud = json.loads(Path(ares["audit_path"]).read_text(encoding="utf-8"))
            aitem = {
                "entity_id": eid,
                "tradition_id": "renaissance_alchemy",
                "category": "alchemy",
                "title": pspec["title"],
                "locator": pspec["locator"],
                "fidelity": "single_stroke_ductus_123",
                "traditional_purpose": pspec["purpose"],
                "plate_verification": {
                    "plate_image_source": _clean_plate_src(pspec["locator"]),
                    "verified_by": f"{len(pspec['symbols'])} canonical symbols rendered via ALCHEMICAL_123_DUCTUS",
                },
                "color_hex": "#B5651D",
                "color_name": "symbol_plate",
                "metal": "Philosophical Tincture",
                "day": "Ripley Twelve Gates",
                "witness_id": "ruland_1612_lexicon_alchemiae",
                "witness": alch_wit,
                "verses": [],
                "arc_coverage_ratio": None,
                "font_manifest_sha256": aaud.get("font_manifest_sha256"),
                "svg": Path(ares["svg_path"]).read_text(encoding="utf-8"),
            }
            aitem["bibtex"] = _make_bibtex(aitem)
            items.append(aitem)

        # 10. Greek & Graeco-Egyptian Magical Papyri (PGM) 12 Standard Plates (12)
        pgm_dir = svg_dir.parent / "svg_pgm"
        pgm_aux = aux_root / "pgm"
        for dtype in PGM_STANDARD_12_DIAGRAMS:
            pmeta = PGM_DIAGRAM_METADATA[dtype]
            from mcp_server.engines.render_pgm_svg import DIAGRAM_ENTITY_MAP as PGM_DIAGRAM_ENTITY_MAP
            eid = PGM_DIAGRAM_ENTITY_MAP[dtype]
            slug = eid.replace(":", "_")
            psvg_p = pgm_dir / f"{slug}.svg"
            paud_p = pgm_dir / f"{slug}.audit.json"
            if not psvg_p.exists():
                pgm_aux.mkdir(parents=True, exist_ok=True)
                pres = render_pgm_diagram(sqlite_path, diagram_type=dtype, out_dir=pgm_aux, outline_text=True)
                psvg_p = Path(pres["svg_path"])
                paud_p = Path(pres["audit_path"])
            paud = json.loads(paud_p.read_text(encoding="utf-8")) if paud_p.exists() else {}
            wid = pmeta["witness_id"]
            pitem = {
                "entity_id": eid,
                "tradition_id": "pgm_ancient_papyri",
                "category": "pgm",
                "title": pmeta["title"],
                "locator": _strip_urls(pmeta["locator"]),
                "fidelity": "epigraphic_papyri_ductus",
                "traditional_purpose": pmeta["purpose"],
                "plate_verification": {
                    "plate_image_source": _clean_plate_src(pmeta["locator"]),
                    "verified_by": "DCLP EpiDoc XML / Kenyon 1893 primary papyri & Milesian isopsephy zero-mental-math gate",
                },
                "color_hex": "#7D2E18",
                "color_name": dtype,
                "metal": "Papyrus / Gold-Silver-Lead-Tin Lamella",
                "day": "Graeco-Egyptian Praxis",
                "witness_id": wid,
                "witness": witness_map[wid],
                "verses": [],
                "arc_coverage_ratio": None,
                "font_manifest_sha256": paud.get("font_manifest_sha256"),
                "svg": psvg_p.read_text(encoding="utf-8"),
            }
            pitem["bibtex"] = _make_bibtex(pitem)
            items.append(pitem)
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
    elif entity_id.startswith("agrippa:kamea:"):
        planet = entity_id.split(":")[-1]
        can_name = next(n for p, n, _m, _d in AGRIPPA_7_SPECS if p == planet)
        program = compile_agrippa_stroke_program(sqlite_path, planet=planet, name_query=can_name, sigil_style="agrippa_ringlet")
        program["entity_id"] = entity_id
    elif entity_id in RUNIC_3_SPECS:
        rspec = RUNIC_3_SPECS[entity_id]
        program = compile_runic_stroke_program(
            sqlite_path,
            lemmas=rspec["lemmas"],
            futhark_variant=rspec["futhark_variant"],
            render_mode=rspec["render_mode"],
            preserve_repeats=True,
        )
        program["entity_id"] = entity_id
    elif entity_id.startswith("kabbalah:"):
        dtype = entity_id.split(":", 1)[1]
        program = compile_kabbalah_stroke_program(sqlite_path, diagram_type=dtype)
    elif entity_id.startswith("geomancy:"):
        dtype = entity_id.split(":", 1)[1]
        program = compile_geomancy_stroke_program(sqlite_path, diagram_type=dtype)
    elif entity_id in ALCHEMY_EXTRA_PLATES:
        program = compile_alchemy_stroke_program(
            sqlite_path,
            diagram_type="symbol_plate",
            symbols=ALCHEMY_EXTRA_PLATES[entity_id]["symbols"],
        )
        program["entity_id"] = entity_id
    elif entity_id.startswith("alchemy:"):
        dtype = entity_id.split(":", 1)[1]
        program = compile_alchemy_stroke_program(sqlite_path, diagram_type=dtype)
    elif entity_id.startswith("pgm:"):
        program = compile_pgm_stroke_program(sqlite_path, diagram_type=entity_id)
    else:
        raise ValueError(f"Unsupported entity_id for inspector stroke shard: {entity_id}")

    # Validate 100/100 standard Ritual Stroke Program IR against JSON Schema + invariants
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
<title>Hermetic Canon DB v6.0.0 — Offline Ritual Ductus &amp; SQLite-WASM 68-Table Workbench</title>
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
.top-shell { display: flex; flex-direction: column; height: 100vh; }
header.main-hdr { height: 50px; flex-shrink: 0; background: var(--panel); border-bottom: 1px solid var(--border); display: flex; align-items: center; justify-content: space-between; padding: 0 16px; gap: 12px; }
header.main-hdr h1 { margin: 0; font-size: 14.5px; letter-spacing: 0.35px; color: var(--accent); white-space: nowrap; }
.tab-switch { display: flex; gap: 6px; align-items: center; }
.tab-btn { background: var(--panel-alt); border: 1px solid var(--border); color: var(--text); border-radius: 5px; padding: 5px 12px; font-size: 12px; font-weight: 600; cursor: pointer; }
.tab-btn.active { background: var(--accent); color: #141210; border-color: var(--accent); }
header.main-hdr .meta { font-size: 11.5px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tab-pane { flex: 1; overflow: hidden; display: none; }
.tab-pane.active { display: grid; }
#tabDuctus.active { grid-template-columns: 290px 1fr 370px; grid-template-rows: 1fr; }
#tabSql.active { grid-template-columns: 300px 1fr; grid-template-rows: 1fr; }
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
.toolbar button, .sql-btn { background: var(--panel-alt); border: 1px solid var(--border); color: var(--text); border-radius: 4px; padding: 4px 10px; cursor: pointer; font-size: 12px; }
.toolbar button.active, .sql-btn.primary { background: var(--accent); color: #141210; border-color: var(--accent); font-weight: 600; }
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
.badge.warn { background: rgba(199,154,75,0.18); color: var(--accent); border-color: rgba(199,154,75,0.45); }
.badge.err { background: rgba(209,73,91,0.18); color: var(--crimson); border-color: rgba(209,73,91,0.45); }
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
/* SQLite-WASM Explorer Styles */
.sql-side { background: var(--panel); border-right: 1px solid var(--border); display: flex; flex-direction: column; overflow: hidden; }
.sql-dropzone { margin: 10px; padding: 10px; border: 1.5px dashed var(--accent); border-radius: 6px; background: rgba(199,154,75,0.07); text-align: center; font-size: 11.5px; color: var(--text); cursor: pointer; }
.sql-dropzone.dragover { background: rgba(199,154,75,0.22); }
.sql-schema-list { flex: 1; overflow-y: auto; padding: 6px 10px; }
.tbl-card { border: 1px solid var(--border); border-radius: 4px; margin-bottom: 5px; background: var(--bg); }
.tbl-hdr { padding: 6px 8px; cursor: pointer; display: flex; justify-content: space-between; align-items: center; font-family: monospace; font-size: 11.5px; color: #F5E6C4; }
.tbl-hdr:hover { background: var(--panel-alt); }
.tbl-cols { display: none; padding: 5px 8px; border-top: 1px solid var(--border); font-family: monospace; font-size: 10.5px; color: var(--muted); line-height: 1.45; }
.tbl-card.open .tbl-cols { display: block; }
.sql-main { display: flex; flex-direction: column; overflow: hidden; background: #0E0D0B; }
.sql-bar { background: var(--panel); border-bottom: 1px solid var(--border); padding: 8px 12px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.sql-bar select { background: var(--bg); border: 1px solid var(--border); color: var(--text); border-radius: 4px; padding: 5px 8px; font-size: 12px; max-width: 410px; }
.sql-editor-wrap { padding: 10px 12px; border-bottom: 1px solid var(--border); background: var(--panel-alt); }
textarea#sqlInput { width: 100%; height: 108px; background: var(--bg); color: #F7EFE0; border: 1px solid var(--border); border-radius: 4px; padding: 8px 10px; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12.5px; resize: vertical; line-height: 1.45; }
.sql-status-row { padding: 6px 12px; background: var(--panel); border-bottom: 1px solid var(--border); display: flex; align-items: center; justify-content: space-between; font-size: 12px; gap: 10px; }
.sql-results { flex: 1; overflow: auto; padding: 10px 12px; }
table.res-tbl { width: 100%; border-collapse: collapse; font-size: 12px; }
table.res-tbl th { position: sticky; top: 0; background: var(--panel-alt); color: var(--accent); text-align: left; padding: 6px 8px; border: 1px solid var(--border); font-family: monospace; white-space: nowrap; }
table.res-tbl td { padding: 5px 8px; border: 1px solid var(--border); vertical-align: top; max-width: 420px; word-break: break-word; white-space: pre-wrap; }
table.res-tbl tr:nth-child(even) td { background: rgba(255,255,255,0.02); }
</style>
</head>
<body>
<div class="top-shell">
  <header class="main-hdr">
    <h1>Hermetic Canon DB v6.0.0 — Offline Provenance, Ritual Ductus &amp; SQLite-WASM Workbench</h1>
    <div class="tab-switch">
      <button class="tab-btn active" id="tabBtnDuctus">100-Plate Ritual Ductus Player</button>
      <button class="tab-btn" id="tabBtnSql">SQLite-WASM 68-Table Canon Explorer</button>
    </div>
    <div class="meta">9 Traditions · 68 Read-Only Core Tables · 31 Primary Witnesses · Zero External CDN</div>
  </header>

  <div class="tab-pane active" id="tabDuctus">
    <aside class="sidebar">
      <div class="search-box"><input id="searchInput" type="search" placeholder="Filter by ID, tradition, planet, purpose, PGM, Alchemy..."></div>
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

  <div class="tab-pane" id="tabSql">
    <aside class="sql-side">
      <div class="sql-dropzone" id="sqlDropzone">
        <div style="font-weight:600;color:var(--accent);margin-bottom:4px">Load Local canon.sqlite (Offline / file://)</div>
        <div style="color:var(--muted);margin-bottom:6px">Auto-loads <code>./db/canon.sqlite3</code> or <code>../canon.sqlite</code> over HTTP, or drop / pick local SQLite file:</div>
        <input type="file" id="sqlFileInput" accept=".sqlite,.sqlite3,.db" style="font-size:11px;max-width:100%">
      </div>
      <div class="search-box" style="padding:6px 10px">
        <input id="schemaFilterInput" type="search" placeholder="Filter 68 tables / FTS5 indexes...">
      </div>
      <div class="sql-schema-list" id="sqlSchemaList">
        <div class="kv" style="padding:8px;color:var(--muted)">Initializing vendored MIT sql.js (SQLite-WASM)...</div>
      </div>
    </aside>
    <section class="sql-main">
      <div class="sql-bar">
        <label for="sqlPresetSelect" style="color:var(--muted);font-size:12px">Preset Query (9 Traditions):</label>
        <select id="sqlPresetSelect"></select>
        <button class="sql-btn primary" id="runSqlBtn">Run Read-Only SQL (Ctrl+Enter)</button>
        <button class="sql-btn" id="exportJsonBtn">Export JSON</button>
        <button class="sql-btn" id="exportCsvBtn">Export CSV</button>
      </div>
      <div class="sql-editor-wrap">
        <textarea id="sqlInput" spellcheck="false"></textarea>
      </div>
      <div class="sql-status-row">
        <div id="sqlEngineBadge"><span class="badge warn">WASM Standby</span> <span id="sqlDbSourceLabel" style="color:var(--muted);margin-left:6px">Awaiting database buffer...</span></div>
        <div id="sqlTimingLabel" style="font-family:monospace;color:var(--accent)">0 rows · 0.00 ms</div>
      </div>
      <div class="sql-results" id="sqlResults">
        <div class="note-box">Select any of the 18 cross-tradition SQL / FTS5 presets above or click a table in the left Schema Browser once canon.sqlite is loaded. Write/DDL statements (DROP, DELETE, UPDATE, INSERT, ALTER, ATTACH, PRAGMA writable_schema) are strictly blocked by the read-only guard.</div>
      </div>
    </section>
  </div>
</div>
<script src="wasm/sql-wasm.js"></script>
<script>
const ITEMS = __ITEMS_JSON__;
const CATEGORIES = ["all", "saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon", "agrippa", "enochian", "behenian", "heptarchia", "runic", "kabbalah", "geomancy", "alchemy", "pgm"];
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
  return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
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
      it.entity_id, it.tradition_id, it.title, it.locator, it.witness_id,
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
  const targets = svg.querySelectorAll('[data-role="inner_inscription"], [data-role="outer_ring"], [data-role="derived_god_name"], [data-role="outer_heptagon_cross"], [data-role="behenian_character"], [data-role="behenian_inscription_arc"], [data-role="pgm_greek_inscription"], [data-role="pgm_greek_arc"], [data-role="pgm_charakter"], [data-role="alchemical_symbol"]');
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
        `Stroke #${st.seq} / ${total}\\n` +
        `Phase: ${st.phase_label} (${st.phase_id})\\n` +
        `Provenance: ${st.ductus_provenance}\\n` +
        `Unit: ${st.unit_label || st.unit_id}\\n` +
        `Role / Dir: ${st.glyph_or_role} (${st.direction})\\n` +
        (st.recitation_ref ? `Recitation: ${st.recitation_ref}\\n` : "") +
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
    <div class="kv"><span class="k">Tradition:</span> <code>${escHtml(it.tradition_id)}</code></div>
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
      noteEl.textContent = `[role=${role}${script ? " | script=" + script : ""}]\\n${note}`;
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

/* ==========================================================================
   Tab Switcher & SQLite-WASM 68-Table Read-Only Canon Explorer (v6.0.0)
   ========================================================================== */
const SQL_PRESETS = [
  {
    title: "01. [Overview] 9 Traditions Certification & 31 Primary Witnesses",
    sql: "SELECT tc.tradition_id, tc.certification_tier, tc.record_summary, COUNT(w.witness_id) AS linked_witnesses\\nFROM tradition_certifications tc\\nLEFT JOIN witnesses w ON 1=1\\nGROUP BY tc.tradition_id\\nORDER BY tc.tradition_id;"
  },
  {
    title: "02. [Witnesses] All 31 Primary Manuscript & Print Witnesses by License",
    sql: "SELECT witness_id, date_witness, license, author, work_title, archive\\nFROM witnesses\\nORDER BY date_witness ASC, witness_id ASC;"
  },
  {
    title: "03. [Agrippa 1533] Parallel 1533 Cologne Latin vs 1651 English Natural Magic",
    sql: "SELECT c.planet_or_element, c.domain_category, c.item_latin_1533, c.item_english_1651, c.item_chinese, s.char AS alch_glyph, c.chapter_1533\\nFROM agrippa_natural_correspondences c\\nLEFT JOIN alchemy_symbols_123 s ON c.alchemical_symbol_id = s.symbol_id\\nORDER BY c.correspondence_id LIMIT 35;"
  },
  {
    title: "04. [Agrippa 1533] 21 Woodcut Planetary Seals, Intelligences & Spirits (Book II Ch. 22)",
    sql: "SELECT s.planet, s.sigil_kind, s.entity_name, s.hebrew_spelling, s.gematria_value, k.grid_order, k.magic_constant, substr(s.primitives_sha256, 1, 16) AS geom_sha16\\nFROM agrippa_planetary_seals_and_characters s\\nJOIN agrippa_kameas k ON s.kamea_entity_id = k.entity_id AND s.tradition_id = k.tradition_id\\nORDER BY k.grid_order, s.seal_id;"
  },
  {
    title: "05. [Picatrix] Book II Ch. 10 Talismanic Planetary Images & Stones (49 Images)",
    sql: "SELECT planet, image_index_in_planet AS idx, attributed_sage, recommended_stone_or_metal, iconography_en, agrippa_parallel_locator\\nFROM picatrix_planetary_images\\nORDER BY planet, idx LIMIT 30;"
  },
  {
    title: "06. [Picatrix & Hermes] 7 Planetary Petitions + 15 Behenian Hermes Latin Stars",
    sql: "SELECT b.star_index, b.traditional_name, h.hermes_star_name_latin, h.hermes_stone_latin, h.hermes_herb_latin, h.medieval_longitude_text\\nFROM behenian_fixed_stars b\\nJOIN behenian_hermes_latin_concordance h ON b.star_index = h.star_index\\nORDER BY b.star_index;"
  },
  {
    title: "07. [Solomon] 44 Pentacles + Book I/II Dual-Book Chapters & Gollancz Variants",
    sql: "SELECT manuscript_siglum, target_scope, book_number, chapter_or_pentacle, hebrew_or_latin_reading, comparison_note_en\\nFROM solomon_manuscript_variants\\nORDER BY variant_id LIMIT 30;"
  },
  {
    title: "08. [Solomon WLC Gematria] Psalms Verses Matching Sacred Gematria Values",
    sql: "SELECT v.osis_id, g.standard_total, g.word_count, v.consonantal_hebrew\\nFROM hebrew_verse_gematria g\\nJOIN hebrew_verses v ON g.osis_id = v.osis_id\\nWHERE v.book = 'Ps' AND g.standard_total IN (358, 541, 777, 888, 1000)\\nLIMIT 25;"
  },
  {
    title: "09. [Old Norse FTS5] Zoëga 1910 Closed-Corpus Full-Text Search (Victory / Protection)",
    sql: "SELECT l.lemma, l.pos, l.raw_definition_text\\nFROM old_norse_fts f\\nJOIN old_norse_lexicon l ON f.rowid = l.lemma_id\\nWHERE old_norse_fts MATCH 'victory OR protection OR rune'\\nLIMIT 25;"
  },
  {
    title: "10. [Old Norse Runic] 4 Rune Poems (77 Stanzas) & 1,500+ Three-Age Inscriptions",
    sql: "SELECT period_stratum, COUNT(*) AS inscriptions, ROUND(AVG(latitude), 2) AS avg_lat, ROUND(AVG(longitude), 2) AS avg_lon\\nFROM old_norse_runic_inscriptions\\nGROUP BY period_stratum\\nORDER BY inscriptions DESC;"
  },
  {
    title: "11. [Dee Enochian] 400 Watchtower Dual-Lineage Entities (1584 Dee vs GD)",
    sql: "SELECT quadrant, entity_rank, COUNT(*) AS cnt, GROUP_CONCAT(angelic_name, ', ') AS sample_names\\nFROM enochian_watchtower_hierarchy\\nGROUP BY quadrant, entity_rank\\nORDER BY quadrant, cnt ASC;"
  },
  {
    title: "12. [Dee Enochian] 91 Aethyr Governors & Classical Ptolemaic Geography + Loagaeth",
    sql: "SELECT g.aethyr_number, g.aethyr_name, g.governor_name, geo.classical_region_latin, geo.classical_region_en, geo.tribe_or_polity\\nFROM enochian_governors g\\nJOIN enochian_governor_geography_91 geo ON g.governor_id = geo.governor_id\\nORDER BY g.aethyr_number ASC, g.governor_index_in_aethyr ASC LIMIT 30;"
  },
  {
    title: "13. [Kabbalah] 64-Verse Sefer Yetzirah + 22 Three-Recension Letters & 72 Shem Names",
    sql: "SELECT chapter_number, COUNT(*) AS verses, MIN(hebrew_text) AS first_verse_hebrew\\nFROM kabbalah_sefer_yetzirah_verses\\nGROUP BY chapter_number\\nORDER BY chapter_number;"
  },
  {
    title: "14. [Medieval Geomancy] 128 GF(2)^4 Court Triads (Right + Left Witness -> Even Judge)",
    sql: "SELECT t.triad_id, rw.latin_name AS right_witness, lw.latin_name AS left_witness, j.latin_name AS judge, j.point_sum AS judge_pts, t.perfection_verdict, t.triad_synthesis_en\\nFROM geomancy_court_triads_128 t\\nJOIN geomancy_figures_16 rw ON t.right_witness_id = rw.figure_id\\nJOIN geomancy_figures_16 lw ON t.left_witness_id = lw.figure_id\\nJOIN geomancy_figures_16 j ON t.judge_figure_id = j.figure_id\\nORDER BY t.triad_id LIMIT 32;"
  },
  {
    title: "15. [Alchemy FTS5] Ruland 1612 & Sommerhoff 1701 Lexicon Full-Text Search (Antimonium)",
    sql: "SELECT entry_id, headword, witness_id, substr(definition, 1, 220) AS definition_excerpt\\nFROM alchemy_lexicon_fts\\nWHERE alchemy_lexicon_fts MATCH 'antimonium OR regulus'\\nLIMIT 25;"
  },
  {
    title: "16. [Alchemy Decknamen] Chymical Cover-Names -> Modern Chemical Formulas (Zero CC-BY-SA)",
    sql: "SELECT d.deckname_latin, d.deckname_en, d.deckname_zh, d.allegorical_domain, d.modern_formula_or_substance, s.char AS glyph, d.witness_id\\nFROM alchemy_decknamen_concordance d\\nLEFT JOIN alchemy_symbols_123 s ON d.symbol_id = s.symbol_id\\nORDER BY d.allegorical_domain, d.deckname_id;"
  },
  {
    title: "17. [Atalanta Fugiens 1618] 50 Emblems, 6-Line Latin Epigrams & 3-Voice Canon Fugues",
    sql: "SELECT emblem_number AS no, fugue_title_latin AS fuga, latin_motto, alchemical_stage, json_extract(fugue_spec_json, '$.canon_interval') AS canon_interval, page_1618\\nFROM alchemy_atalanta_emblems_50\\nORDER BY emblem_number;"
  },
  {
    title: "18. [PGM & Homeromanteion] 216 Homeric Dice Oracles + Coptic Magical Papyri",
    sql: "SELECT dice_code, epic_locus, greek_hexameter, english_butler_pd, oracle_guidance_zh\\nFROM pgm_homeromanteion_216\\nORDER BY throw_index ASC LIMIT 25;"
  }
];

let sqlJsModule = null;
let activeSqlDb = null;
let lastQueryExport = { columns: [], rows: [] };
let cachedTableMeta = [];
let sqlWorkbenchBooted = false;

const tabBtnDuctus = document.getElementById("tabBtnDuctus");
const tabBtnSql = document.getElementById("tabBtnSql");
const tabDuctus = document.getElementById("tabDuctus");
const tabSql = document.getElementById("tabSql");
const presetSelect = document.getElementById("sqlPresetSelect");
const sqlInput = document.getElementById("sqlInput");
const sqlResults = document.getElementById("sqlResults");
const sqlEngineBadge = document.getElementById("sqlEngineBadge");
const sqlTimingLabel = document.getElementById("sqlTimingLabel");
const sqlSchemaList = document.getElementById("sqlSchemaList");
const schemaFilterInput = document.getElementById("schemaFilterInput");

SQL_PRESETS.forEach((p, idx) => {
  const opt = document.createElement("option");
  opt.value = String(idx);
  opt.textContent = p.title;
  presetSelect.appendChild(opt);
});
sqlInput.value = SQL_PRESETS[0].sql;
presetSelect.addEventListener("change", () => {
  const p = SQL_PRESETS[Number(presetSelect.value)] || SQL_PRESETS[0];
  sqlInput.value = p.sql;
  if (activeSqlDb) executeReadOnlyQuery(sqlInput.value);
});

function switchTab(which) {
  const isSql = (which === "sql");
  tabBtnDuctus.classList.toggle("active", !isSql);
  tabBtnSql.classList.toggle("active", isSql);
  tabDuctus.classList.toggle("active", !isSql);
  tabSql.classList.toggle("active", isSql);
  if (!isSql) {
    resetView();
  } else if (!sqlWorkbenchBooted) {
    sqlWorkbenchBooted = true;
    bootSqlWasmWorkbench();
  }
}
tabBtnDuctus.onclick = () => switchTab("ductus");
tabBtnSql.onclick = () => switchTab("sql");

const FORBIDDEN_SQL_RE = /\\b(DROP|DELETE|UPDATE|INSERT|REPLACE|ALTER|CREATE|ATTACH|DETACH|VACUUM|REINDEX|SAVEPOINT|RELEASE|ROLLBACK|BEGIN|COMMIT)\\b/i;
const FORBIDDEN_PRAGMA_RE = /PRAGMA\\s+[a-zA-Z0-9_]*\\s*=|PRAGMA\\s+(writable_schema|journal_mode|locking_mode|synchronous|wal_checkpoint|optimize|incremental_vacuum)/i;

function assertReadOnlySql(rawSql) {
  const stripped = String(rawSql || "")
    .replace(/--[^\\n]*/g, " ")
    .replace(/\\/\\*[\\s\\S]*?\\*\\//g, " ")
    .replace(/'(?:''|[^'])*'/g, "''")
    .replace(/"(?:""|[^"])*"/g, '""')
    .trim();
  if (!stripped) {
    throw new Error("Empty SQL query. Enter a read-only SELECT / WITH / EXPLAIN / PRAGMA table_info query.");
  }
  if (FORBIDDEN_SQL_RE.test(stripped) || FORBIDDEN_PRAGMA_RE.test(stripped)) {
    throw new Error("Read-Only Canon Guard: mutating or DDL/transaction SQL commands (DROP, DELETE, UPDATE, INSERT, ALTER, CREATE, ATTACH, writable PRAGMA) are strictly prohibited.");
  }
  const stmts = stripped.split(";").map(s => s.trim()).filter(Boolean);
  for (const st of stmts) {
    if (!/^(SELECT|WITH|EXPLAIN|VALUES|PRAGMA)\\b/i.test(st)) {
      throw new Error("Read-Only Canon Guard: only SELECT, WITH ... SELECT, EXPLAIN, and read-only PRAGMA inspection statements are allowed.");
    }
  }
}

function ensureSqlJsReady() {
  if (sqlJsModule) return Promise.resolve(sqlJsModule);
  if (typeof window.initSqlJs !== "function") {
    return Promise.reject(new Error("Local wasm/sql-wasm.js runtime not loaded."));
  }
  return window.initSqlJs({ locateFile: file => "wasm/" + file }).then(SQL => {
    sqlJsModule = SQL;
    return SQL;
  });
}

function openDatabaseBuffer(uint8Arr, sourceLabel) {
  return ensureSqlJsReady().then(SQL => {
    if (activeSqlDb) {
      try { activeSqlDb.close(); } catch (e) {}
    }
    activeSqlDb = new SQL.Database(uint8Arr);
    const tblRes = activeSqlDb.exec("SELECT name, type FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY name;");
    const rows = (tblRes[0] && tblRes[0].values) ? tblRes[0].values : [];
    cachedTableMeta = rows.map(([tname, ttype]) => {
      let cnt = 0;
      let cols = [];
      try {
        const cRes = activeSqlDb.exec(`SELECT COUNT(*) FROM "${tname.replace(/"/g, '""')}";`);
        cnt = (cRes[0] && cRes[0].values && cRes[0].values[0]) ? Number(cRes[0].values[0][0]) : 0;
        const pRes = activeSqlDb.exec(`PRAGMA table_info("${tname.replace(/"/g, '""')}");`);
        if (pRes[0] && pRes[0].values) {
          cols = pRes[0].values.map(r => `${r[1]} (${r[2] || "ANY"}${r[5] ? ", PK" : ""})`);
        }
      } catch (e) {}
      return { name: String(tname), type: String(ttype), count: cnt, cols };
    });
    const mb = (uint8Arr.byteLength / (1024 * 1024)).toFixed(2);
    sqlEngineBadge.innerHTML = `<span class="badge">SQLite-WASM Ready (Read-Only)</span> <span style="color:var(--muted);margin-left:6px">${escHtml(sourceLabel)} · ${mb} MiB · ${cachedTableMeta.length} tables/FTS</span>`;
    renderSchemaBrowser();
    executeReadOnlyQuery(sqlInput.value);
  });
}

function renderSchemaBrowser() {
  const q = schemaFilterInput.value.trim().toLowerCase();
  sqlSchemaList.innerHTML = "";
  const matched = cachedTableMeta.filter(t => !q || t.name.toLowerCase().includes(q) || t.cols.some(c => c.toLowerCase().includes(q)));
  for (const t of matched) {
    const card = document.createElement("div");
    card.className = "tbl-card";
    const hdr = document.createElement("div");
    hdr.className = "tbl-hdr";
    hdr.innerHTML = `<span>${escHtml(t.name)}</span><span style="color:var(--accent)">${t.count.toLocaleString()}</span>`;
    const colsDiv = document.createElement("div");
    colsDiv.className = "tbl-cols";
    colsDiv.innerHTML = (t.cols.length ? t.cols.map(c => `<div>• ${escHtml(c)}</div>`).join("") : "<div>(Virtual FTS5 table)</div>") +
      `<div style="margin-top:5px"><button class="sql-btn" style="font-size:10.5px;padding:2px 7px">Preview Top 50 Rows</button></div>`;
    hdr.onclick = () => card.classList.toggle("open");
    colsDiv.querySelector("button").onclick = (ev) => {
      ev.stopPropagation();
      sqlInput.value = `SELECT * FROM "${t.name.replace(/"/g, '""')}" LIMIT 50;`;
      executeReadOnlyQuery(sqlInput.value);
    };
    card.appendChild(hdr);
    card.appendChild(colsDiv);
    sqlSchemaList.appendChild(card);
  }
}
schemaFilterInput.addEventListener("input", renderSchemaBrowser);

function executeReadOnlyQuery(queryText) {
  if (!activeSqlDb) {
    sqlResults.innerHTML = `<div class="note-box" style="color:var(--accent)">Database buffer not loaded yet. When opened via local <code>file://</code>, select or drop <code>dist/canon.sqlite</code> in the top-left panel.</div>`;
    return;
  }
  const t0 = performance.now();
  try {
    assertReadOnlySql(queryText);
    const res = activeSqlDb.exec(queryText);
    const dtMs = (performance.now() - t0).toFixed(2);
    if (!res || res.length === 0) {
      lastQueryExport = { columns: [], rows: [] };
      sqlTimingLabel.textContent = `0 rows · ${dtMs} ms`;
      sqlResults.innerHTML = `<div class="note-box">Query executed cleanly in ${dtMs} ms (0 rows returned).</div>`;
      return;
    }
    const first = res[res.length - 1];
    const cols = first.columns || [];
    const vals = first.values || [];
    lastQueryExport = { columns: cols, rows: vals };
    sqlTimingLabel.textContent = `${vals.length.toLocaleString()} rows · ${dtMs} ms`;

    const cap = Math.min(vals.length, 500);
    let html = `<table class="res-tbl"><thead><tr>${cols.map(c => `<th>${escHtml(c)}</th>`).join("")}</tr></thead><tbody>`;
    for (let i = 0; i < cap; i++) {
      const row = vals[i];
      html += `<tr>${row.map(v => `<td>${v === null ? '<span style="color:var(--muted)">NULL</span>' : escHtml(v)}</td>`).join("")}</tr>`;
    }
    html += `</tbody></table>`;
    if (vals.length > cap) {
      html = `<div style="margin-bottom:6px;color:var(--accent);font-size:11.5px">Showing first ${cap} of ${vals.length.toLocaleString()} rows (use Export JSON / CSV for full result set).</div>` + html;
    }
    sqlResults.innerHTML = html;
  } catch (err) {
    const dtMs = (performance.now() - t0).toFixed(2);
    sqlTimingLabel.textContent = `Blocked / Error · ${dtMs} ms`;
    sqlResults.innerHTML = `<div class="note-box" style="border-color:var(--crimson);color:#FFB3BC">${escHtml(err && err.message ? err.message : String(err))}</div>`;
  }
}

document.getElementById("runSqlBtn").onclick = () => executeReadOnlyQuery(sqlInput.value);
sqlInput.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
    e.preventDefault();
    executeReadOnlyQuery(sqlInput.value);
  }
});

function triggerDownload(filename, mime, content) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(url); a.remove(); }, 250);
}

document.getElementById("exportJsonBtn").onclick = () => {
  const objs = lastQueryExport.rows.map(r => {
    const o = {};
    lastQueryExport.columns.forEach((c, i) => { o[c] = r[i]; });
    return o;
  });
  triggerDownload("hermetic-canon-query.json", "application/json;charset=utf-8", JSON.stringify(objs, null, 2) + "\\n");
};

document.getElementById("exportCsvBtn").onclick = () => {
  if (!lastQueryExport.columns.length) return;
  const escCsv = (v) => {
    if (v === null || v === undefined) return "";
    const s = String(v);
    return /[",\\n\\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const lines = [lastQueryExport.columns.map(escCsv).join(",")];
  for (const r of lastQueryExport.rows) {
    lines.push(r.map(escCsv).join(","));
  }
  triggerDownload("hermetic-canon-query.csv", "text/csv;charset=utf-8", lines.join("\\n") + "\\n");
};

function handleLocalDbFile(file) {
  if (!file) return;
  sqlEngineBadge.innerHTML = `<span class="badge warn">Reading ${escHtml(file.name)}...</span>`;
  const reader = new FileReader();
  reader.onload = () => {
    const arr = new Uint8Array(reader.result);
    openDatabaseBuffer(arr, `Local file: ${file.name}`).catch(err => {
      sqlEngineBadge.innerHTML = `<span class="badge err">DB Load Error</span> <span style="color:var(--crimson)">${escHtml(err.message || err)}</span>`;
    });
  };
  reader.readAsArrayBuffer(file);
}

document.getElementById("sqlFileInput").addEventListener("change", (e) => {
  if (e.target.files && e.target.files[0]) handleLocalDbFile(e.target.files[0]);
});
const dropzoneEl = document.getElementById("sqlDropzone");
dropzoneEl.addEventListener("dragover", (e) => { e.preventDefault(); dropzoneEl.classList.add("dragover"); });
dropzoneEl.addEventListener("dragleave", () => dropzoneEl.classList.remove("dragover"));
dropzoneEl.addEventListener("drop", (e) => {
  e.preventDefault();
  dropzoneEl.classList.remove("dragover");
  if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]) {
    handleLocalDbFile(e.dataTransfer.files[0]);
  }
});

function bootSqlWasmWorkbench() {
  ensureSqlJsReady().then(() => {
    if (window.location.protocol === "file:") {
      sqlEngineBadge.innerHTML = `<span class="badge warn">WASM Engine Ready (file:// Mode)</span> <span style="color:var(--muted);margin-left:6px">Pick or drag-and-drop local <code>canon.sqlite</code> in the top-left box.</span>`;
      sqlSchemaList.innerHTML = `<div class="kv" style="padding:8px;color:var(--muted)">Browser <code>file://</code> security blocks automatic sibling binary fetch. Drop or select <code>dist/canon.sqlite</code> above for instant zero-network 68-table SQL &amp; FTS5 querying.</div>`;
      return;
    }
    const candidates = ["./db/canon.sqlite3", "../canon.sqlite"];
    const tryNext = (idx) => {
      if (idx >= candidates.length) {
        sqlEngineBadge.innerHTML = `<span class="badge warn">WASM Engine Ready</span> <span style="color:var(--muted);margin-left:6px">No bundled DB at ./db/canon.sqlite3; drop local canon.sqlite on the left.</span>`;
        sqlSchemaList.innerHTML = `<div class="kv" style="padding:8px;color:var(--muted)">Select or drag-and-drop <code>canon.sqlite</code> in the box above to browse all 68 tables.</div>`;
        return;
      }
      const url = candidates[idx];
      sqlEngineBadge.innerHTML = `<span class="badge warn">Fetching ${escHtml(url)}...</span>`;
      fetch(url)
        .then(r => { if (!r.ok) throw new Error("HTTP " + r.status); return r.arrayBuffer(); })
        .then(buf => openDatabaseBuffer(new Uint8Array(buf), url))
        .catch(() => tryNext(idx + 1));
    };
    tryNext(0);
  }).catch(err => {
    sqlEngineBadge.innerHTML = `<span class="badge err">WASM Init Error</span> <span style="color:var(--crimson)">${escHtml(err.message || err)}</span>`;
  });
}
</script>
</body>
</html>
"""


def _stage_vendored_wasm_runtime(out_dir: Path) -> dict[str, Any]:
    """Verify vendored MIT sql.js runtime in assets/wasm/ against SHA-256 manifest and copy 3 runtime files to <out_dir>/wasm/."""
    wasm_src = ROOT / "assets" / "wasm"
    manifest_src = wasm_src / "manifest_sha256.json"
    if not manifest_src.is_file():
        raise FileNotFoundError(f"Missing vendored SQLite-WASM manifest: {manifest_src}")

    manifest_data = json.loads(manifest_src.read_text(encoding="utf-8"))
    total_bytes = sum(f.stat().st_size for f in wasm_src.iterdir() if f.is_file())
    if total_bytes > int(1.2 * 1024 * 1024):
        raise RuntimeError(f"assets/wasm/ exceeds 1.2 MiB budget: {total_bytes:,} B")

    file_records: dict[str, dict[str, Any]] = {}
    for fname, entry in manifest_data.get("files", {}).items():
        fpath = wasm_src / fname
        if not fpath.is_file():
            raise FileNotFoundError(f"Missing vendored WASM asset: {fpath}")
        actual_sha = hashlib.sha256(fpath.read_bytes()).hexdigest()
        if actual_sha != entry["sha256"]:
            raise RuntimeError(f"SHA-256 mismatch on assets/wasm/{fname}: expected {entry['sha256']}, got {actual_sha}")
        file_records[fname] = {"size_bytes": fpath.stat().st_size, "sha256": actual_sha}

    wasm_dst = out_dir / "wasm"
    wasm_dst.mkdir(parents=True, exist_ok=True)
    for old_f in list(wasm_dst.iterdir()):
        if old_f.is_file():
            old_f.unlink()

    for fname in ("sql-wasm.js", "sql-wasm.wasm"):
        shutil.copyfile(wasm_src / fname, wasm_dst / fname)

    # Emit URL-free runtime manifest into <out_dir>/wasm/manifest_sha256.json (strictly 3 files in wasm/)
    insp_wasm_manifest = {
        "schema_version": "6.0.0",
        "package": manifest_data.get("package", "sql.js"),
        "version": manifest_data.get("version", "1.13.0"),
        "license": manifest_data.get("license", "MIT"),
        "files": {
            "sql-wasm.js": file_records["sql-wasm.js"],
            "sql-wasm.wasm": file_records["sql-wasm.wasm"],
        },
    }
    wm_bytes = (json.dumps(insp_wasm_manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    (wasm_dst / "manifest_sha256.json").write_bytes(wm_bytes)
    return {
        "wasm_dir": str(wasm_dst),
        "wasm_file_count": 3,
        "wasm_manifest_sha256": hashlib.sha256(wm_bytes).hexdigest(),
    }


def _export_bundled_wasm_sqlite(sqlite_path: Path, out_dir: Path) -> dict[str, Any]:
    """Create a read-only-optimized single-file SQLite copy (<out_dir>/db/canon.sqlite3, page_size=4096, journal_mode=DELETE, VACUUM)."""
    db_dir = out_dir / "db"
    db_dir.mkdir(parents=True, exist_ok=True)
    for old_f in list(db_dir.iterdir()):
        if old_f.is_file():
            old_f.unlink()

    dst_db = db_dir / "canon.sqlite3"
    src_conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    dst_conn = sqlite3.connect(dst_db)
    try:
        src_conn.backup(dst_conn)
    finally:
        src_conn.close()

    try:
        dst_conn.execute("PRAGMA journal_mode = DELETE;")
        dst_conn.execute("PRAGMA page_size = 4096;")
        dst_conn.execute("VACUUM;")
        chk = dst_conn.execute("PRAGMA integrity_check;").fetchone()[0]
        if chk != "ok":
            raise RuntimeError(f"Bundled WASM SQLite integrity_check failed: {chk}")
        tbls = [
            r[0]
            for r in dst_conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '%_fts%' ORDER BY name"
            ).fetchall()
        ]
        counts = {t: dst_conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tbls}
    finally:
        dst_conn.close()

    db_bytes = dst_db.read_bytes()
    db_sha = hashlib.sha256(db_bytes).hexdigest()
    db_manifest = {
        "schema_version": "6.0.0",
        "filename": "canon.sqlite3",
        "size_bytes": len(db_bytes),
        "sha256": db_sha,
        "page_size": 4096,
        "journal_mode": "DELETE",
        "core_table_count": len(tbls),
        "table_row_counts": counts,
    }
    (db_dir / "db_manifest.json").write_text(
        json.dumps(db_manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return {
        "bundled_db_path": str(dst_db),
        "bundled_db_size_bytes": len(db_bytes),
        "bundled_db_sha256": db_sha,
        "core_table_count": len(tbls),
    }


def build_static_inspector(
    sqlite_path: Path,
    svg_dir: Path,
    out_html: Path,
    bundle_wasm_db: bool = False,
) -> dict[str, Any]:
    items = collect_inspector_items(sqlite_path, svg_dir)
    if len(items) != 100:
        raise RuntimeError(
            f"期望 100 枚全 9 体系图鉴实体（44 所罗门 + 1 真神之印 + 15 贝赫尼 + 9 七王论 + 7 阿格里帕 + 3 卢恩 + 2 卡巴拉 + 3 土占 + 4 炼金 + 12 PGM），实际为 {len(items)}"
        )

    out_dir = out_html.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    strokes_dir = out_dir / "strokes"
    strokes_dir.mkdir(parents=True, exist_ok=True)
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
        "schema_version": "6.0.0",
        "entity_count": len(items),
        "shard_file_count": len(shard_hashes),
        "total_strokes": total_strokes_all,
        "files": dict(sorted(shard_hashes.items())),
    }
    manifest_path = strokes_dir / "manifest_sha256.json"
    manifest_bytes = (json.dumps(manifest_obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    manifest_path.write_bytes(manifest_bytes)
    manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()

    wasm_info = _stage_vendored_wasm_runtime(out_dir)

    bundled_db_info: dict[str, Any] | None = None
    db_subdir = out_dir / "db"
    if bundle_wasm_db:
        bundled_db_info = _export_bundled_wasm_sqlite(sqlite_path, out_dir)
    elif db_subdir.exists():
        shutil.rmtree(db_subdir)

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
        "wasm_file_count": wasm_info["wasm_file_count"],
        "total_inspector_files": 1 + (len(shard_hashes) + 1) + wasm_info["wasm_file_count"] + (2 if bundle_wasm_db else 0),
        "total_strokes": total_strokes_all,
        "strokes_manifest_sha256": manifest_sha,
        "wasm_manifest_sha256": wasm_info["wasm_manifest_sha256"],
        "bundled_db": bundled_db_info,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build zero-CDN offline interactive provenance, ritual ductus & SQLite-WASM 68-table workbench (v6.0.0)"
    )
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--svg-dir", type=Path, default=DEFAULT_SVG_DIR)
    parser.add_argument("--out-html", type=Path, default=DEFAULT_OUT_HTML)
    parser.add_argument(
        "--bundle-wasm-db",
        action="store_true",
        help="Export VACUUMed read-only db/canon.sqlite3 + db/db_manifest.json alongside index.html for GitHub Pages static deployment",
    )
    args = parser.parse_args()
    res = build_static_inspector(
        args.sqlite,
        args.svg_dir,
        args.out_html,
        bundle_wasm_db=args.bundle_wasm_db,
    )
    db_msg = (
        f", bundled_db={res['bundled_db']['bundled_db_size_bytes']:,} B"
        if res["bundled_db"]
        else ""
    )
    print(
        f"[OK] Offline Inspector & SQLite-WASM Workbench -> {res['out_html']} "
        f"({res['item_count']} items, {res['total_inspector_files']} files, {res['size_bytes']:,} B, "
        f"sha256={res['sha256'][:16]}..., strokes={res['shard_file_count']} files / {res['total_strokes']} total strokes, "
        f"wasm={res['wasm_file_count']} files{db_msg})"
    )


if __name__ == "__main__":
    main()
