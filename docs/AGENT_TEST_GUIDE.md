# Agent 自动化验收与真值原典核校指引（v4.0.2 / 1.0.2）

1. **安装完整开发与制造依赖并运行隔离测试（同时校验干净冒烟门禁、工作区 5/5 `verified_canon` 完整性与 v4.0.2 轮廓化/单线笔序 IR/制造/视觉/图鉴门禁）**：
   ```bash
   pip install -e ".[dev,fabrication]"
   REQUIRE_VERIFIED_CANON=1 pytest -v tests/test_end_to_end_pipeline.py
   ```
2. **全量开源语料灌库与视觉 QA 一体化构建**：
   ```bash
   python scripts/build_all_canon.py --strict-canon --with-visual-qa
   ```
3. **重新渲染全部 44 枚所罗门护符与真神之印（文字版 `dist/svg/` 与零 `<text>` 轮廓版 `dist/svg_outlined/` 各 90 个成对产物）**：
   ```bash
   python scripts/render_solomon_pentacle.py --entity-id all --out-dir dist/svg
   python scripts/render_sigillum_dei_svg.py --out-dir dist/svg
   python scripts/render_solomon_pentacle.py --entity-id all --outline-text --out-dir dist/svg_outlined
   python scripts/render_sigillum_dei_svg.py --outline-text --out-dir dist/svg_outlined
   ```
4. **视觉 QA 门禁与零外链离线交互式溯源图鉴构建**：
   ```bash
   python scripts/verify_visual_qa.py --strict
   python scripts/build_static_inspector.py
   ```
5. **实体制造级导出（CNC/激光 DXF + 1:1 Print-Ready 纯矢量 PDF）**：
   ```bash
   python scripts/export_fabrication.py --entity-id solomon:mars:06 --duplex-back-entity-id solomon:moon:05 --mirror-back --diameter-mm 80 --bleed-mm 3 --bail-hole-mm 4 --out-dir dist/fabrication
   python scripts/export_fabrication.py --entity-id all-solomon --diameter-mm 80 --bleed-mm 3 --out-dir dist/fabrication
   ```
6. **独立算法与引擎自检**：
   ```bash
   python scripts/svg_text_outliner.py --self-test
   python scripts/extract_watchtower_hierarchy.py --self-test
   python scripts/solve_and_audit_governors.py --self-test
   python scripts/render_sigillum_dei_svg.py --self-test --require-outline
   python scripts/ritual_stroke_ir.py --self-test
   python scripts/ductus_glyphs.py --self-test
   python scripts/export_fabrication.py --self-test
   ```
7. **Wave 4A 单线保序仪轨制造导出（DXF + 三机种 G-code + HPGL）**：
   ```bash
   python scripts/export_fabrication.py --fabrication-mode single_stroke_ritual --strokes-json dist/mcp_outputs/agrippa_mercury_taphthartharath.strokes.json --machine-profile plotter_pen --out-dir dist/fabrication
   python scripts/export_fabrication.py --fabrication-mode single_stroke_ritual --strokes-json dist/mcp_outputs/agrippa_mercury_taphthartharath.strokes.json --machine-profile laser_single_line --out-dir dist/fabrication
   python scripts/export_fabrication.py --fabrication-mode single_stroke_ritual --strokes-json dist/mcp_outputs/agrippa_mercury_taphthartharath.strokes.json --machine-profile cnc_vcarve --out-dir dist/fabrication
   ```
