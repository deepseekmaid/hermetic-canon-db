"""Wave 6C (v5.3.0 / 2.3.0) Comprehensive End-to-End & Anti-Regression Test Suite (4 tests -> 60 total)."""
from __future__ import annotations

import ast
import asyncio
import hashlib
import inspect
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import pytest

from mcp_server import server as srv
from mcp_server.engines import extract_watchtower_hierarchy as ewh_mod
from mcp_server.engines.build_hebrew_gematria import (
    compute_advanced_hebrew_gematria,
    compute_hebrew_gematria,
    derive_ana_bekoach_42_name,
)
from mcp_server.engines.export_stl_3d import verify_watertight_2manifold_stl

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "dist" / "canon.sqlite"

HISTORICAL_32_SY_IDS = {
    "SY.1.1", "SY.1.2", "SY.1.3", "SY.1.4", "SY.1.5", "SY.1.6", "SY.1.7", "SY.1.8",
    "SY.1.9", "SY.1.10", "SY.1.11", "SY.1.12", "SY.1.13", "SY.1.14",
    "SY.2.1", "SY.2.2", "SY.2.3", "SY.2.4", "SY.2.5", "SY.2.6",
    "SY.3.1", "SY.3.2", "SY.3.3",
    "SY.4.1", "SY.4.2", "SY.4.3", "SY.4.4",
    "SY.5.1", "SY.5.2", "SY.5.3",
    "SY.6.1", "SY.6.2",
}

HISTORICAL_14_BOOK2_IDS = {
    "solomon:book2:planetary_hours_perfection",
    "solomon:book2:fasting_and_abstinence",
    "solomon:book2:ritual_bath_exorcism",
    "solomon:book2:garments_shoes_and_crown",
    "solomon:book2:knives_sword_sickle_wand",
    "solomon:book2:formation_of_the_circle",
    "solomon:book2:incense_and_suffumigations",
    "solomon:book2:water_salt_and_hyssop",
    "solomon:book2:light_candles_and_fire",
    "solomon:book2:pen_ink_and_colours",
    "solomon:book2:virgin_parchment_preparation",
    "solomon:book2:virgin_wax_and_earth",
    "solomon:book2:needle_and_burin_consecration",
    "solomon:book2:silken_wrapping_cloth",
}

KALISCH_SENTINEL = "[Not present in Kalisch 1877 Short Recension base text; attested in Gra/Long recension]"
AUTHENTIC_42_LETTER_NAME = "אבגיתץקרעשטןנגדיכשבטרצתגחקבטנעיגלפזקשקוצית"


def _require_verified_canon_or_skip() -> None:
    if not DB_PATH.is_file():
        if os.environ.get("REQUIRE_VERIFIED_CANON") == "1":
            pytest.fail("REQUIRE_VERIFIED_CANON=1 set but dist/canon.sqlite missing")
        pytest.skip("dist/canon.sqlite absent on bare clone")


