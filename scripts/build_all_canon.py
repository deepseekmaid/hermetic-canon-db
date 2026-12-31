"""Hermetic Canon 全量构建总控流水线（v6.0.0 / 3.0.0）：支持 9 体系 / 68 核心表与 Wave 1/2/3/5A/5B/5C/6B/6C/6D 认证门禁。"""
import argparse, json, sqlite3, subprocess, sys
from pathlib import Path

ROOT, SCRIPTS, SQLITE_PATH, DEFAULT_CACHE = Path(__file__).resolve().parent.parent, Path(__file__).resolve().parent, Path(__file__).resolve().parent.parent / "dist" / "canon.sqlite", Path(__file__).resolve().parent.parent / "upstream_cache"

def run_step(title: str, args: list[str]):
    print(f"\n=== {title} ===")
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)

def final_sqlite_verification(sqlite_path: Path):
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        if conn.execute("PRAGMA integrity_check;").fetchone()[0] != "ok": raise RuntimeError("integrity_check 失败")
        if (fk := conn.execute("PRAGMA foreign_key_check;").fetchall()): raise RuntimeError(f"foreign_key_check 失败: {fk}")
        core_tables = [
            "witnesses", "traditions", "tradition_certifications",
            "agrippa_kameas", "agrippa_canonical_names", "agrippa_divine_scales", "agrippa_mystic_alphabet_concordance",
            "agrippa_natural_correspondences", "agrippa_planetary_seals_and_characters",
            "lunar_mansions", "picatrix_decans", "behenian_fixed_stars",
            "picatrix_planetary_images", "picatrix_planetary_petitions", "behenian_hermes_latin_concordance",
            "hebrew_verses", "hebrew_verse_gematria", "hebrew_word_gematria",
            "old_norse_lexicon", "old_norse_rune_poems", "old_norse_runic_inscriptions",
            "solomon_pentacles", "solomon_pentacle_verses", "solomon_book1_chapters", "solomon_book1_chapter_verses", "solomon_book2_rituals", "solomon_book2_ritual_verses", "solomon_manuscript_variants",
            "enochian_alphabet", "enochian_tablet_of_union", "enochian_watchtower_cells", "enochian_recension_patches",
            "enochian_transcription_variants", "enochian_sigillum_dei", "enochian_aethyrs", "enochian_governors", "enochian_governor_paths",
            "enochian_angelic_keys", "enochian_key_words", "enochian_lexicon", "enochian_heptarchia_bonorum", "enochian_heptarchia_artifacts", "enochian_watchtower_hierarchy", "enochian_loagaeth_leaves", "enochian_governor_geography_91",
            "kabbalah_sefer_yetzirah_verses", "kabbalah_sephiroth_10", "kabbalah_tree_paths_22", "kabbalah_letter_correspondences", "kabbalah_shem_72_names", "kabbalah_231_gates",
            "geomancy_figures_16", "geomancy_house_significations", "geomancy_figure_in_house_rules", "geomancy_court_triads_128",
            "alchemy_lexicon_entries", "alchemy_symbols_123", "alchemy_operations_12", "alchemy_emlap_catalog",
            "alchemy_decknamen_concordance", "alchemy_atalanta_emblems_50",
            "pgm_papyri_texts", "pgm_voces_magicae", "pgm_schemata_templates", "pgm_charakteres_catalog",
            "pgm_homeromanteion_216", "pgm_coptic_magical_texts",
            "build_metadata",
        ]
        for tbl in core_tables:
            print(f"  {tbl:<36} : {conn.execute(f'SELECT COUNT(*) FROM {tbl}').fetchone()[0]:>6} rows")
        print(f"[PASS] dist/canon.sqlite 全表完整性与外键一致性终审通过（{len(core_tables)} 张核心表）。")
    finally:
        conn.close()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke-test", action="store_true"); parser.add_argument("--clean-smoke", action="store_true"); parser.add_argument("--fetch-upstream", action="store_true"); parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--strict-canon", action="store_true"); parser.add_argument("--strict-traditions", nargs="+"); parser.add_argument("--min-tier", choices=["partial_verified", "verified_canon"], default="verified_canon")
    parser.add_argument("--morphhb-dir", type=Path); parser.add_argument("--morphhb-books", nargs="+", default=["Ps", "Gen", "Exod", "Deut", "Isa", "Ezek", "Dan", "Song"]); parser.add_argument("--all-books", action="store_true")
    parser.add_argument("--zoega-json", type=Path); parser.add_argument("--zoega-dir", type=Path)
    parser.add_argument("--picatrix-details-json", type=Path); parser.add_argument("--solomon-pentacles-json", type=Path)
    parser.add_argument("--enochian-tsv-dir", type=Path); parser.add_argument("--governors-tsv", type=Path); parser.add_argument("--sigillum-json", type=Path)
    parser.add_argument("--with-visual-qa", action="store_true")
    args = parser.parse_args()
    if args.smoke_test and args.strict_canon: raise SystemExit("--smoke-test 与 --strict-canon 互斥")
    morphhb_dir, zoega_json, zoega_dir = args.morphhb_dir, args.zoega_json, args.zoega_dir
    if args.fetch_upstream:
        run_step("0/11 自动拉取上游全量语料", [str(SCRIPTS / "fetch_upstream_corpora.py"), "--cache-dir", str(args.cache_dir)])
        manifest = json.loads((args.cache_dir / "fetch_manifest.json").read_text(encoding="utf-8"))
        morphhb_dir, zoega_json = Path(manifest["corpora"]["morphhb"]["wlc_dir"]), Path(manifest["corpora"]["zoega"]["zoega_json"])
    strict_enochian = args.strict_canon or (args.strict_traditions and ("dee_enochian_1580s" in args.strict_traditions or "ALL" in [t.upper() for t in args.strict_traditions]))
    run_step("1/11 初始化基础文献源、阿格里帕 7 幻方与 Picatrix 28 月宿", [str(SCRIPTS / "init_canon_seeds.py"), *(["--seed-only"] if args.clean_smoke else [])])
    if args.picatrix_details_json: run_step("1b/11 合入 Picatrix MS BJ 793 详情", [str(SCRIPTS / "ingest_picatrix_manuscript.py"), "--details-json", str(args.picatrix_details_json)])
    wlc_jsonl = ROOT / "traditions" / "solomon_clavicula_1889" / "hebrew_verses_wlc.jsonl"
    zoega_jsonl = ROOT / "traditions" / "old_norse_runic" / "zoega_lexicon.jsonl"
    has_full_wlc = (not args.smoke_test and not args.clean_smoke) and wlc_jsonl.exists() and sum(1 for _ in wlc_jsonl.open(encoding="utf-8")) >= 2000
    has_full_zoega = (not args.smoke_test and not args.clean_smoke) and zoega_jsonl.exists() and sum(1 for _ in zoega_jsonl.open(encoding="utf-8")) >= 25000
    cached_morphhb = args.cache_dir / "morphhb" / "wlc"
    cached_zoega = args.cache_dir / "zoega" / "json" / "zoega.json"
    if not morphhb_dir and not has_full_wlc and not args.smoke_test and not args.clean_smoke and cached_morphhb.is_dir():
        morphhb_dir = cached_morphhb
    if not zoega_json and not zoega_dir and not has_full_zoega and not args.smoke_test and not args.clean_smoke and cached_zoega.is_file():
        zoega_json = cached_zoega
    if morphhb_dir:
        m_cmd = [str(SCRIPTS / "ingest_morphhb.py"), "--morphhb-dir", str(morphhb_dir)]
        m_cmd.append("--all-books") if (args.all_books or args.strict_canon) else m_cmd.extend(["--books", *args.morphhb_books])
        run_step("2/11 导入 morphhb WLC", m_cmd)
    elif has_full_wlc:
        print("\n=== 2/11 复用本地已入库全量 WLC 经文库（跳过冒烟覆写） ===")
    else: run_step("2/11 冒烟导入 morphhb", [str(SCRIPTS / "ingest_morphhb.py"), "--smoke-test"])
    if zoega_json: run_step("3/11 导入 Zoega JSON", [str(SCRIPTS / "ingest_zoega.py"), "--zoega-json", str(zoega_json)])
    elif zoega_dir: run_step("3/11 导入 Zoega Dir", [str(SCRIPTS / "ingest_zoega.py"), "--zoega-dir", str(zoega_dir)])
    elif has_full_zoega:
        print("\n=== 3/11 复用本地已入库全量 Zoëga 词典（跳过冒烟覆写） ===")
    else: run_step("3/11 冒烟导入 Zoega", [str(SCRIPTS / "ingest_zoega.py"), "--smoke-test"])
    run_step("4/11 注册 Mathers 1889 并确认所罗门护符", [str(SCRIPTS / "init_solomon_pentacles.py"), *([] if (morphhb_dir or has_full_wlc) else ["--with-smoke-verses"]), *(["--reset-base-6"] if args.clean_smoke else [])])
    if args.solomon_pentacles_json: run_step("4b/11 合入所罗门护符批次 JSON", [str(SCRIPTS / "ingest_solomon_pentacles.py"), "--pentacles-json", str(args.solomon_pentacles_json)])
    run_step("5/11 注册迪伊文献源并初始化以诺", [str(SCRIPTS / "init_enochian_seeds.py"), *(["--smoke-test"] if (args.smoke_test or (not strict_enochian and not args.enochian_tsv_dir and not args.sigillum_json)) else []), *(["--force"] if args.clean_smoke else [])])
    if args.enochian_tsv_dir: run_step("5b/11 导入以诺 4x13x12 TSV", [str(SCRIPTS / "ingest_enochian_tsv.py"), "--tsv-dir", str(args.enochian_tsv_dir), *(["--mark-verified"] if strict_enochian else [])])
    if args.sigillum_json: run_step("5c/11 导入真神之印 JSON", [str(SCRIPTS / "ingest_sigillum_dei.py"), "--sigillum-json", str(args.sigillum_json), *(["--mark-verified"] if strict_enochian else [])])
    gov_file = ROOT / "traditions" / "dee_enochian_1580s" / "aethyrs_governors.json"
    if args.governors_tsv or not (strict_enochian and gov_file.exists()):
        run_step("6/11 初始化 30 以太界与总督", [str(SCRIPTS / "init_enochian_governors.py"), *(["--from-tsv", str(args.governors_tsv), *(["--mark-verified"] if strict_enochian else [])] if args.governors_tsv else []), *(["--force"] if args.clean_smoke else [])])
    run_step("7/11 基础审计并生成 canon.sqlite", [str(SCRIPTS / "audit_and_build_sqlite.py")])
    run_step("8/11 所罗门护符与 Book II 仪轨审计并写库", [str(SCRIPTS / "audit_solomon_extension.py")])
    run_step("8b/11 预计算 WLC 希伯来 Gematria 索引", [str(SCRIPTS / "build_hebrew_gematria.py")])
    alch_jsonl = ROOT / "traditions" / "renaissance_alchemy" / "alchemy_lexicon_entries.jsonl"
    alch_cache_dir = args.cache_dir / "alchemical_dictionaries"
    has_full_alch = (not args.smoke_test and not args.clean_smoke) and alch_jsonl.exists() and sum(1 for _ in alch_jsonl.open(encoding="utf-8")) >= 10000
    has_alch_xml = (not args.smoke_test and not args.clean_smoke) and (alch_cache_dir / "Ruland.xml").is_file() and (alch_cache_dir / "Lexikon_Sommerhoff_Mayer2022_slighlyEdited2025-01-08.xml").is_file()
    alch_smoke = False
    if has_full_alch:
        print("\n=== 10e/11 复用本地已入库全量炼金术词典语料（Ruland 1612 + Sommerhoff 1701） ===")
    elif has_alch_xml:
        run_step("10e/11 导入 Ruland 1612 + Sommerhoff 1701 TEI-XML 全量词典", [str(SCRIPTS / "ingest_alchemy_dictionaries.py"), "--cache-dir", str(alch_cache_dir)])
    else:
        alch_smoke = True
        run_step("10e/11 冒烟导入炼金术核心词条集", [str(SCRIPTS / "ingest_alchemy_dictionaries.py"), "--smoke-test"])
    run_step("10f/11 Wave 5B 文艺复兴炼金术体系审计并写库", [str(SCRIPTS / "audit_alchemy_extension.py"), *(["--smoke-mode"] if (alch_smoke or args.smoke_test or args.clean_smoke) else [])])
    run_step("8c/11 阿格里帕神圣数梯、1533 拉丁物性表与 21 木刻本印/灵符审计并写库", [str(SCRIPTS / "audit_agrippa_extension.py")])
    run_step("8d/11 Picatrix 36 旬与 15 颗贝赫尼恒星审计并写库", [str(SCRIPTS / "audit_picatrix_extension.py")])
    run_step("8e/11 古诺尔斯四篇卢恩诗（77 节）与三时代铭文实证库审计并写库", [str(SCRIPTS / "audit_runic_extension.py")])
    run_step("9/11 以诺大表与真神之印审计并写库", [str(SCRIPTS / "audit_enochian_extension.py"), *(["--strict-canon"] if strict_enochian else [])])
    run_step("10/11 91 总督路径求解并写库", [str(SCRIPTS / "solve_and_audit_governors.py"), *(["--strict-canon"] if strict_enochian else [])])
    run_step("10b/11 Wave 3 以诺 48 钥/词典与《神秘七王论》审计并写库", [str(SCRIPTS / "audit_enochian_wave3.py"), "--write-sqlite"])
    run_step("10b2/11 Wave 6C 以诺 400 瞭望塔双谱系实体/Loagaeth 49 叶/91 总督托勒密地理审计并写库", [str(SCRIPTS / "audit_enochian_wave6c.py"), *(["--strict-canon"] if strict_enochian else [])])
    run_step(
        "10c/11 Wave 5A 古典卡巴拉体系审计并写库",
        [
            str(SCRIPTS / "audit_kabbalah_extension.py"),
            *(["--strict-canon"] if args.strict_canon else []),
            *(["--clean-smoke"] if args.clean_smoke else []),
        ],
    )
    run_step("10d/11 Wave 5A 中世纪土占术体系审计并写库", [str(SCRIPTS / "audit_geomancy_extension.py")])

    pgm_spells_json = ROOT / "traditions" / "pgm_ancient_papyri" / "papyri_texts_44.json"
    pgm_cache_dir = args.cache_dir / "idp_pgm_epidoc"
    if pgm_cache_dir.is_dir() and any(pgm_cache_dir.glob("TM_*.xml")) and not args.smoke_test and not args.clean_smoke:
        run_step("10g/11 导入 DCLP EpiDoc 希腊魔法纸莎草语料", [str(SCRIPTS / "ingest_pgm_epidoc.py"), "--cache-dir", str(pgm_cache_dir)])
    elif pgm_spells_json.is_file():
        print("\n=== 10g/11 复用本地已核校 PGM 语料集（traditions/pgm_ancient_papyri/*.json） ===")
    else:
        run_step("10g/11 生成内置已核校 PGM 语料集", [str(SCRIPTS / "ingest_pgm_epidoc.py"), "--smoke-test"])
    run_step("10h/11 Wave 5C/6B 希腊/科普特魔法纸莎草与荷马神谕 6 表审计并写库", [str(SCRIPTS / "audit_pgm_extension.py")])

    cert_cmd = [str(SCRIPTS / "certify_canon.py"), "--min-tier", args.min_tier]
    if args.strict_canon:
        cert_cmd.extend([
            "--strict-traditions", "ALL",
            "--require-exact-solomon-44", "--require-picatrix-latin-28",
            "--require-wave1-deepening", "--require-wave2-deepening", "--require-wave3-deepening",
            "--require-wave5a-deepening",
            "--require-wave5b-deepening",
            "--require-wave5c-deepening",
            "--require-wave6b-deepening",
            "--require-wave6c-deepening",
            "--require-wave6d-deepening",
        ])
    elif args.strict_traditions:
        cert_cmd.extend(["--strict-traditions", *args.strict_traditions])
    run_step("11/11 分体系认证表与门禁", cert_cmd)
    final_sqlite_verification(SQLITE_PATH)
    if args.with_visual_qa:
        run_step("12/12 轮廓化 SVG 渲染与无头视觉 QA 门禁", [str(SCRIPTS / "render_solomon_pentacle.py"), "--sqlite", str(SQLITE_PATH), "--entity-id", "all", "--outline-text", "--out-dir", str(ROOT / "dist" / "svg_outlined")])
        run_step("12b/12 真神之印轮廓化渲染", [str(SCRIPTS / "render_sigillum_dei_svg.py"), "--sqlite", str(SQLITE_PATH), "--outline-text", "--out-dir", str(ROOT / "dist" / "svg_outlined")])
        run_step("12c/12 自动化视觉 QA 门禁 (45 枚既有基线)", [str(SCRIPTS / "verify_visual_qa.py"), "--strict"])
        run_step("12d/12 15 颗贝赫尼恒星轮廓化渲染", [str(SCRIPTS / "render_behenian_star_svg.py"), "--sqlite", str(SQLITE_PATH), "--entity-id", "all", "--outline-text", "--out-dir", str(ROOT / "dist" / "svg_behenian")])
        behen_base = ROOT / "dist" / "visual_baselines" / "behenian_manifest_sha256.json"
        behen_qa_cmd = [str(SCRIPTS / "verify_visual_qa.py"), "--svg-dir", str(ROOT / "dist" / "svg_behenian"), "--expected-count", "15", "--baseline-path", str(behen_base), "--strict"]
        if not behen_base.exists():
            behen_qa_cmd.append("--update-baseline")
        run_step("12e/12 贝赫尼恒星视觉 QA 门禁 (15 枚)", behen_qa_cmd)
        run_step("12f/12 七王论 9 枚圣器轮廓化渲染", [str(SCRIPTS / "render_heptarchia_svg.py"), "--sqlite", str(SQLITE_PATH), "--entity-id", "all", "--outline-text", "--require-outline", "--out-dir", str(ROOT / "dist" / "svg_heptarchia")])
        hep_base = ROOT / "dist" / "visual_baselines" / "heptarchia_manifest_sha256.json"
        hep_qa_cmd = [str(SCRIPTS / "verify_visual_qa.py"), "--svg-dir", str(ROOT / "dist" / "svg_heptarchia"), "--expected-count", "9", "--baseline-path", str(hep_base), "--strict"]
        if not hep_base.exists():
            hep_qa_cmd.append("--update-baseline")
        run_step("12g/12 七王论圣器视觉 QA 门禁 (9 枚)", hep_qa_cmd)
        run_step("12h/12 古典卡巴拉 2 枚图版轮廓化渲染", [str(SCRIPTS / "render_kabbalah_svg.py"), "--sqlite", str(SQLITE_PATH), "--diagram", "all", "--outline-text", "--out-dir", str(ROOT / "dist" / "svg_kabbalah")])
        kab_base = ROOT / "dist" / "visual_baselines" / "kabbalah_manifest_sha256.json"
        kab_qa_cmd = [str(SCRIPTS / "verify_visual_qa.py"), "--svg-dir", str(ROOT / "dist" / "svg_kabbalah"), "--expected-count", "2", "--baseline-path", str(kab_base), "--strict"]
        if not kab_base.exists():
            kab_qa_cmd.append("--update-baseline")
        run_step("12i/12 古典卡巴拉视觉 QA 门禁 (2 枚)", kab_qa_cmd)
        run_step("12j/12 中世纪土占术 2 枚图版轮廓化渲染", [str(SCRIPTS / "render_geomancy_svg.py"), "--sqlite", str(SQLITE_PATH), "--diagram", "all", "--outline-text", "--out-dir", str(ROOT / "dist" / "svg_geomancy")])
        geo_base = ROOT / "dist" / "visual_baselines" / "geomancy_manifest_sha256.json"
        geo_qa_cmd = [str(SCRIPTS / "verify_visual_qa.py"), "--svg-dir", str(ROOT / "dist" / "svg_geomancy"), "--expected-count", "2", "--baseline-path", str(geo_base), "--strict"]
        if not geo_base.exists():
            geo_qa_cmd.append("--update-baseline")
        run_step("12k/12 中世纪土占术视觉 QA 门禁 (2 枚)", geo_qa_cmd)
        run_step("12l/12 文艺复兴炼金术 2 枚图版轮廓化渲染", [str(SCRIPTS / "render_alchemy_svg.py"), "--sqlite", str(SQLITE_PATH), "--diagram", "all", "--outline-text", "--out-dir", str(ROOT / "dist" / "svg_alchemy")])
        alch_base = ROOT / "dist" / "visual_baselines" / "alchemy_manifest_sha256.json"
        alch_qa_cmd = [str(SCRIPTS / "verify_visual_qa.py"), "--svg-dir", str(ROOT / "dist" / "svg_alchemy"), "--expected-count", "2", "--baseline-path", str(alch_base), "--strict"]
        if not alch_base.exists():
            alch_qa_cmd.append("--update-baseline")
        run_step("12m/12 文艺复兴炼金术视觉 QA 门禁 (2 枚)", alch_qa_cmd)
        run_step("12n/12 希腊魔法纸莎草 PGM 12 枚图版轮廓化渲染", [str(SCRIPTS / "render_pgm_svg.py"), "--sqlite", str(SQLITE_PATH), "--diagram", "all", "--outline-text", "--out-dir", str(ROOT / "dist" / "svg_pgm")])
        pgm_base = ROOT / "dist" / "visual_baselines" / "pgm_manifest_sha256.json"
        pgm_qa_cmd = [str(SCRIPTS / "verify_visual_qa.py"), "--svg-dir", str(ROOT / "dist" / "svg_pgm"), "--expected-count", "12", "--baseline-path", str(pgm_base), "--strict"]
        if not pgm_base.exists():
            pgm_qa_cmd.append("--update-baseline")
        run_step("12o/12 希腊魔法纸莎草 PGM 视觉 QA 门禁 (12 枚)", pgm_qa_cmd)

if __name__ == "__main__":
    main()
