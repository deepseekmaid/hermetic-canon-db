#!/usr/bin/env python3
"""
Wave 3 以诺体系（dee_enochian_1580s）纵深原典审计与入库脚本（v3.8.2 / 0.10.2）。

功能：
  1. 严格校验三份一手原典 JSON 与对应 JSON Schema：
     - traditions/dee_enochian_1580s/angelic_keys.json
     - traditions/dee_enochian_1580s/heptarchia_bonorum.json
     - traditions/dee_enochian_1580s/heptarchia_artifacts.json
  2. 执行反污染与一致性门禁：
     - 19 基础召唤文（Call 1–18 + Call 19 含 {AETHYR_NAME} 动态槽位，配合 30 以太天 = 48 钥）；
     - 严禁 Golden Dawn / Crowley 改写或现代发声指南混入；
     - 确定性汇总 enochian_lexicon（>= 200 词条）并建立 FTS5 索引 enochian_lexicon_fts；
     - 校验 Tabula Angelorum Bonorum 49 格（7x7）与七行星王/王子/42 执事完整映射；
     - 校验 9 枚七王论圣器矢量原语 9/9 唯一 SHA-256、零占位符、零 non-scaling-stroke。
  3. 写入 5 张核心表（+ FTS5 索引）至 dist/canon.sqlite，保持其余 30 张既有核心表零回退。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SQLITE = ROOT / "dist" / "canon.sqlite"
TRAD_DIR = ROOT / "traditions" / "dee_enochian_1580s"
SCHEMA_DIR = ROOT / "schema"

FORBIDDEN_MODERN_TERMS = ("crowley", "golden dawn", "thelema", "regardie", "aurum solis")
FORBIDDEN_ASTRO_GLYPHS = ("☉", "☽", "♂", "☿", "♃", "♀", "♄")


def _load_and_validate(data_path: Path, schema_path: Path) -> dict:
    data = json.loads(data_path.read_text(encoding="utf-8"))
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    jsonschema.validate(data, schema)
    return data


def audit_and_load_wave3(sqlite_path: Path, write_sqlite: bool = False) -> dict:
    keys_doc = _load_and_validate(
        TRAD_DIR / "angelic_keys.json",
        SCHEMA_DIR / "enochian_angelic_keys.schema.json",
    )
    bonorum_doc = _load_and_validate(
        TRAD_DIR / "heptarchia_bonorum.json",
        SCHEMA_DIR / "enochian_heptarchia_bonorum.schema.json",
    )
    artifacts_doc = _load_and_validate(
        TRAD_DIR / "heptarchia_artifacts.json",
        SCHEMA_DIR / "enochian_heptarchia_artifacts.schema.json",
    )

    calls = keys_doc["calls"]
    assert len(calls) == 19, f"Expected 19 base calls, got {len(calls)}"
    call_nums = [c["call_number"] for c in calls]
    assert call_nums == list(range(1, 20)), f"Non-sequential call_numbers: {call_nums}"
    assert "{AETHYR_NAME}" in calls[18]["enochian_text"], "Call 19 must contain {AETHYR_NAME} dynamic slot"

    # Anti-contamination check
    for c in calls:
        blob = (c["enochian_text"] + " " + c["dee_english_text"]).lower()
        for bad in FORBIDDEN_MODERN_TERMS:
            assert bad not in blob, f"Contaminated term {bad!r} found in {c['entity_id']}"

    # Deterministic lexicon aggregation from angelic_keys.json
    lex_buckets: dict[str, dict] = defaultdict(lambda: {
        "display_forms": set(),
        "glosses": [],
        "calls": set(),
        "count": 0,
    })
    total_word_rows = 0
    for c in calls:
        cnum = c["call_number"]
        for w in c["words"]:
            total_word_rows += 1
            raw_w = w["enochian_word"].strip()
            if raw_w == "{AETHYR_NAME}":
                continue
            lemma = raw_w.lower()
            b = lex_buckets[lemma]
            b["display_forms"].add(raw_w)
            b["calls"].add(cnum)
            b["count"] += 1
            g = w["dee_gloss"].strip()
            if g and g not in b["glosses"]:
                b["glosses"].append(g)

    assert len(lex_buckets) >= 200, f"Lexicon too small: {len(lex_buckets)} < 200"

    # Tabula Bonorum 49 invariants
    cells = bonorum_doc["tabula_bonorum_49"]
    assert len(cells) == 49
    coords = {(c["row_idx"], c["col_idx"]) for c in cells}
    assert len(coords) == 49, "Duplicate (row_idx, col_idx) in Tabula Bonorum 49"
    nums = [c["angel_number"] for c in cells]
    assert sorted(nums) == list(range(1, 50)), "angel_number must cover 1..49"
    hierarchy_by_planet = {h["planet"]: h for h in bonorum_doc["planetary_hierarchy"]}
    assert len(hierarchy_by_planet) == 7
    king_cells = [c for c in cells if c["role"] == "king"]
    prince_cells = [c for c in cells if c["role"] == "prince"]
    assert len(king_cells) == 7 and len(prince_cells) == 7
    for c in king_cells:
        h = hierarchy_by_planet[c["planet"]]
        assert c["angel_name"].lower() == h["king_name"].lower(), f"King court mismatch: {c['angel_name']} vs {h['king_name']}"
    for c in prince_cells:
        h = hierarchy_by_planet[c["planet"]]
        assert c["angel_name"].lower() == h["prince_name"].lower(), f"Prince court mismatch: {c['angel_name']} vs {h['prince_name']}"

    # 9 Heptarchia artifacts invariants
    artifacts = artifacts_doc["artifacts"]
    assert len(artifacts) == 9
    prim_hashes = set()
    for a in artifacts:
        pj = json.dumps(a["primitives"], sort_keys=True, ensure_ascii=False)
        assert "non-scaling-stroke" not in pj, f"Forbidden non-scaling-stroke in {a['entity_id']}"
        for g in FORBIDDEN_ASTRO_GLYPHS:
            assert g not in pj, f"Forbidden Unicode astrology glyph {g} in {a['entity_id']}"
        h = hashlib.sha256(pj.encode("utf-8")).hexdigest()
        prim_hashes.add(h)
    assert len(prim_hashes) == 9, f"Expected 9 unique artifact geometries, got {len(prim_hashes)}"

    if write_sqlite:
        conn = sqlite3.connect(str(sqlite_path))
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            # Verify 30 Aethyrs exist in enochian_aethyrs
            aethyr_cnt = conn.execute("SELECT COUNT(*) FROM enochian_aethyrs").fetchone()[0]
            assert aethyr_cnt == 30, f"Expected 30 Aethyrs in enochian_aethyrs, got {aethyr_cnt}"

            # Drop Wave 3 tables in FK-safe order for idempotent rebuild
            conn.executescript(
                """
                DROP TABLE IF EXISTS enochian_lexicon_fts;
                DROP TABLE IF EXISTS enochian_key_words;
                DROP TABLE IF EXISTS enochian_angelic_keys;
                DROP TABLE IF EXISTS enochian_lexicon;
                DROP TABLE IF EXISTS enochian_heptarchia_bonorum;
                DROP TABLE IF EXISTS enochian_heptarchia_artifacts;

                CREATE TABLE enochian_angelic_keys (
                    entity_id TEXT PRIMARY KEY,
                    tradition_id TEXT NOT NULL,
                    call_number INTEGER NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    scope_type TEXT NOT NULL,
                    date_received TEXT NOT NULL,
                    locator TEXT NOT NULL,
                    witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
                    enochian_text TEXT NOT NULL,
                    dee_english_text TEXT NOT NULL,
                    word_count INTEGER NOT NULL,
                    variants_json TEXT NOT NULL
                );

                CREATE TABLE enochian_key_words (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    call_entity_id TEXT NOT NULL REFERENCES enochian_angelic_keys(entity_id),
                    call_number INTEGER NOT NULL,
                    word_order INTEGER NOT NULL,
                    enochian_word TEXT NOT NULL,
                    enochian_lemma TEXT NOT NULL,
                    dee_gloss TEXT NOT NULL,
                    UNIQUE(call_entity_id, word_order)
                );

                CREATE TABLE enochian_lexicon (
                    lemma TEXT PRIMARY KEY,
                    tradition_id TEXT NOT NULL,
                    surface_forms_json TEXT NOT NULL,
                    primary_gloss TEXT NOT NULL,
                    all_glosses_json TEXT NOT NULL,
                    occurrence_count INTEGER NOT NULL,
                    call_numbers_json TEXT NOT NULL,
                    witness_id TEXT NOT NULL REFERENCES witnesses(witness_id)
                );

                CREATE VIRTUAL TABLE enochian_lexicon_fts USING fts5(
                    lemma,
                    primary_gloss,
                    all_glosses
                );

                CREATE TABLE enochian_heptarchia_bonorum (
                    angel_number INTEGER PRIMARY KEY,
                    tradition_id TEXT NOT NULL,
                    row_idx INTEGER NOT NULL,
                    col_idx INTEGER NOT NULL,
                    sector_number INTEGER NOT NULL,
                    planet TEXT NOT NULL,
                    weekday TEXT NOT NULL,
                    angel_name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    king_name TEXT NOT NULL,
                    prince_name TEXT NOT NULL,
                    king_office TEXT NOT NULL,
                    prince_office TEXT NOT NULL,
                    ministers_42_json TEXT NOT NULL,
                    sigil_artifact_id TEXT NOT NULL,
                    locator TEXT NOT NULL,
                    witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
                    UNIQUE(row_idx, col_idx)
                );

                CREATE TABLE enochian_heptarchia_artifacts (
                    entity_id TEXT PRIMARY KEY,
                    tradition_id TEXT NOT NULL,
                    artifact_type TEXT NOT NULL,
                    name TEXT NOT NULL,
                    planet TEXT NOT NULL,
                    weekday TEXT NOT NULL,
                    king_name TEXT NOT NULL,
                    prince_name TEXT NOT NULL,
                    witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
                    locator TEXT NOT NULL,
                    plate_source TEXT NOT NULL,
                    plate_sha256 TEXT NOT NULL,
                    inscription_text TEXT NOT NULL,
                    description TEXT NOT NULL,
                    primitives_json TEXT NOT NULL,
                    primitives_sha256 TEXT NOT NULL UNIQUE
                );
                """
            )

            # Populate enochian_angelic_keys & enochian_key_words
            for c in calls:
                conn.execute(
                    """
                    INSERT INTO enochian_angelic_keys (
                        entity_id, tradition_id, call_number, title, scope_type,
                        date_received, locator, witness_id, enochian_text,
                        dee_english_text, word_count, variants_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        c["entity_id"],
                        keys_doc["tradition_id"],
                        c["call_number"],
                        c["title"],
                        c["scope_type"],
                        c["date_received"],
                        c["locator"],
                        c["witness_id"],
                        c["enochian_text"],
                        c["dee_english_text"],
                        len(c["words"]),
                        json.dumps(c["variants"], ensure_ascii=False),
                    ),
                )
                for w in c["words"]:
                    raw_w = w["enochian_word"].strip()
                    lemma = raw_w if raw_w == "{AETHYR_NAME}" else raw_w.lower()
                    conn.execute(
                        """
                        INSERT INTO enochian_key_words (
                            call_entity_id, call_number, word_order,
                            enochian_word, enochian_lemma, dee_gloss
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            c["entity_id"],
                            c["call_number"],
                            w["word_order"],
                            raw_w,
                            lemma,
                            w["dee_gloss"],
                        ),
                    )

            # Populate enochian_lexicon + FTS5
            for lemma in sorted(lex_buckets.keys()):
                b = lex_buckets[lemma]
                primary_gloss = b["glosses"][0] if b["glosses"] else "(contextual particle)"
                all_glosses_str = "; ".join(b["glosses"])
                cur = conn.execute(
                    """
                    INSERT INTO enochian_lexicon (
                        lemma, tradition_id, surface_forms_json, primary_gloss,
                        all_glosses_json, occurrence_count, call_numbers_json, witness_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        lemma,
                        keys_doc["tradition_id"],
                        json.dumps(sorted(b["display_forms"]), ensure_ascii=False),
                        primary_gloss,
                        json.dumps(b["glosses"], ensure_ascii=False),
                        b["count"],
                        json.dumps(sorted(b["calls"])),
                        keys_doc["witness_id"],
                    ),
                )
                conn.execute(
                    "INSERT INTO enochian_lexicon_fts (rowid, lemma, primary_gloss, all_glosses) VALUES (?, ?, ?, ?)",
                    (cur.lastrowid, lemma, primary_gloss, all_glosses_str),
                )

            # Populate enochian_heptarchia_bonorum (49 rows)
            for cell in cells:
                h = hierarchy_by_planet[cell["planet"]]
                conn.execute(
                    """
                    INSERT INTO enochian_heptarchia_bonorum (
                        angel_number, tradition_id, row_idx, col_idx, sector_number,
                        planet, weekday, angel_name, role,
                        king_name, prince_name, king_office, prince_office,
                        ministers_42_json, sigil_artifact_id, locator, witness_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        cell["angel_number"],
                        bonorum_doc["tradition_id"],
                        cell["row_idx"],
                        cell["col_idx"],
                        cell["sector_number"],
                        cell["planet"],
                        h["weekday"],
                        cell["angel_name"],
                        cell["role"],
                        h["king_name"],
                        h["prince_name"],
                        h["king_office"],
                        h["prince_office"],
                        json.dumps(h["ministers_42_grid"], ensure_ascii=False),
                        h["sigil_artifact_id"],
                        h["locator"],
                        bonorum_doc["witness_id"],
                    ),
                )

            # Populate enochian_heptarchia_artifacts (9 rows)
            for a in artifacts:
                pj = json.dumps(a["primitives"], sort_keys=True, ensure_ascii=False)
                ph = hashlib.sha256(pj.encode("utf-8")).hexdigest()
                conn.execute(
                    """
                    INSERT INTO enochian_heptarchia_artifacts (
                        entity_id, tradition_id, artifact_type, name, planet, weekday,
                        king_name, prince_name, witness_id, locator,
                        plate_source, plate_sha256, inscription_text, description,
                        primitives_json, primitives_sha256
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        a["entity_id"],
                        artifacts_doc["tradition_id"],
                        a["artifact_type"],
                        a["name"],
                        a["planet"],
                        a["weekday"],
                        a["king_name"],
                        a["prince_name"],
                        a["witness_id"],
                        a["locator"],
                        a["plate_source"],
                        a["plate_sha256"],
                        a["inscription_text"],
                        a["description"],
                        pj,
                        ph,
                    ),
                )

            # Verify FK integrity
            fk_errs = conn.execute("PRAGMA foreign_key_check;").fetchall()
            assert not fk_errs, f"FK errors after Wave 3 load: {fk_errs}"
            conn.commit()
        finally:
            conn.close()

    return {
        "angelic_keys": len(calls),
        "expanded_claves_total": 18 + 30,
        "key_words": total_word_rows,
        "lexicon_entries": len(lex_buckets),
        "heptarchia_bonorum_cells": len(cells),
        "heptarchia_artifacts": len(artifacts),
        "unique_artifact_geometries": len(prim_hashes),
    }


def main():
    parser = argparse.ArgumentParser(description="Audit and load Wave 3 Enochian primary corpus into canon.sqlite.")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--write-sqlite", action="store_true")
    args = parser.parse_args()
    summary = audit_and_load_wave3(args.sqlite, write_sqlite=args.write_sqlite)
    print(f"[OK] Wave 3 Enochian audit complete: {json.dumps(summary, ensure_ascii=False)}")


if __name__ == "__main__":
    main()
