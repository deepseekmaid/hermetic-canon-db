"""从只读 dist/canon.sqlite 按迪伊历史规则确定性提取以诺瞭望塔层级天使名，支持 1584/1587 双版切换、400 实体双谱系硬隔离物化与全量动态溯源。"""
import argparse, json, os, sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path

CANON_RELEASE_TAG = "v6.0.0"
_CANDIDATE_ROOT = Path(__file__).resolve().parent.parent.parent
_IS_SITE_PACKAGES = any(p in ("site-packages", "dist-packages") for p in _CANDIDATE_ROOT.parts)
ROOT = _CANDIDATE_ROOT if (not _IS_SITE_PACKAGES and (_CANDIDATE_ROOT / "pyproject.toml").is_file()) else Path.cwd()


def resolve_default_canon_db_path() -> Path:
    """4 级数据库路径安全解析：绝不指向 site-packages/ 内部。"""
    env_raw = os.getenv("HERMETIC_CANON_DB", "").strip()
    if env_raw:
        return Path(env_raw).expanduser().resolve()
    if not _IS_SITE_PACKAGES and (_CANDIDATE_ROOT / "pyproject.toml").is_file():
        repo_db = (_CANDIDATE_ROOT / "dist" / "canon.sqlite").resolve()
        if repo_db.is_file():
            return repo_db
    cwd_db = (Path.cwd() / "dist" / "canon.sqlite").resolve()
    if cwd_db.is_file():
        return cwd_db
    xdg_raw = os.getenv("XDG_CACHE_HOME", "").strip()
    cache_root = Path(xdg_raw).expanduser() if xdg_raw else (Path.home() / ".cache")
    xdg_db = (cache_root / "hermetic-canon-db" / CANON_RELEASE_TAG / "canon.sqlite").resolve()
    if xdg_db.is_file():
        return xdg_db
    return cwd_db


DEFAULT_SQLITE = resolve_default_canon_db_path()
TOWER_TO_UNION_ROW = {"air": 0, "water": 1, "earth": 2, "fire": 3}
SUBQUADRANT_SPECS = {
    "TL": {"r0": 0, "c0": 0, "union_col": 1, "post_1888_gd_sub_element": "air"},
    "TR": {"r0": 0, "c0": 7, "union_col": 2, "post_1888_gd_sub_element": "water"},
    "BL": {"r0": 7, "c0": 0, "union_col": 3, "post_1888_gd_sub_element": "earth"},
    "BR": {"r0": 7, "c0": 7, "union_col": 4, "post_1888_gd_sub_element": "fire"},
}
KING_SPIRAL_COORDS = [(6, 4), (5, 5), (5, 6), (6, 7), (7, 6), (7, 5), (6, 5), (6, 6)]
SENIOR_ARM_COORDS = {
    "linea_spiritus_left": [(6, c) for c in range(6, -1, -1)],
    "linea_spiritus_right": [(6, c) for c in range(5, 12)],
    "linea_patris_up": [(r, 5) for r in range(6, -1, -1)],
    "linea_patris_down": [(r, 5) for r in range(6, 13)],
    "linea_filii_up": [(r, 6) for r in range(6, -1, -1)],
    "linea_filii_down": [(r, 6) for r in range(6, 13)],
}


@dataclass
class TracedName:
    role: str
    rule_id: str
    name: str
    coords: list[tuple[int, int]]
    letters: list[str]
    ruling_prefix: str | None = None
    prefixed_name: str | None = None
    patched_cells_touched: list[tuple[int, int]] | None = None
    note: str = ""


