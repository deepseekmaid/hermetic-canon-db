"""CI 审计门禁：JSON Schema + 许可白名单 + 数学/天文不变量校验 + 编译只读 canon.sqlite（v3.8.2 / 0.10.2 含 Picatrix 图像志与熏香字段）。"""
import datetime, hashlib, json, sqlite3, sys
import os
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
DIST_DIR, SQLITE_OUT, ATTRIBUTION_OUT = ROOT / "dist", ROOT / "dist" / "canon.sqlite", ROOT / "dist" / "ATTRIBUTION.md"
ALLOWED_LICENSES = {"PD", "PDM", "CC0-1.0", "MIT", "CC-BY-3.0", "CC-BY-4.0", "CC-BY-SA-4.0", "ODbL-1.0"}
ATTRIBUTION_REQUIRED = {"MIT", "CC-BY-3.0", "CC-BY-4.0", "CC-BY-SA-4.0", "ODbL-1.0"}
DEGREE_TOLERANCE = 1e-4
HEBREW_STANDARD = {"א": 1, "ב": 2, "ג": 3, "ד": 4, "ה": 5, "ו": 6, "ז": 7, "ח": 8, "ט": 9, "י": 10, "כ": 20, "ל": 30, "מ": 40, "נ": 50, "ס": 60, "ע": 70, "פ": 80, "צ": 90, "ק": 100, "ר": 200, "ש": 300, "ת": 400, "ך": 20, "ם": 40, "ן": 50, "ף": 80, "ץ": 90}
HEBREW_GADOL = {**HEBREW_STANDARD, "ך": 500, "ם": 600, "ן": 700, "ף": 800, "ץ": 900}

def load_json(path: Path): return json.loads(path.read_text(encoding="utf-8"))
def load_jsonl(path: Path): return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] if path.exists() else []

def validate_schema(instance, schema_path: Path, label: str):
    errors = sorted(Draft202012Validator(load_json(schema_path), format_checker=FormatChecker()).iter_errors(instance), key=lambda e: list(e.path))
    if errors: raise ValueError(f"[Schema 校验失败] {label}:\n" + "\n".join(f"  - {list(e.path)}: {e.message}" for e in errors[:10]))
    print(f"[PASS] Schema 校验通过: {label}")

def audit_witnesses_and_licenses(witnesses):
    reg = {}
    for w in witnesses:
        wid = w["witness_id"]
        if wid in reg or w["license"] not in ALLOWED_LICENSES or (w["license"] in ATTRIBUTION_REQUIRED and not w.get("attribution_notice")):
            raise ValueError(f"[文献/许可校验失败] {wid}")
        reg[wid] = w
    return reg

def audit_agrippa_kameas(kameas, witness_reg):
    expected_planets, seen = {"saturn": 3, "jupiter": 4, "mars": 5, "sun": 6, "venus": 7, "mercury": 8, "moon": 9}, set()
    for k in kameas:
        planet, n, mat = k["planet"], k["order"], k["matrix"]
        seen.add(planet); expected_const = n * (n * n + 1) // 2
        if expected_planets.get(planet) != n or k["witness_id"] not in witness_reg or k["magic_constant"] != expected_const or k["sum_total"] != expected_const * n:
            raise ValueError(f"[幻方校验失败] {planet}")
        flat = [cell for row in mat for cell in row]
        if len(mat) != n or any(len(row) != n for row in mat) or sorted(flat) != list(range(1, n * n + 1)): raise ValueError(f"[幻方矩阵错误] {planet}")
        for i in range(n):
            if sum(mat[i]) != expected_const or sum(mat[r][i] for r in range(n)) != expected_const: raise ValueError(f"[幻方行列和错误] {planet}")
        if sum(mat[i][i] for i in range(n)) != expected_const or sum(mat[i][n - 1 - i] for i in range(n)) != expected_const: raise ValueError(f"[幻方对角线错误] {planet}")
        max_cell = n * n
        for entry in k["canonical_names"]:
            if entry["witness_id"] not in witness_reg: raise ValueError(f"[孤儿引用] {entry['transliteration']}")
            heb, table = entry["hebrew_consonants"], HEBREW_GADOL if entry["gematria_mode"] == "gadol" else HEBREW_STANDARD
            if sum(table[ch] for ch in heb if ch != " ") != entry["gematria_value"]: raise ValueError(f"[Gematria 不一致] {entry['transliteration']}")
            calc_path = []
            for ch in heb:
                if ch == " ": continue
                v = table[ch]
                while v > max_cell and v % 10 == 0: v //= 10
                while v > max_cell: v = sum(int(d) for d in str(v))
                calc_path.append(v)
            if calc_path != entry["kamea_path_numbers"]: raise ValueError(f"[Aiq Beker 路径不一致] {entry['transliteration']}")
    if seen != set(expected_planets.keys()): raise ValueError("[幻方缺失]")

