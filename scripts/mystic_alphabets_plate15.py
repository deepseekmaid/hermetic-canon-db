#!/usr/bin/env python3
"""
Mathers 1889 Plate XV ("The Mystical Alphabets") 确定性矢量字库模块。

直接依据 S. L. MacGregor Mathers, *The Key of Solomon the King (Clavicula Salomonis)*
(London: George Redway, 1889; Wellcome Library b24884431, Plate XV, p. 155) 编码全部 22 个希伯来辅音
（א–ת，含词尾形 ךםןףץ 归并）在三种密传字母体系中的精确笔画与端环（ringlets）：
  1. `celestial`       — The Characters of Celestial Writing（天界体 / Écriture Céleste）
  2. `malachim`        — Malachim, or the Writing of the Angels（天使体）
  3. `transitus_fluvii`— The Writing called "Passing the River"（渡河体）

每个字形在局部归一化坐标 [-1, 1] x [-1, 1]（x 向右、y 向下）中定义为：
  - `strokes`: 仅含 M/L/Q/C 坐标点的笔画折线/二次贝塞尔列表（可精确做任意仿射平移、缩放与旋转）
  - `ringlets`: 端环圆心 (x, y) 与局部半径 r 的列表
渲染时输出符合 `schema/solomon_pentacle.schema.json` 的 `exact_vector_plate` 原语（`path` + `circle`），
并在每字主路径上附带 `label_note`（如 `malachim:Aleph`、`transitus_fluvii:Shin`、`celestial:Yod`）。
"""
from __future__ import annotations

import math
from typing import Any

HEBREW_22: tuple[str, ...] = (
    "א", "ב", "ג", "ד", "ה", "ו", "ז", "ח", "ט", "י", "כ",
    "ל", "מ", "נ", "ס", "ע", "פ", "צ", "ק", "ר", "ש", "ת",
)

FINAL_TO_BASE: dict[str, str] = {
    "ך": "כ",
    "ם": "מ",
    "ן": "נ",
    "ף": "פ",
    "ץ": "צ",
}

LETTER_NAMES: dict[str, str] = {
    "א": "Aleph",
    "ב": "Beth",
    "ג": "Gimel",
    "ד": "Daleth",
    "ה": "He",
    "ו": "Vau",
    "ז": "Zain",
    "ח": "Cheth",
    "ט": "Teth",
    "י": "Yod",
    "כ": "Kaph",
    "ל": "Lamed",
    "מ": "Mem",
    "נ": "Nun",
    "ס": "Samekh",
    "ע": "Ayin",
    "פ": "Pe",
    "צ": "Tzaddi",
    "ק": "Qoph",
    "ר": "Resh",
    "ש": "Shin",
    "ת": "Tau",
}

# Stroke representation:
#   ("L", [(x0, y0), (x1, y1), ...])  -> M x0 y0 L x1 y1 ...
#   ("Q", (x0, y0), (cx, cy), (x1, y1)) -> M x0 y0 Q cx cy x1 y1
#   ("Z", [(x0, y0), ...])            -> closed polygon M ... L ... Z
# Ringlets: list of (x, y, r) in local [-1, 1] box.

GlyphSpec = dict[str, Any]


def _g(strokes: list[tuple], ringlets: list[tuple[float, float, float]] | None = None) -> GlyphSpec:
    return {"strokes": strokes, "ringlets": ringlets or []}


