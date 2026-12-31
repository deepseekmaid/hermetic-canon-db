"""Wave 6B (v5.2.0 / 2.2.0) End-to-End & Deep-Audit Anti-Regression Test Suite (7 comprehensive tests -> 56 total)."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from mcp_server import homeromanteion as hom_mod
from mcp_server import server as srv
from mcp_server.engines.ductus_glyphs import RUNIC_DUCTUS
from mcp_server.engines.export_stl_3d import verify_watertight_2manifold_stl
from mcp_server.homeromanteion import (
    HOMEROMANTEION_ATHENA_ACROSTIC,
    PGM_VII_155_167_HEMEROLOGION,
    evaluate_hemerologion,
    extract_acrostic_first_five,
    resolve_canon_db_path,
    run_self_test,
)
from mcp_server.old_norse_runic_renderer import transliterate_old_norse
from scripts.audit_pgm_extension import audit_anti_salting_and_skeleton

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "dist" / "canon.sqlite"
FROZEN_PGM_44_SHA256 = "e162e195d5fba9e96310b41546d070b23c8b5c11e7a066e24573ed4c098372c7"


def _require_verified_canon_or_skip() -> None:
    if not DB_PATH.is_file():
        if os.environ.get("REQUIRE_VERIFIED_CANON") == "1":
            pytest.fail("REQUIRE_VERIFIED_CANON=1 set but dist/canon.sqlite missing")
        pytest.skip("dist/canon.sqlite absent on bare clone")


def test_v5_2_wave6b_homeromanteion_216_svg_and_fabrication(monkeypatch) -> None:
    """Verify 216-throw Homeromanteion completeness, ΑΘΗΝΑ acrostic, 30-day Hemerologion, Tools #37/#38, Stroke-IR, and 2D/KiCad/3D STL fabrication."""
    assert len(PGM_VII_155_167_HEMEROLOGION) == 30
    forbidden_days = {d for d, info in PGM_VII_155_167_HEMEROLOGION.items() if info["window"] == "forbidden"}
    assert forbidden_days == {3, 6, 9, 16, 17, 25}
    assert evaluate_hemerologion(3, "morning")["is_permitted"] is False
    assert evaluate_hemerologion(8, "midday")["is_permitted"] is True

    _require_verified_canon_or_skip()
    monkeypatch.setattr(srv, "CANON_DB_PATH", DB_PATH)

    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in conn.execute("SELECT * FROM pgm_homeromanteion_216 ORDER BY throw_index ASC").fetchall()]
    finally:
        conn.close()

    assert len(rows) == 216
    dice_tuples = [(r["die_1"], r["die_2"], r["die_3"]) for r in rows]
    assert len(set(dice_tuples)) == 216
    assert dice_tuples[0] == (1, 1, 1) and rows[0]["greek_dice_label"] == "ααα"
    assert dice_tuples[-1] == (6, 6, 6) and rows[-1]["greek_dice_label"] == "ϛϛϛ"

    extant = [r for r in rows if r["attestation_status"] in ("extant_complete", "extant_fragmentary_restored")]
    lacunae = [r for r in rows if r["attestation_status"] == "papyrus_lacuna"]
    assert len(extant) == 207 and len(lacunae) == 9 and len(extant) + len(lacunae) == 216
    assert all(r["greek_hexameter"] and r["english_butler_pd"] and r["epic_locus"] for r in extant)
    assert all(r["epic_source"] == "unknown_lacuna" and r["epic_locus"] is None and "lacuna" in r["greek_hexameter"].lower() for r in lacunae)
    assert extract_acrostic_first_five(rows) == HOMEROMANTEION_ATHENA_ACROSTIC == "ΑΘΗΝΑ"

    with tempfile.TemporaryDirectory() as td:
        monkeypatch.setattr(srv, "OUTPUT_SVG_DIR", Path(td))

        # Tool #37 read-only consultation (deterministic seed & explicit dice)
        c1 = srv.consult_pgm_homeromanteion(dice=[1, 1, 2], day_of_month=1, time_of_day="morning")
        assert c1["greek_dice_label"] == "ααβ" and c1["calendar_ruling"]["is_permitted"] is True
        c_seed_a = srv.consult_pgm_homeromanteion(seed="delphi-laurel-tripod")
        c_seed_b = srv.consult_pgm_homeromanteion(seed="delphi-laurel-tripod")
        assert c_seed_a["dice"] == c_seed_b["dice"]

        # Tool #38 SVG rendering (0 <text> in outlined mode + dice_frame/dice_pip Stroke-IR) + Tool #24
        r_svg = srv.render_homeromanteion_oracle_svg(
            dice=[1, 1, 2], day_of_month=3, time_of_day="morning", theme="obsidian", outline_text=True, emit_stroke_ir=True
        )
        svg_txt = Path(r_svg["svg_path"]).read_text(encoding="utf-8")
        ET.fromstring(svg_txt)
        assert "<text" not in svg_txt
        ir_obj = json.loads(Path(r_svg["stroke_ir"]["path"]).read_text(encoding="utf-8"))
        roles = {st["stroke_role"] for ph in ir_obj["phases"] for un in ph["units"] for st in un["strokes"]}
        assert {"dice_frame", "dice_pip", "greek_stroke", "frame_line"}.issubset(roles)

        t24 = srv.compile_ritual_stroke_program(entity_id="pgm:homeromanteion:1_1_2", include_full_program=True)
        assert t24["entity_id"] == "pgm:homeromanteion:1_1_2" and t24["total_strokes"] > 25

        # Full 2D DXF/PDF + KiCad PCB/Gerber + Watertight 3D STL fabrication on pgm:homeromanteion:1_1_2
        fab2d = srv.export_fabrication_bundle(entity_id="pgm:homeromanteion:1_1_2", diameter_mm=84.0, bail_hole_mm=3.2)
        assert Path(fab2d["dxf_path"]).is_file() and Path(fab2d["pdf_path"]).is_file()
        pcb = srv.export_kicad_pcb_talisman(entity_id="pgm:homeromanteion:1_1_2", diameter_mm=84.0, bail_hole_mm=3.2)
        assert Path(pcb["kicad_pcb_path"]).is_file() and Path(pcb["gerber_zip_path"]).is_file()
        stl = srv.export_3d_talisman_stl(
            entity_id="pgm:homeromanteion:1_1_2", diameter_mm=72.0, bail_hole_mm=0.0, artifact_mode="relief_talisman"
        )
        stl_bytes = Path(stl["stl_path"]).read_bytes()
        mesh_chk = verify_watertight_2manifold_stl(stl_bytes)
        assert mesh_chk["watertight_2manifold_verified"] is True and mesh_chk["open_boundary_edges"] == 0


