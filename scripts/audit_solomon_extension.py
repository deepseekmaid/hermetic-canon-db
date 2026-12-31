"""审计所罗门 44 护符、Book I 全 18 章、Book II 全 23 章仪轨与多抄本/Gollancz 1914 异文校勘表，并编入 dist/canon.sqlite。"""
from collections import Counter
import json, math, re, sqlite3, sys
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
SOL_DIR = ROOT / "traditions" / "solomon_clavicula_1889"
SCHEMA_PATH = ROOT / "schema" / "solomon_pentacle.schema.json"
PENTACLES_PATH = SOL_DIR / "pentacles.json"
WITNESSES_PATH = ROOT / "sources" / "witnesses.json"
SQLITE_PATH = ROOT / "dist" / "canon.sqlite"
BOOK1_SCHEMA_PATH, BOOK1_PATH = ROOT / "schema" / "solomon_book1_chapter.schema.json", SOL_DIR / "book1_chapters.json"
BOOK2_SCHEMA_PATH, BOOK2_PATH = ROOT / "schema" / "solomon_book2_ritual.schema.json", SOL_DIR / "book2_rituals.json"
VARIANTS_SCHEMA_PATH, VARIANTS_PATH = ROOT / "schema" / "solomon_manuscript_variant.schema.json", SOL_DIR / "manuscript_variants.json"

FORBIDDEN_MODERN_ASTRO_GLYPHS = set("♄♃♂♏☉♀☿☽♈♉♊♋♌♍♎♐♑♒♓")
SAFE_SVG_PATH_RE = re.compile(r"^[MmLlHhVvCcSsQqTtAaZz0-9\s,\.\-\+]+$")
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


def audit_geometry_invariants(p: dict):
    eid, ring, g = p["entity_id"], p["outer_ring"], p["geometry_spec"]
    raw_g = json.dumps(g, ensure_ascii=False)
    bad = sorted(ch for ch in FORBIDDEN_MODERN_ASTRO_GLYPHS if ch in raw_g)
    if bad:
        raise ValueError(f"[符号污染错误] {eid} geometry_spec 含现代占星 Unicode 占位符: {bad}")
    if ring["ring_ratio_inner"] >= ring["ring_ratio_outer"] - 0.05:
        raise ValueError(f"[几何错误] {eid} 外环通道过窄")
    arch = g["archetype"]
    if arch == "letter_grid":
        n, cells = g["grid_size"], g["cells"]
        if len(cells) != n or any(len(row) != n for row in cells):
            raise ValueError(f"[几何错误] {eid} letter_grid 维度错误")
        if g["is_double_palindrome"]:
            for r in range(n):
                for c in range(n):
                    if cells[r][c] != cells[c][r] or cells[r][c] != cells[n - 1 - r][n - 1 - c]:
                        raise ValueError(f"[回文校验失败] {eid} at ({r},{c})")
    elif arch == "concentric_rings":
        ratios, texts = g["ring_ratios"], g["ring_texts"]
        if len(ratios) != len(texts) or any(ratios[i] <= ratios[i + 1] + 0.06 for i in range(len(ratios) - 1)):
            raise ValueError(f"[几何错误] {eid} concentric_rings 半径必须严格递减")
    elif arch == "geometric_star":
        if g["step"] >= g["points"] / 2.0:
            raise ValueError(f"[几何错误] {eid} geometric_star step 越界")
    elif arch == "exact_vector_plate":
        prims = g.get("primitives", [])
        if not prims:
            raise ValueError(f"[几何错误] {eid} exact_vector_plate 缺少 primitives")
        for idx, pr in enumerate(prims):
            kind = pr["kind"]
            if kind == "path":
                d_val = pr["d_norm"].strip()
                if not SAFE_SVG_PATH_RE.match(d_val) or d_val[0] not in ("M", "m"):
                    raise ValueError(f"[SVG Path 安全校验失败] {eid} primitive#{idx}: {d_val!r}")
            elif kind == "line":
                coords = (pr["x1"], pr["y1"], pr["x2"], pr["y2"])
                if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and -1.05 <= v <= 1.05 for v in coords):
                    raise ValueError(f"[坐标越界] {eid} line#{idx}")
            elif kind == "circle":
                if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in (pr["cx"], pr["cy"], pr["r"])):
                    raise ValueError(f"[坐标异常] {eid} circle#{idx}")
            elif kind == "polygon":
                if len(pr["points"]) < 3:
                    raise ValueError(f"[多边形顶点数不足] {eid} polygon#{idx}")