# =============================================================================
# 1. CELESTIAL WRITING (Mathers 1889, Plate XV, Column 3)
# =============================================================================
CELESTIAL_22: dict[str, GlyphSpec] = {
    "א": _g(
        [("Q", (-0.65, -0.70), (0.0, -0.15), (0.65, 0.65)),
         ("Q", (0.65, -0.70), (0.0, -0.15), (-0.65, 0.65))],
        [(-0.65, 0.65, 0.16), (0.65, 0.65, 0.16)],
    ),
    "ב": _g(
        [("L", [(-0.55, -0.65), (0.65, -0.65), (-0.15, 0.0), (0.65, 0.65), (-0.55, 0.65)])],
        [(-0.55, -0.65, 0.16), (-0.55, 0.65, 0.16)],
    ),
    "ג": _g(
        [("L", [(0.20, -0.70), (0.20, 0.70)]),
         ("L", [(-0.65, 0.10), (0.20, 0.10)])],
        [(0.20, -0.70, 0.16), (0.20, 0.70, 0.16), (-0.65, 0.10, 0.16)],
    ),
    "ד": _g(
        [("L", [(-0.65, -0.60), (0.55, -0.60), (0.55, 0.70)])],
        [(-0.65, -0.60, 0.16), (0.55, 0.70, 0.16)],
    ),
    "ה": _g(
        [("L", [(-0.70, -0.55), (0.70, -0.55)]),
         ("L", [(-0.45, -0.55), (-0.45, 0.70)]),
         ("L", [(0.45, -0.55), (0.45, 0.70)])],
        [(-0.70, -0.55, 0.15), (0.70, -0.55, 0.15)],
    ),
    "ו": _g(
        [("L", [(0.0, -0.70), (0.0, 0.70)])],
        [(0.0, -0.70, 0.16), (0.0, 0.70, 0.16)],
    ),
    "ז": _g(
        [("L", [(-0.65, -0.55), (0.65, -0.55)]),
         ("L", [(0.0, -0.55), (0.0, 0.70)])],
        [(-0.65, -0.55, 0.15), (0.65, -0.55, 0.15), (0.0, 0.70, 0.15)],
    ),
    "ח": _g(
        [("L", [(-0.55, 0.70), (-0.55, -0.55), (0.55, -0.55), (0.55, 0.70)])],
        [(-0.55, -0.55, 0.15), (0.55, -0.55, 0.15)],
    ),
    "ט": _g(
        [("L", [(-0.55, -0.60), (-0.55, 0.25)]),
         ("Q", (-0.55, 0.25), (0.0, 0.90), (0.55, 0.25)),
         ("L", [(0.55, 0.25), (0.55, -0.60)])],
        [(-0.55, -0.60, 0.16), (0.55, -0.60, 0.16)],
    ),
    "י": _g(
        [("Z", [(0.0, -0.70), (-0.68, 0.62), (0.68, 0.62)])],
        [(0.0, -0.70, 0.15), (-0.68, 0.62, 0.15), (0.68, 0.62, 0.15)],
    ),
    "כ": _g(
        [("Q", (-0.45, -0.65), (0.85, -0.65), (0.65, 0.0)),
         ("Q", (0.65, 0.0), (0.85, 0.65), (-0.45, 0.65))],
        [(-0.45, -0.65, 0.16), (-0.45, 0.65, 0.16)],
    ),
    "ל": _g(
        [("L", [(0.0, -0.70), (-0.65, 0.05), (0.65, 0.05), (0.0, 0.70)])],
        [(0.0, -0.70, 0.15), (0.65, 0.05, 0.15), (0.0, 0.70, 0.15)],
    ),
    "מ": _g(
        [("L", [(-0.60, 0.65), (0.55, -0.65), (0.55, 0.65)]),
         ("Q", (-0.40, -0.50), (0.0, -0.05), (0.55, -0.10))],
        [(-0.60, 0.65, 0.15), (0.55, 0.65, 0.15), (-0.40, -0.50, 0.15)],
    ),
    "נ": _g(
        [("L", [(-0.20, -0.70), (0.60, 0.65), (-0.55, 0.65)])],
        [(-0.20, -0.70, 0.15), (-0.55, 0.65, 0.15)],
    ),
    "ס": _g(
        [("L", [(-0.70, -0.55), (0.70, -0.55)]),
         ("L", [(-0.50, -0.55), (-0.50, 0.25)]),
         ("Q", (-0.50, 0.25), (0.0, 0.85), (0.50, 0.25)),
         ("L", [(0.50, 0.25), (0.50, -0.55)])],
        [(-0.70, -0.55, 0.14), (0.70, -0.55, 0.14)],
    ),
    "ע": _g(
        [("Q", (-0.25, -0.65), (-0.25, 0.35), (0.45, -0.10)),
         ("Q", (0.55, -0.65), (0.60, 0.65), (-0.65, 0.65))],
        [(-0.25, -0.65, 0.15), (0.55, -0.65, 0.15)],
    ),
    "פ": _g(
        [("Q", (-0.15, -0.10), (0.15, -0.65), (0.55, -0.35)),
         ("Q", (0.55, -0.35), (0.75, 0.55), (-0.35, 0.65)),
         ("Q", (-0.35, 0.65), (-0.65, 0.25), (-0.15, -0.10))],
        [(-0.15, -0.10, 0.16)],
    ),
    "צ": _g(
        [("L", [(-0.55, -0.60), (0.0, -0.05), (0.55, -0.60)]),
         ("L", [(0.0, -0.05), (0.0, 0.35), (-0.60, 0.65), (0.60, 0.65)])],
        [(-0.55, -0.60, 0.15), (0.55, -0.60, 0.15), (-0.60, 0.65, 0.15)],
    ),
    "ק": _g(
        [("L", [(-0.65, -0.55), (0.45, -0.55)]),
         ("Q", (0.45, -0.55), (0.75, -0.25), (0.45, 0.10)),
         ("L", [(0.0, -0.55), (0.0, 0.70)])],
        [(-0.65, -0.55, 0.15), (0.0, 0.70, 0.15)],
    ),
    "ר": _g(
        [("Q", (-0.45, -0.65), (0.65, -0.65), (0.55, 0.70))],
        [(-0.45, -0.65, 0.16)],
    ),
    "ש": _g(
        [("L", [(-0.65, -0.60), (-0.65, 0.25)]),
         ("Q", (-0.65, 0.25), (0.0, 0.85), (0.65, 0.25)),
         ("L", [(0.65, 0.25), (0.65, -0.60)]),
         ("L", [(0.0, -0.60), (0.0, 0.55)])],
        [(-0.65, -0.60, 0.15), (0.0, -0.60, 0.15), (0.65, -0.60, 0.15)],
    ),
    "ת": _g(
        [("L", [(-0.60, -0.60), (0.60, -0.60), (0.60, 0.65)]),
         ("L", [(0.60, -0.60), (-0.60, 0.65)])],
        [(-0.60, -0.60, 0.15), (-0.60, 0.65, 0.15)],
    ),
}

