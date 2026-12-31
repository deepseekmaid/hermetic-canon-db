"""Hermetic Canon DB — 10-Round Red-Team Adversarial & Philological Invariant Suite (v5.3.0 Hardening)."""
from __future__ import annotations

import ast
import importlib.util
import json
import sqlite3
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "dist" / "canon.sqlite"


def test_10_round_adversarial_and_philological_hardening(tmp_path: Path, monkeypatch):
    if not DB_PATH.is_file():
        pytest.skip("Requires built dist/canon.sqlite")

    from mcp_server import geomancy_engine as geo
    from mcp_server import server
    from mcp_server.engines import build_hebrew_gematria as heb_gem
    from mcp_server.engines import render_geomancy_svg as rgeo
    from mcp_server.engines import render_kabbalah_svg as rkab
    from mcp_server.engines import ritual_stroke_ir as rsir

    monkeypatch.setattr(server, "CANON_DB_PATH", DB_PATH)
    monkeypatch.setattr(server, "OUTPUT_SVG_DIR", tmp_path / "adv_mcp_out")
    has_uharfbuzz = importlib.util.find_spec("uharfbuzz") is not None

    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        certs = dict(conn.execute("SELECT tradition_id, certification_tier FROM tradition_certifications").fetchall())
        if len(certs) < 9 or any(v != "verified_canon" for v in certs.values()):
            pytest.skip("Requires full 9/9 verified_canon database (skipping on smoke_fixture)")

        # Round 1: Sefer Yetzirah 4-recension philological invariant check (P0-1)
        bet = conn.execute("SELECT * FROM kabbalah_letter_correspondences WHERE hebrew_letter='ב'").fetchone()
        gra_bet = json.loads(bet["gra_recension_json"])
        saa_bet = json.loads(bet["saadia_recension_json"])
        sho_bet = json.loads(bet["short_recension_json"])
        assert "Moon" in gra_bet["planet"] and "Sunday" in gra_bet["day"] and "Right Eye" in gra_bet["portal"]
        assert "Saturn" in saa_bet["planet"] and "Sabbath" in saa_bet["day"] and "Mouth" in saa_bet["portal"]
        assert "Saturn" in sho_bet["planet"] and "Sabbath" in sho_bet["day"] and "Mouth" in sho_bet["portal"]
        he_saa = json.loads(
            conn.execute("SELECT saadia_recension_json FROM kabbalah_letter_correspondences WHERE hebrew_letter='ה'").fetchone()[0]
        )
        assert "Liver" in he_saa["organ"]

        # Round 2: Geomancy 16 figures 4x4 elemental balance, symmetry & Gerard A26564 Aquarius check (P0-2)
        figs = [dict(r) for r in conn.execute("SELECT * FROM geomancy_figures_16").fetchall()]
        elem_counts = Counter(f["element"] for f in figs)
        assert elem_counts == {"fire": 4, "air": 4, "water": 4, "earth": 4}, f"Unbalanced elements: {elem_counts}"
        motion_counts = Counter(f["motion_quality"] for f in figs)
        assert motion_counts["entering"] == 6 and motion_counts["exiting"] == 6
        by_slug = {f["figure_id"].split(":")[1]: f for f in figs}
        assert by_slug["albus"]["motion_quality"] == "entering"
        assert by_slug["rubeus"]["motion_quality"] == "exiting"
        assert by_slug["conjunctio"]["motion_quality"] in ("stable", "mobile")
        assert by_slug["populus"]["zodiac_sign"] == "Aquarius"

        # Round 3: Shem 72 dual-lineage notes & Westcott translator attribution (P0-3, P2-4)
        anauel = conn.execute("SELECT * FROM kabbalah_shem_72_names WHERE name_index=63").fetchone()
        caliel = conn.execute("SELECT * FROM kabbalah_shem_72_names WHERE name_index=18").fetchone()
        assert "2.11" in anauel["angelic_lineage_note"] and "Lenain" in anauel["angelic_lineage_note"]
        assert "7.9" in caliel["angelic_lineage_note"] and "Lenain" in caliel["angelic_lineage_note"]
        westcott = conn.execute("SELECT * FROM witnesses WHERE witness_id='westcott_1887_sefer_yetzirah'").fetchone()
        assert "Westcott" in (westcott["author"] + " " + (westcott["attribution_notice"] or ""))
    finally:
        conn.close()

    # Round 4: Tool #2 plan_ritual_from_intent 9-tradition completeness & Tool #26 recension filter (P1-1, P1-6)
    assert "9-tradition" in (server.get_canon_inventory.__doc__ or "")
    for tid in ("kabbalah_sefer_yetzirah", "medieval_geomancy", "renaissance_alchemy", "pgm_ancient_papyri"):
        pl = server.plan_ritual_from_intent(["wisdom", "protection"], preferred_tradition=tid)
        assert tid in pl["candidates_by_tradition"] and pl["candidates_by_tradition"][tid]
    q_saa = server.query_kabbalah_sefer_yetzirah(letter_filter="ב", recension="saadia", limit=5)
    assert "saadia_recension" in q_saa["letter_correspondences"][0]
    assert "gra_recension" not in q_saa["letter_correspondences"][0]
    assert "verses_recension_note" in q_saa

    # Round 5: Kabbalah & Geomancy SVG vs Stroke-IR completeness (P1-2, P1-3)
    ir_k22 = rkab.compile_kabbalah_stroke_program(DB_PATH, "231_gates_k22")
    rsir.validate_stroke_program(ir_k22)
    heb_strokes_22 = [s for _, _, s in rsir.iter_all_strokes(ir_k22) if s["stroke_role"].startswith("hebrew_")]
    assert len(heb_strokes_22) >= 22

    ir_k72 = rkab.compile_kabbalah_stroke_program(DB_PATH, "shem_72_wheel")
    rsir.validate_stroke_program(ir_k72)
    heb_strokes_72 = [s for _, _, s in rsir.iter_all_strokes(ir_k72) if s["stroke_role"].startswith("hebrew_")]
    assert len(heb_strokes_72) >= 216, "shem_72_wheel IR must draw all 72 3-letter Hebrew STAM names"

    ir_ghc = rgeo.compile_geomancy_stroke_program(DB_PATH, "house_chart")
    rsir.validate_stroke_program(ir_ghc)
    frame_cnt = sum(1 for _, _, s in rsir.iter_all_strokes(ir_ghc) if s["stroke_role"] == "geomantic_frame")
    assert frame_cnt == 20, f"Expected 8 square + 12 diagonal = 20 frame strokes, got {frame_cnt}"
    assert len(ir_ghc["phases"][1]["units"]) == 13, "house_chart IR must render 12 houses + 1 central Judge"

    # Round 6: Multi-seed / multi-mode output filename collision resistance (P1-4)
    c_a = server.cast_geomancy_chart(deterministic_seed="seed_alpha", render_diagram="house_chart", outline_text=has_uharfbuzz)
    c_b = server.cast_geomancy_chart(deterministic_seed="seed_beta", render_diagram="house_chart", outline_text=has_uharfbuzz)
    assert c_a["rendered_diagram"]["svg_path"] != c_b["rendered_diagram"]["svg_path"]
    assert Path(c_a["rendered_diagram"]["svg_path"]).is_file() and Path(c_b["rendered_diagram"]["svg_path"]).is_file()

    k_a = server.derive_kabbalah_shem_72_and_temurah(name_index=1, render_diagram="231_gates_k22", theme="wax_parchment", outline_text=has_uharfbuzz)
    k_b = server.derive_kabbalah_shem_72_and_temurah(name_index=1, render_diagram="231_gates_k22", theme="monochrome_etch", outline_text=has_uharfbuzz)
    assert k_a["rendered_diagram"]["svg_path"] != k_b["rendered_diagram"]["svg_path"]

    # Round 7: Geomancy self-house Occupation guard, active/passive Via Puncti & 96-point numerics + court note (P1-5, P2-2)
    self_q = geo.cast_geomantic_chart(deterministic_seed="self_q", querent_house=1, quesited_house=1, sqlite_path=DB_PATH)
    assert self_q["querent_vs_quesited"]["single_house_self_query"] is True
    assert not any(p["mode"] == "Occupation" for p in self_q["querent_vs_quesited"]["perfections"])
    assert 1 <= self_q["chart_numerics"]["part_of_fortune_house"] <= 12
    assert "active_via_puncti_paths" in self_q["via_puncti"] and "passive_even_parity_paths" in self_q["via_puncti"]
    court_q = server.lookup_geomancy_canon(house_number=15)
    assert "position_note" in court_q and court_q["rules_count"] == 0

    # Round 8: FTS5 & SQL LIKE wildcard injection fuzzing across all query tools (P2-3)
    all_sol = server.search_solomon_pentacles()["count"]
    wild_sol = server.search_solomon_pentacles(keyword="%")["count"]
    assert wild_sol < all_sol, "SQL LIKE '%' wildcard must be escaped, not match all 44 pentacles"
    all_b2 = server.lookup_solomon_book2_rituals()["count"]
    assert server.lookup_solomon_book2_rituals(keyword="%")["count"] < all_b2
    assert server.search_picatrix_decans_and_stars(mode="behenian_star", star_query="%")["count"] == 0
    assert server.search_runic_canon_corpus(mode="rune_poem", query="%")["count"] == 0
    for fts_payload in ["a-b", "OR", "NOT", "AND", "foo)bar", '"""', "NEAR/2", "col:val", "   ", "***"]:
        for fn in (
            lambda q=fts_payload: server.query_enochian_keys_and_lexicon(word_query=q),
            lambda q=fts_payload: server.query_kabbalah_sefer_yetzirah(search_query=q),
        ):
            try:
                fn()
            except ValueError:
                pass

    # Round 9: Half-lat/lon, out-of-range lat/lon, float-as-int, cross-tradition parameter leakage & empty Hebrew (P1-7, P1-8, P1-9, P2-1, P2-3)
    bad_calls = [
        lambda: server.render_solomon_pentacle_svg("solomon:mars:06", latitude=51.5, longitude=None),
        lambda: server.render_agrippa_kamea_svg("mars", "Graphiel", latitude=None, longitude=0.0),
        lambda: server.plan_ritual_from_intent(["wisdom"], latitude=95.0, longitude=0.0),
        lambda: server.plan_ritual_from_intent(["wisdom"], latitude=10.0, longitude=195.0),
        lambda: server.search_picatrix_decans_and_stars(mode="decan", limit=3.5),  # type: ignore[arg-type]
        lambda: server.search_runic_canon_corpus(mode="rune_poem", limit=2.5),  # type: ignore[arg-type]
        lambda: server.search_runic_canon_corpus(mode="rune_poem", poem_tradition="fake_poem"),  # type: ignore[arg-type]
        lambda: server.search_solomon_pentacles(planet="pluto"),  # type: ignore[arg-type]
        lambda: server.verify_old_norse_lexicon("sigr", search_by="invalid"),  # type: ignore[arg-type]
        lambda: server.query_and_render_heptarchia(weekday="Funday"),  # type: ignore[arg-type]
        lambda: server.query_and_render_heptarchia(planet="pluto"),  # type: ignore[arg-type]
        lambda: server.query_and_render_heptarchia(theme="neon_pink"),  # type: ignore[arg-type]
        lambda: server.compute_and_search_gematria(hebrew_text="   "),
        lambda: server.derive_kabbalah_shem_72_and_temurah(hebrew_query="יהוה", temurah_cipher="wheel_22", wheel_shift=0),
        lambda: heb_gem.compute_hebrew_temurah("יהוה", cipher="wheel_22", wheel_shift=0),
        lambda: server.compile_ritual_stroke_program(
            tradition="solomon_clavicula_1889", entity_id="solomon:mars:06", ornament_crosses=False
        ),
        lambda: server.compile_ritual_stroke_program(
            tradition="kabbalah_sefer_yetzirah", entity_id="kabbalah:231_gates_k22", futhark_variant="elder_futhark"
        ),
        lambda: server.compile_ritual_stroke_program(
            tradition="solomon_clavicula_1889", entity_id="solomon:mars:06", deterministic_seed="leak"
        ),
        lambda: server.compile_ritual_stroke_program(
            tradition="medieval_geomancy", entity_id="geomancy:figures_16_reference", deterministic_seed="static_ref"
        ),
    ]
    for fn in bad_calls:
        with pytest.raises(ValueError):
            fn()

    # Round 10: Custom Geomancy chart direct pass-through into Tool #24 Stroke-IR compiler & AST strictness guard (P1-8b)
    custom_geo_ir = server.compile_ritual_stroke_program(
        tradition="medieval_geomancy",
        entity_id="geomancy:house_chart",
        deterministic_seed="redteam_custom_chart",
        house_mapping_mode="agrippa_angular",
        include_full_program=True,
    )
    assert custom_geo_ir["total_strokes"] > 85
    rsir.validate_stroke_program(custom_geo_ir["program"])

    # Verify AST strict type & docstring invariant still holds 38/38 after all signature upgrades
    srv_tree = ast.parse((ROOT / "mcp_server" / "server.py").read_text(encoding="utf-8"))
    tool_names = {fn.__name__ for fn in server.ALL_TOOLS}
    assert len(tool_names) == 45
    for node in ast.walk(srv_tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in tool_names:
            assert ast.get_docstring(node), f"Missing docstring on {node.name}"
            for arg in node.args.args + node.args.kwonlyargs:
                if arg.annotation is not None:
                    for sub in ast.walk(arg.annotation):
                        assert not (isinstance(sub, ast.Name) and sub.id in ("bool", "int", "float")), (
                            f"Loose annotation {sub.id} on {node.name}({arg.arg})"
                        )
