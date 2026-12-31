"""逐笔书写动画 SVG 渲染器（v4.0.3 / 1.0.3）：纯 Python 标准库、零外链、按真实几何弧长恒速时间轴生成可播放单线笔顺 SVG。"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from mcp_server.engines.ritual_stroke_ir import iter_all_strokes, parse_affine_safe_path, validate_stroke_program

THEMES: dict[str, dict[str, str]] = {
    "parchment": {
        "bg": "#F7F1E1",
        "frame": "#C8B894",
        "ink_primary": "#1E1B18",
        "ink_accent": "#9B2226",
        "ink_indigo": "#1D3557",
        "ink_ochre": "#A66A1F",
        "ink_teal": "#2A6F68",
        "badge_bg": "#FFFDF7",
        "badge_fg": "#7F1D1D",
        "ghost": "#D9CEB8",
        "text": "#3B3126",
    },
    "monochrome": {
        "bg": "#FFFFFF",
        "frame": "#CCCCCC",
        "ink_primary": "#111111",
        "ink_accent": "#222222",
        "ink_indigo": "#111111",
        "ink_ochre": "#333333",
        "ink_teal": "#222222",
        "badge_bg": "#FFFFFF",
        "badge_fg": "#111111",
        "ghost": "#E0E0E0",
        "text": "#222222",
    },
}

ROLE_COLOR_KEY: dict[str, str] = {
    "main_stave": "ink_primary",
    "compass_circle": "ink_primary",
    "geometry_stroke": "ink_primary",
    "heptarchia_stroke": "ink_primary",
    "ribbon_segment": "ink_primary",
    "twig": "ink_accent",
    "hebrew_consonant": "ink_indigo",
    "hebrew_stroke": "ink_indigo",
    "enochian_stroke": "ink_indigo",
    "mystic_stroke": "ink_indigo",
    "star_character_stroke": "ink_indigo",
    "sigil_segment": "ink_accent",
    "sigil_start_circle": "ink_accent",
    "sigil_end_bar": "ink_accent",
    "ringlet": "ink_ochre",
    "ornament_cross": "ink_ochre",
    "agla_crosslet": "ink_accent",
    "latin_label": "ink_teal",
    "annotation": "ink_teal",
    "stung_dot": "ink_accent",
    "dice_pip": "ink_accent",
    "dice_frame": "ink_primary",
    "greek_stroke": "ink_indigo",
    "charakter_stroke": "ink_primary",
    "charakter_ringlet": "ink_ochre",
    "ouroboros_stroke": "ink_teal",
}

_EXT_URL_RE = re.compile(r"https?://(?!www\.w3\.org/2000/svg\b)[^\s\"'<>]+", re.IGNORECASE)


def _validate_finite_float(val: Any, name: str, *, allow_zero: bool = False) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{name} 必须为有限数值（禁止 bool）: {val!r}")
    f = float(val)
    if not math.isfinite(f):
        raise ValueError(f"{name} 必须为有限数值: {val!r}")
    if allow_zero:
        if f < 0.0:
            raise ValueError(f"{name} 必须 >= 0: {val!r}")
    else:
        if f <= 0.0:
            raise ValueError(f"{name} 必须 > 0: {val!r}")
    return f


def _approx_path_length_and_end_tangent(d: str) -> tuple[float, tuple[float, float], tuple[float, float]]:
    """Parse affine-safe M/L/Q/C/Z path and compute approximate arc length, end point, and unit end tangent."""
    segs = parse_affine_safe_path(d)
    total_len = 0.0
    cur = (0.0, 0.0)
    start_sub = (0.0, 0.0)
    prev_pt = (0.0, 0.0)
    last_pt = (0.0, 0.0)

    def _step(p0: tuple[float, float], p1: tuple[float, float]) -> None:
        nonlocal total_len, prev_pt, last_pt
        dist = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        if dist > 1e-9:
            total_len += dist
            prev_pt = p0
            last_pt = p1

    for cmd, nums in segs:
        if cmd == "M":
            cur = (nums[0], nums[1])
            start_sub = cur
            prev_pt = cur
            last_pt = cur
        elif cmd == "L":
            nxt = (nums[0], nums[1])
            _step(cur, nxt)
            cur = nxt
        elif cmd == "Q":
            x0, y0 = cur
            x1, y1, x2, y2 = nums
            p_prev = cur
            steps = 12
            for i in range(1, steps + 1):
                t = i / steps
                mt = 1.0 - t
                px = mt * mt * x0 + 2.0 * mt * t * x1 + t * t * x2
                py = mt * mt * y0 + 2.0 * mt * t * y1 + t * t * y2
                _step(p_prev, (px, py))
                p_prev = (px, py)
            cur = (x2, y2)
        elif cmd == "C":
            x0, y0 = cur
            x1, y1, x2, y2, x3, y3 = nums
            p_prev = cur
            steps = 16
            for i in range(1, steps + 1):
                t = i / steps
                mt = 1.0 - t
                px = (mt ** 3) * x0 + 3.0 * (mt ** 2) * t * x1 + 3.0 * mt * (t ** 2) * x2 + (t ** 3) * x3
                py = (mt ** 3) * y0 + 3.0 * (mt ** 2) * t * y1 + 3.0 * mt * (t ** 2) * y2 + (t ** 3) * y3
                _step(p_prev, (px, py))
                p_prev = (px, py)
            cur = (x3, y3)
        elif cmd == "Z":
            _step(cur, start_sub)
            cur = start_sub

    dx = last_pt[0] - prev_pt[0]
    dy = last_pt[1] - prev_pt[1]
    mag = math.hypot(dx, dy)
    tangent = (dx / mag, dy / mag) if mag > 1e-9 else (1.0, 0.0)
    return max(total_len, 1.0), last_pt, tangent


def render_ductus_animation_svg(
    stroke_program: dict[str, Any],
    out_path: Path | None = None,
    animated: bool = True,
    show_stroke_numbers: bool = True,
    show_direction_arrows: bool = True,
    speed_px_per_sec: float = 260.0,
    stroke_gap_sec: float = 0.06,
    theme: str = "parchment",
) -> tuple[str, dict[str, Any]]:
    """Render a Ritual Stroke Program IR into a standalone zero-CDN animated or static ductus SVG."""
    if not isinstance(animated, bool) or not isinstance(show_stroke_numbers, bool) or not isinstance(show_direction_arrows, bool):
        raise ValueError("animated / show_stroke_numbers / show_direction_arrows 必须为布尔值")
    speed = _validate_finite_float(speed_px_per_sec, "speed_px_per_sec", allow_zero=False)
    gap = _validate_finite_float(stroke_gap_sec, "stroke_gap_sec", allow_zero=True)
    if theme not in THEMES:
        raise ValueError(f"Unsupported theme: {theme!r} (expected one of {sorted(THEMES)})")

    val_summary = validate_stroke_program(stroke_program)
    pal = THEMES[theme]
    w = float(stroke_program["canvas"]["width"])
    h = float(stroke_program["canvas"]["height"])
    items = iter_all_strokes(stroke_program)
    total_strokes = len(items)

    # Auto-thin badges when stroke count is huge (e.g. Sigillum Dei 949 strokes) to preserve legibility
    thin_badges = total_strokes > 120
    seen_units_for_badge: set[str] = set()

    timeline_entries: list[dict[str, Any]] = []
    cur_delay = 0.15
    for phase, unit, st in items:
        length_px, end_pt, end_tan = _approx_path_length_and_end_tangent(st["d"])
        dur = max(0.06, min(1.8, length_px / speed))
        timeline_entries.append({
            "phase": phase,
            "unit": unit,
            "stroke": st,
            "length_px": round(length_px, 2),
            "start_sec": round(cur_delay, 3),
            "dur_sec": round(dur, 3),
            "end_pt": end_pt,
            "end_tan": end_tan,
        })
        cur_delay += dur + gap

    total_duration_sec = round(cur_delay + 0.5, 3)
    base_sw = max(1.2, min(3.2, min(w, h) / 360.0))
    arrow_len = max(4.5, min(10.0, min(w, h) / 110.0))
    badge_r = max(6.5, min(11.0, min(w, h) / 95.0))
    badge_fs = round(badge_r * 1.05, 2)

    title_str = f"{stroke_program['entity_id']} ({stroke_program['tradition_id']} | {total_strokes} strokes)"
    css_anim = ""
    if animated:
        css_anim = (
            "@keyframes hermeticStrokeDraw{from{stroke-dashoffset:100;opacity:0.95;}to{stroke-dashoffset:0;opacity:1;}}"
            ".ductus-stroke{stroke-dasharray:100;stroke-dashoffset:100;animation-name:hermeticStrokeDraw;"
            "animation-timing-function:linear;animation-fill-mode:forwards;}"
        )
    else:
        css_anim = ".ductus-stroke{opacity:1;}"

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.2f} {h:.2f}" width="{w:.0f}" height="{h:.0f}" '
        f'data-entity-id="{escape(str(stroke_program["entity_id"]))}" '
        f'data-tradition-id="{escape(str(stroke_program["tradition_id"]))}" '
        f'data-order-mode="{escape(str(stroke_program["order_mode"]))}" '
        f'data-total-strokes="{total_strokes}" data-total-duration-sec="{total_duration_sec:.3f}">',
        f"  <title>{escape(title_str)}</title>",
        f"  <style>{css_anim}.ghost-stroke{{fill:none;stroke:{pal['ghost']};stroke-linecap:round;stroke-linejoin:round;stroke-dasharray:4 4;}}"
        f".badge-txt{{font-family:sans-serif;font-weight:700;text-anchor:middle;dominant-baseline:central;fill:{pal['badge_fg']};}}</style>",
        f'  <rect x="0" y="0" width="{w:.2f}" height="{h:.2f}" fill="{pal["bg"]}"/>',
        f'  <rect x="4" y="4" width="{w - 8:.2f}" height="{h - 8:.2f}" fill="none" stroke="{pal["frame"]}" stroke-width="1.5"/>',
        '  <g id="ghost-underlay">',
    ]
    for ent in timeline_entries:
        parts.append(f'    <path class="ghost-stroke" d="{escape(ent["stroke"]["d"])}" stroke-width="{max(0.8, base_sw * 0.55):.2f}"/>')
    parts.append("  </g>")

    parts.append('  <g id="ductus-strokes" fill="none" stroke-linecap="round" stroke-linejoin="round">')
    for ent in timeline_entries:
        st = ent["stroke"]
        ph = ent["phase"]
        un = ent["unit"]
        role = st["stroke_role"]
        color = pal[ROLE_COLOR_KEY.get(role, "ink_primary")]
        rec_ref = st.get("recitation_ref") or ""
        style_attr = (
            f' style="animation-duration:{ent["dur_sec"]:.3f}s;animation-delay:{ent["start_sec"]:.3f}s;"'
            if animated
            else ""
        )
        parts.append(
            f'    <path class="ductus-stroke" d="{escape(st["d"])}" pathLength="100" '
            f'stroke="{color}" stroke-width="{base_sw:.2f}"{style_attr} '
            f'data-stroke-seq="{st["seq_id"]}" data-phase-id="{escape(ph["phase_id"])}" '
            f'data-unit-id="{escape(un["unit_id"])}" data-stroke-role="{escape(role)}" '
            f'data-provenance="{escape(st["ductus_provenance"])}" '
            f'data-recitation-ref="{escape(str(rec_ref))}" '
            f'data-start-sec="{ent["start_sec"]:.3f}" data-dur-sec="{ent["dur_sec"]:.3f}"/>'
        )
    parts.append("  </g>")

    if show_direction_arrows:
        parts.append('  <g id="direction-arrows">')
        for ent in timeline_entries:
            st = ent["stroke"]
            if thin_badges and st["seq_id"] % max(1, total_strokes // 90) != 1:
                continue
            ex, ey = ent["end_pt"]
            tx, ty = ent["end_tan"]
            nx, ny = -ty, tx
            bx, by = ex - tx * arrow_len, ey - ty * arrow_len
            p1x, p1y = bx + nx * (arrow_len * 0.42), by + ny * (arrow_len * 0.42)
            p2x, p2y = bx - nx * (arrow_len * 0.42), by - ny * (arrow_len * 0.42)
            color = pal[ROLE_COLOR_KEY.get(st["stroke_role"], "ink_primary")]
            parts.append(
                f'    <polygon points="{ex:.2f},{ey:.2f} {p1x:.2f},{p1y:.2f} {p2x:.2f},{p2y:.2f}" '
                f'fill="{color}" opacity="0.82"/>'
            )
        parts.append("  </g>")

    badge_count = 0
    if show_stroke_numbers:
        parts.append('  <g id="stroke-badges">')
        for ent in timeline_entries:
            st = ent["stroke"]
            un_key = f"{ent['phase']['phase_id']}::{ent['unit']['unit_id']}"
            if thin_badges:
                if un_key in seen_units_for_badge:
                    continue
                seen_units_for_badge.add(un_key)
            sx, sy = float(st["start_pt"][0]), float(st["start_pt"][1])
            parts.append(
                f'    <circle cx="{sx:.2f}" cy="{sy:.2f}" r="{badge_r:.2f}" fill="{pal["badge_bg"]}" '
                f'stroke="{pal["badge_fg"]}" stroke-width="1.0" opacity="0.92"/>'
            )
            parts.append(
                f'    <text class="badge-txt" x="{sx:.2f}" y="{sy:.2f}" font-size="{badge_fs:.2f}">{st["seq_id"]}</text>'
            )
            badge_count += 1
        parts.append("  </g>")

    parts.append("</svg>\n")
    svg_text = "\n".join(parts)

    # Hard self-audit: valid XML, zero NaN/Infinity, zero external URLs
    ET.fromstring(svg_text)
    if re.search(r"\b(?:NaN|Infinity|-Infinity)\b", svg_text):
        raise ValueError("Rendered ductus animation SVG contains NaN/Infinity")
    ext_hits = _EXT_URL_RE.findall(svg_text)
    if ext_hits:
        raise ValueError(f"Rendered ductus animation SVG contains forbidden external URLs: {ext_hits[:3]}")

    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(svg_text, encoding="utf-8", newline="\n")

    audit = {
        "entity_id": stroke_program["entity_id"],
        "tradition_id": stroke_program["tradition_id"],
        "order_mode": stroke_program["order_mode"],
        "animated": animated,
        "stroke_count": total_strokes,
        "badge_count": badge_count,
        "badges_auto_thinned": thin_badges,
        "total_duration_sec": total_duration_sec,
        "speed_px_per_sec": speed,
        "stroke_gap_sec": gap,
        "theme": theme,
        "external_url_count": 0,
        "provenance_counts": val_summary["provenance_counts"],
        "svg_path": str(out_path) if out_path is not None else None,
    }
    return svg_text, audit


def run_self_test() -> None:
    # Parameter guard checks
    sample_ir = {
        "ir_version": "1.0",
        "tradition_id": "old_norse_runic",
        "entity_id": "self_test:ductus_anim",
        "order_mode": "physical_fabrication_order",
        "canvas": {"width": 400.0, "height": 400.0, "units": "px"},
        "semantic_plan": {
            "intent_or_tokens": ["sigr"],
            "canonical_tables": ["old_norse_lexicon"],
            "foreign_keys": ["sigr"],
            "historical_notes": ["render_ductus_animation self-test"],
            "recitation_refs": ["Hávamál 144 (ráða/rísta/fá/freista)"],
        },
        "phases": [
            {
                "phase_id": "phase_1_carve",
                "phase_order": 1,
                "label": "Rísta (Carve Staves)",
                "ductus_provenance": "attested_scribal_epigraphic",
                "recitation_refs": ["Hávamál 144"],
                "units": [
                    {
                        "unit_id": "u1",
                        "label": "Test Stave",
                        "script": "runic",
                        "writing_direction": "ltr",
                        "unit_tangent_vec": [1.0, 0.0],
                        "strokes": [
                            {
                                "seq_id": 1,
                                "d": "M 120.00 80.00 L 120.00 320.00",
                                "start_pt": [120.0, 80.0],
                                "end_pt": [120.0, 320.0],
                                "stroke_role": "main_stave",
                                "ductus_provenance": "attested_scribal_epigraphic",
                                "recitation_ref": "Hávamál 144: rísta",
                                "note": "main vertical stave",
                            },
                            {
                                "seq_id": 2,
                                "d": "M 120.00 140.00 Q 190.00 110.00 260.00 160.00",
                                "start_pt": [120.0, 140.0],
                                "end_pt": [260.0, 160.0],
                                "stroke_role": "twig",
                                "ductus_provenance": "attested_scribal_epigraphic",
                                "recitation_ref": "Hávamál 144: rísta",
                                "note": "branch twig",
                            },
                        ],
                    }
                ],
            }
        ],
    }

    for bad_spd in (True, False, 0.0, -50.0, float("nan"), float("inf")):
        try:
            render_ductus_animation_svg(sample_ir, speed_px_per_sec=bad_spd)  # type: ignore[arg-type]
            raise AssertionError(f"Expected ValueError for speed={bad_spd!r}")
        except ValueError:
            pass

    with tempfile.TemporaryDirectory() as td:
        out_svg = Path(td) / "test_anim.svg"
        svg_txt, aud = render_ductus_animation_svg(sample_ir, out_path=out_svg, animated=True)
        assert out_svg.is_file()
        assert "@keyframes hermeticStrokeDraw" in svg_txt
        assert 'pathLength="100"' in svg_txt
        assert 'data-stroke-seq="1"' in svg_txt and 'data-stroke-seq="2"' in svg_txt
        assert aud["stroke_count"] == 2 and aud["external_url_count"] == 0

        svg_static, aud_st = render_ductus_animation_svg(sample_ir, animated=False, show_stroke_numbers=False, show_direction_arrows=False)
        assert "@keyframes hermeticStrokeDraw" not in svg_static
        assert aud_st["badge_count"] == 0

    print("[PASS] render_ductus_animation.py self-test passed (XML + pathLength + keyframes + zero-CDN + guards).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Render Ritual Stroke Program IR to standalone animated/static ductus SVG (v4.0.3)")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--strokes-json", type=Path, default=None)
    parser.add_argument("--out-svg", type=Path, default=None)
    parser.add_argument("--no-animated", action="store_true")
    parser.add_argument("--no-stroke-numbers", action="store_true")
    parser.add_argument("--no-arrows", action="store_true")
    parser.add_argument("--speed", type=float, default=260.0)
    parser.add_argument("--theme", choices=sorted(THEMES.keys()), default="parchment")
    args = parser.parse_args()
    if args.self_test:
        run_self_test()
        return
    if not args.strokes_json or not args.out_svg:
        parser.error("请提供 --strokes-json 与 --out-svg，或使用 --self-test")
    prog = json.loads(args.strokes_json.read_text(encoding="utf-8"))
    _, aud = render_ductus_animation_svg(
        prog,
        out_path=args.out_svg,
        animated=not args.no_animated,
        show_stroke_numbers=not args.no_stroke_numbers,
        show_direction_arrows=not args.no_arrows,
        speed_px_per_sec=args.speed,
        theme=args.theme,
    )
    print(json.dumps(aud, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