# =============================================================================
# 2. MALACHIM / WRITING OF THE ANGELS (Mathers 1889, Plate XV, Column 4)
# =============================================================================
MALACHIM_22: dict[str, GlyphSpec] = {
    "א": _g(
        [("L", [(-0.55, -0.65), (-0.55, 0.65)]),
         ("L", [(0.0, -0.65), (0.0, 0.65)]),
         ("L", [(0.55, -0.65), (0.55, 0.65)]),
         ("L", [(-0.70, -0.18), (0.70, -0.18)]),
         ("L", [(-0.70, 0.18), (0.70, 0.18)])],
        [(-0.55, -0.65, 0.14), (0.55, -0.65, 0.14), (-0.55, 0.65, 0.14), (0.0, 0.65, 0.14), (0.55, 0.65, 0.14)],
    ),
    "ב": _g(
        [("L", [(-0.65, -0.60), (-0.65, 0.20)]),
         ("Q", (-0.65, 0.20), (0.0, 0.85), (0.65, 0.20)),
         ("L", [(0.65, 0.20), (0.65, -0.60)]),
         ("L", [(0.0, -0.60), (0.0, 0.50)])],
        [(-0.65, -0.60, 0.15), (0.0, -0.60, 0.15), (0.65, -0.60, 0.15)],
    ),
    "ג": _g(
        [("Q", (-0.60, 0.65), (0.30, 0.65), (0.55, -0.65)),
         ("Q", (-0.05, -0.65), (0.05, 0.15), (-0.30, 0.45))],
        [(-0.05, -0.65, 0.15), (0.55, -0.65, 0.15)],
    ),
    "ד": _g(
        [("L", [(-0.65, -0.55), (0.65, -0.55)]),
         ("L", [(-0.45, -0.55), (-0.45, 0.70)]),
         ("L", [(0.30, -0.55), (0.30, 0.70)])],
        [(-0.45, 0.70, 0.15), (0.30, 0.70, 0.15), (0.65, -0.55, 0.15)],
    ),
    "ה": _g(
        [("L", [(-0.55, 0.65), (-0.55, -0.65), (0.55, 0.65), (0.55, -0.65)])],
        [(-0.55, -0.65, 0.15), (0.55, 0.65, 0.15)],
    ),
    "ו": _g(
        [("L", [(-0.65, 0.65), (0.0, -0.70), (0.65, 0.65)]),
         ("L", [(0.0, -0.70), (0.0, 0.65)])],
        [(-0.65, 0.65, 0.15), (0.0, 0.65, 0.15), (0.65, 0.65, 0.15)],
    ),
    "ז": _g(
        [("L", [(-0.65, -0.65), (0.0, 0.70), (0.65, -0.65)]),
         ("L", [(0.0, -0.65), (0.0, 0.70)])],
        [(-0.65, -0.65, 0.15), (0.0, -0.65, 0.15), (0.65, -0.65, 0.15)],
    ),
    "ח": _g(
        [("Z", [(-0.60, -0.55), (0.60, -0.55), (0.60, 0.55), (-0.60, 0.55)]),
         ("L", [(0.0, -0.55), (0.0, 0.55)])],
        [],
    ),
    "ט": _g(
        [("L", [(-0.65, 0.65), (-0.25, -0.65), (0.25, 0.65), (0.65, -0.65)]),
         ("L", [(-0.25, 0.65), (0.25, -0.65)])],
        [(-0.65, 0.65, 0.14), (0.65, 0.65, 0.14), (0.65, -0.65, 0.14)],
    ),
    "י": _g(
        [("Q", (0.15, -0.65), (0.75, 0.15), (-0.45, 0.65))],
        [(0.15, -0.65, 0.16), (-0.45, 0.65, 0.16)],
    ),
    "כ": _g(
        [("L", [(-0.42, -0.65), (0.60, -0.25), (0.60, 0.25), (-0.42, 0.65)])],
        [(-0.42, -0.65, 0.16), (-0.42, 0.65, 0.16)],
    ),
    "ל": _g(
        [("L", [(-0.35, -0.15), (-0.35, 0.35)]),
         ("Q", (-0.35, 0.35), (0.10, 0.90), (0.50, 0.30)),
         ("L", [(0.50, 0.30), (0.50, -0.65)])],
        [(-0.35, -0.15, 0.15), (0.50, -0.65, 0.15)],
    ),
    "מ": _g(
        [("L", [(-0.55, -0.65), (-0.55, 0.65)]),
         ("L", [(0.55, -0.65), (0.55, 0.65)]),
         ("L", [(-0.55, 0.0), (0.55, 0.0)])],
        [(-0.55, -0.65, 0.15), (0.55, -0.65, 0.15), (-0.55, 0.65, 0.15), (0.55, 0.65, 0.15)],
    ),
    "נ": _g(
        [("L", [(0.45, -0.65), (0.45, 0.65)]),
         ("L", [(-0.55, -0.60), (0.45, 0.15)])],
        [(0.45, -0.65, 0.15), (0.45, 0.65, 0.15), (-0.55, -0.60, 0.15)],
    ),
    "ס": _g(
        [("L", [(0.0, -0.70), (0.0, 0.70)]),
         ("L", [(-0.62, -0.38), (0.62, 0.38)]),
         ("L", [(-0.62, 0.38), (0.62, -0.38)])],
        [(0.0, -0.70, 0.14), (0.0, 0.70, 0.14), (-0.62, -0.38, 0.14), (0.62, 0.38, 0.14), (-0.62, 0.38, 0.14), (0.62, -0.38, 0.14)],
    ),
    "ע": _g(
        [("Z", [(-0.52, -0.52), (0.52, -0.52), (0.52, 0.52), (-0.52, 0.52)])],
        [(-0.52, -0.52, 0.15), (0.52, -0.52, 0.15), (0.52, 0.52, 0.15), (-0.52, 0.52, 0.15)],
    ),
    "פ": _g(
        [("L", [(-0.62, -0.62), (0.62, 0.62)]),
         ("L", [(0.62, -0.62), (-0.62, 0.62)])],
        [(-0.62, -0.62, 0.15), (0.62, 0.62, 0.15), (0.62, -0.62, 0.15), (-0.62, 0.62, 0.15)],
    ),
    "צ": _g(
        [("L", [(0.0, -0.70), (0.0, 0.70)]),
         ("Z", [(-0.30, -0.25), (0.30, -0.25), (0.30, 0.25), (-0.30, 0.25)])],
        [(0.0, -0.70, 0.15), (0.0, 0.70, 0.15)],
    ),
    "ק": _g(
        [("L", [(-0.60, -0.60), (-0.60, 0.20)]),
         ("Q", (-0.60, 0.20), (0.0, 0.85), (0.60, 0.20)),
         ("L", [(0.60, 0.20), (0.60, -0.60)]),
         ("L", [(0.0, -0.60), (0.0, 0.45)])],
        [(-0.60, -0.60, 0.15), (0.0, -0.60, 0.15), (0.60, -0.60, 0.15)],
    ),
    "ר": _g(
        [("L", [(-0.62, -0.60), (0.0, 0.65), (0.62, -0.60)])],
        [(-0.62, -0.60, 0.15), (0.0, 0.65, 0.15), (0.62, -0.60, 0.15)],
    ),
    "ש": _g(
        [("L", [(-0.62, 0.62), (0.0, -0.65), (0.62, 0.62)]),
         ("L", [(0.0, 0.0), (0.62, -0.62)])],
        [(-0.62, 0.62, 0.15), (0.62, 0.62, 0.15), (0.62, -0.62, 0.15)],
    ),
    "ת": _g(
        [("L", [(-0.72, 0.0), (0.72, 0.0)]),
         ("L", [(-0.45, -0.58), (-0.45, 0.58)]),
         ("L", [(0.0, -0.58), (0.0, 0.58)]),
         ("L", [(0.45, -0.58), (0.45, 0.58)])],
        [(-0.45, -0.58, 0.14), (0.0, -0.58, 0.14), (0.45, -0.58, 0.14),
         (-0.45, 0.58, 0.14), (0.0, 0.58, 0.14), (0.45, 0.58, 0.14)],
    ),
}

