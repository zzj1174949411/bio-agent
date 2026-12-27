# Task 99: 实机 QA 发现的 P0/P1/P2/P3 全量 Bug 修复

**日期：** 2026-12-26
**分支 / 工作区：** `agent/bio-agent-mvp`（`.worktrees/bio-agent-mvp`）
**来源：** 生信与 AIDD 实机用户场景测评报告（`qa_report_bioinformatics.md`、`qa_report_aidd.md`）

## 实施清单

- [x] **1. TDD 红灯回归测试**：在 `tests/unit/test_aidd_eval.py` 新增断言验证无 `predicted_pic50` 的域外分子（如 `OOD_ACID`）必须在 `audit_flags` 中包含 `OUT_OF_DOMAIN`。
- [x] **2. 修复 P0 双向联动 403 竞态（`frontend/src/App.tsx`）**：新增 `projectsLoaded` 状态，确保 `?handoff=1` 在 `api.bootstrap()`（获取 CSRF）与 `refreshProjects()` 完成后再消费 `bioagent.workbench.handoff` 并自动复用现有项目创建/预填对话；支持传入干净对话标题（不再硬截断提示词）。
- [x] **3. 修复 P1 核心缺陷**：
  - `src/bioagent/tools/aidd_qc.py` + `aidd-audit.css`：域外分子始终写入 `OUT_OF_DOMAIN` 标记；为 `.aidd-flag.is-clean` 赋予清晰绿色样式，补全 `.aidd-ad-fill.is-in/.is-border/.is-out` 色彩与 `.aidd-funnel` 卡片间距边框。
  - `frontend/src/apps/control/Dashboard.tsx` + `dashboard.css`：在 `/control-center/` 顶栏补回常驻的「生信对话」与「知识库」导航链接。
  - `frontend/src/styles.css` + `agent-shell.css`：修复窄屏侧边栏 `.sidebar-popover` 向左溢出裁切。
- [x] **4. 清理 P2/P3 体验瑕疵（`AiddAuditCenter.tsx`、`DryLabHome.tsx`）**：修复 Layer 3 `关于` 抽屉字面反引号、统一 `Data` 数值表小数位与三联卡片头部对齐、历史下拉框附带 `run_id` 短码、`Reset` 清除旧报错、修正 Layer 3 空 CSV 提示按钮文案、优化搜索框 placeholder 与模板启动标题。
- [x] **5. 全量验证、提交与实机复验**：跑通后端 pytest/Ruff/mypy、前端全量 Vitest/Vite 构建，提交 Task 99，重启 8000 服务并在浏览器实测验证 `带着当前结果问智能体` 闭环通过。
