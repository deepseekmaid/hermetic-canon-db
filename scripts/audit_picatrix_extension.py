"""审计并入库 Picatrix 36 旬、15 颗贝赫尼恒星、49 幅行星图像志、7 篇行星祝祷与《赫耳墨斯十五恒星书》拉丁对照表（Wave 2 + Wave 6D v6.0.0）。"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import re
import sqlite3
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
PIC_DIR = ROOT / "traditions" / "picatrix_latin_ms"
SCHEMA_DIR = ROOT / "schema"
WITNESSES_PATH = ROOT / "sources" / "witnesses.json"

DECANS_PATH = PIC_DIR / "picatrix_decans_36.json"
DECANS_SCHEMA = SCHEMA_DIR / "picatrix_decans.schema.json"
STARS_PATH = PIC_DIR / "behenian_fixed_stars.json"
STARS_SCHEMA = SCHEMA_DIR / "behenian_fixed_stars.schema.json"
IMAGES_PATH = PIC_DIR / "planetary_images.json"
IMAGES_SCHEMA = SCHEMA_DIR / "picatrix_planetary_image.schema.json"
PETITIONS_PATH = PIC_DIR / "planetary_petitions_7.json"
PETITIONS_SCHEMA = SCHEMA_DIR / "picatrix_planetary_petition.schema.json"
HERMES_STARS_PATH = PIC_DIR / "behenian_hermes_latin_15.json"
HERMES_STARS_SCHEMA = SCHEMA_DIR / "behenian_hermes_latin_concordance.schema.json"

DEFAULT_SQLITE = ROOT / "dist" / "canon.sqlite"

CHALDEAN_ORDER = ["mars", "sun", "venus", "mercury", "moon", "saturn", "jupiter"]
PLANETS_7 = ("saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon")
SIGNS_ORDER = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
]
SAFE_PATH_CMD_RE = re.compile(r"^[MLQCZmlqcz0-9\s.,+\-]+$")
SALT_RE = re.compile(r"§\d+|#\d+·TM|\)#\d+|#\d+|\b[a-zA-Z’']{2,}/[a-zA-Z’']{2,}\b")
PICATRIX_COPYRIGHT_BLACKLIST = (
    "john michael greer",
    "christopher warnock",
    "dan attrell",
    "david porreca",
    "david pingree",
    "regulus hess",
    "nigel jackson",
    "renaissance astrology",
)


def _validate_schema(instance: object, schema_path: Path, label: str) -> None:
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    errors = sorted(
        Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(instance),
        key=lambda e: list(e.path),
    )
    if errors:
        raise ValueError(f"[Schema 校验失败] {label}: " + "; ".join(e.message for e in errors[:5]))


def verify_semantic_skeleton(pairs: list[tuple[str, str]], label: str) -> None:
    for idx, (es, zs) in enumerate(pairs):
        if SALT_RE.search(es) or SALT_RE.search(zs):
            raise ValueError(f"[{label}] 反注水门禁拦截 row={idx}: {es!r} | {zs!r}")
    t7: Counter[str] = Counter()
    for _es, zs in pairs:
        hz = "".join(ch for ch in zs if "\u4e00" <= ch <= "\u9fff")
        if len(hz) >= 7:
            t7[hz[-7:]] += 1
    bad_t7 = [(k, v) for k, v in t7.items() if v > 3]
    if bad_t7:
        raise ValueError(f"[{label}] 中文句尾 7 字重复超限 (>3): {bad_t7[:5]}")
    for col_sp in (False, True):
        ec: Counter[str] = Counter()
        zc: Counter[str] = Counter()
        for er, zr in pairs:
            es = re.sub(r"\d+", " ", re.sub(r"«[^»]*»|「[^」]*」", " ", er))
            zs = re.sub(r"\d+", " ", re.sub(r"«[^»]*»|「[^」]*」", " ", zr))
            if col_sp:
                es = re.sub(r"\s+", " ", es).strip()
                zs = re.sub(r"\s+", " ", zs).strip()
            for sb in {es[i : i + 38] for i in range(max(0, len(es) - 37))}:
                ec[sb] += 1
            for sb in {zs[i : i + 14] for i in range(max(0, len(zs) - 13))}:
                zc[sb] += 1
        bad_e = [(k, v) for k, v in ec.items() if v > 2]
        bad_z = [(k, v) for k, v in zc.items() if v > 2]
        if bad_e or bad_z:
            raise ValueError(f"[{label}] 脱敏语义骨架重复超限 (>2, collapse={col_sp}): EN={bad_e[:3]}, ZH={bad_z[:3]}")


def _check_copyright_clean(payload: object, label: str) -> None:
    low = json.dumps(payload, ensure_ascii=False).lower()
    for token in PICATRIX_COPYRIGHT_BLACKLIST:
        if token in low:
            raise ValueError(f"[版权红线拦截] {label} 出现受版权保护现代译者或商站标识: {token!r}")


def validate_decans(decans: list[dict]) -> None:
    _validate_schema(decans, DECANS_SCHEMA, "picatrix_decans_36.json")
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
    _validate_schema(stars, STARS_SCHEMA, "behenian_fixed_stars.json")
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


def validate_planetary_images(images: list[dict]) -> None:
    _validate_schema(images, IMAGES_SCHEMA, "planetary_images.json")
    _check_copyright_clean(images, "planetary_images.json")
    if len(images) < 45:
        raise ValueError(f"Expected >= 45 Picatrix planetary images, got {len(images)}")
    by_planet: Counter[str] = Counter()
    seen_pairs: set[tuple[str, int]] = set()
    for rec in images:
        if rec["witness_id"] != "ms_krakow_bj793_picatrix":
            raise ValueError(f"Picatrix planetary image must cite ms_krakow_bj793_picatrix: {rec['image_id']}")
        pair = (rec["planet"], rec["image_index_in_planet"])
        if pair in seen_pairs:
            raise ValueError(f"Duplicate (planet, image_index_in_planet): {pair}")
        seen_pairs.add(pair)
        by_planet[rec["planet"]] += 1
    for p in PLANETS_7:
        if by_planet[p] < 6:
            raise ValueError(f"Planet {p} has {by_planet[p]} < 6 images in planetary_images.json")
    verify_semantic_skeleton([(r["iconography_en"], r["iconography_zh"]) for r in images], "picatrix_planetary_images_iconography")
    verify_semantic_skeleton([(r["ritual_purpose_en"], r["ritual_purpose_zh"]) for r in images], "picatrix_planetary_images_purpose")


def validate_planetary_petitions(petitions: list[dict]) -> None:
    _validate_schema(petitions, PETITIONS_SCHEMA, "planetary_petitions_7.json")
    _check_copyright_clean(petitions, "planetary_petitions_7.json")
    if len(petitions) != 7 or {r["planet"] for r in petitions} != set(PLANETS_7):
        raise ValueError("planetary_petitions_7.json must cover all 7 classical planets exactly once")
    verify_semantic_skeleton(
        [(r["suffumigation_summary_en"], r["suffumigation_summary_zh"]) for r in petitions],
        "picatrix_planetary_petitions_suff",
    )
    verify_semantic_skeleton(
        [(r["petition_domains_en"], r["petition_domains_zh"]) for r in petitions],
        "picatrix_planetary_petitions_domains",
    )


def validate_behenian_hermes_concordance(hermes_rows: list[dict]) -> None:
    _validate_schema(hermes_rows, HERMES_STARS_SCHEMA, "behenian_hermes_latin_15.json")
    _check_copyright_clean(hermes_rows, "behenian_hermes_latin_15.json")
    indices = [r["star_index"] for r in sorted(hermes_rows, key=lambda x: x["star_index"])]
    if indices != list(range(1, 16)):
        raise ValueError(f"behenian_hermes_latin_15.json must cover star_index 1..15, got {indices}")
    for r in hermes_rows:
        if r["hermes_witness_id"] != "hermes_de_xv_stellis_latin_1508":
            raise ValueError(f"Invalid hermes_witness_id on star {r['star_index']}")
        if r["agrippa_latin_witness_id"] != "agrippa_1533_cologne_latin":
            raise ValueError(f"Invalid agrippa_latin_witness_id on star {r['star_index']}")
    verify_semantic_skeleton(
        [(r["talisman_operation_en"], r["talisman_operation_zh"]) for r in hermes_rows],
        "behenian_hermes_latin_15",
    )


def _sync_witnesses_if_missing(cur: sqlite3.Cursor) -> None:
    if not WITNESSES_PATH.is_file():
        return
    for w in json.loads(WITNESSES_PATH.read_text(encoding="utf-8")):
        cur.execute(
            """
            INSERT OR REPLACE INTO witnesses
            (witness_id, work_title, author, date_witness, archive, identifier, license, attribution_notice, url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                w["witness_id"], w["work_title"], w["author"], w["date_witness"],
                w["archive"], w["identifier"], w["license"], w.get("attribution_notice"), w["url"],
            ),
        )


