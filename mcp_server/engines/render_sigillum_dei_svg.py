"""基于只读 dist/canon.sqlite 的 enochian_sigillum_dei 表，确定性渲染约翰·迪伊真神之印 SVG（完整 9 层正面原典复刻 + 背面 AGLA 五重十字 + 右侧全量审计面板 + 可选 Text-to-Path 轮廓化，v3.8.2 / 0.10.2）。"""
from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import math
import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

DEFAULT_SQLITE, DEFAULT_OUT_DIR = ROOT / "dist" / "canon.sqlite", ROOT / "dist" / "svg"
SEAL_CANVAS, PANEL_WIDTH, HEADER_H, R_SEAL = 1160, 480, 190, 520.0
SERIF_FONT = "'EB Garamond', 'Palatino Linotype', Georgia, serif"
MONO_FONT = "'JetBrains Mono', 'Consolas', monospace"
HEBREW_FONT = "'Noto Serif Hebrew', 'Ezra SIL', serif"

VALID_EDITION_VARIANTS = ("sloane_3188_text", "sloane_3188_fol30r")

THEMES = {
    "wax_parchment": {
        "bg": "#FAF5E8",
        "seal_fill": "#FDF9F0",
        "ink_main": "#1F1A17",
        "ink_muted": "#6B6155",
        "accent_red": "#9E2A2B",
        "accent_gold": "#8C6D32",
        "ring_fill": "#F4ECD8",
        "lunette_fill": "#FBF4E4",
        "hept_band_fill": "#F7F0DF",
        "inner_hept_fill": "#F3EBDA",
        "trace_palette": ["#9E2A2B", "#1B5E8A", "#1E7A56", "#7D3C98", "#B9770E", "#2C6E8A", "#8E44AD"],
    },
    "monochrome_engraving": {
        "bg": "#FFFFFF",
        "seal_fill": "#FFFFFF",
        "ink_main": "#000000",
        "ink_muted": "#444444",
        "accent_red": "#000000",
        "accent_gold": "#222222",
        "ring_fill": "#FFFFFF",
        "lunette_fill": "#FFFFFF",
        "hept_band_fill": "#FFFFFF",
        "inner_hept_fill": "#FFFFFF",
        "trace_palette": ["#111111", "#333333", "#555555", "#222222", "#444444", "#666666", "#000000"],
    },
}


def polar(cx: float, cy: float, r: float, deg: float) -> tuple[float, float]:
    rad = math.radians(deg)
    return cx + r * math.cos(rad), cy + r * math.sin(rad)


def polygon_vertices(cx: float, cy: float, r: float, sides: int, start_deg: float = -90.0) -> list[tuple[float, float]]:
    return [polar(cx, cy, r, start_deg + k * (360.0 / sides)) for k in range(sides)]


def line_intersection(
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    p4: tuple[float, float],
) -> tuple[float, float]:
    x1, y1, x2, y2, x3, y3, x4, y4 = *p1, *p2, *p3, *p4
    d = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    return (
        ((x1 * y2 - y1 * x2) * (x3 - x4) - (x1 - x2) * (x3 * y4 - y3 * x4)) / d,
        ((x1 * y2 - y1 * x2) * (y3 - y4) - (y1 - y2) * (x3 * y4 - y3 * x4)) / d,
    )


def _line_param_intersection(
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    p4: tuple[float, float],
) -> float:
    """Return parameter t along segment p1->p2 where line(p1,p2) intersects line(p3,p4)."""
    dx1, dy1 = p2[0] - p1[0], p2[1] - p1[1]
    dx2, dy2 = p4[0] - p3[0], p4[1] - p3[1]
    denom = dx1 * dy2 - dy1 * dx2
    if abs(denom) < 1e-12:
        return -1.0
    return ((p3[0] - p1[0]) * dy2 - (p3[1] - p1[1]) * dx2) / denom


def _lerp_pt(a: tuple[float, float], b: tuple[float, float], t: float) -> tuple[float, float]:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def normalize_text_angle(deg: float, upright_bottom: bool) -> float:
    a = ((deg + 180.0) % 360.0) - 180.0
    if upright_bottom and (a > 90.0 or a < -90.0):
        a = ((a + 360.0) % 360.0) - 180.0
    return a


def fmt_pts(pts: list[tuple[float, float]]) -> str:
    return " ".join(f"{x:.2f},{y:.2f}" for x, y in pts)