def test_v5_3_wave6c_kabbalah_64_verses_3_topologies_and_fabrication(monkeypatch) -> None:
    """Verify 64 Sefer Yetzirah Mishnayot (Kalisch 1877 + Westcott 1887), 3-Topology Tree of Life SVG/IR/2D/PCB/3D STL, Milui 72/63/45/52, and Ana BeKoach 42-Letter Name."""
    base_yhvh = compute_hebrew_gematria("יהוה")
    adv_yhvh = compute_advanced_hebrew_gematria("יהוה")
    assert base_yhvh["standard"] == 26
    assert adv_yhvh["siduri"] == 26
    assert adv_yhvh["kidmi"] == 106
    assert adv_yhvh["perati"] == 186
    assert (
        adv_yhvh["milui_four_worlds"]["av_72"]["value"],
        adv_yhvh["milui_four_worlds"]["sag_63"]["value"],
        adv_yhvh["milui_four_worlds"]["mah_45"]["value"],
        adv_yhvh["milui_four_worlds"]["ban_52"]["value"],
    ) == (72, 63, 45, 52)
    assert adv_yhvh["aiq_beker"]["reduced_total"] == 17
    assert len(adv_yhvh["aiq_beker"]["letter_chambers"]) == 4

    ana42 = derive_ana_bekoach_42_name()
    assert ana42["total_words"] == 42 and ana42["total_letters"] == 42
    assert ana42["gematria_standard_total"] == 3701
    assert len(ana42["lines"]) == 7
    assert all(len(ln["six_letter_notarikon"]) == 6 for ln in ana42["lines"])
    assert ana42["full_42_letter_name"] == AUTHENTIC_42_LETTER_NAME

    _require_verified_canon_or_skip()
    monkeypatch.setattr(srv, "CANON_DB_PATH", DB_PATH)

    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        sy_rows = [dict(r) for r in conn.execute("SELECT * FROM kabbalah_sefer_yetzirah_verses ORDER BY chapter, mishnah").fetchall()]
        sy_fts_cnt = conn.execute("SELECT COUNT(*) FROM kabbalah_sy_fts").fetchone()[0]
        sephiroth = [dict(r) for r in conn.execute("SELECT * FROM kabbalah_sephiroth_10 ORDER BY sephirah_number").fetchall()]
        paths = [dict(r) for r in conn.execute("SELECT * FROM kabbalah_tree_paths_22 ORDER BY path_number_32").fetchall()]
    finally:
        conn.close()

    assert len(sy_rows) == 64 and sy_fts_cnt == 64
    assert HISTORICAL_32_SY_IDS.issubset({r["verse_id"] for r in sy_rows})
    assert {r["chapter"] for r in sy_rows} == {1, 2, 3, 4, 5, 6}
    kalisch_attested = [r for r in sy_rows if r["english_kalisch_1877"] != KALISCH_SENTINEL]
    kalisch_lacunae = [r for r in sy_rows if r["english_kalisch_1877"] == KALISCH_SENTINEL]
    assert len(kalisch_attested) == 62 and len(kalisch_lacunae) == 2
    assert {r["verse_id"] for r in kalisch_lacunae} == {"SY.4.16", "SY.5.11"}
    assert all(r["kalisch_witness_id"] == "kalisch_1877_sepher_yezirah" and r["kalisch_locator"] for r in sy_rows)

    kab_blob = json.dumps({"sy": sy_rows, "seph": sephiroth, "paths": paths}, ensure_ascii=False).lower()
    for banned in ("aryeh kaplan", "artscroll", "koren", "pritzker", "regardie", "dion fortune", "tarot", "major arcana"):
        assert banned not in kab_blob

    assert len(sephiroth) == 10 and len(paths) == 22
    assert all(p["kircher_witness_id"] == "kircher_1652_oedipus_aegyptiacus" for p in paths)
    gra_edges = [(p["gra_from_sephirah"], p["gra_to_sephirah"]) for p in paths]
    ari_edges = [(p["ari_from_sephirah"], p["ari_to_sephirah"]) for p in paths]
    kir_edges = [(p["kircher_from_sephirah"], p["kircher_to_sephirah"]) for p in paths]
    assert gra_edges != ari_edges and gra_edges != kir_edges and ari_edges != kir_edges

    frozen_kab_dir = ROOT / "dist" / "svg_kabbalah"
    before_kab_files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(frozen_kab_dir.glob("*"))}

    with tempfile.TemporaryDirectory() as td:
        monkeypatch.setattr(srv, "OUTPUT_SVG_DIR", Path(td))

        g14 = srv.compute_and_search_gematria(hebrew_text="יהוה", mode="milui_av_72", limit=5)
        assert g14["target_value"] == 72 and g14["advanced_gematria"]["milui_four_worlds"]["sag_63"]["value"] == 63

        q26 = srv.query_kabbalah_sefer_yetzirah(search_query="thirty-two", limit=10)
        assert q26["verses_count"] >= 1 and "kalisch_1877_sepher_yezirah" in q26["witnesses"]

        q39_kir = srv.query_kabbalah_tree_and_advanced_gematria(
            topology="kircher_1652",
            hebrew_text_for_gematria="יהוה",
            include_ana_bekoach_42=True,
        )
        assert q39_kir["sephiroth_count"] == 10 and q39_kir["paths_count"] == 22
        assert q39_kir["advanced_gematria"]["milui_four_worlds"]["mah_45"]["value"] == 45
        assert q39_kir["ana_bekoach_42"]["total_words"] == 42

        svg_digests = set()
        for topo_diag in ("tree_of_life_gra", "tree_of_life_ari", "tree_of_life_kircher_1652"):
            r27 = srv.derive_kabbalah_shem_72_and_temurah(render_diagram=topo_diag, outline_text=True)
            diag_info = r27["rendered_diagram"]
            svg_txt = Path(diag_info["svg_path"]).read_text(encoding="utf-8")
            ET.fromstring(svg_txt)
            assert "<text" not in svg_txt
            svg_digests.add(hashlib.sha256(svg_txt.encode("utf-8")).hexdigest())
        assert len(svg_digests) == 3

        ir24 = srv.compile_ritual_stroke_program(entity_id="kabbalah:tree_of_life_kircher_1652", include_full_program=True)
        ir_roles = {st["stroke_role"] for ph in ir24["program"]["phases"] for un in ph["units"] for st in un["strokes"]}
        assert {"sephirah_circle", "tree_path_channel", "hebrew_vertical"}.issubset(ir_roles)

        duc25 = srv.render_ritual_ductus_svg(entity_id="kabbalah:tree_of_life_gra", export_gcode=True)
        assert Path(duc25["svg_path"]).is_file() and Path(duc25["fabrication"]["gcode_path"]).is_file()

        fab2d = srv.export_fabrication_bundle(entity_id="kabbalah:tree_of_life_gra", diameter_mm=88.0, bail_hole_mm=3.2)
        assert Path(fab2d["dxf_path"]).is_file() and Path(fab2d["pdf_path"]).is_file()

        pcb = srv.export_kicad_pcb_talisman(entity_id="kabbalah:tree_of_life_ari", diameter_mm=88.0, bail_hole_mm=3.2)
        assert Path(pcb["kicad_pcb_path"]).is_file() and Path(pcb["gerber_zip_path"]).is_file()

        stl = srv.export_3d_talisman_stl(
            entity_id="kabbalah:tree_of_life_kircher_1652",
            diameter_mm=76.0,
            bail_hole_mm=0.0,
            artifact_mode="relief_talisman",
        )
        mesh_chk = verify_watertight_2manifold_stl(Path(stl["stl_path"]).read_bytes())
        assert mesh_chk["watertight_2manifold_verified"] is True and mesh_chk["open_boundary_edges"] == 0

    after_kab_files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(frozen_kab_dir.glob("*"))}
    assert before_kab_files == after_kab_files