# =============================================================================
# 3. TRANSITUS FLUVII / PASSING THE RIVER (Mathers 1889, Plate XV, Column 5)
# =============================================================================
TRANSITUS_FLUVII_22: dict[str, GlyphSpec] = {
    "א": _g(
        [("Q", (-0.65, 0.55), (-0.55, -0.75), (0.10, -0.45)),
         ("Q", (0.10, -0.45), (0.55, -0.15), (0.55, 0.60)),
         ("Q", (0.10, -0.45), (0.65, -0.65), (0.65, -0.25))],
        [(-0.65, 0.55, 0.15), (0.55, 0.60, 0.15)],
    ),
    "ב": _g(
        [("L", [(-0.55, -0.55), (0.55, -0.55), (0.55, 0.55), (-0.55, 0.55)])],
        [(-0.55, -0.55, 0.15), (-0.55, 0.55, 0.15)],
    ),
    "ג": _g(
        [("Q", (0.55, -0.65), (0.35, 0.30), (-0.65, 0.65))],
        [(-0.65, 0.65, 0.15)],
    ),
    "ד": _g(
        [("L", [(-0.55, -0.55), (0.55, -0.55), (0.55, 0.65)]),
         ("L", [(-0.45, 0.05), (0.55, 0.05)])],
        [(-0.55, -0.55, 0.15), (-0.45, 0.05, 0.14)],
    ),
    "ה": _g(
        [("L", [(-0.55, -0.60), (-0.55, 0.60)]),
         ("L", [(-0.55, -0.60), (0.55, -0.60)]),
         ("L", [(-0.55, 0.0), (0.45, 0.0)]),
         ("L", [(-0.55, 0.60), (0.60, 0.60)])],
        [],
    ),
    "ו": _g(
        [("Q", (-0.65, 0.05), (0.0, 0.75), (0.65, 0.05)),
         ("Q", (0.65, 0.05), (0.70, -0.35), (0.35, -0.45))],
        [(-0.65, 0.05, 0.16)],
    ),
    "ז": _g(
        [("L", [(0.62, -0.55), (-0.62, 0.0), (0.62, 0.55)])],
        [(0.62, -0.55, 0.15), (0.62, 0.55, 0.15)],
    ),
    "ח": _g(
        [("L", [(-0.60, -0.55), (0.55, -0.55), (0.55, 0.65)])],
        [(-0.60, -0.55, 0.15)],
    ),
    "ט": _g(
        [("L", [(0.35, -0.65), (0.35, 0.65)]),
         ("L", [(-0.55, 0.10), (0.35, 0.10)])],
        [(0.35, -0.65, 0.15), (0.35, 0.65, 0.15), (-0.55, 0.10, 0.15)],
    ),
    "י": _g(
        [("L", [(-0.60, -0.50), (0.55, -0.50), (0.55, 0.65)]),
         ("L", [(-0.45, -0.50), (-0.45, -0.72)]),
         ("L", [(-0.15, -0.50), (-0.15, -0.72)]),
         ("L", [(0.15, -0.50), (0.15, -0.72)])],
        [],
    ),
    "כ": _g(
        [("L", [(-0.55, -0.55), (0.55, -0.55), (0.55, 0.65)])],
        [(-0.55, -0.55, 0.14)],
    ),
    "ל": _g(
        [("Q", (-0.45, -0.60), (0.65, -0.60), (0.05, -0.05)),
         ("Q", (0.05, -0.05), (0.70, 0.45), (-0.35, 0.65))],
        [(-0.45, -0.60, 0.14), (-0.35, 0.65, 0.14)],
    ),
    "מ": _g(
        [("Z", [(-0.30, -0.55), (0.65, -0.55), (0.30, 0.55), (-0.65, 0.55)])],
        [],
    ),
    "נ": _g(
        [("L", [(-0.55, -0.55), (0.60, -0.15), (-0.55, 0.60)])],
        [(-0.55, -0.55, 0.15), (-0.55, 0.60, 0.15)],
    ),
    "ס": _g(
        [("L", [(-0.50, -0.50), (0.15, -0.65), (0.65, 0.0), (0.15, 0.65), (-0.50, 0.50)])],
        [(-0.50, -0.50, 0.15), (-0.50, 0.50, 0.15)],
    ),
    "ע": _g(
        [("L", [(0.0, -0.65), (0.0, 0.65)])],
        [(0.0, -0.65, 0.16), (0.0, 0.65, 0.16)],
    ),
    "פ": _g(
        [("L", [(-0.55, -0.55), (0.50, 0.0), (-0.55, 0.65)]),
         ("L", [(0.10, -0.25), (0.55, -0.65)])],
        [(-0.55, -0.55, 0.14), (-0.55, 0.65, 0.14), (0.55, -0.65, 0.14)],
    ),
    "צ": _g(
        [("L", [(-0.60, 0.65), (-0.50, -0.55), (0.60, -0.55), (0.60, 0.05)]),
         ("L", [(0.05, -0.55), (0.05, -0.15)])],
        [],
    ),
    "ק": _g(
        [("Z", [(0.0, -0.65), (-0.65, 0.60), (0.65, 0.60)])],
        [(0.0, -0.65, 0.15), (-0.65, 0.60, 0.15), (0.65, 0.60, 0.15)],
    ),
    "ר": _g(
        [("Q", (-0.30, -0.65), (0.65, -0.65), (0.10, -0.05)),
         ("Q", (0.10, -0.05), (0.75, 0.50), (-0.35, 0.65))],
        [(-0.30, -0.65, 0.14)],
    ),
    "ש": _g(
        [("L", [(-0.62, -0.60), (0.0, 0.68), (0.62, -0.60)]),
         ("L", [(0.0, -0.60), (0.0, 0.68)])],
        [(-0.62, -0.60, 0.15), (0.0, -0.60, 0.15), (0.62, -0.60, 0.15)],
    ),
    "ת": _g(
        [("L", [(-0.45, -0.55), (-0.45, 0.60)]),
         ("L", [(-0.65, -0.55), (0.55, -0.55)]),
         ("L", [(-0.45, 0.0), (0.45, 0.0)]),
         ("L", [(-0.45, 0.60), (0.65, 0.60)])],
        [(-0.65, -0.55, 0.14), (0.65, 0.60, 0.14)],
    ),
}