def test_v5_2_wave6b_pgm_suppl_mag_and_coptic_isolation(monkeypatch) -> None:
    """Verify >= 160 PGM + >= 25 Supplementum Magicum rows, >= 50 Coptic texts + FTS5, Coptic Unicode, 0 XML/NC/Betz, and strict single-table ODbL isolation."""
    _require_verified_canon_or_skip()
    monkeypatch.setattr(srv, "CANON_DB_PATH", DB_PATH)

    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        pgm_cnt = conn.execute("SELECT COUNT(*) FROM pgm_papyri_texts").fetchone()[0]
        sm_cnt = conn.execute("SELECT COUNT(*) FROM pgm_papyri_texts WHERE pgm_id LIKE 'Suppl.Mag.%'").fetchone()[0]
        cop_rows = conn.execute(
            "SELECT coptic_text_id, dialect, coptic_excerpt, summary_en, witness_id FROM pgm_coptic_magical_texts"
        ).fetchall()
        nc_wits = conn.execute("SELECT COUNT(*) FROM witnesses WHERE UPPER(license) LIKE '%NC%'").fetchone()[0]

        # Single-table isolation audit: coptic_scriptorium_kyprianos MUST NOT appear in any other table with witness_id
        other_cop_refs = 0
        for (tbl,) in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT IN ('witnesses', 'pgm_coptic_magical_texts') AND name NOT LIKE 'sqlite_%'"
        ).fetchall():
            cols = {r[1] for r in conn.execute(f"PRAGMA table_info({tbl})").fetchall()}
            if "witness_id" in cols:
                other_cop_refs += conn.execute(
                    f"SELECT COUNT(*) FROM {tbl} WHERE witness_id = 'coptic_scriptorium_kyprianos'"
                ).fetchone()[0]
    finally:
        conn.close()

    assert pgm_cnt >= 160
    assert sm_cnt >= 25
    assert len(cop_rows) >= 50
    assert nc_wits == 0
    assert other_cop_refs == 0, f"ODbL witness leaked into non-isolated tables: {other_cop_refs}"

    dialects = {r[1] for r in cop_rows}
    assert {"Sahidic", "Bohairic", "Fayyumic", "Akhmimic"}.issubset(dialects)
    for cid, _dial, exc, sum_en, wid in cop_rows:
        assert wid == "coptic_scriptorium_kyprianos"
        assert "<" not in exc and ">" not in exc, f"Residual XML tag in {cid}"
        assert any((0x2C80 <= ord(ch) <= 0x2CFF) or (0x03E2 <= ord(ch) <= 0x03EF) for ch in exc), f"Missing Coptic Unicode in {cid}"
        assert "betz" not in sum_en.lower()

    # Tool #32 homeromanteion & coptic modes
    q_hom = srv.query_pgm_papyri_and_charakteres(mode="homeromanteion", epic_source="Odyssey", limit=15)
    assert q_hom["count"] == 15 and all(t["epic_source"] == "Odyssey" for t in q_hom["throws"])
    q_cop = srv.query_pgm_papyri_and_charakteres(mode="coptic", coptic_dialect="Sahidic", limit=20)
    assert q_cop["count"] == 20 and "ODbL-1.0" in q_cop["table_license_boundary"]
    first_word = next((w for w in q_cop["coptic_texts"][0]["coptic_excerpt"].split() if len(w) >= 3), "ⲡⲛⲟⲩⲧⲉ")
    q_fts = srv.query_pgm_papyri_and_charakteres(mode="coptic", query=first_word, limit=10)
    assert q_fts["count"] >= 1


