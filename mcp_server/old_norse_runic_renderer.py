"""古诺尔斯语闭集词典防幻觉校验 + 新/古弗萨克音位转写与 SVG 石刻输出（v3.8.2 / 0.10.2，支持 outline_text）。"""
import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

try:
    from riimut import younger_futhark as _riimut_yf, elder_futhark as _riimut_ef
    HAS_RIIMUT = True
except ImportError:
    _riimut_yf = _riimut_ef = None
    HAS_RIIMUT = False

RUNIC_FONT = "'Noto Sans Runic', 'Segoe UI Historic', serif"
DENTAL_CONSONANTS = set("tdþðnlsr")
YOUNGER_LONG_MAP = {"a": "ᛅ", "á": "ᛅ", "æ": "ᛅ", "œ": "ᛅ", "e": "ᛁ", "é": "ᛁ", "i": "ᛁ", "í": "ᛁ", "j": "ᛁ", "o": "ᚢ", "ó": "ᚢ", "u": "ᚢ", "ú": "ᚢ", "y": "ᚢ", "ý": "ᚢ", "ø": "ᚢ", "ö": "ᚢ", "ǫ": "ᚬ", "v": "ᚢ", "w": "ᚢ", "f": "ᚠ", "þ": "ᚦ", "ð": "ᚦ", "r": "ᚱ", "k": "ᚴ", "g": "ᚴ", "c": "ᚴ", "q": "ᚴ", "h": "ᚼ", "n": "ᚾ", "s": "ᛋ", "z": "ᛋ", "x": "ᚴᛋ", "t": "ᛏ", "d": "ᛏ", "b": "ᛒ", "p": "ᛒ", "m": "ᛘ", "l": "ᛚ"}
YOUNGER_SHORT_TWIG_MAP = {**YOUNGER_LONG_MAP, "a": "ᛆ", "á": "ᛆ", "æ": "ᛆ", "œ": "ᛆ", "ǫ": "ᚭ", "h": "ᚽ", "n": "ᚿ", "s": "ᛌ", "z": "ᛌ", "x": "ᚴᛌ", "t": "ᛐ", "d": "ᛐ", "b": "ᛓ", "p": "ᛓ", "m": "ᛙ"}
ELDER_MAP = {"f": "ᚠ", "u": "ᚢ", "ú": "ᚢ", "þ": "ᚦ", "ð": "ᚦ", "a": "ᚨ", "á": "ᚨ", "r": "ᚱ", "k": "ᚲ", "c": "ᚲ", "g": "ᚷ", "w": "ᚹ", "v": "ᚹ", "h": "ᚺ", "n": "ᚾ", "i": "ᛁ", "í": "ᛁ", "j": "ᛃ", "p": "ᛈ", "z": "ᛉ", "x": "ᚲᛋ", "s": "ᛋ", "t": "ᛏ", "b": "ᛒ", "e": "ᛖ", "é": "ᛖ", "m": "ᛗ", "l": "ᛚ", "ŋ": "ᛜ", "d": "ᛞ", "o": "ᛟ", "ó": "ᛟ", "œ": "ᛟ", "y": "ᚢ", "ý": "ᚢ", "æ": "ᚨ", "ø": "ᛟ", "ö": "ᛟ", "ǫ": "ᚨ"}

VALID_FUTHARK_VARIANTS = {"younger_long_branch", "younger_short_twig", "elder_futhark"}


