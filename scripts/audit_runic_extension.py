#!/usr/bin/env python3
"""审计并入库四篇历史卢恩诗（77 节，含 9 世纪《诺曼字母诗》Abecedarium Nordmannicum）与 Rundata ODbL-1.0 三时代卢恩铭文实证库（>= 1,500 条 + WGS84 坐标，v5.3.0 / 2.3.0）。"""
from __future__ import annotations

import argparse
import collections
import json
import sqlite3
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parent.parent
POEMS_PATH = ROOT / "traditions" / "old_norse_runic" / "rune_poems.json"
POEMS_SCHEMA = ROOT / "schema" / "old_norse_rune_poems.schema.json"
INSCR_PATH = ROOT / "traditions" / "old_norse_runic" / "attested_inscriptions.jsonl"
INSCR_SCHEMA = ROOT / "schema" / "old_norse_inscriptions.schema.json"
DEFAULT_SQLITE = ROOT / "dist" / "canon.sqlite"

REQUIRED_SIGNA = {"DR 42", "Ög 136", "Sö 179"}


def validate_rune_poems(poems: list[dict]) -> None:
    schema = json.loads(POEMS_SCHEMA.read_text(encoding="utf-8"))
    jsonschema.validate(poems, schema)
    counts = {
        "old_norwegian": 0,
        "old_icelandic": 0,
        "anglo_saxon": 0,
        "abecedarium_nordmannicum": 0,
    }
    for rec in poems:
        counts[rec["poem_tradition"]] += 1
    expected = {
        "old_norwegian": 16,
        "old_icelandic": 16,
        "anglo_saxon": 29,
        "abecedarium_nordmannicum": 16,
    }
    if counts != expected:
        raise ValueError(f"Rune poem stanza counts mismatch: {counts} != {expected}")


def validate_inscriptions(rows: list[dict]) -> dict[str, int]:
    schema = json.loads(INSCR_SCHEMA.read_text(encoding="utf-8"))
    if len(rows) < 1500:
        raise ValueError(f"Expected >= 1500 attested 3-era inscriptions, got {len(rows)}")
    seen: set[str] = set()
    era_counts: collections.Counter[str] = collections.Counter()
    coord_cnt = 0
    for rec in rows:
        jsonschema.validate(rec, schema)
        if rec["signum"] in seen:
            raise ValueError(f"Duplicate signum: {rec['signum']}")
        seen.add(rec["signum"])
        era_counts[rec["futhark_script"]] += 1
        p_low = rec["period"].lower()
        if any(b in p_low for b in ("sentida", "modern", "falsk")):
            raise ValueError(f"Modern/post-medieval pseudo-rune forbidden: {rec['signum']} ({rec['period']})")
        lat, lon = rec.get("latitude"), rec.get("longitude")
        if (lat is None) != (lon is None):
            raise ValueError(f"Asymmetric null coordinates on {rec['signum']}: ({lat}, {lon})")
        if lat is not None and lon is not None:
            coord_cnt += 1
    missing = REQUIRED_SIGNA - seen
    if missing:
        raise ValueError(f"Missing required canonical inscriptions: {sorted(missing)}")
    if era_counts["elder_futhark"] < 120:
        raise ValueError(f"elder_futhark count {era_counts['elder_futhark']} < 120")
    if era_counts["viking_age_younger"] < 1100:
        raise ValueError(f"viking_age_younger count {era_counts['viking_age_younger']} < 1100")
    if era_counts["medieval_runic"] < 150:
        raise ValueError(f"medieval_runic count {era_counts['medieval_runic']} < 150")
    if coord_cnt < 1000:
        raise ValueError(f"Valid WGS84 coordinates count {coord_cnt} < 1000")
    return {
        "total": len(rows),
        "elder_futhark": era_counts["elder_futhark"],
        "viking_age_younger": era_counts["viking_age_younger"],
        "medieval_runic": era_counts["medieval_runic"],
        "coords": coord_cnt,
    }


