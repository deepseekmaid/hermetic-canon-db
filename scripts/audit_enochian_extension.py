"""CI 审计门禁：以诺 21 字母集、4x13x12 维度、1584/1587 补丁物化、真神之印 40 格自动机、49 格/28 天使数学守恒及 SQLite 编译（v3.8.2 / 0.10.2）。"""
import argparse, copy, json, sqlite3, sys
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
ENOCH_DIR, WITNESSES_PATH, SQLITE_PATH = ROOT / "traditions" / "dee_enochian_1580s", ROOT / "sources" / "witnesses.json", ROOT / "dist" / "canon.sqlite"
EXPECTED_ROW6_HOLY = {"air": "OROIBAHAOZPI", "water": "MPHARSLGAIOL", "earth": "MORDIALHCTGA", "fire": "OIPTEAAPDOCE"}
EXPECTED_UNION_ROWS = ["EXARP", "HCOMA", "NANTA", "BITOM"]
EXPECTED_HEPTAGON_49_COL_MAJOR = "ZaphkielZadkielCumaelRaphaelHanialMichaelGabriel+"

def validate_json_schema(instance, schema_file: Path, label: str):
    errors = sorted(Draft202012Validator(json.loads(schema_file.read_text(encoding="utf-8")), format_checker=FormatChecker()).iter_errors(instance), key=lambda e: list(e.path))
    if errors: raise ValueError(f"[Schema 校验失败] {label}: " + "; ".join(e.message for e in errors[:5]))

def audit_alphabet(alpha: dict, witness_ids: set[str]):
    letters = alpha["letters"]; canonical_set = {x["canonical_latin"] for x in letters}
    if alpha["witness_id"] not in witness_ids or len(letters) != 21 or len(canonical_set) != 21: raise ValueError("[字母表错误]")
    return canonical_set, alpha["latin_folding_aliases"]

def check_cell_letter(ch: str, policy: str, canonical_set: set[str], folding: dict[str, str], ctx: str) -> str:
    if ch in canonical_set: return ch
    if policy == "allow_latin_aliases_with_folding" and ch in folding: return folding[ch]
    raise ValueError(f"[21 字母集越界] {ctx}: '{ch}'")

def audit_and_materialize_great_table(gt, witness_ids, canonical_set, folding, strict_canon):
    if strict_canon and gt["data_status"] != "verified_canon": raise ValueError("[生产门禁拦截] great_table.json 仍为 synthetic_smoke_fixture！")
    policy, union_grid = gt["alphabet_policy"], gt["tablet_of_union"]["grid"]
    if ["".join(r) for r in union_grid] != EXPECTED_UNION_ROWS: raise ValueError("[联合表错误]")
    grids_1584 = {}
    for elem in ("air", "water", "earth", "fire"):
        grid = gt["watchtowers_1584"][elem]["grid"]
        if len(grid) != 13 or any(len(r) != 12 for r in grid) or "".join(grid[6]) != EXPECTED_ROW6_HOLY[elem]: raise ValueError(f"[维度或三圣名错误] {elem}")
        for r_idx, row in enumerate(grid):
            for c_idx, ch in enumerate(row): check_cell_letter(ch, policy, canonical_set, folding, f"1584:{elem}[{r_idx},{c_idx}]")
        grids_1584[elem] = grid
    rec_1587, grids_1587 = gt["recension_1587_raphael"], copy.deepcopy(grids_1584)
    quad_slices = {"TL": (0, 6, 0, 5), "TR": (0, 6, 7, 12), "BL": (7, 13, 0, 5), "BR": (7, 13, 7, 12)}
    for move in rec_1587["subquadrant_rearrangement"]:
        t, (sr0, sr1, sc0, sc1), (dr0, dr1, dc0, dc1) = move["tower"], quad_slices[move["from_quadrant"]], quad_slices[move["to_quadrant"]]
        for dr, sr in zip(range(dr0, dr1), range(sr0, sr1)):
            for dc, sc in zip(range(dc0, dc1), range(sc0, sc1)): grids_1587[t][dr][dc] = grids_1584[t][sr][sc]
    for p in rec_1587["cell_patches"]:
        t, r, c = p["tower"], p["row"], p["col"]
        if grids_1587[t][r][c] != p["from_letter"]: raise ValueError(f"[Patch 冲突] {t}[{r},{c}]")
        check_cell_letter(p["to_letter"], policy, canonical_set, folding, f"patch:{t}[{r},{c}]")
        grids_1587[t][r][c] = p["to_letter"]
    return {"1584_original": grids_1584, "1587_raphael_recensed": grids_1587}

