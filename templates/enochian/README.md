# 迪伊以诺真值原稿导入模板

按以下格式放入人工/联网核校后的原稿文件后，运行 `scripts/build_all_canon.py --strict-canon` 即可自动完成 22×7+2=156 互斥密铺、PARAOAN+L 8 余格守恒与 40 格跳步自动机数学终审：

1. `air.tsv`, `water.tsv`, `earth.tsv`, `fire.tsv`：每份严格 13 行 × 12 列（空格或 Tab 分隔），第 7 行（索引 6）须分别为 `OROIBAHAOZPI`、`MPHARSLGAIOL`、`MORDIALHCTGA`、`OIPTEAAPDOCE`。
2. `governors_91.tsv`：Tab 分隔表头：`governor_number	name	table_spelling_variant	aethyr_number	aethyr_name	home_domain	earth_region	ministers	discrepancy_note`（共 91 行）。
3. `sigillum_verified.json`：遵循 `schema/sigillum_dei_aemeth.schema.json`，包含 Sloane MS 3188 40 格跳步外环与 7×7 `Tabula Collecta`。
