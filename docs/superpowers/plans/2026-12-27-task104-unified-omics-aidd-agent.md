# Task 104: 生信 + AIDD 一体化 Agent 工作台与「步骤产物勾选审计」重构

**日期：** 2026-12-27
**分支 / 工作区：** `agent/bio-agent-mvp`（`.worktrees/bio-agent-mvp`）
**定位：** 消除 `/agent/`（生信对话）与 `/control-center/#aidd`（独立 AIDD 页）的割裂，将 AIDD 能力完整合体至 `/agent/` 主工作台，支持顶栏一键切换领域（`全领域 | 多组学生信 | AIDD 药物发现`），在右侧提供统一「步骤产物库」（预览/2D&3D 可视化/SHA-256 下载），并支持勾选任意一步产物文件直接交给 Agent 做确定性审计；管理中台回归 5 个纯运维中心。

## 实施清单

- [x] **1. TDD 红灯测试**：新增 `tests/integration/api/test_step_artifacts_and_audit_context.py` 与 `frontend/src/components/StepArtifactDrawer.test.tsx`，更新 `frontend/src/apps/control/Dashboard.test.tsx` 与 `KnowledgePortal.test.tsx`。
- [x] **2. 后端对话级步骤产物聚合与确定性审计摘要接口**：扩展 `src/bioagent/api/aidd_routes.py` 支持 `conversation_id` 关联与 `/pocket-run` 持久化；新增 `src/bioagent/api/step_artifact_routes.py`（`GET /step-artifacts`、`POST /artifact-audit-context`），接入 `app.py` 并继承 `local`/`server` 鉴权。
- [x] **3. 前端 `/agent/` 一键领域切换与快捷执行面板**：更新 `App.tsx`、`DryLabHome.tsx`、`ResearchPanel.tsx`（新增轻量 AIDD 快捷执行卡并自动绑定当前对话 `conversation_id`）。
- [x] **4. 统一「步骤产物库」与「勾选文件问 Agent 审计」**：新增 `StepArtifactDrawer.tsx`（整合 `FilePreview`、RDKit 2D 分子图、`AiddCharts`、`PocketViewer3D` 与多选复选框），打通 `ChatWorkspace.tsx` 与 `Composer.tsx` `@产物芯片` 及确定性审计上下文注入。
- [x] **5. 管理中台去冗余瘦身与旧 `#aidd` 跳转**：从 `Dashboard.tsx` 移除 `#aidd` 页签并自动重定向至 `/agent/?domain=aidd`，清理 `KnowledgePortal.tsx` 顶栏多余入口，下线冗余独立页 `AiddAuditCenter.tsx`。
- [x] **6. 全量验证、提交与推送**：跑通前后端全量测试、Ruff、mypy、Vite 构建，更新 `current-state.md` 与 `README.md`，提交 Task 104 并推送至 `origin/agent/bio-agent-mvp` 与 `origin/main`。
