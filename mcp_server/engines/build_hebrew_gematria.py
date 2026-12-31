#!/usr/bin/env python3
"""
WLC 希伯来经文精准 Gematria 预计算索引构建器与零心算计算模块（v5.0.0 / 2.0.0）。

严格确定性规则（支持所罗门与古典卡巴拉希伯来语料体系）：
  - standard (Mispar Hechrachi): א=1..ט=9, י=10..צ=90, ק=100..ת=400; 词尾形 ך=20, ם=40, ן=50, ף=80, ץ=90
  - gadol (Mispar Gadol): 词尾形 ך=500, ם=600, ן=700, ף=800, ץ=900
  - katan (Mispar Katan): 逐字母约简至 1..9 (א/י/ק=1, ב/כ/ך/ר=2, ..., ט/צ/ץ=9) 后求和
  - Temurah:
    * atbash: 5 词尾形归并至基础 22 字母后镜像 (i -> 21 - i)
    * albam: 5 词尾形归并至基础 22 字母后半表对调 (i -> (i + 11) % 22)
    * avgad: 基础 22 字母循环后移一位 (i -> (i + 1) % 22)
    * wheel_22: 基础 22 字母按 wheel_shift ∈ [1, 21] 非退化循环移位 (i -> (i + wheel_shift) % 22)
  - 72 Shem HaMephorash: 严格由 WLC《出埃及记》14:19(正序) + 14:20(逆序) + 14:21(正序) 牛耕派生
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_SQLITE = ROOT / "dist" / "canon.sqlite"

BASE_22 = "אבגדהוזחטיכלמנסעפצקרשת"
BASE_22_INDEX: dict[str, int] = {ch: idx for idx, ch in enumerate(BASE_22)}
FINAL_TO_BASE = {"ך": "כ", "ם": "מ", "ן": "נ", "ף": "פ", "ץ": "צ"}
BASE_TO_FINAL = {v: k for k, v in FINAL_TO_BASE.items()}

STANDARD_MAP: dict[str, int] = {
    "א": 1, "ב": 2, "ג": 3, "ד": 4, "ה": 5, "ו": 6, "ז": 7, "ח": 8, "ט": 9,
    "י": 10, "כ": 20, "ל": 30, "מ": 40, "נ": 50, "ס": 60, "ע": 70, "פ": 80, "צ": 90,
    "ק": 100, "ר": 200, "ש": 300, "ת": 400,
    "ך": 20, "ם": 40, "ן": 50, "ף": 80, "ץ": 90,
}

GADOL_MAP: dict[str, int] = {
    **STANDARD_MAP,
    "ך": 500, "ם": 600, "ן": 700, "ף": 800, "ץ": 900,
}

KATAN_MAP: dict[str, int] = {}
for _ch, _val in STANDARD_MAP.items():
    _r = _val
    while _r >= 10:
        _r = _r // 10 if _r % 10 == 0 else sum(int(d) for d in str(_r))
    KATAN_MAP[_ch] = _r

ATBASH_MAP: dict[str, str] = {BASE_22[i]: BASE_22[21 - i] for i in range(22)}
ALBAM_MAP: dict[str, str] = {BASE_22[i]: BASE_22[(i + 11) % 22] for i in range(22)}
AVGAD_MAP: dict[str, str] = {BASE_22[i]: BASE_22[(i + 1) % 22] for i in range(22)}

SUPPORTED_TEMURAH_CIPHERS = ("atbash", "albam", "avgad", "wheel_22")

_NIQQUD_RE = re.compile(r"[\u0591-\u05C7]")
_ALLOWED_HEBREW = set(STANDARD_MAP.keys()) | {" "}


def normalize_hebrew_consonants(text: str) -> str:
    """Validate and normalize Hebrew consonantal text; strictly reject Latin letters or non-Hebrew garbage."""
    if not isinstance(text, str):
        raise ValueError("hebrew_text 必须为字符串")
    stripped = _NIQQUD_RE.sub("", text).replace("\u05BE", " ")  # Maqaf -> space
    cleaned = " ".join(stripped.split())
    if not cleaned:
        raise ValueError("hebrew_text 不能为空")
    bad = [ch for ch in cleaned if ch not in _ALLOWED_HEBREW]
    if bad:
        raise ValueError(f"检测到非法非希伯来字符（禁止混入拉丁字母或符号）: {bad[:8]!r}")
    return cleaned


def compute_hebrew_gematria(text: str) -> dict[str, Any]:
    """Deterministically compute standard, gadol, katan totals plus Atbash and Albam ciphers."""
    norm = normalize_hebrew_consonants(text)
    letters = [ch for ch in norm if ch != " "]
    std_val = sum(STANDARD_MAP[ch] for ch in letters)
    gadol_val = sum(GADOL_MAP[ch] for ch in letters)
    katan_val = sum(KATAN_MAP[ch] for ch in letters)

    def _cipher(cmap: dict[str, str]) -> str:
        out = []
        for ch in norm:
            if ch == " ":
                out.append(" ")
            else:
                base = FINAL_TO_BASE.get(ch, ch)
                out.append(cmap[base])
        return "".join(out)

    return {
        "normalized_hebrew": norm,
        "letter_count": len(letters),
        "word_count": len(norm.split()),
        "standard": std_val,
        "gadol": gadol_val,
        "katan": katan_val,
        "atbash": _cipher(ATBASH_MAP),
        "albam": _cipher(ALBAM_MAP),
    }


def compute_hebrew_temurah(
    text: str,
    cipher: str = "atbash",
    wheel_shift: int = 1,
) -> dict[str, Any]:
    """Deterministically compute classical Kabbalistic Temurah letter permutations."""
    if not isinstance(cipher, str) or cipher not in SUPPORTED_TEMURAH_CIPHERS:
        raise ValueError(f"cipher 必须为 {SUPPORTED_TEMURAH_CIPHERS} 之一，当前: {cipher!r}")
    if isinstance(wheel_shift, bool) or not isinstance(wheel_shift, int):
        raise ValueError(f"wheel_shift 必须为严格整数（禁止布尔值），当前: {wheel_shift!r}")
    if cipher == "wheel_22":
        if not (1 <= wheel_shift <= 21):
            raise ValueError(f"wheel_22 模式下 wheel_shift 必须在 [1, 21] 非零范围内，当前: {wheel_shift}")
    elif not (0 <= wheel_shift <= 21):
        raise ValueError(f"wheel_shift 必须在 [0, 21] 范围内，当前: {wheel_shift}")

    norm = normalize_hebrew_consonants(text)
    if cipher == "atbash":
        cmap = ATBASH_MAP
        effective_shift: int | None = None
    elif cipher == "albam":
        cmap = ALBAM_MAP
        effective_shift = 11
    elif cipher == "avgad":
        cmap = AVGAD_MAP
        effective_shift = 1
    else:
        cmap = {BASE_22[i]: BASE_22[(i + wheel_shift) % 22] for i in range(22)}
        effective_shift = wheel_shift

    out_chars: list[str] = []
    for ch in norm:
        if ch == " ":
            out_chars.append(" ")
        else:
            out_chars.append(cmap[FINAL_TO_BASE.get(ch, ch)])
    transformed = "".join(out_chars)

    src_gem = compute_hebrew_gematria(norm)
    dst_gem = compute_hebrew_gematria(transformed)
    return {
        "normalized_hebrew": norm,
        "cipher": cipher,
        "wheel_shift": effective_shift,
        "transformed_hebrew": transformed,
        "source_gematria": {
            "standard": src_gem["standard"],
            "gadol": src_gem["gadol"],
            "katan": src_gem["katan"],
        },
        "transformed_gematria": {
            "standard": dst_gem["standard"],
            "gadol": dst_gem["gadol"],
            "katan": dst_gem["katan"],
        },
    }


def derive_shem_72_from_wlc(
    exod_14_19: str,
    exod_14_20: str,
    exod_14_21: str,
) -> list[dict[str, Any]]:
    """
    Deterministically derive the 72 three-letter Shem HaMephorash triplets via boustrophedon:
      v19[i] (forward) + v20[71 - i] (reverse) + v21[i] (forward), i = 0..71.

    Preserves BOTH raw_wlc_triplet (exact consonantal character forms from WLC) and
    orthographic_triplet (normalized non-final initials/medials + proper final sofit at pos 3).
    """
    l19 = [ch for ch in normalize_hebrew_consonants(exod_14_19) if ch != " "]
    l20 = [ch for ch in normalize_hebrew_consonants(exod_14_20) if ch != " "]
    l21 = [ch for ch in normalize_hebrew_consonants(exod_14_21) if ch != " "]
    if len(l19) != 72 or len(l20) != 72 or len(l21) != 72:
        raise ValueError(
            f"Exod.14.19-21 每节必须严格包含 72 个希伯来辅音，当前长度: "
            f"14:19={len(l19)}, 14:20={len(l20)}, 14:21={len(l21)}"
        )

    results: list[dict[str, Any]] = []
    for idx in range(72):
        raw = l19[idx] + l20[71 - idx] + l21[idx]
        c0 = FINAL_TO_BASE.get(raw[0], raw[0])
        c1 = FINAL_TO_BASE.get(raw[1], raw[1])
        c2_base = FINAL_TO_BASE.get(raw[2], raw[2])
        c2 = BASE_TO_FINAL.get(c2_base, c2_base)
        ortho = c0 + c1 + c2
        results.append(
            {
                "name_index": idx + 1,
                "raw_wlc_triplet": raw,
                "orthographic_triplet": ortho,
                "exod_14_19_offset": idx + 1,
                "exod_14_20_offset": 72 - idx,
                "exod_14_21_offset": idx + 1,
                "gematria_standard": sum(STANDARD_MAP[ch] for ch in ortho),
                "gematria_gadol": sum(GADOL_MAP[ch] for ch in ortho),
                "gematria_katan": sum(KATAN_MAP[ch] for ch in ortho),
            }
        )
    return results


# =============================================================================
# Wave 6C (v5.3.0): Advanced Classical Hebrew Gematria (Siduri, Kidmi, Perati,
# Aiq Beker 9-Chambers, 4-World Lurianic Milui) & Ana BeKoach 42-Letter Name
# =============================================================================

SIDURI_BASE22_MAP: dict[str, int] = {
    **{BASE_22[i]: i + 1 for i in range(22)},
    "ך": 11, "ם": 13, "ן": 14, "ף": 17, "ץ": 18,
}

SIDURI_27_MAP: dict[str, int] = {
    **{BASE_22[i]: i + 1 for i in range(22)},
    "ך": 23, "ם": 24, "ן": 25, "ף": 26, "ץ": 27,
}

KIDMI_MAP: dict[str, int] = {}
for _idx, _ch in enumerate(BASE_22):
    KIDMI_MAP[_ch] = sum(STANDARD_MAP[BASE_22[k]] for k in range(_idx + 1))
for _fin, _base in FINAL_TO_BASE.items():
    KIDMI_MAP[_fin] = KIDMI_MAP[_base]

PERATI_MAP: dict[str, int] = {_ch: _val * _val for _ch, _val in STANDARD_MAP.items()}

AIQ_BEKER_CHAMBERS: tuple[dict[str, Any], ...] = (
    {"chamber": 1, "letters": ["א", "י", "ק"], "values": [1, 10, 100]},
    {"chamber": 2, "letters": ["ב", "כ", "ך", "ר"], "values": [2, 20, 500, 200]},
    {"chamber": 3, "letters": ["ג", "ל", "ש"], "values": [3, 30, 300]},
    {"chamber": 4, "letters": ["ד", "מ", "ם", "ת"], "values": [4, 40, 600, 400]},
    {"chamber": 5, "letters": ["ה", "נ", "ן"], "values": [5, 50, 700]},
    {"chamber": 6, "letters": ["ו", "ס"], "values": [6, 60]},
    {"chamber": 7, "letters": ["ז", "ע"], "values": [7, 70]},
    {"chamber": 8, "letters": ["ח", "פ", "ף"], "values": [8, 80, 800]},
    {"chamber": 9, "letters": ["ט", "צ", "ץ"], "values": [9, 90, 900]},
)

AIQ_BEKER_REDUCED_MAP: dict[str, int] = {
    ch: ch_spec["chamber"]
    for ch_spec in AIQ_BEKER_CHAMBERS
    for ch in ch_spec["letters"]
}

# Classical Lurianic Four-World Milui (Full Letter-Name Spellings, Etz Chaim):
#   - av_72  (Atziluth): י=יוד(20), ה=הי(15), ו=ויו(22) -> יהוה = 20+15+22+15 = 72
#   - sag_63 (Beriah)  : י=יוד(20), ה=הי(15), ו=ואו(13) -> יהוה = 20+15+13+15 = 63
#   - mah_45 (Yetzirah): י=יוד(20), ה=הא(6),  ו=ואו(13) -> יהוה = 20+6+13+6  = 45
#   - ban_52 (Asiyah)  : י=יוד(20), ה=הה(10), ו=וו(12)  -> יהוה = 20+10+12+10 = 52
_COMMON_MILUI_BASE: dict[str, str] = {
    "א": "אלף",
    "ב": "בית",
    "ג": "גימל",
    "ד": "דלת",
    "ז": "זין",
    "ח": "חית",
    "ט": "טית",
    "י": "יוד",
    "כ": "כף",
    "ל": "למד",
    "מ": "מם",
    "נ": "נון",
    "ס": "סמך",
    "ע": "עין",
    "צ": "צדי",
    "ק": "קוף",
    "ר": "ריש",
    "ש": "שין",
    "ת": "תו",
}

MILUI_SPELLINGS: dict[str, dict[str, str]] = {
    "av_72": {**_COMMON_MILUI_BASE, "ה": "הי", "ו": "ויו", "פ": "פי"},
    "sag_63": {**_COMMON_MILUI_BASE, "ה": "הי", "ו": "ואו", "פ": "פי"},
    "mah_45": {**_COMMON_MILUI_BASE, "ה": "הא", "ו": "ואו", "פ": "פא"},
    "ban_52": {**_COMMON_MILUI_BASE, "ה": "הה", "ו": "וו", "פ": "פא"},
}
for _mvar, _mtable in MILUI_SPELLINGS.items():
    for _fin, _base in FINAL_TO_BASE.items():
        _mtable[_fin] = _mtable[_base]

SUPPORTED_MILUI_VARIANTS = ("av_72", "sag_63", "mah_45", "ban_52")

# Public Domain liturgical Hebrew poem Ana BeKoach (attributed to R. Nehunya ben HaKanah)
ANA_BEKOACH_7_LINES: tuple[tuple[int, tuple[str, ...], str, str], ...] = (
    (1, ("אנא", "בכח", "גדלת", "ימינך", "תתיר", "צרורה"), "Chesed (חסד)", "Day 1 (Sunday)"),
    (2, ("קבל", "רנת", "עמך", "שגבנו", "טהרנו", "נורא"), "Gevurah (גבורה)", "Day 2 (Monday)"),
    (3, ("נא", "גבור", "דורשי", "יחודך", "כבבת", "שמרם"), "Tiferet (תפארת)", "Day 3 (Tuesday)"),
    (4, ("ברכם", "טהרם", "רחמי", "צדקתך", "תמיד", "גמלם"), "Netzach (נצח)", "Day 4 (Wednesday)"),
    (5, ("חסין", "קדוש", "ברב", "טובך", "נהל", "עדתך"), "Hod (הוד)", "Day 5 (Thursday)"),
    (6, ("יחיד", "גאה", "לעמך", "פנה", "זוכרי", "קדשתך"), "Yesod (יסוד)", "Day 6 (Friday)"),
    (7, ("שועתנו", "קבל", "ושמע", "צעקתנו", "יודע", "תעלומות"), "Malkuth (מלכות)", "Day 7 (Sabbath)"),
)


def compute_advanced_hebrew_gematria(
    text: str,
    milui_variant: str = "av_72",
) -> dict[str, Any]:
    """Zero-mental-math advanced Kabbalistic Gematria: Siduri, Kidmi, Perati, Aiq Beker, and 4-World Milui."""
    if not isinstance(milui_variant, str) or milui_variant not in SUPPORTED_MILUI_VARIANTS:
        raise ValueError(f"milui_variant 必须为 {SUPPORTED_MILUI_VARIANTS} 之一，当前: {milui_variant!r}")

    norm = normalize_hebrew_consonants(text)
    letters = [ch for ch in norm if ch != " "]

    siduri_val = sum(SIDURI_BASE22_MAP[ch] for ch in letters)
    siduri_27_val = sum(SIDURI_27_MAP[ch] for ch in letters)
    kidmi_val = sum(KIDMI_MAP[ch] for ch in letters)
    perati_val = sum(PERATI_MAP[ch] for ch in letters)

    chamber_breakdown = [
        {
            "letter": ch,
            "chamber": AIQ_BEKER_REDUCED_MAP[ch],
            "standard_value": STANDARD_MAP[ch],
        }
        for ch in letters
    ]
    aiq_beker_total = sum(item["chamber"] for item in chamber_breakdown)

    milui_all_four: dict[str, dict[str, Any]] = {}
    for var_id in SUPPORTED_MILUI_VARIANTS:
        mtable = MILUI_SPELLINGS[var_id]
        spelled_words = [mtable[ch] for ch in letters]
        val = sum(STANDARD_MAP[c] for w in spelled_words for c in w)
        milui_all_four[var_id] = {
            "variant": var_id,
            "spelled_letters": spelled_words,
            "spelled_joined": " ".join(spelled_words),
            "value": val,
        }

    return {
        "normalized_hebrew": norm,
        "letter_count": len(letters),
        "siduri": siduri_val,
        "siduri_sofit_27": siduri_27_val,
        "kidmi": kidmi_val,
        "perati": perati_val,
        "aiq_beker": {
            "reduced_total": aiq_beker_total,
            "letter_chambers": chamber_breakdown,
            "nine_chambers_table": [dict(c) for c in AIQ_BEKER_CHAMBERS],
        },
        "milui_selected": milui_all_four[milui_variant],
        "milui_four_worlds": milui_all_four,
    }


def derive_ana_bekoach_42_name() -> dict[str, Any]:
    """Derive the 42-letter Divine Name (Shem Mem-Bet) in real time via Notarikon from the 42 words of Ana BeKoach."""
    lines_out: list[dict[str, Any]] = []
    all_letters: list[str] = []
    total_words = 0

    for line_no, words, sephirah_corr, weekday_corr in ANA_BEKOACH_7_LINES:
        norm_words = [normalize_hebrew_consonants(w) for w in words]
        if len(norm_words) != 6 or any(" " in nw for nw in norm_words):
            raise ValueError(f"Ana BeKoach line {line_no} must contain 6 single Hebrew words")
        total_words += len(norm_words)
        initials = [nw[0] for nw in norm_words]
        # Classical orthographic rule in Shem Mem-Bet: final letter of line 2 (Nun of נורא) uses final form ן (קרעשטן)
        initials[-1] = BASE_TO_FINAL.get(initials[-1], initials[-1])
        six_str = "".join(initials)
        line_gem = sum(STANDARD_MAP[ch] for ch in six_str)
        lines_out.append(
            {
                "line_number": line_no,
                "liturgical_words": list(norm_words),
                "six_letter_notarikon": six_str,
                "split_triplets": [six_str[:3], six_str[3:]],
                "gematria_standard": line_gem,
                "sephirah_correspondence": sephirah_corr,
                "weekday_correspondence": weekday_corr,
            }
        )
        all_letters.append(six_str)

    full_42 = "".join(all_letters)
    if total_words != 42 or len(full_42) != 42:
        raise ValueError(f"Ana BeKoach Notarikon derivation invariant failed: words={total_words}, letters={len(full_42)}")

    return {
        "full_42_letter_name": full_42,
        "total_words": total_words,
        "total_letters": len(full_42),
        "gematria_standard_total": sum(ln["gematria_standard"] for ln in lines_out),
        "lines": lines_out,
        "witness_id": "sefer_yetzirah_pd_hebrew",
        "locator": "Classical Siddur Liturgical Poem Ana BeKoach (attr. R. Nehunya ben HaKanah, 42-word Notarikon Shem Mem-Bet)",
    }


def build_gematria_tables(sqlite_path: Path) -> dict[str, int]:
    conn = sqlite3.connect(sqlite_path)
    cur = conn.cursor()
    cur.execute("PRAGMA foreign_keys = ON;")
    cur.executescript(
        """
        DROP TABLE IF EXISTS hebrew_word_gematria;
        DROP TABLE IF EXISTS hebrew_verse_gematria;
        CREATE TABLE hebrew_verse_gematria (
            osis_id TEXT PRIMARY KEY REFERENCES hebrew_verses(osis_id),
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'solomon_clavicula_1889'),
            standard_total INTEGER NOT NULL,
            gadol_total INTEGER NOT NULL,
            katan_total INTEGER NOT NULL,
            letter_count INTEGER NOT NULL,
            word_count INTEGER NOT NULL
        );
        CREATE INDEX idx_hvg_std ON hebrew_verse_gematria(standard_total);
        CREATE INDEX idx_hvg_gadol ON hebrew_verse_gematria(gadol_total);
        CREATE INDEX idx_hvg_katan ON hebrew_verse_gematria(katan_total);

        CREATE TABLE hebrew_word_gematria (
            consonantal_word TEXT PRIMARY KEY,
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'solomon_clavicula_1889'),
            standard_value INTEGER NOT NULL,
            gadol_value INTEGER NOT NULL,
            katan_value INTEGER NOT NULL,
            occurrence_count INTEGER NOT NULL,
            sample_osis_id TEXT NOT NULL REFERENCES hebrew_verses(osis_id)
        );
        CREATE INDEX idx_hwg_std ON hebrew_word_gematria(standard_value);
        CREATE INDEX idx_hwg_gadol ON hebrew_word_gematria(gadol_value);
        CREATE INDEX idx_hwg_katan ON hebrew_word_gematria(katan_value);
        """
    )

    rows = cur.execute("SELECT osis_id, consonantal_hebrew FROM hebrew_verses ORDER BY osis_id ASC").fetchall()
    verse_batch: list[tuple[Any, ...]] = []
    word_stats: dict[str, list[Any]] = {}

    for osis_id, cons in rows:
        words = cons.split()
        std_tot = 0
        gadol_tot = 0
        katan_tot = 0
        ltr_cnt = 0
        for w in words:
            w_std = 0
            w_gadol = 0
            w_katan = 0
            for ch in w:
                if ch in STANDARD_MAP:
                    w_std += STANDARD_MAP[ch]
                    w_gadol += GADOL_MAP[ch]
                    w_katan += KATAN_MAP[ch]
                    ltr_cnt += 1
            std_tot += w_std
            gadol_tot += w_gadol
            katan_tot += w_katan
            entry = word_stats.get(w)
            if entry is None:
                word_stats[w] = [w_std, w_gadol, w_katan, 1, osis_id]
            else:
                entry[3] += 1
        verse_batch.append((osis_id, "solomon_clavicula_1889", std_tot, gadol_tot, katan_tot, ltr_cnt, len(words)))

    cur.executemany(
        "INSERT INTO hebrew_verse_gematria VALUES (?, ?, ?, ?, ?, ?, ?)",
        verse_batch,
    )
    word_batch = [
        (w, "solomon_clavicula_1889", st[0], st[1], st[2], st[3], st[4])
        for w, st in sorted(word_stats.items())
    ]
    cur.executemany(
        "INSERT INTO hebrew_word_gematria VALUES (?, ?, ?, ?, ?, ?, ?)",
        word_batch,
    )
    if cur.execute("PRAGMA foreign_key_check;").fetchall():
        raise RuntimeError("hebrew_*_gematria 外键完整性检查失败")
    cur.executemany(
        "INSERT OR REPLACE INTO build_metadata VALUES (?, ?)",
        [
            ("hebrew_verse_gematria_count", str(len(verse_batch))),
            ("hebrew_word_gematria_count", str(len(word_batch))),
        ],
    )
    conn.commit()
    conn.close()
    return {"verses": len(verse_batch), "words": len(word_batch)}


def run_self_test() -> None:
    # יהוה = 10 + 5 + 6 + 5 = 26, katan = 1 + 5 + 6 + 5 = 17
    yhwh = compute_hebrew_gematria("יהוה")
    assert yhwh["standard"] == 26 and yhwh["gadol"] == 26 and yhwh["katan"] == 17
    assert yhwh["atbash"] == "מצפצ"  # י->מ, ה->צ, ו->פ, ה->צ
    # שלום = 300+30+6+40 = 376 (standard), 300+30+6+600 = 936 (gadol), 3+3+6+4 = 16 (katan)
    shalom = compute_hebrew_gematria("שלום")
    assert shalom["standard"] == 376 and shalom["gadol"] == 936 and shalom["katan"] == 16
    # Albam check: א (idx 0) -> ל (idx 11), ב (idx 1) -> מ (idx 12)
    ab = compute_hebrew_gematria("אב")
    assert ab["albam"] == "למ" and ab["atbash"] == "תש"

    # Temurah checks (atbash, albam, avgad, wheel_22)
    t_atbash = compute_hebrew_temurah("יהוה", cipher="atbash")
    assert t_atbash["transformed_hebrew"] == "מצפצ"
    t_avgad = compute_hebrew_temurah("אבת", cipher="avgad")
    assert t_avgad["transformed_hebrew"] == "בגא"
    t_wheel = compute_hebrew_temurah("אבג", cipher="wheel_22", wheel_shift=3)
    assert t_wheel["transformed_hebrew"] == "דהו" and t_wheel["wheel_shift"] == 3

    # Strict bool / range rejection
    for bad_shift in (True, False, 0, -1, 22, "3"):
        try:
            compute_hebrew_temurah("אב", cipher="wheel_22", wheel_shift=bad_shift)  # type: ignore[arg-type]
            raise AssertionError(f"Expected ValueError for wheel_shift={bad_shift!r}")
        except ValueError:
            pass

    # Reject Latin injection
    try:
        compute_hebrew_gematria("YHWH")
        raise AssertionError("Expected ValueError for Latin input")
    except ValueError:
        pass

    # WLC Exod.14.19-21 72 Shem HaMephorash boustrophedon derivation check
    v19 = "ויסע מלאך האלהים ההלך לפני מחנה ישראל וילך מאחריהם ויסע עמוד הענן מפניהם ויעמד מאחריהם"
    v20 = "ויבא בין מחנה מצרים ובין מחנה ישראל ויהי הענן והחשך ויאר את הלילה ולא קרב זה אל זה כל הלילה"
    v21 = "ויט משה את ידו על הים ויולך יהוה את הים ברוח קדים עזה כל הלילה וישם את הים לחרבה ויבקעו המים"
    shem = derive_shem_72_from_wlc(v19, v20, v21)
    assert len(shem) == 72
    assert shem[0]["raw_wlc_triplet"] == "והו" and shem[0]["orthographic_triplet"] == "והו"
    assert shem[3]["raw_wlc_triplet"] == "עלמ" and shem[3]["orthographic_triplet"] == "עלם"
    assert shem[7]["raw_wlc_triplet"] == "ךהת" and shem[7]["orthographic_triplet"] == "כהת"
    assert shem[71]["raw_wlc_triplet"] == "םום" and shem[71]["orthographic_triplet"] == "מום"

    # Wave 6C: Four-world Milui & advanced Gematria + 42-letter Ana BeKoach Notarikon checks
    adv_yhwh = compute_advanced_hebrew_gematria("יהוה", milui_variant="av_72")
    m4 = adv_yhwh["milui_four_worlds"]
    assert m4["av_72"]["value"] == 72, f"Expected Av=72, got {m4['av_72']}"
    assert m4["sag_63"]["value"] == 63, f"Expected Sag=63, got {m4['sag_63']}"
    assert m4["mah_45"]["value"] == 45, f"Expected Mah=45, got {m4['mah_45']}"
    assert m4["ban_52"]["value"] == 52, f"Expected Ban=52, got {m4['ban_52']}"
    assert adv_yhwh["perati"] == 186  # 10^2 + 5^2 + 6^2 + 5^2
    assert adv_yhwh["siduri"] == 10 + 5 + 6 + 5  # י=10, ה=5, ו=6, ה=5 -> 26
    adv_abgd = compute_advanced_hebrew_gematria("אבגד")
    assert adv_abgd["kidmi"] == 1 + 3 + 6 + 10
    assert [c["chamber"] for c in compute_advanced_hebrew_gematria("איק בכר טצץ")["aiq_beker"]["letter_chambers"]] == [1, 1, 1, 2, 2, 2, 9, 9, 9]

    ab42 = derive_ana_bekoach_42_name()
    assert ab42["total_words"] == 42 and ab42["total_letters"] == 42 and len(ab42["full_42_letter_name"]) == 42
    assert ab42["lines"][0]["six_letter_notarikon"] == "אבגיתץ"
    assert ab42["lines"][-1]["six_letter_notarikon"] == "שקוצית"

    print(
        f"[PASS] build_hebrew_gematria 自检通过 "
        f"(יהוה=26/Atbash={yhwh['atbash']}, Avgad(אבת)={t_avgad['transformed_hebrew']}, "
        f"72-Shem #1={shem[0]['orthographic_triplet']}/#4={shem[3]['raw_wlc_triplet']}->{shem[3]['orthographic_triplet']}/"
        f"#8={shem[7]['raw_wlc_triplet']}->{shem[7]['orthographic_triplet']}/#72={shem[71]['raw_wlc_triplet']}->{shem[71]['orthographic_triplet']})"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Build WLC Hebrew Gematria tables in dist/canon.sqlite")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    args = parser.parse_args()
    if args.self_test:
        run_self_test()
        return
    stats = build_gematria_tables(args.sqlite)
    print(f"[PASS] 已预计算 WLC Gematria 索引: verses={stats['verses']}, unique_words={stats['words']}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[GEMATRIA BUILD FAILED] {exc}", file=sys.stderr)
        sys.exit(1)
