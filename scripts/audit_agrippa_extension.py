#!/usr/bin/env python3
"""审计阿格里帕卷二 1-12 阶神圣数梯（13 条）与卷三 Ch. XXX-XXXI / Mathers Plate XV 秘字双见证对照表（22 字母），写入 dist/canon.sqlite（v3.8.2 / 0.10.2）。"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
WITNESSES_PATH = ROOT / "sources" / "witnesses.json"
SCALES_SCHEMA = ROOT / "schema" / "agrippa_divine_scales.schema.json"
SCALES_PATH = ROOT / "traditions" / "agrippa_1533" / "divine_scales.json"
ALPHA_SCHEMA = ROOT / "schema" / "agrippa_alphabet_concordance.schema.json"
ALPHA_PATH = ROOT / "traditions" / "agrippa_1533" / "mystic_alphabet_concordance.json"
SQLITE_PATH = ROOT / "dist" / "canon.sqlite"


def _validate_json(data: object, schema_path: Path, label: str) -> None:
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    errs = sorted(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(data), key=lambda e: list(e.path))
    if errs:
        raise ValueError(f"[{label} Schema 失败]\n" + "\n".join(f"  - {list(e.path)}: {e.message}" for e in errs[:10]))


def main() -> None:
    witness_ids = {w["witness_id"] for w in json.loads(WITNESSES_PATH.read_text(encoding="utf-8"))}
    scales = json.loads(SCALES_PATH.read_text(encoding="utf-8"))
    alphas = json.loads(ALPHA_PATH.read_text(encoding="utf-8"))

    _validate_json(scales, SCALES_SCHEMA, "agrippa_divine_scales")
    _validate_json(alphas, ALPHA_SCHEMA, "agrippa_mystic_alphabet_concordance")

    # Verify scale coverage: 1..11 standard + 12 cabalistic & orphic
    keys = {(s["scale_number"], s["scale_variant"]) for s in scales}
    expected_keys = {(i, "standard") for i in range(1, 12)} | {(12, "cabalistic"), (12, "orphic")}
    if keys != expected_keys:
        raise ValueError(f"神圣数梯覆盖不完整: missing={expected_keys - keys}, extra={keys - expected_keys}")
    for s in scales:
        if s["witness_id"] not in witness_ids:
            raise ValueError(f"[孤儿文献] {s['entity_id']} -> {s['witness_id']}")

    # Verify 22 Hebrew letters & strict dual-witness separation
    seen_letters = set()
    for a in alphas:
        if a["agrippa_witness_id"] not in witness_ids or a["mathers_witness_id"] not in witness_ids:
            raise ValueError(f"[孤儿文献] {a['hebrew_letter']}")
        if a["agrippa_witness_id"] == a["mathers_witness_id"]:
            raise ValueError(f"[见证混标] {a['hebrew_letter']} 两个 witness_id 必须分列不同见证源")
        seen_letters.add(a["hebrew_letter"])
    if len(seen_letters) != 22:
        raise ValueError(f"秘字对照表必须覆盖 22 个不重复希伯来基础辅音，实际={len(seen_letters)}")

    conn = sqlite3.connect(SQLITE_PATH)
    cur = conn.cursor()
    cur.execute("PRAGMA foreign_keys = ON;")
    cur.executescript(
        """
        DROP TABLE IF EXISTS agrippa_mystic_alphabet_concordance;
        DROP TABLE IF EXISTS agrippa_divine_scales;

        CREATE TABLE agrippa_divine_scales (
            entity_id TEXT NOT NULL,
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'agrippa_1533'),
            scale_number INTEGER NOT NULL CHECK (scale_number BETWEEN 1 AND 12),
            scale_variant TEXT NOT NULL CHECK (scale_variant IN ('standard', 'cabalistic', 'orphic')),
            title TEXT NOT NULL,
            archetypal_world_json TEXT NOT NULL,
            intellectual_world_json TEXT NOT NULL,
            celestial_world_json TEXT NOT NULL,
            elemental_world_json TEXT NOT NULL,
            microcosm_json TEXT NOT NULL,
            infernal_world_json TEXT NOT NULL,
            editorial_note TEXT NOT NULL,
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            locator TEXT NOT NULL,
            PRIMARY KEY (entity_id, tradition_id),
            UNIQUE (scale_number, scale_variant),
            FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
        );

        CREATE TABLE agrippa_mystic_alphabet_concordance (
            letter_index INTEGER NOT NULL CHECK (letter_index BETWEEN 1 AND 22),
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'agrippa_1533'),
            hebrew_letter TEXT NOT NULL UNIQUE,
            letter_name TEXT NOT NULL,
            standard_gematria INTEGER NOT NULL,
            agrippa_witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            agrippa_locator TEXT NOT NULL,
            mathers_witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            mathers_locator TEXT NOT NULL,
            celestial_json TEXT NOT NULL,
            malachim_json TEXT NOT NULL,
            transitus_fluvii_json TEXT NOT NULL,
            PRIMARY KEY (letter_index, tradition_id),
            CHECK (agrippa_witness_id <> mathers_witness_id),
            FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
        );
        """
    )

    for s in scales:
        cur.execute(
            "INSERT INTO agrippa_divine_scales VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                s["entity_id"], s["tradition_id"], s["scale_number"], s["scale_variant"], s["title"],
                json.dumps(s["archetypal_world"], ensure_ascii=False),
                json.dumps(s["intellectual_world"], ensure_ascii=False),
                json.dumps(s["celestial_world"], ensure_ascii=False),
                json.dumps(s["elemental_world"], ensure_ascii=False),
                json.dumps(s["microcosm"], ensure_ascii=False),
                json.dumps(s["infernal_world"], ensure_ascii=False),
                s["editorial_note"], s["witness_id"], s["locator"],
            ),
        )

    for a in alphas:
        cur.execute(
            "INSERT INTO agrippa_mystic_alphabet_concordance VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                a["letter_index"], a["tradition_id"], a["hebrew_letter"], a["letter_name"], a["standard_gematria"],
                a["agrippa_witness_id"], a["agrippa_locator"], a["mathers_witness_id"], a["mathers_locator"],
                json.dumps(a["celestial"], ensure_ascii=False),
                json.dumps(a["malachim"], ensure_ascii=False),
                json.dumps(a["transitus_fluvii"], ensure_ascii=False),
            ),
        )

    if cur.execute("PRAGMA foreign_key_check;").fetchall():
        raise RuntimeError("[阿格里帕扩展外键完整性失败]")

    cur.executemany(
        "INSERT OR REPLACE INTO build_metadata VALUES (?, ?)",
        [
            ("agrippa_divine_scales_count", str(len(scales))),
            ("agrippa_mystic_alphabet_concordance_count", str(len(alphas))),
        ],
    )
    conn.commit()
    conn.close()
    print(f"[PASS] 已写入阿格里帕神圣数梯 {len(scales)} 条 (Scala 1-12) 及秘字双见证对照表 {len(alphas)} 字母。")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[AGRIPPA AUDIT FAILED] {exc}", file=sys.stderr)
        sys.exit(1)
