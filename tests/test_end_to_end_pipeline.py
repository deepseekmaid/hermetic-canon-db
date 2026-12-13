import re
import math
"""Hermetic Canon v3.8.2 (0.10.2) 端到端测试套件（干净冒烟门禁回归 + Phase A/B 边界安全回归 + 工作区 5/5 verified_canon 解耦验收）。"""
import importlib.metadata, json, os, shutil, sqlite3, subprocess, sys, time, xml.etree.ElementTree as ET
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))


@pytest.fixture(scope="session", autouse=True)
def isolated_smoke_canon_db(tmp_path_factory):
    """隔离构建干净冒烟库供门禁拦截测试使用；拷贝至临时目录后立刻原样恢复工作区全部 verified_canon 文件。"""
    tmp_db = tmp_path_factory.mktemp("canon_smoke") / "canon.sqlite"
    tmp_svg = tmp_path_factory.mktemp("mcp_svg_out")
    protected = [
        ROOT / "dist" / "canon.sqlite",
        ROOT / "dist" / "ATTRIBUTION.md",
        ROOT / "sources" / "witnesses.json",
        ROOT / "traditions" / "picatrix_latin_ms" / "lunar_mansions.json",
        ROOT / "traditions" / "solomon_clavicula_1889" / "pentacles.json",
        ROOT / "traditions" / "solomon_clavicula_1889" / "hebrew_verses_wlc.jsonl",
        ROOT / "traditions" / "old_norse_runic" / "zoega_lexicon.jsonl",
        ROOT / "traditions" / "dee_enochian_1580s" / "great_table.json",
        ROOT / "traditions" / "dee_enochian_1580s" / "aethyrs_governors.json",
        ROOT / "traditions" / "dee_enochian_1580s" / "sigillum_dei_aemeth.json",
    ]
    snapshots = {p: p.read_bytes() for p in protected if p.exists()}
    try:
        res = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "build_all_canon.py"), "--smoke-test", "--clean-smoke"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        assert res.returncode == 0, f"build_all_canon --smoke-test --clean-smoke 失败:\n{res.stdout}\n{res.stderr}"
        shutil.copy2(ROOT / "dist" / "canon.sqlite", tmp_db)
    finally:
        for p in protected:
            if p in snapshots:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(snapshots[p])
            else:
                p.unlink(missing_ok=True)

    os.environ["HERMETIC_CANON_DB"] = str(tmp_db)
    os.environ["HERMETIC_SVG_OUT"] = str(tmp_svg)
    from mcp_server import server
    server.CANON_DB_PATH = tmp_db
    server.OUTPUT_SVG_DIR = tmp_svg
    yield tmp_db


def _assert_valid_svg(svg_path_str: str):
    p = Path(svg_path_str); assert p.exists() and p.stat().st_size > 300
    text = p.read_text(encoding="utf-8"); assert "NaN" not in text and "Infinity" not in text
    assert ET.fromstring(text).tag.endswith("svg")
    return text


def _assert_valid_audit_json(audit_path_str: str):
    p = Path(audit_path_str); assert p.exists()
    data = json.loads(p.read_text(encoding="utf-8")); assert isinstance(data, dict) and data.get("witness_id"); return data


def test_algorithmic_self_tests():
    for s in ("extract_watchtower_hierarchy.py", "solve_and_audit_governors.py", "render_sigillum_dei_svg.py"):
        res = subprocess.run([sys.executable, str(ROOT / "scripts" / s), "--self-test"], cwd=ROOT, capture_output=True, text=True)
        assert res.returncode == 0, f"{s} 失败:\n{res.stdout}\n{res.stderr}"


def test_readonly_lock_prevents_mutation():
    from mcp_server import server
    conn = server._ro_conn()
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("DELETE FROM agrippa_kameas")
    finally:
        conn.close()


def test_per_tradition_certification_gates(isolated_smoke_canon_db):
    """干净冒烟库下验证分体系门禁：仅 agrippa_1533 达 verified_canon，picatrix 达 partial_verified，其余 3 体系被拦截。"""
    db_arg = ["--sqlite", str(isolated_smoke_canon_db)]
    assert subprocess.run([sys.executable, str(ROOT / "scripts" / "certify_canon.py"), *db_arg, "--strict-traditions", "agrippa_1533", "--min-tier", "verified_canon"], cwd=ROOT).returncode == 0
    assert subprocess.run([sys.executable, str(ROOT / "scripts" / "certify_canon.py"), *db_arg, "--strict-traditions", "picatrix_latin_ms", "--min-tier", "partial_verified"], cwd=ROOT).returncode == 0
    for tid in ("picatrix_latin_ms", "old_norse_runic", "solomon_clavicula_1889", "dee_enochian_1580s"):
        assert subprocess.run([sys.executable, str(ROOT / "scripts" / "certify_canon.py"), *db_arg, "--strict-traditions", tid, "--min-tier", "verified_canon"], cwd=ROOT).returncode != 0


def test_v3_2_picatrix_enriched_seed_and_solomon_new_archetypes(tmp_path):
    from mcp_server import server; import render_solomon_pentacle as sol_render
    m1 = server.search_lunar_mansions(mansion_index=1)["mansions"][0]
    assert m1["talismanic_image"]["material_medium"] == "iron ring sealed in black wax" and "liquid_storax" in m1["suffumigation"]["ingredients"] and m1["correspondences"]["ring_or_seal_metal"] == "iron"
    assert m1["talismanic_image"]["excerpt_witness_id"] == "ms_krakow_bj793_picatrix" and m1["talismanic_image"]["excerpt_language"] == "la"
    base_data = {"entity_id": "solomon:sun:01", "planet": "sun", "pentacle_number": 1, "mathers_plate": "Plate VII", "mathers_figure": 31, "traditional_purpose": "test", "orthography_note": "", "inner_geometry_fidelity": "schematic_placeholder", "ritual_spec": {"color_hex": "#B07D18", "color_name": "gold", "metal": "gold", "day": "sunday", "medium_note": "test"}, "outer_ring_mode": "latin_formula", "outer_ring_config": {"mode": "latin_formula", "ring_ratio_outer": 0.94, "ring_ratio_inner": 0.78, "start_angle_deg": -90.0, "literal_entries": ["EL SHADDAI"]}, "witness_id": "mathers_1889_key_of_solomon", "locator": "Plate VII", "resolved_outer_text": "", "provenance_verses": []}
    for spec in [
        {"archetype": "concentric_rings", "ring_ratios": [0.82, 0.54], "ring_texts": ["יהוה אלהים", "אהיה"], "center_text": "שדי", "radial_spokes": 8},
        {"archetype": "geometric_star", "points": 7, "step": 2, "radius_ratio": 0.68, "center_text": "יהוה", "vertex_labels": ["א", "ב", "ג", "ד", "ה", "ו", "ז"]},
        {"archetype": "mystic_characters", "frame_shape": "octagon", "scale_ratio": 0.68, "center_text": "אדני", "sector_labels": ["מ", "ג", "ר", "א"], "sigil_nodes": [{"x_norm": -0.5, "y_norm": 0.0, "glyph_label": "א", "has_terminal_ring": True}, {"x_norm": 0.5, "y_norm": 0.0, "glyph_label": "ת", "has_terminal_ring": True}]},
    ]:
        svg_p, aud_p = sol_render.render_pentacle_svg({**base_data, "entity_id": f"solomon:test:{spec['archetype']}", "geometry_spec": spec}, tmp_path)
        _assert_valid_svg(str(svg_p)); _assert_valid_audit_json(str(aud_p))


def test_v3_zoega_full_orthography_transliteration_no_silent_drops():
    """验证 œ/ý/z/x 全量正字法零丢字，并带 riimut 守卫。"""
    from mcp_server import old_norse_runic_renderer as onr
    if onr.HAS_RIIMUT:
        pytest.skip("已安装可选依赖 riimut，内置音位表测试跳过")
    for sample, expected in [("bœkr", "ᛒᛅᚴᛦ"), ("sýna", "ᛋᚢᚾᛅ"), ("gizurr", "ᚴᛁᛋᚢᚱ"), ("öx", "ᚢᚴᛋ")]:
        runes, _ = onr.transliterate_old_norse(sample, "younger_long_branch")
        assert runes == expected, f"{sample} -> {runes} != {expected}"


