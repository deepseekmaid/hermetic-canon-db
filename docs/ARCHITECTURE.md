# Architecture (v6.0.0 / 3.0.0)

Hermetic Canon DB is a **deterministic build pipeline plus three consumers**. The build system compiles **31 primary historical editions** and **49 Draft 2020-12 JSON Schemas** into a read-only SQLite canon (`dist/canon.sqlite`, **68 core tables** across **9 traditions**); the consumers are:
1. a **45-tool anti-hallucination MCP 2026 server** (`mcp_server/server.py` + `mcp_server/mcp_apps_ui.py`, supporting `stdio` and loopback stateless `streamable-http`, full `ToolAnnotations` [`28` `readOnlyHint=True` + `17` `readOnlyHint=False`], 7 MCP resources including 3 zero-CDN SEP-1865 `text/html;profile=mcp-app` interactive UIs, MIT-primary multi-house classical electional & Gerard astronomical-geomancy engine, `--fetch-db` XDG cache bootstrap, and `server.json` MCP Registry metadata),
2. a **zero-CDN Dual-Tab Offline Provenance Inspector & SQLite-WASM 68-Table Canon Workbench** (`dist/inspector/index.html` + vendored MIT `sql.js@1.13.0` in `dist/inspector/wasm/` + 100 sharded stroke programs across all 9 traditions — **`205` offline files** by default, or **`207` files** with `--bundle-wasm-db` shipping `db/canon.sqlite3` + `db/db_manifest.json` on GitHub Pages), and
3. a **full-spectrum physical fabrication & animated ductus suite** (`scripts/export_fabrication.py`, `scripts/export_kicad_pcb.py`, `scripts/export_stl_3d.py`, and `scripts/render_ductus_animation.py`, addressing **160 plates**: 100 baseline + 3 Tree of Life topologies + 7 Agrippa 1533 woodcut planetary seals + 50 Maier 1618 *Atalanta Fugiens* fugue emblems).

Nothing in the request path is probabilistic: every table row traces to a primary witness, every outlined SVG path traces to a pinned OFL font outline plus geometry assertions, every single-stroke ductus path traces to a deterministic IR program, every 3D STL mesh passes closed 2-manifold watertight verification, and every release artifact is SHA-256 verified.

```
primary editions (sources/witnesses.json [31 witnesses], EEBO-TCP, BL Sloane, 1533 Cologne, 1618 Oppenheim, DCLP EpiDoc, TEI-XML)
        │  --fetch-upstream  (morphhb WLC, Zoega 1910, Ruland/Sommerhoff, DCLP; SHA-256 pinned)
        ▼
scripts/init_* & ingest_*  →  traditions/**/*.json   (curated, 49 Draft 2020-12 JSON Schemas)
        │
        ├── scripts/audit_*.py        → certification tiers (9/9 verified_canon + Wave 1..6D gates)
        ├── scripts/solve_*.py        → deterministic derivations (91 governor paths, 182 edges)
        ▼
   dist/canon.sqlite  (68 core tables + FTS5 shadow tables, opened ?mode=ro)
        │
        ├── [Outlined & 2D/PCB/3D Fabrication Pipeline] (uharfbuzz + ezdxf + reportlab + shapely)
        │        ├── scripts/render_*.py           → dist/svg*, 7 visual_baselines/*.json (87 frozen plates)
        │        ├── scripts/export_fabrication.py → 9-tradition 160-plate DXF + 1:1 pure-vector PDF
        │        ├── scripts/export_kicad_pcb.py   → KiCad 7/8/9 .kicad_pcb + RS-274X/Excellon Gerbers
        │        └── scripts/export_stl_3d.py      → 2-manifold watertight 3D .stl (coin / mold / wax stamp)
        │
        ├── [Single-Stroke Ductus Pipeline] (pure stdlib, 0 uharfbuzz, 8 Ductus sublibraries)
        │        ├── ritual_stroke_ir.py + ductus_glyphs.py + alchemical_ductus_123.py + pgm_greek_ductus.py
        │        ├── render_ductus_animation.py → arc-length constant-speed CSS SVG
        │        └── export_fabrication.py      → order-preserving DXF / G-code / HPGL
        │
        ├── scripts/build_static_inspector.py → dist/inspector/index.html + wasm/ + strokes/ (205 offline files; 207 with --bundle-wasm-db)
        └── mcp_server/server.py + mcp_apps_ui.py → 45 tools (28 RO + 17 RW) + 7 resources (4 canon:// + 3 ui://) + 1 prompt
```

## 1. Nine systems, 68 core tables, 31 primary witnesses

