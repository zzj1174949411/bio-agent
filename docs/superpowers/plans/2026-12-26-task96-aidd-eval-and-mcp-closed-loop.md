# Task 96: AIDD 模型划分评测、分布偏移归因与 3 层闭环 MCP 工具升级

**日期：** 2026-12-26
**分支 / 工作区：** `agent/bio-agent-mvp`（`.worktrees/bio-agent-mvp`）
**定位：** 面向「AI 制药 / 生信 Agent 工程师」与「AIDD 算法工程 / 模型评测」双线求职目标，将 `ABL1_OpenCADD` 的 3 层正交验证方法论（Layer 1 划分泛化评测与来源偏差归因、Layer 2 分子 QC/AD/PAINS/ADMET/跨架构分歧门控、Layer 3 MD 稳定性与 MM-GBSA 物理机制审计）沉淀为 Bio-Agent 可确定性执行、可人工审批（`ToolPolicy.CONFIRM`）、带 SHA-256 溯源的原生工具与 MCP 能力。

## 实施清单

- [x] **1. TDD 红灯测试**：新增 `tests/unit/test_aidd_eval.py` 覆盖 Random/Scaffold/Source 划分指标（MAE/RMSE/R²/Spearman/Bias/Debiased MAE/Out-of-AD）、架构反转检测、Source 组级系统偏差归因、MD/MM-GBSA 物理审计（构象漂移、极性去溶剂化代价、净电荷可比性警示、短时 MD 证据边界）及 `aidd_qc.py` 跨架构分歧与 ADMET 风险拦截；扩展 `tests/e2e/test_aidd_mcp_workflow.py` 覆盖新增 MCP 工具的 `ToolPolicy.CONFIRM` 审批与无路径泄露。
- [x] **2. 确定性 AIDD 模型评测与物理审计引擎（`src/bioagent/tools/aidd_eval.py`）**：实现 `run_aidd_split_eval`、`run_aidd_split_eval_demo`、`audit_md_mmpbsa`、`audit_md_mmpbsa_demo`，输出结构化 JSON、Markdown 报告与 SHA-256 `manifest.json`；内置示例严格锚定 `ABL1_OpenCADD` 已核实数据与证据边界（`3.2 ns` 短时 MD 不夸大、MM-GBSA 忽略熵变显式声明）。
- [x] **3. `aidd_qc.py` 跨架构分歧与 ADMET 风险门控**：向后兼容地支持可选列 `arch_disagreement`、`herg_prob`、`ames_prob`、`dili_prob`、`cyp_inhib_prob`、`log_s` 与 `max_arch_disagreement` 阈值，触发 `HIGH_ARCH_DISAGREEMENT`（路由至 `REVIEW_BORDERLINE`）及 `ADMET_*` 风险标记。
- [x] **4. 升级路径钉死本地 stdio MCP Server（`examples/mcp/aidd_audit_server.py`）与 CLI（`scripts/run_aidd_eval.py`）**：在现有 `aidd_molecule_audit` / `aidd_audit_smiles` 基础上新增 `aidd_eval_splits` 与 `aidd_audit_md_mmpbsa`（支持 `--oof-predictions` 与 `--md-summary` 路径钉死及零配置 ABL1 示例模式），同步更新 `skills/aidd-molecule-audit/SKILL.md` 与 `docs/aidd-audit-mcp.md`。
- [x] **5. 全量验证与文档提交**：运行受影响 pytest 套件、全仓 Ruff、mypy、`scripts/run_aidd_eval.py --demo` 实跑及 `git diff --cached --check`，更新 `docs/progress/current-state.md` 并精确提交 Task 96。