def test_r1_r2_r3_r6_core_regressions(isolated_smoke_canon_db):
    from mcp_server import server
    r_cli = subprocess.run([sys.executable, str(ROOT / "scripts" / "extract_watchtower_hierarchy.py"), "--sqlite", str(isolated_smoke_canon_db), "--tower", "air", "--recension", "1587_raphael_recensed"], cwd=ROOT, capture_output=True, text=True)
    assert r_cli.returncode == 0
    cli_data = json.loads(r_cli.stdout); assert cli_data["witness_id"] == "eebo_casaubon_1659_a37357" and len(cli_data["provenance"]["applied_patches"]) >= 1
    with pytest.raises(ValueError, match="层级冲突"):
        server.query_and_render_enochian("great_table_governors", aethyr="LIL", governor="LEXARPH")
    with pytest.raises(ValueError, match="命中 0 条"):
        server.query_and_render_enochian("great_table_governors", governor="OCCODON")
    empty_ok = server.query_and_render_enochian("great_table_governors", governor="OCCODON", allow_empty_traces=True)
    assert empty_ok["matched_governors"] == []
    with pytest.raises(ValueError, match="未找到所罗门护符"):
        server.render_solomon_pentacle_svg("solomon:saturn:99")
    r_std = server.render_agrippa_kamea_svg("saturn", "אמן", allow_custom_hebrew=True, gematria_mode="standard")
    r_gad = server.render_agrippa_kamea_svg("saturn", "אמן", allow_custom_hebrew=True, gematria_mode="gadol")
    assert r_std["audit"]["gematria_total"] == 91 and r_gad["audit"]["gematria_total"] == 741 and r_std["svg_path"] != r_gad["svg_path"]


def test_r4_bilingual_whole_sign_election():
    from mcp_server import electional_engine as ee, server
    assert ee.HAS_SWISSEPH, "请先安装 pyswisseph"
    ev = server.evaluate_classical_election("jupiter", 35.6762, 139.6503, "2026-12-08T18:00:00Z", purpose_keywords=["财富", "婚姻"])
    assert ev["houses"]["available"] is True and ev["houses"]["system"] == "whole_sign" and "marriage" in ev["normalized_purpose_keywords"]
    t0 = time.perf_counter()
    wins = server.find_next_electional_windows("jupiter", 35.6762, 139.6503, "2026-12-12T00:00:00Z", horizon_days=30, max_results=5, purpose_keywords=["财富"], forbid_malefic_houses=True)
    assert (time.perf_counter() - t0) < 10.0 and wins["matched_windows_count"] >= 1 and all(w["target_house"] not in (6, 8, 12) for w in wins["windows"])


def test_v3_3_2_input_bounds_and_renderer_panels(tmp_path):
    """Phase A/B 回归：经纬度边界、月宿/词典/窗口参数越界、路径穿越防护及幻方择时面板与瞭望塔子角面板。"""
    from mcp_server import server
    with pytest.raises(ValueError, match="纬度越界"):
        server.evaluate_classical_election("jupiter", 95.0, 139.65, "2026-12-12T00:00:00Z")
    with pytest.raises(ValueError, match="经度越界"):
        server.evaluate_classical_election("jupiter", 35.67, -181.0, "2026-12-12T00:00:00Z")
    with pytest.raises(ValueError, match="月宿编号越界"):
        server.search_lunar_mansions(mansion_index=29)
    with pytest.raises(ValueError, match="limit 越界"):
        server.verify_old_norse_lexicon("peace", limit=-1)
    with pytest.raises(ValueError, match="horizon_days 越界"):
        server.find_next_electional_windows("jupiter", 35.67, 139.65, horizon_days=0)
    with pytest.raises(ValueError, match="max_results 越界"):
        server.find_next_electional_windows("jupiter", 35.67, 139.65, max_results=-1)
    with pytest.raises(ValueError, match="非法卢恩变体"):
        server.render_old_norse_runic_svg(["friðr"], futhark_variant="../../evil")

    # Agrippa Kamea with live election_audit renders full right panel
    el_svg = server.render_agrippa_kamea_svg("jupiter", "Iophiel", latitude=35.6762, longitude=139.6503, utc_iso="2026-12-12T03:00:00Z")
    el_txt = _assert_valid_svg(el_svg["svg_path"])
    assert "ELECTION:" in el_txt and "WS House:" in el_txt and "Mansion: #" in el_txt

    # Watchtower CLI with --canonical-21 renders 3. SUBQUADRANTS panel
    wt_cmd = [sys.executable, str(ROOT / "scripts" / "render_watchtower_svg.py"), "--sqlite", str(server.CANON_DB_PATH), "--tower", "air", "--recension", "1587_raphael_recensed", "--canonical-21", "--out-dir", str(tmp_path)]
    wt_res = subprocess.run(wt_cmd, cwd=ROOT, capture_output=True, text=True)
    assert wt_res.returncode == 0, wt_res.stderr
    wt_txt = _assert_valid_svg(str(tmp_path / "watchtower_air_1587_raphael_recensed_king_and_seniors.svg"))
    assert "3. SUBQUADRANTS (CALVARY / KERUB / SERVIENT)" in wt_txt


def test_mcp_stdio_protocol_handshake(isolated_smoke_canon_db):
    from mcp_server import server
    assert server.mcp is not None, "未安装 mcp 或 fastmcp SDK"
    proc = subprocess.Popen([sys.executable, str(ROOT / "mcp_server" / "server.py")], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env={**os.environ, "PYTHONUNBUFFERED": "1", "HERMETIC_CANON_DB": str(isolated_smoke_canon_db)})
    def send(msg): proc.stdin.write(json.dumps(msg) + "\n"); proc.stdin.flush()
    def recv(expected_id):
        while True:
            line = proc.stdout.readline(); assert line, f"MCP Server 退出: {proc.stderr.read()}"
            data = json.loads(line)
            if data.get("id") == expected_id: return data
    try:
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "pytest-v382", "version": "0.10.2"}}}); assert "result" in recv(1)
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}); assert len(recv(2)["result"]["tools"]) == 23
        send({"jsonrpc": "2.0", "id": 3, "method": "resources/list", "params": {}}); assert {"canon://inventory", "canon://witnesses", "canon://traditions", "canon://certifications"}.issubset({r["uri"] for r in recv(3)["result"]["resources"]})
        send({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "get_canon_inventory", "arguments": {}}}); assert not recv(4)["result"].get("isError", False)
    finally:
        proc.terminate()
        try: proc.wait(timeout=3)
        except subprocess.TimeoutExpired: proc.kill()


