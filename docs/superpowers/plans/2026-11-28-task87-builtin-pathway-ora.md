# Task87 内置核心生物学通路库与差异表达自动功能富集（ORA）及报告集成

**目标：**
1. **内置核心 Hallmark / KEGG 生物学通路基因集（`_BUILTIN_PATHWAYS`）**：在 `src/bioagent/services/research.py` 中内置 8 条核心人类生物学信号通路（`HALLMARK_P53_PATHWAY`、`KEGG_EGFR_RAS_MAPK_SIGNALING`、`HALLMARK_G2M_CELL_CYCLE_CHECKPOINT`、`HALLMARK_DNA_REPAIR_HOMOLOGOUS_RECOMBINATION`、`HALLMARK_INFLAMMATORY_INTERFERON_RESPONSE`、`HALLMARK_EPITHELIAL_MESENCHYMAL_TRANSITION`、`HALLMARK_PI3K_AKT_MTOR_SIGNALING`、`HALLMARK_APOPTOSIS`），并扩充 `_CORE_HUMAN_ENSEMBL` 支持核心通路基因的 Ensembl ID 离线映射。
2. **双模通路富集摘要（自定义 `pathways.csv` + 内置单侧超几何 ORA 自动兜底）**：
   - 若运行已生成 `pathways.csv`（用户上传了自定义 `.gmt`），自动提取显著富集通路写入 `summary["top_pathways"]`；
   - 若未上传 `.gmt`，对 `differential.csv` 中完成差异检验与 Gene Symbol 转换的上下调显著基因自动执行单侧超几何检验（Over-Representation Analysis）与 Benjamini-Hochberg FDR 校正，输出 `pathway`、`direction`、`overlap`、`pathway_size`、`pvalue`、`padj` 与 `genes` 到 `summary["top_pathways"]`。
3. **HTML 报告新增通路富集表（`_top_pathways_section`）**：
   - 在 `report.html` 中新增 `Enriched Biological Pathways (ORA)` 表格，展示显著富集的信号通路、方向（`up` / `down`）、重叠比、P 值、FDR 及匹配到的差异基因 Symbol。

## 步骤与复选框

- [x] 1. 在 `tests/integration/api/test_research_workbench.py` 编写差异表达自动通路富集测试（不上传 `.gmt`，对含 EGFR/KRAS/BRAF/MYC 上调与 BRCA1/BRCA2/RAD51/ATM 下调的计数表运行 `edger`，断言 `summary["top_pathways"]` 与 `report.html` 自动检出 `KEGG_EGFR_RAS_MAPK_SIGNALING` 上调富集与 `HALLMARK_DNA_REPAIR_HOMOLOGOUS_RECOMBINATION` 下调富集），运行确认红灯。
- [x] 2. 在 `src/bioagent/services/research.py` 实现 `_BUILTIN_PATHWAYS`、`_enrich_pathways` 与 `_top_pathways_section` 并接入 `_enrich_summary` 和 `_report`。
- [x] 3. 运行 pytest、Ruff、mypy 确认全部绿灯。
- [x] 4. 更新本计划与 `docs/progress/current-state.md`，精确暂存提交 Task87 并更新本地 8000 服务。
