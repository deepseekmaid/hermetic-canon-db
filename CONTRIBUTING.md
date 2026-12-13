# Contributing

Thanks for helping keep this canon verifiable. Two rules come before code style: **licence hygiene** and
**source fidelity**.

## 1. Licence of your contribution

By opening a pull request you license your contribution under the **Apache License 2.0**, including the
patent grant described in **Section 5** of that licence ("Submission of Contributions"): unless you explicitly
state otherwise, any contribution intentionally submitted for inclusion in this work shall be under the terms
of the Apache License 2.0, without additional terms. Code, schemas and documentation are therefore covered by
the same explicit patent grant and the same patent-litigation termination clause (Section 3) as the rest of
the project.

Data contributions are different: you must state the **witness licence** of the edition you transcribe, and
it must be one of `PD`, `PDM`, `CC0-1.0`, `CC-BY-4.0` or `ODbL-1.0`. Anything else is rejected in review.

## 2. Admission of primary sources (原典底本准入铁律)

A source enters `sources/witnesses.json` only if all of the following hold:

1. It is a **primary edition or a primary manuscript facsimile** (or an EEBO-TCP transcript of one).
2. It has a stable identifier: EEBO-TCP `A#####`, a BL Sloane manuscript number, a shelfmark, or a
   `b########` Internet Archive identifier.
3. Every row it produces carries `witness_id` and can be traced back to a page, plate or folio.
4. It does not require a modern editor's interpretation to be machine-readable.

Corollary: a modern reconstruction is never a witness. It may be recorded as a *recension patch* with the
modern work cited as secondary literature, never as canon.

## 3. No Golden Dawn / Crowley contamination (反污染规范)

The canon stops at the primary sources. Specifically **rejected**:

- Golden Dawn / Stella Matutina Cipher Manuscript attributions, Watchtower "reformations", or
  post-1888 Enochian pronunciations presented as Dee's.
- Aleister Crowley's *Liber Chanokh*, *777* revisions, or any Thelemic re-numbering.
- Mathers-era "corrected" pentacle sigils that do not match the 1889 plates.
- Modern "restored" Hebrew vocalisation that post-dates the manuscript being transcribed.

If a plate is genuinely ambiguous, encode the ambiguity explicitly (`enochian_transcription_variants`)
instead of resolving it silently.

## 4. Before you open a pull request

```bash
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install --upgrade pip "setuptools>=77.0.3"
pip install -e ".[dev,fabrication]"
pip install "resvg-py==0.5.0"                   # keeps PNG baselines stable

python -m compileall -q scripts mcp_server tests
pytest -v tests/test_end_to_end_pipeline.py      # 22 tests, clean clone
git status --porcelain                           # must be empty afterwards

python scripts/build_all_canon.py --fetch-upstream --all-books --strict-canon --with-visual-qa
python scripts/build_static_inspector.py
REQUIRE_VERIFIED_CANON=1 pytest -v tests/        # 22/22 on a full workspace
```

A PR that changes any file under `dist/svg*`, `dist/visual_baselines/`, `assets/fonts/manifest_sha256.json`
or `upstream_cache/**/manifest*.json` will be closed unless it also explains **why the frozen baseline must
move**. See [SECURITY.md](SECURITY.md) for what is treated as hostile input.

## 5. Commit and review style

- One logical change per commit; imperative subject line under 72 characters.
- State the witness and the page range in the body when adding data.
- `docs/ARCHITECTURE.md` is the map; update it when you add a table, a tool or a renderer.

