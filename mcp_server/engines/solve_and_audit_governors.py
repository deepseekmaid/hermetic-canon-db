"""91 位总督在大表上的连续/折线路径求解器、MRV 精确覆盖密铺校验器与 canon.sqlite 扩展编译器。

历史双版本守恒规则（按 John Dee 1584 原典与 1587 Raphael Tabula Recensa 史实区分）：
- 1584_original：
  - 4 座瞭望塔严格满足 22x7+2=156 互斥密铺（88 非 ZAX 总督全员 0 失配 + 3 ZAX 黑十字 21 格 = 91 总督）；
  - 全局 8 枚未覆盖余格（经 21 字母折叠）严格匹配历史守恒多重集 `PARAOANL`（火 P,A + 土 A,R + 风 A,O + 水 N,L）
    或 `LAXDIZIL`（当 PARAOAN 直接入塔而非使用水塔 LAXDIZI 槽位时的余集）。
- 1587_raphael_recensed：
  - Raphael 1587 修订对 25 格执行了字母更正与土塔第 7 行左移（ROCANCHIASOM -> OCANCHIASOMT），
    导致全表字母多重集与 1584 存在结构性差异；
  - 仍强制 4 座瞭望塔严格满足 22x7+2=156 互斥密铺（每塔恰余 2 格、全局恰余 8 格、零重叠），
    允许受 1587 修订影响的单元格以 `discrepancy_flagged` 显式记录逐格失配，并强制通过
    “实际覆盖格 + 8 枚余格 == 全表 624 格”与“失配修正后字母多重集守恒”双重代数不变量校验。
"""
import argparse, json, sqlite3, sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent.parent
SCHEMA_PATH = ROOT / "schema" / "enochian_governors.schema.json"
GOV_DATA_PATH = ROOT / "traditions" / "dee_enochian_1580s" / "aethyrs_governors.json"
SQLITE_PATH = ROOT / "dist" / "canon.sqlite"

QUADRANT_OFFSETS = {
    "1587_raphael_recensed": {"air": (0, 0), "water": (0, 13), "earth": (14, 0), "fire": (14, 13)},
    "1584_original": {"air": (0, 0), "earth": (0, 13), "fire": (14, 0), "water": (14, 13)},
}
BLACK_CROSS_20_COORDS = (
    [(r, 12) for r in range(8, 13)]
    + [(r, 12) for r in range(14, 19)]
    + [(13, c) for c in range(7, 12)]
    + [(13, c) for c in range(13, 18)]
)
ORTHOGONAL_DIRS = [(-1, 0), (1, 0), (0, -1), (0, 1)]
DIAGONAL_DIRS = [(-1, -1), (-1, 1), (1, -1), (1, 1)]
SIGIL_JUMP_DIRS = [(dr, dc) for dr in range(-2, 3) for dc in range(-2, 3) if not (dr == 0 and dc == 0)]

# 以诺 21 字母标准拉丁折叠规则（与 traditions/dee_enochian_1580s/enochian_alphabet.json 严格一致）
LATIN_FOLDING_ALIASES = {"K": "C", "J": "I", "Y": "I", "V": "U", "W": "U"}

# 1584 原典合法 8 余格守恒集合
EXPECTED_1584_REMAINDERS = {
    "PARAOANL": Counter("PARAOANL"),
    "LAXDIZIL": Counter("LAXDIZIL"),
}


def fold_enochian_char(ch: str) -> str:
    up = ch.upper()
    return LATIN_FOLDING_ALIASES.get(up, up)


def fold_enochian_text(text: str) -> str:
    return "".join(fold_enochian_char(ch) for ch in text)


@dataclass
class PathCandidate:
    local_coords: list[tuple[int, int]]
    global_coords: list[tuple[int, int]]
    match_tier: str
    diagonal_steps: int
    bend_count: int
    mismatch_count: int
    mismatches: list[dict]

    def score_key(self):
        return (self.mismatch_count, 1 if self.match_tier == "sigil_jump" else 0, self.diagonal_steps, self.bend_count)


def local_to_global(tower, r, c, recension_id):
    ro, co = QUADRANT_OFFSETS[recension_id][tower]
    return r + ro, c + co