def _draw_maltese_cross(
    x: float,
    y: float,
    r: float,
    rot_deg: float,
    fill: str,
    data_role: str = "maltese_cross",
    label_note: str = "",
) -> str:
    """Pure affine-safe <path> (M/L/Z) 4-arm Maltese cross (zero missing-glyph Unicode characters)."""
    w_arm = r * 0.42
    w_core = r * 0.16
    indent = r * 0.78
    local_pts = [
        (0.0, -indent), (w_arm, -r), (w_core, -w_core),
        (r, -w_arm), (indent, 0.0), (r, w_arm), (w_core, w_core),
        (w_arm, r), (0.0, indent), (-w_arm, r), (-w_core, w_core),
        (-r, w_arm), (-indent, 0.0), (-r, -w_arm), (-w_core, -w_core),
        (-w_arm, -r),
    ]
    rad = math.radians(rot_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    wpts = [(px * ca - py * sa + x, px * sa + py * ca + y) for px, py in local_pts]
    d = f"M {wpts[0][0]:.2f} {wpts[0][1]:.2f} " + " ".join(f"L {px:.2f} {py:.2f}" for px, py in wpts[1:]) + " Z"
    note_attr = f' data-label-note="{escape(label_note)}"' if label_note else ""
    return f'<path d="{d}" fill="{fill}" stroke="none" data-role="{escape(data_role)}"{note_attr}/>'


def _draw_dot_cross(
    x: float,
    y: float,
    r: float,
    rot_deg: float,
    fill: str,
    data_role: str = "dot_cross",
    label_note: str = "",
) -> str:
    """Pure affine-safe <path> (M/L/Z) 4-petal dot/diamond cross for inner heptagon bands."""
    w = r * 0.24
    c = r * 0.16
    local_pts = [
        (0.0, -r), (w, -c), (r, 0.0), (w, c),
        (0.0, r), (-w, c), (-r, 0.0), (-w, -c),
    ]
    rad = math.radians(rot_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    wpts = [(px * ca - py * sa + x, px * sa + py * ca + y) for px, py in local_pts]
    d = f"M {wpts[0][0]:.2f} {wpts[0][1]:.2f} " + " ".join(f"L {px:.2f} {py:.2f}" for px, py in wpts[1:]) + " Z"
    note_attr = f' data-label-note="{escape(label_note)}"' if label_note else ""
    return f'<path d="{d}" fill="{fill}" stroke="none" data-role="{escape(data_role)}"{note_attr}/>'


def _emit_linear_text(
    text: str,
    x: float,
    y: float,
    font_size: float,
    fill: str,
    script: str = "serif",
    bold: bool = False,
    anchor: str = "middle",
    rotate_deg: float = 0.0,
    vertical_align: str = "central",
    outline_text: bool = False,
    data_role: str = "",
    data_label_note: str = "",
    letter_spacing: str = "",
    rtl: bool = False,
) -> str:
    role_attr = f' data-role="{escape(data_role)}"' if data_role else ""
    note_attr = f' data-label-note="{escape(data_label_note)}"' if data_label_note else ""
    if outline_text:
        from mcp_server.engines.svg_text_outliner import shape_and_outline_linear

        res = shape_and_outline_linear(
            text=text,
            script=script,
            font_size=float(font_size),
            x=float(x),
            y=float(y),
            anchor=anchor,
            rotate_deg=float(rotate_deg),
            bold=bold,
            rtl=rtl,
            vertical_align=vertical_align,
        )
        d = res["d"]
        if not d:
            return ""
        return f'<path d="{d}" fill="{fill}" stroke="none"{role_attr}{note_attr}/>'
    if script in ("hebrew", "hebrew_square"):
        font_family = HEBREW_FONT
    elif script == "mono":
        font_family = MONO_FONT
    else:
        font_family = SERIF_FONT
    w_attr = ' font-weight="bold"' if bold else ""
    a_attr = f' text-anchor="{anchor}"'
    bl_attr = ' dominant-baseline="central"' if vertical_align == "central" else ""
    ls_attr = f' letter-spacing="{letter_spacing}"' if letter_spacing else ""
    dir_attr = ' direction="rtl"' if rtl else ""
    rot_attr = f' transform="rotate({rotate_deg:.2f} {x:.2f} {y:.2f})"' if abs(rotate_deg) > 1e-6 else ""
    return (
        f'<text x="{x:.2f}" y="{y:.2f}"{rot_attr}{a_attr}{bl_attr}{dir_attr} '
        f'font-family="{font_family}" font-size="{font_size}"{w_attr}{ls_attr} '
        f'fill="{fill}"{role_attr}{note_attr}>{escape(text)}</text>'
    )


def _ellipse_cubic_path(cx: float, cy: float, rx: float, ry: float) -> str:
    """Pure affine-safe cubic Bezier ellipse path (M/C/Z only, zero SVG A commands)."""
    k = 0.5522847498
    kx, ky = rx * k, ry * k
    return (
        f"M {cx + rx:.2f} {cy:.2f} "
        f"C {cx + rx:.2f} {cy + ky:.2f} {cx + kx:.2f} {cy + ry:.2f} {cx:.2f} {cy + ry:.2f} "
        f"C {cx - kx:.2f} {cy + ry:.2f} {cx - rx:.2f} {cy + ky:.2f} {cx - rx:.2f} {cy:.2f} "
        f"C {cx - rx:.2f} {cy - ky:.2f} {cx - kx:.2f} {cy - ry:.2f} {cx:.2f} {cy - ry:.2f} "
        f"C {cx + kx:.2f} {cy - ry:.2f} {cx + rx:.2f} {cy - ky:.2f} {cx + rx:.2f} {cy:.2f} Z"
    )


def draw_cross_appendage_sigil(
    x: float,
    y: float,
    tangent_deg: float,
    glyph_text: str,
    sigil_style: str,
    color: str,
    accent: str,
    ms_num: int | None = None,
    outline_text: bool = False,
    label_note: str = "",
) -> str:
    """Draw one of the 7 distinct Sloane MS 3188 outer-lunette cross sigils using affine-safe primitives."""
    note_attr = f' data-label-note="{escape(label_note)}"' if label_note else ""
    parts: list[str] = []

    if sigil_style == "og_shield_cross":
        # Elliptical shield enclosing OG with small cross on top
        parts.append(
            f'<path d="{_ellipse_cubic_path(0.0, 2.0, 22.0, 12.5)}" fill="none" stroke="{color}" stroke-width="1.8" data-role="outer_heptagon_cross"/>'
        )
        parts.append(
            _emit_linear_text(
                glyph_text, 0.0, 2.5, 16.0, color, script="serif", bold=True, anchor="middle",
                vertical_align="central", outline_text=outline_text,
                data_role="outer_heptagon_cross_letter", data_label_note=label_note,
            )
        )
        parts.append(f'<line x1="0" y1="-19" x2="0" y2="-10.5" stroke="{accent}" stroke-width="1.8" stroke-linecap="round"/>')
        parts.append(f'<line x1="-5.0" y1="-15.5" x2="5.0" y2="-15.5" stroke="{accent}" stroke-width="1.8" stroke-linecap="round"/>')
        parts.append(f'<circle cx="0" cy="-19" r="1.2" fill="{accent}"/>')
    elif sigil_style == "a_right_cross":
        # Great Roman A with cross on its right side (A†, never Å)
        parts.append(
            _emit_linear_text(
                glyph_text, -6.0, 2.0, 21.0, color, script="serif", bold=True, anchor="middle",
                vertical_align="central", outline_text=outline_text,
                data_role="outer_heptagon_cross_letter", data_label_note=label_note,
            )
        )
        parts.append(f'<line x1="9.5" y1="-10.0" x2="9.5" y2="10.0" stroke="{accent}" stroke-width="1.8" stroke-linecap="round"/>')
        parts.append(f'<line x1="4.0" y1="-3.5" x2="15.0" y2="-3.5" stroke="{accent}" stroke-width="1.8" stroke-linecap="round"/>')
        parts.append(f'<circle cx="9.5" cy="-10.0" r="1.1" fill="{accent}"/>')
        if ms_num is not None:
            parts.append(
                _emit_linear_text(
                    str(ms_num), 20.0, 2.5, 12.0, accent, script="mono", bold=True, anchor="start",
                    vertical_align="central", outline_text=outline_text,
                    data_role="outer_heptagon_cross_num", data_label_note=label_note,
                )
            )
    elif sigil_style == "h_double_cross":
        # H with double-barred cross penetrating center
        parts.append(
            _emit_linear_text(
                glyph_text, 0.0, 3.0, 20.5, color, script="serif", bold=True, anchor="middle",
                vertical_align="central", outline_text=outline_text,
                data_role="outer_heptagon_cross_letter", data_label_note=label_note,
            )
        )
        parts.append(f'<line x1="0" y1="-17.5" x2="0" y2="11.5" stroke="{accent}" stroke-width="1.6" stroke-linecap="round"/>')
        parts.append(f'<line x1="-5.5" y1="-13.5" x2="5.5" y2="-13.5" stroke="{accent}" stroke-width="1.6" stroke-linecap="round"/>')
        parts.append(f'<line x1="-6.5" y1="-8.5" x2="6.5" y2="-8.5" stroke="{accent}" stroke-width="1.6" stroke-linecap="round"/>')
        if ms_num is not None:
            parts.append(
                _emit_linear_text(
                    str(ms_num), 17.5, 3.0, 12.0, accent, script="mono", bold=True, anchor="start",
                    vertical_align="central", outline_text=outline_text,
                    data_role="outer_heptagon_cross_num", data_label_note=label_note,
                )
            )
    elif sigil_style == "xe_cross":
        # Crossed XE glyph with top cross and number 21
        parts.append(
            _emit_linear_text(
                glyph_text, -2.0, 4.0, 19.0, color, script="serif", bold=True, anchor="middle",
                vertical_align="central", outline_text=outline_text,
                data_role="outer_heptagon_cross_letter", data_label_note=label_note,
            )
        )
        parts.append(f'<line x1="-2.0" y1="-17.5" x2="-2.0" y2="-6.0" stroke="{accent}" stroke-width="1.8" stroke-linecap="round"/>')
        parts.append(f'<line x1="-7.5" y1="-12.5" x2="3.5" y2="-12.5" stroke="{accent}" stroke-width="1.8" stroke-linecap="round"/>')
        if ms_num is not None:
            parts.append(
                _emit_linear_text(
                    str(ms_num), 18.0, 4.0, 12.0, accent, script="mono", bold=True, anchor="start",
                    vertical_align="central", outline_text=outline_text,
                    data_role="outer_heptagon_cross_num", data_label_note=label_note,
                )
            )
    else:
        # g_top_cross, l_cross, t_cross: crucified letter with top cross + right number
        parts.append(
            _emit_linear_text(
                glyph_text, 0.0, 4.0, 20.5, color, script="serif", bold=True, anchor="middle",
                vertical_align="central", outline_text=outline_text,
                data_role="outer_heptagon_cross_letter", data_label_note=label_note,
            )
        )
        parts.append(f'<line x1="0" y1="-18.0" x2="0" y2="-6.5" stroke="{accent}" stroke-width="1.8" stroke-linecap="round"/>')
        parts.append(f'<line x1="-5.5" y1="-13.0" x2="5.5" y2="-13.0" stroke="{accent}" stroke-width="1.8" stroke-linecap="round"/>')
        parts.append(f'<circle cx="-5.5" cy="-13.0" r="1.1" fill="{accent}"/><circle cx="5.5" cy="-13.0" r="1.1" fill="{accent}"/><circle cx="0" cy="-18.0" r="1.1" fill="{accent}"/>')
        if ms_num is not None:
            parts.append(
                _emit_linear_text(
                    str(ms_num), 16.5, 4.0, 12.0, accent, script="mono", bold=True, anchor="start",
                    vertical_align="central", outline_text=outline_text,
                    data_role="outer_heptagon_cross_num", data_label_note=label_note,
                )
            )

    return (
        f'<g transform="translate({x:.2f},{y:.2f}) rotate({tangent_deg:.2f})" '
        f'data-role="outer_heptagon_cross"{note_attr}>{"".join(parts)}</g>'
    )


def _emit_secret_name_segments(
    segments: list[dict[str, Any]],
    x: float,
    y: float,
    rot_deg: float,
    font_size: float,
    color: str,
    accent: str,
    outline_text: bool,
    label_note: str,
) -> str:
    """Render an inscribed Tabula Collecta secret name with embedded stacked fractions (21/8) & subscripts."""
    widths: list[float] = []
    for seg in segments:
        st = seg["type"]
        if st == "text":
            widths.append(len(seg["value"]) * font_size * 0.64)
        elif st == "stacked_fraction":
            widths.append(font_size * 0.95)
        elif st == "subscript":
            widths.append(len(seg["value"]) * font_size * 0.44 + 2.0)
    total_w = sum(widths)
    cur_x = -total_w / 2.0
    parts: list[str] = []
    for seg, w in zip(segments, widths):
        st = seg["type"]
        cx_seg = cur_x + w / 2.0
        if st == "text":
            parts.append(
                _emit_linear_text(
                    seg["value"], cx_seg, 0.0, font_size, color, script="serif", bold=True,
                    anchor="middle", vertical_align="central", outline_text=outline_text,
                    data_role="secret_name_inscribed", data_label_note=label_note,
                )
            )
        elif st == "stacked_fraction":
            f_sz = font_size * 0.56
            parts.append(
                _emit_linear_text(
                    seg["top"], cx_seg, -font_size * 0.34, f_sz, accent, script="mono", bold=True,
                    anchor="middle", vertical_align="central", outline_text=outline_text,
                    data_role="secret_name_inscribed", data_label_note=label_note,
                )
            )
            parts.append(
                f'<line x1="{cx_seg - font_size * 0.36:.2f}" y1="0.00" x2="{cx_seg + font_size * 0.36:.2f}" y2="0.00" '
                f'stroke="{accent}" stroke-width="1.0" data-role="secret_name_bar"/>'
            )
            parts.append(
                _emit_linear_text(
                    seg["bottom"], cx_seg, font_size * 0.36, f_sz, accent, script="mono", bold=True,
                    anchor="middle", vertical_align="central", outline_text=outline_text,
                    data_role="secret_name_inscribed", data_label_note=label_note,
                )
            )
        elif st == "subscript":
            parts.append(
                _emit_linear_text(
                    seg["value"], cx_seg, font_size * 0.30, font_size * 0.56, accent, script="mono", bold=True,
                    anchor="middle", vertical_align="central", outline_text=outline_text,
                    data_role="secret_name_inscribed", data_label_note=label_note,
                )
            )
        cur_x += w
    return (
        f'<g transform="translate({x:.2f},{y:.2f}) rotate({rot_deg:.2f})" '
        f'data-role="secret_name_group" data-label-note="{escape(label_note)}">{"".join(parts)}</g>'
    )


def _emit_zabathiel_i_21_8(
    x: float,
    y: float,
    color: str,
    accent: str,
    outline_text: bool,
    label_note: str,
) -> str:
    """Render Zabathiel's 7th token: 'I' paired with stacked 21/8 (representing EL in Sloane MS 3188)."""
    parts = [
        _emit_linear_text(
            "I", -6.5, 0.0, 17.0, color, script="serif", bold=True, anchor="middle",
            vertical_align="central", outline_text=outline_text,
            data_role="inner_heptagon_archangel", data_label_note=label_note,
        ),
        _emit_linear_text(
            "21", 7.0, -5.5, 8.8, accent, script="mono", bold=True, anchor="middle",
            vertical_align="central", outline_text=outline_text,
            data_role="inner_heptagon_archangel", data_label_note=label_note,
        ),
        f'<line x1="1.5" y1="0.0" x2="12.5" y2="0.0" stroke="{accent}" stroke-width="1.0" data-role="inner_heptagon_archangel_bar"/>',
        _emit_linear_text(
            "8", 7.0, 5.5, 8.8, accent, script="mono", bold=True, anchor="middle",
            vertical_align="central", outline_text=outline_text,
            data_role="inner_heptagon_archangel", data_label_note=label_note,
        ),
    ]
    return f'<g transform="translate({x:.2f},{y:.2f})" data-role="inner_heptagon_archangel_group" data-label-note="{escape(label_note)}">{"".join(parts)}</g>'


def _emit_manuscript_header(
    header_data: dict[str, Any],
    cx: float,
    theme: dict[str, Any],
    outline_text: bool,
) -> list[str]:
    """Draw Sloane MS 3188 fol. 30r manuscript header above the seal (cy shifted to 770.0)."""
    ink, accent = theme["ink_main"], theme["accent_red"]
    out: list[str] = []
    # Main Latin title on left-center
    out.append(
        "  "
        + _emit_linear_text(
            header_data["title_left"], cx - 80.0, 56.0, 32.0, ink, script="serif", bold=True,
            anchor="middle", vertical_align="central", outline_text=outline_text,
            data_role="manuscript_header_text", data_label_note="fol. 30r Title Left",
        )
    )
    # EMETH with double underline
    emeth_x, emeth_y = cx - 175.0, 108.0
    out.append(
        "  "
        + _emit_linear_text(
            header_data["title_emeth"], emeth_x, emeth_y, 26.0, accent, script="serif", bold=True,
            anchor="middle", vertical_align="central", outline_text=outline_text,
            data_role="manuscript_header_text", data_label_note="fol. 30r EMETH",
        )
    )
    out.append(f'  <line x1="{emeth_x - 56:.2f}" y1="{emeth_y + 15:.2f}" x2="{emeth_x + 56:.2f}" y2="{emeth_y + 15:.2f}" stroke="{accent}" stroke-width="1.6" data-role="manuscript_header_rule"/>')
    out.append(f'  <line x1="{emeth_x - 56:.2f}" y1="{emeth_y + 19.5:.2f}" x2="{emeth_x + 56:.2f}" y2="{emeth_y + 19.5:.2f}" stroke="{accent}" stroke-width="1.2" data-role="manuscript_header_rule"/>')
    # nuncupatum: / DEI
    out.append(
        "  "
        + _emit_linear_text(
            header_data["subtitle_top"], cx - 15.0, 100.0, 19.0, ink, script="serif", bold=False,
            anchor="middle", vertical_align="central", outline_text=outline_text,
            data_role="manuscript_header_text", data_label_note="fol. 30r nuncupatum",
        )
    )
    out.append(
        "  "
        + _emit_linear_text(
            header_data["subtitle_dei"], cx - 15.0, 132.0, 22.0, ink, script="serif", bold=True,
            anchor="middle", vertical_align="central", outline_text=outline_text,
            data_role="manuscript_header_text", data_label_note="fol. 30r DEI",
        )
    )
    # Right-side vocalized Hebrew lines (אֱמֶת / אֵמֶת) + pure cubic curly brace + hebraicæ
    heb_x = cx + 145.0
    out.append(
        "  "
        + _emit_linear_text(
            header_data["hebrew_lines"][0], heb_x, 82.0, 25.0, ink, script="hebrew_square", bold=True,
            anchor="middle", vertical_align="central", outline_text=outline_text,
            data_role="manuscript_header_text", data_label_note="fol. 30r Hebrew Emet 1", rtl=True,
        )
    )
    out.append(
        "  "
        + _emit_linear_text(
            header_data["hebrew_lines"][1], heb_x, 120.0, 25.0, ink, script="hebrew_square", bold=True,
            anchor="middle", vertical_align="central", outline_text=outline_text,
            data_role="manuscript_header_text", data_label_note="fol. 30r Hebrew Emet 2", rtl=True,
        )
    )
    # Pure cubic right curly brace '}'
    bx, by0, by1 = heb_x + 48.0, 68.0, 134.0
    bym = (by0 + by1) / 2.0
    brace_d = (
        f"M {bx:.2f} {by0:.2f} "
        f"C {bx + 12:.2f} {by0:.2f} {bx + 8:.2f} {bym - 6:.2f} {bx + 18:.2f} {bym:.2f} "
        f"C {bx + 8:.2f} {bym + 6:.2f} {bx + 12:.2f} {by1:.2f} {bx:.2f} {by1:.2f}"
    )
    out.append(f'  <path d="{brace_d}" fill="none" stroke="{ink}" stroke-width="1.6" stroke-linecap="round" data-role="manuscript_header_brace"/>')
    out.append(
        "  "
        + _emit_linear_text(
            header_data["hebrew_gloss"], bx + 28.0, bym, 18.0, ink, script="serif", bold=False,
            anchor="start", vertical_align="central", outline_text=outline_text,
            data_role="manuscript_header_text", data_label_note="fol. 30r hebraicæ",
        )
    )
    return out


def load_sigillum_from_sqlite(sqlite_path: Path) -> dict[str, Any]:
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(enochian_sigillum_dei)").fetchall()]
        has_full = "full_seal_layers_json" in cols
        if has_full:
            row = conn.execute(
                "SELECT s.entity_id, s.tradition_id, s.data_status, s.outer_ring_json, s.derived_god_names_json, "
                "s.heptagon_arcs_json, s.tabula_collecta_json, s.planetary_archangels_json, s.witness_id, s.locator, "
                "s.full_seal_layers_json, w.work_title, w.archive, w.identifier, w.license "
                "FROM enochian_sigillum_dei s JOIN witnesses w ON s.witness_id = w.witness_id "
                "WHERE s.entity_id = 'enochian:sigillum_dei_aemeth'"
            ).fetchone()
            full_layers = json.loads(row[10]) if row[10] else {}
            w_meta = {"work_title": row[11], "archive": row[12], "identifier": row[13], "license": row[14]}
        else:
            row = conn.execute(
                "SELECT s.entity_id, s.tradition_id, s.data_status, s.outer_ring_json, s.derived_god_names_json, "
                "s.heptagon_arcs_json, s.tabula_collecta_json, s.planetary_archangels_json, s.witness_id, s.locator, "
                "w.work_title, w.archive, w.identifier, w.license "
                "FROM enochian_sigillum_dei s JOIN witnesses w ON s.witness_id = w.witness_id "
                "WHERE s.entity_id = 'enochian:sigillum_dei_aemeth'"
            ).fetchone()
            full_layers = {}
            w_meta = {"work_title": row[10], "archive": row[11], "identifier": row[12], "license": row[13]}
        return {
            "entity_id": row[0],
            "tradition_id": row[1],
            "data_status": row[2],
            "outer_ring_40": json.loads(row[3]),
            "derived_seven_god_names": json.loads(row[4]),
            "outer_heptagon_arcs": json.loads(row[5]),
            "tabula_collecta_7x7": json.loads(row[6]),
            "planetary_archangels": json.loads(row[7]),
            "witness_id": row[8],
            "locator": row[9],
            "full_seal_layers": full_layers,
            "witness_meta": w_meta,
        }
    finally:
        conn.close()


def _apply_edition_variant_to_ring(data: dict[str, Any], edition_variant: str) -> list[dict[str, Any]]:
    ring = copy.deepcopy(sorted(data["outer_ring_40"], key=lambda s: s["slot_index"]))
    layers = data.get("full_seal_layers") or {}
    variants = layers.get("edition_variants") or {}
    if edition_variant not in VALID_EDITION_VARIANTS:
        raise ValueError(f"非法 edition_variant: {edition_variant!r}（仅支持 {VALID_EDITION_VARIANTS}）")
    if data.get("data_status") == "verified_canon" and edition_variant in variants:
        v_cfg = variants[edition_variant]
        for idx, key in ((6, "slot_6"), (21, "slot_21"), (35, "slot_35")):
            ring[idx]["char"] = v_cfg[key]["char"]
            ring[idx]["jump_number"] = v_cfg[key]["jump_number"]
    return ring


def trace_automaton_paths(data: dict[str, Any], ring_override: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    ring = {s["slot_index"]: s for s in (ring_override if ring_override is not None else data["outer_ring_40"])}
    traces = []
    for target in data["derived_seven_god_names"]:
        cur, path_slots, chars, visited = target["start_slot"], [], [], set()
        while True:
            if cur in visited:
                raise ValueError(f"死循环 @ {cur}")
            visited.add(cur)
            node = ring[cur]
            path_slots.append(cur)
            chars.append(node["char"])
            if node["jump_number"] is None:
                break
            cur = (cur + node["jump_number"]) % 40 if node["jump_direction"] == "above_cw" else (cur - node["jump_number"]) % 40
        if "".join(chars) != target["raw_derived"]:
            raise ValueError(f"不符: {''.join(chars)} != {target['raw_derived']}")
        traces.append({**target, "slot_path": path_slots})
    return traces


def _compute_woven_heptagram_geometry(cx: float, cy: float, r_h1_in: float, w_rib: float) -> dict[str, Any]:
    """Compute exact {7/2} double-line ribbon rails & analytical over/under intersection clip intervals."""
    verts = polygon_vertices(cx, cy, r_h1_in, 7, -90.0)
    # Ribbon k connects verts[k] -> verts[(k+2)%7]
    # Note: top horizontal ribbon is k=6 (verts[6] -> verts[1])
    raw_rails: list[dict[str, Any]] = []
    for k in range(7):
        p0, p1 = verts[k], verts[(k + 2) % 7]
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        seg_len = math.hypot(dx, dy)
        ux, uy = dx / seg_len, dy / seg_len
        # Inward normal pointing toward (cx, cy)
        nx, ny = -uy, ux
        mx, my = (p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0
        if nx * (cx - mx) + ny * (cy - my) < 0.0:
            nx, ny = -nx, -ny
        in0 = (p0[0] + w_rib * nx, p0[1] + w_rib * ny)
        in1 = (p1[0] + w_rib * nx, p1[1] + w_rib * ny)
        raw_rails.append({
            "k": k,
            "out0": p0,
            "out1": p1,
            "in0_raw": in0,
            "in1_raw": in1,
            "u": (ux, uy),
            "n": (nx, ny),
        })

    # Exact inner-rail vertex tips T_k = intersection of ribbon (k-2)%7 inner rail and ribbon k inner rail
    inner_tips = [
        line_intersection(
            raw_rails[(k - 2) % 7]["in0_raw"],
            raw_rails[(k - 2) % 7]["in1_raw"],
            raw_rails[k]["in0_raw"],
            raw_rails[k]["in1_raw"],
        )
        for k in range(7)
    ]
    for k in range(7):
        raw_rails[k]["in0"] = inner_tips[k]
        raw_rails[k]["in1"] = inner_tips[(k + 2) % 7]

    # Exact inner heptagon vertices (ap = 223.26) formed by adjacent inner rails (k) and (k+1)%7
    # Edge corresponding to ribbon k (verts[k]->verts[k+2]) lies between intersection with (k-1) and (k+1)
    inner_hept_verts = [
        line_intersection(
            raw_rails[k]["in0"],
            raw_rails[k]["in1"],
            raw_rails[(k + 1) % 7]["in0"],
            raw_rails[(k + 1) % 7]["in1"],
        )
        for k in range(7)
    ]

    # Exact clipped segments for each ribbon k:
    # Ribbon k passes OVER (k-1)%7 and UNDER (k+1)%7.
    # So we break both outer rail and inner rail of ribbon k where it crosses the strip of ribbon m = (k+1)%7!
    clipped_lines: list[tuple[tuple[float, float], tuple[float, float]]] = []
    for k in range(7):
        m = (k + 1) % 7
        rm = raw_rails[m]
        for a, b in ((raw_rails[k]["out0"], raw_rails[k]["out1"]), (raw_rails[k]["in0"], raw_rails[k]["in1"])):
            t_out = _line_param_intersection(a, b, rm["out0"], rm["out1"])
            t_in = _line_param_intersection(a, b, rm["in0"], rm["in1"])
            t_lo, t_hi = min(t_out, t_in), max(t_out, t_in)
            if 0.0 < t_lo < t_hi < 1.0:
                clipped_lines.append((a, _lerp_pt(a, b, t_lo)))
                clipped_lines.append((_lerp_pt(a, b, t_hi), b))
            else:
                clipped_lines.append((a, b))

    return {
        "verts": verts,
        "rails": raw_rails,
        "inner_tips": inner_tips,
        "inner_hept_verts": inner_hept_verts,
        "clipped_lines": clipped_lines,
    }


def render_sigillum_svg(
    data: dict[str, Any],
    theme_name: str = "wax_parchment",
    with_panel: bool = True,
    trace_god_names: bool = False,
    upright_bottom: bool = False,
    outline_text: bool = False,
    ornament_crosses: bool = True,
    edition_variant: str = "sloane_3188_text",
    with_manuscript_header: bool = False,
) -> tuple[str, dict[str, Any]]:
    if theme_name not in THEMES:
        raise ValueError(f"非法 theme_name: {theme_name!r}")
    if edition_variant not in VALID_EDITION_VARIANTS:
        raise ValueError(f"非法 edition_variant: {edition_variant!r}")
    if not isinstance(ornament_crosses, bool) or not isinstance(with_manuscript_header, bool):
        raise ValueError("ornament_crosses 与 with_manuscript_header 必须为布尔值")

    t = THEMES[theme_name]
    ring_eff = _apply_edition_variant_to_ring(data, edition_variant)
    traces = trace_automaton_paths(data, ring_override=ring_eff)
    layers = data.get("full_seal_layers") or {}

    svg_w = SEAL_CANVAS + (PANEL_WIDTH if with_panel else 0)
    svg_h = SEAL_CANVAS + (HEADER_H if with_manuscript_header else 0)
    cx = SEAL_CANVAS / 2.0
    cy = SEAL_CANVAS / 2.0 + (HEADER_H if with_manuscript_header else 0.0)

    # Exact v3.8.2 9-layer concentric radii
    r_outer_rim = R_SEAL          # 520.00
    r_40_out = 513.76
    r_40_in = 446.16              # == r_h1_out
    r_h1_out = r_40_in
    r_h1_in = 406.20
    w_rib = 30.0
    w_b1 = 27.0
    w_b2 = 27.0
    r_pentagram = 167.26
    cos_pi7 = math.cos(math.pi / 7.0)

    marker_defs = [
        f'    <marker id="jumpArrow{i}" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M 0 1.5 L 10 5 L 0 8.5 z" fill="{c}"/></marker>'
        for i, c in enumerate(t["trace_palette"])
    ]
    els: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" viewBox="0 0 {svg_w} {svg_h}" '
        f'data-entity-id="{escape(data["entity_id"])}" data-edition-variant="{escape(edition_variant)}" '
        f'data-text-mode="{"outlined" if outline_text else "text"}">',
        f'  <title>Sigillum Dei Aemeth ({escape(data["witness_id"])} / {escape(edition_variant)})</title>',
        "  <defs>",
        *marker_defs,
        "  </defs>",
        f'  <rect width="100%" height="100%" fill="{t["bg"]}" data-role="canvas_bg"/>',
    ]

    if with_manuscript_header and layers.get("manuscript_header_fol30r"):
        els.extend(_emit_manuscript_header(layers["manuscript_header_fol30r"], cx, t, outline_text))

    # Outer rim & 40-slot ring
    els.append(f'  <circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r_outer_rim:.2f}" fill="{t["ring_fill"]}" stroke="{t["ink_main"]}" stroke-width="3.2" data-role="outer_rim" data-label-note="Sigillum Dei Outer Circumference (Sloane MS 3188)"/>')
    els.append(f'  <circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r_40_out:.2f}" fill="none" stroke="{t["ink_main"]}" stroke-width="1.4" data-role="ring_frame"/>')
    els.append(f'  <circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r_40_in:.2f}" fill="{t["lunette_fill"]}" stroke="{t["ink_main"]}" stroke-width="2.6" data-role="ring_inner"/>')

    slot_step = 9.0
    for k in range(40):
        x1, y1 = polar(cx, cy, r_40_in, -90.0 + k * slot_step)
        x2, y2 = polar(cx, cy, r_40_out, -90.0 + k * slot_step)
        els.append(f'  <line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke="{t["ink_main"]}" stroke-width="1.1" data-role="ring_divider"/>')

    for slot in ring_eff:
        mid_ang = -90.0 + (slot["slot_index"] + 0.5) * slot_step
        rot_deg = normalize_text_angle(mid_ang + 90.0, upright_bottom)
        j_num, j_dir = slot["jump_number"], slot["jump_direction"]
        r_char, r_num = (
            (468.0, 498.5)
            if j_dir == "above_cw"
            else ((491.5, 460.0) if j_dir == "below_ccw" else (480.0, None))
        )
        lx, ly = polar(cx, cy, r_char, mid_ang)
        font_sz, fill_col, is_bold = (
            (28.0, t["accent_gold"], True)
            if slot["is_unused_anchor"]
            else ((24.0, t["accent_red"], True) if slot["is_capital_start"] else (20.5, t["ink_main"], False))
        )
        disp_ch = slot.get("display_char") or slot["char"]
        slot_note = f"40-Slot Automaton #{slot['slot_index']}: '{disp_ch}' (raw={slot['char']}, jump={j_num}, dir={j_dir})"
        els.append(
            "  "
            + _emit_linear_text(
                disp_ch, lx, ly, font_sz, fill_col, script="serif", bold=is_bold, anchor="middle",
                rotate_deg=rot_deg, vertical_align="central", outline_text=outline_text,
                data_role="outer_ring_40_char", data_label_note=slot_note,
            )
        )
        if j_num is not None and r_num is not None:
            nx, ny = polar(cx, cy, r_num, mid_ang)
            els.append(
                "  "
                + _emit_linear_text(
                    str(j_num), nx, ny, 12.0, t["accent_red"] if j_dir == "above_cw" else t["ink_muted"],
                    script="mono", bold=True, anchor="middle", rotate_deg=rot_deg, vertical_align="central",
                    outline_text=outline_text, data_role="outer_ring_40_jump", data_label_note=slot_note,
                )
            )

    # Layer 2 & 3: Outer Heptagon (49 cells) + 7 Outer Lunette Cross Sigils
    hept_out_pts = polygon_vertices(cx, cy, r_h1_out, 7, -90.0)
    hept_in_pts = polygon_vertices(cx, cy, r_h1_in, 7, -90.0)
    els.append(f'  <polygon points="{fmt_pts(hept_out_pts)}" fill="{t["hept_band_fill"]}" stroke="{t["ink_main"]}" stroke-width="2.4" data-role="outer_heptagon" data-label-note="Outer Heptagon 49-Cell Archangel Band"/>')
    els.append(f'  <polygon points="{fmt_pts(hept_in_pts)}" fill="{t["seal_fill"]}" stroke="{t["ink_main"]}" stroke-width="2.2" data-role="outer_heptagon_inner"/>')

    step_7 = 360.0 / 7.0
    apothem_h1_out = r_h1_out * cos_pi7
    r_lunette_mid = (r_h1_out + apothem_h1_out) / 2.0
    default_styles = ["g_top_cross", "a_right_cross", "l_cross", "xe_cross", "t_cross", "h_double_cross", "og_shield_cross"]
    for arc in sorted(data["outer_heptagon_arcs"], key=lambda a: a["arc_index"]):
        mid_ang = -90.0 - (arc["arc_index"] + 0.5) * step_7
        ax, ay = polar(cx, cy, r_lunette_mid + 2.0, mid_ang)
        glyph_txt = arc.get("manuscript_glyph_text") or arc["base_letter"]
        sig_style = arc.get("sigil_style") or default_styles[arc["arc_index"] % 7]
        tan_deg = normalize_text_angle(mid_ang + 90.0, upright_bottom)
        arc_note = f"Outer Lunette Cross Sigil #{arc['arc_index'] + 1}: {glyph_txt} (MS #{arc.get('manuscript_number')})"
        els.append(
            "  "
            + draw_cross_appendage_sigil(
                ax, ay, tan_deg, glyph_txt, sig_style, t["ink_main"], t["accent_red"],
                arc.get("manuscript_number"), outline_text=outline_text, label_note=arc_note,
            )
        )
        if ornament_crosses:
            # 2 small Maltese crosses in the left/right corners of each lunette (14 total)
            for d_ang in (-16.5, 16.5):
                mx_c, my_c = polar(cx, cy, r_h1_out - 15.0, mid_ang + d_ang)
                els.append(
                    "  "
                    + _draw_maltese_cross(
                        mx_c, my_c, 6.0, mid_ang + d_ang + 90.0, t["ink_main"],
                        data_role="maltese_cross", label_note=f"Lunette #{arc['arc_index'] + 1} corner Maltese cross",
                    )
                )

    # 49 cells along the 7 sides of the outer heptagon
    cells_49 = layers.get("outer_heptagon_49_cells") or []
    for k in range(7):
        o0, o1 = hept_out_pts[k], hept_out_pts[(k + 1) % 7]
        i0, i1 = hept_in_pts[k], hept_in_pts[(k + 1) % 7]
        side_ang = math.degrees(math.atan2(o1[1] - o0[1], o1[0] - o0[0]))
        cell_rot = normalize_text_angle(side_ang, upright_bottom)
        for c in range(7):
            if c > 0:
                p_out = _lerp_pt(o0, o1, c / 7.0)
                p_in = _lerp_pt(i0, i1, c / 7.0)
                els.append(f'  <line x1="{p_out[0]:.2f}" y1="{p_out[1]:.2f}" x2="{p_in[0]:.2f}" y2="{p_in[1]:.2f}" stroke="{t["ink_main"]}" stroke-width="1.1" data-role="outer_heptagon_cell_divider"/>')
            else:
                els.append(f'  <line x1="{o0[0]:.2f}" y1="{o0[1]:.2f}" x2="{i0[0]:.2f}" y2="{i0[1]:.2f}" stroke="{t["ink_main"]}" stroke-width="1.3" data-role="outer_heptagon_cell_divider"/>')
            if k < len(cells_49) and c < len(cells_49[k]):
                ch = cells_49[k][c]
                p_o0, p_o1 = _lerp_pt(o0, o1, c / 7.0), _lerp_pt(o0, o1, (c + 1) / 7.0)
                p_i0, p_i1 = _lerp_pt(i0, i1, c / 7.0), _lerp_pt(i0, i1, (c + 1) / 7.0)
                mx = (p_o0[0] + p_o1[0] + p_i0[0] + p_i1[0]) / 4.0
                my = (p_o0[1] + p_o1[1] + p_i0[1] + p_i1[1]) / 4.0
                c_note = f"Outer Heptagon 49-Cell ({k},{c}): '{ch}'"
                if ch == "+":
                    els.append("  " + _draw_maltese_cross(mx, my, 9.5, cell_rot, t["accent_red"], data_role="maltese_cross", label_note="49th cell Maltese cross"))
                else:
                    els.append(
                        "  "
                        + _emit_linear_text(
                            ch, mx, my, 21.0, t["ink_main"], script="serif", bold=True,
                            anchor="middle", rotate_deg=cell_rot, vertical_align="central",
                            outline_text=outline_text, data_role="outer_heptagon_49_cell", data_label_note=c_note,
                        )
                    )

    # Layer 4: 7 Outer Triangular Secret Name Zones (secret_names_inscribed)
    secret_inscribed = layers.get("secret_names_inscribed") or []
    for k, s_item in enumerate(secret_inscribed[:7]):
        mid_ang = -90.0 + (k + 0.5) * step_7
        sx, sy = polar(cx, cy, 340.0, mid_ang)
        s_rot = normalize_text_angle(mid_ang + 90.0, upright_bottom)
        s_note = f"Secret Name Inscribed #{k + 1}: {s_item['canonical_name']}"
        els.append(
            "  "
            + _emit_secret_name_segments(
                s_item["segments"], sx, sy, s_rot, 16.5, t["ink_main"], t["accent_red"],
                outline_text=outline_text, label_note=s_note,
            )
        )

    # Layer 5: {7/2} Double-Line Interlaced Heptagram Ribbons (analytical over/under clipping, 0 white masks)
    woven = _compute_woven_heptagram_geometry(cx, cy, r_h1_in, w_rib)
    for pa, pb in woven["clipped_lines"]:
        els.append(
            f'  <line x1="{pa[0]:.2f}" y1="{pa[1]:.2f}" x2="{pb[0]:.2f}" y2="{pb[1]:.2f}" '
            f'stroke="{t["ink_main"]}" stroke-width="2.2" stroke-linecap="round" '
            f'data-role="heptagram_7_2" data-label-note="Woven Heptagram {{7/2}} Ribbon (analytical clip)"/>'
        )

    # Four Orders of 28 Angels of Light
    orders = layers.get("four_orders_28_angels") or {}
    filiae_filiarum = orders.get("filiae_filiarum_lucis") or []
    filiae_lucis = orders.get("filiae_lucis") or []
    filii_filiorum = orders.get("filii_filiorum_lucis") or []
    filii_lucis_map = orders.get("filii_lucis") or {}
    filii_lucis = filii_lucis_map.get(edition_variant) or filii_lucis_map.get("sloane_3188_text") or []

    # 5a. Filiae Filiarum Lucis in the 7 outer star tips (clockwise from 12 o'clock)
    for k, angel in enumerate(filiae_filiarum[:7]):
        tip_ang = -90.0 + k * step_7
        tx, ty = polar(cx, cy, 294.0, tip_ang)
        a_rot = normalize_text_angle(tip_ang + 90.0, upright_bottom)
        els.append(
            "  "
            + _emit_linear_text(
                angel, tx, ty, 14.5, t["ink_main"], script="serif", bold=True, anchor="middle",
                rotate_deg=a_rot, vertical_align="central", outline_text=outline_text,
                data_role="angel_of_light", data_label_note=f"Filiae Filiarum Lucis #{k + 1}: {angel}",
            )
        )
        if ornament_crosses:
            mx_c, my_c = polar(cx, cy, 326.0, tip_ang)
            els.append(
                "  "
                + _draw_maltese_cross(
                    mx_c, my_c, 6.2, tip_ang + 90.0, t["ink_main"],
                    data_role="maltese_cross", label_note=f"Star tip #{k + 1} Maltese cross",
                )
            )

    # 5b. Filiae Lucis inside the 7 {7/2} interlaced ribbons (clockwise from top horizontal ribbon k=6)
    ap_rib_mid = r_h1_in * math.cos(2.0 * math.pi / 7.0) - w_rib / 2.0  # 238.26 px
    for j, angel in enumerate(filiae_lucis[:7]):
        mid_ang = -90.0 + j * step_7
        rx, ry = polar(cx, cy, ap_rib_mid, mid_ang)
        r_rot = normalize_text_angle(mid_ang + 90.0, upright_bottom)
        els.append(
            "  "
            + _emit_linear_text(
                angel, rx, ry, 16.5, t["ink_main"], script="serif", bold=True, anchor="middle",
                rotate_deg=r_rot, vertical_align="central", outline_text=outline_text,
                data_role="angel_of_light", data_label_note=f"Filiae Lucis #{j + 1}: {angel}",
            )
        )
        if ornament_crosses:
            # Tangent vector along ribbon j
            tan_rad = math.radians(mid_ang + 90.0)
            ux, uy = math.cos(tan_rad), math.sin(tan_rad)
            text_half = max(12.0, len(angel) * 5.2 + 12.0)
            # Symmetric Maltese crosses flanking the text inside the ribbon's central span
            if text_half + 10.0 <= 78.0:
                for sign in (-1.0, 1.0):
                    cx_m = rx + sign * (text_half + 10.0) * ux
                    cy_m = ry + sign * (text_half + 10.0) * uy
                    els.append(
                        "  "
                        + _draw_maltese_cross(
                            cx_m, cy_m, 5.5, r_rot, t["ink_main"],
                            data_role="maltese_cross", label_note=f"Ribbon #{j + 1} inner Maltese cross",
                        )
                    )
            # Outer wing Maltese crosses along each ribbon arm (outside the crossing)
            for sign in (-1.0, 1.0):
                wx_m = rx + sign * 195.0 * ux
                wy_m = ry + sign * 195.0 * uy
                els.append(
                    "  "
                    + _draw_maltese_cross(
                        wx_m, wy_m, 5.5, r_rot, t["ink_main"],
                        data_role="maltese_cross", label_note=f"Ribbon #{j + 1} wing Maltese cross",
                    )
                )

    # Layers 6 & 7: Two Concentric Inner Heptagon Bands (ap = 223.26 -> 196.26 -> 169.26)
    ap0 = r_h1_in * math.cos(2.0 * math.pi / 7.0) - w_rib  # 223.260
    ap1 = ap0 - w_b1                                       # 196.260
    ap2 = ap1 - w_b2                                       # 169.260
    r_ih0 = ap0 / cos_pi7
    r_ih1 = ap1 / cos_pi7
    r_ih2 = ap2 / cos_pi7
    # Flat-top regular heptagons: vertices at -90 - 180/7 + k * 360/7
    start_flat_top = -90.0 - step_7 / 2.0
    ih0_pts = polygon_vertices(cx, cy, r_ih0, 7, start_flat_top)
    ih1_pts = polygon_vertices(cx, cy, r_ih1, 7, start_flat_top)
    ih2_pts = polygon_vertices(cx, cy, r_ih2, 7, start_flat_top)

    els.append(f'  <polygon points="{fmt_pts(ih0_pts)}" fill="{t["inner_hept_fill"]}" stroke="{t["ink_main"]}" stroke-width="2.0" data-role="inner_heptagon_outer"/>')
    els.append(f'  <polygon points="{fmt_pts(ih1_pts)}" fill="{t["hept_band_fill"]}" stroke="{t["ink_main"]}" stroke-width="1.8" data-role="inner_heptagon_middle"/>')
    els.append(f'  <polygon points="{fmt_pts(ih2_pts)}" fill="{t["seal_fill"]}" stroke="{t["ink_main"]}" stroke-width="2.0" data-role="inner_heptagon_inner"/>')

    def _emit_hept_band_order(
        names: list[str],
        r_mid: float,
        side_half_len: float,
        font_sz: float,
        order_label: str,
    ) -> None:
        for j, angel in enumerate(names[:7]):
            mid_ang = -90.0 + j * step_7
            bx, by = polar(cx, cy, r_mid, mid_ang)
            b_rot = normalize_text_angle(mid_ang + 90.0, upright_bottom)
            els.append(
                "  "
                + _emit_linear_text(
                    angel, bx, by, font_sz, t["ink_main"], script="serif", bold=True, anchor="middle",
                    rotate_deg=b_rot, vertical_align="central", outline_text=outline_text,
                    data_role="angel_of_light", data_label_note=f"{order_label} #{j + 1}: {angel}",
                )
            )
            if ornament_crosses:
                tan_rad = math.radians(mid_ang + 90.0)
                ux, uy = math.cos(tan_rad), math.sin(tan_rad)
                text_half = max(8.0, len(angel) * font_sz * 0.30)
                avail_start = text_half + 10.0  # >= 6px clearance + dot radius
                avail_end = side_half_len - 12.0
                if avail_end >= avail_start:
                    # Place 1 or 2 symmetric dot crosses on each side depending on available span
                    offsets = [avail_start]
                    if avail_end - avail_start >= 16.0:
                        offsets.append((avail_start + avail_end) / 2.0)
                    for off in offsets:
                        for sign in (-1.0, 1.0):
                            dx_c = bx + sign * off * ux
                            dy_c = by + sign * off * uy
                            els.append(
                                "  "
                                + _draw_dot_cross(
                                    dx_c, dy_c, 4.0, b_rot, t["ink_main"],
                                    data_role="dot_cross", label_note=f"{order_label} #{j + 1} dot cross",
                                )
                            )

    side_half_b1 = ((ap0 + ap1) / 2.0) * math.tan(math.pi / 7.0)
    side_half_b2 = ((ap1 + ap2) / 2.0) * math.tan(math.pi / 7.0)
    _emit_hept_band_order(filii_filiorum, (ap0 + ap1) / 2.0, side_half_b1, 15.0, "Filii Filiarum Lucis")
    _emit_hept_band_order(filii_lucis, (ap1 + ap2) / 2.0, side_half_b2, 14.5, "Filii Lucis")

    # Layer 8: Zabathiel 7 tokens in the 7 cavities between innermost heptagon and central pentagram
    zab_tokens = layers.get("innermost_heptagon_zabathiel") or ["Z", "A", "B", "A", "T", "H", "I_21_8"]
    zab_slots = [
        (-112.0, 136.0),
        (-50.0, 136.0),
        (18.0, 142.0),
        (74.0, 138.0),
        (106.0, 138.0),
        (162.0, 142.0),
        (-142.0, 134.0),
    ]
    for idx_z, (tok, (z_ang, z_rad)) in enumerate(zip(zab_tokens[:7], zab_slots)):
        zx, zy = polar(cx, cy, z_rad, z_ang)
        z_note = f"Innermost Heptagon Zabathiel #{idx_z + 1}: {tok}"
        if tok == "I_21_8":
            els.append("  " + _emit_zabathiel_i_21_8(zx, zy, t["ink_main"], t["accent_red"], outline_text, z_note))
        else:
            els.append(
                "  "
                + _emit_linear_text(
                    tok, zx, zy, 17.5, t["ink_main"], script="serif", bold=True, anchor="middle",
                    vertical_align="central", outline_text=outline_text,
                    data_role="inner_heptagon_archangel", data_label_note=z_note,
                )
            )

    # Layer 9: Central Pentagram {5/2}, 5 Split Archangels, Central Pentagon & Levanael Cross
    pent_pts = polygon_vertices(cx, cy, r_pentagram, 5, -90.0)
    els.append(f'  <polygon points="{fmt_pts([pent_pts[0], pent_pts[2], pent_pts[4], pent_pts[1], pent_pts[3]])}" fill="none" stroke="{t["ink_main"]}" stroke-width="2.4" data-role="pentagram_5_2" data-label-note="Central Pentagram {{5/2}}"/>')
    inner_pent_pts = [
        line_intersection(pent_pts[k], pent_pts[(k + 2) % 5], pent_pts[(k + 1) % 5], pent_pts[(k + 3) % 5])
        for k in range(5)
    ]
    els.append(f'  <polygon points="{fmt_pts(inner_pent_pts)}" fill="{t["seal_fill"]}" stroke="{t["ink_main"]}" stroke-width="1.6" data-role="inner_pentagon"/>')

    split_arch = layers.get("pentagram_split_archangels") or [
        ["Z", "EDEKIEIL"], ["M", "ADIMIEL"], ["S", "EMELIEL"], ["N", "OGAHEL"], ["C", "ORABIEL"]
    ]
    for k, (tip_init, bay_rest) in enumerate(split_arch[:5]):
        # Tip triangle centroid: vertex pent_pts[k] + inner_pent_pts[(k-1)%5] + inner_pent_pts[k]
        p_tip = pent_pts[k]
        p_l = inner_pent_pts[(k - 1) % 5]
        p_r = inner_pent_pts[k]
        tcx = (p_tip[0] + p_l[0] + p_r[0]) / 3.0
        tcy = (p_tip[1] + p_l[1] + p_r[1]) / 3.0
        els.append(
            "  "
            + _emit_linear_text(
                tip_init, tcx, tcy, 17.5, t["ink_main"], script="serif", bold=True, anchor="middle",
                vertical_align="central", outline_text=outline_text,
                data_role="pentagram_tip_initial", data_label_note=f"Pentagram Tip Initial #{k + 1}: {tip_init}",
            )
        )
        bay_ang = -54.0 + k * 72.0
        bx, by = polar(cx, cy, r_pentagram * 0.54, bay_ang)
        b_rot = normalize_text_angle(bay_ang + 90.0, upright_bottom)
        els.append(
            "  "
            + _emit_linear_text(
                bay_rest, bx, by, 10.5, t["ink_main"], script="serif", bold=True, anchor="middle",
                rotate_deg=b_rot, vertical_align="central", outline_text=outline_text,
                data_role="pentagram_archangel", data_label_note=f"Pentagram Bay Remainder #{k + 1}: {tip_init}{bay_rest}",
            )
        )

    # Central Cross & Levanael (VA / LE / NA / el)
    cross_arm = 38.0
    els.append(f'  <line x1="{cx:.2f}" y1="{cy - cross_arm:.2f}" x2="{cx:.2f}" y2="{cy + cross_arm:.2f}" stroke="{t["accent_red"]}" stroke-width="2.8" stroke-linecap="round" data-role="central_cross"/>')
    els.append(f'  <line x1="{cx - cross_arm:.2f}" y1="{cy:.2f}" x2="{cx + cross_arm:.2f}" y2="{cy:.2f}" stroke="{t["accent_red"]}" stroke-width="2.8" stroke-linecap="round" data-role="central_cross"/>')
    lev = layers.get("central_cross_levanael") or {"top": "VA", "left": "LE", "right": "NA", "bottom": "el"}
    for pos_key, (ox, oy) in (("top", (0.0, -23.0)), ("left", (-24.0, 0.0)), ("right", (24.0, 0.0)), ("bottom", (0.0, 23.0))):
        qtxt = lev[pos_key]
        # Shift slightly off cross arms into clean central pentagon space
        px_l, py_l = cx + ox, cy + oy
        if pos_key == "top":
            px_l, py_l = cx + 15.0, cy - 17.0
        elif pos_key == "left":
            px_l, py_l = cx - 17.0, cy - 15.0
        elif pos_key == "right":
            px_l, py_l = cx + 17.0, cy + 16.0
        elif pos_key == "bottom":
            px_l, py_l = cx - 15.0, cy + 17.0
        els.append(
            "  "
            + _emit_linear_text(
                qtxt, px_l, py_l, 12.5, t["ink_main"], script="serif", bold=True, anchor="middle",
                vertical_align="central", outline_text=outline_text,
                data_role="central_cross_archangel", data_label_note=f"Central Cross Levanael ({pos_key}): {qtxt}",
            )
        )

    # Optional 40-slot automaton traces
    if trace_god_names:
        for t_idx, tr in enumerate(traces):
            pal_idx = t_idx % 7
            col, s_path = t["trace_palette"][pal_idx], tr["slot_path"]
            for a_slot, b_slot in zip(s_path, s_path[1:]):
                ang_a, ang_b = -90.0 + (a_slot + 0.5) * slot_step, -90.0 + (b_slot + 0.5) * slot_step
                ax, ay = polar(cx, cy, r_40_in - 3.0, ang_a)
                bx, by = polar(cx, cy, r_40_in - 3.0, ang_b)
                diff = ((ang_b - ang_a + 180.0) % 360.0) - 180.0
                kx, ky = polar(cx, cy, r_40_in * (0.76 - (t_idx % 3) * 0.03), ang_a + diff / 2.0)
                els.append(f'  <path d="M {ax:.2f},{ay:.2f} Q {kx:.2f},{ky:.2f} {bx:.2f},{by:.2f}" fill="none" stroke="{col}" stroke-width="1.8" opacity="0.68" stroke-dasharray="5,3" marker-end="url(#jumpArrow{pal_idx})" data-role="automaton_trace"/>')
            sx, sy = polar(cx, cy, r_40_in - 3.0, -90.0 + (s_path[0] + 0.5) * slot_step)
            els.append(f'  <circle cx="{sx:.2f}" cy="{sy:.2f}" r="4.8" fill="{col}" stroke="#FFFFFF" stroke-width="1.2" data-role="automaton_trace"/>')

    # Optional right-side audit panel
    row_names = data["tabula_collecta_7x7"]["row_secret_names"]
    archangels = data["planetary_archangels"]
    if with_panel:
        px, py = SEAL_CANVAS + 20, 52
        els.append(f'  <line x1="{SEAL_CANVAS + 4}" y1="30" x2="{SEAL_CANVAS + 4}" y2="{svg_h - 30}" stroke="{t["ink_muted"]}" stroke-width="1" stroke-dasharray="4,4" data-role="audit_panel_divider"/>')

        def p_text(txt: str, size: float = 12, bold: bool = False, color: str = t["ink_main"], dy: float = 18, script: str = "mono") -> None:
            nonlocal py
            els.append(
                "  "
                + _emit_linear_text(
                    txt, px, py, size, color, script=script, bold=bold, anchor="start",
                    vertical_align="baseline", outline_text=outline_text, data_role="audit_panel_text",
                )
            )
            py += dy

        badge = "VERIFIED CANON" if data["data_status"] == "verified_canon" else "SYNTHETIC SMOKE FIXTURE"
        p_text("SIGILLUM DEI AEMETH", 22, True, t["ink_main"], 24, "serif")
        p_text(f"[{badge}] ({edition_variant})", 11.0, True, "#1E6B43" if data["data_status"] == "verified_canon" else t["accent_red"], 20)
        p_text(f"Witness : {data['witness_id']}", 10.5, False, t["ink_muted"], 15)
        p_text(f"Locator : {data['locator'][:52]}", 9.5, False, t["ink_muted"], 22)
        p_text("1. 40-SLOT AUTOMATON -> 7 GOD NAMES", 12, True, t["accent_red"], 19)
        for idx, tr in enumerate(traces):
            p_text(f"* {tr['raw_derived']:<9} ({tr['planet_attribution'].upper():<7}) [{'->'.join(str(s) for s in tr['slot_path'])}]", 10, False, t["trace_palette"][idx % 7], 16)
        py += 12
        p_text("2. TABULA COLLECTA (7x7)", 12, True, t["accent_red"], 20)
        tc_grid = data["tabula_collecta_7x7"]["grid"]
        cell_w = 34
        grid_x0, grid_y0 = px + 6, py
        for r_idx, row in enumerate(tc_grid):
            for c_idx, ch in enumerate(row):
                rx, ry = grid_x0 + c_idx * cell_w, grid_y0 + r_idx * 26
                els.append(f'  <rect x="{rx}" y="{ry}" width="{cell_w}" height="26" fill="{t["seal_fill"]}" stroke="{t["ink_muted"]}" stroke-width="0.9" data-role="audit_panel_grid"/>')
                els.append(
                    "  "
                    + _emit_linear_text(
                        ch, rx + cell_w / 2.0, ry + 14.0, 12.0, t["ink_main"], script="mono", bold=True,
                        anchor="middle", vertical_align="central", outline_text=outline_text, data_role="audit_panel_text",
                    )
                )
            els.append(
                "  "
                + _emit_linear_text(
                    f"R{r_idx + 1}: {row_names[r_idx]}", grid_x0 + 7 * cell_w + 12, grid_y0 + r_idx * 26 + 14.0,
                    11.0, t["accent_gold"], script="mono", bold=True, anchor="start", vertical_align="central",
                    outline_text=outline_text, data_role="audit_panel_text",
                )
            )
        py = grid_y0 + 7 * 26 + 24
        p_text("3. SEVEN PLANETARY ARCHANGELS", 12, True, t["accent_red"], 20)
        for arch in archangels:
            p_text(f"- {arch['planet'].upper():<8} {arch['dee_spelling']:<11} [{arch['placement_zone']}]", 10.5, False, t["ink_main"], 18)
        v_info = (layers.get("edition_variants") or {}).get(edition_variant)
        if v_info:
            py += 8
            p_text("4. EDITION VARIANT", 12, True, t["accent_red"], 18)
            p_text(v_info["label"][:52], 9.5, False, t["ink_muted"], 15)

    els.append("</svg>")
    svg_text = "\n".join(els)
    text_count = svg_text.count("<text") + svg_text.count("<textPath")
    font_manifest_sha = None
    if outline_text:
        from mcp_server.engines.svg_text_outliner import get_font_manifest_sha256

        font_manifest_sha = get_font_manifest_sha256()

    v_meta = (layers.get("edition_variants") or {}).get(edition_variant, {})
    report = {
        "entity_id": data["entity_id"],
        "side": "obverse",
        "data_status": data["data_status"],
        "witness_id": data["witness_id"],
        "locator": data["locator"],
        "theme": theme_name,
        "upright_bottom": upright_bottom,
        "ornament_crosses": ornament_crosses,
        "edition_variant": edition_variant,
        "edition_variant_note": v_meta.get("witness_note", ""),
        "with_manuscript_header": with_manuscript_header,
        "text_mode": "outlined" if outline_text else "text",
        "font_manifest_sha256": font_manifest_sha,
        "text_element_count": text_count,
        "geometry_radii_px": {
            "r_outer_rim": r_outer_rim,
            "r_40_out": r_40_out,
            "r_ring_in_and_outer_heptagon": r_40_in,
            "r_h1_in": r_h1_in,
            "w_ribbon_7_2": w_rib,
            "ap_inner_hept_outer": round(ap0, 3),
            "ap_inner_hept_mid": round(ap1, 3),
            "ap_inner_hept_inner": round(ap2, 3),
            "r_inner_heptagon_exact": round(r_ih2, 3),
            "r_pentagram_5_2": r_pentagram,
            "cross_arm_half_len": cross_arm,
        },
        "verified_automaton_traces": traces,
        "tabula_collecta_rows": row_names,
        "planetary_archangels": [a["dee_spelling"] for a in archangels],
        "four_orders_28_angels_count": len(filiae_filiarum) + len(filiae_lucis) + len(filii_filiorum) + len(filii_lucis),
    }
    return svg_text, report


def render_sigillum_reverse_svg(
    data: dict[str, Any],
    theme_name: str = "wax_parchment",
    outline_text: bool = False,
) -> tuple[str, dict[str, Any]]:
    """Render the reverse AGLA Cross-Crosslet seal (BL Sloane MS 3188 fol. 10a & BM wax discs P&E 1838,1232.90a-c)."""
    if theme_name not in THEMES:
        raise ValueError(f"非法 theme_name: {theme_name!r}")
    t = THEMES[theme_name]
    layers = data.get("full_seal_layers") or {}
    rev = layers.get("reverse_agla_seal") or {
        "cross_type": "cross_crosslet_five_crosses",
        "quadrant_letters": {"top_left": "A", "top_right": "G", "bottom_left": "L", "bottom_right": "A"},
        "witness_id": data["witness_id"],
        "locator": "BL Sloane MS 3188, fol. 10a; corroborated by British Museum wax discs P&E 1838,1232.90a-c",
    }

    cx = cy = SEAL_CANVAS / 2.0
    r_outer_rim = R_SEAL   # 520.0
    r_inner_frame = 492.0
    arm_half = round(0.62 * R_SEAL, 2)  # 322.4
    bar_pos = 228.8
    bar_half = 72.8
    bar_offset = 4.5  # bold double-line engraving spacing
    q_off = 119.6

    els: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{SEAL_CANVAS}" height="{SEAL_CANVAS}" viewBox="0 0 {SEAL_CANVAS} {SEAL_CANVAS}" '
        f'data-entity-id="enochian:sigillum_dei_aemeth_reverse" data-side="reverse" '
        f'data-text-mode="{"outlined" if outline_text else "text"}">',
        f'  <title>Sigillum Dei Aemeth Reverse AGLA ({escape(rev["witness_id"])})</title>',
        f'  <rect width="100%" height="100%" fill="{t["bg"]}" data-role="canvas_bg"/>',
        f'  <circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r_outer_rim:.2f}" fill="{t["seal_fill"]}" stroke="{t["ink_main"]}" stroke-width="3.2" data-role="outer_rim" data-label-note="Sigillum Dei Reverse Outer Circumference"/>',
        f'  <circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r_inner_frame:.2f}" fill="none" stroke="{t["ink_main"]}" stroke-width="2.2" data-role="reverse_inner_frame"/>',
    ]

    # Cross-Crosslet (Five Crosses) rendered with bold double-line engraving strokes (pure <line>)
    ink = t["ink_main"]
    # Vertical main arm (double-line + center spine)
    for ox in (-bar_offset, 0.0, bar_offset):
        sw = 3.2 if ox == 0.0 else 1.8
        els.append(f'  <line x1="{cx + ox:.2f}" y1="{cy - arm_half:.2f}" x2="{cx + ox:.2f}" y2="{cy + arm_half:.2f}" stroke="{ink}" stroke-width="{sw}" stroke-linecap="round" data-role="reverse_cross_crosslet"/>')
    # Horizontal main arm
    for oy in (-bar_offset, 0.0, bar_offset):
        sw = 3.2 if oy == 0.0 else 1.8
        els.append(f'  <line x1="{cx - arm_half:.2f}" y1="{cy + oy:.2f}" x2="{cx + arm_half:.2f}" y2="{cy + oy:.2f}" stroke="{ink}" stroke-width="{sw}" stroke-linecap="round" data-role="reverse_cross_crosslet"/>')
    # 4 terminal crossbars at ±228.8 px (half-width 72.8 px)
    for sy in (-1.0, 1.0):
        y_bar = cy + sy * bar_pos
        for oy in (-3.2, 0.0, 3.2):
            sw = 2.8 if oy == 0.0 else 1.5
            els.append(f'  <line x1="{cx - bar_half:.2f}" y1="{y_bar + oy:.2f}" x2="{cx + bar_half:.2f}" y2="{y_bar + oy:.2f}" stroke="{ink}" stroke-width="{sw}" stroke-linecap="round" data-role="reverse_cross_crosslet"/>')
    for sx in (-1.0, 1.0):
        x_bar = cx + sx * bar_pos
        for ox in (-3.2, 0.0, 3.2):
            sw = 2.8 if ox == 0.0 else 1.5
            els.append(f'  <line x1="{x_bar + ox:.2f}" y1="{cy - bar_half:.2f}" x2="{x_bar + ox:.2f}" y2="{cy + bar_half:.2f}" stroke="{ink}" stroke-width="{sw}" stroke-linecap="round" data-role="reverse_cross_crosslet"/>')

    # Four Quadrant Letters: A (TL), G (TR), L (BL), A (BR)
    ql = rev["quadrant_letters"]
    for q_key, (dx, dy) in (
        ("top_left", (-q_off, -q_off)),
        ("top_right", (q_off, -q_off)),
        ("bottom_left", (-q_off, q_off)),
        ("bottom_right", (q_off, q_off)),
    ):
        ch = ql[q_key]
        els.append(
            "  "
            + _emit_linear_text(
                ch, cx + dx, cy + dy, 76.0, ink, script="serif", bold=True, anchor="middle",
                vertical_align="central", outline_text=outline_text,
                data_role="reverse_agla_letter", data_label_note=f"Reverse AGLA ({q_key}): {ch}",
            )
        )

    els.append("</svg>")
    svg_text = "\n".join(els)
    text_count = svg_text.count("<text") + svg_text.count("<textPath")
    font_manifest_sha = None
    if outline_text:
        from mcp_server.engines.svg_text_outliner import get_font_manifest_sha256

        font_manifest_sha = get_font_manifest_sha256()

    report = {
        "entity_id": "enochian:sigillum_dei_aemeth_reverse",
        "side": "reverse",
        "cross_type": rev["cross_type"],
        "quadrant_letters": ql,
        "data_status": data["data_status"],
        "witness_id": rev["witness_id"],
        "locator": rev["locator"],
        "theme": theme_name,
        "text_mode": "outlined" if outline_text else "text",
        "font_manifest_sha256": font_manifest_sha,
        "text_element_count": text_count,
        "geometry_radii_px": {
            "r_outer_rim": r_outer_rim,
            "r_inner_frame": r_inner_frame,
            "cross_arm_half_len": arm_half,
            "crossbar_pos": bar_pos,
            "crossbar_half_width": bar_half,
            "quadrant_letter_offset": q_off,
        },
    }
    return svg_text, report




def _sigillum_circle_bezier(cx: float, cy: float, r: float) -> tuple[str, list[float], list[float]]:
    k = 0.5522847498 * r
    x0, y0 = round(cx + r, 3), round(cy, 3)
    d = (
        f"M {x0:.3f} {y0:.3f} "
        f"C {cx + r:.3f} {cy + k:.3f} {cx + k:.3f} {cy + r:.3f} {cx:.3f} {cy + r:.3f} "
        f"C {cx - k:.3f} {cy + r:.3f} {cx - r:.3f} {cy + k:.3f} {cx - r:.3f} {cy:.3f} "
        f"C {cx - r:.3f} {cy - k:.3f} {cx - k:.3f} {cy - r:.3f} {cx:.3f} {cy - r:.3f} "
        f"C {cx + k:.3f} {cy - r:.3f} {cx + r:.3f} {cy - k:.3f} {x0:.3f} {y0:.3f} Z"
    )
    return d, [x0, y0], [x0, y0]


def _single_line_cross_strokes(
    cx: float,
    cy: float,
    r: float,
    rot_deg: float,
    role: str,
    note: str,
    recitation_ref: str | None = None,
) -> list[dict[str, Any]]:
    rad = math.radians(rot_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    def _rot(lx: float, ly: float) -> tuple[float, float]:
        return round(cx + lx * ca - ly * sa, 3), round(cy + lx * sa + ly * ca, 3)
    p_top, p_bot = _rot(0.0, -r), _rot(0.0, r)
    p_lft, p_rgt = _rot(-r, 0.0), _rot(r, 0.0)
    return [
        {
            "d": f"M {p_top[0]:.3f} {p_top[1]:.3f} L {p_bot[0]:.3f} {p_bot[1]:.3f}",
            "start_pt": [p_top[0], p_top[1]],
            "end_pt": [p_bot[0], p_bot[1]],
            "stroke_role": role,
            "ductus_provenance": "primary_manuscript_explicit",
            "note": f"{note} vertical bar",
            "recitation_ref": recitation_ref,
        },
        {
            "d": f"M {p_lft[0]:.3f} {p_lft[1]:.3f} L {p_rgt[0]:.3f} {p_rgt[1]:.3f}",
            "start_pt": [p_lft[0], p_lft[1]],
            "end_pt": [p_rgt[0], p_rgt[1]],
            "stroke_role": role,
            "ductus_provenance": "primary_manuscript_explicit",
            "note": f"{note} horizontal bar",
            "recitation_ref": recitation_ref,
        },
    ]


def compile_sigillum_stroke_program(
    sqlite_path: Path,
    order_mode: str = "physical_fabrication_order",
    edition_variant: str = "sloane_3188_text",
    ornament_crosses: bool = True,
    include_reverse_agla: bool = True,
) -> dict[str, Any]:
    """Compile a validated Ritual Stroke Program IR for John Dee's Sigillum Dei Aemeth (dual order modes)."""
    if order_mode not in ("physical_fabrication_order", "manuscript_dictation_order"):
        raise ValueError(
            f"Unsupported order_mode={order_mode!r}; allowed: ('physical_fabrication_order', 'manuscript_dictation_order')"
        )
    if edition_variant not in VALID_EDITION_VARIANTS:
        raise ValueError(f"Unsupported edition_variant={edition_variant!r}; allowed: {VALID_EDITION_VARIANTS}")

    from mcp_server.engines.ductus_glyphs import layout_single_stroke_latin
    from mcp_server.engines.ritual_stroke_ir import validate_stroke_program

    data = load_sigillum_from_sqlite(sqlite_path)
    ring_eff = _apply_edition_variant_to_ring(data, edition_variant)
    layers = data.get("full_seal_layers") or {}

    cx, cy = SEAL_CANVAS / 2.0, SEAL_CANVAS / 2.0
    r_outer_rim = R_SEAL
    r_40_out = 510.0
    r_40_in = 450.0
    r_h1_out = 446.0
    r_h1_in = 406.0
    w_rib = 30.0
    w_b1 = 27.0
    w_b2 = 27.0
    r_pentagram = 167.26
    cos_pi7 = math.cos(math.pi / 7.0)
    step_7 = 360.0 / 7.0
    slot_step = 9.0

    def _text_strokes(text: str, x: float, y: float, fs: float, rot: float, ref: str, prov: str = "primary_manuscript_explicit") -> list[dict[str, Any]]:
        lay = layout_single_stroke_latin(text, x, y, fs, anchor="middle", angle_deg=rot)
        out = []
        for s in lay["strokes"]:
            out.append({
                "d": s["d"],
                "start_pt": s["start_pt"],
                "end_pt": s["end_pt"],
                "stroke_role": "latin_stroke",
                "ductus_provenance": prov,
                "note": s["note"],
                "recitation_ref": ref,
            })
        return out

    rev_spec = layers.get("reverse_agla_seal") or {
        "quadrant_letters": {"top_left": "A", "top_right": "G", "bottom_left": "L", "bottom_right": "A"},
        "locator": "BL Sloane MS 3188, fol. 10a (1582-03-10)",
    }
    rev_loc = rev_spec.get("locator") or "BL Sloane MS 3188, fol. 10a (1582-03-10)"
    q_letters = rev_spec.get("quadrant_letters") or {"top_left": "A", "top_right": "G", "bottom_left": "L", "bottom_right": "A"}

    def _build_reverse_agla_phase() -> dict[str, Any]:
        c_rev_d, c_rev_s, c_rev_e = _sigillum_circle_bezier(cx, cy, r_outer_rim)
        arm = 240.0
        crosslet_bar = 68.0
        crosslet_off = 175.0
        agla_strokes: list[dict[str, Any]] = [
            {
                "d": c_rev_d, "start_pt": c_rev_s, "end_pt": c_rev_e,
                "stroke_role": "compass_circle", "ductus_provenance": "primary_manuscript_explicit",
                "note": "Reverse AGLA seal circumference (flip wax disc)", "recitation_ref": rev_loc,
            },
            {
                "d": f"M {cx:.3f} {cy - arm:.3f} L {cx:.3f} {cy + arm:.3f}",
                "start_pt": [round(cx, 3), round(cy - arm, 3)], "end_pt": [round(cx, 3), round(cy + arm, 3)],
                "stroke_role": "agla_crosslet", "ductus_provenance": "primary_manuscript_explicit",
                "note": "Reverse cross-crosslet main vertical shaft", "recitation_ref": rev_loc,
            },
            {
                "d": f"M {cx - arm:.3f} {cy:.3f} L {cx + arm:.3f} {cy:.3f}",
                "start_pt": [round(cx - arm, 3), round(cy, 3)], "end_pt": [round(cx + arm, 3), round(cy, 3)],
                "stroke_role": "agla_crosslet", "ductus_provenance": "primary_manuscript_explicit",
                "note": "Reverse cross-crosslet main horizontal beam", "recitation_ref": rev_loc,
            },
            {
                "d": f"M {cx - crosslet_bar:.3f} {cy - crosslet_off:.3f} L {cx + crosslet_bar:.3f} {cy - crosslet_off:.3f}",
                "start_pt": [round(cx - crosslet_bar, 3), round(cy - crosslet_off, 3)],
                "end_pt": [round(cx + crosslet_bar, 3), round(cy - crosslet_off, 3)],
                "stroke_role": "agla_crosslet", "ductus_provenance": "primary_manuscript_explicit",
                "note": "Reverse cross-crosslet top terminal bar", "recitation_ref": rev_loc,
            },
            {
                "d": f"M {cx - crosslet_bar:.3f} {cy + crosslet_off:.3f} L {cx + crosslet_bar:.3f} {cy + crosslet_off:.3f}",
                "start_pt": [round(cx - crosslet_bar, 3), round(cy + crosslet_off, 3)],
                "end_pt": [round(cx + crosslet_bar, 3), round(cy + crosslet_off, 3)],
                "stroke_role": "agla_crosslet", "ductus_provenance": "primary_manuscript_explicit",
                "note": "Reverse cross-crosslet bottom terminal bar", "recitation_ref": rev_loc,
            },
            {
                "d": f"M {cx - crosslet_off:.3f} {cy - crosslet_bar:.3f} L {cx - crosslet_off:.3f} {cy + crosslet_bar:.3f}",
                "start_pt": [round(cx - crosslet_off, 3), round(cy - crosslet_bar, 3)],
                "end_pt": [round(cx - crosslet_off, 3), round(cy + crosslet_bar, 3)],
                "stroke_role": "agla_crosslet", "ductus_provenance": "primary_manuscript_explicit",
                "note": "Reverse cross-crosslet left terminal bar", "recitation_ref": rev_loc,
            },
            {
                "d": f"M {cx + crosslet_off:.3f} {cy - crosslet_bar:.3f} L {cx + crosslet_off:.3f} {cy + crosslet_bar:.3f}",
                "start_pt": [round(cx + crosslet_off, 3), round(cy - crosslet_bar, 3)],
                "end_pt": [round(cx + crosslet_off, 3), round(cy + crosslet_bar, 3)],
                "stroke_role": "agla_crosslet", "ductus_provenance": "primary_manuscript_explicit",
                "note": "Reverse cross-crosslet right terminal bar", "recitation_ref": rev_loc,
            },
        ]
        agla_letter_strokes: list[dict[str, Any]] = []
        for q_key, (ox, oy) in (("top_left", (-108.0, -108.0)), ("top_right", (108.0, -108.0)), ("bottom_left", (-108.0, 108.0)), ("bottom_right", (108.0, 108.0))):
            ch = q_letters.get(q_key, "A")
            agla_letter_strokes.extend(_text_strokes(ch, cx + ox, cy + oy, 56.0, 0.0, rev_loc))

        flip_note = " (physical reverse flip after obverse)" if order_mode == "physical_fabrication_order" else " (1582-03-10 fol. 10a first received)"
        return {
            "phase_id": "reverse_agla_cross_crosslet",
            "phase_order": 0,
            "label": f"Reverse AGLA Five-Fold Cross-Crosslet{flip_note}",
            "ductus_provenance": "primary_manuscript_explicit",
            "recitation_refs": ["1582-03-10 BL Sloane MS 3188 fol. 10a: AGLA"],
            "units": [
                {
                    "unit_id": "unit_reverse_agla_crosslet",
                    "label": "Reverse AGLA Cross-Crosslet Frame (1582-03-10, fol. 10a)",
                    "script": "geometry",
                    "writing_direction": "clockwise",
                    "unit_tangent_vec": [1.0, 0.0],
                    "strokes": agla_strokes,
                },
                {
                    "unit_id": "unit_reverse_agla_letters",
                    "label": "Reverse AGLA Quadrant Letters (A / G / L / A)",
                    "script": "latin_hershey",
                    "writing_direction": "ltr",
                    "unit_tangent_vec": [1.0, 0.0],
                    "strokes": agla_letter_strokes,
                },
            ],
        }

    obverse_phases: list[dict[str, Any]] = []

    # Layer 1: Outer rim, 40-slot ring & 40 automaton chars/numbers
    l1_frame: list[dict[str, Any]] = []
    for rad_c, lbl_c in ((r_outer_rim, "Outer rim circle"), (r_40_out, "40-slot outer border"), (r_40_in, "40-slot inner border")):
        cd, cs, ce = _sigillum_circle_bezier(cx, cy, rad_c)
        l1_frame.append({
            "d": cd, "start_pt": cs, "end_pt": ce,
            "stroke_role": "compass_circle", "ductus_provenance": "primary_manuscript_explicit",
            "note": lbl_c, "recitation_ref": "1582-03-19 fol. 19r",
        })
    for k in range(40):
        x1, y1 = polar(cx, cy, r_40_in, -90.0 + k * slot_step)
        x2, y2 = polar(cx, cy, r_40_out, -90.0 + k * slot_step)
        l1_frame.append({
            "d": f"M {x1:.3f} {y1:.3f} L {x2:.3f} {y2:.3f}",
            "start_pt": [round(x1, 3), round(y1, 3)], "end_pt": [round(x2, 3), round(y2, 3)],
            "stroke_role": "frame_line", "ductus_provenance": "primary_manuscript_explicit",
            "note": f"40-slot radial divider {k}", "recitation_ref": "1582-03-19 fol. 19r",
        })
    l1_chars: list[dict[str, Any]] = []
    l1_centers: list[list[float]] = []
    for slot in ring_eff:
        mid_ang = -90.0 + (slot["slot_index"] + 0.5) * slot_step
        rot_deg = normalize_text_angle(mid_ang + 90.0, False)
        j_num, j_dir = slot["jump_number"], slot["jump_direction"]
        r_char, r_num = (468.0, 498.5) if j_dir == "above_cw" else ((491.5, 460.0) if j_dir == "below_ccw" else (480.0, None))
        lx, ly = polar(cx, cy, r_char, mid_ang)
        l1_centers.append([round(lx, 3), round(ly, 3)])
        disp_ch = slot.get("display_char") or slot["char"]
        l1_chars.extend(_text_strokes(disp_ch, lx, ly, 20.0, rot_deg, f"40-slot #{slot['slot_index']} ({disp_ch})"))
        if j_num is not None and r_num is not None:
            nx, ny = polar(cx, cy, r_num, mid_ang)
            l1_chars.extend(_text_strokes(str(j_num), nx, ny, 11.5, rot_deg, f"40-slot #{slot['slot_index']} jump={j_num}"))

    obverse_phases.append({
        "phase_id": "obverse_1_outer_40_ring",
        "phase_order": 0,
        "label": "Obverse Layer 1 — Outer Circumference & 40-Slot Automaton Ring (1582-03-19)",
        "ductus_provenance": "primary_manuscript_explicit",
        "recitation_refs": ["BL Sloane MS 3188 fol. 19r (1582-03-19)"],
        "units": [
            {
                "unit_id": "unit_40_ring_frame", "label": "Outer Circles & 40 Radial Dividers",
                "script": "geometry", "writing_direction": "clockwise", "unit_tangent_vec": [1.0, 0.0],
                "strokes": l1_frame,
            },
            {
                "unit_id": "unit_40_ring_glyphs", "label": f"40-Slot Ring Letters & Numbers ({edition_variant})",
                "script": "latin_hershey", "writing_direction": "clockwise", "unit_tangent_vec": [1.0, 0.0],
                "arc_center": [cx, cy], "glyph_centers": l1_centers,
                "strokes": l1_chars,
            },
        ],
    })

    # Layer 2: 7 Outer Lunette Cross Appendages (+ optional 14 Maltese crosses)
    apothem_h1_out = r_h1_out * cos_pi7
    r_lunette_mid = (r_h1_out + apothem_h1_out) / 2.0
    l2_strokes: list[dict[str, Any]] = []
    for arc in sorted(data["outer_heptagon_arcs"], key=lambda a: a["arc_index"]):
        mid_ang = -90.0 - (arc["arc_index"] + 0.5) * step_7
        ax, ay = polar(cx, cy, r_lunette_mid + 2.0, mid_ang)
        tan_deg = normalize_text_angle(mid_ang + 90.0, False)
        glyph_txt = arc.get("manuscript_glyph_text") or arc["base_letter"]
        l2_strokes.extend(_single_line_cross_strokes(ax, ay, 11.0, tan_deg, "ornament_cross", f"Lunette #{arc['arc_index']+1} cross appendage", "fol. 20r"))
        l2_strokes.extend(_text_strokes(glyph_txt, ax, ay, 16.0, tan_deg, f"Lunette #{arc['arc_index']+1}: {glyph_txt}"))
        if ornament_crosses:
            for d_ang in (-16.5, 16.5):
                mx_c, my_c = polar(cx, cy, r_h1_out - 15.0, mid_ang + d_ang)
                l2_strokes.extend(_single_line_cross_strokes(mx_c, my_c, 6.0, mid_ang + d_ang + 90.0, "ornament_cross", f"Lunette #{arc['arc_index']+1} Maltese cross", "fol. 30r"))

    obverse_phases.append({
        "phase_id": "obverse_2_outer_lunettes",
        "phase_order": 0,
        "label": "Obverse Layer 2 — Seven Outer Lunette Cross Appendages",
        "ductus_provenance": "primary_manuscript_explicit",
        "recitation_refs": ["BL Sloane MS 3188 fol. 20r"],
        "units": [
            {
                "unit_id": "unit_outer_lunette_sigils", "label": "7 Outer Lunette Cross Sigils",
                "script": "latin_hershey", "writing_direction": "counterclockwise", "unit_tangent_vec": [1.0, 0.0],
                "strokes": l2_strokes,
            }
        ],
    })

    # Layer 3: Outer Heptagon 49 Cells — strictly filled in 7 Archangel Column Flows (Zaphkiel..Gabriel+)
    hept_out_pts = polygon_vertices(cx, cy, r_h1_out, 7, -90.0)
    hept_in_pts = polygon_vertices(cx, cy, r_h1_in, 7, -90.0)
    l3_frame: list[dict[str, Any]] = []
    for poly_pts, lbl in ((hept_out_pts, "Outer heptagon boundary"), (hept_in_pts, "Outer heptagon inner boundary")):
        d_p = f"M {poly_pts[0][0]:.3f} {poly_pts[0][1]:.3f}" + "".join(f" L {px:.3f} {py:.3f}" for px, py in poly_pts[1:]) + " Z"
        l3_frame.append({
            "d": d_p, "start_pt": [round(poly_pts[0][0], 3), round(poly_pts[0][1], 3)],
            "end_pt": [round(poly_pts[0][0], 3), round(poly_pts[0][1], 3)],
            "stroke_role": "frame_line", "ductus_provenance": "primary_manuscript_explicit",
            "note": lbl, "recitation_ref": "fol. 20v",
        })
    for k in range(7):
        o0, o1 = hept_out_pts[k], hept_out_pts[(k + 1) % 7]
        i0, i1 = hept_in_pts[k], hept_in_pts[(k + 1) % 7]
        for c in range(7):
            po, pi = _lerp_pt(o0, o1, c / 7.0), _lerp_pt(i0, i1, c / 7.0)
            l3_frame.append({
                "d": f"M {po[0]:.3f} {po[1]:.3f} L {pi[0]:.3f} {pi[1]:.3f}",
                "start_pt": [round(po[0], 3), round(po[1], 3)], "end_pt": [round(pi[0], 3), round(pi[1], 3)],
                "stroke_role": "frame_line", "ductus_provenance": "primary_manuscript_explicit",
                "note": f"49-cell divider side={k} col={c}", "recitation_ref": "fol. 20v",
            })

    cells_49 = layers.get("outer_heptagon_49_cells") or []
    archangel_col_names = ["Zaphkiel", "Zadkiel", "Cumael", "Raphael", "Haniel", "Michael", "Gabriel+"]
    l3_col_units: list[dict[str, Any]] = [
        {
            "unit_id": "unit_outer_heptagon_frame", "label": "Outer Heptagon 49-Cell Grid Frame",
            "script": "geometry", "writing_direction": "clockwise", "unit_tangent_vec": [1.0, 0.0],
            "strokes": l3_frame,
        }
    ]
    for col_c in range(7):
        col_strokes: list[dict[str, Any]] = []
        col_name = archangel_col_names[col_c]
        for side_k in range(7):
            if side_k < len(cells_49) and col_c < len(cells_49[side_k]):
                ch = cells_49[side_k][col_c]
                o0, o1 = hept_out_pts[side_k], hept_out_pts[(side_k + 1) % 7]
                i0, i1 = hept_in_pts[side_k], hept_in_pts[(side_k + 1) % 7]
                side_ang = math.degrees(math.atan2(o1[1] - o0[1], o1[0] - o0[0]))
                cell_rot = normalize_text_angle(side_ang, False)
                p_o0, p_o1 = _lerp_pt(o0, o1, col_c / 7.0), _lerp_pt(o0, o1, (col_c + 1) / 7.0)
                p_i0, p_i1 = _lerp_pt(i0, i1, col_c / 7.0), _lerp_pt(i0, i1, (col_c + 1) / 7.0)
                mx = (p_o0[0] + p_o1[0] + p_i0[0] + p_i1[0]) / 4.0
                my = (p_o0[1] + p_o1[1] + p_i0[1] + p_i1[1]) / 4.0
                if ch == "+":
                    col_strokes.extend(_single_line_cross_strokes(mx, my, 8.5, cell_rot, "ornament_cross", "49th cell Gabriel+ Maltese cross", col_name))
                else:
                    col_strokes.extend(_text_strokes(ch, mx, my, 18.0, cell_rot, f"Archangel column {col_name} ({side_k},{col_c}): {ch}"))
        l3_col_units.append({
            "unit_id": f"unit_49_col_{col_c+1}_{col_name.lower().replace('+', '')}",
            "label": f"49-Cell Archangel Column {col_c+1}: {col_name}",
            "script": "latin_hershey",
            "writing_direction": "clockwise",
            "unit_tangent_vec": [1.0, 0.0],
            "strokes": col_strokes,
        })

    obverse_phases.append({
        "phase_id": "obverse_3_outer_heptagon_49_cells",
        "phase_order": 0,
        "label": "Obverse Layer 3 — Outer Heptagon 49-Cell Archangel Columns (Zaphkiel..Gabriel+)",
        "ductus_provenance": "primary_manuscript_explicit",
        "recitation_refs": ["BL Sloane MS 3188 fol. 20v: Zaphkiel..Gabriel+"],
        "units": l3_col_units,
    })

    # Layer 4: 7 Outer Triangular Secret Name Zones
    secret_inscribed = layers.get("secret_names_inscribed") or []
    l4_strokes: list[dict[str, Any]] = []
    for k, s_item in enumerate(secret_inscribed[:7]):
        mid_ang = -90.0 + (k + 0.5) * step_7
        sx, sy = polar(cx, cy, 340.0, mid_ang)
        s_rot = normalize_text_angle(mid_ang + 90.0, False)
        flat_txt = "".join(str(seg.get("text", "")) for seg in s_item.get("segments", [])) or s_item.get("canonical_name", "")
        l4_strokes.extend(_text_strokes(flat_txt, sx, sy, 15.0, s_rot, f"Secret Name #{k+1}: {s_item.get('canonical_name', flat_txt)}"))

    obverse_phases.append({
        "phase_id": "obverse_4_secret_names_triangles",
        "phase_order": 0,
        "label": "Obverse Layer 4 — Seven Secret Names of God in Outer Triangles",
        "ductus_provenance": "primary_manuscript_explicit",
        "recitation_refs": ["BL Sloane MS 3188 fol. 21r"],
        "units": [
            {
                "unit_id": "unit_secret_names_7", "label": "7 Secret Names of God",
                "script": "latin_hershey", "writing_direction": "clockwise", "unit_tangent_vec": [1.0, 0.0],
                "strokes": l4_strokes,
            }
        ],
    })

    # Layer 5: {7/2} Woven Heptagram Ribbons + Filiae Filiarum Lucis + Filiae Lucis (+2 step order!)
    woven = _compute_woven_heptagram_geometry(cx, cy, r_h1_in, w_rib)
    l5_ribbons: list[dict[str, Any]] = []
    for idx_r, (pa, pb) in enumerate(woven["clipped_lines"], start=1):
        l5_ribbons.append({
            "d": f"M {pa[0]:.3f} {pa[1]:.3f} L {pb[0]:.3f} {pb[1]:.3f}",
            "start_pt": [round(pa[0], 3), round(pa[1], 3)],
            "end_pt": [round(pb[0], 3), round(pb[1], 3)],
            "stroke_role": "ribbon_segment",
            "ductus_provenance": "primary_manuscript_explicit",
            "note": f"Woven {{7/2}} heptagram ribbon segment {idx_r}",
            "recitation_ref": "fol. 21v",
        })

    orders = layers.get("four_orders_28_angels") or {}
    filiae_filiarum = orders.get("filiae_filiarum_lucis") or []
    filiae_lucis = orders.get("filiae_lucis") or []
    filii_filiorum = orders.get("filii_filiorum_lucis") or []
    filii_lucis_map = orders.get("filii_lucis") or {}
    filii_lucis = filii_lucis_map.get(edition_variant) or filii_lucis_map.get("sloane_3188_text") or []

    l5_tips: list[dict[str, Any]] = []
    for k, angel in enumerate(filiae_filiarum[:7]):
        tip_ang = -90.0 + k * step_7
        tx, ty = polar(cx, cy, 294.0, tip_ang)
        a_rot = normalize_text_angle(tip_ang + 90.0, False)
        l5_tips.extend(_text_strokes(angel, tx, ty, 13.5, a_rot, f"Filiae Filiarum Lucis #{k+1}: {angel}"))
        if ornament_crosses:
            mx_c, my_c = polar(cx, cy, 326.0, tip_ang)
            l5_tips.extend(_single_line_cross_strokes(mx_c, my_c, 6.0, tip_ang + 90.0, "ornament_cross", f"Star tip #{k+1} Maltese cross", angel))

    ap_rib_mid = r_h1_in * math.cos(2.0 * math.pi / 7.0) - w_rib / 2.0
    l5_filiae_strokes: list[dict[str, Any]] = []
    l5_filiae_centers: list[list[float]] = []
    step2_indices = [(k * 2) % 7 for k in range(7)]
    for order_idx, j in enumerate(step2_indices, start=1):
        if j < len(filiae_lucis):
            angel = filiae_lucis[j]
            mid_ang = -90.0 + j * step_7
            rx, ry = polar(cx, cy, ap_rib_mid, mid_ang)
            r_rot = normalize_text_angle(mid_ang + 90.0, False)
            l5_filiae_centers.append([round(rx, 3), round(ry, 3)])
            l5_filiae_strokes.extend(_text_strokes(angel, rx, ry, 15.0, r_rot, f"Filiae Lucis {{7/2}} #{order_idx}: {angel}"))

    obverse_phases.append({
        "phase_id": "obverse_5_heptagram_7_2_and_filiae",
        "phase_order": 0,
        "label": "Obverse Layer 5 — Woven {7/2} Heptagram Ribbons, Filiae Filiarum Lucis & Filiae Lucis (+2 order)",
        "ductus_provenance": "primary_manuscript_explicit",
        "recitation_refs": ["BL Sloane MS 3188 fol. 21v: I->Ih->Ilr->Dmal->Heeoa->Beigia->Stimcul"],
        "units": [
            {
                "unit_id": "unit_heptagram_7_2_ribbons", "label": "Woven {7/2} Heptagram Double-Line Ribbons",
                "script": "geometry", "writing_direction": "heptagram_7_2", "unit_tangent_vec": [1.0, 0.0],
                "strokes": l5_ribbons,
            },
            {
                "unit_id": "unit_filiae_filiarum_lucis", "label": "Filiae Filiarum Lucis (7 Star Tips)",
                "script": "latin_hershey", "writing_direction": "clockwise", "unit_tangent_vec": [1.0, 0.0],
                "strokes": l5_tips,
            },
            {
                "unit_id": "unit_filiae_lucis_7_2_order",
                "label": "Filiae Lucis in {7/2} +2 Step Order (I->Ih->Ilr->Dmal->Heeoa->Beigia->Stimcul)",
                "script": "latin_hershey",
                "writing_direction": "heptagram_7_2",
                "unit_tangent_vec": [1.0, 0.0],
                "glyph_centers": l5_filiae_centers,
                "strokes": l5_filiae_strokes,
            },
        ],
    })

    # Layers 6 & 7: Inner Heptagon Bands
    ap0 = r_h1_in * math.cos(2.0 * math.pi / 7.0) - w_rib
    ap1 = ap0 - w_b1
    ap2 = ap1 - w_b2
    start_flat_top = -90.0 - step_7 / 2.0
    ih0_pts = polygon_vertices(cx, cy, ap0 / cos_pi7, 7, start_flat_top)
    ih1_pts = polygon_vertices(cx, cy, ap1 / cos_pi7, 7, start_flat_top)
    ih2_pts = polygon_vertices(cx, cy, ap2 / cos_pi7, 7, start_flat_top)

    def _hept_poly_stroke(pts: list[tuple[float, float]], note: str) -> dict[str, Any]:
        d_p = f"M {pts[0][0]:.3f} {pts[0][1]:.3f}" + "".join(f" L {px:.3f} {py:.3f}" for px, py in pts[1:]) + " Z"
        return {
            "d": d_p, "start_pt": [round(pts[0][0], 3), round(pts[0][1], 3)],
            "end_pt": [round(pts[0][0], 3), round(pts[0][1], 3)],
            "stroke_role": "frame_line", "ductus_provenance": "primary_manuscript_explicit",
            "note": note, "recitation_ref": "fol. 22r",
        }

    def _band_angels_strokes(names: list[str], r_mid: float, fs: float, label_prefix: str) -> list[dict[str, Any]]:
        st: list[dict[str, Any]] = []
        for j, angel in enumerate(names[:7]):
            mid_ang = -90.0 + j * step_7
            bx, by = polar(cx, cy, r_mid, mid_ang)
            b_rot = normalize_text_angle(mid_ang + 90.0, False)
            st.extend(_text_strokes(angel, bx, by, fs, b_rot, f"{label_prefix} #{j+1}: {angel}"))
            if ornament_crosses:
                tan_rad = math.radians(mid_ang + 90.0)
                ux, uy = math.cos(tan_rad), math.sin(tan_rad)
                off = max(14.0, len(angel) * fs * 0.30 + 10.0)
                for sign in (-1.0, 1.0):
                    st.extend(_single_line_cross_strokes(bx + sign * off * ux, by + sign * off * uy, 4.0, b_rot, "ornament_cross", f"{label_prefix} #{j+1} dot cross", angel))
        return st

    obverse_phases.append({
        "phase_id": "obverse_6_inner_heptagon_outer_band",
        "phase_order": 0,
        "label": "Obverse Layer 6 — Inner Heptagon Outer Band (Filii Filiarum Lucis)",
        "ductus_provenance": "primary_manuscript_explicit",
        "recitation_refs": ["BL Sloane MS 3188 fol. 22r"],
        "units": [
            {
                "unit_id": "unit_inner_hept_outer_frame", "label": "Inner Heptagon Outer & Mid Boundaries",
                "script": "geometry", "writing_direction": "clockwise", "unit_tangent_vec": [1.0, 0.0],
                "strokes": [_hept_poly_stroke(ih0_pts, "Inner heptagon outer"), _hept_poly_stroke(ih1_pts, "Inner heptagon middle")],
            },
            {
                "unit_id": "unit_filii_filiorum_lucis", "label": "Filii Filiarum Lucis (7 Angels)",
                "script": "latin_hershey", "writing_direction": "clockwise", "unit_tangent_vec": [1.0, 0.0],
                "strokes": _band_angels_strokes(filii_filiorum, (ap0 + ap1) / 2.0, 14.0, "Filii Filiarum Lucis"),
            },
        ],
    })

    obverse_phases.append({
        "phase_id": "obverse_7_inner_heptagon_middle_band",
        "phase_order": 0,
        "label": f"Obverse Layer 7 — Inner Heptagon Middle Band (Filii Lucis, {edition_variant})",
        "ductus_provenance": "primary_manuscript_explicit",
        "recitation_refs": ["BL Sloane MS 3188 fol. 22r"],
        "units": [
            {
                "unit_id": "unit_inner_hept_inner_frame", "label": "Innermost Heptagon Boundary",
                "script": "geometry", "writing_direction": "clockwise", "unit_tangent_vec": [1.0, 0.0],
                "strokes": [_hept_poly_stroke(ih2_pts, "Innermost heptagon boundary")],
            },
            {
                "unit_id": "unit_filii_lucis", "label": f"Filii Lucis ({edition_variant})",
                "script": "latin_hershey", "writing_direction": "clockwise", "unit_tangent_vec": [1.0, 0.0],
                "strokes": _band_angels_strokes(filii_lucis, (ap1 + ap2) / 2.0, 13.5, "Filii Lucis"),
            },
        ],
    })

    # Layer 8: Innermost Heptagon Zabathiel
    zab_tokens = layers.get("innermost_heptagon_zabathiel") or ["Z", "A", "B", "A", "T", "H", "I_21_8"]
    zab_slots = [(-112.0, 136.0), (-50.0, 136.0), (18.0, 142.0), (74.0, 138.0), (106.0, 138.0), (162.0, 142.0), (-142.0, 134.0)]
    l8_strokes: list[dict[str, Any]] = []
    for tok, (z_ang, z_rad) in zip(zab_tokens[:7], zab_slots):
        zx, zy = polar(cx, cy, z_rad, z_ang)
        disp = "I 21/8" if tok == "I_21_8" else tok
        l8_strokes.extend(_text_strokes(disp, zx, zy, 14.0 if tok == "I_21_8" else 17.0, 0.0, f"Zabathiel: {tok}"))

    obverse_phases.append({
        "phase_id": "obverse_8_innermost_zabathiel",
        "phase_order": 0,
        "label": "Obverse Layer 8 — Innermost Heptagon (Zabathiel / Saturn)",
        "ductus_provenance": "primary_manuscript_explicit",
        "recitation_refs": ["BL Sloane MS 3188 fol. 22b & fol. 30a: Zabathiel"],
        "units": [
            {
                "unit_id": "unit_zabathiel_7", "label": "Zabathiel 7 Cavity Tokens",
                "script": "latin_hershey", "writing_direction": "clockwise", "unit_tangent_vec": [1.0, 0.0],
                "strokes": l8_strokes,
            }
        ],
    })

    # Layer 9: Central Pentagram {5/2}, 5 Split Archangels, Central Pentagon & Levanael Cross
    pent_pts = polygon_vertices(cx, cy, r_pentagram, 5, -90.0)
    pent_ord = [pent_pts[0], pent_pts[2], pent_pts[4], pent_pts[1], pent_pts[3]]
    d_pent = f"M {pent_ord[0][0]:.3f} {pent_ord[0][1]:.3f}" + "".join(f" L {px:.3f} {py:.3f}" for px, py in pent_ord[1:]) + " Z"
    inner_pent_pts = [
        line_intersection(pent_pts[k], pent_pts[(k + 2) % 5], pent_pts[(k + 1) % 5], pent_pts[(k + 3) % 5])
        for k in range(5)
    ]
    d_ipent = f"M {inner_pent_pts[0][0]:.3f} {inner_pent_pts[0][1]:.3f}" + "".join(f" L {px:.3f} {py:.3f}" for px, py in inner_pent_pts[1:]) + " Z"
    l9_geom = [
        {
            "d": d_pent, "start_pt": [round(pent_ord[0][0], 3), round(pent_ord[0][1], 3)],
            "end_pt": [round(pent_ord[0][0], 3), round(pent_ord[0][1], 3)],
            "stroke_role": "geometry_stroke", "ductus_provenance": "primary_manuscript_explicit",
            "note": "Central {5/2} pentagram unicursal outline", "recitation_ref": "fol. 22b",
        },
        {
            "d": d_ipent, "start_pt": [round(inner_pent_pts[0][0], 3), round(inner_pent_pts[0][1], 3)],
            "end_pt": [round(inner_pent_pts[0][0], 3), round(inner_pent_pts[0][1], 3)],
            "stroke_role": "frame_line", "ductus_provenance": "primary_manuscript_explicit",
            "note": "Central inner pentagon", "recitation_ref": "fol. 22b",
        },
    ]
    split_arch = layers.get("pentagram_split_archangels") or [
        ["Z", "EDEKIEIL"], ["M", "ADIMIEL"], ["S", "EMELIEL"], ["N", "OGAHEL"], ["C", "ORABIEL"]
    ]
    l9_arch: list[dict[str, Any]] = []
    for k, (tip_init, bay_rest) in enumerate(split_arch[:5]):
        p_tip, p_l, p_r = pent_pts[k], inner_pent_pts[(k - 1) % 5], inner_pent_pts[k]
        tcx, tcy = (p_tip[0] + p_l[0] + p_r[0]) / 3.0, (p_tip[1] + p_l[1] + p_r[1]) / 3.0
        l9_arch.extend(_text_strokes(tip_init, tcx, tcy, 16.5, 0.0, f"Pentagram Tip #{k+1}: {tip_init}"))
        bay_ang = -54.0 + k * 72.0
        bx, by = polar(cx, cy, r_pentagram * 0.54, bay_ang)
        b_rot = normalize_text_angle(bay_ang + 90.0, False)
        l9_arch.extend(_text_strokes(bay_rest, bx, by, 10.5, b_rot, f"Pentagram Bay #{k+1}: {tip_init}{bay_rest}"))

    cross_arm = 38.0
    l9_lev: list[dict[str, Any]] = [
        {
            "d": f"M {cx:.3f} {cy - cross_arm:.3f} L {cx:.3f} {cy + cross_arm:.3f}",
            "start_pt": [round(cx, 3), round(cy - cross_arm, 3)], "end_pt": [round(cx, 3), round(cy + cross_arm, 3)],
            "stroke_role": "geometry_stroke", "ductus_provenance": "primary_manuscript_explicit",
            "note": "Central Levanael cross vertical arm", "recitation_ref": "Levanael",
        },
        {
            "d": f"M {cx - cross_arm:.3f} {cy:.3f} L {cx + cross_arm:.3f} {cy:.3f}",
            "start_pt": [round(cx - cross_arm, 3), round(cy, 3)], "end_pt": [round(cx + cross_arm, 3), round(cy, 3)],
            "stroke_role": "geometry_stroke", "ductus_provenance": "primary_manuscript_explicit",
            "note": "Central Levanael cross horizontal arm", "recitation_ref": "Levanael",
        },
    ]
    lev = layers.get("central_cross_levanael") or {"top": "VA", "left": "LE", "right": "NA", "bottom": "el"}
    for pos_key, (ox, oy) in (("top", (0.0, -23.0)), ("left", (-24.0, 0.0)), ("right", (24.0, 0.0)), ("bottom", (0.0, 23.0))):
        l9_lev.extend(_text_strokes(lev.get(pos_key, ""), cx + ox, cy + oy, 11.0, 0.0, f"Levanael ({pos_key})"))

    obverse_phases.append({
        "phase_id": "obverse_9_pentagram_and_levanael_cross",
        "phase_order": 0,
        "label": "Obverse Layer 9 — Central {5/2} Pentagram, 5 Archangels & Levanael Cross",
        "ductus_provenance": "primary_manuscript_explicit",
        "recitation_refs": ["BL Sloane MS 3188 fol. 22b: Levanael"],
        "units": [
            {
                "unit_id": "unit_pentagram_frame", "label": "Central {5/2} Pentagram & Inner Pentagon",
                "script": "geometry", "writing_direction": "clockwise", "unit_tangent_vec": [1.0, 0.0],
                "strokes": l9_geom,
            },
            {
                "unit_id": "unit_pentagram_5_archangels", "label": "5 Split Planetary Archangels",
                "script": "latin_hershey", "writing_direction": "clockwise", "unit_tangent_vec": [1.0, 0.0],
                "strokes": l9_arch,
            },
            {
                "unit_id": "unit_central_levanael_cross", "label": "Central Orthogonal Cross & Levanael",
                "script": "latin_hershey", "writing_direction": "ltr", "unit_tangent_vec": [1.0, 0.0],
                "strokes": l9_lev,
            },
        ],
    })

    if order_mode == "manuscript_dictation_order":
        ordered_phases = ([_build_reverse_agla_phase()] if include_reverse_agla else []) + obverse_phases
    else:
        ordered_phases = obverse_phases + ([_build_reverse_agla_phase()] if include_reverse_agla else [])

    seq_id = 0
    for p_idx, ph in enumerate(ordered_phases, start=1):
        ph["phase_order"] = p_idx
        for u in ph["units"]:
            for st in u["strokes"]:
                seq_id += 1
                st["seq_id"] = seq_id

    program: dict[str, Any] = {
        "ir_version": "1.0",
        "tradition_id": "dee_enochian_1580s",
        "entity_id": data["entity_id"],
        "order_mode": order_mode,
        "canvas": {
            "width": float(SEAL_CANVAS),
            "height": float(SEAL_CANVAS),
            "units": "px",
            "physical_width_mm": 228.6,
        },
        "semantic_plan": {
            "intent_or_tokens": ["Sigillum Dei Aemeth", edition_variant, order_mode, "AGLA"],
            "canonical_tables": ["enochian_sigillum_dei", "witnesses"],
            "foreign_keys": [data["entity_id"], data["witness_id"]],
            "historical_notes": [
                f"Witness: {data['witness_id']} ({data['locator']}).",
                f"Order mode: {order_mode}; edition_variant={edition_variant}; ornament_crosses={ornament_crosses}; include_reverse_agla={include_reverse_agla}.",
                "Manuscript chronology: Reverse AGLA received 1582-03-10 (fol. 10a); obverse layers dictated 1582-03-19..21 (fol. 19r-22b).",
            ],
            "recitation_refs": [
                "1582-03-10 BL Sloane MS 3188 fol. 10a (Reverse AGLA)",
                "1582-03-19..21 BL Sloane MS 3188 fol. 19r-22b (Obverse 9 Layers)",
            ],
        },
        "phases": ordered_phases,
    }
    validate_stroke_program(program)
    return program


def run_self_test(require_outline: bool = False) -> None:
    _scripts_dir = str(ROOT / "scripts")
    if _scripts_dir not in sys.path:
        sys.path.insert(0, _scripts_dir)
    from init_enochian_seeds import build_smoke_sigillum_dei

    mock = build_smoke_sigillum_dei()
    mock["witness_meta"] = {"work_title": "Mysteriorum Libri Quinque", "archive": "British Library", "identifier": "Sloane MS 3188", "license": "PD"}
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        # 1. Obverse default (sloane_3188_text, ornament_crosses=True)
        svg, report = render_sigillum_svg(mock, trace_god_names=True, upright_bottom=False, outline_text=False, ornament_crosses=True, edition_variant="sloane_3188_text")
        ap2 = report["geometry_radii_px"]["ap_inner_hept_inner"]
        r_pent = report["geometry_radii_px"]["r_pentagram_5_2"]
        assert abs(ap2 - 169.26) < 0.05 and ap2 > r_pent, f"ap2={ap2} must be > r_pent={r_pent}"
        # Verify all 5 pentagram vertices strictly inside innermost flat-top heptagon
        cx = cy = SEAL_CANVAS / 2.0
        for px, py in polygon_vertices(cx, cy, r_pent, 5, -90.0):
            for j in range(7):
                ang = math.radians(-90.0 + j * (360.0 / 7.0))
                proj = (px - cx) * math.cos(ang) + (py - cy) * math.sin(ang)
                assert proj < ap2, f"Pentagram vertex outside innermost heptagon: proj={proj} >= ap2={ap2}"
        assert len(report["verified_automaton_traces"]) == 7 and 'marker-end="url(#jumpArrow0)"' in svg
        assert "2. TABULA COLLECTA (7x7)" in svg and "3. SEVEN PLANETARY ARCHANGELS" in svg
        assert report["four_orders_28_angels_count"] == 28
        assert 'data-role="maltese_cross"' in svg and 'data-role="dot_cross"' in svg

        # 2. Obverse no-ornament-crosses & fol30r & header
        svg_no_orn, _ = render_sigillum_svg(mock, ornament_crosses=False, edition_variant="sloane_3188_fol30r", with_manuscript_header=True, outline_text=False)
        assert 'data-role="dot_cross"' not in svg_no_orn and "SIGILLVM DEI; ÆMÆTH:" in svg_no_orn and "אֱמֶת" in svg_no_orn

        # 3. Reverse AGLA
        svg_rev, rep_rev = render_sigillum_reverse_svg(mock, outline_text=False)
        assert 'data-role="reverse_agla_letter"' in svg_rev and 'data-role="reverse_cross_crosslet"' in svg_rev
        assert rep_rev["side"] == "reverse"
        (td_path / "reverse_test.svg").write_text(svg_rev, encoding="utf-8", newline="\n")

        # 4. Outlined check
        has_hb = importlib.util.find_spec("uharfbuzz") is not None and importlib.util.find_spec("fontTools") is not None
        if has_hb:
            svg_out, rep_out = render_sigillum_svg(mock, trace_god_names=False, upright_bottom=False, outline_text=True, with_manuscript_header=True)
            assert rep_out["text_mode"] == "outlined" and rep_out["text_element_count"] == 0 and "<text" not in svg_out
            svg_rev_out, rep_rev_out = render_sigillum_reverse_svg(mock, outline_text=True)
            assert rep_rev_out["text_mode"] == "outlined" and rep_rev_out["text_element_count"] == 0 and "<text" not in svg_rev_out
            print(f"[PASS] 真神之印 9 层正面 + 背面 AGLA + 轮廓化隔离自检通过 (最内七边形边心距={ap2:.2f}px > 五芒星={r_pent}px, 28 天使全上印)")
        elif require_outline:
            raise RuntimeError("启用了 --require-outline，但当前环境缺少可选依赖 uharfbuzz / fontTools（请安装 .[fabrication]）")
        else:
            print(f"[PASS] 真神之印 9 层正面 + 背面 AGLA 隔离自检通过 (边心距={ap2:.2f}px > 五芒星={r_pent}px；跳过可选轮廓化自检：未安装 uharfbuzz)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Deterministic Sigillum Dei Aemeth Renderer (Obverse 9-Layer + Reverse AGLA)")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--theme", choices=list(THEMES.keys()), default="wax_parchment")
    parser.add_argument("--trace-god-names", action="store_true")
    parser.add_argument("--seal-only", action="store_true")
    parser.add_argument("--upright-bottom", action="store_true", help="将下半环文字翻转朝上（默认 False，严格按 Sloane MS 3188 原图全环径向朝心排列）")
    parser.add_argument("--no-upright-bottom", action="store_true", help="向后兼容参数（现已为默认行为）")
    parser.add_argument("--ornament-crosses", action=argparse.BooleanOptionalAction, default=True, help="是否绘制马耳他十字与点状四瓣小十字装饰（默认 True）")
    parser.add_argument("--edition-variant", choices=list(VALID_EDITION_VARIANTS), default="sloane_3188_text", help="一手见证异文版本")
    parser.add_argument("--with-manuscript-header", action="store_true", help="在印面顶部绘制 Sloane MS 3188 fol. 30r 原典标题栏")
    parser.add_argument("--render-reverse-agla", action="store_true", help="渲染背面 AGLA 五重十字（输出至 enochian_sigillum_dei_aemeth_reverse.svg）")
    parser.add_argument("--emit-stroke-ir", action="store_true", help="导出保序单线仪轨笔画序 IR (*.strokes.json)")
    parser.add_argument(
        "--order-mode",
        choices=["physical_fabrication_order", "manuscript_dictation_order"],
        default="physical_fabrication_order",
        help="笔画序模式：physical_fabrication_order 或 manuscript_dictation_order",
    )
    parser.add_argument("--outline-text", action="store_true")
    parser.add_argument("--require-outline", action="store_true", help="在 --self-test 模式下强制要求执行轮廓化自检（缺少 uharfbuzz 时报错）")
    args = parser.parse_args()
    if args.self_test:
        run_self_test(require_outline=args.require_outline)
        return
    if args.render_reverse_agla and (args.trace_god_names or args.with_manuscript_header):
        raise ValueError("--render-reverse-agla 与 --trace-god-names / --with-manuscript-header 互斥")
    data = load_sigillum_from_sqlite(args.sqlite)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.render_reverse_agla:
        svg_text, report = render_sigillum_reverse_svg(
            data,
            theme_name=args.theme,
            outline_text=args.outline_text,
        )
        svg_path = args.out_dir / "enochian_sigillum_dei_aemeth_reverse.svg"
        aud_path = args.out_dir / "enochian_sigillum_dei_aemeth_reverse.audit.json"
    else:
        upright = bool(args.upright_bottom) and not bool(args.no_upright_bottom)
        svg_text, report = render_sigillum_svg(
            data,
            theme_name=args.theme,
            with_panel=not args.seal_only,
            trace_god_names=args.trace_god_names,
            upright_bottom=upright,
            outline_text=args.outline_text,
            ornament_crosses=args.ornament_crosses,
            edition_variant=args.edition_variant,
            with_manuscript_header=args.with_manuscript_header,
        )
        svg_path = args.out_dir / "enochian_sigillum_dei_aemeth.svg"
        aud_path = args.out_dir / "enochian_sigillum_dei_aemeth.audit.json"
    svg_path.write_text(svg_text, encoding="utf-8", newline="\n")
    if args.emit_stroke_ir:
        prog = compile_sigillum_stroke_program(
            args.sqlite,
            order_mode=args.order_mode,
            edition_variant=args.edition_variant,
            ornament_crosses=args.ornament_crosses,
            include_reverse_agla=True,
        )
        ir_path = args.out_dir / f"enochian_sigillum_dei_aemeth_{args.order_mode}.strokes.json"
        ir_path.write_text(json.dumps(prog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        report["strokes_ir_path"] = str(ir_path)
    aud_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"[OK] Sigillum Dei Aemeth ({report['side']}, {report['text_mode']}) -> {svg_path} ({len(svg_text):,} B) + {aud_path.name}")


if __name__ == "__main__":
    main()