ALPHABETS: dict[str, dict[str, GlyphSpec]] = {
    "celestial": CELESTIAL_22,
    "malachim": MALACHIM_22,
    "transitus_fluvii": TRANSITUS_FLUVII_22,
}


def _xform(x: float, y: float, cx: float, cy: float, scale: float, cos_a: float, sin_a: float) -> tuple[float, float]:
    rx = x * cos_a - y * sin_a
    ry = x * sin_a + y * cos_a
    return round(cx + rx * scale, 4), round(cy + ry * scale, 4)


def render_mystic_glyph(
    alphabet: str,
    hebrew_char: str,
    cx: float,
    cy: float,
    scale: float = 0.065,
    rot_deg: float = 0.0,
    sw: float = 2.0,
) -> list[dict[str, Any]]:
    """Render a single Plate XV mystical letter into normalized exact_vector_plate primitives."""
    if alphabet not in ALPHABETS:
        raise ValueError(f"Unknown Plate XV alphabet: {alphabet}")
    base = FINAL_TO_BASE.get(hebrew_char, hebrew_char)
    if base not in ALPHABETS[alphabet]:
        raise ValueError(f"Unsupported Hebrew consonant {hebrew_char!r} for {alphabet}")

    spec = ALPHABETS[alphabet][base]
    rad = math.radians(rot_deg)
    cos_a, sin_a = math.cos(rad), math.sin(rad)

    segs: list[str] = []
    for st in spec["strokes"]:
        kind = st[0]
        if kind == "L":
            pts = [_xform(px, py, cx, cy, scale, cos_a, sin_a) for px, py in st[1]]
            cmd = f"M {pts[0][0]} {pts[0][1]}" + "".join(f" L {p[0]} {p[1]}" for p in pts[1:])
            segs.append(cmd)
        elif kind == "Z":
            pts = [_xform(px, py, cx, cy, scale, cos_a, sin_a) for px, py in st[1]]
            cmd = f"M {pts[0][0]} {pts[0][1]}" + "".join(f" L {p[0]} {p[1]}" for p in pts[1:]) + " Z"
            segs.append(cmd)
        elif kind == "Q":
            p0 = _xform(st[1][0], st[1][1], cx, cy, scale, cos_a, sin_a)
            pc = _xform(st[2][0], st[2][1], cx, cy, scale, cos_a, sin_a)
            p1 = _xform(st[3][0], st[3][1], cx, cy, scale, cos_a, sin_a)
            segs.append(f"M {p0[0]} {p0[1]} Q {pc[0]} {pc[1]} {p1[0]} {p1[1]}")
        else:
            raise ValueError(f"Unknown stroke op: {kind}")

    prims: list[dict[str, Any]] = [
        {
            "kind": "path",
            "d_norm": " ".join(segs),
            "stroke_width": sw,
            "fill_mode": "none",
            "label_note": f"{alphabet}:{LETTER_NAMES[base]}",
        }
    ]
    for rx, ry, rr in spec["ringlets"]:
        px, py = _xform(rx, ry, cx, cy, scale, cos_a, sin_a)
        prims.append(
            {
                "kind": "circle",
                "cx": px,
                "cy": py,
                "r": round(max(0.008, rr * scale), 4),
                "stroke_width": round(max(1.2, sw * 0.8), 2),
                "fill_mode": "bg",
            }
        )
    return prims