def _build_post_1888_subquadrant_note(tower: str, q_id: str, servient_prefix: str, gd_sub_elem: str) -> str:
    return (
        f"[Post-1888 Golden Dawn Synthesis Only] Dee & Kelley 1584/1587 manuscripts (BL Sloane MS 3191 / Casaubon 1659) "
        f"designate {tower.upper()} Lesser Angle {q_id} strictly by positional coordinates and Tablet of Union column prefix "
        f"{servient_prefix!r}; attributing {q_id} to sub-element '{gd_sub_elem}' ('{gd_sub_elem} of {tower}') originates in "
        f"post-1888 Hermetic Order of the Golden Dawn Book H (Concourse of the Forces)."
    )


def fetch_watchtower_provenance(sqlite_path: Path, tower: str, recension_id: str) -> dict:
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        meta = dict(conn.execute("SELECT meta_key, meta_value FROM build_metadata").fetchall())
        base_wid, base_loc = meta.get("enochian_1584_witness_id", "bl_sloane_ms_3191_dee"), meta.get("enochian_1584_locator", "Liber Scientiae (1584)")
        rec87_wid, rec87_loc = meta.get("enochian_1587_witness_id", "eebo_casaubon_1659_a37357"), meta.get("enochian_1587_locator", "Tabula Recensa (1587)")
        u_wids = [r[0] for r in conn.execute("SELECT DISTINCT witness_id FROM enochian_tablet_of_union WHERE row_idx = ?", (TOWER_TO_UNION_ROW[tower],)).fetchall()]
        patch_rows = (
            conn.execute(
                "SELECT row_idx, col_idx, from_letter, to_letter, witness_id, locator, rationale "
                "FROM enochian_recension_patches WHERE tower = ? ORDER BY patch_id",
                (tower,),
            ).fetchall()
            if recension_id == "1587_raphael_recensed"
            else []
        )
        primary_wid, primary_loc = (rec87_wid, rec87_loc) if recension_id == "1587_raphael_recensed" else (base_wid, base_loc)
        return {
            "witness_id": primary_wid,
            "locator": primary_loc,
            "base_witness_id": base_wid,
            "union_witness_ids": u_wids,
            "witness_ids": list(dict.fromkeys([primary_wid, base_wid, *u_wids, *(r[4] for r in patch_rows)])),
            "applied_patches": [
                {"row": r[0], "col": r[1], "from_letter": r[2], "to_letter": r[3], "witness_id": r[4], "locator": r[5], "rationale": r[6]}
                for r in patch_rows
            ],
        }
    finally:
        conn.close()


def load_watchtower_from_sqlite(sqlite_path: Path, tower: str, recension_id: str, use_canonical_21: bool = False):
    conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    try:
        col_name = "canonical_letter" if use_canonical_21 else "letter"
        rows = conn.execute(
            f"SELECT row_idx, col_idx, {col_name} FROM enochian_watchtower_cells WHERE recension_id = ? AND tower = ? ORDER BY row_idx, col_idx",
            (recension_id, tower),
        ).fetchall()
        grid = [[""] * 12 for _ in range(13)]
        for r, c, ch in rows:
            grid[r][c] = ch
        union_row = [
            ch
            for _, ch in conn.execute(
                "SELECT col_idx, letter FROM enochian_tablet_of_union WHERE row_idx = ? ORDER BY col_idx ASC",
                (TOWER_TO_UNION_ROW[tower],),
            ).fetchall()
        ]
        patched_coords = (
            {(r, c) for r, c in conn.execute("SELECT row_idx, col_idx FROM enochian_recension_patches WHERE tower = ?", (tower,)).fetchall()}
            if recension_id == "1587_raphael_recensed"
            else set()
        )
        meta = conn.execute("SELECT meta_value FROM build_metadata WHERE meta_key = 'enochian_great_table_status'").fetchone()
        return grid, union_row, patched_coords, (meta[0] if meta else "unknown")
    finally:
        conn.close()


def _trace(grid, coords, role, rule_id, patched_coords, ruling_prefix=None, note=""):
    letters = [grid[r][c] for r, c in coords]
    name = "".join(letters)
    return TracedName(
        role,
        rule_id,
        name,
        coords,
        letters,
        ruling_prefix,
        f"{ruling_prefix}{name}" if ruling_prefix else None,
        [pt for pt in coords if pt in patched_coords],
        note,
    )