def _validate_schema(data: object, schema_path: Path, label: str) -> None:
    errs = sorted(
        Draft202012Validator(json.loads(schema_path.read_text(encoding="utf-8")), format_checker=FormatChecker()).iter_errors(data),
        key=lambda e: list(e.path),
    )
    if errs:
        raise ValueError(f"{label} Schema 校验失败:\n" + "\n".join(f"  - {list(e.path)}: {e.message}" for e in errs[:10]))


def main():
    pentacles = json.loads(PENTACLES_PATH.read_text(encoding="utf-8"))
    witness_ids = {w["witness_id"] for w in json.loads(WITNESSES_PATH.read_text(encoding="utf-8"))}
    _validate_schema(pentacles, SCHEMA_PATH, "Pentacles")
    pentacle_id_set = set()
    for p in pentacles:
        if p["witness_id"] not in witness_ids:
            raise ValueError(f"[孤儿文献] {p['entity_id']}")
        audit_geometry_invariants(p)
        pentacle_id_set.add(p["entity_id"])

    conn = sqlite3.connect(SQLITE_PATH)
    cur = conn.cursor()
    cur.execute("PRAGMA foreign_keys = ON;")
    cur.executescript("""
        DROP TABLE IF EXISTS solomon_manuscript_variants;
        DROP TABLE IF EXISTS solomon_book1_chapter_verses;
        DROP TABLE IF EXISTS solomon_book1_chapters;
        DROP TABLE IF EXISTS solomon_book2_ritual_verses;
        DROP TABLE IF EXISTS solomon_book2_rituals;
        DROP TABLE IF EXISTS solomon_pentacle_verses;
        DROP TABLE IF EXISTS solomon_pentacles;
        CREATE TABLE solomon_pentacles (entity_id TEXT NOT NULL, tradition_id TEXT NOT NULL CHECK (tradition_id = 'solomon_clavicula_1889'), planet TEXT NOT NULL, pentacle_number INTEGER NOT NULL CHECK (pentacle_number BETWEEN 1 AND 7), mathers_plate TEXT NOT NULL, mathers_figure INTEGER NOT NULL UNIQUE, traditional_purpose TEXT NOT NULL, inner_geometry_fidelity TEXT NOT NULL CHECK (inner_geometry_fidelity IN ('exact_plate_transcription', 'schematic_placeholder')), orthography_note TEXT NOT NULL DEFAULT '', ritual_spec_json TEXT NOT NULL, outer_ring_mode TEXT NOT NULL CHECK (outer_ring_mode IN ('biblical_osis', 'angelic_names', 'latin_formula')), outer_ring_config_json TEXT NOT NULL, geometry_archetype TEXT NOT NULL, geometry_spec_json TEXT NOT NULL, plate_verification_json TEXT NOT NULL DEFAULT '{}', witness_id TEXT NOT NULL REFERENCES witnesses(witness_id), locator TEXT NOT NULL, PRIMARY KEY (entity_id, tradition_id), UNIQUE (planet, pentacle_number), FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id));
        CREATE TABLE solomon_pentacle_verses (pentacle_id TEXT NOT NULL, tradition_id TEXT NOT NULL CHECK (tradition_id = 'solomon_clavicula_1889'), seq_order INTEGER NOT NULL CHECK (seq_order >= 1), osis_id TEXT NOT NULL REFERENCES hebrew_verses(osis_id), mathers_citation TEXT NOT NULL, word_start INTEGER, word_end INTEGER, numbering_note TEXT NOT NULL DEFAULT '', PRIMARY KEY (pentacle_id, seq_order), FOREIGN KEY (pentacle_id, tradition_id) REFERENCES solomon_pentacles(entity_id, tradition_id));
    """)
    verse_cache = {row[0]: row[1].split() for row in cur.execute("SELECT osis_id, consonantal_hebrew FROM hebrew_verses").fetchall()}
    is_full_wlc = len(verse_cache) >= 2000
    total_links = 0
    for p in pentacles:
        ring = p["outer_ring"]
        ring_cfg = {k: v for k, v in ring.items() if k != "verse_refs"}
        cur.execute(
            "INSERT INTO solomon_pentacles VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                p["entity_id"], p["tradition_id"], p["planet"], p["pentacle_number"], p["mathers_plate"],
                p["mathers_figure"], p["traditional_purpose"], p["inner_geometry_fidelity"],
                p.get("orthography_note", ""), json.dumps(p["ritual_spec"], ensure_ascii=False),
                ring["mode"], json.dumps(ring_cfg, ensure_ascii=False), p["geometry_spec"]["archetype"],
                json.dumps(p["geometry_spec"], ensure_ascii=False), json.dumps(p.get("plate_verification", {}), ensure_ascii=False),
                p["witness_id"], p["locator"],
            ),
        )
        if ring["mode"] == "biblical_osis":
            for ref in ring.get("verse_refs", []):
                oid = ref["osis_id"]
                if oid not in verse_cache:
                    raise ValueError(f"[外键缺失] {p['entity_id']} -> {oid}")
                words, ws, we = verse_cache[oid], ref.get("word_start"), ref.get("word_end")
                if (ws is not None and (ws < 0 or ws >= len(words))) or (we is not None and (we <= (ws or 0) or we > len(words))):
                    raise ValueError(f"[切片越界] {p['entity_id']} {ws}:{we}")
                cur.execute(
                    "INSERT INTO solomon_pentacle_verses VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (p["entity_id"], p["tradition_id"], ref["seq_order"], oid, ref["mathers_citation"], ws, we, ref.get("numbering_note", "")),
                )
                total_links += 1

    # Wave 6C: Audit & load Key of Solomon Book I complete 18 chapters + WLC verse FKs
    book1_cnt = 0
    book1_verse_cnt = 0
    cur.executescript("""
        CREATE TABLE solomon_book1_chapters (
            entity_id TEXT NOT NULL,
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'solomon_clavicula_1889'),
            chapter_number INTEGER NOT NULL UNIQUE CHECK (chapter_number BETWEEN 1 AND 18),
            chapter_roman TEXT NOT NULL UNIQUE,
            category TEXT NOT NULL,
            title TEXT NOT NULL,
            planetary_correspondence TEXT NOT NULL,
            divine_names_invoked_json TEXT NOT NULL,
            summary_en TEXT NOT NULL,
            summary_zh TEXT NOT NULL,
            excerpt_en TEXT NOT NULL,
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            locator TEXT NOT NULL,
            PRIMARY KEY (entity_id, tradition_id),
            FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
        );
        CREATE TABLE solomon_book1_chapter_verses (
            chapter_id TEXT NOT NULL,
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'solomon_clavicula_1889'),
            seq_order INTEGER NOT NULL CHECK (seq_order >= 1),
            osis_id TEXT NOT NULL REFERENCES hebrew_verses(osis_id),
            mathers_citation TEXT NOT NULL,
            PRIMARY KEY (chapter_id, seq_order),
            FOREIGN KEY (chapter_id, tradition_id) REFERENCES solomon_book1_chapters(entity_id, tradition_id)
        );
    """)
    if not BOOK1_PATH.exists():
        raise FileNotFoundError(f"缺少 Book I 全 18 章语料文件: {BOOK1_PATH}")
    b1_items = json.loads(BOOK1_PATH.read_text(encoding="utf-8"))
    _validate_schema(b1_items, BOOK1_SCHEMA_PATH, "Book I Chapters")
    enforce_prose_skeleton("solomon_book1_chapters", [(it["summary_en"], it["summary_zh"]) for it in b1_items])
    if [it["chapter_number"] for it in sorted(b1_items, key=lambda x: x["chapter_number"])] != list(range(1, 19)):
        raise ValueError("[Book I 章节缺失] chapter_number 必须严格覆盖 1..18")
    for item in b1_items:
        if item["witness_id"] not in witness_ids:
            raise ValueError(f"[孤儿文献] {item['entity_id']}")
        cur.execute(
            "INSERT INTO solomon_book1_chapters VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                item["entity_id"], item["tradition_id"], item["chapter_number"], item["chapter_roman"],
                item["category"], item["title"], item["planetary_correspondence"],
                json.dumps(item["divine_names_invoked"], ensure_ascii=False),
                item["summary_en"], item["summary_zh"], item["excerpt_en"],
                item["witness_id"], item["locator"],
            ),
        )
        book1_cnt += 1
        for vref in item.get("verse_refs", []):
            oid = vref["osis_id"]
            if oid not in verse_cache:
                if is_full_wlc:
                    raise ValueError(f"[Book I 外键缺失] {item['entity_id']} -> {oid}")
                continue
            cur.execute(
                "INSERT INTO solomon_book1_chapter_verses VALUES (?, ?, ?, ?, ?)",
                (item["entity_id"], item["tradition_id"], vref["seq_order"], oid, vref["mathers_citation"]),
            )
            book1_verse_cnt += 1

    # Wave 1 + Wave 6C: Audit & load Key of Solomon Book II complete 23 chapters + WLC verse FKs
    book2_cnt = 0
    book2_verse_cnt = 0
    book2_mode = "full" if is_full_wlc else "smoke_subset"
    cur.executescript("""
        CREATE TABLE solomon_book2_rituals (
            entity_id TEXT NOT NULL,
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'solomon_clavicula_1889'),
            chapter_roman TEXT NOT NULL UNIQUE,
            category TEXT NOT NULL,
            title TEXT NOT NULL,
            planetary_correspondence TEXT NOT NULL,
            materials_json TEXT NOT NULL,
            procedure_summary TEXT NOT NULL,
            consecration_excerpt_en TEXT NOT NULL,
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            locator TEXT NOT NULL,
            PRIMARY KEY (entity_id, tradition_id),
            FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
        );
        CREATE TABLE solomon_book2_ritual_verses (
            ritual_id TEXT NOT NULL,
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'solomon_clavicula_1889'),
            seq_order INTEGER NOT NULL CHECK (seq_order >= 1),
            osis_id TEXT NOT NULL REFERENCES hebrew_verses(osis_id),
            mathers_citation TEXT NOT NULL,
            PRIMARY KEY (ritual_id, seq_order),
            FOREIGN KEY (ritual_id, tradition_id) REFERENCES solomon_book2_rituals(entity_id, tradition_id)
        );
    """)
    if BOOK2_PATH.exists():
        b2_items = json.loads(BOOK2_PATH.read_text(encoding="utf-8"))
        _validate_schema(b2_items, BOOK2_SCHEMA_PATH, "Book II Rituals")
        if len(b2_items) != 23:
            raise ValueError(f"[Book II 章节闭合错误] 期望 23 章 (I..XXIII)，实际 {len(b2_items)}")
        orig_romans = {"I", "IV", "V", "VI", "VIII", "IX", "X", "XI", "XII", "XIV", "XVII", "XVIII", "XIX", "XX"}
        new_b2_pairs = [(it["consecration_excerpt_en"], it["procedure_summary"]) for it in b2_items if it["chapter_roman"] not in orig_romans]
        enforce_prose_skeleton("solomon_book2_new_9", new_b2_pairs)
        for item in b2_items:
            if item["witness_id"] not in witness_ids:
                raise ValueError(f"[孤儿文献] {item['entity_id']}")
            cur.execute(
                "INSERT INTO solomon_book2_rituals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    item["entity_id"], item["tradition_id"], item["chapter_roman"], item["category"],
                    item["title"], item["planetary_correspondence"], json.dumps(item["materials"], ensure_ascii=False),
                    item["procedure_summary"], item["consecration_excerpt_en"], item["witness_id"], item["locator"],
                ),
            )
            book2_cnt += 1
            for vref in item.get("verse_refs", []):
                oid = vref["osis_id"]
                if oid not in verse_cache:
                    if is_full_wlc:
                        raise ValueError(f"[Book II 外键缺失] {item['entity_id']} -> {oid}")
                    continue
                cur.execute(
                    "INSERT INTO solomon_book2_ritual_verses VALUES (?, ?, ?, ?, ?)",
                    (item["entity_id"], item["tradition_id"], vref["seq_order"], oid, vref["mathers_citation"]),
                )
                book2_verse_cnt += 1

    # Wave 6C: Audit & load multi-manuscript & Gollancz 1914 Hebrew facsimile variants (>= 55 rows across all 44 pentacles)
    variants_cnt = 0
    cur.executescript("""
        CREATE TABLE solomon_manuscript_variants (
            variant_id TEXT PRIMARY KEY,
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'solomon_clavicula_1889'),
            pentacle_id TEXT NOT NULL,
            manuscript_siglum TEXT NOT NULL,
            variant_category TEXT NOT NULL CHECK (variant_category IN (
                'hebrew_orthography_scribal',
                'versicle_scripture_diff',
                'color_and_metal_diff',
                'geometry_or_name_diff',
                'hebrew_maphteah_parallel'
            )),
            mathers_1889_reading TEXT NOT NULL,
            wlc_or_manuscript_reading TEXT NOT NULL,
            wlc_osis_id TEXT REFERENCES hebrew_verses(osis_id),
            philological_note_en TEXT NOT NULL,
            philological_note_zh TEXT NOT NULL,
            witness_id TEXT NOT NULL REFERENCES witnesses(witness_id),
            locator TEXT NOT NULL,
            FOREIGN KEY (pentacle_id, tradition_id) REFERENCES solomon_pentacles(entity_id, tradition_id),
            FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id)
        );
    """)
    if not VARIANTS_PATH.exists():
        raise FileNotFoundError(f"缺少所罗门多抄本异文校勘文件: {VARIANTS_PATH}")
    mv_items = json.loads(VARIANTS_PATH.read_text(encoding="utf-8"))
    _validate_schema(mv_items, VARIANTS_SCHEMA_PATH, "Solomon Manuscript Variants")
    enforce_prose_skeleton(
        "solomon_manuscript_variants",
        [(it["philological_note_en"], it["philological_note_zh"]) for it in mv_items],
    )
    canonical_44_ids = {
        f"solomon:{pl}:{n:02d}"
        for pl, hi in (("saturn", 7), ("jupiter", 7), ("mars", 7), ("sun", 7), ("venus", 5), ("mercury", 5), ("moon", 6))
        for n in range(1, hi + 1)
    }
    if {mv["pentacle_id"] for mv in mv_items} != canonical_44_ids:
        raise ValueError("[异文源码覆盖错误] manuscript_variants.json 必须完整覆盖全部 44 枚标准所罗门护符")
    is_full_44_pentacles = len(pentacle_id_set) == 44
    covered_pents = set()
    for mv in mv_items:
        if mv["witness_id"] not in witness_ids:
            raise ValueError(f"[孤儿文献] {mv['variant_id']} -> {mv['witness_id']}")
        if mv["pentacle_id"] not in pentacle_id_set:
            if is_full_44_pentacles:
                raise ValueError(f"[无效护符外键] {mv['variant_id']} -> {mv['pentacle_id']}")
            continue
        oid = mv["wlc_osis_id"]
        if oid is not None and oid not in verse_cache:
            if is_full_wlc:
                raise ValueError(f"[异文表经文外键缺失] {mv['variant_id']} -> {oid}")
            oid = None
        cur.execute(
            "INSERT INTO solomon_manuscript_variants VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                mv["variant_id"], mv["tradition_id"], mv["pentacle_id"], mv["manuscript_siglum"],
                mv["variant_category"], mv["mathers_1889_reading"], mv["wlc_or_manuscript_reading"],
                oid, mv["philological_note_en"], mv["philological_note_zh"], mv["witness_id"], mv["locator"],
            ),
        )
        covered_pents.add(mv["pentacle_id"])
        variants_cnt += 1
    if len(covered_pents) < len(pentacle_id_set):
        raise ValueError(f"[异文覆盖度不足] 仅覆盖 {len(covered_pents)}/{len(pentacle_id_set)} 枚护符")

    if cur.execute("PRAGMA foreign_key_check;").fetchall():
        raise RuntimeError("[外键完整性失败]")
    exact_cnt = sum(1 for p in pentacles if p["inner_geometry_fidelity"] == "exact_plate_transcription")
    schem_cnt = len(pentacles) - exact_cnt
    cur.executemany("INSERT OR REPLACE INTO build_metadata VALUES (?, ?)", [
        ("solomon_pentacles_count", str(len(pentacles))),
        ("solomon_exact_plate_count", str(exact_cnt)),
        ("solomon_schematic_count", str(schem_cnt)),
        ("solomon_book1_chapters_count", str(book1_cnt)),
        ("solomon_book1_chapter_verses_count", str(book1_verse_cnt)),
        ("solomon_book2_rituals_count", str(book2_cnt)),
        ("solomon_book2_ritual_verses_count", str(book2_verse_cnt)),
        ("solomon_book2_mode", book2_mode),
        ("solomon_manuscript_variants_count", str(variants_cnt)),
    ])
    conn.commit()
    conn.close()
    print(
        f"[PASS] 已写入 {len(pentacles)} 枚护符 ({total_links} 条经文外键) + "
        f"Book I {book1_cnt} 章 ({book1_verse_cnt} 条经文外键) + "
        f"Book II {book2_cnt} 章 ({book2_verse_cnt} 条经文外键, mode={book2_mode}) + "
        f"多抄本/Gollancz 异文校勘 {variants_cnt} 条 (覆盖 {len(covered_pents)}/44 护符)。"
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[SOLOMON AUDIT FAILED] {exc}", file=sys.stderr)
        sys.exit(1)
