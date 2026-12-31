"""Unified Ritual Stroke Program IR (v1.0) validator, builder helpers, and preview SVG renderer.

Wave 4A/4B/4C (v4.0.3 / 1.0.3):
- Validates `*.strokes.json` against `schema/ritual_stroke_program.schema.json`
- Enforces strict global `seq_id == 1..N`, affine-safe path commands (`M/L/Q/C/Z`),
  finite coordinates, start_pt consistency, generalized tangent writing-direction checks,
  and anti-fabrication provenance honesty checks.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import tempfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent.parent
SCHEMA_PATH = ROOT / "schema" / "ritual_stroke_program.schema.json"

ALLOWED_PATH_COMMANDS = {"M", "L", "Q", "C", "Z"}
TOKEN_RE = re.compile(r"[A-Za-z]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
FORBIDDEN_OLD_NORSE_PHASE_TERMS = ("blóta", "blota", "sóa", "soa")
ALGORITHMIC_ONLY_MARKERS = ("hermetic_kamea_path", "start_circle", "terminal_bar")
ALGORITHMIC_ONLY_ROLES = {"start_circle", "terminal_bar"}
COAXIAL_ALGORITHMIC_MARKERS = ("coaxial_stave", "coaxial bindrune")

_VALIDATOR_CACHE: Draft202012Validator | None = None


def _get_validator() -> Draft202012Validator:
    global _VALIDATOR_CACHE
    if _VALIDATOR_CACHE is None:
        if SCHEMA_PATH.exists():
            raw = SCHEMA_PATH.read_text(encoding="utf-8")
        else:
            from importlib import resources as _il_res
            raw = _il_res.files("mcp_server").joinpath("schemas/ritual_stroke_program.schema.json").read_text(encoding="utf-8")
        schema = json.loads(raw)
        _VALIDATOR_CACHE = Draft202012Validator(schema, format_checker=FormatChecker())
    return _VALIDATOR_CACHE


def parse_affine_safe_path(d: str) -> list[tuple[str, tuple[float, ...]]]:
    """Parse an SVG path string, strictly allowing only uppercase M, L, Q, C, Z with finite floats."""
    tokens = TOKEN_RE.findall(d)
    if not tokens:
        raise ValueError(f"Empty SVG path string: {d!r}")
    cmds: list[tuple[str, tuple[float, ...]]] = []
    idx = 0
    arg_counts = {"M": 2, "L": 2, "Q": 4, "C": 6, "Z": 0}
    cur_cmd: str | None = None
    while idx < len(tokens):
        tok = tokens[idx]
        if tok.isalpha():
            if tok not in ALLOWED_PATH_COMMANDS:
                raise ValueError(
                    f"Disallowed SVG path command {tok!r} in {d!r} (only affine-safe uppercase M/L/Q/C/Z allowed)"
                )
            cur_cmd = tok
            idx += 1
            if cur_cmd == "Z":
                cmds.append(("Z", ()))
                continue
        if cur_cmd is None or cur_cmd == "Z":
            raise ValueError(f"Unexpected numeric token {tok!r} without active path command in {d!r}")
        need = arg_counts[cur_cmd]
        if idx + need > len(tokens):
            raise ValueError(f"Insufficient coordinates for command {cur_cmd!r} in {d!r}")
        nums: list[float] = []
        for k in range(need):
            val_tok = tokens[idx + k]
            if val_tok.isalpha():
                raise ValueError(f"Expected coordinate for {cur_cmd!r}, got command {val_tok!r} in {d!r}")
            v = float(val_tok)
            if not math.isfinite(v):
                raise ValueError(f"Non-finite coordinate {v!r} in {d!r}")
            nums.append(v)
        idx += need
        cmds.append((cur_cmd, tuple(nums)))
        if cur_cmd == "M":
            cur_cmd = "L"
    if not cmds or cmds[0][0] != "M":
        raise ValueError(f"Path must begin with M command: {d!r}")
    return cmds


def iter_all_strokes(program: dict[str, Any]) -> list[tuple[dict[str, Any], dict[str, Any], dict[str, Any]]]:
    """Return ordered list of (phase, unit, stroke) across the entire IR program."""
    out: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any]]] = []
    for phase in program.get("phases", []):
        for unit in phase.get("units", []):
            for stroke in unit.get("strokes", []):
                out.append((phase, unit, stroke))
    return out


def validate_stroke_program(program: dict[str, Any]) -> dict[str, Any]:
    """Validate a Ritual Stroke Program IR dict against schema and all Wave 4A invariants.

    Returns a compact validation summary dict on success; raises ValueError on any violation.
    """
    validator = _get_validator()
    errors = sorted(validator.iter_errors(program), key=lambda e: list(e.path))
    if errors:
        detail = "; ".join(f"{'/'.join(str(p) for p in e.path) or '<root>'}: {e.message}" for e in errors[:5])
        raise ValueError(f"Ritual Stroke Program schema validation failed: {detail}")

    tradition_id = program["tradition_id"]
    phases = program["phases"]

    # Check phase_order strictly increasing
    phase_orders = [p["phase_order"] for p in phases]
    if phase_orders != list(range(1, len(phases) + 1)):
        raise ValueError(f"phase_order must be consecutive 1..{len(phases)}, got {phase_orders}")

    # Anti-contamination check for Old Norse Hávamál 144 carving phases
    if tradition_id == "old_norse_runic":
        for phase in phases:
            combined = f"{phase['phase_id']} {phase['label']}".lower()
            for forbidden in FORBIDDEN_OLD_NORSE_PHASE_TERMS:
                if forbidden in combined:
                    raise ValueError(
                        f"Old Norse carving phases must strictly follow Hávamál 144 first 4 carving verbs "
                        f"(ráða/rísta/fá/freista); sacrificial verb {forbidden!r} is forbidden in phase {phase['phase_id']!r}"
                    )

    seq_ids: list[int] = []
    provenance_counts: dict[str, int] = {}
    unit_count = 0

    for phase in phases:
        p_label_low = f"{phase['phase_id']} {phase['label']}".lower()
        if any(m in p_label_low for m in COAXIAL_ALGORITHMIC_MARKERS):
            if phase["ductus_provenance"] != "traditional_algorithmic":
                raise ValueError(
                    f"Provenance honesty violation in phase {phase['phase_id']!r}: "
                    f"coaxial_stave must use 'traditional_algorithmic', got {phase['ductus_provenance']!r}"
                )
        for unit in phase["units"]:
            unit_count += 1
            tx, ty = float(unit["unit_tangent_vec"][0]), float(unit["unit_tangent_vec"][1])
            if not (math.isfinite(tx) and math.isfinite(ty)):
                raise ValueError(f"Non-finite unit_tangent_vec in unit {unit['unit_id']!r}")
            t_norm = math.hypot(tx, ty)
            if abs(t_norm - 1.0) > 1e-3:
                raise ValueError(
                    f"unit_tangent_vec in unit {unit['unit_id']!r} must be a unit vector (norm={t_norm:.6f})"
                )

            # Generalized tangential writing-direction check for glyph_centers
            g_centers = unit.get("glyph_centers")
            wdir = unit["writing_direction"]
            if g_centers and len(g_centers) >= 2:
                for i in range(len(g_centers) - 1):
                    p0, p1 = g_centers[i], g_centers[i + 1]
                    dx, dy = float(p1[0]) - float(p0[0]), float(p1[1]) - float(p0[1])
                    if not (math.isfinite(dx) and math.isfinite(dy)):
                        raise ValueError(f"Non-finite glyph_centers in unit {unit['unit_id']!r}")
                    dot = dx * tx + dy * ty
                    if wdir == "ltr" and dot <= 0.0:
                        raise ValueError(
                            f"LTR glyph_centers violation in unit {unit['unit_id']!r} at step {i}->{i+1}: "
                            f"(P1-P0)·tangent = {dot:.4f} <= 0"
                        )
                    if wdir == "rtl" and (dx * (-tx) + dy * (-ty)) <= 0.0:
                        raise ValueError(
                            f"RTL glyph_centers violation in unit {unit['unit_id']!r} at step {i}->{i+1}: "
                            f"(P1-P0)·(-tangent) = {dx * (-tx) + dy * (-ty):.4f} <= 0"
                        )
            if wdir in ("clockwise", "counterclockwise") and "arc_center" in unit and len(g_centers) >= 2:
                arc_cx, arc_cy = float(unit["arc_center"][0]), float(unit["arc_center"][1])
                if not (math.isfinite(arc_cx) and math.isfinite(arc_cy)):
                    raise ValueError(f"Non-finite arc_center in unit {unit['unit_id']!r}")
                for i in range(len(g_centers) - 1):
                    p0, p1 = g_centers[i], g_centers[i + 1]
                    v0x, v0y = float(p0[0]) - arc_cx, float(p0[1]) - arc_cy
                    v1x, v1y = float(p1[0]) - arc_cx, float(p1[1]) - arc_cy
                    if not all(math.isfinite(v) for v in (v0x, v0y, v1x, v1y)):
                        raise ValueError(f"Non-finite glyph_centers in unit {unit['unit_id']!r}")
                    z = v0x * v1y - v0y * v1x
                    if wdir == "clockwise" and z <= 0.0:
                        raise ValueError(
                            f"Clockwise arc glyph_centers violation in unit {unit['unit_id']!r} at step {i}->{i+1}: "
                            f"cross(P0-C, P1-C) = {z:.4f} <= 0"
                        )
                    if wdir == "counterclockwise" and z >= 0.0:
                        raise ValueError(
                            f"Counterclockwise arc glyph_centers violation in unit {unit['unit_id']!r} at step {i}->{i+1}: "
                            f"cross(P0-C, P1-C) = {z:.4f} >= 0"
                        )

            u_label_low = f"{unit['unit_id']} {unit['label']}".lower()
            for stroke in unit["strokes"]:
                seq_ids.append(stroke["seq_id"])
                sx, sy = float(stroke["start_pt"][0]), float(stroke["start_pt"][1])
                ex, ey = float(stroke["end_pt"][0]), float(stroke["end_pt"][1])
                if not all(math.isfinite(v) for v in (sx, sy, ex, ey)):
                    raise ValueError(f"Non-finite start_pt/end_pt in stroke seq_id={stroke['seq_id']}")

                cmds = parse_affine_safe_path(stroke["d"])
                m_x, m_y = cmds[0][1]
                start_err = math.hypot(m_x - sx, m_y - sy)
                if start_err > 0.01:
                    raise ValueError(
                        f"Stroke seq_id={stroke['seq_id']} path M({m_x},{m_y}) disagrees with "
                        f"start_pt({sx},{sy}) by {start_err:.4f} > 0.01"
                    )

                prov = stroke["ductus_provenance"]
                provenance_counts[prov] = provenance_counts.get(prov, 0) + 1

                # Honesty / anti-forgery check
                role = stroke["stroke_role"]
                s_text = f"{p_label_low} {u_label_low} {stroke['note']}".lower()
                if prov == "primary_manuscript_explicit":
                    if role in ALGORITHMIC_ONLY_ROLES or any(m in s_text for m in ALGORITHMIC_ONLY_MARKERS):
                        raise ValueError(
                            f"Provenance honesty violation at seq_id={stroke['seq_id']}: "
                            f"modern/algorithmic feature (role={role!r}) cannot be labeled 'primary_manuscript_explicit'"
                        )
                if any(m in s_text for m in COAXIAL_ALGORITHMIC_MARKERS):
                    if prov != "traditional_algorithmic":
                        raise ValueError(
                            f"Provenance honesty violation at seq_id={stroke['seq_id']}: "
                            f"coaxial_stave / coaxial bindrune must use 'traditional_algorithmic', got {prov!r}"
                        )

    expected_seqs = list(range(1, len(seq_ids) + 1))
    if seq_ids != expected_seqs:
        raise ValueError(
            f"Global seq_id sequence must be strictly 1..{len(seq_ids)} without gaps or duplicates; "
            f"got {seq_ids[:15]}{'...' if len(seq_ids) > 15 else ''}"
        )

    return {
        "valid": True,
        "ir_version": program["ir_version"],
        "tradition_id": tradition_id,
        "entity_id": program["entity_id"],
        "order_mode": program["order_mode"],
        "phase_count": len(phases),
        "unit_count": unit_count,
        "stroke_count": len(seq_ids),
        "provenance_counts": provenance_counts,
    }


def _arrow_polygon(end_pt: tuple[float, float], prev_pt: tuple[float, float], size: float = 5.5) -> str:
    dx = end_pt[0] - prev_pt[0]
    dy = end_pt[1] - prev_pt[1]
    dist = math.hypot(dx, dy)
    if dist < 1e-6:
        return ""
    ux, uy = dx / dist, dy / dist
    px, py = -uy, ux
    tip_x, tip_y = end_pt[0], end_pt[1]
    base_x, base_y = tip_x - ux * size, tip_y - uy * size
    left_x, left_y = base_x + px * (size * 0.45), base_y + py * (size * 0.45)
    right_x, right_y = base_x - px * (size * 0.45), base_y - py * (size * 0.45)
    return f"{tip_x:.2f},{tip_y:.2f} {left_x:.2f},{left_y:.2f} {right_x:.2f},{right_y:.2f}"


def render_stroke_program_preview_svg(
    program: dict[str, Any],
    out_path: Path,
    show_stroke_numbers: bool = True,
    show_direction_arrows: bool = True,
) -> Path:
    """Render an inspectable preview SVG of a validated Ritual Stroke Program IR."""
    validate_stroke_program(program)
    w = float(program["canvas"]["width"])
    h = float(program["canvas"]["height"])

    role_colors = {
        "main_stave": "#1A1714",
        "twig": "#3B2F2F",
        "hebrew_horizontal": "#1F4E8C",
        "hebrew_vertical": "#1F4E8C",
        "hebrew_diagonal": "#2A628F",
        "latin_stroke": "#4B443C",
        "ringlet": "#8C2D19",
        "start_circle": "#1E6B43",
        "sigil_segment": "#9E2A2B",
        "sigil_self_loop": "#7A1E5A",
        "terminal_bar": "#9E2A2B",
        "frame_line": "#7A7064",
        "compass_circle": "#7A7064",
        "mystic_stroke": "#6A1B4D",
        "enochian_stroke": "#1B4332",
        "ribbon_segment": "#8C2D19",
        "ornament_cross": "#9E2A2B",
        "agla_crosslet": "#5A189A",
        "geometry_stroke": "#2C2824",
        "star_character_stroke": "#0F4C5C",
        "heptarchia_stroke": "#582F0E",
        "stung_dot": "#8C2D19",
        "dice_pip": "#8C2D19",
        "dice_frame": "#3B2F2F",
        "greek_stroke": "#1F4E8C",
        "charakter_stroke": "#582F0E",
        "charakter_ringlet": "#8C2D19",
        "ouroboros_stroke": "#1E6B43",
    }

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.1f}" height="{h:.1f}" viewBox="0 0 {w:.1f} {h:.1f}" '
        f'data-ir-version="{escape(program["ir_version"])}" data-entity-id="{escape(program["entity_id"])}" '
        f'data-order-mode="{escape(program["order_mode"])}">',
        f'  <title>Ritual Stroke Preview: {escape(program["entity_id"])}</title>',
        '  <rect width="100%" height="100%" fill="#FAF6EE" data-role="canvas_background"/>',
    ]

    for phase in program["phases"]:
        lines.append(
            f'  <g data-phase-id="{escape(phase["phase_id"])}" data-phase-order="{phase["phase_order"]}" '
            f'data-provenance="{escape(phase["ductus_provenance"])}">'
        )
        for unit in phase["units"]:
            lines.append(
                f'    <g data-unit-id="{escape(unit["unit_id"])}" data-script="{escape(unit["script"])}" '
                f'data-writing-direction="{escape(unit["writing_direction"])}">'
            )
            for stroke in unit["strokes"]:
                seq = stroke["seq_id"]
                role = stroke["stroke_role"]
                col = role_colors.get(role, "#1A1714")
                sx, sy = float(stroke["start_pt"][0]), float(stroke["start_pt"][1])
                ex, ey = float(stroke["end_pt"][0]), float(stroke["end_pt"][1])
                sw = 3.2 if role in ("main_stave", "sigil_segment", "sigil_self_loop") else 2.2
                lines.append(
                    f'      <path d="{escape(stroke["d"])}" fill="none" stroke="{col}" stroke-width="{sw}" '
                    f'stroke-linecap="round" stroke-linejoin="round" data-stroke-seq="{seq}" '
                    f'data-stroke-role="{escape(role)}" data-provenance="{escape(stroke["ductus_provenance"])}" '
                    f'data-label-note="{escape(stroke["note"])}"/>'
                )
                lines.append(
                    f'      <circle cx="{sx:.2f}" cy="{sy:.2f}" r="2.6" fill="#1E6B43" stroke="#FAF6EE" stroke-width="0.7" data-stroke-start="{seq}"/>'
                )
                if show_direction_arrows:
                    cmds = parse_affine_safe_path(stroke["d"])
                    prev_pt = (sx, sy)
                    if len(cmds) >= 2:
                        last_cmd, last_args = cmds[-1]
                        if last_cmd == "L":
                            prev_pt = (sx, sy)
                        elif last_cmd == "Q":
                            prev_pt = (last_args[0], last_args[1])
                        elif last_cmd == "C":
                            prev_pt = (last_args[2], last_args[3])
                    poly = _arrow_polygon((ex, ey), prev_pt, size=5.5)
                    if poly:
                        lines.append(
                            f'      <polygon points="{poly}" fill="{col}" data-stroke-arrow="{seq}"/>'
                        )
                if show_stroke_numbers:
                    mx = (sx + ex) * 0.5
                    my = (sy + ey) * 0.5
                    lines.append(
                        f'      <text x="{mx + 4.0:.2f}" y="{my - 4.0:.2f}" font-family="monospace" font-size="9.5" '
                        f'font-weight="bold" fill="#8C2D19" data-stroke-num="{seq}">{seq}</text>'
                    )
            lines.append("    </g>")
        lines.append("  </g>")
    lines.append("</svg>")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return out_path


def run_self_test() -> None:
    sample = {
        "ir_version": "1.0",
        "tradition_id": "old_norse_runic",
        "entity_id": "runic:selftest:fehu",
        "order_mode": "physical_fabrication_order",
        "canvas": {"width": 200.0, "height": 200.0, "units": "px", "physical_width_mm": 60.0},
        "semantic_plan": {
            "intent_or_tokens": ["fé"],
            "canonical_tables": ["old_norse_lexicon", "old_norse_rune_poems"],
            "foreign_keys": ["runic:poem:old_norwegian:01"],
            "historical_notes": ["Hávamál 144 carving verbs only: ráða, rísta, fá, freista."],
            "recitation_refs": ["Hávamál 144 (ráða/rísta/fá/freista)"],
        },
        "phases": [
            {
                "phase_id": "1_rista_carving",
                "phase_order": 1,
                "label": "Rísta (carving)",
                "ductus_provenance": "attested_scribal_epigraphic",
                "recitation_refs": ["Hávamál 144"],
                "units": [
                    {
                        "unit_id": "u_fehu",
                        "label": "Fehu (ᚠ) + Uruz (ᚢ)",
                        "script": "runic",
                        "writing_direction": "ltr",
                        "unit_tangent_vec": [1.0, 0.0],
                        "glyph_centers": [[60.0, 100.0], [130.0, 100.0]],
                        "strokes": [
                            {
                                "seq_id": 1,
                                "d": "M 50.0 40.0 L 50.0 160.0",
                                "start_pt": [50.0, 40.0],
                                "end_pt": [50.0, 160.0],
                                "stroke_role": "main_stave",
                                "ductus_provenance": "attested_scribal_epigraphic",
                                "note": "Fehu main stave top-to-bottom",
                                "recitation_ref": "Fé",
                            },
                            {
                                "seq_id": 2,
                                "d": "M 80.0 45.0 L 50.0 90.0",
                                "start_pt": [80.0, 45.0],
                                "end_pt": [50.0, 90.0],
                                "stroke_role": "twig",
                                "ductus_provenance": "attested_scribal_epigraphic",
                                "note": "Fehu upper twig converging downcut",
                                "recitation_ref": None,
                            },
                        ],
                    }
                ],
            }
        ],
    }
    res = validate_stroke_program(sample)
    assert res["valid"] is True and res["stroke_count"] == 2

    # 1. Reject skipped seq_id
    bad_seq = json.loads(json.dumps(sample))
    bad_seq["phases"][0]["units"][0]["strokes"][1]["seq_id"] = 3
    try:
        validate_stroke_program(bad_seq)
        raise AssertionError("Expected gap seq_id to fail")
    except ValueError:
        pass

    # 2. Reject forged primary_manuscript_explicit on hermetic_kamea_path
    bad_prov = json.loads(json.dumps(sample))
    bad_prov["tradition_id"] = "agrippa_1533"
    bad_prov["phases"][0]["units"][0]["strokes"][0]["stroke_role"] = "start_circle"
    bad_prov["phases"][0]["units"][0]["strokes"][0]["ductus_provenance"] = "primary_manuscript_explicit"
    bad_prov["phases"][0]["units"][0]["strokes"][0]["note"] = "hermetic_kamea_path start circle"
    try:
        validate_stroke_program(bad_prov)
        raise AssertionError("Expected forged provenance to fail")
    except ValueError:
        pass

    # 3. Reject blóta/sóa contamination in Old Norse phase
    bad_norse = json.loads(json.dumps(sample))
    bad_norse["phases"][0]["label"] = "Blóta sacrifice"
    try:
        validate_stroke_program(bad_norse)
        raise AssertionError("Expected blóta contamination to fail")
    except ValueError:
        pass

    # 4. Reject RTL violation on rotated tangent
    bad_rtl = json.loads(json.dumps(sample))
    bad_rtl["phases"][0]["units"][0]["writing_direction"] = "rtl"
    try:
        validate_stroke_program(bad_rtl)
        raise AssertionError("Expected RTL direction violation to fail")
    except ValueError:
        pass

    # 4b. Clockwise & counterclockwise arc_center cross-product checks
    cw_prog = json.loads(json.dumps(sample))
    cw_prog["phases"][0]["units"][0]["writing_direction"] = "clockwise"
    cw_prog["phases"][0]["units"][0]["arc_center"] = [100.0, 180.0]
    cw_prog["phases"][0]["units"][0]["glyph_centers"] = [[100.0, 100.0], [160.0, 120.0]]
    cw_prog["phases"][0]["units"][0]["strokes"][0]["stroke_role"] = "mystic_stroke"
    assert validate_stroke_program(cw_prog)["valid"] is True

    bad_ccw = json.loads(json.dumps(cw_prog))
    bad_ccw["phases"][0]["units"][0]["writing_direction"] = "counterclockwise"
    try:
        validate_stroke_program(bad_ccw)
        raise AssertionError("Expected CCW cross-product violation to fail")
    except ValueError:
        pass

    # 4c. Coaxial stave honesty check (cannot be attested_scribal_epigraphic or primary_manuscript_explicit)
    bad_coax = json.loads(json.dumps(sample))
    bad_coax["phases"][0]["label"] = "Rísta — Single-Line Runic Carving (coaxial_stave)"
    bad_coax["phases"][0]["ductus_provenance"] = "attested_scribal_epigraphic"
    try:
        validate_stroke_program(bad_coax)
        raise AssertionError("Expected coaxial_stave honesty violation to fail")
    except ValueError:
        pass

    bad_coax_stroke = json.loads(json.dumps(sample))
    bad_coax_stroke["phases"][0]["ductus_provenance"] = "traditional_algorithmic"
    bad_coax_stroke["phases"][0]["units"][0]["unit_id"] = "unit_coaxial_bindrune"
    bad_coax_stroke["phases"][0]["units"][0]["label"] = "Coaxial Bindrune: sigr"
    bad_coax_stroke["phases"][0]["units"][0]["strokes"][0]["ductus_provenance"] = "primary_manuscript_explicit"
    try:
        validate_stroke_program(bad_coax_stroke)
        raise AssertionError("Expected coaxial_stave stroke honesty violation to fail")
    except ValueError:
        pass

    # 5. Preview SVG rendering in isolated temp dir
    with tempfile.TemporaryDirectory() as td:
        out_svg = render_stroke_program_preview_svg(sample, Path(td) / "preview.svg")
        svg_txt = out_svg.read_text(encoding="utf-8")
        assert 'data-stroke-seq="1"' in svg_txt and 'data-stroke-seq="2"' in svg_txt

    print("[PASS] ritual_stroke_ir.py self-test passed (schema + seq_id + tangent + honesty + preview SVG).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate or preview a Ritual Stroke Program IR (*.strokes.json).")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--validate", type=Path)
    parser.add_argument("--preview-out", type=Path)
    args = parser.parse_args()
    if args.self_test:
        run_self_test()
        return
    if args.validate:
        prog = json.loads(args.validate.read_text(encoding="utf-8"))
        summary = validate_stroke_program(prog)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        if args.preview_out:
            render_stroke_program_preview_svg(prog, args.preview_out)
            print(f"[OK] Preview SVG -> {args.preview_out}")
        return
    parser.print_help()


if __name__ == "__main__":
    main()
