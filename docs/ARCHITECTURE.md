# Architecture (v4.0.3 / 1.0.3)

Hermetic Canon DB is a **deterministic build pipeline plus three consumers**. The build system compiles primary historical editions into a read-only SQLite canon (`dist/canon.sqlite`, 35 core tables); the consumers are:
1. a **25-tool anti-hallucination MCP server** (`mcp_server/server.py`),
2. a **zero-CDN offline Provenance & Ritual Ductus Inspector** (`dist/inspector/index.html` + 69 sharded stroke programs in `dist/inspector/strokes/`), and
3. a **dual-mode physical fabrication & animated ductus suite** (`scripts/export_fabrication.py` + `scripts/render_ductus_animation.py`).

Nothing in the request path is probabilistic: every table row traces to a primary witness, every outlined SVG path traces to a pinned OFL font outline plus geometry assertions, every single-stroke ductus path traces to a deterministic IR program, and every release artifact is SHA-256 verified.

```
primary editions (sources/witnesses.json, EEBO-TCP, BL Sloane, shelfmarks)
        │  --fetch-upstream  (morphhb WLC, Zoega 1910; cache pinned by SHA-256)
        ▼
scripts/init_*  →  traditions/**/*.json          (curated, human-reviewed)
        │
        ├── scripts/audit_*.py        → certification tiers (verified_canon / partial_verified)
        ├── scripts/solve_*.py        → deterministic derivations (91 governor paths, 182 edges)
        ▼
   dist/canon.sqlite  (35 core tables + FTS5 shadow tables, opened ?mode=ro)
        │
        ├── [Outlined Pipeline] scripts/render_*.py + svg_text_outliner.py (uharfbuzz)
        │        → dist/svg/, dist/svg_outlined/, dist/svg_behenian/, dist/svg_heptarchia/
        │        └── verify_visual_qa.py   (3 gates, 69 artifacts, SHA-256 of SVG & PNG)
        │
        ├── [Single-Stroke Ductus Pipeline — Wave 4A/4B/4C] (pure stdlib, 0 uharfbuzz)
        │        ├── scripts/ritual_stroke_ir.py + scripts/ductus_glyphs.py (5 centerline fonts)
        │        ├── 6 IR Compilers (Solomon 44, Sigillum Dei dual-order, Behenian 15,
        │        │                   Heptarchia 9, Agrippa Kamea, Old Norse Runic)
        │        ├── scripts/render_ductus_animation.py → arc-length constant-speed CSS SVG
        │        └── scripts/export_fabrication.py      → order-preserving DXF / G-code / HPGL / 1:1 PDF
        │
        ├── scripts/build_static_inspector.py → dist/inspector/index.html + 139 stroke shard files
        └── mcp_server/server.py + semantic_compiler.py → 25 tools + 4 resources + 1 prompt (stdio)
```

## 1. Five systems, 35 core tables

| System | Witnesses | Core tables | Representative rows |
| --- | --- | --- | --- |
| **Agrippa 1533** (`agrippa_1533`) | EEBO-TCP A26565 (`CC0-1.0`) | 4 | 7 planetary kameas, 13 divine scales, 22 alphabet concordances |
| **Dee Enochian 1580s** (`dee_enochian_1580s`) | Sloane MS 3188 / 3191, Casaubon 1659 | 14 | 30 aethyrs, 91 governors, 182 governor paths, 1248 watchtower cells, 48 Keys, 9 Heptarchia artifacts |
| **Clavicula Salomonis 1889** (`solomon_clavicula_1889`) | Mathers 1889 (`PDM`) | 4 | 44 pentacles, 42 pentacle verses, 14 Book II rituals |
| **Picatrix Latin MS** (`picatrix_latin_ms`) | MS Kraków BJ 793 (`PD`) | 3 | 36 decans, 28 lunar mansions, 15 Behenian fixed stars |
| **Old Norse runic** (`old_norse_runic`) | Uppsala Rundata (`ODbL-1.0`), Zoega 1910, Dickins 1915 | 3 | 150 inscriptions, 61 rune-poem stanzas, 29,951 lexicon headwords |
| **Shared infrastructure** | — | 4 | `witnesses` (10), `traditions` (5), `tradition_certifications` (5), `build_metadata` (26) |
| **Biblical substrate** (feeds Solomon rings and gematria) | WLC via morphhb (`CC-BY-4.0`) | 3 | 23,213 verses, 23,213 verse gematria, 39,615 word gematria |

Total: **35 core tables**; the remaining objects in `canon.sqlite` are SQLite FTS5 shadow tables (not part of the core schema contract).

## 2. The 25 MCP tools & Semantic Compiler (Wave 4C)