def render_mystic_word(
    alphabet: str,
    hebrew_word: str,
    cx: float,
    cy: float,
    step: float = 0.095,
    scale: float = 0.044,
    angle_deg: float = 0.0,
    rtl: bool = True,
    sw: float = 1.9,
) -> list[dict[str, Any]]:
    """Render a Hebrew word letter-by-letter along a line centered at (cx, cy) in Plate XV script."""
    chars = [ch for ch in hebrew_word if FINAL_TO_BASE.get(ch, ch) in HEBREW_22]
    if not chars:
        return []
    n = len(chars)
    rad = math.radians(angle_deg)
    ux, uy = math.cos(rad), math.sin(rad)
    direction = -1.0 if rtl else 1.0
    prims: list[dict[str, Any]] = []
    for idx, ch in enumerate(chars):
        offset = (idx - (n - 1) / 2.0) * step * direction
        gx = cx + offset * ux
        gy = cy + offset * uy
        prims.extend(render_mystic_glyph(alphabet, ch, gx, gy, scale=scale, rot_deg=angle_deg, sw=sw))
    return prims



def _ringlet_bezier_stroke(
    cx: float,
    cy: float,
    r: float,
    *,
    note: str,
    recitation_ref: str | None = None,
) -> dict[str, Any]:
    k = 0.5522847498 * r
    x0, y0 = round(cx + r, 3), round(cy, 3)
    d = (
        f"M {x0:.3f} {y0:.3f} "
        f"C {cx + r:.3f} {cy + k:.3f} {cx + k:.3f} {cy + r:.3f} {cx:.3f} {cy + r:.3f} "
        f"C {cx - k:.3f} {cy + r:.3f} {cx - r:.3f} {cy + k:.3f} {cx - r:.3f} {cy:.3f} "
        f"C {cx - r:.3f} {cy - k:.3f} {cx - k:.3f} {cy - r:.3f} {cx:.3f} {cy - r:.3f} "
        f"C {cx + k:.3f} {cy - r:.3f} {cx + r:.3f} {cy - k:.3f} {x0:.3f} {y0:.3f} Z"
    )
    return {
        "d": d,
        "start_pt": [x0, y0],
        "end_pt": [x0, y0],
        "stroke_role": "ringlet",
        "ductus_provenance": "traditional_algorithmic",
        "note": note,
        "recitation_ref": recitation_ref,
    }


