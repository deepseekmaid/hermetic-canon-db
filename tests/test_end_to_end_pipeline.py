import re
import math
"""Hermetic Canon v4.0.3 (1.0.3) 端到端测试套件（干净冒烟门禁回归 + Phase A/B 边界安全回归 + 工作区 5/5 verified_canon 解耦验收）。"""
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
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "pytest-v402", "version": "1.0.3"}}}); assert "result" in recv(1)
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}); assert len(recv(2)["result"]["tools"]) == 25
        send({"jsonrpc": "2.0", "id": 3, "method": "resources/list", "params": {}}); assert {"canon://inventory", "canon://witnesses", "canon://traditions", "canon://certifications"}.issubset({r["uri"] for r in recv(3)["result"]["resources"]})
        send({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "get_canon_inventory", "arguments": {}}}); assert not recv(4)["result"].get("isError", False)
    finally:
        proc.terminate()
        try: proc.wait(timeout=3)
        except subprocess.TimeoutExpired: proc.kill()


def test_mcp_strict_stroke_flags(isolated_smoke_canon_db, tmp_path):
    import asyncio
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def exercise():
        spec = StdioServerParameters(
            command=sys.executable, args=["-m", "mcp_server.server"],
            env={**os.environ, "HERMETIC_CANON_DB": str(isolated_smoke_canon_db),
                 "HERMETIC_SVG_OUT": str(tmp_path)},
        )
        async with stdio_client(spec) as (reader, writer), ClientSession(reader, writer) as client:
            await client.initialize()
            async def call(**flags):
                args = dict(planet="mars", canonical_name_or_hebrew="Graphiel", write_ir_json=False)
                result = await client.call_tool("compile_ritual_stroke_program", args | flags)
                return result.model_dump(by_alias=True)

            minimal = await call(include_full_program=False)
            assert not minimal["isError"] and "program" not in json.loads(minimal["content"][0]["text"])
            for flag in ("include_full_program", "write_ir_json"):
                for value in ("yes", "true", "false", "1", 1, 0, 1.0, None, []):
                    assert (await call(**{flag: value}))["isError"], (flag, value)
                    assert not list(tmp_path.rglob("*.strokes.json"))
            full = await call(include_full_program=True, write_ir_json=True)
            assert not full["isError"]
            data = json.loads(full["content"][0]["text"])
            assert data["program"] and Path(data["stroke_ir_path"]).is_file()

            # v4.0.3 StrictInt: integral int passes, while float (1.0) is strictly rejected.
            mansions_ok = await client.call_tool("search_lunar_mansions", {"mansion_index": 1})
            assert not mansions_ok.model_dump(by_alias=True)["isError"], mansions_ok
            mansions_float = await client.call_tool("search_lunar_mansions", {"mansion_index": 1.0})
            assert mansions_float.model_dump(by_alias=True)["isError"], mansions_float

            listed = {t.name: t.model_dump(by_alias=True)["inputSchema"] for t in (await client.list_tools()).tools}
            assert len(listed) == 25
            props = listed["compile_ritual_stroke_program"]["properties"]
            assert props["write_ir_json"]["type"] == "boolean" and props["write_ir_json"]["default"] is True
            assert props["include_full_program"]["type"] == "boolean" and props["include_full_program"]["default"] is False

    asyncio.run(asyncio.wait_for(exercise(), timeout=45))


def test_verified_canon_workspace_integrity(tmp_path):
    """直接核验工作区 5/5 verified_canon 生产库、v3.4.2 终审不变量及 dist/svg/ 90 个成对产物（空白仓库 CI 自动跳过，设置 REQUIRE_VERIFIED_CANON=1 强制执行）。"""
    import mcp_server
    assert importlib.metadata.version("hermetic-canon-db") == "1.0.3"
    assert mcp_server.__version__ == "1.0.3"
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
    assert len(server.ALL_TOOLS) == 25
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
    bind_res = render_coaxial_bindrune(db, ["maðr", "sól"], tmp_path, outline_text=True, ligature_mode="coaxial_stave")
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

    # 0. MCP Server has 25 read-only tools
    assert len(ALL_TOOLS) == 25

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
    assert importlib.metadata.version("hermetic-canon-db") == "1.0.3"
    assert mcp_server.__version__ == "1.0.3"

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




def test_v4_0_alpha1_ductus_glyphs_and_ir_invariants(tmp_path):
    """v4.0.0-alpha.1 (0.11.0) 零 SQLite 空白克隆门禁：三套单线 Ductus 字库 + Ritual Stroke Program IR 不变量。"""
    import copy
    from scripts import ductus_glyphs as dg
    from scripts import ritual_stroke_ir as ir_mod

    # 1. 50 Runes (49 unique runes + separator ᛬), top-to-bottom main staves, twig ductus & mirror_x
    assert len(dg.RUNIC_DUCTUS) >= 50
    for ch in dg.REQUIRED_RUNIC_50:
        assert ch in dg.RUNIC_DUCTUS, f"Missing rune: {ch!r}"
        g = dg.RUNIC_DUCTUS[ch]
        for (x1, y1), (x2, y2) in g.get("main_staves", []):
            assert y2 > y1, f"Rune {ch!r} main stave not top-to-bottom: {(x1, y1)} -> {(x2, y2)}"

    g_conv = dg.get_rune_ductus("ᚠ", twig_ductus_mode="converging_downcut")
    g_out = dg.get_rune_ductus("ᚠ", twig_ductus_mode="outward_branch")
    assert len(g_conv["twigs"]) == len(g_out["twigs"]) >= 2
    assert g_conv["twigs"][0] != g_out["twigs"][0], "converging_downcut vs outward_branch must differ"

    g_mir = dg.get_rune_ductus("ᚠ", twig_ductus_mode="converging_downcut", mirror_x=True)
    assert g_mir["twigs"][0] != g_conv["twigs"][0], "mirror_x must flip branch X coordinates"

    # 2. 27 Hebrew STAM consonants (22 base + 5 sofit), horizontal L->R, vertical T->B, RTL layout & Mukaf Gvil guard
    assert len(dg.HEBREW_STAM_DUCTUS) == 27
    for ch in dg.REQUIRED_HEBREW_27:
        segs = dg.HEBREW_STAM_DUCTUS[ch]
        assert len(segs) >= 1
        for seg in segs:
            role, p0, p1 = seg[0], seg[1], seg[2]
            if role == "hebrew_horizontal":
                assert p1[0] > p0[0], f"Hebrew STAM {ch!r} horizontal stroke not L->R: {seg}"
            elif role == "hebrew_vertical":
                assert p1[1] > p0[1], f"Hebrew STAM {ch!r} vertical stroke not T->B: {seg}"

    stam_word = dg.layout_hebrew_stam_word("אגלא", cx=500.0, cy=100.0, font_size=40.0)
    assert stam_word["writing_direction"] == "rtl"
    assert len(stam_word["strokes"]) >= 4
    assert stam_word["min_clearance"] > 0.0
    assert stam_word["glyph_centers"][0][0] > stam_word["glyph_centers"][-1][0]

    # 3. Hershey 1967 Public Domain centerline coverage (ASCII + Greek omega + Old Norse AE)
    for ch in ("A", "Z", "a", "z", "0", "9", "ω", "Ω", "Æ", "æ", "-", ":"):
        assert ch in dg.HERSHEY_SINGLE_LINE, f"Missing Hershey glyph: {ch!r}"
    lat_strokes = dg.layout_single_stroke_latin("AGLA Ω 1533", x=10.0, y=50.0, font_size=18.0)
    assert len(lat_strokes["strokes"]) >= 8

    # 4. IR validator hard gates: valid program passes, gap seq_id / forged provenance / blóta-sóa rejected
    valid_prog = {
        "ir_version": "1.0",
        "tradition_id": "agrippa_1533",
        "entity_id": "agrippa:kamea:saturn:agiel",
        "order_mode": "physical_fabrication_order",
        "canvas": {"width": 1000.0, "height": 1000.0, "units": "px"},
        "semantic_plan": {
            "intent_or_tokens": ["Agiel"],
            "canonical_tables": ["agrippa_kameas", "agrippa_canonical_names"],
            "foreign_keys": ["eebo_agrippa_1651_a26565"],
            "historical_notes": ["Agrippa Book II Ch. XXII"],
            "recitation_refs": ["Agiel"],
        },
        "phases": [
            {
                "phase_id": "sigil_path",
                "phase_order": 1,
                "label": "Sigil Path",
                "ductus_provenance": "traditional_algorithmic",
                "recitation_refs": ["Agrippa Book II Ch. XXII"],
                "units": [
                    {
                        "unit_id": "unit_sigil",
                        "label": "Agiel Sigil",
                        "script": "geometric",
                        "writing_direction": "ltr",
                        "unit_tangent_vec": [1.0, 0.0],
                        "strokes": [
                            {
                                "seq_id": 1,
                                "d": "M 100.0 100.0 L 200.0 200.0",
                                "start_pt": [100.0, 100.0],
                                "end_pt": [200.0, 200.0],
                                "stroke_role": "sigil_segment",
                                "ductus_provenance": "traditional_algorithmic",
                                "note": "Agiel segment 1",
                                "recitation_ref": "Agiel",
                            },
                            {
                                "seq_id": 2,
                                "d": "M 190.0 210.0 L 210.0 190.0",
                                "start_pt": [190.0, 210.0],
                                "end_pt": [210.0, 190.0],
                                "stroke_role": "terminal_bar",
                                "ductus_provenance": "traditional_algorithmic",
                                "note": "Terminal bar",
                                "recitation_ref": "Agiel",
                            },
                        ],
                    }
                ],
            }
        ],
    }
    res_ok = ir_mod.validate_stroke_program(valid_prog)
    assert res_ok["valid"] is True and res_ok["stroke_count"] == 2

    # 4a. Non-contiguous seq_id rejected
    bad_gap = copy.deepcopy(valid_prog)
    bad_gap["phases"][0]["units"][0]["strokes"][1]["seq_id"] = 3
    with pytest.raises(ValueError):
        ir_mod.validate_stroke_program(bad_gap)

    # 4b. Forged primary_manuscript_explicit on modern terminal_bar rejected
    bad_prov = copy.deepcopy(valid_prog)
    bad_prov["phases"][0]["units"][0]["strokes"][1]["ductus_provenance"] = "primary_manuscript_explicit"
    with pytest.raises(ValueError):
        ir_mod.validate_stroke_program(bad_prov)

    # 4c. Prohibited blóta / sóa in Old Norse carving phase rejected
    bad_norse = copy.deepcopy(valid_prog)
    bad_norse["tradition_id"] = "old_norse_runic"
    bad_norse["entity_id"] = "old_norse:test"
    bad_norse["phases"][0]["label"] = "blóta carving step"
    with pytest.raises(ValueError):
        ir_mod.validate_stroke_program(bad_norse)

    # 5. Preview SVG renders cleanly with numbered stroke badges and no <script>
    prev_path = tmp_path / "preview.svg"
    ir_mod.render_stroke_program_preview_svg(valid_prog, prev_path)
    svg_prev = prev_path.read_text(encoding="utf-8")
    assert "<svg" in svg_prev and "<script" not in svg_prev
    assert 'data-stroke-seq="1"' in svg_prev and 'data-stroke-seq="2"' in svg_prev


