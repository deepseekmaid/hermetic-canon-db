# Changelog

[English overview](README.md) · [中文首页](README_zh.md)

This log follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Each heading pairs the canon version with the Python package version in parentheses. Historical notes retain their original Chinese wording and describe the release at that time. The previous README supplied no release dates or separate v3.7.x entry.


## [v6.0.0 / 3.0.0] - 2026-12-30 (Wave 6D Major Milestone: Agrippa 1533 Cologne Latin & 21 Woodcut Seals, Picatrix Planetary Images/Petitions & Hermes XV Stars Latin, 128 Geomancy Court Triads & Gerard Astronomical Coupling, Alchemy Decknamen & 1618 Atalanta Fugiens 50 Fugue Emblems, and Zero-External-URL SQLite-WASM 68-Table Workbench)

- **Agrippa 1533 Cologne Latin & Woodcut Seals (`agrippa_1533`, `4 -> 6` Tables)**: Added witness `agrippa_1533_cologne_latin` (*De Occulta Philosophia Libri Tres*, Johannes Soter 1533 `PD`), `agrippa_natural_correspondences` (`63` Latin/English natural magic rows across 7 planets + 4 elements and 5 domains with `alchemy_symbols_123` FKs), `agrippa_planetary_seals_and_characters` (`21` Book II Ch. 22 woodcut planetary seals, intelligence characters & daemon characters with 21/21 0.05-grid unique normalized vectors), and `sigil_style="woodcut_1533_seal_and_character"` + `agrippa:woodcut_1533:<planet>` fabrication.
- **Picatrix Planetary Talismanic Corpus & *Hermes XV Stars* Latin (`picatrix_latin_ms`, `3 -> 6` Tables)**: Added witness `hermes_de_xv_stellis_latin_1508` (`PD`), `picatrix_planetary_images` (`49` MS Kraków BJ 793 Book II Ch. 10 planetary talismanic forms), `picatrix_planetary_petitions` (`7` Book III Ch. 7 planetary petitions, vestments, censers & Latin suffumigations), and `behenian_hermes_latin_concordance` (`15` Latin *Liber Hermetis* & Agrippa 1533 parallel fixed-star rows).
- **128 $GF(2)^4$ Geomancy Court Triads & Astronomical Geomancy (`medieval_geomancy`, `3 -> 4` Tables)**: Added `geomancy_court_triads_128` (`128` lawful Right Witness + Left Witness -> XOR Judge court syntheses: `64` `even_pair` + `64` `odd_pair`), automatically attached `court_triad_judgment` in `cast_geomantic_chart`, and added Gerard of Cremona's real-time `project_astronomical_geomancy_chart` coupling MIT planetary positions, Meeus True North/South Lunar Nodes, 5-level dignities, and Ptolemaic aspects.
- **Renaissance Alchemy *Decknamen* & 1618 *Atalanta Fugiens* 50 Fugue Emblems (`renaissance_alchemy`, `4 -> 6` Tables)**: Added witnesses `gessmann_1906_geheimsymbole` (`PD`) and `maier_1618_atalanta_fugiens` (`PDM`, 1618 Oppenheim J. T. de Bry, zero modern `NC`/`ND`), `alchemy_decknamen_concordance` (`86` cover-name to chemical substance rows, zero `CC-BY-SA-4.0` leakage), `alchemy_atalanta_emblems_50` (`50` emblems with authentic 1618 Latin & German mottos, complete 6-line Latin elegiac epigrams, and 3-voice canon fugues), and `diagram_type="atalanta_fugue_emblem"` (`alchemy:atalanta_emblem:01..50`) across SVG, Stroke-IR, DXF/PDF, KiCad PCB, and watertight 3D `.stl`.
- **Zero-External-URL SQLite-WASM 68-Table Workbench & 45-Tool MCP 2026 Server**: Vendored MIT `sql.js@1.13.0` (`assets/wasm/`, `711,505` B `<= 1.2 MiB`), upgraded `build_static_inspector.py` to a dual-tab `205`-file offline workbench (+ `--bundle-wasm-db` `207`-file GitHub Pages build), expanded MCP 2026 server to **45 tools** (`28` `readOnlyHint=True` + `17` `readOnlyHint=False`), **68 SQLite core tables**, **31 primary witnesses**, **49 Draft 2020-12 JSON Schemas**, and **65 end-to-end tests**; standardized `< 5 MB` `source.tar.xz` (`git archive | xz -9e`).

## [v5.3.0 / 2.3.0] - 2026-12-30 (Wave 6C: Complete 64-Verse Sefer Yetzirah & 3-Topology Tree of Life, Dual-Book Key of Solomon 18+23 Chapters & Gollancz 1914 Collation, and 400-Entity Watchtower Dual-Lineage + Loagaeth 49 + 91 Governor Ptolemaic Geography)

- **Classical Kabbalah**: Expanded `kabbalah_sefer_yetzirah_verses` to all 64 Mishnayot across Chapters 1–6 with content-aligned Kalisch 1877 Public Domain English & `kabbalah_sy_fts`; added `kabbalah_sephiroth_10` (10 rows) and `kabbalah_tree_paths_22` (22 rows across Gra, Ari/Lurianic, and Kircher 1652 topologies) with SVG, Stroke-IR, and 2D/KiCad PCB/3D watertight STL fabrication; upgraded `build_hebrew_gematria.py` with `siduri`, `kidmi`, `perati`, `aiq_beker`, 4-world `milui` (`72/63/45/52`), and real-time 42-Letter Name derivation from *Ana BeKoach*.
- **Key of Solomon**: Completed Book I (`solomon_book1_chapters`, 18 chapters + WLC FKs) and Book II (`solomon_book2_rituals`, 23 chapters + WLC FKs), and collated 60 multi-manuscript & Gollancz 1914 *Sepher Maphteah Shelomo* pentacle variants (`solomon_manuscript_variants`, 44/44 pentacles covered).
- **John Dee Enochian**: Hardened `extract_watchtower_hierarchy.py` (4-tier DB path resolution, offline `run_self_test`, strict 1584 manuscript vs. post-1888 Golden Dawn isolation), materialized `enochian_watchtower_hierarchy` (400 entities), cataloged `enochian_loagaeth_leaves` (49 leaves of BL Sloane MS 3189), and mapped `enochian_governor_geography_91` (91 Ptolemaic/angelic chorographic companion records).
- **MCP 2026 Expansion**: Expanded to **41 tools** (`24` `readOnlyHint=True` + `17` `readOnlyHint=False`), **60 SQLite core tables**, **27 primary witnesses**, and **41 Draft 2020-12 JSON Schemas**.

## [v5.2.0 / 2.2.0] - 2026-12-30 (Wave 6B: Homeromanteion 216, PGM/Suppl.Mag. & Coptic Isolation, 77 Rune Poems, 1,730 3-Era Inscriptions & Stungnar Rúnir)