def audit_lunar_mansions(mansions, witness_reg):
    if len(mansions) != 28: raise ValueError(f"[月宿数量错误] {len(mansions)}")
    expected_span, prev_end = 360.0 / 28.0, 0.0
    for idx, m in enumerate(sorted(mansions, key=lambda x: x["mansion_index"]), start=1):
        if m["mansion_index"] != idx or m["witness_id"] not in witness_reg: raise ValueError(f"[月宿校验失败] {idx}")
        timg = m.get("talismanic_image") or {}
        if timg.get("excerpt_witness_id") and timg["excerpt_witness_id"] not in witness_reg:
            raise ValueError(f"[月宿图像志节选孤儿引用] 第 {idx} 宿: {timg['excerpt_witness_id']}")
        for var in m.get("variants", []):
            if var["witness_id"] not in witness_reg: raise ValueError(f"[月宿异文孤儿引用] {idx}")
        s, e = m["zodiac_bounds_tropical"]["start_deg"], m["zodiac_bounds_tropical"]["end_deg"]
        if abs(s - prev_end) > DEGREE_TOLERANCE or abs((e - s) - expected_span) > DEGREE_TOLERANCE: raise ValueError(f"[月宿黄经异常] 第 {idx} 宿")
        prev_end = e
    if abs(prev_end - 360.0) > DEGREE_TOLERANCE: raise ValueError(f"[月宿闭环错误] {prev_end}")

def write_attribution_md(witnesses):
    lines = ["# Data Provenance & Attribution", "", "This file is auto-generated by `scripts/audit_and_build_sqlite.py`.", "", "## Attribution-Required Sources", ""]
    for w in witnesses:
        if w["license"] in ATTRIBUTION_REQUIRED:
            lines.extend([f"- **{w['work_title']}** (`{w['witness_id']}`, License: `{w['license']}`)", f"  - Notice: {w.get('attribution_notice', '')}", f"  - Source: {w['url']}"])
    lines.extend(["", "## Public Domain / CC0 Sources", ""])
    for w in witnesses:
        if w["license"] not in ATTRIBUTION_REQUIRED:
            lines.append(f"- **{w['work_title']}** (`{w['witness_id']}`, License: `{w['license']}`, ID: `{w['identifier']}`)")
    font_manifest = ROOT / "assets" / "fonts" / "manifest_sha256.json"
    if font_manifest.exists():
        fm = json.loads(font_manifest.read_text(encoding="utf-8"))
        lines.append("\n## 开源字体资产（Bundled Open-Source Fonts for Deterministic Text-to-Path）\n")
        for f in fm.get("fonts", []):
            lines.append(f"- **`{f['filename']}`** (`{f['script_role']}`) | 许可: `{f['license']}` | SHA-256: `{f['sha256'][:16]}...` | 来源: {f['source_url']}")
    wasm_manifest = ROOT / "assets" / "wasm" / "manifest_sha256.json"
    if wasm_manifest.exists():
        wm = json.loads(wasm_manifest.read_text(encoding="utf-8"))
        lines.append("\n## 离线 WebAssembly 数据库工作台运行时（Bundled MIT SQLite-WASM Runtime）\n")
        for wname, wf in wm.get("files", {}).items():
            lines.append(
                f"- **`{wname}`** (`{wm.get('package', 'sql.js')}@{wm.get('version', '1.13.0')}`) | "
                f"许可: `{wm.get('license', 'MIT')}` | SHA-256: `{wf['sha256'][:16]}...` | 来源: {wm.get('source_url', '')}"
            )
    ATTRIBUTION_OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