def test_v4_0_alpha1_semantic_runes_agrippa_and_gcode(tmp_path, monkeypatch):
    """v4.0.0-alpha.1 (0.11.0) 全库闭环门禁：古诺尔斯三表语义笔序、阿格里帕多阶避让弧/自环与三机种单线 G-code/DXF/HPGL 反向审计。"""
    import ezdxf
    from mcp_server import server
    from scripts import export_fabrication as fab
    from scripts import ritual_stroke_ir as ir_mod

    ws_db = ROOT / "dist" / "canon.sqlite"
    if not ws_db.exists():
        if os.getenv("REQUIRE_VERIFIED_CANON") == "1":
            pytest.fail(f"REQUIRE_VERIFIED_CANON=1 但工作区数据库不存在: {ws_db}")
        pytest.skip("工作区无已灌库 dist/canon.sqlite（空白克隆模式）")

    monkeypatch.setattr(server, "CANON_DB_PATH", ws_db)
    monkeypatch.setattr(server, "OUTPUT_SVG_DIR", tmp_path / "mcp_w4a")

    # 1. Old Norse semantic bindrune (coaxial_stave + historical_ligature) & Elder Futhark RTL/boustrophedon
    res_coax = server.render_bindrune_svg(
        lemmas=["sigr", "vernd"],
        futhark_variant="younger_long_branch",
        ligature_mode="coaxial_stave",
        emit_stroke_ir=True,
    )
    assert res_coax["strokes_ir_path"] and Path(res_coax["strokes_ir_path"]).is_file()
    ir_coax = json.loads(Path(res_coax["strokes_ir_path"]).read_text(encoding="utf-8"))
    assert ir_mod.validate_stroke_program(ir_coax)["valid"] is True
    coax_strokes = [s for _, _, s in ir_mod.iter_all_strokes(ir_coax)]
    assert coax_strokes[0]["seq_id"] == 1 and coax_strokes[0]["stroke_role"] == "main_stave"
    sem_ctx = res_coax.get("semantic_context", {})
    assert len(sem_ctx.get("rune_poems", [])) > 0
    assert all(p.get("match_reason") != "historical_bindrune_ligature_attested" for p in sem_ctx.get("epigraphic_parallels", []))
    all_text_coax = json.dumps(ir_coax, ensure_ascii=False).lower()
    assert "blóta" not in all_text_coax and "sóa" not in all_text_coax

    res_hist = server.render_bindrune_svg(
        lemmas=["sigr", "vernd"],
        futhark_variant="younger_long_branch",
        ligature_mode="historical_ligature",
        emit_stroke_ir=True,
    )
    assert len(res_hist["semantic_context"]["epigraphic_parallels"]) > 0
    ir_hist = json.loads(Path(res_hist["strokes_ir_path"]).read_text(encoding="utf-8"))
    assert ir_mod.validate_stroke_program(ir_hist)["valid"] is True

    res_boust = server.render_old_norse_runic_svg(
        verified_lemmas=["sigr", "vernd", "friðr"],
        futhark_variant="elder_futhark",
        writing_direction="boustrophedon",
        preserve_repeats=True,
        emit_stroke_ir=True,
    )
    ir_boust = json.loads(Path(res_boust["strokes_ir_path"]).read_text(encoding="utf-8"))
    assert ir_mod.validate_stroke_program(ir_boust)["valid"] is True

    # 2. Agrippa Kamea: Taphthartharath (avoidance Q-curves), Agiel (avoidance + self-loop), Sorath (self-loop)
    res_taph = server.render_agrippa_kamea_svg(
        planet="mercury",
        canonical_name_or_hebrew="Taphthartharath",
        sigil_style="hermetic_kamea_path",
        emit_stroke_ir=True,
    )
    assert res_taph["strokes_ir_path"] and Path(res_taph["strokes_ir_path"]).is_file()
    ir_taph = json.loads(Path(res_taph["strokes_ir_path"]).read_text(encoding="utf-8"))
    assert ir_mod.validate_stroke_program(ir_taph)["valid"] is True
    taph_strokes = [s for _, _, s in ir_mod.iter_all_strokes(ir_taph)]
    q_curves = [s for s in taph_strokes if " Q " in s["d"] and s["stroke_role"] == "sigil_segment"]
    assert len(q_curves) >= 4, f"Taphthartharath should have >=4 avoidance Q-curves, got {len(q_curves)}"
    for s in taph_strokes:
        assert s["ductus_provenance"] != "primary_manuscript_explicit"
    assert ir_taph["semantic_plan"].get("divine_scale") is not None

    res_agiel = server.render_agrippa_kamea_svg(
        planet="saturn",
        canonical_name_or_hebrew="Agiel",
        sigil_style="agrippa_ringlet",
        emit_stroke_ir=True,
    )
    ir_agiel = json.loads(Path(res_agiel["strokes_ir_path"]).read_text(encoding="utf-8"))
    assert ir_mod.validate_stroke_program(ir_agiel)["valid"] is True
    agiel_strokes = [s for _, _, s in ir_mod.iter_all_strokes(ir_agiel)]
    assert any(" C " in s["d"] for s in agiel_strokes), "Agiel (1->1) must emit teardrop cubic self-loop"
    assert any(" Q " in s["d"] for s in agiel_strokes), "Agiel (1<->3) must emit avoidance Q-curves"

    res_sorath = server.render_agrippa_kamea_svg(
        planet="sun",
        canonical_name_or_hebrew="Sorath",
        sigil_style="hermetic_kamea_path",
        emit_stroke_ir=True,
    )
    ir_sorath = json.loads(Path(res_sorath["strokes_ir_path"]).read_text(encoding="utf-8"))
    assert ir_mod.validate_stroke_program(ir_sorath)["valid"] is True
    sorath_strokes = [s for _, _, s in ir_mod.iter_all_strokes(ir_sorath)]
    assert any(" C " in s["d"] for s in sorath_strokes), "Sorath (6->6) must emit teardrop cubic self-loop"

    # 3. Single-stroke order-preserving fabrication (DXF + 3-profile G-code + HPGL + reverse verification)
    fab_out = tmp_path / "fab_single_stroke"
    for prof in ("plotter_pen", "laser_single_line", "cnc_vcarve"):
        exp = fab.export_single_stroke_fabrication(
            ir_taph,
            target_width_mm=80.0,
            machine_profile=prof,
            out_dir=fab_out,
            slug=f"taph_{prof}",
        )
        aud = exp["audit"]
        assert aud["dxf"]["dxf_version"] == "AC1024" and aud["dxf"]["insunits"] == 4
        assert aud["dxf"]["text_entity_count"] == 0
        assert aud["dxf"]["stroke_order_entity_count"] == aud["stroke_count"]
        assert aud["gcode"]["verification"]["verified"] is True
        assert aud["gcode"]["verification"]["unsafe_rapid_moves"] == 0
        assert aud["gcode"]["verification"]["stroke_count"] == aud["stroke_count"]
        doc = ezdxf.readfile(exp["dxf_path"])
        layers = {e.dxf.layer for e in doc.modelspace()}
        assert "STROKE_ORDER" in layers and "REGISTRATION" in layers
        hpgl_txt = Path(exp["hpgl_path"]).read_text(encoding="utf-8")
        assert hpgl_txt.startswith("IN;SP1;")
        ver = fab.verify_gcode_against_ir(Path(exp["gcode_path"]), ir_taph, machine_profile=prof)
        assert ver["verified"] is True

    # Also verify Old Norse bindrune single-stroke export
    exp_runes = fab.export_single_stroke_fabrication(
        ir_coax,
        target_width_mm=60.0,
        machine_profile="plotter_pen",
        out_dir=fab_out,
        slug="norse_coax",
    )
    assert exp_runes["audit"]["gcode"]["verification"]["verified"] is True