- **PGM & Coptic Deepening (`50 -> 52` Core Tables, `20 -> 23` Witnesses)**: Added 216-throw *Homeromanteion* (`pgm_homeromanteion_216`: 207 Monro-Allen Greek hexameters + verbatim Samuel Butler 1898/1900 PD translations, 9 honest `papyrus_lacuna`, `ΑΘΗΝΑ` acrostic, 30-day `PGM VII.155-167` *Hemerologion*), expanded `pgm_papyri_texts` (`44 -> 168`, incl. 44 *Supplementum Magicum* I–II units), and added single-table ODbL-isolated `pgm_coptic_magical_texts` (`60` texts across 5 Coptic dialects + `pgm_coptic_fts`).
- **Old Norse Runic Deepening**: Added 9th-century *Abecedarium Nordmannicum* (`61 -> 77` rune poem stanzas, Codex Sangallensis 878 p. 321 / Dickins 1915 p. 34), expanded 3-era attested inscriptions (`150 -> 1,730` rows, `1,644` WGS84 coordinates), added 8 Medieval Dotted Runes (*Stungnar Rúnir*, `RUNIC_DUCTUS` `50 -> 58` glyphs with `stung_dot` Stroke-IR), `medieval_futhork`, and `distinguish_nasal_ass`.
- **38-Tool MCP 2026 & Fabrication**: Added Tool #37 `consult_pgm_homeromanteion` (`readOnlyHint=True`) & Tool #38 `render_homeromanteion_oracle_svg` (`readOnlyHint=False`), upgraded Tools #1, #12, #20, #21, #24, #25, #32, and wired `pgm:homeromanteion:1_1_1..6_6_6` across 2D DXF/PDF, KiCad ENIG PCB/Gerber, and 3D watertight binary STL.

## [v5.1.0] / Python Package `2.1.0` — 2026-12-30 (Wave 6A: De-AGPL-3.0 MIT Ephemeris, Classical Electional Completeness & 9-Tradition 2D/PCB/3D Fabrication Parity)
- **De-AGPL-3.0 Ephemeris Architecture (`pyproject.toml`, `LICENSE-DATA.md`, `mcp_server/electional_engine.py`)**:
  - Replaced core runtime dependency `pyswisseph` (`AGPL-3.0`) with pure-Python `astronomy-engine>=2.1.19` (`MIT`, zero external ephemeris files, `< 0.011°` max 7-planet difference across 1582–2026 epochs); default installs (`pip install hermetic-canon-db` and `pip install "hermetic-canon-db[fabrication]"`) now carry **zero** `AGPL-3.0` dependencies.
  - Added multi-backend dispatcher (`auto`, `astronomy_engine`, `skyfield_jpl` via `HERMETIC_JPL_BSP_PATH`, and strictly opt-in `swisseph` isolated under `[project.optional-dependencies]` `swisseph`; `auto` never loads `swisseph`).