def transliterate_old_norse(phrase: str, variant: str = "younger_long_branch") -> tuple[str, str]:
    if variant not in VALID_FUTHARK_VARIANTS:
        raise ValueError(f"非法卢恩变体: {variant!r}（允许: {sorted(VALID_FUTHARK_VARIANTS)}）")
    if HAS_RIIMUT and _riimut_yf is not None and _riimut_ef is not None:
        try:
            if variant == "younger_long_branch":
                return _riimut_yf.letters_to_runes(phrase, _riimut_yf.Variant.LONG_BRANCH), "riimut (younger_long_branch)"
            if variant == "younger_short_twig":
                return _riimut_yf.letters_to_runes(phrase, _riimut_yf.Variant.SHORT_TWIG), "riimut (younger_short_twig)"
            if variant == "elder_futhark":
                return _riimut_ef.letters_to_runes(phrase), "riimut (elder_futhark)"
        except AttributeError:
            pass
    mapping, final_yr = (ELDER_MAP, None) if variant == "elder_futhark" else ((YOUNGER_SHORT_TWIG_MAP, "ᛧ") if variant == "younger_short_twig" else (YOUNGER_LONG_MAP, "ᛦ"))
    out_words = []
    for word in phrase.lower().split():
        runes: list[str] = []
        for idx, ch in enumerate(word):
            r_ch = final_yr if (final_yr and ch == "r" and idx == len(word) - 1 and len(word) > 1 and word[idx - 1] not in DENTAL_CONSONANTS) else mapping.get(ch, "")
            for glyph in r_ch:
                if not runes or runes[-1] != glyph:
                    runes.append(glyph)
        out_words.append("".join(runes))
    return " ᛬ ".join(out_words), f"builtin_phonemic ({variant})"


def _emit_runic_text(
    text: str,
    x: float,
    y: float,
    font_size: float,
    fill: str,
    script: str = "runic",
    anchor: str = "start",
    bold: bool = False,
    letter_spacing: str = "",
    outline_text: bool = False,
) -> str:
    if outline_text:
        from svg_text_outliner import shape_and_outline_linear

        res = shape_and_outline_linear(
            text=text,
            script=script,
            font_size=float(font_size),
            x=float(x),
            y=float(y),
            anchor=anchor,
            rotate_deg=0.0,
            bold=bold,
            rtl=False,
            vertical_align="baseline",
        )
        return f'  <path d="{res["d"]}" fill="{fill}" stroke="none"/>' if res["d"] else ""
    ff = RUNIC_FONT if script == "runic" else ("Georgia, serif" if script == "serif" else "monospace")
    aa = f' text-anchor="{anchor}"' if anchor != "start" else ""
    wa = ' font-weight="bold"' if bold else ""
    ls = f' letter-spacing="{letter_spacing}"' if letter_spacing else ""
    return f'  <text x="{x:.1f}" y="{y:.1f}"{aa} font-family="{ff}" font-size="{font_size}"{wa}{ls} fill="{fill}">{escape(text)}</text>'


