"""审计所罗门护符 Schema、9 类几何原语不变量、反现代占星符号污染与 WLC 外键切片，并将两张表编入 dist/canon.sqlite。"""
import json, math, re, sqlite3, sys
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH, PENTACLES_PATH, WITNESSES_PATH, SQLITE_PATH = ROOT / "schema" / "solomon_pentacle.schema.json", ROOT / "traditions" / "solomon_clavicula_1889" / "pentacles.json", ROOT / "sources" / "witnesses.json", ROOT / "dist" / "canon.sqlite"
BOOK2_SCHEMA_PATH, BOOK2_PATH = ROOT / "schema" / "solomon_book2_ritual.schema.json", ROOT / "traditions" / "solomon_clavicula_1889" / "book2_rituals.json"
FORBIDDEN_MODERN_ASTRO_GLYPHS = set("♄♃♂♏☉♀☿☽♈♉♊♋♌♍♎♐♑♒♓")
SAFE_SVG_PATH_RE = re.compile(r"^[MmLlHhVvCcSsQqTtAaZz0-9\s,\.\-\+]+$")

def audit_geometry_invariants(p: dict):
    eid, ring, g = p["entity_id"], p["outer_ring"], p["geometry_spec"]
    raw_g = json.dumps(g, ensure_ascii=False)
    bad = sorted(ch for ch in FORBIDDEN_MODERN_ASTRO_GLYPHS if ch in raw_g)
    if bad: raise ValueError(f"[符号污染错误] {eid} geometry_spec 含现代占星 Unicode 占位符: {bad}")
    if ring["ring_ratio_inner"] >= ring["ring_ratio_outer"] - 0.05: raise ValueError(f"[几何错误] {eid} 外环通道过窄")
    arch = g["archetype"]
    if arch == "letter_grid":
        n, cells = g["grid_size"], g["cells"]
        if len(cells) != n or any(len(row) != n for row in cells): raise ValueError(f"[几何错误] {eid} letter_grid 维度错误")
        if g["is_double_palindrome"]:
            for r in range(n):
                for c in range(n):
                    if cells[r][c] != cells[c][r] or cells[r][c] != cells[n - 1 - r][n - 1 - c]: raise ValueError(f"[回文校验失败] {eid} at ({r},{c})")
    elif arch == "concentric_rings":
        ratios, texts = g["ring_ratios"], g["ring_texts"]
        if len(ratios) != len(texts) or any(ratios[i] <= ratios[i + 1] + 0.06 for i in range(len(ratios) - 1)): raise ValueError(f"[几何错误] {eid} concentric_rings 半径必须严格递减")
    elif arch == "geometric_star":
        if g["step"] >= g["points"] / 2.0: raise ValueError(f"[几何错误] {eid} geometric_star step 越界")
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

