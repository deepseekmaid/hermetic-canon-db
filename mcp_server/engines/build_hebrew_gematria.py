#!/usr/bin/env python3
"""
WLC 希伯来经文精准 Gematria 预计算索引构建器与零心算计算模块（v3.8.2 / 0.10.2）。

严格确定性规则（仅限所罗门/希伯来语料体系，单体系隔离）：
  - standard (Mispar Hechrachi): א=1..ט=9, י=10..צ=90, ק=100..ת=400; 词尾形 ך=20, ם=40, ן=50, ף=80, ץ=90
  - gadol (Mispar Gadol): 词尾形 ך=500, ם=600, ן=700, ף=800, ץ=900
  - katan (Mispar Katan): 逐字母约简至 1..9 (א/י/ק=1, ב/כ/ך/ר=2, ..., ט/צ/ץ=9) 后求和
  - atbash: 5 词尾形归并至基础 22 字母后镜像 (i -> 21 - i)
  - albam: 5 词尾形归并至基础 22 字母后半表对调 (i -> (i + 11) % 22)
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_SQLITE = ROOT / "dist" / "canon.sqlite"

BASE_22 = "אבגדהוזחטיכלמנסעפצקרשת"
FINAL_TO_BASE = {"ך": "כ", "ם": "מ", "ן": "נ", "ף": "פ", "ץ": "צ"}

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
    # Reject Latin injection
    try:
        compute_hebrew_gematria("YHWH")
        raise AssertionError("Expected ValueError for Latin input")
    except ValueError:
        pass
    print(f"[PASS] build_hebrew_gematria 自检通过 (יהוה=26/Atbash={yhwh['atbash']}, שלום=376/gadol=936/katan=16)")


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