def audit_sigillum_dei(sda, witness_ids, strict_canon):
    if strict_canon and sda["data_status"] != "verified_canon": raise ValueError("[生产门禁拦截] sigillum_dei_aemeth.json 仍为 synthetic_smoke_fixture！")
    ring = sorted(sda["outer_ring_40"], key=lambda s: s["slot_index"])
    if [s["slot_index"] for s in ring] != list(range(40)) or len([s for s in ring if s["is_capital_start"]]) != 7: raise ValueError("[真神之印错误]")
    all_visited_slots: set[int] = set()
    for target in sda["derived_seven_god_names"]:
        cur, visited, chars = target["start_slot"], set(), []
        while True:
            if cur in visited: raise ValueError("[自动机死循环]")
            visited.add(cur); all_visited_slots.add(cur); node = ring[cur]; chars.append(node["char"])
            if node["jump_number"] is None: break
            cur = (cur + node["jump_number"]) % 40 if node["jump_direction"] == "above_cw" else (cur - node["jump_number"]) % 40
        if "".join(chars) != target["raw_derived"]: raise ValueError(f"[七圣名推导不一致] {''.join(chars)} != {target['raw_derived']}")

    # v3.8.2 数学守恒硬校验 1：outer_heptagon_49_cells 列优先拼接 = 49 字符七大天使连名
    layers = sda["full_seal_layers"]
    grid49 = layers["outer_heptagon_49_cells"]
    col_major = "".join(grid49[r][c] for c in range(7) for r in range(7))
    if col_major != EXPECTED_HEPTAGON_49_COL_MAJOR:
        raise ValueError(f"[真神之印 49 格列拼接守恒失败] got={col_major!r} != expected={EXPECTED_HEPTAGON_49_COL_MAJOR!r}")

    # v3.8.2 数学守恒硬校验 2：filiae_lucis 按 {7/2} 步长 +2 (mod 7) 遍历长度序列必须等于 [1,2,3,4,5,6,7]
    filiae_lucis = layers["four_orders_28_angels"]["filiae_lucis"]
    star_order = [filiae_lucis[(step * 2) % 7] for step in range(7)]
    star_lens = [len(name) for name in star_order]
    if star_lens != [1, 2, 3, 4, 5, 6, 7]:
        raise ValueError(f"[真神之印 {{7/2}} 光之女长度守恒失败] order={star_order}, lens={star_lens}")

    # v3.8.2 异文守恒校验：verified_canon 下 slot 6, 21, 35 均属于 40 格自动机未访问槽位，切换版本 7 神名 100% 守恒
    if sda["data_status"] == "verified_canon":
        variant_slots = {6, 21, 35}
        overlap = variant_slots & all_visited_slots
        if overlap:
            raise ValueError(f"[真神之印异文槽位守恒失败] 槽位 {sorted(overlap)} 已被 40 格自动机访问，无法安全切换异文版本！")
        for v_name, v_cfg in layers["edition_variants"].items():
            v_ring = copy.deepcopy(ring)
            for idx_k, slot_k in ((6, "slot_6"), (21, "slot_21"), (35, "slot_35")):
                v_ring[idx_k]["char"] = v_cfg[slot_k]["char"]
                v_ring[idx_k]["jump_number"] = v_cfg[slot_k]["jump_number"]
            for target in sda["derived_seven_god_names"]:
                cur, visited, chars = target["start_slot"], set(), []
                while True:
                    if cur in visited: raise ValueError(f"[异文 {v_name} 自动机死循环]")
                    visited.add(cur); node = v_ring[cur]; chars.append(node["char"])
                    if node["jump_number"] is None: break
                    cur = (cur + node["jump_number"]) % 40 if node["jump_direction"] == "above_cw" else (cur - node["jump_number"]) % 40
                if "".join(chars) != target["raw_derived"]:
                    raise ValueError(f"[异文 {v_name} 破坏七圣名推导] {''.join(chars)} != {target['raw_derived']}")