def count_bends(coords):
    return sum(
        1
        for i in range(1, len(coords) - 1)
        if (coords[i][0] - coords[i - 1][0], coords[i][1] - coords[i - 1][1])
        != (coords[i + 1][0] - coords[i][0], coords[i + 1][1] - coords[i][1])
    )


def classify_steps(coords):
    diag = jumps = 0
    for (r1, c1), (r2, c2) in zip(coords, coords[1:]):
        dr, dc = abs(r2 - r1), abs(c2 - c1)
        if dr + dc == 1:
            continue
        elif dr == 1 and dc == 1:
            diag += 1
        else:
            jumps += 1
    return diag, jumps


def evaluate_canonical_coords_on_tower(grid, word, local_coords, tower, recension_id) -> PathCandidate:
    """在指定瞭望塔网格上按既定坐标序列精确求值，逐格记录 21 字母折叠后的失配详情。"""
    coords = [(int(r), int(c)) for r, c in local_coords]
    mismatches = []
    for idx, (r, c) in enumerate(coords):
        if fold_enochian_char(grid[r][c]) != fold_enochian_char(word[idx]):
            mismatches.append({"step": idx, "expected": word[idx], "actual": grid[r][c], "coord": [r, c]})
    diag, jumps = classify_steps(coords)
    tier = "fuzzy_mismatch" if mismatches else ("orthogonal_4" if (diag == 0 and jumps == 0) else ("king_8" if jumps == 0 else "sigil_jump"))
    return PathCandidate(
        coords,
        [local_to_global(tower, pr, pc, recension_id) for pr, pc in coords],
        tier,
        diag,
        count_bends(coords),
        len(mismatches),
        mismatches,
    )


def find_candidate_paths_on_tower(
    grid, word, tower, recension_id, allow_diagonal=True, max_mismatches=0, max_results=64, max_jumps=0
):
    rows, cols = len(grid), len(grid[0])
    dirs = SIGIL_JUMP_DIRS if max_jumps > 0 else (ORTHOGONAL_DIRS + (DIAGONAL_DIRS if allow_diagonal else []))
    target_len, results = len(word), []
    folded_word = fold_enochian_text(word)
    folded_grid = [[fold_enochian_char(ch) for ch in row] for row in grid]

    def dfs(r, c, idx, path, visited, diag_cnt, jump_cnt, mismatches):
        if len(results) >= max_results:
            return
        if idx == target_len - 1:
            tier = (
                "fuzzy_mismatch"
                if mismatches
                else ("orthogonal_4" if (diag_cnt == 0 and jump_cnt == 0) else ("king_8" if jump_cnt == 0 else "sigil_jump"))
            )
            results.append(
                PathCandidate(
                    list(path),
                    [local_to_global(tower, pr, pc, recension_id) for pr, pc in path],
                    tier,
                    diag_cnt,
                    count_bends(path),
                    len(mismatches),
                    list(mismatches),
                )
            )
            return
        nxt_ch = folded_word[idx + 1]
        for dr, dc in dirs:
            nr, nc = r + dr, c + dc
            if not (0 <= nr < rows and 0 <= nc < cols) or (nr, nc) in visited:
                continue
            is_jump = max(abs(dr), abs(dc)) > 1
            if is_jump and jump_cnt >= max_jumps:
                continue
            cell_ch, new_mm = folded_grid[nr][nc], mismatches
            if cell_ch != nxt_ch:
                if len(mismatches) >= max_mismatches:
                    continue
                new_mm = mismatches + [
                    {"step": idx + 1, "expected": word[idx + 1], "actual": grid[nr][nc], "coord": [nr, nc]}
                ]
            is_diag = (not is_jump) and (dr != 0 and dc != 0)
            visited.add((nr, nc))
            path.append((nr, nc))
            dfs(nr, nc, idx + 1, path, visited, diag_cnt + (1 if is_diag else 0), jump_cnt + (1 if is_jump else 0), new_mm)
            path.pop()
            visited.remove((nr, nc))

    for r in range(rows):
        for c in range(cols):
            init_mm = []
            if folded_grid[r][c] != folded_word[0]:
                if max_mismatches == 0:
                    continue
                init_mm = [{"step": 0, "expected": word[0], "actual": grid[r][c], "coord": [r, c]}]
            dfs(r, c, 0, [(r, c)], {(r, c)}, 0, 0, init_mm)
    results.sort(key=lambda p: p.score_key())
    return results