def extract_hierarchy_from_grid(
    grid,
    union_row,
    tower,
    recension_id,
    patched_coords=None,
    data_status="verified_canon",
    provenance=None,
    include_post_1888_synthesis: bool = False,
) -> dict:
    if not isinstance(include_post_1888_synthesis, bool):
        raise ValueError("include_post_1888_synthesis 必须为严格布尔值")
    patched, spirit_prefix = patched_coords or set(), union_row[0]
    three_holy_names = [
        _trace(grid, coords, role, f"dee_linea_spiritus_{role}", patched)
        for role, coords in [
            ("holy_name_3", [(6, c) for c in range(0, 3)]),
            ("holy_name_4", [(6, c) for c in range(3, 7)]),
            ("holy_name_5", [(6, c) for c in range(7, 12)]),
        ]
    ]
    king = _trace(
        grid,
        KING_SPIRAL_COORDS,
        "great_king",
        "dee_king_8_inward_cw_spiral",
        patched,
        note="7-letter variant = " + "".join(grid[r][c] for r, c in KING_SPIRAL_COORDS[:7]),
    )
    seniors = [_trace(grid, coords, arm_id, f"dee_senior_{arm_id}", patched) for arm_id, coords in SENIOR_ARM_COORDS.items()]
    subquadrants = {}
    for q_id, spec in SUBQUADRANT_SPECS.items():
        r0, c0, servient_prefix = spec["r0"], spec["c0"], union_row[spec["union_col"]]
        calvary_v = _trace(grid, [(r0 + dr, c0 + 2) for dr in range(6)], "calvary_calling_6", f"dee_{q_id}_calvary_vertical", patched)
        calvary_h = _trace(grid, [(r0 + 1, c0 + dc) for dc in range(5)], "calvary_commanding_5", f"dee_{q_id}_calvary_horizontal", patched)
        kerub_base = [(r0, c0 + dc) for dc in (0, 1, 3, 4)]
        kerubim = [
            _trace(
                grid,
                kerub_base[s:] + kerub_base[:s],
                f"kerubic_angel_{s}",
                f"dee_{q_id}_kerubic_metathesis_{s}",
                patched,
                ruling_prefix=spirit_prefix if s == 0 else None,
            )
            for s in range(4)
        ]
        servients = [
            _trace(
                grid,
                [(r0 + dr, c0 + dc) for dc in (0, 1, 3, 4)],
                f"servient_angel_{idx}",
                f"dee_{q_id}_servient_row_{dr}",
                patched,
                ruling_prefix=servient_prefix,
            )
            for idx, dr in enumerate(range(2, 6))
        ]
        q_payload = {
            "quadrant_id": q_id,
            "origin": [r0, c0],
            "lineage_provenance": "dee_kelley_1584_manuscript",
            "tablet_of_union_spirit_prefix": spirit_prefix,
            "tablet_of_union_servient_prefix": servient_prefix,
            "calvary_cross": {
                "intersection": [r0 + 1, c0 + 2],
                "calling_name_6": asdict(calvary_v),
                "commanding_name_5": asdict(calvary_h),
            },
            "kerubic_angels": [asdict(k) for k in kerubim],
            "servient_angels": [asdict(s) for s in servients],
        }
        if include_post_1888_synthesis:
            gd_elem = spec["post_1888_gd_sub_element"]
            q_payload["post_1888_gd_sub_element"] = gd_elem
            q_payload["post_1888_synthesis_note"] = _build_post_1888_subquadrant_note(tower, q_id, servient_prefix, gd_elem)
        subquadrants[q_id] = q_payload
    prov = provenance or {
        "witness_id": "eebo_casaubon_1659_a37357" if recension_id == "1587_raphael_recensed" else "bl_sloane_ms_3191_dee",
        "locator": "Tabula Recensa (1587)" if recension_id == "1587_raphael_recensed" else "Liber Scientiae (1584)",
        "base_witness_id": "bl_sloane_ms_3191_dee",
        "union_witness_ids": ["eebo_casaubon_1659_a37357"],
        "witness_ids": ["bl_sloane_ms_3191_dee", "eebo_casaubon_1659_a37357"],
        "applied_patches": [],
    }
    res = {
        "tradition_id": "dee_enochian_1580s",
        "recension_id": recension_id,
        "tower": tower,
        "lineage_provenance": "dee_kelley_1584_manuscript",
        "post_1888_synthesis_included": include_post_1888_synthesis,
        "data_status": data_status,
        "witness_id": prov["witness_id"],
        "locator": prov["locator"],
        "witness_ids": prov["witness_ids"],
        "provenance": prov,
        "tablet_of_union_row": "".join(union_row),
        "patched_cells_count": len(patched),
        "three_holy_names": [asdict(x) for x in three_holy_names],
        "king": asdict(king),
        "seniors": [asdict(s) for s in seniors],
        "subquadrants": subquadrants,
    }
    if include_post_1888_synthesis:
        res["post_1888_synthesis_note"] = (
            "Post-1888 Hermetic Order of the Golden Dawn Book H (Concourse of the Forces) synthesis notes are isolated in "
            "each subquadrant's post_1888_synthesis_note / post_1888_gd_sub_element fields and never conflated with Dee's 1584/1587 manuscripts."
        )
    return res