def ingest_runic_extension(sqlite_path: Path = DEFAULT_SQLITE) -> tuple[int, int]:
    poems = json.loads(POEMS_PATH.read_text(encoding="utf-8"))
    validate_rune_poems(poems)

    inscriptions = [
        json.loads(line)
        for line in INSCR_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    stats = validate_inscriptions(inscriptions)

    conn = sqlite3.connect(sqlite_path)
    conn.execute("PRAGMA foreign_keys = ON;")
    cur = conn.cursor()

    cur.execute("DROP TABLE IF EXISTS old_norse_inscriptions_fts;")
    cur.execute("DROP TABLE IF EXISTS old_norse_runic_inscriptions;")
    cur.execute("DROP TABLE IF EXISTS old_norse_rune_poems;")

    cur.execute("""
        CREATE TABLE old_norse_rune_poems (
            entity_id TEXT PRIMARY KEY,
            tradition_id TEXT NOT NULL REFERENCES traditions(tradition_id),
            poem_tradition TEXT NOT NULL CHECK (poem_tradition IN ('old_norwegian', 'old_icelandic', 'anglo_saxon', 'abecedarium_nordmannicum')),
            stanza_order INTEGER NOT NULL,
            rune_char TEXT NOT NULL,
            rune_name TEXT NOT NULL,
            original_text TEXT NOT NULL,
            english_translation TEXT NOT NULL,
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            locator TEXT NOT NULL,
            UNIQUE(poem_tradition, stanza_order)
        );
    """)

    cur.execute("""
        CREATE TABLE old_norse_runic_inscriptions (
            signum TEXT PRIMARY KEY,
            tradition_id TEXT NOT NULL REFERENCES traditions(tradition_id),
            region TEXT NOT NULL,
            period TEXT NOT NULL,
            transliteration TEXT NOT NULL,
            old_norse_normalized TEXT NOT NULL,
            english_translation TEXT NOT NULL,
            carving_category TEXT NOT NULL,
            futhark_script TEXT NOT NULL CHECK (futhark_script IN ('elder_futhark', 'viking_age_younger', 'medieval_runic')),
            object_type TEXT NOT NULL,
            latitude REAL CHECK (latitude IS NULL OR (latitude >= -90.0 AND latitude <= 90.0)),
            longitude REAL CHECK (longitude IS NULL OR (longitude >= -180.0 AND longitude <= 180.0)),
            witness_id TEXT NOT NULL CHECK (witness_id = 'rundata_uppsala_odbl') REFERENCES witnesses(witness_id)
        );
    """)

    cur.execute("""
        CREATE VIRTUAL TABLE old_norse_inscriptions_fts USING fts5(
            signum,
            region,
            transliteration,
            old_norse_normalized,
            english_translation,
            carving_category,
            futhark_script,
            object_type,
            content='old_norse_runic_inscriptions',
            content_rowid='rowid'
        );
    """)

    cur.executemany(
        """INSERT INTO old_norse_rune_poems (
            entity_id, tradition_id, poem_tradition, stanza_order,
            rune_char, rune_name, original_text, english_translation,
            witness_id, locator
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (
                rec["entity_id"], rec["tradition_id"], rec["poem_tradition"], rec["stanza_order"],
                rec["rune_char"], rec["rune_name"], rec["original_text"], rec["english_translation"],
                rec["witness_id"], rec["locator"],
            )
            for rec in poems
        ],
    )

    cur.executemany(
        """INSERT INTO old_norse_runic_inscriptions (
            signum, tradition_id, region, period, transliteration,
            old_norse_normalized, english_translation, carving_category,
            futhark_script, object_type, latitude, longitude, witness_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (
                rec["signum"], rec["tradition_id"], rec["region"], rec["period"],
                rec["transliteration"], rec["old_norse_normalized"], rec["english_translation"],
                rec["carving_category"], rec["futhark_script"], rec["object_type"],
                rec["latitude"], rec["longitude"], rec["witness_id"],
            )
            for rec in inscriptions
        ],
    )

    cur.execute("INSERT INTO old_norse_inscriptions_fts(old_norse_inscriptions_fts) VALUES('rebuild');")
    for mk, mv in (
        ("runic_poems_count", str(len(poems))),
        ("runic_inscriptions_count", str(stats["total"])),
        ("runic_inscriptions_elder_count", str(stats["elder_futhark"])),
        ("runic_inscriptions_viking_count", str(stats["viking_age_younger"])),
        ("runic_inscriptions_medieval_count", str(stats["medieval_runic"])),
        ("runic_inscriptions_coords_count", str(stats["coords"])),
    ):
        cur.execute("INSERT OR REPLACE INTO build_metadata (meta_key, meta_value) VALUES (?, ?)", (mk, mv))
    conn.commit()
    conn.close()
    print(
        f"[PASS] 已写入四篇历史卢恩诗 {len(poems)} 节与三时代卢恩铭文实证库 {len(inscriptions)} 条 "
        f"(elder={stats['elder_futhark']}, viking={stats['viking_age_younger']}, medieval={stats['medieval_runic']}, coords={stats['coords']}, + FTS5)。"
    )
    return len(poems), len(inscriptions)


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit and ingest 77 Old Norse rune poems & 3-era Rundata ODbL-1.0 inscriptions.")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    args = parser.parse_args()
    ingest_runic_extension(args.sqlite)


if __name__ == "__main__":
    main()
