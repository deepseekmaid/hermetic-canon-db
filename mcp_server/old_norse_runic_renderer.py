"""古诺尔斯语闭集词典防幻觉校验 + 语义驱动卢恩/合体卢恩渲染与仪轨笔画序 IR（v4.0.3 / 1.0.3）。"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from mcp_server.engines.ductus_glyphs import (
    RUNIC_DUCTUS,
    get_rune_ductus,
    rune_has_shared_vertical_stave,
)
from mcp_server.engines.ritual_stroke_ir import validate_stroke_program

try:
    from riimut import younger_futhark as _riimut_yf, elder_futhark as _riimut_ef
    HAS_RIIMUT = True
except ImportError:
    _riimut_yf = _riimut_ef = None
    HAS_RIIMUT = False

RUNIC_FONT = "'Noto Sans Runic', 'Segoe UI Historic', serif"
DENTAL_CONSONANTS = set("tdþðnlsr")
YOUNGER_LONG_MAP = {"a": "ᛅ", "á": "ᛅ", "æ": "ᛅ", "œ": "ᛅ", "e": "ᛁ", "é": "ᛁ", "i": "ᛁ", "í": "ᛁ", "j": "ᛁ", "o": "ᚢ", "ó": "ᚢ", "u": "ᚢ", "ú": "ᚢ", "y": "ᚢ", "ý": "ᚢ", "ø": "ᚢ", "ö": "ᚢ", "ǫ": "ᚬ", "ą": "ᚬ", "ã": "ᚬ", "v": "ᚢ", "w": "ᚢ", "f": "ᚠ", "þ": "ᚦ", "ð": "ᚦ", "r": "ᚱ", "k": "ᚴ", "g": "ᚴ", "c": "ᚴ", "q": "ᚴ", "h": "ᚼ", "n": "ᚾ", "s": "ᛋ", "z": "ᛋ", "x": "ᚴᛋ", "t": "ᛏ", "d": "ᛏ", "b": "ᛒ", "p": "ᛒ", "m": "ᛘ", "l": "ᛚ"}
YOUNGER_SHORT_TWIG_MAP = {**YOUNGER_LONG_MAP, "a": "ᛆ", "á": "ᛆ", "æ": "ᛆ", "œ": "ᛆ", "ǫ": "ᚭ", "ą": "ᚭ", "ã": "ᚭ", "h": "ᚽ", "n": "ᚿ", "s": "ᛌ", "z": "ᛌ", "x": "ᚴᛌ", "t": "ᛐ", "d": "ᛐ", "b": "ᛓ", "p": "ᛓ", "m": "ᛙ"}
ELDER_MAP = {"f": "ᚠ", "u": "ᚢ", "ú": "ᚢ", "þ": "ᚦ", "ð": "ᚦ", "a": "ᚨ", "á": "ᚨ", "ą": "ᚨ", "ã": "ᚨ", "r": "ᚱ", "k": "ᚲ", "c": "ᚲ", "g": "ᚷ", "w": "ᚹ", "v": "ᚹ", "h": "ᚺ", "n": "ᚾ", "i": "ᛁ", "í": "ᛁ", "j": "ᛃ", "p": "ᛈ", "z": "ᛉ", "x": "ᚲᛋ", "s": "ᛋ", "t": "ᛏ", "b": "ᛒ", "e": "ᛖ", "é": "ᛖ", "m": "ᛗ", "l": "ᛚ", "ŋ": "ᛜ", "d": "ᛞ", "o": "ᛟ", "ó": "ᛟ", "œ": "ᛟ", "y": "ᚢ", "ý": "ᚢ", "æ": "ᚨ", "ø": "ᛟ", "ö": "ᛟ", "ǫ": "ᚨ"}
MEDIEVAL_FUTHORK_MAP = {
    "f": "ᚠ", "u": "ᚢ", "ú": "ᚢ", "y": "ᚤ", "ý": "ᚤ", "v": "ᚡ", "w": "ᚡ",
    "þ": "ᚦ", "ð": "ᚦ",
    "o": "ᚬ", "ó": "ᚬ", "ǫ": "ᚬ", "ą": "ᚬ", "ã": "ᚬ",
    "ø": "ᚯ", "ö": "ᚯ", "œ": "ᚯ",
    "r": "ᚱ",
    "k": "ᚴ", "g": "ᚵ", "c": "ᛌ", "q": "ᚴ",
    "h": "ᚼ", "n": "ᚿ",
    "i": "ᛁ", "í": "ᛁ", "j": "ᛁ",
    "e": "ᛂ", "é": "ᛂ",
    "a": "ᛆ", "á": "ᛆ", "æ": "ᛅ",
    "s": "ᛋ", "z": "ᛌ", "x": "ᚴᛋ",
    "t": "ᛏ", "d": "ᛑ",
    "b": "ᛒ", "p": "ᛔ",
    "m": "ᛘ", "l": "ᛚ",
}
NASAL_CONSONANTS = set("mnŋ")

VALID_FUTHARK_VARIANTS = {"younger_long_branch", "younger_short_twig", "elder_futhark", "medieval_futhork"}
VALID_LIGATURE_MODES = {"coaxial_stave", "historical_ligature"}
VALID_RENDER_MODES = {"inscription", "historical_ligature", "coaxial_stave"}
VALID_TWIG_DUCTUS_MODES = {"converging_downcut", "outward_branch"}
VALID_WRITING_DIRECTIONS = {"ltr", "rtl", "boustrophedon"}


def _emit_stung_dot_diamond(px: float, py: float, r: float = 2.2) -> tuple[str, list[float], list[float]]:
    y_top, y_bot = round(py - r, 3), round(py + r, 3)
    x_l, x_r, x_c, y_c = round(px - r, 3), round(px + r, 3), round(px, 3), round(py, 3)
    d = f"M {x_c:.3f} {y_top:.3f} L {x_r:.3f} {y_c:.3f} L {x_c:.3f} {y_bot:.3f} L {x_l:.3f} {y_c:.3f} Z"
    return d, [x_c, y_top], [x_c, y_top]


def transliterate_old_norse(
    phrase: str,
    variant: str = "younger_long_branch",
    preserve_repeats: bool = False,
    distinguish_nasal_ass: bool = False,
) -> tuple[str, str]:
    if variant not in VALID_FUTHARK_VARIANTS:
        raise ValueError(f"非法卢恩变体: {variant!r}（允许: {sorted(VALID_FUTHARK_VARIANTS)}）")
    if isinstance(distinguish_nasal_ass, int) and not isinstance(distinguish_nasal_ass, bool):
        raise ValueError("distinguish_nasal_ass must be a boolean")
    if (
        not preserve_repeats
        and not distinguish_nasal_ass
        and variant != "medieval_futhork"
        and HAS_RIIMUT
        and _riimut_yf is not None
        and _riimut_ef is not None
    ):
        try:
            if variant == "younger_long_branch":
                return _riimut_yf.letters_to_runes(phrase, _riimut_yf.Variant.LONG_BRANCH), "riimut (younger_long_branch)"
            if variant == "younger_short_twig":
                return _riimut_yf.letters_to_runes(phrase, _riimut_yf.Variant.SHORT_TWIG), "riimut (younger_short_twig)"
            if variant == "elder_futhark":
                return _riimut_ef.letters_to_runes(phrase), "riimut (elder_futhark)"
        except AttributeError:
            pass

    if variant == "elder_futhark":
        mapping, final_yr, nasal_ass_rune = ELDER_MAP, None, None
    elif variant == "medieval_futhork":
        mapping, final_yr, nasal_ass_rune = MEDIEVAL_FUTHORK_MAP, None, None
    elif variant == "younger_short_twig":
        mapping, final_yr = YOUNGER_SHORT_TWIG_MAP, "ᛧ"
        nasal_ass_rune = "ᚭ" if distinguish_nasal_ass else None
    else:
        mapping, final_yr = YOUNGER_LONG_MAP, "ᛦ"
        nasal_ass_rune = "ᚬ" if distinguish_nasal_ass else None

    out_words = []
    for word in phrase.lower().split():
        runes: list[str] = []
        for idx, ch in enumerate(word):
            if nasal_ass_rune and ch in ("ą", "ǫ", "ã"):
                r_ch = nasal_ass_rune
            elif nasal_ass_rune and (
                (ch in ("a", "á") and (
                    (idx + 1 < len(word) and word[idx + 1] in NASAL_CONSONANTS)
                    or (idx > 0 and word[idx - 1] in NASAL_CONSONANTS)
                ))
                or (idx == 0 and ch == "á" and (word in ("áss", "ás") or word.startswith(("ásg", "ásm", "ásb", "ásl", "ásk", "ásv", "ásþ", "ásf", "ásr", "ásyn"))))
            ):
                r_ch = nasal_ass_rune
            elif final_yr and ch == "r" and idx == len(word) - 1 and len(word) > 1 and word[idx - 1] not in DENTAL_CONSONANTS:
                r_ch = final_yr
            else:
                r_ch = mapping.get(ch, "")
            for glyph in r_ch:
                if preserve_repeats or not runes or runes[-1] != glyph:
                    runes.append(glyph)
        out_words.append("".join(runes))
    tags = ["builtin_phonemic"]
    if preserve_repeats:
        tags.append("preserve_repeats")
    if distinguish_nasal_ass and nasal_ass_rune:
        tags.append("nasal_ass")
    mode_tag = "_".join(tags)
    return " ᛬ ".join(out_words), f"{mode_tag} ({variant})"


def _lookup_verified_lemmas(sqlite_path: Path, lemmas: list[str]) -> list[dict[str, Any]]:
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
    return verified


def collect_runic_semantic_context(
    sqlite_path: Path,
    verified_lemmas: list[dict[str, Any]],
    rune_text: str,
    render_mode: str = "historical_ligature",
) -> dict[str, Any]:
    """Query old_norse_rune_poems and old_norse_runic_inscriptions to ground semantic & epigraphic context."""
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    poem_matches: list[dict[str, Any]] = []
    epigraphic_parallels: list[dict[str, Any]] = []
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        unique_runes = list(dict.fromkeys(ch for ch in rune_text if ch in RUNIC_DUCTUS and ch != "᛬"))
        if "old_norse_rune_poems" in tables and unique_runes:
            placeholders = ",".join("?" for _ in unique_runes)
            rows = conn.execute(
                f"SELECT entity_id, poem_tradition, stanza_order, rune_char, rune_name, original_text, english_translation, witness_id, locator "
                f"FROM old_norse_rune_poems WHERE rune_char IN ({placeholders}) ORDER BY poem_tradition, stanza_order",
                unique_runes,
            ).fetchall()
            for r in rows:
                poem_matches.append(
                    {
                        "entity_id": r[0],
                        "poem_tradition": r[1],
                        "stanza_order": r[2],
                        "rune_char": r[3],
                        "rune_name": r[4],
                        "original_text": r[5],
                        "english_translation": r[6],
                        "witness_id": r[7],
                        "locator": r[8],
                    }
                )

        if "old_norse_runic_inscriptions" in tables:
            seen_signa: set[str] = set()
            # 1. FTS5 search by lemma tokens if available
            if "old_norse_inscriptions_fts" in tables:
                tokens = [re.sub(r"[^\w]+", "", v["lemma"], flags=re.UNICODE) for v in verified_lemmas]
                tokens = [t for t in tokens if len(t) >= 2]
                if tokens:
                    q_fts = " OR ".join(f'"{t}"' for t in tokens[:6])
                    try:
                        fts_rows = conn.execute(
                            "SELECT i.signum, i.region, i.period, i.transliteration, i.old_norse_normalized, "
                            "i.english_translation, i.carving_category, i.witness_id "
                            "FROM old_norse_inscriptions_fts f "
                            "JOIN old_norse_runic_inscriptions i ON i.signum = f.signum "
                            "WHERE old_norse_inscriptions_fts MATCH ? LIMIT 6",
                            (q_fts,),
                        ).fetchall()
                        for r in fts_rows:
                            if r[0] not in seen_signa:
                                seen_signa.add(r[0])
                                epigraphic_parallels.append(
                                    {
                                        "signum": r[0],
                                        "region": r[1],
                                        "period": r[2],
                                        "transliteration": r[3],
                                        "old_norse_normalized": r[4],
                                        "english_translation": r[5],
                                        "carving_category": r[6],
                                        "witness_id": r[7],
                                        "match_reason": "lemma_fts",
                                    }
                                )
                    except sqlite3.OperationalError:
                        pass

            # 2. Historical ligature ('^') attested parallels (strictly scoped to historical_ligature)
            if render_mode == "historical_ligature" and len(epigraphic_parallels) < 5:
                lig_rows = conn.execute(
                    "SELECT signum, region, period, transliteration, old_norse_normalized, "
                    "english_translation, carving_category, witness_id "
                    "FROM old_norse_runic_inscriptions WHERE transliteration LIKE '%^%' LIMIT 5"
                ).fetchall()
                for r in lig_rows:
                    if r[0] not in seen_signa:
                        seen_signa.add(r[0])
                        epigraphic_parallels.append(
                            {
                                "signum": r[0],
                                "region": r[1],
                                "period": r[2],
                                "transliteration": r[3],
                                "old_norse_normalized": r[4],
                                "english_translation": r[5],
                                "carving_category": r[6],
                                "witness_id": r[7],
                                "match_reason": "historical_bindrune_ligature_attested",
                            }
                        )
    finally:
        conn.close()

    scope_note = (
        "coaxial_stave is a modern single-axis stacked bindrune composition, not isomorphic to "
        "Viking-Age horizontal shared-stave ligatures (MacLeod 2002, Runrön 15); Rundata '^' "
        "ligature parallels are intentionally excluded from coaxial_stave mode."
        if render_mode == "coaxial_stave"
        else None
    )
    res_ctx: dict[str, Any] = {
        "rune_poems": poem_matches,
        "epigraphic_parallels": epigraphic_parallels,
        "havamal_144_carving_verbs": ["ráða", "rísta", "fá", "freista"],
        "excluded_sacrificial_verbs_note": (
            "Per Hávamál 144, only the first four runic-carving verbs (ráða, rísta, fá, freista) "
            "apply to inscription crafting; the latter sacrificial verbs belong to separate cultic rites and are excluded."
        ),
    }
    if scope_note is not None:
        res_ctx["epigraphic_scope_note"] = scope_note
    return res_ctx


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
        from mcp_server.engines.svg_text_outliner import shape_and_outline_linear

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


def compile_runic_stroke_program(
    sqlite_path: Path,
    lemmas: list[str],
    futhark_variant: str = "younger_long_branch",
    render_mode: str = "historical_ligature",
    writing_direction: str = "ltr",
    twig_ductus_mode: str = "converging_downcut",
    preserve_repeats: bool = True,
    distinguish_nasal_ass: bool = False,
) -> dict[str, Any]:
    """Compile a validated Ritual Stroke Program IR for Old Norse runic inscriptions or bindrunes."""
    if futhark_variant not in VALID_FUTHARK_VARIANTS:
        raise ValueError(f"非法卢恩变体: {futhark_variant!r}")
    if render_mode not in VALID_RENDER_MODES:
        raise ValueError(f"非法卢恩构图模式: {render_mode!r}（允许: {sorted(VALID_RENDER_MODES)}）")
    if writing_direction not in VALID_WRITING_DIRECTIONS:
        raise ValueError(f"非法书写方向: {writing_direction!r}（允许: {sorted(VALID_WRITING_DIRECTIONS)}）")
    if twig_ductus_mode not in VALID_TWIG_DUCTUS_MODES:
        raise ValueError(f"非法支干刀向模式: {twig_ductus_mode!r}（允许: {sorted(VALID_TWIG_DUCTUS_MODES)}）")

    verified = _lookup_verified_lemmas(sqlite_path, lemmas)
    phrase = " ".join(v["lemma"] for v in verified)
    rune_text, engine_used = transliterate_old_norse(phrase, futhark_variant, preserve_repeats=preserve_repeats, distinguish_nasal_ass=distinguish_nasal_ass)
    semantic_ctx = collect_runic_semantic_context(sqlite_path, verified, rune_text, render_mode=render_mode)

    rune_seq = [ch for ch in rune_text if ch in RUNIC_DUCTUS]
    if not rune_seq:
        raise ValueError(f"转写结果未包含可单线刻写的卢恩符文: {rune_text!r}")

    poem_by_rune: dict[str, str] = {}
    for pm in semantic_ctx["rune_poems"]:
        poem_by_rune.setdefault(pm["rune_char"], f"{pm['rune_name']} ({pm['entity_id']})")

    strokes_seq_counter = 0

    def _next_seq() -> int:
        nonlocal strokes_seq_counter
        strokes_seq_counter += 1
        return strokes_seq_counter

    units: list[dict[str, Any]] = []
    canvas_w = 800.0
    canvas_h = 400.0

    if render_mode == "coaxial_stave":
        canvas_w, canvas_h = 600.0, 720.0
        constituent: list[str] = []
        for ch in rune_seq:
            if ch == "᛬":
                continue
            if preserve_repeats or ch not in constituent:
                constituent.append(ch)
        if not constituent:
            raise ValueError(f"合体卢恩未命中有效符文: {rune_text!r}")

        cx, cy_top, cy_bot = 300.0, 90.0, 630.0
        stave_h = cy_bot - cy_top
        stave_strokes: list[dict[str, Any]] = [
            {
                "seq_id": _next_seq(),
                "d": f"M {cx:.3f} {cy_top:.3f} L {cx:.3f} {cy_bot:.3f}",
                "start_pt": [cx, cy_top],
                "end_pt": [cx, cy_bot],
                "stroke_role": "main_stave",
                "ductus_provenance": "traditional_algorithmic",
                "note": f"Shared coaxial master stave top-to-bottom ({len(constituent)} runes)",
                "recitation_ref": "Hávamál 144: rísta",
            }
        ]
        n = len(constituent)
        slot_h = min(170.0, (stave_h - 40.0) / max(1, n))
        slot_w = slot_h * 0.92
        glyph_centers: list[list[float]] = []

        for idx, rch in enumerate(constituent):
            slot_cy = (cy_top + cy_bot) * 0.5 if n == 1 else (cy_top + 40.0 + slot_h * 0.5 + idx * ((stave_h - 80.0 - slot_h) / max(1, n - 1)))
            glyph_centers.append([round(cx, 3), round(slot_cy, 3)])
            duct = get_rune_ductus(rch, twig_ductus_mode=twig_ductus_mode, mirror_x=False)
            # Align primary stave x to cx if single vertical stave
            stave_x_norm = duct["main_staves"][0][0][0] if len(duct["main_staves"]) == 1 else 0.50
            for t_idx, (p0, p1) in enumerate(duct["twigs"], start=1):
                x0 = round(cx + (p0[0] - stave_x_norm) * slot_w, 3)
                y0 = round(slot_cy + (p0[1] - 0.5) * slot_h, 3)
                x1 = round(cx + (p1[0] - stave_x_norm) * slot_w, 3)
                y1 = round(slot_cy + (p1[1] - 0.5) * slot_h, 3)
                stave_strokes.append(
                    {
                        "seq_id": _next_seq(),
                        "d": f"M {x0:.3f} {y0:.3f} L {x1:.3f} {y1:.3f}",
                        "start_pt": [x0, y0],
                        "end_pt": [x1, y1],
                        "stroke_role": "twig",
                        "ductus_provenance": "traditional_algorithmic",
                        "note": f"Coaxial slot #{idx+1} rune {rch} ({duct['name']}) twig {t_idx} [{twig_ductus_mode}]",
                        "recitation_ref": poem_by_rune.get(rch),
                    }
                )
            for d_idx, (dx_n, dy_n) in enumerate(duct.get("stung_dots", []), start=1):
                px = round(cx + (dx_n - stave_x_norm) * slot_w, 3)
                py = round(slot_cy + (dy_n - 0.5) * slot_h, 3)
                d_str, sp0, ep0 = _emit_stung_dot_diamond(px, py, max(1.8, slot_w * 0.032))
                stave_strokes.append(
                    {
                        "seq_id": _next_seq(),
                        "d": d_str,
                        "start_pt": sp0,
                        "end_pt": ep0,
                        "stroke_role": "stung_dot",
                        "ductus_provenance": "traditional_algorithmic",
                        "note": f"Coaxial slot #{idx+1} rune {rch} ({duct['name']}) stung dot {d_idx}",
                        "recitation_ref": poem_by_rune.get(rch),
                    }
                )
            # For two-stave Elder runes (e.g. ᚺ, ᛖ, ᛗ, ᛞ), also carve secondary flanking staves top-to-bottom
            if len(duct["main_staves"]) > 1:
                for ms_idx, (p0, p1) in enumerate(duct["main_staves"], start=1):
                    x0 = round(cx + (p0[0] - 0.50) * slot_w, 3)
                    y0 = round(slot_cy + (p0[1] - 0.5) * slot_h, 3)
                    x1 = round(cx + (p1[0] - 0.50) * slot_w, 3)
                    y1 = round(slot_cy + (p1[1] - 0.5) * slot_h, 3)
                    stave_strokes.append(
                        {
                            "seq_id": _next_seq(),
                            "d": f"M {x0:.3f} {y0:.3f} L {x1:.3f} {y1:.3f}",
                            "start_pt": [x0, y0],
                            "end_pt": [x1, y1],
                            "stroke_role": "main_stave",
                            "ductus_provenance": "traditional_algorithmic",
                            "note": f"Coaxial slot #{idx+1} rune {rch} secondary stave {ms_idx}",
                            "recitation_ref": poem_by_rune.get(rch),
                        }
                    )

        units.append(
            {
                "unit_id": "unit_coaxial_bindrune",
                "label": f"Coaxial Bindrune ({futhark_variant}): {phrase}",
                "script": "runic",
                "writing_direction": "top_to_bottom",
                "unit_tangent_vec": [0.0, 1.0],
                "glyph_centers": glyph_centers,
                "strokes": stave_strokes,
            }
        )

    elif render_mode == "historical_ligature":
        # MacLeod 2002 historical ligature model: pair adjacent single-stave runes on a shared vertical stave
        lig_seq: list[str] = []
        for ch in rune_seq:
            if ch == "᛬":
                continue
            if preserve_repeats or ch not in lig_seq:
                lig_seq.append(ch)
        if not lig_seq:
            raise ValueError(f"历史合体卢恩未命中有效符文: {rune_text!r}")
        mirror_line = writing_direction == "rtl"

        def _twig_side_intervals(rch: str) -> dict[str, list[tuple[float, float]]]:
            d = get_rune_ductus(rch, twig_ductus_mode=twig_ductus_mode, mirror_x=mirror_line)
            sx = d["main_staves"][0][0][0]
            sides: dict[str, list[tuple[float, float]]] = {"left": [], "right": []}
            for p0, p1 in d["twigs"]:
                y_lo, y_hi = (min(p0[1], p1[1]), max(p0[1], p1[1]))
                if p0[0] < sx - 1e-4 or p1[0] < sx - 1e-4:
                    sides["left"].append((y_lo, y_hi))
                if p0[0] > sx + 1e-4 or p1[0] > sx + 1e-4:
                    sides["right"].append((y_lo, y_hi))
            return sides

        def _can_pair_unmirrored(r_a: str, r_b: str) -> bool:
            if not (rune_has_shared_vertical_stave(r_a) and rune_has_shared_vertical_stave(r_b)):
                return False
            sa, sb = _twig_side_intervals(r_a), _twig_side_intervals(r_b)
            for side in ("left", "right"):
                for a0, a1 in sa[side]:
                    for b0, b1 in sb[side]:
                        # Require gap >= 0.06 with no overlap when twigs occupy the same side
                        if not (a1 + 0.06 <= b0 or b1 + 0.06 <= a0):
                            return False
            return True

        groups: list[tuple[str, ...]] = []
        i = 0
        while i < len(lig_seq):
            ch = lig_seq[i]
            if i + 1 < len(lig_seq) and _can_pair_unmirrored(ch, lig_seq[i + 1]):
                groups.append((ch, lig_seq[i + 1]))
                i += 2
            else:
                groups.append((ch,))
                i += 1

        cell_w, cell_h = 88.0, 130.0
        margin_x, top_y = 70.0, 135.0
        canvas_w = max(540.0, margin_x * 2 + len(groups) * cell_w)
        canvas_h = 400.0
        mirror_line = writing_direction == "rtl"
        unit_strokes: list[dict[str, Any]] = []
        glyph_centers = []

        for g_idx, grp in enumerate(groups):
            if mirror_line:
                gx = canvas_w - margin_x - (g_idx + 0.5) * cell_w
            else:
                gx = margin_x + (g_idx + 0.5) * cell_w
            gy = top_y + cell_h * 0.5
            glyph_centers.append([round(gx, 3), round(gy, 3)])

            if len(grp) == 2:
                r_a, r_b = grp
                # 1. Shared vertical main stave top-to-bottom
                st_y0 = round(top_y + 0.08 * cell_h, 3)
                st_y1 = round(top_y + 0.92 * cell_h, 3)
                unit_strokes.append(
                    {
                        "seq_id": _next_seq(),
                        "d": f"M {gx:.3f} {st_y0:.3f} L {gx:.3f} {st_y1:.3f}",
                        "start_pt": [round(gx, 3), st_y0],
                        "end_pt": [round(gx, 3), st_y1],
                        "stroke_role": "main_stave",
                        "ductus_provenance": "attested_scribal_epigraphic",
                        "note": f"Historical ligature {r_a}^{r_b} shared vertical stave (MacLeod 2002)",
                        "recitation_ref": poem_by_rune.get(r_a),
                    }
                )
                # 2. First rune twigs (unmirrored upright orientation; verified collision-free)
                duct_a = get_rune_ductus(r_a, twig_ductus_mode=twig_ductus_mode, mirror_x=mirror_line)
                stave_xa = duct_a["main_staves"][0][0][0]
                for t_idx, (p0, p1) in enumerate(duct_a["twigs"], start=1):
                    x0 = round(gx + (p0[0] - stave_xa) * cell_w * 0.85, 3)
                    y0 = round(top_y + p0[1] * cell_h, 3)
                    x1 = round(gx + (p1[0] - stave_xa) * cell_w * 0.85, 3)
                    y1 = round(top_y + p1[1] * cell_h, 3)
                    unit_strokes.append(
                        {
                            "seq_id": _next_seq(),
                            "d": f"M {x0:.3f} {y0:.3f} L {x1:.3f} {y1:.3f}",
                            "start_pt": [x0, y0],
                            "end_pt": [x1, y1],
                            "stroke_role": "twig",
                            "ductus_provenance": "attested_scribal_epigraphic",
                            "note": f"Ligature {r_a}^{r_b} first rune {r_a} twig {t_idx} [{twig_ductus_mode}]",
                            "recitation_ref": poem_by_rune.get(r_a),
                        }
                    )
                for d_idx, (dx_n, dy_n) in enumerate(duct_a.get("stung_dots", []), start=1):
                    px = round(gx + (dx_n - stave_xa) * cell_w * 0.85, 3)
                    py = round(top_y + dy_n * cell_h, 3)
                    d_str, sp0, ep0 = _emit_stung_dot_diamond(px, py, 2.2)
                    unit_strokes.append(
                        {
                            "seq_id": _next_seq(),
                            "d": d_str,
                            "start_pt": sp0,
                            "end_pt": ep0,
                            "stroke_role": "stung_dot",
                            "ductus_provenance": "attested_scribal_epigraphic",
                            "note": f"Ligature {r_a}^{r_b} first rune {r_a} stung dot {d_idx}",
                            "recitation_ref": poem_by_rune.get(r_a),
                        }
                    )
                # 3. Second rune twigs (standard right-side orientation)
                duct_b = get_rune_ductus(r_b, twig_ductus_mode=twig_ductus_mode, mirror_x=mirror_line)
                stave_xb = duct_b["main_staves"][0][0][0]
                for t_idx, (p0, p1) in enumerate(duct_b["twigs"], start=1):
                    x0 = round(gx + (p0[0] - stave_xb) * cell_w * 0.85, 3)
                    y0 = round(top_y + p0[1] * cell_h, 3)
                    x1 = round(gx + (p1[0] - stave_xb) * cell_w * 0.85, 3)
                    y1 = round(top_y + p1[1] * cell_h, 3)
                    unit_strokes.append(
                        {
                            "seq_id": _next_seq(),
                            "d": f"M {x0:.3f} {y0:.3f} L {x1:.3f} {y1:.3f}",
                            "start_pt": [x0, y0],
                            "end_pt": [x1, y1],
                            "stroke_role": "twig",
                            "ductus_provenance": "attested_scribal_epigraphic",
                            "note": f"Ligature {r_a}^{r_b} second rune {r_b} twig {t_idx} [{twig_ductus_mode}]",
                            "recitation_ref": poem_by_rune.get(r_b),
                        }
                    )
                for d_idx, (dx_n, dy_n) in enumerate(duct_b.get("stung_dots", []), start=1):
                    px = round(gx + (dx_n - stave_xb) * cell_w * 0.85, 3)
                    py = round(top_y + dy_n * cell_h, 3)
                    d_str, sp0, ep0 = _emit_stung_dot_diamond(px, py, 2.2)
                    unit_strokes.append(
                        {
                            "seq_id": _next_seq(),
                            "d": d_str,
                            "start_pt": sp0,
                            "end_pt": ep0,
                            "stroke_role": "stung_dot",
                            "ductus_provenance": "attested_scribal_epigraphic",
                            "note": f"Ligature {r_a}^{r_b} second rune {r_b} stung dot {d_idx}",
                            "recitation_ref": poem_by_rune.get(r_b),
                        }
                    )
            else:
                rch = grp[0]
                duct = get_rune_ductus(rch, twig_ductus_mode=twig_ductus_mode, mirror_x=mirror_line)
                for s_idx, (p0, p1) in enumerate(duct["main_staves"], start=1):
                    x0 = round(gx + (p0[0] - 0.5) * cell_w * 0.85, 3)
                    y0 = round(top_y + p0[1] * cell_h, 3)
                    x1 = round(gx + (p1[0] - 0.5) * cell_w * 0.85, 3)
                    y1 = round(top_y + p1[1] * cell_h, 3)
                    unit_strokes.append(
                        {
                            "seq_id": _next_seq(),
                            "d": f"M {x0:.3f} {y0:.3f} L {x1:.3f} {y1:.3f}",
                            "start_pt": [x0, y0],
                            "end_pt": [x1, y1],
                            "stroke_role": "main_stave",
                            "ductus_provenance": "attested_scribal_epigraphic",
                            "note": f"Standalone rune {rch} ({duct['name']}) stave {s_idx}",
                            "recitation_ref": poem_by_rune.get(rch),
                        }
                    )
                for t_idx, (p0, p1) in enumerate(duct["twigs"], start=1):
                    x0 = round(gx + (p0[0] - 0.5) * cell_w * 0.85, 3)
                    y0 = round(top_y + p0[1] * cell_h, 3)
                    x1 = round(gx + (p1[0] - 0.5) * cell_w * 0.85, 3)
                    y1 = round(top_y + p1[1] * cell_h, 3)
                    unit_strokes.append(
                        {
                            "seq_id": _next_seq(),
                            "d": f"M {x0:.3f} {y0:.3f} L {x1:.3f} {y1:.3f}",
                            "start_pt": [x0, y0],
                            "end_pt": [x1, y1],
                            "stroke_role": "twig",
                            "ductus_provenance": "attested_scribal_epigraphic",
                            "note": f"Standalone rune {rch} ({duct['name']}) twig {t_idx} [{twig_ductus_mode}]",
                            "recitation_ref": poem_by_rune.get(rch),
                        }
                    )
                for d_idx, (dx_n, dy_n) in enumerate(duct.get("stung_dots", []), start=1):
                    px = round(gx + (dx_n - 0.5) * cell_w * 0.85, 3)
                    py = round(top_y + dy_n * cell_h, 3)
                    d_str, sp0, ep0 = _emit_stung_dot_diamond(px, py, 2.2)
                    unit_strokes.append(
                        {
                            "seq_id": _next_seq(),
                            "d": d_str,
                            "start_pt": sp0,
                            "end_pt": ep0,
                            "stroke_role": "stung_dot",
                            "ductus_provenance": "attested_scribal_epigraphic",
                            "note": f"Standalone rune {rch} ({duct['name']}) stung dot {d_idx}",
                            "recitation_ref": poem_by_rune.get(rch),
                        }
                    )

        units.append(
            {
                "unit_id": "unit_historical_ligature",
                "label": f"Historical Ligature ({futhark_variant}, {writing_direction}): {phrase}",
                "script": "runic",
                "writing_direction": writing_direction if writing_direction in ("ltr", "rtl") else "ltr",
                "unit_tangent_vec": [1.0, 0.0],
                "glyph_centers": glyph_centers,
                "strokes": unit_strokes,
            }
        )

    else:
        # render_mode == "inscription": supports ltr, rtl, and boustrophedon (multi-line alternating)
        cell_w, cell_h = 72.0, 118.0
        margin_x, top_y = 60.0, 70.0
        if writing_direction == "boustrophedon":
            per_line = max(2, min(6, (len(rune_seq) + 1) // 2))
            lines_runes = [rune_seq[k : k + per_line] for k in range(0, len(rune_seq), per_line)]
        else:
            lines_runes = [rune_seq]

        max_cols = max(len(ln) for ln in lines_runes)
        canvas_w = max(500.0, margin_x * 2 + max_cols * cell_w)
        canvas_h = max(280.0, top_y * 2 + len(lines_runes) * (cell_h + 36.0))

        for line_idx, line_chars in enumerate(lines_runes):
            line_is_rtl = (writing_direction == "rtl") or (writing_direction == "boustrophedon" and line_idx % 2 == 1)
            line_dir = "rtl" if line_is_rtl else "ltr"
            line_y = top_y + line_idx * (cell_h + 36.0)
            line_strokes: list[dict[str, Any]] = []
            line_centers: list[list[float]] = []

            for c_idx, rch in enumerate(line_chars):
                if line_is_rtl:
                    gx = canvas_w - margin_x - (c_idx + 0.5) * cell_w
                else:
                    gx = margin_x + (c_idx + 0.5) * cell_w
                gy = line_y + cell_h * 0.5
                line_centers.append([round(gx, 3), round(gy, 3)])
                duct = get_rune_ductus(rch, twig_ductus_mode=twig_ductus_mode, mirror_x=line_is_rtl)
                for s_idx, (p0, p1) in enumerate(duct["main_staves"], start=1):
                    x0 = round(gx + (p0[0] - 0.5) * cell_w * 0.85, 3)
                    y0 = round(line_y + p0[1] * cell_h, 3)
                    x1 = round(gx + (p1[0] - 0.5) * cell_w * 0.85, 3)
                    y1 = round(line_y + p1[1] * cell_h, 3)
                    line_strokes.append(
                        {
                            "seq_id": _next_seq(),
                            "d": f"M {x0:.3f} {y0:.3f} L {x1:.3f} {y1:.3f}",
                            "start_pt": [x0, y0],
                            "end_pt": [x1, y1],
                            "stroke_role": "main_stave",
                            "ductus_provenance": "attested_scribal_epigraphic",
                            "note": f"Line {line_idx+1} ({line_dir}) rune {rch} ({duct['name']}) stave {s_idx}",
                            "recitation_ref": poem_by_rune.get(rch),
                        }
                    )
                for t_idx, (p0, p1) in enumerate(duct["twigs"], start=1):
                    x0 = round(gx + (p0[0] - 0.5) * cell_w * 0.85, 3)
                    y0 = round(line_y + p0[1] * cell_h, 3)
                    x1 = round(gx + (p1[0] - 0.5) * cell_w * 0.85, 3)
                    y1 = round(line_y + p1[1] * cell_h, 3)
                    line_strokes.append(
                        {
                            "seq_id": _next_seq(),
                            "d": f"M {x0:.3f} {y0:.3f} L {x1:.3f} {y1:.3f}",
                            "start_pt": [x0, y0],
                            "end_pt": [x1, y1],
                            "stroke_role": "twig",
                            "ductus_provenance": "attested_scribal_epigraphic",
                            "note": f"Line {line_idx+1} ({line_dir}) rune {rch} ({duct['name']}) twig {t_idx} [{twig_ductus_mode}]",
                            "recitation_ref": poem_by_rune.get(rch),
                        }
                    )
                for d_idx, (dx_n, dy_n) in enumerate(duct.get("stung_dots", []), start=1):
                    px = round(gx + (dx_n - 0.5) * cell_w * 0.85, 3)
                    py = round(line_y + dy_n * cell_h, 3)
                    d_str, sp0, ep0 = _emit_stung_dot_diamond(px, py, 2.0)
                    line_strokes.append(
                        {
                            "seq_id": _next_seq(),
                            "d": d_str,
                            "start_pt": sp0,
                            "end_pt": ep0,
                            "stroke_role": "stung_dot",
                            "ductus_provenance": "attested_scribal_epigraphic",
                            "note": f"Line {line_idx+1} ({line_dir}) rune {rch} ({duct['name']}) stung dot {d_idx}",
                            "recitation_ref": poem_by_rune.get(rch),
                        }
                    )

            units.append(
                {
                    "unit_id": f"unit_inscription_line_{line_idx+1}",
                    "label": f"Inscription line {line_idx+1} ({line_dir}, mirror_x={line_is_rtl})",
                    "script": "runic",
                    "writing_direction": line_dir,
                    "unit_tangent_vec": [1.0, 0.0],
                    "glyph_centers": line_centers,
                    "strokes": line_strokes,
                }
            )

    slug = re.sub(r"[^a-z0-9_]+", "_", phrase.lower()).strip("_")[:28] or "runes"
    poem_fks = [pm["entity_id"] for pm in semantic_ctx["rune_poems"][:16]]
    epig_fks = [ep["signum"] for ep in semantic_ctx["epigraphic_parallels"][:8]]

    program: dict[str, Any] = {
        "ir_version": "1.0",
        "tradition_id": "old_norse_runic",
        "entity_id": f"old_norse:{render_mode}:{futhark_variant}:{slug}",
        "order_mode": "physical_fabrication_order",
        "canvas": {
            "width": round(canvas_w, 2),
            "height": round(canvas_h, 2),
            "units": "px",
            "physical_width_mm": 80.0,
        },
        "semantic_plan": {
            "intent_or_tokens": [v["lemma"] for v in verified],
            "canonical_tables": ["old_norse_lexicon", "old_norse_rune_poems", "old_norse_runic_inscriptions"],
            "foreign_keys": poem_fks + epig_fks,
            "historical_notes": [
                f"Transliteration ({engine_used}): {rune_text}",
                f"Render mode={render_mode}, writing_direction={writing_direction}, twig_ductus_mode={twig_ductus_mode}, preserve_repeats={preserve_repeats}.",
                semantic_ctx["excluded_sacrificial_verbs_note"],
                *(
                    [
                        "coaxial_stave uses a modern single-axis stacked bindrune layout (ductus_provenance='traditional_algorithmic'), "
                        "distinct from Viking-Age horizontal shared-stave ligatures surveyed in MacLeod (2002, Runrön 15)."
                    ]
                    if render_mode == "coaxial_stave"
                    else []
                ),
            ],
            "recitation_refs": [
                "Hávamál 144 (carving verbs only: ráða → rísta → fá → freista)",
                *[f"{pm['poem_tradition']} {pm['rune_name']} ({pm['rune_char']})" for pm in semantic_ctx["rune_poems"][:6]],
            ],
            "verified_lemmas": verified,
            "rune_text": rune_text,
            "rune_poems": semantic_ctx["rune_poems"],
            "epigraphic_parallels": semantic_ctx["epigraphic_parallels"],
            **(
                {"epigraphic_scope_note": semantic_ctx["epigraphic_scope_note"]}
                if "epigraphic_scope_note" in semantic_ctx
                else {}
            ),
        },
        "phases": [
            {
                "phase_id": "1_rada_semantic_selection",
                "phase_order": 1,
                "label": "Ráða — Semantic & Lexical Selection (Zoëga 1910 + Rune Poems)",
                "ductus_provenance": "traditional_algorithmic" if render_mode == "coaxial_stave" else "attested_scribal_epigraphic",
                "recitation_refs": ["Hávamál 144: veiztu hvé ráða skal"],
                "units": [],
            },
            {
                "phase_id": "2_rista_carving",
                "phase_order": 2,
                "label": f"Rísta — Single-Line Runic Carving ({render_mode}, {twig_ductus_mode})",
                "ductus_provenance": "traditional_algorithmic" if render_mode == "coaxial_stave" else "attested_scribal_epigraphic",
                "recitation_refs": ["Hávamál 144: veiztu hvé rísta skal"],
                "units": units,
            },
            {
                "phase_id": "3_fa_coloring_guide",
                "phase_order": 3,
                "label": "Fá — Pigment / Reddening Guide along Carved Grooves",
                "ductus_provenance": "traditional_algorithmic" if render_mode == "coaxial_stave" else "attested_scribal_epigraphic",
                "recitation_refs": ["Hávamál 144: veiztu hvé fá skal"],
                "units": [],
            },
            {
                "phase_id": "4_freista_recitation_verification",
                "phase_order": 4,
                "label": "Freista — Vocal Naming & Verification",
                "ductus_provenance": "traditional_algorithmic" if render_mode == "coaxial_stave" else "attested_scribal_epigraphic",
                "recitation_refs": ["Hávamál 144: veiztu hvé freista skal"],
                "units": [],
            },
        ],
    }

    validate_stroke_program(program)
    return program


def verify_and_render_runes(
    sqlite_path: Path,
    lemmas: list[str],
    out_dir: Path,
    futhark_variant: str = "younger_long_branch",
    outline_text: bool = False,
    filename_suffix: str = "",
    writing_direction: str = "ltr",
    twig_ductus_mode: str = "converging_downcut",
    preserve_repeats: bool = False,
    emit_stroke_ir: bool = False,
    distinguish_nasal_ass: bool = False,
) -> dict[str, Any]:
    if futhark_variant not in VALID_FUTHARK_VARIANTS:
        raise ValueError(f"非法卢恩变体: {futhark_variant!r}")
    verified = _lookup_verified_lemmas(sqlite_path, lemmas)
    phrase = " ".join(v["lemma"] for v in verified)
    rune_text, engine_used = transliterate_old_norse(phrase, futhark_variant, preserve_repeats=preserve_repeats, distinguish_nasal_ass=distinguish_nasal_ass)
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
    nasal_tag = "|nasal_ass" if distinguish_nasal_ass else ""
    h8 = hashlib.sha256(f"{futhark_variant}|{phrase}{nasal_tag}".encode("utf-8")).hexdigest()[:8]
    svg_text = "\n".join(els)
    stem = f"runes_{futhark_variant}_{slug}_{h8}{filename_suffix}"
    svg_path, audit_path = out_dir / f"{stem}.svg", out_dir / f"{stem}.audit.json"
    svg_path.write_text(svg_text, encoding="utf-8", newline="\n")
    font_manifest_sha = None
    if outline_text:
        from mcp_server.engines.svg_text_outliner import get_font_manifest_sha256

        font_manifest_sha = get_font_manifest_sha256()
    audit: dict[str, Any] = {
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
    res: dict[str, Any] = {"svg_path": str(svg_path), "audit_path": str(audit_path), "audit": audit}
    if emit_stroke_ir:
        prog = compile_runic_stroke_program(
            sqlite_path,
            lemmas,
            futhark_variant=futhark_variant,
            render_mode="inscription",
            writing_direction=writing_direction,
            twig_ductus_mode=twig_ductus_mode,
            preserve_repeats=preserve_repeats,
            distinguish_nasal_ass=distinguish_nasal_ass,
        )
        ir_path = out_dir / f"{stem}.strokes.json"
        ir_path.write_text(json.dumps(prog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        audit["strokes_ir_path"] = str(ir_path)
        res["strokes_ir_path"] = str(ir_path)
        res["semantic_context"] = {
            "rune_poems": prog["semantic_plan"]["rune_poems"],
            "epigraphic_parallels": prog["semantic_plan"]["epigraphic_parallels"],
        }
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    return res


def render_coaxial_bindrune(
    sqlite_path: Path,
    lemmas: list[str],
    out_dir: Path,
    futhark_variant: str = "younger_long_branch",
    outline_text: bool = False,
    filename_suffix: str = "",
    ligature_mode: str = "historical_ligature",
    twig_ductus_mode: str = "converging_downcut",
    writing_direction: str = "ltr",
    preserve_repeats: bool = False,
    emit_stroke_ir: bool = False,
    distinguish_nasal_ass: bool = False,
) -> dict[str, Any]:
    """Render a deterministic coaxial or historical-ligature bindrune using ductus_glyphs.py with Zoega closed-set gate."""
    if futhark_variant not in VALID_FUTHARK_VARIANTS:
        raise ValueError(f"非法卢恩变体: {futhark_variant!r}")
    if ligature_mode not in VALID_LIGATURE_MODES:
        raise ValueError(f"非法合体卢恩模式: {ligature_mode!r}（允许: {sorted(VALID_LIGATURE_MODES)}）")
    if twig_ductus_mode not in VALID_TWIG_DUCTUS_MODES:
        raise ValueError(f"非法支干刀向模式: {twig_ductus_mode!r}")
    if writing_direction not in VALID_WRITING_DIRECTIONS:
        raise ValueError(f"非法书写方向: {writing_direction!r}")

    verified = _lookup_verified_lemmas(sqlite_path, lemmas)
    phrase = " ".join(v["lemma"] for v in verified)
    rune_text, engine_used = transliterate_old_norse(phrase, futhark_variant, preserve_repeats=preserve_repeats, distinguish_nasal_ass=distinguish_nasal_ass)

    constituent_runes: list[str] = []
    for ch in rune_text:
        if ch in RUNIC_DUCTUS and ch != "᛬":
            if preserve_repeats or ch not in constituent_runes:
                constituent_runes.append(ch)
    if not constituent_runes:
        raise ValueError(f"转写结果未包含可几何构图的卢恩符文: {rune_text!r}")

    svg_w, svg_h = 800, 900
    cx, cy = 400.0, 340.0
    n = len(constituent_runes)
    slot_audit: list[dict[str, Any]] = []

    prog_preview = compile_runic_stroke_program(
        sqlite_path,
        lemmas,
        futhark_variant=futhark_variant,
        render_mode=ligature_mode,
        writing_direction=writing_direction,
        twig_ductus_mode=twig_ductus_mode,
        preserve_repeats=preserve_repeats,
        distinguish_nasal_ass=distinguish_nasal_ass,
    )
    p_w = float(prog_preview["canvas"]["width"])
    p_h = float(prog_preview["canvas"]["height"])
    sc = min(480.0 / p_w, 420.0 / p_h)
    ox = cx - p_w * sc * 0.5
    oy = cy - p_h * sc * 0.5

    if ligature_mode == "coaxial_stave":
        coax_paths: list[str] = []
        for phase in prog_preview["phases"]:
            for unit in phase["units"]:
                g_centers = unit.get("glyph_centers", [])
                stave_h = 540.0
                slot_h = min(170.0, (stave_h - 40.0) / max(1, n))
                slot_w = slot_h * 0.92
                for i, rch in enumerate(constituent_runes):
                    gcy = g_centers[i][1] if i < len(g_centers) else 360.0
                    slot_audit.append(
                        {
                            "rune": rch,
                            "slot_index": i,
                            "slot_cy_px": round(oy + gcy * sc, 3),
                            "slot_h_px": round(slot_h * sc, 3),
                            "slot_w_px": round(slot_w * sc, 3),
                            "aspect_w_over_h": round(slot_w / slot_h, 4) if slot_h > 0 else 0.92,
                        }
                    )
                for st in unit["strokes"]:
                    is_master = st["seq_id"] == 1
                    role_attr = "master_stave" if is_master else "bindrune_twig"
                    sw = 14.0 if is_master else 10.0
                    coax_paths.append(
                        f'    <path d="{escape(st["d"])}" fill="none" stroke="#1A1714" stroke-width="{sw / sc:.2f}" '
                        f'stroke-linecap="round" data-role="{role_attr}" data-stroke-seq="{st["seq_id"]}" '
                        f'data-label-note="{escape(st["note"])}"/>'
                    )
        geometry_group = [
            f'  <g transform="translate({ox:.2f},{oy:.2f}) scale({sc:.4f})" data-role="coaxial_bindrune_geometry" '
            f'data-label-note="Modern coaxial bindrune (traditional_algorithmic); {n} constituent runes">',
            *coax_paths,
            '  </g>',
        ]
    else:
        lig_paths: list[str] = []
        for phase in prog_preview["phases"]:
            for unit in phase["units"]:
                for st in unit["strokes"]:
                    sw = 12.0 if st["stroke_role"] == "main_stave" else 9.0
                    lig_paths.append(
                        f'    <path d="{escape(st["d"])}" fill="none" stroke="#1A1714" stroke-width="{sw / sc:.2f}" '
                        f'stroke-linecap="round" data-role="bindrune_{escape(st["stroke_role"])}" data-stroke-seq="{st["seq_id"]}" '
                        f'data-label-note="{escape(st["note"])}"/>'
                    )
        geometry_group = [
            f'  <g transform="translate({ox:.2f},{oy:.2f}) scale({sc:.4f})" data-role="historical_ligature_geometry">',
            *lig_paths,
            '  </g>',
        ]
        for i, rch in enumerate(constituent_runes):
            slot_audit.append({"rune": rch, "slot_index": i, "mode": "historical_ligature"})

    els = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" viewBox="0 0 {svg_w} {svg_h}" data-text-mode="{"outlined" if outline_text else "text"}" data-render-kind="{escape(ligature_mode)}">',
        f'  <title>Bindrune ({escape(ligature_mode)}): {escape(phrase)}</title>',
        '  <rect width="100%" height="100%" fill="#F6F3EC" data-role="canvas_background"/>',
        f'  <circle cx="{cx}" cy="{cy}" r="268" fill="none" stroke="#8C7B65" stroke-width="2.5" stroke-dasharray="6 4" data-role="bindrune_enclosure"/>',
        *geometry_group,
        f'  <line x1="48" y1="642" x2="{svg_w - 48}" y2="642" stroke="#2C2824" stroke-width="2"/>',
        _emit_runic_text(f"Bindrune ({ligature_mode}): {phrase} ({futhark_variant})", 48.0, 676.0, 18.0, "#1A1714", script="serif", anchor="start", bold=True, outline_text=outline_text),
        _emit_runic_text(f"Constituent Runes ({n}): " + " ".join(constituent_runes), 48.0, 712.0, 22.0, "#2C2824", script="runic", anchor="start", bold=False, outline_text=outline_text),
    ]

    py = 748
    for v in verified[:6]:
        defn_raw = str(v["definition"])
        defn_clip = (defn_raw[:48] + "...") if len(defn_raw) > 48 else defn_raw
        line_txt = f"- {v['lemma']} ({v['pos']}) -- {defn_clip} [{v['witness_id']}]"
        els.append(_emit_runic_text(line_txt, 48.0, float(py), 11.0, "#5A534A", script="mono", anchor="start", bold=False, outline_text=outline_text))
        py += 20
    els.append("</svg>")

    out_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9_]+", "_", phrase.lower()).strip("_")[:28] or "bindrune"
    mode_tag = "" if ligature_mode == "coaxial_stave" else f"_{ligature_mode}"
    nasal_tag = "|nasal_ass" if distinguish_nasal_ass else ""
    h8 = hashlib.sha256(f"bindrune|{ligature_mode}|{twig_ductus_mode}|{preserve_repeats}|{futhark_variant}|{phrase}{nasal_tag}".encode("utf-8")).hexdigest()[:8]
    svg_text = "\n".join(els) + "\n"
    stem = f"bindrune_{futhark_variant}_{slug}_{h8}{mode_tag}{filename_suffix}"
    svg_path = out_dir / f"{stem}.svg"
    audit_path = out_dir / f"{stem}.audit.json"
    svg_path.write_text(svg_text, encoding="utf-8", newline="\n")

    font_manifest_sha = None
    if outline_text:
        from mcp_server.engines.svg_text_outliner import get_font_manifest_sha256
        font_manifest_sha = get_font_manifest_sha256()

    audit: dict[str, Any] = {
        "tradition_id": "old_norse_runic",
        "render_kind": "coaxial_bindrune" if ligature_mode == "coaxial_stave" else ligature_mode,
        "ligature_mode": ligature_mode,
        "twig_ductus_mode": twig_ductus_mode,
        "writing_direction": writing_direction,
        "preserve_repeats": preserve_repeats,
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
    res: dict[str, Any] = {"svg_path": str(svg_path), "audit_path": str(audit_path), "audit": audit}
    if "epigraphic_scope_note" in prog_preview["semantic_plan"]:
        audit["epigraphic_scope_note"] = prog_preview["semantic_plan"]["epigraphic_scope_note"]
    if emit_stroke_ir:
        prog = prog_preview
        ir_path = out_dir / f"{stem}.strokes.json"
        ir_path.write_text(json.dumps(prog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        audit["strokes_ir_path"] = str(ir_path)
        res["strokes_ir_path"] = str(ir_path)
        sem_ctx_out: dict[str, Any] = {
            "rune_poems": prog["semantic_plan"]["rune_poems"],
            "epigraphic_parallels": prog["semantic_plan"]["epigraphic_parallels"],
        }
        if "epigraphic_scope_note" in prog["semantic_plan"]:
            sem_ctx_out["epigraphic_scope_note"] = prog["semantic_plan"]["epigraphic_scope_note"]
        res["semantic_context"] = sem_ctx_out
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return res
