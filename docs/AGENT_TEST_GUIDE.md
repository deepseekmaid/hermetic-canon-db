# Agent 自动化验收与真值原典核校指引（v6.0.0 / 3.0.0）

1. **安装完整开发与制造依赖并运行全目录隔离测试（65 项全绿：同时校验零 `pyswisseph` 去 AGPL-3.0 底座、三宫位制/五级尊贵/恒星真实地平、全 9 体系 2D DXF/PDF + KiCad PCB/Gerber + 3D 水密 STL、45 工具 MCP 2026 服务与 9/9 `verified_canon` 完整性）**：
   ```bash
   pip install -e ".[dev,fabrication]"
   REQUIRE_VERIFIED_CANON=1 pytest -v tests/
   ```
2. **全量开源语料灌库与 7 套视觉 QA（87 枚轮廓 SVG）一体化构建**：
   ```bash
   python scripts/build_all_canon.py --strict-canon --with-visual-qa
   ```
3. **零外链离线交互式溯源图鉴构建（全 9 体系 100 枚 / 205 文件（含 SQLite-WASM 工作台））**：
   ```bash
   python scripts/build_static_inspector.py
   ```
4. **MCP 2026 双模服务与 XDG 数据库引导自检**：
   ```bash
   hermetic-canon-mcp --version
   hermetic-canon-mcp --print-db-path
   hermetic-canon-mcp --fetch-db
   hermetic-canon-mcp --transport streamable-http --host 127.0.0.1 --port 8000 --stateless
   ```
5. **全 9 体系实体制造级导出（2D DXF/PDF + 单线 G-code/HPGL + 双面沉金 KiCad PCB/Gerber + 3D 水密二进制 STL）**：
   ```bash
   python scripts/export_fabrication.py --entity-id solomon:mars:06 --duplex-back-entity-id solomon:moon:05 --mirror-back --diameter-mm 80 --bleed-mm 3 --bail-hole-mm 4 --out-dir dist/fabrication
   python scripts/export_kicad_pcb.py --entity-id solomon:mars:06 --duplex-back-entity-id solomon:moon:05 --surface-finish enig_exposed_gold --diameter-mm 70 --bail-hole-mm 3.5 --out-dir dist/fabrication
   python scripts/export_stl_3d.py --entity-id picatrix:behenian:07 --artifact-mode wax_seal_stamp --include-handle --out-dir dist/fabrication
   ```
6. **全部 18 项独立算法、星历、制造、渲染器与 MCP Apps 引擎自检**：
   ```bash
   python mcp_server/electional_engine.py --self-test
   python scripts/svg_text_outliner.py --self-test
   python scripts/extract_watchtower_hierarchy.py --self-test
   python scripts/solve_and_audit_governors.py --self-test
   python scripts/render_sigillum_dei_svg.py --self-test --require-outline
   python scripts/ritual_stroke_ir.py --self-test
   python scripts/ductus_glyphs.py --self-test
   python scripts/export_fabrication.py --self-test
   python scripts/export_kicad_pcb.py --self-test
   python scripts/export_stl_3d.py --self-test
   python scripts/render_ductus_animation.py --self-test
   python scripts/render_kabbalah_svg.py --self-test --require-outline
   python scripts/render_geomancy_svg.py --self-test --require-outline
   python scripts/render_alchemy_svg.py --self-test --require-outline
   python mcp_server/greek_isopsephy.py --self-test
   python scripts/render_pgm_svg.py --self-test --require-outline
   python mcp_server/semantic_compiler.py --self-test
   python mcp_server/mcp_apps_ui.py
   ```
