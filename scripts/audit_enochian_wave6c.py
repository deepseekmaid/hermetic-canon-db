"""Wave 6C 以诺深化审计与入库脚本：物化瞭望塔 400 实体双谱系硬隔离表、Sloane MS 3189《神言之书》49 叶结构化目录与 91 总督托勒密地理映射伴随表。"""
from collections import Counter
import argparse, json, re, sqlite3, sys
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp_server.engines.extract_watchtower_hierarchy import materialize_watchtower_hierarchy_400

ENO_DIR = ROOT / "traditions" / "dee_enochian_1580s"
SCHEMA_DIR = ROOT / "schema"
WITNESSES_PATH = ROOT / "sources" / "witnesses.json"
DEFAULT_SQLITE = ROOT / "dist" / "canon.sqlite"

WT_SCHEMA_PATH = SCHEMA_DIR / "enochian_watchtower_hierarchy.schema.json"
LOAGAETH_SCHEMA_PATH = SCHEMA_DIR / "enochian_loagaeth_leaf.schema.json"
GOV_GEO_SCHEMA_PATH = SCHEMA_DIR / "enochian_governor_geography_91.schema.json"

LOAGAETH_PATH = ENO_DIR / "loagaeth_leaves_49.json"
GOV_GEO_PATH = ENO_DIR / "governor_geography_91.json"

SALT_RE = re.compile(r"§\d+|#\d+·TM|\)#\d+|#\d+|\b[a-zA-Z’']{2,}/[a-zA-Z’']{2,}\b")


def _skel(txt: str, collapse: bool) -> str:
    t = re.sub(r"«[^»]*»|「[^」]*」", " ", txt)
    t = re.sub(r"\d+", " ", t)
    return re.sub(r"\s+", " ", t).strip() if collapse else t


def enforce_prose_skeleton(label: str, pairs: list[tuple[str, str]]) -> None:
    for idx, (es, zs) in enumerate(pairs):
        if SALT_RE.search(es) or SALT_RE.search(zs):
            raise ValueError(f"[反注水门禁拦截] {label} row#{idx} 含人工编号盐或斜杠词对: {es[:60]!r} / {zs[:40]!r}")
    tail7: Counter[str] = Counter()
    for _es, zs in pairs:
        hz = "".join(ch for ch in zs if "\u4e00" <= ch <= "\u9fff")
        if len(hz) >= 7:
            tail7[hz[-7:]] += 1
    if any(v > 3 for v in tail7.values()):
        raise ValueError(f"[反模板句尾拦截] {label} 中文末尾 7 汉字重复 > 3")
    for col_sp in (False, True):
        ec: Counter[str] = Counter()
        zc: Counter[str] = Counter()
        for es_raw, zs_raw in pairs:
            es = _skel(es_raw, col_sp)
            zs = _skel(zs_raw, col_sp)
            for sb in {es[i : i + 38] for i in range(max(0, len(es) - 37))}:
                ec[sb] += 1
            for sb in {zs[i : i + 14] for i in range(max(0, len(zs) - 13))}:
                zc[sb] += 1
        bad_e = [k for k, v in ec.items() if v > 2]
        bad_z = [k for k, v in zc.items() if v > 2]
        if bad_e or bad_z:
            raise ValueError(f"[反模板骨架拦截] {label} (collapse={col_sp}) EN38={bad_e[:3]} ZH14={bad_z[:3]}")


def _validate_schema(data: object, schema_path: Path, label: str) -> None:
    errs = sorted(
        Draft202012Validator(json.loads(schema_path.read_text(encoding="utf-8")), format_checker=FormatChecker()).iter_errors(data),
        key=lambda e: list(e.path),
    )
    if errs:
        raise ValueError(f"{label} Schema 校验失败:\n" + "\n".join(f"  - {list(e.path)}: {e.message}" for e in errs[:10]))


