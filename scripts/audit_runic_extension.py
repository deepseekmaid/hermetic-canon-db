"""审计并入库三篇历史卢恩诗（61 节）与 Rundata ODbL-1.0 维京铭文实证库（Wave 2）。"""
import argparse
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
    counts = {"old_norwegian": 0, "old_icelandic": 0, "anglo_saxon": 0}
    for rec in poems:
        counts[rec["poem_tradition"]] += 1
    if counts != {"old_norwegian": 16, "old_icelandic": 16, "anglo_saxon": 29}:
        raise ValueError(f"Rune poem stanza counts mismatch: {counts}")


def validate_inscriptions(rows: list[dict]) -> None:
    schema = json.loads(INSCR_SCHEMA.read_text(encoding="utf-8"))
    if len(rows) < 100:
        raise ValueError(f"Expected >= 100 attested inscriptions, got {len(rows)}")
    seen: set[str] = set()
    for rec in rows:
        jsonschema.validate(rec, schema)
        if rec["signum"] in seen:
            raise ValueError(f"Duplicate signum: {rec['signum']}")
        seen.add(rec["signum"])
    missing = REQUIRED_SIGNA - seen
    if missing:
        raise ValueError(f"Missing required canonical inscriptions: {sorted(missing)}")


def ingest_runic_extension(sqlite_path: Path = DEFAULT_SQLITE) -> tuple[int, int]:
    poems = json.loads(POEMS_PATH.read_text(encoding="utf-8"))
    validate_rune_poems(poems)

    inscriptions = [
        json.loads(line)
        for line in INSCR_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    validate_inscriptions(inscriptions)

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
            poem_tradition TEXT NOT NULL,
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
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id)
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
            content='old_norse_runic_inscriptions',
            content_rowid='rowid'
        );
    """)

    for rec in poems:
        cur.execute(
            """INSERT INTO old_norse_rune_poems (
                entity_id, tradition_id, poem_tradition, stanza_order,
                rune_char, rune_name, original_text, english_translation,
                witness_id, locator
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                rec["entity_id"], rec["tradition_id"], rec["poem_tradition"], rec["stanza_order"],
                rec["rune_char"], rec["rune_name"], rec["original_text"], rec["english_translation"],
                rec["witness_id"], rec["locator"],
            ),
        )

    for rec in inscriptions:
        cur.execute(
            """INSERT INTO old_norse_runic_inscriptions (
                signum, tradition_id, region, period, transliteration,
                old_norse_normalized, english_translation, carving_category, witness_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                rec["signum"], rec["tradition_id"], rec["region"], rec["period"],
                rec["transliteration"], rec["old_norse_normalized"], rec["english_translation"],
                rec["carving_category"], rec["witness_id"],
            ),
        )

    cur.execute("INSERT INTO old_norse_inscriptions_fts(old_norse_inscriptions_fts) VALUES('rebuild');")
    conn.commit()
    conn.close()
    print(f"[PASS] 已写入三篇历史卢恩诗 {len(poems)} 节与维京铭文实证库 {len(inscriptions)} 条 (+ FTS5)。")
    return len(poems), len(inscriptions)


def main():
    parser = argparse.ArgumentParser(description="Audit and ingest Old Norse rune poems & Rundata ODbL-1.0 inscriptions.")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    args = parser.parse_args()
    ingest_runic_extension(args.sqlite)


if __name__ == "__main__":
    main()
