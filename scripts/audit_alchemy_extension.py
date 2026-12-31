#!/usr/bin/env python3
"""
CI 审计门禁与 SQLite 编译：文艺复兴炼金术体系（renaissance_alchemy，v6.0.0 / 3.0.0）。

写入 6 张核心表 + 1 张 FTS5 虚表（全部开启 PRAGMA foreign_keys = ON）：
  1. alchemy_lexicon_entries (+ alchemy_lexicon_fts) — Ruland 1612 & Sommerhoff 1701 (CC-BY-4.0)
  2. alchemy_symbols_123 — 123 枚古典炼金符号（0 现代矮行星，与 ALCHEMICAL_123_DUCTUS 双向对齐）
  3. alchemy_operations_12 — Ripley 1471/1591 十二道炼金工序（反模板查重）
  4. alchemy_emlap_catalog — 100 部 EMLAP 近代早期拉丁炼金印本目录（单表 CC-BY-SA-4.0 硬隔离）
  5. alchemy_decknamen_concordance — >= 80 条炼金隐语（Decknamen）- 化学物质消歧图谱（0 CC-BY-SA-4.0）
  6. alchemy_atalanta_emblems_50 — 1618 原版迈尔《逃逸的阿塔兰忒》50 徽章、六行拉丁铭诗与三声部赋格库（PDM）
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sqlite3
import sys
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp_server.engines.alchemical_ductus_123 import ALCHEMICAL_123_DUCTUS

ALCH_DIR = ROOT / "traditions" / "renaissance_alchemy"
SCHEMA_DIR = ROOT / "schema"
DEFAULT_SQLITE = ROOT / "dist" / "canon.sqlite"

BANNED_PSYCH_WORDS = ("jung", "jungian", "individuation", "archetype of the self", "shadow work", "荣格", "自性化")
ATALANTA_COPYRIGHT_BLACKLIST = (
    "furnace and fugue",
    "tara nummedal",
    "donna bilak",
    "h. m. e. de jong",
    "helena de jong",
    "joscelyn godwin",
    "cc-by-nc",
    "by-nc-nd",
)
SALT_RE = re.compile(r"§\d+|#\d+·TM|\)#\d+|#\d+|\b[a-zA-Z’']{2,}/[a-zA-Z’']{2,}\b")


def _validate_schema(data, schema_name: str, label: str) -> None:
    sc = json.loads((SCHEMA_DIR / schema_name).read_text(encoding="utf-8"))
    errors = sorted(
        Draft202012Validator(sc, format_checker=FormatChecker()).iter_errors(data),
        key=lambda e: list(e.path),
    )
    if errors:
        raise ValueError(f"[Schema 校验失败] {label}: " + "; ".join(e.message for e in errors[:5]))


def verify_semantic_skeleton(pairs: list[tuple[str, str]], label: str) -> None:
    for idx, (es, zs) in enumerate(pairs):
        if SALT_RE.search(es) or SALT_RE.search(zs):
            raise ValueError(f"[{label}] 反注水门禁拦截 row={idx}: {es!r} | {zs!r}")
    t7: collections.Counter[str] = collections.Counter()
    for _es, zs in pairs:
        hz = "".join(ch for ch in zs if "\u4e00" <= ch <= "\u9fff")
        if len(hz) >= 7:
            t7[hz[-7:]] += 1
    bad_t7 = [(k, v) for k, v in t7.items() if v > 3]
    if bad_t7:
        raise ValueError(f"[{label}] 中文句尾 7 字重复超限 (>3): {bad_t7[:5]}")
    for col_sp in (False, True):
        ec: collections.Counter[str] = collections.Counter()
        zc: collections.Counter[str] = collections.Counter()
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
            raise ValueError(
                f"[{label}] 脱敏语义骨架重复超限 (>2, collapse={col_sp}): EN={bad_e[:3]}, ZH={bad_z[:3]}"
            )


def _check_operations_anti_template(ops: list[dict]) -> None:
    en_windows: collections.Counter[str] = collections.Counter()
    zh_windows: collections.Counter[str] = collections.Counter()
    for op in ops:
        en = op["description_en"]
        zh = op["description_zh"]
        low = (en + " " + zh).lower()
        for bw in BANNED_PSYCH_WORDS:
            if bw in low:
                raise ValueError(f"Modern psychologization token {bw!r} forbidden in {op['operation_id']}")
        seen_en = {en[i : i + 40] for i in range(max(0, len(en) - 39))}
        for w in seen_en:
            en_windows[w] += 1
        seen_zh = {zh[i : i + 16] for i in range(max(0, len(zh) - 15))}
        for w in seen_zh:
            zh_windows[w] += 1
    if en_windows and en_windows.most_common(1)[0][1] > 1:
        sub, cnt = en_windows.most_common(1)[0]
        raise ValueError(f"Repeated 40-char EN substring ({cnt}x) in operations_12.json: {sub!r}")
    if zh_windows and zh_windows.most_common(1)[0][1] > 1:
        sub, cnt = zh_windows.most_common(1)[0]
        raise ValueError(f"Repeated 16-char ZH substring ({cnt}x) in operations_12.json: {sub!r}")


def _validate_decknamen_and_atalanta(decknamen: list[dict], atalanta: list[dict], valid_sym_ids: set[str]) -> None:
    _validate_schema(decknamen, "alchemy_decknamen_concordance.schema.json", "decknamen_concordance.json")
    _validate_schema(atalanta, "alchemy_atalanta_emblem_50.schema.json", "atalanta_emblems_50.json")

    if len(decknamen) < 80:
        raise ValueError(f"Expected >= 80 Decknamen concordance rows, got {len(decknamen)}")
    seen_deck_ids: set[str] = set()
    for d in decknamen:
        if d["deckname_id"] in seen_deck_ids:
            raise ValueError(f"Duplicate deckname_id: {d['deckname_id']}")
        seen_deck_ids.add(d["deckname_id"])
        if d["witness_id"] == "emlap_zcu_100_prints":
            raise ValueError(f"CC-BY-SA-4.0 witness forbidden in decknamen_concordance: {d['deckname_id']}")
        if d["symbol_id"] is not None and d["symbol_id"] not in valid_sym_ids:
            raise ValueError(f"Unknown symbol_id {d['symbol_id']} in {d['deckname_id']}")
    verify_semantic_skeleton(
        [(r["disambiguation_note_en"], r["disambiguation_note_zh"]) for r in decknamen],
        "alchemy_decknamen_disambiguation",
    )

    if len(atalanta) != 50:
        raise ValueError(f"Expected exact 50 Atalanta Fugiens emblems, got {len(atalanta)}")
    nums = [r["emblem_number"] for r in sorted(atalanta, key=lambda x: x["emblem_number"])]
    if nums != list(range(1, 51)):
        raise ValueError(f"Atalanta emblem_number must be contiguous 1..50, got {nums}")
    for r in atalanta:
        if r["entity_id"] != f"alchemy:atalanta_emblem:{r['emblem_number']:02d}":
            raise ValueError(f"Mismatched entity_id on Atalanta emblem {r['emblem_number']}: {r['entity_id']}")
        ep_lines = [ln.strip() for ln in r["latin_epigram_6lines"].splitlines() if ln.strip()]
        if len(ep_lines) != 6:
            raise ValueError(f"Emblem {r['emblem_number']} latin_epigram_6lines must have 6 lines, got {len(ep_lines)}")
        for sym_id in r["associated_symbols"]:
            if sym_id not in valid_sym_ids:
                raise ValueError(f"Unknown associated symbol {sym_id} in {r['entity_id']}")
        fspec = r["fugue_spec"]
        if fspec["voices"] != 3:
            raise ValueError(f"Emblem {r['emblem_number']} fugue_spec must have 3 voices")
    verify_semantic_skeleton(
        [(r["iconography_en"], r["iconography_zh"]) for r in atalanta],
        "atalanta_50_iconography",
    )
    verify_semantic_skeleton(
        [(r["discourse_gist_en"], r["discourse_gist_zh"]) for r in atalanta],
        "atalanta_50_discourse",
    )

    blob_low = json.dumps([decknamen, atalanta], ensure_ascii=False).lower()
    for bad_tok in ATALANTA_COPYRIGHT_BLACKLIST:
        if bad_tok in blob_low:
            raise ValueError(f"[版权红线拦截] Phase 4 炼金数据命中违禁词: {bad_tok!r}")
    en_zh_low = " ".join(
        [r["deckname_en"] + " " + r["deckname_zh"] + " " + r["disambiguation_note_en"] + " " + r["disambiguation_note_zh"] for r in decknamen]
        + [r["english_motto"] + " " + r["chinese_motto"] + " " + r["iconography_en"] + " " + r["iconography_zh"] + " " + r["discourse_gist_en"] + " " + r["discourse_gist_zh"] for r in atalanta]
    ).lower()
    for bad_psych in BANNED_PSYCH_WORDS:
        if bad_psych in en_zh_low:
            raise ValueError(f"[反现代心理化红线拦截] Phase 4 中英阐释命中违禁词: {bad_psych!r}")


def audit_and_load_alchemy(sqlite_path: Path, smoke_mode: bool = False) -> dict:
    lex_path = ALCH_DIR / "alchemy_lexicon_entries.jsonl"
    sym_path = ALCH_DIR / "symbols_123.json"
    op_path = ALCH_DIR / "operations_12.json"
    emlap_path = ALCH_DIR / "emlap_catalog_100.json"
    deck_path = ALCH_DIR / "decknamen_concordance.json"
    ata_path = ALCH_DIR / "atalanta_emblems_50.json"

    if not lex_path.is_file():
        raise FileNotFoundError(f"Missing {lex_path}; run scripts/ingest_alchemy_dictionaries.py first.")

    symbols = json.loads(sym_path.read_text(encoding="utf-8"))
    operations = json.loads(op_path.read_text(encoding="utf-8"))
    emlap = json.loads(emlap_path.read_text(encoding="utf-8"))
    decknamen = json.loads(deck_path.read_text(encoding="utf-8"))
    atalanta = json.loads(ata_path.read_text(encoding="utf-8"))

    _validate_schema(symbols, "alchemy_symbols_123.schema.json", "symbols_123.json")
    _validate_schema(operations, "alchemy_operations_12.schema.json", "operations_12.json")
    _validate_schema(emlap, "alchemy_emlap_catalog.schema.json", "emlap_catalog_100.json")
    _check_operations_anti_template(operations)

    # Strict 123/123 parity with ALCHEMICAL_123_DUCTUS & 0 >= U+1F774
    sym_cps = {s["codepoint"] for s in symbols}
    if sym_cps != set(ALCHEMICAL_123_DUCTUS.keys()):
        raise ValueError("symbols_123.json codepoints do not match ALCHEMICAL_123_DUCTUS")
    for s in symbols:
        if int(s["codepoint"][2:], 16) >= 0x1F774:
            raise ValueError(f"Forbidden modern codepoint >= U+1F774: {s['codepoint']}")
    planets = sorted(s["agrippa_planet"] for s in symbols if s["agrippa_planet"] is not None)
    if planets != ["jupiter", "mars", "mercury", "moon", "saturn", "sun", "venus"]:
        raise ValueError(f"Expected 7 unique planetary metals, got {planets}")

    valid_sym_ids = {s["symbol_id"] for s in symbols}
    _validate_decknamen_and_atalanta(decknamen, atalanta, valid_sym_ids)

    lex_schema = json.loads((SCHEMA_DIR / "alchemy_lexicon_entry.schema.json").read_text(encoding="utf-8"))
    lex_validator = Draft202012Validator(lex_schema)
    lex_rows: list[dict] = []
    ruland_cnt = 0
    sommerhoff_cnt = 0
    with lex_path.open("r", encoding="utf-8") as f:
        for ln, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            if ln <= 50 or ln % 500 == 0:
                lex_validator.validate(obj)
            if obj["witness_id"] == "ruland_1612_lexicon_alchemiae":
                ruland_cnt += 1
            elif obj["witness_id"] == "sommerhoff_1701_lexicon_chymicum":
                sommerhoff_cnt += 1
            else:
                raise ValueError(f"Forbidden witness_id in alchemy_lexicon_entries: {obj['witness_id']}")
            lex_rows.append(obj)

    if smoke_mode:
        if len(lex_rows) < 40:
            raise ValueError(f"Smoke lexicon too small: {len(lex_rows)} < 40")
    else:
        if ruland_cnt < 2000 or sommerhoff_cnt < 8000 or len(lex_rows) < 10000:
            raise ValueError(
                f"Full lexicon threshold unmet: ruland={ruland_cnt} (>=2000), sommerhoff={sommerhoff_cnt} (>=8000), total={len(lex_rows)} (>=10000)"
            )

    conn = sqlite3.connect(sqlite_path)
    try:
        # Temporarily pause FK enforcement ONLY across atomic DROP+CREATE+INSERT of parent alchemy_symbols_123
        # (so standalone re-runs when agrippa_natural_correspondences already references alchemy_symbols_123 stay idempotent),
        # then immediately re-enable PRAGMA foreign_keys = ON and assert zero PRAGMA foreign_key_check violations!
        conn.execute("PRAGMA foreign_keys = OFF;")

        witnesses_all = json.loads((ROOT / "sources" / "witnesses.json").read_text(encoding="utf-8"))
        for w in witnesses_all:
            if w["witness_id"] in (
                "ruland_1612_lexicon_alchemiae",
                "sommerhoff_1701_lexicon_chymicum",
                "ripley_1591_compound_alchymy",
                "emlap_zcu_100_prints",
                "maier_1618_atalanta_fugiens",
                "gessmann_1906_geheimsymbole",
            ):
                conn.execute(
                    """
                    INSERT OR REPLACE INTO witnesses (
                        witness_id, work_title, author, date_witness, archive, identifier, license, attribution_notice, url
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        w["witness_id"],
                        w["work_title"],
                        w["author"],
                        w["date_witness"],
                        w["archive"],
                        w["identifier"],
                        w["license"],
                        w.get("attribution_notice", ""),
                        w["url"],
                    ),
                )

        conn.execute(
            """
            INSERT OR REPLACE INTO traditions (tradition_id, display_name, historical_era, primary_language)
            VALUES (?, ?, ?, ?)
            """,
            (
                "renaissance_alchemy",
                "Renaissance Alchemy: Ruland 1612 & Sommerhoff 1701 Lexica, 123 Symbols, 12 Operations, Decknamen, Atalanta Fugiens 50 Emblems & EMLAP Catalog",
                "15th-18th c.",
                "la/de/en",
            ),
        )

        conn.executescript(
            """
            DROP TABLE IF EXISTS alchemy_atalanta_emblems_50;
            DROP TABLE IF EXISTS alchemy_decknamen_concordance;
            DROP TABLE IF EXISTS alchemy_lexicon_fts;
            DROP TABLE IF EXISTS alchemy_operations_12;
            DROP TABLE IF EXISTS alchemy_symbols_123;
            DROP TABLE IF EXISTS alchemy_lexicon_entries;
            DROP TABLE IF EXISTS alchemy_emlap_catalog;

            CREATE TABLE alchemy_lexicon_entries (
                entry_id TEXT PRIMARY KEY,
                tradition_id TEXT NOT NULL CHECK (tradition_id = 'renaissance_alchemy'),
                headword TEXT NOT NULL,
                headword_lower TEXT NOT NULL,
                pos_or_type TEXT NOT NULL DEFAULT 'lemma',
                language TEXT NOT NULL,
                definition TEXT NOT NULL,
                locator TEXT NOT NULL,
                witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
                FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
            );
            CREATE INDEX idx_alchemy_lex_hw_lower ON alchemy_lexicon_entries(headword_lower);
            CREATE INDEX idx_alchemy_lex_witness ON alchemy_lexicon_entries(witness_id);

            CREATE VIRTUAL TABLE alchemy_lexicon_fts USING fts5(
                entry_id UNINDEXED,
                headword,
                definition,
                witness_id UNINDEXED,
                tokenize = 'unicode61'
            );

            CREATE TABLE alchemy_symbols_123 (
                symbol_id TEXT PRIMARY KEY,
                tradition_id TEXT NOT NULL CHECK (tradition_id = 'renaissance_alchemy'),
                codepoint TEXT NOT NULL UNIQUE,
                char TEXT NOT NULL UNIQUE,
                unicode_name TEXT NOT NULL,
                latin_name TEXT NOT NULL,
                english_name TEXT NOT NULL,
                chinese_name TEXT NOT NULL,
                category TEXT NOT NULL,
                agrippa_planet TEXT,
                sommerhoff_ref TEXT NOT NULL,
                l2_23_069r3_note TEXT NOT NULL DEFAULT '',
                witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
                FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
            );
            CREATE INDEX idx_alchemy_sym_cat ON alchemy_symbols_123(category);
            CREATE INDEX idx_alchemy_sym_planet ON alchemy_symbols_123(agrippa_planet);

            CREATE TABLE alchemy_operations_12 (
                operation_id TEXT PRIMARY KEY,
                tradition_id TEXT NOT NULL CHECK (tradition_id = 'renaissance_alchemy'),
                gate_order INTEGER NOT NULL UNIQUE CHECK (gate_order BETWEEN 1 AND 12),
                latin_name TEXT NOT NULL,
                english_name TEXT NOT NULL,
                chinese_name TEXT NOT NULL,
                ripley_zodiac_sign TEXT NOT NULL,
                primary_symbol_id TEXT NOT NULL REFERENCES alchemy_symbols_123(symbol_id),
                ruland_definition_excerpt TEXT NOT NULL,
                description_en TEXT NOT NULL,
                description_zh TEXT NOT NULL,
                witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
                FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
            );

            CREATE TABLE alchemy_emlap_catalog (
                emlap_id TEXT PRIMARY KEY,
                tradition_id TEXT NOT NULL CHECK (tradition_id = 'renaissance_alchemy'),
                title_short TEXT NOT NULL,
                title_full TEXT NOT NULL,
                author TEXT NOT NULL,
                publication_year INTEGER NOT NULL CHECK (publication_year BETWEEN 1450 AND 1800),
                publication_place TEXT NOT NULL DEFAULT '',
                genre TEXT NOT NULL DEFAULT '',
                source_url TEXT NOT NULL DEFAULT '',
                witness_id TEXT NOT NULL CHECK (witness_id = 'emlap_zcu_100_prints') REFERENCES witnesses(witness_id),
                FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
            );
            CREATE INDEX idx_alchemy_emlap_year ON alchemy_emlap_catalog(publication_year);

            CREATE TABLE alchemy_decknamen_concordance (
                deckname_id TEXT PRIMARY KEY,
                tradition_id TEXT NOT NULL CHECK (tradition_id = 'renaissance_alchemy') REFERENCES traditions(tradition_id),
                deckname_latin TEXT NOT NULL,
                deckname_en TEXT NOT NULL,
                deckname_zh TEXT NOT NULL,
                allegorical_domain TEXT NOT NULL CHECK (allegorical_domain IN (
                    'zoological', 'mythological_royal', 'planetary_metallurgical', 'botanical_aqueous', 'philosophical_stage'
                )),
                chemical_referent_en TEXT NOT NULL,
                chemical_referent_zh TEXT NOT NULL,
                modern_formula_or_substance TEXT NOT NULL,
                symbol_id TEXT REFERENCES alchemy_symbols_123(symbol_id),
                primary_excerpt_latin_or_de TEXT NOT NULL,
                disambiguation_note_en TEXT NOT NULL,
                disambiguation_note_zh TEXT NOT NULL,
                witness_id TEXT NOT NULL CHECK (witness_id != 'emlap_zcu_100_prints') REFERENCES witnesses(witness_id),
                locator TEXT NOT NULL
            );
            CREATE INDEX idx_alchemy_decknamen_domain ON alchemy_decknamen_concordance(allegorical_domain);

            CREATE TABLE alchemy_atalanta_emblems_50 (
                emblem_number INTEGER PRIMARY KEY CHECK (emblem_number BETWEEN 1 AND 50),
                entity_id TEXT NOT NULL UNIQUE,
                tradition_id TEXT NOT NULL CHECK (tradition_id = 'renaissance_alchemy') REFERENCES traditions(tradition_id),
                latin_motto TEXT NOT NULL,
                german_1618_motto TEXT NOT NULL,
                english_motto TEXT NOT NULL,
                chinese_motto TEXT NOT NULL,
                latin_epigram_6lines TEXT NOT NULL,
                fugue_title_latin TEXT NOT NULL,
                fugue_spec_json TEXT NOT NULL,
                associated_symbols_json TEXT NOT NULL,
                alchemical_stage TEXT NOT NULL,
                iconography_en TEXT NOT NULL,
                iconography_zh TEXT NOT NULL,
                discourse_gist_en TEXT NOT NULL,
                discourse_gist_zh TEXT NOT NULL,
                page_1618 INTEGER NOT NULL,
                witness_id TEXT NOT NULL CHECK (witness_id = 'maier_1618_atalanta_fugiens') REFERENCES witnesses(witness_id),
                locator TEXT NOT NULL
            );
            """
        )

        conn.executemany(
            "INSERT INTO alchemy_lexicon_entries VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    r["entry_id"],
                    "renaissance_alchemy",
                    r["headword"],
                    r["headword_lower"],
                    r.get("pos_or_type", "lemma"),
                    r["language"],
                    r["definition"],
                    r["locator"],
                    r["witness_id"],
                )
                for r in lex_rows
            ],
        )
        conn.executemany(
            "INSERT INTO alchemy_lexicon_fts (entry_id, headword, definition, witness_id) VALUES (?, ?, ?, ?)",
            [(r["entry_id"], r["headword"], r["definition"], r["witness_id"]) for r in lex_rows],
        )
        conn.executemany(
            "INSERT INTO alchemy_symbols_123 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    s["symbol_id"],
                    "renaissance_alchemy",
                    s["codepoint"],
                    s["char"],
                    s["unicode_name"],
                    s["latin_name"],
                    s["english_name"],
                    s["chinese_name"],
                    s["category"],
                    s["agrippa_planet"],
                    s["sommerhoff_ref"],
                    s["l2_23_069r3_note"],
                    s["witness_id"],
                )
                for s in symbols
            ],
        )
        conn.executemany(
            "INSERT INTO alchemy_operations_12 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    o["operation_id"],
                    "renaissance_alchemy",
                    o["gate_order"],
                    o["latin_name"],
                    o["english_name"],
                    o["chinese_name"],
                    o["ripley_zodiac_sign"],
                    o["primary_symbol_id"],
                    o["ruland_definition_excerpt"],
                    o["description_en"],
                    o["description_zh"],
                    o["witness_id"],
                )
                for o in operations
            ],
        )
        conn.executemany(
            "INSERT INTO alchemy_emlap_catalog VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    e["emlap_id"],
                    "renaissance_alchemy",
                    e["title_short"],
                    e["title_full"],
                    e["author"],
                    e["publication_year"],
                    e.get("publication_place", ""),
                    e.get("genre", ""),
                    e.get("source_url", ""),
                    e["witness_id"],
                )
                for e in emlap
            ],
        )
        conn.executemany(
            "INSERT INTO alchemy_decknamen_concordance VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    d["deckname_id"],
                    "renaissance_alchemy",
                    d["deckname_latin"],
                    d["deckname_en"],
                    d["deckname_zh"],
                    d["allegorical_domain"],
                    d["chemical_referent_en"],
                    d["chemical_referent_zh"],
                    d["modern_formula_or_substance"],
                    d["symbol_id"],
                    d["primary_excerpt_latin_or_de"],
                    d["disambiguation_note_en"],
                    d["disambiguation_note_zh"],
                    d["witness_id"],
                    d["locator"],
                )
                for d in decknamen
            ],
        )
        conn.executemany(
            "INSERT INTO alchemy_atalanta_emblems_50 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    a["emblem_number"],
                    a["entity_id"],
                    "renaissance_alchemy",
                    a["latin_motto"],
                    a["german_1618_motto"],
                    a["english_motto"],
                    a["chinese_motto"],
                    a["latin_epigram_6lines"],
                    a["fugue_title_latin"],
                    json.dumps(a["fugue_spec"], ensure_ascii=False, sort_keys=True),
                    json.dumps(a["associated_symbols"], ensure_ascii=False),
                    a["alchemical_stage"],
                    a["iconography_en"],
                    a["iconography_zh"],
                    a["discourse_gist_en"],
                    a["discourse_gist_zh"],
                    a["page_1618"],
                    a["witness_id"],
                    a["locator"],
                )
                for a in sorted(atalanta, key=lambda x: x["emblem_number"])
            ],
        )

        conn.execute("PRAGMA foreign_keys = ON;")

        # CC-BY-SA-4.0 / ODbL-1.0 strict single-table isolation check across ALL 5 non-EMLAP alchemy tables
        for tbl in (
            "alchemy_lexicon_entries",
            "alchemy_symbols_123",
            "alchemy_operations_12",
            "alchemy_decknamen_concordance",
            "alchemy_atalanta_emblems_50",
        ):
            bad = conn.execute(
                f"""
                SELECT COUNT(*) FROM {tbl} t
                JOIN witnesses w ON t.witness_id = w.witness_id
                WHERE w.license IN ('CC-BY-SA-4.0', 'ODbL-1.0')
                """
            ).fetchone()[0]
            if bad != 0:
                raise ValueError(f"License isolation breach: {bad} CC-BY-SA/ODbL rows in {tbl}")

        fk_violations = conn.execute("PRAGMA foreign_key_check").fetchall()
        if fk_violations:
            raise ValueError(f"Foreign key violations after alchemy load: {fk_violations[:5]}")

        lex_status = "smoke_fixture" if smoke_mode else "verified_canon"
        for k, v in (
            ("alchemy_lexicon_status", lex_status),
            ("alchemy_ruland_count", str(ruland_cnt)),
            ("alchemy_sommerhoff_count", str(sommerhoff_cnt)),
            ("alchemy_symbols_count", str(len(symbols))),
            ("alchemy_operations_count", str(len(operations))),
            ("alchemy_emlap_count", str(len(emlap))),
            ("alchemy_decknamen_count", str(len(decknamen))),
            ("alchemy_atalanta_emblems_count", str(len(atalanta))),
        ):
            conn.execute("INSERT OR REPLACE INTO build_metadata (meta_key, meta_value) VALUES (?, ?)", (k, v))

        conn.commit()
    finally:
        conn.close()

    res = {
        "lexicon_total": len(lex_rows),
        "ruland_count": ruland_cnt,
        "sommerhoff_count": sommerhoff_cnt,
        "symbols_count": len(symbols),
        "operations_count": len(operations),
        "emlap_count": len(emlap),
        "decknamen_count": len(decknamen),
        "atalanta_emblems_count": len(atalanta),
        "lexicon_status": lex_status,
    }
    print(
        f"[PASS] 文艺复兴炼金术扩展审计与入库完成: lexicon={len(lex_rows)} "
        f"(Ruland={ruland_cnt}, Sommerhoff={sommerhoff_cnt}, {lex_status}), "
        f"symbols={len(symbols)}, ops={len(operations)}, decknamen={len(decknamen)}, "
        f"atalanta_emblems={len(atalanta)}, emlap={len(emlap)}"
    )
    return res


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit and load Renaissance Alchemy tables into canon.sqlite.")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--smoke-mode", action="store_true")
    args = parser.parse_args()
    audit_and_load_alchemy(args.sqlite, smoke_mode=args.smoke_mode)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ALCHEMY AUDIT FAILED] {exc}", file=sys.stderr)
        sys.exit(1)
