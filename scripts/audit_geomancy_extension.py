#!/usr/bin/env python3
"""
CI 审计门禁与 SQLite 编译：中世纪土占术体系（medieval_geomancy，v6.0.0 / 3.0.0）。

严格门禁：
  - 校验 figures_16.json (16 卦象，8 偶点数裁判卦，4 行 Fire->Air->Water->Earth 与 GEOMANCY_16_ROWS 一致)、
    figure_in_house_rules_192.json (16×12=192 非模板化断语) 与 court_triads_128.json (64 偶对 + 64 奇对 = 128 法庭三联断语)
    Draft 2020-12 Schema；
  - GF(2)^4 裁判官严格守恒：对全部 128 行核验 add_geomantic_rows(W_R, W_L) == J、sum(J) % 2 == 0，且 W_R == W_L <-> J == Populus；
  - 伪托史实硬核验：所有 16 卦象主见证本均为 eebo_pseudo_agrippa_1655_a26563 且显式标注 Pseudo-Agrippa，
    严禁将 1655 伪阿格里帕混标为 1533 真本 eebo_agrippa_1651_a26565；
  - 构建 4 张核心只读表：geomancy_figures_16、geomancy_house_significations、geomancy_figure_in_house_rules、geomancy_court_triads_128。
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
import sqlite3
import sys
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp_server.engines.ductus_glyphs import GEOMANCY_16_ROWS

GEO_DIR = ROOT / "traditions" / "medieval_geomancy"
SCHEMA_DIR = ROOT / "schema"
WITNESSES_PATH = ROOT / "sources" / "witnesses.json"
DEFAULT_SQLITE = ROOT / "dist" / "canon.sqlite"

ROWS_TO_SLUG = {v: k for k, v in GEOMANCY_16_ROWS.items()}
SALT_RE = re.compile(r"§\d+|#\d+·TM|\)#\d+|#\d+|\b[a-zA-Z’']{2,}/[a-zA-Z’']{2,}\b")


def _add_rows(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    return tuple(2 if (x + y) % 2 == 0 else 1 for x, y in zip(a, b))  # type: ignore[return-value]


def validate_json_schema(instance, schema_file: Path, label: str) -> None:
    schema = json.loads(schema_file.read_text(encoding="utf-8"))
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
            raise ValueError(
                f"[{label}] 脱敏语义骨架重复超限 (>2, collapse={col_sp}): EN={bad_e[:3]}, ZH={bad_z[:3]}"
            )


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


def compile_geomancy_to_sqlite(sqlite_path: Path) -> dict[str, int]:
    witnesses = json.loads(WITNESSES_PATH.read_text(encoding="utf-8"))
    witness_ids = {w["witness_id"] for w in witnesses}
    for req_w in ("eebo_pseudo_agrippa_1655_a26563", "cattan_1591_geomancie"):
        if req_w not in witness_ids:
            raise ValueError(f"[见证本缺失] sources/witnesses.json 缺少 {req_w}")

    pa_w = next(w for w in witnesses if w["witness_id"] == "eebo_pseudo_agrippa_1655_a26563")
    if "pseudo-agrippa" not in json.dumps(pa_w, ensure_ascii=False).lower():
        raise ValueError("[伪托史实红线失败] eebo_pseudo_agrippa_1655_a26563 必须显式标注 Pseudo-Agrippa！")

    figures = json.loads((GEO_DIR / "figures_16.json").read_text(encoding="utf-8"))
    houses = json.loads((GEO_DIR / "houses_12.json").read_text(encoding="utf-8"))
    rules = json.loads((GEO_DIR / "figure_in_house_rules_192.json").read_text(encoding="utf-8"))
    triads = json.loads((GEO_DIR / "court_triads_128.json").read_text(encoding="utf-8"))

    validate_json_schema(figures, SCHEMA_DIR / "geomancy_figures_16.schema.json", "figures_16.json")
    validate_json_schema(rules, SCHEMA_DIR / "geomancy_rules_192.schema.json", "figure_in_house_rules_192.json")
    validate_json_schema(triads, SCHEMA_DIR / "geomancy_court_triad_128.schema.json", "court_triads_128.json")

    if len(houses) != 16 or [h["house_number"] for h in houses] != list(range(1, 17)):
        raise ValueError("[houses_12.json 必须包含 1..12 宫 + 13..16 法庭位共 16 行]")

    # Verify 16 unique bit_codes, 8 even judges, and 100% alignment with GEOMANCY_16_ROWS
    bit_codes: set[str] = set()
    even_judges = 0
    for f in figures:
        slug = f["figure_id"].split(":", 1)[1]
        if slug not in GEOMANCY_16_ROWS:
            raise ValueError(f"[卦象缺失于 GEOMANCY_16_ROWS] {slug}")
        if tuple(f["rows_fire_air_water_earth"]) != GEOMANCY_16_ROWS[slug]:
            raise ValueError(f"[四行编码漂移] {slug}: {f['rows_fire_air_water_earth']} != {GEOMANCY_16_ROWS[slug]}")
        psum = sum(f["rows_fire_air_water_earth"])
        if f["point_sum"] != psum or f["can_be_judge"] != (psum % 2 == 0):
            raise ValueError(f"[奇偶守恒错误] {slug}")
        if f["can_be_judge"]:
            even_judges += 1
        if "pseudo-agrippa" not in f["historical_note"].lower():
            raise ValueError(f"[伪托史实缺失] {slug} historical_note 未标注 Pseudo-Agrippa")
        if f["witness_id"] == "eebo_agrippa_1651_a26565":
            raise ValueError(f"[见证本混标拦截] {slug} 严禁归入 1533 真本 eebo_agrippa_1651_a26565")
        bit_codes.add(f["bit_code"])
    if len(bit_codes) != 16 or even_judges != 8:
        raise ValueError(f"[16 卦象数学守恒失败] unique_bits={len(bit_codes)}, even_judges={even_judges}")
    elem_counts = Counter(f["element"] for f in figures)
    if elem_counts != {"fire": 4, "air": 4, "water": 4, "earth": 4}:
        raise ValueError(f"[16 卦四元素 4×4 守恒失败] {dict(elem_counts)}")
    motion_counts = Counter(f["motion_quality"] for f in figures)
    if motion_counts["entering"] != 6 or motion_counts["exiting"] != 6:
        raise ValueError(f"[16 卦进出对称守恒失败] {dict(motion_counts)}")
    for f in figures:
        rows_f = f["rows_fire_air_water_earth"]
        if rows_f == rows_f[::-1] and f["motion_quality"] in ("entering", "exiting"):
            raise ValueError(f"[上下对称卦禁止标为单向进出] {f['figure_id']} -> {f['motion_quality']}")
        if f["figure_id"] == "geomancy:populus" and f["zodiac_sign"] != "Aquarius":
            raise ValueError(f"[Gerard A26564 黄道校勘失败] Populus 应为 Aquarius，当前: {f['zodiac_sign']}")

    # Verify 192 unique (figure_id, house_number) rules and non-duplicate summaries
    rule_pairs = {(r["figure_id"], r["house_number"]) for r in rules}
    if len(rule_pairs) != 192:
        raise ValueError(f"[192 规则覆盖不全] unique_pairs={len(rule_pairs)}")
    if len({r["judgment_summary_en"] for r in rules}) != 192 or len({r["judgment_summary_zh"] for r in rules}) != 192:
        raise ValueError("[192 规则存在模板复制重复断语]")

    banned_en_re = re.compile(r"(governs\b.*\bwith\b|intensifies\b.*\bvia\b)", re.IGNORECASE)
    banned_zh_re = re.compile(r"显“.*”之征，宜顺势裁度。")
    en_sub_counts: Counter[str] = Counter()
    zh_sub_counts: Counter[str] = Counter()
    for r in rules:
        en_s = r["judgment_summary_en"]
        zh_s = r["judgment_summary_zh"]
        if banned_en_re.search(en_s):
            raise ValueError(f"[反模板门禁拦截] 英文断语命中机械拼装模式: {r['locator']}")
        if banned_zh_re.search(zh_s):
            raise ValueError(f"[反模板门禁拦截] 中文断语命中机械拼装模式: {r['locator']}")
        for sub in {en_s[i : i + 40] for i in range(max(0, len(en_s) - 39))}:
            en_sub_counts[sub] += 1
        for sub in {zh_s[i : i + 16] for i in range(max(0, len(zh_s) - 15))}:
            zh_sub_counts[sub] += 1
    bad_en = [s for s, c in en_sub_counts.items() if c > 2]
    bad_zh = [s for s, c in zh_sub_counts.items() if c > 2]
    if bad_en or bad_zh:
        raise ValueError(
            f"[反模板门禁拦截] 跨行重复子串超限(>2): en_40_violations={len(bad_en)}, zh_16_violations={len(bad_zh)}"
        )

    # Verify 128 GF(2)^4 Court Triads (64 even_pair + 64 odd_pair)
    if len(triads) != 128:
        raise ValueError(f"[128 法庭三联断语数量错误] expected 128, got {len(triads)}")
    seen_w_pairs: set[tuple[str, str]] = set()
    parity_counts: Counter[str] = Counter()
    for t in triads:
        rw_slug = t["right_witness_id"].split(":", 1)[1]
        lw_slug = t["left_witness_id"].split(":", 1)[1]
        j_slug = t["judge_figure_id"].split(":", 1)[1]
        if rw_slug not in GEOMANCY_16_ROWS or lw_slug not in GEOMANCY_16_ROWS or j_slug not in GEOMANCY_16_ROWS:
            raise ValueError(f"[未知卦象 ID] {t['triad_id']}")
        rw_rows = GEOMANCY_16_ROWS[rw_slug]
        lw_rows = GEOMANCY_16_ROWS[lw_slug]
        expected_j_rows = _add_rows(rw_rows, lw_rows)
        if sum(expected_j_rows) % 2 != 0:
            raise ValueError(f"[GF(2)^4 奇偶性违背] {t['triad_id']} -> {expected_j_rows}")
        expected_j_slug = ROWS_TO_SLUG[expected_j_rows]
        if j_slug != expected_j_slug:
            raise ValueError(f"[GF(2)^4 裁判官不守恒] {t['triad_id']}: expected geomancy:{expected_j_slug}, got {t['judge_figure_id']}")
        rw_even = (sum(rw_rows) % 2 == 0)
        lw_even = (sum(lw_rows) % 2 == 0)
        if rw_even != lw_even:
            raise ValueError(f"[非法奇偶混配证人] {t['triad_id']} (裁判官必须为偶数点，左右证人必同奇或同偶)")
        expected_cls = "even_pair" if rw_even else "odd_pair"
        if t["witness_parity_class"] != expected_cls:
            raise ValueError(f"[witness_parity_class 错误] {t['triad_id']}: expected {expected_cls}, got {t['witness_parity_class']}")
        if (rw_slug == lw_slug) != (j_slug == "populus"):
            raise ValueError(f"[同证归众民定理违背] {t['triad_id']}: rw={rw_slug}, lw={lw_slug}, judge={j_slug}")
        wp = (t["right_witness_id"], t["left_witness_id"])
        if wp in seen_w_pairs:
            raise ValueError(f"[重复证人对] {wp}")
        seen_w_pairs.add(wp)
        parity_counts[t["witness_parity_class"]] += 1
    if len(seen_w_pairs) != 128 or parity_counts != {"even_pair": 64, "odd_pair": 64}:
        raise ValueError(f"[128 证人组合覆盖异常] unique={len(seen_w_pairs)}, parity={dict(parity_counts)}")
    verify_semantic_skeleton(
        [(t["triad_synthesis_en"], t["triad_synthesis_zh"]) for t in triads],
        "geomancy_court_triads_128",
    )

    conn = sqlite3.connect(sqlite_path)
    cur = conn.cursor()
    cur.execute("PRAGMA foreign_keys = ON;")
    sync_witnesses_if_missing(cur, witnesses)

    cur.execute(
        "INSERT OR IGNORE INTO traditions VALUES (?, ?, ?, ?)",
        (
            "medieval_geomancy",
            "Medieval & Renaissance Geomancy (16 Figures, Shield & House Charts)",
            "12th-17th c.",
            "la/en/fr",
        ),
    )

    cur.executescript(
        """
        DROP TABLE IF EXISTS geomancy_court_triads_128;
        DROP TABLE IF EXISTS geomancy_figure_in_house_rules;
        DROP TABLE IF EXISTS geomancy_house_significations;
        DROP TABLE IF EXISTS geomancy_figures_16;

        CREATE TABLE geomancy_figures_16 (
            figure_id TEXT PRIMARY KEY,
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'medieval_geomancy'),
            latin_name TEXT NOT NULL UNIQUE,
            english_name TEXT NOT NULL,
            chinese_name TEXT NOT NULL,
            rows_json TEXT NOT NULL,
            bit_code TEXT NOT NULL UNIQUE,
            point_sum INTEGER NOT NULL CHECK (point_sum BETWEEN 4 AND 8),
            can_be_judge INTEGER NOT NULL CHECK (can_be_judge IN (0, 1)),
            element TEXT NOT NULL CHECK (element IN ('fire', 'air', 'water', 'earth')),
            planet TEXT NOT NULL,
            zodiac_sign TEXT NOT NULL,
            motion_quality TEXT NOT NULL,
            auspiciousness TEXT NOT NULL,
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            secondary_witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            locator TEXT NOT NULL,
            historical_note TEXT NOT NULL,
            FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
        );

        CREATE TABLE geomancy_house_significations (
            house_number INTEGER PRIMARY KEY CHECK (house_number BETWEEN 1 AND 16),
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'medieval_geomancy'),
            position_type TEXT NOT NULL CHECK (position_type IN ('house', 'court')),
            latin_name TEXT NOT NULL,
            english_name TEXT NOT NULL,
            chinese_name TEXT NOT NULL,
            angularity TEXT NOT NULL,
            significations_en TEXT NOT NULL,
            significations_zh TEXT NOT NULL,
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            locator TEXT NOT NULL,
            FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
        );

        CREATE TABLE geomancy_figure_in_house_rules (
            figure_id TEXT NOT NULL REFERENCES geomancy_figures_16(figure_id),
            house_number INTEGER NOT NULL CHECK (house_number BETWEEN 1 AND 12) REFERENCES geomancy_house_significations(house_number),
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'medieval_geomancy'),
            judgment_summary_en TEXT NOT NULL,
            judgment_summary_zh TEXT NOT NULL,
            dignity_polarity TEXT NOT NULL CHECK (dignity_polarity IN ('favorable', 'unfavorable', 'mixed', 'neutral')),
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            locator TEXT NOT NULL,
            PRIMARY KEY (figure_id, house_number),
            FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
        );

        CREATE TABLE geomancy_court_triads_128 (
            triad_id TEXT PRIMARY KEY,
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'medieval_geomancy') REFERENCES traditions(tradition_id),
            right_witness_id TEXT NOT NULL REFERENCES geomancy_figures_16(figure_id),
            left_witness_id TEXT NOT NULL REFERENCES geomancy_figures_16(figure_id),
            judge_figure_id TEXT NOT NULL REFERENCES geomancy_figures_16(figure_id),
            witness_parity_class TEXT NOT NULL CHECK (witness_parity_class IN ('even_pair', 'odd_pair')),
            elemental_relation TEXT NOT NULL,
            perfection_verdict TEXT NOT NULL CHECK (perfection_verdict IN ('favorable', 'unfavorable', 'delayed_favorable', 'contested_mixed')),
            triad_synthesis_en TEXT NOT NULL,
            triad_synthesis_zh TEXT NOT NULL,
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            secondary_witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            locator TEXT NOT NULL,
            UNIQUE (right_witness_id, left_witness_id)
        );
        """
    )

    for f in figures:
        cur.execute(
            "INSERT INTO geomancy_figures_16 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                f["figure_id"],
                "medieval_geomancy",
                f["latin_name"],
                f["english_name"],
                f["chinese_name"],
                json.dumps(f["rows_fire_air_water_earth"]),
                f["bit_code"],
                f["point_sum"],
                1 if f["can_be_judge"] else 0,
                f["element"],
                f["planet"],
                f["zodiac_sign"],
                f["motion_quality"],
                f["auspiciousness"],
                f["witness_id"],
                f["secondary_witness_id"],
                f["locator"],
                f["historical_note"],
            ),
        )

    for h in houses:
        cur.execute(
            "INSERT INTO geomancy_house_significations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                h["house_number"],
                "medieval_geomancy",
                h["position_type"],
                h["latin_name"],
                h["english_name"],
                h["chinese_name"],
                h["angularity"],
                h["significations_en"],
                h["significations_zh"],
                h["witness_id"],
                h["locator"],
            ),
        )

    for r in rules:
        cur.execute(
            "INSERT INTO geomancy_figure_in_house_rules VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                r["figure_id"],
                r["house_number"],
                "medieval_geomancy",
                r["judgment_summary_en"],
                r["judgment_summary_zh"],
                r["dignity_polarity"],
                r["witness_id"],
                r["locator"],
            ),
        )

    for t in triads:
        cur.execute(
            "INSERT INTO geomancy_court_triads_128 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                t["triad_id"],
                "medieval_geomancy",
                t["right_witness_id"],
                t["left_witness_id"],
                t["judge_figure_id"],
                t["witness_parity_class"],
                t["elemental_relation"],
                t["perfection_verdict"],
                t["triad_synthesis_en"],
                t["triad_synthesis_zh"],
                t["witness_id"],
                t["secondary_witness_id"],
                t["locator"],
            ),
        )

    fk_errors = cur.execute("PRAGMA foreign_key_check;").fetchall()
    if fk_errors:
        raise RuntimeError(f"geomancy_* 外键完整性检查失败: {fk_errors[:5]}")

    cur.executemany(
        "INSERT OR REPLACE INTO build_metadata VALUES (?, ?)",
        [
            ("geomancy_figures_count", str(len(figures))),
            ("geomancy_houses_count", str(len(houses))),
            ("geomancy_rules_count", str(len(rules))),
            ("geomancy_court_triads_count", str(len(triads))),
        ],
    )
    conn.commit()
    conn.close()
    return {"figures": len(figures), "houses": len(houses), "rules": len(rules), "court_triads": len(triads)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit & compile Medieval Geomancy extension into dist/canon.sqlite")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    args = parser.parse_args()
    stats = compile_geomancy_to_sqlite(args.sqlite)
    print(
        f"[PASS] 中世纪土占术扩展审计与入库完成: figures={stats['figures']}, "
        f"houses_court={stats['houses']}, rules={stats['rules']}, court_triads={stats['court_triads']}"
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[GEOMANCY AUDIT FAILED] {exc}", file=sys.stderr)
        sys.exit(1)
