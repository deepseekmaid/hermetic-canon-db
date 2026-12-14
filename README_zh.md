**[English](README.md)** | 简体中文

<p align="center"><img src="dist/svg_outlined/enochian_sigillum_dei_aemeth.svg" alt="真神之印正面，9 层" width="320"></p>

# Hermetic Canon DB（西方秘传经典规则库）

[![CI](https://github.com/deepseekmaid/hermetic-canon-db/actions/workflows/canon-ci.yml/badge.svg)](https://github.com/deepseekmaid/hermetic-canon-db/actions/workflows/canon-ci.yml) [![Release](https://github.com/deepseekmaid/hermetic-canon-db/actions/workflows/release.yml/badge.svg)](https://github.com/deepseekmaid/hermetic-canon-db/actions/workflows/release.yml) [![Pages](https://github.com/deepseekmaid/hermetic-canon-db/actions/workflows/pages.yml/badge.svg)](https://github.com/deepseekmaid/hermetic-canon-db/actions/workflows/pages.yml) [![License: Apache-2.0 (Code) / Multi-License (Data)](https://img.shields.io/badge/license-Apache--2.0%20(code)%20%2F%20multi--license%20(data)-blue)](LICENSE-DATA.md) [![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB)](pyproject.toml) [![MCP](https://img.shields.io/badge/MCP-25%20tools-6E4AFF)](mcp_server/server.py) [![Canon](https://img.shields.io/badge/canon-5%2F5%20verified-brightgreen)](docs/ARCHITECTURE.md)

一套**可核验、许可已审计**的古典西方秘传规则库，以及把每一行数据变成实物的一整套制造管线：
确定性 SVG、可直接进 CNC 的 DXF、1:1 印刷级 PDF。**没有任何内容由语言模型生成**：每一行都指到一位见证本，
每一张图都能被哈希复核。

- **35 张 SQLite 核心表**，横跨五大体系，全部达到 `verified_canon`（已核校经典）。
- **25 个工具的 MCP 服务**（`stdio`）：先给证据再给结论，查不到就明确说查不到。
- **69 枚离线交互图鉴**：[在线图鉴](https://deepseekmaid.github.io/hermetic-canon-db/)。
- **真神之印双面制造**：正面 9 层，背面 `AGLA` 五重十字。
- **v4.0.2-fix (1.0.2.post1)** — 全部 25 个 MCP 工具在协议入口全面启用严格类型校验（`StrictBool` / `StrictInt` / 禁止布尔冒充数值），在保持 JSON Schema 不变的前提下堵死宽松类型转换绕过运行时守卫的缺口。
- **v4.0.2 (Wave 4A/4B/4C)** — 五套单线 *Ductus* 字库覆盖 50 个卢恩、27 个希伯来 STAM 字母、88 个 Hershey 字形、Plate XV 的 66 个秘字和 21 个从右向左书写的以诺字母。跨五大体系语义编译器支持所罗门 44 枚护符的圆弧逻辑 RTL、真神之印双序、贝赫尼 15 星与七王论 9 器。可逐笔播放动画 SVG，或通过 HTTP 和本地 file 协议回放 69 枚分片图鉴。单线 DXF、三机种 G-code（绘图笔、激光、CNC V 刻）及 HPGL 均保留原笔顺，不做 TSP 重排。

## 预览 · 仓库内四枚图版

| 真神之印（正面 9 层） | 所罗门钥匙 · 火星第六枚 |
| --- | --- |
| <img src="dist/svg_outlined/enochian_sigillum_dei_aemeth.svg" width="260" alt="真神之印正面"> | <img src="dist/svg_outlined/solomon_mars_06.svg" width="260" alt="火星第六枚"> |
| **Picatrix · 贝赫尼第七星** | **七王论 · 圣表** |
| <img src="dist/svg_behenian/picatrix_behenian_07.svg" width="260" alt="贝赫尼第七星"> | <img src="dist/svg_heptarchia/enochian_heptarchia_tabula_sancta.svg" width="260" alt="圣表"> |

四枚图版均由「文字转轮廓」管线直接产出：字体已固定、无 `<text>` 元素、无位图环节。

## 规模 · 五大体系 35 张核心表

| 体系 | 一手见证本 | 表数 | 要点 |
| --- | --- | --- | --- |
| **阿格里帕 1533** | EEBO-TCP A26565（`CC0-1.0`） | 4 | 7 枚行星幻方、13 重神圣阶层、22 组字母对照 |
| **迪伊以诺 1580 年代** | Sloane MS 3188 / 3191、Casaubon 1659 | 14 | 30 以太界、91 总督、182 条总督路径、1248 格守望塔、1232 个钥匙词 |
| **所罗门钥匙 1889** | Mathers 1889（`PDM`） | 4 | 44 枚护符、42 节护符经文、14 条第二书仪式 |
| **Picatrix 拉丁抄本** | 克拉科夫 BJ 793（`PD`） | 3 | 36 旬星、28 月宿、15 颗贝赫尼恒星 |
| **古北欧卢恩** | 乌普萨拉 Rundata（`ODbL-1.0`）、Zoega 1910、Dickins 1915 | 3 | 150 条铭文、61 节卢恩诗歌、29,951 个词条 |
| **共用 / 圣经底座** | 经 `morphhb` 取 WLC（`CC-BY-4.0`） | 7 | 10 位见证本、5 个体系、23,213 节经文及其数值 |

`tradition_certifications` 记录 **5/5 `verified_canon`**。`--strict-canon` 一旦发现核级、图版数或矢量不变量漂移就
拒绝构建。完整架构见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

### 真神之印 · 双面

正面：外七边形 49 格天使阵列、7 枚带嵌入数字的秘密神名、四阶 28 位光明天使（`{7/2}` 笔画步长长度 `[1..7]`
守恒）、`Zabathiel` 及其 7 槽、5 分拆 `Pentagram` 天使，中心 `Levanael` 十字——全部为纯 `<path>`，
**0 白色遮罩、0 交点穿刺线**。背面：`AGLA` 五重十字（`render_sigillum_reverse_svg`），因此这枚封印是可雕刻、
可印刷的**双面器物**，而不是一张海报。

## 快速上手

`scripts/`、`assets/fonts/`、`traditions/` 都在仓库根目录，所以必须**克隆后安装**，不能只装一个 wheel：

```bash
git clone https://github.com/deepseekmaid/hermetic-canon-db.git
cd hermetic-canon-db
python -m venv .venv && . .venv/bin/activate    # Windows：.venv\Scripts\activate
pip install --upgrade pip "setuptools>=77.0.3"
pip install -e ".[fabrication]"
```

### 路线 ① — 下载已验证数据库，直接起 MCP

```bash
# 从 https://github.com/deepseekmaid/hermetic-canon-db/releases/latest 下载
xz -dk hermetic-canon-db-v4.0.2-fix-canon.sqlite.xz -c > dist/canon.sqlite
export HERMETIC_CANON_DB="$PWD/dist/canon.sqlite"
hermetic-canon-mcp          # 或：python -m mcp_server.server
```

### 路线 ② — 从一手文献开始确定性重建

```bash
python scripts/build_all_canon.py --fetch-upstream --all-books --strict-canon --with-visual-qa
python scripts/build_static_inspector.py          # -> dist/inspector/index.html + strokes/（69 枚印章共 140 文件；GitHub Release 下载 hermetic-canon-db-<tag>-inspector.zip 解压后双击 index.html 即可离线回放）
```

`--fetch-upstream` 按需拉取两套体积较大的开放许可语料（不入 Git），并用 6 份固定 SHA-256 清册逐份核对。

### MCP 客户端配置

```json
{
  "mcpServers": {
    "hermetic-canon": {
      "command": "hermetic-canon-mcp",
      "env": { "HERMETIC_CANON_DB": "./dist/canon.sqlite", "HERMETIC_SVG_OUT": "./dist/mcp_outputs" }
    },
    "hermetic-canon-python": {
      "command": "python",
      "args": ["-m", "mcp_server.server"],
      "env": { "HERMETIC_CANON_DB": "./dist/canon.sqlite", "HERMETIC_SVG_OUT": "./dist/mcp_outputs" }
    }
  }
}
```

## 在线图鉴

**https://deepseekmaid.github.io/hermetic-canon-db/** —— 69 枚图版（45 核心 + 15 贝赫尼 + 9 七王论），内置 JavaScript 回放器，无外部依赖。离线使用时请解压完整图鉴 ZIP，保留 `strokes/` 目录并打开 `index.html`。

## 许可

| 资产 | 许可 |
| --- | --- |
| 代码、模式、文档（`mcp_server/`、`scripts/`、`schema/`、`tests/`、`docs/`） | **Apache-2.0**，含第 3 条显式专利授权与专利诉讼终止条款。见 [LICENSE](LICENSE) 与 8 行精简 [NOTICE](NOTICE)。 |
| 历史语料数据 | 混合许可，见 [LICENSE-DATA.md](LICENSE-DATA.md) 与自动生成的 `dist/ATTRIBUTION.md`。`old_norse_runic_inscriptions` 的 ODbL-1.0 传染范围**仅限该衍生表**，不及于程序代码。 |
| 随仓库字体（6 个 TTF、4 个家族） | **SIL OFL-1.1** —— [assets/fonts/OFL-1.1.txt](assets/fonts/OFL-1.1.txt) |

## 引用

`CITATION.cff` 已激活 GitHub 的 *Cite this repository* 按钮：

```bibtex
@software{hermetic_canon_db_402fix,
  title  = {Hermetic Canon DB},
  author = {{Hermetic Canon DB contributors}},
  year   = {2026},
  version= {4.0.2-fix},
  license= {Apache-2.0},
  url    = {https://github.com/deepseekmaid/hermetic-canon-db}
}
```

变更历史：[CHANGELOG.md](CHANGELOG.md)；贡献与底本准入：[CONTRIBUTING.md](CONTRIBUTING.md)；安全模型：[SECURITY.md](SECURITY.md)。

