#!/usr/bin/env python3
"""
确定性希腊/科普特魔法纸莎草（PGM）矢量图版与单线笔顺渲染器（pgm_ancient_papyri，v5.0.0 / 2.0.0）。

支持 12 幅标准 PGM 原典图版 + 1 种自定义圣名图形阵（custom_schema）：
  1. pterygoma_ablanathanalba      -> pgm:schema:pterygoma_ablanathanalba
  2. pterygoma_akrammachamari      -> pgm:schema:pterygoma_akrammachamari
  3. vowel_square_7x7              -> pgm:schema:vowel_square_7x7
  4. botrydon_iao                  -> pgm:schema:botrydon_iao
  5. ouroboros_59_palindrome       -> pgm:schema:ouroboros_59_palindrome
  6. stele_akephalos_pgm_v         -> pgm:stele:akephalos_pgm_v
  7. charakteres_pgm_i_apollo      -> pgm:charakteres:pgm_i_apollo
  8. charakteres_pgm_iv_mithras    -> pgm:charakteres:pgm_iv_mithras
  9. charakteres_pgm_vii_homeromanteion -> pgm:charakteres:pgm_vii_homeromanteion
  10. charakteres_pgm_xii_ouroboros_ring -> pgm:charakteres:pgm_xii_ouroboros_ring
  11. charakteres_pgm_xiii_monad_ogdoad  -> pgm:charakteres:pgm_xiii_monad_ogdoad
  12. charakteres_table_24_reference     -> pgm:charakteres:table_24_reference
  + custom_schema                  -> pgm:schema:custom (任意希腊魔词 + 5 种 Schēma 阵型)

特性：
  - SVG 几何与 Stroke-IR 100% 同源：全部希腊碑铭字母（含古数符 Ϛ/Ϙ/Ϡ）、24 枚环端符号（Charakteres）与衔尾蛇环
    均由 GREEK_27_DUCTUS / PGM_CHARAKTERES_DUCTUS / layout_ouroboros_ring 生成纯 <path>（M/L/Q/C/Z），绝无 .notdef 豆腐块；
  - outline_text=True 时复用锁存 EBGaramond / JetBrainsMono 转曲标题与注记，零 <text> 节点；
  - 无 uharfbuzz 环境下自动优雅降级为标准 <text> 模式；
  - 完整支持 emit_stroke_ir=True 与 compile_pgm_stroke_program()，通过 validate_stroke_program() 强校验。
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import re
import sys
import tempfile
import textwrap
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as _xml_escape
def escape(s: str) -> str:
    return _xml_escape(str(s), {'"': '&quot;'})

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp_server.engines.pgm_greek_ductus import (
    PGM_CHARAKTERES_DUCTUS,
    layout_greek_epigraphic_arc,
    layout_greek_epigraphic_word,
    layout_ouroboros_ring,
    layout_pgm_charakter,
    resolve_pgm_charakter_id,
)
from mcp_server.greek_isopsephy import (
    compute_greek_isopsephy,
    generate_pgm_schema_grid,
    normalize_greek_epigraphic,
)

_DEFAULT_BASE_DIR = ROOT if (ROOT / "pyproject.toml").is_file() else Path.cwd()
DEFAULT_SQLITE = _DEFAULT_BASE_DIR / "dist" / "canon.sqlite"
DEFAULT_OUT_DIR = ROOT / "dist" / "svg_pgm"

STANDARD_12_DIAGRAMS: tuple[str, ...] = (
    "pterygoma_ablanathanalba",
    "pterygoma_akrammachamari",
    "vowel_square_7x7",
    "botrydon_iao",
    "ouroboros_59_palindrome",
    "stele_akephalos_pgm_v",
    "charakteres_pgm_i_apollo",
    "charakteres_pgm_iv_mithras",
    "charakteres_pgm_vii_homeromanteion",
    "charakteres_pgm_xii_ouroboros_ring",
    "charakteres_pgm_xiii_monad_ogdoad",
    "charakteres_table_24_reference",
)

DIAGRAM_ENTITY_MAP: dict[str, str] = {
    "pterygoma_ablanathanalba": "pgm:schema:pterygoma_ablanathanalba",
    "pterygoma_akrammachamari": "pgm:schema:pterygoma_akrammachamari",
    "vowel_square_7x7": "pgm:schema:vowel_square_7x7",
    "botrydon_iao": "pgm:schema:botrydon_iao",
    "ouroboros_59_palindrome": "pgm:schema:ouroboros_59_palindrome",
    "stele_akephalos_pgm_v": "pgm:stele:akephalos_pgm_v",
    "charakteres_pgm_i_apollo": "pgm:charakteres:pgm_i_apollo",
    "charakteres_pgm_iv_mithras": "pgm:charakteres:pgm_iv_mithras",
    "charakteres_pgm_vii_homeromanteion": "pgm:charakteres:pgm_vii_homeromanteion",
    "charakteres_pgm_xii_ouroboros_ring": "pgm:charakteres:pgm_xii_ouroboros_ring",
    "charakteres_pgm_xiii_monad_ogdoad": "pgm:charakteres:pgm_xiii_monad_ogdoad",
    "charakteres_table_24_reference": "pgm:charakteres:table_24_reference",
    "custom_schema": "pgm:schema:custom",
}

ENTITY_DIAGRAM_MAP: dict[str, str] = {v: k for k, v in DIAGRAM_ENTITY_MAP.items()}

DIAGRAM_METADATA: dict[str, dict[str, str]] = {
    "pterygoma_ablanathanalba": {
        "title": "PGM SCHĒMA — PTERYGŌMA OF ABLANATHANALBA",
        "subtitle": "LEFT-DIMINISHING WING PALINDROME (13 ROWS | ISOPSEPHY = 179) | PGM XIXa / IV",
        "witness_id": "idp_dclp_pgm_epidoc",
        "locator": "PGM XIXa.1-54 & PGM IV (DCLP CC-BY-3.0)",
        "purpose": "Apotropaic wing-diminishing palindrome (ΑΒΛΑΝΑΘΑΝΑΛΒΑ, Milesian value 179) shrinking row by row until the evil or fever vanishes.",
    },
    "pterygoma_akrammachamari": {
        "title": "PGM SCHĒMA — PTERYGŌMA OF AKRAMMACHAMARI",
        "subtitle": "RIGHT-TRUNCATING WING FORMATION (13 ROWS | ISOPSEPHY = 915) | PGM VII.396-404",
        "witness_id": "idp_dclp_pgm_epidoc",
        "locator": "PGM VII.396-404 (P.Lond. I 121 col. XI, TM 60204)",
        "purpose": "Right-truncating solar-angelic wing formation (ΑΚΡΑΜΜΑΧΑΜΑΡΙ, Milesian value 915) engraved on lead or papyrus phylacteries.",
    },
    "vowel_square_7x7": {
        "title": "PGM XIII — SEVEN-VOWEL CYCLIC SQUARE (7x7)",
        "subtitle": "PLANETARY HEPTAD VOWEL MATRIX (ΑΕΗΙΟΥΩ | ROW ISOPSEPHY = 1326) | LEIDEN J 395",
        "witness_id": "idp_dclp_pgm_epidoc",
        "locator": "PGM XIII.734-1077 (Leiden P.Lugd.Bat. J 395, TM 64446)",
        "purpose": "Cyclic 7x7 cosmic vowel square of the seven planetary spheres inscribed on natron or clean papyrus in the Eighth Book of Moses.",
    },
    "botrydon_iao": {
        "title": "PGM V / VII — BOTRYDÓN GRAPE-CLUSTER & IAŌ TRIAD",
        "subtitle": "SYMMETRIC CLUSTER FORMATION (ΑΕΗΙΟΥΩ + ΙΑΩ = 811) | BL PAPYRUS 46",
        "witness_id": "kenyon_1893_british_museum_papyri",
        "locator": "PGM V.304-369 / Kenyon 1893 p. 76 (P.Lond. I 46, PD)",
        "purpose": "Heart-shaped grape-cluster (Botrydón) vowel formation crowned by ΙΑΩ (811) for solar-oracular phylacteries and ring consecration.",
    },
    "ouroboros_59_palindrome": {
        "title": "PGM I / IV — 59-LETTER SOLAR OUROBOROS PALINDROME",
        "subtitle": "ΙΑΕΩΒΑΦΡΕΝΕΜΟΥΝΟΘΙΛΑΡΙΚΡΙΦΙΑΕΥΕΑΙΦΙΡΚΙΡΑΛΙΘΟΝΥΟΜΕΝΕΡΦΑΒΩΕΑΙ (= 6230)",
        "witness_id": "idp_dclp_pgm_epidoc",
        "locator": "PGM I.262-347 & PGM IV.1227 (TM 88396 / TM 64343)",
        "purpose": "Fifty-nine-letter solar logos palindrome encircled by the tail-biting Ouroboros serpent and crowned with ΑΒΡΑΣΑΞ (365) and ΙΑΩ (811).",
    },
    "stele_akephalos_pgm_v": {
        "title": "PGM V.96-172 — STELE OF JEU THE HIEROGLYPHIST (AKEPHALOS)",
        "subtitle": "LONDON BL PAPYRUS 46 (P.LOND. I 46) | KENYON 1893 PL. XLII SCHEMATIC DIAGRAM",
        "witness_id": "kenyon_1893_british_museum_papyri",
        "locator": "PGM V.96-172 / Kenyon 1893 pp. 68-70 pl. XLII (PD)",
        "purpose": "Diagrammatic headless figure (Akephalos) from British Library Papyrus 46 bearing ΙΑΩ, ΣΑΒΑΩΘ, ΑΡΒΑΘΙΑΩ, and flanking ring-signs.",
    },
    "charakteres_pgm_i_apollo": {
        "title": "PGM I.262-347 — DELPHIC APOLLO LAUREL SEAL & CHARAKTERES",
        "subtitle": "BERLIN P. 5025 (TM 88396) | 4 ATTESTED RING-TIPPED APOLLONIAN SIGNS",
        "witness_id": "idp_dclp_pgm_epidoc",
        "locator": "PGM I.262-347 (P.Berol. inv. 5025 col. V, TM 88396)",
        "purpose": "Four ring-tipped Charakteres and seven-vowel seal inscribed on a seven-leafed laurel branch for Delphic Apollo tripod divination.",
    },
    "charakteres_pgm_iv_mithras": {
        "title": "PGM IV.475-829 — PARIS CODEX MITHRAS & LYCHNOMANCY SEALS",
        "subtitle": "PARIS BNF SUPPL. GREC 574 (TM 64343) | ΜΕΙΘΡΑΣ = 365 & 4 CHARAKTERES",
        "witness_id": "idp_dclp_pgm_epidoc",
        "locator": "PGM IV.475-829 & 930-1114 (Paris Suppl. grec 574, TM 64343)",
        "purpose": "Helios-Mithras solar-year seal (ΜΕΙΘΡΑΣ = 365) with four attested Paris Codex ring-tipped Charakteres.",
    },
    "charakteres_pgm_vii_homeromanteion": {
        "title": "PGM VII — HOMEROMANTEION & LEAD LAMELLA CHARAKTERES",
        "subtitle": "LONDON BL PAPYRUS 121 (P.LOND. I 121, TM 60204) | 4 RING-TIPPED SIGNS",
        "witness_id": "idp_dclp_pgm_epidoc",
        "locator": "PGM VII.1-148, 396-404, 579-590 (P.Lond. I 121, TM 60204)",
        "purpose": "Four attested Charakteres from British Library Papyrus 121 sealing the Homeric oracle, cold-water lead tablet, and tin phylactery.",
    },
    "charakteres_pgm_xii_ouroboros_ring": {
        "title": "PGM XII.201-269 — LEIDEN HELIOTROPE OUROBOROS RING",
        "subtitle": "LEIDEN P.LUGD.BAT. J 384 (TM 55954) | OUROBOROS & AGATHODAIMON CHARAKTERES",
        "witness_id": "idp_dclp_pgm_epidoc",
        "locator": "PGM XII.201-350 (Leiden P.Lugd.Bat. J 384 cols. VII-IX, TM 55954)",
        "purpose": "Consecrated heliotrope ring gem diagram from Leiden J 384 encircling Leiden Charakteres and ΧΝΟΥΒΙΣ ΑΒΡΑΣΑΞ ΙΑΩ.",
    },
    "charakteres_pgm_xiii_monad_ogdoad": {
        "title": "PGM XIII — EIGHTH BOOK OF MOSES (MONAD & OGDOAD)",
        "subtitle": "LEIDEN P.LUGD.BAT. J 395 (TM 64446) | NATRON TABLET & OGDOAD CHARAKTERES",
        "witness_id": "idp_dclp_pgm_epidoc",
        "locator": "PGM XIII.1-646 & 734-1077 (Leiden P.Lugd.Bat. J 395, TM 64446)",
        "purpose": "Square natron tablet and eightfold Ogdoad sphere diagram with Leiden J 395 Charakteres and ΒΑΙΝΧΩΩΩΧ (3663).",
    },
    "charakteres_table_24_reference": {
        "title": "PGM CHARAKTERES CORPUS — 24 ATTESTED RING-TIPPED SIGNS",
        "subtitle": "PGM I / IV / V / VII / XII / XIII / XXXVI | SINGLE-LINE DUCTUS REFERENCE",
        "witness_id": "idp_dclp_pgm_epidoc",
        "locator": "PGM I, IV, V, VII, XII, XIII, XXXVI (DCLP CC-BY-3.0 & Kenyon 1893 PD)",
        "purpose": "Complete 24-sign corpus of attested Graeco-Egyptian ring-tipped magical signs (Charakteres) with stem and ringlet Ductus.",
    },
    "custom_schema": {
        "title": "PGM CUSTOM VOCES MAGICAE & SCHĒMA FORMATION",
        "subtitle": "DETERMINISTIC MILESIAN ISOPSEPHY & SINGLE-LINE EPIGRAPHIC DUCTUS",
        "witness_id": "idp_dclp_pgm_epidoc",
        "locator": "PGM Schēmata Tradition (DCLP EpiDoc CC-BY-3.0)",
        "purpose": "Custom Graeco-Egyptian Schēma generated from verified Greek epigraphic formula and optional ring-tipped Charakteres.",
    },
}

_HOMEROMANTEION_ENTITY_RE = re.compile(r"^pgm:homeromanteion:([1-6])_([1-6])_([1-6])$")
_DICE_PIP_OFFSETS: dict[int, tuple[tuple[float, float], ...]] = {
    1: ((0.0, 0.0),),
    2: ((-0.46, -0.46), (0.46, 0.46)),
    3: ((-0.46, -0.46), (0.0, 0.0), (0.46, 0.46)),
    4: ((-0.46, -0.46), (0.46, -0.46), (-0.46, 0.46), (0.46, 0.46)),
    5: ((-0.46, -0.46), (0.46, -0.46), (0.0, 0.0), (-0.46, 0.46), (0.46, 0.46)),
    6: ((-0.46, -0.50), (0.46, -0.50), (-0.46, 0.0), (0.46, 0.0), (-0.46, 0.50), (0.46, 0.50)),
}
_MILESIAN_DIE_UPPER: dict[int, str] = {1: "Α", 2: "Β", 3: "Γ", 4: "Δ", 5: "Ε", 6: "Ϛ"}

def parse_homeromanteion_entity_id(val: str) -> tuple[int, int, int] | None:
    if not isinstance(val, str):
        return None
    m = _HOMEROMANTEION_ENTITY_RE.match(val.strip())
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))

PAL59_FORMULA = "ΙΑΕΩΒΑΦΡΕΝΕΜΟΥΝΟΘΙΛΑΡΙΚΡΙΦΙΑΕΥΕΑΙΦΙΡΚΙΡΑΛΙΘΟΝΥΟΜΕΝΕΡΦΑΒΩΕΑΙ"


def _circle_cubic_path(cx: float, cy: float, r: float) -> tuple[str, list[float], list[float]]:
    k = 0.5522847498 * r
    x0, y0 = round(cx + r, 2), round(cy, 2)
    d = (
        f"M {x0:.2f} {y0:.2f} "
        f"C {cx + r:.2f} {cy + k:.2f} {cx + k:.2f} {cy + r:.2f} {cx:.2f} {cy + r:.2f} "
        f"C {cx - k:.2f} {cy + r:.2f} {cx - r:.2f} {cy + k:.2f} {cx - r:.2f} {cy:.2f} "
        f"C {cx - r:.2f} {cy - k:.2f} {cx - k:.2f} {cy - r:.2f} {cx:.2f} {cy - r:.2f} "
        f"C {cx + k:.2f} {cy - r:.2f} {cx + r:.2f} {cy - k:.2f} {x0:.2f} {y0:.2f} Z"
    )
    return d, [x0, y0], [x0, y0]


def _rect_strokes(x: float, y: float, w: float, h: float) -> list[tuple[str, list[float], list[float]]]:
    x2, y2 = round(x + w, 2), round(y + h, 2)
    x, y = round(x, 2), round(y, 2)
    return [
        (f"M {x:.2f} {y:.2f} L {x2:.2f} {y:.2f}", [x, y], [x2, y]),
        (f"M {x2:.2f} {y:.2f} L {x2:.2f} {y2:.2f}", [x2, y], [x2, y2]),
        (f"M {x2:.2f} {y2:.2f} L {x:.2f} {y2:.2f}", [x2, y2], [x, y2]),
        (f"M {x:.2f} {y2:.2f} L {x:.2f} {y:.2f}", [x, y2], [x, y]),
    ]


def resolve_pgm_diagram_type(diagram_or_entity: str) -> str:
    if isinstance(diagram_or_entity, bool) or not isinstance(diagram_or_entity, str):
        raise ValueError(f"Invalid PGM diagram identifier: {diagram_or_entity!r}")
    s = diagram_or_entity.strip()
    if s in DIAGRAM_ENTITY_MAP:
        return s
    if s in ENTITY_DIAGRAM_MAP:
        return ENTITY_DIAGRAM_MAP[s]
    raise ValueError(f"Unsupported PGM diagram_type or entity_id: {diagram_or_entity!r}")


def _build_layout_plan(
    diagram_type: str,
    custom_voces: str | None = None,
    custom_schema_kind: str = "pterygoma_triangle",
    custom_charakter_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Single source of truth for both PGM SVG rendering and Ritual Stroke-IR compilation."""
    dtype = resolve_pgm_diagram_type(diagram_type)
    rects: list[tuple[float, float, float, float, str]] = []
    circles: list[tuple[float, float, float, str]] = []
    lines: list[tuple[float, float, float, float, str]] = []
    ouroboros_rings: list[tuple[float, float, float, float]] = []
    greek_words: list[dict[str, Any]] = []
    greek_arcs: list[dict[str, Any]] = []
    charakter_placements: list[dict[str, Any]] = []
    cell_labels: list[tuple[str, float, float, float]] = []

    def _add_wing_rows(rows: list[str], align: str, y_top: float, y_bot: float, max_font: float = 22.0) -> None:
        n_rows = len(rows)
        max_len = max(len(r) for r in rows)
        fsize = min(max_font, 480.0 / max(max_len * 0.96, 1.0), (y_bot - y_top) / max(n_rows * 1.18, 1.0))
        step_x = fsize * 0.94
        full_w = (max_len - 1) * step_x
        dy = (y_bot - y_top) / max(n_rows - 1, 1)
        for r_idx, row_txt in enumerate(rows):
            ry = round(y_top + r_idx * dy, 2)
            row_w = (len(row_txt) - 1) * step_x
            if align == "left":
                rcx = round((400.0 - 0.5 * full_w) + 0.5 * row_w, 2)
            elif align == "right":
                rcx = round((400.0 + 0.5 * full_w) - 0.5 * row_w, 2)
            else:
                rcx = 400.0
            greek_words.append({
                "text": row_txt,
                "cx": rcx,
                "cy": ry,
                "font_size": round(fsize, 2),
                "letter_spacing": 0.94,
                "angle_deg": 0.0,
                "label": f"Schēma Row {r_idx + 1}: {row_txt}",
            })

    if dtype == "pterygoma_ablanathanalba":
        rects.append((86.0, 96.0, 628.0, 636.0, "Papyrus Stele Outer Border"))
        rects.append((96.0, 106.0, 608.0, 616.0, "Papyrus Stele Inner Rule"))
        grid = generate_pgm_schema_grid("ΑΒΛΑΝΑΘΑΝΑΛΒΑ", "pterygoma_triangle")
        _add_wing_rows(grid["rows"], align="center", y_top=156.0, y_bot=596.0, max_font=26.0)
        charakter_placements.append({"id": "pgm:charakter:01", "cx": 156.0, "cy": 664.0, "size": 58.0})
        charakter_placements.append({"id": "pgm:charakter:02", "cx": 644.0, "cy": 664.0, "size": 58.0})

    elif dtype == "pterygoma_akrammachamari":
        rects.append((86.0, 96.0, 628.0, 636.0, "Lead Lamella Outer Border"))
        lines.append((124.0, 124.0, 676.0, 124.0, "Pterygōma Upper Rule"))
        lines.append((124.0, 124.0, 124.0, 624.0, "Pterygōma Left Spine"))
        lines.append((676.0, 124.0, 172.0, 624.0, "Pterygōma Wing Diagonal"))
        grid = generate_pgm_schema_grid("ΑΚΡΑΜΜΑΧΑΜΑΡΙ", "climate_right_triangle")
        _add_wing_rows(grid["rows"], align="left", y_top=152.0, y_bot=604.0, max_font=22.0)
        charakter_placements.append({"id": "pgm:charakter:13", "cx": 540.0, "cy": 654.0, "size": 58.0})
        charakter_placements.append({"id": "pgm:charakter:14", "cx": 642.0, "cy": 654.0, "size": 58.0})

    elif dtype == "vowel_square_7x7":
        rects.append((78.0, 94.0, 644.0, 640.0, "Natron Tablet Outer Frame"))
        gx0, gy0, cell = 190.0, 205.0, 60.0
        rects.append((gx0, gy0, cell * 7, cell * 7, "7x7 Vowel Matrix Border"))
        for k in range(1, 7):
            lines.append((gx0 + k * cell, gy0, gx0 + k * cell, gy0 + 7 * cell, f"Vowel Grid Col {k}"))
            lines.append((gx0, gy0 + k * cell, gx0 + 7 * cell, gy0 + k * cell, f"Vowel Grid Row {k}"))
        grid = generate_pgm_schema_grid("ΑΕΗΙΟΥΩ", "vowel_7x7_square")
        for r_idx, row_txt in enumerate(grid["rows"]):
            ry = round(gy0 + (r_idx + 0.5) * cell, 2)
            for c_idx, ch in enumerate(row_txt):
                rx = round(gx0 + (c_idx + 0.5) * cell, 2)
                greek_words.append({
                    "text": ch, "cx": rx, "cy": ry, "font_size": 24.0,
                    "letter_spacing": 1.0, "angle_deg": 0.0,
                    "label": f"Vowel Cell ({r_idx+1},{c_idx+1}) {ch}",
                })
        for cid, px, py in (
            ("pgm:charakter:20", 132.0, 148.0),
            ("pgm:charakter:21", 668.0, 148.0),
            ("pgm:charakter:22", 132.0, 678.0),
            ("pgm:charakter:19", 668.0, 678.0),
        ):
            circles.append((px, py, 34.0, f"Corner Seal {cid}"))
            charakter_placements.append({"id": cid, "cx": px, "cy": py, "size": 46.0})

    elif dtype == "botrydon_iao":
        rects.append((86.0, 96.0, 628.0, 636.0, "BL Papyrus 46 Amulet Border"))
        # Heart / grape-cluster outline around center
        lines.append((210.0, 230.0, 590.0, 230.0, "Cluster Crown Rule"))
        lines.append((210.0, 230.0, 400.0, 625.0, "Cluster Left Flank"))
        lines.append((590.0, 230.0, 400.0, 625.0, "Cluster Right Flank"))
        greek_words.append({
            "text": "ΙΑΩ", "cx": 400.0, "cy": 175.0, "font_size": 34.0,
            "letter_spacing": 1.35, "angle_deg": 0.0, "label": "Crown Triad ΙΑΩ (811)",
        })
        grid = generate_pgm_schema_grid("ΑΕΗΙΟΥΩ", "botrydon_diamond")
        _add_wing_rows(grid["rows"], align="center", y_top=270.0, y_bot=555.0, max_font=26.0)
        charakter_placements.append({"id": "pgm:charakter:11", "cx": 175.0, "cy": 645.0, "size": 62.0})
        charakter_placements.append({"id": "pgm:charakter:12", "cx": 625.0, "cy": 645.0, "size": 62.0})

    elif dtype == "ouroboros_59_palindrome":
        ouroboros_rings.append((400.0, 420.0, 304.0, 250.0))
        circles.append((400.0, 420.0, 184.0, "Inner Solar Logos Ring"))
        greek_arcs.append({
            "text": PAL59_FORMULA, "cx": 400.0, "cy": 420.0, "radius": 277.0,
            "font_size": 15.5, "start_angle_deg": -84.0, "clockwise": True,
            "full_circle": True, "span_deg": 360.0,
            "label": "59-Letter Solar Palindrome (6230)",
        })
        greek_words.append({
            "text": "ΑΒΡΑΣΑΞ", "cx": 400.0, "cy": 388.0, "font_size": 26.0,
            "letter_spacing": 1.05, "angle_deg": 0.0, "label": "Solar Pleroma ΑΒΡΑΣΑΞ (365)",
        })
        greek_words.append({
            "text": "ΙΑΩ", "cx": 400.0, "cy": 448.0, "font_size": 28.0,
            "letter_spacing": 1.25, "angle_deg": 0.0, "label": "Solar Triad ΙΑΩ (811)",
        })
        for cid, px, py in (
            ("pgm:charakter:01", 400.0, 286.0),
            ("pgm:charakter:05", 528.0, 420.0),
            ("pgm:charakter:17", 400.0, 552.0),
            ("pgm:charakter:21", 272.0, 420.0),
        ):
            charakter_placements.append({"id": cid, "cx": px, "cy": py, "size": 46.0})

    elif dtype == "stele_akephalos_pgm_v":
        # Shrine stele frame + pediment (BL Papyrus 46, Kenyon 1893 pl. XLII schematic diagram)
        rects.append((130.0, 148.0, 540.0, 582.0, "Stele of Jeu Shrine Frame"))
        lines.append((130.0, 148.0, 400.0, 96.0, "Stele Pediment Left Slope"))
        lines.append((670.0, 148.0, 400.0, 96.0, "Stele Pediment Right Slope"))
        # Headless One (Akephalos) schematic papyrus silhouette: collar neck-ring, torso, outstretched arms, legs
        lines.append((355.0, 240.0, 445.0, 240.0, "Akephalos Severed Neck Collar"))
        lines.append((355.0, 240.0, 315.0, 280.0, "Akephalos Left Shoulder"))
        lines.append((445.0, 240.0, 485.0, 280.0, "Akephalos Right Shoulder"))
        lines.append((315.0, 280.0, 205.0, 345.0, "Akephalos Left Outstretched Arm"))
        lines.append((485.0, 280.0, 595.0, 345.0, "Akephalos Right Outstretched Arm"))
        rects.append((330.0, 280.0, 140.0, 220.0, "Akephalos Inscribed Torso"))
        lines.append((355.0, 500.0, 330.0, 665.0, "Akephalos Left Leg"))
        lines.append((445.0, 500.0, 470.0, 665.0, "Akephalos Right Leg"))
        # Epigraphic names inscribed on body per PGM V.96-172
        greek_words.append({"text": "ΙΑΩ", "cx": 400.0, "cy": 330.0, "font_size": 26.0, "letter_spacing": 1.15, "angle_deg": 0.0, "label": "Heart Inscription ΙΑΩ"})
        greek_words.append({"text": "ΣΑΒΑΩΘ", "cx": 400.0, "cy": 392.0, "font_size": 20.0, "letter_spacing": 1.0, "angle_deg": 0.0, "label": "Torso Inscription ΣΑΒΑΩΘ"})
        greek_words.append({"text": "ΑΒΡΑΣΑΞ", "cx": 400.0, "cy": 452.0, "font_size": 18.0, "letter_spacing": 0.98, "angle_deg": 0.0, "label": "Abdomen Inscription ΑΒΡΑΣΑΞ"})
        greek_words.append({"text": "ΑΡΒΑΘΙΑΩ", "cx": 400.0, "cy": 195.0, "font_size": 20.0, "letter_spacing": 1.05, "angle_deg": 0.0, "label": "Collar Crown ΑΡΒΑΘΙΑΩ"})
        for cid, px, py in (
            ("pgm:charakter:09", 225.0, 225.0),
            ("pgm:charakter:10", 575.0, 225.0),
            ("pgm:charakter:11", 225.0, 565.0),
            ("pgm:charakter:12", 575.0, 565.0),
        ):
            circles.append((px, py, 44.0, f"PGM V Flanking Medallion {cid}"))
            charakter_placements.append({"id": cid, "cx": px, "cy": py, "size": 58.0})

    elif dtype == "charakteres_pgm_i_apollo":
        rects.append((84.0, 98.0, 632.0, 632.0, "Berlin P. 5025 Stele Frame"))
        rects.append((116.0, 130.0, 568.0, 568.0, "Apollo Seven-Leaf Inner Frame"))
        greek_words.append({"text": "ΑΕΗΙΟΥΩ", "cx": 400.0, "cy": 176.0, "font_size": 28.0, "letter_spacing": 1.25, "angle_deg": 0.0, "label": "Seven Planetary Vowels ΑΕΗΙΟΥΩ"})
        for cid, px, py in (
            ("pgm:charakter:01", 268.0, 320.0),
            ("pgm:charakter:02", 532.0, 320.0),
            ("pgm:charakter:03", 268.0, 510.0),
            ("pgm:charakter:04", 532.0, 510.0),
        ):
            circles.append((px, py, 68.0, f"Apollo Laurel Medallion {cid}"))
            charakter_placements.append({"id": cid, "cx": px, "cy": py, "size": 88.0})
            cell_labels.append((cid.upper(), px, py + 84.0, 9.0))
        greek_words.append({"text": "ΑΒΡΑΣΑΞ", "cx": 400.0, "cy": 652.0, "font_size": 24.0, "letter_spacing": 1.15, "angle_deg": 0.0, "label": "Solar Seal ΑΒΡΑΣΑΞ (365)"})

    elif dtype == "charakteres_pgm_iv_mithras":
        rects.append((84.0, 98.0, 632.0, 632.0, "Paris Suppl. grec 574 Frame"))
        circles.append((400.0, 414.0, 150.0, "Helios-Mithras Solar Disk"))
        circles.append((400.0, 414.0, 118.0, "Helios-Mithras Inner Halo"))
        for k in range(8):
            ang = k * (math.pi / 4.0)
            lines.append((
                round(400.0 + 150.0 * math.cos(ang), 2),
                round(414.0 + 150.0 * math.sin(ang), 2),
                round(400.0 + 190.0 * math.cos(ang), 2),
                round(414.0 + 190.0 * math.sin(ang), 2),
                f"Mithras Solar Ray {k + 1}",
            ))
        greek_words.append({"text": "ΜΕΙΘΡΑΣ", "cx": 400.0, "cy": 396.0, "font_size": 26.0, "letter_spacing": 1.05, "angle_deg": 0.0, "label": "ΜΕΙΘΡΑΣ = 365"})
        greek_words.append({"text": "ΦΡΗ", "cx": 400.0, "cy": 444.0, "font_size": 24.0, "letter_spacing": 1.2, "angle_deg": 0.0, "label": "Solar Name ΦΡΗ (608)"})
        for cid, px, py in (
            ("pgm:charakter:05", 178.0, 192.0),
            ("pgm:charakter:06", 622.0, 192.0),
            ("pgm:charakter:07", 178.0, 636.0),
            ("pgm:charakter:08", 622.0, 636.0),
        ):
            rects.append((px - 56.0, py - 56.0, 112.0, 112.0, f"Paris Codex Corner Box {cid}"))
            charakter_placements.append({"id": cid, "cx": px, "cy": py, "size": 76.0})

    elif dtype == "charakteres_pgm_vii_homeromanteion":
        rects.append((84.0, 98.0, 632.0, 632.0, "BL Papyrus 121 Outer Frame"))
        lines.append((120.0, 220.0, 680.0, 220.0, "Papyrus Column Upper Rule"))
        lines.append((120.0, 608.0, 680.0, 608.0, "Papyrus Column Lower Rule"))
        lines.append((400.0, 220.0, 400.0, 608.0, "Papyrus Column Divider"))
        greek_words.append({"text": "ΑΒΡΑΣΑΞ", "cx": 260.0, "cy": 166.0, "font_size": 24.0, "letter_spacing": 1.05, "angle_deg": 0.0, "label": "ΑΒΡΑΣΑΞ (365)"})
        greek_words.append({"text": "ΙΑΩ", "cx": 540.0, "cy": 166.0, "font_size": 26.0, "letter_spacing": 1.2, "angle_deg": 0.0, "label": "ΙΑΩ (811)"})
        for cid, px, py in (
            ("pgm:charakter:13", 255.0, 318.0),
            ("pgm:charakter:14", 545.0, 318.0),
            ("pgm:charakter:15", 255.0, 504.0),
            ("pgm:charakter:16", 545.0, 504.0),
        ):
            rects.append((px - 62.0, py - 62.0, 124.0, 124.0, f"Papyrus 121 Lamella Cell {cid}"))
            charakter_placements.append({"id": cid, "cx": px, "cy": py, "size": 84.0})
            cell_labels.append((cid.upper(), px, py + 76.0, 8.8))
        greek_words.append({"text": "ΣΑΒΑΩΘ", "cx": 400.0, "cy": 668.0, "font_size": 24.0, "letter_spacing": 1.15, "angle_deg": 0.0, "label": "ΣΑΒΑΩΘ (1044)"})

    elif dtype == "charakteres_pgm_xii_ouroboros_ring":
        ouroboros_rings.append((400.0, 420.0, 298.0, 248.0))
        circles.append((400.0, 420.0, 186.0, "Heliotrope Gem Bezel"))
        greek_arcs.append({
            "text": "ΧΝΟΥΒΙΣΑΒΡΑΣΑΞΙΑΩΣΑΒΑΩΘ",
            "cx": 400.0, "cy": 420.0, "radius": 217.0,
            "font_size": 19.0, "start_angle_deg": -78.0, "clockwise": True,
            "full_circle": True, "span_deg": 360.0,
            "label": "Heliotrope Bezel Inscription ΧΝΟΥΒΙΣ ΑΒΡΑΣΑΞ ΙΑΩ ΣΑΒΑΩΘ",
        })
        for cid, px, py in (
            ("pgm:charakter:17", 400.0, 336.0),
            ("pgm:charakter:18", 322.0, 466.0),
            ("pgm:charakter:19", 478.0, 466.0),
        ):
            circles.append((px, py, 50.0, f"Leiden J 384 Ring Seal {cid}"))
            charakter_placements.append({"id": cid, "cx": px, "cy": py, "size": 68.0})

    elif dtype == "charakteres_pgm_xiii_monad_ogdoad":
        rects.append((88.0, 100.0, 624.0, 624.0, "Leiden J 395 Natron Tablet"))
        circles.append((400.0, 412.0, 238.0, "Ogdoad Eighth Sphere"))
        circles.append((400.0, 412.0, 152.0, "Monad Central Sphere"))
        greek_arcs.append({
            "text": "ΑΕΕΗΗΗΙΙΙΙΟΟΟΟΟΥΥΥΥΥΥΩΩΩΩΩΩΩ",
            "cx": 400.0, "cy": 412.0, "radius": 196.0,
            "font_size": 17.5, "start_angle_deg": -90.0, "clockwise": True,
            "full_circle": True, "span_deg": 360.0,
            "label": "Pythagorean 28-Vowel Seven-Sphere Sequence (PGM XIII)",
        })
        greek_words.append({"text": "ΒΑΙΝΧΩΩΩΧ", "cx": 400.0, "cy": 412.0, "font_size": 22.0, "letter_spacing": 0.96, "angle_deg": 0.0, "label": "ΒΑΙΝΧΩΩΩΧ (3663)"})
        for cid, px, py in (
            ("pgm:charakter:20", 162.0, 174.0),
            ("pgm:charakter:21", 638.0, 174.0),
            ("pgm:charakter:22", 162.0, 650.0),
            ("pgm:charakter:23", 638.0, 650.0),
        ):
            circles.append((px, py, 44.0, f"Monad/Ogdoad Corner Seal {cid}"))
            charakter_placements.append({"id": cid, "cx": px, "cy": py, "size": 58.0})

    elif dtype == "charakteres_table_24_reference":
        cols, rows = 6, 4
        cell_w, cell_h = 108.0, 152.0
        x0, y0 = 76.0, 102.0
        rects.append((x0 - 6.0, y0 - 6.0, cols * cell_w + 12.0, rows * cell_h + 12.0, "24 Charakteres Corpus Border"))
        for idx, cid in enumerate(PGM_CHARAKTERES_DUCTUS.keys()):
            r, c = divmod(idx, cols)
            cx = round(x0 + c * cell_w, 2)
            cy = round(y0 + r * cell_h, 2)
            rects.append((cx, cy, cell_w, cell_h, f"Cell {cid}"))
            px = round(cx + 0.5 * cell_w, 2)
            py = round(cy + 0.43 * cell_h, 2)
            charakter_placements.append({"id": cid, "cx": px, "cy": py, "size": 68.0})
            short_loc = PGM_CHARAKTERES_DUCTUS[cid]["pgm_locator"].split(".")[0].strip()
            cell_labels.append((f"#{idx + 1:02d} {short_loc}", px, round(cy + cell_h - 18.0, 2), 7.8))

    else:
        # custom_schema
        formula = normalize_greek_epigraphic(custom_voces or "ΑΒΛΑΝΑΘΑΝΑΛΒΑ")
        if not formula:
            raise ValueError(f"custom_voces must contain at least one Greek letter, got {custom_voces!r}")
        skind = custom_schema_kind or "pterygoma_triangle"
        grid = generate_pgm_schema_grid(formula, skind)
        cids = [resolve_pgm_charakter_id(c) for c in (custom_charakter_ids or ["pgm:charakter:01", "pgm:charakter:05"])]
        if len(cids) > 8:
            raise ValueError(f"custom_charakter_ids supports at most 8 signs, got {len(cids)}")
        if skind == "palindrome_ring":
            ouroboros_rings.append((400.0, 416.0, 296.0, 244.0))
            full_c = len(formula) >= 3
            greek_arcs.append({
                "text": formula, "cx": 400.0, "cy": 416.0, "radius": 270.0,
                "font_size": min(24.0, max(12.0, 920.0 / max(len(formula), 6))),
                "start_angle_deg": -82.0, "clockwise": True,
                "full_circle": full_c, "span_deg": 360.0 if full_c else 120.0,
                "label": f"Custom Ouroboros Formula {formula}",
            })
        elif skind == "vowel_7x7_square":
            rects.append((86.0, 96.0, 628.0, 636.0, "Custom Square Frame"))
            _add_wing_rows(grid["rows"], align="center", y_top=168.0, y_bot=560.0, max_font=26.0)
        else:
            rects.append((86.0, 96.0, 628.0, 636.0, "Custom Papyrus Frame"))
            align = "left" if skind == "climate_right_triangle" else "center"
            _add_wing_rows(grid["rows"], align=align, y_top=150.0, y_bot=575.0, max_font=24.0)
        if cids:
            span = 460.0
            for idx, cid in enumerate(cids):
                px = 400.0 if len(cids) == 1 else round(170.0 + idx * (span / (len(cids) - 1)), 2)
                charakter_placements.append({"id": cid, "cx": px, "cy": 654.0, "size": 52.0})

    return {
        "diagram_type": dtype,
        "entity_id": DIAGRAM_ENTITY_MAP[dtype],
        "meta": DIAGRAM_METADATA[dtype],
        "rects": rects,
        "circles": circles,
        "lines": lines,
        "ouroboros_rings": ouroboros_rings,
        "greek_words": greek_words,
        "greek_arcs": greek_arcs,
        "charakter_placements": charakter_placements,
        "cell_labels": cell_labels,
    }


