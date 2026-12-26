# Task 98: 通用左右分屏 ToolWorkbench 框架、AIDD 三工具真实上传/图表/产物与「带结果问智能体」双向联动

**日期：** 2026-12-26
**分支 / 工作区：** `agent/bio-agent-mvp`（`.worktrees/bio-agent-mvp`）
**目标：** 借鉴 Vecura 左右分屏干实验工作台与多标签输出架构，抽象可复用的通用 `ToolWorkbench` 框架（后续 DESeq2/ORA/Seurat 均可直接复用），将 AIDD 3 个核心工具（分子筛选/多行 SMILES 审计、模型划分评测与偏移归因、MD/MM-GBSA 物理审计）全部升级为支持自定义数据上传、参数配置、SVG 交互式图表、报告与 SHA-256 产物下载的完整工具台，并打通「带着真实 `run_id` 与证据边界问 Agent」的双向闭环。

## 实施清单

- [x] **1. TDD 红灯测试**：扩展 `tests/integration/api/test_aidd_api.py` 覆盖 `POST /smiles`（多行 SMILES 直接审计）、`POST /eval-splits`（上传自定义 OOF CSV + `run_id` + `manifest.json` 下载）、`POST /md-audit`（上传自定义 MD CSV + `run_id` + `manifest.json` 下载）及 `/eval-demo`、`/md-demo` 持久化 `run_id`；新增 `frontend/src/components/ToolWorkbench.test.tsx` 测试通用左右分屏工作台壳层。
- [x] **2. 后端 AIDD 真实上传与持久化路由（`src/bioagent/api/aidd_routes.py`）**：新增 `POST /smiles`、`POST /eval-splits`、`POST /md-audit`，并让 `/eval-demo` 与 `/md-demo` 同样写出带 `run_id` 与 SHA-256 `manifest.json` 的真实产物（严格保留 `ABL1 13 折已核实摘要` 证据边界，不伪装成原始 OOF 重算）；扩展产物下载白名单支持 split-eval 与 md-audit JSON/MD 文件。
- [x] **3. 通用可复用 `ToolWorkbench` 框架与 SVG 科学图表组件（`frontend/src/components/ToolWorkbench.tsx`、`tool-workbench.css`、`frontend/src/features/control-center/AiddCharts.tsx`）**：提供标准化左输入（`Input`/`Advanced` + `免费试用`/`Reset`/`运行`）+ 右多标签输出（`Analysis`/`Data`/`Report`/`Files`）+ 顶部 `关于` 溯源抽屉 + `带着当前结果问智能体` 按钮；实现零依赖 SVG 架构反转分组柱状图、Source 组 `|Bias|/MAE` 条形图与 MM-GBSA 能量拆解对比图。
- [x] **4. 3 工具 AIDD 工作台与 `/agent/` 双向交接（`AiddAuditCenter.tsx`、`aidd-audit.css`、`api/aidd.ts`、`api/client.ts`、`App.tsx`）**：基于 `ToolWorkbench` 重构 3 个 AIDD 工具（含多行 SMILES 实时计数输入、OOF/MD 自定义 CSV 上传、修复窄屏徽章溢出）；点击「带着当前结果问智能体」通过 `sessionStorage` + `/agent/?handoff=1` 将真实 `run_id`、核心指标与证据边界预填进 Agent 对话。
- [x] **5. 全量验证与提交**：运行后端 pytest、Ruff、mypy，前端全量 Vitest、`tsc --noEmit` 与 Vite 构建，更新计划与 `docs/progress/current-state.md` 并精确提交 Task 98。