| System | Primary Witnesses | Core tables | Representative rows |
| --- | --- | --- | --- |
| **Agrippa 1533** (`agrippa_1533`) | Cologne 1533 Latin (`PD`), EEBO-TCP A26565 (`CC0-1.0`) | 6 | 7 planetary kameas, 14 canonical names, 13 divine scales, 22 alphabet concordances, 63 Latin/English natural magic correspondences, 21 woodcut planetary seals & spirit characters |
| **Dee Enochian 1580s** (`dee_enochian_1580s`) | Sloane MS 3188 / 3189 / 3191, Casaubon 1659 | 17 | 30 aethyrs, 91 governors + 91 Ptolemaic geography rows, 182 governor paths, 1248 watchtower cells, 400 dual-lineage watchtower entities, 49 *Loagaeth* leaves, 48 Keys, 9 *Heptarchia* artifacts |
| **Clavicula Salomonis 1889** (`solomon_clavicula_1889`) | Mathers 1889 (`PDM`), Gollancz 1914 (`PD`) | 7 | 44 pentacles, 42 pentacle verses, 18 Book I chapters (73 WLC verse FKs), 23 Book II ritual chapters (28 WLC verse FKs), 60 multi-MS & Hebrew *Maphteah* variants |
| **Picatrix Latin MS** (`picatrix_latin_ms`) | MS Kraków BJ 793 (`PD`), *Hermes de XV Stellis* 1508 (`PD`) | 6 | 28 lunar mansions, 36 decans, 15 Behenian fixed stars + 15 *Hermes* Latin concordances, 49 planetary talismanic images, 7 planetary petitions & suffumigations |
| **Old Norse runic** (`old_norse_runic`) | Uppsala Rundata (`ODbL-1.0`), Zoega 1910, Dickins 1915 | 3 | 1,730 3-era inscriptions (1,644 WGS84 coordinates), 77 rune-poem stanzas (4 poems), 29,951 lexicon headwords |
| **Classical Kabbalah** (`kabbalah_sefer_yetzirah`) | *Sefer Yetzirah* (1562/1884 `PD`), Kalisch 1877, Westcott 1887, Kircher 1652 | 6 | 64 Mishnayot (Ch. 1–6), 10 Sephiroth, 22 paths across 3 topologies (Gra / Ari / Kircher 1652), 22 multi-recension letters, 72 Shem triplets, 231 Gates |
| **Medieval Geomancy** (`medieval_geomancy`) | Cattan 1591 (`PD`), Pseudo-Agrippa & Gerard 1655 (`CC0-1.0`) | 4 | 16 figures (8 even Judges), 16 house/court slots, 192 house judgments, 128 $GF(2)^4$ court triad syntheses |
| **Renaissance Alchemy** (`renaissance_alchemy`) | Ruland 1612 & Sommerhoff 1701 (`CC-BY-4.0`), Ripley 1591, Gessmann 1906 (`PD`), Maier 1618 (`PDM`), EMLAP (`CC-BY-SA-4.0`) | 6 | 20,574 lexicon entries, 123 Ductus symbols, 12 operations, 86 *Decknamen* disambiguations (`0` SA), 50 *Atalanta Fugiens* emblems & 3-voice canon fugues, 100 EMLAP prints (single-table isolated) |
| **Greek & Coptic Magical Papyri** (`pgm_ancient_papyri`) | DCLP EpiDoc (`CC-BY-3.0`), Kenyon 1893 (`PD`), Monro-Allen/Butler (`PD`), Kyprianos (`ODbL-1.0`) | 6 | 216 *Homeromanteion* throws, 168 PGM/*Suppl.Mag.* texts, 60 Coptic texts (single-table isolated), 48 *Voces Magicae*, 14 *Schēmata*, 24 *Charakteres* |
| **Shared & Biblical substrate** | WLC via morphhb (`CC-BY-4.0`) | 7 | `witnesses` (31), `traditions` (9), `tradition_certifications` (9), `build_metadata`, 23,213 WLC verses + verse/word gematria |

Total: **68 core tables** across **9 traditions** (`9/9 verified_canon`), **31 primary witnesses**, and **49 Draft 2020-12 JSON Schemas**.

## 2. The 45 MCP 2026 tools, `ToolAnnotations` (`28` RO + `17` RW) & SEP-1865 MCP Apps

| Group | Tools |
| --- | --- |
| Inventory & Semantic Planning | `get_canon_inventory` (#1), `plan_ritual_from_intent` (#2, `mcp_server/semantic_compiler.py`) |
| Classical Electional (MIT Primary) | `evaluate_classical_election` (#3), `find_next_electional_windows` (#4) — `whole_sign` / `alcabitius` / `regiomontanus`, 5-level dignities & Almuten, Lots, Antiscia |
| Agrippa 1533 (Cologne Latin & 1651) | `lookup_agrippa_kamea` (#6), `render_agrippa_kamea_svg` (#7, incl. `woodcut_1533_seal_and_character`), `lookup_agrippa_scales_and_alphabets` (#16), `query_agrippa_natural_magic_and_1533_seals` (#42) |
| Solomon (Book I–II & Codices) | `search_solomon_pentacles` (#8), `render_solomon_pentacle_svg` (#9), `compute_and_search_gematria` (#14), `lookup_solomon_book2_rituals` (#15), `query_solomon_codices_and_book1` (#40) |
| Dee Enochian & Loagaeth | `query_and_render_enochian` (#10), `query_enochian_keys_and_lexicon` (#22), `query_and_render_heptarchia` (#23), `query_enochian_hierarchy_and_loagaeth` (#41) |
| Old Norse Runic | `verify_old_norse_lexicon` (#11), `render_old_norse_runic_svg` (#12), `search_runic_canon_corpus` (#20), `render_bindrune_svg` (#21) |
| Picatrix & Hermes XV Stars | `search_lunar_mansions` (#5), `search_picatrix_decans_and_stars` (#17), `evaluate_behenian_star_election` (#18), `render_behenian_star_sigil_svg` (#19), `query_picatrix_planetary_magic_and_hermes_stars` (#43) |
| Classical Kabbalah | `query_kabbalah_sefer_yetzirah` (#26), `derive_kabbalah_shem_72_and_temurah` (#27, UI: `ui://hermetic/cosmic-wheels.html`), `query_kabbalah_tree_and_advanced_gematria` (#39) |
| Medieval & Astronomical Geomancy | `lookup_geomancy_canon` (#28), `cast_geomancy_chart` (#29, UI: `ui://hermetic/geomancy-chart.html`), `evaluate_astronomical_geomancy_and_court_triads` (#44) |
| Renaissance Alchemy & Atalanta 1618 | `query_alchemy_lexicon_and_symbols` (#30), `render_alchemy_diagram_svg` (#31, incl. `atalanta_fugue_emblem` 1..50), `query_alchemy_decknamen_and_atalanta_emblems` (#45) |
| Greek & Coptic Magical Papyri (PGM) | `query_pgm_papyri_and_charakteres` (#32), `compute_greek_isopsephy_and_schema` (#33, UI: `ui://hermetic/cosmic-wheels.html`), `render_pgm_diagram_svg` (#34), `consult_pgm_homeromanteion` (#37), `render_homeromanteion_oracle_svg` (#38) |
| 2D / PCB / 3D Fabrication & Ductus | `export_fabrication_bundle` (#13), `compile_ritual_stroke_program` (#24, UI: `ui://hermetic/ductus-player.html`), `render_ritual_ductus_svg` (#25, UI: `ui://hermetic/ductus-player.html`), `export_kicad_pcb_talisman` (#35), `export_3d_talisman_stl` (#36) |

All **45 tools** declare explicit `ToolAnnotations` (`28` pure read-only tools with `readOnlyHint=True`, `17` artifact-writing tools with `readOnlyHint=False`, all `45` with `destructiveHint=False, idempotentHint=True, openWorldHint=False`).

## 3. Seven Frozen Visual Baselines (87 Outlined Vector Plates)

| Gate | Directory | Expected | Frozen Baseline |
| --- | --- | --- | --- |
| Core pentacles & Sigillum Dei | `dist/svg/`, `dist/svg_outlined/` | 45 (90 files) | `dist/visual_baselines/manifest_sha256.json` |
| Behenian fixed stars | `dist/svg_behenian/` | 15 (30 files) | `dist/visual_baselines/behenian_manifest_sha256.json` |
| Heptarchia Mystica | `dist/svg_heptarchia/` | 9 (18 files) | `dist/visual_baselines/heptarchia_manifest_sha256.json` |
| Classical Kabbalah | `dist/svg_kabbalah/` | 2 (4 files) | `dist/visual_baselines/kabbalah_manifest_sha256.json` |
| Medieval Geomancy | `dist/svg_geomancy/` | 2 (4 files) | `dist/visual_baselines/geomancy_manifest_sha256.json` |
| Renaissance Alchemy | `dist/svg_alchemy/` | 2 (4 files) | `dist/visual_baselines/alchemy_manifest_sha256.json` |
| Greek Magical Papyri (PGM) | `dist/svg_pgm/` | 12 (24 files) | `dist/visual_baselines/pgm_manifest_sha256.json` |

## 4. Eight Single-Line *Ductus* Sublibraries & Zero-External-URL SQLite-WASM Workbench

1. **58 Runes (incl. 8 Medieval dotted *Stungnar Rúnir*)**, 2. **27 Hebrew STAM (*Ktav Ashuri*)**, 3. **88 Hershey 1967 glyphs**, 4. **66 Plate XV Mystic Alphabet glyphs**, 5. **21 RTL Enochian letters**, 6. **16 Geomancy figures**, 7. **123 Classical Alchemical symbols**, 8. **27 Greek epigraphic capitals/numerals (`Ϛ/Ϙ/Ϡ`) + 24 ring-tipped PGM *Charakteres***.
`scripts/build_static_inspector.py` compiles `dist/inspector/index.html` + `dist/inspector/wasm/` (`sql.js@1.13.0`, MIT, `711,505` B) + `dist/inspector/strokes/` (**205 offline files** across 100 canonical seals + 68-table SQLite-WASM SQL/FTS5 explorer; **207 files** when built with `--bundle-wasm-db` for GitHub Pages).