def test_verified_canon_workspace_integrity(tmp_path):
    """直接核验工作区 5/5 verified_canon 生产库、v3.4.2 终审不变量及 dist/svg/ 90 个成对产物（空白仓库 CI 自动跳过，设置 REQUIRE_VERIFIED_CANON=1 强制执行）。"""
    import mcp_server
    assert importlib.metadata.version("hermetic-canon-db") == "0.10.2"
    assert mcp_server.__version__ == "0.10.2"
    ws_db = ROOT / "dist" / "canon.sqlite"
    require_full = os.getenv("REQUIRE_VERIFIED_CANON", "0") == "1"
    if not ws_db.exists():
        if require_full:
            pytest.fail("REQUIRE_VERIFIED_CANON=1 但工作区 dist/canon.sqlite 不存在")
        pytest.skip("空白仓库 CI：工作区尚无全量 dist/canon.sqlite，跳过全量 verified_canon 核验")

    conn = sqlite3.connect(f"file:{ws_db}?mode=ro", uri=True)
    try:
        v_cnt = conn.execute("SELECT COUNT(*) FROM hebrew_verses").fetchone()[0]
        if v_cnt < 2000 and not require_full:
            pytest.skip(f"工作区 dist/canon.sqlite 仅含 {v_cnt} 节冒烟经文，非全量库，跳过全量核验")

        res = subprocess.run([sys.executable, str(ROOT / "scripts" / "certify_canon.py"), "--sqlite", str(ws_db), "--strict-traditions", "ALL", "--min-tier", "verified_canon", "--require-exact-solomon-44", "--require-picatrix-latin-28"], cwd=ROOT, capture_output=True, text=True)
        assert res.returncode == 0, f"工作区 5/5 verified_canon + v3.4 双硬门禁失败:\n{res.stdout}\n{res.stderr}"
        assert "28 MS BJ 793 la + 0 Agrippa 1651 en" in res.stdout
        assert "44 exact + 0 schematic" in res.stdout

        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert v_cnt == 23213
        assert conn.execute("SELECT COUNT(*) FROM old_norse_lexicon").fetchone()[0] == 29951

        # v3.4.0: Solomon 44/44 exact_plate_transcription & Picatrix 28/28 first-hand Latin
        fid_counts = dict(conn.execute("SELECT inner_geometry_fidelity, COUNT(*) FROM solomon_pentacles GROUP BY inner_geometry_fidelity").fetchall())
        assert fid_counts == {"exact_plate_transcription": 44}, f"Unexpected fidelity split: {fid_counts}"
        sat06 = conn.execute("SELECT geometry_spec_json FROM solomon_pentacles WHERE entity_id = 'solomon:saturn:06'").fetchone()[0]
        assert "אגיאל" not in sat06 and "זזאל" not in sat06
        for eid in ("solomon:jupiter:04", "solomon:mercury:05", "solomon:moon:06"):
            gs = json.loads(conn.execute("SELECT geometry_spec_json FROM solomon_pentacles WHERE entity_id = ?", (eid,)).fetchone()[0])
            assert gs["archetype"] == "exact_vector_plate" and len(gs["primitives"]) >= 2
            assert all(ins["text"].strip() for ins in gs.get("inscriptions", []))
        la_rows = conn.execute("SELECT mansion_index, talismanic_image_json FROM lunar_mansions ORDER BY mansion_index").fetchall()
        assert len(la_rows) == 28
        for m_idx, raw_ti in la_rows:
            ti = json.loads(raw_ti)
            assert ti.get("excerpt_language") == "la" and ti.get("excerpt_witness_id") == "ms_krakow_bj793_picatrix", f"Mansion {m_idx} not first-hand Latin"

        # v3.4.1 Anti-Regression (a)-(d): distinct primitives, exact inscriptions, r<=0.88, plate_verification in SQLite & audit.json
        exact_rows = conn.execute(
            "SELECT entity_id, mathers_plate, locator, geometry_spec_json, plate_verification_json, outer_ring_config_json "
            "FROM solomon_pentacles WHERE geometry_archetype = 'exact_vector_plate' ORDER BY mathers_figure"
        ).fetchall()
        assert len(exact_rows) == 34, f"Expected 34 exact_vector_plate rows, got {len(exact_rows)}"
        seen_prims = {}
        by_eid = {}
        for eid, m_plate, m_loc, g_raw, pv_raw, ring_raw in exact_rows:
            g = json.loads(g_raw)
            pv = json.loads(pv_raw)
            ring = json.loads(ring_raw)
            by_eid[eid] = (g, pv, ring)
            # (a) No two pentacles share identical primitives
            sig = json.dumps(g["primitives"], sort_keys=True)
            assert sig not in seen_prims, f"Duplicate primitives between {eid} and {seen_prims[sig]}"
            seen_prims[sig] = eid
            # (c) All inscriptions satisfy hypot(x, y) <= 0.88
            for ins in g.get("inscriptions", []):
                assert math.hypot(ins["x"], ins["y"]) <= 0.88, f"{eid} inscription {ins['text']!r} clips rim: ({ins['x']}, {ins['y']})"
            # (d) Non-empty plate_verification in SQLite and genuine Mathers 1889 URL (never esotericarchives)
            assert pv and pv.get("plate_image_source") and pv.get("verified_by") and pv.get("verification_note"), f"{eid} empty plate_verification in SQLite"
            # (e) v3.4.2 3-way plate roman numeral consistency: mathers_plate == locator == plate_verification PNG
            m_src = re.search(r"mathers_1889_plate_([IVX]+)\.png", pv["plate_image_source"])
            m_loc_p = re.search(r"Plate\s+([IVX]+)", m_loc)
            assert m_src and m_loc_p, f"{eid} missing plate roman numeral: plate={m_plate!r}, loc={m_loc!r}, src={pv['plate_image_source']!r}"
            assert m_plate == f"Plate {m_src.group(1)}" and m_loc_p.group(1) == m_src.group(1), (
                f"{eid} plate mismatch: mathers_plate={m_plate!r}, locator={m_loc!r}, source={pv['plate_image_source']!r}"
            )
            purl = g["plate_reference"]["plate_url"]
            assert "esotericarchives.com" not in purl and ("wikimedia.org" in purl or "archive.org/download/b24884431" in purl), f"{eid} non-Mathers1889 URL: {purl}"
            # Verify .audit.json also surfaces plate_verification
            audit_p = ROOT / "dist" / "svg" / f"{eid.replace(':', '_')}.audit.json"
            if audit_p.exists():
                audit_obj = json.loads(audit_p.read_text(encoding="utf-8"))
                assert audit_obj.get("plate_verification") == pv, f"{eid} .audit.json missing/mismatched plate_verification"
        # (b) Specific v3.4.1 inscription fixes
        mars02_txt = {i["text"] for i in by_eid["solomon:mars:02"][0]["inscriptions"]}
        assert "יהשוה" in mars02_txt and "אלהים" in mars02_txt, f"mars:02 inscriptions={mars02_txt}"
        moon04_txt = {i["text"] for i in by_eid["solomon:moon:04"][0]["inscriptions"]}
        assert "סופיאל" in moon04_txt and "שחיה" not in moon04_txt, f"moon:04 inscriptions={moon04_txt}"
        moon05_txt = {i["text"] for i in by_eid["solomon:moon:05"][0]["inscriptions"]}
        assert "יחדיאל" in moon05_txt and "עזראל" in moon05_txt, f"moon:05 inscriptions={moon05_txt}"
        merc05_txt = {i["text"] for i in by_eid["solomon:mercury:05"][0]["inscriptions"]}
        assert {"אל", "אב", "יה", "וה"}.issubset(merc05_txt) and "דד" not in merc05_txt, f"mercury:05 inscriptions={merc05_txt}"
        assert "כוכב" not in by_eid["solomon:mercury:02"][2].get("literal_entries", []), "mercury:02 still has placeholder כוכב"

        # P0-2 / v3.3.2 Item 1: LEXARPH dynamic 'L' anchor on 1584 (26,24) and 1587 (12,24)
        for rec_id, exp_coord in (("1584_original", [26, 24]), ("1587_raphael_recensed", [12, 24])):
            gcoords = json.loads(conn.execute("SELECT p.global_coords_json FROM enochian_governor_paths p JOIN enochian_governors g ON p.governor_number=g.governor_number WHERE p.recension_id=? AND g.name='LEXARPH'", (rec_id,)).fetchone()[0])
            assert gcoords[0] == exp_coord, f"LEXARPH {rec_id} anchor={gcoords[0]} != {exp_coord}"

        # P0-2: Enochian 91 governors provenance & 16 variants
        prov_counts = dict(conn.execute("SELECT COALESCE(coords_provenance, 'NULL'), COUNT(*) FROM enochian_governors GROUP BY COALESCE(coords_provenance, 'NULL')").fetchall())
        assert prov_counts == {"mrv_solver_tiling_1584": 88, "NULL": 3}, f"Unexpected coords_provenance: {prov_counts}"
        variants = conn.execute("SELECT governor_number, name, table_spelling_variant FROM enochian_governors WHERE table_spelling_variant IS NOT NULL ORDER BY governor_number").fetchall()
        assert len(variants) == 16 and (91, "DOZINAL", "DOXMAEL") in variants

        # P0-3: Picatrix 28 mansions dual-witness separation
        m_rows = conn.execute("SELECT mansion_index, talismanic_image_json FROM lunar_mansions ORDER BY mansion_index").fetchall()
        assert len(m_rows) == 28
        witness_lang = [(json.loads(r[1])["excerpt_witness_id"], json.loads(r[1])["excerpt_language"]) for r in m_rows]
        assert witness_lang == [("ms_krakow_bj793_picatrix", "la")] * 28

        # P1-1: Sigillum Dei Aemeth outer heptagon Sloane MS 3188 authentic 7 cross-letters
        sda_row = conn.execute("SELECT heptagon_arcs_json FROM enochian_sigillum_dei LIMIT 1").fetchone()
        arcs = json.loads(sda_row[0])
        assert [(a["base_letter"], a.get("manuscript_number")) for a in arcs] == [("G", 5), ("A", 24), ("L", 30), ("E", 21), ("T", 9), ("H", 14), ("O", None)]
    finally:
        conn.close()

    # v3.3.2 Item 2 & 3: Great Table CLI --all-tiling overflow notice & table_spelling_variant lookup
    gt_cmd = [sys.executable, str(ROOT / "scripts" / "render_great_table_25x27_svg.py"), "--sqlite", str(ws_db), "--recension", "1584_original", "--all-tiling", "--out-dir", str(tmp_path)]
    assert subprocess.run(gt_cmd, cwd=ROOT, check=False).returncode == 0
    gt_txt = _assert_valid_svg(str(tmp_path / "great_table_25x27_1584_original_all_tiling.svg"))
    assert "TL=AIR | TR=EARTH | BL=FIRE | BR=WATER" in gt_txt and "... (+65 more governors; see .audit.json)" in gt_txt

    gt_var_cmd = [sys.executable, str(ROOT / "scripts" / "render_great_table_25x27_svg.py"), "--sqlite", str(ws_db), "--recension", "1587_raphael_recensed", "--governor", "DOXMAEL", "--out-dir", str(tmp_path)]
    assert subprocess.run(gt_var_cmd, cwd=ROOT, check=False).returncode == 0
    gt_var_aud = _assert_valid_audit_json(str(tmp_path / "great_table_25x27_1587_raphael_recensed_doxmael.audit.json"))
    assert gt_var_aud["matched_count"] == 1 and gt_var_aud["governor_traces"][0]["manuscript_name"] == "DOZINAL"

    # P2-3: 90 paired files in dist/svg/
    svg_dir = ROOT / "dist" / "svg"
    all_files = list(svg_dir.iterdir())
    assert len(all_files) == 90 and len([f for f in all_files if f.suffix == ".svg"]) == 45 and len([f for f in all_files if f.name.endswith(".audit.json")]) == 45