def verify_and_render_runes(
    sqlite_path: Path,
    lemmas: list[str],
    out_dir: Path,
    futhark_variant="younger_long_branch",
    outline_text: bool = False,
    filename_suffix: str = "",
) -> dict[str, Any]:
    if futhark_variant not in VALID_FUTHARK_VARIANTS:
        raise ValueError(f"非法卢恩变体: {futhark_variant!r}")
    if not lemmas:
        raise ValueError("必须提供至少一个古诺尔斯词元。")
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    verified, missing = [], []
    try:
        for w in lemmas:
            row = conn.execute("SELECT lemma, pos, raw_definition_text, witness_id FROM old_norse_lexicon WHERE lemma_lower = ? LIMIT 1", (w.strip().lower(),)).fetchone()
            if not row:
                missing.append(w)
            else:
                verified.append({"lemma": row[0], "pos": row[1], "definition": row[2], "witness_id": row[3]})
    finally:
        conn.close()
    if missing:
        raise ValueError(f"[闭集词典门禁拦截] 以下词汇未收录于 Zoëga 1910: {missing}")
    phrase = " ".join(v["lemma"] for v in verified)
    rune_text, engine_used = transliterate_old_norse(phrase, futhark_variant)
    svg_w, svg_h = max(860, 140 + len(rune_text) * 44), 340 + len(verified) * 20
    els = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" viewBox="0 0 {svg_w} {svg_h}" data-text-mode="{"outlined" if outline_text else "text"}">',
        f'  <title>Old Norse Runic Inscription: {escape(phrase)}</title>',
        '  <rect width="100%" height="100%" fill="#F6F3EC"/>',
        f'  <line x1="48" y1="86" x2="{svg_w - 48}" y2="86" stroke="#2C2824" stroke-width="3"/>',
        f'  <line x1="48" y1="196" x2="{svg_w - 48}" y2="196" stroke="#2C2824" stroke-width="3"/>',
        _emit_runic_text(rune_text, svg_w / 2.0, 158.0, 68.0, "#1A1714", script="runic", anchor="middle", bold=False, letter_spacing="6", outline_text=outline_text),
        _emit_runic_text(f"Old Norse: {phrase}  ({engine_used})", 48.0, 236.0, 18.0, "#2C2824", script="serif", anchor="start", bold=True, outline_text=outline_text),
    ]
    py = 266
    for v in verified:
        line_txt = f"- {v['lemma']} ({v['pos']}) -- {v['definition'][:76]} [{v['witness_id']}]"
        els.append(_emit_runic_text(line_txt, 48.0, float(py), 11.5, "#5A534A", script="mono", anchor="start", bold=False, outline_text=outline_text))
        py += 20
    els.append("</svg>")
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9_]+", "_", phrase.lower()).strip("_")[:32] or "runes"
    h8 = hashlib.sha256(f"{futhark_variant}|{phrase}".encode("utf-8")).hexdigest()[:8]
    svg_text = "\n".join(els)
    svg_path, audit_path = out_dir / f"runes_{futhark_variant}_{slug}_{h8}{filename_suffix}.svg", out_dir / f"runes_{futhark_variant}_{slug}_{h8}{filename_suffix}.audit.json"
    svg_path.write_text(svg_text, encoding="utf-8", newline="\n")
    font_manifest_sha = None
    if outline_text:
        from svg_text_outliner import get_font_manifest_sha256

        font_manifest_sha = get_font_manifest_sha256()
    audit = {
        "tradition_id": "old_norse_runic",
        "witness_id": verified[0]["witness_id"],
        "futhark_variant": futhark_variant,
        "transliteration_engine": engine_used,
        "old_norse_phrase": phrase,
        "runic_inscription": rune_text,
        "verified_lemmas": verified,
        "text_mode": "outlined" if outline_text else "text",
        "font_manifest_sha256": font_manifest_sha,
        "text_element_count": svg_text.count("<text") + svg_text.count("<textPath"),
        "svg_path": str(svg_path),
    }
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    return {"svg_path": str(svg_path), "audit_path": str(audit_path), "audit": audit}


# =============================================================================
# Wave 2: Deterministic Coaxial Bindrune (Samstafir) Geometric Vector Renderer
# =============================================================================
# Normalized branch primitives relative to a local vertical slot centered at (0, cy)
# with half-height h (on the shared master stave x = 0, y in [-0.78, +0.78]).
# Each rune maps to a list of ("line", x1, y1_rel, x2, y2_rel) or ("path", d_template)
# where y_rel in [-1, 1] is scaled by slot_half_h and shifted by slot_cy.