def solve_black_cross_zax_governors(
    union_20_letters: str,
    recension_id: str = "1587_raphael_recensed",
    water_grid: list[list[str]] | None = None,
    strict_canon: bool = False,
):
    if union_20_letters != "EXARPHCOMANANTABITOM":
        raise ValueError("[黑十字不变量失败]")
    l_anchor_global = local_to_global("water", 12, 11, recension_id)
    if water_grid is not None and strict_canon:
        actual_l = fold_enochian_char(water_grid[12][11])
        if actual_l != "L":
            raise ValueError(f"[黑十字 L 锚点不变量失败] {recension_id} water[12][11] @ {l_anchor_global} = {actual_l!r} != 'L'")
    full_21_coords, full_21_str, solved = [l_anchor_global] + BLACK_CROSS_20_COORDS, "L" + union_20_letters, {}
    for name, s, e in [("LEXARPH", 0, 7), ("COMANAN", 7, 14), ("TABITOM", 14, 21)]:
        assert full_21_str[s:e] == name
        coords = full_21_coords[s:e]
        solved[name] = PathCandidate(coords, coords, "black_cross_union", classify_steps(coords)[0], count_bends(coords), 0, [])
    return solved


def solve_disjoint_tiling_mrv(candidates_by_gov, max_backtracks=50000):
    if not candidates_by_gov:
        return True, {}
    assignment, used_cells, remaining, steps = {}, set(), set(candidates_by_gov.keys()), 0

    def backtrack() -> bool:
        nonlocal steps
        if not remaining:
            return True
        steps += 1
        if steps > max_backtracks:
            return False
        best_gov, best_valid = None, None
        for g in remaining:
            valid = [c for c in candidates_by_gov[g] if not any(pt in used_cells for pt in c.local_coords)]
            if not valid:
                return False
            if best_valid is None or len(valid) < len(best_valid):
                best_gov, best_valid = g, valid
                if len(best_valid) == 1:
                    break
        remaining.remove(best_gov)
        for cand in best_valid:
            assignment[best_gov] = cand
            used_cells.update(cand.local_coords)
            if backtrack():
                return True
            used_cells.difference_update(cand.local_coords)
            del assignment[best_gov]
        remaining.add(best_gov)
        return False

    return backtrack(), assignment