def test_v3_4_prep_bool_guard_and_exact_vector_plate(tmp_path):
    """v3.4-prep 回归：拦截 bool 冒充经纬度、验证 exact_vector_plate 确定性渲染与恶意 SVG Path 拦截。"""
    from mcp_server import server
    import render_solomon_pentacle as sol_render
    with pytest.raises(ValueError, match="布尔值"):
        server.evaluate_classical_election("jupiter", True, 139.65, "2026-12-12T00:00:00Z")
    with pytest.raises(ValueError, match="布尔值"):
        server.evaluate_classical_election("jupiter", 35.67, False, "2026-12-12T00:00:00Z")
    base = {
        "entity_id": "solomon:saturn:04", "planet": "saturn", "pentacle_number": 4,
        "mathers_plate": "Plate III", "mathers_figure": 14, "traditional_purpose": "test",
        "inner_geometry_fidelity": "exact_plate_transcription", "orthography_note": "",
        "ritual_spec": {"color_hex": "#1B1B1E", "color_name": "black", "metal": "lead", "day": "saturday", "medium_note": "lead"},
        "outer_ring_mode": "latin_formula",
        "outer_ring_config": {"mode": "latin_formula", "ring_ratio_outer": 0.94, "ring_ratio_inner": 0.78, "start_angle_deg": -90.0, "literal_entries": ["TEST"]},
        "witness_id": "mathers_1889_key_of_solomon", "locator": "Plate III, Fig. 14",
        "resolved_outer_text": "", "provenance_verses": [],
        "geometry_spec": {
            "archetype": "exact_vector_plate", "coord_space": "normalized_unit_circle",
            "plate_reference": {"edition": "Mathers 1889", "figure_number": 14, "script_families": ["hebrew_square", "geometric_seal"]},
            "primitives": [
                {"kind": "polygon", "points": [[0.0, -0.78], [0.68, 0.42], [-0.68, 0.42]], "closed": True, "stroke_width": 4.2},
                {"kind": "circle", "cx": 0.0, "cy": 0.05, "r": 0.14, "fill_mode": "bg", "stroke_width": 3.0},
                {"kind": "line", "x1": -0.25, "y1": 0.05, "x2": 0.25, "y2": 0.05, "stroke_width": 2.4},
                {"kind": "path", "d_norm": "M -0.10 -0.20 L 0.10 -0.20 L 0.00 -0.35 Z", "fill_mode": "none", "stroke_width": 2.6},
            ],
            "inscriptions": [{"text": "י", "x": 0.0, "y": 0.05, "font_size_ratio": 0.12, "script": "hebrew_square", "bold": True}],
        },
    }
    svg_p, aud_p = sol_render.render_pentacle_svg(base, tmp_path)
    _assert_valid_svg(str(svg_p))
    assert 'stroke-width="0.011706"' in Path(svg_p).read_text(encoding="utf-8") and 'data-role="inner_primitive"' in Path(svg_p).read_text(encoding="utf-8")
    _assert_valid_audit_json(str(aud_p))
    bad = json.loads(json.dumps(base))
    bad["geometry_spec"]["primitives"][3]["d_norm"] = 'M 0 0" onload="alert(1)'
    with pytest.raises(ValueError, match="非法 exact_vector_plate SVG path"):
        sol_render.render_pentacle_svg(bad, tmp_path)


def test_v3_5_font_manifest_and_text_outliner(tmp_path):
    """v3.5.0 Phase A/B: 核验锁存开源字体 SHA-256、Text-to-Path 引擎及全量轮廓化 SVG 零 <text> 门禁。"""
    import hashlib
    sys.path.insert(0, str(ROOT / "scripts"))
    import svg_text_outliner as outliner
    from mcp_server.agrippa_kamea_renderer import render_agrippa_kamea
    from mcp_server.old_norse_runic_renderer import verify_and_render_runes

    manifest = json.loads((ROOT / "assets" / "fonts" / "manifest_sha256.json").read_text(encoding="utf-8"))
    assert len(manifest["fonts"]) == 6
    total_bytes = 0
    for f in manifest["fonts"]:
        fp = ROOT / "assets" / "fonts" / f["filename"]
        assert fp.exists(), f"Missing bundled font: {fp}"
        raw = fp.read_bytes()
        total_bytes += len(raw)
        assert hashlib.sha256(raw).hexdigest() == f["sha256"]
    assert total_bytes <= 3 * 1024 * 1024

    r_heb = outliner.shape_and_outline_linear("יהוה אלהים", "hebrew_square", 28.0, 200.0, 200.0, bold=True, rtl=True)
    r_heb2 = outliner.shape_and_outline_linear("יהוה אלהים", "hebrew_square", 28.0, 200.0, 200.0, bold=True, rtl=True)
    assert r_heb["d"] == r_heb2["d"] and r_heb["glyph_count"] > 0 and r_heb["bbox"] is not None
    r_arc = outliner.shape_and_outline_arc("יהוה אלהים צבאות", "hebrew_square", 28.0, 500.0, 500.0, 400.0, rtl=True)
    assert 0.0 < r_arc["arc_coverage_ratio"] <= 0.92 and r_arc["d"]

    out_dir = ROOT / "dist" / "svg_outlined"
    svgs = sorted(out_dir.glob("*.svg"))
    assert len(svgs) == 45
    for sp in svgs:
        txt = sp.read_text(encoding="utf-8")
        assert "<text" not in txt and "<textPath" not in txt, f"Text tag leaked in {sp.name}"
        aud = json.loads(sp.with_suffix(".audit.json").read_text(encoding="utf-8"))
        assert aud["text_mode"] == "outlined" and aud["text_element_count"] == 0

    ws_db = ROOT / "dist" / "canon.sqlite"
    if ws_db.exists():
        ak = render_agrippa_kamea(ws_db, "jupiter", "Iophiel", tmp_path, outline_text=True)
        assert "<text" not in Path(ak["svg_path"]).read_text(encoding="utf-8") and ak["audit"]["text_element_count"] == 0
        rn = verify_and_render_runes(ws_db, ["sigr"], tmp_path, outline_text=True)
        assert "<text" not in Path(rn["svg_path"]).read_text(encoding="utf-8") and rn["audit"]["text_element_count"] == 0


