#!/usr/bin/env python3
"""
零心算古典希腊米利都等值数（Isopsephy）与 PGM 图形咒语阵（Schēmata）引擎（v5.0.0 / 2.0.0）。

核心特性：
  1. 严格 NFD 分解剥离希腊呼吸符、重音符、分音符与下标伊奥塔（U+0345），词尾 ς/月牙 Ϲ/ϲ -> Σ；
  2. 精确映射 24 字母（Α=1..Ω=800）+ 3 古数符（Ϛ/ϛ/Ϝ/ϝ=6，Ϙ/ϙ/Ϟ/ϟ=90，Ϡ/ϡ=900）；
  3. 输出总值、逐字明细、毕达哥拉斯数根（1..9）、严格回文判定与七元音（Α, Ε, Η, Ι, Ο, Υ, Ω）频次分布；
  4. 生成 5 类古典纸莎草图形咒语阵（Schēmata）：
     - pterygoma_triangle（翼形倒三角削减阵）
     - climate_right_triangle（右端逐字递减梯形阵 κλιμαηδόν）
     - vowel_7x7_square（七元音或自定义序列循环方阵）
     - botrydon_diamond（葡萄串/菱形对称阵 βοτρυδόν）
     - palindrome_ring（首尾咬合衔尾蛇环形回文阵）
"""
from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from typing import Any

MILESIAN_VALUES: dict[str, int] = {
    "Α": 1,
    "Β": 2,
    "Γ": 3,
    "Δ": 4,
    "Ε": 5,
    "Ϛ": 6,
    "Ζ": 7,
    "Η": 8,
    "Θ": 9,
    "Ι": 10,
    "Κ": 20,
    "Λ": 30,
    "Μ": 40,
    "Ν": 50,
    "Ξ": 60,
    "Ο": 70,
    "Π": 80,
    "Ϙ": 90,
    "Ρ": 100,
    "Σ": 200,
    "Τ": 300,
    "Υ": 400,
    "Φ": 500,
    "Χ": 600,
    "Ψ": 700,
    "Ω": 800,
    "Ϡ": 900,
}

GREEK_SEVEN_VOWELS: tuple[str, ...] = ("Α", "Ε", "Η", "Ι", "Ο", "Υ", "Ω")

VARIANT_LETTER_MAP: dict[str, str] = {
    "ς": "Σ",
    "Ϲ": "Σ",
    "ϲ": "Σ",
    "ϛ": "Ϛ",
    "Ϝ": "Ϛ",
    "ϝ": "Ϛ",
    "ϙ": "Ϙ",
    "Ϟ": "Ϙ",
    "ϟ": "Ϙ",
    "ϡ": "Ϡ",
    "ϐ": "Β",
    "ϑ": "Θ",
    "ϒ": "Υ",
    "ϕ": "Φ",
    "ϖ": "Π",
    "ϰ": "Κ",
    "ϱ": "Ρ",
    "ϵ": "Ε",
}

VALID_SCHEMA_KINDS: tuple[str, ...] = (
    "pterygoma_triangle",
    "climate_right_triangle",
    "vowel_7x7_square",
    "botrydon_diamond",
    "palindrome_ring",
)


def normalize_greek_epigraphic(text: str) -> str:
    """Normalize polytonic Greek string into pure Milesian uppercase letters (Α..Ω + Ϛ, Ϙ, Ϡ)."""
    if isinstance(text, bool) or not isinstance(text, str):
        raise ValueError(f"Greek input must be a string (bool forbidden), got {text!r}")
    decomposed = unicodedata.normalize("NFD", text)
    out: list[str] = []
    for ch in decomposed:
        if unicodedata.category(ch).startswith("M"):
            continue
        if ch in VARIANT_LETTER_MAP:
            mapped = VARIANT_LETTER_MAP[ch]
        else:
            mapped = ch.upper()
            mapped = VARIANT_LETTER_MAP.get(mapped, mapped)
        if mapped in MILESIAN_VALUES:
            out.append(mapped)
    return "".join(out)


def _digital_root(n: int) -> int:
    if n <= 0:
        return 0
    return 1 + ((n - 1) % 9)