- **Complete Classical Astrological & Behenian Fixed-Star Electional Suite (`mcp_server/electional_engine.py`, Tools #3, #4, #18)**:
  - Implemented 3 classical house systems: `whole_sign`, `alcabitius` (semi-arc trisection), and `regiomontanus` (celestial equator trisection through N/S horizon points, `< 0.0001°` cusp precision) with `|lat| > 66.5°` polar guard on quadrant systems.
  - Implemented full 5-level Essential Dignities (`domicile` +5, `exaltation` +4, sect-aware Dorothean `triplicity` +3, Egyptian `terms` +2 summing `57+79+66+82+76 == 360°`, Chaldean `face` +1 verified 36/36 against `picatrix_decans`; `detriment` -5, `fall` -4), strict classical `is_peregrine`, 5-hyleg `almuten_summary` (Sun, Moon, ASC, Lot of Fortune, prenatal Syzygy), sect-reversed `arabic_lots` (Fortune & Spirit), and Cancer–Capricorn `antiscia` / `contra_antiscia`.
  - Upgraded 15 Behenian fixed stars with `angle_mode` (`ecliptic_longitude`, `true_mundane_horizon`, `either`), true mundane altitude/azimuth, diurnal classification (`rises_and_sets`, `circumpolar_never_sets`, `never_rises`), 4 diurnal angle crossings, *arcus visionis* `heliacal_visibility`, and 7-planet mundane `active_parans` / `diurnal_day_parans`.
- **All-9-Tradition 2D + Double-Sided ENIG PCB + Watertight 3D STL Fabrication Parity (Tools #13, #35, #36)**:
  - Expanded `mcp_server/engines/export_fabrication.py` (Tool #13) from 2 traditions to all **9 traditions / 100 standard `entity_id`s** (+ aliases), adding `board_shape` (`auto` / `circle` / `rounded_rect`), `corner_radius_mm`, aspect-ratio preservation, C1-tangent top bail lug for both circular and rectangular plates, and `seal_only=True` pure Kamea seal mode in `mcp_server/agrippa_kamea_renderer.py`.
  - Added `mcp_server/engines/export_kicad_pcb.py` + `scripts/export_kicad_pcb.py` and Tool #35 (`export_kicad_pcb_talisman`): KiCad 7/8/9 native `(kicad_pcb (version 20221018) ...)` centered at `(148.5, 105.0)` mm, `B.*` horizontal mirror, `Edge.Cuts`, NPTH bail hole (`>= 0.40 mm` copper clearance), 3 surface-finish presets (`enig_exposed_gold`, `solder_mask_relief`, `silkscreen_art`), Shapely even-odd hole-preserving CDT `(gr_poly ...)` (zero solid-filled letter holes), and fab-ready RS-274X (`%LPD*%`/`%LPC*%`) + Excellon `<slug>_gerbers.zip`.
  - Added `mcp_server/engines/export_stl_3d.py` + `scripts/export_stl_3d.py` and Tool #36 (`export_3d_talisman_stl`): 3 physical artifact modes (`relief_talisman` single/duplex + rim bezel + bail hole, `intaglio_mold`, and `wax_seal_stamp` default 30mm / 5.0mm base / 0.9mm intaglio + automatic $X \mapsto -X$ mirror + optional back handle boss), planar-arrangement two-pointer incident-Z wall stitching, and mandatory `verify_watertight_2manifold_stl()` (`open_boundary_edges == 0`, `non_manifold_edges == 0`, `degenerate_faces == 0`, `signed_volume_mm3 > 0`).
  - Expanded MCP 2026 matrix to **36 Tools** (`20` read-only + `16` confined writers) and test suite to **49 tests**.

## [v5.0.0] / Python Package `2.0.0` — 2026-12-29 (Release Candidate: 9 Traditions, 50 Core Tables & MCP 2026 Full-Stack Upgrade)
- **Milestone Summary (Wave 5A + 5B + 5C + 5D Consolidated)**:
  - **9 Verified Traditions / 50 Core SQLite Tables / 20 Primary Witnesses (`9/9 verified_canon`)**: Agrippa 1533 (4), Dee Enochian 1580s (14), Clavicula Salomonis 1889 (4), Picatrix Latin MS (3), Old Norse Runic (3), Classical Kabbalah *Sefer Yetzirah* (4), Medieval Geomancy (3), Renaissance Alchemy (4), Greek Magical Papyri PGM (4), and Shared/WLC Biblical Substrate (7).
  - **8 Single-Line *Ductus* Centerline Sublibraries & 7 Frozen Visual Baselines (87 Outlined SVGs)**: Runes (50), Hebrew STAM (27), Hershey 1967 (88), Mathers Plate XV (66), RTL Enochian (21), Geomancy (16), Classical Alchemy (123), and Greek Epigraphic Capitals/Numerals (27) + Attested PGM Ring-Tipped *Charakteres* (24), plus the **100-Plate / 202-File Offline Provenance & Ritual Ductus Inspector** (`dist/inspector/`).
- **Wave 5D (D1 — MCP 2026 Full-Stack Upgrade) & Stage 0 Hardening**:
  - **34/34 `ToolAnnotations` (`TOOL_ANNOTATIONS`)**: Explicit 5-field MCP annotations across all 34 tools (`20` read-only / computation tools with `readOnlyHint=True`, `14` confined artifact-writing tools with `readOnlyHint=False`, all `destructiveHint=False, idempotentHint=True, openWorldHint=False`), plus Tool #33 (`compute_greek_isopsephy_and_schema`) optional `target_isopsephy` reverse lookup.
  - **SEP-1865 Zero-CDN MCP Apps (`mcp_server/mcp_apps_ui.py`, `text/html;profile=mcp-app`)**: Registered 3 offline interactive HTML apps (`ui://hermetic/ductus-player.html` with `#__dp_nib_layer__`, `ui://hermetic/geomancy-chart.html`, `ui://hermetic/cosmic-wheels.html` -> **7 MCP Resources total**) and wired `_meta.ui` + locked zero-domain CSP on Tools #24, #25, #27, #29, and #33.
  - **Dual-Mode Transport & XDG `--fetch-db` Bootstrap**: Upgraded `hermetic-canon-mcp` CLI with `--transport {stdio,streamable-http}`, `--host 127.0.0.1`, `--port`, `--stateless`, `--fetch-db` (`--db-url`, `--expected-sha256`, LZMA stream SHA-256 + `PRAGMA integrity_check == ok` atomic swap), `--print-db-path`, `--version`, and 4-tier `CANON_DB_PATH` resolution.
  - **MCP Registry & Unified CI Suite**: Added root `server.json` (`io.github.deepseekmaid/hermetic-canon-db`) + `schema/mcp_registry_server.schema.json`, `README.md` ownership marker, and unified `pytest -v tests/` across `canon-ci.yml` and `release.yml`.

## [v5.0.0-beta.1] / Python Package `2.0.0b1` — 2026-12-29 (Wave 5C & Stage 0 P2 Polish)
- **Stage 0 P2 Polish**:
  - Raised Tool #30 (`query_alchemy_lexicon_and_symbols`) `limit` ceiling from `100` to `200` (allowing single-call retrieval of all 123 symbols) and added strict 8-value `Literal` + runtime validation on `category`.
  - Stripped residual TEI `>` prefix from 3 Sommerhoff 1701 headwords in `scripts/ingest_alchemy_dictionaries.py` (`0` `headword LIKE '>%'` rows verified).
  - Synchronized `CITATION.cff`, `LICENSE-DATA.md`, `README.md`, `README_zh.md`, `docs/ARCHITECTURE.md`, and `mcp_server/semantic_compiler.py`.
- **Tradition #9 — Greek & Graeco-Egyptian Magical Papyri (`pgm_ancient_papyri`)**:
  - Registered `CC-BY-3.0` in `schema/source_witness.schema.json` and `scripts/audit_and_build_sqlite.py`, adding primary witnesses `idp_dclp_pgm_epidoc` (`papyri/idp.data` DCLP EpiDoc XML, `CC-BY-3.0`) and `kenyon_1893_british_museum_papyri` (F. G. Kenyon 1893 British Museum Vol. I, `PD`) — **20 witnesses total**, strictly **0** Hans Dieter Betz (1986) copyrighted translations and **0** Non-Commercial (`NC`) datasets.
  - Added 4 core tables + 1 FTS5 virtual table (**50 core tables total**): `pgm_papyri_texts` (44 verified spells + `pgm_papyri_fts`), `pgm_voces_magicae` (48 formulas with zero-mental-math Milesian Isopsephy: `ΑΒΡΑΣΑΞ = ΜΕΙΘΡΑΣ = 365`, `ΙΑΩ = 811`, `ΑΒΛΑΝΑΘΑΝΑΛΒΑ = 179` palindrome, 59-letter solar palindrome `= 6230`), `pgm_schemata_templates` (14 visual formations), and `pgm_charakteres_catalog` (24 attested ring-tipped signs).
  - Added `mcp_server/greek_isopsephy.py` (24 classical capitals + archaic numerals `Ϛ=6, Ϙ=90, Ϡ=900` + 5 *Schēmata* generators) and 8th single-line *Ductus* sublibrary `mcp_server/engines/pgm_greek_ductus.py` (`GREEK_27_DUCTUS` 27/27 + `PGM_CHARAKTERES_DUCTUS` 24/24 + `layout_ouroboros_ring`).
  - Added deterministic PGM SVG + Stroke-IR renderer `mcp_server/engines/render_pgm_svg.py` (`12` standard plates in `dist/svg_pgm/` + `custom_schema`, 7th visual baseline `dist/visual_baselines/pgm_manifest_sha256.json` 12/12 green, zero changes to the 6-font manifest).
- **100-Plate Offline Provenance & Ritual Ductus Inspector (`202` files) & 34-Tool MCP Server**:
  - Expanded `scripts/build_static_inspector.py` from 69 plates (`140` files) to **100 plates across all 9 traditions (`202` files: 100 `.strokes.json` + 100 `.strokes.js` + `manifest_sha256.json` + `index.html`)** with complete 9-tradition `_make_bibtex()` coverage and zero drift on frozen SVG directories.
  - Expanded `mcp_server/semantic_compiler.py` (`v5.0.0-beta.1`), Tool #2, and Tool #24/#25 (+ `export_gcode=True`) to all **9 traditions**, and expanded MCP Server from 31 to **34 Tools** (adding Tool #32 `query_pgm_papyri_and_charakteres`, Tool #33 `compute_greek_isopsephy_and_schema`, and Tool #34 `render_pgm_diagram_svg`).
  - Added `--require-wave5c-deepening` certification gate and 4 new test suites (**42 tests total**).

## [v5.0.0-alpha.2] / Python Package `2.0.0a2` — 2026-12-29 (Wave 5B)
- **Tradition #8 — Renaissance Alchemy (`renaissance_alchemy`)**:
  - Ingested authentic TEI-XML primary lexica: Martin Ruland *Lexicon Alchemiae* (1612, 3,164 entries, CC-BY-4.0) and Johann Christoph Sommerhoff *Lexicon Pharmaceutico-Chymicum* (1701, 17,410 entries, CC-BY-4.0) -> 20,574 entries + `alchemy_lexicon_fts` FTS5 index.
  - Added 7th single-stroke *Ductus* sublibrary `mcp_server/engines/alchemical_ductus_123.py` (123 classical alchemical symbols: 7 planetary metals + `U+1F700..U+1F773`, zero modern dwarf planets `>= U+1F774`, UTC L2/23-069R3 revisions) and deterministic SVG + Stroke-IR renderer `mcp_server/engines/render_alchemy_svg.py` (`seven_metals_tria_prima`, `symbols_123_table`, `symbol_plate`, zero `<text>` when outlined, zero changes to the 6-font manifest).
  - Added `alchemy_operations_12` (George Ripley 1591 Twelve Gates + Ruland excerpts, anti-template & anti-psychologization gated) and `alchemy_emlap_catalog` (100 early modern Latin alchemical prints from CCS-ZCU/EMLAP, Zenodo 14765294, strictly isolated to a single table under CC-BY-SA-4.0).
  - Upgraded `mcp_server/semantic_compiler.py` (`v5.0.0-alpha.2`) and Tool #2/#24/#25 to all **8 traditions / 46 core tables**, and expanded MCP Server to **31 Tools** (adding Tool #30 `query_alchemy_lexicon_and_symbols` and Tool #31 `render_alchemy_diagram_svg`).
  - Added `--require-wave5b-deepening` certification gate and 3 new test suites (39 tests total, including adversarial red-team alchemy regression tests); zero drift on all prior frozen assets.

## [v5.0.0-alpha.1] / Python Package `2.0.0a1` — 2026-12-17 (Wave 5A)

### Added
- **Tradition #6 — Classical Kabbalah (`kabbalah_sefer_yetzirah`)**:
  - 4 new read-only SQLite core tables (`kabbalah_sefer_yetzirah_verses` + `kabbalah_sy_fts`, `kabbalah_letter_correspondences`, `kabbalah_shem_72_names`, `kabbalah_231_gates`) with 32 multi-recension *Sefer Yetzirah* verses (Short/Long/Gra + Westcott 1887 PD), 22 Hebrew letter correspondences (explicit Gra/Saadia/Short divergences), 72 Shem HaMephorash boustrophedon triplets derived live from WLC `Exod.14.19-21` (strictly separated from 5-letter *Sefer Raziel* 1701 / Kircher angelic suffixes), and 231 Gates ($\binom{22}{2}$).
  - Extended `mcp_server/engines/build_hebrew_gematria.py` with `compute_hebrew_temurah` (`atbash`/`albam`/`avgad`/`wheel_22`) and `derive_shem_72_from_wlc`.
  - Deterministic SVG & Stroke-IR renderer `mcp_server/engines/render_kabbalah_svg.py` (`231_gates_k22` with 231 `gate_chord` strokes, `shem_72_wheel`) + 2/2 Visual QA baseline (`dist/visual_baselines/kabbalah_manifest_sha256.json`).
- **Tradition #7 — Medieval & Renaissance Geomancy (`medieval_geomancy`)**:
  - 3 new read-only SQLite core tables (`geomancy_figures_16`, `geomancy_house_significations`, `geomancy_figure_in_house_rules`) covering 16 figures (8 even judge figures, explicit **Pseudo-Agrippa** 1655 attribution), 12 houses + 4 court positions, and 192 unique non-templated judgment rules.
  - Deterministic $\mathbb{F}_2^4$ Shield & House Chart engine `mcp_server/geomancy_engine.py` (dual `traditional_cattan` / `agrippa_angular` mappings, 4 Modes of Perfection, *Via Puncti*, *Company of Houses*, Cattan House-1 warnings, and mathematical Judge even-parity invariant).
  - 6th single-line *Ductus* sub-library `GEOMANCY_16_DUCTUS` in `mcp_server/engines/ductus_glyphs.py` and renderer `mcp_server/engines/render_geomancy_svg.py` (`shield_chart`, `house_chart`, `figures_16_reference`) + 2/2 Visual QA baseline (`dist/visual_baselines/geomancy_manifest_sha256.json`).
- **7-Tradition Semantic Compiler & 29-Tool MCP Server**:
  - Upgraded `mcp_server/semantic_compiler.py` (`v5.0.0-alpha.1`) and Tool #24/#25 to all 7 traditions (42 core SQLite tables total, zero drift on existing 35 tables and 250 frozen assets).
  - Added Tools #26–#29 (`query_kabbalah_sefer_yetzirah`, `derive_kabbalah_shem_72_and_temurah`, `lookup_geomancy_canon`, `cast_geomancy_chart`).

## [v4.0.3] (1.0.3) - 2026-12-15

### Added & Fixed
- **Single-Package Wheel Architecture (P2-1, NEW-4)**: Bundled all 15 runtime core engines under `mcp_server/engines/` with packaged `mcp_server/schemas/ritual_stroke_program.schema.json` and `importlib.resources` / `HERMETIC_FONT_DIR` fallback; retained thin compatibility wrappers in `scripts/` without polluting `site-packages/scripts/`.
- **Coaxial Stave Honesty Gate & Runic Engine Refactor (P0-1, P1-5, P1-6, P1-7, P2-5)**: Enforced `ductus_provenance == "traditional_algorithmic"` for `coaxial_stave` in `validate_stroke_program()` and `old_norse_runic_renderer.py`; excluded Rundata `^` horizontal ligature parallels from `coaxial_stave`; unified Tool #21 default `ligature_mode` to `"historical_ligature"`; eliminated X/Y aspect-ratio distortion via single-source IR geometry; tightened footer clipping to 48 chars; replaced forced mirroring in `historical_ligature` with collision-aware unmirrored pairing.
- **25-Tool MCP Hardening, Lazy Fabrication Import & Full Docstrings (P1-1..P1-4, NEW-1, NEW-2)**: Upgraded all 25 MCP tools to `StrictBool`/`StrictInt` + finite-float guards; fixed FTS5 sanitization & `limit` bounds in `query_enochian_keys_and_lexicon`; lazy-loaded `export_fabrication` so core MCP runs without `[fabrication]`; completed 25/25 tool docstrings.
- **Fabrication & CI Hardening (P2-2, P2-3, P2-4, NEW-3)**: Silenced `ezdxf` stderr logs (`logging.ERROR`), added slug path-traversal & `is_relative_to()` guards in `export_single_stroke_fabrication()`, enabled scoped `DeprecationWarning` errors for repo modules in `pyproject.toml`, removed dead `workflow_dispatch` from `release.yml`, and aligned repository metadata to `v4.0.3 (1.0.3)`.

## [v4.0.2-fix] (1.0.2.post1) — 2026-12-15

### Fixed

- **严格校验两个笔画编译开关**：`compile_ritual_stroke_program` 在 MCP 入口使用 `StrictBool` 校验 `write_ir_json` 和 `include_full_program`，不再将字符串或数字当作布尔值。原默认值、工具声明及其他参数行为不变。
- **真实 MCP 协议回归**：验证非法类型被拒且不写文件，合法布尔值仍正常生效；同时验证无关整数参数继续接受 `1.0`。
- **门面引用对齐**：修正 `README.md`、`README_zh.md` 中残留的 BibTeX `4.0.0-alpha.1` 版本号，并同步 `CITATION.cff` 至 `4.0.2-fix`（2026-12-15）。

## [v4.0.2] (1.0.2) — 2026-12-14

### Fixed

- P2-1：自动识别和显式模式统一拒绝跨体系混传（含残缺的 Agrippa 参数和空卢恩列表），两个输出开关只接受布尔值。
- P2-2：六个模块及语义编译器返回的版本统一至 v4.0.2，双语首页同步 25 个工具和 Wave 4A/4B/4C。

### 修复与加固
- **离线图鉴真神之印 Ghost 底图 1:1 对齐与动态笔尖指示器（`scripts/build_static_inspector.py`）**：在 `buildDuctusStageSvg()` 中检测原图 `viewBox` 宽度大于单线 IR 画布且高度一致（如真神之印 `1640×1160` 对齐 `1160×1160`）时，精确裁剪 Ghost 内嵌 `<svg>` 为 `0 0 ${cw} ${ch}`（`overflow="hidden"`），消除 70.7% 缩放错位；新增 `#__dp_nib_layer__`（朱砂红笔尖圆点 `#__dp_nib_dot__` + 切向微型方向箭头 `#__dp_nib_arrow__`），保持零外部 CDN 与双协议离线兼容。
- **修复 GitHub Release 漏打包 `dist/inspector/strokes/` 分片（`.github/workflows/release.yml`）**：以 Python 标准库 `zipfile` 将完整 `dist/inspector/` 打包为 `${prefix}-inspector.zip`（唯一顶层目录 `hermetic-canon-db-inspector/`，含 `index.html` + 139 个分片 = 140 文件）并做 `zipfile -t` 与 140 文件断言；同步补齐 `render_ductus_animation.py --self-test` 与 `semantic_compiler.py --self-test`。
- **全量反回归门禁扩展至 30/30 PASSED**：新增 `test_v4_0_2_inspector_ghost_nib_and_release_workflow_audit()`（覆盖 `release.yml`/`pages.yml` 静态审计、Ghost 裁剪与笔尖元素校验、以及 `dist/inspector/strokes/` 全部 69/69 标准 IR 全量 Schema 校验）。

## [v4.0.1] (1.0.1) 跨模块联调收口修复（4 项 P1 断链清零）

### 修复与强化
- **P1-1（语义编译器 → Tool #24/#25 零断链契约）**：`compile_ritual_stroke_program` 与 `render_ritual_ductus_svg` 正式支持标准规范 `tradition` 参数（兼容旧别名 `tradition_mode` 并拦截冲突），`dee_enochian_1580s` 同时兼容 `enochian:sigillum_dei` 与 `enochian:sigillum_dei_aemeth`，输出文件名统一为 `*.strokes.json`。
- **P1-2（古诺尔斯 `render_mode` 枚举统一）**：Tool #24/#25 的 `render_mode` 枚举对齐 `old_norse_runic_renderer.py` 的 `Literal["inscription", "historical_ligature", "coaxial_stave"]`。
- **P1-3（Tool #25 单线保序制造集成）**：`render_ritual_ductus_svg` 新增 `export_gcode`、`target_width_mm`（含 `bool` 拦截与 `[20, 300]` 范围守卫）、`machine_profile` 与 `back_orientation`，开启 `export_gcode=True` 时一键输出单线保序 DXF / G-code / HPGL 及反向审计 JSON。
- **P1-4（图鉴 69 份标准 IR 分片与 CLI 一致性）**：`dist/inspector/strokes/<slug>.strokes.json` 全面回归未经篡改的标准 `Ritual Stroke Program IR`（69/69 全量通过 `validate_stroke_program()`），离线回放器于浏览器内存即时展平 `phases[].units[].strokes[]`；`export_fabrication.py --fabrication-mode single_stroke_ritual` 同时支持 `--strokes-json` 与 `--entity-id` 现场自动编译；同步修正 `使用说明_USAGE.md` 的 `--strokes-json` / `--out-svg` 参数。
- **端到端测试扩展至 29/29 PASSED**，全部冻结视觉基线与 35 张核心表保持 100% 字节级零漂移。

## [v4.0.0] (1.0.0) Wave 4C 终极收官：跨五大体系语义编译器、逐笔动画 SVG、69 分片双协议笔顺回放器与 25 工具 MCP Server

### 新增与升级
- **跨五大体系原典语义编译器（`mcp_server/semantic_compiler.py`）**：只读 SQLite 接入，`Picatrix` 二十八宿禁忌（`prohibited_purposes_json`）硬否决、`Agrippa` 行星智能体（`intelligence`）与灵体（`spirit`）显式分离、`Solomon` 44 护符与 WLC 辅音希伯来经文/Book II 仪轨联查、`Enochian` 七王论/48 钥/91 总督/真神之印双序、以及 `Old Norse` Zoëga + 卢恩诗/铭文联查（严格限定 *Hávamál* 144 四刻符阶段，零 `blóta`/`sóa` 混入），并无缝接入 `plan_ritual_from_intent(entity_role_preference=...)`。
- **逐笔书写动画 SVG 渲染器（`scripts/render_ductus_animation.py`）**：纯 Python 标准库、零外链、按真实几何弧长恒速时间轴生成 CSS `@keyframes hermeticStrokeDraw` + `pathLength="100"` 动画 SVG，高笔画印章（>120 笔）自动徽章抽稀，含方向箭头与 NaN/Inf/bool 参数护栏。
- **69 枚离线图鉴分片式“仪轨笔顺回放器”（`scripts/build_static_inspector.py`）**：生成 `dist/inspector/strokes/` 共 139 个确定性文件（69 对 `.strokes.json` / `.strokes.js` + `manifest_sha256.json`），零 CDN 外部依赖，双协议兼容 `file://`（JSONP `<script>`）与 `http://`（`fetch()` + 回退），支持 Play/Pause/Reset/Prev/Next/进度条/倍速/底图重影与实时抽屉同步。
- **MCP Server 扩展至 25 Tools（`mcp_server/server.py`）**：新增 Tool #24 `compile_ritual_stroke_program` 与 Tool #25 `render_ritual_ductus_svg`，严格单体系隔离与哈希隔离输出文件名。
- **Wave 4B 前置收口（Phase 0）**：新增 2 项 G-code 非法快速空移（`plotter_pen` 删 `G0 Z5.000`、`laser_single_line` 删 `M5`）防回归测试；收紧 `.tar.xz` 打包过滤清单；全量刷新 `docs/ARCHITECTURE.md` 与 `使用说明_USAGE.md`。
- **冻结基线与原典数据零漂移**：35 张核心表、228 枚冻结 SVG、3 份视觉基线 JSON、Apache-2.0 + PEP 639 元数据 100% 字节级保持不变；端到端测试套件扩展至 **28/28 PASSED**。

## [v4.0.0-beta.1] (0.12.0) Wave 4B：全体系单线仪轨笔序 IR 与保序制造闭环（所罗门 44 / 真神之印双序 / 贝赫尼 15 / 七王论 9）

### Added

- **Wave 4A 前置收口（Pre-1..Pre-4）**：`scripts/ductus_glyphs.py` 新增 `_validate_positive_finite()` 参数护栏、*Mukaf Gvil* `letter_spacing_factor < 0.70` 硬拒与希伯来分隔符单线字形（`·`/`✦`）；`mcp_server/old_norse_runic_renderer.py` 统一 `historical_ligature` 模式下的 `preserve_repeats` 去重/保重语义；补齐三项单线 G-code 篡改反向审计门禁。
- **单线 *Ductus* 字库扩充与圆弧笔序**：
  - `scripts/mystic_alphabets_plate15.py` 与 `scripts/ductus_glyphs.py` 实现 66 枚几何唯一 Plate XV 秘字单线（骨架 `mystic_stroke` 严格先于四段贝塞尔 `ringlet`，RTL，`traditional_algorithmic`）；
  - 新增 21 枚几何唯一以诺字母单线（核自 BL Sloane MS 3188 fol. 64 / 1583-03-26，默认严格 RTL，`primary_manuscript_explicit`，零黄金黎明拟音污染）；
  - Hershey 单线字库扩充至 88 枚（补齐 `&`/`|`/`·`/`—`）；
  - 新增 `layout_hebrew_stam_arc()`（逆时针逻辑 RTL + 自动适配 + *Mukaf Gvil* 守卫）与 `layout_single_stroke_latin_arc()`（顺时针），`scripts/ritual_stroke_ir.py` 新增 `arc_center` 与 2D 叉积 CW/CCW 方向校验，`scripts/svg_text_outliner.py` 新增向后兼容的 `logical_emission_order: bool = False`。
- **四大体系全量单线仪轨笔画序 IR 与保序制造**：
  - **所罗门 44 枚护符（`scripts/render_solomon_pentacle.py`）**：`compile_solomon_stroke_program()` 全覆盖 6 大几何原语与 33 经文/8 天使名（CCW RTL STAM）/3 拉丁环文（CW Hershey），串联 `solomon_book2_rituals` 仪式注记；
  - **约翰·迪伊真神之印（`scripts/render_sigillum_dei_svg.py`）**：`compile_sigillum_stroke_program()` 覆盖正面完整 9 层（含 `{7/2}` *Filiae Lucis* 精确 `+2` 步序 `I→Ih→Ilr→Dmal→Heeoa→Beigia→Stimcul` 与外七边形 49 格 7 大天使列流）+ 背面 `AGLA` 五重十字，支持 `physical_fabrication_order` 与 `manuscript_dictation_order`（1582-03-10 背面 `AGLA` 置 Phase 1）双序模式；
  - **15 颗贝赫尼恒星（`scripts/render_behenian_star_svg.py`）**：`compile_behenian_stroke_program()` 严格引用 *De Quindecim Stellis* / Agrippa Book I.32 & II.47, LII，零 Picatrix 祷文混入；
  - **9 枚七王论圣器（`scripts/render_heptarchia_svg.py`）**：`compile_heptarchia_stroke_program()` 关联 `enochian_heptarchia_bonorum` 七王/七王子/42 执事层级。
- **MCP 向后兼容参数与 26 项端到端门禁**：`render_solomon_pentacle_svg`、`query_and_render_enochian`（仅 `mode="sigillum_dei_aemeth"` 支持 `emit_stroke_ir`/`order_mode`）、`render_behenian_star_sigil_svg`、`query_and_render_heptarchia` 接入 `emit_stroke_ir: bool = False`，保持 `ALL_TOOLS == 23`；`scripts/export_fabrication.py --self-test` 扩展所罗门与真神之印单线制造自检；`tests/test_end_to_end_pipeline.py` 新增 2 项 Wave 4B 测试（总计 26 项端到端测试）。

## [v4.0.0-alpha.1] (0.11.0) Wave 4A：统一仪轨笔画序 IR、三套单线中心线 Ductus 字库与保序制造管线

### Added

- **统一仪轨笔画序中间表示（Ritual Stroke Program IR）**：新增 `schema/ritual_stroke_program.schema.json`（Draft 2020-12）与 `scripts/ritual_stroke_ir.py`（`validate_stroke_program()` 硬门禁 + `render_stroke_program_preview_svg()` 静态笔序可视化预览 + `--self-test`），统一建模 `phases` / `strokes` / `seq_id` / `ductus_provenance` / `semantic_annotations` 与 `fabrication_hints`。
- **三套纯 Python 开源单线中心线 *Ductus* 字库（`scripts/ductus_glyphs.py`，零 `uharfbuzz` 依赖）**：
  - 50 枚卢恩单线字库（24 枚老弗萨克 + 16 枚长枝 + 16 枚短枝共 49 独特卢恩 + `᛬`，主干严格自上而下 `y2 > y1`，支持 `converging_downcut` / `outward_branch` 双笔顺与 `mirror_x` 镜像反转）；
  - 27 枚希伯来 STAM（*Ktav Ashuri*）正统书写单线字库（水平自左向右 `x2 > x1`、垂直自上而下 `y2 > y1`、右向左 *Kesidran* 逐字序列与 *Mukaf Gvil* 净空守卫）；
  - Hershey 1967 公有领域单线拉丁/希腊（含 `ω`/`Ω`/`Æ`/`æ`）/数字/标点字库（84 字形，用于刻槽标号、注记与外框字轨）。
- **语义驱动古诺尔斯卢恩与合体卢恩引擎（`mcp_server/old_norse_runic_renderer.py`）**：串联 `old_norse_lexicon` + `old_norse_rune_poems` + `old_norse_runic_inscriptions` 三表语义闭环，支持 `historical_ligature`（历史邻接连写）与 `coaxial_stave`（同轴合体）双模式、*Hávamál* 144 前四刻符动作（严格限定 `ráða`/`rísta`/`fá`/`freista`，严禁 `blóta`/`sóa`）、`preserve_repeats` 与 `writing_direction`（`ltr`/`rtl`/`boustrophedon` 牛耕式反转）。
- **阿格里帕幻方多阶避让弧笔序引擎（`mcp_server/agrippa_kamea_renderer.py`）**：新增 `compile_agrippa_stroke_program()`，对重边 `m_total >= 2` 生成对称法向偏移二次贝塞尔避让弧，对相邻同格 `a == b` 生成泪滴自环，结合 `agrippa_divine_scales` 填入语义注记，并严格诚实标注 `hermetic_kamea_path` 与 `agrippa_ringlet` 为 `traditional_algorithmic`（绝不伪造 `primary_manuscript_explicit`）；同步修正 `render_agrippa_kamea()` SVG DOM 顺序与可选希伯来 STAM RTL 题头单线。
- **严格保序单线制造导出管线（`scripts/export_fabrication.py`）**：新增 `export_single_stroke_fabrication()` 与 `verify_gcode_against_ir()` 反向状态机审计器，支持 `--fabrication-mode single_stroke_ritual` 导出严格按 `seq_id` 保序（零 TSP 重排）的 `AC1024` 单线 DXF（`STROKE_ORDER` + `REGISTRATION`，0 `TEXT`）、三机种 G-code（`plotter_pen` / `laser_single_line` / `cnc_vcarve`）、HPGL（`40 units/mm`）与 `.fab.audit.json`。
- **MCP 向后兼容参数与双新增防回归测试**：`render_agrippa_kamea_svg`、`render_old_norse_runic_svg`、`render_bindrune_svg` 新增可选参数并保持 `ALL_TOOLS == 23`；`tests/test_end_to_end_pipeline.py` 新增 `test_v4_0_alpha1_ductus_glyphs_and_ir_invariants` 与 `test_v4_0_alpha1_semantic_runes_agrippa_and_gcode`（总计 24 项端到端测试）。

## [v3.8.2] (0.10.2) 真神之印全套见证参数化复刻与双面实体制造升级

### Added

- **Apache-2.0 for code** (`LICENSE`, verbatim upstream text) with the explicit patent grant of §3 and a 8-line `NOTICE`.
- **`LICENSE-DATA.md`**: per-directory licence map for the corpora, the scoped ODbL-1.0 boundary on `old_norse_runic_inscriptions`, the SIL OFL-1.1 font bundle, and the external dependency notice (`pyswisseph` AGPL-3.0 / commercial, `uharfbuzz` Apache-2.0, nothing vendored).
- **PEP 639 metadata**: `license = "Apache-2.0"`, `license-files`, `[project.scripts] hermetic-canon-mcp = "mcp_server.server:main"`, `[project.urls]`, authors/keywords, and no deprecated `License ::` classifiers.
- `docs/ARCHITECTURE.md`, `CONTRIBUTING.md` (Apache §5 contribution terms, source-admission rules, anti-contamination policy), `SECURITY.md`, `CITATION.cff`, bug/errata issue templates and a PR checklist.
- Bilingual flagship docs: `README.md` (English) and `README_zh.md`, both linking the 69-plate online inspector.
- Three GitHub Actions workflows: `canon-ci.yml` (blank-clone + full reproducibility), `pages.yml`, `release.yml`.
- 22nd test: `test_apache2_license_and_pep639_metadata`.

### Changed

- Release history moved here from the README; the README is now the project overview.
- Every renderer and ingester writes **LF explicitly** (`newline="\n"`), so SVG/JSON bytes are identical on Windows and Linux — the three visual baselines now reproduce without drift outside CI.

### Fixed

- Blank-clone smoke fixture deletes files that `--clean-smoke` created, instead of leaving a smoke `canon.sqlite` in the tree.
- `test_v3_5_offline_static_inspector` skips on a blank clone and fails only under `REQUIRE_VERIFIED_CANON=1`.

### Added

- **真神之印（Sigillum Dei Aemeth）完整 9 层原典复刻**：升级 `sigillum_dei_aemeth.schema.json`、`sigillum_dei_aemeth.json` 与 `enochian_sigillum_dei.full_seal_layers_json`，完整收录外七边形 49 格天使阵列（列优先拼接守恒）、7 枚带嵌入数字秘密神名、四阶 28 位光明天使（`{7/2}` 笔画步长长度 `[1..7]` 守恒）、`Zabathiel` 7 槽、`Pentagram` 5 分拆天使与中心 `Levanael` 十字，并实现 `{7/2}` 双线交织带解析交点断线（0 白色遮罩、0 穿刺线）与纯 `<path>` 仪式十字。
- **参数化一手见证与背面 `AGLA` 五重十字**：支持 `--ornament-crosses / --no-ornament-crosses`、`--edition-variant {sloane_3188_text, sloane_3188_fol30r}`、`--with-manuscript-header`（BL Sloane MS 3188 fol. 30r 带元音点希伯来文标题栏）与 `--render-reverse-agla`（fol. 10a / 大英博物馆蜂蜡实物 `P&E 1838,1232.90a-c` 背面五重十字）。
- **双面实体制造与 MCP 集成**：`export_fabrication.py` 与 MCP 工具支持真神之印正面 + 背面 `AGLA` 双面 CNC/激光 DXF（`AC1024`/`INSUNITS=4`/`0 TEXT`）与 2 页 1:1 纯矢量 PDF 导出，其余 4 大体系与 44 枚所罗门护符保持 100% 字节级 0 漂移。

## [v3.8.1] (0.10.1) Wave 3 终审收口（4 项 P1 + 2 项 P2 精准修复）

### Fixed

- **FTS5 词典检索修复（P1-1）**：将 `enochian_lexicon_fts` 修正为独立内容 FTS5 虚表，直接支持 `MATCH` 与 `bm25(enochian_lexicon_fts)` 零报错查询。
- **七王论渲染器自检隔离与覆盖率修复（P1-2）**：`render_heptarchia_svg.py --self-test` 强制使用 `tempfile.TemporaryDirectory()` 隔离输出（零污染 `dist/svg_heptarchia/`），并修正 `arc_coverage_ratio` 真实圆弧占比键名。
- **善天使表 7 位王子王庭对齐（P1-3）**：在保持 49 格原始物理坐标不变的前提下，修正 `row_idx = 1` 全部 7 位王子的行星/王庭归属并固化 King/Prince 双向一致性硬断言。
- **48 天使之钥全号段展开（P1-4）**：MCP Tool #22 `query_enochian_keys_and_lexicon` 支持 `call_number = 1..48`，传入 `20..48` 时自动映射到第 `2..30` 号以太天（`ARN..TEX`）并展开 `{AETHYR_NAME}` 与总督列表。
- **全仓版本对齐与 `.tar.xz` 归档规范（P2-1 / P2-2）**：全仓版本号统一对齐 `v3.8.1 / 0.10.1`，恢复 `.tar.xz` 紧凑源码包并显式保留全部 `upstream_cache/primary_editions/**/manifest*.json` 轻量溯源清单。

## [v3.8.0] (0.10.0) Wave 3：以诺体系终极纵深（48 天使之钥 + 词典 + 《神秘七王论》）与全栈收口

### Added

- **48 天使之钥（*48 Claves Angelicae*）与以诺语词典**：基于约翰·迪伊 1584 年 BL Sloane MS 3191 誊清稿，入库 19 首基础召唤文（Call 1–18 + Call 19 `{AETHYR_NAME}` 配合 30 以太天动态展开 = **48 钥**）、1,232 条逐词对齐与 **662 条**确定性聚合词典（含 FTS5 索引），零黄金黎明/克劳利改写。
- **《神秘七王论》（*De Heptarchia Mystica*）**：入库 BL Sloane MS 3191 fol. 51r《善天使 49 格表》（7×7 = 49 格）、7 行星王/王子/42 执事与 **9 枚独立矢量圣器**（*Tabula Sancta*、*Annulus Pele* 及周日至周六 7 行星徽记，9/9 唯一几何 SHA-256），配套 `scripts/render_heptarchia_svg.py` 轮廓化渲染器与自动化视觉 QA 基线（9/9 全绿）。
- **前置缺陷清零与全仓收口**：修复离线图鉴 `_make_bibtex()` 引文分派（P1-1）与 `render_behenian_star_svg.py` 延迟导入（P1-2），升级离线溯源图鉴至 **69 枚零外链矢量实体**（新增 `HEPTARCHIA` 筛选标签），SQLite 扩展至 **35 张核心表**，MCP Server 扩展至 **23 个只读工具**，双硬门禁新增 `--require-wave3-deepening`。

## [v3.6.0] (0.8.0) Wave 1：阶段 1 工程终极收口 + 所罗门与阿格里帕纵向深化

### Added

1. **阶段 1 遗留项清零**：`export_fabrication.py` 升级为双侧凹圆角 $C^1$ 平滑相切外置顶挂耳（单条闭合 `LWPOLYLINE` + 4 段 PDF 闭合圆弧 + 并集出血 + PDF MediaBox 核验 + `all-solomon`/`--duplex-back-entity-id` 互斥守卫）；`build_static_inspector.py` 精确正则解析 `plate_verification`；MCP 4 个渲染工具统一 `_outlined` 后缀隔离输出并拦截不支持的模式。
2. **所罗门体系深化（`solomon_clavicula_1889`）**：新增 `hebrew_verse_gematria`（23,213 节）与 `hebrew_word_gematria`（39,615 词）预计算索引及第 14 个 MCP 工具 `compute_and_search_gematria`（三制 + Atbash/Albam + 反向检索）；基于 Mathers 1889 原版 PDF 新增 14 项 Book II 仪轨与祝圣规程（`solomon_book2_rituals` / `solomon_book2_ritual_verses`）及第 15 个 MCP 工具 `lookup_solomon_book2_rituals`。
3. **阿格里帕体系深化（`agrippa_1533`）**：基于阿格里帕 1651 卷二/卷三底本新增 1–12 阶神圣数梯（13 条含 12 阶卡巴拉/俄耳甫斯双表，`agrippa_divine_scales`）与 22 字母双见证秘字对照表（`agrippa_mystic_alphabet_concordance`，严格分列 `eebo_agrippa_1651_a26565` 与 `mathers_1889_key_of_solomon`）及第 16 个 MCP 工具 `lookup_agrippa_scales_and_alphabets`。

## [v3.5.1] (0.7.1) 终审纠偏与制造级收口

### Fixed

1. **仿射缩放线宽修正**：`export_fabrication.py` 在提取 `<g transform="translate(...) scale(r_base)">` 内原语时正确叠加均匀缩放因子 `scale_f = hypot(a, b)`，恢复 34 枚 `exact_vector_plate` 护符在 1:1 PDF 中的真实线宽（`~0.20–0.45 mm`）。
2. **外置顶挂耳（External Top Bail Lug）**：`--bail-hole-mm > 0` 改为 12 点钟外置挂耳（平滑融合 `CUT_OUTER` 轮廓 + 内孔圆），彻底消除挂孔穿透外环希伯来经文的风险，并纳入自动化零碰撞硬断言。
3. **离线溯源图鉴经文切片与真值全显**：`build_static_inspector.py` 按 `word_start:word_end` 精确切片外环 WLC 经文，右侧抽屉完整展示 `traditional_purpose`、行星仪式属性与去外链化 `plate_verification` 并支持全文检索。
4. **CI 依赖补全与 MCP 轮廓透传**：GitHub Actions 升级为 `.[dev,fabrication]`；4 个 MCP 渲染工具全部支持 `outline_text: bool = False`；`export_fabrication.py` 支持 `--entity-id all-solomon` 与 `--mirror-back/--no-mirror-back`（默认 `True`），PDF 采用 4 处外部 5.0 mm 轴线对位线。

## [v3.5.0] (0.7.0) 阶段 1：确定性轮廓渲染、制造级导出与视觉门禁

### Added

1. **锁存开源字体资产 (`assets/fonts/`)**：内置 6 个静态 OFL TTF 字体（Noto Serif Hebrew / EB Garamond / Noto Sans Runic / JetBrains Mono，总计 1.62 MB）与 SHA-256 清单，零宿主机字体依赖。
2. **确定性 Text-to-Path (`scripts/svg_text_outliner.py`)**：基于 `fontTools` + `uharfbuzz` 输出全量 45 枚零 `<text>`/`<textPath>` 轮廓化 SVG（`dist/svg_outlined/`，90 个成对文件），同步支持阿格里帕幻方与古诺尔斯卢恩渲染器 `outline_text=True`。
3. **实体制造级导出 (`scripts/export_fabrication.py` + MCP 第 13 个工具 `export_fabrication_bundle`)**：支持 CNC/激光 R2010 毫米 DXF（4 图层分离、零 TEXT/MTEXT、直径误差 `<= 0.05 mm`）与 1:1 Print-Ready 纯矢量 PDF（出血线、裁切标记、50.0 mm 标尺、双面镜像）。
4. **自动化 BBox 与无头光栅视觉 QA 门禁 (`scripts/verify_visual_qa.py`)**：`resvg_py`（`skip_system_fonts=True`）无头光栅化校验 45/45 零碰撞、零越界、零边框出血、墨迹占比合格并锁定 `dist/visual_baselines/manifest_sha256.json`。
5. **零外链离线交互式原典溯源图鉴 (`dist/inspector/index.html`)**：单文件离线内嵌 45 枚轮廓化矢量印章，支持缩放/拖拽、蚀刻模式、BBox 覆盖层、点击元素 `data-label-note` 溯源与一键复制 BibTeX。

## [v3.4.2] (0.6.2) 关键原典诚实度与工程修复

### Fixed

1. **所罗门 44 枚护符真实 Mathers 1889 图版基准与 Plate XV 秘字字库（P0）**：全部 34 枚 `exact_vector_plate` 护符严格对齐 George Redway 1889 原版印本（Wikimedia Commons Plates II–XII + Wellcome Library `b24884431` Plate XIII Fig. 54 与 Plate XV），建立覆盖 22 希伯来字母的 Celestial / Malachim / Transitus Fluvii 确定性矢量字库（`scripts/mystic_alphabets_plate15.py`），逐图重构 `moon:02/03/04/05`，纠偏 `mars:02`、`mercury:01/02/05` 铭文与安全边界（`r <= 0.86`），达成 44/44 `exact_plate_transcription`（0 `schematic_placeholder`）。
2. **以诺 91 总督坐标来源隔离、16 处手稿异文恢复与 1587 方位重排**：区分 `coords_provenance`（`sloane_ms_3191_attested` 与 `mrv_solver_tiling_1584`），恢复 16 处 Sloane MS 3191 与 1584 大表历史拼写异文对照（含 `#91 DOZINAL` / `DOXMAEL`），补录 1587-04-20 *Tabula Recensa* 四塔象限重排元数据与动态 `LEXARPH` 锚点。
3. **Picatrix 28 宿一手拉丁抄本全量覆盖**：全部 28 宿（M1–28）均已替换为 13 世纪拉丁抄本原典摘录（`28/28 ms_krakow_bj793_picatrix / la`，`0 Agrippa 1651 en`；M22 如实标注 Liber IV ix 50 抄本缺文并采用 Liber I iv 23 一手拉丁原文）；`init_canon_seeds.py` 默认加载全量 28 宿并支持 `--seed-only` 干净冒烟。
4. **真神之印 Sloane MS 3188 外七边形十字原典与全链路校验闭环（P1）**：从 Whitby 1982 / BL Sloane MS 3188 fol. 22b & 30a 直接写入 7 组外七边形带数十字；`solomon_pentacles` 表新增 `plate_verification_json` 列并透传至全部 44 份 `.audit.json` 与 MCP 响应；`build_all_canon.py --strict-canon` 自动激活 `--require-exact-solomon-44 --require-picatrix-latin-28` 双硬门禁。
5. **干净冒烟与工作区全量验收解耦**：`pytest` 拆分为隔离干净冒烟回归与工作区 5/5 `verified_canon` 全量库、90 个 `dist/svg/` 成对产物及 4 项 v3.4.2 反回归真值断言。
