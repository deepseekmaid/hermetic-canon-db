#!/usr/bin/env python3
"""审计阿格里帕扩展 4 表并写入 dist/canon.sqlite（v6.0.0 / 3.0.0）：
1. agrippa_divine_scales（13 条，Scala 1-12）
2. agrippa_mystic_alphabet_concordance（22 字母双见证对照）
3. agrippa_natural_correspondences（>= 56 条，1533 科隆拉丁原文 + 1651 英文对读 + 炼金符号外键 + 七曜熏香）
4. agrippa_planetary_seals_and_characters（21 条，卷二第 22 章 1533 原版木刻七曜本印/善智灵印/灵体符印，21/21 0.05 粗网格几何唯一）
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
WITNESSES_PATH = ROOT / "sources" / "witnesses.json"
SCALES_SCHEMA = ROOT / "schema" / "agrippa_divine_scales.schema.json"
SCALES_PATH = ROOT / "traditions" / "agrippa_1533" / "divine_scales.json"
ALPHA_SCHEMA = ROOT / "schema" / "agrippa_alphabet_concordance.schema.json"
ALPHA_PATH = ROOT / "traditions" / "agrippa_1533" / "mystic_alphabet_concordance.json"
NAT_SCHEMA = ROOT / "schema" / "agrippa_natural_correspondence.schema.json"
NAT_PATH = ROOT / "traditions" / "agrippa_1533" / "natural_correspondences.json"
SEALS_SCHEMA = ROOT / "schema" / "agrippa_planetary_seal_character.schema.json"
SEALS_PATH = ROOT / "traditions" / "agrippa_1533" / "planetary_seals_characters_21.json"
SQLITE_PATH = ROOT / "dist" / "canon.sqlite"

PLANETS_7 = {"saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon"}
SAFE_PATH_RE = re.compile(r"^[MLQCZ0-9\s.,+\-]+$")
PATH_NUM_RE = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)")
SALT_RE = re.compile(r"§\d+|#\d+·TM|\)#\d+|#\d+|\b[a-zA-Z’']{2,}/[a-zA-Z’']{2,}\b")


def _validate_json(data: object, schema_path: Path, label: str) -> None:
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    errs = sorted(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(data), key=lambda e: list(e.path))
    if errs:
        raise ValueError(f"[{label} Schema 失败]\n" + "\n".join(f"  - {list(e.path)}: {e.message}" for e in errs[:10]))


def _check_semantic_skeleton(pairs: list[tuple[str, str]], label: str) -> None:
    for es, zs in pairs:
        if SALT_RE.search(es) or SALT_RE.search(zs):
            raise ValueError(f"[{label} 反注水门禁拦截] 非法编号或斜杠词对: {es!r} | {zs!r}")
    t7: Counter[str] = Counter()
    for _es, zs in pairs:
        hz = "".join(ch for ch in zs if "\u4e00" <= ch <= "\u9fff")
        if len(hz) >= 7:
            t7[hz[-7:]] += 1
    if any(v > 3 for v in t7.values()):
        raise ValueError(f"[{label} 反模板门禁拦截] 中文句尾 7 汉字重复 > 3")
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
        if any(v > 2 for v in ec.values()) or any(v > 2 for v in zc.values()):
            raise ValueError(f"[{label} 语义骨架滑窗门禁拦截] EN-38 或 ZH-14 重复 > 2")


def _coarse_grid_sig(prims: list[dict]) -> str:
    pts: set[tuple[str, ...]] = set()
    for pr in prims:
        if pr["type"] == "circle":
            pts.add(("C", f"{round(pr['cx'] / 0.05) * 0.05:.2f}", f"{round(pr['cy'] / 0.05) * 0.05:.2f}", f"{round(pr['r'] / 0.05) * 0.05:.2f}"))
        else:
            d = pr.get("d", "")
            if not d or not SAFE_PATH_RE.match(d):
                raise ValueError(f"[非法仿射不安全路径指令] {d!r}")
            nums = [float(x) for x in PATH_NUM_RE.findall(d)]
            if not nums or any(abs(v) > 0.90 for v in nums):
                raise ValueError(f"[木刻坐标越界] {d!r}")
            pts.add(("P", *(f"{round(v / 0.05) * 0.05:.2f}" for v in nums)))
    return hashlib.sha256(json.dumps(sorted(pts)).encode("utf-8")).hexdigest()


def main() -> None:
    witnesses = json.loads(WITNESSES_PATH.read_text(encoding="utf-8"))
    witness_ids = {w["witness_id"] for w in witnesses}
    scales = json.loads(SCALES_PATH.read_text(encoding="utf-8"))
    alphas = json.loads(ALPHA_PATH.read_text(encoding="utf-8"))
    nat_corrs = json.loads(NAT_PATH.read_text(encoding="utf-8"))
    seals_21 = json.loads(SEALS_PATH.read_text(encoding="utf-8"))

    _validate_json(scales, SCALES_SCHEMA, "agrippa_divine_scales")
    _validate_json(alphas, ALPHA_SCHEMA, "agrippa_mystic_alphabet_concordance")
    _validate_json(nat_corrs, NAT_SCHEMA, "agrippa_natural_correspondences")
    _validate_json(seals_21, SEALS_SCHEMA, "agrippa_planetary_seals_and_characters")

    # 1. Divine scales check
    keys = {(s["scale_number"], s["scale_variant"]) for s in scales}
    expected_keys = {(i, "standard") for i in range(1, 12)} | {(12, "cabalistic"), (12, "orphic")}
    if keys != expected_keys:
        raise ValueError(f"神圣数梯覆盖不完整: missing={expected_keys - keys}, extra={keys - expected_keys}")
    for s in scales:
        if s["witness_id"] not in witness_ids:
            raise ValueError(f"[孤儿文献] {s['entity_id']} -> {s['witness_id']}")

    # 2. 22 Hebrew letters dual-witness check
    seen_letters = set()
    for a in alphas:
        if a["agrippa_witness_id"] not in witness_ids or a["mathers_witness_id"] not in witness_ids:
            raise ValueError(f"[孤儿文献] {a['hebrew_letter']}")
        if a["agrippa_witness_id"] == a["mathers_witness_id"]:
            raise ValueError(f"[见证混标] {a['hebrew_letter']} 两个 witness_id 必须分列不同见证源")
        seen_letters.add(a["hebrew_letter"])
    if len(seen_letters) != 22:
        raise ValueError(f"秘字对照表必须覆盖 22 个不重复希伯来基础辅音，实际={len(seen_letters)}")

    # 3. Natural correspondences check (>= 56 rows, 4 elements + 7 planets + 7 planetary suffumigations)
    if len(nat_corrs) < 56:
        raise ValueError(f"自然魔法物性表不足 56 条: {len(nat_corrs)}")
    gov_seen = {r["governing_body"] for r in nat_corrs}
    expected_gov = {"fire", "air", "water", "earth"} | PLANETS_7
    if gov_seen != expected_gov:
        raise ValueError(f"自然魔法物性表未完整覆盖四元素+七行星: missing={expected_gov - gov_seen}")
    suff_planets = {r["governing_body"] for r in nat_corrs if r["domain_category"] == "planetary_suffumigation"} & PLANETS_7
    if suff_planets != PLANETS_7:
        raise ValueError(f"卷一第 43-44 章七曜熏香方未全覆盖七行星: missing={PLANETS_7 - suff_planets}")
    for r in nat_corrs:
        if r["latin_witness_id"] not in witness_ids or r["english_witness_id"] not in witness_ids:
            raise ValueError(f"[孤儿文献] {r['correspondence_id']}")
    _check_semantic_skeleton([(r["natural_virtue_en"], r["natural_virtue_zh"]) for r in nat_corrs], "agrippa_natural_correspondences")

    # 4. 21 Woodcut seals & characters check (7 planets x 3 kinds, 21/21 coarse-grid unique)
    if len(seals_21) != 21:
        raise ValueError(f"木刻本印与灵体符印表必须精确 21 条，实际={len(seals_21)}")
    expected_pairs = {(p, k) for p in PLANETS_7 for k in ("planetary_seal", "intelligence_character", "spirit_character")}
    actual_pairs = {(r["planet"], r["artifact_kind"]) for r in seals_21}
    if actual_pairs != expected_pairs:
        raise ValueError(f"7 行星 x 3 类型覆盖不完整: missing={expected_pairs - actual_pairs}")
    coarse_sigs: set[str] = set()
    sha_sigs: set[str] = set()
    for r in seals_21:
        if r["witness_id"] not in witness_ids or r["english_witness_id"] not in witness_ids:
            raise ValueError(f"[孤儿文献] {r['seal_id']}")
        calc_sha = hashlib.sha256(json.dumps(r["primitives"], sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        if calc_sha != r["primitives_sha256"]:
            raise ValueError(f"[primitives_sha256 不一致] {r['seal_id']}: {calc_sha} != {r['primitives_sha256']}")
        csig = _coarse_grid_sig(r["primitives"])
        if calc_sha in sha_sigs or csig in coarse_sigs:
            raise ValueError(f"[木刻几何重复或仿射退化] {r['seal_id']}")
        sha_sigs.add(calc_sha)
        coarse_sigs.add(csig)
    _check_semantic_skeleton([(r["structural_description_en"], r["structural_description_zh"]) for r in seals_21], "agrippa_planetary_seals_and_characters")

    conn = sqlite3.connect(SQLITE_PATH)
    cur = conn.cursor()
    cur.execute("PRAGMA foreign_keys = ON;")

    for w in witnesses:
        if w["witness_id"] in ("agrippa_1533_cologne_latin", "eebo_agrippa_1651_a26565"):
            cur.execute(
                """
                INSERT OR REPLACE INTO witnesses
                (witness_id, work_title, author, date_witness, archive, identifier, license, attribution_notice, url)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    w["witness_id"], w["work_title"], w["author"], w["date_witness"],
                    w["archive"], w["identifier"], w["license"], w.get("attribution_notice", ""), w["url"],
                ),
            )

    cur.executescript(
        """
        DROP TABLE IF EXISTS agrippa_planetary_seals_and_characters;
        DROP TABLE IF EXISTS agrippa_natural_correspondences;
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

        CREATE TABLE agrippa_natural_correspondences (
            correspondence_id TEXT PRIMARY KEY,
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'agrippa_1533') REFERENCES traditions(tradition_id),
            governing_body TEXT NOT NULL CHECK (governing_body IN (
                'fire', 'air', 'water', 'earth',
                'saturn', 'jupiter', 'mars', 'sun', 'venus', 'mercury', 'moon'
            )),
            domain_category TEXT NOT NULL CHECK (domain_category IN (
                'stone_gem', 'metal_mineral', 'herb_plant', 'tree_resin',
                'animal_bird', 'humor_organ', 'planetary_suffumigation'
            )),
            entity_name_latin TEXT NOT NULL,
            entity_name_en TEXT NOT NULL,
            entity_name_zh TEXT NOT NULL,
            alchemy_symbol_id TEXT REFERENCES alchemy_symbols_123(symbol_id),
            book_chapter_ref TEXT NOT NULL,
            latin_1533_excerpt TEXT NOT NULL,
            english_1651_excerpt TEXT NOT NULL,
            natural_virtue_en TEXT NOT NULL,
            natural_virtue_zh TEXT NOT NULL,
            latin_witness_id TEXT NOT NULL CHECK (latin_witness_id = 'agrippa_1533_cologne_latin') REFERENCES witnesses(witness_id),
            english_witness_id TEXT NOT NULL CHECK (english_witness_id = 'eebo_agrippa_1651_a26565') REFERENCES witnesses(witness_id),
            locator TEXT NOT NULL
        );
        CREATE INDEX idx_agrippa_nat_gov ON agrippa_natural_correspondences(governing_body);
        CREATE INDEX idx_agrippa_nat_cat ON agrippa_natural_correspondences(domain_category);

        CREATE TABLE agrippa_planetary_seals_and_characters (
            seal_id TEXT PRIMARY KEY,
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'agrippa_1533') REFERENCES traditions(tradition_id),
            planet TEXT NOT NULL CHECK (planet IN ('saturn', 'jupiter', 'mars', 'sun', 'venus', 'mercury', 'moon')),
            kamea_entity_id TEXT NOT NULL,
            artifact_kind TEXT NOT NULL CHECK (artifact_kind IN (
                'planetary_seal', 'intelligence_character', 'spirit_character'
            )),
            associated_hebrew_name TEXT,
            associated_transliteration TEXT,
            gematria_value INTEGER,
            latin_1533_rubric TEXT NOT NULL,
            structural_description_en TEXT NOT NULL,
            structural_description_zh TEXT NOT NULL,
            primitives_json TEXT NOT NULL,
            primitives_sha256 TEXT NOT NULL UNIQUE,
            woodcut_folio_1533 TEXT NOT NULL,
            witness_id TEXT NOT NULL CHECK (witness_id = 'agrippa_1533_cologne_latin') REFERENCES witnesses(witness_id),
            english_witness_id TEXT NOT NULL CHECK (english_witness_id = 'eebo_agrippa_1651_a26565') REFERENCES witnesses(witness_id),
            locator TEXT NOT NULL,
            UNIQUE (planet, artifact_kind),
            FOREIGN KEY (kamea_entity_id, tradition_id) REFERENCES agrippa_kameas(entity_id, tradition_id)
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

    for r in nat_corrs:
        cur.execute(
            "INSERT INTO agrippa_natural_correspondences VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                r["correspondence_id"], r["tradition_id"], r["governing_body"], r["domain_category"],
                r["entity_name_latin"], r["entity_name_en"], r["entity_name_zh"], r["alchemy_symbol_id"],
                r["book_chapter_ref"], r["latin_1533_excerpt"], r["english_1651_excerpt"],
                r["natural_virtue_en"], r["natural_virtue_zh"], r["latin_witness_id"],
                r["english_witness_id"], r["locator"],
            ),
        )

    for r in seals_21:
        cur.execute(
            "INSERT INTO agrippa_planetary_seals_and_characters VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                r["seal_id"], r["tradition_id"], r["planet"], r["kamea_entity_id"], r["artifact_kind"],
                r["associated_hebrew_name"], r["associated_transliteration"], r["gematria_value"],
                r["latin_1533_rubric"], r["structural_description_en"], r["structural_description_zh"],
                json.dumps(r["primitives"], ensure_ascii=False, sort_keys=True), r["primitives_sha256"],
                r["woodcut_folio_1533"], r["witness_id"], r["english_witness_id"], r["locator"],
            ),
        )

    fk_errs = cur.execute("PRAGMA foreign_key_check;").fetchall()
    if fk_errs:
        raise RuntimeError(f"[阿格里帕扩展外键完整性失败] {fk_errs[:5]}")

    cur.executemany(
        "INSERT OR REPLACE INTO build_metadata VALUES (?, ?)",
        [
            ("agrippa_divine_scales_count", str(len(scales))),
            ("agrippa_mystic_alphabet_concordance_count", str(len(alphas))),
            ("agrippa_natural_correspondences_count", str(len(nat_corrs))),
            ("agrippa_planetary_seals_and_characters_count", str(len(seals_21))),
        ],
    )
    conn.commit()
    conn.close()
    print(
        f"[PASS] 已写入阿格里帕神圣数梯 {len(scales)} 条、秘字双见证 {len(alphas)} 字母、"
        f"1533拉丁自然魔法物性/熏香 {len(nat_corrs)} 条及卷二第22章木刻本印/符印 {len(seals_21)} 枚（21/21 粗网格唯一）。"
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[AGRIPPA AUDIT FAILED] {exc}", file=sys.stderr)
        sys.exit(1)
