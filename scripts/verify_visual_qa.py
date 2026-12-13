#!/usr/bin/env python3
"""
自动化视觉 QA 门禁（真实字形轮廓 BBox 碰撞检测 + resvg_py 无头光栅化 + 基线 SHA-256 锁定，v3.8.2 / 0.10.2）。

检查项：
  1. 全量 45 枚 dist/svg_outlined/*.svg XML 合法性、零 <text>/<textPath>、对应 .audit.json 完整且 text_mode == "outlined"；
  2. 所罗门 44 枚护符：arc_coverage_ratio <= 0.94；全部内圈铭文真实字形轮廓 BBox 不越出内环半径、两两之间无真实重叠；
  3. resvg_py (skip_system_fonts=True) 无头光栅化至 upstream_cache/visual_qa_renders/*.png（宽度 1000px）：
     - 墨迹像素占比严格在 [1.0%, 55.0%] 区间内；
     - 画布外缘 10px 边框零墨迹出血；
  4. 支持 --update-baseline 写入 dist/visual_baselines/manifest_sha256.json，以及 --strict 严格比对基线 SHA-256 漂移。
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import resvg_py
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SVG_DIR = ROOT / "dist" / "svg_outlined"
DEFAULT_RENDER_DIR = ROOT / "upstream_cache" / "visual_qa_renders"
DEFAULT_BASELINE_PATH = ROOT / "dist" / "visual_baselines" / "manifest_sha256.json"

_NUM_RE = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_PATH_TOKEN_RE = re.compile(r"[MmLlHhVvQqTtCcSsAaZz]|[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")


def _path_bbox(d: str) -> tuple[float, float, float, float] | None:
    """Compute exact control-point bounding box of an absolute M/L/Q/C/Z SVG path."""
    tokens = _PATH_TOKEN_RE.findall(d)
    idx, n = 0, len(tokens)
    xmin = ymin = float("inf")
    xmax = ymax = float("-inf")
    cmd = ""
    cx = cy = 0.0

    def push(x: float, y: float) -> None:
        nonlocal xmin, ymin, xmax, ymax
        if x < xmin:
            xmin = x
        if x > xmax:
            xmax = x
        if y < ymin:
            ymin = y
        if y > ymax:
            ymax = y

    def nf() -> float:
        nonlocal idx
        v = float(tokens[idx])
        idx += 1
        return v

    while idx < n:
        tok = tokens[idx]
        if tok.isalpha():
            cmd = tok
            idx += 1
        if cmd in ("M", "L"):
            x, y = nf(), nf()
            cx, cy = x, y
            push(x, y)
            if cmd == "M":
                cmd = "L"
        elif cmd in ("m", "l"):
            x, y = cx + nf(), cy + nf()
            cx, cy = x, y
            push(x, y)
            if cmd == "m":
                cmd = "l"
        elif cmd == "H":
            cx = nf()
            push(cx, cy)
        elif cmd == "h":
            cx += nf()
            push(cx, cy)
        elif cmd == "V":
            cy = nf()
            push(cx, cy)
        elif cmd == "v":
            cy += nf()
            push(cx, cy)
        elif cmd == "Q":
            x1, y1, x, y = nf(), nf(), nf(), nf()
            push(x1, y1)
            push(x, y)
            cx, cy = x, y
        elif cmd == "q":
            x1, y1, x, y = cx + nf(), cy + nf(), cx + nf(), cy + nf()
            push(x1, y1)
            push(x, y)
            cx, cy = x, y
        elif cmd == "C":
            x1, y1, x2, y2, x, y = nf(), nf(), nf(), nf(), nf(), nf()
            push(x1, y1)
            push(x2, y2)
            push(x, y)
            cx, cy = x, y
        elif cmd == "c":
            x1, y1, x2, y2, x, y = cx + nf(), cy + nf(), cx + nf(), cy + nf(), cx + nf(), cy + nf()
            push(x1, y1)
            push(x2, y2)
            push(x, y)
            cx, cy = x, y
        elif cmd in ("Z", "z"):
            pass
        else:
            break
    if xmin == float("inf"):
        return None
    return (round(xmin, 3), round(ymin, 3), round(xmax, 3), round(ymax, 3))


def _path_points(d: str) -> list[tuple[float, float]]:
    toks = _PATH_TOKEN_RE.findall(d)
    pts: list[tuple[float, float]] = []
    k = 0
    while k < len(toks):
        if toks[k].isalpha():
            k += 1
            continue
        if k + 1 < len(toks):
            pts.append((float(toks[k]), float(toks[k + 1])))
        k += 2
    return pts


def _sat_separated(d1: str, d2: str) -> bool:
    p1, p2 = _path_points(d1), _path_points(d2)
    if not p1 or not p2:
        return True
    s = 1.0 / math.sqrt(2.0)
    for ax, ay in ((1.0, 0.0), (0.0, 1.0), (s, s), (s, -s)):
        a_proj = [x * ax + y * ay for x, y in p1]
        b_proj = [x * ax + y * ay for x, y in p2]
        if max(a_proj) < min(b_proj) or max(b_proj) < min(a_proj):
            return True
    return False


def _bbox_overlap_area(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ox = min(a[2], b[2]) - max(a[0], b[0])
    oy = min(a[3], b[3]) - max(a[1], b[1])
    if ox <= 0.0 or oy <= 0.0:
        return 0.0
    return ox * oy


def _audit_single_svg(svg_path: Path, render_dir: Path) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    svg_bytes = svg_path.read_bytes()
    svg_text = svg_bytes.decode("utf-8")
    svg_sha = hashlib.sha256(svg_bytes).hexdigest()

    # 1. XML + zero <text>/<textPath>
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError as exc:
        return {"filename": svg_path.name, "error": f"XML parse error: {exc}"}, [f"{svg_path.name}: XML parse error: {exc}"]

    text_tags = [el.tag for el in root.iter() if el.tag.split("}")[-1] in ("text", "textPath")]
    if text_tags:
        errors.append(f"{svg_path.name}: 残留 {len(text_tags)} 个 <text>/<textPath> 标签")

    # 2. Audit JSON check
    audit_path = svg_path.with_suffix(".audit.json")
    if not audit_path.exists():
        errors.append(f"{svg_path.name}: 缺少配对 {audit_path.name}")
        audit_data = {}
    else:
        audit_data = json.loads(audit_path.read_text(encoding="utf-8"))
        if audit_data.get("text_mode") != "outlined":
            errors.append(f"{svg_path.name}: audit.json text_mode={audit_data.get('text_mode')!r} != 'outlined'")
        if audit_data.get("text_element_count") != 0:
            errors.append(f"{svg_path.name}: audit.json text_element_count={audit_data.get('text_element_count')!r} != 0")

    is_solomon = svg_path.name.startswith("solomon_")
    arc_cov = audit_data.get("arc_coverage_ratio")
    inner_overlaps: list[dict[str, Any]] = []
    inner_overflows: list[dict[str, Any]] = []

    if is_solomon:
        if arc_cov is not None and float(arc_cov) > 0.94:
            errors.append(f"{svg_path.name}: arc_coverage_ratio={arc_cov:.4f} > 0.94")

        # Locate inner_border_circle
        icx = icy = ir = None
        inner_boxes: list[tuple[str, tuple[float, float, float, float], str]] = []
        for el in root.iter():
            tag = el.tag.split("}")[-1]
            if tag == "circle" and el.attrib.get("data-label-note") == "inner_border_circle":
                icx = float(el.attrib["cx"])
                icy = float(el.attrib["cy"])
                ir = float(el.attrib["r"])
            elif tag == "path" and el.attrib.get("data-role") == "inner_inscription":
                bb = _path_bbox(el.attrib.get("d", ""))
                if bb is not None:
                    note = el.attrib.get("data-label-note", "inner_inscription")
                    inner_boxes.append((note, bb, el.attrib.get("d", "")))

        if icx is not None and icy is not None and ir is not None:
            for note, bb, _d in inner_boxes:
                # Check all 4 bbox corners against inner ring radius (allow 8px tolerance for stroke width)
                corners = [(bb[0], bb[1]), (bb[2], bb[1]), (bb[0], bb[3]), (bb[2], bb[3])]
                max_dist = max(math.hypot(px - icx, py - icy) for px, py in corners)
                if max_dist > ir + 8.0:
                    inner_overflows.append({"note": note, "max_dist_px": round(max_dist, 2), "inner_r_px": round(ir, 2)})
            for i in range(len(inner_boxes)):
                for j in range(i + 1, len(inner_boxes)):
                    n1, b1, d1 = inner_boxes[i]
                    n2, b2, d2 = inner_boxes[j]
                    # Skip comparing curved concentric ring paths against linear inner paths if bbox encloses ring
                    w1, h1 = b1[2] - b1[0], b1[3] - b1[1]
                    w2, h2 = b2[2] - b2[0], b2[3] - b2[1]
                    if (w1 > ir * 1.1 and h1 > ir * 1.1) or (w2 > ir * 1.1 and h2 > ir * 1.1):
                        continue
                    area = _bbox_overlap_area(b1, b2)
                    if area > 4.0 and not _sat_separated(d1, d2):
                        inner_overlaps.append({"a": n1, "b": n2, "overlap_px2": round(area, 2)})
        if inner_overflows:
            errors.append(f"{svg_path.name}: {len(inner_overflows)} 处内圈铭文 BBox 越出内环: {inner_overflows[:2]}")
        if inner_overlaps:
            errors.append(f"{svg_path.name}: {len(inner_overlaps)} 处内圈铭文 BBox 重叠: {inner_overlaps[:2]}")

    # 3. Headless rasterization with resvg_py (zero system fonts)
    png_bytes = resvg_py.svg_to_bytes(svg_string=svg_text, width=1000, skip_system_fonts=True)
    render_dir.mkdir(parents=True, exist_ok=True)
    png_path = render_dir / f"{svg_path.stem}.png"
    png_path.write_bytes(png_bytes)
    png_sha = hashlib.sha256(png_bytes).hexdigest()

    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    w, h = img.size
    pixels = img.load()
    bg_r, bg_g, bg_b = pixels[0, 0]

    ink_count = 0
    border_bleed = 0
    border_margin = 10
    for y in range(h):
        in_y_border = (y < border_margin) or (y >= h - border_margin)
        for x in range(w):
            r, g, b = pixels[x, y]
            if abs(r - bg_r) + abs(g - bg_g) + abs(b - bg_b) > 25:
                ink_count += 1
                if in_y_border or x < border_margin or x >= w - border_margin:
                    border_bleed += 1

    ink_pct = round((ink_count / (w * h)) * 100.0, 4)
    if not (1.0 <= ink_pct <= 55.0):
        errors.append(f"{svg_path.name}: ink_coverage_pct={ink_pct}% 超出 [1.0%, 55.0%]")
    if border_bleed > 0:
        errors.append(f"{svg_path.name}: 外缘 10px 边框检测到 {border_bleed} 个墨迹出血像素")

    record = {
        "filename": svg_path.name,
        "svg_sha256": svg_sha,
        "png_sha256": png_sha,
        "width": w,
        "height": h,
        "ink_coverage_pct": ink_pct,
        "border_bleed_pixels": border_bleed,
        "text_element_count": len(text_tags),
        "arc_coverage_ratio": arc_cov,
        "inner_bbox_overlaps": len(inner_overlaps),
        "inner_ring_overflows": len(inner_overflows),
    }
    return record, errors


def main() -> None:
    parser = argparse.ArgumentParser(description="Visual QA Gate: BBox + Headless resvg_py Rasterization + Baseline SHA-256")
    parser.add_argument("--svg-dir", type=Path, default=DEFAULT_SVG_DIR)
    parser.add_argument("--render-dir", type=Path, default=DEFAULT_RENDER_DIR)
    parser.add_argument("--baseline-path", type=Path, default=DEFAULT_BASELINE_PATH)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--update-baseline", action="store_true")
    parser.add_argument("--expected-count", type=int, default=45, help="期望轮廓化 SVG 数量（默认 45；贝赫尼恒星为 15）")
    args = parser.parse_args()

    svg_files = sorted(args.svg_dir.glob("*.svg"))
    if len(svg_files) != args.expected_count:
        print(f"[FAIL] 期望 {args.expected_count} 枚轮廓化 SVG，实际发现 {len(svg_files)} 枚 @ {args.svg_dir}", file=sys.stderr)
        sys.exit(1)

    records: list[dict[str, Any]] = []
    all_errors: list[str] = []
    for sp in svg_files:
        rec, errs = _audit_single_svg(sp, args.render_dir)
        records.append(rec)
        all_errors.extend(errs)

    if args.update_baseline:
        if all_errors:
            print(f"[FAIL] 存在 {len(all_errors)} 项视觉缺陷，拒绝更新基线：", file=sys.stderr)
            for e in all_errors[:20]:
                print(f"  - {e}", file=sys.stderr)
            sys.exit(1)
        args.baseline_path.parent.mkdir(parents=True, exist_ok=True)
        manifest = {
            "version": "3.7.0",
            "resvg_py_version": getattr(resvg_py, "__version__", "unknown"),
            "total_svgs": len(records),
            "files": records,
        }
        args.baseline_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(f"[OK] 已写入视觉基线清单 -> {args.baseline_path} ({len(records)} 枚 SVG)")
    elif args.baseline_path.exists():
        base = json.loads(args.baseline_path.read_text(encoding="utf-8"))
        base_map = {f["filename"]: f for f in base.get("files", [])}
        for rec in records:
            fn = rec["filename"]
            if fn not in base_map:
                all_errors.append(f"{fn}: 基线清单中缺失该文件")
            elif rec["png_sha256"] != base_map[fn]["png_sha256"]:
                all_errors.append(f"{fn}: 光栅 PNG SHA-256 漂移 ({rec['png_sha256'][:12]} != {base_map[fn]['png_sha256'][:12]})")
            elif rec["svg_sha256"] != base_map[fn]["svg_sha256"]:
                all_errors.append(f"{fn}: SVG SHA-256 漂移 ({rec['svg_sha256'][:12]} != {base_map[fn]['svg_sha256'][:12]})")
    elif args.strict:
        all_errors.append(f"严格模式下缺少视觉基线清单: {args.baseline_path}")

    min_ink = min(r["ink_coverage_pct"] for r in records)
    max_ink = max(r["ink_coverage_pct"] for r in records)
    max_arc = max((r["arc_coverage_ratio"] or 0.0) for r in records)
    total_overlaps = sum(r["inner_bbox_overlaps"] for r in records)
    total_overflows = sum(r["inner_ring_overflows"] for r in records)
    total_bleed = sum(r["border_bleed_pixels"] for r in records)

    if all_errors:
        print(f"[FAIL] 视觉 QA 门禁未通过（共 {len(all_errors)} 项问题）：", file=sys.stderr)
        for e in all_errors[:30]:
            print(f"  - {e}", file=sys.stderr)
        if args.strict:
            sys.exit(1)
    else:
        print(
            f"[PASS] 视觉 QA 门禁 {len(records)}/{args.expected_count} 全绿: 0 <text>/<textPath>, 0 BBox 重叠, 0 内环越界, 0 边框出血, "
            f"ink={min_ink:.2f}%..{max_ink:.2f}%, max_arc={max_arc:.4f}"
        )


if __name__ == "__main__":
    main()