def test_v3_5_fabrication_export_dxf_and_pdf(tmp_path):
    """v3.5.0 Phase C: 实机验证 CNC/激光 DXF (R2010/mm/4层/0 TEXT) 与 1:1 纯矢量 PDF 双面导出及 bool 守卫。"""
    import ezdxf
    sys.path.insert(0, str(ROOT / "scripts"))
    import export_fabrication as fab

    ws_db = ROOT / "dist" / "canon.sqlite"
    if not ws_db.exists():
        pytest.skip("工作区无 dist/canon.sqlite")

    for bad_val in (True, False, 5.0, 999.0):
        with pytest.raises(ValueError):
            fab.export_fabrication_bundle(ws_db, "solomon:mars:06", diameter_mm=bad_val, out_dir=tmp_path)

    res = fab.export_fabrication_bundle(
        sqlite_path=ws_db,
        entity_id="solomon:mars:06",
        diameter_mm=80.0,
        bleed_mm=3.0,
        bail_hole_mm=4.0,
        duplex_back_entity_id="solomon:moon:05",
        mirror_back=True,
        color_mode="monochrome_etch",
        page_size="A4",
        chord_tol_mm=0.05,
        out_dir=tmp_path,
    )
    aud = res["audit"]
    assert aud["dxf_front"]["dxf_version"] == "AC1024"
    assert aud["dxf_front"]["insunits"] == 4
    assert aud["dxf_front"]["text_entity_count"] == 0
    assert aud["dxf_front"]["diameter_error_mm"] <= 0.05
    assert set(aud["dxf_front"]["layer_entity_counts"].keys()) >= {"CUT_OUTER", "ENGRAVE_LINES", "ENGRAVE_TEXT", "REGISTRATION"}
    assert aud["dxf_back"] is not None and aud["dxf_back"]["text_entity_count"] == 0
    assert aud["pdf"]["pages"] == 2 and aud["pdf"]["pure_vector_verified"] is True
    assert b"/Subtype /Image" not in Path(res["pdf_path"]).read_bytes()

    vdoc = ezdxf.readfile(res["dxf_path"])
    assert sum(1 for e in vdoc.modelspace() if e.dxftype() in ("TEXT", "MTEXT")) == 0

    # P1-1: verify affine scale_f propagates into sw_mm for exact_vector_plate primitives
    svg_mars, _ = fab._resolve_and_render_seal_svg(ws_db, "solomon:mars:06", "monochrome_etch")
    prims_mars, _, _ = fab._extract_svg_vector_primitives(svg_mars, 80.0, mirror_x=False)
    thick_lines = [p for p in prims_mars if p["layer"] == "ENGRAVE_LINES" and p["sw_mm"] >= 0.18]
    assert len(thick_lines) >= 10, f"Expected >=10 ENGRAVE_LINES primitives with sw_mm>=0.18, got {len(thick_lines)}"

    # P1-2 & v3.6.0: verify true C1-tangent concave-fillet external top bail lug + single closed LWPOLYLINE + MediaBox
    assert aud["dxf_front"]["bail_hole_center_mm"] is not None
    assert aud["dxf_front"]["bail_hole_center_mm"][1] > 42.0
    assert aud["dxf_front"]["bail_hole_text_clearance_mm"] is not None and aud["dxf_front"]["bail_hole_text_clearance_mm"] > 0.8
    assert aud["dxf_front"]["cut_outer_closed_lwpolyline_count"] == 1
    assert aud["dxf_front"]["lug_neck_width_mm"] > 4.0 and aud["dxf_front"]["lug_c1_angle_error_deg"] < 0.01
    assert aud["pdf"]["mediabox_mm_verified"] is not None
    for d_test, b_test in ((20.0, 6.6), (80.0, 4.0), (150.0, 10.0)):
        lg = fab._compute_bail_lug_geometry(d_test, b_test)
        assert lg["neck_width_mm"] > b_test and lg["max_c1_angle_error_deg"] < 0.01 and lg["hole_bottom_clearance_mm"] >= 1.0
    bad_cli = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "export_fabrication.py"), "--entity-id", "all-solomon", "--duplex-back-entity-id", "solomon:moon:05", "--out-dir", str(tmp_path)],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert bad_cli.returncode != 0 and "互斥" in (bad_cli.stderr + bad_cli.stdout)

    res_sda = fab.export_fabrication_bundle(ws_db, "enochian:sigillum_dei", diameter_mm=120.0, out_dir=tmp_path)
    assert res_sda["audit"]["dxf_front"]["diameter_error_mm"] <= 0.05 and res_sda["audit"]["pdf"]["pure_vector_verified"] is True


def test_v3_5_visual_qa_gate_and_baseline():
    """v3.5.0 Phase D: 实机执行 verify_visual_qa.py --strict 核验 45/45 轮廓化 SVG 零碰撞/零出血及基线 SHA-256。"""
    if not (ROOT / "dist" / "visual_baselines" / "manifest_sha256.json").exists():
        pytest.skip("工作区尚未生成视觉基线清单")
    res = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "verify_visual_qa.py"), "--strict"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, f"视觉 QA 门禁失败:\n{res.stdout}\n{res.stderr}"
    assert "45/45 全绿" in res.stdout


def test_v3_5_offline_static_inspector():
    """v3.5.0 Phase E: 核验 dist/inspector/index.html 零外链且内嵌全部 45 枚原典印章与交互溯源控件。"""
    html_p = ROOT / "dist" / "inspector" / "index.html"
    if not html_p.exists():
        if os.getenv("REQUIRE_VERIFIED_CANON") == "1":
            pytest.fail("REQUIRE_VERIFIED_CANON=1 但缺少 dist/inspector/index.html")
        pytest.skip("空白仓库 CI：尚未构建 dist/inspector/index.html")
    html = html_p.read_text(encoding="utf-8")
    scrubbed = html.replace("http://www.w3.org/2000/svg", "")
    assert "http://" not in scrubbed and "https://" not in scrubbed
    assert "solomon:saturn:01" in html and "solomon:moon:06" in html and "enochian:sigillum_dei_aemeth" in html
    assert "Copy BibTeX" in html and "BBox Overlay" in html
    # P1-3: verify WLC word-slice (solomon:saturn:05 Deut.10.17 = 4 words [8:12]) + traditional_purpose + plate_verification
    m = re.search(r"const ITEMS = (\[.*?\]);\n", html, flags=re.S)
    assert m is not None, "Embedded inspector ITEMS JSON not found"
    records = json.loads(m.group(1))
    sat05 = next(r for r in records if r["entity_id"] == "solomon:saturn:05")
    assert sat05.get("traditional_purpose")
    mars06 = next(r for r in records if r["entity_id"] == "solomon:mars:06")
    assert mars06.get("traditional_purpose") and mars06.get("plate_verification")
    assert mars06["plate_verification"]["plate_image_source"] == "mathers_1889_plate_VII.png"
    assert mars06["plate_verification"]["plate_image_sha256"] == "fe7505ef68093ac4"
    for rec in records:
        pv = rec.get("plate_verification") or {}
        for k in ("plate_image_source", "plate_image_sha256"):
            assert ")" not in pv.get(k, "") and "%28" not in pv.get(k, "") and "http" not in pv.get(k, "")
    deut = next(v for v in sat05["verses"] if v["osis"] == "Deut.10.17")
    assert deut["word_slice"] == "[8:12]"
    assert len(deut["hebrew"].split()) == 4, f"Expected 4-word slice for Deut.10.17, got: {deut['hebrew']!r}"


def test_v3_5_mcp_export_fabrication_tool(tmp_path, monkeypatch):
    """v3.5.0 Phase C/F: 核验 MCP 第 13 个工具 export_fabrication_bundle 可在只读库下实机导出。"""
    from mcp_server import server
    ws_db = ROOT / "dist" / "canon.sqlite"
    if not ws_db.exists():
        pytest.skip("工作区无 dist/canon.sqlite")
    monkeypatch.setattr(server, "CANON_DB_PATH", ws_db)
    monkeypatch.setattr(server, "OUTPUT_SVG_DIR", tmp_path)
    assert len(server.ALL_TOOLS) == 23
    res = server.export_fabrication_bundle("solomon:mars:06", diameter_mm=65.0, bleed_mm=2.0)
    assert Path(res["dxf_path"]).exists() and Path(res["pdf_path"]).exists() and Path(res["audit_path"]).exists()
    assert res["audit"]["dxf_front"]["text_entity_count"] == 0 and res["audit"]["pdf"]["pure_vector_verified"] is True
    # P2-2 & v3.6.0: verify outline_text=True passthrough + _outlined path isolation across ALL 4 MCP render tools
    r_sol = server.render_solomon_pentacle_svg("solomon:mars:06", outline_text=True)
    assert Path(r_sol["svg_path"]).stem.endswith("_outlined")
    sol_svg = Path(r_sol["svg_path"]).read_text(encoding="utf-8")
    assert "<text" not in sol_svg and "<textPath" not in sol_svg and r_sol["text_mode"] == "outlined"

    r_ak = server.render_agrippa_kamea_svg("jupiter", "Iophiel", outline_text=True)
    assert Path(r_ak["svg_path"]).stem.endswith("_outlined")
    ak_svg = Path(r_ak["svg_path"]).read_text(encoding="utf-8")
    assert "<text" not in ak_svg and "<textPath" not in ak_svg

    r_rn = server.render_old_norse_runic_svg(["sigr"], outline_text=True)
    assert Path(r_rn["svg_path"]).stem.endswith("_outlined")
    rn_svg = Path(r_rn["svg_path"]).read_text(encoding="utf-8")
    assert "<text" not in rn_svg and "<textPath" not in rn_svg

    r_sda = server.query_and_render_enochian(mode="sigillum_dei_aemeth", seal_only=True, outline_text=True)
    assert Path(r_sda["svg_path"]).stem.endswith("_outlined") and r_sda["text_mode"] == "outlined"
    sda_svg = Path(r_sda["svg_path"]).read_text(encoding="utf-8")
    assert "<text" not in sda_svg and "<textPath" not in sda_svg

    with pytest.raises(ValueError, match="sigillum_dei_aemeth"):
        server.query_and_render_enochian(mode="watchtower", outline_text=True)


