# Task86 单细胞自动细胞类型注释、内置标准 Marker 签名与报告集成

**目标：**
1. **内置标准细胞类型 Marker 基因集与自动亚群注释**：在 `src/bioagent/services/research.py` 中内置人类免疫与常见组织核心细胞类型 Marker 签名库（`_CANONICAL_CELL_SIGNATURES`，覆盖 `T cell`、`CD8+ T / Cytotoxic T cell`、`NK cell`、`B cell`、`Monocyte / Macrophage`、`Dendritic cell`、`Megakaryocyte / Platelet`、`Epithelial cell`、`Fibroblast / Stromal`、`Endothelial cell`）。
2. **双模注释汇总（自定义 `.gmt` 优先 + 内置标准 Marker 自动打分兜底）**：
   - 当用户提供 `gene_sets.gmt` 生成 `signature_scores.csv` 时，自动提取各 Cluster 的最优候选标签（`candidate == TRUE`）；
   - 当用户未提供 `.gmt` 时，自动结合 `markers.csv`（并支持 Ensembl ID 自动转 Gene Symbol）与内置标准 Marker 签名库计算各 Cluster 的匹配 Marker 与预测细胞类型，同时统计 `clusters.csv` 中各簇细胞数 `cell_count`，写入 `analysis_summary.json` 的 `cluster_annotations`。
3. **单细胞 HTML 报告与公开 PBMC 参考集增强**：
   - 在 `report.html` 中新增 `Single-Cell Cluster Annotations & Top Markers` 表格，展示每个 Cluster 的细胞数量、预测细胞类型、Top Marker 基因与匹配签名基因；
   - 在 `src/bioagent/services/research_sources.py` 的 `_build_mex_public` 中为 `10x-pbmc-3k-reference` 注入真实 PBMC T 细胞（`CD3D`、`CD3E`、`IL7R`、`CCR7`）与 B 细胞（`MS4A1`、`CD79A`、`CD79B`、`CD19`）Marker 基因，使一键导入公开单细胞数据即可跑出真实细胞类型注释。

## 步骤与复选框

- [x] 1. 在 `tests/integration/api/test_research_workbench.py` 编写单细胞自动细胞类型注释测试（不上传 `.gmt`，测试公开 PBMC 导入或含 `CD3D`/`MS4A1` 的单细胞矩阵自动产出 `cluster_annotations` 并在 `report.html` 中渲染 `T cell` 与 `B cell`），运行确认红灯。
- [x] 2. 在 `src/bioagent/services/research.py` 与 `src/bioagent/services/research_sources.py` 实现 `_CANONICAL_CELL_SIGNATURES`、`_annotate_scrna_clusters`、`_cluster_annotations_section` 及 PBMC 参考集 Marker 基因。
- [x] 3. 运行 pytest、Ruff、mypy 确认全部绿灯。
- [x] 4. 更新本计划与 `docs/progress/current-state.md`，精确暂存提交 Task86 并更新本地 8000 服务。