def compute_greek_isopsephy(text: str) -> dict[str, Any]:
    """Deterministically compute Milesian Greek isopsephy, palindrome status, and 7-vowel distribution."""
    norm = normalize_greek_epigraphic(text)
    if not norm:
        raise ValueError(f"Input contains zero valid Greek Milesian letters: {text!r}")

    breakdown = [{"index": i + 1, "letter": ch, "value": MILESIAN_VALUES[ch]} for i, ch in enumerate(norm)]
    total = sum(item["value"] for item in breakdown)
    vowel_counts = {v: norm.count(v) for v in GREEK_SEVEN_VOWELS}
    return {
        "raw_input": text,
        "normalized_greek": norm,
        "letter_count": len(norm),
        "total_value": total,
        "digital_root": _digital_root(total),
        "is_palindrome": norm == norm[::-1],
        "vowel_counts": vowel_counts,
        "vowel_total_count": sum(vowel_counts.values()),
        "letter_breakdown": breakdown,
    }


def generate_pgm_schema_grid(formula: str, schema_kind: str = "pterygoma_triangle") -> dict[str, Any]:
    """Deterministically generate one of the 5 classical PGM visual spell formations (Schēmata)."""
    if isinstance(schema_kind, bool) or schema_kind not in VALID_SCHEMA_KINDS:
        raise ValueError(f"Unsupported schema_kind={schema_kind!r}; expected one of {VALID_SCHEMA_KINDS}")
    iso = compute_greek_isopsephy(formula)
    s = iso["normalized_greek"]
    n = len(s)
    if n < 2:
        raise ValueError(f"Formula must contain at least 2 Greek letters for Schēma generation: {formula!r}")

    ring_nodes: list[dict[str, Any]] | None = None
    reduction_rule = ""

    if schema_kind == "pterygoma_triangle":
        if iso["is_palindrome"] and n >= 3:
            # Dual-end symmetric wing reduction down to center letter(s) (e.g. ΑΒΛΑΝΑΘΑΝΑΛΒΑ -> 7 rows -> Θ)
            steps = (n + 1) // 2
            rows = [s[k : n - k] for k in range(steps)]
            reduction_rule = "dual_end_symmetric_palindrome_wing"
        else:
            # Classical head-erosion wing triangle (e.g. ΑΚΡΑΜΜΑΧΑΜΑΡΙ -> 13 rows -> Ι)
            rows = [s[k:] for k in range(n)]
            reduction_rule = "left_erosion_centered_wing"
    elif schema_kind == "climate_right_triangle":
        # Right-end step diminution (κλιμαηδόν, e.g. ΑΒΡΑΣΑΞ -> 7 rows -> Α)
        rows = [s[: n - k] for k in range(n)]
        reduction_rule = "right_end_diminution_klimaedon"
    elif schema_kind == "vowel_7x7_square":
        # Canonical 7x7 cyclic square (defaults/pads or rotates exact n x n Latin cyclic square)
        rows = [s[r:] + s[:r] for r in range(n)]
        reduction_rule = f"cyclic_latin_square_{n}x{n}"
    elif schema_kind == "botrydon_diamond":
        # Symmetric diamond expansion 1..n then contraction n-1..1
        top_half = [s[:k] for k in range(1, n + 1)]
        bot_half = [s[k:] for k in range(1, n)]
        rows = top_half + bot_half
        reduction_rule = "symmetric_diamond_expansion_contraction"
    else:
        # palindrome_ring (circular ouroboros ring)
        rows = [s]
        ring_nodes = [
            {
                "index": i,
                "letter": ch,
                "angle_deg": round(-90.0 + i * (360.0 / n), 4),
            }
            for i, ch in enumerate(s)
        ]
        reduction_rule = "circular_ouroboros_ring"

    total_chars = sum(len(r) for r in rows)
    out: dict[str, Any] = {
        "schema_kind": schema_kind,
        "base_formula": s,
        "base_isopsephy": iso["total_value"],
        "is_palindrome": iso["is_palindrome"],
        "reduction_rule": reduction_rule,
        "rows": rows,
        "row_count": len(rows),
        "row_lengths": [len(r) for r in rows],
        "total_chars": total_chars,
    }
    if ring_nodes is not None:
        out["ring_nodes"] = ring_nodes
    return out