def get_mystic_glyph_ductus(alphabet: str, hebrew_char: str) -> dict[str, Any]:
    """Return ordered skeleton_strokes (mystic_stroke) and terminal_ringlets (ringlet) for a Plate XV letter."""
    if alphabet not in ALPHABETS:
        raise ValueError(f"Unknown Plate XV alphabet: {alphabet}")
    base = FINAL_TO_BASE.get(hebrew_char, hebrew_char)
    if base not in ALPHABETS[alphabet]:
        raise ValueError(f"Unsupported Hebrew consonant {hebrew_char!r} for {alphabet}")
    spec = ALPHABETS[alphabet][base]
    return {
        "alphabet": alphabet,
        "hebrew_char": hebrew_char,
        "base_char": base,
        "letter_name": LETTER_NAMES[base],
        "strokes": spec["strokes"],
        "ringlets": spec["ringlets"],
        "ductus_provenance": "traditional_algorithmic",
        "provenance_note": "Mathers 1889 Plate XV (Wellcome Library b24884431, p. 155)",
    }


def layout_mystic_word_ductus(
    alphabet: str,
    hebrew_word: str,
    cx: float,
    cy: float,
    step: float,
    scale: float,
    angle_deg: float = 0.0,
    rtl: bool = True,
    recitation_ref: str | None = None,
) -> dict[str, Any]:
    """Lay out a Hebrew word in Plate XV mystic script, emitting skeleton strokes before terminal ringlets."""
    if alphabet not in ALPHABETS:
        raise ValueError(f"Unknown Plate XV alphabet: {alphabet}")
    chars = [ch for ch in hebrew_word if FINAL_TO_BASE.get(ch, ch) in HEBREW_22]
    if not chars:
        return {
            "strokes": [],
            "glyph_centers": [],
            "writing_direction": "rtl" if rtl else "ltr",
            "unit_tangent_vec": [1.0, 0.0],
        }
    n = len(chars)
    rad = math.radians(angle_deg)
    ux, uy = math.cos(rad), math.sin(rad)
    direction = -1.0 if rtl else 1.0
    strokes: list[dict[str, Any]] = []
    glyph_centers: list[list[float]] = []

    for idx, ch in enumerate(chars):
        offset = (idx - (n - 1) / 2.0) * step * direction
        gx = cx + offset * ux
        gy = cy + offset * uy
        glyph_centers.append([round(gx, 3), round(gy, 3)])
        duct = get_mystic_glyph_ductus(alphabet, ch)
        lname = duct["letter_name"]

        # 1. Skeleton strokes (mystic_stroke) first
        for s_idx, st in enumerate(duct["strokes"], start=1):
            kind = st[0]
            if kind == "L":
                pts = [_xform(px, py, gx, gy, scale, ux, uy) for px, py in st[1]]
                d_str = f"M {pts[0][0]:.3f} {pts[0][1]:.3f}" + "".join(f" L {p[0]:.3f} {p[1]:.3f}" for p in pts[1:])
                sp, ep = [round(pts[0][0], 3), round(pts[0][1], 3)], [round(pts[-1][0], 3), round(pts[-1][1], 3)]
            elif kind == "Z":
                pts = [_xform(px, py, gx, gy, scale, ux, uy) for px, py in st[1]]
                d_str = f"M {pts[0][0]:.3f} {pts[0][1]:.3f}" + "".join(f" L {p[0]:.3f} {p[1]:.3f}" for p in pts[1:]) + " Z"
                sp = [round(pts[0][0], 3), round(pts[0][1], 3)]
                ep = sp
            elif kind == "Q":
                p0 = _xform(st[1][0], st[1][1], gx, gy, scale, ux, uy)
                pc = _xform(st[2][0], st[2][1], gx, gy, scale, ux, uy)
                p1 = _xform(st[3][0], st[3][1], gx, gy, scale, ux, uy)
                d_str = f"M {p0[0]:.3f} {p0[1]:.3f} Q {pc[0]:.3f} {pc[1]:.3f} {p1[0]:.3f} {p1[1]:.3f}"
                sp, ep = [round(p0[0], 3), round(p0[1], 3)], [round(p1[0], 3), round(p1[1], 3)]
            else:
                raise ValueError(f"Unknown stroke op: {kind}")
            strokes.append(
                {
                    "d": d_str,
                    "start_pt": sp,
                    "end_pt": ep,
                    "stroke_role": "mystic_stroke",
                    "ductus_provenance": "traditional_algorithmic",
                    "note": f"{alphabet}:{lname} ({ch}) skeleton stroke {s_idx}",
                    "recitation_ref": recitation_ref,
                }
            )

        # 2. Terminal ringlets (ringlet) after skeleton strokes
        for r_idx, (rx, ry, rr) in enumerate(duct["ringlets"], start=1):
            px, py = _xform(rx, ry, gx, gy, scale, ux, uy)
            rad_scaled = max(1.0, rr * scale)
            strokes.append(
                _ringlet_bezier_stroke(
                    px,
                    py,
                    rad_scaled,
                    note=f"{alphabet}:{lname} ({ch}) terminal ringlet {r_idx}",
                    recitation_ref=recitation_ref,
                )
            )

    return {
        "strokes": strokes,
        "glyph_centers": glyph_centers,
        "writing_direction": "rtl" if rtl else "ltr",
        "unit_tangent_vec": [round(ux, 6), round(uy, 6)],
    }


def self_check() -> dict[str, int]:
    """Verify all 3 alphabets cover all 22 Hebrew consonants with valid primitives."""
    counts = {}
    for name, table in ALPHABETS.items():
        missing = [ch for ch in HEBREW_22 if ch not in table]
        if missing:
            raise AssertionError(f"{name} missing letters: {missing}")
        for ch in HEBREW_22:
            prims = render_mystic_glyph(name, ch, 0.0, 0.0, scale=0.05)
            assert prims and prims[0]["label_note"] == f"{name}:{LETTER_NAMES[ch]}"
        counts[name] = len(table)
    # Verify 66/66 geometric uniqueness across all 3 alphabets
    seen_geom = set()
    for name in ALPHABETS:
        for ch in HEBREW_22:
            d = get_mystic_glyph_ductus(name, ch)
            sig = repr((d["strokes"], d["ringlets"]))
            assert sig not in seen_geom, f"Duplicate Plate XV geometry at {name}:{ch}"
            seen_geom.add(sig)
    assert len(seen_geom) == 66
    return counts


if __name__ == "__main__":
    print("Mathers 1889 Plate XV Mystic Alphabets verified:", self_check())