def compile_sqlite(witnesses, kameas, mansions, verses, zoega):
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    if SQLITE_OUT.exists(): SQLITE_OUT.unlink()
    conn = sqlite3.connect(SQLITE_OUT)
    cur = conn.cursor()
    cur.execute("PRAGMA foreign_keys = ON;"); cur.execute("PRAGMA synchronous = OFF;"); cur.execute("PRAGMA journal_mode = MEMORY;")
    cur.executescript("""
        CREATE TABLE witnesses (witness_id TEXT PRIMARY KEY, work_title TEXT NOT NULL, author TEXT NOT NULL, date_witness INTEGER NOT NULL, archive TEXT NOT NULL, identifier TEXT NOT NULL, license TEXT NOT NULL, attribution_notice TEXT, url TEXT NOT NULL);
        CREATE TABLE traditions (tradition_id TEXT PRIMARY KEY, display_name TEXT NOT NULL, historical_era TEXT NOT NULL, primary_language TEXT NOT NULL);
        CREATE TABLE agrippa_kameas (entity_id TEXT NOT NULL, tradition_id TEXT NOT NULL CHECK (tradition_id = 'agrippa_1533'), planet TEXT NOT NULL UNIQUE, grid_order INTEGER NOT NULL CHECK (grid_order BETWEEN 3 AND 9), magic_constant INTEGER NOT NULL, sum_total INTEGER NOT NULL, matrix_json TEXT NOT NULL, correspondences_json TEXT NOT NULL, witness_id TEXT NOT NULL REFERENCES witnesses(witness_id), locator TEXT NOT NULL, PRIMARY KEY (entity_id, tradition_id), FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id));
        CREATE TABLE agrippa_canonical_names (name_id INTEGER PRIMARY KEY AUTOINCREMENT, entity_id TEXT NOT NULL, tradition_id TEXT NOT NULL CHECK (tradition_id = 'agrippa_1533'), role TEXT NOT NULL, transliteration TEXT NOT NULL, hebrew_consonants TEXT NOT NULL, gematria_mode TEXT NOT NULL, gematria_value INTEGER NOT NULL, path_numbers_json TEXT NOT NULL, witness_id TEXT NOT NULL REFERENCES witnesses(witness_id), locator TEXT NOT NULL, FOREIGN KEY (entity_id, tradition_id) REFERENCES agrippa_kameas(entity_id, tradition_id));
        CREATE TABLE lunar_mansions (entity_id TEXT NOT NULL, tradition_id TEXT NOT NULL CHECK (tradition_id = 'picatrix_latin_ms'), mansion_index INTEGER NOT NULL UNIQUE CHECK (mansion_index BETWEEN 1 AND 28), arabic_name_translit TEXT NOT NULL, latin_name TEXT NOT NULL, start_deg REAL NOT NULL, end_deg REAL NOT NULL, primary_purposes_json TEXT NOT NULL, prohibited_purposes_json TEXT NOT NULL, manuscript_folio TEXT NOT NULL DEFAULT '', talismanic_image_json TEXT NOT NULL DEFAULT '{}', suffumigation_json TEXT NOT NULL DEFAULT '{}', correspondences_json TEXT NOT NULL DEFAULT '{}', variants_json TEXT NOT NULL, witness_id TEXT NOT NULL REFERENCES witnesses(witness_id), locator TEXT NOT NULL, PRIMARY KEY (entity_id, tradition_id), FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id));
        CREATE TABLE hebrew_verses (osis_id TEXT PRIMARY KEY, tradition_id TEXT NOT NULL CHECK (tradition_id = 'solomon_clavicula_1889'), book TEXT NOT NULL, chapter INTEGER NOT NULL, verse INTEGER NOT NULL, pointed_hebrew TEXT NOT NULL, consonantal_hebrew TEXT NOT NULL, witness_id TEXT NOT NULL REFERENCES witnesses(witness_id), FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id));
        CREATE TABLE old_norse_lexicon (lemma_id INTEGER PRIMARY KEY AUTOINCREMENT, tradition_id TEXT NOT NULL CHECK (tradition_id = 'old_norse_runic'), lemma TEXT NOT NULL, lemma_lower TEXT NOT NULL, pos TEXT NOT NULL, definitions_json TEXT NOT NULL, raw_definition_text TEXT NOT NULL, witness_id TEXT NOT NULL REFERENCES witnesses(witness_id), FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id));
        CREATE INDEX idx_old_norse_lemma_lower ON old_norse_lexicon(lemma_lower);
        CREATE VIRTUAL TABLE old_norse_fts USING fts5(lemma, raw_definition_text, content='old_norse_lexicon', content_rowid='lemma_id');
        CREATE VIRTUAL TABLE hebrew_verses_fts USING fts5(osis_id, consonantal_hebrew);
        CREATE TABLE build_metadata (meta_key TEXT PRIMARY KEY, meta_value TEXT NOT NULL);
    """)
    cur.executemany("INSERT INTO traditions VALUES (?, ?, ?, ?)", [("agrippa_1533", "Agrippa De Occulta Philosophia", "1533 / 1651", "he/la/en"), ("picatrix_latin_ms", "Picatrix Lunar Mansions", "11th-15th c.", "ar/la"), ("solomon_clavicula_1889", "Key of Solomon (WLC Psalms)", "1889 / WLC", "hbo"), ("old_norse_runic", "Old Norse / Old Icelandic Runic Lexicon", "8th-14th c.", "non")])
    cur.executemany("INSERT INTO witnesses VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [(w["witness_id"], w["work_title"], w["author"], w["date_witness"], w["archive"], w["identifier"], w["license"], w.get("attribution_notice", ""), w["url"]) for w in witnesses])
    for k in kameas:
        cur.execute("INSERT INTO agrippa_kameas VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (k["entity_id"], k["tradition_id"], k["planet"], k["order"], k["magic_constant"], k["sum_total"], json.dumps(k["matrix"]), json.dumps(k["correspondences"], ensure_ascii=False), k["witness_id"], k["locator"]))
        cur.executemany("INSERT INTO agrippa_canonical_names (entity_id, tradition_id, role, transliteration, hebrew_consonants, gematria_mode, gematria_value, path_numbers_json, witness_id, locator) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [(k["entity_id"], k["tradition_id"], nm["role"], nm["transliteration"], nm["hebrew_consonants"], nm["gematria_mode"], nm["gematria_value"], json.dumps(nm["kamea_path_numbers"]), nm["witness_id"], nm["locator"]) for nm in k["canonical_names"]])
    cur.executemany("INSERT INTO lunar_mansions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [(m["entity_id"], m["tradition_id"], m["mansion_index"], m["arabic_name_translit"], m["latin_name"], m["zodiac_bounds_tropical"]["start_deg"], m["zodiac_bounds_tropical"]["end_deg"], json.dumps(m["primary_purposes"]), json.dumps(m["prohibited_purposes"]), m.get("manuscript_folio", ""), json.dumps(m.get("talismanic_image", {}), ensure_ascii=False), json.dumps(m.get("suffumigation", {}), ensure_ascii=False), json.dumps(m.get("correspondences", {}), ensure_ascii=False), json.dumps(m.get("variants", []), ensure_ascii=False), m["witness_id"], m["locator"]) for m in mansions])
    cur.executemany("INSERT INTO hebrew_verses VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [(v["osis_id"], v["tradition_id"], v["book"], v["chapter"], v["verse"], v["pointed_hebrew"], v["consonantal_hebrew"], v["witness_id"]) for v in verses])
    cur.executemany("INSERT INTO hebrew_verses_fts (osis_id, consonantal_hebrew) VALUES (?, ?)", [(v["osis_id"], v["consonantal_hebrew"]) for v in verses])
    cur.executemany("INSERT INTO old_norse_lexicon (tradition_id, lemma, lemma_lower, pos, definitions_json, raw_definition_text, witness_id) VALUES (?, ?, ?, ?, ?, ?, ?)", [(z["tradition_id"], z["lemma"], z["lemma_lower"], z["pos"], json.dumps(z["definitions"], ensure_ascii=False), z["raw_definition_text"], z["witness_id"]) for z in zoega])
    cur.execute("INSERT INTO old_norse_fts(old_norse_fts) VALUES('rebuild');")
    enriched_mansions = sum(1 for m in mansions if m.get("talismanic_image") and m.get("suffumigation") and m.get("correspondences"))
    digest = hashlib.sha256(json.dumps([len(witnesses), len(kameas), len(mansions), len(verses), len(zoega), enriched_mansions]).encode()).hexdigest()
    cur.executemany("INSERT INTO build_metadata VALUES (?, ?)", [("built_at_utc", os.environ.get("HERMETIC_BUILD_UTC") or datetime.datetime.now(datetime.timezone.utc).isoformat()), ("counts_fingerprint_sha256", digest), ("hebrew_verses_count", str(len(verses))), ("old_norse_lemmas_count", str(len(zoega))), ("picatrix_enriched_mansions_count", str(enriched_mansions))])
    conn.commit()
    if cur.execute("PRAGMA integrity_check;").fetchone()[0] != "ok": raise RuntimeError("SQLite integrity_check 未通过")
    cur.execute("VACUUM;"); conn.close()
    print(f"[PASS] 已编译并验证只读目标库: {SQLITE_OUT} (verses={len(verses)}, zoega={len(zoega)}, picatrix_enriched={enriched_mansions}/28)")

def main():
    witnesses, kameas, mansions = load_json(ROOT / "sources" / "witnesses.json"), load_json(ROOT / "traditions" / "agrippa_1533" / "kameas.json"), load_json(ROOT / "traditions" / "picatrix_latin_ms" / "lunar_mansions.json")
    verses, zoega = load_jsonl(ROOT / "traditions" / "solomon_clavicula_1889" / "hebrew_verses_wlc.jsonl"), load_jsonl(ROOT / "traditions" / "old_norse_runic" / "zoega_lexicon.jsonl")
    validate_schema(witnesses, ROOT / "schema" / "source_witness.schema.json", "sources/witnesses.json")
    validate_schema(kameas, ROOT / "schema" / "kamea_planetary.schema.json", "agrippa_1533/kameas.json")
    validate_schema(mansions, ROOT / "schema" / "lunar_mansion.schema.json", "picatrix_latin_ms/lunar_mansions.json")
    witness_reg = audit_witnesses_and_licenses(witnesses)
    audit_agrippa_kameas(kameas, witness_reg); audit_lunar_mansions(mansions, witness_reg)
    for rec in verses + zoega:
        if rec["witness_id"] not in witness_reg: raise ValueError(f"[孤儿引用] {rec['witness_id']}")
    DIST_DIR.mkdir(parents=True, exist_ok=True); write_attribution_md(witnesses); compile_sqlite(witnesses, kameas, mansions, verses, zoega)

if __name__ == "__main__":
    try: main()
    except Exception as exc: print(f"\n[AUDIT FAILED] {exc}", file=sys.stderr); sys.exit(1)