RUNE_COAXIAL_TWIGS: dict[str, list[tuple]] = {
    # --- Younger Futhark (16) + Elder Futhark (24) geometric branches ---
    "ᚠ": [("line", 0.0, -0.30, 0.44, -0.85), ("line", 0.0, 0.25, 0.40, -0.28)],            # Fehu / Fé
    "ᚢ": [("line", 0.0, -0.80, 0.36, -0.35), ("line", 0.36, -0.35, 0.36, 0.80)],          # Uruz / Úr
    "ᚦ": [("line", 0.0, -0.45, 0.42, 0.0), ("line", 0.42, 0.0, 0.0, 0.45)],               # Thurisaz / Þurs
    "ᚬ": [("line", 0.0, -0.55, 0.40, -0.10), ("line", 0.0, -0.05, 0.40, 0.40)],           # Óss (YF)
    "ᚨ": [("line", 0.0, -0.65, 0.42, -0.25), ("line", 0.0, -0.15, 0.42, 0.25)],           # Ansuz (EF)
    "ᚱ": [("line", 0.0, -0.75, 0.38, -0.35), ("line", 0.38, -0.35, 0.0, 0.02), ("line", 0.0, 0.02, 0.42, 0.78)],  # Raido / Reið
    "ᚴ": [("line", 0.0, -0.05, 0.42, -0.68)],                                              # Kaun (YF)
    "ᚲ": [("line", 0.38, -0.55, 0.0, 0.0), ("line", 0.0, 0.0, 0.38, 0.55)],               # Kenaz (EF)
    "ᚷ": [("line", -0.36, -0.55, 0.36, 0.55), ("line", -0.36, 0.55, 0.36, -0.55)],        # Gebo (EF)
    "ᚹ": [("line", 0.0, -0.75, 0.40, -0.32), ("line", 0.40, -0.32, 0.0, 0.08)],           # Wunjo (EF)
    "ᚼ": [("line", -0.36, -0.50, 0.36, 0.50), ("line", -0.36, 0.50, 0.36, -0.50)],        # Hagall (YF)
    "ᚺ": [("line", -0.34, -0.75, -0.34, 0.75), ("line", 0.34, -0.75, 0.34, 0.75), ("line", -0.34, -0.25, 0.34, 0.25)],  # Hagalaz (EF)
    "ᚾ": [("line", -0.36, -0.28, 0.36, 0.28)],                                             # Nauthiz / Nauðr
    "ᛁ": [("line", -0.12, 0.0, 0.12, 0.0)],                                                # Isa / Ís (master stave notch)
    "ᛅ": [("line", -0.36, 0.28, 0.36, -0.28)],                                             # Ár (YF)
    "ᛃ": [("line", -0.32, -0.45, 0.0, -0.78), ("line", 0.0, -0.78, 0.32, -0.45), ("line", -0.32, 0.45, 0.0, 0.78), ("line", 0.0, 0.78, 0.32, 0.45)],  # Jera (EF)
    "ᛇ": [("line", 0.0, -0.75, 0.34, -0.40), ("line", 0.0, 0.75, -0.34, 0.40)],           # Eihwaz (EF)
    "ᛈ": [("line", 0.0, -0.72, 0.38, -0.72), ("line", 0.38, -0.72, 0.18, -0.32), ("line", 0.0, 0.72, 0.38, 0.72), ("line", 0.38, 0.72, 0.18, 0.32)],  # Perthro (EF)
    "ᛉ": [("line", 0.0, -0.10, -0.38, -0.75), ("line", 0.0, -0.10, 0.38, -0.75)],         # Algiz (EF)
    "ᛋ": [("line", -0.34, -0.72, -0.34, -0.05), ("line", -0.34, -0.05, 0.34, 0.05), ("line", 0.34, 0.05, 0.34, 0.72)],  # Sowilo / Sól
    "ᛏ": [("line", 0.0, -0.78, -0.38, -0.32), ("line", 0.0, -0.78, 0.38, -0.32)],         # Tiwaz / Týr
    "ᛒ": [("line", 0.0, -0.72, 0.36, -0.36), ("line", 0.36, -0.36, 0.0, 0.0), ("line", 0.0, 0.0, 0.36, 0.36), ("line", 0.36, 0.36, 0.0, 0.72)],  # Berkano / Bjarkan
    "ᛖ": [("line", -0.34, -0.75, -0.34, 0.75), ("line", 0.34, -0.75, 0.34, 0.75), ("line", -0.34, -0.45, 0.0, -0.10), ("line", 0.0, -0.10, 0.34, -0.45)],  # Ehwaz (EF)
    "ᛘ": [("line", 0.0, -0.08, -0.38, -0.74), ("line", 0.0, -0.08, 0.38, -0.74)],         # Maðr (YF)
    "ᛗ": [("line", -0.34, -0.75, -0.34, 0.75), ("line", 0.34, -0.75, 0.34, 0.75), ("line", -0.34, -0.75, 0.34, 0.0), ("line", 0.34, -0.75, -0.34, 0.0)],  # Mannaz (EF)
    "ᛚ": [("line", 0.0, -0.76, 0.38, -0.26)],                                              # Laguz / Lǫgr
    "ᛜ": [("line", 0.0, -0.46, 0.34, 0.0), ("line", 0.34, 0.0, 0.0, 0.46), ("line", 0.0, 0.46, -0.34, 0.0), ("line", -0.34, 0.0, 0.0, -0.46)],  # Ingwaz (EF)
    "ᛞ": [("line", -0.34, -0.72, -0.34, 0.72), ("line", 0.34, -0.72, 0.34, 0.72), ("line", -0.34, -0.72, 0.34, 0.72), ("line", -0.34, 0.72, 0.34, -0.72)],  # Dagaz (EF)
    "ᛟ": [("line", 0.0, -0.76, 0.34, -0.26), ("line", 0.34, -0.26, -0.34, 0.74), ("line", 0.0, -0.76, -0.34, -0.26), ("line", -0.34, -0.26, 0.34, 0.74)],  # Othala (EF)
    "ᛦ": [("line", 0.0, 0.08, -0.38, 0.74), ("line", 0.0, 0.08, 0.38, 0.74)],             # Ýr (YF)
    # Short-twig Younger Futhark aliases
    "ᚽ": [("line", -0.28, -0.36, 0.28, 0.36), ("line", -0.28, 0.36, 0.28, -0.36)],
    "ᚿ": [("line", 0.0, -0.20, 0.32, 0.16)],
    "ᛆ": [("line", -0.32, 0.16, 0.0, -0.20)],
    "ᛌ": [("line", 0.0, -0.74, 0.0, -0.05), ("line", -0.10, -0.05, 0.10, -0.05)],
    "ᛐ": [("line", 0.0, -0.76, -0.34, -0.34)],
    "ᛓ": [("line", 0.0, -0.58, 0.30, -0.22), ("line", 0.0, 0.08, 0.30, 0.44)],
    "ᛙ": [("line", 0.0, -0.20, 0.0, -0.72), ("line", -0.14, -0.58, 0.14, -0.58)],
    "ᛧ": [("line", 0.0, 0.20, 0.0, 0.72), ("line", -0.14, 0.58, 0.14, 0.58)],
}