def test_v3_6_wave1_solomon_gematria_book2_and_agrippa_scales_alphabets(monkeypatch):
    """v3.6.0 Wave 1: 实机验证 WLC Gematria 索引、所罗门 Book II 仪轨外键、阿格里帕 13 条神圣数梯与 22 字母双见证秘字对照。"""
    from mcp_server import server
    ws_db = ROOT / "dist" / "canon.sqlite"
    if not ws_db.exists():
        pytest.skip("工作区无 dist/canon.sqlite")
    monkeypatch.setattr(server, "CANON_DB_PATH", ws_db)

    # Tool #14: compute_and_search_gematria
    g_yhwh = server.compute_and_search_gematria(hebrew_text="יהוה", mode="standard", search_scope="words", limit=10)
    assert g_yhwh["computed"]["standard"] == 26 and g_yhwh["computed"]["katan"] == 17
    assert g_yhwh["computed"]["atbash"] == "מצפצ"
    assert g_yhwh["matched_words_count"] >= 1 and any(w["word"] == "יהוה" for w in g_yhwh["matched_words"])

    g_sh = server.compute_and_search_gematria(hebrew_text="שלום", mode="gadol", search_scope="words", limit=5)
    assert g_sh["computed"]["standard"] == 376 and g_sh["computed"]["gadol"] == 936 and g_sh["computed"]["katan"] == 16

    with pytest.raises(ValueError):
        server.compute_and_search_gematria(hebrew_text="YHWH")
    with pytest.raises(ValueError):
        server.compute_and_search_gematria(target_value=True)

    # Tool #15: lookup_solomon_book2_rituals
    b2_all = server.lookup_solomon_book2_rituals()
    assert b2_all["count"] >= 12
    bath = server.lookup_solomon_book2_rituals(entity_id="solomon:book2:ritual_bath_exorcism")
    assert bath["count"] == 1
    bath_item = bath["rituals"][0]
    assert bath_item["witness_id"] == "mathers_1889_key_of_solomon"
    assert len(bath_item["consecration_verses"]) == 3
    assert all(v["consonantal_hebrew"] for v in bath_item["consecration_verses"])

    # Tool #16: lookup_agrippa_scales_and_alphabets
    sc_all = server.lookup_agrippa_scales_and_alphabets(mode="scale")
    assert sc_all["count"] == 13
    sc12 = server.lookup_agrippa_scales_and_alphabets(mode="scale", scale_number=12)
    assert sc12["count"] == 2 and {s["scale_variant"] for s in sc12["scales"]} == {"cabalistic", "orphic"}
    sc11 = server.lookup_agrippa_scales_and_alphabets(mode="scale", scale_number=11)
    assert sc11["count"] == 1 and sc11["scales"][0]["archetypal_world"] == [] and sc11["scales"][0]["celestial_world"] == []

    al_all = server.lookup_agrippa_scales_and_alphabets(mode="alphabet_concordance")
    assert al_all["count"] == 22
    for row in al_all["letters"]:
        assert row["agrippa_witness_id"] == "eebo_agrippa_1651_a26565"
        assert row["mathers_witness_id"] == "mathers_1889_key_of_solomon"
        assert row["celestial"]["mathers_plate15_label_note"]
        assert row["malachim"]["mathers_plate15_label_note"]
        assert row["transitus_fluvii"]["mathers_plate15_label_note"]


def test_v3_7_wave2_picatrix_decans_behenian_and_runic_corpus(tmp_path):
    """Wave 2 (v3.7.0 / 0.9.0): 36 decans, 15 Behenian stars + IAU 1976 precession + election, 61 rune poems, Rundata FTS5, Coaxial Bindrune, 60-item inspector."""
    import json, sqlite3
    from pathlib import Path
    from mcp_server.electional_engine import compute_fixed_star_ecliptic, evaluate_fixed_star_election
    from mcp_server.server import (
        search_picatrix_decans_and_stars,
        evaluate_behenian_star_election,
        render_behenian_star_sigil_svg,
        search_runic_canon_corpus,
        render_bindrune_svg,
    )
    from mcp_server.old_norse_runic_renderer import render_coaxial_bindrune

    db = ROOT / "dist" / "canon.sqlite"
    if not db.exists():
        pytest.skip("canon.sqlite not built")

    # 1. Picatrix 36 Decans: [0, 360) continuity, Chaldean rulers, 36/36 la
    dec_res = search_picatrix_decans_and_stars(mode="decan", limit=50)
    assert dec_res["count"] == 36
    chaldean = ["mars", "sun", "venus", "mercury", "moon", "saturn", "jupiter"]
    for i, d in enumerate(dec_res["decans"], start=1):
        assert d["decan_index"] == i
        assert abs(d["start_deg"] - (i - 1) * 10.0) < 1e-9
        assert abs(d["end_deg"] - i * 10.0) < 1e-9
        assert d["chaldean_ruler"] == chaldean[(i - 1) % 7]
        assert d["excerpt_language"] == "la"
        assert d["excerpt_witness_id"] == "ms_krakow_bj793_picatrix"

    # 2. 15 Behenian Fixed Stars: unique character_sha256 + IAU 1976 Lieske precession accuracy < 0.05 deg
    star_res = search_picatrix_decans_and_stars(mode="behenian_star", limit=50)
    assert star_res["count"] == 15
    assert len({s["character_sha256"] for s in star_res["stars"]}) == 15

    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    regulus = dict(conn.execute("SELECT * FROM behenian_fixed_stars WHERE traditional_name LIKE 'Regulus%'").fetchone())
    spica = dict(conn.execute("SELECT * FROM behenian_fixed_stars WHERE traditional_name LIKE 'Spica%'").fetchone())
    conn.close()

    reg_j2000 = compute_fixed_star_ecliptic(regulus, 2451545.0)
    spi_j2000 = compute_fixed_star_ecliptic(spica, 2451545.0)
    assert abs(reg_j2000["longitude_deg"] - 149.829) < 0.05
    assert abs(spi_j2000["longitude_deg"] - 203.841) < 0.05
    assert reg_j2000["ephemeris_source"] in ("swisseph_fixstar2", "iau1976_j2000_precession")

    # Fixed star election + bool & orb guards
    ev = evaluate_behenian_star_election("Regulus", 51.5074, -0.1278, utc_time_iso="2026-06-15T12:00:00Z", orb_deg=1.0)
    assert ev["star"]["entity_id"] == "picatrix:behenian:07"
    assert ev["ruling_decan"] is not None
    assert ev["ephemeris_source"] in ("swisseph_fixstar2", "iau1976_j2000_precession")
    with pytest.raises(ValueError):
        evaluate_fixed_star_election(db, "Regulus", True, 0.0)
    with pytest.raises(ValueError):
        evaluate_fixed_star_election(db, "Regulus", 51.5, 0.0, orb_deg=5.0)

    # Render single Behenian star SVG (outlined -> 0 <text>)
    bsvg_res = render_behenian_star_sigil_svg("picatrix:behenian:01", outline_text=True)
    bsvg_txt = Path(bsvg_res["svg_path"]).read_text(encoding="utf-8")
    assert "<text" not in bsvg_txt and "<textPath" not in bsvg_txt
    assert 'data-role="behenian_character"' in bsvg_txt

    # 3. 61 Rune Poems (16 + 16 + 29) & Rundata ODbL-1.0 inscriptions FTS5
    poems_res = search_runic_canon_corpus(mode="rune_poem", limit=100)
    assert poems_res["count"] == 61
    inscr_res = search_runic_canon_corpus(mode="inscription", query="Haraldr", limit=20)
    assert inscr_res["count"] >= 1
    assert any(r["signum"] == "DR 42" for r in inscr_res["inscriptions"])

    # 4. Deterministic Coaxial Bindrune (0 <text> + master stave + closed-set dictionary gate)
    bind_res = render_coaxial_bindrune(db, ["maðr", "sól"], tmp_path, outline_text=True)
    bind_svg = Path(bind_res["svg_path"]).read_text(encoding="utf-8")
    assert "<text" not in bind_svg and "<textPath" not in bind_svg
    assert 'data-role="master_stave"' in bind_svg
    assert bind_res["audit"]["text_element_count"] == 0
    with pytest.raises(ValueError):
        render_coaxial_bindrune(db, ["notarealoldnorsewordxyz"], tmp_path, outline_text=True)

    # 5. Behenian 15-star visual baseline & 60-item offline static inspector
    behen_manifest = ROOT / "dist" / "visual_baselines" / "behenian_manifest_sha256.json"
    assert behen_manifest.exists()
    bm = json.loads(behen_manifest.read_text(encoding="utf-8"))
    assert bm["total_svgs"] == 15
    insp_html = (ROOT / "dist" / "inspector" / "index.html").read_text(encoding="utf-8")
    assert '"behenian"' in insp_html and "picatrix:behenian:15" in insp_html