def compile_enochian_to_sqlite(alpha, gt, materialized, sda):
    conn = sqlite3.connect(SQLITE_PATH); cur = conn.cursor(); cur.execute("PRAGMA foreign_keys = ON;")
    cur.execute("INSERT OR IGNORE INTO traditions VALUES (?, ?, ?, ?)", ("dee_enochian_1580s", "John Dee Enochian System (Watchtowers & Sigillum Dei)", "1582-1587", "enochian/en/la"))
    cur.executescript("""
        DROP TABLE IF EXISTS enochian_transcription_variants; DROP TABLE IF EXISTS enochian_recension_patches; DROP TABLE IF EXISTS enochian_watchtower_cells; DROP TABLE IF EXISTS enochian_tablet_of_union; DROP TABLE IF EXISTS enochian_alphabet; DROP TABLE IF EXISTS enochian_sigillum_dei;
        CREATE TABLE enochian_alphabet (letter_order INTEGER PRIMARY KEY CHECK (letter_order BETWEEN 1 AND 21), tradition_id TEXT NOT NULL CHECK (tradition_id = 'dee_enochian_1580s'), family TEXT NOT NULL, canonical_latin TEXT NOT NULL UNIQUE, letter_name TEXT NOT NULL, alt_names_json TEXT NOT NULL, aliases_json TEXT NOT NULL, witness_id TEXT NOT NULL REFERENCES witnesses(witness_id), FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id));
        CREATE TABLE enochian_tablet_of_union (row_idx INTEGER NOT NULL CHECK (row_idx BETWEEN 0 AND 3), col_idx INTEGER NOT NULL CHECK (col_idx BETWEEN 0 AND 4), tradition_id TEXT NOT NULL CHECK (tradition_id = 'dee_enochian_1580s'), letter TEXT NOT NULL REFERENCES enochian_alphabet(canonical_latin), witness_id TEXT NOT NULL REFERENCES witnesses(witness_id), PRIMARY KEY (row_idx, col_idx), FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id));
        CREATE TABLE enochian_watchtower_cells (recension_id TEXT NOT NULL CHECK (recension_id IN ('1584_original', '1587_raphael_recensed')), tower TEXT NOT NULL CHECK (tower IN ('air', 'water', 'earth', 'fire')), row_idx INTEGER NOT NULL CHECK (row_idx BETWEEN 0 AND 12), col_idx INTEGER NOT NULL CHECK (col_idx BETWEEN 0 AND 11), tradition_id TEXT NOT NULL CHECK (tradition_id = 'dee_enochian_1580s'), letter TEXT NOT NULL, canonical_letter TEXT NOT NULL REFERENCES enochian_alphabet(canonical_latin), PRIMARY KEY (recension_id, tower, row_idx, col_idx), FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id));
        CREATE TABLE enochian_recension_patches (patch_id INTEGER PRIMARY KEY AUTOINCREMENT, tradition_id TEXT NOT NULL CHECK (tradition_id = 'dee_enochian_1580s'), tower TEXT NOT NULL, row_idx INTEGER NOT NULL CHECK (row_idx BETWEEN 0 AND 12), col_idx INTEGER NOT NULL CHECK (col_idx BETWEEN 0 AND 11), from_letter TEXT NOT NULL, to_letter TEXT NOT NULL, witness_id TEXT NOT NULL REFERENCES witnesses(witness_id), locator TEXT NOT NULL, rationale TEXT NOT NULL, FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id));
        CREATE TABLE enochian_transcription_variants (variant_id INTEGER PRIMARY KEY AUTOINCREMENT, tradition_id TEXT NOT NULL CHECK (tradition_id = 'dee_enochian_1580s'), recension_id TEXT NOT NULL, tower TEXT NOT NULL, row_idx INTEGER NOT NULL, col_idx INTEGER NOT NULL, reading TEXT NOT NULL, witness_id TEXT NOT NULL REFERENCES witnesses(witness_id), locator TEXT NOT NULL, note TEXT NOT NULL, FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id));
        CREATE TABLE enochian_sigillum_dei (entity_id TEXT PRIMARY KEY, tradition_id TEXT NOT NULL CHECK (tradition_id = 'dee_enochian_1580s'), data_status TEXT NOT NULL, outer_ring_json TEXT NOT NULL, derived_god_names_json TEXT NOT NULL, heptagon_arcs_json TEXT NOT NULL, tabula_collecta_json TEXT NOT NULL, planetary_archangels_json TEXT NOT NULL, witness_id TEXT NOT NULL REFERENCES witnesses(witness_id), locator TEXT NOT NULL, full_seal_layers_json TEXT NOT NULL DEFAULT '{}', FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id));
    """)
    folding = alpha["latin_folding_aliases"]
    for item in alpha["letters"]: cur.execute("INSERT INTO enochian_alphabet VALUES (?, 'dee_enochian_1580s', ?, ?, ?, ?, ?, ?)", (item["order"], item["family"], item["canonical_latin"], item["name"], json.dumps(item["alt_names"]), json.dumps(item["aliases"]), alpha["witness_id"]))
    for r_idx, row in enumerate(gt["tablet_of_union"]["grid"]):
        for c_idx, ch in enumerate(row): cur.execute("INSERT INTO enochian_tablet_of_union VALUES (?, ?, 'dee_enochian_1580s', ?, ?)", (r_idx, c_idx, folding.get(ch, ch), gt["tablet_of_union"]["witness_id"]))
    for rec_id, towers in materialized.items():
        for elem, grid in towers.items():
            for r_idx, row in enumerate(grid):
                for c_idx, ch in enumerate(row): cur.execute("INSERT INTO enochian_watchtower_cells VALUES (?, ?, ?, ?, 'dee_enochian_1580s', ?, ?)", (rec_id, elem, r_idx, c_idx, ch, folding.get(ch, ch)))
    for p in gt["recension_1587_raphael"]["cell_patches"]: cur.execute("INSERT INTO enochian_recension_patches (tradition_id, tower, row_idx, col_idx, from_letter, to_letter, witness_id, locator, rationale) VALUES ('dee_enochian_1580s', ?, ?, ?, ?, ?, ?, ?, ?)", (p["tower"], p["row"], p["col"], p["from_letter"], p["to_letter"], p["witness_id"], p["locator"], p["rationale"]))
    for v in gt["transcription_variants"]: cur.execute("INSERT INTO enochian_transcription_variants (tradition_id, recension_id, tower, row_idx, col_idx, reading, witness_id, locator, note) VALUES ('dee_enochian_1580s', ?, ?, ?, ?, ?, ?, ?, ?)", (v["recension_id"], v["tower"], v["row"], v["col"], v["reading"], v["witness_id"], v["locator"], v["note"]))
    cur.execute(
        "INSERT INTO enochian_sigillum_dei VALUES (?, 'dee_enochian_1580s', ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            sda["entity_id"],
            sda["data_status"],
            json.dumps(sda["outer_ring_40"], ensure_ascii=False),
            json.dumps(sda["derived_seven_god_names"], ensure_ascii=False),
            json.dumps(sda["outer_heptagon_arcs"], ensure_ascii=False),
            json.dumps(sda["tabula_collecta_7x7"], ensure_ascii=False),
            json.dumps(sda["planetary_archangels"], ensure_ascii=False),
            sda["witness_id"],
            sda["locator"],
            json.dumps(sda["full_seal_layers"], ensure_ascii=False),
        ),
    )
    if cur.execute("PRAGMA foreign_key_check;").fetchall(): raise RuntimeError("[外键完整性失败]")
    cur.executemany("INSERT OR REPLACE INTO build_metadata VALUES (?, ?)", [("enochian_great_table_status", gt["data_status"]), ("enochian_sigillum_dei_status", sda["data_status"]), ("enochian_1584_witness_id", gt["base_recension"]["witness_id"]), ("enochian_1584_locator", gt["base_recension"]["locator"]), ("enochian_1587_witness_id", gt["recension_1587_raphael"]["witness_id"]), ("enochian_1587_locator", gt["recension_1587_raphael"]["locator"])])
    conn.commit(); conn.close()
    print("[PASS] 以诺双版本大表与真神之印（含 49 格/28 天使/双面全套见证）已编译至 dist/canon.sqlite。")