def compile_pgm_stroke_program(
    sqlite_path: Path | None = None,
    diagram_type: str = "pterygoma_ablanathanalba",
    custom_voces: str | None = None,
    custom_schema_kind: str = "pterygoma_triangle",
    custom_charakter_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Compile a PGM diagram into a schema-validated Ritual Stroke Program IR v1.0 dict."""
    hom_dice = parse_homeromanteion_entity_id(diagram_type)
    if hom_dice is not None:
        return compile_homeromanteion_stroke_program(sqlite_path, dice=hom_dice)
    from mcp_server.engines.ritual_stroke_ir import validate_stroke_program

    plan = _build_layout_plan(
        diagram_type,
        custom_voces=custom_voces,
        custom_schema_kind=custom_schema_kind,
        custom_charakter_ids=custom_charakter_ids,
    )
    meta = plan["meta"]
    entity_id = plan["entity_id"]

    frame_strokes: list[dict[str, Any]] = []
    for ox, oy, r_out, r_in in plan["ouroboros_rings"]:
        for st in layout_ouroboros_ring(ox, oy, r_out, r_in):
            frame_strokes.append({
                "seq_id": 1,
                "d": st["d"],
                "start_pt": st["start_pt"],
                "end_pt": st["end_pt"],
                "stroke_role": "ouroboros_stroke",
                "ductus_provenance": "traditional_algorithmic",
                "note": st["note"],
                "recitation_ref": meta["locator"],
            })
    for x, y, w, h, note in plan["rects"]:
        for d_str, sp, ep in _rect_strokes(x, y, w, h):
            frame_strokes.append({
                "seq_id": 1,
                "d": d_str,
                "start_pt": sp,
                "end_pt": ep,
                "stroke_role": "frame_line",
                "ductus_provenance": "traditional_algorithmic",
                "note": note,
                "recitation_ref": meta["locator"],
            })
    for cx, cy, r, note in plan["circles"]:
        d_str, sp, ep = _circle_cubic_path(cx, cy, r)
        frame_strokes.append({
            "seq_id": 1,
            "d": d_str,
            "start_pt": sp,
            "end_pt": ep,
            "stroke_role": "compass_circle",
            "ductus_provenance": "traditional_algorithmic",
            "note": note,
            "recitation_ref": meta["locator"],
        })
    for x1, y1, x2, y2, note in plan["lines"]:
        frame_strokes.append({
            "seq_id": 1,
            "d": f"M {x1:.2f} {y1:.2f} L {x2:.2f} {y2:.2f}",
            "start_pt": [round(x1, 2), round(y1, 2)],
            "end_pt": [round(x2, 2), round(y2, 2)],
            "stroke_role": "frame_line",
            "ductus_provenance": "traditional_algorithmic",
            "note": note,
            "recitation_ref": meta["locator"],
        })

    phases: list[dict[str, Any]] = []
    if frame_strokes:
        phases.append({
            "phase_id": "1_papyrus_frame_and_ouroboros",
            "phase_order": len(phases) + 1,
            "label": "Papyrus Tablet Frame, Shrine Lines & Ouroboros Border",
            "ductus_provenance": "traditional_algorithmic",
            "recitation_refs": [meta["locator"]],
            "units": [{
                "unit_id": "unit_pgm_structural_frame",
                "label": "PGM Structural Frame & Ouroboros",
                "script": "geometry",
                "writing_direction": "clockwise",
                "unit_tangent_vec": [1.0, 0.0],
                "strokes": frame_strokes,
            }],
        })

    greek_units: list[dict[str, Any]] = []
    for idx, gw in enumerate(plan["greek_words"], start=1):
        lay = layout_greek_epigraphic_word(
            gw["text"],
            cx=gw["cx"],
            cy=gw["cy"],
            font_size=gw["font_size"],
            letter_spacing_factor=gw["letter_spacing"],
            angle_deg=gw["angle_deg"],
        )
        u_obj: dict[str, Any] = {
            "unit_id": f"unit_pgm_greek_word_{idx:02d}",
            "label": gw["label"],
            "script": "greek_epigraphic",
            "writing_direction": "ltr",
            "unit_tangent_vec": lay["unit_tangent_vec"],
            "strokes": [
                {
                    "seq_id": 1,
                    "d": st["d"],
                    "start_pt": st["start_pt"],
                    "end_pt": st["end_pt"],
                    "stroke_role": "greek_stroke",
                    "ductus_provenance": "attested_scribal_epigraphic",
                    "note": st["note"],
                    "recitation_ref": meta["locator"],
                }
                for st in lay["strokes"]
            ],
        }
        if len(lay["glyph_centers"]) >= 2:
            u_obj["glyph_centers"] = lay["glyph_centers"]
        greek_units.append(u_obj)

    for idx, ga in enumerate(plan["greek_arcs"], start=1):
        lay = layout_greek_epigraphic_arc(
            ga["text"],
            cx=ga["cx"],
            cy=ga["cy"],
            radius=ga["radius"],
            font_size=ga["font_size"],
            start_angle_deg=ga["start_angle_deg"],
            clockwise=ga["clockwise"],
            full_circle=ga["full_circle"],
            span_deg=ga["span_deg"],
        )
        u_obj = {
            "unit_id": f"unit_pgm_greek_arc_{idx:02d}",
            "label": ga["label"],
            "script": "greek_epigraphic",
            "writing_direction": lay["writing_direction"],
            "unit_tangent_vec": lay["unit_tangent_vec"],
            "arc_center": lay["arc_center"],
            "strokes": [
                {
                    "seq_id": 1,
                    "d": st["d"],
                    "start_pt": st["start_pt"],
                    "end_pt": st["end_pt"],
                    "stroke_role": "greek_stroke",
                    "ductus_provenance": "attested_scribal_epigraphic",
                    "note": st["note"],
                    "recitation_ref": meta["locator"],
                }
                for st in lay["strokes"]
            ],
        }
        if len(lay["glyph_centers"]) >= 2:
            u_obj["glyph_centers"] = lay["glyph_centers"]
        greek_units.append(u_obj)

    if greek_units:
        phases.append({
            "phase_id": f"{len(phases) + 1}_greek_voces_and_schemata",
            "phase_order": len(phases) + 1,
            "label": "Greek Epigraphic Voces Magicae & Schēmata Inscriptions",
            "ductus_provenance": "attested_scribal_epigraphic",
            "recitation_refs": [meta["locator"]],
            "units": greek_units,
        })

    char_units: list[dict[str, Any]] = []
    for idx, cp in enumerate(plan["charakter_placements"], start=1):
        lay = layout_pgm_charakter(cp["id"], cx=cp["cx"], cy=cp["cy"], size=cp["size"])
        char_units.append({
            "unit_id": f"unit_pgm_charakter_{idx:02d}_{lay['charakter_id'].split(':')[-1]}",
            "label": f"{lay['charakter_id']} ({lay['name_en']})",
            "script": "geometry",
            "writing_direction": "top_to_bottom",
            "unit_tangent_vec": [0.0, 1.0],
            "strokes": [
                {
                    "seq_id": 1,
                    "d": st["d"],
                    "start_pt": st["start_pt"],
                    "end_pt": st["end_pt"],
                    "stroke_role": st["stroke_role"],
                    "ductus_provenance": "primary_manuscript_explicit",
                    "note": st["note"],
                    "recitation_ref": lay["pgm_locator"],
                }
                for st in lay["strokes"]
            ],
        })

    if char_units:
        phases.append({
            "phase_id": f"{len(phases) + 1}_ring_tipped_charakteres",
            "phase_order": len(phases) + 1,
            "label": "Attested Ring-Tipped Magical Signs (Charakteres)",
            "ductus_provenance": "primary_manuscript_explicit",
            "recitation_refs": [meta["locator"]],
            "units": char_units,
        })

    program = {
        "ir_version": "1.0",
        "tradition_id": "pgm_ancient_papyri",
        "entity_id": entity_id,
        "order_mode": "physical_fabrication_order",
        "canvas": {"width": 800.0, "height": 800.0, "units": "px", "physical_width_mm": 90.0},
        "semantic_plan": {
            "intent_or_tokens": ["Greek Magical Papyri (PGM)", plan["diagram_type"], "GREEK_27_DUCTUS", "PGM_CHARAKTERES_DUCTUS"],
            "canonical_tables": ["pgm_papyri_texts", "pgm_voces_magicae", "pgm_schemata_templates", "pgm_charakteres_catalog"],
            "foreign_keys": [meta["witness_id"]],
            "historical_notes": [
                meta["purpose"],
                "Greek epigraphic letters (including archaic numerals Ϛ/Ϙ/Ϡ) and ring-tipped Charakteres rendered as pure single-line Ductus paths.",
            ],
            "recitation_refs": [meta["locator"]],
        },
        "phases": phases,
    }

    global_seq = 0
    for phase in program["phases"]:
        for unit in phase["units"]:
            for st in unit["strokes"]:
                global_seq += 1
                st["seq_id"] = global_seq

    validate_stroke_program(program)
    return program


def render_pgm_diagram(
    sqlite_path: Path | None = None,
    diagram_type: str = "pterygoma_ablanathanalba",
    out_dir: Path = DEFAULT_OUT_DIR,
    outline_text: bool = True,
    theme: str = "wax_parchment",
    emit_stroke_ir: bool = False,
    custom_voces: str | None = None,
    custom_schema_kind: str = "pterygoma_triangle",
    custom_charakter_ids: list[str] | None = None,
    use_param_hash_filename: bool = False,
) -> dict[str, Any]:
    """Render a deterministic PGM SVG plate (+ .audit.json and optional .strokes.json)."""
    if theme not in ("wax_parchment", "monochrome_etch"):
        raise ValueError(f"Unsupported theme: {theme!r}")

    plan = _build_layout_plan(
        diagram_type,
        custom_voces=custom_voces,
        custom_schema_kind=custom_schema_kind,
        custom_charakter_ids=custom_charakter_ids,
    )
    dtype = plan["diagram_type"]
    entity_id = plan["entity_id"]
    meta = plan["meta"]

    has_uharfbuzz = importlib.util.find_spec("uharfbuzz") is not None
    effective_outline = bool(outline_text) and has_uharfbuzz

    out_dir.mkdir(parents=True, exist_ok=True)
    base_slug = entity_id.replace(":", "_")
    if use_param_hash_filename:
        sig = f"{dtype}|{theme}|{effective_outline}|{custom_voces or ''}|{custom_schema_kind}|{','.join(custom_charakter_ids or [])}"
        h8 = hashlib.sha256(sig.encode("utf-8")).hexdigest()[:8]
        slug_file = f"{base_slug}_{h8}{'_outlined' if effective_outline else ''}"
    else:
        slug_file = base_slug
    svg_path = out_dir / f"{slug_file}.svg"
    audit_path = out_dir / f"{slug_file}.audit.json"

    if theme == "monochrome_etch":
        bg, ink, accent, muted, cell_bg = "#ffffff", "#111111", "#111111", "#333333", "#ffffff"
    else:
        bg, ink, accent, muted, cell_bg = "#f7f1e3", "#1d150e", "#7d2e18", "#5c4f3d", "#fcf8ee"

    parts: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 800" width="800" height="800" '
        f'data-entity-id="{escape(entity_id)}" data-tradition="pgm_ancient_papyri" '
        f'data-witness-id="{escape(meta["witness_id"])}" data-theme="{theme}" '
        f'data-outlined="{str(effective_outline).lower()}">',
        f'  <rect x="0" y="0" width="800" height="800" fill="{bg}" data-role="canvas_background" />',
    ]

    font_manifest_sha256: str | None = None
    shape_lin = None
    if effective_outline:
        from mcp_server.engines.svg_text_outliner import get_font_manifest_sha256, shape_and_outline_linear
        font_manifest_sha256 = get_font_manifest_sha256()
        shape_lin = shape_and_outline_linear

    def _emit_latin_label(text: str, script: str, font_size: float, x: float, y: float, fill: str, role: str, bold: bool = False) -> None:
        # Strict ASCII/Latin filter so archaic Greek/Coptic never enters TTF font shaping
        if effective_outline and shape_lin is not None:
            res = shape_lin(text, script=script, font_size=font_size, x=x, y=y, anchor="middle", bold=bold)
            d_compact = re.sub(r"(-?\d+)\.0\b", r"\1", re.sub(r"(-?\d+\.\d)\d+", r"\1", res["d"]))
            parts.append(f'  <g data-role="{role}" data-script="{script}" data-label-note="{escape(text)}"><path d="{d_compact}" fill="{fill}" /></g>')
        else:
            parts.append(
                f'  <text x="{x:.2f}" y="{y:.2f}" text-anchor="middle" dominant-baseline="central" '
                f'font-size="{font_size}" fill="{fill}" data-role="{role}" data-script="{script}">{escape(text)}</text>'
            )

    title_ascii = meta["title"].encode("ascii", "replace").decode("ascii").replace("?", "E")
    sub_str = meta["subtitle"]
    if dtype == "custom_schema" and custom_voces:
        iso = compute_greek_isopsephy(custom_voces)
        sub_str = f"SCHEMA: {custom_schema_kind.upper()} | LETTERS: {iso['letter_count']} | ISOPSEPHY: {iso['total_value']} | PALINDROME: {iso['is_palindrome']}"
    else:
        # Keep subtitle pure ASCII/Latin for EBGaramond/JetBrainsMono safety
        sub_str = "".join(ch for ch in sub_str if ord(ch) < 0x0370).replace("()", "").replace("(| ", "(").strip()

    _emit_latin_label(title_ascii, "latin", 15.5, 400.0, 40.0, ink, "pgm_title", bold=True)
    _emit_latin_label(sub_str, "mono", 8.8, 400.0, 64.0, muted, "pgm_subtitle")

    # 1. Structural frames & Ouroboros rings
    parts.append('  <g data-role="pgm_structural_frames" data-script="geometry">')
    for x, y, w, h, note in plan["rects"]:
        fill_r = cell_bg if (w < 160.0 or h < 160.0) else "none"
        parts.append(
            f'    <rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
            f'fill="{fill_r}" stroke="{ink}" stroke-width="1.3" data-label-note="{escape(note)}" />'
        )
    for cx, cy, r, note in plan["circles"]:
        fill_c = cell_bg if r <= 72.0 else "none"
        col = accent if r >= 150.0 else ink
        parts.append(
            f'    <circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r:.2f}" fill="{fill_c}" '
            f'stroke="{col}" stroke-width="1.5" data-label-note="{escape(note)}" />'
        )
    for x1, y1, x2, y2, note in plan["lines"]:
        parts.append(
            f'    <line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
            f'stroke="{ink}" stroke-width="1.4" data-label-note="{escape(note)}" />'
        )
    for ox, oy, r_out, r_in in plan["ouroboros_rings"]:
        for st in layout_ouroboros_ring(ox, oy, r_out, r_in):
            parts.append(
                f'    <path d="{st["d"]}" fill="none" stroke="{accent}" stroke-width="2.1" '
                f'stroke-linecap="round" stroke-linejoin="round" data-role="ouroboros_ring" '
                f'data-label-note="{escape(st["note"])}" />'
            )
    parts.append("  </g>")

    # 2. Greek Epigraphic Words & Schēmata rows (pure single-stroke GREEK_27_DUCTUS paths)
    for gw in plan["greek_words"]:
        lay = layout_greek_epigraphic_word(
            gw["text"],
            cx=gw["cx"],
            cy=gw["cy"],
            font_size=gw["font_size"],
            letter_spacing_factor=gw["letter_spacing"],
            angle_deg=gw["angle_deg"],
        )
        iso = compute_greek_isopsephy(lay["normalized_greek"])
        note_str = f"{gw['label']} | Isopsephy={iso['total_value']} ({meta['locator']})"
        parts.append(
            f'  <g data-role="pgm_greek_inscription" data-script="greek_epigraphic" '
            f'data-label-note="{escape(note_str)}">'
        )
        sw = "1.75" if gw["font_size"] >= 20.0 else "1.45"
        for st in lay["strokes"]:
            parts.append(
                f'    <path d="{st["d"]}" fill="none" stroke="{ink}" stroke-width="{sw}" '
                f'stroke-linecap="round" stroke-linejoin="round" />'
            )
        parts.append("  </g>")

    # 3. Greek Epigraphic Circular Arcs
    for ga in plan["greek_arcs"]:
        lay = layout_greek_epigraphic_arc(
            ga["text"],
            cx=ga["cx"],
            cy=ga["cy"],
            radius=ga["radius"],
            font_size=ga["font_size"],
            start_angle_deg=ga["start_angle_deg"],
            clockwise=ga["clockwise"],
            full_circle=ga["full_circle"],
            span_deg=ga["span_deg"],
        )
        iso = compute_greek_isopsephy(lay["normalized_greek"])
        note_str = f"{ga['label']} | Isopsephy={iso['total_value']} ({meta['locator']})"
        parts.append(
            f'  <g data-role="pgm_greek_arc" data-script="greek_epigraphic" '
            f'data-label-note="{escape(note_str)}">'
        )
        for st in lay["strokes"]:
            parts.append(
                f'    <path d="{st["d"]}" fill="none" stroke="{ink}" stroke-width="1.45" '
                f'stroke-linecap="round" stroke-linejoin="round" />'
            )
        parts.append("  </g>")

    # 4. Ring-Tipped Charakteres (pure single-stroke PGM_CHARAKTERES_DUCTUS paths)
    for cp in plan["charakter_placements"]:
        lay = layout_pgm_charakter(cp["id"], cx=cp["cx"], cy=cp["cy"], size=cp["size"])
        note_str = f"{lay['charakter_id']}: {lay['name_en']} | {lay['pgm_locator']} ({lay['shelfmark']})"
        parts.append(
            f'  <g data-role="pgm_charakter" data-charakter-id="{escape(lay["charakter_id"])}" '
            f'data-script="geometry" data-label-note="{escape(note_str)}">'
        )
        for st in lay["strokes"]:
            col = accent if st["stroke_role"] == "charakter_ringlet" else ink
            parts.append(
                f'    <path d="{st["d"]}" fill="none" stroke="{col}" stroke-width="2.0" '
                f'stroke-linecap="round" stroke-linejoin="round" data-stroke-role="{st["stroke_role"]}" />'
            )
        parts.append("  </g>")

    for lbl_txt, lx, ly, lsize in plan["cell_labels"]:
        _emit_latin_label(lbl_txt, "mono", lsize, lx, ly, muted, "pgm_cell_label")

    footer = f"{entity_id} | {meta['witness_id']} | {meta['locator']}"
    _emit_latin_label(footer, "mono", 8.4, 400.0, 766.0, muted, "pgm_footer")
    parts.append("</svg>")

    svg_text = "\n".join(parts) + "\n"
    if effective_outline and "<text" in svg_text:
        raise RuntimeError(f"Outline mode violation: <text> detected in {svg_path.name}")

    svg_path.write_text(svg_text, encoding="utf-8")
    svg_sha = hashlib.sha256(svg_text.encode("utf-8")).hexdigest()

    stroke_ir_summary: dict[str, Any] | None = None
    if emit_stroke_ir:
        prog = compile_pgm_stroke_program(
            sqlite_path,
            diagram_type=dtype,
            custom_voces=custom_voces,
            custom_schema_kind=custom_schema_kind,
            custom_charakter_ids=custom_charakter_ids,
        )
        ir_path = out_dir / f"{slug_file}.strokes.json"
        ir_path.write_text(json.dumps(prog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        total_strokes = sum(len(u["strokes"]) for p in prog["phases"] for u in p["units"])
        stroke_ir_summary = {"path": str(ir_path), "phases": len(prog["phases"]), "total_strokes": total_strokes}

    audit = {
        "entity_id": entity_id,
        "tradition_id": "pgm_ancient_papyri",
        "diagram_type": dtype,
        "witness_id": meta["witness_id"],
        "locator": meta["locator"],
        "theme": theme,
        "outlined": effective_outline,
        "text_mode": "outlined" if effective_outline else "text",
        "text_element_count": svg_text.count("<text"),
        "text_tag_count": svg_text.count("<text"),
        "greek_unit_count": len(plan["greek_words"]) + len(plan["greek_arcs"]),
        "charakter_count": len(plan["charakter_placements"]),
        "text_bboxes": [],
        "arc_coverage_ratio": 0.0,
        "svg_sha256": svg_sha,
        "font_manifest_sha256": font_manifest_sha256,
    }
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "entity_id": entity_id,
        "diagram_type": dtype,
        "svg_path": str(svg_path),
        "audit_path": str(audit_path),
        "svg_sha256": svg_sha,
        "stroke_ir": stroke_ir_summary,
    }




def compile_homeromanteion_stroke_program(
    sqlite_path: Path | None = None,
    *,
    dice: tuple[int, int, int] | list[int] | None = None,
    seed: str | None = None,
    question: str = "",
    day_of_month: int | None = None,
    time_of_day: str | None = None,
) -> dict[str, Any]:
    """Compile a 3-dice Homeromanteion consultation into a schema-validated Ritual Stroke Program IR v1.0 dict."""
    from mcp_server.engines.ritual_stroke_ir import validate_stroke_program
    from mcp_server.homeromanteion import consult_homeromanteion

    oracle = consult_homeromanteion(
        sqlite_path or DEFAULT_SQLITE,
        dice=dice,
        seed=seed,
        day_of_month=day_of_month,
        time_of_day=time_of_day,
        question=question,
    )
    d1, d2, d3 = oracle["dice"]
    entity_id = f"pgm:homeromanteion:{d1}_{d2}_{d3}"
    locator = oracle["provenance"]["locator"]
    witness_id = oracle["provenance"]["witness_id"]

    frame_strokes: list[dict[str, Any]] = []
    for x, y, w, h, note in (
        (76.0, 96.0, 648.0, 636.0, "Homeromanteion Outer Papyrus Stele Border"),
        (88.0, 108.0, 624.0, 612.0, "Homeromanteion Inner Shrine Border"),
    ):
        for d_str, sp, ep in _rect_strokes(x, y, w, h):
            frame_strokes.append({
                "seq_id": 1, "d": d_str, "start_pt": sp, "end_pt": ep,
                "stroke_role": "frame_line", "ductus_provenance": "traditional_algorithmic",
                "note": note, "recitation_ref": locator,
            })
    for x1, y1, x2, y2, note in (
        (88.0, 184.0, 712.0, 184.0, "Apollo Prayer Band Divider"),
        (88.0, 346.0, 712.0, 346.0, "Three Dice Shrine Divider"),
        (88.0, 564.0, 712.0, 564.0, "Hemerologion Calendar Band Divider"),
    ):
        frame_strokes.append({
            "seq_id": 1,
            "d": f"M {x1:.2f} {y1:.2f} L {x2:.2f} {y2:.2f}",
            "start_pt": [round(x1, 2), round(y1, 2)],
            "end_pt": [round(x2, 2), round(y2, 2)],
            "stroke_role": "frame_line",
            "ductus_provenance": "traditional_algorithmic",
            "note": note,
            "recitation_ref": locator,
        })

    dice_units: list[dict[str, Any]] = []
    for idx, (dv, dcx) in enumerate(zip((d1, d2, d3), (260.0, 400.0, 540.0)), start=1):
        d_strokes: list[dict[str, Any]] = []
        for d_str, sp, ep in _rect_strokes(dcx - 36.0, 212.0, 72.0, 72.0):
            d_strokes.append({
                "seq_id": 1, "d": d_str, "start_pt": sp, "end_pt": ep,
                "stroke_role": "dice_frame", "ductus_provenance": "traditional_algorithmic",
                "note": f"Die #{idx} Kubos Frame (value={dv})", "recitation_ref": locator,
            })
        for p_idx, (ox, oy) in enumerate(_DICE_PIP_OFFSETS[dv], start=1):
            px, py = round(dcx + ox * 36.0, 2), round(248.0 + oy * 36.0, 2)
            d_str, sp, ep = _circle_cubic_path(px, py, 5.2)
            d_strokes.append({
                "seq_id": 1, "d": d_str, "start_pt": sp, "end_pt": ep,
                "stroke_role": "dice_pip", "ductus_provenance": "traditional_algorithmic",
                "note": f"Die #{idx} Pip {p_idx}/{dv}", "recitation_ref": locator,
            })
        dice_units.append({
            "unit_id": f"unit_homeromanteion_die_{idx:02d}",
            "label": f"Classical 6-Sided Die #{idx} = {dv} ({_MILESIAN_DIE_UPPER[dv]})",
            "script": "geometry",
            "writing_direction": "clockwise",
            "unit_tangent_vec": [1.0, 0.0],
            "strokes": d_strokes,
        })
        num_lay = layout_greek_epigraphic_word(_MILESIAN_DIE_UPPER[dv], cx=dcx, cy=306.0, font_size=18.0)
        dice_units.append({
            "unit_id": f"unit_homeromanteion_milesian_{idx:02d}",
            "label": f"Milesian Die Numeral {_MILESIAN_DIE_UPPER[dv]} ({dv})",
            "script": "greek_epigraphic",
            "writing_direction": "ltr",
            "unit_tangent_vec": num_lay["unit_tangent_vec"],
            "strokes": [
                {
                    "seq_id": 1, "d": st["d"], "start_pt": st["start_pt"], "end_pt": st["end_pt"],
                    "stroke_role": "greek_stroke", "ductus_provenance": "attested_scribal_epigraphic",
                    "note": st["note"], "recitation_ref": locator,
                }
                for st in num_lay["strokes"]
            ],
        })

    greek_units: list[dict[str, Any]] = []
    epig_hex = normalize_greek_epigraphic(oracle["greek_hexameter"] or "")
    epig_lines: list[tuple[str, float, float, str]] = [
        ("ΦΟΙΒΟΣΑΠΟΛΛΩΝ", 340.0, 146.0, "Phoebus Apollo Header Invocation"),
        ("ΑΘΗΝΑ", 625.0, 146.0, "Throws 1..5 ΑΘΗΝΑ Acrostic Seal"),
    ]
    if oracle["attestation_status"] != "papyrus_lacuna" and len(epig_hex) >= 2:
        if len(epig_hex) > 24:
            mid = len(epig_hex) // 2
            epig_lines.append((epig_hex[:mid], 400.0, 424.0, f"{oracle['epic_locus']} Hexameter Half I"))
            epig_lines.append((epig_hex[mid:], 400.0, 464.0, f"{oracle['epic_locus']} Hexameter Half II"))
        else:
            epig_lines.append((epig_hex, 400.0, 444.0, f"{oracle['epic_locus']} Hexameter"))
    else:
        epig_lines.append(("ΛΕΙΠΕΙΕΝΤΩΧΑΡΤΗ", 400.0, 444.0, "Honest Papyrus Lacuna Epigraphic Marker"))

    for idx, (g_txt, g_cx, g_cy, g_lbl) in enumerate(epig_lines, start=1):
        lay = layout_greek_epigraphic_word(g_txt, cx=g_cx, cy=g_cy, font_size=14.5, letter_spacing_factor=0.92)
        u_obj: dict[str, Any] = {
            "unit_id": f"unit_homeromanteion_greek_{idx:02d}",
            "label": g_lbl,
            "script": "greek_epigraphic",
            "writing_direction": "ltr",
            "unit_tangent_vec": lay["unit_tangent_vec"],
            "strokes": [
                {
                    "seq_id": 1, "d": st["d"], "start_pt": st["start_pt"], "end_pt": st["end_pt"],
                    "stroke_role": "greek_stroke", "ductus_provenance": "attested_scribal_epigraphic",
                    "note": st["note"], "recitation_ref": locator,
                }
                for st in lay["strokes"]
            ],
        }
        if len(lay["glyph_centers"]) >= 2:
            u_obj["glyph_centers"] = lay["glyph_centers"]
        greek_units.append(u_obj)

    char_units: list[dict[str, Any]] = []
    for idx, (cid, px, py) in enumerate((("pgm:charakter:13", 144.0, 248.0), ("pgm:charakter:14", 656.0, 248.0)), start=1):
        lay = layout_pgm_charakter(cid, cx=px, cy=py, size=56.0)
        char_units.append({
            "unit_id": f"unit_homeromanteion_charakter_{idx:02d}",
            "label": f"{lay['charakter_id']} ({lay['name_en']})",
            "script": "geometry",
            "writing_direction": "top_to_bottom",
            "unit_tangent_vec": [0.0, 1.0],
            "strokes": [
                {
                    "seq_id": 1, "d": st["d"], "start_pt": st["start_pt"], "end_pt": st["end_pt"],
                    "stroke_role": st["stroke_role"], "ductus_provenance": "primary_manuscript_explicit",
                    "note": st["note"], "recitation_ref": lay["pgm_locator"],
                }
                for st in lay["strokes"]
            ],
        })

    phases = [
        {
            "phase_id": "1_papyrus_stele_frame",
            "phase_order": 1,
            "label": "Papyrus Oracle Stele Borders & Band Dividers",
            "ductus_provenance": "traditional_algorithmic",
            "recitation_refs": [locator],
            "units": [{
                "unit_id": "unit_homeromanteion_frame",
                "label": "Homeromanteion Stele Frame",
                "script": "geometry",
                "writing_direction": "clockwise",
                "unit_tangent_vec": [1.0, 0.0],
                "strokes": frame_strokes,
            }],
        },
        {
            "phase_id": "2_three_classical_dice",
            "phase_order": 2,
            "label": f"Three Classical 6-Sided Dice ({d1}-{d2}-{d3} / {oracle['greek_dice_label']})",
            "ductus_provenance": "traditional_algorithmic",
            "recitation_refs": [locator],
            "units": dice_units,
        },
        {
            "phase_id": "3_apollo_header_and_homeric_oracle",
            "phase_order": 3,
            "label": "Phoebus Apollo Invocation, Athena Acrostic & Homeric Oracle Verse",
            "ductus_provenance": "attested_scribal_epigraphic",
            "recitation_refs": [locator],
            "units": greek_units,
        },
        {
            "phase_id": "4_pgm_vii_seal_charakteres",
            "phase_order": 4,
            "label": "Flanking P.Lond. I 121 (PGM VII) Ring-Tipped Charakteres",
            "ductus_provenance": "primary_manuscript_explicit",
            "recitation_refs": [locator],
            "units": char_units,
        },
    ]

    program = {
        "ir_version": "1.0",
        "tradition_id": "pgm_ancient_papyri",
        "entity_id": entity_id,
        "order_mode": "physical_fabrication_order",
        "canvas": {"width": 800.0, "height": 800.0, "units": "px", "physical_width_mm": 90.0},
        "semantic_plan": {
            "intent_or_tokens": [
                "Homeromanteion",
                entity_id,
                oracle["greek_dice_label"],
                oracle["epic_locus"] or "papyrus_lacuna",
            ],
            "canonical_tables": ["pgm_homeromanteion_216", "pgm_papyri_texts", "pgm_charakteres_catalog"],
            "foreign_keys": [witness_id, "first1kgreek_homer_tlg0012", "butler_1898_1900_homer_pd"],
            "historical_notes": [
                "PGM VII.1-148 & 155-167 (P.Lond. I 121) + P.Oxy. LVI 3831 + P.Bon. 3 (Suppl.Mag. II 77) 216-throw Homeric dice oracle.",
                "Throws 1..5 preserve the attested ΑΘΗΝΑ (Athena) acrostic; unattested lacunae are never fabricated.",
            ],
            "recitation_refs": [locator],
        },
        "phases": phases,
    }
    seq = 0
    for ph in program["phases"]:
        for un in ph["units"]:
            for st in un["strokes"]:
                seq += 1
                st["seq_id"] = seq
    validate_stroke_program(program)
    return program


def render_homeromanteion_svg(
    sqlite_path: Path | None = None,
    *,
    dice: tuple[int, int, int] | list[int] | None = None,
    seed: str | None = None,
    question: str = "",
    day_of_month: int | None = None,
    time_of_day: str | None = None,
    out_dir: Path = DEFAULT_OUT_DIR,
    theme: str = "papyrus",
    outline_text: bool = True,
    emit_stroke_ir: bool = False,
    use_param_hash_filename: bool = True,
) -> dict[str, Any]:
    """Render a deterministic Homeromanteion 3-dice oracle stele SVG (+ .audit.json and optional .strokes.json)."""
    if theme not in ("papyrus", "obsidian", "wax_parchment", "monochrome_etch"):
        raise ValueError(f"Unsupported Homeromanteion theme: {theme!r}")

    from mcp_server.homeromanteion import consult_homeromanteion

    oracle = consult_homeromanteion(
        sqlite_path or DEFAULT_SQLITE,
        dice=dice,
        seed=seed,
        day_of_month=day_of_month,
        time_of_day=time_of_day,
        question=question,
    )
    d1, d2, d3 = oracle["dice"]
    entity_id = f"pgm:homeromanteion:{d1}_{d2}_{d3}"
    witness_id = oracle["provenance"]["witness_id"]
    locator = oracle["provenance"]["locator"]

    has_uharfbuzz = importlib.util.find_spec("uharfbuzz") is not None
    effective_outline = bool(outline_text) and has_uharfbuzz

    out_dir.mkdir(parents=True, exist_ok=True)
    base_slug = entity_id.replace(":", "_")
    if use_param_hash_filename:
        sig = f"{entity_id}|{theme}|{effective_outline}|{day_of_month}|{time_of_day}|{question}"
        h8 = hashlib.sha256(sig.encode("utf-8")).hexdigest()[:8]
        slug_file = f"{base_slug}_{h8}{'_outlined' if effective_outline else ''}"
    else:
        slug_file = base_slug
    svg_path = out_dir / f"{slug_file}.svg"
    audit_path = out_dir / f"{slug_file}.audit.json"

    if theme == "obsidian":
        bg, ink, accent, muted = "#131110", "#f3ead8", "#d4a84f", "#b3a38a"
    elif theme == "monochrome_etch":
        bg, ink, accent, muted = "#ffffff", "#111111", "#111111", "#333333"
    else:
        bg, ink, accent, muted = "#f7f1e3", "#1d150e", "#7d2e18", "#5c4f3d"

    parts: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 800" width="800" height="800" '
        f'data-entity-id="{escape(entity_id)}" data-tradition="pgm_ancient_papyri" '
        f'data-witness-id="{escape(witness_id)}" data-theme="{theme}" '
        f'data-outlined="{str(effective_outline).lower()}">',
        f'  <rect x="0" y="0" width="800" height="800" fill="{bg}" data-role="canvas_background" />',
    ]

    font_manifest_sha256: str | None = None
    shape_lin = None
    if effective_outline:
        from mcp_server.engines.svg_text_outliner import get_font_manifest_sha256, shape_and_outline_linear
        font_manifest_sha256 = get_font_manifest_sha256()
        shape_lin = shape_and_outline_linear

    def _emit_line(text: str, script: str, font_size: float, x: float, y: float, fill: str, role: str, bold: bool = False) -> None:
        if any(0x2C80 <= ord(ch) <= 0x2CFF for ch in text):
            raise ValueError("Coptic Unicode characters must never be routed into EBGaramond TTF outliner")
        if effective_outline and shape_lin is not None:
            res = shape_lin(text, script=script, font_size=font_size, x=x, y=y, anchor="middle", bold=bold)
            d_compact = re.sub(r"(-?\d+)\.0\b", r"\1", re.sub(r"(-?\d+\.\d)\d+", r"\1", res["d"]))
            parts.append(f'  <g data-role="{role}" data-script="{script}" data-label-note="{escape(text)}"><path d="{d_compact}" fill="{fill}" /></g>')
        else:
            parts.append(
                f'  <text x="{x:.2f}" y="{y:.2f}" text-anchor="middle" dominant-baseline="central" '
                f'font-size="{font_size}" fill="{fill}" data-role="{role}" data-script="{script}">{escape(text)}</text>'
            )

    _emit_line("PGM VII HOMEROMANTEION - ORACLE OF PHOEBUS APOLLO", "latin", 15.0, 400.0, 40.0, ink, "pgm_title", bold=True)
    _emit_line(
        f"P.LOND. I 121 + P.OXY. LVI 3831 + P.BON. 3 | THROW #{oracle['throw_index']:03d} ({d1}-{d2}-{d3})",
        "mono", 8.8, 400.0, 64.0, muted, "pgm_subtitle",
    )

    # 1. Stele frame & dividers (fill="none" for clean 2D/KiCad/3D STL geometry extraction)
    parts.append('  <g data-role="pgm_structural_frames" data-script="geometry">')
    parts.append(f'    <rect x="76.00" y="96.00" width="648.00" height="636.00" fill="none" stroke="{ink}" stroke-width="1.8" data-label-note="Homeromanteion Outer Stele" />')
    parts.append(f'    <rect x="88.00" y="108.00" width="624.00" height="612.00" fill="none" stroke="{ink}" stroke-width="1.2" data-label-note="Homeromanteion Inner Shrine" />')
    for y_div, note_d in ((184.0, "Apollo Band"), (346.0, "Dice Band"), (564.0, "Calendar Band")):
        parts.append(f'    <line x1="88.00" y1="{y_div:.2f}" x2="712.00" y2="{y_div:.2f}" stroke="{ink}" stroke-width="1.2" data-label-note="{note_d}" />')
    parts.append("  </g>")

    # 2. Apollo opening prayer line 1 + Athena acrostic seal
    apollo_l1 = oracle["apollo_opening_prayer"][0]["greek_hexameter"]
    _emit_line(apollo_l1, "greek", 14.2, 360.0, 136.0, accent, "pgm_greek_inscription")
    _emit_line("APOLLO CENTO PRAYER (IL. 16.514 / P.OXY. 3831) | ACROSTIC SEAL: ATHENA", "mono", 8.2, 360.0, 164.0, muted, "inner_text")
    ath_lay = layout_greek_epigraphic_word("ΑΘΗΝΑ", cx=654.0, cy=146.0, font_size=13.5, letter_spacing_factor=0.92)
    parts.append('  <g data-role="pgm_greek_inscription" data-script="greek_epigraphic" data-label-note="Athena Acrostic Seal">')
    for st in ath_lay["strokes"]:
        parts.append(f'    <path d="{st["d"]}" fill="none" stroke="{accent}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />')
    parts.append("  </g>")

    # 3. Flanking PGM VII Charakteres + 3 classical 6-sided dice & Milesian numerals
    for cid, px, py in (("pgm:charakter:13", 144.0, 248.0), ("pgm:charakter:14", 656.0, 248.0)):
        lay = layout_pgm_charakter(cid, cx=px, cy=py, size=56.0)
        parts.append(f'  <g data-role="pgm_charakter" data-charakter-id="{cid}" data-script="geometry">')
        for st in lay["strokes"]:
            col = accent if st["stroke_role"] == "charakter_ringlet" else ink
            parts.append(f'    <path d="{st["d"]}" fill="none" stroke="{col}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" />')
        parts.append("  </g>")

    parts.append('  <g data-role="homeromanteion_dice" data-script="geometry">')
    for idx, (dv, dcx) in enumerate(zip((d1, d2, d3), (260.0, 400.0, 540.0)), start=1):
        parts.append(
            f'    <rect x="{dcx - 36.0:.2f}" y="212.00" width="72.00" height="72.00" '
            f'fill="none" stroke="{ink}" stroke-width="1.9" data-label-note="Die {idx} = {dv}" />'
        )
        for ox, oy in _DICE_PIP_OFFSETS[dv]:
            px, py = dcx + ox * 36.0, 248.0 + oy * 36.0
            parts.append(f'    <circle cx="{px:.2f}" cy="{py:.2f}" r="5.20" fill="none" stroke="{accent}" stroke-width="2.2" data-label-note="Pip" />')
            parts.append(f'    <circle cx="{px:.2f}" cy="{py:.2f}" r="2.00" fill="none" stroke="{accent}" stroke-width="1.8" data-label-note="Pip Core" />')
        num_lay = layout_greek_epigraphic_word(_MILESIAN_DIE_UPPER[dv], cx=dcx, cy=305.0, font_size=17.0)
        for st in num_lay["strokes"]:
            parts.append(f'    <path d="{st["d"]}" fill="none" stroke="{ink}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" />')
    parts.append("  </g>")

    locus_tag = oracle["epic_locus"] if oracle["epic_locus"] else "PAPYRUS LACUNA"
    _emit_line(f"CAST {d1}-{d2}-{d3} (THROW #{oracle['throw_index']:03d} / 216) | SOURCE: {locus_tag}", "mono", 8.8, 400.0, 332.0, muted, "inner_text")

    # 4. Homeric Hexameter (EBGaramond script="greek") + Samuel Butler PD translation
    if oracle["attestation_status"] != "papyrus_lacuna" and oracle["greek_hexameter"]:
        g_wrapped = textwrap.wrap(oracle["greek_hexameter"], width=50) or [oracle["greek_hexameter"]]
        for l_idx, g_line in enumerate(g_wrapped[:2]):
            _emit_line(g_line, "greek", 16.5, 400.0, 386.0 + l_idx * 26.0, ink, "pgm_greek_inscription")
        b_wrapped = textwrap.wrap(f'"{oracle["english_butler_pd"]}"', width=66)
        for l_idx, b_line in enumerate(b_wrapped[:3]):
            _emit_line(b_line, "latin", 12.6, 400.0, 452.0 + l_idx * 21.0, ink, "inner_text")
        gist_short = (oracle["oracular_gist_en"] or "")[:78]
        _emit_line(f"ORACULAR GIST: {gist_short}", "mono", 8.2, 400.0, 538.0, accent, "inner_text")
    else:
        _emit_line("[ PAPYRUS LACUNA - UNRESTORED IN P.LOND. I 121 & P.OXY. LVI 3831 ]", "mono", 10.2, 400.0, 412.0, accent, "inner_text")
        note_wrapped = textwrap.wrap(oracle["papyrus_witness_note"], width=66)
        for l_idx, n_line in enumerate(note_wrapped[:3]):
            _emit_line(n_line, "latin", 12.2, 400.0, 458.0 + l_idx * 22.0, ink, "inner_text")

    # 5. PGM VII.155-167 Hemerologion timing band
    cal = oracle["calendar_ruling"]
    if cal["checked"]:
        status_tok = "PERMITTED" if cal["is_permitted"] else "FORBIDDEN (DO NOT CONSULT)"
        cal_hdr = f"HEMEROLOGION DAY {cal['day_of_month']} ({cal['time_of_day'] or 'ANY'}): {status_tok}"
        _emit_line(cal_hdr, "mono", 9.0, 400.0, 592.0, accent if not cal["is_permitted"] else ink, "inner_text")
        if cal["greek_rubric"]:
            _emit_line(cal["greek_rubric"], "greek", 15.5, 400.0, 624.0, accent, "pgm_greek_inscription")
    else:
        _emit_line("HEMEROLOGION (PGM VII.155-167): 30-DAY LUNAR TIMING GATE READY", "mono", 9.0, 400.0, 604.0, ink, "inner_text")
    _emit_line(cal["ruling_en"][:78], "latin", 11.8, 400.0, 658.0, muted, "inner_text")
    _emit_line(
        f"WITNESSES: {witness_id} | first1kgreek_homer_tlg0012 | butler_1898_1900_homer_pd",
        "mono", 7.8, 400.0, 696.0, muted, "inner_text",
    )

    footer = f"{entity_id} | {witness_id} | {locator[:56]}"
    _emit_line(footer, "mono", 8.2, 400.0, 766.0, muted, "pgm_footer")
    parts.append("</svg>")

    svg_text = "\n".join(parts) + "\n"
    if effective_outline and "<text" in svg_text:
        raise RuntimeError(f"Outline mode violation: <text> detected in {svg_path.name}")

    svg_path.write_text(svg_text, encoding="utf-8")
    svg_sha = hashlib.sha256(svg_text.encode("utf-8")).hexdigest()

    stroke_ir_summary: dict[str, Any] | None = None
    if emit_stroke_ir:
        prog = compile_homeromanteion_stroke_program(
            sqlite_path,
            dice=(d1, d2, d3),
            day_of_month=day_of_month,
            time_of_day=time_of_day,
            question=question,
        )
        ir_path = out_dir / f"{slug_file}.strokes.json"
        ir_path.write_text(json.dumps(prog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        total_strokes = sum(len(u["strokes"]) for p_ in prog["phases"] for u in p_["units"])
        stroke_ir_summary = {"path": str(ir_path), "phases": len(prog["phases"]), "total_strokes": total_strokes}

    audit = {
        "entity_id": entity_id,
        "tradition_id": "pgm_ancient_papyri",
        "diagram_type": "homeromanteion_oracle_stele",
        "dice": [d1, d2, d3],
        "throw_index": oracle["throw_index"],
        "greek_dice_label": oracle["greek_dice_label"],
        "attestation_status": oracle["attestation_status"],
        "epic_locus": oracle["epic_locus"],
        "witness_id": witness_id,
        "locator": locator,
        "theme": theme,
        "outlined": effective_outline,
        "text_mode": "outlined" if effective_outline else "text",
        "text_element_count": svg_text.count("<text"),
        "text_tag_count": svg_text.count("<text"),
        "svg_sha256": svg_sha,
        "font_manifest_sha256": font_manifest_sha256,
    }
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "entity_id": entity_id,
        "oracle": oracle,
        "svg_path": str(svg_path),
        "audit_path": str(audit_path),
        "svg_sha256": svg_sha,
        "stroke_ir": stroke_ir_summary,
    }


def run_self_test(sqlite_path: Path | None = None, require_outline: bool = False) -> None:
    target_db = sqlite_path if sqlite_path is not None else DEFAULT_SQLITE
    has_uharfbuzz = importlib.util.find_spec("uharfbuzz") is not None
    if require_outline and not has_uharfbuzz:
        raise RuntimeError("--require-outline specified, but uharfbuzz is not installed")
    use_outline = True if require_outline else has_uharfbuzz
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        for dtype in (*STANDARD_12_DIAGRAMS, "custom_schema"):
            res = render_pgm_diagram(
                target_db,
                diagram_type=dtype,
                out_dir=td_path,
                outline_text=use_outline,
                theme="wax_parchment",
                emit_stroke_ir=True,
                custom_voces="ΑΒΡΑΣΑΞϚϘϠ" if dtype == "custom_schema" else None,
                custom_schema_kind="climate_right_triangle" if dtype == "custom_schema" else "pterygoma_triangle",
                use_param_hash_filename=(dtype == "custom_schema"),
            )
            svg_txt = Path(res["svg_path"]).read_text(encoding="utf-8")
            assert "<svg" in svg_txt and "</svg>" in svg_txt, f"Invalid SVG XML in {dtype}"
            if use_outline:
                assert "<text" not in svg_txt, f"Unexpected <text> in {dtype}"
            assert res["stroke_ir"] is not None and res["stroke_ir"]["total_strokes"] > 0
            ir = json.loads(Path(res["stroke_ir"]["path"]).read_text(encoding="utf-8"))
            roles = {s["stroke_role"] for p in ir["phases"] for u in p["units"] for s in u["strokes"]}
            assert roles & {"greek_stroke", "charakter_stroke", "charakter_ringlet"}, f"Missing PGM roles in {dtype}"
        import sqlite3 as _sq3
        hom_db = target_db
        has_hom_tbl = False
        if hom_db.is_file():
            _c = _sq3.connect(f"file:{hom_db}?mode=ro", uri=True)
            has_hom_tbl = bool(_c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pgm_homeromanteion_216'").fetchone())
            _c.close()
        if not has_hom_tbl:
            hom_db = td_path / "selftest_hom.sqlite"
            _c = _sq3.connect(str(hom_db))
            _c.execute("CREATE TABLE witnesses (witness_id TEXT PRIMARY KEY, work_title TEXT, license TEXT, url TEXT)")
            _c.execute("INSERT INTO witnesses VALUES ('idp_dclp_pgm_epidoc', 'DCLP', 'CC-BY-3.0', 'https://papyri.info')")
            _c.execute("CREATE TABLE pgm_homeromanteion_216 (throw_index INT PRIMARY KEY, tradition_id TEXT, die_1 INT, die_2 INT, die_3 INT, greek_dice_label TEXT, attestation_status TEXT, papyrus_witness_note TEXT, epic_source TEXT, epic_book INT, epic_line INT, epic_locus TEXT, greek_hexameter TEXT, english_butler_pd TEXT, oracular_gist_en TEXT, oracular_gist_zh TEXT, witness_id TEXT, locator TEXT)")
            _hom_json = ROOT / "traditions/pgm_ancient_papyri/homeromanteion_216.json"
            _r2 = json.loads(_hom_json.read_text(encoding="utf-8"))[1] if _hom_json.is_file() else {
                "throw_index": 2, "tradition_id": "pgm_ancient_papyri", "die_1": 1, "die_2": 1, "die_3": 2,
                "greek_dice_label": "ααβ", "attestation_status": "extant_complete",
                "papyrus_witness_note": "P.Oxy. LVI 3831 & P.Bon. 3", "epic_source": "Iliad", "epic_book": 5,
                "epic_line": 124, "epic_locus": "Il. 5.124",
                "greek_hexameter": "θαρσῶν νῦν Διόμηδες ἐπὶ Τρώεσσι μάχεσθαι:",
                "english_butler_pd": "“Fear not, Diomed, to do battle with the Trojans, for I have set in your heart the spirit of your knightly father Tydeus.”",
                "oracular_gist_en": "Cast off hesitation and advance into the contest: ancestral vigor and Athena's patronage fortify your resolve.",
                "oracular_gist_zh": "雅典娜临阵勉励狄奥墨得斯：神明已将父辈刚勇注入胸臆，尽管放胆迎战，不必畏缩迟疑。",
                "witness_id": "idp_dclp_pgm_epidoc", "locator": "P.Oxy. LVI 3831 throw 2 (Il. 5.124)",
            }
            _c.execute("INSERT INTO pgm_homeromanteion_216 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (_r2["throw_index"], _r2["tradition_id"], _r2["die_1"], _r2["die_2"], _r2["die_3"], _r2["greek_dice_label"], _r2["attestation_status"], _r2["papyrus_witness_note"], _r2["epic_source"], _r2["epic_book"], _r2["epic_line"], _r2["epic_locus"], _r2["greek_hexameter"], _r2["english_butler_pd"], _r2["oracular_gist_en"], _r2["oracular_gist_zh"], _r2["witness_id"], _r2["locator"]))
            _c.commit()
            _c.close()
        h_res = render_homeromanteion_svg(hom_db, dice=(1, 1, 2), day_of_month=1, time_of_day="morning", out_dir=td_path, outline_text=use_outline, theme="papyrus", emit_stroke_ir=True)
        h_svg = Path(h_res["svg_path"]).read_text(encoding="utf-8")
        if use_outline:
            assert "<text" not in h_svg, "Unexpected <text> in Homeromanteion SVG"
        h_ir = json.loads(Path(h_res["stroke_ir"]["path"]).read_text(encoding="utf-8"))
        h_roles = {s["stroke_role"] for p_ in h_ir["phases"] for u in p_["units"] for s in u["strokes"]}
        assert {"dice_frame", "dice_pip", "greek_stroke"}.issubset(h_roles)
    mode_tag = "outlined (0 <text>)" if use_outline else "fallback text-mode (no uharfbuzz)"
    print(f"[PASS] render_pgm_svg 自检通过 ({mode_tag}, 12 标准图版 + 自定义古数符图版 & Stroke-IR 校验通过)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Render PGM Papyri SVGs & Ritual Stroke-IR (v6.0.0)")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument(
        "--diagram",
        choices=[*STANDARD_12_DIAGRAMS, "custom_schema", "all"],
        default="all",
    )
    parser.add_argument("--theme", choices=["wax_parchment", "monochrome_etch"], default="wax_parchment")
    parser.add_argument("--custom-voces", type=str, default=None)
    parser.add_argument(
        "--custom-schema-kind",
        choices=["pterygoma_triangle", "climate_right_triangle", "vowel_7x7_square", "botrydon_diamond", "palindrome_ring"],
        default="pterygoma_triangle",
    )
    parser.add_argument("--custom-charakteres", nargs="*", default=None)
    parser.add_argument("--outline-text", action="store_true")
    parser.add_argument("--emit-stroke-ir", action="store_true")
    parser.add_argument("--require-outline", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        run_self_test(args.sqlite, require_outline=args.require_outline)
        return

    targets = list(STANDARD_12_DIAGRAMS) if args.diagram == "all" else [args.diagram]
    for dt in targets:
        res = render_pgm_diagram(
            args.sqlite,
            diagram_type=dt,
            out_dir=args.out_dir,
            outline_text=args.outline_text,
            theme=args.theme,
            emit_stroke_ir=args.emit_stroke_ir,
            custom_voces=args.custom_voces if dt == "custom_schema" else None,
            custom_schema_kind=args.custom_schema_kind,
            custom_charakter_ids=args.custom_charakteres if dt == "custom_schema" else None,
            use_param_hash_filename=(dt == "custom_schema"),
        )
        print(f"[OK] {res['entity_id']} -> {res['svg_path']} (sha256={res['svg_sha256'][:12]})")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[PGM RENDER FAILED] {exc}", file=sys.stderr)
        sys.exit(1)
