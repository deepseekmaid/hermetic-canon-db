#!/usr/bin/env python3
"""
CI 审计门禁与 SQLite 编译：古典卡巴拉体系（kabbalah_sefer_yetzirah，v5.3.0 / 2.3.0）。

严格门禁：
  - 校验 sefer_yetzirah_verses.json (精确 64 节，1-6 章，保留既有 32 节不变 + Kalisch 1877 按语义逐节对齐零比例错配)、
    letter_correspondences_22.json (22 字母三传本分歧)、sephiroth_10.json (10 质点)、
    tree_paths_22.json (22 路径 Gra / Ari / Kircher 1652 三传本拓扑) 与 Ana BeKoach 42 字母神名 Draft 2020-12 Schema；
  - 版权与伪史反污染黑名单硬拦截（严禁 Aryeh Kaplan / ArtScroll / Koren / Pritzker / Regardie / Dion Fortune 及塔罗牌义）；
  - 脱敏语义骨架反加盐滑窗门禁（零 #\\d+ / §\\d+ / 英文斜杠双词，EN 38 字符子串跨行重复 <= 2）；
  - 72 Shem HaMephorash 严格由 dist/canon.sqlite hebrew_verses (WLC Exod.14.19-21) 牛耕实时派生；
  - 231 门（C(22,2)=231）数学确定性生成。
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp_server.engines.build_hebrew_gematria import (
    BASE_22,
    STANDARD_MAP,
    compute_advanced_hebrew_gematria,
    compute_hebrew_gematria,
    derive_ana_bekoach_42_name,
    derive_shem_72_from_wlc,
)

KAB_DIR = ROOT / "traditions" / "kabbalah_sefer_yetzirah"
SCHEMA_DIR = ROOT / "schema"
WITNESSES_PATH = ROOT / "sources" / "witnesses.json"
DEFAULT_SQLITE = ROOT / "dist" / "canon.sqlite"

COPYRIGHT_BLACKLIST = (
    "Aryeh Kaplan",
    "ArtScroll",
    "Koren",
    "Pritzker",
    "Regardie",
    "Dion Fortune",
    "Major Arcana",
    "Tarot",
)
NOT_IN_KALISCH_SENTINEL = "[Not present in Kalisch 1877 Short Recension base text; attested in Gra/Long recension]"
HARD_SALT_AND_SLASH_RE = re.compile(r"§\d+|#\d+·TM|\)#\d+|#\d+|\b[a-zA-Z’']{2,}/[a-zA-Z’']{2,}\b")


def validate_json_schema(instance, schema_file: Path, label: str) -> None:
    schema = json.loads(schema_file.read_text(encoding="utf-8"))
    errors = sorted(
        Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(instance),
        key=lambda e: list(e.path),
    )
    if errors:
        raise ValueError(f"[Schema 校验失败] {label}: " + "; ".join(e.message for e in errors[:5]))


def audit_copyright_blacklist(files: list[Path]) -> None:
    for path in files:
        text = path.read_text(encoding="utf-8")
        low = text.lower()
        for banned in COPYRIGHT_BLACKLIST:
            if banned.lower() in low:
                raise ValueError(f"[版权/塔罗反污染红线拦截] {path.name} 包含禁用词: {banned!r}")


def audit_english_skeleton_sliding_window(texts: list[str], label: str) -> None:
    for idx, t in enumerate(texts):
        if m := HARD_SALT_AND_SLASH_RE.search(t):
            raise ValueError(f"[{label} 反加盐门禁拦截] row#{idx} 命中禁用加盐/斜杠模式 {m.group(0)!r}: {t!r}")
    for collapse in (False, True):
        counts: Counter[str] = Counter()
        for raw in texts:
            sk = re.sub(r"\([^)]*\)", " ", raw)
            sk = re.sub(r"\d+", " ", sk)
            if collapse:
                sk = re.sub(r"\s+", " ", sk).strip()
            for sub in {sk[i : i + 38] for i in range(max(0, len(sk) - 37))}:
                counts[sub] += 1
        viol = [(sub, c) for sub, c in counts.items() if c > 2]
        if viol:
            raise ValueError(f"[{label} 脱敏语义骨架门禁拦截] EN-38 跨行重复 > 2 (collapse={collapse}): {viol[:3]}")


def sync_witnesses_if_missing(cur: sqlite3.Cursor, witnesses: list[dict]) -> None:
    for w in witnesses:
        cur.execute(
            """
            INSERT OR REPLACE INTO witnesses
            (witness_id, work_title, author, date_witness, archive, identifier, license, attribution_notice, url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                w["witness_id"],
                w["work_title"],
                w["author"],
                w["date_witness"],
                w["archive"],
                w["identifier"],
                w["license"],
                w.get("attribution_notice"),
                w["url"],
            ),
        )


