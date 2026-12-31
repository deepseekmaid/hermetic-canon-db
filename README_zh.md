**[English](README.md)** | 简体中文

<p align="center"><img src="dist/svg_outlined/enochian_sigillum_dei_aemeth.svg" alt="真神之印正面，9 层" width="320"></p>

# Hermetic Canon DB（西方秘传经典规则库）

[![CI](https://github.com/deepseekmaid/hermetic-canon-db/actions/workflows/canon-ci.yml/badge.svg)](https://github.com/deepseekmaid/hermetic-canon-db/actions/workflows/canon-ci.yml) [![Release](https://github.com/deepseekmaid/hermetic-canon-db/actions/workflows/release.yml/badge.svg)](https://github.com/deepseekmaid/hermetic-canon-db/actions/workflows/release.yml) [![Pages](https://github.com/deepseekmaid/hermetic-canon-db/actions/workflows/pages.yml/badge.svg)](https://github.com/deepseekmaid/hermetic-canon-db/actions/workflows/pages.yml) [![License: Apache-2.0 (Code) / Multi-License (Data)](https://img.shields.io/badge/license-Apache--2.0%20(code)%20%2F%20multi--license%20(data)-blue)](LICENSE-DATA.md) [![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB)](pyproject.toml) [![MCP](https://img.shields.io/badge/MCP-45%20tools-6E4AFF)](mcp_server/server.py) [![Canon](https://img.shields.io/badge/canon-9%2F9%20verified-brightgreen)](docs/ARCHITECTURE.md)

一套**可核验、许可已审计**的古典西方秘传规则库，以及把每一行数据变成实物的一整套制造管线：
确定性 SVG、CNC/激光 DXF、G-code、HPGL、1:1 印刷级纯矢量 PDF、双面沉金 KiCad PCB（`.kicad_pcb` + RS-274X Gerber/Excellon `.zip`）与水密 2-流形 3D 二进制 `.stl`（浮雕护符币、阴刻铸模、镜像火漆印章头）。**没有任何内容由语言模型生成**：每一行都指到一位见证本，每一张图都能被哈希复核。

- **68 张 SQLite 核心表**，横跨九大体系与 **31 部一手见证本**（`49` 份 Draft 2020-12 JSON Schema），全部达到 `verified_canon`（已核校经典）。
- **45 个工具的 MCP 2026 服务**（支持 `stdio` 与无状态 `streamable-http`）：全量 `ToolAnnotations`（`28` 只读 + `17` 受限落盘）、**7 个 MCP 资源**（含 **3 款零外链 SEP-1865 `text/html;profile=mcp-app` 嵌入式交互界面**）、`--fetch-db` 开箱引导及 `server.json` 官方 Registry 元数据。
- **去 AGPL-3.0 的 MIT 古典占星、贝赫尼恒星与星占土占耦合引擎**（默认 `astronomy-engine>=2.1.19`，零外部星历文件）：完整支持三种古典宫位制（`whole_sign`、`alcabitius`、`regiomontanus`）、五级本质尊贵与五生命点 Almuten、福点/精神点、至点映点、15 颗贝赫尼恒星（《赫耳墨斯十五恒星书》1508 拉丁母本对读 + 真实地平高度角与 Parans）以及克雷莫纳的杰拉德星占土占真天盘耦合。
- **全九大体系 160 枚可寻址图版 2D + 双面沉金 PCB + 3D 水密 STL 制造全面拉齐**：涵盖 100 枚基线图版、3 种生命之树拓扑、7 枚阿格里帕 1533 木刻行星本印与 50 枚 1618《逃逸的阿塔兰忒》三声部卡农赋格徽章，STL 100% 通过 2-流形水密拓扑门禁。
- **零外链双页签 100 枚运笔图鉴 + SQLite-WASM 68 表全库检索工作台（205 个离线文件）**：[在线图鉴与工作台](https://deepseekmaid.github.io/hermetic-canon-db/)。
- **八套单线 *Ductus* 中心线字库**：覆盖 58 卢恩（含 8 枚中世纪点化卢恩）、27 希伯来 STAM 字母、88 Hershey 字形、Plate XV 66 秘字、21 右起以诺字母、16 土占卦象、123 古典炼金符号与 27 古典希腊碑铭字母 + 24 环端符号 *Charakteres*。

## 预览 · 仓库内四枚图版

| 真神之印（正面 9 层） | 所罗门钥匙 · 火星第六枚 |
| --- | --- |
| <img src="dist/svg_outlined/enochian_sigillum_dei_aemeth.svg" width="260" alt="真神之印正面"> | <img src="dist/svg_outlined/solomon_mars_06.svg" width="260" alt="火星第六枚"> |
| **Picatrix · 贝赫尼第七星** | **七王论 · 圣表** |
| <img src="dist/svg_behenian/picatrix_behenian_07.svg" width="260" alt="贝赫尼第七星"> | <img src="dist/svg_heptarchia/enochian_heptarchia_tabula_sancta.svg" width="260" alt="圣表"> |

四枚图版均由「文字转轮廓」管线直接产出：字体已固定、无 `<text>` 元素、无位图环节。

## 规模 · 九大体系 68 张核心表

| 体系 | 一手见证本 | 表数 | 要点 |
| --- | --- | --- | --- |
| **阿格里帕 1533** | 科隆 1533 拉丁首版（`PD`）、EEBO-TCP A26565（`CC0-1.0`） | 6 | 7 枚行星幻方、13 重神圣数梯、22 组字母对照、63 条拉英对读自然魔法物性/熏香、21 枚原版木刻行星本印与善恶灵符 |
| **迪伊以诺 1580 年代** | Sloane MS 3188 / 3189 / 3191、Casaubon 1659 | 17 | 30 以太界、91 总督 + 91 托勒密地理映射、182 条总督路径、1248 格瞭望塔、400 双谱系隔离瞭望塔实体、49 叶《神言之书》目录 |
| **所罗门钥匙 1889** | Mathers 1889（`PDM`）、Gollancz 1914（`PD`） | 7 | 44 枚护符、卷一 18 章 + 卷二 23 章完备仪轨（101 条 WLC 经文外键）、60 条多抄本与希伯来本异文校勘 |
| **Picatrix 拉丁抄本** | 克拉科夫 BJ 793（`PD`）、《赫耳墨斯十五恒星书》1508（`PD`） | 6 | 36 旬星、28 月宿、15 颗贝赫尼恒星 + 15 条赫耳墨斯拉丁母本对照、49 幅行星护符图像志、7 篇七曜祝祷与熏香配方 |
| **古北欧卢恩** | 乌普萨拉 Rundata（`ODbL-1.0`）、Zoega 1910、Dickins 1915 | 3 | 1,730 条三时代铭文、77 节卢恩诗歌、29,951 个词条 |
| **古典卡巴拉** | 《形成之书》（1562/1884 `PD`）、Kalisch 1877、Westcott 1887、Kircher 1652 | 6 | 全六章 64 节经文、10 原质、22 路径三传本拓扑（Gra/Ari/Kircher）、22 字母三传本、72 神名、231 门 |
| **中世纪土占术** | Cattan 1591（`PD`）、Pseudo-Agrippa & Gerard 1655（`CC0-1.0`） | 4 | 16 卦象（8 偶裁判卦）、16 宫庭位、192 条宫位断语、128 组 $GF(2)^4$ 法庭三联断语 |
| **文艺复兴炼金术** | Ruland 1612 & Sommerhoff 1701（`CC-BY-4.0`）、Ripley 1591、Gessmann 1906（`PD`）、Maier 1618（`PDM`）、EMLAP（`CC-BY-SA-4.0`） | 6 | 20,574 词条、123 单线符号、12 道工序、86 条 *Decknamen* 隐语消歧（零 SA 污染）、50 枚《逃逸的阿塔兰忒》六行拉丁铭诗与三声部赋格徽章、100 部 EMLAP 印本 |
| **希腊与科普特魔法纸莎草 PGM** | DCLP EpiDoc（`CC-BY-3.0`）、Kenyon 1893（`PD`）、Butler（`PD`）、Kyprianos（`ODbL-1.0`） | 6 | 216 组《荷马神谕》、168 篇 PGM/*Suppl.Mag.* 原文、60 篇科普特文献、48 条魔词、14 图形阵、24 环端符号 |
| **共用 / 圣经底座** | 经 `morphhb` 取 WLC（`CC-BY-4.0`） | 7 | 31 部见证本、9 个体系、23,213 节经文及其数值 |

`tradition_certifications` 记录 **9/9 `verified_canon`**。`--strict-canon` 一旦发现核级、图版数或矢量不变量漂移就
拒绝构建。完整架构见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

### 真神之印 · 双面

正面：外七边形 49 格天使阵列、7 枚带嵌入数字的秘密神名、四阶 28 位光明天使（`{7/2}` 笔画步长长度 `[1..7]`
守恒）、`Zabathiel` 及其 7 槽、5 分拆 `Pentagram` 天使，中心 `Levanael` 十字——全部为纯 `<path>`，
**0 白色遮罩、0 交点穿刺线**。背面：`AGLA` 五重十字（`render_sigillum_reverse_svg`），可直接导出双面 DXF/PDF、双面沉金 PCB 或双面浮雕 3D STL。

## 快速上手

```bash
git clone https://github.com/deepseekmaid/hermetic-canon-db.git
cd hermetic-canon-db
python -m venv .venv && . .venv/bin/activate    # Windows：.venv\Scripts\activate
pip install --upgrade pip "setuptools>=77.0.3"
pip install -e ".[fabrication]"
```

### 路线 ① — 下载已验证数据库，直接启动 MCP 服务

```bash
# 一键拉取并校验至 ~/.cache/hermetic-canon-db/v6.0.0/canon.sqlite：
hermetic-canon-mcp --fetch-db
# 或从 https://github.com/deepseekmaid/hermetic-canon-db/releases/tag/v6.0.0 手动解压：
xz -dk hermetic-canon-db-v6.0.0-canon.sqlite.xz -c > dist/canon.sqlite
hermetic-canon-mcp                                              # 默认 stdio 模式
hermetic-canon-mcp --transport streamable-http --stateless      # 本地回环 127.0.0.1:8000 无状态 HTTP 模式
```

### 路线 ② — 从一手文献开始确定性重建

```bash
python scripts/build_all_canon.py --fetch-upstream --all-books --strict-canon --with-visual-qa
python scripts/build_static_inspector.py          # -> dist/inspector/index.html + wasm/ + strokes/（全 9 体系 205 个离线文件）
```

`--fetch-upstream` 按需拉取开放许可语料（不入 Git），并用 6 份固定 SHA-256 清册逐份核对。

### MCP 客户端配置

```json
{
  "mcpServers": {
    "hermetic-canon": {
      "command": "hermetic-canon-mcp",
      "env": { "HERMETIC_CANON_DB": "./dist/canon.sqlite", "HERMETIC_SVG_OUT": "./dist/mcp_outputs" }
    }
  }
}
```

## 在线图鉴与 SQLite-WASM 68 表工作台

**https://deepseekmaid.github.io/hermetic-canon-db/** —— 零外链双页签离线工作台：集成全 9 体系 100 枚单线运笔动画图鉴与内置 `sql.js@1.13.0`（MIT）浏览器端 68 表 SQL/FTS5 全库检索器（离线包共 `205` 个文件；GitHub Pages `--bundle-wasm-db` 形态共 `207` 个文件）。

## 许可

| 资产 | 许可 |
| --- | --- |
| 代码、模式、文档（`mcp_server/`、`scripts/`、`schema/`、`tests/`、`docs/`） | **Apache-2.0**（默认星历引擎为 MIT 许可的 `astronomy-engine`，默认安装零 AGPL-3.0 依赖）。见 [LICENSE](LICENSE) 与 8 行精简 [NOTICE](NOTICE)。 |
| 历史语料数据 | 混合许可，见 [LICENSE-DATA.md](LICENSE-DATA.md) 与自动生成的 `dist/ATTRIBUTION.md`。`old_norse_runic_inscriptions` / `pgm_coptic_magical_texts` 的 ODbL-1.0 与 `alchemy_emlap_catalog` 的 CC-BY-SA-4.0 传染范围**仅限各自独立单表**，不及于程序代码。 |
| 随仓库字体（6 个 TTF）与 SQLite-WASM（`assets/wasm/`） | **SIL OFL-1.1**（[assets/fonts/OFL-1.1.txt](assets/fonts/OFL-1.1.txt)）与 **MIT**（[assets/wasm/LICENSE-MIT-sqljs.txt](assets/wasm/LICENSE-MIT-sqljs.txt)） |

## 引用

`CITATION.cff` 已激活 GitHub 的 *Cite this repository* 按钮：

```bibtex
@software{hermetic_canon_db_600,
  title  = {Hermetic Canon DB},
  author = {{Hermetic Canon DB contributors}},
  year   = {2026},
  version= {6.0.0},
  license= {Apache-2.0},
  url    = {https://github.com/deepseekmaid/hermetic-canon-db}
}
```

变更历史：[CHANGELOG.md](CHANGELOG.md)；贡献与底本准入：[CONTRIBUTING.md](CONTRIBUTING.md)；安全模型：[SECURITY.md](SECURITY.md)。