def test_v3_8_wave3_enochian_keys_heptarchia_and_bibtex_fixes(tmp_path):
    """Wave 3 (v3.8.0 / 0.10.0): 48 Claves Angelicae, 662-entry lexicon, Heptarchia 49 + 9 unique SVGs, 69-item inspector, P1-1 BibTeX & P1-2 lazy import."""
    import json, sqlite3
    from pathlib import Path
    from scripts.build_static_inspector import collect_inspector_items
    from mcp_server.server import (
        ALL_TOOLS,
        query_enochian_keys_and_lexicon,
        query_and_render_heptarchia,
    )

    db = ROOT / "dist" / "canon.sqlite"
    if not db.exists():
        pytest.skip("canon.sqlite not built")

    # 0. MCP Server has 23 read-only tools
    assert len(ALL_TOOLS) == 23

    # 1. P1-2: Verify lazy svg_text_outliner import (no top-level eager import)
    for rel in ("scripts/render_behenian_star_svg.py", "scripts/render_heptarchia_svg.py"):
        src_lines = (ROOT / rel).read_text(encoding="utf-8").splitlines()
        top_imports = [ln for ln in src_lines[:35] if ln.strip().startswith(("import ", "from ")) and "svg_text_outliner" in ln]
        assert not top_imports, f"Eager top-level svg_text_outliner import found in {rel}: {top_imports}"

    # 2. 48 Claves Angelicae (19 base calls + 30 Aethyrs) & Enochian Lexicon (>= 200 entries)
    summary = query_enochian_keys_and_lexicon()
    assert summary["base_calls_count"] == 19
    assert summary["aethyr_expansions"] == 30
    assert summary["total_claves_angelicae"] == 48
    assert summary["lexicon_entry_count"] >= 200

    c1 = query_enochian_keys_and_lexicon(call_number=1)
    assert c1["witness_id"] == "bl_sloane_ms_3191_dee"
    assert "Ol sonf vors" in c1["enochian_text"]
    assert len(c1["words"]) >= 80

    c19_lil = query_enochian_keys_and_lexicon(call_number=19, aethyr_name="LIL")
    assert c19_lil["aethyr_expansion"]["clavis_number"] == 19
    assert "praf LIL" in c19_lil["aethyr_expansion"]["expanded_enochian_text"]
    assert len(c19_lil["aethyr_expansion"]["governors"]) == 3

    c19_tex = query_enochian_keys_and_lexicon(call_number=19, aethyr_name="TEX")
    assert c19_tex["aethyr_expansion"]["clavis_number"] == 48
    assert "praf TEX" in c19_tex["aethyr_expansion"]["expanded_enochian_text"]
    assert len(c19_tex["aethyr_expansion"]["governors"]) == 4

    lex_exact = query_enochian_keys_and_lexicon(word_query="micaolz")
    assert lex_exact["count"] == 1
    assert lex_exact["entries"][0]["lemma"] == "micaolz"
    lex_fts = query_enochian_keys_and_lexicon(word_query="Justice")
    assert lex_fts["count"] >= 1

    # 3. De Heptarchia Mystica: 49 Good Angels, 7 Kings/Princes, 9 unique artifacts & outlined SVGs
    hep_all = query_and_render_heptarchia(include_bonorum_49=True)
    assert len(hep_all["tabula_bonorum_49"]) == 49
    assert len(hep_all["planetary_hierarchy"]) == 7
    assert len(hep_all["artifacts"]) == 9
    assert len({a["primitives_sha256"] for a in hep_all["artifacts"]}) == 9

    hep_sun = query_and_render_heptarchia(weekday="Sunday", render_svg=True, outline_text=True)
    assert hep_sun["planetary_hierarchy"][0]["king_name"] == "Bobogel"
    svg_txt = Path(hep_sun["rendered"]["svg_path"]).read_text(encoding="utf-8")
    assert "<text" not in svg_txt and "<textPath" not in svg_txt
    assert 'data-role="heptarchia_artifact_geometry"' in svg_txt

    # 4. Heptarchia visual baseline (9/9) & 69-item offline inspector + P1-1 BibTeX exact dispatch
    hep_manifest = ROOT / "dist" / "visual_baselines" / "heptarchia_manifest_sha256.json"
    assert hep_manifest.exists()
    hm = json.loads(hep_manifest.read_text(encoding="utf-8"))
    assert hm["total_svgs"] == 9

    items = collect_inspector_items(db, ROOT / "dist" / "svg_outlined")
    assert len(items) == 69
    by_id = {it["entity_id"]: it for it in items}

    # P1-1 assertions: Behenian -> Agrippa (NOT Dee/Sloane 3188); Heptarchia -> De Heptarchia Mystica / Sloane MS 3191
    beh7_bib = by_id["picatrix:behenian:07"]["bibtex"]
    assert "Agrippa" in beh7_bib
    assert "Dee, John" not in beh7_bib and "Sloane MS 3188" not in beh7_bib

    hep_bib = by_id["enochian:heptarchia:tabula_sancta"]["bibtex"]
    assert "De Heptarchia Mystica" in hep_bib and "Sloane MS 3191" in hep_bib

    sda_bib = by_id["enochian:sigillum_dei_aemeth"]["bibtex"]
    assert "Mysteriorum Libri Quinque" in sda_bib and "Sloane MS 3188" in sda_bib

    sol_bib = by_id["solomon:saturn:01"]["bibtex"]
    assert "Key of Solomon" in sol_bib and "Mathers" in sol_bib

    insp_html = (ROOT / "dist" / "inspector" / "index.html").read_text(encoding="utf-8")
    assert '"heptarchia"' in insp_html and "enochian:heptarchia:tabula_sancta" in insp_html
    scrubbed = insp_html.replace("http://www.w3.org/2000/svg", "")
    assert "http://" not in scrubbed and "https://" not in scrubbed


def test_v3_8_1_p1_p2_final_polish_regressions():
    """v3.8.1 (0.10.1) 防回归门禁：P1-1 FTS5 bm25、P1-2 self-test 零污染 + arc_coverage_ratio>0、P1-3 王子王庭对齐、P1-4 call_number 20..48 自动展开、P2-1 版本号对齐。"""
    import hashlib, importlib.metadata, json, sqlite3, subprocess, sys
    import mcp_server
    from mcp_server.server import query_enochian_keys_and_lexicon

    db = ROOT / "dist" / "canon.sqlite"
    if not db.exists():
        pytest.skip("canon.sqlite not built")

    # P2-1: Package & module version aligned to 0.10.1
    assert importlib.metadata.version("hermetic-canon-db") == "0.10.2"
    assert mcp_server.__version__ == "0.10.2"

    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        # P1-1: Direct FTS5 query + bm25() with zero OperationalError
        fts_rows = conn.execute(
            "SELECT lemma, primary_gloss, bm25(enochian_lexicon_fts) FROM enochian_lexicon_fts WHERE enochian_lexicon_fts MATCH 'reign' LIMIT 5"
        ).fetchall()
        assert len(fts_rows) >= 1, "enochian_lexicon_fts MATCH 'reign' returned empty"
        assert any(r[0] == "sonf" for r in fts_rows)

        # P1-3: All 7 kings & all 7 princes in enochian_heptarchia_bonorum match their own court
        kings = conn.execute(
            "SELECT angel_name, king_name FROM enochian_heptarchia_bonorum WHERE role = 'king'"
        ).fetchall()
        princes = conn.execute(
            "SELECT angel_name, prince_name FROM enochian_heptarchia_bonorum WHERE role = 'prince'"
        ).fetchall()
        assert len(kings) == 7 and len(princes) == 7
        for aname, kname in kings:
            assert aname.lower() == kname.lower(), f"King mismatch: {aname} != {kname}"
        for aname, pname in princes:
            assert aname.lower() == pname.lower(), f"Prince mismatch: {aname} != {pname}"
    finally:
        conn.close()

    # P1-2: render_heptarchia_svg.py --self-test does NOT mutate dist/svg_heptarchia/ and arc_coverage_ratio > 0
    prod_svg = ROOT / "dist" / "svg_heptarchia" / "enochian_heptarchia_tabula_sancta.svg"
    prod_aud = ROOT / "dist" / "svg_heptarchia" / "enochian_heptarchia_tabula_sancta.audit.json"
    before_sha = hashlib.sha256(prod_svg.read_bytes()).hexdigest()
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "render_heptarchia_svg.py"), "--self-test", "--require-outline"],
        cwd=ROOT, check=True,
    )
    after_sha = hashlib.sha256(prod_svg.read_bytes()).hexdigest()
    assert before_sha == after_sha, "render_heptarchia_svg.py --self-test polluted production dist/svg_heptarchia!"
    aud_data = json.loads(prod_aud.read_text(encoding="utf-8"))
    assert aud_data["arc_coverage_ratio"] > 0.0, f"Expected arc_coverage_ratio > 0.0, got {aud_data['arc_coverage_ratio']}"

    # P1-4: query_enochian_keys_and_lexicon supports call_number=20..48 auto Aethyr expansion + strict guards
    c48 = query_enochian_keys_and_lexicon(call_number=48)
    assert c48["call_number"] == 48
    assert c48["aethyr_expansion"]["aethyr_number"] == 30
    assert c48["aethyr_expansion"]["aethyr_name"] == "TEX"
    assert "praf TEX" in c48["aethyr_expansion"]["expanded_enochian_text"]
    assert "{AETHYR_NAME}" not in c48["aethyr_expansion"]["expanded_enochian_text"]
    assert len(c48["aethyr_expansion"]["governors"]) == 4

    c20 = query_enochian_keys_and_lexicon(call_number=20)
    assert c20["aethyr_expansion"]["aethyr_name"] == "ARN"
    with pytest.raises(ValueError):
        query_enochian_keys_and_lexicon(call_number=48, aethyr_name="LIL")
    with pytest.raises(ValueError):
        query_enochian_keys_and_lexicon(call_number=49)
    with pytest.raises(ValueError):
        query_enochian_keys_and_lexicon(call_number=True)


