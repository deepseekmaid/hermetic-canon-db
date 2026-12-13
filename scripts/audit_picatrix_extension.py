"""审计并入库 Picatrix 36 旬一手拉丁原典与 15 颗贝赫尼恒星（Wave 2）。"""
import argparse
import hashlib
import json
import re
import sqlite3
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parent.parent
DECANS_PATH = ROOT / "traditions" / "picatrix_latin_ms" / "picatrix_decans_36.json"
DECANS_SCHEMA = ROOT / "schema" / "picatrix_decans.schema.json"
STARS_PATH = ROOT / "traditions" / "picatrix_latin_ms" / "behenian_fixed_stars.json"
STARS_SCHEMA = ROOT / "schema" / "behenian_fixed_stars.schema.json"
DEFAULT_SQLITE = ROOT / "dist" / "canon.sqlite"

CHALDEAN_ORDER = ["mars", "sun", "venus", "mercury", "moon", "saturn", "jupiter"]
SIGNS_ORDER = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
]
SAFE_PATH_CMD_RE = re.compile(r"^[MLQCZmlqcz0-9\s.,+\-]+$")


def validate_decans(decans: list[dict]) -> None:
    schema = json.loads(DECANS_SCHEMA.read_text(encoding="utf-8"))
    jsonschema.validate(decans, schema)
    if len(decans) != 36:
        raise ValueError(f"Expected 36 decans, got {len(decans)}")
    sorted_d = sorted(decans, key=lambda r: r["decan_index"])
    cursor = 0.0
    for idx, rec in enumerate(sorted_d, start=1):
        if rec["decan_index"] != idx:
            raise ValueError(f"Non-contiguous decan_index: expected {idx}, got {rec['decan_index']}")
        expected_sign = SIGNS_ORDER[(idx - 1) // 3]
        expected_sub = ((idx - 1) % 3) + 1
        if rec["zodiac_sign"] != expected_sign or rec["decan_in_sign"] != expected_sub:
            raise ValueError(f"Decan {idx} sign/sub mismatch: {rec['zodiac_sign']}#{rec['decan_in_sign']}")
        if abs(rec["start_deg"] - cursor) > 1e-9 or abs(rec["end_deg"] - (cursor + 10.0)) > 1e-9:
            raise ValueError(f"Decan {idx} degree gap/overlap: [{rec['start_deg']}, {rec['end_deg']}] vs [{cursor}, {cursor + 10.0}]")
        cursor += 10.0
        expected_ruler = CHALDEAN_ORDER[(idx - 1) % 7]
        if rec["chaldean_ruler"] != expected_ruler:
            raise ValueError(f"Decan {idx} Chaldean ruler mismatch: expected {expected_ruler}, got {rec['chaldean_ruler']}")
        if rec["excerpt_language"] != "la" or rec["excerpt_witness_id"] != "ms_krakow_bj793_picatrix":
            raise ValueError(f"Decan {idx} must be primary Latin witness ms_krakow_bj793_picatrix")
    if abs(cursor - 360.0) > 1e-9:
        raise ValueError(f"36 decans did not cover 360.0°: ended at {cursor}")


def validate_behenian_stars(stars: list[dict]) -> None:
    schema = json.loads(STARS_SCHEMA.read_text(encoding="utf-8"))
    jsonschema.validate(stars, schema)
    if len(stars) != 15:
        raise ValueError(f"Expected 15 Behenian stars, got {len(stars)}")
    seen_hashes: set[str] = set()
    seen_hips: set[int] = set()
    for idx, rec in enumerate(sorted(stars, key=lambda r: r["star_index"]), start=1):
        if rec["star_index"] != idx:
            raise ValueError(f"Non-contiguous star_index: {rec['star_index']}")
        if rec["hipparcos_id"] in seen_hips:
            raise ValueError(f"Duplicate Hipparcos ID: {rec['hipparcos_id']}")
        seen_hips.add(rec["hipparcos_id"])
        for prim in rec["character_primitives"]:
            if prim["type"] == "path":
                d = prim.get("d", "")
                if not d or not SAFE_PATH_CMD_RE.match(d):
                    raise ValueError(f"Unsafe SVG path command in {rec['entity_id']}: {d}")
        h = hashlib.sha256(json.dumps(rec["character_primitives"], sort_keys=True).encode("utf-8")).hexdigest()
        if h in seen_hashes:
            raise ValueError(f"Duplicate character_primitives detected on {rec['entity_id']}")
        seen_hashes.add(h)


def ingest_picatrix_extension(sqlite_path: Path = DEFAULT_SQLITE) -> tuple[int, int]:
    decans = json.loads(DECANS_PATH.read_text(encoding="utf-8"))
    stars = json.loads(STARS_PATH.read_text(encoding="utf-8"))
    validate_decans(decans)
    validate_behenian_stars(stars)

    conn = sqlite3.connect(sqlite_path)
    conn.execute("PRAGMA foreign_keys = ON;")
    cur = conn.cursor()

    cur.execute("DROP TABLE IF EXISTS picatrix_decans;")
    cur.execute("DROP TABLE IF EXISTS behenian_fixed_stars;")

    cur.execute("""
        CREATE TABLE picatrix_decans (
            entity_id TEXT PRIMARY KEY,
            tradition_id TEXT NOT NULL REFERENCES traditions(tradition_id),
            decan_index INTEGER NOT NULL UNIQUE CHECK(decan_index BETWEEN 1 AND 36),
            zodiac_sign TEXT NOT NULL,
            decan_in_sign INTEGER NOT NULL CHECK(decan_in_sign BETWEEN 1 AND 3),
            start_deg REAL NOT NULL,
            end_deg REAL NOT NULL,
            chaldean_ruler TEXT NOT NULL,
            latin_excerpt TEXT NOT NULL,
            excerpt_language TEXT NOT NULL,
            excerpt_witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            iconography_summary TEXT NOT NULL,
            effects_summary TEXT NOT NULL,
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            locator TEXT NOT NULL
        );
    """)

    cur.execute("""
        CREATE TABLE behenian_fixed_stars (
            entity_id TEXT PRIMARY KEY,
            tradition_id TEXT NOT NULL REFERENCES traditions(tradition_id),
            star_index INTEGER NOT NULL UNIQUE CHECK(star_index BETWEEN 1 AND 15),
            traditional_name TEXT NOT NULL,
            bayer_designation TEXT NOT NULL,
            hipparcos_id INTEGER NOT NULL UNIQUE,
            ra_deg_j2000 REAL NOT NULL,
            dec_deg_j2000 REAL NOT NULL,
            pm_ra_mas_yr REAL NOT NULL,
            pm_dec_mas_yr REAL NOT NULL,
            planetary_nature_json TEXT NOT NULL,
            gemstone TEXT NOT NULL,
            herb TEXT NOT NULL,
            talismanic_image_summary TEXT NOT NULL,
            latin_or_primary_excerpt TEXT NOT NULL,
            character_primitives_json TEXT NOT NULL,
            character_sha256 TEXT NOT NULL UNIQUE,
            woodcut_source TEXT NOT NULL,
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            locator TEXT NOT NULL
        );
    """)

    for rec in decans:
        cur.execute(
            """INSERT INTO picatrix_decans (
                entity_id, tradition_id, decan_index, zodiac_sign, decan_in_sign,
                start_deg, end_deg, chaldean_ruler, latin_excerpt, excerpt_language,
                excerpt_witness_id, iconography_summary, effects_summary, witness_id, locator
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                rec["entity_id"], rec["tradition_id"], rec["decan_index"], rec["zodiac_sign"],
                rec["decan_in_sign"], rec["start_deg"], rec["end_deg"], rec["chaldean_ruler"],
                rec["latin_excerpt"], rec["excerpt_language"], rec["excerpt_witness_id"],
                rec["iconography_summary"], rec["effects_summary"], rec["witness_id"], rec["locator"],
            ),
        )

    for rec in stars:
        prim_json = json.dumps(rec["character_primitives"], ensure_ascii=False, sort_keys=True)
        prim_sha = hashlib.sha256(prim_json.encode("utf-8")).hexdigest()
        cur.execute(
            """INSERT INTO behenian_fixed_stars (
                entity_id, tradition_id, star_index, traditional_name, bayer_designation,
                hipparcos_id, ra_deg_j2000, dec_deg_j2000, pm_ra_mas_yr, pm_dec_mas_yr,
                planetary_nature_json, gemstone, herb, talismanic_image_summary,
                latin_or_primary_excerpt, character_primitives_json, character_sha256,
                woodcut_source, witness_id, locator
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                rec["entity_id"], rec["tradition_id"], rec["star_index"], rec["traditional_name"],
                rec["bayer_designation"], rec["hipparcos_id"], rec["ra_deg_j2000"], rec["dec_deg_j2000"],
                rec["pm_ra_mas_yr"], rec["pm_dec_mas_yr"], json.dumps(rec["planetary_nature"], ensure_ascii=False),
                rec["gemstone"], rec["herb"], rec["talismanic_image_summary"],
                rec["latin_or_primary_excerpt"], prim_json, prim_sha,
                rec["woodcut_source"], rec["witness_id"], rec["locator"],
            ),
        )

    conn.commit()
    conn.close()
    print(f"[PASS] 已写入 Picatrix 36 旬 (36/36 la, 0°..360°) 与 15 颗贝赫尼恒星 (15/15 唯一符印)。")
    return len(decans), len(stars)


def main():
    parser = argparse.ArgumentParser(description="Audit and ingest Picatrix 36 decans & 15 Behenian fixed stars.")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    args = parser.parse_args()
    ingest_picatrix_extension(args.sqlite)


if __name__ == "__main__":
    main()
