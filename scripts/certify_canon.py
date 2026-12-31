"""分体系认证门禁（v6.0.0 / 3.0.0）：支持 9 体系 / 68 核心表认证（含 Wave 1/2/3/5A/5B/5C/6B/6C/6D 全体系纵深门禁）。"""
import argparse, datetime as dt, json, sqlite3, sys
import os
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SQLITE_PATH = ROOT / "dist" / "canon.sqlite"
TIER_RANK = {"smoke_fixture": 0, "partial_verified": 1, "verified_canon": 2}
ALL_TRADITIONS = [
    "agrippa_1533",
    "picatrix_latin_ms",
    "solomon_clavicula_1889",
    "old_norse_runic",
    "dee_enochian_1580s",
    "kabbalah_sefer_yetzirah",
    "medieval_geomancy",
    "renaissance_alchemy",
    "pgm_ancient_papyri",
]
MIN_FULL_WLC_VERSES, MIN_FULL_SOLOMON_PENTACLES, MIN_FULL_ZOEGA_LEMMAS = 2000, 44, 25000
COPYRIGHT_BLACKLIST = ("aryeh kaplan", "artscroll", "koren", "pritzker", "israel regardie", "dion fortune", "paul foster case")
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


def evaluate_tradition_certifications(conn: sqlite3.Connection) -> list[dict]:
    meta = dict(conn.execute("SELECT meta_key, meta_value FROM build_metadata").fetchall())
    now_iso, certs = os.environ.get("HERMETIC_CERTIFICATION_UTC") or dt.datetime.now(dt.timezone.utc).isoformat(), []

    k_cnt, n_cnt = conn.execute("SELECT COUNT(*) FROM agrippa_kameas").fetchone()[0], conn.execute("SELECT COUNT(*) FROM agrippa_canonical_names").fetchone()[0]
    certs.append({"tradition_id": "agrippa_1533", "certification_tier": "verified_canon" if (k_cnt == 7 and n_cnt >= 14) else "smoke_fixture", "record_summary": f"7/7 行星幻方 + {n_cnt} 原典希伯来名", "blocking_reasons": [] if (k_cnt == 7 and n_cnt >= 14) else ["不足 7 幻方"], "evaluated_at_utc": now_iso})

    m_rows = conn.execute("SELECT talismanic_image_json, suffumigation_json, correspondences_json FROM lunar_mansions").fetchall()
    m_cnt = len(m_rows)
    enriched_cnt = bj793_cnt = agrippa_cnt = 0
    for row in m_rows:
        timg, suff, corr = json.loads(row[0]), json.loads(row[1]), json.loads(row[2])
        if timg.get("iconography_summary") and suff.get("ingredients") and corr.get("ring_or_seal_metal"):
            enriched_cnt += 1
            ew = timg.get("excerpt_witness_id", "")
            if ew == "ms_krakow_bj793_picatrix": bj793_cnt += 1
            elif ew == "eebo_agrippa_1651_a26565": agrippa_cnt += 1
    if m_cnt == 28 and enriched_cnt == 28: pic_tier, pic_blocks = "verified_canon", []
    elif m_cnt == 28: pic_tier, pic_blocks = "partial_verified", [f"28 宿黄经与基础宜忌已校验，图像志/熏香/对应物当前已核校 {enriched_cnt}/28 宿"]
    else: pic_tier, pic_blocks = "smoke_fixture", ["月宿不足 28 宿"]
    wit_detail = f" ({bj793_cnt} MS BJ 793 la + {agrippa_cnt} Agrippa 1651 en)" if (bj793_cnt or agrippa_cnt) else ""
    certs.append({"tradition_id": "picatrix_latin_ms", "certification_tier": pic_tier, "record_summary": f"28/28 回归黄道月宿 + 图像志/熏香完备 {enriched_cnt}/28{wit_detail}", "blocking_reasons": pic_blocks, "evaluated_at_utc": now_iso})

    v_cnt, p_cnt = conn.execute("SELECT COUNT(*) FROM hebrew_verses").fetchone()[0], conn.execute("SELECT COUNT(*) FROM solomon_pentacles").fetchone()[0]
    exact_p_cnt = conn.execute("SELECT COUNT(*) FROM solomon_pentacles WHERE inner_geometry_fidelity = 'exact_plate_transcription'").fetchone()[0]
    schem_p_cnt = p_cnt - exact_p_cnt
    if v_cnt >= MIN_FULL_WLC_VERSES and p_cnt >= MIN_FULL_SOLOMON_PENTACLES: sol_tier, sol_blocks = "verified_canon", []
    elif v_cnt >= MIN_FULL_WLC_VERSES and p_cnt >= 6: sol_tier, sol_blocks = "partial_verified", [f"WLC 经文 {v_cnt} 节已入库，护符当前核校 {p_cnt}/44 枚"]
    else: sol_tier, sol_blocks = "smoke_fixture", [f"当前仅冒烟经文 {v_cnt} 节及 {p_cnt}/44 枚护符"]
    certs.append({"tradition_id": "solomon_clavicula_1889", "certification_tier": sol_tier, "record_summary": f"WLC 希伯来经文 {v_cnt} 节 + 所罗门护符 {p_cnt}/44 枚 ({exact_p_cnt} exact + {schem_p_cnt} schematic)", "blocking_reasons": sol_blocks, "evaluated_at_utc": now_iso})

    z_cnt = conn.execute("SELECT COUNT(*) FROM old_norse_lexicon").fetchone()[0]
    rp_cnt = conn.execute("SELECT COUNT(*) FROM old_norse_rune_poems").fetchone()[0]
    ri_cnt = conn.execute("SELECT COUNT(*) FROM old_norse_runic_inscriptions").fetchone()[0]
    certs.append({"tradition_id": "old_norse_runic", "certification_tier": "verified_canon" if (z_cnt >= MIN_FULL_ZOEGA_LEMMAS and rp_cnt == 77 and ri_cnt >= 1500) else "smoke_fixture", "record_summary": f"Zoëga 1910 闭集词典 {z_cnt} 词条 + 四篇卢恩诗 {rp_cnt} 节 + 三时代铭文 {ri_cnt} 条 + FTS5", "blocking_reasons": [] if (z_cnt >= MIN_FULL_ZOEGA_LEMMAS and rp_cnt == 77 and ri_cnt >= 1500) else [f"词条={z_cnt}, 卢恩诗={rp_cnt}/77, 铭文={ri_cnt}/1500"], "evaluated_at_utc": now_iso})

    gt_st, sda_st, gov_st = meta.get("enochian_great_table_status", "synthetic_smoke_fixture"), meta.get("enochian_sigillum_dei_status", "synthetic_smoke_fixture"), meta.get("enochian_governors_status", "synthetic_smoke_fixture")
    gov_cnt = conn.execute("SELECT COUNT(*) FROM enochian_governors").fetchone()[0]
    enoch_blocks = [x for x in [f"great_table={gt_st}" if gt_st != "verified_canon" else "", f"sigillum_dei={sda_st}" if sda_st != "verified_canon" else "", f"governors={gov_cnt}/91 ({gov_st})" if (gov_st != "verified_canon" or gov_cnt != 91) else ""] if x]
    certs.append({"tradition_id": "dee_enochian_1580s", "certification_tier": "verified_canon" if not enoch_blocks else "smoke_fixture", "record_summary": f"21 字母 + 双版瞭望塔 ({gt_st}) + 真神之印 ({sda_st}) + 总督 {gov_cnt}/91", "blocking_reasons": enoch_blocks, "evaluated_at_utc": now_iso})

    # Tradition #6: Classical Kabbalah
    sy_cnt = conn.execute("SELECT COUNT(*) FROM kabbalah_sefer_yetzirah_verses").fetchone()[0]
    let_cnt = conn.execute("SELECT COUNT(*) FROM kabbalah_letter_correspondences").fetchone()[0]
    shem_cnt = conn.execute("SELECT COUNT(*) FROM kabbalah_shem_72_names").fetchone()[0]
    gate_cnt = conn.execute("SELECT COUNT(*) FROM kabbalah_231_gates").fetchone()[0]
    shem_st = meta.get("kabbalah_shem72_status", "unknown")
    if sy_cnt >= 30 and let_cnt == 22 and gate_cnt == 231 and shem_cnt == 72:
        kab_tier, kab_blocks = "verified_canon", []
    elif sy_cnt >= 30 and let_cnt == 22 and gate_cnt == 231:
        kab_tier, kab_blocks = "partial_verified", [f"72 神名当前 {shem_cnt}/72 ({shem_st})"]
    else:
        kab_tier, kab_blocks = "smoke_fixture", [f"SY={sy_cnt}, letters={let_cnt}, shem72={shem_cnt}, gates={gate_cnt}"]
    certs.append({
        "tradition_id": "kabbalah_sefer_yetzirah",
        "certification_tier": kab_tier,
        "record_summary": f"形成之书 {sy_cnt} 节 + 22 字母三传本 + 72 神名 ({shem_cnt}/72) + 231 门 ({gate_cnt})",
        "blocking_reasons": kab_blocks,
        "evaluated_at_utc": now_iso,
    })

    # Tradition #7: Medieval & Renaissance Geomancy
    fig_cnt = conn.execute("SELECT COUNT(*) FROM geomancy_figures_16").fetchone()[0]
    house_cnt = conn.execute("SELECT COUNT(*) FROM geomancy_house_significations").fetchone()[0]
    rule_cnt = conn.execute("SELECT COUNT(*) FROM geomancy_figure_in_house_rules").fetchone()[0]
    if fig_cnt == 16 and house_cnt == 16 and rule_cnt == 192:
        geo_tier, geo_blocks = "verified_canon", []
    else:
        geo_tier, geo_blocks = "smoke_fixture", [f"figures={fig_cnt}/16, houses={house_cnt}/16, rules={rule_cnt}/192"]
    certs.append({
        "tradition_id": "medieval_geomancy",
        "certification_tier": geo_tier,
        "record_summary": f"16 卦象 (8 偶裁判卦) + 12 宫/4 法庭位 + 192 宫位断语 (Pseudo-Agrippa 1655 & Cattan 1591)",
        "blocking_reasons": geo_blocks,
        "evaluated_at_utc": now_iso,
    })

    # Tradition #8: Renaissance Alchemy
    alch_lex = conn.execute("SELECT COUNT(*) FROM alchemy_lexicon_entries").fetchone()[0]
    alch_rul = conn.execute("SELECT COUNT(*) FROM alchemy_lexicon_entries WHERE witness_id = 'ruland_1612_lexicon_alchemiae'").fetchone()[0]
    alch_som = conn.execute("SELECT COUNT(*) FROM alchemy_lexicon_entries WHERE witness_id = 'sommerhoff_1701_lexicon_chymicum'").fetchone()[0]
    alch_sym = conn.execute("SELECT COUNT(*) FROM alchemy_symbols_123").fetchone()[0]
    alch_ops = conn.execute("SELECT COUNT(*) FROM alchemy_operations_12").fetchone()[0]
    alch_emlap = conn.execute("SELECT COUNT(*) FROM alchemy_emlap_catalog").fetchone()[0]
    alch_blocks = []
    if alch_rul < 2000:
        alch_blocks.append(f"Ruland 1612 词条数 {alch_rul} < 2000")
    if alch_som < 8000:
        alch_blocks.append(f"Sommerhoff 1701 词条数 {alch_som} < 8000")
    if alch_lex < 10000:
        alch_blocks.append(f"炼金词典总词条数 {alch_lex} < 10000")
    if alch_sym != 123:
        alch_blocks.append(f"炼金符号数 {alch_sym} != 123")
    if alch_ops != 12:
        alch_blocks.append(f"Ripley 工序数 {alch_ops} != 12")
    if alch_emlap < 80:
        alch_blocks.append(f"EMLAP 印本目录数 {alch_emlap} < 80")
    certs.append({
        "tradition_id": "renaissance_alchemy",
        "certification_tier": "verified_canon" if not alch_blocks else "smoke_fixture",
        "record_summary": f"Ruland 1612 ({alch_rul}) + Sommerhoff 1701 ({alch_som}) = {alch_lex} 词条 + {alch_sym} 符号 + {alch_ops} 工序 + {alch_emlap} EMLAP 印本",
        "blocking_reasons": alch_blocks,
        "evaluated_at_utc": now_iso,
    })

    # Tradition #9: Greek & Coptic Magical Papyri (PGM / Suppl.Mag. / Homeromanteion / Kyprianos)
    pgm_spells = conn.execute("SELECT COUNT(*) FROM pgm_papyri_texts").fetchone()[0]
    pgm_voces = conn.execute("SELECT COUNT(*) FROM pgm_voces_magicae").fetchone()[0]
    pgm_schem = conn.execute("SELECT COUNT(*) FROM pgm_schemata_templates").fetchone()[0]
    pgm_char = conn.execute("SELECT COUNT(*) FROM pgm_charakteres_catalog").fetchone()[0]
    pgm_hom = conn.execute("SELECT COUNT(*) FROM pgm_homeromanteion_216").fetchone()[0]
    pgm_cop = conn.execute("SELECT COUNT(*) FROM pgm_coptic_magical_texts").fetchone()[0]
    pgm_blocks = []
    if pgm_spells < 160:
        pgm_blocks.append(f"PGM/Suppl.Mag. 文献段落数 {pgm_spells} < 160")
    if pgm_voces < 45:
        pgm_blocks.append(f"PGM 圣名魔词数 {pgm_voces} < 45")
    if pgm_schem < 12:
        pgm_blocks.append(f"PGM 图形咒语阵数 {pgm_schem} < 12")
    if pgm_char < 24:
        pgm_blocks.append(f"PGM 环端符号数 {pgm_char} < 24")
    if pgm_hom != 216:
        pgm_blocks.append(f"荷马神谕签数 {pgm_hom} != 216")
    if pgm_cop < 50:
        pgm_blocks.append(f"科普特魔法文献数 {pgm_cop} < 50")
    certs.append({
        "tradition_id": "pgm_ancient_papyri",
        "certification_tier": "verified_canon" if not pgm_blocks else "smoke_fixture",
        "record_summary": f"PGM/Suppl.Mag. {pgm_spells} 篇 + 荷马神谕 {pgm_hom} 签 + 科普特单表隔离 {pgm_cop} 篇 + {pgm_voces} 圣名 + {pgm_schem} 图形阵 + {pgm_char} 环端符号",
        "blocking_reasons": pgm_blocks,
        "evaluated_at_utc": now_iso,
    })
    return certs