def test_v3_8_2_sigillum_dei_full_witnesses_and_reverse_agla(tmp_path, monkeypatch):
    """v3.8.2 (0.10.2) 防回归门禁：真神之印 49 格/28 天使守恒、9 层正面、异文切换、fol.30r 标题栏、背面 AGLA、双面制造导出与 MCP 互斥守卫。"""
    import io
    import resvg_py
    from PIL import Image
    import render_sigillum_dei_svg as sda_mod
    import export_fabrication as fab
    from mcp_server import server

    ws_db = ROOT / "dist" / "canon.sqlite"
    if not ws_db.exists():
        pytest.skip("Workspace dist/canon.sqlite not present")

    data = sda_mod.load_sigillum_from_sqlite(ws_db)
    layers = data["full_seal_layers"]

    # 1. 49-cell column-major conservation & 28 angels {7/2} length sequence [1..7]
    grid49 = layers["outer_heptagon_49_cells"]
    col_major = "".join(grid49[r][c] for c in range(7) for r in range(7))
    assert col_major == "ZaphkielZadkielCumaelRaphaelHanialMichaelGabriel+"
    fl = layers["four_orders_28_angels"]["filiae_lucis"]
    assert [len(fl[(step * 2) % 7]) for step in range(7)] == [1, 2, 3, 4, 5, 6, 7]

    # 2. Obverse text mode tokens + Maltese & dot crosses >= 60
    svg_txt, rep_txt = sda_mod.render_sigillum_svg(data, outline_text=False)
    for tok in (
        "ω", "OG", "XE", "SAAI", "BTZKASE", "HEIDENE", "DEIMO", "MEGCBE", "ILAOI", "IHRLAA",
        "Stimcul", "Heeoa", "Esemeli", "Ilemese", "EDEKIEIL", "ORABIEL", "VA", "LE", "NA", "el",
    ):
        assert tok in svg_txt, f"Missing obverse token: {tok!r}"
    assert "✠" not in svg_txt
    m_cnt = svg_txt.count('data-role="maltese_cross"')
    d_cnt = svg_txt.count('data-role="dot_cross"')
    assert m_cnt > 0 and d_cnt > 0 and (m_cnt + d_cnt) >= 60

    # 3. --no-ornament-crosses removes dot_cross; --edition-variant sloane_3188_fol30r switches m/15/17/El with invariant 7 God names
    svg_no_orn, _ = sda_mod.render_sigillum_svg(data, ornament_crosses=False, outline_text=False)
    assert svg_no_orn.count('data-role="dot_cross"') == 0
    svg_fol30r, rep_fol30r = sda_mod.render_sigillum_svg(data, edition_variant="sloane_3188_fol30r", outline_text=False)
    assert [t["raw_derived"] for t in rep_fol30r["verified_automaton_traces"]] == [t["raw_derived"] for t in rep_txt["verified_automaton_traces"]]
    assert "40-Slot Automaton #6: &#x27;m&#x27;" in svg_fol30r or "40-Slot Automaton #6: 'm'" in svg_fol30r
    assert "40-Slot Automaton #21: 'y' (raw=y, jump=15" in svg_fol30r
    assert "40-Slot Automaton #35: 'o' (raw=o, jump=17" in svg_fol30r
    assert "Filii Lucis #1: El" in svg_fol30r

    def _raster_check(svg_s: str) -> None:
        assert "<text" not in svg_s and "<textPath" not in svg_s
        png = resvg_py.svg_to_bytes(svg_string=svg_s, width=1000, skip_system_fonts=True)
        img = Image.open(io.BytesIO(png)).convert("RGB")
        w, h = img.size
        px = img.load()
        bg = px[0, 0]
        ink = bleed = 0
        for y in range(h):
            ib = y < 10 or y >= h - 10
            for x in range(w):
                r, g, b = px[x, y]
                if abs(r - bg[0]) + abs(g - bg[1]) + abs(b - bg[2]) > 25:
                    ink += 1
                    if ib or x < 10 or x >= w - 10:
                        bleed += 1
        pct = ink / (w * h) * 100.0
        assert 1.0 <= pct <= 55.0 and bleed == 0, f"Raster QA failed: ink={pct:.2f}%, bleed={bleed}"

    # 4. --with-manuscript-header --outline-text -> 0 <text>, clean rasterization
    svg_hdr, rep_hdr = sda_mod.render_sigillum_svg(data, with_manuscript_header=True, outline_text=True)
    assert rep_hdr["text_element_count"] == 0
    _raster_check(svg_hdr)

    # 5. --render-reverse-agla --outline-text -> 0 <text>, reverse roles, clean rasterization
    svg_rev, rep_rev = sda_mod.render_sigillum_reverse_svg(data, outline_text=True)
    assert rep_rev["text_element_count"] == 0
    assert 'data-role="reverse_agla_letter"' in svg_rev
    assert 'data-role="reverse_cross_crosslet"' in svg_rev
    _raster_check(svg_rev)

    # 6. Duplex fabrication export (obverse + reverse AGLA, 120mm, mirrored)
    res_fab = fab.export_fabrication_bundle(
        ws_db,
        "enochian:sigillum_dei",
        duplex_back_entity_id="enochian:sigillum_dei_reverse",
        diameter_mm=120.0,
        mirror_back=True,
        out_dir=tmp_path,
    )
    aud = res_fab["audit"]
    assert aud["dxf_front"]["dxf_version"] == "AC1024" and aud["dxf_front"]["insunits"] == 4
    assert aud["dxf_front"]["text_entity_count"] == 0 and aud["dxf_front"]["diameter_error_mm"] <= 0.05
    assert aud["dxf_back"] is not None
    assert aud["dxf_back"]["dxf_version"] == "AC1024" and aud["dxf_back"]["insunits"] == 4
    assert aud["dxf_back"]["text_entity_count"] == 0 and aud["dxf_back"]["diameter_error_mm"] <= 0.05
    assert aud["pdf"]["pages"] == 2 and aud["pdf"]["pure_vector_verified"] is True
    # Guard against passing Sigillum Dei params to Solomon pentacles
    with pytest.raises(ValueError):
        fab.export_fabrication_bundle(ws_db, "solomon:mars:06", ornament_crosses=False, out_dir=tmp_path)

    # 7. MCP query_and_render_enochian guards & distinct non-colliding output filenames
    monkeypatch.setattr(server, "CANON_DB_PATH", ws_db)
    monkeypatch.setattr(server, "OUTPUT_SVG_DIR", tmp_path / "mcp_v382")
    with pytest.raises(ValueError):
        server.query_and_render_enochian(mode="watchtower", ornament_crosses=False)
    with pytest.raises(ValueError):
        server.query_and_render_enochian(mode="watchtower", render_reverse_agla=True)
    with pytest.raises(ValueError):
        server.query_and_render_enochian(mode="sigillum_dei_aemeth", render_reverse_agla=True, trace_god_names=True)
    with pytest.raises(ValueError):
        server.query_and_render_enochian(mode="sigillum_dei_aemeth", render_reverse_agla=True, with_manuscript_header=True)

    r1 = server.query_and_render_enochian(mode="sigillum_dei_aemeth", seal_only=True)
    r2 = server.query_and_render_enochian(mode="sigillum_dei_aemeth", seal_only=True, edition_variant="sloane_3188_fol30r")
    r3 = server.query_and_render_enochian(mode="sigillum_dei_aemeth", seal_only=True, ornament_crosses=False)
    r4 = server.query_and_render_enochian(mode="sigillum_dei_aemeth", seal_only=True, with_manuscript_header=True)
    r5 = server.query_and_render_enochian(mode="sigillum_dei_aemeth", render_reverse_agla=True, outline_text=True)
    paths = {r1["svg_path"], r2["svg_path"], r3["svg_path"], r4["svg_path"], r5["svg_path"]}
    assert len(paths) == 5, f"MCP output filenames collided: {paths}"


def test_apache2_license_and_pep639_metadata():
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "Apache License" in license_text and "Version 2.0" in license_text
    notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
    assert notice.strip() and len(notice.splitlines()) <= 12
    assert (ROOT / "LICENSE-DATA.md").is_file()
    assert (ROOT / "assets" / "fonts" / "OFL-1.1.txt").is_file()
    assert "license: Apache-2.0" in (ROOT / "CITATION.cff").read_text(encoding="utf-8").splitlines()
    assert importlib.metadata.metadata("hermetic-canon-db").get("License-Expression") == "Apache-2.0"
