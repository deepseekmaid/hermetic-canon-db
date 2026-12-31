#!/usr/bin/env python3
"""
CI 审计门禁与 SQLite 编译：第 9 大体系「希腊/科普特魔法纸莎草」（pgm_ancient_papyri，v5.3.0 / 2.3.0）。

写入 6 张核心表 + 2 张 FTS5 虚表（全部开启 PRAGMA foreign_keys = ON）：
  1. pgm_papyri_texts (+ pgm_papyri_fts) — >= 160 份核心 PGM + Supplementum Magicum I-II 文献段落（CC-BY-3.0 / PD，0 SA/ODbL）
  2. pgm_voces_magicae — >= 45 条经典圣名/魔词（实时校验米利都等值数、回文标记、七元音分布）
  3. pgm_schemata_templates — >= 12 条古典图形咒语阵（绑定 spell_id 与 voces_id 双外键）
  4. pgm_charakteres_catalog — 24 枚实证环端魔法符号（与 PGM_CHARAKTERES_DUCTUS 双向对齐，ringlet_count >= 1）
  5. pgm_homeromanteion_216 — 精确 216 组三骰《荷马神谕》（ααα..ϛϛϛ，>= 195 条现存六步格诗 + 如实记阙 papyrus_lacuna + Butler PD 英译 + ΑΘΗΝΑ 藏头校验）
  6. pgm_coptic_magical_texts (+ pgm_coptic_fts) — >= 50 条多方言科普特魔法文献（真实科普特 Unicode U+2C80..U+2CFF / U+03E2..U+03EF，0 XML 标签，单表严格隔离 ODbL/SA）

反版权、反模板与单表许可证隔离门禁：
  - 严禁出现 Hans Dieter Betz / University of Chicago Press / Preisendanz / Bruno Currie 受版权译注；
  - 严禁任何 NC（Non-Commercial）非商业许可见证混入；
  - pgm_coptic_magical_texts 的 ODbL-1.0 / ShareAlike 见证（coptic_scriptorium_kyprianos）严禁出现在其余 5 张希腊 PGM 表；
  - 中英文摘要/断语滑窗查重（EN 40 字符 / ZH 16 字符跨行最大重复 <= 2）。
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sqlite3
import sys
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp_server.engines.pgm_greek_ductus import PGM_CHARAKTERES_DUCTUS, coarse_grid_signature
from mcp_server.greek_isopsephy import compute_greek_isopsephy, generate_pgm_schema_grid
from mcp_server.homeromanteion import (
    HOMEROMANTEION_ATHENA_ACROSTIC,
    extract_acrostic_first_five,
    format_greek_dice_label,
    index_to_throw,
)

PGM_DIR = ROOT / "traditions" / "pgm_ancient_papyri"
SCHEMA_DIR = ROOT / "schema"
DEFAULT_SQLITE = ROOT / "dist" / "canon.sqlite"

PGM_COPYRIGHT_BLACKLIST = (
    "hans dieter betz",
    "university of chicago press",
    "greek magical papyri in translation",
    "preisendanz",
    "bruno currie",
    "cc-by-nc",
    "by-nc-sa",
    "non-commercial",
    "noncommercial",
)

GREEK_PGM_ALLOWED_WITNESSES = {
    "idp_dclp_pgm_epidoc",
    "kenyon_1893_british_museum_papyri",
    "first1kgreek_homer_tlg0012",
    "butler_1898_1900_homer_pd",
}

COPTIC_UNICODE_RE = re.compile(r"[\u2c80-\u2cff\u03e2-\u03ef]")


def _validate_schema(data: object, schema_name: str) -> None:
    sc = json.loads((SCHEMA_DIR / schema_name).read_text(encoding="utf-8"))
    jsonschema.validate(data, sc)


HARD_SALT_AND_SLASH_RE = re.compile(
    r"§\d+|#\d+·TM|\)#\d+|#\d+|\b[a-zA-Z’']{2,}/[a-zA-Z’']{2,}\b"
)


def desensitize_semantic_skeleton(text: str, *, collapse_spaces: bool = False) -> str:
    """Strip citations, epic loci, TM numbers, Greek dice labels, and digits to spaces for pure semantic-skeleton check."""
    t = re.sub(r"«[^»]*»|「[^」]*」", " ", text)
    t = re.sub(r"\b(?:Il\.|Od\.|Iliad|Odyssey)\s*[0-9IVXLCDM]+(?:\.[0-9]+)?\*?", " ", t)
    t = re.sub(r"\bTM\s*\d+\b", " ", t)
    t = re.sub(r"(?<![Α-Ωα-ωἀ-῾])[αβγδεϛΑΒΓΔΕϚ]{3}(?![Α-Ωα-ωἀ-῾])", " ", t)
    t = re.sub(r"\d+", " ", t)
    if collapse_spaces:
        t = re.sub(r"\s+", " ", t).strip()
    return t


def audit_anti_salting_and_skeleton(
    pairs: list[tuple[str, str]],
    table_label: str,
) -> dict[str, int]:
    """Audit (en, zh) pairs for artificial salts/slash-pairs and desensitized skeleton sliding-window bounds."""
    salt_hits = 0
    for idx, (en, zh) in enumerate(pairs):
        for col_tag, txt in (("en", en), ("zh", zh)):
            m = HARD_SALT_AND_SLASH_RE.search(txt)
            if m:
                salt_hits += 1
                raise ValueError(
                    f"{table_label} row {idx} ({col_tag}) matched forbidden salt/slash pattern {m.group(0)!r}: {txt!r}"
                )

    max_en38_viol = 0
    max_zh14_viol = 0
    tail7_cnt: collections.Counter[str] = collections.Counter()
    for _en, zh in pairs:
        hanzi = "".join(ch for ch in zh if "\u4e00" <= ch <= "\u9fff")
        if len(hanzi) >= 7:
            tail7_cnt[hanzi[-7:]] += 1
    tail7_viol = sum(1 for v in tail7_cnt.values() if v > 3)
    if tail7_viol:
        sub, cnt = tail7_cnt.most_common(1)[0]
        raise ValueError(f"{table_label} Chinese trailing 7-Hanzi clause repeated {cnt}x (>3): {sub!r}")

    for collapse in (False, True):
        en_win: collections.Counter[str] = collections.Counter()
        zh_win: collections.Counter[str] = collections.Counter()
        for en, zh in pairs:
            es = desensitize_semantic_skeleton(en, collapse_spaces=collapse)
            zs = desensitize_semantic_skeleton(zh, collapse_spaces=collapse)
            for sub in {es[i : i + 38] for i in range(max(0, len(es) - 37))}:
                en_win[sub] += 1
            for sub in {zs[i : i + 14] for i in range(max(0, len(zs) - 13))}:
                zh_win[sub] += 1
        ev = sum(1 for v in en_win.values() if v > 2)
        zv = sum(1 for v in zh_win.values() if v > 2)
        max_en38_viol = max(max_en38_viol, ev)
        max_zh14_viol = max(max_zh14_viol, zv)
        if ev:
            sub, cnt = en_win.most_common(1)[0]
            raise ValueError(
                f"{table_label} desensitized EN 38-char skeleton (collapse={collapse}) repeated {cnt}x (>2): {sub!r}"
            )
        if zv:
            sub, cnt = zh_win.most_common(1)[0]
            raise ValueError(
                f"{table_label} desensitized ZH 14-char skeleton (collapse={collapse}) repeated {cnt}x (>2): {sub!r}"
            )

    return {
        "salt_hits": salt_hits,
        "en38_violations": max_en38_viol,
        "zh14_violations": max_zh14_viol,
        "tail7_violations": tail7_viol,
    }


def _check_sliding_window(rows: list[dict], en_key: str, zh_key: str, table_label: str) -> None:
    audit_anti_salting_and_skeleton([(row[en_key], row[zh_key]) for row in rows], table_label)


def _check_copyright_and_license_isolation(
    spells: list[dict],
    voces: list[dict],
    schemata: list[dict],
    charakteres: list[dict],
    homero: list[dict],
    coptic: list[dict],
) -> None:
    blob_parts: list[str] = []
    for coll in (spells, voces, schemata, charakteres, homero, coptic):
        for row in coll:
            blob_parts.append(json.dumps(row, ensure_ascii=False))
    low_blob = " ".join(blob_parts).lower()
    for banned in PGM_COPYRIGHT_BLACKLIST:
        if banned in low_blob:
            raise ValueError(f"Copyright / NC blacklist hit in PGM Wave 6B data: {banned!r}")

    # Strict single-table ODbL/SA isolation: Greek PGM tables MUST NEVER use coptic_scriptorium_kyprianos or any SA/ODbL witness
    for tbl_name, coll in (
        ("pgm_papyri_texts", spells),
        ("pgm_voces_magicae", voces),
        ("pgm_schemata_templates", schemata),
        ("pgm_charakteres_catalog", charakteres),
        ("pgm_homeromanteion_216", homero),
    ):
        bad_w = {r["witness_id"] for r in coll} - GREEK_PGM_ALLOWED_WITNESSES
        if bad_w:
            raise ValueError(f"License isolation breach on {tbl_name}: disallowed witness(es) {bad_w}")

    for c in coptic:
        if c["witness_id"] != "coptic_scriptorium_kyprianos":
            raise ValueError(f"Coptic table row {c['coptic_text_id']} must use coptic_scriptorium_kyprianos")
        if "<" in c["coptic_excerpt"] or ">" in c["coptic_excerpt"]:
            raise ValueError(f"Unstripped XML tag in Coptic excerpt on {c['coptic_text_id']}")
        if not COPTIC_UNICODE_RE.search(c["coptic_excerpt"]):
            raise ValueError(f"Missing real Coptic Unicode (U+2C80..U+2CFF / U+03E2..U+03EF) on {c['coptic_text_id']}")

    _check_sliding_window(spells, "summary_en", "summary_zh", "pgm_papyri_texts")
    _check_sliding_window(homero, "oracular_gist_en", "oracular_gist_zh", "pgm_homeromanteion_216")
    _check_sliding_window(coptic, "summary_en", "summary_zh", "pgm_coptic_magical_texts")


def _audit_homeromanteion_invariants(homero: list[dict]) -> int:
    if len(homero) != 216:
        raise ValueError(f"pgm_homeromanteion_216 must have exact 216 rows, got {len(homero)}")
    extant_cnt = 0
    for expected_idx, row in enumerate(homero, start=1):
        d1, d2, d3 = index_to_throw(expected_idx)
        lbl = format_greek_dice_label(d1, d2, d3)
        if (
            row["throw_index"] != expected_idx
            or (row["die_1"], row["die_2"], row["die_3"]) != (d1, d2, d3)
            or row["greek_dice_label"] != lbl
        ):
            raise ValueError(f"Homeromanteion ordering/label mismatch at index {expected_idx}: {row}")
        if row["attestation_status"] == "papyrus_lacuna":
            if row["epic_source"] != "unknown_lacuna" or row["epic_book"] is not None or row["epic_line"] is not None:
                raise ValueError(f"Lacuna row {expected_idx} must not fabricate epic_source/book/line: {row}")
        else:
            extant_cnt += 1
            if row["epic_source"] not in ("Iliad", "Odyssey") or not row["epic_book"] or not row["epic_line"]:
                raise ValueError(f"Extant Homeromanteion row {expected_idx} missing valid Homeric locus: {row}")
            if not any(("\u0370" <= ch <= "\u03ff") or ("\u1f00" <= ch <= "\u1fff") for ch in row["greek_hexameter"]):
                raise ValueError(f"Extant Homeromanteion row {expected_idx} lacks Greek characters")
    if extant_cnt < 195:
        raise ValueError(f"Homeromanteion extant hexameters {extant_cnt} < 195 minimum")
    acrostic = extract_acrostic_first_five(homero)
    if acrostic != HOMEROMANTEION_ATHENA_ACROSTIC:
        raise ValueError(f"Homeromanteion throws 1..5 acrostic {acrostic!r} != {HOMEROMANTEION_ATHENA_ACROSTIC!r}")
    return extant_cnt


def audit_and_load_pgm(sqlite_path: Path, smoke_mode: bool = False) -> dict:
    spells_p = PGM_DIR / "papyri_texts_44.json"
    voces_p = PGM_DIR / "voces_magicae_48.json"
    schem_p = PGM_DIR / "schemata_templates_14.json"
    char_p = PGM_DIR / "charakteres_catalog_24.json"
    homero_p = PGM_DIR / "homeromanteion_216.json"
    coptic_p = PGM_DIR / "coptic_magical_texts.json"

    if not voces_p.is_file():
        from scripts.ingest_pgm_epidoc import build_pgm_datasets
        build_pgm_datasets(smoke_test=smoke_mode)

    spells = json.loads(spells_p.read_text(encoding="utf-8"))
    voces = json.loads(voces_p.read_text(encoding="utf-8"))
    schemata = json.loads(schem_p.read_text(encoding="utf-8"))
    charakteres = json.loads(char_p.read_text(encoding="utf-8"))
    homero = json.loads(homero_p.read_text(encoding="utf-8"))
    coptic = json.loads(coptic_p.read_text(encoding="utf-8"))

    _validate_schema(spells, "pgm_papyri_texts.schema.json")
    _validate_schema(voces, "pgm_voces_magicae.schema.json")
    _validate_schema(schemata, "pgm_schemata_templates.schema.json")
    _validate_schema(charakteres, "pgm_charakteres_catalog.schema.json")
    _validate_schema(homero, "pgm_homeromanteion_216.schema.json")
    _validate_schema(coptic, "pgm_coptic_magical_texts.schema.json")

    suppl_mag_cnt = sum(1 for s in spells if s["pgm_id"].startswith("Suppl.Mag."))
    if (
        len(spells) < 160
        or suppl_mag_cnt < 25
        or len(voces) < 45
        or len(schemata) < 12
        or len(charakteres) < 24
        or len(coptic) < 50
    ):
        raise ValueError(
            f"PGM Wave 6B minimums unmet: spells={len(spells)}(>=160), suppl_mag={suppl_mag_cnt}(>=25), "
            f"voces={len(voces)}(>=45), schemata={len(schemata)}(>=12), charakteres={len(charakteres)}(>=24), "
            f"coptic={len(coptic)}(>=50)"
        )

    homero_extant_cnt = _audit_homeromanteion_invariants(homero)
    _check_copyright_and_license_isolation(spells, voces, schemata, charakteres, homero, coptic)

    # Zero-mental-math verification of every Voces Magicae & Schēma
    for v in voces:
        iso = compute_greek_isopsephy(v["greek_formula"])
        if (
            v["isopsephy_value"] != iso["total_value"]
            or v["letter_count"] != iso["letter_count"]
            or v["digital_root"] != iso["digital_root"]
            or v["is_palindrome"] != iso["is_palindrome"]
        ):
            raise ValueError(f"Isopsephy mismatch on {v['voces_id']}: {v} vs {iso}")

    voces_map = {v["voces_id"]: v for v in voces}
    assert voces_map["pgm:voces:abrasax"]["isopsephy_value"] == 365
    assert voces_map["pgm:voces:meithras"]["isopsephy_value"] == 365
    assert voces_map["pgm:voces:iao"]["isopsephy_value"] == 811
    assert voces_map["pgm:voces:ablanathanalba"]["is_palindrome"] is True

    for sc in schemata:
        grid = generate_pgm_schema_grid(sc["base_formula"], sc["schema_kind"])
        if sc["rows"] != grid["rows"] or sc["row_count"] != grid["row_count"] or sc["total_chars"] != grid["total_chars"]:
            raise ValueError(f"Schēma geometry mismatch on {sc['schema_id']}")

    if {c["charakter_id"] for c in charakteres} != set(PGM_CHARAKTERES_DUCTUS.keys()):
        raise ValueError("charakteres_catalog_24.json IDs disagree with PGM_CHARAKTERES_DUCTUS")
    shas = {c["geometry_sha256"] for c in charakteres}
    coarse = {coarse_grid_signature(PGM_CHARAKTERES_DUCTUS[c["charakter_id"]]["strokes"], 0.05) for c in charakteres}
    if len(shas) != len(charakteres) or len(coarse) != len(charakteres):
        raise ValueError("Duplicate geometry detected in pgm_charakteres_catalog")
    if any(c["ringlet_count"] < 1 for c in charakteres):
        raise ValueError("Every PGM charakter must have ringlet_count >= 1")

    conn = sqlite3.connect(sqlite_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")

        witnesses_all = json.loads((ROOT / "sources" / "witnesses.json").read_text(encoding="utf-8"))
        pgm_witness_ids = GREEK_PGM_ALLOWED_WITNESSES | {"coptic_scriptorium_kyprianos"}
        for w in witnesses_all:
            if "NC" in w["license"].upper():
                raise ValueError(f"Non-Commercial license strictly forbidden in witnesses: {w['witness_id']} ({w['license']})")
            if w["witness_id"] in pgm_witness_ids:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO witnesses (
                        witness_id, work_title, author, date_witness, archive, identifier, license, attribution_notice, url
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        w["witness_id"], w["work_title"], w["author"], w["date_witness"],
                        w["archive"], w["identifier"], w["license"], w.get("attribution_notice", ""), w["url"],
                    ),
                )

        conn.execute(
            """
            INSERT OR REPLACE INTO traditions (tradition_id, display_name, historical_era, primary_language)
            VALUES (?, ?, ?, ?)
            """,
            (
                "pgm_ancient_papyri",
                "Greek & Coptic Magical Papyri (PGM / Suppl.Mag. / Homeromanteion / Kyprianos): EpiDoc Texts, 216-Throw Homeric Dice Oracle, Voces Magicae, Isopsephy, Schēmata & Charakteres",
                "4th c. BCE - 11th c. CE",
                "grc/cop",
            ),
        )

        conn.executescript(
            """
            DROP TABLE IF EXISTS pgm_coptic_fts;
            DROP TABLE IF EXISTS pgm_coptic_magical_texts;
            DROP TABLE IF EXISTS pgm_homeromanteion_216;
            DROP TABLE IF EXISTS pgm_papyri_fts;
            DROP TABLE IF EXISTS pgm_charakteres_catalog;
            DROP TABLE IF EXISTS pgm_schemata_templates;
            DROP TABLE IF EXISTS pgm_voces_magicae;
            DROP TABLE IF EXISTS pgm_papyri_texts;

            CREATE TABLE pgm_papyri_texts (
                spell_id TEXT PRIMARY KEY,
                tradition_id TEXT NOT NULL CHECK (tradition_id = 'pgm_ancient_papyri') REFERENCES traditions(tradition_id),
                pgm_id TEXT NOT NULL,
                tm_id TEXT NOT NULL,
                shelfmark TEXT NOT NULL,
                dating_ce TEXT NOT NULL,
                provenance_place TEXT NOT NULL,
                ritual_category TEXT NOT NULL,
                greek_excerpt TEXT NOT NULL,
                summary_en TEXT NOT NULL,
                summary_zh TEXT NOT NULL,
                locator TEXT NOT NULL,
                witness_id TEXT NOT NULL REFERENCES witnesses(witness_id)
            );

            CREATE VIRTUAL TABLE pgm_papyri_fts USING fts5(
                spell_id, pgm_id, shelfmark, greek_excerpt, summary_en, summary_zh,
                content='pgm_papyri_texts', content_rowid='rowid'
            );

            CREATE TABLE pgm_voces_magicae (
                voces_id TEXT PRIMARY KEY,
                tradition_id TEXT NOT NULL CHECK (tradition_id = 'pgm_ancient_papyri') REFERENCES traditions(tradition_id),
                greek_formula TEXT NOT NULL UNIQUE,
                transliteration TEXT NOT NULL,
                letter_count INTEGER NOT NULL CHECK (letter_count >= 2),
                isopsephy_value INTEGER NOT NULL CHECK (isopsephy_value >= 1),
                digital_root INTEGER NOT NULL CHECK (digital_root BETWEEN 1 AND 9),
                is_palindrome INTEGER NOT NULL CHECK (is_palindrome IN (0, 1)),
                vowel_counts_json TEXT NOT NULL,
                associated_planet_or_deity TEXT NOT NULL,
                function_note_en TEXT NOT NULL,
                function_note_zh TEXT NOT NULL,
                attestation_spell_id TEXT NOT NULL REFERENCES pgm_papyri_texts(spell_id),
                locator TEXT NOT NULL,
                witness_id TEXT NOT NULL REFERENCES witnesses(witness_id)
            );

            CREATE TABLE pgm_schemata_templates (
                schema_id TEXT PRIMARY KEY,
                tradition_id TEXT NOT NULL CHECK (tradition_id = 'pgm_ancient_papyri') REFERENCES traditions(tradition_id),
                schema_kind TEXT NOT NULL,
                title_en TEXT NOT NULL,
                title_zh TEXT NOT NULL,
                voces_id TEXT NOT NULL REFERENCES pgm_voces_magicae(voces_id),
                attestation_spell_id TEXT NOT NULL REFERENCES pgm_papyri_texts(spell_id),
                base_formula TEXT NOT NULL,
                rows_json TEXT NOT NULL,
                row_count INTEGER NOT NULL CHECK (row_count >= 1),
                total_chars INTEGER NOT NULL CHECK (total_chars >= 2),
                locator TEXT NOT NULL,
                witness_id TEXT NOT NULL REFERENCES witnesses(witness_id)
            );

            CREATE TABLE pgm_charakteres_catalog (
                charakter_id TEXT PRIMARY KEY,
                tradition_id TEXT NOT NULL CHECK (tradition_id = 'pgm_ancient_papyri') REFERENCES traditions(tradition_id),
                name_en TEXT NOT NULL,
                name_zh TEXT NOT NULL,
                attestation_spell_id TEXT NOT NULL REFERENCES pgm_papyri_texts(spell_id),
                shelfmark TEXT NOT NULL,
                pgm_locator TEXT NOT NULL,
                stem_stroke_count INTEGER NOT NULL CHECK (stem_stroke_count >= 1),
                ringlet_count INTEGER NOT NULL CHECK (ringlet_count >= 1),
                geometry_sha256 TEXT NOT NULL UNIQUE,
                ritual_usage_en TEXT NOT NULL,
                ritual_usage_zh TEXT NOT NULL,
                witness_id TEXT NOT NULL REFERENCES witnesses(witness_id)
            );

            CREATE TABLE pgm_homeromanteion_216 (
                throw_index INTEGER PRIMARY KEY CHECK (throw_index BETWEEN 1 AND 216),
                tradition_id TEXT NOT NULL CHECK (tradition_id = 'pgm_ancient_papyri') REFERENCES traditions(tradition_id),
                die_1 INTEGER NOT NULL CHECK (die_1 BETWEEN 1 AND 6),
                die_2 INTEGER NOT NULL CHECK (die_2 BETWEEN 1 AND 6),
                die_3 INTEGER NOT NULL CHECK (die_3 BETWEEN 1 AND 6),
                greek_dice_label TEXT NOT NULL UNIQUE,
                attestation_status TEXT NOT NULL CHECK (attestation_status IN ('extant_complete', 'extant_fragmentary_restored', 'papyrus_lacuna')),
                papyrus_witness_note TEXT NOT NULL,
                epic_source TEXT NOT NULL CHECK (epic_source IN ('Iliad', 'Odyssey', 'unknown_lacuna')),
                epic_book INTEGER,
                epic_line INTEGER,
                epic_locus TEXT,
                greek_hexameter TEXT NOT NULL,
                english_butler_pd TEXT NOT NULL,
                oracular_gist_en TEXT NOT NULL,
                oracular_gist_zh TEXT NOT NULL,
                witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
                locator TEXT NOT NULL,
                UNIQUE (die_1, die_2, die_3)
            );

            CREATE TABLE pgm_coptic_magical_texts (
                coptic_text_id TEXT PRIMARY KEY,
                tradition_id TEXT NOT NULL CHECK (tradition_id = 'pgm_ancient_papyri') REFERENCES traditions(tradition_id),
                kyprianos_id TEXT NOT NULL,
                tm_id TEXT NOT NULL,
                shelfmark TEXT NOT NULL,
                dialect TEXT NOT NULL,
                dating_ce TEXT NOT NULL,
                ritual_category TEXT NOT NULL,
                coptic_excerpt TEXT NOT NULL,
                summary_en TEXT NOT NULL,
                summary_zh TEXT NOT NULL,
                locator TEXT NOT NULL,
                witness_id TEXT NOT NULL CHECK (witness_id = 'coptic_scriptorium_kyprianos') REFERENCES witnesses(witness_id)
            );

            CREATE VIRTUAL TABLE pgm_coptic_fts USING fts5(
                coptic_text_id, kyprianos_id, shelfmark, dialect, coptic_excerpt, summary_en, summary_zh,
                content='pgm_coptic_magical_texts', content_rowid='rowid'
            );
            """
        )

        conn.executemany(
            "INSERT INTO pgm_papyri_texts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    s["spell_id"], s["tradition_id"], s["pgm_id"], s["tm_id"], s["shelfmark"],
                    s["dating_ce"], s["provenance_place"], s["ritual_category"], s["greek_excerpt"],
                    s["summary_en"], s["summary_zh"], s["locator"], s["witness_id"],
                )
                for s in spells
            ],
        )
        conn.execute("INSERT INTO pgm_papyri_fts(pgm_papyri_fts) VALUES('rebuild');")

        conn.executemany(
            "INSERT INTO pgm_voces_magicae VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    v["voces_id"], v["tradition_id"], v["greek_formula"], v["transliteration"],
                    v["letter_count"], v["isopsephy_value"], v["digital_root"], int(bool(v["is_palindrome"])),
                    json.dumps(v["vowel_counts"], ensure_ascii=False), v["associated_planet_or_deity"],
                    v["function_note_en"], v["function_note_zh"], v["attestation_spell_id"],
                    v["locator"], v["witness_id"],
                )
                for v in voces
            ],
        )

        conn.executemany(
            "INSERT INTO pgm_schemata_templates VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    sc["schema_id"], sc["tradition_id"], sc["schema_kind"], sc["title_en"], sc["title_zh"],
                    sc["voces_id"], sc["attestation_spell_id"], sc["base_formula"],
                    json.dumps(sc["rows"], ensure_ascii=False), sc["row_count"], sc["total_chars"],
                    sc["locator"], sc["witness_id"],
                )
                for sc in schemata
            ],
        )

        conn.executemany(
            "INSERT INTO pgm_charakteres_catalog VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    c["charakter_id"], c["tradition_id"], c["name_en"], c["name_zh"],
                    c["attestation_spell_id"], c["shelfmark"], c["pgm_locator"],
                    c["stem_stroke_count"], c["ringlet_count"], c["geometry_sha256"],
                    c["ritual_usage_en"], c["ritual_usage_zh"], c["witness_id"],
                )
                for c in charakteres
            ],
        )

        conn.executemany(
            "INSERT INTO pgm_homeromanteion_216 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    h["throw_index"], h["tradition_id"], h["die_1"], h["die_2"], h["die_3"],
                    h["greek_dice_label"], h["attestation_status"], h["papyrus_witness_note"],
                    h["epic_source"], h["epic_book"], h["epic_line"], h["epic_locus"],
                    h["greek_hexameter"], h["english_butler_pd"], h["oracular_gist_en"],
                    h["oracular_gist_zh"], h["witness_id"], h["locator"],
                )
                for h in homero
            ],
        )

        conn.executemany(
            "INSERT INTO pgm_coptic_magical_texts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    cp["coptic_text_id"], cp["tradition_id"], cp["kyprianos_id"], cp["tm_id"],
                    cp["shelfmark"], cp["dialect"], cp["dating_ce"], cp["ritual_category"],
                    cp["coptic_excerpt"], cp["summary_en"], cp["summary_zh"], cp["locator"],
                    cp["witness_id"],
                )
                for cp in coptic
            ],
        )
        conn.execute("INSERT INTO pgm_coptic_fts(pgm_coptic_fts) VALUES('rebuild');")

        fk_bad = conn.execute("PRAGMA foreign_key_check;").fetchall()
        if fk_bad:
            raise ValueError(f"Foreign key violations after PGM Wave 6B load: {fk_bad[:5]}")

        for k, val in (
            ("pgm_corpus_status", "verified_canon"),
            ("pgm_papyri_count", str(len(spells))),
            ("pgm_suppl_mag_count", str(suppl_mag_cnt)),
            ("pgm_voces_count", str(len(voces))),
            ("pgm_schemata_count", str(len(schemata))),
            ("pgm_charakteres_count", str(len(charakteres))),
            ("pgm_homeromanteion_count", str(len(homero))),
            ("pgm_homeromanteion_extant_count", str(homero_extant_cnt)),
            ("pgm_coptic_count", str(len(coptic))),
            ("pgm_coptic_license_isolated", "1"),
        ):
            conn.execute("INSERT OR REPLACE INTO build_metadata (meta_key, meta_value) VALUES (?, ?)", (k, val))

        conn.commit()
    finally:
        conn.close()

    print(
        f"[PASS] 希腊/科普特魔法纸莎草 Wave 6B 审计与入库完成: spells={len(spells)} (Suppl.Mag.={suppl_mag_cnt}), "
        f"homeromanteion={len(homero)} (extant={homero_extant_cnt}), coptic={len(coptic)}, "
        f"voces={len(voces)}, schemata={len(schemata)}, charakteres={len(charakteres)} (0 Betz/NC, 单表 ODbL 隔离, 0 FK 违例)"
    )
    return {
        "spells": len(spells),
        "suppl_mag": suppl_mag_cnt,
        "homeromanteion": len(homero),
        "homeromanteion_extant": homero_extant_cnt,
        "coptic": len(coptic),
        "voces": len(voces),
        "schemata": len(schemata),
        "charakteres": len(charakteres),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit and load Wave 6B PGM, Homeromanteion, and Coptic tables into canon.sqlite.")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--smoke-mode", action="store_true")
    args = parser.parse_args()
    audit_and_load_pgm(args.sqlite, smoke_mode=args.smoke_mode)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[PGM AUDIT FAILED] {exc}", file=sys.stderr)
        sys.exit(1)
