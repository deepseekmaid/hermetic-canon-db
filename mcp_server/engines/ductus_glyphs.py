"""Pure-Python Single-Line Centerline Ductus Glyph Library (Wave 4A/4B/4C / v4.0.3).

Three zero-dependency centerline ductus font sets in normalized local coordinates
x in [0.10, 0.90], y in [0.05, 0.95] (SVG Y-down: y=0 top, y=1 bottom):

1. Runic 50-glyph Ductus (Elder Futhark + Younger Long-Branch & Short-Twig + Anglo-Saxon 29 + '᛬'):
   - Explicit split into `main_staves` (strictly top-to-bottom y2 > y1) and `twigs`.
   - Supports `twig_ductus_mode`: 'converging_downcut' (default, y2 >= y1) and 'outward_branch'.
   - Supports `mirror_x=True` for historical RTL / boustrophedon lines.
2. Hebrew Ktav Ashuri (STAM) 27-letter Ductus (22 base + 5 sofit finals):
   - Strict Hilchot STAM stroke directions (horizontals x2 > x1, verticals y2 > y1).
   - `layout_hebrew_stam_word()` enforces logical RTL Kesidran order and Mukaf Gvil clearance.
3. Hershey-style Single-Line Latin / Greek / Digits Ductus (Public Domain, Hershey 1967 tradition):
   - Covers A-Z, a-z, 0-9, punctuation .,:;!?-+/*()[], Greek ω/Ω, and ligatures Æ/æ.
"""
from __future__ import annotations

import argparse
import math
from typing import Any

try:
    from mcp_server.engines.mystic_alphabets_plate15 import get_mystic_glyph_ductus, layout_mystic_word_ductus
except ImportError:  # pragma: no cover
    from mcp_server.engines.mystic_alphabets_plate15 import get_mystic_glyph_ductus, layout_mystic_word_ductus

# =============================================================================
# 1. RUNIC 50-GLYPH CENTERLINE DUCTUS (49 runes + U+16EC '᛬')
# =============================================================================
# Each stroke is a tuple of points ((x0, y0), (x1, y1), ...) representing a single
# continuous polyline in normalized coordinates x in [0.10, 0.90], y in [0.05, 0.95].
# Twigs are stored in outward-branch orientation by default; in 'converging_downcut'
# mode, any twig segment whose end is higher than its start (y2 < y1) is reversed so
# the knife/pen always cuts downward into the stave (y2 >= y1).

REQUIRED_RUNIC_49 = "ᚠᚢᚣᚦᚨᚩᚪᚫᚬᚭᚱᚲᚳᚴᚷᚹᚺᚻᚼᚽᚾᚿᛁᛃᛄᛅᛆᛇᛈᛉᛋᛌᛏᛐᛒᛓᛖᛗᛘᛙᛚᛜᛝᛞᛟᛠᛡᛦᛧ"
REQUIRED_RUNIC_50 = REQUIRED_RUNIC_49 + "᛬"
REQUIRED_STUNGNAR_8 = "ᚤᛂᚡᛑᚵᛔᚯᛕ"
REQUIRED_RUNIC_58 = REQUIRED_RUNIC_50 + REQUIRED_STUNGNAR_8

RUNIC_DUCTUS: dict[str, dict[str, Any]] = {
    "ᚠ": {
        "name": "Fehu / Fé",
        "main_staves": [((0.30, 0.08), (0.30, 0.92))],
        "twigs": [((0.30, 0.42), (0.82, 0.12)), ((0.30, 0.68), (0.78, 0.38))],
    },
    "ᚢ": {
        "name": "Uruz / Úr",
        "main_staves": [((0.26, 0.08), (0.26, 0.92))],
        "twigs": [((0.26, 0.12), (0.74, 0.38)), ((0.74, 0.38), (0.74, 0.92))],
    },
    "ᚣ": {
        "name": "Yr (Anglo-Saxon)",
        "main_staves": [((0.24, 0.08), (0.24, 0.92)), ((0.50, 0.34), (0.50, 0.92))],
        "twigs": [((0.24, 0.12), (0.76, 0.38)), ((0.76, 0.38), (0.76, 0.92))],
    },
    "ᚦ": {
        "name": "Thurisaz / Þurs",
        "main_staves": [((0.30, 0.08), (0.30, 0.92))],
        "twigs": [((0.30, 0.26), (0.78, 0.50)), ((0.78, 0.50), (0.30, 0.74))],
    },
    "ᚨ": {
        "name": "Ansuz",
        "main_staves": [((0.30, 0.08), (0.30, 0.92))],
        "twigs": [((0.30, 0.14), (0.80, 0.40)), ((0.30, 0.42), (0.80, 0.68))],
    },
    "ᚩ": {
        "name": "Os (Anglo-Saxon)",
        "main_staves": [((0.28, 0.08), (0.28, 0.92))],
        "twigs": [
            ((0.28, 0.14), (0.78, 0.34)),
            ((0.78, 0.34), (0.64, 0.50)),
            ((0.28, 0.44), (0.78, 0.64)),
            ((0.78, 0.64), (0.64, 0.80)),
        ],
    },
    "ᚪ": {
        "name": "Ac (Anglo-Saxon)",
        "main_staves": [((0.28, 0.08), (0.28, 0.92))],
        "twigs": [
            ((0.28, 0.14), (0.78, 0.38)),
            ((0.78, 0.38), (0.62, 0.56)),
            ((0.28, 0.44), (0.78, 0.68)),
        ],
    },
    "ᚫ": {
        "name": "Aesc (Anglo-Saxon)",
        "main_staves": [((0.28, 0.08), (0.28, 0.92))],
        "twigs": [((0.28, 0.14), (0.80, 0.40)), ((0.28, 0.44), (0.80, 0.70))],
    },
    "ᚬ": {
        "name": "Óss (Younger Long-Branch)",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [((0.50, 0.22), (0.82, 0.44)), ((0.50, 0.48), (0.82, 0.70))],
    },
    "ᚭ": {
        "name": "Óss (Younger Short-Twig)",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [((0.50, 0.24), (0.78, 0.42)), ((0.50, 0.52), (0.78, 0.70))],
    },
    "ᚱ": {
        "name": "Raido / Reið",
        "main_staves": [((0.28, 0.08), (0.28, 0.92))],
        "twigs": [
            ((0.28, 0.12), (0.76, 0.34)),
            ((0.76, 0.34), (0.28, 0.54)),
            ((0.28, 0.54), (0.80, 0.92)),
        ],
    },
    "ᚲ": {
        "name": "Kenaz (Elder)",
        "main_staves": [],
        "twigs": [((0.74, 0.16), (0.28, 0.50)), ((0.28, 0.50), (0.74, 0.84))],
    },
    "ᚳ": {
        "name": "Cen (Anglo-Saxon)",
        "main_staves": [((0.30, 0.08), (0.30, 0.92))],
        "twigs": [((0.30, 0.52), (0.78, 0.22)), ((0.78, 0.22), (0.78, 0.56))],
    },
    "ᚴ": {
        "name": "Kaun (Younger)",
        "main_staves": [((0.34, 0.08), (0.34, 0.92))],
        "twigs": [((0.34, 0.46), (0.80, 0.14))],
    },
    "ᚷ": {
        "name": "Gebo / Gyfu",
        "main_staves": [],
        "twigs": [((0.20, 0.14), (0.80, 0.86)), ((0.80, 0.14), (0.20, 0.86))],
    },
    "ᚹ": {
        "name": "Wunjo / Wynn",
        "main_staves": [((0.30, 0.08), (0.30, 0.92))],
        "twigs": [((0.30, 0.12), (0.78, 0.34)), ((0.78, 0.34), (0.30, 0.56))],
    },
    "ᚺ": {
        "name": "Hagalaz (Elder)",
        "main_staves": [((0.24, 0.08), (0.24, 0.92)), ((0.76, 0.08), (0.76, 0.92))],
        "twigs": [((0.24, 0.32), (0.76, 0.68))],
    },
    "ᚻ": {
        "name": "Haegl (Anglo-Saxon)",
        "main_staves": [((0.24, 0.08), (0.24, 0.92)), ((0.76, 0.08), (0.76, 0.92))],
        "twigs": [((0.24, 0.24), (0.76, 0.52)), ((0.24, 0.48), (0.76, 0.76))],
    },
    "ᚼ": {
        "name": "Hagall (Younger Long-Branch)",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [((0.20, 0.24), (0.80, 0.76)), ((0.80, 0.24), (0.20, 0.76))],
    },
    "ᚽ": {
        "name": "Hagall (Younger Short-Twig)",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [((0.28, 0.34), (0.72, 0.66)), ((0.72, 0.34), (0.28, 0.66))],
    },
    "ᚾ": {
        "name": "Nauthiz / Nauðr",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [((0.20, 0.34), (0.80, 0.66))],
    },
    "ᚿ": {
        "name": "Nauðr (Younger Short-Twig)",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [((0.50, 0.38), (0.80, 0.58))],
    },
    "ᛁ": {
        "name": "Isa / Ís",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [],
    },
    "ᛃ": {
        "name": "Jera (Elder)",
        "main_staves": [],
        "twigs": [
            ((0.54, 0.14), (0.24, 0.42)),
            ((0.24, 0.42), (0.54, 0.64)),
            ((0.46, 0.36), (0.76, 0.58)),
            ((0.76, 0.58), (0.46, 0.86)),
        ],
    },
    "ᛄ": {
        "name": "Ger (Anglo-Saxon)",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [
            ((0.50, 0.22), (0.22, 0.50)),
            ((0.22, 0.50), (0.50, 0.78)),
            ((0.50, 0.22), (0.78, 0.50)),
            ((0.78, 0.50), (0.50, 0.78)),
        ],
    },
    "ᛅ": {
        "name": "Ár (Younger Long-Branch)",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [((0.80, 0.34), (0.20, 0.66))],
    },
    "ᛆ": {
        "name": "Ár (Younger Short-Twig)",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [((0.50, 0.42), (0.20, 0.62))],
    },
    "ᛇ": {
        "name": "Eihwaz / Eoh",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [((0.50, 0.12), (0.78, 0.36)), ((0.22, 0.64), (0.50, 0.88))],
    },
    "ᛈ": {
        "name": "Perthro / Peorð",
        "main_staves": [((0.26, 0.08), (0.26, 0.92))],
        "twigs": [
            ((0.26, 0.12), (0.76, 0.12)),
            ((0.76, 0.12), (0.56, 0.34)),
            ((0.26, 0.88), (0.76, 0.88)),
            ((0.56, 0.66), (0.76, 0.88)),
        ],
    },
    "ᛉ": {
        "name": "Algiz / Eolhx",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [((0.50, 0.44), (0.20, 0.12)), ((0.50, 0.44), (0.80, 0.12))],
    },
    "ᛋ": {
        "name": "Sowilo / Sól (Long-Branch)",
        "main_staves": [],
        "twigs": [
            ((0.28, 0.10), (0.28, 0.50)),
            ((0.28, 0.50), (0.72, 0.50)),
            ((0.72, 0.50), (0.72, 0.90)),
        ],
    },
    "ᛌ": {
        "name": "Sól (Younger Short-Twig)",
        "main_staves": [((0.50, 0.08), (0.50, 0.54))],
        "twigs": [((0.40, 0.54), (0.60, 0.54))],
    },
    "ᛏ": {
        "name": "Tiwaz / Týr (Long-Branch)",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [((0.50, 0.10), (0.20, 0.38)), ((0.50, 0.10), (0.80, 0.38))],
    },
    "ᛐ": {
        "name": "Týr (Younger Short-Twig)",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [((0.50, 0.12), (0.20, 0.40))],
    },
    "ᛒ": {
        "name": "Berkano / Bjarkan",
        "main_staves": [((0.28, 0.08), (0.28, 0.92))],
        "twigs": [
            ((0.28, 0.12), (0.74, 0.30)),
            ((0.74, 0.30), (0.28, 0.50)),
            ((0.28, 0.50), (0.74, 0.70)),
            ((0.74, 0.70), (0.28, 0.88)),
        ],
    },
    "ᛓ": {
        "name": "Bjarkan (Younger Short-Twig)",
        "main_staves": [((0.32, 0.08), (0.32, 0.92))],
        "twigs": [((0.32, 0.22), (0.76, 0.42)), ((0.32, 0.56), (0.76, 0.76))],
    },
    "ᛖ": {
        "name": "Ehwaz / Eh",
        "main_staves": [((0.24, 0.08), (0.24, 0.92)), ((0.76, 0.08), (0.76, 0.92))],
        "twigs": [((0.24, 0.16), (0.50, 0.44)), ((0.76, 0.16), (0.50, 0.44))],
    },
    "ᛗ": {
        "name": "Mannaz / Mann",
        "main_staves": [((0.24, 0.08), (0.24, 0.92)), ((0.76, 0.08), (0.76, 0.92))],
        "twigs": [((0.24, 0.12), (0.76, 0.54)), ((0.76, 0.12), (0.24, 0.54))],
    },
    "ᛘ": {
        "name": "Maðr (Younger Long-Branch)",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [((0.50, 0.42), (0.20, 0.12)), ((0.50, 0.42), (0.80, 0.12))],
    },
    "ᛙ": {
        "name": "Maðr (Younger Short-Twig)",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [((0.36, 0.20), (0.64, 0.20))],
    },
    "ᛚ": {
        "name": "Laguz / Lǫgr",
        "main_staves": [((0.32, 0.08), (0.32, 0.92))],
        "twigs": [((0.32, 0.12), (0.78, 0.40))],
    },
    "ᛜ": {
        "name": "Ingwaz (Elder)",
        "main_staves": [],
        "twigs": [
            ((0.50, 0.22), (0.76, 0.50)),
            ((0.76, 0.50), (0.50, 0.78)),
            ((0.50, 0.22), (0.24, 0.50)),
            ((0.24, 0.50), (0.50, 0.78)),
        ],
    },
    "ᛝ": {
        "name": "Ing (Anglo-Saxon)",
        "main_staves": [],
        "twigs": [
            ((0.22, 0.14), (0.78, 0.86)),
            ((0.78, 0.14), (0.22, 0.86)),
            ((0.50, 0.22), (0.74, 0.50)),
            ((0.50, 0.22), (0.26, 0.50)),
        ],
    },
    "ᛞ": {
        "name": "Dagaz / Daeg",
        "main_staves": [((0.24, 0.08), (0.24, 0.92)), ((0.76, 0.08), (0.76, 0.92))],
        "twigs": [((0.24, 0.12), (0.76, 0.88)), ((0.76, 0.12), (0.24, 0.88))],
    },
    "ᛟ": {
        "name": "Othala / Ethel",
        "main_staves": [],
        "twigs": [
            ((0.50, 0.10), (0.76, 0.40)),
            ((0.76, 0.40), (0.24, 0.90)),
            ((0.50, 0.10), (0.24, 0.40)),
            ((0.24, 0.40), (0.76, 0.90)),
        ],
    },
    "ᛠ": {
        "name": "Ear (Anglo-Saxon)",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [
            ((0.50, 0.10), (0.20, 0.34)),
            ((0.20, 0.34), (0.20, 0.62)),
            ((0.50, 0.10), (0.80, 0.34)),
            ((0.80, 0.34), (0.80, 0.62)),
        ],
    },
    "ᛡ": {
        "name": "Ior (Anglo-Saxon)",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [((0.24, 0.30), (0.76, 0.70)), ((0.76, 0.30), (0.24, 0.70))],
    },
    "ᛦ": {
        "name": "Ýr (Younger Long-Branch)",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [((0.50, 0.56), (0.20, 0.88)), ((0.50, 0.56), (0.80, 0.88))],
    },
    "ᛧ": {
        "name": "Ýr (Younger Short-Twig)",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [((0.36, 0.80), (0.64, 0.80))],
    },
    "᛬": {
        "name": "Runic Multiple Punctuation",
        "main_staves": [],
        "twigs": [((0.50, 0.34), (0.50, 0.38)), ((0.50, 0.62), (0.50, 0.66))],
    },
    # Wave 6B: 8 Medieval Dotted Runes (Stungnar Rúnir) with explicit stung_dots
    "ᚤ": {
        "name": "Stunginn Úr (Medieval y)",
        "main_staves": [((0.26, 0.08), (0.26, 0.92))],
        "twigs": [((0.26, 0.12), (0.74, 0.38)), ((0.74, 0.38), (0.74, 0.92))],
        "stung_dots": [(0.50, 0.56)],
    },
    "ᛂ": {
        "name": "Stunginn Íss (Medieval e)",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [],
        "stung_dots": [(0.50, 0.50)],
    },
    "ᚡ": {
        "name": "Stungit Fé (Medieval v)",
        "main_staves": [((0.30, 0.08), (0.30, 0.92))],
        "twigs": [((0.30, 0.42), (0.82, 0.12)), ((0.30, 0.68), (0.78, 0.38))],
        "stung_dots": [(0.54, 0.40)],
    },
    "ᛑ": {
        "name": "Stunginn Týr (Medieval d)",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [((0.50, 0.10), (0.20, 0.38)), ((0.50, 0.10), (0.80, 0.38))],
        "stung_dots": [(0.50, 0.54)],
    },
    "ᚵ": {
        "name": "Stunginn Kaun (Medieval g)",
        "main_staves": [((0.34, 0.08), (0.34, 0.92))],
        "twigs": [((0.34, 0.46), (0.80, 0.14))],
        "stung_dots": [(0.58, 0.24)],
    },
    "ᛔ": {
        "name": "Stunginn Bjarkan (Medieval p)",
        "main_staves": [((0.28, 0.08), (0.28, 0.92))],
        "twigs": [
            ((0.28, 0.12), (0.74, 0.30)),
            ((0.74, 0.30), (0.28, 0.50)),
            ((0.28, 0.50), (0.74, 0.70)),
            ((0.74, 0.70), (0.28, 0.88)),
        ],
        "stung_dots": [(0.48, 0.31), (0.48, 0.69)],
    },
    "ᚯ": {
        "name": "Ø-Rune (Medieval ø/ö/œ)",
        "main_staves": [((0.30, 0.08), (0.30, 0.92))],
        "twigs": [((0.30, 0.20), (0.78, 0.44)), ((0.30, 0.48), (0.78, 0.72))],
        "stung_dots": [(0.52, 0.46)],
    },
    "ᛕ": {
        "name": "Open-P Bjarkan (Medieval open p)",
        "main_staves": [((0.50, 0.08), (0.50, 0.92))],
        "twigs": [
            ((0.50, 0.30), (0.22, 0.12)),
            ((0.22, 0.12), (0.22, 0.36)),
            ((0.50, 0.30), (0.78, 0.12)),
            ((0.78, 0.12), (0.78, 0.36)),
            ((0.50, 0.70), (0.22, 0.88)),
            ((0.50, 0.70), (0.78, 0.88)),
        ],
        "stung_dots": [(0.50, 0.50)],
    },
}