def ingest_picatrix_extension(sqlite_path: Path = DEFAULT_SQLITE) -> tuple[int, int]:
    decans = json.loads(DECANS_PATH.read_text(encoding="utf-8"))
    stars = json.loads(STARS_PATH.read_text(encoding="utf-8"))
    images = json.loads(IMAGES_PATH.read_text(encoding="utf-8"))
    petitions = json.loads(PETITIONS_PATH.read_text(encoding="utf-8"))
    hermes_rows = json.loads(HERMES_STARS_PATH.read_text(encoding="utf-8"))

    validate_decans(decans)
    validate_behenian_stars(stars)
    validate_planetary_images(images)
    validate_planetary_petitions(petitions)
    validate_behenian_hermes_concordance(hermes_rows)

    conn = sqlite3.connect(sqlite_path)
    conn.execute("PRAGMA foreign_keys = ON;")
    cur = conn.cursor()
    _sync_witnesses_if_missing(cur)

    # Drop child concordance table BEFORE parent behenian_fixed_stars
    cur.execute("DROP TABLE IF EXISTS behenian_hermes_latin_concordance;")
    cur.execute("DROP TABLE IF EXISTS picatrix_planetary_petitions;")
    cur.execute("DROP TABLE IF EXISTS picatrix_planetary_images;")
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

    cur.execute("""
        CREATE TABLE picatrix_planetary_images (
            image_id TEXT PRIMARY KEY,
            tradition_id TEXT NOT NULL REFERENCES traditions(tradition_id),
            planet TEXT NOT NULL CHECK(planet IN ('saturn', 'jupiter', 'mars', 'sun', 'venus', 'mercury', 'moon')),
            image_index_in_planet INTEGER NOT NULL CHECK(image_index_in_planet >= 1),
            attributed_sage TEXT NOT NULL,
            latin_excerpt TEXT NOT NULL,
            iconography_en TEXT NOT NULL,
            iconography_zh TEXT NOT NULL,
            recommended_stone_or_metal TEXT NOT NULL,
            ritual_purpose_en TEXT NOT NULL,
            ritual_purpose_zh TEXT NOT NULL,
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            agrippa_parallel_locator TEXT,
            locator TEXT NOT NULL,
            UNIQUE(planet, image_index_in_planet)
        );
    """)

    cur.execute("""
        CREATE TABLE picatrix_planetary_petitions (
            petition_id TEXT PRIMARY KEY,
            tradition_id TEXT NOT NULL REFERENCES traditions(tradition_id),
            planet TEXT NOT NULL UNIQUE CHECK(planet IN ('saturn', 'jupiter', 'mars', 'sun', 'venus', 'mercury', 'moon')),
            planetary_names_invoked_json TEXT NOT NULL,
            vestment_color TEXT NOT NULL,
            censer_material TEXT NOT NULL,
            suffumigation_recipe_latin TEXT NOT NULL,
            suffumigation_summary_en TEXT NOT NULL,
            suffumigation_summary_zh TEXT NOT NULL,
            oration_latin_incipit TEXT NOT NULL,
            petition_domains_en TEXT NOT NULL,
            petition_domains_zh TEXT NOT NULL,
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            locator TEXT NOT NULL
        );
    """)

    cur.execute("""
        CREATE TABLE behenian_hermes_latin_concordance (
            star_index INTEGER PRIMARY KEY CHECK(star_index BETWEEN 1 AND 15) REFERENCES behenian_fixed_stars(star_index),
            tradition_id TEXT NOT NULL REFERENCES traditions(tradition_id),
            hermes_star_name_latin TEXT NOT NULL,
            arabic_translit_variants_json TEXT NOT NULL,
            medieval_longitude_text TEXT NOT NULL,
            hermes_stone_latin TEXT NOT NULL,
            hermes_herb_latin TEXT NOT NULL,
            hermes_latin_excerpt TEXT NOT NULL,
            talisman_operation_en TEXT NOT NULL,
            talisman_operation_zh TEXT NOT NULL,
            agrippa_1533_latin_excerpt TEXT NOT NULL,
            hermes_witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            agrippa_latin_witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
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

    for rec in images:
        cur.execute(
            """INSERT INTO picatrix_planetary_images (
                image_id, tradition_id, planet, image_index_in_planet, attributed_sage,
                latin_excerpt, iconography_en, iconography_zh, recommended_stone_or_metal,
                ritual_purpose_en, ritual_purpose_zh, witness_id, agrippa_parallel_locator, locator
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                rec["image_id"], rec["tradition_id"], rec["planet"], rec["image_index_in_planet"],
                rec["attributed_sage"], rec["latin_excerpt"], rec["iconography_en"], rec["iconography_zh"],
                rec["recommended_stone_or_metal"], rec["ritual_purpose_en"], rec["ritual_purpose_zh"],
                rec["witness_id"], rec.get("agrippa_parallel_locator"), rec["locator"],
            ),
        )

    for rec in petitions:
        cur.execute(
            """INSERT INTO picatrix_planetary_petitions (
                petition_id, tradition_id, planet, planetary_names_invoked_json, vestment_color,
                censer_material, suffumigation_recipe_latin, suffumigation_summary_en,
                suffumigation_summary_zh, oration_latin_incipit, petition_domains_en,
                petition_domains_zh, witness_id, locator
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                rec["petition_id"], rec["tradition_id"], rec["planet"],
                json.dumps(rec["planetary_names_invoked"], ensure_ascii=False),
                rec["vestment_color"], rec["censer_material"], rec["suffumigation_recipe_latin"],
                rec["suffumigation_summary_en"], rec["suffumigation_summary_zh"],
                rec["oration_latin_incipit"], rec["petition_domains_en"], rec["petition_domains_zh"],
                rec["witness_id"], rec["locator"],
            ),
        )

    for rec in sorted(hermes_rows, key=lambda r: r["star_index"]):
        cur.execute(
            """INSERT INTO behenian_hermes_latin_concordance (
                star_index, tradition_id, hermes_star_name_latin, arabic_translit_variants_json,
                medieval_longitude_text, hermes_stone_latin, hermes_herb_latin, hermes_latin_excerpt,
                talisman_operation_en, talisman_operation_zh, agrippa_1533_latin_excerpt,
                hermes_witness_id, agrippa_latin_witness_id, locator
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                rec["star_index"], rec["tradition_id"], rec["hermes_star_name_latin"],
                json.dumps(rec["arabic_translit_variants"], ensure_ascii=False),
                rec["medieval_longitude_text"], rec["hermes_stone_latin"], rec["hermes_herb_latin"],
                rec["hermes_latin_excerpt"], rec["talisman_operation_en"], rec["talisman_operation_zh"],
                rec["agrippa_1533_latin_excerpt"], rec["hermes_witness_id"], rec["agrippa_latin_witness_id"],
                rec["locator"],
            ),
        )

    fk_errors = cur.execute("PRAGMA foreign_key_check;").fetchall()
    if fk_errors:
        raise RuntimeError(f"picatrix_* 外键完整性校验失败: {fk_errors[:5]}")

    cur.executemany(
        "INSERT OR REPLACE INTO build_metadata VALUES (?, ?)",
        [
            ("picatrix_planetary_images_count", str(len(images))),
            ("picatrix_planetary_petitions_count", str(len(petitions))),
            ("behenian_hermes_concordance_count", str(len(hermes_rows))),
        ],
    )

    conn.commit()
    conn.close()
    print(
        f"[PASS] 已写入 Picatrix 36 旬 (36/36 la)、15 颗贝赫尼恒星 (15/15 唯一符印)、"
        f"{len(images)} 幅行星图像志、{len(petitions)} 篇行星祝祷与 {len(hermes_rows)} 条赫耳墨斯十五恒星拉丁对照。"
    )
    return len(decans), len(stars)


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit and ingest Picatrix 5 core extension tables.")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    args = parser.parse_args()
    ingest_picatrix_extension(args.sqlite)


if __name__ == "__main__":
    main()