def test_v5_2_wave6b_runic_77_poems_1500_inscriptions_and_stungnar_runir(monkeypatch) -> None:
    """Verify 77 rune poem stanzas (incl. Abecedarium Nordmannicum), >= 1,500 3-era inscriptions + >= 1,000 WGS84 coords, 58/58 RUNIC_DUCTUS + Stungnar Rúnir, nasal áss distinction, and 38-tool MCP registry."""
    assert len(RUNIC_DUCTUS) == 58
    geom_sigs = {
        json.dumps({"s": g["main_staves"], "t": g["twigs"], "d": g.get("stung_dots", [])}, sort_keys=True)
        for g in RUNIC_DUCTUS.values()
    }
    assert len(geom_sigs) == 58
    stung_8 = ("ᚤ", "ᛂ", "ᚡ", "ᛑ", "ᚵ", "ᛔ", "ᚯ", "ᛕ")
    for sr in stung_8:
        assert sr in RUNIC_DUCTUS and len(RUNIC_DUCTUS[sr]["stung_dots"]) >= 1

    med_runes, _ = transliterate_old_norse("konungr", "medieval_futhork")
    assert "ᚵ" in med_runes
    r_oral_default, _ = transliterate_old_norse("áss ár", "younger_long_branch", distinguish_nasal_ass=False)
    r_nasal_on, _ = transliterate_old_norse("áss land ár", "younger_long_branch", distinguish_nasal_ass=True)
    toks_on = [t for t in r_nasal_on.split() if t != "᛬"]
    assert r_oral_default.split()[0][0] == "ᛅ"
    assert toks_on[0][0] == "ᚬ" and "ᚬ" in toks_on[1] and toks_on[2][0] == "ᛅ"
    r_st_nasal, _ = transliterate_old_norse("áss land ár", "younger_short_twig", distinguish_nasal_ass=True)
    toks_st = [t for t in r_st_nasal.split() if t != "᛬"]
    assert toks_st[0][0] == "ᚭ" and "ᚭ" in toks_st[1] and toks_st[2][0] == "ᛆ"

    assert srv.CANON_RELEASE_TAG == "v6.0.0" and srv.PACKAGE_VERSION == "3.0.0"
    assert len(srv.ALL_TOOLS) == 45 and len(srv.TOOL_ANNOTATIONS) == 45
    ro_cnt = sum(1 for fn in srv.ALL_TOOLS if srv.TOOL_ANNOTATIONS[fn.__name__]["readOnlyHint"] is True)
    rw_cnt = sum(1 for fn in srv.ALL_TOOLS if srv.TOOL_ANNOTATIONS[fn.__name__]["readOnlyHint"] is False)
    assert (ro_cnt, rw_cnt) == (28, 17)

    _require_verified_canon_or_skip()
    monkeypatch.setattr(srv, "CANON_DB_PATH", DB_PATH)

    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        poem_counts = dict(conn.execute("SELECT poem_tradition, COUNT(*) FROM old_norse_rune_poems GROUP BY poem_tradition").fetchall())
        era_counts = dict(conn.execute("SELECT futhark_script, COUNT(*) FROM old_norse_runic_inscriptions GROUP BY futhark_script").fetchall())
        coord_cnt = conn.execute(
            "SELECT COUNT(*) FROM old_norse_runic_inscriptions WHERE latitude BETWEEN -90.0 AND 90.0 AND longitude BETWEEN -180.0 AND 180.0"
        ).fetchone()[0]
        core_tables = [
            r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '%_fts%' ORDER BY name"
            ).fetchall()
        ]
        witness_cnt = conn.execute("SELECT COUNT(*) FROM witnesses").fetchone()[0]
    finally:
        conn.close()

    assert poem_counts == {
        "old_norwegian": 16,
        "old_icelandic": 16,
        "anglo_saxon": 29,
        "abecedarium_nordmannicum": 16,
    }
    assert sum(poem_counts.values()) == 77
    assert sum(era_counts.values()) >= 1500
    assert era_counts.get("elder_futhark", 0) >= 120
    assert era_counts.get("viking_age_younger", 0) >= 1100
    assert era_counts.get("medieval_runic", 0) >= 150
    assert coord_cnt >= 1000
    assert len(core_tables) == 68
    assert witness_cnt == 31

    with tempfile.TemporaryDirectory() as td:
        monkeypatch.setattr(srv, "OUTPUT_SVG_DIR", Path(td))
        abec = srv.search_runic_canon_corpus(mode="rune_poem", poem_tradition="abecedarium_nordmannicum", limit=30)
        assert abec["count"] == 16
        ef_insc = srv.search_runic_canon_corpus(mode="inscription", futhark_script="elder_futhark", require_coordinates=True, limit=50)
        assert ef_insc["count"] == 50 and all(
            i["futhark_script"] == "elder_futhark" and i["latitude"] is not None for i in ef_insc["inscriptions"]
        )

        med_ir = srv.compile_ritual_stroke_program(
            tradition="old_norse_runic",
            verified_lemmas=["konungr"],
            futhark_variant="medieval_futhork",
            include_full_program=True,
        )
        med_roles = {st["stroke_role"] for ph in med_ir["program"]["phases"] for un in ph["units"] for st in un["strokes"]}
        assert "stung_dot" in med_roles