def materialize_watchtower_hierarchy_400(sqlite_path: Path) -> list[dict]:
    """Deterministically materialize all 400 Watchtower entities (2 recensions × 4 towers × 50 entities) with dual-lineage isolation."""
    rows: list[dict] = []
    for rec_id in ("1584_original", "1587_raphael_recensed"):
        for tw in ("air", "water", "earth", "fire"):
            grid, u_row, patched, status = load_watchtower_from_sqlite(sqlite_path, tw, rec_id, use_canonical_21=False)
            prov = fetch_watchtower_provenance(sqlite_path, tw, rec_id)
            h = extract_hierarchy_from_grid(grid, u_row, tw, rec_id, patched, status, prov, include_post_1888_synthesis=True)
            wid, loc = h["witness_id"], h["locator"]

            def _emit(q_id: str | None, tier: str, slot: str, tdict: dict, gd_note: str | None) -> None:
                q_part = (q_id.lower() + ":") if q_id else ""
                rows.append({
                    "entity_key": f"enochian:wt:{rec_id}:{tw}:{q_part}{slot}",
                    "tradition_id": "dee_enochian_1580s",
                    "recension_id": rec_id,
                    "tower": tw,
                    "quadrant_id": q_id,
                    "hierarchy_tier": tier,
                    "role_slot": slot,
                    "canonical_name": tdict["name"],
                    "ruling_union_prefix": tdict["ruling_prefix"],
                    "prefixed_name": tdict["prefixed_name"],
                    "coords_json": json.dumps([list(pt) for pt in tdict["coords"]]),
                    "touches_1587_patch": 1 if tdict.get("patched_cells_touched") else 0,
                    "lineage_provenance": "dee_kelley_1584_manuscript",
                    "post_1888_synthesis_note": gd_note,
                    "witness_id": wid,
                    "locator": loc,
                })

            for hn in h["three_holy_names"]:
                _emit(None, "three_holy_names", hn["role"], hn, None)
            _emit(
                None,
                "great_king",
                "great_king",
                h["king"],
                f"[Post-1888 Golden Dawn Synthesis Only] Later Book H attributes Great King {h['king']['name']} to Solar royalty within the {tw.upper()} Tablet; Dee's 1584/1587 manuscripts record the 8-cell (and 7-letter) inward clockwise spiral Rex directly.",
            )
            for sn in h["seniors"]:
                _emit(
                    None,
                    "six_seniors",
                    sn["role"],
                    sn,
                    f"[Post-1888 Golden Dawn Synthesis Only] Later Book H assigns planetary attributions around the Great Cross to Senior {sn['name']} ({sn['role']}); Dee's 1584 Liber Scientiae defines the Six Seniors strictly as the radial planetary governors of the Cross.",
                )
            for q_id in ("TL", "TR", "BL", "BR"):
                q = h["subquadrants"][q_id]
                q_note = q.get("post_1888_synthesis_note")
                _emit(q_id, "calvary_cross_calling", "calvary_calling_6", q["calvary_cross"]["calling_name_6"], q_note)
                _emit(q_id, "calvary_cross_commanding", "calvary_commanding_5", q["calvary_cross"]["commanding_name_5"], q_note)
                for ka in q["kerubic_angels"]:
                    _emit(q_id, "kerubic_angel", ka["role"], ka, q_note)
                for sa in q["servient_angels"]:
                    _emit(q_id, "servient_angel", sa["role"], sa, q_note)
    return rows