def main():
    pentacles, witness_ids = json.loads(PENTACLES_PATH.read_text(encoding="utf-8")), {w["witness_id"] for w in json.loads(WITNESSES_PATH.read_text(encoding="utf-8"))}
    errors = sorted(Draft202012Validator(json.loads(SCHEMA_PATH.read_text(encoding="utf-8")), format_checker=FormatChecker()).iter_errors(pentacles), key=lambda e: list(e.path))
    if errors: raise ValueError("\n".join(f"  - {list(e.path)}: {e.message}" for e in errors[:10]))
    for p in pentacles:
        if p["witness_id"] not in witness_ids: raise ValueError(f"[孤儿文献] {p['entity_id']}")
        audit_geometry_invariants(p)
    conn = sqlite3.connect(SQLITE_PATH); cur = conn.cursor(); cur.execute("PRAGMA foreign_keys = ON;")
    cur.executescript("""
        DROP TABLE IF EXISTS solomon_pentacle_verses; DROP TABLE IF EXISTS solomon_pentacles;
        CREATE TABLE solomon_pentacles (entity_id TEXT NOT NULL, tradition_id TEXT NOT NULL CHECK (tradition_id = 'solomon_clavicula_1889'), planet TEXT NOT NULL, pentacle_number INTEGER NOT NULL CHECK (pentacle_number BETWEEN 1 AND 7), mathers_plate TEXT NOT NULL, mathers_figure INTEGER NOT NULL UNIQUE, traditional_purpose TEXT NOT NULL, inner_geometry_fidelity TEXT NOT NULL CHECK (inner_geometry_fidelity IN ('exact_plate_transcription', 'schematic_placeholder')), orthography_note TEXT NOT NULL DEFAULT '', ritual_spec_json TEXT NOT NULL, outer_ring_mode TEXT NOT NULL CHECK (outer_ring_mode IN ('biblical_osis', 'angelic_names', 'latin_formula')), outer_ring_config_json TEXT NOT NULL, geometry_archetype TEXT NOT NULL, geometry_spec_json TEXT NOT NULL, plate_verification_json TEXT NOT NULL DEFAULT '{}', witness_id TEXT NOT NULL REFERENCES witnesses(witness_id), locator TEXT NOT NULL, PRIMARY KEY (entity_id, tradition_id), UNIQUE (planet, pentacle_number), FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id));
        CREATE TABLE solomon_pentacle_verses (pentacle_id TEXT NOT NULL, tradition_id TEXT NOT NULL CHECK (tradition_id = 'solomon_clavicula_1889'), seq_order INTEGER NOT NULL CHECK (seq_order >= 1), osis_id TEXT NOT NULL REFERENCES hebrew_verses(osis_id), mathers_citation TEXT NOT NULL, word_start INTEGER, word_end INTEGER, numbering_note TEXT NOT NULL DEFAULT '', PRIMARY KEY (pentacle_id, seq_order), FOREIGN KEY (pentacle_id, tradition_id) REFERENCES solomon_pentacles(entity_id, tradition_id));
    """)
    verse_cache = {row[0]: row[1].split() for row in cur.execute("SELECT osis_id, consonantal_hebrew FROM hebrew_verses").fetchall()}
    total_links = 0
    for p in pentacles:
        ring = p["outer_ring"]; ring_cfg = {k: v for k, v in ring.items() if k != "verse_refs"}
        cur.execute("INSERT INTO solomon_pentacles VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (p["entity_id"], p["tradition_id"], p["planet"], p["pentacle_number"], p["mathers_plate"], p["mathers_figure"], p["traditional_purpose"], p["inner_geometry_fidelity"], p.get("orthography_note", ""), json.dumps(p["ritual_spec"], ensure_ascii=False), ring["mode"], json.dumps(ring_cfg, ensure_ascii=False), p["geometry_spec"]["archetype"], json.dumps(p["geometry_spec"], ensure_ascii=False), json.dumps(p.get("plate_verification", {}), ensure_ascii=False), p["witness_id"], p["locator"]))
        if ring["mode"] == "biblical_osis":
            for ref in ring.get("verse_refs", []):
                oid = ref["osis_id"]
                if oid not in verse_cache: raise ValueError(f"[外键缺失] {p['entity_id']} -> {oid}")
                words, ws, we = verse_cache[oid], ref.get("word_start"), ref.get("word_end")
                if (ws is not None and (ws < 0 or ws >= len(words))) or (we is not None and (we <= (ws or 0) or we > len(words))): raise ValueError(f"[切片越界] {p['entity_id']} {ws}:{we}")
                cur.execute("INSERT INTO solomon_pentacle_verses VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (p["entity_id"], p["tradition_id"], ref["seq_order"], oid, ref["mathers_citation"], ws, we, ref.get("numbering_note", "")))
                total_links += 1
    # Wave 1: Audit & load Key of Solomon Book II rituals + WLC verse FKs
    book2_cnt = 0
    book2_verse_cnt = 0
    book2_mode = "full" if len(verse_cache) >= 2000 else "smoke_subset"
    cur.executescript("""
        DROP TABLE IF EXISTS solomon_book2_ritual_verses;
        DROP TABLE IF EXISTS solomon_book2_rituals;
        CREATE TABLE solomon_book2_rituals (
            entity_id TEXT NOT NULL,
            tradition_id TEXT NOT NULL CHECK (tradition_id = 'solomon_clavicula_1889'),
            chapter_roman TEXT NOT NULL,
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
        b2_errs = sorted(Draft202012Validator(json.loads(BOOK2_SCHEMA_PATH.read_text(encoding="utf-8")), format_checker=FormatChecker()).iter_errors(b2_items), key=lambda e: list(e.path))
        if b2_errs:
            raise ValueError("Book II Schema 失败:\n" + "\n".join(f"  - {list(e.path)}: {e.message}" for e in b2_errs[:10]))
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
                    if len(verse_cache) >= 2000:
                        raise ValueError(f"[Book II 外键缺失] {item['entity_id']} -> {oid}")
                    continue
                cur.execute(
                    "INSERT INTO solomon_book2_ritual_verses VALUES (?, ?, ?, ?, ?)",
                    (item["entity_id"], item["tradition_id"], vref["seq_order"], oid, vref["mathers_citation"]),
                )
                book2_verse_cnt += 1

    if cur.execute("PRAGMA foreign_key_check;").fetchall(): raise RuntimeError("[外键完整性失败]")
    exact_cnt = sum(1 for p in pentacles if p["inner_geometry_fidelity"] == "exact_plate_transcription")
    schem_cnt = len(pentacles) - exact_cnt
    cur.executemany("INSERT OR REPLACE INTO build_metadata VALUES (?, ?)", [
        ("solomon_pentacles_count", str(len(pentacles))),
        ("solomon_exact_plate_count", str(exact_cnt)),
        ("solomon_schematic_count", str(schem_cnt)),
        ("solomon_book2_rituals_count", str(book2_cnt)),
        ("solomon_book2_ritual_verses_count", str(book2_verse_cnt)),
        ("solomon_book2_mode", book2_mode),
    ])
    conn.commit(); conn.close()
    print(f"[PASS] 已写入 {len(pentacles)} 枚护符 ({total_links} 条经文外键) + Book II {book2_cnt} 项仪轨 ({book2_verse_cnt} 条经文外键, mode={book2_mode})。")

if __name__ == "__main__":
    try: main()
    except Exception as exc: print(f"\n[SOLOMON AUDIT FAILED] {exc}", file=sys.stderr); sys.exit(1)
