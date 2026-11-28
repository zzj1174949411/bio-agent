# Task85 基因 ID 自动转换与功能注释（Ensembl ↔ Gene Symbol）

**目标：**
1. **离线 Ensembl → Gene Symbol / Gene Name 自动注释**：在 `src/bioagent/services/research.py` 中实现 `_resolve_gene_annotations`，支持自动剥离 Ensembl 版本后缀（如 `ENSG00000141510.15` → `ENSG00000141510`），优先结合本机已安装的 Bioconductor `org.Hs.eg.db` SQLite 库（只读模式）与内置人类核心基因注释表，毫秒级解析 `gene_symbol` 与 `gene_name`。
2. **结果表、摘要与 HTML 报告全面展示 Gene Symbol**：
   - 当 `differential.csv` / `significant.csv` 包含人类 Ensembl 基因 ID 时，自动补充 `gene_symbol` 与 `gene_name` 列；
   - `analysis_summary.json` 的 `top_up` / `top_down` 条目自动携带 `gene_symbol` 与 `gene_name`，供聊天 Agent 直接回答具体的基因符号（如 `TP53`、`EGFR`、`TSPAN6`）；
   - `report.html` 的 `Top Differentially Expressed Features` 表格增加 `Gene Symbol` 列展示。

## 步骤与复选框

- [x] 1. 在 `tests/integration/api/test_research_workbench.py` 编写带版本号 Ensembl ID（如 `ENSG00000141510.15`、`ENSG00000146648.9`、`ENSG00000000003`）的差异表达测试，断言 `differential.csv`、`summary["top_up"]` 与 `report.html` 自动包含 `TP53`、`EGFR`、`TSPAN6` 等 `gene_symbol`，运行确认红灯。
- [x] 2. 在 `src/bioagent/services/research.py` 实现 `_resolve_gene_annotations` 并在 `_enrich_summary` 与 `_top_features_section` 中注入 `gene_symbol` / `gene_name`。
- [x] 3. 运行 pytest、Ruff、mypy 确认全部绿灯。
- [x] 4. 更新本计划与 `docs/progress/current-state.md`（含 Task83–85 三任务整体复盘），精确暂存提交 Task85 并更新本地 8000 服务。
