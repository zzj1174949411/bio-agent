# Task88 PCA 样本分离度、潜在离群样本与未建模批次协变量自动质控诊断

**目标：**
1. **PCA 组间分离度与潜在离群/错标样本自动检测（`_compute_pca_qc_diagnostics`）**：
   - 自动解析 `pca.csv`（以及批次校正后的 `pca_batch_corrected.csv`），计算各分组在 PC1/PC2 主成分空间的质心距离与组内离散度比值（`separation_ratio` 与 `separation_level`: `strong` / `moderate` / `weak`）；
   - 自动识别偏离本组质心并落入对侧分组质心区域或超过组内离散阈值的潜在离群/错标样本（`outlier_samples`）。
2. **未建模批次协变量提示与批次校正增益评估**：
   - 自动扫描 `metadata.txt` 中除 `sample_id` 与主比较因子外的潜在协变量列（如 `batch`、`lane`、`plate`），当分析计划未指定 `batch` 协变量时记录 `unmodeled_covariates` 并给出建模建议；
   - 当存在 `pca_batch_corrected.csv` 时，对比校正前后组间分离度（`post_batch_separation_ratio`）。
3. **摘要与 HTML 报告集成（`_qc_diagnostics_section`）**：
   - 将结构化诊断写入 `analysis_summary.json` 的 `qc_diagnostics`；
   - 在 `report.html` 新增 `Quality Control & PCA Diagnostics` 诊断表。

## 步骤与复选框

- [x] 1. 在 `tests/integration/api/test_research_workbench.py` 编写含 1 个明显偏向 Control 表达谱的离群 Tumor 样本（`T3_outlier`）及未建模 `batch` 列的差异分析测试，断言 `summary["qc_diagnostics"]` 检出 `T3_outlier` 与 `unmodeled_covariates == ["batch"]`，并在 `report.html` 渲染 `Quality Control & PCA Diagnostics`，运行确认红灯。
- [x] 2. 在 `src/bioagent/services/research.py` 实现 `_compute_pca_qc_diagnostics` 与 `_qc_diagnostics_section` 并接入 `_enrich_summary` 和 `_report`。
- [x] 3. 运行 pytest、Ruff、mypy 确认全部绿灯。
- [x] 4. 更新本计划与 `docs/progress/current-state.md`（含 Task86–88 三任务整体复盘），精确暂存提交 Task88 并更新本地 8000 服务。