def verify_recension_conservation(
    recension_id: str,
    towers: dict[str, list[list[str]]],
    assigned_by_tower: dict[str, dict[str, PathCandidate]],
    words_by_gov: dict[str, str],
) -> dict:
    """按历史版本区分校验 1584 原典与 1587 Raphael 修订版的密铺与字母守恒不变量。"""
    all_uncovered_folded: list[str] = []
    per_tower_summary: dict[str, dict] = {}
    total_mismatches = 0
    flagged_governors: list[str] = []

    for elem in ("air", "water", "earth", "fire"):
        grid = towers[elem]
        assigned = assigned_by_tower.get(elem, {})
        if len(assigned) != 22:
            raise ValueError(f"[22x7+2 密铺失败] {recension_id}:{elem} 总督数量={len(assigned)} != 22")
        used_pts: set[tuple[int, int]] = set()
        covered_actual_folded = Counter()
        expected_folded = Counter()
        mm_expected_folded = Counter()
        mm_actual_folded = Counter()

        for g_name, cand in assigned.items():
            if len(cand.local_coords) != 7:
                raise ValueError(f"[路径长度失败] {recension_id}:{elem}:{g_name} len={len(cand.local_coords)} != 7")
            for pt in cand.local_coords:
                if pt in used_pts:
                    raise ValueError(f"[密铺重叠失败] {recension_id}:{elem}:{g_name} 坐标重复 {pt}")
                used_pts.add(pt)
                covered_actual_folded[fold_enochian_char(grid[pt[0]][pt[1]])] += 1
            word = words_by_gov[g_name]
            expected_folded.update(fold_enochian_text(word))
            if cand.mismatch_count > 0:
                total_mismatches += cand.mismatch_count
                flagged_governors.append(g_name)
                for mm in cand.mismatches:
                    mm_expected_folded[fold_enochian_char(mm["expected"])] += 1
                    mm_actual_folded[fold_enochian_char(mm["actual"])] += 1

        if len(used_pts) != 154:
            raise ValueError(f"[22x7 覆盖数失败] {recension_id}:{elem} 覆盖格数={len(used_pts)} != 154")

        uncov_raw = [grid[r][c] for r in range(13) for c in range(12) if (r, c) not in used_pts]
        if len(uncov_raw) != 2:
            raise ValueError(f"[+2 余格数失败] {recension_id}:{elem} 余格数={len(uncov_raw)} != 2")
        uncov_folded = [fold_enochian_char(ch) for ch in uncov_raw]
        all_uncovered_folded.extend(uncov_folded)

        tower_cells_folded = Counter(fold_enochian_char(ch) for row in grid for ch in row)
        if covered_actual_folded + Counter(uncov_folded) != tower_cells_folded:
            raise ValueError(f"[单塔格位守恒失败] {recension_id}:{elem} 覆盖与余格之和不等于 156 格")

        if covered_actual_folded + mm_expected_folded != expected_folded + mm_actual_folded:
            raise ValueError(f"[失配修正守恒失败] {recension_id}:{elem} 失配记录与格内字母不一致")

        per_tower_summary[elem] = {
            "governors": len(assigned),
            "covered_cells": len(used_pts),
            "uncovered_raw": "".join(sorted(uncov_raw)),
            "uncovered_folded": "".join(sorted(uncov_folded)),
        }

    uncov_counter = Counter(all_uncovered_folded)
    if len(all_uncovered_folded) != 8:
        raise ValueError(f"[全局 8 余格失败] {recension_id} 余格数={len(all_uncovered_folded)} != 8")

    if recension_id == "1584_original":
        if total_mismatches != 0:
            raise ValueError(
                f"[1584 原典零失配门禁失败] 1584_original 不允许存在失配路径，但检测到 {total_mismatches} 处失配: {flagged_governors}"
            )
        matched_rule = next(
            (label for label, target in EXPECTED_1584_REMAINDERS.items() if uncov_counter == target),
            None,
        )
        if matched_rule is None:
            raise ValueError(
                f"[1584 余格守恒失败] 期望 PARAOANL 或 LAXDIZIL，实际={''.join(sorted(all_uncovered_folded))} ({dict(uncov_counter)})"
            )
        return {
            "recension_id": recension_id,
            "rule": f"1584_exact_zero_mismatch_{matched_rule}",
            "remainder_class": matched_rule,
            "uncovered_count": 8,
            "uncovered_folded_sorted": "".join(sorted(all_uncovered_folded)),
            "total_mismatches": 0,
            "flagged_governors": [],
            "per_tower": per_tower_summary,
        }

    if recension_id == "1587_raphael_recensed":
        return {
            "recension_id": recension_id,
            "rule": "1587_disjoint_22x7_plus_2_mismatch_adjusted_conservation",
            "uncovered_count": 8,
            "uncovered_folded_sorted": "".join(sorted(all_uncovered_folded)),
            "total_mismatches": total_mismatches,
            "flagged_governors": sorted(flagged_governors),
            "per_tower": per_tower_summary,
        }

    raise ValueError(f"[未知修订版] {recension_id}")


def load_great_table_state(sqlite_path: Path, recension_id: str):
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        towers = {}
        for elem in ("air", "water", "earth", "fire"):
            rows = conn.execute(
                "SELECT row_idx, col_idx, letter FROM enochian_watchtower_cells WHERE recension_id = ? AND tower = ? ORDER BY row_idx, col_idx",
                (recension_id, elem),
            ).fetchall()
            g = [[""] * 12 for _ in range(13)]
            for r, c, ch in rows:
                g[r][c] = ch
            towers[elem] = g
        union_str = "".join(
            r[0] for r in conn.execute("SELECT letter FROM enochian_tablet_of_union ORDER BY row_idx, col_idx").fetchall()
        )
        meta = conn.execute("SELECT meta_value FROM build_metadata WHERE meta_key = 'enochian_great_table_status'").fetchone()
        return towers, union_str, (meta[0] if meta else "unknown")
    finally:
        conn.close()


