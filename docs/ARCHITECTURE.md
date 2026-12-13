# Architecture

Hermetic Canon DB is a **build system plus two consumers**. The build system turns primary editions into a
frozen SQLite canon; the consumers are (a) a 23-tool MCP server and (b) a static, zero-JavaScript inspector.
Nothing in the request path is probabilistic: every table row traces to a witness, every SVG path traces to a
font outline plus a geometry assertion, and every release artifact is hashed.

```
primary editions (sources/witnesses.json, EEBO-TCP, BL Sloane, shelfmarks)
        │  --fetch-upstream  (morphhb WLC, Zoega 1910; cache pinned by SHA-256)
        ▼
scripts/init_*  →  traditions/**/*.json          (curated, human-reviewed)
        │
        ├── scripts/audit_*.py        → certification tiers (verified_canon / partial_verified)
        ├── scripts/solve_*.py        → deterministic derivations (91 governor paths, 182 edges)
        ▼
   dist/canon.sqlite  (35 core tables + FTS5 shadow tables)
        │
        ├── scripts/render_*.py       → dist/svg/, dist/svg_outlined/, dist/svg_behenian/, dist/svg_heptarchia/
        │        └── verify_visual_qa.py   (3 gates, 69 artifacts, SHA-256 of SVG *and* PNG)
        ├── scripts/export_fabrication.py  → DXF + 1:1 PDF (physical fabrication)
        ├── scripts/build_static_inspector.py → dist/inspector/index.html (69 offline pages)
        └── mcp_server/server.py       → 23 tools over stdio
```

## 1. Five systems, 35 core tables

| System | Witnesses | Core tables | Representative rows |
| --- | --- | --- | --- |
| **Agrippa 1533** (`agrippa_1533`) | EEBO-TCP A26565 (`CC0-1.0`) | 4 | 7 planetary kameas, 13 divine scales, 22 alphabet concordances |
| **Dee Enochian 1580s** (`dee_enochian_1580s`) | Sloane MS 3188 / 3191, Casaubon 1659 | 14 | 30 aethyrs, 91 governors, 182 governor paths, 1248 watchtower cells |
| **Clavicula Salomonis 1889** (`solomon_clavicula_1889`) | Mathers 1889 (`PDM`) | 4 | 44 pentacles, 42 pentacle verses, 14 Book II rituals |
| **Picatrix Latin MS** (`picatrix_latin_ms`) | MS Kraków BJ 793 (`PD`) | 3 | 36 decans, 28 lunar mansions, 15 Behenian fixed stars |
| **Old Norse runic** (`old_norse_runic`) | Uppsala Rundata (`ODbL-1.0`), Zoega 1910, Dickins 1915 | 3 | 150 inscriptions, 61 rune-poem stanzas, 29,951 lexicon headwords |
| **Shared infrastructure** | — | 4 | `witnesses` (10), `traditions` (5), `tradition_certifications` (5), `build_metadata` (26) |
| **Biblical substrate** (feeds Solomon rings and gematria) | WLC via morphhb (`CC-BY-4.0`) | 3 | 23,213 verses, 23,213 verse gematria, 39,615 word gematria |

Total: **35 core tables**; the remaining objects in `canon.sqlite` are SQLite FTS5 shadow tables in the same
database (they are not part of the schema contract).

Every row carries `witness_id`; `tradition_certifications` records the tier. `--strict-canon` downgrades or
aborts the build when a witness, plate count or vector invariant no longer matches its audited value.

## 2. The 23 MCP tools

| Group | Tools |
| --- | --- |
| Inventory & intent | `get_canon_inventory`, `plan_ritual_from_intent` |
| Electional (Whole-Sign) | `evaluate_classical_election`, `find_next_electional_windows` |
| Agrippa | `search_lunar_mansions`, `lookup_agrippa_kamea`, `render_agrippa_kamea_svg`, `lookup_agrippa_scales_and_alphabets` |
| Solomon | `search_solomon_pentacles`, `render_solomon_pentacle_svg`, `lookup_solomon_book2_rituals`, `compute_and_search_gematria` |
| Enochian | `query_and_render_enochian`, `query_enochian_keys_and_lexicon`, `query_and_render_heptarchia` |
| Old Norse | `verify_old_norse_lexicon`, `render_old_norse_runic_svg`, `search_runic_canon_corpus`, `render_bindrune_svg` |
| Picatrix & stars | `search_picatrix_decans_and_stars`, `evaluate_behenian_star_election`, `render_behenian_star_sigil_svg` |
| Fabrication | `export_fabrication_bundle` |

Design rules that make it anti-hallucination:

1. **No free-text history.** A tool returns rows with `witness_id`, plate number and page range, or it returns
   an explicit "not in canon" error.
2. **No silent invention.** Requesting an entity that does not exist never falls back to a plausible neighbour.
3. **`mode=ro`.** The server cannot mutate `canon.sqlite`; `HERMETIC_SVG_OUT` confines every written artifact.
4. **Deterministic renders.** The same inputs produce byte-identical SVG (pinned fonts, fixed precision).

## 3. Deterministic Text-to-Path pipeline

Text never ships as `<text>` in the outlined artifacts. `scripts/svg_text_outliner.py` shapes each run with
`uharfbuzz` against a pinned TTF, converts every glyph to cubic curves, and emits a single `<path>` per line
(optionally with stroke-to-fill outline expansion). Consequences:

- CJK and Hebrew ring inscription render identically on every machine, with no font installed;
- SVG SHA-256 is stable across platforms (`.gitattributes` forces LF so the bytes do not drift on Windows);
- the same path data feeds the DXF exporter and the 1:1 PDF, so screen, cutter and print cannot diverge.

The reverse side of the Sigillum Dei (`AGLA` five-fold cross) is produced by `render_sigillum_reverse_svg`,
which is the piece that makes the seal a **two-sided physical object** rather than a poster.

## 4. Three visual gates

| Gate | Directory | Expected | Baseline |
| --- | --- | --- | --- |
| Core pentacles & seals | `dist/svg/`, `dist/svg_outlined/` | 45 | `dist/visual_baselines/manifest_sha256.json` |
| Behenian stars | `dist/svg_behenian/` | 15 | `dist/visual_baselines/behenian_manifest_sha256.json` |
| Heptarchia | `dist/svg_heptarchia/` | 9 | `dist/visual_baselines/heptarchia_manifest_sha256.json` |

`scripts/verify_visual_qa.py --strict` hashes the **SVG bytes and a rasterised PNG** for every artifact. PNG
hashing is why CI pins `resvg-py==0.5.0`: a different anti-aliasing implementation would alarm on unchanged
geometry. `--update-baseline` exists but is a deliberate, reviewed act, never a CI step.

## 5. Published surfaces

- **`dist/inspector/index.html`** — 69 pages, inline CSS, zero network requests, ~9.7 MB. Served by GitHub
  Pages (`_site/index.html`).
- **`dist/Fabrication`** — DXF + 1:1 PDF bundles for physical reproduction.
- **GitHub Release** — `source.tar.xz`, `canon.sqlite.xz`, `inspector.html`, `SHA256SUMS.txt`.

The database and the inspector are **not** in Git: they are reproducible outputs, published as release assets
and Pages content (see `.gitignore`).