def get_rune_ductus(
    ch: str,
    twig_ductus_mode: str = "converging_downcut",
    mirror_x: bool = False,
) -> dict[str, Any]:
    """Return normalized main_staves, twigs, and stung_dots for a rune in the requested ductus mode."""
    if ch not in RUNIC_DUCTUS:
        raise ValueError(f"Unsupported runic character in 58-glyph ductus library: {ch!r}")
    if twig_ductus_mode not in ("converging_downcut", "outward_branch"):
        raise ValueError(f"Unsupported twig_ductus_mode: {twig_ductus_mode!r}")

    spec = RUNIC_DUCTUS[ch]

    def _xform_pt(pt: tuple[float, float]) -> tuple[float, float]:
        x, y = float(pt[0]), float(pt[1])
        return (round(1.0 - x, 4), round(y, 4)) if mirror_x else (round(x, 4), round(y, 4))

    staves = [(_xform_pt(seg[0]), _xform_pt(seg[1])) for seg in spec["main_staves"]]
    twigs: list[tuple[tuple[float, float], tuple[float, float]]] = []
    for seg in spec["twigs"]:
        p0, p1 = _xform_pt(seg[0]), _xform_pt(seg[1])
        if twig_ductus_mode == "converging_downcut" and p1[1] < p0[1]:
            p0, p1 = p1, p0
        twigs.append((p0, p1))
    stung_dots = [_xform_pt(pt) for pt in spec.get("stung_dots", [])]

    return {
        "char": ch,
        "name": spec["name"],
        "main_staves": staves,
        "twigs": twigs,
        "stung_dots": stung_dots,
        "twig_ductus_mode": twig_ductus_mode,
        "mirror_x": mirror_x,
    }


def rune_has_shared_vertical_stave(ch: str) -> bool:
    """Return True if the rune has a single primary vertical stave suitable for historical ligature sharing."""
    spec = RUNIC_DUCTUS.get(ch)
    return bool(spec and len(spec["main_staves"]) == 1)


# =============================================================================
# 2. HEBREW KTAV ASHURI (STAM) 27-LETTER SINGLE-LINE DUCTUS
# =============================================================================
# Each stroke is (role, (x1, y1), (x2, y2)):
#   - hebrew_horizontal: strictly x2 > x1
#   - hebrew_vertical:   strictly y2 > y1
#   - hebrew_diagonal:   diagonal stroke in STAM scribal direction
# Coordinates lie within x in [0.16, 0.84], y in [0.10, 0.94] (regular letters y <= 0.80,
# 5 sofit finals ך ם ן ף ץ descend to y = 0.94 where traditional).

REQUIRED_HEBREW_27 = "אבגדהוזחטיךכלםמןנסעףפץצקרשת"