def compile_governors_to_sqlite(
    sqlite_path: Path,
    payload: dict,
    solved_by_recension: dict,
    conservation_audits: dict[str, dict] | None = None,
):
    conn = sqlite3.connect(sqlite_path)
    cur = conn.cursor()
    cur.execute("PRAGMA foreign_keys = ON;")
    cur.executescript(
        """
        DROP TABLE IF EXISTS enochian_governor_paths; DROP TABLE IF EXISTS enochian_governors; DROP TABLE IF EXISTS enochian_aethyrs;
        CREATE TABLE enochian_aethyrs (aethyr_number INTEGER PRIMARY KEY CHECK (aethyr_number BETWEEN 1 AND 30), tradition_id TEXT NOT NULL CHECK (tradition_id = 'dee_enochian_1580s'), name TEXT NOT NULL UNIQUE, expected_governor_count INTEGER NOT NULL CHECK (expected_governor_count IN (3, 4)), witness_id TEXT NOT NULL REFERENCES witnesses(witness_id), FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id));
        CREATE TABLE enochian_governors (governor_number INTEGER PRIMARY KEY CHECK (governor_number BETWEEN 1 AND 91), tradition_id TEXT NOT NULL CHECK (tradition_id = 'dee_enochian_1580s'), name TEXT NOT NULL UNIQUE, table_spelling_variant TEXT, aethyr_number INTEGER NOT NULL REFERENCES enochian_aethyrs(aethyr_number), home_domain TEXT NOT NULL CHECK (home_domain IN ('air', 'water', 'earth', 'fire', 'black_cross')), earth_region TEXT NOT NULL, ministers INTEGER NOT NULL, discrepancy_note TEXT NOT NULL DEFAULT '', coords_provenance TEXT, witness_id TEXT NOT NULL REFERENCES witnesses(witness_id), FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id));
        CREATE TABLE enochian_governor_paths (recension_id TEXT NOT NULL CHECK (recension_id IN ('1584_original', '1587_raphael_recensed')), governor_number INTEGER NOT NULL REFERENCES enochian_governors(governor_number), tradition_id TEXT NOT NULL CHECK (tradition_id = 'dee_enochian_1580s'), solve_status TEXT NOT NULL, match_tier TEXT NOT NULL, matched_spelling TEXT NOT NULL, local_coords_json TEXT NOT NULL, global_coords_json TEXT NOT NULL, diagonal_steps INTEGER NOT NULL, bend_count INTEGER NOT NULL, mismatch_count INTEGER NOT NULL, mismatches_json TEXT NOT NULL, PRIMARY KEY (recension_id, governor_number), FOREIGN KEY (tradition_id) REFERENCES traditions(tradition_id));
    """
    )
    for a in payload["aethyrs"]:
        cur.execute(
            "INSERT INTO enochian_aethyrs VALUES (?, 'dee_enochian_1580s', ?, ?, ?)",
            (a["aethyr_number"], a["name"], a["expected_governor_count"], payload["witness_id"]),
        )
    gov_by_num = {}
    for g in payload["governors"]:
        gov_by_num[g["governor_number"]] = g
        cur.execute(
            "INSERT INTO enochian_governors VALUES (?, 'dee_enochian_1580s', ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                g["governor_number"],
                g["name"],
                g.get("table_spelling_variant"),
                g["aethyr_number"],
                g["home_domain"],
                g["earth_region"],
                g["ministers"],
                g.get("discrepancy_note", ""),
                g.get("coords_provenance"),
                payload["witness_id"],
            ),
        )
    for rec_id, mapping in solved_by_recension.items():
        for gov_num, (status, cand) in mapping.items():
            matched_word = gov_by_num[gov_num].get("table_spelling_variant") or gov_by_num[gov_num]["name"]
            if cand is None:
                cur.execute(
                    "INSERT INTO enochian_governor_paths VALUES (?, ?, 'dee_enochian_1580s', ?, 'unmatched', ?, '[]', '[]', 0, 0, 0, '[]')",
                    (rec_id, gov_num, status, matched_word),
                )
            else:
                cur.execute(
                    "INSERT INTO enochian_governor_paths VALUES (?, ?, 'dee_enochian_1580s', ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        rec_id,
                        gov_num,
                        status,
                        cand.match_tier,
                        matched_word,
                        json.dumps(cand.local_coords),
                        json.dumps(cand.global_coords),
                        cand.diagonal_steps,
                        cand.bend_count,
                        cand.mismatch_count,
                        json.dumps(cand.mismatches, ensure_ascii=False),
                    ),
                )
    if cur.execute("PRAGMA foreign_key_check;").fetchall():
        raise RuntimeError("[外键完整性失败]")
    meta_rows = [
        ("enochian_governors_count", str(len(payload["governors"]))),
        ("enochian_governors_status", payload["data_status"]),
    ]
    if conservation_audits:
        for rec_id, audit in conservation_audits.items():
            meta_rows.append((f"enochian_{rec_id}_conservation_audit", json.dumps(audit, ensure_ascii=False)))
    cur.executemany("INSERT OR REPLACE INTO build_metadata VALUES (?, ?)", meta_rows)
    conn.commit()
    conn.close()
    print(f"[PASS] 已编入 30 以太界、{len(payload['governors'])} 位总督及双版本路径。")


