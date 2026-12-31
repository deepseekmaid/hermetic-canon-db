#!/usr/bin/env python3
"""
确定性 Text-to-Path 引擎（fontTools + uharfbuzz，v3.8.2 / 0.10.2）。

特性：
  - 严格加载并 SHA-256 校验 assets/fonts/ 中的锁存开源静态 TTF 字体（零系统字体依赖）；
  - 使用 HarfBuzz 完成希伯来文 RTL / 拉丁文 LTR / 卢恩文真实字形塑形与步进计算；
  - 输出仅含仿射安全指令（M/L/Q/C/Z）的固定小数位（:.3f）纯路径 SVG `d` 字符串，保证跨轮字节级 100% 幂等；
  - 返回真实画布坐标外接框 (xmin, ymin, xmax, ymax) 与圆弧覆盖占比 arc_coverage_ratio。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

import uharfbuzz as hb
from fontTools.pens.basePen import BasePen, decomposeQuadraticSegment
from fontTools.ttLib import TTFont

import os

ROOT = Path(__file__).resolve().parent.parent.parent


def _resolve_font_dir() -> Path:
    candidates: list[Path] = []
    env_dir = os.getenv("HERMETIC_FONT_DIR")
    if env_dir:
        candidates.append(Path(env_dir).expanduser().resolve())
    candidates.append(ROOT / "assets" / "fonts")
    candidates.append(Path.cwd() / "assets" / "fonts")
    for cand in candidates:
        if (cand / "manifest_sha256.json").exists():
            return cand
    return candidates[0]


FONT_DIR = _resolve_font_dir()
FONT_MANIFEST_PATH = FONT_DIR / "manifest_sha256.json"

SCRIPT_FONT_MAP: dict[tuple[str, bool], str] = {
    ("hebrew_square", False): "NotoSerifHebrew-Regular.ttf",
    ("hebrew_square", True): "NotoSerifHebrew-Bold.ttf",
    ("hebrew", False): "NotoSerifHebrew-Regular.ttf",
    ("hebrew", True): "NotoSerifHebrew-Bold.ttf",
    ("latin", False): "EBGaramond-Regular.ttf",
    ("latin", True): "EBGaramond-Bold.ttf",
    ("greek", False): "EBGaramond-Regular.ttf",
    ("greek", True): "EBGaramond-Bold.ttf",
    ("serif", False): "EBGaramond-Regular.ttf",
    ("serif", True): "EBGaramond-Bold.ttf",
    ("enochian", False): "EBGaramond-Regular.ttf",
    ("enochian", True): "EBGaramond-Bold.ttf",
    ("runic", False): "NotoSansRunic-Regular.ttf",
    ("runic", True): "NotoSansRunic-Regular.ttf",
    ("old_norse_runic", False): "NotoSansRunic-Regular.ttf",
    ("old_norse_runic", True): "NotoSansRunic-Regular.ttf",
    ("mono", False): "JetBrainsMono-Regular.ttf",
    ("mono", True): "JetBrainsMono-Regular.ttf",
    ("monospace", False): "JetBrainsMono-Regular.ttf",
    ("monospace", True): "JetBrainsMono-Regular.ttf",
}


@lru_cache(maxsize=1)
def get_font_manifest_sha256() -> str:
    """Return SHA-256 hex digest of assets/fonts/manifest_sha256.json."""
    if not FONT_MANIFEST_PATH.exists():
        raise FileNotFoundError(f"Missing font manifest: {FONT_MANIFEST_PATH}. Set HERMETIC_FONT_DIR to the directory containing assets/fonts/manifest_sha256.json.")
    return hashlib.sha256(FONT_MANIFEST_PATH.read_bytes()).hexdigest()


@lru_cache(maxsize=1)
def _load_manifest_index() -> dict[str, str]:
    manifest = json.loads(FONT_MANIFEST_PATH.read_text(encoding="utf-8"))
    return {f["filename"]: f["sha256"] for f in manifest["fonts"]}


@lru_cache(maxsize=16)
def _load_font_bundle(filename: str) -> tuple[TTFont, Any, hb.Font, float, float, float]:
    """Load and SHA-256 verify a bundled TTF font, returning (ttfont, glyph_set, hb_font, upm, ascender, descender)."""
    expected_sha = _load_manifest_index().get(filename)
    if not expected_sha:
        raise ValueError(f"Font {filename!r} is not registered in assets/fonts/manifest_sha256.json")
    path = FONT_DIR / filename
    raw = path.read_bytes()
    actual_sha = hashlib.sha256(raw).hexdigest()
    if actual_sha != expected_sha:
        raise RuntimeError(f"Font SHA-256 mismatch for {filename}: expected {expected_sha}, got {actual_sha}")
    tt = TTFont(path)
    glyph_set = tt.getGlyphSet()
    blob = hb.Blob(raw)
    face = hb.Face(blob)
    hb_font = hb.Font(face)
    upm = float(tt["head"].unitsPerEm)
    hhea = tt["hhea"]
    return tt, glyph_set, hb_font, upm, float(hhea.ascent), float(hhea.descent)


def _select_font_filename(script: str, bold: bool) -> str:
    key = (script.lower().strip(), bool(bold))
    if key in SCRIPT_FONT_MAP:
        return SCRIPT_FONT_MAP[key]
    return SCRIPT_FONT_MAP[("latin", bool(bold))]


def _has_hebrew(text: str) -> bool:
    return any("\u0590" <= ch <= "\u05ff" for ch in text)


def _has_runic(text: str) -> bool:
    return any("\u16a0" <= ch <= "\u16ff" for ch in text)


class _AffineSVGPathPen(BasePen):
    """fontTools Pen emitting affine-transformed M/L/Q/C/Z commands and tracking exact canvas BBox."""

    def __init__(
        self,
        glyph_set: Any,
        scale: float,
        tx: float,
        ty: float,
        cos_a: float,
        sin_a: float,
        origin_x: float = 0.0,
        origin_y: float = 0.0,
    ) -> None:
        super().__init__(glyph_set)
        self.scale = scale
        self.tx = tx
        self.ty = ty
        self.cos_a = cos_a
        self.sin_a = sin_a
        self.origin_x = origin_x
        self.origin_y = origin_y
        self.cmds: list[str] = []
        self.xmin = float("inf")
        self.ymin = float("inf")
        self.xmax = float("-inf")
        self.ymax = float("-inf")
        self._cur_pt: tuple[float, float] | None = None

    def _pt(self, pt: tuple[float, float]) -> tuple[float, float]:
        # Font space is Y-up; SVG canvas is Y-down.
        lx = pt[0] * self.scale + self.origin_x
        ly = -pt[1] * self.scale + self.origin_y
        rx = lx * self.cos_a - ly * self.sin_a + self.tx
        ry = lx * self.sin_a + ly * self.cos_a + self.ty
        if rx < self.xmin:
            self.xmin = rx
        if rx > self.xmax:
            self.xmax = rx
        if ry < self.ymin:
            self.ymin = ry
        if ry > self.ymax:
            self.ymax = ry
        return rx, ry

    def _moveTo(self, pt: tuple[float, float]) -> None:
        x, y = self._pt(pt)
        self._cur_pt = pt
        self.cmds.append(f"M {x:.3f} {y:.3f}")

    def _lineTo(self, pt: tuple[float, float]) -> None:
        x, y = self._pt(pt)
        self._cur_pt = pt
        self.cmds.append(f"L {x:.3f} {y:.3f}")

    def _curveToOne(
        self,
        pt1: tuple[float, float],
        pt2: tuple[float, float],
        pt3: tuple[float, float],
    ) -> None:
        x1, y1 = self._pt(pt1)
        x2, y2 = self._pt(pt2)
        x3, y3 = self._pt(pt3)
        self._cur_pt = pt3
        self.cmds.append(f"C {x1:.3f} {y1:.3f} {x2:.3f} {y2:.3f} {x3:.3f} {y3:.3f}")

    def _qCurveToOne(self, pt1: tuple[float, float], pt2: tuple[float, float]) -> None:
        x1, y1 = self._pt(pt1)
        x2, y2 = self._pt(pt2)
        self._cur_pt = pt2
        self.cmds.append(f"Q {x1:.3f} {y1:.3f} {x2:.3f} {y2:.3f}")

    def qCurveTo(self, *points: tuple[float, float] | None) -> None:
        if not points:
            return
        if points[-1] is None:
            # Closed quadratic spline with no on-curve points
            off = [p for p in points[:-1] if p is not None]
            if not off:
                return
            start = ((off[-1][0] + off[0][0]) / 2.0, (off[-1][1] + off[0][1]) / 2.0)
            self._moveTo(start)
            for p1, p2 in decomposeQuadraticSegment(tuple(off) + (start,)):
                self._qCurveToOne(p1, p2)
            self._closePath()
            return
        for p1, p2 in decomposeQuadraticSegment(points):
            self._qCurveToOne(p1, p2)

    def _closePath(self) -> None:
        self.cmds.append("Z")

    def _endPath(self) -> None:
        pass

    def bbox(self) -> tuple[float, float, float, float] | None:
        if self.xmin == float("inf"):
            return None
        return (round(self.xmin, 3), round(self.ymin, 3), round(self.xmax, 3), round(self.ymax, 3))


def _diamond_star_path(cx: float, cy: float, r: float, cos_a: float, sin_a: float) -> tuple[str, tuple[float, float, float, float]]:
    """Deterministic 4-point ornamental diamond '✦' for separators absent from Hebrew TTF cmap."""
    raw_pts = [
        (0.0, -r),
        (r * 0.30, -r * 0.30),
        (r, 0.0),
        (r * 0.30, r * 0.30),
        (0.0, r),
        (-r * 0.30, r * 0.30),
        (-r, 0.0),
        (-r * 0.30, -r * 0.30),
    ]
    pts = [(px * cos_a - py * sin_a + cx, px * sin_a + py * cos_a + cy) for px, py in raw_pts]
    d = f"M {pts[0][0]:.3f} {pts[0][1]:.3f}" + "".join(f" L {px:.3f} {py:.3f}" for px, py in pts[1:]) + " Z"
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return d, (round(min(xs), 3), round(min(ys), 3), round(max(xs), 3), round(max(ys), 3))


def _split_runs(text: str, default_script: str, bold: bool) -> list[tuple[str, str, bool]]:
    """Split text into homogeneous font runs so separators ('✦', '·') or mixed scripts never produce .notdef."""
    if not text:
        return []
    runs: list[tuple[str, str, bool]] = []
    cur_chars: list[str] = []
    cur_kind: str | None = None

    def flush() -> None:
        nonlocal cur_chars, cur_kind
        if cur_chars and cur_kind is not None:
            runs.append(("".join(cur_chars), cur_kind, bold))
        cur_chars = []
        cur_kind = None

    for ch in text:
        if ch == "✦":
            flush()
            runs.append((ch, "__ornament_star__", bold))
            continue
        if "\u0590" <= ch <= "\u05ff":
            kind = "hebrew_square"
        elif "\u16a0" <= ch <= "\u16ff":
            kind = "runic"
        elif ch == " ":
            kind = cur_kind or default_script
        else:
            # Check if default font covers ch; otherwise fall back to latin or mono
            fn = _select_font_filename(default_script, bold)
            tt = _load_font_bundle(fn)[0]
            if ord(ch) in tt.getBestCmap():
                kind = default_script
            else:
                lat_tt = _load_font_bundle(_select_font_filename("latin", bold))[0]
                kind = "latin" if ord(ch) in lat_tt.getBestCmap() else "mono"
        if kind != cur_kind:
            flush()
            cur_kind = kind
        cur_chars.append(ch)
    flush()
    return runs


def _shape_run(run_text: str, run_script: str, bold: bool, font_size: float, rtl: bool) -> list[dict[str, Any]]:
    """Shape a single homogeneous run into visual-left-to-right glyph descriptors."""
    if run_script == "__ornament_star__":
        adv = font_size * 0.72
        return [{"kind": "ornament_star", "x_advance": adv, "x_offset": 0.0, "y_offset": 0.0, "r": font_size * 0.28}]
    fn = _select_font_filename(run_script, bold)
    tt, glyph_set, hb_font, upm, asc, desc = _load_font_bundle(fn)
    scale = font_size / upm
    buf = hb.Buffer()
    buf.add_str(run_text)
    buf.guess_segment_properties()
    if run_script == "hebrew_square" or rtl:
        buf.direction = "rtl"
    else:
        buf.direction = "ltr"
    hb.shape(hb_font, buf)
    glyph_order = tt.getGlyphOrder()
    out: list[dict[str, Any]] = []
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        gname = glyph_order[info.codepoint]
        out.append(
            {
                "kind": "glyph",
                "glyph_name": gname,
                "glyph_set": glyph_set,
                "scale": scale,
                "x_advance": pos.x_advance * scale,
                "x_offset": pos.x_offset * scale,
                "y_offset": pos.y_offset * scale,
                "asc": asc * scale,
                "desc": desc * scale,
            }
        )
    return out


def _shape_text_visual(text: str, script: str, font_size: float, bold: bool, rtl: bool) -> list[dict[str, Any]]:
    """Shape full text (including RTL Hebrew with mixed separators) into visual left-to-right glyph list."""
    is_rtl = rtl or (script in ("hebrew_square", "hebrew") and _has_hebrew(text))
    runs = _split_runs(text, script, bold)
    if is_rtl and len(runs) > 1:
        runs = list(reversed(runs))
    glyphs: list[dict[str, Any]] = []
    for r_text, r_script, r_bold in runs:
        glyphs.extend(_shape_run(r_text, r_script, r_bold, font_size, rtl=(r_script == "hebrew_square")))
    return glyphs


def _merge_bbox(b1: tuple[float, float, float, float] | None, b2: tuple[float, float, float, float] | None) -> tuple[float, float, float, float] | None:
    if b1 is None:
        return b2
    if b2 is None:
        return b1
    return (round(min(b1[0], b2[0]), 3), round(min(b1[1], b2[1]), 3), round(max(b1[2], b2[2]), 3), round(max(b1[3], b2[3]), 3))


def shape_and_outline_linear(
    text: str,
    script: str,
    font_size: float,
    x: float,
    y: float,
    anchor: str = "middle",
    rotate_deg: float = 0.0,
    bold: bool = False,
    rtl: bool = False,
    vertical_align: str = "central",
) -> dict[str, Any]:
    """Shape linear text and convert all glyphs into a single affine-safe SVG path + exact canvas BBox."""
    glyphs = _shape_text_visual(text, script, font_size, bold, rtl)
    total_adv = sum(g["x_advance"] for g in glyphs)

    if anchor == "middle":
        start_x = -total_adv / 2.0
    elif anchor == "end":
        start_x = -total_adv
    else:
        start_x = 0.0

    # Baseline vertical shift matching SVG dominant-baseline="central"
    baseline_y = font_size * 0.30 if vertical_align == "central" else 0.0

    rad = math.radians(rotate_deg)
    cos_a, sin_a = math.cos(rad), math.sin(rad)

    d_parts: list[str] = []
    union_bbox: tuple[float, float, float, float] | None = None
    cur_x = start_x
    glyph_count = 0

    for g in glyphs:
        if g["kind"] == "ornament_star":
            cx_l = cur_x + g["x_advance"] / 2.0
            cy_l = baseline_y - font_size * 0.28
            cx_c = cx_l * cos_a - cy_l * sin_a + x
            cy_c = cx_l * sin_a + cy_l * cos_a + y
            sd, sb = _diamond_star_path(cx_c, cy_c, g["r"], cos_a, sin_a)
            d_parts.append(sd)
            union_bbox = _merge_bbox(union_bbox, sb)
            glyph_count += 1
        else:
            ox = cur_x + g["x_offset"]
            oy = baseline_y - g["y_offset"]
            pen = _AffineSVGPathPen(g["glyph_set"], g["scale"], x, y, cos_a, sin_a, origin_x=ox, origin_y=oy)
            g["glyph_set"][g["glyph_name"]].draw(pen)
            if pen.cmds:
                d_parts.append(" ".join(pen.cmds))
                union_bbox = _merge_bbox(union_bbox, pen.bbox())
                glyph_count += 1
        cur_x += g["x_advance"]

    if union_bbox is None:
        union_bbox = (round(x, 3), round(y, 3), round(x, 3), round(y, 3))

    return {
        "d": " ".join(d_parts),
        "bbox": union_bbox,
        "advance": round(total_adv, 3),
        "glyph_count": glyph_count,
    }


def shape_and_outline_arc(
    text: str,
    script: str,
    font_size: float,
    cx: float,
    cy: float,
    radius: float,
    start_angle_deg: float = -90.0,
    bold: bool = False,
    rtl: bool = False,
    max_coverage: float = 0.92,
    auto_fit: bool = True,
    logical_emission_order: bool = False,
) -> dict[str, Any]:
    """Shape circular ring text glyph-by-glyph along radius, emitting pure affine-safe <path> with zero <textPath>."""
    eff_size = float(font_size)
    circumference = 2.0 * math.pi * radius
    glyphs = _shape_text_visual(text, script, eff_size, bold, rtl)
    total_arc_len = sum(g["x_advance"] for g in glyphs)
    coverage = total_arc_len / circumference if circumference > 0 else 0.0

    if auto_fit and coverage > max_coverage and coverage > 0:
        eff_size = round(eff_size * (max_coverage / coverage), 3)
        glyphs = _shape_text_visual(text, script, eff_size, bold, rtl)
        total_arc_len = sum(g["x_advance"] for g in glyphs)
        coverage = total_arc_len / circumference if circumference > 0 else 0.0

    # Center text symmetrically around start_angle_deg
    total_angle_rad = total_arc_len / radius if radius > 0 else 0.0
    emit_ccw = bool(logical_emission_order and rtl)
    if emit_ccw:
        glyphs = list(reversed(glyphs))
        ang_cursor = math.radians(start_angle_deg) + total_angle_rad / 2.0
    else:
        ang_cursor = math.radians(start_angle_deg) - total_angle_rad / 2.0
    baseline_offset = eff_size * 0.28

    d_parts: list[str] = []
    glyph_bboxes: list[tuple[float, float, float, float]] = []
    union_bbox: tuple[float, float, float, float] | None = None
    glyph_count = 0

    for g in glyphs:
        adv = g["x_advance"]
        half_ang = (adv / 2.0) / radius if radius > 0 else 0.0
        mid_ang = (ang_cursor - half_ang) if emit_ccw else (ang_cursor + half_ang)
        gx = cx + radius * math.cos(mid_ang)
        gy = cy + radius * math.sin(mid_ang)
        tangent_rad = mid_ang + math.pi / 2.0
        cos_a, sin_a = math.cos(tangent_rad), math.sin(tangent_rad)

        if g["kind"] == "ornament_star":
            sd, sb = _diamond_star_path(gx, gy, g["r"], cos_a, sin_a)
            d_parts.append(sd)
            glyph_bboxes.append(sb)
            union_bbox = _merge_bbox(union_bbox, sb)
            glyph_count += 1
        else:
            ox = -adv / 2.0 + g["x_offset"]
            oy = baseline_offset - g["y_offset"]
            pen = _AffineSVGPathPen(g["glyph_set"], g["scale"], gx, gy, cos_a, sin_a, origin_x=ox, origin_y=oy)
            g["glyph_set"][g["glyph_name"]].draw(pen)
            if pen.cmds:
                d_parts.append(" ".join(pen.cmds))
                gb = pen.bbox()
                if gb is not None:
                    glyph_bboxes.append(gb)
                    union_bbox = _merge_bbox(union_bbox, gb)
                glyph_count += 1
        step_ang = adv / radius if radius > 0 else 0.0
        ang_cursor = (ang_cursor - step_ang) if emit_ccw else (ang_cursor + step_ang)

    if union_bbox is None:
        union_bbox = (round(cx, 3), round(cy, 3), round(cx, 3), round(cy, 3))

    return {
        "d": " ".join(d_parts),
        "bbox": union_bbox,
        "glyph_bboxes": glyph_bboxes,
        "arc_coverage_ratio": round(coverage, 4),
        "effective_font_size": round(eff_size, 3),
        "glyph_count": glyph_count,
    }


def self_test() -> dict[str, Any]:
    """Run deterministic self-tests across Hebrew RTL, Latin LTR, Runic, and circular arc shaping."""
    manifest_sha = get_font_manifest_sha256()
    h1 = shape_and_outline_linear("יהוה אלהים", "hebrew_square", 48.0, 500.0, 500.0, bold=True, rtl=True)
    h2 = shape_and_outline_linear("יהוה אלהים", "hebrew_square", 48.0, 500.0, 500.0, bold=True, rtl=True)
    assert h1 == h2 and h1["d"].startswith("M ") and h1["glyph_count"] >= 8
    l1 = shape_and_outline_linear("SIGILLUM DEI AEMETH", "latin", 32.0, 500.0, 500.0, bold=True, rtl=False)
    assert l1["d"].startswith("M ") and l1["glyph_count"] >= 16
    r1 = shape_and_outline_linear("ᚠᚢᚦᚨᚱᚲ", "runic", 40.0, 500.0, 500.0)
    assert r1["d"].startswith("M ") and r1["glyph_count"] == 6
    arc = shape_and_outline_arc("שמע ישראל יהוה אלהינו יהוה אחד ✦ בראשית ברא אלהים", "hebrew_square", 34.0, 500.0, 500.0, 405.0, rtl=True)
    assert arc["d"].startswith("M ") and 0.0 < arc["arc_coverage_ratio"] <= 0.92
    # Verify only affine-safe commands (M, L, Q, C, Z)
    for tok in arc["d"].split():
        if tok.isalpha():
            assert tok in {"M", "L", "Q", "C", "Z"}, f"Unsafe SVG path command: {tok}"
    return {
        "status": "PASS",
        "font_manifest_sha256": manifest_sha,
        "hebrew_glyphs": h1["glyph_count"],
        "latin_glyphs": l1["glyph_count"],
        "runic_glyphs": r1["glyph_count"],
        "arc_coverage_ratio": arc["arc_coverage_ratio"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Deterministic fontTools+HarfBuzz Text-to-Path Engine")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        res = self_test()
        print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
