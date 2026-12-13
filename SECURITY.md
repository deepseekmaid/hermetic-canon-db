# Security Policy

## Reporting a vulnerability

Open a **private** security advisory: `https://github.com/deepseekmaid/hermetic-canon-db/security/advisories/new`
(or a minimal issue that contains no exploit detail). Please do **not** attach a weaponised `canon.sqlite`,
a malicious SVG, or a real credential. Expect an acknowledgement within seven days.

## Threat model in one paragraph

This project treats every corpus file, every user tool argument and every rendered artifact as untrusted input.
The MCP server is a *read-only data surface*: it answers questions against a frozen SQLite database and writes
SVG/PDF/DXF only inside an operator-chosen output directory. There is no shell execution anywhere in the
request path, no network egress, and no dynamic plugin loading.

## Enforced boundaries

| Boundary | Implementation | Regression test |
| --- | --- | --- |
| **Read-only database** | Every connection opens with `sqlite3.connect(uri)` in `mode=ro`; the smoke fixture additionally asserts that a write attempt through the MCP surface is rejected | `test_readonly_lock_prevents_mutation` |
| **Zero shell execution** | No `os.system`, `subprocess` or `shell=True` in `mcp_server/`; build scripts invoke `sys.executable` with a fixed argv list and `check=True` | `test_algorithmic_self_tests` |
| **SVG output path allowlist** | Output paths are resolved and must stay inside `HERMETIC_SVG_OUT`; traversal (`..`), absolute paths and symlink escapes are rejected before any write | `test_v3_3_2_input_bounds_and_renderer_panels` |
| **`bool` is not an `int`** | Tool arguments accept only real numbers; `True`/`False` are rejected instead of silently becoming `1`/`0` | `test_v3_4_prep_bool_guard_and_exact_vector_plate` |
| **Numeric boundary guards** | Latitude / longitude / dates / kamea indices are range-checked before entering Swiss Ephemeris or geometry code | `test_r1_r2_r3_r6_core_regressions` |
| **Deterministic text-to-path** | Font outlines are read from pinned TTFs whose SHA-256 is verified against `assets/fonts/manifest_sha256.json` before use | `test_v3_5_font_manifest_and_text_outliner` |
| **Frozen canon** | The build refuses `--strict-canon` certification if any witness tier, plate count or vector invariant drifts | `test_per_tradition_certification_gates` |

## Supply chain

- `resvg-py==0.5.0` is pinned in CI because the three visual baselines hash PNG bytes; a newer rasteriser
  would change anti-aliasing and produce false drift alarms.
- GitHub Actions run on `ubuntu-latest` with least-privilege `permissions:` per workflow.
- Released artifacts are accompanied by `SHA256SUMS.txt`.

## Out of scope

- Content accuracy of the historical editions themselves (see the *source errata* issue template instead).
- Ritual / ceremonial claims: this is a philological database, not a practitioner service.