def diff_recensions(sqlite_path: Path, tower: str) -> list[dict]:
    g84, u84, p84, st84 = load_watchtower_from_sqlite(sqlite_path, tower, "1584_original")
    g87, u87, p87, st87 = load_watchtower_from_sqlite(sqlite_path, tower, "1587_raphael_recensed")
    h84 = extract_hierarchy_from_grid(g84, u84, tower, "1584_original", p84, st84, fetch_watchtower_provenance(sqlite_path, tower, "1584_original"))
    h87 = extract_hierarchy_from_grid(g87, u87, tower, "1587_raphael_recensed", p87, st87, fetch_watchtower_provenance(sqlite_path, tower, "1587_raphael_recensed"))
    diffs = []
    if h84["king"]["name"] != h87["king"]["name"]:
        diffs.append({"entity": "king", "1584": h84["king"]["name"], "1587": h87["king"]["name"]})
    for s84, s87 in zip(h84["seniors"], h87["seniors"]):
        if s84["name"] != s87["name"]:
            diffs.append({"entity": f"senior:{s84['role']}", "1584": s84["name"], "1587": s87["name"]})
    for q_id in ("TL", "TR", "BL", "BR"):
        q84, q87 = h84["subquadrants"][q_id], h87["subquadrants"][q_id]
        for key in ("calling_name_6", "commanding_name_5"):
            if q84["calvary_cross"][key]["name"] != q87["calvary_cross"][key]["name"]:
                diffs.append({"entity": f"{q_id}:calvary:{key}", "1584": q84["calvary_cross"][key]["name"], "1587": q87["calvary_cross"][key]["name"]})
        if q84["kerubic_angels"][0]["name"] != q87["kerubic_angels"][0]["name"]:
            diffs.append({"entity": f"{q_id}:kerubic_root", "1584": q84["kerubic_angels"][0]["name"], "1587": q87["kerubic_angels"][0]["name"]})
        for a84, a87 in zip(q84["servient_angels"], q87["servient_angels"]):
            if a84["name"] != a87["name"]:
                diffs.append({"entity": f"{q_id}:{a84['role']}", "1584": a84["name"], "1587": a87["name"]})
    return diffs