def test_v5_2_wave6b_homeromanteion_english_line_alignment_spotchecks() -> None:
    """P0-1 anti-regression: verify exact Homeric hexameter-to-English semantic alignment across key throws (zero proportional prose drift)."""
    hom_json = ROOT / "traditions" / "pgm_ancient_papyri" / "homeromanteion_216.json"
    rows = {r["throw_index"]: r for r in json.loads(hom_json.read_text(encoding="utf-8"))}

    # Throw #1 (Il. 24.369): ἄνδρ’ ἀπαμύνασθαι, ὅτε τις πρότερος χαλεπήνῃ.
    t1 = rows[1]["english_butler_pd"].lower()
    assert any(w in t1 for w in ("defend", "first", "angry", "ward"))
    assert "mules" not in t1 and "waggon" not in t1

    # Throw #16 (Il. 9.378): ἐχθρὰ δέ μοι τοῦ δῶρα, τίω δέ μιν ἐν καρὸς αἴσῃ.
    t16 = rows[16]["english_butler_pd"].lower()
    assert "gifts" in t16 and any(w in t16 for w in ("hateful", "loathe", "detest", "straw"))

    # Throw #50 (Il. 11.371): στήλῃ κεκλιμένος ἀνδροκμήτῳ ἐπὶ τύμβῳ
    t50 = rows[50]["english_butler_pd"].lower()
    assert any(w in t50 for w in ("pillar", "stele", "tomb", "barrow", "column"))
    assert "pursue" not in t50

    # Throw #181 (Il. 24.203): πῶς ἐθέλεις ἐπὶ νῆας Ἀχαιῶν ἐλθέμεν οἶος
    t181 = rows[181]["english_butler_pd"].lower()
    assert "alone" in t181 and "ships" in t181
    assert "messenger" not in t181

    # Additional cross-epic alignment checks
    assert "head" in rows[6]["english_butler_pd"].lower()          # Il. 1.524
    assert "masters" in rows[36]["english_butler_pd"].lower()      # Il. 2.204
    assert "fatherland" in rows[124]["english_butler_pd"].lower()  # Il. 12.243
    assert "heart" in rows[141]["english_butler_pd"].lower()       # Od. 20.18
    assert "escape" in rows[216]["english_butler_pd"].lower()      # Il. 10.447

    if DB_PATH.is_file():
        conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        try:
            for tid in (1, 16, 50, 181, 216):
                db_eb = conn.execute(
                    "SELECT english_butler_pd FROM pgm_homeromanteion_216 WHERE throw_index = ?",
                    (tid,),
                ).fetchone()[0]
                assert db_eb == rows[tid]["english_butler_pd"]
        finally:
            conn.close()


