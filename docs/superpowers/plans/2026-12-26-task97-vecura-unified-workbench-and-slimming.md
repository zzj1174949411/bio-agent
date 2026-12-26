# Task 97: Vecura 风格统一科学工作台、干实验工具目录、3 层 AIDD 前端闭环与样式瘦身

**日期：** 2026-12-26
**分支 / 工作区：** `agent/bio-agent-mvp`（`.worktrees/bio-agent-mvp`）
**目标：** 融合 Vecura、LiveDesign 与 Tamarind Bio 的成熟产品交互，将 `/agent/`、`/control-center/`（含 `#aidd`）与 `/knowledge/` 彻底统一为同一套设计系统（抽取共享 `theme.css`、清理 `agent-shell.css` 历史蓝色冲突覆盖与 `styles.css` 死类），在 `/agent/` 新增干实验工具目录与 4 类一键科研模板，并在 `#aidd` 打通 Task 96 的 Layer 1（划分与偏移归因）和 Layer 3（MD/MM-GBSA 物理对比）可视化闭环。

## 实施清单

- [x] **1. TDD 红灯测试**：在 `tests/integration/api/test_aidd_api.py` 新增 `/eval-demo` 与 `/md-demo` 路由测试；新增 `frontend/src/features/home/DryLabHome.test.tsx` 测试 4 类科研模板、生物实体筛选、搜索与一键填入对话回调。
- [x] **2. 后端 Layer 1 / Layer 3 AIDD API**：在 `src/bioagent/api/aidd_routes.py` 新增 `POST /api/v1/control-center/aidd/eval-demo` 与 `POST /api/v1/control-center/aidd/md-demo`（继承现有 CSRF / Host 保护）。
- [x] **3. 全站共享设计令牌与样式瘦身**：新增 `frontend/src/theme.css` 并由 `main.tsx`、`apps/control/main.tsx`、`apps/knowledge/main.tsx` 共同引入；删除 `agent-shell.css` 中第 47–80 行遗留蓝色冲突覆盖规则与重复定义；清理 `styles.css` 中 4 个无引用死类与旧版森林绿 `:root` 变量；统一 `KnowledgePortal.tsx` 顶栏 4 模块导航。
- [x] **4. Vecura 风格干实验首页目录 + 3 层 AIDD 工作台**：新增 `frontend/src/features/home/DryLabHome.tsx` + `dry-lab-home.css` 并接入 `App.tsx`（未选对话时展示，且顶栏支持「干实验目录」随时切换，点击模板/工具一键创建或预填对话）；在 `AiddAuditCenter.tsx` 与 `api/aidd.ts` / `api/client.ts` 新增 Layer 1（架构反转卡片 + 划分对照表 + Source 组归因进度条）与 Layer 3（Imatinib/Regorafenib/Cabozantinib 并排物理卡片 + 短时 MD/净电荷边界警示条）页签。
- [x] **5. 全量验证与三任务复盘提交**：运行后端 pytest、Ruff、mypy，前端全量 Vitest、`tsc --noEmit` 与 Vite 构建；更新计划、`docs/progress/current-state.md`（含 Task 95–97 整体复盘）并精确提交。