HEBREW_STAM_DUCTUS: dict[str, list[tuple[str, tuple[float, float], tuple[float, float]]]] = {
    "א": [
        ("hebrew_diagonal", (0.20, 0.14), (0.80, 0.78)),
        ("hebrew_diagonal", (0.76, 0.14), (0.54, 0.44)),
        ("hebrew_diagonal", (0.44, 0.48), (0.22, 0.78)),
    ],
    "ב": [
        ("hebrew_horizontal", (0.22, 0.16), (0.76, 0.16)),
        ("hebrew_vertical", (0.74, 0.16), (0.74, 0.78)),
        ("hebrew_horizontal", (0.18, 0.78), (0.82, 0.78)),
    ],
    "ג": [
        ("hebrew_horizontal", (0.28, 0.16), (0.64, 0.16)),
        ("hebrew_vertical", (0.62, 0.16), (0.62, 0.78)),
        ("hebrew_diagonal", (0.62, 0.56), (0.28, 0.78)),
    ],
    "ד": [
        ("hebrew_horizontal", (0.20, 0.16), (0.82, 0.16)),
        ("hebrew_vertical", (0.72, 0.16), (0.72, 0.78)),
    ],
    "ה": [
        ("hebrew_horizontal", (0.20, 0.16), (0.78, 0.16)),
        ("hebrew_vertical", (0.76, 0.16), (0.76, 0.78)),
        ("hebrew_vertical", (0.24, 0.34), (0.24, 0.78)),
    ],
    "ו": [
        ("hebrew_horizontal", (0.40, 0.16), (0.56, 0.16)),
        ("hebrew_vertical", (0.54, 0.16), (0.54, 0.78)),
    ],
    "ז": [
        ("hebrew_horizontal", (0.30, 0.16), (0.70, 0.16)),
        ("hebrew_vertical", (0.50, 0.16), (0.50, 0.78)),
    ],
    "ח": [
        ("hebrew_horizontal", (0.22, 0.16), (0.78, 0.16)),
        ("hebrew_vertical", (0.76, 0.16), (0.76, 0.78)),
        ("hebrew_vertical", (0.24, 0.16), (0.24, 0.78)),
    ],
    "ט": [
        ("hebrew_vertical", (0.24, 0.16), (0.24, 0.76)),
        ("hebrew_horizontal", (0.24, 0.76), (0.76, 0.76)),
        ("hebrew_vertical", (0.76, 0.20), (0.76, 0.76)),
        ("hebrew_horizontal", (0.54, 0.20), (0.76, 0.20)),
    ],
    "י": [
        ("hebrew_horizontal", (0.38, 0.16), (0.62, 0.16)),
        ("hebrew_vertical", (0.60, 0.16), (0.60, 0.42)),
    ],
    "ך": [
        ("hebrew_horizontal", (0.22, 0.16), (0.78, 0.16)),
        ("hebrew_vertical", (0.76, 0.16), (0.76, 0.94)),
    ],
    "כ": [
        ("hebrew_horizontal", (0.24, 0.16), (0.76, 0.16)),
        ("hebrew_vertical", (0.76, 0.16), (0.76, 0.78)),
        ("hebrew_horizontal", (0.24, 0.78), (0.76, 0.78)),
    ],
    "ל": [
        ("hebrew_vertical", (0.30, 0.06), (0.30, 0.28)),
        ("hebrew_horizontal", (0.26, 0.28), (0.76, 0.28)),
        ("hebrew_diagonal", (0.76, 0.28), (0.36, 0.78)),
    ],
    "ם": [
        ("hebrew_horizontal", (0.22, 0.16), (0.78, 0.16)),
        ("hebrew_vertical", (0.76, 0.16), (0.76, 0.80)),
        ("hebrew_vertical", (0.24, 0.16), (0.24, 0.80)),
        ("hebrew_horizontal", (0.24, 0.80), (0.76, 0.80)),
    ],
    "מ": [
        ("hebrew_horizontal", (0.28, 0.16), (0.78, 0.16)),
        ("hebrew_vertical", (0.76, 0.16), (0.76, 0.78)),
        ("hebrew_diagonal", (0.38, 0.16), (0.22, 0.78)),
        ("hebrew_horizontal", (0.42, 0.78), (0.76, 0.78)),
    ],
    "ן": [
        ("hebrew_horizontal", (0.40, 0.16), (0.58, 0.16)),
        ("hebrew_vertical", (0.56, 0.16), (0.56, 0.94)),
    ],
    "נ": [
        ("hebrew_horizontal", (0.42, 0.16), (0.64, 0.16)),
        ("hebrew_vertical", (0.62, 0.16), (0.62, 0.78)),
        ("hebrew_horizontal", (0.26, 0.78), (0.66, 0.78)),
    ],
    "ס": [
        ("hebrew_horizontal", (0.24, 0.16), (0.76, 0.16)),
        ("hebrew_vertical", (0.76, 0.16), (0.76, 0.66)),
        ("hebrew_vertical", (0.24, 0.16), (0.24, 0.66)),
        ("hebrew_diagonal", (0.24, 0.66), (0.50, 0.78)),
        ("hebrew_diagonal", (0.76, 0.66), (0.50, 0.78)),
    ],
    "ע": [
        ("hebrew_diagonal", (0.74, 0.16), (0.54, 0.76)),
        ("hebrew_diagonal", (0.28, 0.16), (0.48, 0.56)),
        ("hebrew_horizontal", (0.22, 0.76), (0.60, 0.76)),
    ],
    "ף": [
        ("hebrew_horizontal", (0.24, 0.16), (0.78, 0.16)),
        ("hebrew_vertical", (0.76, 0.16), (0.76, 0.94)),
        ("hebrew_vertical", (0.24, 0.16), (0.24, 0.44)),
        ("hebrew_horizontal", (0.24, 0.44), (0.50, 0.44)),
    ],
    "פ": [
        ("hebrew_horizontal", (0.24, 0.16), (0.78, 0.16)),
        ("hebrew_vertical", (0.76, 0.16), (0.76, 0.78)),
        ("hebrew_vertical", (0.24, 0.16), (0.24, 0.44)),
        ("hebrew_horizontal", (0.24, 0.44), (0.48, 0.44)),
        ("hebrew_horizontal", (0.22, 0.78), (0.76, 0.78)),
    ],
    "ץ": [
        ("hebrew_diagonal", (0.26, 0.16), (0.64, 0.52)),
        ("hebrew_diagonal", (0.76, 0.16), (0.64, 0.52)),
        ("hebrew_vertical", (0.64, 0.52), (0.64, 0.94)),
    ],
    "צ": [
        ("hebrew_diagonal", (0.26, 0.16), (0.72, 0.76)),
        ("hebrew_diagonal", (0.76, 0.16), (0.54, 0.46)),
        ("hebrew_horizontal", (0.24, 0.76), (0.74, 0.76)),
    ],
    "ק": [
        ("hebrew_horizontal", (0.22, 0.16), (0.78, 0.16)),
        ("hebrew_vertical", (0.76, 0.16), (0.76, 0.58)),
        ("hebrew_vertical", (0.26, 0.36), (0.26, 0.92)),
    ],
    "ר": [
        ("hebrew_horizontal", (0.24, 0.16), (0.78, 0.16)),
        ("hebrew_vertical", (0.76, 0.16), (0.76, 0.78)),
    ],
    "ש": [
        ("hebrew_vertical", (0.20, 0.16), (0.20, 0.76)),
        ("hebrew_vertical", (0.50, 0.16), (0.50, 0.76)),
        ("hebrew_vertical", (0.80, 0.16), (0.80, 0.76)),
        ("hebrew_horizontal", (0.20, 0.76), (0.80, 0.76)),
    ],
    "ת": [
        ("hebrew_horizontal", (0.24, 0.16), (0.78, 0.16)),
        ("hebrew_vertical", (0.76, 0.16), (0.76, 0.78)),
        ("hebrew_vertical", (0.28, 0.16), (0.28, 0.78)),
        ("hebrew_horizontal", (0.16, 0.78), (0.28, 0.78)),
    ],
}


HEBREW_SEPARATOR_DUCTUS: dict[str, list[tuple[str, tuple[float, float], tuple[float, float]]]] = {
    "·": [
        ("hebrew_diagonal", (0.50, 0.44), (0.56, 0.50)),
        ("hebrew_diagonal", (0.56, 0.50), (0.50, 0.56)),
        ("hebrew_diagonal", (0.50, 0.56), (0.44, 0.50)),
        ("hebrew_diagonal", (0.44, 0.50), (0.50, 0.44)),
    ],
    "✦": [
        ("hebrew_diagonal", (0.50, 0.34), (0.66, 0.50)),
        ("hebrew_diagonal", (0.66, 0.50), (0.50, 0.66)),
        ("hebrew_diagonal", (0.50, 0.66), (0.34, 0.50)),
        ("hebrew_diagonal", (0.34, 0.50), (0.50, 0.34)),
    ],
}


