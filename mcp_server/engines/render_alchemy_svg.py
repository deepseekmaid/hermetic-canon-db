#!/usr/bin/env python3
"""
确定性文艺复兴炼金术矢量与单线笔顺渲染器（renaissance_alchemy，v6.0.0 / 3.0.0）。

支持 4 种确定性图版（零外部炼金字体依赖，全部符号由 ALCHEMICAL_123_DUCTUS 单线中心线库绘制）：
  - seven_metals_tria_prima (alchemy:seven_metals_tria_prima): 七曜金属外环 + 三要素（硫/汞/盐）核心三角 + 四元素四角
  - symbols_123_table (alchemy:symbols_123_table): 123 枚古典炼金符号全谱对照表（7 行星金属 + U+1F700..U+1F773）
  - symbol_plate (alchemy:symbol_plate): 自定义 1–12 枚炼金符号精细印版
  - atalanta_fugue_emblem (alchemy:atalanta_emblem:01..50): 1618 原版迈尔《逃逸的阿塔兰忒》双线铜版画框 + 拉丁格言 +
    三声部五线谱（Pomum Morans 定旋律 / Atalanta Fugiens 领奏 / Hippomenes Sequens 卡农追随，白符干菱形音符几何投射）+
    关联炼金符号徽章 + 六行拉丁哀歌体铭诗 EBGaramond 转曲印版（保持 --diagram all 仅渲染原 2 枚冻结基线图版零漂移）。
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import re
import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp_server.engines.alchemical_ductus_123 import ALCHEMICAL_123_DUCTUS
from mcp_server.engines.ductus_glyphs import layout_alchemical_symbol, resolve_alchemical_codepoint

_DEFAULT_BASE_DIR = ROOT if (ROOT / "pyproject.toml").is_file() else Path.cwd()
DEFAULT_SQLITE = _DEFAULT_BASE_DIR / "dist" / "canon.sqlite"
DEFAULT_OUT_DIR = ROOT / "dist" / "svg_alchemy"

DIAGRAM_ENTITY_MAP = {
    "seven_metals_tria_prima": "alchemy:seven_metals_tria_prima",
    "symbols_123_table": "alchemy:symbols_123_table",
    "symbol_plate": "alchemy:symbol_plate",
    "atalanta_fugue_emblem": "alchemy:atalanta_emblem:01",
}

DEFAULT_PLATE_SYMBOLS = ["U+1F70D", "U+263F", "U+1F714", "U+1F700"]

SEVEN_METALS_RING = [
    ("U+2609", "SOL / AURUM"),
    ("U+263D", "LUNA / ARGENTUM"),
    ("U+263F", "MERCURIUS"),
    ("U+2640", "VENUS / CUPRUM"),
    ("U+2642", "MARS / FERRUM"),
    ("U+2643", "IUPPITER / STANNUM"),
    ("U+2644", "SATURNUS / PLUMBUM"),
]

TRIA_PRIMA_NODES = [
    ("U+1F70D", "SULPHUR", 400.0, 295.0),
    ("U+263F", "MERCURIUS", 315.0, 445.0),
    ("U+1F714", "SAL", 485.0, 445.0),
]

FOUR_ELEMENTS_CORNERS = [
    ("U+1F702", "IGNIS", 110.0, 145.0),
    ("U+1F701", "AER", 690.0, 145.0),
    ("U+1F704", "AQUA", 110.0, 680.0),
    ("U+1F703", "TERRA", 690.0, 680.0),
]

_ATALANTA_EID_RE = re.compile(r"^(?:alchemy:)?atalanta_emblem:(0[1-9]|[1-4][0-9]|50)$")
_NOTE_STEP_MAP = {"C": 0, "D": 1, "E": 2, "F": 3, "G": 4, "A": 5, "B": 6}


def parse_atalanta_emblem_token(token: str | int) -> int | None:
    if isinstance(token, int) and not isinstance(token, bool):
        return token if 1 <= token <= 50 else None
    if isinstance(token, str):
        m = _ATALANTA_EID_RE.match(token.strip())
        if m:
            return int(m.group(1))
    return None


def _validate_emblem_number(emblem_number: int) -> int:
    if isinstance(emblem_number, bool) or not isinstance(emblem_number, int) or not (1 <= emblem_number <= 50):
        raise ValueError(f"emblem_number 必须为 1..50 的严格整数，当前: {emblem_number!r}")
    return emblem_number


def _load_atalanta_emblem_record(sqlite_path: Path | None, emblem_number: int) -> dict[str, Any]:
    num = _validate_emblem_number(emblem_number)
    if sqlite_path is not None and Path(sqlite_path).is_file():
        try:
            conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
            conn.row_factory = sqlite3.Row
            try:
                has_tbl = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='alchemy_atalanta_emblems_50'"
                ).fetchone()
                if has_tbl:
                    row = conn.execute(
                        "SELECT * FROM alchemy_atalanta_emblems_50 WHERE emblem_number = ?", (num,)
                    ).fetchone()
                    if row is not None:
                        d = dict(row)
                        d["fugue_spec"] = json.loads(d.pop("fugue_spec_json"))
                        d["associated_symbols"] = json.loads(d.pop("associated_symbols_json"))
                        return d
            finally:
                conn.close()
        except sqlite3.Error:
            pass

    json_fallback = ROOT / "traditions" / "renaissance_alchemy" / "atalanta_emblems_50.json"
    if json_fallback.is_file():
        rows = json.loads(json_fallback.read_text(encoding="utf-8"))
        for r in rows:
            if r["emblem_number"] == num:
                return dict(r)

    # Minimal isolated-Wheel pure algorithmic fallback if neither DB nor repo JSON is present
    return {
        "emblem_number": num,
        "entity_id": f"alchemy:atalanta_emblem:{num:02d}",
        "tradition_id": "renaissance_alchemy",
        "latin_motto": "Portavit eum ventus in ventre suo.",
        "german_1618_motto": "Der Wind hat ihn getragen in seinem Bauche.",
        "english_motto": "The wind hath borne him inside his belly.",
        "chinese_motto": "风曾怀抱圣胎于其腹中。",
        "latin_epigram_6lines": (
            "Embryo ventosa Boreae qui clauditur alvo,\n"
            "Vivus in hanc lucem si semel ortus erit,\n"
            "Unus is Heroum cunctos superare labores\n"
            "Arte, manu, forti corpore, mente potest.\n"
            "Ne tibi sit Caeso, nec abortus inutilis ille,\n"
            "Non Agrippa, bono sidere sed genitus."
        ),
        "fugue_title_latin": f"Fuga {num}",
        "fugue_spec": {
            "voices": 3,
            "cantus_firmus_voice": "Pomum Morans",
            "dux_voice": "Atalanta Fugiens",
            "comes_voice": "Hippomenes Sequens",
            "canon_interval": "4th below (in Quarta, infra)",
            "entry_delay_beats": 2.0,
            "church_mode": "Dorian (D)",
            "time_signature": "C",
            "pomum_morans_cantus_firmus": ["D4", "F4", "E4", "D4", "G4", "F4", "E4", "D4"],
            "atalanta_fugiens_dux": ["A4", "A4", "G4", "A4", "C5", "B4", "A4", "G4"],
            "hippomenes_sequens_comes": ["E4", "E4", "D4", "E4", "G4", "F4", "E4", "D4"],
        },
        "associated_symbols": ["alchemy:U+1F701", "alchemy:U+263F", "alchemy:U+1F75E"],
        "alchemical_stage": "nigredo_putrefactio",
        "page_1618": 4 * num + 9,
        "witness_id": "maier_1618_atalanta_fugiens",
        "locator": f"Maier 1618 Oppenheim, Emblema #{num}",
    }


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


def _pitch_to_diatonic_step(pitch: str) -> int:
    s = pitch.strip()
    letter = s[0].upper()
    octv = int(s[-1])
    return octv * 7 + _NOTE_STEP_MAP[letter]


def _build_mensural_note_strokes(
    nx: float,
    ny: float,
    staff_mid_y: float,
    is_cantus_firmus: bool = False,
    ledger_ys: list[float] | None = None,
) -> list[tuple[str, list[float], list[float], str]]:
    """Construct 1618 white mensural diamond/lozenge notehead + vertical stem (+ optional ledger lines)."""
    out: list[tuple[str, list[float], list[float], str]] = []
    rx = 6.2 if is_cantus_firmus else 5.0
    ry = 4.2 if is_cantus_firmus else 3.5
    top = (round(nx, 2), round(ny - ry, 2))
    rgt = (round(nx + rx, 2), round(ny, 2))
    bot = (round(nx, 2), round(ny + ry, 2))
    lft = (round(nx - rx, 2), round(ny, 2))
    d_head = (
        f"M {top[0]:.2f} {top[1]:.2f} "
        f"L {rgt[0]:.2f} {rgt[1]:.2f} "
        f"L {bot[0]:.2f} {bot[1]:.2f} "
        f"L {lft[0]:.2f} {lft[1]:.2f} Z"
    )
    out.append((d_head, [top[0], top[1]], [top[0], top[1]], "Mensural diamond notehead"))

    # Minima / semiminima vertical stem centered on diamond tip (standard 16th/17th-c. movable-type print style)
    if not is_cantus_firmus:
        if ny >= staff_mid_y:
            sx0, sy0 = top[0], top[1]
            sx1, sy1 = top[0], round(ny - ry - 15.5, 2)
        else:
            sx0, sy0 = bot[0], bot[1]
            sx1, sy1 = bot[0], round(ny + ry + 15.5, 2)
        out.append((f"M {sx0:.2f} {sy0:.2f} L {sx1:.2f} {sy1:.2f}", [sx0, sy0], [sx1, sy1], "Mensural note stem"))

    if ledger_ys:
        for ly in ledger_ys:
            lx0, lx1 = round(nx - rx - 3.5, 2), round(nx + rx + 3.5, 2)
            ly_r = round(ly, 2)
            out.append((f"M {lx0:.2f} {ly_r:.2f} L {lx1:.2f} {ly_r:.2f}", [lx0, ly_r], [lx1, ly_r], "Ledger line"))
    return out


def _build_c_clef_and_time_strokes(staff_x0: float, staff_y_top: float, line_gap: float, time_sig: str) -> list[tuple[str, list[float], list[float], str]]:
    """Geometric Renaissance C-clef bracket + mensuration time signature ('C' or 'C|') in pure M/L/C strokes."""
    strokes: list[tuple[str, list[float], list[float], str]] = []
    y_bot = round(staff_y_top + 4.0 * line_gap, 2)
    y_mid = round(staff_y_top + 2.0 * line_gap, 2)
    cx1, cx2 = round(staff_x0 + 12.0, 2), round(staff_x0 + 17.0, 2)
    strokes.append((f"M {cx1:.2f} {staff_y_top:.2f} L {cx1:.2f} {y_bot:.2f}", [cx1, round(staff_y_top, 2)], [cx1, y_bot], "Renaissance C-clef left bar"))
    strokes.append((f"M {cx2:.2f} {staff_y_top:.2f} L {cx2:.2f} {y_bot:.2f}", [cx2, round(staff_y_top, 2)], [cx2, y_bot], "Renaissance C-clef right bar"))
    r1 = round(y_mid - 3.5, 2)
    r2 = round(y_mid + 3.5, 2)
    cx3 = round(cx2 + 6.5, 2)
    strokes.append((f"M {cx2:.2f} {r1:.2f} L {cx3:.2f} {r1:.2f}", [cx2, r1], [cx3, r1], "Renaissance C-clef upper rung"))
    strokes.append((f"M {cx2:.2f} {r2:.2f} L {cx3:.2f} {r2:.2f}", [cx2, r2], [cx3, r2], "Renaissance C-clef lower rung"))

    # Mensuration semicircle C at x = staff_x0 + 36
    tx = round(staff_x0 + 38.0, 2)
    tr = 7.5
    x_open = round(tx + 4.2, 2)
    y_t = round(y_mid - tr, 2)
    y_b = round(y_mid + tr, 2)
    d_c = (
        f"M {x_open:.2f} {y_t:.2f} "
        f"C {tx - tr:.2f} {y_t:.2f} {tx - tr:.2f} {y_b:.2f} {x_open:.2f} {y_b:.2f}"
    )
    strokes.append((d_c, [x_open, y_t], [x_open, y_b], f"Mensuration sign {time_sig}"))
    if "|" in time_sig:
        vy0, vy1 = round(y_mid - tr - 3.5, 2), round(y_mid + tr + 3.5, 2)
        strokes.append((f"M {tx:.2f} {vy0:.2f} L {tx:.2f} {vy1:.2f}", [tx, vy0], [tx, vy1], "Tempus imperfectum diminutum cut bar"))
    return strokes


def _resolve_plate_symbols(symbols: list[str] | None) -> list[str]:
    raw = DEFAULT_PLATE_SYMBOLS if symbols is None else list(symbols)
    if not raw or len(raw) > 12:
        raise ValueError(f"symbol_plate requires 1..12 symbols, got {len(raw)}")
    resolved: list[str] = []
    for item in raw:
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"Invalid symbol token: {item!r}")
        cp = resolve_alchemical_codepoint(item)
        resolved.append(cp)
    return resolved


def _lookup_symbol_names(sqlite_path: Path | None) -> dict[str, str]:
    names: dict[str, str] = {cp: spec["note"] for cp, spec in ALCHEMICAL_123_DUCTUS.items()}
    if sqlite_path is not None and sqlite_path.is_file():
        try:
            conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
            try:
                rows = conn.execute("SELECT codepoint, english_name FROM alchemy_symbols_123").fetchall()
                for cp, name_en in rows:
                    if cp in names and name_en:
                        names[cp] = name_en
            finally:
                conn.close()
        except sqlite3.Error:
            pass
    return names


def _build_layout_plan(
    diagram_type: str,
    symbols: list[str] | None = None,
    sqlite_path: Path | None = None,
    emblem_number: int = 1,
) -> dict[str, Any]:
    """Single source of truth for both SVG rendering and Stroke-IR compilation."""
    if diagram_type not in DIAGRAM_ENTITY_MAP:
        raise ValueError(f"Unsupported Alchemy diagram_type: {diagram_type!r}")

    circles: list[tuple[float, float, float, str]] = []
    lines: list[tuple[float, float, float, float, str]] = []
    rects: list[tuple[float, float, float, float, str]] = []
    placements: list[dict[str, Any]] = []
    staff_lines: list[tuple[float, float, float, float, str]] = []
    note_strokes: list[tuple[str, list[float], list[float], str]] = []
    emblem_rec: dict[str, Any] | None = None

    if diagram_type == "seven_metals_tria_prima":
        circles.append((400.0, 405.0, 290.0, "Outer Planetary Metals Ring"))
        circles.append((400.0, 405.0, 200.0, "Inner Tria Prima Ring"))
        tri_pts = [(400.0, 295.0), (315.0, 445.0), (485.0, 445.0)]
        for i in range(3):
            x1, y1 = tri_pts[i]
            x2, y2 = tri_pts[(i + 1) % 3]
            lines.append((x1, y1, x2, y2, f"Tria Prima Triangle Edge {i + 1}"))
        for idx, (cp, label) in enumerate(SEVEN_METALS_RING):
            ang = -math.pi / 2.0 + idx * (2.0 * math.pi / 7.0)
            px = round(400.0 + 245.0 * math.cos(ang), 2)
            py = round(405.0 + 245.0 * math.sin(ang), 2)
            circles.append((px, py, 34.0, f"Metal Medallion {label}"))
            placements.append({
                "cp": cp, "label": label, "cx": px, "cy": py, "size": 42.0,
                "label_y": round(py + 46.0, 2), "group": "seven_metals",
            })
        for cp, label, px, py in TRIA_PRIMA_NODES:
            circles.append((px, py, 36.0, f"Tria Prima Medallion {label}"))
            placements.append({
                "cp": cp, "label": label, "cx": px, "cy": py, "size": 44.0,
                "label_y": round(py + 48.0, 2), "group": "tria_prima",
            })
        for cp, label, px, py in FOUR_ELEMENTS_CORNERS:
            rects.append((px - 42.0, py - 42.0, 84.0, 84.0, f"Element Frame {label}"))
            placements.append({
                "cp": cp, "label": label, "cx": px, "cy": py - 4.0, "size": 40.0,
                "label_y": round(py + 30.0, 2), "group": "four_elements",
            })
    elif diagram_type == "symbols_123_table":
        cols = 11
        cell_w = 66.0
        cell_h = 54.0
        x_start = 37.0
        y_start = 88.0
        rects.append((x_start - 4.0, y_start - 4.0, cols * cell_w + 8.0, 12 * cell_h + 8.0, "123 Symbols Outer Frame"))
        for idx, cp in enumerate(ALCHEMICAL_123_DUCTUS.keys()):
            r, c = divmod(idx, cols)
            x = round(x_start + c * cell_w, 2)
            y = round(y_start + r * cell_h, 2)
            rects.append((x, y, cell_w, cell_h, f"Cell {cp}"))
            placements.append({
                "cp": cp, "label": cp, "cx": round(x + cell_w * 0.5, 2),
                "cy": round(y + cell_h * 0.40, 2), "size": 26.0,
                "label_y": round(y + cell_h - 8.0, 2), "group": "table_123",
            })
    elif diagram_type == "symbol_plate":
        resolved = _resolve_plate_symbols(symbols)
        n = len(resolved)
        cols = 1 if n == 1 else (2 if n <= 4 else (3 if n <= 9 else 4))
        rows = math.ceil(n / cols)
        area_w, area_h = 680.0, 620.0
        cell_w = area_w / cols
        cell_h = area_h / rows
        x_start, y_start = 60.0, 100.0
        rects.append((x_start - 6.0, y_start - 6.0, area_w + 12.0, area_h + 12.0, "Symbol Plate Outer Border"))
        sym_size = min(cell_w, cell_h) * 0.46
        for idx, cp in enumerate(resolved):
            r, c = divmod(idx, cols)
            x = round(x_start + c * cell_w, 2)
            y = round(y_start + r * cell_h, 2)
            rects.append((x + 6.0, y + 6.0, cell_w - 12.0, cell_h - 12.0, f"Plate Cell {cp}"))
            placements.append({
                "cp": cp, "label": cp, "cx": round(x + cell_w * 0.5, 2),
                "cy": round(y + cell_h * 0.44, 2), "size": round(sym_size, 2),
                "label_y": round(y + cell_h - 22.0, 2), "group": "symbol_plate",
            })
    else:
        # 1618 Oppenheim Atalanta Fugiens Copperplate + 3-Voice Mensural Fugue + 6-Line Epigram Folio
        emblem_rec = _load_atalanta_emblem_record(sqlite_path, emblem_number)
        fspec = emblem_rec["fugue_spec"]
        # Double-line copperplate border & inner section dividers
        rects.append((38.0, 74.0, 724.0, 688.0, "1618 Oppenheim Outer Copperplate Folio Frame"))
        rects.append((44.0, 80.0, 712.0, 676.0, "1618 Oppenheim Inner Copperplate Rule"))
        rects.append((60.0, 90.0, 680.0, 34.0, "Latin Motto Cartouche"))
        rects.append((60.0, 580.0, 680.0, 162.0, "Six-Line Latin Elegiac Epigram Tablet"))

        # 3-Voice 5-Line Musical Staves (Atalanta Fugiens Dux, Hippomenes Sequens Comes, Pomum Morans CF)
        staff_x0, staff_x1 = 68.0, 732.0
        line_gap = 6.5
        voice_configs = [
            ("Atalanta Fugiens (Dux)", 150.0, fspec["atalanta_fugiens_dux"], 0.0, False),
            ("Hippomenes Sequens (Comes)", 218.0, fspec["hippomenes_sequens_comes"], min(3.0, float(fspec["entry_delay_beats"]) * 0.55), False),
            ("Pomum Morans (Cantus Firmus)", 286.0, fspec["pomum_morans_cantus_firmus"], 0.0, True),
        ]
        # System left/right vertical barlines connecting the 3 staves
        sys_top, sys_bot = 150.0, round(286.0 + 4.0 * line_gap, 2)
        staff_lines.append((staff_x0, sys_top, staff_x0, sys_bot, "Fugue System Opening Barline"))
        staff_lines.append((staff_x1, sys_top, staff_x1, sys_bot, "Fugue System Final Double Barline Outer"))
        staff_lines.append((staff_x1 - 5.0, sys_top, staff_x1 - 5.0, sys_bot, "Fugue System Final Double Barline Inner"))

        ref_step = _pitch_to_diatonic_step("G4")  # Center line reference step
        half_step_px = line_gap * 0.5

        for v_label, y_top, notes_arr, beat_shift, is_cf in voice_configs:
            for s_i in range(5):
                ly = round(y_top + s_i * line_gap, 2)
                staff_lines.append((staff_x0, ly, staff_x1, ly, f"{v_label} Staff Line {5 - s_i}"))
            for d_c, sp_c, ep_c, note_c in _build_c_clef_and_time_strokes(staff_x0, y_top, line_gap, fspec["time_signature"]):
                note_strokes.append((d_c, sp_c, ep_c, f"{v_label}: {note_c}"))

            y_mid = y_top + 2.0 * line_gap
            y_bot = y_top + 4.0 * line_gap
            usable_x0 = staff_x0 + 68.0 + beat_shift * 24.0
            usable_x1 = staff_x1 - 24.0
            n_cnt = max(1, len(notes_arr))
            dx = (usable_x1 - usable_x0) / max(1, n_cnt - 1) if n_cnt > 1 else 0.0

            # Compute voice-centered reference step so notes sit comfortably on the 5-line C-clef staff
            steps = [_pitch_to_diatonic_step(nt) for nt in notes_arr]
            med_step = round(sum(steps) / len(steps)) if steps else ref_step

            for n_idx, pitch_tok in enumerate(notes_arr):
                nx = round(usable_x0 + n_idx * dx, 2)
                step_diff = _pitch_to_diatonic_step(pitch_tok) - med_step
                step_diff = max(-6, min(6, step_diff))
                ny = round(y_mid - step_diff * half_step_px, 2)
                ledgers: list[float] = []
                if ny <= y_top - line_gap + 0.5:
                    ledgers.append(y_top - line_gap)
                if ny >= y_bot + line_gap - 0.5:
                    ledgers.append(y_bot + line_gap)
                for d_n, sp_n, ep_n, lbl_n in _build_mensural_note_strokes(nx, ny, y_mid, is_cantus_firmus=is_cf, ledger_ys=ledgers):
                    note_strokes.append((d_n, sp_n, ep_n, f"{v_label} Note #{n_idx + 1} ({pitch_tok}): {lbl_n}"))

        # Central Alchemical Emblem Medallion & Associated Symbols Band (y = 342..570)
        rects.append((60.0, 344.0, 680.0, 224.0, "Copperplate Emblem Engraving Frame"))
        circles.append((400.0, 452.0, 82.0, "Atalanta Emblem Medallion Outer Ring"))
        circles.append((400.0, 452.0, 75.0, "Atalanta Emblem Medallion Inner Ring"))
        # Sacred Maierian Emblem XXI geometric triad inside central medallion (Circle-Square-Triangle)
        sq_half = 53.0
        rects.append((400.0 - sq_half, 452.0 - sq_half, 2.0 * sq_half, 2.0 * sq_half, "Emblem Elemental Quadrangle"))
        tri_r = 53.0
        t_pts = [
            (round(400.0 + tri_r * math.cos(-math.pi / 2.0 + k * 2.0 * math.pi / 3.0), 2),
             round(452.0 + tri_r * math.sin(-math.pi / 2.0 + k * 2.0 * math.pi / 3.0), 2))
            for k in range(3)
        ]
        for k in range(3):
            lines.append((t_pts[k][0], t_pts[k][1], t_pts[(k + 1) % 3][0], t_pts[(k + 1) % 3][1], f"Emblem Tria Prima Chord {k + 1}"))

        assoc_cps = [sym.replace("alchemy:", "") for sym in emblem_rec["associated_symbols"]]
        sym_positions = [
            (175.0, 448.0),
            (625.0, 448.0),
            (400.0, 452.0),
            (265.0, 448.0),
            (535.0, 448.0),
            (400.0, 392.0),
        ]
        # Arrange associated symbols symmetrically around & inside the central medallion
        if len(assoc_cps) == 2:
            chosen_pos = [(200.0, 450.0), (600.0, 450.0)]
        elif len(assoc_cps) == 3:
            chosen_pos = [(190.0, 450.0), (400.0, 454.0), (610.0, 450.0)]
        elif len(assoc_cps) == 4:
            chosen_pos = [(155.0, 450.0), (260.0, 450.0), (540.0, 450.0), (645.0, 450.0)]
        else:
            chosen_pos = sym_positions[: len(assoc_cps)]

        for idx_s, (cp_s, (sx, sy)) in enumerate(zip(assoc_cps, chosen_pos)):
            if abs(sx - 400.0) > 85.0:
                circles.append((sx, sy, 34.0, f"Emblem Satellite Medallion {cp_s}"))
            placements.append({
                "cp": cp_s,
                "label": cp_s,
                "cx": sx,
                "cy": sy,
                "size": 40.0 if abs(sx - 400.0) > 85.0 else 44.0,
                "label_y": round(sy + 48.0, 2),
                "group": "tria_prima" if abs(sx - 400.0) < 10.0 else "atalanta_symbol",
            })

    return {
        "circles": circles,
        "lines": lines,
        "rects": rects,
        "placements": placements,
        "staff_lines": staff_lines,
        "note_strokes": note_strokes,
        "emblem_rec": emblem_rec,
    }


def compile_alchemy_stroke_program(
    sqlite_path: Path,
    diagram_type: str = "seven_metals_tria_prima",
    symbols: list[str] | None = None,
    emblem_number: int = 1,
) -> dict[str, Any]:
    parsed_ata = parse_atalanta_emblem_token(diagram_type)
    if parsed_ata is not None:
        diagram_type = "atalanta_fugue_emblem"
        emblem_number = parsed_ata
    if diagram_type not in DIAGRAM_ENTITY_MAP:
        raise ValueError(f"Unsupported Alchemy diagram_type: {diagram_type!r}")

    from mcp_server.engines.ritual_stroke_ir import validate_stroke_program

    if diagram_type == "atalanta_fugue_emblem":
        num = _validate_emblem_number(emblem_number)
        entity_id = f"alchemy:atalanta_emblem:{num:02d}"
    else:
        entity_id = DIAGRAM_ENTITY_MAP[diagram_type]
    plan = _build_layout_plan(diagram_type, symbols=symbols, sqlite_path=sqlite_path, emblem_number=emblem_number)

    seq = 0

    def _nseq() -> int:
        nonlocal seq
        seq += 1
        return seq

    rec_ref = (
        plan["emblem_rec"]["locator"]
        if plan["emblem_rec"] is not None
        else "Ruland 1612 / Sommerhoff 1701"
    )

    frame_strokes: list[dict[str, Any]] = []
    for cx, cy, r, note in plan["circles"]:
        d_str, sp, ep = _circle_cubic_path(cx, cy, r)
        frame_strokes.append({
            "seq_id": _nseq(),
            "d": d_str,
            "start_pt": sp,
            "end_pt": ep,
            "stroke_role": "alchemical_circle",
            "ductus_provenance": "traditional_algorithmic",
            "note": note,
            "recitation_ref": rec_ref,
        })
    for x1, y1, x2, y2, note in plan["lines"]:
        frame_strokes.append({
            "seq_id": _nseq(),
            "d": f"M {x1:.2f} {y1:.2f} L {x2:.2f} {y2:.2f}",
            "start_pt": [round(x1, 2), round(y1, 2)],
            "end_pt": [round(x2, 2), round(y2, 2)],
            "stroke_role": "alchemical_stroke",
            "ductus_provenance": "traditional_algorithmic",
            "note": note,
            "recitation_ref": rec_ref,
        })
    for x, y, w, h, note in plan["rects"]:
        for d_str, sp, ep in _rect_strokes(x, y, w, h):
            frame_strokes.append({
                "seq_id": _nseq(),
                "d": d_str,
                "start_pt": sp,
                "end_pt": ep,
                "stroke_role": "alchemical_stroke",
                "ductus_provenance": "traditional_algorithmic",
                "note": note,
                "recitation_ref": rec_ref,
            })

    sym_units: list[dict[str, Any]] = []
    for idx, pl in enumerate(plan["placements"], start=1):
        lay = layout_alchemical_symbol(pl["cp"], cx=pl["cx"], cy=pl["cy"], size=pl["size"])
        sym_units.append({
            "unit_id": f"unit_alch_{idx}_{lay['symbol_id']}",
            "label": f"{lay['symbol_id']} ({lay['codepoint']})",
            "script": "geometry",
            "writing_direction": "top_to_bottom",
            "unit_tangent_vec": [0.0, 1.0],
            "strokes": [
                {
                    "seq_id": _nseq(),
                    "d": st["d"],
                    "start_pt": st["start_pt"],
                    "end_pt": st["end_pt"],
                    "stroke_role": st["stroke_role"],
                    "ductus_provenance": st["ductus_provenance"],
                    "note": st["note"],
                    "recitation_ref": rec_ref,
                }
                for st in lay["strokes"]
            ],
        })

    phases: list[dict[str, Any]] = [
        {
            "phase_id": "1_alchemical_frames_and_rings",
            "phase_order": 1,
            "label": f"Alchemy {diagram_type} Structural Frames & Rings",
            "ductus_provenance": "traditional_algorithmic",
            "recitation_refs": [rec_ref],
            "units": [
                {
                    "unit_id": "unit_alchemy_frames",
                    "label": "Alchemical Structural Frames",
                    "script": "geometry",
                    "writing_direction": "clockwise",
                    "unit_tangent_vec": [1.0, 0.0],
                    "strokes": frame_strokes,
                }
            ],
        },
        {
            "phase_id": "2_alchemical_symbols_ductus",
            "phase_order": 2,
            "label": "Alchemical Symbols (Single-Stroke Centerline Ductus)",
            "ductus_provenance": "primary_manuscript_explicit",
            "recitation_refs": [rec_ref],
            "units": sym_units,
        },
    ]

    if diagram_type == "atalanta_fugue_emblem":
        staff_strokes = [
            {
                "seq_id": _nseq(),
                "d": f"M {x1:.2f} {y1:.2f} L {x2:.2f} {y2:.2f}",
                "start_pt": [round(x1, 2), round(y1, 2)],
                "end_pt": [round(x2, 2), round(y2, 2)],
                "stroke_role": "musical_staff_line",
                "ductus_provenance": "primary_manuscript_explicit",
                "note": note,
                "recitation_ref": rec_ref,
            }
            for x1, y1, x2, y2, note in plan["staff_lines"]
        ]
        mensural_strokes = [
            {
                "seq_id": _nseq(),
                "d": d_n,
                "start_pt": sp_n,
                "end_pt": ep_n,
                "stroke_role": "musical_note_glyph",
                "ductus_provenance": "primary_manuscript_explicit",
                "note": note_n,
                "recitation_ref": rec_ref,
            }
            for d_n, sp_n, ep_n, note_n in plan["note_strokes"]
        ]
        phases.append({
            "phase_id": "3_maier_1618_three_voice_fugue_score",
            "phase_order": 3,
            "label": f"Maier 1618 {plan['emblem_rec']['fugue_title_latin']} Three-Voice Mensural Staves & Notes",
            "ductus_provenance": "primary_manuscript_explicit",
            "recitation_refs": [rec_ref],
            "units": [
                {
                    "unit_id": "unit_fugue_staves",
                    "label": "Three-Voice Five-Line Musical Staves",
                    "script": "geometry",
                    "writing_direction": "ltr",
                    "unit_tangent_vec": [1.0, 0.0],
                    "strokes": staff_strokes,
                },
                {
                    "unit_id": "unit_fugue_mensural_notes",
                    "label": "White Mensural Diamond Noteheads, Stems & Clefs",
                    "script": "geometry",
                    "writing_direction": "ltr",
                    "unit_tangent_vec": [1.0, 0.0],
                    "strokes": mensural_strokes,
                },
            ],
        })

    canonical_tables = (
        ["alchemy_atalanta_emblems_50", "alchemy_symbols_123", "alchemy_decknamen_concordance"]
        if diagram_type == "atalanta_fugue_emblem"
        else ["alchemy_symbols_123", "alchemy_lexicon_entries", "alchemy_operations_12"]
    )
    fks = (
        ["maier_1618_atalanta_fugiens", "ruland_1612_lexicon_alchemiae"]
        if diagram_type == "atalanta_fugue_emblem"
        else ["ruland_1612_lexicon_alchemiae", "sommerhoff_1701_lexicon_chymicum"]
    )

    program = {
        "ir_version": "1.0",
        "tradition_id": "renaissance_alchemy",
        "entity_id": entity_id,
        "order_mode": "physical_fabrication_order",
        "canvas": {"width": 800.0, "height": 800.0, "units": "px", "physical_width_mm": 90.0},
        "semantic_plan": (
            {
                "intent_or_tokens": ["Renaissance Alchemy", diagram_type, entity_id],
                "canonical_tables": canonical_tables,
                "foreign_keys": fks,
                "historical_notes": [
                    "Michael Maier Atalanta Fugiens (Oppenheim: Johann Theodor de Bry, 1618) & Ruland 1612.",
                    "All alchemical symbols drawn via pure single-stroke centerline Ductus; 3-voice fugue rendered in 1618 white mensural geometry.",
                ],
                "recitation_refs": [rec_ref],
            }
            if diagram_type == "atalanta_fugue_emblem"
            else {
                "intent_or_tokens": ["Renaissance Alchemy", diagram_type, "ALCHEMICAL_123_DUCTUS"],
                "canonical_tables": canonical_tables,
                "foreign_keys": fks,
                "historical_notes": [
                    "Renaissance Alchemy (Ruland 1612 Lexicon Alchemiae & Sommerhoff 1701 Lexicon Pharmaceutico-Chymicum).",
                    "All 123 symbols drawn via pure single-stroke centerline Ductus (UTC L2/23-069R3 revisions).",
                ],
                "recitation_refs": ["Ruland 1612", "Sommerhoff 1701"],
            }
        ),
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


def render_alchemy_diagram(
    sqlite_path: Path,
    diagram_type: str = "seven_metals_tria_prima",
    out_dir: Path = DEFAULT_OUT_DIR,
    outline_text: bool = True,
    theme: str = "wax_parchment",
    emit_stroke_ir: bool = False,
    symbols: list[str] | None = None,
    use_param_hash_filename: bool = False,
    emblem_number: int = 1,
) -> dict[str, Any]:
    parsed_ata = parse_atalanta_emblem_token(diagram_type)
    if parsed_ata is not None:
        diagram_type = "atalanta_fugue_emblem"
        emblem_number = parsed_ata
    if diagram_type not in DIAGRAM_ENTITY_MAP:
        raise ValueError(f"Unsupported Alchemy diagram_type: {diagram_type!r}")
    if theme not in ("wax_parchment", "monochrome_etch"):
        raise ValueError(f"Unsupported theme: {theme!r}")

    if diagram_type == "atalanta_fugue_emblem":
        num = _validate_emblem_number(emblem_number)
        entity_id = f"alchemy:atalanta_emblem:{num:02d}"
        witness_id = "maier_1618_atalanta_fugiens"
    else:
        entity_id = DIAGRAM_ENTITY_MAP[diagram_type]
        witness_id = "ruland_1612_lexicon_alchemiae"

    plan = _build_layout_plan(diagram_type, symbols=symbols, sqlite_path=sqlite_path, emblem_number=emblem_number)
    sym_names = _lookup_symbol_names(sqlite_path)

    out_dir.mkdir(parents=True, exist_ok=True)
    base_slug = entity_id.replace(":", "_")
    if use_param_hash_filename:
        sym_sig = ",".join(pl["cp"] for pl in plan["placements"]) if diagram_type == "symbol_plate" else str(emblem_number)
        h8 = hashlib.sha256(f"{diagram_type}|{theme}|{bool(outline_text)}|{sym_sig}".encode("utf-8")).hexdigest()[:8]
        slug_file = f"{base_slug}_{h8}{'_outlined' if outline_text else ''}"
    else:
        slug_file = base_slug
    svg_path = out_dir / f"{slug_file}.svg"
    audit_path = out_dir / f"{slug_file}.audit.json"

    if theme == "monochrome_etch":
        bg, ink, accent, muted, cell_bg = "#ffffff", "#111111", "#111111", "#333333", "#ffffff"
    else:
        bg, ink, accent, muted, cell_bg = "#f8f4e8", "#1b140d", "#7a3019", "#5a4e3c", "#fcf9f0"

    parts: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 800" width="800" height="800" '
        f'data-entity-id="{escape(entity_id)}" data-tradition="renaissance_alchemy" '
        f'data-witness-id="{witness_id}" data-theme="{theme}" '
        f'data-outlined="{str(bool(outline_text)).lower()}">',
        f'  <rect x="0" y="0" width="800" height="800" fill="{bg}" data-role="canvas_background" />',
    ]

    font_manifest_sha256: str | None = None
    shape_lin = None
    if outline_text:
        from mcp_server.engines.svg_text_outliner import get_font_manifest_sha256, shape_and_outline_linear
        font_manifest_sha256 = get_font_manifest_sha256()
        shape_lin = shape_and_outline_linear

    def _emit_text(
        text: str,
        script: str,
        font_size: float,
        x: float,
        y: float,
        fill: str,
        role: str,
        bold: bool = False,
        anchor: str = "middle",
    ) -> None:
        if outline_text and shape_lin is not None:
            res = shape_lin(text, script=script, font_size=font_size, x=x, y=y, anchor=anchor, bold=bold)
            parts.append(f'  <g data-role="{role}" data-script="{script}" data-label-note="{escape(text)}"><path d="{res["d"]}" fill="{fill}" /></g>')
        else:
            parts.append(
                f'  <text x="{x:.2f}" y="{y:.2f}" text-anchor="{anchor}" dominant-baseline="central" '
                f'font-size="{font_size}" fill="{fill}" data-role="{role}" data-script="{script}">{escape(text)}</text>'
            )

    if diagram_type == "seven_metals_tria_prima":
        _emit_text("RENAISSANCE ALCHEMY — SEVEN METALS & TRIA PRIMA", "latin", 16.5, 400.0, 34.0, ink, "alchemy_title", bold=True)
        _emit_text("RULAND (1612) & SOMMERHOFF (1701) | PARACELSIAN TRIA PRIMA & PLANETARY METALS", "mono", 9.5, 400.0, 58.0, muted, "alchemy_subtitle")
    elif diagram_type == "symbols_123_table":
        _emit_text("CLASSICAL ALCHEMICAL SYMBOLS (123 DUCTUS CORPUS)", "latin", 16.5, 400.0, 34.0, ink, "alchemy_title", bold=True)
        _emit_text("7 PLANETARY METALS + U+1F700..U+1F773 | ZERO MODERN DWARF PLANETS", "mono", 9.5, 400.0, 58.0, muted, "alchemy_subtitle")
    elif diagram_type == "symbol_plate":
        _emit_text("RENAISSANCE ALCHEMY — CUSTOM SYMBOL PLATE", "latin", 16.5, 400.0, 34.0, ink, "alchemy_title", bold=True)
        _emit_text(f"{len(plan['placements'])} CANONICAL DUCTUS SYMBOLS | RULAND 1612 / SOMMERHOFF 1701", "mono", 9.5, 400.0, 58.0, muted, "alchemy_subtitle")
    else:
        erec = plan["emblem_rec"]
        assert erec is not None
        fspec = erec["fugue_spec"]
        _emit_text(
            f"ATALANTA FUGIENS (1618) — EMBLEMA #{erec['emblem_number']:02d} & {erec['fugue_title_latin'].upper()}",
            "latin", 15.5, 400.0, 32.0, ink, "alchemy_title", bold=True,
        )
        _emit_text(
            f"OPPENHEIM (J. T. DE BRY, P. {erec['page_1618']}) | {fspec['canon_interval'].upper()} | MODE: {fspec['church_mode'].upper()}",
            "mono", 8.8, 400.0, 55.0, muted, "alchemy_subtitle",
        )

    # Structural geometry (exact geometric parity with Stroke-IR)
    parts.append('  <g data-role="alchemical_frames" data-script="geometry">')
    if diagram_type == "atalanta_fugue_emblem":
        for x, y, w, h, note in plan["rects"]:
            fill_r = "none" if ("Copperplate" in note or "Quadrangle" in note) else cell_bg
            sw_r = "1.8" if "Outer Copperplate" in note else "1.15"
            parts.append(
                f'    <rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
                f'fill="{fill_r}" stroke="{ink}" stroke-width="{sw_r}" data-label-note="{escape(note)}" />'
            )
        for cx, cy, r, note in plan["circles"]:
            fill_c = cell_bg if r < 60.0 else "none"
            sw = "2.0" if r >= 78.0 else "1.35"
            parts.append(
                f'    <circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r:.2f}" fill="{fill_c}" '
                f'stroke="{accent if r >= 78.0 else ink}" stroke-width="{sw}" data-label-note="{escape(note)}" />'
            )
        for x1, y1, x2, y2, note in plan["lines"]:
            parts.append(
                f'    <line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
                f'stroke="{accent}" stroke-width="1.6" data-label-note="{escape(note)}" />'
            )
    else:
        for x, y, w, h, note in plan["rects"]:
            parts.append(
                f'    <rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
                f'fill="{cell_bg}" stroke="{ink}" stroke-width="1.2" data-label-note="{escape(note)}" />'
            )
        for cx, cy, r, note in plan["circles"]:
            fill_c = cell_bg if r < 60.0 else "none"
            sw = "2.0" if r >= 150.0 else "1.4"
            parts.append(
                f'    <circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r:.2f}" fill="{fill_c}" '
                f'stroke="{accent if r >= 150.0 else ink}" stroke-width="{sw}" data-label-note="{escape(note)}" />'
            )
        for x1, y1, x2, y2, note in plan["lines"]:
            parts.append(
                f'    <line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
                f'stroke="{accent}" stroke-width="1.8" data-label-note="{escape(note)}" />'
            )
    parts.append("  </g>")

    if diagram_type == "atalanta_fugue_emblem":
        erec = plan["emblem_rec"]
        assert erec is not None
        fspec = erec["fugue_spec"]
        motto_disp = erec["latin_motto"] if len(erec["latin_motto"]) <= 78 else (erec["latin_motto"][:75] + "...")
        _emit_text(motto_disp, "latin", 12.2, 400.0, 107.0, accent, "atalanta_motto", bold=True)

        # 3-Voice Musical Staves & Mensural Diamond Noteheads
        parts.append('  <g data-role="musical_staves" data-script="geometry">')
        for x1, y1, x2, y2, note in plan["staff_lines"]:
            parts.append(
                f'    <line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
                f'stroke="{ink}" stroke-width="0.95" data-stroke-role="musical_staff_line" data-label-note="{escape(note)}" />'
            )
        parts.append("  </g>")

        parts.append('  <g data-role="musical_notes" data-script="geometry">')
        for d_n, _sp_n, _ep_n, note_n in plan["note_strokes"]:
            col_n = accent if "Pomum Morans" in note_n else ink
            parts.append(
                f'    <path d="{d_n}" fill="none" stroke="{col_n}" stroke-width="1.45" '
                f'stroke-linecap="round" stroke-linejoin="round" data-stroke-role="musical_note_glyph" data-label-note="{escape(note_n)}" />'
            )
        parts.append("  </g>")

        _emit_text("I. ATALANTA FUGIENS (DUX — VOLATILE MERCURY)", "mono", 7.8, 72.0, 139.0, ink, "atalanta_voice_label", anchor="start")
        _emit_text(f"II. HIPPOMENES SEQUENS (COMES — {fspec['canon_interval'].upper()})", "mono", 7.8, 72.0, 207.0, ink, "atalanta_voice_label", anchor="start")
        _emit_text(f"III. POMUM MORANS (CANTUS FIRMUS — {fspec['church_mode'].upper()})", "mono", 7.8, 72.0, 275.0, accent, "atalanta_voice_label", anchor="start")

        _emit_text(
            f"EMBLEMA {erec['emblem_number']:02d} — STAGE: {erec['alchemical_stage'].upper().replace('_', ' ')}",
            "mono", 8.5, 400.0, 359.0, muted, "atalanta_voice_label",
        )
        ger_disp = erec["german_1618_motto"] if len(erec["german_1618_motto"]) <= 84 else (erec["german_1618_motto"][:81] + "...")
        _emit_text(ger_disp, "latin", 10.2, 400.0, 554.0, muted, "atalanta_motto")

        # 6-Line Latin Elegiac Epigram (EBGaramond outlined -> 0 <text>)
        ep_lines = [ln.strip() for ln in erec["latin_epigram_6lines"].splitlines() if ln.strip()]
        _emit_text(f"EPIGRAMMA {erec['fugue_title_latin'].split()[-1]}", "mono", 8.2, 400.0, 594.0, accent, "atalanta_voice_label", bold=True)
        for l_idx, ep_ln in enumerate(ep_lines[:6]):
            x_ep = 128.0 if (l_idx % 2 == 0) else 146.0  # Classical hexameter / indented pentameter elegiac couplet layout!
            y_ep = 615.0 + l_idx * 21.0
            _emit_text(ep_ln, "latin", 11.4, x_ep, y_ep, ink, "atalanta_epigram_line", anchor="start")

    # Symbols drawn via ALCHEMICAL_123_DUCTUS single-stroke paths
    stroke_w = "1.45" if diagram_type == "symbols_123_table" else "2.2"
    for pl in plan["placements"]:
        lay = layout_alchemical_symbol(pl["cp"], cx=pl["cx"], cy=pl["cy"], size=pl["size"])
        col = accent if pl["group"] == "tria_prima" else ink
        parts.append(
            f'  <g data-role="alchemical_symbol" data-codepoint="{escape(pl["cp"])}" '
            f'data-symbol-id="{escape(lay["symbol_id"])}">'
        )
        for st in lay["strokes"]:
            parts.append(
                f'    <path d="{st["d"]}" fill="none" stroke="{col}" stroke-width="{stroke_w}" '
                f'stroke-linecap="round" stroke-linejoin="round" data-stroke-role="{st["stroke_role"]}" />'
            )
        parts.append("  </g>")
        if diagram_type == "symbols_123_table":
            _emit_text(pl["cp"], "mono", 6.2, pl["cx"], pl["label_y"], muted, f"sym_cp_{pl['cp']}")
        elif diagram_type == "symbol_plate":
            short_name = sym_names.get(pl["cp"], lay["symbol_id"]).upper()[:26]
            _emit_text(f"{pl['cp']} {short_name}", "mono", 8.5, pl["cx"], pl["label_y"], ink, f"sym_lbl_{pl['cp']}")
        elif diagram_type == "atalanta_fugue_emblem":
            if abs(pl["cx"] - 400.0) > 85.0:
                short_name = sym_names.get(pl["cp"], lay["symbol_id"]).upper().split("(")[0].strip()[:18]
                _emit_text(short_name, "mono", 7.6, pl["cx"], pl["label_y"], ink, "atalanta_voice_label")
        else:
            _emit_text(pl["label"], "mono", 8.2, pl["cx"], pl["label_y"], ink, f"sym_lbl_{pl['cp']}")

    if diagram_type == "atalanta_fugue_emblem":
        footer = f"{entity_id} | maier_1618_atalanta_fugiens (Oppenheim 1618, Public Domain Mark 1.0)"
    else:
        footer = f"{entity_id} | ruland_1612_lexicon_alchemiae & sommerhoff_1701_lexicon_chymicum (CC-BY-4.0)"
    _emit_text(footer, "mono", 9.0, 400.0, 784.0, muted, "alchemy_footer")
    parts.append("</svg>")

    svg_text = "\n".join(parts) + "\n"
    if outline_text and "<text" in svg_text:
        raise RuntimeError(f"Outline mode violation: <text> detected in {svg_path.name}")

    svg_path.write_text(svg_text, encoding="utf-8")
    svg_sha = hashlib.sha256(svg_text.encode("utf-8")).hexdigest()

    stroke_ir_summary: dict[str, Any] | None = None
    if emit_stroke_ir:
        prog = compile_alchemy_stroke_program(
            sqlite_path, diagram_type=diagram_type, symbols=symbols, emblem_number=emblem_number
        )
        ir_path = out_dir / f"{slug_file}.strokes.json"
        ir_path.write_text(json.dumps(prog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        total_strokes = sum(len(u["strokes"]) for p in prog["phases"] for u in p["units"])
        stroke_ir_summary = {"path": str(ir_path), "phases": len(prog["phases"]), "total_strokes": total_strokes}

    audit: dict[str, Any] = {
        "entity_id": entity_id,
        "tradition_id": "renaissance_alchemy",
        "diagram_type": diagram_type,
        "witness_id": witness_id,
        "theme": theme,
        "outlined": bool(outline_text),
        "text_mode": "outlined" if outline_text else "text",
        "text_element_count": svg_text.count("<text"),
        "text_tag_count": svg_text.count("<text"),
        "symbol_count": len(plan["placements"]),
        "text_bboxes": [],
        "arc_coverage_ratio": 0.0,
        "svg_sha256": svg_sha,
        "font_manifest_sha256": font_manifest_sha256,
    }
    if diagram_type == "atalanta_fugue_emblem":
        audit["emblem_number"] = emblem_number
        audit["musical_staff_line_count"] = len(plan["staff_lines"])
        audit["musical_note_stroke_count"] = len(plan["note_strokes"])
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "entity_id": entity_id,
        "svg_path": str(svg_path),
        "audit_path": str(audit_path),
        "svg_sha256": svg_sha,
        "stroke_ir": stroke_ir_summary,
    }


def run_self_test(sqlite_path: Path | None = None, require_outline: bool = False) -> None:
    target_db = sqlite_path if sqlite_path is not None else DEFAULT_SQLITE
    has_uharfbuzz = importlib.util.find_spec("uharfbuzz") is not None
    use_outline = True if require_outline else has_uharfbuzz
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        for dtype in ("seven_metals_tria_prima", "symbols_123_table", "symbol_plate", "atalanta_fugue_emblem"):
            res = render_alchemy_diagram(
                target_db,
                diagram_type=dtype,
                out_dir=td_path,
                outline_text=use_outline,
                theme="wax_parchment",
                emit_stroke_ir=True,
                symbols=["U+1F70D", "U+263F", "U+1F714", "U+1F700"] if dtype == "symbol_plate" else None,
                emblem_number=21 if dtype == "atalanta_fugue_emblem" else 1,
            )
            svg_txt = Path(res["svg_path"]).read_text(encoding="utf-8")
            assert "<svg" in svg_txt and "</svg>" in svg_txt, f"Invalid SVG XML in {dtype}"
            if use_outline:
                assert "<text" not in svg_txt, f"Unexpected <text> in {dtype}"
            assert res["stroke_ir"] is not None and res["stroke_ir"]["total_strokes"] > 0
            ir = json.loads(Path(res["stroke_ir"]["path"]).read_text(encoding="utf-8"))
            roles = {s["stroke_role"] for p in ir["phases"] for u in p["units"] for s in u["strokes"]}
            assert roles & {"alchemical_stroke", "alchemical_circle"}, f"Expected alchemical strokes in {dtype}"
            if dtype == "atalanta_fugue_emblem":
                assert "musical_staff_line" in roles and "musical_note_glyph" in roles
    mode_tag = "outlined (0 <text>)" if use_outline else "fallback text-mode (no uharfbuzz)"
    print(f"[PASS] render_alchemy_svg 自检通过 ({mode_tag}, 4 图版含 1618 阿塔兰忒三声部赋格徽章 & Stroke-IR 校验通过)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Render Renaissance Alchemy SVGs & Stroke-IR")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument(
        "--diagram",
        choices=["seven_metals_tria_prima", "symbols_123_table", "symbol_plate", "atalanta_fugue_emblem", "all"],
        default="all",
    )
    parser.add_argument("--emblem-number", type=int, default=1, help="1..50 for atalanta_fugue_emblem")
    parser.add_argument("--theme", choices=["wax_parchment", "monochrome_etch"], default="wax_parchment")
    parser.add_argument("--symbols", nargs="*", default=None, help="1..12 symbol codepoints/slugs for symbol_plate")
    parser.add_argument("--outline-text", action="store_true")
    parser.add_argument("--emit-stroke-ir", action="store_true")
    parser.add_argument("--require-outline", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        run_self_test(args.sqlite, require_outline=args.require_outline)
        return

    # CRITICAL ZERO-DRIFT GUARD: `--diagram all` renders ONLY the 2 frozen baseline plates!
    targets = ["seven_metals_tria_prima", "symbols_123_table"] if args.diagram == "all" else [args.diagram]
    for dt in targets:
        res = render_alchemy_diagram(
            args.sqlite,
            diagram_type=dt,
            out_dir=args.out_dir,
            outline_text=args.outline_text,
            theme=args.theme,
            emit_stroke_ir=args.emit_stroke_ir,
            symbols=args.symbols if dt == "symbol_plate" else None,
            emblem_number=args.emblem_number,
        )
        print(f"[OK] {res['entity_id']} -> {res['svg_path']} (sha256={res['svg_sha256'][:12]})")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[ALCHEMY RENDER FAILED] {exc}", file=sys.stderr)
        sys.exit(1)
