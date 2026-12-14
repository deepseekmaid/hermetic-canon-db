"""分体系认证门禁（v3.8.2 / 0.10.2）：支持 Picatrix 28/28、所罗门 44/44 与 Wave 1/2/3 全体系纵深门禁。"""
import argparse, datetime as dt, json, sqlite3, sys
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SQLITE_PATH = ROOT / "dist" / "canon.sqlite"
TIER_RANK = {"smoke_fixture": 0, "partial_verified": 1, "verified_canon": 2}
ALL_TRADITIONS = ["agrippa_1533", "picatrix_latin_ms", "solomon_clavicula_1889", "old_norse_runic", "dee_enochian_1580s"]
MIN_FULL_WLC_VERSES, MIN_FULL_SOLOMON_PENTACLES, MIN_FULL_ZOEGA_LEMMAS = 2000, 44, 25000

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
    certs.append({"tradition_id": "old_norse_runic", "certification_tier": "verified_canon" if z_cnt >= MIN_FULL_ZOEGA_LEMMAS else "smoke_fixture", "record_summary": f"Zoëga 1910 闭集词典 {z_cnt} 词条 + FTS5", "blocking_reasons": [] if z_cnt >= MIN_FULL_ZOEGA_LEMMAS else [f"词条数 {z_cnt} < {MIN_FULL_ZOEGA_LEMMAS}"], "evaluated_at_utc": now_iso})

    gt_st, sda_st, gov_st = meta.get("enochian_great_table_status", "synthetic_smoke_fixture"), meta.get("enochian_sigillum_dei_status", "synthetic_smoke_fixture"), meta.get("enochian_governors_status", "synthetic_smoke_fixture")
    gov_cnt = conn.execute("SELECT COUNT(*) FROM enochian_governors").fetchone()[0]
    enoch_blocks = [x for x in [f"great_table={gt_st}" if gt_st != "verified_canon" else "", f"sigillum_dei={sda_st}" if sda_st != "verified_canon" else "", f"governors={gov_cnt}/91 ({gov_st})" if (gov_st != "verified_canon" or gov_cnt != 91) else ""] if x]
    certs.append({"tradition_id": "dee_enochian_1580s", "certification_tier": "verified_canon" if not enoch_blocks else "smoke_fixture", "record_summary": f"21 字母 + 双版瞭望塔 ({gt_st}) + 真神之印 ({sda_st}) + 总督 {gov_cnt}/91", "blocking_reasons": enoch_blocks, "evaluated_at_utc": now_iso})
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
    parser.add_argument("--require-wave2-deepening", action="store_true", help="要求 Wave 2 纵向深化 4 张表（36 旬/15 恒星/61 卢恩诗/>=100 维京铭文）全部达标")
    parser.add_argument("--require-wave3-deepening", action="store_true", help="要求 Wave 3 纵向深化 5 张以诺表（19 基础钥+30 以太天=48 钥/>=200 词条/49 善天使/9 唯一圣器）全部达标")
    args = parser.parse_args(); certs = write_certifications_to_sqlite(args.sqlite)
    for c in certs: print(f"  {c['tradition_id']:<24} : {c['certification_tier']:<17} | {c['record_summary']}")
    if args.strict_traditions:
        enforce_gate(certs, ALL_TRADITIONS if "ALL" in [t.upper() for t in args.strict_traditions] else args.strict_traditions, args.min_tier)
    if args.require_exact_solomon_44 or args.require_picatrix_latin_28 or args.require_wave1_deepening or args.require_wave2_deepening or args.require_wave3_deepening:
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
                if dec_cnt != 36 or star_cnt != 15 or star_uniq != 15 or poem_cnt != 61 or inscr_cnt < 100 or fk_bad2:
                    raise ValueError(f"[v3.7 Wave 2 门禁拦截] decans={dec_cnt}/36, stars={star_cnt}(uniq={star_uniq})/15, poems={poem_cnt}/61, inscr={inscr_cnt}>=100, fk_bad={fk_bad2}")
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
        finally:
            conn.close()


if __name__ == "__main__":
    try: main()
    except Exception as exc: print(f"\n[CERTIFICATION FAILED] {exc}", file=sys.stderr); sys.exit(1)
