"""Wave 6D (v6.0.0 / 3.0.0) & Stage 0 Comprehensive End-to-End & Anti-Regression Test Suite (5 tests -> 65 total)."""
from __future__ import annotations

import ast
import asyncio
from collections import Counter
import hashlib
import inspect
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile

import jsonschema
import pytest

from mcp_server import server as srv

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "dist" / "canon.sqlite"


def _require_verified_canon_or_skip() -> None:
    if not DB_PATH.is_file():
        if os.environ.get("REQUIRE_VERIFIED_CANON") == "1":
            pytest.fail(f"REQUIRE_VERIFIED_CANON=1 set, but missing {DB_PATH}")
        pytest.skip("dist/canon.sqlite absent on bare clone")
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        tbls = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '%_fts%'"
            ).fetchall()
        }
        if len(tbls) < 68:
            if os.environ.get("REQUIRE_VERIFIED_CANON") == "1":
                pytest.fail(f"Expected 68 core tables in dist/canon.sqlite, got {len(tbls)}")
            pytest.skip("dist/canon.sqlite is smoke fixture without Wave 6D 68-table build")
    finally:
        conn.close()


def test_v6_0_wave6d_agrippa_1533_latin_natural_magic_and_21_woodcut_seals_fabrication(tmp_path, monkeypatch) -> None:
    """Test #61 — Agrippa 1533 Cologne Latin natural magic (63 rows) & Book II Ch. 22 woodcut seals/characters (21 rows),
    0.05 coarse-grid geometric uniqueness, Tool #42, Tool #7/#24/#25 woodcut rendering, and 2D DXF/PDF + KiCad PCB + watertight 3D STL."""
    corr_data = json.loads((ROOT / "traditions" / "agrippa_1533" / "natural_correspondences.json").read_text(encoding="utf-8"))
    corr_schema = json.loads((ROOT / "schema" / "agrippa_natural_correspondence.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(corr_data, corr_schema)
    assert len(corr_data) >= 60
    assert {r["governing_body"] for r in corr_data} == {
        "saturn", "jupiter", "mars", "sun", "venus", "mercury", "moon", "fire", "air", "water", "earth"
    }
    assert {r["domain_category"] for r in corr_data} == {
        "animal_bird", "herb_plant", "humor_organ", "metal_mineral", "planetary_suffumigation", "stone_gem", "tree_resin"
    }
    assert all(r["latin_witness_id"] == "agrippa_1533_cologne_latin" and len(r["latin_1533_excerpt"].strip()) >= 20 for r in corr_data)

    seals_data = json.loads((ROOT / "traditions" / "agrippa_1533" / "planetary_seals_characters_21.json").read_text(encoding="utf-8"))
    seals_schema = json.loads((ROOT / "schema" / "agrippa_planetary_seal_character.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(seals_data, seals_schema)
    assert len(seals_data) == 21
    grid_sigs = set()
    for s in seals_data:
        pts = set()
        for pr in s["primitives"]:
            if pr.get("type") == "path":
                nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", pr["d"])]
                assert all(-1.001 <= v <= 1.001 for v in nums)
                for idx in range(0, len(nums) - 1, 2):
                    pts.add(("path", round(nums[idx] / 0.05), round(nums[idx + 1] / 0.05)))
            elif pr.get("type") == "circle":
                cx, cy, r = float(pr["cx"]), float(pr["cy"]), float(pr["r"])
                assert abs(cx) + r <= 1.001 and abs(cy) + r <= 1.001
                pts.add(("circle", round(cx / 0.05), round(cy / 0.05), round(r / 0.05)))
        grid_sigs.add(frozenset(pts))
    assert len(grid_sigs) == 21, "All 21 Agrippa 1533 woodcut planetary seals & characters must be 0.05-grid unique"

    _require_verified_canon_or_skip()
    monkeypatch.setattr(srv, "CANON_DB_PATH", DB_PATH)
    monkeypatch.setattr(srv, "OUTPUT_SVG_DIR", tmp_path)

    q_full = srv.query_agrippa_natural_magic_and_1533_seals(mode="planet_full_dossier", planet_or_element="sun")
    assert q_full["natural_correspondences_count"] >= 5
    assert q_full["woodcut_seals_count"] == 3
    assert q_full["kamea_summary"]["magic_constant"] == 111
    assert any(r["alchemy_symbol_char"] is not None for r in q_full["natural_correspondences"])

    q_seals = srv.query_agrippa_natural_magic_and_1533_seals(mode="woodcut_seals_21", limit=30)
    assert q_seals["woodcut_seals_count"] == 21
    assert srv.query_agrippa_natural_magic_and_1533_seals(mode="natural_correspondences", query="%")["natural_correspondences_count"] == 0
    with pytest.raises(ValueError):
        srv.query_agrippa_natural_magic_and_1533_seals(mode="woodcut_seals_21", planet_or_element="fire")
    with pytest.raises(ValueError):
        srv.query_agrippa_natural_magic_and_1533_seals(limit=True)  # type: ignore[arg-type]

    r_wood = srv.render_agrippa_kamea_svg(
        planet="sun",
        canonical_name_or_hebrew="Nakhiel",
        outline_text=True,
        sigil_style="woodcut_1533_seal_and_character",
        emit_stroke_ir=True,
    )
    svg_txt = Path(r_wood["svg_path"]).read_text(encoding="utf-8")
    assert "<text" not in svg_txt and ".notdef" not in svg_txt

    ir_wood = srv.compile_ritual_stroke_program(entity_id="agrippa:woodcut_1533:sun", include_full_program=True)
    roles = {st["stroke_role"] for ph in ir_wood["program"]["phases"] for u in ph["units"] for st in u["strokes"]}
    assert {"agrippa_woodcut_seal", "agrippa_spirit_character"}.issubset(roles)

    fab2d = srv.export_fabrication_bundle(entity_id="agrippa:woodcut_1533:sun", diameter_mm=64.0, bail_hole_mm=3.0)
    assert Path(fab2d["dxf_path"]).is_file() and Path(fab2d["pdf_path"]).read_bytes().startswith(b"%PDF-")

    pcb = srv.export_kicad_pcb_talisman(entity_id="agrippa:woodcut_1533:sun", diameter_mm=60.0)
    assert Path(pcb["kicad_pcb_path"]).is_file() and Path(pcb["gerber_zip_path"]).is_file()

    from mcp_server.engines.export_stl_3d import verify_watertight_2manifold_stl
    stl = srv.export_3d_talisman_stl(entity_id="agrippa:woodcut_1533:sun", artifact_mode="relief_talisman", diameter_mm=50.0)
    v_stl = verify_watertight_2manifold_stl(Path(stl["stl_path"]).read_bytes())
    assert v_stl["watertight_2manifold_verified"] is True
    assert v_stl["open_boundary_edges"] == 0 and v_stl["non_manifold_edges"] == 0


def test_v6_0_wave6d_picatrix_planetary_magic_hermes_stars_and_astronomical_geomancy(tmp_path, monkeypatch) -> None:
    """Test #62 — Picatrix 49 planetary talismanic images, 7 petitions, 15 Liber Hermetis Latin stars,
    128 GF(2)^4 court triads, and Gerard of Cremona live astronomical geomancy projection (Tools #29, #43, #44)."""
    figs16 = json.loads((ROOT / "traditions" / "medieval_geomancy" / "figures_16.json").read_text(encoding="utf-8"))
    fig_rows_map = {f["figure_id"]: tuple(f["rows_fire_air_water_earth"]) for f in figs16}
    rows_to_fig = {v: k for k, v in fig_rows_map.items()}

    p_imgs = json.loads((ROOT / "traditions" / "picatrix_latin_ms" / "planetary_images.json").read_text(encoding="utf-8"))
    p_pets = json.loads((ROOT / "traditions" / "picatrix_latin_ms" / "planetary_petitions_7.json").read_text(encoding="utf-8"))
    h_stars = json.loads((ROOT / "traditions" / "picatrix_latin_ms" / "behenian_hermes_latin_15.json").read_text(encoding="utf-8"))
    triads = json.loads((ROOT / "traditions" / "medieval_geomancy" / "court_triads_128.json").read_text(encoding="utf-8"))

    jsonschema.validate(p_imgs, json.loads((ROOT / "schema" / "picatrix_planetary_image.schema.json").read_text(encoding="utf-8")))
    jsonschema.validate(p_pets, json.loads((ROOT / "schema" / "picatrix_planetary_petition.schema.json").read_text(encoding="utf-8")))
    jsonschema.validate(h_stars, json.loads((ROOT / "schema" / "behenian_hermes_latin_concordance.schema.json").read_text(encoding="utf-8")))
    jsonschema.validate(triads, json.loads((ROOT / "schema" / "geomancy_court_triad_128.schema.json").read_text(encoding="utf-8")))

    assert len(p_imgs) == 49 and len(p_pets) == 7 and len(h_stars) == 15 and len(triads) == 128
    blob_pic = (json.dumps(p_imgs) + json.dumps(p_pets) + json.dumps(h_stars)).lower()
    for banned in ("john michael greer", "christopher warnock", "dan attrell", "david porreca", "david pingree", "nigel jackson", "regulus hess"):
        assert banned not in blob_pic

    even_c = odd_c = 0
    for tr in triads:
        rb = fig_rows_map[tr["right_witness_id"]]
        lb = fig_rows_map[tr["left_witness_id"]]
        exp_j = rows_to_fig[tuple(1 if (a + b) % 2 == 1 else 2 for a, b in zip(rb, lb))]
        assert tr["judge_figure_id"] == exp_j
        if tr["witness_parity_class"] == "even_pair":
            even_c += 1
        else:
            odd_c += 1
    assert even_c == 64 and odd_c == 64

    _require_verified_canon_or_skip()
    monkeypatch.setattr(srv, "CANON_DB_PATH", DB_PATH)
    monkeypatch.setattr(srv, "OUTPUT_SVG_DIR", tmp_path)

    dos_jup = srv.query_picatrix_planetary_magic_and_hermes_stars(mode="planet_talisman_dossier", planet="jupiter")
    assert dos_jup["planetary_images_count"] == 7
    assert dos_jup["planetary_petitions_count"] == 1
    assert dos_jup["hermes_stars_count"] >= 2
    assert srv.query_picatrix_planetary_magic_and_hermes_stars(mode="hermes_15_stars", sage_or_keyword="%")["hermes_stars_count"] == 0

    chart = srv.cast_geomancy_chart(deterministic_seed="wave6d-court-triad-check")
    ctj = chart["court_summary"]["court_triad_judgment"]
    assert ctj is not None and ctj["judge_figure_id"] == chart["shield_chart"]["15"]["figure_id"]

    t_lookup = srv.evaluate_astronomical_geomancy_and_court_triads(
        mode="court_triad_lookup",
        right_witness="via",
        left_witness="via",
    )
    assert t_lookup["count"] == 1 and t_lookup["court_triads"][0]["judge_figure_id"] == "geomancy:populus"

    proj = srv.evaluate_astronomical_geomancy_and_court_triads(
        mode="astronomical_geomancy_projection",
        deterministic_seed="gerard-cremona-1655-london",
        utc_iso="2026-06-21T12:00:00Z",
        latitude=51.5074,
        longitude=-0.1278,
        house_system="regiomontanus",
    )
    assert proj["ephemeris_provenance"]["backend"] == "astronomy_engine"
    assert len(proj["projected_horoscope_houses"]) == 12
    nn = proj["celestial_bodies"]["north_node"]["longitude_deg"]
    sn = proj["celestial_bodies"]["south_node"]["longitude_deg"]
    assert abs(((nn - sn + 180.0) % 360.0) - 0.0) < 1e-4 or abs(((nn - sn) % 360.0) - 180.0) < 1e-4
    with pytest.raises(ValueError):
        srv.evaluate_astronomical_geomancy_and_court_triads(mode="astronomical_geomancy_projection")


def test_v6_0_wave6d_alchemy_decknamen_zero_sa_and_1618_atalanta_fugiens_3voice_fugues(tmp_path, monkeypatch) -> None:
    """Test #63 — Renaissance Alchemy 86 Decknamen (zero CC-BY-SA-4.0), 50 Michael Maier 1618 Atalanta Fugiens
    emblems + 6-line Latin elegiac epigrams + 3-voice canon fugues, SVG/Stroke-IR/G-code/3D watertight STL."""
    deck_data = json.loads((ROOT / "traditions" / "renaissance_alchemy" / "decknamen_concordance.json").read_text(encoding="utf-8"))
    atal_data = json.loads((ROOT / "traditions" / "renaissance_alchemy" / "atalanta_emblems_50.json").read_text(encoding="utf-8"))

    jsonschema.validate(deck_data, json.loads((ROOT / "schema" / "alchemy_decknamen_concordance.schema.json").read_text(encoding="utf-8")))
    jsonschema.validate(atal_data, json.loads((ROOT / "schema" / "alchemy_atalanta_emblem_50.schema.json").read_text(encoding="utf-8")))

    assert len(deck_data) >= 80
    assert {r["allegorical_domain"] for r in deck_data} == {
        "botanical_aqueous", "mythological_royal", "philosophical_stage", "planetary_metallurgical", "zoological"
    }
    assert len(atal_data) == 50
    for idx, emb in enumerate(atal_data, 1):
        assert emb["emblem_number"] == idx
        assert emb["witness_id"] == "maier_1618_atalanta_fugiens"
        lines = [ln for ln in emb["latin_epigram_6lines"].splitlines() if ln.strip()]
        assert len(lines) == 6, f"Emblem #{idx} must have 6 Latin elegiac lines, got {len(lines)}"
        fs = emb["fugue_spec"]
        assert fs["voices"] == 3
        assert len(fs["pomum_morans_cantus_firmus"]) >= 8
        assert len(fs["atalanta_fugiens_dux"]) >= 8
        assert len(fs["hippomenes_sequens_comes"]) >= 8

    full_blob = (json.dumps(deck_data) + json.dumps(atal_data)).lower()
    for banned in ("furnace and fugue", "furnaceandfugue", "joscelyn godwin", "h. m. e. de jong", "helena de jong", "by-nc-nd", "cc-by-nc"):
        assert banned not in full_blob

    _require_verified_canon_or_skip()
    monkeypatch.setattr(srv, "CANON_DB_PATH", DB_PATH)
    monkeypatch.setattr(srv, "OUTPUT_SVG_DIR", tmp_path)

    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        for non_sa_tbl in (
            "alchemy_lexicon_entries",
            "alchemy_symbols_123",
            "alchemy_operations_12",
            "alchemy_decknamen_concordance",
            "alchemy_atalanta_emblems_50",
        ):
            leak = conn.execute(
                f"SELECT COUNT(*) FROM {non_sa_tbl} t JOIN witnesses w ON t.witness_id = w.witness_id "
                "WHERE UPPER(w.license) LIKE '%SA%' OR UPPER(w.license) LIKE '%ODBL%' OR UPPER(w.license) LIKE '%NC%'"
            ).fetchone()[0]
            assert leak == 0, f"ShareAlike/ODbL/NC leaked into {non_sa_tbl}"
    finally:
        conn.close()

    q_leo = srv.query_alchemy_decknamen_and_atalanta_emblems(mode="decknamen_search", query="Leo Viridis")
    assert q_leo["count"] >= 1 and "zero CC-BY-SA-4.0" in q_leo["license"]
    q_e1 = srv.query_alchemy_decknamen_and_atalanta_emblems(mode="atalanta_emblem", emblem_number=1)
    assert q_e1["count"] == 1 and "portavit eum ventus in ventre suo" in q_e1["emblems"][0]["latin_motto"].lower()
    q_st = srv.query_alchemy_decknamen_and_atalanta_emblems(mode="atalanta_fugues_by_stage", alchemical_stage="rubedo_lapis")
    assert q_st["count"] >= 5 and sum(q_st["stage_distribution_50"].values()) == 50

    svg_1 = srv.render_alchemy_diagram_svg(diagram_type="atalanta_fugue_emblem", emblem_number=1, outline_text=True, emit_stroke_ir=True)
    svg_21 = srv.render_alchemy_diagram_svg(diagram_type="atalanta_fugue_emblem", emblem_number=21, outline_text=True, emit_stroke_ir=True)
    assert svg_1["svg_sha256_prefix"] != svg_21["svg_sha256_prefix"]
    svg21_txt = Path(svg_21["svg_path"]).read_text(encoding="utf-8")
    assert "<text" not in svg21_txt and ".notdef" not in svg21_txt

    duc_21 = srv.render_ritual_ductus_svg(entity_id="alchemy:atalanta_emblem:21", export_gcode=True)
    assert duc_21["total_strokes"] > 40
    assert Path(duc_21["fabrication"]["gcode_path"]).is_file()

    from mcp_server.engines.export_stl_3d import verify_watertight_2manifold_stl
    stl_21 = srv.export_3d_talisman_stl(entity_id="alchemy:atalanta_emblem:21", artifact_mode="relief_talisman", diameter_mm=60.0)
    v21 = verify_watertight_2manifold_stl(Path(stl_21["stl_path"]).read_bytes())
    assert v21["watertight_2manifold_verified"] is True
    assert v21["open_boundary_edges"] == 0 and v21["non_manifold_edges"] == 0


def test_v6_0_wave6d_zero_cdn_sqlite_wasm_68_table_workbench_and_pages_bundle(tmp_path) -> None:
    """Test #64 — Vendored MIT sql.js@1.13.0 (<= 1.2 MiB), default 205-file zero-external-URL dual-tab inspector,
    read-only SQL guard & 18 cross-tradition presets, and --bundle-wasm-db 207-file VACUUMed SQLite3 bundle."""
    wasm_dir = ROOT / "assets" / "wasm"
    wman = json.loads((wasm_dir / "manifest_sha256.json").read_text(encoding="utf-8"))
    assert wman["package"] == "sql.js" and wman["version"] == "1.13.0" and wman["license"] == "MIT"
    wasm_files = [f for f in wasm_dir.iterdir() if f.is_file()]
    total_wasm_bytes = sum(f.stat().st_size for f in wasm_files)
    assert total_wasm_bytes <= 1_258_291, f"assets/wasm/ {total_wasm_bytes} B exceeds 1.2 MiB redline"
    for fn, meta in wman["files"].items():
        fp = wasm_dir / fn
        assert fp.is_file()
        assert fp.stat().st_size == meta["size_bytes"]
        assert hashlib.sha256(fp.read_bytes()).hexdigest() == meta["sha256"]

    _require_verified_canon_or_skip()
    insp_dir = ROOT / "dist" / "inspector"
    assert insp_dir.is_dir()
    insp_files = sorted(f.relative_to(insp_dir).as_posix() for f in insp_dir.rglob("*") if f.is_file())
    assert len(insp_files) == 205, f"Default dist/inspector/ must have exact 205 files, got {len(insp_files)}"
    for req_rel in ("index.html", "wasm/sql-wasm.js", "wasm/sql-wasm.wasm", "wasm/manifest_sha256.json", "strokes/manifest_sha256.json"):
        assert req_rel in insp_files

    html_txt = (insp_dir / "index.html").read_text(encoding="utf-8")
    ext_urls = re.findall(r"https?://[^\s\"'<>]+", html_txt)
    non_w3_urls = [u for u in ext_urls if not u.startswith("http://www.w3.org/2000/svg")]
    assert non_w3_urls == [], f"Found forbidden external URLs in index.html: {non_w3_urls}"
    assert '<script src="wasm/sql-wasm.js"></script>' in html_txt
    assert "SQLite-WASM" in html_txt and "FileReader" in html_txt
    assert "vw > cw" in html_txt and "Math.abs(vh - ch) < 1e-3" in html_txt
    assert "__dp_nib_dot__" in html_txt and "__dp_nib_arrow__" in html_txt
    for preset_tbl in (
        "agrippa_natural_correspondences",
        "agrippa_planetary_seals_and_characters",
        "picatrix_planetary_images",
        "geomancy_court_triads_128",
        "alchemy_decknamen_concordance",
        "alchemy_atalanta_emblems_50",
    ):
        assert preset_tbl in html_txt

    bundled_out = tmp_path / "pages_site" / "index.html"
    run_b = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "build_static_inspector.py"),
            "--sqlite", str(DB_PATH),
            "--out-html", str(bundled_out),
            "--bundle-wasm-db",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "[OK]" in run_b.stdout
    b_files = sorted(f.relative_to(bundled_out.parent).as_posix() for f in bundled_out.parent.rglob("*") if f.is_file())
    assert len(b_files) == 207
    assert "db/canon.sqlite3" in b_files and "db/db_manifest.json" in b_files
    db_man = json.loads((bundled_out.parent / "db" / "db_manifest.json").read_text(encoding="utf-8"))
    assert db_man["core_table_count"] == 68
    assert hashlib.sha256((bundled_out.parent / "db" / "canon.sqlite3").read_bytes()).hexdigest() == db_man["sha256"]


def test_v6_0_wave6d_45_tools_stage0_antidrift_antisalting_and_7_visual_baselines(tmp_path, monkeypatch) -> None:
    """Test #65 — Stage 0 anti-drift across pyproject.toml & docs/ARCHITECTURE.md + Tool #40 Book II cross-ref,
    45 MCP 2026 tools (28 RO + 17 RW), AST purity, live stdio & stateless HTTP round-trips on Tools #42-#45,
    desensitized semantic-skeleton anti-salting across all 11 Wave 6D bilingual pairs, and 7 visual baselines zero drift."""
    # 1. Stage 0 item #1 & #2 anti-drift checks
    assert srv.CANON_RELEASE_TAG == "v6.0.0" and srv.PACKAGE_VERSION == "3.0.0"
    pyproj_txt = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    arch_txt = (ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    assert 'version = "3.0.0"' in pyproj_txt
    assert "68 core tables" in pyproj_txt and "45-tool" in pyproj_txt and "(v6.0.0)" in pyproj_txt
    assert "# Architecture (v6.0.0 / 3.0.0)" in arch_txt
    assert "68 core tables" in arch_txt and "45-tool" in arch_txt and "31 primary" in arch_txt and "205 offline files" in arch_txt
    for stale in ("v5.2.0", "v5.3.0", "2.2.0", "2.3.0", "36-tool", "38-tool", "41-tool", "50 core tables", "60 core tables"):
        assert stale not in pyproj_txt, f"Stale token {stale!r} in pyproject.toml"
        assert stale not in arch_txt, f"Stale token {stale!r} in docs/ARCHITECTURE.md"

    doc_40 = inspect.getdoc(srv.query_solomon_codices_and_book1) or ""
    assert "lookup_solomon_book2_rituals" in doc_40

    # 2. 45 Tools (28 RO + 17 RW) & AST read-only purity of Tools #42-#45
    assert len(srv.ALL_TOOLS) == 45 and len(srv.TOOL_ANNOTATIONS) == 45
    ro_tools = [fn.__name__ for fn in srv.ALL_TOOLS if srv.TOOL_ANNOTATIONS[fn.__name__]["readOnlyHint"] is True]
    rw_tools = [fn.__name__ for fn in srv.ALL_TOOLS if srv.TOOL_ANNOTATIONS[fn.__name__]["readOnlyHint"] is False]
    assert len(ro_tools) == 28 and len(rw_tools) == 17

    new_ro_4 = (
        "query_agrippa_natural_magic_and_1533_seals",
        "query_picatrix_planetary_magic_and_hermes_stars",
        "evaluate_astronomical_geomancy_and_court_triads",
        "query_alchemy_decknamen_and_atalanta_emblems",
    )
    forbidden_calls = {
        "write_text", "write_bytes", "mkdir", "unlink", "replace",
        "export_fabrication_bundle", "export_kicad_pcb_talisman", "export_3d_talisman_stl",
    }
    for fn_name in new_ro_4:
        assert fn_name in ro_tools
        fn_obj = getattr(srv, fn_name)
        src = inspect.getsource(fn_obj)
        assert "OUTPUT_SVG_DIR" not in src
        tree = ast.parse(src)
        called = {
            (n.func.id if isinstance(n.func, ast.Name) else n.func.attr)
            for n in ast.walk(tree)
            if isinstance(n, ast.Call) and isinstance(n.func, (ast.Name, ast.Attribute))
        }
        assert called.isdisjoint(forbidden_calls), f"{fn_name} has impure calls: {called & forbidden_calls}"

    # 3. Desensitized semantic-skeleton anti-salting gate across all 11 bilingual prose pairs of the 8 new JSON sources
    salt_re = re.compile(r"§\d+|#\d+·TM|\)#\d+|#\d+|\b[a-zA-Z’']{2,}/[a-zA-Z’']{2,}\b")

    def _skel(txt: str, collapse: bool) -> str:
        t = re.sub(r"«[^»]*»|「[^」]*」", " ", txt)
        t = re.sub(r"\d+", " ", t)
        return re.sub(r"\s+", " ", t).strip() if collapse else t

    ag_c = json.loads((ROOT / "traditions" / "agrippa_1533" / "natural_correspondences.json").read_text(encoding="utf-8"))
    ag_s = json.loads((ROOT / "traditions" / "agrippa_1533" / "planetary_seals_characters_21.json").read_text(encoding="utf-8"))
    pi_i = json.loads((ROOT / "traditions" / "picatrix_latin_ms" / "planetary_images.json").read_text(encoding="utf-8"))
    pi_p = json.loads((ROOT / "traditions" / "picatrix_latin_ms" / "planetary_petitions_7.json").read_text(encoding="utf-8"))
    he_s = json.loads((ROOT / "traditions" / "picatrix_latin_ms" / "behenian_hermes_latin_15.json").read_text(encoding="utf-8"))
    ge_t = json.loads((ROOT / "traditions" / "medieval_geomancy" / "court_triads_128.json").read_text(encoding="utf-8"))
    al_d = json.loads((ROOT / "traditions" / "renaissance_alchemy" / "decknamen_concordance.json").read_text(encoding="utf-8"))
    al_a = json.loads((ROOT / "traditions" / "renaissance_alchemy" / "atalanta_emblems_50.json").read_text(encoding="utf-8"))

    for ds_label, pairs in (
        ("agrippa_natural_correspondences", [(r["natural_virtue_en"], r["natural_virtue_zh"]) for r in ag_c]),
        ("agrippa_seals_21", [(r["structural_description_en"], r["structural_description_zh"]) for r in ag_s]),
        ("picatrix_images_iconography", [(r["iconography_en"], r["iconography_zh"]) for r in pi_i]),
        ("picatrix_images_purpose", [(r["ritual_purpose_en"], r["ritual_purpose_zh"]) for r in pi_i]),
        ("picatrix_petitions_suff", [(r["suffumigation_summary_en"], r["suffumigation_summary_zh"]) for r in pi_p]),
        ("picatrix_petitions_dom", [(r["petition_domains_en"], r["petition_domains_zh"]) for r in pi_p]),
        ("hermes_15_stars", [(r["talisman_operation_en"], r["talisman_operation_zh"]) for r in he_s]),
        ("geomancy_court_triads_128", [(r["triad_synthesis_en"], r["triad_synthesis_zh"]) for r in ge_t]),
        ("alchemy_decknamen", [(r["disambiguation_note_en"], r["disambiguation_note_zh"]) for r in al_d]),
        ("atalanta_iconography", [(r["iconography_en"], r["iconography_zh"]) for r in al_a]),
        ("atalanta_discourse", [(r["discourse_gist_en"], r["discourse_gist_zh"]) for r in al_a]),
    ):
        assert sum(1 for es, zs in pairs if salt_re.search(es) or salt_re.search(zs)) == 0, f"Salting found in {ds_label}"
        tail7 = Counter(
            "".join(ch for ch in zs if "\u4e00" <= ch <= "\u9fff")[-7:]
            for _, zs in pairs
            if len("".join(ch for ch in zs if "\u4e00" <= ch <= "\u9fff")) >= 7
        )
        assert sum(1 for v in tail7.values() if v > 3) == 0, f"Tail-7 repetition in {ds_label}"
        for col_sp in (False, True):
            ec: Counter[str] = Counter()
            zc: Counter[str] = Counter()
            for er, zr in pairs:
                es, zs = _skel(er, col_sp), _skel(zr, col_sp)
                for sb in {es[i : i + 38] for i in range(max(0, len(es) - 37))}:
                    ec[sb] += 1
                for sb in {zs[i : i + 14] for i in range(max(0, len(zs) - 13))}:
                    zc[sb] += 1
            assert sum(1 for v in ec.values() if v > 2) == 0, f"EN-38 violation in {ds_label}"
            assert sum(1 for v in zc.values() if v > 2) == 0, f"ZH-14 violation in {ds_label}"

    # 4. Frozen font manifest (<= 3 MiB) & 7 visual baselines zero drift + live MCP stdio & stateless Streamable HTTP
    font_dir = ROOT / "assets" / "fonts"
    fman = json.loads((font_dir / "manifest_sha256.json").read_text(encoding="utf-8"))
    font_entries = fman.get("fonts", fman.get("files", {}))
    assert sum(f.stat().st_size for f in font_dir.glob("*.ttf")) <= 3 * 1024 * 1024
    if isinstance(font_entries, list):
        for meta_f in font_entries:
            fn_f = meta_f.get("file") or meta_f.get("filename")
            assert hashlib.sha256((font_dir / fn_f).read_bytes()).hexdigest() == meta_f["sha256"]
    elif isinstance(font_entries, dict):
        for fn_f, meta_f in font_entries.items():
            exp_f = meta_f["sha256"] if isinstance(meta_f, dict) else meta_f
            assert hashlib.sha256((font_dir / fn_f).read_bytes()).hexdigest() == exp_f

    _require_verified_canon_or_skip()
    for svg_sub, exp_cnt, base_fn in (
        ("svg_outlined", 45, "manifest_sha256.json"),
        ("svg_behenian", 15, "behenian_manifest_sha256.json"),
        ("svg_heptarchia", 9, "heptarchia_manifest_sha256.json"),
        ("svg_kabbalah", 2, "kabbalah_manifest_sha256.json"),
        ("svg_geomancy", 2, "geomancy_manifest_sha256.json"),
        ("svg_alchemy", 2, "alchemy_manifest_sha256.json"),
        ("svg_pgm", 12, "pgm_manifest_sha256.json"),
    ):
        qa = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "verify_visual_qa.py"),
                "--svg-dir", str(ROOT / "dist" / svg_sub),
                "--expected-count", str(exp_cnt),
                "--baseline-path", str(ROOT / "dist" / "visual_baselines" / base_fn),
                "--strict",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        assert qa.returncode == 0, f"Visual baseline drift on {base_fn}: {qa.stdout}\n{qa.stderr}"

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from mcp.client.streamable_http import streamable_http_client

    async def _stdio_check() -> None:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mcp_server.server"],
            env={**os.environ, "HERMETIC_CANON_DB": str(DB_PATH), "HERMETIC_SVG_OUT": str(tmp_path / "stdio_out")},
        )
        async with stdio_client(params) as (r_s, w_s):
            async with ClientSession(r_s, w_s) as sess:
                await sess.initialize()
                t_res = await sess.list_tools()
                assert len(t_res.tools) == 45
                for tname, targs in (
                    ("query_agrippa_natural_magic_and_1533_seals", {"mode": "woodcut_seals_21", "planet_or_element": "mars"}),
                    ("query_picatrix_planetary_magic_and_hermes_stars", {"mode": "hermes_15_stars", "star_index": 7}),
                    ("evaluate_astronomical_geomancy_and_court_triads", {"mode": "court_triad_lookup", "right_witness": "acquisitio", "left_witness": "fortuna_major"}),
                    ("query_alchemy_decknamen_and_atalanta_emblems", {"mode": "atalanta_emblem", "emblem_number": 21}),
                ):
                    c_res = await sess.call_tool(tname, targs)
                    assert not getattr(c_res, "is_error", getattr(c_res, "isError", False))

    asyncio.run(_stdio_check())

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    proc = subprocess.Popen(
        [
            sys.executable, "-m", "mcp_server.server",
            "--transport", "streamable-http", "--host", "127.0.0.1", "--port", str(port), "--stateless",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, "HERMETIC_CANON_DB": str(DB_PATH), "HERMETIC_SVG_OUT": str(tmp_path / "http_out")},
        cwd=str(ROOT),
    )
    try:
        ready = False
        for _ in range(60):
            if proc.poll() is not None:
                break
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    ready = True
                    break
            except OSError:
                import time
                time.sleep(0.1)
        assert ready

        async def _http_check() -> None:
            async with streamable_http_client(f"http://127.0.0.1:{port}/mcp") as streams:
                async with ClientSession(streams[0], streams[1]) as sess:
                    await sess.initialize()
                    t_res = await sess.list_tools()
                    assert len(t_res.tools) == 45
                    c_res = await sess.call_tool(
                        "evaluate_astronomical_geomancy_and_court_triads",
                        {"mode": "astronomical_geomancy_projection", "deterministic_seed": "http-gerard-600"},
                    )
                    assert not getattr(c_res, "is_error", getattr(c_res, "isError", False))

        asyncio.run(_http_check())
    finally:
        proc.terminate()
        proc.wait(timeout=5)
        for fp in (proc.stdout, proc.stderr):
            if fp:
                fp.close()
