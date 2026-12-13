# Changelog

[English overview](README.md) · [中文首页](README_zh.md)

This log follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Each heading pairs the canon version with the Python package version in parentheses. Historical notes retain their original Chinese wording and describe the release at that time. The previous README supplied no release dates or separate v3.7.x entry.

## [Unreleased]

### Added

- **Apache-2.0 for code** (`LICENSE`, verbatim upstream text) with the explicit patent grant of §3 and a 9-line `NOTICE`.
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

## [v3.8.2] (0.10.2) 真神之印全套见证参数化复刻与双面实体制造升级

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