def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--strict-canon", action="store_true"); args = parser.parse_args()
    witness_ids = {w["witness_id"] for w in json.loads(WITNESSES_PATH.read_text(encoding="utf-8"))}
    alpha, gt, sda = json.loads((ENOCH_DIR / "enochian_alphabet.json").read_text(encoding="utf-8")), json.loads((ENOCH_DIR / "great_table.json").read_text(encoding="utf-8")), json.loads((ENOCH_DIR / "sigillum_dei_aemeth.json").read_text(encoding="utf-8"))
    validate_json_schema(gt, ROOT / "schema" / "enochian_watchtowers.schema.json", "great_table.json")
    validate_json_schema(sda, ROOT / "schema" / "sigillum_dei_aemeth.schema.json", "sigillum_dei_aemeth.json")
    canonical_set, folding = audit_alphabet(alpha, witness_ids)
    materialized = audit_and_materialize_great_table(gt, witness_ids, canonical_set, folding, args.strict_canon)
    audit_sigillum_dei(sda, witness_ids, args.strict_canon)
    compile_enochian_to_sqlite(alpha, gt, materialized, sda)

if __name__ == "__main__":
    try: main()
    except Exception as exc: print(f"\n[ENOCHIAN AUDIT FAILED] {exc}", file=sys.stderr); sys.exit(1)