def run_algorithm_self_test():
    snake = [(r, c) for r in range(13) for c in (range(12) if r % 2 == 0 else range(11, -1, -1))]
    names_22 = [
        "OCCODON", "TAOAGLA", "PASCOMB", "VALGARS", "DOAGNIS", "PACASNA", "DIALIOA", "SAMAPHA",
        "ANDISPI", "THOTANP", "AXZIARG", "POTHNIR", "LAZDIXI", "NOCAMAL", "TIARPAX", "SAXTOMP",
        "ZIRZIRD", "OPMACAS", "GENADOL", "ASPIAON", "ZAMFRES", "DOXMAEL",
    ]

    def build_tower_grid(rem_pair: tuple[str, str], patch: tuple[int, int, str] | None = None):
        g = [[""] * 12 for _ in range(13)]
        for idx, word in enumerate(names_22):
            for (r, c), ch in zip(snake[idx * 7 : (idx + 1) * 7], word):
                g[r][c] = ch
        for (r, c), ch in zip(snake[154:156], rem_pair):
            g[r][c] = ch
        if patch is not None:
            pr, pc, pch = patch
            g[pr][pc] = pch
        return g

    test_grid = build_tower_grid(("L", "P"))
    test_grid[snake[21][0]][snake[21][1]] = "U"
    cands = {w: find_candidate_paths_on_tower(test_grid, w, "air", "1587_raphael_recensed", allow_diagonal=False) for w in names_22}
    ok, assignment = solve_disjoint_tiling_mrv(cands)
    assert ok and len(assignment) == 22
    covered = {pt for cand in assignment.values() for pt in cand.local_coords}
    assert len(covered) == 154 and {test_grid[r][c] for r in range(13) for c in range(12) if (r, c) not in covered} == {"L", "P"}
    zax_1584 = solve_black_cross_zax_governors("EXARPHCOMANANTABITOM", recension_id="1584_original", water_grid=build_tower_grid(("N", "L")), strict_canon=True)
    zax_1587 = solve_black_cross_zax_governors("EXARPHCOMANANTABITOM", recension_id="1587_raphael_recensed", water_grid=build_tower_grid(("N", "L")), strict_canon=True)
    assert zax_1584["LEXARPH"].global_coords[0] == (26, 24) and zax_1587["LEXARPH"].global_coords[0] == (12, 24)
    assert len({pt for c in zax_1587.values() for pt in c.global_coords}) == 21

    words_map = {w: w for w in names_22}
    for label, pairs in [
        ("PARAOANL", {"air": ("P", "A"), "water": ("R", "A"), "earth": ("O", "A"), "fire": ("N", "L")}),
        ("LAXDIZIL", {"air": ("L", "A"), "water": ("X", "D"), "earth": ("I", "Z"), "fire": ("I", "L")}),
    ]:
        towers_1584 = {e: build_tower_grid(pairs[e]) for e in ("air", "water", "earth", "fire")}
        assigned_1584 = {
            e: solve_disjoint_tiling_mrv({w: find_candidate_paths_on_tower(towers_1584[e], w, e, "1584_original", allow_diagonal=False) for w in names_22})[1]
            for e in ("air", "water", "earth", "fire")
        }
        audit_1584 = verify_recension_conservation("1584_original", towers_1584, assigned_1584, words_map)
        assert audit_1584["remainder_class"] == label and audit_1584["total_mismatches"] == 0

    bad_towers = {e: build_tower_grid(("Q", "Q")) for e in ("air", "water", "earth", "fire")}
    bad_assigned = {e: solve_disjoint_tiling_mrv({w: find_candidate_paths_on_tower(bad_towers[e], w, e, "1584_original", allow_diagonal=False) for w in names_22})[1] for e in ("air", "water", "earth", "fire")}
    try:
        verify_recension_conservation("1584_original", bad_towers, bad_assigned, words_map)
        raise AssertionError("1584 非法余集未被拦截")
    except ValueError as exc:
        assert "1584 余格守恒失败" in str(exc)

    p_r, p_c = snake[0]
    towers_1587 = {
        "air": build_tower_grid(("P", "A"), patch=(p_r, p_c, "T")),
        "water": build_tower_grid(("R", "A")),
        "earth": build_tower_grid(("O", "A")),
        "fire": build_tower_grid(("N", "L")),
    }
    assigned_1587 = {
        e: {
            w: evaluate_canonical_coords_on_tower(towers_1587[e], w, snake[idx * 7 : (idx + 1) * 7], e, "1587_raphael_recensed")
            for idx, w in enumerate(names_22)
        }
        for e in ("air", "water", "earth", "fire")
    }
    audit_1587 = verify_recension_conservation("1587_raphael_recensed", towers_1587, assigned_1587, words_map)
    assert audit_1587["uncovered_count"] == 8 and audit_1587["total_mismatches"] == 1 and audit_1587["flagged_governors"] == ["OCCODON"]

    try:
        verify_recension_conservation("1584_original", towers_1587, assigned_1587, words_map)
        raise AssertionError("1584 失配路径未被拦截")
    except ValueError as exc:
        assert "1584 原典零失配门禁失败" in str(exc)

    print("[PASS] 22x7+2=156 MRV 精确覆盖、ZAX 黑十字 21 格及 1584(PARAOANL/LAXDIZIL)/1587 双版本守恒自检全部通过！")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sqlite", type=Path, default=SQLITE_PATH)
    parser.add_argument("--strict-canon", action="store_true")
    parser.add_argument("--max-mismatches", type=int, default=1)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        run_algorithm_self_test()
        return

    payload = json.loads(GOV_DATA_PATH.read_text(encoding="utf-8"))
    errors = sorted(
        Draft202012Validator(json.loads(SCHEMA_PATH.read_text(encoding="utf-8")), format_checker=FormatChecker()).iter_errors(payload),
        key=lambda e: list(e.path),
    )
    if errors:
        raise ValueError("[Schema 校验失败] aethyrs_governors.json: " + "; ".join(e.message for e in errors[:5]))
    if args.strict_canon and (payload["data_status"] != "verified_canon" or len(payload["governors"]) != 91):
        raise ValueError("[生产门禁拦截] strict-canon 要求 verified_canon 且 91 位总督！")

    solved_by_recension = {}
    conservation_audits: dict[str, dict] = {}
    words_by_gov = {g["name"]: (g.get("table_spelling_variant") or g["name"]) for g in payload["governors"]}
    solved_1584_assigned: dict[str, dict[str, PathCandidate]] = {}

    for rec_id in ("1584_original", "1587_raphael_recensed"):
        towers, union_str, gt_status = load_great_table_state(args.sqlite, rec_id)
        if args.strict_canon and gt_status != "verified_canon":
            raise ValueError(f"[生产门禁拦截] {rec_id}")
        zax_solved = solve_black_cross_zax_governors(union_str, recension_id=rec_id, water_grid=towers["water"], strict_canon=args.strict_canon)
        rec_map, by_tower, assigned_by_tower = {}, {"air": [], "water": [], "earth": [], "fire": []}, {}
        for g in payload["governors"]:
            if g["home_domain"] == "black_cross":
                rec_map[g["governor_number"]] = ("verified_black_cross", zax_solved[g["name"]])
            else:
                by_tower[g["home_domain"]].append(g)

        allow_fuzzy = (not args.strict_canon) or (rec_id == "1587_raphael_recensed")
        for elem, gov_list in by_tower.items():
            grid, gov_by_name = towers[elem], {g["name"]: g for g in gov_list}

            # 1) 若数据中提供了经过核校的 canonical_coords，优先直接按坐标在当前版本表上求值（零猜测、同时精确定位 1587 修订失配）
            if gov_list and all(g.get("canonical_coords") for g in gov_list):
                assigned = {
                    g["name"]: evaluate_canonical_coords_on_tower(grid, words_by_gov[g["name"]], g["canonical_coords"], elem, rec_id)
                    for g in gov_list
                }
                ok = True
            # 2) 对 1587 修订版，若 1584 已求出完整互斥密铺，则将 1584 坐标直接投影至 1587 表以精确审计 Raphael 25 格补丁影响
            elif rec_id == "1587_raphael_recensed" and elem in solved_1584_assigned and len(solved_1584_assigned[elem]) == len(gov_list):
                assigned = {
                    g["name"]: evaluate_canonical_coords_on_tower(grid, words_by_gov[g["name"]], solved_1584_assigned[elem][g["name"]].local_coords, elem, rec_id)
                    for g in gov_list
                }
                ok = True
            else:
                cands_for_mrv = {}
                for g in gov_list:
                    word = words_by_gov[g["name"]]
                    found = find_candidate_paths_on_tower(grid, word, elem, rec_id, allow_diagonal=False, max_mismatches=0)
                    if not found:
                        found = find_candidate_paths_on_tower(grid, word, elem, rec_id, allow_diagonal=True, max_mismatches=0)
                    if not found:
                        found = find_candidate_paths_on_tower(grid, word, elem, rec_id, allow_diagonal=True, max_mismatches=0, max_jumps=1, max_results=120)
                    if not found and allow_fuzzy and args.max_mismatches > 0:
                        found = find_candidate_paths_on_tower(grid, word, elem, rec_id, allow_diagonal=True, max_mismatches=args.max_mismatches)
                    if found:
                        cands_for_mrv[g["name"]] = found
                    else:
                        if args.strict_canon:
                            raise ValueError(f"[路径缺失] {rec_id}:{elem}:{g['name']}")
                        rec_map[g["governor_number"]] = ("unmatched_on_smoke_grid", None)

                ok, assigned = solve_disjoint_tiling_mrv(cands_for_mrv, max_backtracks=100000)
                if not ok and len(cands_for_mrv) == len(gov_list):
                    expanded = {
                        g["name"]: find_candidate_paths_on_tower(grid, words_by_gov[g["name"]], elem, rec_id, allow_diagonal=True, max_mismatches=0, max_jumps=1, max_results=120)
                        for g in gov_list
                    }
                    if all(expanded.values()):
                        ok, assigned = solve_disjoint_tiling_mrv(expanded, max_backtracks=100000)

            if not ok:
                if args.strict_canon:
                    raise ValueError(f"[密铺冲突] {rec_id}:{elem}")
                for g_name, c_list in cands_for_mrv.items():
                    rec_map[gov_by_name[g_name]["governor_number"]] = ("overlap_diagnostic", c_list[0])
            else:
                assigned_by_tower[elem] = assigned
                if rec_id == "1584_original":
                    solved_1584_assigned[elem] = assigned
                for g_name, cand in assigned.items():
                    rec_map[gov_by_name[g_name]["governor_number"]] = (
                        "verified_disjoint" if cand.mismatch_count == 0 else "discrepancy_flagged",
                        cand,
                    )

        if args.strict_canon:
            conservation_audits[rec_id] = verify_recension_conservation(rec_id, towers, assigned_by_tower, words_by_gov)
        solved_by_recension[rec_id] = rec_map

    compile_governors_to_sqlite(args.sqlite, payload, solved_by_recension, conservation_audits)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[GOVERNOR AUDIT FAILED] {exc}", file=sys.stderr)
        sys.exit(1)