def test_v5_3_wave6c_solomon_dual_book_closure_and_gollancz_variants(monkeypatch) -> None:
    """Verify 18-chapter Book I + 23-chapter Book II complete closure, 60 multi-MS & Gollancz 1914 pentacle variants covering 44/44 pentacles, and Tools #15/#40."""
    _require_verified_canon_or_skip()
    monkeypatch.setattr(srv, "CANON_DB_PATH", DB_PATH)

    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        b1_rows = [dict(r) for r in conn.execute("SELECT * FROM solomon_book1_chapters ORDER BY chapter_number").fetchall()]
        b1_v_cnt = conn.execute("SELECT COUNT(*) FROM solomon_book1_chapter_verses").fetchone()[0]
        b2_rows = [dict(r) for r in conn.execute("SELECT * FROM solomon_book2_rituals ORDER BY rowid").fetchall()]
        b2_v_cnt = conn.execute("SELECT COUNT(*) FROM solomon_book2_ritual_verses").fetchone()[0]
        mv_rows = [dict(r) for r in conn.execute("SELECT * FROM solomon_manuscript_variants ORDER BY variant_id").fetchall()]
        fk_bad = conn.execute("PRAGMA foreign_key_check;").fetchall()
    finally:
        conn.close()

    assert fk_bad == []
    assert len(b1_rows) == 18 and b1_v_cnt >= 50
    assert [r["entity_id"] for r in b1_rows] == [f"solomon:book1:ch{i:02d}" for i in range(1, 19)]

    assert len(b2_rows) == 23 and b2_v_cnt >= 25
    assert HISTORICAL_14_BOOK2_IDS.issubset({r["entity_id"] for r in b2_rows})
    added_romans = {"II", "III", "VII", "XIII", "XV", "XVI", "XXI", "XXII", "XXIII"}
    assert added_romans.issubset({r["chapter_roman"] for r in b2_rows})

    assert len(mv_rows) >= 55
    assert len({r["pentacle_id"] for r in mv_rows}) == 44
    gol_rows = [r for r in mv_rows if r["witness_id"] == "gollancz_1914_maphteah_shelomo"]
    assert len(gol_rows) >= 10

    sol_blob = json.dumps({"b1": b1_rows, "b2": b2_rows, "mv": mv_rows}, ensure_ascii=False).lower()
    for banned in ("joseph h. peterson", "esotericarchives", "-jhp", "[jhp"):
        assert banned not in sol_blob

    r15_all = srv.lookup_solomon_book2_rituals()
    assert r15_all["count"] == 23
    r15_xv = srv.lookup_solomon_book2_rituals(chapter_roman="XV")
    assert r15_xv["count"] == 1 and r15_xv["rituals"][0]["chapter_roman"] == "XV"
    r15_xxiii = srv.lookup_solomon_book2_rituals(chapter_roman="XXIII")
    assert r15_xxiii["count"] == 1 and len(r15_xxiii["rituals"][0]["consecration_verses"]) >= 1

    r40_both = srv.query_solomon_codices_and_book1(section="both", limit=100)
    assert r40_both["book1_chapters_count"] == 18 and r40_both["manuscript_variants_count"] >= 55
    assert any(len(ch["biblical_verses"]) >= 1 for ch in r40_both["book1_chapters"])

    r40_gol = srv.query_solomon_codices_and_book1(
        section="variants",
        witness_filter="gollancz_1914_maphteah_shelomo",
        limit=50,
    )
    assert r40_gol["manuscript_variants_count"] >= 10
    assert all(v["witness_id"] == "gollancz_1914_maphteah_shelomo" for v in r40_gol["manuscript_variants"])

    r40_pct = srv.query_solomon_codices_and_book1(section="variants", keyword="%", limit=20)
    assert r40_pct["manuscript_variants_count"] == 0