| Group | Tools |
| --- | --- |
| Inventory & Semantic Planning | `get_canon_inventory`, `plan_ritual_from_intent` (backed by `mcp_server/semantic_compiler.py`) |
| Electional (Whole-Sign) | `evaluate_classical_election`, `find_next_electional_windows` |
| Agrippa | `search_lunar_mansions`, `lookup_agrippa_kamea`, `render_agrippa_kamea_svg`, `lookup_agrippa_scales_and_alphabets` |
| Solomon | `search_solomon_pentacles`, `render_solomon_pentacle_svg`, `lookup_solomon_book2_rituals`, `compute_and_search_gematria` |
| Enochian | `query_and_render_enochian`, `query_enochian_keys_and_lexicon`, `query_and_render_heptarchia` |
| Old Norse | `verify_old_norse_lexicon`, `render_old_norse_runic_svg`, `search_runic_canon_corpus`, `render_bindrune_svg` |
| Picatrix & Behenian Stars | `search_picatrix_decans_and_stars`, `evaluate_behenian_star_election`, `render_behenian_star_sigil_svg` |
| Fabrication & Ritual Ductus (Wave 4C) | `export_fabrication_bundle`, `compile_ritual_stroke_program` (#24), `render_ritual_ductus_svg` (#25) |

Anti-hallucination guarantees:
1. **Strict tradition isolation**: `semantic_compiler.py` never mixes traditions, enforces hard Picatrix `prohibited_purposes_json` vetoes, separates Agrippa `intelligence` vs `spirit` roles (`entity_role_preference`), restricts Old Norse carving stages to the four *Hávamál* 144 carving verbs (`ráða`, `rísta`, `fá`, `freista` — never `blóta`/`sóa`), and rejects cross-tradition parameter mixing in Tool #24.
2. **Read-only SQLite (`?mode=ro`)** and confined `HERMETIC_SVG_OUT` output paths with parameter-hashed filenames.
3. **Deterministic renders** across both outlined and single-stroke pipelines.

## 3. Deterministic Text-to-Path pipeline & Three Visual Gates

Text never ships as `<text>` in outlined deliverables. `scripts/svg_text_outliner.py` shapes each run with `uharfbuzz` against 6 pinned OFL TTF fonts and emits pure affine-safe `<path>` geometry.

| Gate | Directory | Expected | Frozen Baseline |
| --- | --- | --- | --- |
| Core pentacles & Sigillum Dei | `dist/svg/`, `dist/svg_outlined/` | 45 (90 files) | `dist/visual_baselines/manifest_sha256.json` |
| Behenian fixed stars | `dist/svg_behenian/` | 15 (30 files) | `dist/visual_baselines/behenian_manifest_sha256.json` |
| Heptarchia Mystica | `dist/svg_heptarchia/` | 9 (18 files) | `dist/visual_baselines/heptarchia_manifest_sha256.json` |

`scripts/verify_visual_qa.py --strict` hashes both raw SVG bytes and `resvg-py==0.5.0` rasterized PNGs. All 228 frozen SVG files and 3 visual baselines remain 100% byte-identical across Wave 4A/4B/4C.

## 4. Ritual Stroke Program IR, 5 Single-Line Ductus Libraries & Fabrication (Wave 4A/4B/4C)

Orthogonal to the contour-outlined Text-to-Path pipeline, Wave 4 introduces a pure-Python stdlib **centerline ritual ductus pipeline**:

- **Unified IR (`schema/ritual_stroke_program.schema.json`, `scripts/ritual_stroke_ir.py`)**: Contiguous `1..N` `seq_id`, phase/unit hierarchy, honest `ductus_provenance` (`primary_manuscript_explicit`, `attested_scribal_epigraphic`, `traditional_algorithmic`), and strict affine-safe `M/L/Q/C/Z` path validation.
- **Five Centerline *Ductus* Libraries (`scripts/ductus_glyphs.py`)**:
  1. **50 Runes** (`main_staves` top-to-bottom, `converging_downcut` / `outward_branch`, `mirror_x`),
  2. **27 Hebrew STAM (*Ktav Ashuri*)** (RTL *Kesidran* + *Mukaf Gvil* clearance + circular-arc placement),
  3. **84 Hershey 1967 Latin/Greek/Digits** (Public Domain, linear & circular-arc placement),
  4. **66 Plate XV Mystic Alphabet Characters** (Mathers 1889 *Malachim*, *Passing the River*, *Celestial*),
  5. **21 Enochian Letters** (BL Sloane MS 3188 fol. 64, 1583-03-26, strict RTL, `primary_manuscript_explicit`).
- **Six Full-Tradition Compilers**: Solomon 44 pentacles (all 6 primitives + logical RTL circular-arc Hebrew), Sigillum Dei Aemeth dual-order (`manuscript_dictation_order` with 1582-03-10 reverse `AGLA` in Phase 1 vs `physical_fabrication_order` obverse-first), Behenian 15 stars, Heptarchia 9 artifacts, Agrippa Kamea multi-order avoidance arcs, and Old Norse Runic / Bindrune.
- **Order-Preserving Single-Stroke Export (`scripts/export_fabrication.py --fabrication-mode single_stroke_ritual`)**: Emits `AC1024` single-stroke DXF (`STROKE_ORDER` + `REGISTRATION`, 0 `TEXT`), multi-machine G-code (`plotter_pen`, `laser_single_line`, `cnc_vcarve`), and HPGL (`40 units/mm`). `verify_gcode_against_ir()` enforces zero TSP reordering and rejects tampered stroke order or unsafe rapid moves (missing `G0 Z5.000` pen-up on `plotter_pen` or missing `M5` laser-off on `laser_single_line`).
- **Animated Ductus SVG (`scripts/render_ductus_animation.py`)**: Pure stdlib, zero external URLs, arc-length constant-speed CSS `@keyframes hermeticStrokeDraw` with `pathLength="100"`, smart badge thinning for high-stroke seals (`>120` strokes), and directional arrowheads.

## 5. Offline Provenance & Ritual Ductus Inspector (Wave 4C)

`scripts/build_static_inspector.py` outputs:
- `dist/inspector/index.html` — 69 outlined vector seals + embedded lightweight ductus index + native **Ritual Ductus Player** (Play/Pause/Reset/Prev/Next/Scrubber/Speed/Ghost Seal overlay + live drawer synchronization).
- `dist/inspector/strokes/` — **139 deterministic files** (69 `.strokes.json` + 69 `.strokes.js` + `manifest_sha256.json`), supporting dual-protocol zero-CDN loading (`file://` via dynamic `<script>` JSONP callback `window.__HERMETIC_STROKE_CALLBACK__`, and `http://`/`https://` via `fetch()` with `<script>` fallback).