def compile_kabbalah_to_sqlite(sqlite_path: Path, strict_canon: bool = False, clean_smoke: bool = False) -> dict[str, int | str]:
    sy_path = KAB_DIR / "sefer_yetzirah_verses.json"
    letters_path = KAB_DIR / "letter_correspondences_22.json"
    psalms_path = KAB_DIR / "shem_72_psalms_mapping.json"
    seph_path = KAB_DIR / "sephiroth_10.json"
    paths_path = KAB_DIR / "tree_paths_22.json"

    audit_copyright_blacklist([sy_path, letters_path, psalms_path, seph_path, paths_path])

    witnesses = json.loads(WITNESSES_PATH.read_text(encoding="utf-8"))
    witness_ids = {w["witness_id"] for w in witnesses}
    for req_w in (
        "sefer_yetzirah_pd_hebrew",
        "westcott_1887_sefer_yetzirah",
        "kalisch_1877_sepher_yezirah",
        "kircher_1652_oedipus_aegyptiacus",
        "openscriptures_morphhb_wlc",
    ):
        if req_w not in witness_ids:
            raise ValueError(f"[见证本缺失] sources/witnesses.json 缺少 {req_w}")

    sy_verses = json.loads(sy_path.read_text(encoding="utf-8"))
    letters_22 = json.loads(letters_path.read_text(encoding="utf-8"))
    psalms_72 = json.loads(psalms_path.read_text(encoding="utf-8"))
    sephiroth_10 = json.loads(seph_path.read_text(encoding="utf-8"))
    tree_paths_22 = json.loads(paths_path.read_text(encoding="utf-8"))
    ab_42 = derive_ana_bekoach_42_name()

    validate_json_schema(sy_verses, SCHEMA_DIR / "kabbalah_sefer_yetzirah.schema.json", "sefer_yetzirah_verses.json")
    validate_json_schema(letters_22, SCHEMA_DIR / "kabbalah_letter_correspondences.schema.json", "letter_correspondences_22.json")
    validate_json_schema(sephiroth_10, SCHEMA_DIR / "kabbalah_sephiroth_10.schema.json", "sephiroth_10.json")
    validate_json_schema(tree_paths_22, SCHEMA_DIR / "kabbalah_tree_paths_22.schema.json", "tree_paths_22.json")
    validate_json_schema(ab_42, SCHEMA_DIR / "kabbalah_ana_bekoach_42.schema.json", "derive_ana_bekoach_42_name()")

    if len(sy_verses) != 64:
        raise ValueError(f"[形成之书节数门禁失败] 预期精确 64 节，当前 {len(sy_verses)}")
    sy_by_id = {v["verse_id"]: v for v in sy_verses}
    if "five thousand and forty" not in sy_by_id["SY.4.12"]["english_kalisch_1877"].lower() or "mercury" in sy_by_id["SY.4.12"]["english_kalisch_1877"].lower():
        raise ValueError("[Kalisch 1877 对译错位拦截] SY.4.12 必须对应 7!=5040 阶乘石屋句而非水星节")
    if "dragon" not in sy_by_id["SY.6.2"]["english_kalisch_1877"].lower() or "abraham" not in sy_by_id["SY.6.4"]["english_kalisch_1877"].lower():
        raise ValueError("[Kalisch 1877 对译错位拦截] SY.6.2 (Tali/Dragon) 或 SY.6.4 (Abraham) 错行")
    absent_kalisch = [v["verse_id"] for v in sy_verses if v["english_kalisch_1877"] == NOT_IN_KALISCH_SENTINEL]
    if len(absent_kalisch) < 2:
        raise ValueError("[Kalisch 1877 短本诚实标注校验失败] 长本/Gra 独有扩展节未如实标注 NOT_IN_KALISCH")

    # Verify 10 Sephiroth zero-mental-math Gematria & 3 Pillars
    if [s["sephirah_number"] for s in sephiroth_10] != list(range(1, 11)):
        raise ValueError("[10 质点序号必须为 1..10]")
    for s in sephiroth_10:
        if s["gematria_standard"] != compute_hebrew_gematria(s["hebrew_name"])["standard"]:
            raise ValueError(f"[质点 Gematria 失真] {s['latin_transliteration']}")
        if s["gematria_milui_av"] != compute_advanced_hebrew_gematria(s["hebrew_name"], "av_72")["milui_selected"]["value"]:
            raise ValueError(f"[质点 Milui Gematria 失真] {s['latin_transliteration']}")

    # Verify 22 Tree Paths across 3 historical topologies + anti-salting skeleton gate
    if [p["path_number_32"] for p in tree_paths_22] != list(range(11, 33)):
        raise ValueError("[22 路径 path_number_32 必须为 11..32]")
    if "".join(p["hebrew_letter"] for p in tree_paths_22) != BASE_22:
        raise ValueError("[22 路径希伯来字母顺序与 BASE_22 不一致]")
    for kf, kt, tname in (
        ("gra_from_sephirah", "gra_to_sephirah", "gra"),
        ("ari_from_sephirah", "ari_to_sephirah", "ari"),
        ("kircher_from_sephirah", "kircher_to_sephirah", "kircher_1652"),
    ):
        edges = {tuple(sorted((p[kf], p[kt]))) for p in tree_paths_22}
        if len(edges) != 22:
            raise ValueError(f"[{tname} 拓扑边不唯一] {len(edges)}/22")
    if (tree_paths_22[0]["kircher_from_sephirah"], tree_paths_22[0]["kircher_to_sephirah"]) != (1, 2) or (
        tree_paths_22[-1]["kircher_from_sephirah"], tree_paths_22[-1]["kircher_to_sephirah"]
    ) != (9, 10):
        raise ValueError("[Kircher 1652 路径首尾 11 א (1->2) / 32 ת (9->10) 校验失败]")
    audit_english_skeleton_sliding_window([p["topology_divergence_note"] for p in tree_paths_22], "kabbalah_tree_paths_22")

    # Verify 3 mothers + 7 doubles + 12 simples = 22
    classes = {"mother_3": 0, "double_7": 0, "simple_12": 0}
    for item in letters_22:
        classes[item["letter_class"]] += 1
    if classes != {"mother_3": 3, "double_7": 7, "simple_12": 12}:
        raise ValueError(f"[22 字母分类守恒失败] {classes}")
    if "".join(x["hebrew_letter"] for x in sorted(letters_22, key=lambda r: r["letter_index"])) != BASE_22:
        raise ValueError("[22 字母顺序与 BASE_22 不一致]")
    by_let = {x["hebrew_letter"]: x for x in letters_22}
    bet_item, he_item = by_let["ב"], by_let["ה"]
    if not ("Moon" in bet_item["gra_recension"]["planet"] and "Sunday" in bet_item["gra_recension"]["day"] and "Right Eye" in bet_item["gra_recension"]["portal"]):
        raise ValueError(f"[Gra 传本 Bet 归属失真] {bet_item['gra_recension']}")
    for rkey in ("saadia_recension", "short_recension"):
        if not ("Saturn" in bet_item[rkey]["planet"] and "Sabbath" in bet_item[rkey]["day"] and "Mouth" in bet_item[rkey]["portal"]):
            raise ValueError(f"[{rkey} Bet 归属失真] {bet_item[rkey]}")
    if "Liver" not in he_item["saadia_recension"]["organ"] or "Right Foot" not in he_item["gra_recension"]["organ"]:
        raise ValueError("[12 单音 He 在 Saadia (Liver) 与 Gra (Right Foot) 的脏腑分歧校验失败]")
    if len(psalms_72) != 72 or [x["name_index"] for x in psalms_72] != list(range(1, 73)):
        raise ValueError("[shem_72_psalms_mapping.json 必须严格包含 name_index 1..72]")

    conn = sqlite3.connect(sqlite_path)
    cur = conn.cursor()
    cur.execute("PRAGMA foreign_keys = ON;")
    sync_witnesses_if_missing(cur, witnesses)

    cur.execute(
        "INSERT OR IGNORE INTO traditions VALUES (?, ?, ?, ?)",
        (
            "kabbalah_sefer_yetzirah",
            "Classical Kabbalah: Sefer Yetzirah, Etz Chaim, 72 Shem HaMephorash & 231 Gates",
            "3rd-18th c.",
            "he/en/la",
        ),
    )

    cur.executescript(
        """
        DROP TABLE IF EXISTS kabbalah_tree_paths_22;
        DROP TABLE IF EXISTS kabbalah_sephiroth_10;
        DROP TABLE IF EXISTS kabbalah_sy_fts;
        DROP TABLE IF EXISTS kabbalah_231_gates;
        DROP TABLE IF EXISTS kabbalah_shem_72_names;
        DROP TABLE IF EXISTS kabbalah_letter_correspondences;
        DROP TABLE IF EXISTS kabbalah_sefer_yetzirah_verses;

        CREATE TABLE kabbalah_sefer_yetzirah_verses (
            verse_id TEXT PRIMARY KEY,
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'kabbalah_sefer_yetzirah'),
            chapter INTEGER NOT NULL CHECK (chapter BETWEEN 1 AND 6),
            mishnah INTEGER NOT NULL CHECK (mishnah BETWEEN 1 AND 20),
            topic_tag TEXT NOT NULL,
            hebrew_short TEXT NOT NULL,
            hebrew_long TEXT NOT NULL,
            hebrew_gra TEXT NOT NULL,
            english_westcott_1887 TEXT NOT NULL,
            english_kalisch_1877 TEXT NOT NULL,
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            english_witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            kalisch_witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            kalisch_locator TEXT NOT NULL,
            locator TEXT NOT NULL,
            FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
        );
        CREATE VIRTUAL TABLE kabbalah_sy_fts USING fts5(
            verse_id UNINDEXED,
            topic_tag,
            hebrew_short,
            hebrew_long,
            hebrew_gra,
            english_westcott_1887,
            english_kalisch_1877
        );

        CREATE TABLE kabbalah_letter_correspondences (
            letter_index INTEGER PRIMARY KEY CHECK (letter_index BETWEEN 1 AND 22),
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'kabbalah_sefer_yetzirah'),
            hebrew_letter TEXT NOT NULL UNIQUE,
            letter_name TEXT NOT NULL,
            letter_class TEXT NOT NULL CHECK (letter_class IN ('mother_3', 'double_7', 'simple_12')),
            gematria_standard INTEGER NOT NULL,
            gra_recension_json TEXT NOT NULL,
            saadia_recension_json TEXT NOT NULL,
            short_recension_json TEXT NOT NULL,
            recension_divergence_note TEXT NOT NULL,
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            locator TEXT NOT NULL,
            FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
        );

        CREATE TABLE kabbalah_shem_72_names (
            name_index INTEGER PRIMARY KEY CHECK (name_index BETWEEN 1 AND 72),
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'kabbalah_sefer_yetzirah'),
            raw_wlc_triplet TEXT NOT NULL,
            orthographic_triplet TEXT NOT NULL,
            latin_transliteration TEXT NOT NULL,
            exod_14_19_offset INTEGER NOT NULL CHECK (exod_14_19_offset BETWEEN 1 AND 72),
            exod_14_20_offset INTEGER NOT NULL CHECK (exod_14_20_offset BETWEEN 1 AND 72),
            exod_14_21_offset INTEGER NOT NULL CHECK (exod_14_21_offset BETWEEN 1 AND 72),
            gematria_standard INTEGER NOT NULL,
            gematria_gadol INTEGER NOT NULL,
            gematria_katan INTEGER NOT NULL,
            psalm_osis_id TEXT NOT NULL REFERENCES hebrew_verses(osis_id),
            angelic_suffix_variant TEXT NOT NULL,
            angelic_lineage_note TEXT NOT NULL,
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
        );

        CREATE TABLE kabbalah_231_gates (
            gate_id INTEGER PRIMARY KEY CHECK (gate_id BETWEEN 1 AND 231),
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'kabbalah_sefer_yetzirah'),
            letter_a_index INTEGER NOT NULL CHECK (letter_a_index BETWEEN 1 AND 22),
            letter_b_index INTEGER NOT NULL CHECK (letter_b_index BETWEEN 1 AND 22),
            letter_a TEXT NOT NULL REFERENCES kabbalah_letter_correspondences(hebrew_letter),
            letter_b TEXT NOT NULL REFERENCES kabbalah_letter_correspondences(hebrew_letter),
            forward_pair TEXT NOT NULL UNIQUE,
            reverse_pair TEXT NOT NULL UNIQUE,
            gematria_standard INTEGER NOT NULL,
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            locator TEXT NOT NULL,
            FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
        );

        CREATE TABLE kabbalah_sephiroth_10 (
            sephirah_number INTEGER PRIMARY KEY CHECK (sephirah_number BETWEEN 1 AND 10),
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'kabbalah_sefer_yetzirah'),
            hebrew_name TEXT NOT NULL UNIQUE,
            latin_transliteration TEXT NOT NULL UNIQUE,
            english_title TEXT NOT NULL,
            chinese_title TEXT NOT NULL,
            gematria_standard INTEGER NOT NULL,
            gematria_milui_av INTEGER NOT NULL,
            pillar TEXT NOT NULL CHECK (pillar IN ('right_mercy', 'middle_equilibrium', 'left_severity')),
            divine_name_hebrew TEXT NOT NULL,
            divine_name_translit TEXT NOT NULL,
            classical_sphere_hebrew TEXT NOT NULL,
            classical_sphere_translit TEXT NOT NULL,
            norm_x REAL NOT NULL CHECK (norm_x BETWEEN -1.0 AND 1.0),
            norm_y REAL NOT NULL CHECK (norm_y BETWEEN -1.0 AND 1.0),
            sy_verse_ref TEXT NOT NULL REFERENCES kabbalah_sefer_yetzirah_verses(verse_id),
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            locator TEXT NOT NULL,
            FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
        );

        CREATE TABLE kabbalah_tree_paths_22 (
            path_number_32 INTEGER PRIMARY KEY CHECK (path_number_32 BETWEEN 11 AND 32),
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'kabbalah_sefer_yetzirah'),
            letter_index INTEGER NOT NULL UNIQUE CHECK (letter_index BETWEEN 1 AND 22),
            hebrew_letter TEXT NOT NULL UNIQUE REFERENCES kabbalah_letter_correspondences(hebrew_letter),
            letter_class TEXT NOT NULL CHECK (letter_class IN ('mother_3', 'double_7', 'simple_12')),
            gra_from_sephirah INTEGER NOT NULL REFERENCES kabbalah_sephiroth_10(sephirah_number),
            gra_to_sephirah INTEGER NOT NULL REFERENCES kabbalah_sephiroth_10(sephirah_number),
            gra_axis_kind TEXT NOT NULL CHECK (gra_axis_kind IN ('horizontal_mother', 'vertical_double', 'diagonal_simple')),
            ari_from_sephirah INTEGER NOT NULL REFERENCES kabbalah_sephiroth_10(sephirah_number),
            ari_to_sephirah INTEGER NOT NULL REFERENCES kabbalah_sephiroth_10(sephirah_number),
            ari_axis_kind TEXT NOT NULL CHECK (ari_axis_kind IN ('horizontal_mother', 'vertical_double', 'diagonal_simple')),
            kircher_from_sephirah INTEGER NOT NULL REFERENCES kabbalah_sephiroth_10(sephirah_number),
            kircher_to_sephirah INTEGER NOT NULL REFERENCES kabbalah_sephiroth_10(sephirah_number),
            kircher_axis_kind TEXT NOT NULL CHECK (kircher_axis_kind IN ('horizontal_channel', 'vertical_channel', 'diagonal_channel')),
            topology_divergence_note TEXT NOT NULL,
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            kircher_witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            locator TEXT NOT NULL,
            FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
        );
        """
    )

    # 1. Insert Sefer Yetzirah 64 verses + FTS5
    for v in sy_verses:
        cur.execute(
            "INSERT INTO kabbalah_sefer_yetzirah_verses VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                v["verse_id"],
                "kabbalah_sefer_yetzirah",
                v["chapter"],
                v["mishnah"],
                v["topic_tag"],
                v["hebrew_short"],
                v["hebrew_long"],
                v["hebrew_gra"],
                v["english_westcott_1887"],
                v["english_kalisch_1877"],
                v["witness_id"],
                v["english_witness_id"],
                v["kalisch_witness_id"],
                v["kalisch_locator"],
                v["locator"],
            ),
        )
        cur.execute(
            "INSERT INTO kabbalah_sy_fts VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                v["verse_id"],
                v["topic_tag"],
                v["hebrew_short"],
                v["hebrew_long"],
                v["hebrew_gra"],
                v["english_westcott_1887"],
                v["english_kalisch_1877"],
            ),
        )

    # 2. Insert 22 Letter Correspondences
    for item in letters_22:
        cur.execute(
            "INSERT INTO kabbalah_letter_correspondences VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                item["letter_index"],
                "kabbalah_sefer_yetzirah",
                item["hebrew_letter"],
                item["letter_name"],
                item["letter_class"],
                item["gematria_standard"],
                json.dumps(item["gra_recension"], ensure_ascii=False),
                json.dumps(item["saadia_recension"], ensure_ascii=False),
                json.dumps(item["short_recension"], ensure_ascii=False),
                item["recension_divergence_note"],
                item["witness_id"],
                item["locator"],
            ),
        )

    # 3. Insert 10 Sephiroth & 22 Tree Paths
    for s in sephiroth_10:
        cur.execute(
            "INSERT INTO kabbalah_sephiroth_10 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                s["sephirah_number"],
                "kabbalah_sefer_yetzirah",
                s["hebrew_name"],
                s["latin_transliteration"],
                s["english_title"],
                s["chinese_title"],
                s["gematria_standard"],
                s["gematria_milui_av"],
                s["pillar"],
                s["divine_name_hebrew"],
                s["divine_name_translit"],
                s["classical_sphere_hebrew"],
                s["classical_sphere_translit"],
                s["norm_x"],
                s["norm_y"],
                s["sy_verse_ref"],
                s["witness_id"],
                s["locator"],
            ),
        )

    for p in tree_paths_22:
        cur.execute(
            "INSERT INTO kabbalah_tree_paths_22 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                p["path_number_32"],
                "kabbalah_sefer_yetzirah",
                p["letter_index"],
                p["hebrew_letter"],
                p["letter_class"],
                p["gra_from_sephirah"],
                p["gra_to_sephirah"],
                p["gra_axis_kind"],
                p["ari_from_sephirah"],
                p["ari_to_sephirah"],
                p["ari_axis_kind"],
                p["kircher_from_sephirah"],
                p["kircher_to_sephirah"],
                p["kircher_axis_kind"],
                p["topology_divergence_note"],
                p["witness_id"],
                p["kircher_witness_id"],
                p["locator"],
            ),
        )

    # 4. Derive & Insert 72 Shem HaMephorash from WLC Exod.14.19-21
    exod_rows = {}
    for osis in ("Exod.14.19", "Exod.14.20", "Exod.14.21"):
        row = cur.execute("SELECT consonantal_hebrew FROM hebrew_verses WHERE osis_id = ?", (osis,)).fetchone()
        if row is not None:
            exod_rows[osis] = row[0]

    shem_count = 0
    if len(exod_rows) == 3 and not clean_smoke:
        derived = derive_shem_72_from_wlc(exod_rows["Exod.14.19"], exod_rows["Exod.14.20"], exod_rows["Exod.14.21"])
        psalm_by_idx = {p["name_index"]: p for p in psalms_72}
        for d in derived:
            p = psalm_by_idx[d["name_index"]]
            cur.execute(
                "INSERT INTO kabbalah_shem_72_names VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    d["name_index"],
                    "kabbalah_sefer_yetzirah",
                    d["raw_wlc_triplet"],
                    d["orthographic_triplet"],
                    p["latin_transliteration"],
                    d["exod_14_19_offset"],
                    d["exod_14_20_offset"],
                    d["exod_14_21_offset"],
                    d["gematria_standard"],
                    d["gematria_gadol"],
                    d["gematria_katan"],
                    p["psalm_osis_id"],
                    p["angelic_suffix_variant"],
                    p["angelic_lineage_note"],
                    "openscriptures_morphhb_wlc",
                ),
            )
        shem_count = len(derived)
        shem_status = "verified_wlc_72"
    else:
        if strict_canon:
            raise ValueError("[strict-canon 拦截] hebrew_verses 缺少 Exod.14.19-21，无法完成 72 神名 WLC 实时派生！")
        shem_status = "deferred_clean_smoke"

    # 5. Generate 231 Gates = C(22, 2)
    gate_id = 0
    for i in range(22):
        for j in range(i + 1, 22):
            gate_id += 1
            la, lb = BASE_22[i], BASE_22[j]
            cur.execute(
                "INSERT INTO kabbalah_231_gates VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    gate_id,
                    "kabbalah_sefer_yetzirah",
                    i + 1,
                    j + 1,
                    la,
                    lb,
                    la + lb,
                    lb + la,
                    STANDARD_MAP[la] + STANDARD_MAP[lb],
                    "sefer_yetzirah_pd_hebrew",
                    "SY 2:4-5 (231 Gates)",
                ),
            )
    if gate_id != 231:
        raise ValueError(f"[231 门数学守恒失败] gate_id={gate_id}")

    fk_errors = cur.execute("PRAGMA foreign_key_check;").fetchall()
    if fk_errors:
        raise RuntimeError(f"kabbalah_* 外键完整性检查失败: {fk_errors[:5]}")

    cur.executemany(
        "INSERT OR REPLACE INTO build_metadata VALUES (?, ?)",
        [
            ("kabbalah_sy_verses_count", str(len(sy_verses))),
            ("kabbalah_letters_count", str(len(letters_22))),
            ("kabbalah_sephiroth_count", str(len(sephiroth_10))),
            ("kabbalah_tree_paths_count", str(len(tree_paths_22))),
            ("kabbalah_shem72_count", str(shem_count)),
            ("kabbalah_shem72_status", shem_status),
            ("kabbalah_231_gates_count", str(gate_id)),
        ],
    )
    conn.commit()
    conn.close()
    return {
        "sy_verses": len(sy_verses),
        "letters": len(letters_22),
        "sephiroth": len(sephiroth_10),
        "tree_paths": len(tree_paths_22),
        "shem72": shem_count,
        "shem72_status": shem_status,
        "gates_231": gate_id,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit & compile Classical Kabbalah extension into dist/canon.sqlite")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--strict-canon", action="store_true")
    parser.add_argument("--clean-smoke", action="store_true")
    args = parser.parse_args()
    stats = compile_kabbalah_to_sqlite(args.sqlite, strict_canon=args.strict_canon, clean_smoke=args.clean_smoke)
    print(
        f"[PASS] 古典卡巴拉扩展审计与入库完成: SY={stats['sy_verses']}, sephiroth={stats['sephiroth']}, "
        f"tree_paths={stats['tree_paths']}, letters={stats['letters']}, "
        f"shem72={stats['shem72']} ({stats['shem72_status']}), gates_231={stats['gates_231']}"
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[KABBALAH AUDIT FAILED] {exc}", file=sys.stderr)
        sys.exit(1)