def test_v5_3_wave6c_enochian_400_dual_lineage_loagaeth_and_ptolemy_91(monkeypatch) -> None:
    """Verify Watchtower 4-tier DB path & offline self-test, 400-entity dual-lineage isolation, 49 Loagaeth leaves, and 91 Governor Ptolemaic geography."""
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        monkeypatch.delenv("HERMETIC_CANON_DB", raising=False)
        monkeypatch.setenv("XDG_CACHE_HOME", str(td_path / "empty_xdg"))
        monkeypatch.chdir(td_path)
        fake_site_pkg = td_path / "venv" / "lib" / "python3.11" / "site-packages"
        fake_site_pkg.mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(ewh_mod, "_IS_SITE_PACKAGES", True)
        monkeypatch.setattr(ewh_mod, "_CANDIDATE_ROOT", fake_site_pkg)

        resolved_db = ewh_mod.resolve_default_canon_db_path()
        assert "site-packages" not in resolved_db.parts
        assert not resolved_db.exists()
        offline_summary = ewh_mod.run_self_test(sqlite_path=None)
        assert offline_summary["status"] == "ok" and offline_summary["king"] == "BATAIVAH"

        env = {k: v for k, v in os.environ.items() if k != "HERMETIC_CANON_DB"}
        env["XDG_CACHE_HOME"] = str(td_path / "empty_xdg")
        env["PYTHONPATH"] = str(ROOT)
        proc = subprocess.run(
            [sys.executable, "-m", "mcp_server.engines.extract_watchtower_hierarchy", "--self-test"],
            cwd=str(td_path),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"extract_watchtower_hierarchy --self-test failed: {proc.stderr}"

    _require_verified_canon_or_skip()
    monkeypatch.setattr(srv, "CANON_DB_PATH", DB_PATH)

    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        wt_rows = [dict(r) for r in conn.execute("SELECT * FROM enochian_watchtower_hierarchy").fetchall()]
        loag_rows = [dict(r) for r in conn.execute("SELECT * FROM enochian_loagaeth_leaves ORDER BY leaf_number").fetchall()]
        gov_cols = [r[1] for r in conn.execute("PRAGMA table_info(enochian_governors)").fetchall()]
        geo_rows = [dict(r) for r in conn.execute("SELECT * FROM enochian_governor_geography_91 ORDER BY governor_number").fetchall()]
    finally:
        conn.close()

    assert len(wt_rows) == 400
    assert all(r["lineage_provenance"] == "dee_kelley_1584_manuscript" for r in wt_rows)
    by_rec_tower = Counter((r["recension_id"], r["tower"]) for r in wt_rows)
    assert len(by_rec_tower) == 8 and all(cnt == 50 for cnt in by_rec_tower.values())
    tier_counts = Counter(r["hierarchy_tier"] for r in wt_rows if r["recension_id"] == "1587_raphael_recensed" and r["tower"] == "air")
    assert tier_counts == {
        "three_holy_names": 3,
        "great_king": 1,
        "six_seniors": 6,
        "calvary_cross_calling": 4,
        "calvary_cross_commanding": 4,
        "kerubic_angel": 16,
        "servient_angel": 16,
    }

    assert len(loag_rows) == 49
    assert [r["leaf_number"] for r in loag_rows] == list(range(1, 50))
    assert loag_rows[0]["folio_range"] == "fol. 2r-2v"
    assert loag_rows[-1]["folio_range"] == "fol. 50r-50v"
    assert all(
        r["witness_id"] == "bl_sloane_ms_3189_loagaeth"
        and r["transcription_completeness"] == "catalog_and_incipit_verified"
        and r["layout_structure"]
        and r["grid_dimensions"]
        for r in loag_rows
    )

    assert len(gov_cols) == 11
    assert len(geo_rows) == 91
    assert [r["governor_number"] for r in geo_rows] == list(range(1, 92))
    unmapped = [r for r in geo_rows if r["toponym_status"] == "dee_angelic_chorographic_unmapped"]
    mapped = [r for r in geo_rows if r["toponym_status"] != "dee_angelic_chorographic_unmapped"]
    assert len(mapped) >= 65 and len(unmapped) >= 1
    assert all(r["approx_lat"] is None and r["approx_lon"] is None for r in unmapped)
    assert all(-90.0 <= r["approx_lat"] <= 90.0 and -180.0 <= r["approx_lon"] <= 180.0 for r in mapped)

    with tempfile.TemporaryDirectory() as td:
        monkeypatch.setattr(srv, "OUTPUT_SVG_DIR", Path(td))
        wt_pure = srv.query_and_render_enochian(mode="watchtower", tower="air", include_post_1888_synthesis=False)
        assert wt_pure["lineage_provenance"] == "dee_kelley_1584_manuscript"
        assert wt_pure["post_1888_synthesis_included"] is False
        assert "post_1888_synthesis_note" not in wt_pure
        assert all("sub_element" not in sq for sq in wt_pure["subquadrants"].values())

        wt_gd = srv.query_and_render_enochian(mode="watchtower", tower="air", include_post_1888_synthesis=True)
        assert wt_gd["post_1888_synthesis_included"] is True
        assert "post_1888_synthesis_note" in wt_gd
        assert all("post_1888_gd_sub_element" in sq for sq in wt_gd["subquadrants"].values())

    q41_pure = srv.query_enochian_hierarchy_and_loagaeth(
        query_scope="all",
        recension="1587_raphael_recensed",
        tower="water",
        include_post_1888_synthesis=False,
        limit=100,
    )
    assert q41_pure["watchtower_hierarchy_count"] == 50
    assert q41_pure["loagaeth_leaves_count"] == 49
    assert q41_pure["governor_geography_count"] == 91
    assert all("post_1888_synthesis_note" not in item for item in q41_pure["watchtower_hierarchy"])

    q41_gd = srv.query_enochian_hierarchy_and_loagaeth(
        query_scope="watchtower_hierarchy",
        recension="1584_original",
        tower="earth",
        hierarchy_tier="servient_angel",
        include_post_1888_synthesis=True,
    )
    assert q41_gd["watchtower_hierarchy_count"] == 16
    assert all(item.get("post_1888_synthesis_note") for item in q41_gd["watchtower_hierarchy"])


def test_v5_3_wave6c_41_tools_anti_salting_skeleton_and_ast_readonly_purity(monkeypatch) -> None:
    """Verify v5.3.0 / 2.3.0 metadata, 41 MCP tools (24 RO + 17 RW), AST read-only purity of Tools #39-#41, live stdio handshake, and Wave 6C skeleton anti-salting."""
    assert srv.CANON_RELEASE_TAG == "v6.0.0" and srv.PACKAGE_VERSION == "3.0.0"
    assert len(srv.ALL_TOOLS) == 45 and len(srv.TOOL_ANNOTATIONS) == 45
    ro_tools = [fn.__name__ for fn in srv.ALL_TOOLS if srv.TOOL_ANNOTATIONS[fn.__name__]["readOnlyHint"] is True]
    rw_tools = [fn.__name__ for fn in srv.ALL_TOOLS if srv.TOOL_ANNOTATIONS[fn.__name__]["readOnlyHint"] is False]
    assert len(ro_tools) == 28 and len(rw_tools) == 17

    new_ro_3 = (
        "query_kabbalah_tree_and_advanced_gematria",
        "query_solomon_codices_and_book1",
        "query_enochian_hierarchy_and_loagaeth",
    )
    for tname in new_ro_3:
        assert tname in ro_tools

    s_root = (ROOT / "schema" / "ritual_stroke_program.schema.json").read_bytes()
    s_pkg = (ROOT / "mcp_server" / "schemas" / "ritual_stroke_program.schema.json").read_bytes()
    assert s_root == s_pkg
    assert {"sephirah_circle", "tree_path_channel"}.issubset(
        set(json.loads(s_root.decode("utf-8"))["$defs"]["stroke"]["properties"]["stroke_role"]["enum"])
    )
    assert len(list((ROOT / "schema").glob("*.json"))) == 49

    forbidden_calls = {
        "write_text", "write_bytes", "mkdir", "unlink", "replace",
        "render_kabbalah_diagram", "render_pentacle_svg", "build_watchtower_svg",
        "export_fabrication_bundle", "export_kicad_pcb_talisman", "export_3d_talisman_stl",
    }
    for fn_name in new_ro_3:
        fn_obj = getattr(srv, fn_name)
        tree = ast.parse(inspect.getsource(fn_obj))
        called_names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    called_names.add(node.func.id)
                elif isinstance(node.func, ast.Attribute):
                    called_names.add(node.func.attr)
        assert called_names.isdisjoint(forbidden_calls), f"{fn_name} contains impure calls: {called_names & forbidden_calls}"
        assert "OUTPUT_SVG_DIR" not in inspect.getsource(fn_obj)

    salt_re = re.compile(r"§\d+|#\d+·TM|\)#\d+|#\d+|\b[a-zA-Z’']{2,}/[a-zA-Z’']{2,}\b")

    def _skel(txt: str, collapse: bool) -> str:
        t = re.sub(r"«[^»]*»|「[^」]*」", " ", txt)
        t = re.sub(r"\d+", " ", t)
        return re.sub(r"\s+", " ", t).strip() if collapse else t

    b1_json = json.loads((ROOT / "traditions" / "solomon_clavicula_1889" / "book1_chapters.json").read_text(encoding="utf-8"))
    mv_json = json.loads((ROOT / "traditions" / "solomon_clavicula_1889" / "manuscript_variants.json").read_text(encoding="utf-8"))
    lg_json = json.loads((ROOT / "traditions" / "dee_enochian_1580s" / "loagaeth_leaves_49.json").read_text(encoding="utf-8"))
    gg_json = json.loads((ROOT / "traditions" / "dee_enochian_1580s" / "governor_geography_91.json").read_text(encoding="utf-8"))

    for ds_name, pairs in (
        ("solomon_book1_chapters", [(r["summary_en"], r["summary_zh"]) for r in b1_json]),
        ("solomon_manuscript_variants", [(r["philological_note_en"], r["philological_note_zh"]) for r in mv_json]),
        ("enochian_loagaeth_leaves", [(r["scholarly_note_en"], r["scholarly_note_zh"]) for r in lg_json]),
        ("enochian_governor_geography_91", [(r["philological_note_en"], r["philological_note_zh"]) for r in gg_json]),
    ):
        assert sum(1 for es, zs in pairs if salt_re.search(es) or salt_re.search(zs)) == 0, f"Salt in {ds_name}"
        tail7 = Counter(
            "".join(ch for ch in zs if "\u4e00" <= ch <= "\u9fff")[-7:]
            for _es, zs in pairs
            if len("".join(ch for ch in zs if "\u4e00" <= ch <= "\u9fff")) >= 7
        )
        assert sum(1 for v in tail7.values() if v > 3) == 0, f"Tail-7 repetition in {ds_name}"
        for col_sp in (False, True):
            ec: Counter[str] = Counter()
            zc: Counter[str] = Counter()
            for er, zr in pairs:
                es, zs = _skel(er, col_sp), _skel(zr, col_sp)
                for sb in {es[i : i + 38] for i in range(max(0, len(es) - 37))}:
                    ec[sb] += 1
                for sb in {zs[i : i + 14] for i in range(max(0, len(zs) - 13))}:
                    zc[sb] += 1
            assert sum(1 for v in ec.values() if v > 2) == 0, f"EN-38 skeleton violation in {ds_name}"
            assert sum(1 for v in zc.values() if v > 2) == 0, f"ZH-14 skeleton violation in {ds_name}"

    _require_verified_canon_or_skip()
    monkeypatch.setattr(srv, "CANON_DB_PATH", DB_PATH)
    inv = srv.get_canon_inventory()
    assert inv["read_only_enforced"] is True and len(inv["witnesses"]) == 31
    bm = inv["build_metadata"]
    assert (
        bm["kabbalah_sy_verses_count"] == "64"
        and bm["solomon_book1_chapters_count"] == "18"
        and bm["solomon_book2_rituals_count"] == "23"
        and bm["solomon_manuscript_variants_count"] == "60"
        and bm["enochian_watchtower_hierarchy_count"] == "400"
        and bm["enochian_loagaeth_leaves_count"] == "49"
        and bm["enochian_governor_geography_count"] == "91"
    )

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def _stdio_roundtrip() -> None:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mcp_server.server"],
            env={**os.environ, "HERMETIC_CANON_DB": str(DB_PATH)},
        )
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                t_res = await session.list_tools()
                assert len(t_res.tools) == 45
                t_map = {t.name: t for t in t_res.tools}
                for tn in new_ro_3:
                    assert tn in t_map
                    assert t_map[tn].annotations is not None and (getattr(t_map[tn].annotations, 'read_only_hint', None) is True or getattr(t_map[tn].annotations, 'readOnlyHint', None) is True)

                c39 = await session.call_tool(
                    "query_kabbalah_tree_and_advanced_gematria",
                    {"topology": "gra", "sephirah_number": 1, "include_ana_bekoach_42": True},
                )
                assert not getattr(c39, 'is_error', getattr(c39, 'isError', False))
                c40 = await session.call_tool(
                    "query_solomon_codices_and_book1",
                    {"section": "book1", "chapter_number": 13},
                )
                assert not getattr(c40, 'is_error', getattr(c40, 'isError', False))
                c41 = await session.call_tool(
                    "query_enochian_hierarchy_and_loagaeth",
                    {"query_scope": "loagaeth_leaves", "leaf_number": 1},
                )
                assert not getattr(c41, 'is_error', getattr(c41, 'isError', False))

    asyncio.run(_stdio_roundtrip())