def run_self_test() -> None:
    # 1. Canonical isopsephy mathematical identities
    r_abrasax = compute_greek_isopsephy("Ἀβρασάξ")
    assert r_abrasax["normalized_greek"] == "ΑΒΡΑΣΑΞ" and r_abrasax["total_value"] == 365
    r_meithras = compute_greek_isopsephy("Μείθρας")
    assert r_meithras["normalized_greek"] == "ΜΕΙΘΡΑΣ" and r_meithras["total_value"] == 365
    r_iao = compute_greek_isopsephy("Ἰάω")
    assert r_iao["normalized_greek"] == "ΙΑΩ" and r_iao["total_value"] == 811

    # ΑΒΛΑΝΑΘΑΝΑΛΒΑ = 1+2+30+1+50+1+9+1+50+1+30+2+1 = 179 (strict palindrome)
    r_abla = compute_greek_isopsephy("Ἀβλαναθαναλβα")
    assert r_abla["normalized_greek"] == "ΑΒΛΑΝΑΘΑΝΑΛΒΑ"
    assert r_abla["total_value"] == 179 and r_abla["is_palindrome"] is True

    # Archaic numerals: Ϛ/ϛ=6, Ϙ/ϙ=90, Ϡ/ϡ=900 -> total 996
    r_arch = compute_greek_isopsephy("ϛϙϡ")
    assert r_arch["normalized_greek"] == "ϚϘϠ" and r_arch["total_value"] == 996

    # 59-letter palindrome ΙΑΕΩΒΑΦΡΕΝΕΜΟΥΝΟΘΙΛΑΡΙΚΡΙΦΙΑΕΥΕΑΙΦΙΡΚΙΡΑΛΙΘΟΝΥΟΜΕΝΕΡΦΑΒΩΕΑΙ
    pal59 = "ΙΑΕΩΒΑΦΡΕΝΕΜΟΥΝΟΘΙΛΑΡΙΚΡΙΦΙΑΕΥΕΑΙΦΙΡΚΙΡΑΛΙΘΟΝΥΟΜΕΝΕΡΦΑΒΩΕΑΙ"
    r_p59 = compute_greek_isopsephy(pal59)
    assert r_p59["letter_count"] == 59 and r_p59["is_palindrome"] is True and r_p59["total_value"] == 6230

    # 2. Input guards (reject bool & empty/non-Greek strings)
    for bad in (True, False, "", "   ", "12345", "ABCD"):
        try:
            compute_greek_isopsephy(bad)  # type: ignore[arg-type]
            raise AssertionError(f"Expected ValueError for {bad!r}")
        except ValueError:
            pass

    # 3. All 5 Schēmata geometric invariants
    g_ptery = generate_pgm_schema_grid("ΑΒΛΑΝΑΘΑΝΑΛΒΑ", "pterygoma_triangle")
    assert g_ptery["row_count"] == 7 and g_ptery["rows"][-1] == "Θ" and g_ptery["row_lengths"] == [13, 11, 9, 7, 5, 3, 1]
    g_akram = generate_pgm_schema_grid("ΑΚΡΑΜΜΑΧΑΜΑΡΙ", "pterygoma_triangle")
    assert g_akram["row_count"] == 13 and g_akram["rows"][-1] == "Ι"
    g_clim = generate_pgm_schema_grid("ΑΒΡΑΣΑΞ", "climate_right_triangle")
    assert g_clim["row_count"] == 7 and g_clim["rows"][-1] == "Α" and g_clim["total_chars"] == 28
    g_vow = generate_pgm_schema_grid("ΑΕΗΙΟΥΩ", "vowel_7x7_square")
    assert g_vow["row_count"] == 7 and all(len(r) == 7 for r in g_vow["rows"]) and g_vow["total_chars"] == 49
    g_bot = generate_pgm_schema_grid("ΙΑΩ", "botrydon_diamond")
    assert g_bot["row_lengths"] == [1, 2, 3, 2, 1]
    g_ring = generate_pgm_schema_grid(pal59, "palindrome_ring")
    assert len(g_ring["ring_nodes"]) == 59 and g_ring["is_palindrome"] is True

    print(
        "[PASS] greek_isopsephy.py self-test passed "
        "(ΑΒΡΑΣΑΞ=365, ΜΕΙΘΡΑΣ=365, ΙΑΩ=811, ΑΒΛΑΝΑΘΑΝΑΛΒΑ=179 palindrome, 59-letter palindrome=6230, 5 Schēmata OK)"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Classical Greek Milesian Isopsephy & PGM Schēmata Engine")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--text", type=str, default=None)
    parser.add_argument("--schema-kind", choices=list(VALID_SCHEMA_KINDS), default=None)
    args = parser.parse_args()
    if args.self_test:
        run_self_test()
        return
    if not args.text:
        parser.error("Provide --text or --self-test")
    res = compute_greek_isopsephy(args.text)
    if args.schema_kind:
        res["schema_grid"] = generate_pgm_schema_grid(args.text, args.schema_kind)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[GREEK ISOPSEPHY FAILED] {exc}", file=sys.stderr)
        sys.exit(1)
