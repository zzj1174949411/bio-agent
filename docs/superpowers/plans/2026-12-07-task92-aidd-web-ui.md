# Task92 AIDD 分子审计 API 与 LiveDesign 风格 Web UI 工作台

**目标：**
1. **确定性 AIDD 审计 API（`src/bioagent/api/aidd_routes.py`）**：
   - 在 `/api/v1/control-center/aidd` 下挂载受本地 Host/Origin/CSRF 保护的端点：`POST /demo`（一键运行内置 ABL1 激酶 10 分子示例库审计）、`POST /audit`（接收候选库 CSV 与可选训练集 CSV 上传 + 自定义阈值）、`GET /runs`（历史运行列表）、`GET /runs/{run_id}`（审计详情与 manifest）及 `GET /runs/{run_id}/artifacts/{name}`（安全下载 CSV / Markdown / JSON / `manifest.json`）。
2. **借鉴 LiveDesign / Benchling 科学筛选范式的 Web UI（`frontend/src/features/control-center/AiddAuditCenter.tsx` + `aidd-audit.css`）**：
   - 接入科研管理中台 `Dashboard.tsx` 的 `AIDD 分子审计`（`#aidd`）页签，并在 Agent 侧边栏提供直达入口；
   - 包含：**一键 ABL1 激酶示例与自定义 CSV 上传区**、**Evidence Boundary 与 SHA-256 产物导出条**、**6 阶段可视化筛选漏斗（Filtering Funnel）**、**按决策/风险筛选的候选分子高密度筛选表（含 Tanimoto 适用域 0.30/0.40 阈值刻度进度条、PAINS 警报徽章、高分域外冲突高亮）** 以及 **分子详情抽屉**。

## 步骤与复选框

- [x] 1. 在 `tests/integration/api/test_aidd_api.py` 与 `frontend/src/features/control-center/AiddAuditCenter.test.tsx` 编写后端 API 与前端交互测试，运行确认红灯。
- [x] 2. 实现 `src/bioagent/api/aidd_routes.py` 并挂载至 `app.py`；实现 `frontend/src/api/aidd.ts`、`AiddAuditCenter.tsx`、`aidd-audit.css`，并在 `Dashboard.tsx` 与 `ProjectSidebar.tsx` 接入导航。
- [x] 3. 运行后端 pytest、Ruff、mypy 及前端 Vitest、TypeScript 与生产构建确认全部绿灯。
- [x] 4. 更新本计划与 `docs/progress/current-state.md`，精确暂存提交 Task92，重启本机 8000 服务并在浏览器预览 `/control-center/#aidd`。
