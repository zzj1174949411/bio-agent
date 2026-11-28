# Task84 生信数据清洗、GSM 元数据自动对齐、Top 生物学特征提炼与报告升级

**目标：**
1. **GSM 元数据 + 列名双模自动分组**：`_slice_single_matrix` 除了支持按列名/前缀与 `sample_groups` 匹配外，还支持结合 `GeoSource.samples` 的 `accession`、`title` 与 `characteristics` 自动将 `GSM*` 列（或含 GSM 编号的列）对齐到 `numerator` / `denominator` 分组。
2. **生信矩阵技术脏行清洗与整数规范化**：单表切分时自动过滤 HTSeq / STAR 的非基因技术统计行（`__no_feature`、`__ambiguous`、`__too_low_aQual`、`__not_aligned`、`__alignment_not_unique`、`N_unmapped`、`N_multimapping`、`N_noFeature`、`N_ambiguous`），并将 bulk 原始计数中的无损整数浮点文本（如 `120.0`）规范化为整数文本 `120`。
3. **Top 生物学发现自动提炼**：在 `ResearchService` 完成 R 分析后，从 `differential.csv`、`markers.csv`、`pathways.csv` 自动提取结构化 `top_up`、`top_down`、`top_markers`、`top_pathways` 写入 `analysis_summary.json` 与 `run.summary`，供聊天 Agent 直接解读。
4. **多组学 HTML 报告升级**：在 `_report()` 中引入响应式科研排版样式，并将 `top_up`、`top_down`、`top_markers`、`top_pathways` 渲染为直观的显著特征表格。

## 步骤与复选框

- [x] 1. 在 `tests/integration/api/test_research_workbench.py` 编写覆盖 GSM 元数据自动分组、STAR/HTSeq 脏行过滤、Top 显著特征提取及 HTML 报告表格渲染的失败测试并确认红灯。
- [x] 2. 在 `src/bioagent/services/research.py` 实现 GSM 元数据双模分组、脏行清洗、`_enrich_summary` Top 特征提炼与 `_report` 科研报告升级。
- [x] 3. 运行 pytest、Ruff、mypy 与前端测试门禁确认全部绿灯。
- [x] 4. 更新本计划、`docs/progress/current-state.md`，精确暂存并提交 Task84，重启本地 8000 服务验证。