def write_certifications_to_sqlite(sqlite_path: Path) -> list[dict]:
    conn = sqlite3.connect(sqlite_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON;"); certs = evaluate_tradition_certifications(conn)
        conn.executescript("DROP TABLE IF EXISTS tradition_certifications; CREATE TABLE tradition_certifications (tradition_id TEXT PRIMARY KEY REFERENCES traditions(tradition_id), certification_tier TEXT NOT NULL CHECK (certification_tier IN ('verified_canon', 'partial_verified', 'smoke_fixture')), record_summary TEXT NOT NULL, blocking_reasons_json TEXT NOT NULL, evaluated_at_utc TEXT NOT NULL);")
        conn.executemany("INSERT INTO tradition_certifications VALUES (?, ?, ?, ?, ?)", [(c["tradition_id"], c["certification_tier"], c["record_summary"], json.dumps(c["blocking_reasons"], ensure_ascii=False), c["evaluated_at_utc"]) for c in certs])
        conn.execute("INSERT OR REPLACE INTO build_metadata VALUES ('tradition_certifications_summary', ?)", (json.dumps({c["tradition_id"]: c["certification_tier"] for c in certs}, ensure_ascii=False),))
        conn.commit(); return certs
    finally:
        conn.close()


def enforce_gate(certs, target_traditions, min_tier):
    cert_map, min_rank, failures = {c["tradition_id"]: c for c in certs}, TIER_RANK[min_tier], []
    for tid in target_traditions:
        if tid not in cert_map: raise ValueError(f"未知体系 ID: {tid}")
        c = cert_map[tid]
        if TIER_RANK[c["certification_tier"]] < min_rank: failures.append(f"  - {tid}: 当前={c['certification_tier']} < 要求={min_tier} | 阻塞: {c['blocking_reasons']}")
    if failures: raise ValueError("[分体系认证门禁拦截]\n" + "\n".join(failures))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sqlite", type=Path, default=SQLITE_PATH); parser.add_argument("--strict-traditions", nargs="+"); parser.add_argument("--min-tier", choices=["partial_verified", "verified_canon"], default="verified_canon")
    parser.add_argument("--require-exact-solomon-44", action="store_true", help="要求全部 44/44 所罗门护符均为 exact_plate_transcription")
    parser.add_argument("--require-picatrix-latin-28", action="store_true", help="要求全部 28/28 Picatrix 月宿均为一手拉丁抄本原文 (la)")
    parser.add_argument("--require-wave1-deepening", action="store_true", help="要求 Wave 1 纵向深化 6 张表全部达标")
    parser.add_argument("--require-wave2-deepening", action="store_true", help="要求 Wave 2 纵向深化 4 张表（36 旬/15 恒星/77 卢恩诗/>=100 维京铭文）全部达标")
    parser.add_argument("--require-wave6b-deepening", action="store_true", help="要求 Wave 6B 纵向深化（216 组荷马神谕 / >=160 PGM+Suppl.Mag. / >=50 科普特单表隔离 / 77 卢恩诗 / >=1500 三时代带坐标铭文）全部达标")
    parser.add_argument("--require-wave6c-deepening", action="store_true", help="要求 Wave 6C 纵向深化（形成之书 64 节+三拓扑生命之树+四界Milui/42字母神名、所罗门双卷 18+23 章+>=55 多抄本/Gollancz 异文、瞭望塔 400 实体双谱系隔离+Loagaeth 49 叶+91 总督托勒密地理及反注水骨架门禁）全部达标")
    parser.add_argument("--require-wave6d-deepening", action="store_true", help="要求 Wave 6D v6.0.0 收官门禁（68 核心表/31 见证源/49 Schema、Agrippa 1533 拉丁物性+21 木刻本印、Picatrix 49 图像+7 祝祷+15 赫耳墨斯恒星拉丁母本、128 土占法庭三联断语+星占土占耦合、86 Decknamen 零 SA 污染+50 阿塔兰忒六行铭诗与三声部赋格、SQLite-WASM <=1.2MiB 及全表反注水骨架门禁）全部达标")
    parser.add_argument("--require-wave3-deepening", action="store_true", help="要求 Wave 3 纵向深化 5 张以诺表（19 基础钥+30 以太天=48 钥/>=200 词条/49 善天使/9 唯一圣器）全部达标")
    parser.add_argument("--require-wave5a-deepening", action="store_true", help="要求 Wave 5A 卡巴拉 4 表 + 土占术 3 表、版权反污染与 Pseudo-Agrippa 史实标注全部达标")
    parser.add_argument("--require-wave5b-deepening", action="store_true", help="要求 Wave 5B 文艺复兴炼金术 4 表（Ruland/Sommerhoff/123 符号/12 工序/EMLAP 100 印本）与 CC-BY-SA-4.0 单表硬隔离全部达标")
    parser.add_argument("--require-wave5c-deepening", action="store_true", help="要求 Wave 5C 希腊魔法纸莎草 PGM 4 表（>=40 文献/>=45 圣名/>=12 图形阵/24 环端符号）、零心算等值数与零 Betz/NC 版权污染全部达标")
    args = parser.parse_args(); certs = write_certifications_to_sqlite(args.sqlite)
    for c in certs: print(f"  {c['tradition_id']:<26} : {c['certification_tier']:<17} | {c['record_summary']}")
    if args.strict_traditions:
        enforce_gate(certs, ALL_TRADITIONS if "ALL" in [t.upper() for t in args.strict_traditions] else args.strict_traditions, args.min_tier)
    if (
        args.require_exact_solomon_44
        or args.require_picatrix_latin_28
        or args.require_wave1_deepening
        or args.require_wave2_deepening
        or args.require_wave3_deepening
        or args.require_wave5a_deepening
        or args.require_wave5b_deepening
        or args.require_wave5c_deepening
        or args.require_wave6b_deepening
        or args.require_wave6c_deepening
        or args.require_wave6d_deepening
    ):
        conn = sqlite3.connect(f"file:{args.sqlite}?mode=ro", uri=True)
        try:
            if args.require_exact_solomon_44:
                ex_cnt = conn.execute("SELECT COUNT(*) FROM solomon_pentacles WHERE inner_geometry_fidelity = 'exact_plate_transcription'").fetchone()[0]
                if ex_cnt != 44:
                    raise ValueError(f"[v3.4 门禁拦截] 所罗门护符 exact_plate_transcription = {ex_cnt}/44 != 44")
                print("[PASS] v3.4 门禁通过: 所罗门护符 44/44 exact_plate_transcription")
            if args.require_picatrix_latin_28:
                rows = conn.execute("SELECT mansion_index, talismanic_image_json FROM lunar_mansions ORDER BY mansion_index").fetchall()
                non_latin = []
                for idx, raw_j in rows:
                    ti = json.loads(raw_j)
                    ex_txt = (ti.get("latin_excerpt") or "").strip()
                    if ti.get("excerpt_language") != "la" or ti.get("excerpt_witness_id") != "ms_krakow_bj793_picatrix" or not ex_txt or ex_txt.startswith("[Agrippa 1651"):
                        non_latin.append(idx)
                if len(rows) != 28 or non_latin:
                    raise ValueError(f"[v3.4 门禁拦截] Picatrix 一手拉丁抄本原文未满 28/28，待替换宿号: {non_latin}")
                print("[PASS] v3.4 门禁通过: Picatrix 28/28 一手拉丁抄本原文 (ms_krakow_bj793_picatrix / la)")
            if args.require_wave1_deepening:
                hvg = conn.execute("SELECT COUNT(*) FROM hebrew_verse_gematria").fetchone()[0]
                hwg = conn.execute("SELECT COUNT(*) FROM hebrew_word_gematria").fetchone()[0]
                b2r = conn.execute("SELECT COUNT(*) FROM solomon_book2_rituals").fetchone()[0]
                b2v = conn.execute("SELECT COUNT(*) FROM solomon_book2_ritual_verses").fetchone()[0]
                ads = conn.execute("SELECT COUNT(*) FROM agrippa_divine_scales").fetchone()[0]
                ama = conn.execute("SELECT COUNT(*) FROM agrippa_mystic_alphabet_concordance").fetchone()[0]
                fk_bad = conn.execute("PRAGMA foreign_key_check;").fetchall()
                if hvg != 23213 or hwg < 20000 or b2r < 12 or b2v < 10 or ads != 13 or ama != 22 or fk_bad:
                    raise ValueError(f"[v3.6 Wave 1 门禁拦截] hvg={hvg}, hwg={hwg}, book2={b2r}({b2v}v), scales={ads}, alphas={ama}, fk_bad={fk_bad}")
                print(f"[PASS] v3.6 Wave 1 门禁通过: Gematria({hvg}节/{hwg}词) + Book II({b2r}仪轨/{b2v}经文FK) + Agrippa({ads}数梯/{ama}双见证秘字)")
            if args.require_wave2_deepening:
                dec_cnt = conn.execute("SELECT COUNT(*) FROM picatrix_decans WHERE excerpt_language = 'la' AND excerpt_witness_id = 'ms_krakow_bj793_picatrix'").fetchone()[0]
                star_cnt = conn.execute("SELECT COUNT(*) FROM behenian_fixed_stars").fetchone()[0]
                star_uniq = conn.execute("SELECT COUNT(DISTINCT character_sha256) FROM behenian_fixed_stars").fetchone()[0]
                poem_cnt = conn.execute("SELECT COUNT(*) FROM old_norse_rune_poems").fetchone()[0]
                inscr_cnt = conn.execute("SELECT COUNT(*) FROM old_norse_runic_inscriptions").fetchone()[0]
                fk_bad2 = conn.execute("PRAGMA foreign_key_check;").fetchall()
                if dec_cnt != 36 or star_cnt != 15 or star_uniq != 15 or poem_cnt != 77 or inscr_cnt < 100 or fk_bad2:
                    raise ValueError(f"[v3.7 Wave 2 门禁拦截] decans={dec_cnt}/36, stars={star_cnt}(uniq={star_uniq})/15, poems={poem_cnt}/77, inscr={inscr_cnt}>=100, fk_bad={fk_bad2}")
                print(f"[PASS] v3.7 Wave 2 门禁通过: Picatrix({dec_cnt}旬la/{star_cnt}贝赫尼恒星唯一符印) + Old Norse({poem_cnt}节卢恩诗/{inscr_cnt}条Rundata铭文)")
            if args.require_wave3_deepening:
                k_cnt = conn.execute("SELECT COUNT(*) FROM enochian_angelic_keys").fetchone()[0]
                c19_txt = conn.execute("SELECT enochian_text FROM enochian_angelic_keys WHERE call_number = 19").fetchone()
                aeth_cnt = conn.execute("SELECT COUNT(*) FROM enochian_aethyrs").fetchone()[0]
                kw_cnt = conn.execute("SELECT COUNT(*) FROM enochian_key_words").fetchone()[0]
                lex_cnt = conn.execute("SELECT COUNT(*) FROM enochian_lexicon").fetchone()[0]
                bon_cnt = conn.execute("SELECT COUNT(*) FROM enochian_heptarchia_bonorum").fetchone()[0]
                art_cnt = conn.execute("SELECT COUNT(*) FROM enochian_heptarchia_artifacts").fetchone()[0]
                art_uniq = conn.execute("SELECT COUNT(DISTINCT primitives_sha256) FROM enochian_heptarchia_artifacts").fetchone()[0]
                fk_bad3 = conn.execute("PRAGMA foreign_key_check;").fetchall()
                if (
                    k_cnt != 19
                    or not c19_txt
                    or "{AETHYR_NAME}" not in c19_txt[0]
                    or aeth_cnt != 30
                    or kw_cnt < 1000
                    or lex_cnt < 200
                    or bon_cnt != 49
                    or art_cnt != 9
                    or art_uniq != 9
                    or fk_bad3
                ):
                    raise ValueError(
                        f"[v3.8 Wave 3 门禁拦截] keys={k_cnt}/19, aethyrs={aeth_cnt}/30, words={kw_cnt}, "
                        f"lexicon={lex_cnt}>=200, bonorum={bon_cnt}/49, artifacts={art_cnt}(uniq={art_uniq})/9, fk_bad={fk_bad3}"
                    )
                print(f"[PASS] v3.8 Wave 3 门禁通过: Enochian 48 Claves({k_cnt}基础钥×{aeth_cnt}以太天/{kw_cnt}词对齐/{lex_cnt}词条) + Heptarchia({bon_cnt}善天使/{art_cnt}唯一圣器)")
            if args.require_wave5a_deepening:
                sy_cnt = conn.execute("SELECT COUNT(*) FROM kabbalah_sefer_yetzirah_verses").fetchone()[0]
                let_cnt = conn.execute("SELECT COUNT(*) FROM kabbalah_letter_correspondences").fetchone()[0]
                shem_cnt = conn.execute("SELECT COUNT(*) FROM kabbalah_shem_72_names").fetchone()[0]
                gate_cnt = conn.execute("SELECT COUNT(*) FROM kabbalah_231_gates").fetchone()[0]
                fig_cnt = conn.execute("SELECT COUNT(*) FROM geomancy_figures_16").fetchone()[0]
                even_cnt = conn.execute("SELECT COUNT(*) FROM geomancy_figures_16 WHERE can_be_judge = 1").fetchone()[0]
                h_cnt = conn.execute("SELECT COUNT(*) FROM geomancy_house_significations").fetchone()[0]
                r_cnt = conn.execute("SELECT COUNT(*) FROM geomancy_figure_in_house_rules").fetchone()[0]
                bad_agrippa = conn.execute("SELECT COUNT(*) FROM geomancy_figures_16 WHERE witness_id = 'eebo_agrippa_1651_a26565'").fetchone()[0]
                pa_marked = conn.execute("SELECT COUNT(*) FROM geomancy_figures_16 WHERE LOWER(historical_note) LIKE '%pseudo-agrippa%'").fetchone()[0]
                fk_bad5a = conn.execute("PRAGMA foreign_key_check;").fetchall()
                kab_blob = " ".join(
                    str(x) for tbl in ("kabbalah_sefer_yetzirah_verses", "kabbalah_letter_correspondences", "kabbalah_shem_72_names")
                    for row in conn.execute(f"SELECT * FROM {tbl}").fetchall() for x in row
                ).lower()
                banned_hits = [b for b in COPYRIGHT_BLACKLIST if b in kab_blob]
                shem_70 = conn.execute("SELECT psalm_osis_id FROM kabbalah_shem_72_names WHERE name_index = 70").fetchone()
                shem_50 = conn.execute("SELECT psalm_osis_id FROM kabbalah_shem_72_names WHERE name_index = 50").fetchone()
                shem_uniq_v = conn.execute("SELECT COUNT(DISTINCT psalm_osis_id) FROM kabbalah_shem_72_names").fetchone()[0]
                shem_valid_fk = conn.execute(
                    "SELECT COUNT(*) FROM kabbalah_shem_72_names s JOIN hebrew_verses h ON s.psalm_osis_id = h.osis_id"
                ).fetchone()[0]
                rule_rows = conn.execute(
                    "SELECT judgment_summary_en, judgment_summary_zh FROM geomancy_figure_in_house_rules"
                ).fetchall()
                banned_en_re = re.compile(r"(governs\b.*\bwith\b|intensifies\b.*\bvia\b)", re.IGNORECASE)
                banned_zh_re = re.compile(r"显“.*”之征，宜顺势裁度。")
                tpl_hits = sum(
                    1 for en_s, zh_s in rule_rows if banned_en_re.search(en_s) or banned_zh_re.search(zh_s)
                )
                en_sub_c: Counter[str] = Counter()
                zh_sub_c: Counter[str] = Counter()
                for en_s, zh_s in rule_rows:
                    for sub in {en_s[i : i + 40] for i in range(max(0, len(en_s) - 39))}:
                        en_sub_c[sub] += 1
                    for sub in {zh_s[i : i + 16] for i in range(max(0, len(zh_s) - 15))}:
                        zh_sub_c[sub] += 1
                sub_viol_en = sum(1 for c in en_sub_c.values() if c > 2)
                sub_viol_zh = sum(1 for c in zh_sub_c.values() if c > 2)
                bet_row = conn.execute("SELECT gra_recension_json, saadia_recension_json, short_recension_json FROM kabbalah_letter_correspondences WHERE hebrew_letter='ב'").fetchone()
                he_saa_row = conn.execute("SELECT saadia_recension_json FROM kabbalah_letter_correspondences WHERE hebrew_letter='ה'").fetchone()
                bet_ok = bool(
                    bet_row
                    and "Moon" in bet_row[0] and "Sunday" in bet_row[0] and "Right Eye" in bet_row[0]
                    and "Saturn" in bet_row[1] and "Sabbath" in bet_row[1] and "Mouth" in bet_row[1]
                    and "Saturn" in bet_row[2] and "Sabbath" in bet_row[2] and "Mouth" in bet_row[2]
                    and he_saa_row and "Liver" in he_saa_row[0]
                )
                geo_elems = dict(conn.execute("SELECT element, COUNT(*) FROM geomancy_figures_16 GROUP BY element").fetchall())
                geo_motions = dict(conn.execute("SELECT motion_quality, COUNT(*) FROM geomancy_figures_16 GROUP BY motion_quality").fetchall())
                pop_sign = conn.execute("SELECT zodiac_sign FROM geomancy_figures_16 WHERE figure_id='geomancy:populus'").fetchone()
                geo_phil_ok = (
                    geo_elems == {"fire": 4, "air": 4, "water": 4, "earth": 4}
                    and geo_motions.get("entering") == 6
                    and geo_motions.get("exiting") == 6
                    and (pop_sign[0] if pop_sign else None) == "Aquarius"
                )
                if (
                    sy_cnt < 30 or let_cnt != 22 or shem_cnt != 72 or gate_cnt != 231
                    or fig_cnt != 16 or even_cnt != 8 or h_cnt != 16 or r_cnt != 192
                    or bad_agrippa != 0 or pa_marked != 16 or banned_hits or fk_bad5a
                    or (shem_70[0] if shem_70 else None) != "Gen.1.1"
                    or (shem_50[0] if shem_50 else None) != "Ps.145.8"
                    or shem_valid_fk != 72 or shem_uniq_v < 70
                    or tpl_hits != 0 or sub_viol_en != 0 or sub_viol_zh != 0
                    or not bet_ok or not geo_phil_ok
                ):
                    raise ValueError(
                        f"[v5.0 Wave 5A 门禁拦截] sy={sy_cnt}, let={let_cnt}, shem={shem_cnt}(#70={shem_70}, #50={shem_50}, fk={shem_valid_fk}/72, uniq={shem_uniq_v}), "
                        f"gates={gate_cnt}, figs={fig_cnt}(even={even_cnt}), houses={h_cnt}, rules={r_cnt}(tpl={tpl_hits}, en40={sub_viol_en}, zh16={sub_viol_zh}), "
                        f"bad_agrippa={bad_agrippa}, pa_marked={pa_marked}, banned_hits={banned_hits}, fk_bad={fk_bad5a}"
                    )
                print(
                    f"[PASS] v5.0 Wave 5A 门禁通过: Kabbalah(SY={sy_cnt}/22字母/72神名/231门/0版权污染) + "
                    f"Geomancy(16卦/8偶裁判卦/16宫庭/192断语/16条Pseudo-Agrippa显式标注)"
                )
            if args.require_wave5b_deepening:
                alch_lex = conn.execute("SELECT COUNT(*) FROM alchemy_lexicon_entries").fetchone()[0]
                alch_rul = conn.execute("SELECT COUNT(*) FROM alchemy_lexicon_entries WHERE witness_id = 'ruland_1612_lexicon_alchemiae'").fetchone()[0]
                alch_som = conn.execute("SELECT COUNT(*) FROM alchemy_lexicon_entries WHERE witness_id = 'sommerhoff_1701_lexicon_chymicum'").fetchone()[0]
                alch_sym = conn.execute("SELECT COUNT(*) FROM alchemy_symbols_123").fetchone()[0]
                alch_ops = conn.execute("SELECT COUNT(*) FROM alchemy_operations_12").fetchone()[0]
                alch_emlap = conn.execute("SELECT COUNT(*) FROM alchemy_emlap_catalog").fetchone()[0]
                alch_dwarf = conn.execute("SELECT codepoint FROM alchemy_symbols_123").fetchall()
                bad_dwarf = [r[0] for r in alch_dwarf if int(r[0][2:], 16) >= 0x1F774]
                alch_planets = sorted(
                    r[0] for r in conn.execute("SELECT agrippa_planet FROM alchemy_symbols_123 WHERE agrippa_planet IS NOT NULL").fetchall()
                )
                sa_leak = 0
                for tbl in ("alchemy_lexicon_entries", "alchemy_symbols_123", "alchemy_operations_12"):
                    sa_leak += conn.execute(
                        f"SELECT COUNT(*) FROM {tbl} t JOIN witnesses w ON t.witness_id = w.witness_id "
                        "WHERE UPPER(w.license) LIKE '%SA%' OR UPPER(w.license) LIKE '%ODBL%'"
                    ).fetchone()[0]
                emlap_non_sa = conn.execute(
                    "SELECT COUNT(*) FROM alchemy_emlap_catalog t JOIN witnesses w ON t.witness_id = w.witness_id "
                    "WHERE w.license != 'CC-BY-SA-4.0'"
                ).fetchone()[0]
                som_gt_prefix = conn.execute(
                    "SELECT COUNT(*) FROM alchemy_lexicon_entries WHERE headword LIKE '>%'"
                ).fetchone()[0]
                fk_bad5b = conn.execute("PRAGMA foreign_key_check;").fetchall()
                if (
                    alch_rul < 2000 or alch_som < 8000 or alch_lex < 10000
                    or alch_sym != 123 or bad_dwarf
                    or alch_planets != ["jupiter", "mars", "mercury", "moon", "saturn", "sun", "venus"]
                    or alch_ops != 12 or alch_emlap < 80
                    or sa_leak != 0 or emlap_non_sa != 0 or som_gt_prefix != 0 or fk_bad5b
                ):
                    raise ValueError(
                        f"[v5.0 Wave 5B 门禁拦截] ruland={alch_rul}, sommerhoff={alch_som}(gt_prefix={som_gt_prefix}), total={alch_lex}, "
                        f"symbols={alch_sym}(dwarf={bad_dwarf}, planets={alch_planets}), ops={alch_ops}, "
                        f"emlap={alch_emlap}(non_sa={emlap_non_sa}), sa_leak={sa_leak}, fk_bad={fk_bad5b}"
                    )
                print(
                    f"[PASS] v5.0 Wave 5B 门禁通过: Alchemy(Ruland={alch_rul}/Sommerhoff={alch_som}/total={alch_lex}, "
                    f"123符号/0矮行星, 12工序, {alch_emlap} EMLAP印本, CC-BY-SA-4.0单表零泄漏)"
                )
            if args.require_wave5c_deepening:
                pgm_spells = conn.execute("SELECT COUNT(*) FROM pgm_papyri_texts").fetchone()[0]
                pgm_voces = conn.execute("SELECT COUNT(*) FROM pgm_voces_magicae").fetchone()[0]
                pgm_schem = conn.execute("SELECT COUNT(*) FROM pgm_schemata_templates").fetchone()[0]
                pgm_char = conn.execute("SELECT COUNT(*) FROM pgm_charakteres_catalog").fetchone()[0]
                pgm_char_uniq = conn.execute("SELECT COUNT(DISTINCT geometry_sha256) FROM pgm_charakteres_catalog").fetchone()[0]
                pgm_char_bad_ring = conn.execute("SELECT COUNT(*) FROM pgm_charakteres_catalog WHERE ringlet_count < 1").fetchone()[0]
                v_abrasax = conn.execute("SELECT isopsephy_value FROM pgm_voces_magicae WHERE voces_id = 'pgm:voces:abrasax'").fetchone()
                v_meithras = conn.execute("SELECT isopsephy_value FROM pgm_voces_magicae WHERE voces_id = 'pgm:voces:meithras'").fetchone()
                v_iao = conn.execute("SELECT isopsephy_value FROM pgm_voces_magicae WHERE voces_id = 'pgm:voces:iao'").fetchone()
                v_abla = conn.execute("SELECT isopsephy_value, is_palindrome FROM pgm_voces_magicae WHERE voces_id = 'pgm:voces:ablanathanalba'").fetchone()
                v_pal59 = conn.execute("SELECT isopsephy_value, is_palindrome, letter_count FROM pgm_voces_magicae WHERE voces_id = 'pgm:voces:iaeobaphrenemoun_59'").fetchone()
                pgm_blob = " ".join(
                    str(x)
                    for tbl in ("pgm_papyri_texts", "pgm_voces_magicae", "pgm_schemata_templates", "pgm_charakteres_catalog")
                    for row in conn.execute(f"SELECT * FROM {tbl}").fetchall()
                    for x in row
                ).lower()
                pgm_banned = [b for b in PGM_COPYRIGHT_BLACKLIST if b in pgm_blob]
                pgm_nc_witness = 0
                for tbl in ("pgm_papyri_texts", "pgm_voces_magicae", "pgm_schemata_templates", "pgm_charakteres_catalog"):
                    pgm_nc_witness += conn.execute(
                        f"SELECT COUNT(*) FROM {tbl} t JOIN witnesses w ON t.witness_id = w.witness_id "
                        "WHERE w.license NOT IN ('CC-BY-3.0', 'CC-BY-4.0', 'PD', 'CC0-1.0')"
                    ).fetchone()[0]
                sp_rows = conn.execute("SELECT summary_en, summary_zh FROM pgm_papyri_texts").fetchall()
                en_sub_p: Counter[str] = Counter()
                zh_sub_p: Counter[str] = Counter()
                for en_s, zh_s in sp_rows:
                    for sub in {en_s[i : i + 40] for i in range(max(0, len(en_s) - 39))}:
                        en_sub_p[sub] += 1
                    for sub in {zh_s[i : i + 16] for i in range(max(0, len(zh_s) - 15))}:
                        zh_sub_p[sub] += 1
                pgm_en_viol = sum(1 for c in en_sub_p.values() if c > 2)
                pgm_zh_viol = sum(1 for c in zh_sub_p.values() if c > 2)
                fk_bad5c = conn.execute("PRAGMA foreign_key_check;").fetchall()
                if (
                    pgm_spells < 40 or pgm_voces < 45 or pgm_schem < 12
                    or pgm_char != 24 or pgm_char_uniq != 24 or pgm_char_bad_ring != 0
                    or (v_abrasax[0] if v_abrasax else None) != 365
                    or (v_meithras[0] if v_meithras else None) != 365
                    or (v_iao[0] if v_iao else None) != 811
                    or v_abla != (179, 1)
                    or v_pal59 != (6230, 1, 59)
                    or pgm_banned or pgm_nc_witness != 0
                    or pgm_en_viol != 0 or pgm_zh_viol != 0 or fk_bad5c
                ):
                    raise ValueError(
                        f"[v5.0 Wave 5C 门禁拦截] spells={pgm_spells}, voces={pgm_voces}, schem={pgm_schem}, "
                        f"char={pgm_char}(uniq={pgm_char_uniq}, bad_ring={pgm_char_bad_ring}), "
                        f"abrasax={v_abrasax}, meithras={v_meithras}, iao={v_iao}, abla={v_abla}, pal59={v_pal59}, "
                        f"banned={pgm_banned}, nc_wit={pgm_nc_witness}, en40={pgm_en_viol}, zh16={pgm_zh_viol}, fk_bad={fk_bad5c}"
                    )
                print(
                    f"[PASS] v5.0 Wave 5C 门禁通过: PGM({pgm_spells}文献/{pgm_voces}圣名/{pgm_schem}图形阵/"
                    f"{pgm_char}唯一环端符号, ΑΒΡΑΣΑΞ=ΜΕΙΘΡΑΣ=365/ΙΑΩ=811/ΑΒΛΑΝΑΘΑΝΑΛΒΑ=179回文, 0 Betz/NC版权污染)"
                )
            if args.require_wave6b_deepening:
                import unicodedata as _ud
                hom_rows = conn.execute(
                    "SELECT throw_index, die_1, die_2, die_3, greek_dice_label, attestation_status, "
                    "epic_source, epic_book, epic_line, greek_hexameter, oracular_gist_en, oracular_gist_zh "
                    "FROM pgm_homeromanteion_216 ORDER BY throw_index"
                ).fetchall()
                hom_cnt = len(hom_rows)
                hom_extant = sum(1 for r in hom_rows if r[5] != "papyrus_lacuna")
                hom_bad_lac = sum(
                    1 for r in hom_rows
                    if r[5] == "papyrus_lacuna" and (r[6] != "unknown_lacuna" or r[7] is not None or r[8] is not None)
                )
                def _first_grc_u(txt: str) -> str:
                    for ch in txt:
                        b = _ud.normalize("NFD", ch)[0].upper()
                        if "Α" <= b <= "Ω":
                            return b
                    return ""
                acrostic_5 = "".join(_first_grc_u(r[9]) for r in hom_rows[:5])

                pgm_total = conn.execute("SELECT COUNT(*) FROM pgm_papyri_texts").fetchone()[0]
                pgm_sm = conn.execute("SELECT COUNT(*) FROM pgm_papyri_texts WHERE pgm_id LIKE 'Suppl.Mag.%'").fetchone()[0]

                cop_rows = conn.execute(
                    "SELECT coptic_text_id, dialect, coptic_excerpt, summary_en, summary_zh, witness_id FROM pgm_coptic_magical_texts"
                ).fetchall()
                cop_cnt = len(cop_rows)
                cop_re = re.compile(r"[Ⲁ-⳿Ϣ-ϯ]")
                cop_bad_uni = sum(1 for r in cop_rows if not cop_re.search(r[2]) or "<" in r[2] or ">" in r[2])
                cop_bad_wit = sum(1 for r in cop_rows if r[5] != "coptic_scriptorium_kyprianos")
                cop_fts_cnt = conn.execute("SELECT COUNT(*) FROM pgm_coptic_fts").fetchone()[0]

                # Single-table ODbL/SA isolation across the 5 Greek PGM tables
                greek_sa_leak = 0
                for gtbl in (
                    "pgm_papyri_texts",
                    "pgm_voces_magicae",
                    "pgm_schemata_templates",
                    "pgm_charakteres_catalog",
                    "pgm_homeromanteion_216",
                ):
                    greek_sa_leak += conn.execute(
                        f"SELECT COUNT(*) FROM {gtbl} t JOIN witnesses w ON t.witness_id = w.witness_id "
                        "WHERE UPPER(w.license) LIKE '%SA%' OR UPPER(w.license) LIKE '%ODBL%' OR UPPER(w.license) LIKE '%NC%'"
                    ).fetchone()[0]

                # Hard anti-salting regex + Desensitized semantic-skeleton sliding-window check (EN-38 <= 2, ZH-14 <= 2, tail-7 <= 3)
                _salt_re = re.compile(r"§\d+|#\d+·TM|\)#\d+|#\d+|\b[a-zA-Z’']{2,}/[a-zA-Z’']{2,}\b")

                def _skel(txt: str, collapse: bool) -> str:
                    t = re.sub(r"«[^»]*»|「[^」]*」", " ", txt)
                    t = re.sub(r"\b(?:Il\.|Od\.|Iliad|Odyssey)\s*[0-9IVXLCDM]+(?:\.[0-9]+)?\*?", " ", t)
                    t = re.sub(r"\bTM\s*\d+\b", " ", t)
                    t = re.sub(r"(?<![Α-Ωα-ωἀ-῾])[αβγδεϛΑΒΓΔΕϚ]{3}(?![Α-Ωα-ωἀ-῾])", " ", t)
                    t = re.sub(r"\d+", " ", t)
                    return re.sub(r"\s+", " ", t).strip() if collapse else t

                def _viol_cnt(pairs: list[tuple[str, str]]) -> tuple[int, int]:
                    salt_v = sum(1 for es, zs in pairs if _salt_re.search(es) or _salt_re.search(zs))
                    tail7: Counter[str] = Counter()
                    for _es, zs in pairs:
                        hz = "".join(ch for ch in zs if "\u4e00" <= ch <= "\u9fff")
                        if len(hz) >= 7:
                            tail7[hz[-7:]] += 1
                    t7_v = sum(1 for v in tail7.values() if v > 3)
                    ev_max, zv_max = 0, 0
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
                        ev_max = max(ev_max, sum(1 for v in ec.values() if v > 2))
                        zv_max = max(zv_max, sum(1 for v in zc.values() if v > 2))
                    return salt_v + ev_max, zv_max + t7_v

                h_ev, h_zv = _viol_cnt([(r[10], r[11]) for r in hom_rows])
                c_ev, c_zv = _viol_cnt([(r[3], r[4]) for r in cop_rows])
                p_ev, p_zv = _viol_cnt(conn.execute("SELECT summary_en, summary_zh FROM pgm_papyri_texts").fetchall())

                # Copyright blacklist across all 6 PGM tables
                w6b_blob = " ".join(
                    str(x)
                    for tbl in (
                        "pgm_papyri_texts", "pgm_voces_magicae", "pgm_schemata_templates",
                        "pgm_charakteres_catalog", "pgm_homeromanteion_216", "pgm_coptic_magical_texts",
                    )
                    for row in conn.execute(f"SELECT * FROM {tbl}").fetchall()
                    for x in row
                ).lower()
                w6b_banned = [b for b in PGM_COPYRIGHT_BLACKLIST if b in w6b_blob]

                # Runic 77 poems + 3-era >= 1,500 inscriptions + >= 1,000 WGS84 coordinates
                rp_by_trad = dict(conn.execute("SELECT poem_tradition, COUNT(*) FROM old_norse_rune_poems GROUP BY poem_tradition").fetchall())
                ri_total = conn.execute("SELECT COUNT(*) FROM old_norse_runic_inscriptions").fetchone()[0]
                ri_by_era = dict(conn.execute("SELECT futhark_script, COUNT(*) FROM old_norse_runic_inscriptions GROUP BY futhark_script").fetchall())
                ri_coords = conn.execute(
                    "SELECT COUNT(*) FROM old_norse_runic_inscriptions WHERE latitude IS NOT NULL AND longitude IS NOT NULL"
                ).fetchone()[0]
                fk_bad6b = conn.execute("PRAGMA foreign_key_check;").fetchall()

                if (
                    hom_cnt != 216 or hom_extant < 195 or hom_bad_lac != 0 or acrostic_5 != "ΑΘΗΝΑ"
                    or pgm_total < 160 or pgm_sm < 25
                    or cop_cnt < 50 or cop_fts_cnt != cop_cnt or cop_bad_uni != 0 or cop_bad_wit != 0
                    or greek_sa_leak != 0 or w6b_banned
                    or (h_ev + h_zv + c_ev + c_zv + p_ev + p_zv) != 0
                    or rp_by_trad != {"old_norwegian": 16, "old_icelandic": 16, "anglo_saxon": 29, "abecedarium_nordmannicum": 16}
                    or ri_total < 1500
                    or ri_by_era.get("elder_futhark", 0) < 120
                    or ri_by_era.get("viking_age_younger", 0) < 1100
                    or ri_by_era.get("medieval_runic", 0) < 150
                    or ri_coords < 1000
                    or fk_bad6b
                ):
                    raise ValueError(
                        f"[v5.2 Wave 6B 门禁拦截] hom={hom_cnt}(extant={hom_extant}, bad_lac={hom_bad_lac}, acrostic={acrostic_5}), "
                        f"pgm={pgm_total}(sm={pgm_sm}), cop={cop_cnt}(fts={cop_fts_cnt}, bad_uni={cop_bad_uni}, bad_wit={cop_bad_wit}), "
                        f"sa_leak={greek_sa_leak}, banned={w6b_banned}, tpl={(h_ev,h_zv,c_ev,c_zv,p_ev,p_zv)}, "
                        f"poems={rp_by_trad}, inscr={ri_total}({ri_by_era}, coords={ri_coords}), fk_bad={fk_bad6b}"
                    )
                print(
                    f"[PASS] v5.2 Wave 6B 门禁通过: Homeromanteion(216签/{hom_extant}现存/ΑΘΗΝΑ藏头) + "
                    f"PGM({pgm_total}篇/Suppl.Mag.={pgm_sm}) + Coptic({cop_cnt}篇单表ODbL隔离) + "
                    f"Runic(77节四诗/{ri_total}条三时代铭文/{ri_coords}条WGS84坐标)"
                )
            if args.require_wave6c_deepening:
                import sys as _sys
                if str(ROOT) not in _sys.path:
                    _sys.path.insert(0, str(ROOT))
                from mcp_server.engines.build_hebrew_gematria import compute_advanced_hebrew_gematria, derive_ana_bekoach_42_name

                core_tbls = [
                    r[0] for r in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '%_fts%'"
                    ).fetchall()
                ]
                wit_cnt = conn.execute("SELECT COUNT(*) FROM witnesses").fetchone()[0]
                schema_cnt = len(list((ROOT / "schema").glob("*.json")))

                # 1. Kabbalah Wave 6C checks
                sy64_rows = conn.execute(
                    "SELECT verse_id, chapter, mishnah, witness_id, english_kalisch_1877, kalisch_witness_id FROM kabbalah_sefer_yetzirah_verses ORDER BY chapter, mishnah"
                ).fetchall()
                sy64_cnt = len(sy64_rows)
                sy_fts_cnt = conn.execute("SELECT COUNT(*) FROM kabbalah_sy_fts").fetchone()[0]
                kalisch_sentinel = "[Not present in Kalisch 1877 Short Recension base text; attested in Gra/Long recension]"
                kalisch_att = sum(1 for r in sy64_rows if r[4] and r[4] != kalisch_sentinel)
                kalisch_lac = sum(1 for r in sy64_rows if r[4] == kalisch_sentinel)
                seph_cnt = conn.execute("SELECT COUNT(*) FROM kabbalah_sephiroth_10").fetchone()[0]
                path_cnt = conn.execute("SELECT COUNT(*) FROM kabbalah_tree_paths_22").fetchone()[0]
                kircher_p_cnt = conn.execute("SELECT COUNT(*) FROM kabbalah_tree_paths_22 WHERE kircher_witness_id = 'kircher_1652_oedipus_aegyptiacus'").fetchone()[0]
                adv_yhvh = compute_advanced_hebrew_gematria("יהוה")
                milui_4 = (
                    adv_yhvh["milui_four_worlds"]["av_72"]["value"],
                    adv_yhvh["milui_four_worlds"]["sag_63"]["value"],
                    adv_yhvh["milui_four_worlds"]["mah_45"]["value"],
                    adv_yhvh["milui_four_worlds"]["ban_52"]["value"],
                )
                ana42 = derive_ana_bekoach_42_name()
                kab6c_blob = " ".join(
                    str(x)
                    for tbl in ("kabbalah_sefer_yetzirah_verses", "kabbalah_sephiroth_10", "kabbalah_tree_paths_22")
                    for row in conn.execute(f"SELECT * FROM {tbl}").fetchall()
                    for x in row
                ).lower()
                kab6c_banned = [b for b in (*COPYRIGHT_BLACKLIST, "tarot", "major arcana") if b in kab6c_blob]

                # 2. Solomon Wave 6C checks
                b1_rows = conn.execute("SELECT entity_id, summary_en, summary_zh FROM solomon_book1_chapters ORDER BY chapter_number").fetchall()
                b1_v_cnt = conn.execute("SELECT COUNT(*) FROM solomon_book1_chapter_verses").fetchone()[0]
                b2_cnt = conn.execute("SELECT COUNT(*) FROM solomon_book2_rituals").fetchone()[0]
                b2_v_cnt = conn.execute("SELECT COUNT(*) FROM solomon_book2_ritual_verses").fetchone()[0]
                mv_rows = conn.execute("SELECT variant_id, pentacle_id, witness_id, philological_note_en, philological_note_zh FROM solomon_manuscript_variants").fetchall()
                mv_pents = len({r[1] for r in mv_rows})
                mv_gol = sum(1 for r in mv_rows if r[2] == "gollancz_1914_maphteah_shelomo")

                # 3. Enochian Wave 6C checks
                wt_cnt = conn.execute("SELECT COUNT(*) FROM enochian_watchtower_hierarchy").fetchone()[0]
                wt_bad_lin = conn.execute("SELECT COUNT(*) FROM enochian_watchtower_hierarchy WHERE lineage_provenance != 'dee_kelley_1584_manuscript'").fetchone()[0]
                loag_rows = conn.execute("SELECT leaf_number, transcription_completeness, scholarly_note_en, scholarly_note_zh FROM enochian_loagaeth_leaves ORDER BY leaf_number").fetchall()
                loag_bad_comp = sum(1 for r in loag_rows if r[1] != "catalog_and_incipit_verified")
                gov_col_cnt = len(conn.execute("PRAGMA table_info(enochian_governors)").fetchall())
                geo_rows = conn.execute("SELECT governor_number, toponym_status, approx_lat, approx_lon, philological_note_en, philological_note_zh FROM enochian_governor_geography_91 ORDER BY governor_number").fetchall()
                geo_bad_unm = sum(1 for r in geo_rows if r[1] == "dee_angelic_chorographic_unmapped" and (r[2] is not None or r[3] is not None))
                geo_mapped = sum(1 for r in geo_rows if r[1] != "dee_angelic_chorographic_unmapped" and r[2] is not None and r[3] is not None)

                # 4. Desensitized semantic-skeleton anti-salting gate across all Wave 6C bilingual prose tables
                _w6c_salt_re = re.compile(r"§\d+|#\d+·TM|\)#\d+|#\d+|\b[a-zA-Z’']{2,}/[a-zA-Z’']{2,}\b")

                def _w6c_skel(txt: str, collapse: bool) -> str:
                    t = re.sub(r"«[^»]*»|「[^」]*」", " ", txt)
                    t = re.sub(r"\d+", " ", t)
                    return re.sub(r"\s+", " ", t).strip() if collapse else t

                def _w6c_viol(pairs: list[tuple[str, str]]) -> tuple[int, int]:
                    sv = sum(1 for es, zs in pairs if _w6c_salt_re.search(es) or _w6c_salt_re.search(zs))
                    t7: Counter[str] = Counter()
                    for _es, zs in pairs:
                        hz = "".join(ch for ch in zs if "一" <= ch <= "鿿")
                        if len(hz) >= 7:
                            t7[hz[-7:]] += 1
                    t7v = sum(1 for v in t7.values() if v > 3)
                    evm, zvm = 0, 0
                    for col_sp in (False, True):
                        ec: Counter[str] = Counter()
                        zc: Counter[str] = Counter()
                        for er, zr in pairs:
                            es, zs = _w6c_skel(er, col_sp), _w6c_skel(zr, col_sp)
                            for sb in {es[i : i + 38] for i in range(max(0, len(es) - 37))}:
                                ec[sb] += 1
                            for sb in {zs[i : i + 14] for i in range(max(0, len(zs) - 13))}:
                                zc[sb] += 1
                        evm = max(evm, sum(1 for v in ec.values() if v > 2))
                        zvm = max(zvm, sum(1 for v in zc.values() if v > 2))
                    return sv + evm, zvm + t7v

                b1_v = _w6c_viol([(r[1], r[2]) for r in b1_rows])
                mv_v = _w6c_viol([(r[3], r[4]) for r in mv_rows])
                lg_v = _w6c_viol([(r[2], r[3]) for r in loag_rows])
                gg_v = _w6c_viol([(r[4], r[5]) for r in geo_rows])
                fk_bad6c = conn.execute("PRAGMA foreign_key_check;").fetchall()

                if (
                    len(core_tbls) < 60 or wit_cnt < 27 or schema_cnt < 41
                    or sy64_cnt != 64 or sy_fts_cnt != 64 or kalisch_att < 58 or kalisch_lac < 1
                    or seph_cnt != 10 or path_cnt != 22 or kircher_p_cnt != 22
                    or milui_4 != (72, 63, 45, 52)
                    or ana42["full_42_letter_name"] != "אבגיתץקרעשטןנגדיכשבטרצתגחקבטנעיגלפזקשקוצית"
                    or kab6c_banned
                    or len(b1_rows) != 18 or b1_v_cnt < 50 or b2_cnt != 23 or b2_v_cnt < 25
                    or len(mv_rows) < 55 or mv_pents != 44 or mv_gol < 10
                    or wt_cnt != 400 or wt_bad_lin != 0
                    or len(loag_rows) != 49 or loag_bad_comp != 0
                    or gov_col_cnt != 11 or len(geo_rows) != 91 or geo_bad_unm != 0 or geo_mapped < 65
                    or any(x != 0 for x in (*b1_v, *mv_v, *lg_v, *gg_v))
                    or fk_bad6c
                ):
                    raise ValueError(
                        f"[v5.3 Wave 6C 门禁拦截] tables={len(core_tbls)}/60, wit={wit_cnt}/27, schemas={schema_cnt}/41, "
                        f"sy={sy64_cnt}(fts={sy_fts_cnt}, kalisch_att={kalisch_att}, lac={kalisch_lac}), seph={seph_cnt}, paths={path_cnt}, "
                        f"milui={milui_4}, kab_banned={kab6c_banned}, b1={len(b1_rows)}({b1_v_cnt}v), b2={b2_cnt}({b2_v_cnt}v), "
                        f"mv={len(mv_rows)}(pents={mv_pents}/44, gol={mv_gol}), wt={wt_cnt}(bad_lin={wt_bad_lin}), "
                        f"loag={len(loag_rows)}(bad={loag_bad_comp}), gov_cols={gov_col_cnt}, geo={len(geo_rows)}(mapped={geo_mapped}, bad_unm={geo_bad_unm}), "
                        f"skel={(b1_v, mv_v, lg_v, gg_v)}, fk_bad={fk_bad6c}"
                    )
                print(
                    f"[PASS] v5.3 Wave 6C 门禁通过: {len(core_tbls)}核心表/{wit_cnt}见证源/{schema_cnt} Schema | "
                    f"Kabbalah(SY=64/10原质/22路径三传本/四界Milui=72-63-45-52/42字母神名) + "
                    f"Solomon(Book I=18章/Book II=23章/异文={len(mv_rows)}覆盖44/44护符含Gollancz={mv_gol}) + "
                    f"Enochian(400双谱系瞭望塔实体/49叶Loagaeth目录/91总督托勒密地理)"
                )
            if args.require_wave6d_deepening:
                import hashlib as _hl
                import sys as _sys6d
                if str(ROOT) not in _sys6d.path:
                    _sys6d.path.insert(0, str(ROOT))
                from mcp_server.geomancy_engine import project_astronomical_geomancy_chart

                core_tbls6d = [
                    r[0] for r in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '%_fts%'"
                    ).fetchall()
                ]
                wit_map6d = dict(conn.execute("SELECT witness_id, license FROM witnesses").fetchall())
                schema_cnt6d = len(list((ROOT / "schema").glob("*.json")))

                req_new_wits = {
                    "agrippa_1533_cologne_latin": "PD",
                    "hermes_de_xv_stellis_latin_1508": "PD",
                    "maier_1618_atalanta_fugiens": "PDM",
                    "gessmann_1906_geheimsymbole": "PD",
                }
                bad_wits6d = [wid for wid, lic in req_new_wits.items() if wit_map6d.get(wid) != lic]

                # 1. Agrippa 1533 Latin natural correspondences & 21 woodcut seals/characters
                ag_corr_rows = conn.execute(
                    "SELECT correspondence_id, governing_body, domain_category, latin_1533_excerpt, latin_witness_id, natural_virtue_en, natural_virtue_zh "
                    "FROM agrippa_natural_correspondences"
                ).fetchall()
                ag_bodies = {r[1] for r in ag_corr_rows}
                ag_cats = {r[2] for r in ag_corr_rows}
                ag_bad_lat = sum(1 for r in ag_corr_rows if not r[3] or len(r[3].strip()) < 15 or r[4] != "agrippa_1533_cologne_latin")

                ag_seal_rows = conn.execute(
                    "SELECT seal_id, planet, artifact_kind, primitives_json, primitives_sha256, witness_id, structural_description_en, structural_description_zh "
                    "FROM agrippa_planetary_seals_and_characters"
                ).fetchall()
                ag_seal_shas = {r[4] for r in ag_seal_rows}
                ag_grid_sigs = set()
                ag_coord_oob = 0
                for r in ag_seal_rows:
                    prims = json.loads(r[3])
                    pts_q = set()
                    for pr in prims:
                        k = pr.get("type") or pr.get("kind")
                        if k == "path":
                            nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", pr["d"])]
                            if any(abs(v) > 1.001 for v in nums):
                                ag_coord_oob += 1
                            for idx_p in range(0, len(nums) - 1, 2):
                                pts_q.add((k, round(nums[idx_p] / 0.05), round(nums[idx_p + 1] / 0.05)))
                        elif k == "circle":
                            cx_v, cy_v, rv = float(pr["cx"]), float(pr["cy"]), float(pr["r"])
                            if abs(cx_v) + rv > 1.001 or abs(cy_v) + rv > 1.001:
                                ag_coord_oob += 1
                            pts_q.add((k, round(cx_v / 0.05), round(cy_v / 0.05), round(rv / 0.05)))
                    ag_grid_sigs.add(frozenset(pts_q))

                # 2. Picatrix 49 planetary images, 7 petitions, 15 Hermes Latin stars + copyright scan
                pic_img_rows = conn.execute(
                    "SELECT image_id, planet, image_index_in_planet, latin_excerpt, iconography_en, iconography_zh, ritual_purpose_en, ritual_purpose_zh "
                    "FROM picatrix_planetary_images"
                ).fetchall()
                pic_pet_rows = conn.execute(
                    "SELECT petition_id, planet, suffumigation_recipe_latin, suffumigation_summary_en, suffumigation_summary_zh, petition_domains_en, petition_domains_zh "
                    "FROM picatrix_planetary_petitions"
                ).fetchall()
                herm_rows = conn.execute(
                    "SELECT star_index, hermes_latin_excerpt, talisman_operation_en, talisman_operation_zh, hermes_witness_id "
                    "FROM behenian_hermes_latin_concordance"
                ).fetchall()
                pic6d_blob = " ".join(
                    str(x)
                    for tbl in ("picatrix_planetary_images", "picatrix_planetary_petitions", "behenian_hermes_latin_concordance")
                    for row in conn.execute(f"SELECT * FROM {tbl}").fetchall()
                    for x in row
                ).lower()
                pic6d_banned = [
                    b for b in ("john michael greer", "christopher warnock", "dan attrell", "david porreca", "david pingree", "nigel jackson", "regulus hess")
                    if b in pic6d_blob
                ]

                # 3. Geomancy 128 GF(2)^4 court triads & Gerard astronomical geomancy coupling
                triad_rows = conn.execute(
                    "SELECT triad_id, right_witness_id, left_witness_id, judge_figure_id, witness_parity_class, triad_synthesis_en, triad_synthesis_zh "
                    "FROM geomancy_court_triads_128"
                ).fetchall()
                fig_rows_map = {
                    fid: tuple(json.loads(rj))
                    for fid, rj in conn.execute("SELECT figure_id, rows_json FROM geomancy_figures_16").fetchall()
                }
                rows_to_fig = {v: k for k, v in fig_rows_map.items()}
                triad_xor_bad = 0
                even_triads = odd_triads = 0
                for tr in triad_rows:
                    rw_b = fig_rows_map[tr[1]]
                    lw_b = fig_rows_map[tr[2]]
                    exp_j = rows_to_fig[tuple(1 if (a + b) % 2 == 1 else 2 for a, b in zip(rw_b, lw_b))]
                    if exp_j != tr[3]:
                        triad_xor_bad += 1
                    if tr[4] == "even_pair":
                        even_triads += 1
                    elif tr[4] == "odd_pair":
                        odd_triads += 1
                astro_geo = project_astronomical_geomancy_chart(
                    deterministic_seed="certify-wave6d-gerard",
                    utc_iso="2026-03-20T12:00:00Z",
                    lat=51.5074,
                    lon=-0.1278,
                    sqlite_path=args.sqlite,
                )
                astro_geo_ok = (
                    len(astro_geo.get("projected_horoscope_houses", {})) == 12
                    and bool(astro_geo.get("geomantic_shield_and_court", {}).get("court_summary", {}).get("court_triad_judgment"))
                    and "north_node" in astro_geo.get("celestial_bodies", {})
                    and "south_node" in astro_geo.get("celestial_bodies", {})
                )

                # 4. Alchemy 86 Decknamen (zero SA) & 50 1618 Atalanta Fugiens emblems + 3-voice fugues
                deck_rows = conn.execute(
                    "SELECT deckname_id, allegorical_domain, disambiguation_note_en, disambiguation_note_zh, witness_id "
                    "FROM alchemy_decknamen_concordance"
                ).fetchall()
                deck_domains = {r[1] for r in deck_rows}
                atal_rows = conn.execute(
                    "SELECT emblem_number, latin_epigram_6lines, fugue_spec_json, iconography_en, iconography_zh, discourse_gist_en, discourse_gist_zh, witness_id "
                    "FROM alchemy_atalanta_emblems_50 ORDER BY emblem_number"
                ).fetchall()
                atal_bad_epigram = sum(1 for r in atal_rows if len([ln for ln in r[1].splitlines() if ln.strip()]) != 6)
                atal_bad_fugue = 0
                for r in atal_rows:
                    fspec = json.loads(r[2])
                    v_cf = fspec.get("pomum_morans_cantus_firmus", [])
                    v_dux = fspec.get("atalanta_fugiens_dux", [])
                    v_com = fspec.get("hippomenes_sequens_comes", [])
                    if fspec.get("voices") != 3 or min(len(v_cf), len(v_dux), len(v_com)) < 8:
                        atal_bad_fugue += 1

                alch_sa_leak6d = 0
                for atbl in (
                    "alchemy_lexicon_entries",
                    "alchemy_symbols_123",
                    "alchemy_operations_12",
                    "alchemy_decknamen_concordance",
                    "alchemy_atalanta_emblems_50",
                ):
                    alch_sa_leak6d += conn.execute(
                        f"SELECT COUNT(*) FROM {atbl} t JOIN witnesses w ON t.witness_id = w.witness_id "
                        "WHERE UPPER(w.license) LIKE '%SA%' OR UPPER(w.license) LIKE '%ODBL%' OR UPPER(w.license) LIKE '%NC%'"
                    ).fetchone()[0]

                alch6d_full_blob = " ".join(
                    str(x)
                    for tbl in ("alchemy_decknamen_concordance", "alchemy_atalanta_emblems_50")
                    for row in conn.execute(f"SELECT * FROM {tbl}").fetchall()
                    for x in row
                ).lower()
                alch6d_prose_blob = " ".join(
                    f"{r[2]} {r[3]}" for r in deck_rows
                ).lower() + " " + " ".join(
                    f"{r[3]} {r[4]} {r[5]} {r[6]}" for r in atal_rows
                ).lower()
                alch6d_banned = [
                    b for b in ("furnace and fugue", "furnaceandfugue", "joscelyn godwin", "h. m. e. de jong", "helena de jong", "by-nc-nd", "cc-by-nc")
                    if b in alch6d_full_blob
                ] + [
                    pw for pw in ("jungian", "archetype", "collective unconscious", "individuation", "psychotherapy")
                    if pw in alch6d_prose_blob
                ]
                if re.search(r"\bjung\b", alch6d_prose_blob):
                    alch6d_banned.append("jung")

                # 5. Vendored SQLite-WASM integrity & <= 1.2 MiB budget
                wasm_dir = ROOT / "assets" / "wasm"
                wasm_manifest_path = wasm_dir / "manifest_sha256.json"
                wasm_ok = False
                wasm_total_bytes = 0
                if wasm_manifest_path.is_file() and (wasm_dir / "sql-wasm.js").is_file() and (wasm_dir / "sql-wasm.wasm").is_file() and (wasm_dir / "LICENSE-MIT-sqljs.txt").is_file():
                    wman = json.loads(wasm_manifest_path.read_text(encoding="utf-8"))
                    wasm_total_bytes = sum(f.stat().st_size for f in wasm_dir.iterdir() if f.is_file())
                    wasm_ok = (wasm_total_bytes <= 1258291) and all(
                        (wasm_dir / fn_w).is_file()
                        and _hl.sha256((wasm_dir / fn_w).read_bytes()).hexdigest() == meta_w["sha256"]
                        for fn_w, meta_w in wman.get("files", {}).items()
                    )

                # 6. Desensitized semantic-skeleton anti-salting gate across all 11 bilingual prose pairs of the 8 Wave 6D tables
                _w6d_salt_re = re.compile(r"§\d+|#\d+·TM|\)#\d+|#\d+|[a-zA-Z’']{2,}/[a-zA-Z’']{2,}")

                def _w6d_skel(txt: str, collapse: bool) -> str:
                    t = re.sub(r"«[^»]*»|「[^」]*」", " ", txt)
                    t = re.sub(r"\d+", " ", t)
                    return re.sub(r"\s+", " ", t).strip() if collapse else t

                def _w6d_viol(pairs: list[tuple[str, str]]) -> tuple[int, int]:
                    sv = sum(1 for es, zs in pairs if _w6d_salt_re.search(es) or _w6d_salt_re.search(zs))
                    t7: Counter[str] = Counter()
                    for _es, zs in pairs:
                        hz = "".join(ch for ch in zs if "一" <= ch <= "鿿")
                        if len(hz) >= 7:
                            t7[hz[-7:]] += 1
                    t7v = sum(1 for v in t7.values() if v > 3)
                    evm, zvm = 0, 0
                    for col_sp in (False, True):
                        ec: Counter[str] = Counter()
                        zc: Counter[str] = Counter()
                        for er, zr in pairs:
                            es, zs = _w6d_skel(er, col_sp), _w6d_skel(zr, col_sp)
                            for sb in {es[i : i + 38] for i in range(max(0, len(es) - 37))}:
                                ec[sb] += 1
                            for sb in {zs[i : i + 14] for i in range(max(0, len(zs) - 13))}:
                                zc[sb] += 1
                        evm = max(evm, sum(1 for v in ec.values() if v > 2))
                        zvm = max(zvm, sum(1 for v in zc.values() if v > 2))
                    return sv + evm, zvm + t7v

                w6d_skel_checks = {
                    "ag_corr": _w6d_viol([(r[5], r[6]) for r in ag_corr_rows]),
                    "ag_seals": _w6d_viol([(r[6], r[7]) for r in ag_seal_rows]),
                    "pic_icon": _w6d_viol([(r[4], r[5]) for r in pic_img_rows]),
                    "pic_purp": _w6d_viol([(r[6], r[7]) for r in pic_img_rows]),
                    "pet_suff": _w6d_viol([(r[3], r[4]) for r in pic_pet_rows]),
                    "pet_dom": _w6d_viol([(r[5], r[6]) for r in pic_pet_rows]),
                    "herm_op": _w6d_viol([(r[2], r[3]) for r in herm_rows]),
                    "geo_triad": _w6d_viol([(r[5], r[6]) for r in triad_rows]),
                    "alch_deck": _w6d_viol([(r[2], r[3]) for r in deck_rows]),
                    "atal_icon": _w6d_viol([(r[3], r[4]) for r in atal_rows]),
                    "atal_disc": _w6d_viol([(r[5], r[6]) for r in atal_rows]),
                }
                w6d_skel_bad = {k: v for k, v in w6d_skel_checks.items() if v != (0, 0)}
                fk_bad6d = conn.execute("PRAGMA foreign_key_check;").fetchall()

                if (
                    len(core_tbls6d) != 68 or len(wit_map6d) != 31 or schema_cnt6d != 49 or bad_wits6d
                    or len(ag_corr_rows) < 60 or len(ag_bodies) != 11 or len(ag_cats) != 7 or ag_bad_lat != 0
                    or len(ag_seal_rows) != 21 or len(ag_seal_shas) != 21 or len(ag_grid_sigs) != 21 or ag_coord_oob != 0
                    or len(pic_img_rows) != 49 or len(pic_pet_rows) != 7 or len(herm_rows) != 15 or pic6d_banned
                    or len(triad_rows) != 128 or triad_xor_bad != 0 or even_triads != 64 or odd_triads != 64 or not astro_geo_ok
                    or len(deck_rows) < 80 or len(deck_domains) != 5 or alch_sa_leak6d != 0
                    or len(atal_rows) != 50 or atal_bad_epigram != 0 or atal_bad_fugue != 0 or alch6d_banned
                    or not wasm_ok
                    or w6d_skel_bad
                    or fk_bad6d
                ):
                    raise ValueError(
                        f"[v6.0 Wave 6D 门禁拦截] tables={len(core_tbls6d)}/68, wit={len(wit_map6d)}/31(bad={bad_wits6d}), schemas={schema_cnt6d}/49, "
                        f"ag_corr={len(ag_corr_rows)}(bodies={len(ag_bodies)}, cats={len(ag_cats)}, bad_lat={ag_bad_lat}), "
                        f"ag_seals={len(ag_seal_rows)}(shas={len(ag_seal_shas)}, grid={len(ag_grid_sigs)}, oob={ag_coord_oob}), "
                        f"pic=({len(pic_img_rows)},{len(pic_pet_rows)},{len(herm_rows)}, banned={pic6d_banned}), "
                        f"triads={len(triad_rows)}(xor_bad={triad_xor_bad}, even={even_triads}, odd={odd_triads}, astro={astro_geo_ok}), "
                        f"deck={len(deck_rows)}(doms={len(deck_domains)}, sa_leak={alch_sa_leak6d}), "
                        f"atal={len(atal_rows)}(epig_bad={atal_bad_epigram}, fug_bad={atal_bad_fugue}, banned={alch6d_banned}), "
                        f"wasm_ok={wasm_ok}({wasm_total_bytes}B), skel_bad={w6d_skel_bad}, fk_bad={fk_bad6d}"
                    )
                print(
                    f"[PASS] v6.0 Wave 6D 门禁通过: 68核心表/31见证源/49 Schema | "
                    f"Agrippa(1533拉丁物性={len(ag_corr_rows)}/21木刻本印0.05网格唯一) + "
                    f"Picatrix(49行星图像/7祝祷/15赫耳墨斯恒星拉丁母本) + "
                    f"Geomancy(128法庭三联XOR完备/杰拉德星占土占耦合) + "
                    f"Alchemy({len(deck_rows)}隐语零SA污染/50阿塔兰忒六行铭诗与三声部赋格) + "
                    f"SQLite-WASM({wasm_total_bytes}B<=1.2MiB)"
                )
        finally:
            conn.close()


if __name__ == "__main__":
    try: main()
    except Exception as exc: print(f"\n[CERTIFICATION FAILED] {exc}", file=sys.stderr); sys.exit(1)
