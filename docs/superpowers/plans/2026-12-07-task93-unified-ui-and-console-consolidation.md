# Task93 统一全站科学工作台 UI、精简合并中台冗余信息与同窗口一体化导航

**目标：**
1. **统一全站视觉语言（Scientific Teal + Slate 设计体系）**：
   - 将 `/agent/`（`agent-shell.css`）、`/control-center/`（`dashboard.css`）、`/knowledge/`（`portal.css`）及 AIDD 审计台（`aidd-audit.css`）统一为同一套配色（深青绿主色 `#0f766e`、冷灰白画布 `#f6f8fb`、纯白卡片 `#ffffff`、1px 细边框 `#dbe3ef`、等宽数字对齐 `tabular-nums`）与一致的紧凑顶栏高度。
2. **消除管理中台冗余堆叠（`Dashboard.tsx` + `dashboard.css`）**：
   - 移除冗长的三层叠套顶栏（去掉大号数字时钟 `wall-clock` 与重复的 `wall-intro` 欢迎横幅），合并为一条 56px 紧凑一体化顶栏；
   - 将原先分散的 7 个页签精简合并为 **5 个核心中心**：
     1. `总览与任务`（合并全局核心指标、三大工作区直达卡、近期任务与展开式完整任务监控，去除重复的柱状图/环形图/独立来源卡墙）；
     2. `AIDD 分子审计`（`#aidd`）；
     3. `知识运营`；
     4. `模型与用量`（合并原 `模型与 API` 与 `用量与费用`，内部分段切换，兼容 `#models` 与 `#usage` 锚点）；
     5. `评测中心`（`#evaluations`）。
3. **同窗口无缝切换（告别频繁弹出新标签页）**：
   - 在 `/agent/` 顶栏（`App.tsx`）新增紧凑模块切换条（`生信对话` / `AIDD 审计` / `知识库` / `管理中台`），取消跨模块导航的 `target="_blank"`，让生信 Agent、AIDD 审计、知识库与管理中台形成统一单窗应用体验。

## 步骤与复选框

- [x] 1. 在 `frontend/src/apps/control/Dashboard.test.tsx` 新增中台精简合并与统一顶栏测试，运行确认红灯。
- [x] 2. 升级 `Dashboard.tsx`、`dashboard.css`、`agent-shell.css`、`App.tsx`、`ProjectSidebar.tsx`、`KnowledgePortal.tsx` 与 `portal.css`，统一设计语言并消除冗余信息。
- [x] 3. 运行全量前端 Vitest、TypeScript 类型检查与 Vite 生产构建确认全部绿灯。
- [x] 4. 更新本计划与 `docs/progress/current-state.md`，精确暂存提交 Task93 并推送 GitHub，重启本地 8000 服务并在浏览器实景验收统一后的 Agent 与中台页面。