def _validate_positive_finite(val: Any, name: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{name} must be a positive finite number, got {val!r}")
    f = float(val)
    if not math.isfinite(f) or f <= 0.0:
        raise ValueError(f"{name} must be > 0 and finite, got {val!r}")
    return f


def layout_hebrew_stam_word(
    word: str,
    cx: float,
    cy: float,
    font_size: float,
    angle_deg: float = 0.0,
    stroke_width: float | None = None,
    letter_spacing_factor: float = 1.18,
) -> dict[str, Any]:
    """Layout a Hebrew consonant word in logical RTL Kesidran order with Mukaf Gvil check.

    - Logical letter order (index 0 .. len-1) advances along -tangent = (-cos(angle), -sin(angle)).
    - Enforces Mukaf Gvil: minimum horizontal skeleton gap between adjacent letters > stroke_width.
    """
    chars = [ch for ch in word if not ch.isspace()]
    if not chars:
        raise ValueError("Hebrew STAM word must contain at least one consonant.")
    unsupported = [ch for ch in chars if ch not in HEBREW_STAM_DUCTUS and ch not in HEBREW_SEPARATOR_DUCTUS]
    if unsupported:
        raise ValueError(f"Unsupported Hebrew characters in STAM ductus library: {unsupported}")

    fs = _validate_positive_finite(font_size, "font_size")
    lsf = _validate_positive_finite(letter_spacing_factor, "letter_spacing_factor")
    if lsf < 0.70:
        raise ValueError(f"letter_spacing_factor={lsf} < 0.70 violates Mukaf Gvil separation")
    sw = _validate_positive_finite(stroke_width, "stroke_width") if stroke_width is not None else max(0.8, 0.08 * fs)
    pitch = fs * lsf

    rad = math.radians(float(angle_deg))
    tx, ty = math.cos(rad), math.sin(rad)
    nx, ny = -ty, tx  # local down vector when angle_deg == 0 is (0, +1)

    n = len(chars)
    # In local word coordinates (u along +tangent, v along +down):
    # Letter 0 (logical first, rightmost in RTL) is at u = +((n-1)/2)*pitch,
    # Letter i is at u_i = ((n-1)/2 - i) * pitch.
    local_extents: list[tuple[float, float]] = []
    glyph_centers: list[list[float]] = []
    strokes_out: list[dict[str, Any]] = []

    for i, ch in enumerate(chars):
        u_center = ((n - 1) * 0.5 - i) * pitch
        gx = cx + u_center * tx
        gy = cy + u_center * ty
        glyph_centers.append([round(gx, 3), round(gy, 3)])

        min_u = float("inf")
        max_u = float("-inf")
        glyph_strokes = HEBREW_STAM_DUCTUS.get(ch) or HEBREW_SEPARATOR_DUCTUS[ch]
        for s_idx, (role, p0, p1) in enumerate(glyph_strokes, start=1):
            lu0 = u_center + (p0[0] - 0.5) * fs
            lv0 = (p0[1] - 0.5) * fs
            lu1 = u_center + (p1[0] - 0.5) * fs
            lv1 = (p1[1] - 0.5) * fs
            min_u = min(min_u, lu0, lu1)
            max_u = max(max_u, lu0, lu1)

            wx0 = round(cx + lu0 * tx + lv0 * nx, 3)
            wy0 = round(cy + lu0 * ty + lv0 * ny, 3)
            wx1 = round(cx + lu1 * tx + lv1 * nx, 3)
            wy1 = round(cy + lu1 * ty + lv1 * ny, 3)
            strokes_out.append(
                {
                    "char": ch,
                    "char_index": i,
                    "stroke_index": s_idx,
                    "d": f"M {wx0:.3f} {wy0:.3f} L {wx1:.3f} {wy1:.3f}",
                    "start_pt": [wx0, wy0],
                    "end_pt": [wx1, wy1],
                    "stroke_role": role,
                    "ductus_provenance": "attested_scribal_epigraphic",
                    "note": f"STAM {ch} (#{i+1} RTL) stroke {s_idx} ({role})",
                    "recitation_ref": None,
                }
            )
        local_extents.append((min_u, max_u))

    # Mukaf Gvil check: letter i is to the right of letter i+1 along u,
    # so clearance = min_u(i) - max_u(i+1) must be strictly > stroke_width.
    min_clearance = float("inf")
    for i in range(n - 1):
        gap = local_extents[i][0] - local_extents[i + 1][1]
        min_clearance = min(min_clearance, gap)
        if gap <= sw:
            raise ValueError(
                f"Mukaf Gvil clearance violated between '{chars[i]}' and '{chars[i+1]}': "
                f"skeleton gap {gap:.3f} <= stroke_width {sw:.3f}"
            )

    return {
        "word": "".join(chars),
        "writing_direction": "rtl",
        "unit_tangent_vec": [round(tx, 6), round(ty, 6)],
        "glyph_centers": glyph_centers,
        "strokes": strokes_out,
        "stroke_width": sw,
        "min_clearance": round(min_clearance, 4) if n > 1 else None,
    }


# =============================================================================
# 3. HERSHEY-STYLE SINGLE-LINE LATIN / GREEK / DIGITS DUCTUS (Public Domain)
# =============================================================================
# Each glyph is a list of polylines, where each polyline is a tuple of (x, y)
# points in normalized coordinates x in [0.10, 0.90], y in [0.05, 0.95].

HERSHEY_SINGLE_LINE: dict[str, list[tuple[tuple[float, float], ...]]] = {
    " ": [],
    # Uppercase A-Z
    "A": [((0.16, 0.90), (0.50, 0.10), (0.84, 0.90)), ((0.28, 0.62), (0.72, 0.62))],
    "B": [((0.22, 0.10), (0.22, 0.90)), ((0.22, 0.10), (0.64, 0.10), (0.78, 0.22), (0.78, 0.38), (0.64, 0.48), (0.22, 0.48)), ((0.64, 0.48), (0.82, 0.60), (0.82, 0.78), (0.66, 0.90), (0.22, 0.90))],
    "C": [((0.82, 0.26), (0.68, 0.10), (0.38, 0.10), (0.20, 0.30), (0.20, 0.70), (0.38, 0.90), (0.68, 0.90), (0.82, 0.74))],
    "D": [((0.22, 0.10), (0.22, 0.90)), ((0.22, 0.10), (0.58, 0.10), (0.80, 0.30), (0.80, 0.70), (0.58, 0.90), (0.22, 0.90))],
    "E": [((0.22, 0.10), (0.22, 0.90)), ((0.22, 0.10), (0.80, 0.10)), ((0.22, 0.50), (0.68, 0.50)), ((0.22, 0.90), (0.80, 0.90))],
    "F": [((0.22, 0.10), (0.22, 0.90)), ((0.22, 0.10), (0.80, 0.10)), ((0.22, 0.50), (0.68, 0.50))],
    "G": [((0.82, 0.24), (0.66, 0.10), (0.36, 0.10), (0.20, 0.30), (0.20, 0.70), (0.36, 0.90), (0.68, 0.90), (0.82, 0.74), (0.82, 0.52), (0.54, 0.52))],
    "H": [((0.22, 0.10), (0.22, 0.90)), ((0.78, 0.10), (0.78, 0.90)), ((0.22, 0.50), (0.78, 0.50))],
    "I": [((0.32, 0.10), (0.68, 0.10)), ((0.50, 0.10), (0.50, 0.90)), ((0.32, 0.90), (0.68, 0.90))],
    "J": [((0.32, 0.10), (0.72, 0.10)), ((0.64, 0.10), (0.64, 0.72), (0.48, 0.90), (0.30, 0.90), (0.18, 0.76))],
    "K": [((0.22, 0.10), (0.22, 0.90)), ((0.78, 0.10), (0.22, 0.56)), ((0.40, 0.42), (0.80, 0.90))],
    "L": [((0.24, 0.10), (0.24, 0.90), (0.80, 0.90))],
    "M": [((0.18, 0.90), (0.18, 0.10), (0.50, 0.56), (0.82, 0.10), (0.82, 0.90))],
    "N": [((0.22, 0.90), (0.22, 0.10), (0.78, 0.90), (0.78, 0.10))],
    "O": [((0.50, 0.10), (0.74, 0.22), (0.82, 0.50), (0.74, 0.78), (0.50, 0.90), (0.26, 0.78), (0.18, 0.50), (0.26, 0.22), (0.50, 0.10))],
    "P": [((0.22, 0.10), (0.22, 0.90)), ((0.22, 0.10), (0.66, 0.10), (0.80, 0.24), (0.80, 0.42), (0.66, 0.54), (0.22, 0.54))],
    "Q": [((0.50, 0.10), (0.74, 0.22), (0.82, 0.50), (0.74, 0.78), (0.50, 0.90), (0.26, 0.78), (0.18, 0.50), (0.26, 0.22), (0.50, 0.10)), ((0.58, 0.68), (0.84, 0.92))],
    "R": [((0.22, 0.10), (0.22, 0.90)), ((0.22, 0.10), (0.66, 0.10), (0.80, 0.24), (0.80, 0.40), (0.66, 0.52), (0.22, 0.52)), ((0.52, 0.52), (0.82, 0.90))],
    "S": [((0.78, 0.22), (0.64, 0.10), (0.36, 0.10), (0.22, 0.24), (0.22, 0.38), (0.38, 0.48), (0.64, 0.54), (0.80, 0.66), (0.80, 0.78), (0.64, 0.90), (0.34, 0.90), (0.20, 0.78))],
    "T": [((0.18, 0.10), (0.82, 0.10)), ((0.50, 0.10), (0.50, 0.90))],
    "U": [((0.22, 0.10), (0.22, 0.72), (0.38, 0.90), (0.62, 0.90), (0.78, 0.72), (0.78, 0.10))],
    "V": [((0.18, 0.10), (0.50, 0.90), (0.82, 0.10))],
    "W": [((0.14, 0.10), (0.30, 0.90), (0.50, 0.46), (0.70, 0.90), (0.86, 0.10))],
    "X": [((0.20, 0.10), (0.80, 0.90)), ((0.80, 0.10), (0.20, 0.90))],
    "Y": [((0.18, 0.10), (0.50, 0.50), (0.82, 0.10)), ((0.50, 0.50), (0.50, 0.90))],
    "Z": [((0.20, 0.10), (0.80, 0.10), (0.20, 0.90), (0.80, 0.90))],
    # Lowercase a-z
    "a": [((0.26, 0.44), (0.44, 0.36), (0.68, 0.36), (0.76, 0.48), (0.76, 0.90)), ((0.76, 0.60), (0.34, 0.60), (0.22, 0.72), (0.22, 0.82), (0.36, 0.90), (0.64, 0.90), (0.76, 0.78))],
    "b": [((0.24, 0.10), (0.24, 0.90)), ((0.24, 0.50), (0.42, 0.36), (0.66, 0.36), (0.80, 0.54), (0.80, 0.74), (0.66, 0.90), (0.42, 0.90), (0.24, 0.76))],
    "c": [((0.78, 0.48), (0.64, 0.36), (0.38, 0.36), (0.22, 0.52), (0.22, 0.74), (0.38, 0.90), (0.64, 0.90), (0.78, 0.78))],
    "d": [((0.76, 0.10), (0.76, 0.90)), ((0.76, 0.50), (0.58, 0.36), (0.34, 0.36), (0.20, 0.54), (0.20, 0.74), (0.34, 0.90), (0.58, 0.90), (0.76, 0.76))],
    "e": [((0.22, 0.62), (0.78, 0.62), (0.78, 0.50), (0.64, 0.36), (0.38, 0.36), (0.22, 0.52), (0.22, 0.76), (0.38, 0.90), (0.72, 0.90))],
    "f": [((0.72, 0.14), (0.56, 0.10), (0.42, 0.22), (0.42, 0.90)), ((0.24, 0.42), (0.68, 0.42))],
    "g": [((0.76, 0.36), (0.76, 0.86), (0.60, 0.95), (0.32, 0.95)), ((0.76, 0.48), (0.58, 0.36), (0.34, 0.36), (0.22, 0.52), (0.22, 0.68), (0.34, 0.80), (0.58, 0.80), (0.76, 0.68))],
    "h": [((0.24, 0.10), (0.24, 0.90)), ((0.24, 0.52), (0.42, 0.36), (0.64, 0.36), (0.76, 0.50), (0.76, 0.90))],
    "i": [((0.50, 0.16), (0.50, 0.20)), ((0.50, 0.36), (0.50, 0.90))],
    "j": [((0.58, 0.16), (0.58, 0.20)), ((0.58, 0.36), (0.58, 0.84), (0.44, 0.95), (0.28, 0.92))],
    "k": [((0.24, 0.10), (0.24, 0.90)), ((0.74, 0.36), (0.24, 0.68)), ((0.44, 0.56), (0.78, 0.90))],
    "l": [((0.46, 0.10), (0.46, 0.84), (0.58, 0.90))],
    "m": [((0.16, 0.36), (0.16, 0.90)), ((0.16, 0.48), (0.30, 0.36), (0.46, 0.36), (0.50, 0.50), (0.50, 0.90)), ((0.50, 0.48), (0.64, 0.36), (0.78, 0.36), (0.84, 0.50), (0.84, 0.90))],
    "n": [((0.24, 0.36), (0.24, 0.90)), ((0.24, 0.50), (0.42, 0.36), (0.64, 0.36), (0.76, 0.50), (0.76, 0.90))],
    "o": [((0.50, 0.36), (0.72, 0.46), (0.78, 0.64), (0.72, 0.82), (0.50, 0.90), (0.28, 0.82), (0.22, 0.64), (0.28, 0.46), (0.50, 0.36))],
    "p": [((0.24, 0.36), (0.24, 0.95)), ((0.24, 0.48), (0.42, 0.36), (0.66, 0.36), (0.78, 0.52), (0.78, 0.68), (0.66, 0.82), (0.42, 0.82), (0.24, 0.70))],
    "q": [((0.76, 0.36), (0.76, 0.95)), ((0.76, 0.48), (0.58, 0.36), (0.34, 0.36), (0.22, 0.52), (0.22, 0.68), (0.34, 0.82), (0.58, 0.82), (0.76, 0.70))],
    "r": [((0.28, 0.36), (0.28, 0.90)), ((0.28, 0.54), (0.46, 0.36), (0.74, 0.36))],
    "s": [((0.74, 0.44), (0.60, 0.36), (0.36, 0.36), (0.24, 0.46), (0.26, 0.56), (0.68, 0.66), (0.76, 0.78), (0.64, 0.90), (0.36, 0.90), (0.22, 0.80))],
    "t": [((0.46, 0.14), (0.46, 0.82), (0.60, 0.90), (0.72, 0.88)), ((0.26, 0.38), (0.68, 0.38))],
    "u": [((0.24, 0.36), (0.24, 0.76), (0.38, 0.90), (0.60, 0.90), (0.76, 0.74)), ((0.76, 0.36), (0.76, 0.90))],
    "v": [((0.22, 0.36), (0.50, 0.90), (0.78, 0.36))],
    "w": [((0.16, 0.36), (0.32, 0.90), (0.50, 0.54), (0.68, 0.90), (0.84, 0.36))],
    "x": [((0.24, 0.36), (0.76, 0.90)), ((0.76, 0.36), (0.24, 0.90))],
    "y": [((0.22, 0.36), (0.50, 0.82)), ((0.78, 0.36), (0.44, 0.95), (0.26, 0.95))],
    "z": [((0.24, 0.36), (0.76, 0.36), (0.24, 0.90), (0.76, 0.90))],
    # Digits 0-9
    "0": [((0.50, 0.10), (0.74, 0.24), (0.78, 0.50), (0.74, 0.76), (0.50, 0.90), (0.26, 0.76), (0.22, 0.50), (0.26, 0.24), (0.50, 0.10)), ((0.30, 0.72), (0.70, 0.28))],
    "1": [((0.32, 0.24), (0.52, 0.10), (0.52, 0.90)), ((0.30, 0.90), (0.74, 0.90))],
    "2": [((0.22, 0.28), (0.38, 0.10), (0.66, 0.10), (0.80, 0.24), (0.80, 0.42), (0.22, 0.90), (0.82, 0.90))],
    "3": [((0.24, 0.20), (0.42, 0.10), (0.66, 0.10), (0.78, 0.24), (0.76, 0.40), (0.54, 0.48)), ((0.54, 0.48), (0.78, 0.58), (0.80, 0.76), (0.64, 0.90), (0.36, 0.90), (0.22, 0.78))],
    "4": [((0.64, 0.90), (0.64, 0.10), (0.18, 0.66), (0.82, 0.66))],
    "5": [((0.78, 0.10), (0.28, 0.10), (0.24, 0.46), (0.62, 0.44), (0.80, 0.58), (0.80, 0.76), (0.64, 0.90), (0.34, 0.90), (0.20, 0.78))],
    "6": [((0.76, 0.20), (0.58, 0.10), (0.36, 0.14), (0.22, 0.36), (0.22, 0.74), (0.38, 0.90), (0.64, 0.90), (0.80, 0.74), (0.78, 0.56), (0.60, 0.44), (0.34, 0.44), (0.22, 0.58))],
    "7": [((0.20, 0.10), (0.80, 0.10), (0.38, 0.90))],
    "8": [((0.50, 0.48), (0.28, 0.38), (0.24, 0.24), (0.38, 0.10), (0.62, 0.10), (0.76, 0.24), (0.72, 0.38), (0.50, 0.48), (0.24, 0.60), (0.22, 0.76), (0.38, 0.90), (0.62, 0.90), (0.78, 0.76), (0.76, 0.60), (0.50, 0.48))],
    "9": [((0.78, 0.42), (0.64, 0.54), (0.38, 0.54), (0.22, 0.40), (0.22, 0.24), (0.38, 0.10), (0.64, 0.10), (0.78, 0.26), (0.78, 0.70), (0.62, 0.90), (0.36, 0.90), (0.24, 0.80))],
    # Punctuation .,:;!?-+/*()[]
    ".": [((0.46, 0.86), (0.54, 0.86), (0.54, 0.92), (0.46, 0.92), (0.46, 0.86))],
    ",": [((0.52, 0.80), (0.52, 0.88), (0.42, 0.95))],
    ":": [((0.48, 0.36), (0.52, 0.36), (0.52, 0.42), (0.48, 0.42)), ((0.48, 0.78), (0.52, 0.78), (0.52, 0.84), (0.48, 0.84))],
    ";": [((0.48, 0.36), (0.52, 0.36), (0.52, 0.42), (0.48, 0.42)), ((0.52, 0.78), (0.52, 0.86), (0.42, 0.95))],
    "!": [((0.50, 0.10), (0.50, 0.68)), ((0.48, 0.84), (0.52, 0.84), (0.52, 0.90), (0.48, 0.90))],
    "?": [((0.26, 0.26), (0.40, 0.10), (0.66, 0.10), (0.78, 0.24), (0.76, 0.40), (0.50, 0.54), (0.50, 0.68)), ((0.48, 0.84), (0.52, 0.84), (0.52, 0.90), (0.48, 0.90))],
    "-": [((0.24, 0.52), (0.76, 0.52))],
    "+": [((0.50, 0.24), (0.50, 0.78)), ((0.22, 0.51), (0.78, 0.51))],
    "/": [((0.76, 0.10), (0.24, 0.90))],
    "*": [((0.50, 0.22), (0.50, 0.78)), ((0.24, 0.36), (0.76, 0.64)), ((0.76, 0.36), (0.24, 0.64))],
    "(": [((0.64, 0.08), (0.44, 0.28), (0.38, 0.50), (0.44, 0.72), (0.64, 0.92))],
    ")": [((0.36, 0.08), (0.56, 0.28), (0.62, 0.50), (0.56, 0.72), (0.36, 0.92))],
    "[": [((0.66, 0.08), (0.38, 0.08), (0.38, 0.92), (0.66, 0.92))],
    "]": [((0.34, 0.08), (0.62, 0.08), (0.62, 0.92), (0.34, 0.92))],
    # Greek omega & Old Norse ligatures Æ/æ
    "ω": [((0.20, 0.38), (0.16, 0.64), (0.24, 0.86), (0.38, 0.88), (0.50, 0.66), (0.50, 0.50)), ((0.50, 0.66), (0.62, 0.88), (0.76, 0.86), (0.84, 0.64), (0.80, 0.38))],
    "Ω": [((0.18, 0.88), (0.36, 0.88), (0.22, 0.62), (0.20, 0.36), (0.36, 0.12), (0.64, 0.12), (0.80, 0.36), (0.78, 0.62), (0.64, 0.88), (0.82, 0.88))],
    "Æ": [((0.12, 0.90), (0.46, 0.10), (0.86, 0.10)), ((0.46, 0.10), (0.46, 0.90), (0.86, 0.90)), ((0.24, 0.54), (0.78, 0.54))],
    "æ": [((0.16, 0.44), (0.32, 0.36), (0.46, 0.44), (0.46, 0.90)), ((0.46, 0.62), (0.22, 0.62), (0.14, 0.76), (0.26, 0.90), (0.46, 0.80)), ((0.46, 0.62), (0.86, 0.62), (0.86, 0.48), (0.72, 0.36), (0.54, 0.36), (0.46, 0.52), (0.46, 0.78), (0.60, 0.90), (0.84, 0.90))],
    # Extra common symbols
    "_": [((0.16, 0.90), (0.84, 0.90))],
    "=": [((0.22, 0.38), (0.78, 0.38)), ((0.22, 0.64), (0.78, 0.64))],
    "'": [((0.50, 0.12), (0.50, 0.34))],
    "&": [((0.78, 0.90), (0.28, 0.36), (0.28, 0.18), (0.46, 0.10), (0.62, 0.18), (0.58, 0.34), (0.22, 0.66), (0.24, 0.84), (0.44, 0.90), (0.76, 0.64))],
    "|": [((0.50, 0.08), (0.50, 0.92))],
    "·": [((0.50, 0.44), (0.56, 0.50), (0.50, 0.56), (0.44, 0.50), (0.50, 0.44))],
    "—": [((0.14, 0.50), (0.86, 0.50))],
}

REQUIRED_HERSHEY_CHARS = (
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "abcdefghijklmnopqrstuvwxyz"
    "0123456789"
    ".,:;!?-+/*()[]"
    "ωΩÆæ"
    "&|·—"
)


def layout_single_stroke_latin(
    text: str,
    x: float,
    y: float,
    font_size: float,
    anchor: str = "start",
    angle_deg: float = 0.0,
) -> dict[str, Any]:
    """Layout single-line Hershey-style Latin/Greek/digits text along a rotated baseline."""
    if anchor not in ("start", "middle", "end"):
        raise ValueError(f"Unsupported anchor: {anchor!r}")
    fs = _validate_positive_finite(font_size, "font_size")
    pitch = fs * 0.78
    total_w = max(0.0, (len(text) - 1) * pitch + fs * 0.72) if text else 0.0
    if anchor == "middle":
        u_start = -total_w * 0.5 + fs * 0.36
    elif anchor == "end":
        u_start = -total_w + fs * 0.36
    else:
        u_start = fs * 0.36

    rad = math.radians(float(angle_deg))
    tx, ty = math.cos(rad), math.sin(rad)
    nx, ny = -ty, tx

    strokes_out: list[dict[str, Any]] = []
    glyph_centers: list[list[float]] = []

    for idx, ch in enumerate(text):
        u_c = u_start + idx * pitch
        gx = x + u_c * tx
        gy = y + u_c * ty
        if ch != " ":
            glyph_centers.append([round(gx, 3), round(gy, 3)])
        polylines = HERSHEY_SINGLE_LINE.get(ch, HERSHEY_SINGLE_LINE.get(ch.upper(), []))
        for p_idx, poly in enumerate(polylines, start=1):
            if len(poly) < 2:
                continue
            pts_world: list[tuple[float, float]] = []
            for lx, ly in poly:
                lu = u_c + (lx - 0.5) * fs * 0.82
                lv = (ly - 0.5) * fs
                pts_world.append((round(x + lu * tx + lv * nx, 3), round(y + lu * ty + lv * ny, 3)))
            d_parts = [f"M {pts_world[0][0]:.3f} {pts_world[0][1]:.3f}"]
            for wx, wy in pts_world[1:]:
                d_parts.append(f"L {wx:.3f} {wy:.3f}")
            strokes_out.append(
                {
                    "char": ch,
                    "d": " ".join(d_parts),
                    "start_pt": [pts_world[0][0], pts_world[0][1]],
                    "end_pt": [pts_world[-1][0], pts_world[-1][1]],
                    "stroke_role": "latin_stroke",
                    "ductus_provenance": "traditional_algorithmic",
                    "note": f"Hershey single-line '{ch}' stroke {p_idx}",
                    "recitation_ref": None,
                }
            )

    return {
        "text": text,
        "writing_direction": "ltr",
        "unit_tangent_vec": [round(tx, 6), round(ty, 6)],
        "glyph_centers": glyph_centers,
        "strokes": strokes_out,
    }




# =============================================================================
# 4. ENOCHIAN 21 CANONICAL LETTERS (BL Sloane MS 3188 fol. 64, 1583-03-26)
# =============================================================================

ENOCHIAN_ALIASES: dict[str, str] = {
    "K": "C",
    "J": "I",
    "Y": "I",
    "V": "U",
    "W": "U",
}

ENOCHIAN_21_DUCTUS: dict[str, dict[str, Any]] = {
    "A": {"letter_name": "Un", "strokes": [((0.22, 0.14), (0.22, 0.88)), ((0.22, 0.14), (0.76, 0.14), (0.76, 0.48), (0.44, 0.48))]},
    "B": {"letter_name": "Pa", "strokes": [((0.24, 0.12), (0.24, 0.88)), ((0.24, 0.12), (0.76, 0.24), (0.48, 0.50), (0.78, 0.76), (0.24, 0.88))]},
    "C": {"letter_name": "Veh", "strokes": [((0.76, 0.16), (0.24, 0.16), (0.24, 0.84), (0.76, 0.84)), ((0.52, 0.36), (0.76, 0.36))]},
    "D": {"letter_name": "Gal", "strokes": [((0.20, 0.84), (0.50, 0.14), (0.80, 0.84)), ((0.30, 0.58), (0.70, 0.58)), ((0.50, 0.58), (0.50, 0.88))]},
    "E": {"letter_name": "Graph", "strokes": [((0.24, 0.14), (0.24, 0.86)), ((0.24, 0.14), (0.78, 0.14)), ((0.24, 0.50), (0.64, 0.50)), ((0.54, 0.50), (0.78, 0.86))]},
    "F": {"letter_name": "Or", "strokes": [((0.24, 0.14), (0.78, 0.14)), ((0.50, 0.14), (0.50, 0.88)), ((0.26, 0.52), (0.74, 0.52))]},
    "G": {"letter_name": "Ged", "strokes": [((0.74, 0.16), (0.34, 0.16), (0.22, 0.50), (0.34, 0.84), (0.76, 0.84), (0.76, 0.48))]},
    "H": {"letter_name": "Na-hath", "strokes": [((0.22, 0.12), (0.22, 0.88)), ((0.78, 0.12), (0.78, 0.88)), ((0.22, 0.46), (0.78, 0.46)), ((0.50, 0.46), (0.50, 0.88))]},
    "I": {"letter_name": "Gon", "strokes": [((0.50, 0.12), (0.50, 0.88)), ((0.26, 0.24), (0.50, 0.12), (0.74, 0.24))]},
    "L": {"letter_name": "Ur", "strokes": [((0.26, 0.14), (0.26, 0.86), (0.78, 0.86)), ((0.54, 0.86), (0.78, 0.62))]},
    "M": {"letter_name": "Tal", "strokes": [((0.18, 0.86), (0.18, 0.16), (0.50, 0.54), (0.82, 0.16), (0.82, 0.86)), ((0.38, 0.16), (0.62, 0.16))]},
    "N": {"letter_name": "Drux", "strokes": [((0.22, 0.86), (0.22, 0.14), (0.78, 0.86), (0.78, 0.14)), ((0.22, 0.50), (0.50, 0.50))]},
    "O": {"letter_name": "Med", "strokes": [((0.50, 0.14), (0.80, 0.50), (0.50, 0.86), (0.20, 0.50), (0.50, 0.14)), ((0.50, 0.14), (0.50, 0.40))]},
    "P": {"letter_name": "Mals", "strokes": [((0.24, 0.14), (0.24, 0.88)), ((0.24, 0.14), (0.76, 0.14), (0.76, 0.52), (0.24, 0.52))]},
    "Q": {"letter_name": "Ger", "strokes": [((0.76, 0.14), (0.24, 0.14), (0.24, 0.68), (0.76, 0.68), (0.76, 0.14)), ((0.52, 0.56), (0.82, 0.88))]},
    "R": {"letter_name": "Don", "strokes": [((0.22, 0.14), (0.22, 0.88)), ((0.22, 0.14), (0.76, 0.28), (0.22, 0.52), (0.78, 0.88))]},
    "S": {"letter_name": "Fam", "strokes": [((0.76, 0.16), (0.28, 0.16), (0.28, 0.48), (0.74, 0.54), (0.74, 0.86), (0.24, 0.86))]},
    "T": {"letter_name": "Gisg", "strokes": [((0.18, 0.16), (0.82, 0.16)), ((0.50, 0.16), (0.50, 0.88)), ((0.30, 0.88), (0.70, 0.88))]},
    "U": {"letter_name": "Van", "strokes": [((0.22, 0.14), (0.22, 0.72), (0.50, 0.88), (0.78, 0.72), (0.78, 0.14))]},
    "X": {"letter_name": "Pal", "strokes": [((0.20, 0.14), (0.80, 0.86)), ((0.80, 0.14), (0.20, 0.86)), ((0.20, 0.50), (0.80, 0.50))]},
    "Z": {"letter_name": "Ceph", "strokes": [((0.20, 0.14), (0.80, 0.14), (0.20, 0.86), (0.80, 0.86)), ((0.34, 0.50), (0.66, 0.50))]},
}


def get_enochian_ductus(ch: str) -> dict[str, Any]:
    """Return canonical BL Sloane MS 3188 fol. 64 ductus for one of the 21 Enochian letters."""
    up = ch.upper()
    canon = ENOCHIAN_ALIASES.get(up, up)
    if canon not in ENOCHIAN_21_DUCTUS:
        raise ValueError(f"Unsupported Enochian character: {ch!r}")
    spec = ENOCHIAN_21_DUCTUS[canon]
    return {
        "input_char": ch,
        "canonical_char": canon,
        "letter_name": spec["letter_name"],
        "strokes": spec["strokes"],
        "ductus_provenance": "primary_manuscript_explicit",
        "witness_id": "bl_sloane_ms_3188_dee",
        "locator": "BL Sloane MS 3188 fol. 64 (1583-03-26)",
    }


def layout_enochian_word(
    word: str,
    cx: float,
    cy: float,
    font_size: float,
    angle_deg: float = 0.0,
    writing_direction: str = "rtl",
    letter_spacing_factor: float = 1.18,
    recitation_ref: str | None = None,
) -> dict[str, Any]:
    """Lay out an Enochian word using the 21 canonical BL Sloane MS 3188 fol. 64 letters (default RTL)."""
    if writing_direction not in ("rtl", "ltr"):
        raise ValueError(f"writing_direction must be 'rtl' or 'ltr', got {writing_direction!r}")
    fs = _validate_positive_finite(font_size, "font_size")
    lsf = _validate_positive_finite(letter_spacing_factor, "letter_spacing_factor")
    chars = [ch.upper() for ch in word if ch.upper() in ENOCHIAN_21_DUCTUS or ch.upper() in ENOCHIAN_ALIASES]
    if not chars:
        return {
            "word": "",
            "writing_direction": writing_direction,
            "unit_tangent_vec": [1.0, 0.0],
            "glyph_centers": [],
            "strokes": [],
        }
    rad = math.radians(float(angle_deg))
    tx, ty = math.cos(rad), math.sin(rad)
    nx, ny = -ty, tx
    n = len(chars)
    pitch = fs * lsf
    strokes_out: list[dict[str, Any]] = []
    glyph_centers: list[list[float]] = []

    for i, ch in enumerate(chars):
        u_center = (((n - 1) * 0.5 - i) if writing_direction == "rtl" else (i - (n - 1) * 0.5)) * pitch
        gx = cx + u_center * tx
        gy = cy + u_center * ty
        glyph_centers.append([round(gx, 3), round(gy, 3)])
        duct = get_enochian_ductus(ch)
        for p_idx, poly in enumerate(duct["strokes"], start=1):
            pts_w = [
                (
                    round(cx + (u_center + (lx - 0.5) * fs) * tx + ((ly - 0.5) * fs) * nx, 3),
                    round(cy + (u_center + (lx - 0.5) * fs) * ty + ((ly - 0.5) * fs) * ny, 3),
                )
                for lx, ly in poly
            ]
            d_str = f"M {pts_w[0][0]:.3f} {pts_w[0][1]:.3f}" + "".join(f" L {px:.3f} {py:.3f}" for px, py in pts_w[1:])
            strokes_out.append(
                {
                    "char": duct["canonical_char"],
                    "letter_name": duct["letter_name"],
                    "d": d_str,
                    "start_pt": [pts_w[0][0], pts_w[0][1]],
                    "end_pt": [pts_w[-1][0], pts_w[-1][1]],
                    "stroke_role": "enochian_stroke",
                    "ductus_provenance": "primary_manuscript_explicit",
                    "note": (
                        f"Enochian {duct['canonical_char']} ({duct['letter_name']}) "
                        f"#{i+1} {writing_direction.upper()} stroke {p_idx} [bl_sloane_ms_3188_dee fol. 64]"
                    ),
                    "recitation_ref": recitation_ref,
                }
            )

    return {
        "word": "".join(chars),
        "writing_direction": writing_direction,
        "unit_tangent_vec": [round(tx, 6), round(ty, 6)],
        "glyph_centers": glyph_centers,
        "strokes": strokes_out,
    }


def _stam_x_bounds(ch: str) -> tuple[float, float]:
    segs = HEBREW_STAM_DUCTUS.get(ch) or HEBREW_SEPARATOR_DUCTUS[ch]
    xs = [p[0] for _, p0, p1 in segs for p in (p0, p1)]
    return min(xs), max(xs)


def layout_hebrew_stam_arc(
    text: str,
    cx: float,
    cy: float,
    radius: float,
    font_size: float,
    start_angle_deg: float = -90.0,
    stroke_width: float | None = None,
    max_coverage: float = 0.92,
    auto_fit: bool = True,
    letter_spacing_factor: float = 1.18,
    recitation_ref: str | None = None,
) -> dict[str, Any]:
    """Lay out Hebrew STAM text along a circular arc in logical first-to-last RTL order (CCW in SVG Y-down)."""
    rad_r = _validate_positive_finite(radius, "radius")
    fs = _validate_positive_finite(font_size, "font_size")
    lsf = _validate_positive_finite(letter_spacing_factor, "letter_spacing_factor")
    max_cov = _validate_positive_finite(max_coverage, "max_coverage")
    sw = _validate_positive_finite(stroke_width, "stroke_width") if stroke_width is not None else round(fs * 0.08, 3)

    tokens = [ch for ch in text if ch in HEBREW_STAM_DUCTUS or ch in HEBREW_SEPARATOR_DUCTUS or ch == " "]
    cleaned: list[str] = []
    for ch in tokens:
        if ch == " ":
            if cleaned and cleaned[-1] != " ":
                cleaned.append(" ")
        else:
            cleaned.append(ch)
    if cleaned and cleaned[-1] == " ":
        cleaned.pop()

    if not any(ch != " " for ch in cleaned):
        return {
            "text": "",
            "writing_direction": "counterclockwise",
            "arc_center": [round(cx, 3), round(cy, 3)],
            "unit_tangent_vec": [1.0, 0.0],
            "glyph_centers": [],
            "strokes": [],
            "arc_coverage_ratio": 0.0,
            "effective_font_size": fs,
            "min_clearance": None,
        }

    def _adv_for(ch: str, eff_fs: float) -> float:
        if ch == " ":
            return eff_fs * 0.55
        if ch in HEBREW_SEPARATOR_DUCTUS:
            return eff_fs * 0.95
        return eff_fs * lsf

    circumference = 2.0 * math.pi * rad_r
    total_arc = sum(_adv_for(ch, fs) for ch in cleaned)
    coverage = total_arc / circumference
    eff_fs = fs
    if auto_fit and coverage > max_cov and coverage > 0:
        eff_fs = round(fs * (max_cov / coverage), 3)
        if stroke_width is None:
            sw = round(eff_fs * 0.08, 3)
        total_arc = sum(_adv_for(ch, eff_fs) for ch in cleaned)
        coverage = total_arc / circumference

    total_span_rad = total_arc / rad_r
    ang_cursor = math.radians(float(start_angle_deg)) + total_span_rad * 0.5

    strokes_out: list[dict[str, Any]] = []
    glyph_centers: list[list[float]] = []
    emitted_extents: list[tuple[float, float, float]] = []
    arc_pos = 0.0

    for idx, ch in enumerate(cleaned):
        adv = _adv_for(ch, eff_fs)
        half_ang = (adv * 0.5) / rad_r
        mid_ang = ang_cursor - half_ang
        arc_pos += adv * 0.5
        if ch != " ":
            gx = cx + rad_r * math.cos(mid_ang)
            gy = cy + rad_r * math.sin(mid_ang)
            glyph_centers.append([round(gx, 3), round(gy, 3)])
            tangent_rad = mid_ang + math.pi * 0.5
            tx, ty = math.cos(tangent_rad), math.sin(tangent_rad)
            nx, ny = -ty, tx

            min_x, max_x = _stam_x_bounds(ch)
            emitted_extents.append((arc_pos, (min_x - 0.5) * eff_fs, (max_x - 0.5) * eff_fs))

            glyph_strokes = HEBREW_STAM_DUCTUS.get(ch) or HEBREW_SEPARATOR_DUCTUS[ch]
            for s_idx, (role, p0, p1) in enumerate(glyph_strokes, start=1):
                lu0, lv0 = (p0[0] - 0.5) * eff_fs, (p0[1] - 0.5) * eff_fs
                lu1, lv1 = (p1[0] - 0.5) * eff_fs, (p1[1] - 0.5) * eff_fs
                wx0 = round(gx + lu0 * tx + lv0 * nx, 3)
                wy0 = round(gy + lu0 * ty + lv0 * ny, 3)
                wx1 = round(gx + lu1 * tx + lv1 * nx, 3)
                wy1 = round(gy + lu1 * ty + lv1 * ny, 3)
                strokes_out.append(
                    {
                        "char": ch,
                        "d": f"M {wx0:.3f} {wy0:.3f} L {wx1:.3f} {wy1:.3f}",
                        "start_pt": [wx0, wy0],
                        "end_pt": [wx1, wy1],
                        "stroke_role": role,
                        "ductus_provenance": "attested_scribal_epigraphic",
                        "note": f"STAM arc '{ch}' (#{idx+1} CCW RTL) stroke {s_idx} ({role})",
                        "recitation_ref": recitation_ref,
                    }
                )
        arc_pos += adv * 0.5
        ang_cursor -= adv / rad_r

    min_clearance = float("inf")
    for i in range(len(emitted_extents) - 1):
        pos_i, min_i, _ = emitted_extents[i]
        pos_n, _, max_n = emitted_extents[i + 1]
        gap = (pos_n - pos_i) + min_i - max_n
        min_clearance = min(min_clearance, gap)
        if gap <= sw:
            raise ValueError(
                f"Mukaf Gvil arc clearance violated at glyph {i}->{i+1}: "
                f"skeleton gap {gap:.3f} <= stroke_width {sw:.3f}"
            )

    return {
        "text": "".join(cleaned),
        "writing_direction": "counterclockwise",
        "arc_center": [round(cx, 3), round(cy, 3)],
        "unit_tangent_vec": [1.0, 0.0],
        "glyph_centers": glyph_centers,
        "strokes": strokes_out,
        "arc_coverage_ratio": round(coverage, 4),
        "effective_font_size": round(eff_fs, 3),
        "stroke_width": sw,
        "min_clearance": round(min_clearance, 4) if len(emitted_extents) > 1 else None,
    }


def layout_single_stroke_latin_arc(
    text: str,
    cx: float,
    cy: float,
    radius: float,
    font_size: float,
    start_angle_deg: float = -90.0,
    max_coverage: float = 0.92,
    auto_fit: bool = True,
    letter_spacing_factor: float = 0.86,
    recitation_ref: str | None = None,
) -> dict[str, Any]:
    """Lay out single-line Hershey Latin/Greek/digits text clockwise along a circular arc."""
    rad_r = _validate_positive_finite(radius, "radius")
    fs = _validate_positive_finite(font_size, "font_size")
    lsf = _validate_positive_finite(letter_spacing_factor, "letter_spacing_factor")
    max_cov = _validate_positive_finite(max_coverage, "max_coverage")

    if not text:
        return {
            "text": "",
            "writing_direction": "clockwise",
            "arc_center": [round(cx, 3), round(cy, 3)],
            "unit_tangent_vec": [1.0, 0.0],
            "glyph_centers": [],
            "strokes": [],
            "arc_coverage_ratio": 0.0,
            "effective_font_size": fs,
        }

    def _adv_for(ch: str, eff_fs: float) -> float:
        return eff_fs * (0.48 if ch == " " else lsf)

    circumference = 2.0 * math.pi * rad_r
    total_arc = sum(_adv_for(ch, fs) for ch in text)
    coverage = total_arc / circumference
    eff_fs = fs
    if auto_fit and coverage > max_cov and coverage > 0:
        eff_fs = round(fs * (max_cov / coverage), 3)
        total_arc = sum(_adv_for(ch, eff_fs) for ch in text)
        coverage = total_arc / circumference

    total_span_rad = total_arc / rad_r
    ang_cursor = math.radians(float(start_angle_deg)) - total_span_rad * 0.5

    strokes_out: list[dict[str, Any]] = []
    glyph_centers: list[list[float]] = []

    for ch in text:
        adv = _adv_for(ch, eff_fs)
        half_ang = (adv * 0.5) / rad_r
        mid_ang = ang_cursor + half_ang
        if ch != " ":
            gx = cx + rad_r * math.cos(mid_ang)
            gy = cy + rad_r * math.sin(mid_ang)
            glyph_centers.append([round(gx, 3), round(gy, 3)])
            tangent_rad = mid_ang + math.pi * 0.5
            tx, ty = math.cos(tangent_rad), math.sin(tangent_rad)
            nx, ny = -ty, tx
            polylines = HERSHEY_SINGLE_LINE.get(ch, HERSHEY_SINGLE_LINE.get(ch.upper(), []))
            for p_idx, poly in enumerate(polylines, start=1):
                if len(poly) < 2:
                    continue
                pts_w = [
                    (
                        round(gx + ((lx - 0.5) * eff_fs * 0.82) * tx + ((ly - 0.5) * eff_fs) * nx, 3),
                        round(gy + ((lx - 0.5) * eff_fs * 0.82) * ty + ((ly - 0.5) * eff_fs) * ny, 3),
                    )
                    for lx, ly in poly
                ]
                d_str = f"M {pts_w[0][0]:.3f} {pts_w[0][1]:.3f}" + "".join(f" L {px:.3f} {py:.3f}" for px, py in pts_w[1:])
                strokes_out.append(
                    {
                        "char": ch,
                        "d": d_str,
                        "start_pt": [pts_w[0][0], pts_w[0][1]],
                        "end_pt": [pts_w[-1][0], pts_w[-1][1]],
                        "stroke_role": "latin_stroke",
                        "ductus_provenance": "traditional_algorithmic",
                        "note": f"Hershey arc '{ch}' CW stroke {p_idx}",
                        "recitation_ref": recitation_ref,
                    }
                )
        ang_cursor += adv / rad_r

    return {
        "text": text,
        "writing_direction": "clockwise",
        "arc_center": [round(cx, 3), round(cy, 3)],
        "unit_tangent_vec": [1.0, 0.0],
        "glyph_centers": glyph_centers,
        "strokes": strokes_out,
        "arc_coverage_ratio": round(coverage, 4),
        "effective_font_size": round(eff_fs, 3),
    }



# ---------------------------------------------------------------------------
# 6. Medieval & Renaissance Geomancy 16 Figures Single-Line Ductus Sub-Library
#    4 rows Top-to-Bottom: Fire (y=0.14) -> Air (y=0.38) -> Water (y=0.62) -> Earth (y=0.86)
#    Single dot (1): 1 closed 4-segment micro-circle centered at x=0.50
#    Double dots (2): left (x=0.30) -> right (x=0.70) pair of closed 4-segment micro-circles
# ---------------------------------------------------------------------------
GEOMANCY_16_ROWS: dict[str, tuple[int, int, int, int]] = {
    "via": (1, 1, 1, 1),
    "populus": (2, 2, 2, 2),
    "conjunctio": (2, 1, 1, 2),
    "carcer": (1, 2, 2, 1),
    "fortuna_major": (2, 2, 1, 1),
    "fortuna_minor": (1, 1, 2, 2),
    "acquisitio": (2, 1, 2, 1),
    "amissio": (1, 2, 1, 2),
    "laetitia": (1, 2, 2, 2),
    "tristitia": (2, 2, 2, 1),
    "puella": (1, 2, 1, 1),
    "puer": (1, 1, 2, 1),
    "albus": (2, 2, 1, 2),
    "rubeus": (2, 1, 2, 2),
    "caput_draconis": (2, 1, 1, 1),
    "cauda_draconis": (1, 1, 1, 2),
}

_GEOMANCY_ROW_Y = (0.14, 0.38, 0.62, 0.86)
_GEOMANCY_ROW_NAMES = ("fire", "air", "water", "earth")


def _micro_circle_4seg(cx: float, cy: float, r: float = 0.055) -> list[tuple[float, float]]:
    return [
        (round(cx + r, 4), round(cy, 4)),
        (round(cx, 4), round(cy + r, 4)),
        (round(cx - r, 4), round(cy, 4)),
        (round(cx, 4), round(cy - r, 4)),
        (round(cx + r, 4), round(cy, 4)),
    ]


def _build_geomancy_16_ductus() -> dict[str, dict[str, Any]]:
    lib: dict[str, dict[str, Any]] = {}
    for slug, rows in GEOMANCY_16_ROWS.items():
        strokes: list[dict[str, Any]] = []
        for row_idx, (cnt, y_norm, elem) in enumerate(zip(rows, _GEOMANCY_ROW_Y, _GEOMANCY_ROW_NAMES)):
            xs = (0.50,) if cnt == 1 else (0.30, 0.70)
            for dot_idx, x_norm in enumerate(xs, start=1):
                pts = _micro_circle_4seg(x_norm, y_norm)
                strokes.append(
                    {
                        "row_index": row_idx,
                        "row_element": elem,
                        "dot_index": dot_idx,
                        "center_norm": (x_norm, y_norm),
                        "points": pts,
                        "stroke_role": "geomantic_dot",
                    }
                )
        lib[slug] = {
            "slug": slug,
            "rows": rows,
            "point_sum": sum(rows),
            "strokes": strokes,
        }
    return lib


GEOMANCY_16_DUCTUS: dict[str, dict[str, Any]] = _build_geomancy_16_ductus()


def _normalize_geomancy_slug(figure_name: str) -> str:
    if not isinstance(figure_name, str) or not figure_name.strip():
        raise ValueError(f"figure_name 必须为非空字符串: {figure_name!r}")
    s = figure_name.strip().lower()
    if s.startswith("geomancy:"):
        s = s.split(":", 1)[1]
    s = s.replace("-", "_").replace(" ", "_")
    while "__" in s:
        s = s.replace("__", "_")
    if s not in GEOMANCY_16_DUCTUS:
        raise ValueError(f"未知土占卦象名: {figure_name!r}（合法 16 卦: {sorted(GEOMANCY_16_DUCTUS)}）")
    return s


def layout_geomantic_figure(
    figure_name: str,
    cx: float,
    cy: float,
    box_w: float,
    box_h: float,
) -> dict[str, Any]:
    """Layout one of the 16 canonical geomantic figures as Top-to-Bottom single-line geomantic_dot strokes."""
    for nm, v in (("cx", cx), ("cy", cy), ("box_w", box_w), ("box_h", box_h)):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
            raise ValueError(f"{nm} 必须为有限数值（禁止 bool/NaN/Inf）: {v!r}")
    if float(box_w) <= 0.0 or float(box_h) <= 0.0:
        raise ValueError(f"box_w 与 box_h 必须 > 0: box_w={box_w}, box_h={box_h}")

    slug = _normalize_geomancy_slug(figure_name)
    spec = GEOMANCY_16_DUCTUS[slug]
    x0 = float(cx) - float(box_w) / 2.0
    y0 = float(cy) - float(box_h) / 2.0
    bw, bh = float(box_w), float(box_h)
    r_px = max(1.8, min(bw * 0.11, bh * 0.075))

    strokes_out: list[dict[str, Any]] = []
    centers: list[list[float]] = []
    for st in spec["strokes"]:
        nx, ny = st["center_norm"]
        px = x0 + nx * bw
        py = y0 + ny * bh
        pts = [
            (round(px + r_px, 2), round(py, 2)),
            (round(px, 2), round(py + r_px, 2)),
            (round(px - r_px, 2), round(py, 2)),
            (round(px, 2), round(py - r_px, 2)),
            (round(px + r_px, 2), round(py, 2)),
        ]
        d_str = f"M {pts[0][0]:.2f},{pts[0][1]:.2f} " + " ".join(
            f"L {x:.2f},{y:.2f}" for x, y in pts[1:]
        ) + " Z"
        strokes_out.append(
            {
                "d": d_str,
                "start_pt": [pts[0][0], pts[0][1]],
                "end_pt": [pts[-1][0], pts[-1][1]],
                "stroke_role": "geomantic_dot",
                "ductus_provenance": "traditional_algorithmic",
                "note": f"Geomancy {slug} row {st['row_index'] + 1} ({st['row_element']}) dot {st['dot_index']}",
                "row_index": st["row_index"],
                "center": [round(px, 2), round(py, 2)],
            }
        )
        centers.append([round(px, 2), round(py, 2)])

    return {
        "slug": slug,
        "rows": list(spec["rows"]),
        "point_sum": spec["point_sum"],
        "writing_direction": "top_to_bottom",
        "unit_tangent_vec": [0.0, 1.0],
        "glyph_centers": centers,
        "strokes": strokes_out,
    }


from mcp_server.engines.alchemical_ductus_123 import (
    ALCHEMICAL_123_DUCTUS,
    layout_alchemical_symbol,
    resolve_alchemical_codepoint,
)


from mcp_server.engines.pgm_greek_ductus import (
    GREEK_27_DUCTUS,
    PGM_CHARAKTERES_DUCTUS,
    coarse_grid_signature,
    layout_greek_epigraphic_arc,
    layout_greek_epigraphic_word,
    layout_ouroboros_ring,
    layout_pgm_charakter,
    resolve_pgm_charakter_id,
)

def run_self_test() -> None:
    # 1. Verify 58-glyph Runic library (50 base + 8 Medieval Stungnar Rúnir, 58/58 unique)
    missing_runes = [ch for ch in REQUIRED_RUNIC_58 if ch not in RUNIC_DUCTUS]
    assert not missing_runes, f"Missing runic glyphs: {missing_runes}"
    assert len(RUNIC_DUCTUS) == 58, f"Expected 58 runic glyphs, got {len(RUNIC_DUCTUS)}"
    runic_sigs: set[tuple[Any, ...]] = set()
    for ch in REQUIRED_RUNIC_58:
        d_conv = get_rune_ductus(ch, twig_ductus_mode="converging_downcut")
        sig = (tuple(d_conv["main_staves"]), tuple(d_conv["twigs"]), tuple(d_conv["stung_dots"]))
        assert sig not in runic_sigs, f"Duplicate runic geometry detected on {ch!r}"
        runic_sigs.add(sig)
        for p0, p1 in d_conv["main_staves"]:
            assert 0.10 <= p0[0] <= 0.90 and 0.10 <= p1[0] <= 0.90, f"X out of bounds in {ch}"
            assert 0.05 <= p0[1] <= 0.95 and 0.05 <= p1[1] <= 0.95, f"Y out of bounds in {ch}"
            assert p1[1] > p0[1], f"Main stave in {ch} is not top-to-bottom: {p0}->{p1}"
        for p0, p1 in d_conv["twigs"]:
            assert 0.10 <= p0[0] <= 0.90 and 0.10 <= p1[0] <= 0.90, f"Twig X out of bounds in {ch}"
            assert 0.05 <= p0[1] <= 0.95 and 0.05 <= p1[1] <= 0.95, f"Twig Y out of bounds in {ch}"
            assert p1[1] >= p0[1], f"converging_downcut twig in {ch} goes upward: {p0}->{p1}"
        for dx, dy in d_conv["stung_dots"]:
            assert 0.10 <= dx <= 0.90 and 0.05 <= dy <= 0.95, f"stung_dot out of bounds in {ch}"
        if ch in REQUIRED_STUNGNAR_8:
            assert len(d_conv["stung_dots"]) >= 1, f"Stunginn rune {ch} missing stung_dots"

    # 2. Verify 27-letter Hebrew STAM library
    missing_heb = [ch for ch in REQUIRED_HEBREW_27 if ch not in HEBREW_STAM_DUCTUS]
    assert not missing_heb, f"Missing Hebrew STAM letters: {missing_heb}"
    for ch in REQUIRED_HEBREW_27:
        for role, p0, p1 in HEBREW_STAM_DUCTUS[ch]:
            assert 0.10 <= p0[0] <= 0.90 and 0.10 <= p1[0] <= 0.90, f"Hebrew X out of bounds in {ch}"
            assert 0.05 <= p0[1] <= 0.95 and 0.05 <= p1[1] <= 0.95, f"Hebrew Y out of bounds in {ch}"
            if role == "hebrew_horizontal":
                assert p1[0] > p0[0], f"Hebrew horizontal in {ch} not LTR: {p0}->{p1}"
            elif role == "hebrew_vertical":
                assert p1[1] > p0[1], f"Hebrew vertical in {ch} not top-to-bottom: {p0}->{p1}"

    # Verify RTL + Mukaf Gvil on יהוה
    yhwh = layout_hebrew_stam_word("יהוה", cx=200.0, cy=100.0, font_size=36.0, angle_deg=0.0)
    assert len(yhwh["glyph_centers"]) == 4
    for i in range(3):
        assert yhwh["glyph_centers"][i + 1][0] < yhwh["glyph_centers"][i][0], "RTL order violated"
    assert yhwh["min_clearance"] > yhwh["stroke_width"]

    # Verify Mukaf Gvil rejects cramped spacing
    try:
        layout_hebrew_stam_word("יהוה", cx=200.0, cy=100.0, font_size=36.0, stroke_width=4.0, letter_spacing_factor=0.45)
        raise AssertionError("Expected Mukaf Gvil ValueError on cramped Hebrew spacing")
    except ValueError:
        pass

    # 2b. Pre-1 Mukaf Gvil & parameter validation + separators
    sep_res = layout_hebrew_stam_word("יהוה · אבגד ✦", cx=200.0, cy=100.0, font_size=28.0)
    assert len(sep_res["glyph_centers"]) == 10
    for bad_kw in (
        {"font_size": True},
        {"font_size": -5.0},
        {"font_size": float("nan")},
        {"font_size": 30.0, "stroke_width": 25.0},
        {"font_size": 30.0, "letter_spacing_factor": 0.6},
    ):
        try:
            layout_hebrew_stam_word("יהוה", cx=200.0, cy=100.0, **bad_kw)
            raise AssertionError(f"Expected ValueError for {bad_kw}")
        except ValueError:
            pass

    # 3. Verify 88 Hershey single-line glyphs (unique)
    missing_hershey = [ch for ch in REQUIRED_HERSHEY_CHARS if ch not in HERSHEY_SINGLE_LINE]
    assert not missing_hershey, f"Missing Hershey glyphs: {missing_hershey}"
    assert len(HERSHEY_SINGLE_LINE) == 88, f"Expected 88 Hershey glyphs, got {len(HERSHEY_SINGLE_LINE)}"
    non_space_polys = {repr(v) for k, v in HERSHEY_SINGLE_LINE.items() if k != " "}
    assert len(non_space_polys) == 87, "Duplicate Hershey non-space geometry found"
    lat = layout_single_stroke_latin("AGLA & | · — ω Æ 09!", x=100.0, y=50.0, font_size=24.0, anchor="middle")
    assert len(lat["strokes"]) > 12

    # 4. Verify 21 canonical Enochian letters (unique, default RTL)
    assert len(ENOCHIAN_21_DUCTUS) == 21
    en_sigs = {repr(v["strokes"]) for v in ENOCHIAN_21_DUCTUS.values()}
    assert len(en_sigs) == 21, "Duplicate Enochian letter geometry"
    en_word = layout_enochian_word("GALAS", cx=200.0, cy=100.0, font_size=28.0)
    assert en_word["writing_direction"] == "rtl"
    assert all(s["stroke_role"] == "enochian_stroke" and s["ductus_provenance"] == "primary_manuscript_explicit" for s in en_word["strokes"])
    assert en_word["glyph_centers"][1][0] < en_word["glyph_centers"][0][0]

    # 5. Verify circular arc layouts
    heb_arc = layout_hebrew_stam_arc("יהוה ✦ אדני", cx=500.0, cy=500.0, radius=380.0, font_size=30.0)
    assert heb_arc["writing_direction"] == "counterclockwise" and heb_arc["arc_coverage_ratio"] <= 0.92
    lat_arc = layout_single_stroke_latin_arc("SIGILLUM DEI AEMETH", cx=500.0, cy=500.0, radius=380.0, font_size=28.0)
    assert lat_arc["writing_direction"] == "clockwise" and lat_arc["arc_coverage_ratio"] <= 0.92

    # 6. Verify 16 canonical Geomancy single-line ductus figures (16/16 unique, top-to-bottom)
    assert len(GEOMANCY_16_DUCTUS) == 16
    geo_sigs = {repr(v["strokes"]) for v in GEOMANCY_16_DUCTUS.values()}
    assert len(geo_sigs) == 16, "Duplicate Geomancy figure geometry found"
    for slug in GEOMANCY_16_DUCTUS:
        lay = layout_geomantic_figure(slug, cx=100.0, cy=100.0, box_w=40.0, box_h=80.0)
        assert lay["writing_direction"] == "top_to_bottom"
        assert len(lay["strokes"]) == sum(GEOMANCY_16_ROWS[slug])
        ys = [c[1] for c in lay["glyph_centers"]]
        assert ys == sorted(ys), f"Geomancy {slug} violated top-to-bottom order: {ys}"
        assert all(s["stroke_role"] == "geomantic_dot" for s in lay["strokes"])


    # 7. Verify 123 canonical Alchemical single-line ductus symbols (123/123 unique, 0 >= U+1F774, affine-safe)
    assert len(ALCHEMICAL_123_DUCTUS) == 123, f"Expected 123 alchemical symbols, got {len(ALCHEMICAL_123_DUCTUS)}"
    alch_sigs = {repr(v["strokes"]) for v in ALCHEMICAL_123_DUCTUS.values()}
    assert len(alch_sigs) == 123, "Duplicate Alchemical symbol geometry found"
    for cp_key, spec in ALCHEMICAL_123_DUCTUS.items():
        cp_val = int(cp_key[2:], 16)
        assert cp_val < 0x1F774, f"Modern dwarf planet / astrological codepoint forbidden: {cp_key}"
        lay = layout_alchemical_symbol(cp_key, cx=120.0, cy=120.0, size=48.0)
        assert len(lay["strokes"]) >= 1
        for st in lay["strokes"]:
            assert " A " not in st["d"] and not st["d"].startswith("A "), f"Elliptical arc forbidden in {cp_key}"
            assert st["stroke_role"] in ("alchemical_stroke", "alchemical_circle")
    assert layout_alchemical_symbol("alchemy:U+1F741", 100.0, 100.0, 40.0)["l2_23_069r3_note"]

    # 8. Verify 27 Greek epigraphic letters/numerals & 24 attested PGM Charakteres (0.05 coarse-grid unique)
    assert len(GREEK_27_DUCTUS) == 27, f"Expected 27 Greek epigraphic glyphs, got {len(GREEK_27_DUCTUS)}"
    grk_coarse = {coarse_grid_signature(v["strokes"], 0.05) for v in GREEK_27_DUCTUS.values()}
    assert len(grk_coarse) == 27, f"Duplicate Greek 0.05 coarse-grid geometry: {len(grk_coarse)}/27"
    gw = layout_greek_epigraphic_word("ΑΒΡΑΣΑΞϚϘϠ", cx=400.0, cy=100.0, font_size=26.0)
    assert gw["writing_direction"] == "ltr" and len(gw["glyph_centers"]) == 10
    assert gw["glyph_centers"][1][0] > gw["glyph_centers"][0][0]
    garc = layout_greek_epigraphic_arc("ΙΑΕΩΒΑΦΡΕΝΕΜΟΥΝ", cx=400.0, cy=400.0, radius=240.0, font_size=18.0)
    assert garc["writing_direction"] == "clockwise" and len(garc["glyph_centers"]) == 15

    assert len(PGM_CHARAKTERES_DUCTUS) == 24, f"Expected 24 PGM Charakteres, got {len(PGM_CHARAKTERES_DUCTUS)}"
    ch_coarse = {coarse_grid_signature(v["strokes"], 0.05) for v in PGM_CHARAKTERES_DUCTUS.values()}
    assert len(ch_coarse) == 24, f"Duplicate PGM Charakter 0.05 coarse-grid geometry: {len(ch_coarse)}/24"
    for cid, cspec in PGM_CHARAKTERES_DUCTUS.items():
        assert cspec["ringlet_count"] >= 1
        cl = layout_pgm_charakter(cid, cx=200.0, cy=200.0, size=50.0)
        roles = {st["stroke_role"] for st in cl["strokes"]}
        assert "charakter_stroke" in roles and "charakter_ringlet" in roles

    print(
        f"[PASS] ductus_glyphs.py self-test passed "
        f"(Runic={len(RUNIC_DUCTUS)}, Hebrew STAM={len(HEBREW_STAM_DUCTUS)}, Hershey={len(HERSHEY_SINGLE_LINE)}, "
        f"Enochian={len(ENOCHIAN_21_DUCTUS)}, Geomancy={len(GEOMANCY_16_DUCTUS)}, Alchemy={len(ALCHEMICAL_123_DUCTUS)}, "
        f"Greek={len(GREEK_27_DUCTUS)}, PGM_Charakteres={len(PGM_CHARAKTERES_DUCTUS)})."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Single-line centerline ductus glyph library.")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        run_self_test()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