def audit_and_write(sqlite_path: Path, strict_canon: bool = False) -> dict:
    witness_ids = {w["witness_id"] for w in json.loads(WITNESSES_PATH.read_text(encoding="utf-8"))}

    # 1. Deterministically derive & schema-validate all 400 Watchtower hierarchy entities
    wt_rows = materialize_watchtower_hierarchy_400(sqlite_path)
    _validate_schema(wt_rows, WT_SCHEMA_PATH, "Watchtower 400-Entity Hierarchy")
    if len(wt_rows) != 400:
        raise ValueError(f"[瞭望塔实体数错误] 期望 400 行，实际 {len(wt_rows)}")
    for r in wt_rows:
        if r["lineage_provenance"] != "dee_kelley_1584_manuscript":
            raise ValueError(f"[谱系混标拦截] {r['entity_key']} lineage_provenance={r['lineage_provenance']!r}")
        if r["witness_id"] not in witness_ids:
            raise ValueError(f"[孤儿文献] {r['entity_key']} -> {r['witness_id']}")

    # 2. Load & audit Sloane MS 3189 Loagaeth 49-leaf catalog (zero fabricated 49x49 letter arrays)
    loagaeth_rows = json.loads(LOAGAETH_PATH.read_text(encoding="utf-8"))
    _validate_schema(loagaeth_rows, LOAGAETH_SCHEMA_PATH, "Loagaeth 49 Leaves")
    enforce_prose_skeleton(
        "enochian_loagaeth_leaves",
        [(r["scholarly_note_en"], r["scholarly_note_zh"]) for r in loagaeth_rows],
    )
    if [r["leaf_number"] for r in sorted(loagaeth_rows, key=lambda x: x["leaf_number"])] != list(range(1, 50)):
        raise ValueError("[Loagaeth 叶号缺失] leaf_number 必须严格覆盖 1..49")
    for r in loagaeth_rows:
        if r["witness_id"] not in witness_ids:
            raise ValueError(f"[孤儿文献] Loagaeth leaf#{r['leaf_number']} -> {r['witness_id']}")
        if r["transcription_completeness"] != "catalog_and_incipit_verified":
            raise ValueError(f"[伪造转写拦截] Loagaeth leaf#{r['leaf_number']} completeness={r['transcription_completeness']!r}")

    # 3. Load & audit 91 Governor Ptolemaic Geography companion rows
    gov_geo_rows = json.loads(GOV_GEO_PATH.read_text(encoding="utf-8"))
    _validate_schema(gov_geo_rows, GOV_GEO_SCHEMA_PATH, "91 Governor Ptolemaic Geography")
    enforce_prose_skeleton(
        "enochian_governor_geography_91",
        [(r["philological_note_en"], r["philological_note_zh"]) for r in gov_geo_rows],
    )
    for r in gov_geo_rows:
        if r["witness_id"] not in witness_ids:
            raise ValueError(f"[孤儿文献] GovernorGeo#{r['governor_number']} -> {r['witness_id']}")
        if r["toponym_status"] == "dee_angelic_chorographic_unmapped":
            if r["approx_lat"] is not None or r["approx_lon"] is not None:
                raise ValueError(f"[伪造坐标拦截] 未映射天使语地名 #{r['governor_number']} ({r['manuscript_region']}) 严禁编造经纬度")
        else:
            if r["approx_lat"] is None or r["approx_lon"] is None:
                raise ValueError(f"[坐标缺失] 已映射托勒密行省 #{r['governor_number']} 缺少中心点经纬度")

    conn = sqlite3.connect(sqlite_path)
    try:
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys = ON;")

        # Verify frozen 11-column enochian_governors table schema has zero drift
        gov_cols = cur.execute("PRAGMA table_info(enochian_governors)").fetchall()
        if len(gov_cols) != 11:
            raise RuntimeError(f"[冻结表漂移拦截] enochian_governors 必须严守 11 列，实际 {len(gov_cols)} 列")
        present_govs = {
            row[0]: (row[1], row[2], row[3])
            for row in cur.execute("SELECT governor_number, name, aethyr_number, earth_region FROM enochian_governors").fetchall()
        }
        if strict_canon and len(present_govs) != 91:
            raise ValueError(f"[严格门禁拦截] enochian_governors 期望 91 行，实际 {len(present_govs)} 行")

        cur.executescript("""
            DROP TABLE IF EXISTS enochian_governor_geography_91;
            DROP TABLE IF EXISTS enochian_loagaeth_leaves;
            DROP TABLE IF EXISTS enochian_watchtower_hierarchy;

            CREATE TABLE enochian_watchtower_hierarchy (
                entity_key TEXT PRIMARY KEY,
                tradition_id TEXT NOT NULL CHECK (tradition_id = 'dee_enochian_1580s'),
                recension_id TEXT NOT NULL CHECK (recension_id IN ('1584_original', '1587_raphael_recensed')),
                tower TEXT NOT NULL CHECK (tower IN ('air', 'water', 'earth', 'fire')),
                quadrant_id TEXT CHECK (quadrant_id IN ('TL', 'TR', 'BL', 'BR') OR quadrant_id IS NULL),
                hierarchy_tier TEXT NOT NULL CHECK (hierarchy_tier IN (
                    'three_holy_names', 'great_king', 'six_seniors',
                    'calvary_cross_calling', 'calvary_cross_commanding',
                    'kerubic_angel', 'servient_angel'
                )),
                role_slot TEXT NOT NULL,
                canonical_name TEXT NOT NULL,
                ruling_union_prefix TEXT,
                prefixed_name TEXT,
                coords_json TEXT NOT NULL,
                touches_1587_patch INTEGER NOT NULL CHECK (touches_1587_patch IN (0, 1)),
                lineage_provenance TEXT NOT NULL CHECK (lineage_provenance = 'dee_kelley_1584_manuscript'),
                post_1888_synthesis_note TEXT,
                witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
                locator TEXT NOT NULL,
                FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
            );

            CREATE TABLE enochian_loagaeth_leaves (
                leaf_number INTEGER PRIMARY KEY CHECK (leaf_number BETWEEN 1 AND 49),
                tradition_id TEXT NOT NULL CHECK (tradition_id = 'dee_enochian_1580s'),
                folio_range TEXT NOT NULL UNIQUE,
                recto_table_id TEXT NOT NULL,
                verso_table_id TEXT NOT NULL,
                layout_structure TEXT NOT NULL CHECK (layout_structure IN (
                    'latin_oration_preface',
                    '49x49_recto_verso',
                    '49x49_recto_circular_verso',
                    'circular_wheel_diagram',
                    '49x49_undivided_liber_mysteriis_sextus'
                )),
                grid_dimensions TEXT NOT NULL,
                reception_date_1583 TEXT NOT NULL,
                sloane_3188_diary_locus TEXT NOT NULL,
                attested_incipit_or_rubric TEXT NOT NULL,
                transcription_completeness TEXT NOT NULL CHECK (transcription_completeness = 'catalog_and_incipit_verified'),
                scholarly_note_en TEXT NOT NULL,
                scholarly_note_zh TEXT NOT NULL,
                witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
                locator TEXT NOT NULL,
                FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
            );

            CREATE TABLE enochian_governor_geography_91 (
                governor_number INTEGER PRIMARY KEY CHECK (governor_number BETWEEN 1 AND 91),
                tradition_id TEXT NOT NULL CHECK (tradition_id = 'dee_enochian_1580s'),
                governor_name TEXT NOT NULL,
                aethyr_number INTEGER NOT NULL CHECK (aethyr_number BETWEEN 1 AND 30),
                manuscript_region TEXT NOT NULL,
                toponym_status TEXT NOT NULL CHECK (toponym_status IN (
                    'ptolemaic_classical_attested',
                    'ptolemaic_renaissance_orthographic_variant',
                    'dee_angelic_chorographic_unmapped'
                )),
                ptolemaic_province_latin TEXT NOT NULL,
                ptolemy_book_ref TEXT NOT NULL,
                modern_region_equiv TEXT NOT NULL,
                approx_lat REAL CHECK (approx_lat IS NULL OR (approx_lat >= -90.0 AND approx_lat <= 90.0)),
                approx_lon REAL CHECK (approx_lon IS NULL OR (approx_lon >= -180.0 AND approx_lon <= 180.0)),
                philological_note_en TEXT NOT NULL,
                philological_note_zh TEXT NOT NULL,
                witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
                locator TEXT NOT NULL,
                FOREIGN KEY (governor_number) REFERENCES enochian_governors(governor_number),
                FOREIGN KEY (aethyr_number) REFERENCES enochian_aethyrs(aethyr_number),
                FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
            );
        """)

        for r in wt_rows:
            cur.execute(
                "INSERT INTO enochian_watchtower_hierarchy VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    r["entity_key"], r["tradition_id"], r["recension_id"], r["tower"], r["quadrant_id"],
                    r["hierarchy_tier"], r["role_slot"], r["canonical_name"], r["ruling_union_prefix"],
                    r["prefixed_name"], r["coords_json"], r["touches_1587_patch"], r["lineage_provenance"],
                    r["post_1888_synthesis_note"], r["witness_id"], r["locator"],
                ),
            )

        for r in loagaeth_rows:
            cur.execute(
                "INSERT INTO enochian_loagaeth_leaves VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    r["leaf_number"], r["tradition_id"], r["folio_range"], r["recto_table_id"], r["verso_table_id"],
                    r["layout_structure"], r["grid_dimensions"], r["reception_date_1583"], r["sloane_3188_diary_locus"],
                    r["attested_incipit_or_rubric"], r["transcription_completeness"], r["scholarly_note_en"],
                    r["scholarly_note_zh"], r["witness_id"], r["locator"],
                ),
            )

        geo_inserted = 0
        for r in gov_geo_rows:
            gnum = r["governor_number"]
            if gnum not in present_govs:
                if strict_canon:
                    raise ValueError(f"[总督外键缺失] governor_number={gnum}")
                continue
            g_name, g_aeth, g_reg = present_govs[gnum]
            if g_name != r["governor_name"] or g_aeth != r["aethyr_number"]:
                raise ValueError(f"[总督主从表不一致] #{gnum}: DB=({g_name},{g_aeth}) vs Geo=({r['governor_name']},{r['aethyr_number']})")
            if len(present_govs) == 91 and g_reg != r["manuscript_region"]:
                raise ValueError(f"[总督原稿辖区漂移] #{gnum}: DB={g_reg!r} vs Geo={r['manuscript_region']!r}")
            cur.execute(
                "INSERT INTO enochian_governor_geography_91 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    gnum, r["tradition_id"], r["governor_name"], r["aethyr_number"], r["manuscript_region"],
                    r["toponym_status"], r["ptolemaic_province_latin"], r["ptolemy_book_ref"], r["modern_region_equiv"],
                    r["approx_lat"], r["approx_lon"], r["philological_note_en"], r["philological_note_zh"],
                    r["witness_id"], r["locator"],
                ),
            )
            geo_inserted += 1

        if (fk_err := cur.execute("PRAGMA foreign_key_check;").fetchall()):
            raise RuntimeError(f"[外键完整性失败] {fk_err}")

        cur.executemany("INSERT OR REPLACE INTO build_metadata VALUES (?, ?)", [
            ("enochian_watchtower_hierarchy_count", str(len(wt_rows))),
            ("enochian_loagaeth_leaves_count", str(len(loagaeth_rows))),
            ("enochian_governor_geography_count", str(geo_inserted)),
        ])
        conn.commit()
    finally:
        conn.close()

    print(
        f"[PASS] Wave 6C 以诺三表写入成功: watchtower_hierarchy={len(wt_rows)} (双版×4塔×50实体, 1584/1888硬隔离), "
        f"loagaeth_leaves={len(loagaeth_rows)} (fol. 2r-50v 诚实目录), governor_geography_91={geo_inserted} (托勒密映射)。"
    )
    return {"watchtower_hierarchy": len(wt_rows), "loagaeth_leaves": len(loagaeth_rows), "governor_geography_91": geo_inserted}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--strict-canon", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        loag = json.loads(LOAGAETH_PATH.read_text(encoding="utf-8"))
        geo = json.loads(GOV_GEO_PATH.read_text(encoding="utf-8"))
        _validate_schema(loag, LOAGAETH_SCHEMA_PATH, "Loagaeth 49 Leaves")
        _validate_schema(geo, GOV_GEO_SCHEMA_PATH, "91 Governor Ptolemaic Geography")
        enforce_prose_skeleton("enochian_loagaeth_leaves", [(r["scholarly_note_en"], r["scholarly_note_zh"]) for r in loag])
        enforce_prose_skeleton("enochian_governor_geography_91", [(r["philological_note_en"], r["philological_note_zh"]) for r in geo])
        print("[PASS] audit_enochian_wave6c 自检通过 (49 Loagaeth + 91 Governor Geography)")
        return
    audit_and_write(args.sqlite, strict_canon=args.strict_canon)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[ENOCHIAN WAVE 6C AUDIT FAILED] {exc}", file=sys.stderr)
        sys.exit(1)