def test_v4_0_beta1_plate15_enochian_and_circular_ductus(tmp_path):
    """v4.0.0-beta.1 (0.12.0) 零 SQLite 空白克隆门禁：Pre-1 护栏 + Plate XV 66 字 + 以诺 21 字母 RTL + 圆弧单线笔序。"""
    import scripts.ductus_glyphs as dg
    import scripts.mystic_alphabets_plate15 as p15
    import scripts.ritual_stroke_ir as ir_mod
    import scripts.svg_text_outliner as outliner

    # Pre-1: positive finite guard & Mukaf Gvil guard & Hebrew separators
    for bad in (True, False, 0, -5.0, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            dg.layout_hebrew_stam_word("יהוה", cx=100.0, cy=100.0, font_size=bad)
        with pytest.raises(ValueError):
            dg.layout_single_stroke_latin("AGLA", x=100.0, y=100.0, font_size=bad)
    with pytest.raises(ValueError):
        dg.layout_hebrew_stam_word("יהוה", cx=100.0, cy=100.0, font_size=30.0, letter_spacing_factor=0.60)
    sep_unit = dg.layout_hebrew_stam_word("יהוה · אדני ✦", cx=200.0, cy=200.0, font_size=24.0)
    assert len(sep_unit["strokes"]) > 0

    # Plate XV 3 x 22 = 66 unique glyphs; skeleton mystic_stroke precedes ringlet
    p15_sigs = set()
    for alpha_name in ("celestial", "malachim", "transitus_fluvii"):
        for ch in p15.CELESTIAL_22:
            g = dg.get_mystic_glyph_ductus(alpha_name, ch)
            assert g["ductus_provenance"] == "traditional_algorithmic"
            sig = json.dumps({"s": g["strokes"], "r": g["ringlets"]}, sort_keys=True)
            p15_sigs.add(sig)
    assert len(p15_sigs) == 66, f"Plate XV expected 66 unique glyphs, got {len(p15_sigs)}"

    mword = dg.layout_mystic_word_ductus("malachim", "א", cx=300.0, cy=300.0, step=22.0, scale=0.8, rtl=True)
    assert mword["writing_direction"] == "rtl"
    mroles = [s["stroke_role"] for s in mword["strokes"]]
    assert "mystic_stroke" in mroles and "ringlet" in mroles
    assert max(i for i, r in enumerate(mroles) if r == "mystic_stroke") < min(
        i for i, r in enumerate(mroles) if r == "ringlet"
    )

    # Enochian 21/21 unique glyphs, default RTL, primary_manuscript_explicit, no Golden Dawn phonetics
    assert len(dg.ENOCHIAN_21_DUCTUS) == 21
    en_sigs = set()
    for letter in dg.ENOCHIAN_21_DUCTUS:
        eg = dg.get_enochian_ductus(letter)
        assert eg["ductus_provenance"] == "primary_manuscript_explicit"
        en_sigs.add(json.dumps(eg["strokes"], sort_keys=True))
    assert len(en_sigs) == 21
    eword = dg.layout_enochian_word("OL SONF VORSG", cx=250.0, cy=250.0, font_size=20.0)
    assert eword["writing_direction"] == "rtl"
    assert "golden dawn" not in json.dumps(eword, ensure_ascii=False).lower()

    # Hershey 88/88 unique glyphs (including &, |, ·, —)
    assert len(dg.HERSHEY_SINGLE_LINE) == 88
    for sym in ("&", "|", "·", "—"):
        assert sym in dg.HERSHEY_SINGLE_LINE

    # Circular arc layouts: Hebrew CCW logical RTL & Latin CW + CW/CCW validator guard
    heb_arc = dg.layout_hebrew_stam_arc("יהוה אלהים צבאות", cx=500.0, cy=500.0, radius=320.0, font_size=26.0)
    lat_arc = dg.layout_single_stroke_latin_arc("ECCE DOMINUS", cx=500.0, cy=500.0, radius=360.0, font_size=22.0)
    assert heb_arc["writing_direction"] == "counterclockwise"
    assert lat_arc["writing_direction"] == "clockwise"
    assert heb_arc.get("arc_center") == [500.0, 500.0]
    assert lat_arc.get("arc_center") == [500.0, 500.0]

    seq = 1
    units_clean = []
    for uid, lbl, scr, raw_u in (
        ("u_heb_arc", "Hebrew CCW Arc", "hebrew_stam", heb_arc),
        ("u_lat_arc", "Latin CW Arc", "latin_single_line", lat_arc),
    ):
        sts = []
        for st in raw_u["strokes"]:
            st_copy = {k: v for k, v in st.items() if k != "char"}
            st_copy["seq_id"] = seq
            seq += 1
            sts.append(st_copy)
        units_clean.append({
            "unit_id": uid,
            "label": lbl,
            "script": scr,
            "writing_direction": raw_u["writing_direction"],
            "unit_tangent_vec": raw_u.get("unit_tangent_vec", [1.0, 0.0]),
            "arc_center": raw_u["arc_center"],
            "glyph_centers": raw_u["glyph_centers"],
            "strokes": sts,
        })

    prog = {
        "ir_version": "1.0",
        "tradition_id": "solomon_clavicula_1889",
        "entity_id": "test:circular_arc",
        "order_mode": "physical_fabrication_order",
        "canvas": {"width": 1000.0, "height": 1000.0, "units": "px"},
        "semantic_plan": {"intent_or_tokens": ["יהוה", "ECCE DOMINUS"], "canonical_tables": ["solomon_pentacles"], "foreign_keys": ["solomon:mars:06"], "historical_notes": ["Wave 4B circular arc self-test"], "recitation_refs": []},
        "phases": [
            {
                "phase_id": "p1_circular_arcs",
                "phase_order": 1,
                "label": "Circular Arcs",
                "ductus_provenance": "traditional_algorithmic",
                "recitation_refs": [],
                "units": units_clean,
            }
        ],
    }
    assert ir_mod.validate_stroke_program(prog)["valid"] is True

    # Tamper CW/CCW direction and confirm validator rejects it
    bad_prog = json.loads(json.dumps(prog))
    bad_prog["phases"][0]["units"][0]["writing_direction"] = "clockwise"
    with pytest.raises(ValueError):
        ir_mod.validate_stroke_program(bad_prog)

    # Backward-compatible logical_emission_order flag on shape_and_outline_arc
    arc_default = outliner.shape_and_outline_arc("יהוה", script="hebrew", font_size=24.0, cx=500.0, cy=500.0, radius=300.0, rtl=True, logical_emission_order=False)
    arc_logical = outliner.shape_and_outline_arc("יהוה", script="hebrew", font_size=24.0, cx=500.0, cy=500.0, radius=300.0, rtl=True, logical_emission_order=True)
    assert arc_default["glyph_count"] == arc_logical["glyph_count"] and arc_logical["glyph_count"] > 0 and arc_logical["d"] != arc_default["d"]


def test_v4_0_beta1_solomon_sigillum_behenian_heptarchia_ir_and_gcode(tmp_path):
    """v4.0.0-beta.1 (0.12.0) 全库闭环门禁：Pre-2/Pre-3 + 所罗门 44/44 + 真神之印双序 + 贝赫尼 15/15 + 七王论 9/9 + G-code 保序审计。"""
    import sqlite3
    import mcp_server.server as server
    from mcp_server.old_norse_runic_renderer import compile_runic_stroke_program
    import scripts.export_fabrication as fab
    import scripts.ritual_stroke_ir as ir_mod
    from scripts.render_solomon_pentacle import compile_solomon_stroke_program
    from scripts.render_sigillum_dei_svg import compile_sigillum_stroke_program
    from scripts.render_behenian_star_svg import compile_behenian_stroke_program
    from scripts.render_heptarchia_svg import compile_heptarchia_stroke_program

    canon_db = ROOT / "dist" / "canon.sqlite"
    if not canon_db.is_file():
        pytest.skip("requires verified dist/canon.sqlite")

    # Tool count updated to 25 in v4.0.0
    assert len(server.ALL_TOOLS) == 25

    # Pre-2: historical_ligature preserve_repeats parity
    ir_dedup = compile_runic_stroke_program(canon_db, ["sigr", "sigr"], render_mode="historical_ligature", preserve_repeats=False)
    ir_keep = compile_runic_stroke_program(canon_db, ["sigr", "sigr"], render_mode="historical_ligature", preserve_repeats=True)
    assert ir_mod.validate_stroke_program(ir_dedup)["valid"] is True
    assert ir_mod.validate_stroke_program(ir_keep)["valid"] is True
    assert ir_mod.validate_stroke_program(ir_keep)["stroke_count"] > ir_mod.validate_stroke_program(ir_dedup)["stroke_count"]

    # 1. All 44 Solomon pentacles IR
    conn = sqlite3.connect(f"file:{canon_db}?mode=ro", uri=True)
    try:
        sol_ids = [r[0] for r in conn.execute("SELECT entity_id FROM solomon_pentacles ORDER BY mathers_figure ASC").fetchall()]
        beh_ids = [r[0] for r in conn.execute("SELECT entity_id FROM behenian_fixed_stars ORDER BY entity_id ASC").fetchall()]
        hep_ids = [r[0] for r in conn.execute("SELECT entity_id FROM enochian_heptarchia_artifacts ORDER BY entity_id ASC").fetchall()]
    finally:
        conn.close()
    assert len(sol_ids) == 44 and len(beh_ids) == 15 and len(hep_ids) == 9

    for eid in sol_ids:
        prog = compile_solomon_stroke_program(canon_db, eid)
        assert ir_mod.validate_stroke_program(prog)["valid"] is True

    # 2. Sigillum Dei dual-order IR & Filiae Lucis +2 step sequence
    sda_phys = compile_sigillum_stroke_program(canon_db, order_mode="physical_fabrication_order")
    sda_dict = compile_sigillum_stroke_program(canon_db, order_mode="manuscript_dictation_order")
    sda_fol30 = compile_sigillum_stroke_program(canon_db, order_mode="physical_fabrication_order", edition_variant="sloane_3188_fol30r", ornament_crosses=False)
    assert ir_mod.validate_stroke_program(sda_phys)["valid"] is True
    assert ir_mod.validate_stroke_program(sda_dict)["valid"] is True
    assert ir_mod.validate_stroke_program(sda_fol30)["valid"] is True
    assert sda_phys["phases"][-1]["phase_id"] == "reverse_agla_cross_crosslet"
    assert sda_dict["phases"][0]["phase_id"] == "reverse_agla_cross_crosslet"
    assert "1582-03-10" in json.dumps(sda_dict["phases"][0], ensure_ascii=False)
    assert ir_mod.validate_stroke_program(sda_fol30)["stroke_count"] < ir_mod.validate_stroke_program(sda_phys)["stroke_count"]

    # Verify Filiae Lucis exact +2 order
    fl_phase = next(p for p in sda_phys["phases"] if p["phase_id"] == "obverse_5_heptagram_7_2_and_filiae")
    fl_unit = next(u for u in fl_phase["units"] if u["unit_id"] == "unit_filiae_lucis_7_2_order")
    fl_seq = []
    for st in fl_unit["strokes"]:
        ref = st.get("recitation_ref", "")
        if ref and (not fl_seq or fl_seq[-1] != ref):
            fl_seq.append(ref)
    assert [r.split(": ", 1)[1] for r in fl_seq] == ["I", "Ih", "Ilr", "Dmal", "Heeoa", "Beigia", "Stimcul"]

    # 3. All 15 Behenian stars IR (no Picatrix prayer ritual)
    for eid in beh_ids:
        prog = compile_behenian_stroke_program(canon_db, eid)
        assert ir_mod.validate_stroke_program(prog)["valid"] is True
        blob = json.dumps(prog, ensure_ascii=False).lower()
        assert "picatrix prayer" not in blob

    # 4. All 9 Heptarchia artifacts IR
    for eid in hep_ids:
        prog = compile_heptarchia_stroke_program(canon_db, eid)
        assert ir_mod.validate_stroke_program(prog)["valid"] is True

    # 5. MCP tool wiring (with isolated OUTPUT_SVG_DIR & verified CANON_DB_PATH)
    orig_out = server.OUTPUT_SVG_DIR
    orig_db = server.CANON_DB_PATH
    server.OUTPUT_SVG_DIR = tmp_path / "mcp_svg"
    server.CANON_DB_PATH = canon_db
    try:
        r_sol = server.render_solomon_pentacle_svg("solomon:mars:06", emit_stroke_ir=True)
        assert Path(r_sol["strokes_ir_path"]).is_file()
        r_sda = server.query_and_render_enochian(mode="sigillum_dei_aemeth", emit_stroke_ir=True, order_mode="manuscript_dictation_order")
        assert Path(r_sda["strokes_ir_path"]).is_file() and r_sda["order_mode"] == "manuscript_dictation_order"
        with pytest.raises(ValueError):
            server.query_and_render_enochian(mode="watchtower", emit_stroke_ir=True)
        r_beh = server.render_behenian_star_sigil_svg("picatrix:behenian:01", emit_stroke_ir=True)
        assert Path(r_beh["strokes_ir_path"]).is_file()
        r_hep = server.query_and_render_heptarchia(entity_id="enochian:heptarchia:tabula_sancta", render_svg=True, emit_stroke_ir=True)
        assert Path(r_hep["rendered"]["strokes_ir_path"]).is_file()
    finally:
        server.OUTPUT_SVG_DIR = orig_out
        server.CANON_DB_PATH = orig_db

    # 6. Single-stroke G-code / DXF / HPGL round-trip + Pre-3 tamper verification (3 tamper cases)
    fab_out = tmp_path / "fab_w4b"
    sol_ir = compile_solomon_stroke_program(canon_db, "solomon:mars:06")
    beh_ir = compile_behenian_stroke_program(canon_db, "picatrix:behenian:01")
    hep_ir = compile_heptarchia_stroke_program(canon_db, "enochian:heptarchia:tabula_sancta")
    beh_gcode_path = None
    sda_laser_gcode_path = None
    for slug, prog, prof in (
        ("sol_mars6", sol_ir, "plotter_pen"),
        ("sda_phys", sda_phys, "laser_single_line"),
        ("beh_01", beh_ir, "plotter_pen"),
        ("hep_tabula", hep_ir, "cnc_vcarve"),
    ):
        exp = fab.export_single_stroke_fabrication(prog, target_width_mm=80.0, machine_profile=prof, out_dir=fab_out, slug=slug)
        assert exp["audit"]["dxf"]["text_entity_count"] == 0
        assert exp["audit"]["gcode"]["verification"]["verified"] is True
        assert Path(exp["hpgl_path"]).read_text(encoding="utf-8").startswith("IN;SP1;")
        if slug == "beh_01":
            beh_gcode_path = Path(exp["gcode_path"])
        elif slug == "sda_phys":
            sda_laser_gcode_path = Path(exp["gcode_path"])

    # Pre-3 tamper tests (3 cases): swap strokes, drop stroke, reverse stroke blocks
    gcode_orig = beh_gcode_path.read_text(encoding="utf-8")
    delim = "; STEP "
    assert delim in gcode_orig
    blocks = gcode_orig.split(delim)
    assert len(blocks) > 4
    # 1) Swap first two strokes
    p_swap = fab_out / "tamper_swap.gcode"
    p_swap.write_text(blocks[0] + delim + delim.join([blocks[2], blocks[1]] + blocks[3:]), encoding="utf-8")
    with pytest.raises(ValueError):
        fab.verify_gcode_against_ir(p_swap, beh_ir, target_width_mm=80.0, machine_profile="plotter_pen")
    # 2) Drop a stroke
    p_drop = fab_out / "tamper_drop.gcode"
    p_drop.write_text(blocks[0] + delim + delim.join(blocks[1:-1]), encoding="utf-8")
    with pytest.raises(ValueError):
        fab.verify_gcode_against_ir(p_drop, beh_ir, target_width_mm=80.0, machine_profile="plotter_pen")
    # 3) Reverse stroke order
    p_rev = fab_out / "tamper_reverse.gcode"
    p_rev.write_text(blocks[0] + delim + delim.join(list(reversed(blocks[1:]))), encoding="utf-8")
    with pytest.raises(ValueError):
        fab.verify_gcode_against_ir(p_rev, beh_ir, target_width_mm=80.0, machine_profile="plotter_pen")
    # P1-1 unsafe rapid-travel tamper tests (2 cases):
    # 4) Delete G0 Z5.000 pen-up on plotter_pen -> must raise ValueError
    assert "G0 Z5.000" in gcode_orig
    p_nopenup = fab_out / "tamper_no_penup.gcode"
    p_nopenup.write_text(gcode_orig.replace("G0 Z5.000\n", "", 2), encoding="utf-8")
    with pytest.raises(ValueError):
        fab.verify_gcode_against_ir(p_nopenup, beh_ir, target_width_mm=80.0, machine_profile="plotter_pen")
    # 5) Delete M5 laser-off on laser_single_line -> must raise ValueError
    laser_orig = sda_laser_gcode_path.read_text(encoding="utf-8")
    assert "M5" in laser_orig
    p_nom5 = fab_out / "tamper_no_m5.gcode"
    p_nom5.write_text(laser_orig.replace("M5\n", "", 2), encoding="utf-8")
    with pytest.raises(ValueError):
        fab.verify_gcode_against_ir(p_nom5, sda_phys, target_width_mm=80.0, machine_profile="laser_single_line")


def test_v4_0_0_ductus_animation_svg_invariants(tmp_path: Path):
    """v4.0.0 (1.0.0) 零 SQLite 空白克隆门禁：逐笔书写动画 SVG 恒速弧长、零外链、智能徽章抽稀与参数护栏。"""
    import re as _re
    import xml.etree.ElementTree as ET
    from scripts.render_ductus_animation import render_ductus_animation_svg

    # 1) Small synthetic IR (3 strokes) -> all badges rendered, pathLength="100", @keyframes hermeticStrokeDraw
    small_ir = {
        "ir_version": "1.0",
        "tradition_id": "old_norse_runic",
        "entity_id": "test:synthetic_ductus:small",
        "order_mode": "physical_fabrication_order",
        "canvas": {"width": 400.0, "height": 200.0, "units": "px", "physical_width_mm": 80.0},
        "semantic_plan": {"intent_or_tokens": ["sigr"], "canonical_tables": ["old_norse_lexicon"], "foreign_keys": ["sigr"], "historical_notes": ["Synthetic ductus test"], "recitation_refs": ["Havamal 144"]},
        "phases": [{
            "phase_id": "p1",
            "phase_order": 1,
            "label": "Test Phase",
            "ductus_provenance": "attested_scribal_epigraphic",
            "recitation_refs": ["Havamal 144"],
            "units": [{
                "unit_id": "u1",
                "label": "Test Unit",
                "script": "runic",
                "writing_direction": "ltr",
                "unit_tangent_vec": [1.0, 0.0],
                "strokes": [
                    {"seq_id": 1, "d": "M 40.00 40.00 L 40.00 160.00", "start_pt": [40.0, 40.0], "end_pt": [40.0, 160.0], "stroke_role": "main_stave", "ductus_provenance": "attested_scribal_epigraphic", "note": "stave", "recitation_ref": ""},
                    {"seq_id": 2, "d": "M 40.00 70.00 L 110.00 40.00", "start_pt": [40.0, 70.0], "end_pt": [110.0, 40.0], "stroke_role": "twig", "ductus_provenance": "attested_scribal_epigraphic", "note": "twig1", "recitation_ref": ""},
                    {"seq_id": 3, "d": "M 140.00 40.00 Q 190.00 100.00 240.00 40.00", "start_pt": [140.0, 40.0], "end_pt": [240.0, 40.0], "stroke_role": "sigil_segment", "ductus_provenance": "attested_scribal_epigraphic", "note": "curve", "recitation_ref": ""},
                ],
            }],
        }],
    }
    out_small = tmp_path / "small.ductus.svg"
    svg_txt, audit = render_ductus_animation_svg(small_ir, out_path=out_small, theme="parchment")
    assert out_small.exists()
    root = ET.fromstring(svg_txt)
    assert root.tag.endswith("svg")
    assert "@keyframes hermeticStrokeDraw" in svg_txt
    assert 'pathLength="100"' in svg_txt
    assert 'data-stroke-seq="1"' in svg_txt and 'data-stroke-seq="3"' in svg_txt
    assert audit["stroke_count"] == 3
    assert audit["badge_count"] == 3
    assert audit["badges_auto_thinned"] is False
    assert audit["external_url_count"] == 0
    assert not _re.search(r"https?://(?!www\.w3\.org/2000/svg\b)", svg_txt)

    # 2) High-stroke synthetic IR (>120 strokes) -> automatic badge thinning
    many_strokes = [
        {
            "seq_id": i,
            "d": f"M {10 + (i % 20) * 15:.2f} {10 + (i // 20) * 15:.2f} L {20 + (i % 20) * 15:.2f} {20 + (i // 20) * 15:.2f}",
            "start_pt": [float(10 + (i % 20) * 15), float(10 + (i // 20) * 15)],
            "end_pt": [float(20 + (i % 20) * 15), float(20 + (i // 20) * 15)],
            "stroke_role": "geometry_stroke",
            "ductus_provenance": "traditional_algorithmic",
            "note": f"synthetic_stroke_{i}",
            "recitation_ref": "",
        }
        for i in range(1, 136)
    ]
    big_ir = dict(small_ir)
    big_ir["entity_id"] = "test:synthetic_ductus:big"
    big_ir["phases"] = [{
        "phase_id": "p1", "phase_order": 1, "label": "Many", "ductus_provenance": "traditional_algorithmic", "recitation_refs": [],
        "units": [{"unit_id": "u1", "label": "Many", "script": "geometry", "writing_direction": "clockwise", "unit_tangent_vec": [1.0, 0.0], "strokes": many_strokes}],
    }]
    _big_svg, big_audit = render_ductus_animation_svg(big_ir, theme="monochrome")
    assert big_audit["stroke_count"] == 135
    assert big_audit["badges_auto_thinned"] is True
    assert big_audit["badge_count"] < 135

    # 3) Parameter guards (bool / NaN / <=0 / invalid theme)
    for bad_kw in (
        {"speed_px_per_sec": True},
        {"speed_px_per_sec": float("nan")},
        {"speed_px_per_sec": 0.0},
        {"stroke_gap_sec": -0.1},
        {"theme": "neon_cyberpunk"},
    ):
        with pytest.raises(ValueError):
            render_ductus_animation_svg(small_ir, **bad_kw)


def test_v4_0_0_semantic_compiler_inspector_player_and_25_mcp_tools(tmp_path: Path, monkeypatch):
    """v4.0.0 (1.0.0) 全库闭环门禁：跨体系语义编译器、69 分片离线笔顺回放器与 25 MCP Tools。"""
    import hashlib as _hashlib
    import re as _re
    from mcp_server import server
    from mcp_server.semantic_compiler import compile_canonical_semantic_plan

    canon_db = ROOT / "dist" / "canon.sqlite"
    if not canon_db.exists():
        if os.getenv("REQUIRE_VERIFIED_CANON") == "1":
            pytest.fail(f"REQUIRE_VERIFIED_CANON=1 但未找到 {canon_db}")
        pytest.skip("工作区未构建 dist/canon.sqlite，跳过 Wave 4C 全库闭环验收")

    # 1) Semantic compiler: hard Picatrix veto + Agrippa intelligence/spirit separation + Old Norse Hávamál 4 stages only
    sem_marriage = compile_canonical_semantic_plan(
        canon_db,
        intent_keywords=["marriage", "love"],
        preferred_tradition="auto",
        entity_role_preference="intelligence",
    )
    pic = sem_marriage["tradition_plans"]["picatrix_latin_ms"]
    vetoed_ids = {m["mansion_index"] for m in pic["vetoed_mansions"]}
    assert 1 in vetoed_ids and 3 in vetoed_ids, f"Expected Mansions #1 & #3 vetoed for marriage, got {vetoed_ids}"
    agr = sem_marriage["tradition_plans"]["agrippa_1533"]
    assert agr["entity_role_preference"] == "intelligence"
    assert len(agr["intelligences"]) >= 1 and len(agr["spirits"]) >= 1
    assert all(n["role"] == "intelligence" for n in agr["recommended_entities"])
    norse = sem_marriage["tradition_plans"]["old_norse_runic"]
    norse_txt = json.dumps(norse, ensure_ascii=False).lower()
    assert "blóta" not in norse_txt and "sóa" not in norse_txt
    assert len(sem_marriage["recommended_stroke_ir_calls"]) >= 1

    # 2) Inspector 69 shards + manifest_sha256.json + dual-protocol zero-CDN player
    inspector_html = ROOT / "dist" / "inspector" / "index.html"
    strokes_dir = ROOT / "dist" / "inspector" / "strokes"
    manifest_p = strokes_dir / "manifest_sha256.json"
    assert inspector_html.exists() and manifest_p.exists()
    stroke_files = sorted(f.name for f in strokes_dir.iterdir() if f.is_file())
    assert len(stroke_files) == 139, f"Expected 139 files in dist/inspector/strokes, got {len(stroke_files)}"
    manifest = json.loads(manifest_p.read_text(encoding="utf-8"))
    assert manifest["entity_count"] == 69 and manifest["shard_file_count"] == 138
    for fname, expected_sha in manifest["files"].items():
        fpath = strokes_dir / fname
        assert fpath.exists()
        actual_sha = _hashlib.sha256(fpath.read_bytes()).hexdigest()
        assert actual_sha == expected_sha, f"Shard hash mismatch: {fname}"
    html_txt = inspector_html.read_text(encoding="utf-8")
    assert "window.__HERMETIC_STROKE_CALLBACK__" in html_txt
    assert "Ritual Ductus Player" in html_txt
    assert not _re.search(r"https?://(?!www\.w3\.org/2000/svg\b)", html_txt)

    # 3) MCP Server 25 Tools: plan_ritual_from_intent upgrade + Tool #24 + Tool #25
    monkeypatch.setattr(server, "CANON_DB_PATH", canon_db)
    monkeypatch.setattr(server, "OUTPUT_SVG_DIR", tmp_path)
    assert len(server.ALL_TOOLS) == 25

    plan = server.plan_ritual_from_intent(["wealth", "prosperity"], entity_role_preference="intelligence")
    assert "semantic_compiler_audit" in plan
    assert "candidates_by_tradition" in plan

    c_sol = server.compile_ritual_stroke_program(entity_id="solomon:saturn:01")
    assert c_sol["resolved_mode"] == "solomon" and c_sol["total_strokes"] > 0
    assert Path(c_sol["stroke_ir_path"]).exists()

    r_sda = server.render_ritual_ductus_svg(
        entity_id="enochian:sigillum_dei_aemeth",
        order_mode="manuscript_dictation_order",
        theme="parchment",
    )
    assert r_sda["resolved_mode"] == "sigillum_dei"
    assert r_sda["order_mode"] == "manuscript_dictation_order"
    assert Path(r_sda["svg_path"]).exists()
    assert r_sda["zero_external_urls_verified"] is True

    r_runic = server.render_ritual_ductus_svg(verified_lemmas=["sigr", "friðr"], theme="monochrome")
    assert r_runic["resolved_mode"] == "old_norse_runic"
    assert Path(r_runic["svg_path"]).exists()

    # Cross-tradition combo guard in Tool #24
    with pytest.raises(ValueError):
        server.compile_ritual_stroke_program(entity_id="solomon:saturn:01", verified_lemmas=["sigr"])


def test_v4_0_1_p1_cross_module_contracts(tmp_path: Path, monkeypatch):
    """v4.0.1 (1.0.1) 4 项 P1 跨模块联调反回归门禁：语义编译器→Tool #24/#25、古诺尔斯 render_mode、export_gcode 与图鉴标准 IR CLI 闭环。"""
    from mcp_server import server
    from mcp_server.semantic_compiler import compile_canonical_semantic_plan
    from scripts.ritual_stroke_ir import validate_stroke_program

    canon_db = ROOT / "dist" / "canon.sqlite"
    if not canon_db.exists():
        if os.getenv("REQUIRE_VERIFIED_CANON") == "1":
            pytest.fail(f"REQUIRE_VERIFIED_CANON=1 但未找到 {canon_db}")
        pytest.skip("工作区未构建 dist/canon.sqlite，跳过 v4.0.1 P1 跨模块联调验收")

    monkeypatch.setattr(server, "CANON_DB_PATH", canon_db)
    monkeypatch.setattr(server, "OUTPUT_SVG_DIR", tmp_path)
    assert len(server.ALL_TOOLS) == 25
    # Anti-regression: zero loose bool/int/float annotations across all 25 MCP tools
    import ast as _ast, re as _re
    _srv_tree = _ast.parse((ROOT / "mcp_server" / "server.py").read_text(encoding="utf-8"))
    _tool_names = {fn.__name__ for fn in server.ALL_TOOLS}
    for _n in _srv_tree.body:
        if isinstance(_n, _ast.FunctionDef) and _n.name in _tool_names:
            for _a in _n.args.args + _n.args.kwonlyargs:
                if _a.annotation:
                    _ann = _ast.unparse(_a.annotation)
                    assert not _re.search(r"\b(bool|int|float)\b", _ann), f"Loose annotation {_n.name}.{_a.arg}: {_ann}"
    # Anti-regression: OUTPUT_SVG_DIR never defaults inside site-packages
    assert "site-packages" not in str(server.OUTPUT_SVG_DIR)

    # P1-1: semantic_compiler recommended_stroke_ir_calls -> Tool #24 100% zero-breakage execution
    plan = compile_canonical_semantic_plan(canon_db, ["wisdom", "protection"])
    assert plan["compiler_version"] == "v4.0.3"
    rec_calls = plan["recommended_stroke_ir_calls"]
    assert len(rec_calls) >= 5
    for call in rec_calls:
        res = server.compile_ritual_stroke_program(**call["arguments"])
        ir_path = Path(res["stroke_ir_path"])
        assert ir_path.is_file() and ir_path.name.endswith(".strokes.json")
        validate_stroke_program(json.loads(ir_path.read_text(encoding="utf-8")))

    # Conflicting tradition vs tradition_mode must raise ValueError
    with pytest.raises(ValueError):
        server.compile_ritual_stroke_program(
            tradition="solomon_clavicula_1889",
            tradition_mode="agrippa_kamea",
            entity_id="solomon:mars:01",
        )

    # P1-2: Old Norse render_mode enum parity across all 3 modes
    runic_paths = set()
    for rm in ("inscription", "historical_ligature", "coaxial_stave"):
        r_out = server.compile_ritual_stroke_program(
            tradition="old_norse_runic",
            verified_lemmas=["sigr", "friðr"],
            render_mode=rm,
        )
        p_ir = Path(r_out["stroke_ir_path"])
        assert p_ir.is_file() and p_ir.name.endswith(".strokes.json")
        validate_stroke_program(json.loads(p_ir.read_text(encoding="utf-8")))
        runic_paths.add(str(p_ir))
    assert len(runic_paths) == 3, f"Expected 3 distinct IR paths for 3 render_modes, got {runic_paths}"

    # P1-3: Tool #25 render_ritual_ductus_svg with export_gcode=True + bool guard on target_width_mm
    taph_res = server.render_ritual_ductus_svg(
        tradition="agrippa_1533",
        planet="mercury",
        canonical_name_or_hebrew="Taphthartharath",
        animated=True,
        export_gcode=True,
        machine_profile="plotter_pen",
    )
    assert Path(taph_res["svg_path"]).is_file()
    fab = taph_res["fabrication"]
    assert Path(fab["dxf_path"]).is_file()
    assert Path(fab["gcode_path"]).is_file()
    assert Path(fab["hpgl_path"]).is_file()
    assert Path(fab["audit_path"]).is_file()
    assert fab["audit"]["gcode"]["verification"]["verified"] is True

    with pytest.raises(ValueError):
        server.render_ritual_ductus_svg(
            tradition="agrippa_1533",
            planet="mercury",
            canonical_name_or_hebrew="Taphthartharath",
            export_gcode=True,
            target_width_mm=True,  # type: ignore[arg-type]
        )

    # P1-4: Inspector shards are standard Ritual Stroke Program IR & directly consumable by animation + fabrication CLIs
    strokes_dir = ROOT / "dist" / "inspector" / "strokes"
    for sample_name in (
        "solomon_mars_06.strokes.json",
        "enochian_sigillum_dei_aemeth.strokes.json",
        "picatrix_behenian_01.strokes.json",
        "enochian_heptarchia_pele_ring.strokes.json",
    ):
        sp = strokes_dir / sample_name
        assert sp.is_file(), f"Missing inspector shard: {sp}"
        obj = json.loads(sp.read_text(encoding="utf-8"))
        assert obj["ir_version"] == "1.0"
        validate_stroke_program(obj)

    mars6_shard = strokes_dir / "solomon_mars_06.strokes.json"
    cli_svg = tmp_path / "cli_mars6_ductus.svg"
    r_anim = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "render_ductus_animation.py"), "--strokes-json", str(mars6_shard), "--out-svg", str(cli_svg)],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert r_anim.returncode == 0, r_anim.stderr
    assert cli_svg.is_file()

    cli_fab1 = tmp_path / "cli_fab_from_shard"
    r_fab1 = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "export_fabrication.py"), "--fabrication-mode", "single_stroke_ritual", "--strokes-json", str(mars6_shard), "--machine-profile", "plotter_pen", "--out-dir", str(cli_fab1)],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert r_fab1.returncode == 0, r_fab1.stderr

    cli_fab2 = tmp_path / "cli_fab_from_eid"
    r_fab2 = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "export_fabrication.py"), "--fabrication-mode", "single_stroke_ritual", "--entity-id", "solomon:mars:06", "--machine-profile", "plotter_pen", "--out-dir", str(cli_fab2)],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert r_fab2.returncode == 0, r_fab2.stderr


def test_v4_0_2_inspector_ghost_nib_and_release_workflow_audit():
    """v4.0.2 (1.0.2) 最终收口门禁：release/pages 工作流审计 + 真神之印 Ghost 裁剪/笔尖指示器 + 69/69 标准 IR 全量核验。"""
    import re as _re
    from scripts.ritual_stroke_ir import validate_stroke_program

    from mcp_server.server import compile_ritual_stroke_program

    solomon = dict(tradition="solomon_clavicula_1889", entity_id="solomon:mars:06")
    for invalid in (
        dict(**solomon, verified_lemmas=["sigr"]),
        dict(tradition="auto", entity_id="solomon:mars:06", planet="mars"),
        dict(tradition="auto", entity_id="solomon:mars:06", verified_lemmas=[]),
        dict(tradition="auto", planet="mars"),
        dict(tradition="agrippa_1533", planet="mars", canonical_name_or_hebrew="Graphiel", verified_lemmas=["sigr"]),
        dict(tradition="old_norse_runic", verified_lemmas=["sigr"], entity_id="solomon:mars:06"),
        dict(**solomon, include_full_program="yes"),
        dict(**solomon, write_ir_json=1),
        dict(tradition_mode="solomon", entity_id="solomon:mars:06", verified_lemmas=[]),
    ):
        with pytest.raises(ValueError):
            compile_ritual_stroke_program(**invalid)
    for filename in ("README.md", "README_zh.md"):
        page = (ROOT / filename).read_text(encoding="utf-8")
        assert "MCP-25%20tools" in page and "MCP-23%20tools" not in page

    # 1) Static GitHub workflow audit (runs in both blank-clone and full workspace)
    release_yml = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    pages_yml = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert "${prefix}-inspector.zip" in release_yml
    assert "${prefix}-inspector.html" not in release_yml, "release.yml must not copy standalone index.html without strokes/ shards"
    assert "assert len(names) == 140" in release_yml
    assert "render_ductus_animation.py --self-test" in release_yml
    assert "semantic_compiler.py --self-test" in release_yml
    assert "build_static_inspector.py --out-html _site/index.html" in pages_yml

    # 2) Inspector HTML Ghost crop + nib dot/arrow + 69/69 standard IR validation
    inspector_html = ROOT / "dist" / "inspector" / "index.html"
    strokes_dir = ROOT / "dist" / "inspector" / "strokes"
    if not inspector_html.exists():
        if os.getenv("REQUIRE_VERIFIED_CANON") == "1":
            pytest.fail(f"REQUIRE_VERIFIED_CANON=1 但未找到 {inspector_html}")
        return

    html_txt = inspector_html.read_text(encoding="utf-8")
    assert "vw > cw" in html_txt and "Math.abs(vh - ch) < 1e-3" in html_txt
    assert "__dp_nib_dot__" in html_txt and "__dp_nib_arrow__" in html_txt
    assert not _re.search(r"https?://(?!www\.w3\.org/2000/svg\b)", html_txt)

    json_shards = sorted(strokes_dir.glob("*.strokes.json"))
    assert len(json_shards) == 69, f"Expected 69 standard IR shards, got {len(json_shards)}"
    for sp in json_shards:
        prog = json.loads(sp.read_text(encoding="utf-8"))
        assert prog["ir_version"] == "1.0"
        validate_stroke_program(prog)

    sda_ir = json.loads((strokes_dir / "enochian_sigillum_dei_aemeth.strokes.json").read_text(encoding="utf-8"))
    assert float(sda_ir["canvas"]["width"]) == 1160.0 and float(sda_ir["canvas"]["height"]) == 1160.0

def test_v4_0_3_honesty_mcp_stdio_wheel_and_hardening(tmp_path: Path):
    """v4.0.3 (1.0.3) 全面质量加固反回归：P0-1 诚实度门禁、卢恩重构、25 工具 StrictBool/StrictInt/Docstring、单包 Wheel 与制造路径守卫。"""
    import inspect
    import logging
    import subprocess

    from mcp_server.engines import export_fabrication, ritual_stroke_ir
    from mcp_server.old_norse_runic_renderer import compile_runic_stroke_program, render_coaxial_bindrune
    from mcp_server import server

    # --- A. Always-on structural & hygiene checks (clean-clone safe) ---
    repo_schema = (ROOT / "schema" / "ritual_stroke_program.schema.json").read_bytes()
    pkg_schema = (ROOT / "mcp_server" / "schemas" / "ritual_stroke_program.schema.json").read_bytes()
    assert repo_schema == pkg_schema, "Packaged schema drifted from schema/ritual_stroke_program.schema.json"

    pyp_txt = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "error::DeprecationWarning:mcp_server.*" in pyp_txt
    assert 'mcp_server = ["schemas/*.json"]' in pyp_txt
    rel_yml = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "workflow_dispatch" not in rel_yml

    assert logging.getLogger("ezdxf").level == logging.ERROR

    assert inspect.signature(server.render_bindrune_svg).parameters["ligature_mode"].default == "historical_ligature"
    assert inspect.signature(render_coaxial_bindrune).parameters["ligature_mode"].default == "historical_ligature"

    sample_ir = {
        "ir_version": "1.0",
        "tradition_id": "old_norse_runic",
        "entity_id": "runic:test",
        "order_mode": "physical_fabrication_order",
        "canvas": {"width": 200.0, "height": 200.0, "units": "px", "physical_width_mm": 80.0},
        "phases": [
            {
                "phase_id": "1_carve",
                "phase_order": 1,
                "label": "Test Carve",
                "ductus_provenance": "traditional_algorithmic",
                "units": [
                    {
                        "unit_id": "u1",
                        "label": "Line",
                        "script": "runic",
                        "writing_direction": "top_to_bottom",
                        "strokes": [
                            {
                                "seq_id": 1,
                                "d": "M 100.0 20.0 L 100.0 180.0",
                                "start_pt": [100.0, 20.0],
                                "end_pt": [100.0, 180.0],
                                "stroke_role": "main_stave",
                                "ductus_provenance": "traditional_algorithmic",
                                "note": "test stroke",
                            }
                        ],
                    }
                ],
            }
        ],
    }
    with pytest.raises(ValueError):
        export_fabrication.export_single_stroke_fabrication(
            stroke_program=sample_ir,
            out_dir=tmp_path / "fab_evil",
            slug="../../evil",
        )

    # --- B. Verified-canon DB + real MCP stdio checks ---
    ws_db = ROOT / "dist" / "canon.sqlite"
    if not ws_db.exists():
        if os.getenv("REQUIRE_VERIFIED_CANON") == "1":
            pytest.fail(f"REQUIRE_VERIFIED_CANON=1 但未找到 {ws_db}")
        return

    lemmas_4 = ["sigr", "friðr", "heill", "styrkr"]
    prog_coax = compile_runic_stroke_program(ws_db, lemmas_4, render_mode="coaxial_stave")
    for ph in prog_coax["phases"]:
        assert ph["ductus_provenance"] == "traditional_algorithmic"
        for u in ph["units"]:
            for st in u["strokes"]:
                assert st["ductus_provenance"] == "traditional_algorithmic"
    for ep in prog_coax["semantic_plan"]["epigraphic_parallels"]:
        assert ep.get("match_reason") != "historical_bindrune_ligature_attested"
    assert "epigraphic_scope_note" in prog_coax["semantic_plan"]

    bad_coax = json.loads(json.dumps(prog_coax))
    bad_coax["phases"][1]["ductus_provenance"] = "attested_scribal_epigraphic"
    with pytest.raises(ValueError):
        ritual_stroke_ir.validate_stroke_program(bad_coax)

    res_11 = render_coaxial_bindrune(ws_db, lemmas_4, tmp_path / "runes", ligature_mode="coaxial_stave", emit_stroke_ir=True)
    assert max(s["aspect_w_over_h"] for s in res_11["audit"]["coaxial_slots"]) <= 1.3
    svg_11 = Path(res_11["svg_path"]).read_text(encoding="utf-8")
    assert 'data-role="coaxial_bindrune_geometry"' in svg_11
    assert 'data-role="master_stave"' in svg_11
    import re as _re_t31
    for line in svg_11.splitlines():
        if "[zoega_1910_old_icelandic]" in line:
            plain = _re_t31.sub(r"<[^>]+>", "", line).strip()
            assert len(plain) <= 108, f"Footer line too wide for 800px canvas ({len(plain)} chars): {plain}"

    prog_hist = compile_runic_stroke_program(ws_db, ["sigr", "friðr"], render_mode="historical_ligature", writing_direction="ltr")
    r_twigs = [
        st for ph in prog_hist["phases"] for u in ph["units"] for st in u["strokes"]
        if "ᚱ" in st["note"] and st["stroke_role"] == "twig"
    ]
    r_staves = [
        st for ph in prog_hist["phases"] for u in ph["units"] for st in u["strokes"]
        if st["stroke_role"] == "main_stave" and ("ᚱ" in st["note"] or "Standalone rune ᚱ" in st["note"])
    ]
    assert len(r_twigs) > 0 and len(r_staves) > 0
    for st in r_twigs:
        nearest_sx = min((ms["start_pt"][0] for ms in r_staves), key=lambda sx: abs(sx - st["start_pt"][0]))
        assert max(st["start_pt"][0], st["end_pt"][0]) >= nearest_sx - 1e-3, f"Asymmetric ᚱ appears mirrored left: {st}"

    # Real MCP stdio JSON-RPC adversarial probes (P1-1..P1-4 + NEW-2)
    env = dict(os.environ)
    env["HERMETIC_CANON_DB"] = str(ws_db)
    stdio_out = tmp_path / "mcp_stdio_out"
    env["HERMETIC_SVG_OUT"] = str(stdio_out)
    proc = subprocess.Popen(
        [sys.executable, "-m", "mcp_server.server"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        cwd=str(ROOT),
    )
    assert proc.stdin and proc.stdout
    req_id = 0

    def _rpc(method: str, params: dict | None = None) -> dict:
        nonlocal req_id
        req_id += 1
        msg: dict = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            msg["params"] = params
        proc.stdin.write(json.dumps(msg) + "\n")
        proc.stdin.flush()
        while True:
            line = proc.stdout.readline()
            if not line:
                raise RuntimeError("MCP server EOF")
            resp = json.loads(line)
            if resp.get("id") == req_id:
                return resp

    def _call_tool(name: str, arguments: dict) -> dict:
        resp = _rpc("tools/call", {"name": name, "arguments": arguments})
        return resp.get("result", resp)

    try:
        init_r = _rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "pytest-v403", "version": "1.0.3"}})
        assert "result" in init_r
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        proc.stdin.flush()

        tl = _rpc("tools/list")["result"]["tools"]
        assert len(tl) == 25
        for t in tl:
            assert isinstance(t.get("description"), str) and len(t["description"].strip()) >= 10, f"Empty/short doc on {t['name']}"

        for bad_q in ("a-b", "first-born", "OR", "NOT", "foo)bar", '"""'):
            r = _call_tool("query_enochian_keys_and_lexicon", {"word_query": bad_q})
            assert not r.get("isError"), f"Unexpected error for word_query={bad_q!r}: {r}"

        for bad_lim in (-5, True):
            r = _call_tool("query_enochian_keys_and_lexicon", {"word_query": "reign", "limit": bad_lim})
            assert r.get("isError") is True, f"Expected isError for limit={bad_lim!r}: {r}"

        for bad_f in (float("nan"), float("inf"), float("-inf")):
            with pytest.raises(ValueError):
                server.search_picatrix_decans_and_stars(mode="decan", longitude_deg=bad_f)

        r_gc = _call_tool(
            "render_ritual_ductus_svg",
            {"tradition": "solomon_clavicula_1889", "entity_id": "solomon:sun:01", "export_gcode": "true"},
        )
        assert r_gc.get("isError") is True, f"export_gcode='true' was not rejected: {r_gc}"
        assert not (stdio_out / "fabrication").exists(), "Rejected export_gcode='true' wrote fabrication files!"

        for tool_name, args in [
            ("compile_ritual_stroke_program", {"tradition": "agrippa_1533", "planet": "mars", "canonical_name_or_hebrew": "מאדים", "allow_custom_hebrew": "yes"}),
            ("render_ritual_ductus_svg", {"tradition": "solomon_clavicula_1889", "entity_id": "solomon:sun:01", "animated": "false"}),
            ("export_fabrication_bundle", {"entity_id": "solomon:sun:01", "mirror_back": "true"}),
            ("search_lunar_mansions", {"mansion_index": True}),
            ("verify_old_norse_lexicon", {"query": "victory", "limit": True}),
            ("find_next_electional_windows", {"target_planet": "sun", "latitude": 35.68, "longitude": 139.76, "horizon_days": True}),
        ]:
            r_bad = _call_tool(tool_name, args)
            assert r_bad.get("isError") is True, f"Expected isError for {tool_name}({args}): {r_bad}"
    finally:
        proc.stdin.close()
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

def test_v403_20round_regression_guards():
    """反回归测试：覆盖 20 轮实机深度测试捕获的 _parse_utc 空字符串与以诺 recension/mode/tower 校验缺陷。"""
    import pytest
    from mcp_server import server

    for bad_iso in ["", "   ", "\t\n"]:
        with pytest.raises(ValueError, match="utc_iso 不能为空字符串"):
            server._parse_utc(bad_iso)
        with pytest.raises(ValueError, match="utc_iso 不能为空字符串"):
            server.evaluate_classical_election("sun", 51.5, 0.0, utc_iso=bad_iso)

    assert server._parse_utc(None).tzinfo is not None

    with pytest.raises(ValueError, match="非法 recension"):
        server.query_and_render_enochian(mode="great_table_governors", recension="bad_recension", aethyr="LIL")
    with pytest.raises(ValueError, match="非法 mode"):
        server.query_and_render_enochian(mode="bad_mode")
    with pytest.raises(ValueError, match="非法 tower"):
        server.query_and_render_enochian(mode="watchtower", tower="aether")