def render_coaxial_bindrune(
    sqlite_path: Path,
    lemmas: list[str],
    out_dir: Path,
    futhark_variant: str = "younger_long_branch",
    outline_text: bool = False,
    filename_suffix: str = "",
) -> dict:
    """Render a deterministic coaxial bindrune (shared master stave x=0, y in [-0.78, +0.78]) with Zoega closed-set gate."""
    if futhark_variant not in VALID_FUTHARK_VARIANTS:
        raise ValueError(f"非法卢恩变体: {futhark_variant!r}")
    if not lemmas:
        raise ValueError("必须提供至少一个古诺尔斯词元。")

    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    verified, missing = [], []
    try:
        for w in lemmas:
            row = conn.execute(
                "SELECT lemma, pos, raw_definition_text, witness_id FROM old_norse_lexicon WHERE lemma_lower = ? LIMIT 1",
                (w.strip().lower(),),
            ).fetchone()
            if not row:
                missing.append(w)
            else:
                verified.append({"lemma": row[0], "pos": row[1], "definition": row[2], "witness_id": row[3]})
    finally:
        conn.close()
    if missing:
        raise ValueError(f"[闭集词典门禁拦截] 以下词汇未收录于 Zoëga 1910: {missing}")

    phrase = " ".join(v["lemma"] for v in verified)
    rune_text, engine_used = transliterate_old_norse(phrase, futhark_variant)

    # Deduplicate constituent runes in stable first-appearance order (preserving master stave clarity)
    constituent_runes: list[str] = []
    for ch in rune_text:
        if ch in RUNE_COAXIAL_TWIGS and ch not in constituent_runes:
            constituent_runes.append(ch)
    if not constituent_runes:
        raise ValueError(f"转写结果未包含可几何构图的卢恩符文: {rune_text!r}")

    svg_w, svg_h = 800, 900
    cx, cy, scale = 400.0, 340.0, 290.0

    # Distribute constituent runes deterministically along the master stave [-0.72, +0.72]
    n = len(constituent_runes)
    slot_half_h = min(0.32, 0.68 / max(1, n))
    twig_elements: list[str] = []
    slot_audit: list[dict] = []

    for i, rch in enumerate(constituent_runes):
        if n == 1:
            slot_cy = 0.0
        else:
            slot_cy = -0.66 + (1.32 * i) / (n - 1)
        # Alternate mirror side slightly only when needed? Keep authentic orientation so glyphs stay readable!
        for seg in RUNE_COAXIAL_TWIGS[rch]:
            if seg[0] == "line":
                _, x1, y1r, x2, y2r = seg
                gx1 = round(cx + x1 * scale, 3)
                gy1 = round(cy + (slot_cy + y1r * slot_half_h) * scale, 3)
                gx2 = round(cx + x2 * scale, 3)
                gy2 = round(cy + (slot_cy + y2r * slot_half_h) * scale, 3)
                twig_elements.append(
                    f'    <line x1="{gx1}" y1="{gy1}" x2="{gx2}" y2="{gy2}" '
                    f'stroke="#1A1714" stroke-width="11" stroke-linecap="round" '
                    f'data-role="bindrune_twig" data-rune="{escape(rch)}" />'
                )
        slot_audit.append({"rune": rch, "slot_index": i, "slot_cy_norm": round(slot_cy, 4), "slot_half_h_norm": round(slot_half_h, 4)})

    stave_y1 = round(cy - 0.78 * scale, 3)
    stave_y2 = round(cy + 0.78 * scale, 3)

    els = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" viewBox="0 0 {svg_w} {svg_h}" data-text-mode="{"outlined" if outline_text else "text"}" data-render-kind="coaxial_bindrune">',
        f'  <title>Coaxial Bindrune: {escape(phrase)}</title>',
        '  <rect width="100%" height="100%" fill="#F6F3EC" data-role="canvas_background"/>',
        f'  <circle cx="{cx}" cy="{cy}" r="268" fill="none" stroke="#8C7B65" stroke-width="2.5" stroke-dasharray="6 4" data-role="bindrune_enclosure"/>',
        f'  <g data-role="coaxial_bindrune_geometry" data-label-note="Shared master stave x=0, y in [-0.78, +0.78]; {n} constituent runes">',
        f'    <line x1="{cx}" y1="{stave_y1}" x2="{cx}" y2="{stave_y2}" stroke="#1A1714" stroke-width="14" stroke-linecap="round" data-role="master_stave"/>',
        *twig_elements,
        '  </g>',
        f'  <line x1="48" y1="642" x2="{svg_w - 48}" y2="642" stroke="#2C2824" stroke-width="2"/>',
        _emit_runic_text(f"Coaxial Bindrune: {phrase} ({futhark_variant})", 48.0, 676.0, 18.0, "#1A1714", script="serif", anchor="start", bold=True, outline_text=outline_text),
        _emit_runic_text(f"Constituent Runes ({n}): " + " ".join(constituent_runes), 48.0, 712.0, 22.0, "#2C2824", script="runic", anchor="start", bold=False, outline_text=outline_text),
    ]

    py = 748
    for v in verified[:6]:
        line_txt = f"- {v['lemma']} ({v['pos']}) -- {v['definition'][:68]} [{v['witness_id']}]"
        els.append(_emit_runic_text(line_txt, 48.0, float(py), 11.0, "#5A534A", script="mono", anchor="start", bold=False, outline_text=outline_text))
        py += 20
    els.append("</svg>")

    out_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9_]+", "_", phrase.lower()).strip("_")[:28] or "bindrune"
    h8 = hashlib.sha256(f"bindrune|{futhark_variant}|{phrase}".encode("utf-8")).hexdigest()[:8]
    svg_text = "\n".join(els) + "\n"
    svg_path = out_dir / f"bindrune_{futhark_variant}_{slug}_{h8}{filename_suffix}.svg"
    audit_path = out_dir / f"bindrune_{futhark_variant}_{slug}_{h8}{filename_suffix}.audit.json"
    svg_path.write_text(svg_text, encoding="utf-8", newline="\n")

    font_manifest_sha = None
    if outline_text:
        from svg_text_outliner import get_font_manifest_sha256
        font_manifest_sha = get_font_manifest_sha256()

    audit = {
        "tradition_id": "old_norse_runic",
        "render_kind": "coaxial_bindrune",
        "witness_id": verified[0]["witness_id"],
        "futhark_variant": futhark_variant,
        "transliteration_engine": engine_used,
        "old_norse_phrase": phrase,
        "runic_inscription": rune_text,
        "constituent_runes": constituent_runes,
        "coaxial_slots": slot_audit,
        "verified_lemmas": verified,
        "text_mode": "outlined" if outline_text else "text",
        "font_manifest_sha256": font_manifest_sha,
        "text_element_count": svg_text.count("<text") + svg_text.count("<textPath"),
        "svg_path": str(svg_path),
    }
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return {"svg_path": str(svg_path), "audit_path": str(audit_path), "audit": audit}
