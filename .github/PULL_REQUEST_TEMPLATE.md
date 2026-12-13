## What changed

<!-- One paragraph. If this touches data, name the witness and the locator. -->

## Type

- [ ] Code / schema / docs (Apache-2.0, patent grant of §5 applies)
- [ ] Data (witness licence stated: PD / PDM / CC0-1.0 / CC-BY-4.0 / ODbL-1.0)
- [ ] Renderer output change (**frozen baseline moves — justify below**)
- [ ] CI / packaging only

## Evidence

```text
python -m compileall -q scripts mcp_server tests
pytest -v tests/test_end_to_end_pipeline.py
git status --porcelain
```

<!-- Paste the tail of each command. "All green" without output is not evidence. -->

## Frozen baseline & privacy checklist

- [ ] No change under `dist/svg/`, `dist/svg_outlined/`, `dist/svg_behenian/`, `dist/svg_heptarchia/`
- [ ] No change under `dist/visual_baselines/` or `assets/fonts/manifest_sha256.json`
- [ ] No change under `upstream_cache/**/manifest*.json`
- [ ] No `dist/canon.sqlite`, `dist/inspector/`, `.jsonl` corpus dump, or `.venv/` staged
- [ ] No email address, local absolute path, token or API key in the diff
- [ ] If a baseline *must* move: reason, old hash, new hash, and the command used to regenerate

## Related issues

Closes #