def test_v5_2_wave6b_anti_salting_and_desensitized_skeleton_gate() -> None:
    """P0-2 anti-regression: verify zero salts/slash-pairs, zero skeleton sliding-window violations across all 3 PGM tables, and frozen rows 0..43 parity."""
    pgm_dir = ROOT / "traditions" / "pgm_ancient_papyri"
    spells = json.loads((pgm_dir / "papyri_texts_44.json").read_text(encoding="utf-8"))
    coptic = json.loads((pgm_dir / "coptic_magical_texts.json").read_text(encoding="utf-8"))
    homero = json.loads((pgm_dir / "homeromanteion_216.json").read_text(encoding="utf-8"))

    # Frozen rows 0..43 byte-exact SHA-256 preservation
    frozen_sha = hashlib.sha256(json.dumps(spells[:44], ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    assert frozen_sha == FROZEN_PGM_44_SHA256

    for label, pairs in (
        ("pgm_papyri_texts", [(r["summary_en"], r["summary_zh"]) for r in spells]),
        ("pgm_coptic_magical_texts", [(r["summary_en"], r["summary_zh"]) for r in coptic]),
        ("pgm_homeromanteion_216", [(r["oracular_gist_en"], r["oracular_gist_zh"]) for r in homero]),
    ):
        stats = audit_anti_salting_and_skeleton(pairs, label)
        assert stats == {
            "salt_hits": 0,
            "en38_violations": 0,
            "zh14_violations": 0,
            "tail7_violations": 0,
        }

    # Verify negative detection catches salted strings, slash-pairs, and skeleton repetition
    for bad_pair in (
        ("Sheet on Biblioteca Med§4 warding charm.", "三世纪护符求平安顺遂。"),
        ("Healing amulet for Helene.", "埃及疗疾符(#7·TM64122/7)求退热祛病。"),
        ("Oracle token pairs present/must words.", "古卷占验方求明示吉凶。"),
    ):
        with pytest.raises(ValueError):
            audit_anti_salting_and_skeleton([bad_pair], "adversarial_salt_probe")

    repeated_skel = [
        (
            f"Throw {k} ααα on Il. 1.{k} «ἄνδρα» counsels patient endurance through every storm.",
            f"第{k}签ααα引「ἄνδρα」劝人顺势审慎裁度而勿躁进。",
        )
        for k in range(1, 5)
    ]
    with pytest.raises(ValueError):
        audit_anti_salting_and_skeleton(repeated_skel, "adversarial_skeleton_probe")


def test_v5_2_wave6b_homeromanteion_db_free_wheel_isolation(monkeypatch) -> None:
    """P1-1 anti-regression: verify DB-free offline run_self_test() in /tmp and guarantee default DB resolution never points inside site-packages/."""
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        monkeypatch.delenv("HERMETIC_CANON_DB", raising=False)
        monkeypatch.setenv("XDG_CACHE_HOME", str(td_path / "empty_xdg"))
        monkeypatch.chdir(td_path)

        # Simulate installed Wheel layout where ROOT lacks pyproject.toml and sits under site-packages
        fake_wheel_root = td_path / "venv" / "lib" / "python3.11" / "site-packages"
        fake_wheel_root.mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(hom_mod, "ROOT", fake_wheel_root)

        resolved = resolve_canon_db_path()
        assert "site-packages" not in resolved.parts
        assert resolved == (td_path / "dist" / "canon.sqlite").resolve()
        assert not resolved.exists()

        # Public run_self_test() must succeed cleanly with zero SQLite DB and zero traditions/ directory!
        run_self_test(sqlite_path=None)

        # Also verify CLI --self-test subprocess execution from DB-free /tmp cwd
        env = {k: v for k, v in os.environ.items() if k != "HERMETIC_CANON_DB"}
        env["XDG_CACHE_HOME"] = str(td_path / "empty_xdg")
        env["PYTHONPATH"] = str(ROOT)
        proc = subprocess.run(
            [sys.executable, "-m", "mcp_server.homeromanteion", "--self-test"],
            cwd=str(td_path),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"CLI --self-test failed: {proc.stderr}"
        assert "[PASS] homeromanteion --self-test" in proc.stdout


def test_v5_2_wave6b_tool37_consult_homeromanteion_search_and_filter(monkeypatch) -> None:
    """P2-1 anti-regression: verify Tool #37 optional search_query / epic_filter / limit mode, SQL LIKE %/_ escaping, and dice/seed mutual exclusion."""
    _require_verified_canon_or_skip()
    monkeypatch.setattr(srv, "CANON_DB_PATH", DB_PATH)

    # Keyword search finds Throw #1 (Il. 24.369)
    res_kw = srv.consult_pgm_homeromanteion(search_query="defend oneself", limit=10)
    assert res_kw["casting_method"] == "corpus_search"
    assert res_kw["count"] >= 1
    assert any(t["throw_index"] == 1 and t["epic_locus"] == "Il. 24.369" for t in res_kw["throws"])

    # Epic filter: Odyssey & papyrus_lacuna
    res_od = srv.consult_pgm_homeromanteion(epic_filter="Odyssey", limit=12)
    assert res_od["count"] == 12 and all(t["epic_source"] == "Odyssey" for t in res_od["throws"])

    res_lac = srv.consult_pgm_homeromanteion(epic_filter="papyrus_lacuna", limit=20)
    assert res_lac["count"] == 9 and all(t["attestation_status"] == "papyrus_lacuna" for t in res_lac["throws"])

    # Wildcard escaping: literal '%' or '100%' must not act as SQL wildcards
    res_pct = srv.consult_pgm_homeromanteion(search_query="%", limit=20)
    assert res_pct["count"] == 0

    # Mutual exclusion with dice or seed
    with pytest.raises(ValueError):
        srv.consult_pgm_homeromanteion(dice=[1, 1, 1], search_query="defend")
    with pytest.raises(ValueError):
        srv.consult_pgm_homeromanteion(seed="apollo", epic_filter="Iliad")