def run_self_test(sqlite_path: Path | None = None) -> dict:
    """Offline-capable Watchtower extraction & dual-lineage isolation self-test."""
    assert not any(p in ("site-packages", "dist-packages") for p in DEFAULT_SQLITE.parts), (
        f"DEFAULT_SQLITE 严禁指向 site-packages: {DEFAULT_SQLITE}"
    )
    grid = [["X"] * 12 for _ in range(13)]
    grid[6] = list("OROIBAHAOZPI")
    for r, ch in enumerate("FIAZOAAVTOTAR"):
        grid[r][5] = ch
    for r, ch in enumerate("ADROMTHIPOTGA"):
        grid[r][6] = ch
    for r, row_str in enumerate(["RZILA", "ARDZA", "CZONS", "TOITT", "SIGAS", "FMOND"]):
        for c, ch in enumerate(row_str):
            grid[r][c] = ch
    h_pure = extract_hierarchy_from_grid(grid, list("EXARP"), "air", "1584_original", include_post_1888_synthesis=False)
    assert [x["name"] for x in h_pure["three_holy_names"]] == ["ORO", "IBAH", "AOZPI"] and h_pure["king"]["name"] == "BATAIVAH"
    assert [s["name"] for s in h_pure["seniors"]] == ["HABIORO", "AHAOZPI", "AAOZAIF", "AVTOTAR", "HTMORDA", "HIPOTGA"]
    tl = h_pure["subquadrants"]["TL"]
    assert "sub_element" not in tl and "post_1888_gd_sub_element" not in tl and "post_1888_synthesis_note" not in tl
    assert h_pure["lineage_provenance"] == "dee_kelley_1584_manuscript" and h_pure["post_1888_synthesis_included"] is False
    assert tl["calvary_cross"]["calling_name_6"]["name"] == "IDOIGO" and tl["calvary_cross"]["commanding_name_5"]["name"] == "ARDZA"
    assert [k["name"] for k in tl["kerubic_angels"]] == ["RZLA", "ZLAR", "LARZ", "ARZL"] and tl["kerubic_angels"][0]["prefixed_name"] == "ERZLA"
    assert [s["prefixed_name"] for s in tl["servient_angels"]] == ["XCZNS", "XTOTT", "XSIAS", "XFMND"]

    h_gd = extract_hierarchy_from_grid(grid, list("EXARP"), "air", "1584_original", include_post_1888_synthesis=True)
    assert h_gd["post_1888_synthesis_included"] is True
    assert h_gd["subquadrants"]["TL"]["post_1888_gd_sub_element"] == "air"
    assert "Post-1888 Golden Dawn" in h_gd["subquadrants"]["TL"]["post_1888_synthesis_note"]

    db_checked = False
    target_db = sqlite_path if sqlite_path is not None else DEFAULT_SQLITE
    if target_db and Path(target_db).is_file():
        rows_400 = materialize_watchtower_hierarchy_400(Path(target_db))
        assert len(rows_400) == 400
        db_checked = True
    print("[PASS] 历史风塔坐标提取算法与 1584/1888 双谱系硬隔离自检全部精确匹配")
    return {"status": "ok", "king": h_pure["king"]["name"], "db_400_verified": db_checked}


def run_historical_self_test():
    return run_self_test(None)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--tower", choices=["air", "water", "earth", "fire"], default="air")
    parser.add_argument("--recension", choices=["1584_original", "1587_raphael_recensed"], default="1584_original")
    parser.add_argument("--canonical-21", action="store_true")
    parser.add_argument("--include-post-1888-synthesis", action="store_true")
    parser.add_argument("--diff-recensions", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        run_self_test(args.sqlite if args.sqlite and args.sqlite.is_file() else None)
        return
    if args.diff_recensions:
        print(json.dumps({"tower": args.tower, "diff_count": len(d := diff_recensions(args.sqlite, args.tower)), "diffs": d}, ensure_ascii=False, indent=2))
        return
    grid, u_row, patched, status = load_watchtower_from_sqlite(args.sqlite, args.tower, args.recension, args.canonical_21)
    print(
        json.dumps(
            extract_hierarchy_from_grid(
                grid,
                u_row,
                args.tower,
                args.recension,
                patched,
                status,
                fetch_watchtower_provenance(args.sqlite, args.tower, args.recension),
                include_post_1888_synthesis=args.include_post_1888_synthesis,
            ),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
