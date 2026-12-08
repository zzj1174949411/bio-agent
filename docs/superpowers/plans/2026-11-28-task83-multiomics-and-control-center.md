# Task83 多组学全流程一键导入、单表自动分组规划与中台双向联动

**目标：**
1. 打通五类组学（批量转录组 `edger`/`limma-voom`、单细胞 `scrna`、空间转录组 `spatial`、蛋白质组 `proteomics`、基因组 `genome`）在公开数据目录中的一键导入（`importable=True`）与审批分析闭环；扩展聊天卡片展示各组学核心图表链接。
2. 增强已下载单矩阵文件的表头与分组前缀检查，支持 `PlanResearchAction` / `ResearchService.propose_from_geo` 直接从单个已下载的 GEO 计数/丰度矩阵按 `sample_groups` 或组名列前缀自动提取双组子矩阵并生成 `metadata.txt` 进入待审批状态；同步更新主 System Prompt 明确已注册的 9 类多组学分析能力。
3. 打通管理中台（`/control-center/`）与 Agent 工作台（`/agent/`）的双向联动：中台任务快照携带 `project_id` 与 `conversation_id`（含 `bioagent`、`research`、`workflow`），中台任务详情与概览支持一键跳转到对应 Agent 对话，Agent 工作台支持 `?project=...&chat=...` URL 参数直达对应对话并在顶栏提供中台入口。

## 步骤与复选框

- [x] 1. 编写后端（公开五类组学导入、GEO 单表自动分组规划、中台任务对话 ID）与前端（中台打开 Agent 对话链接、URL 参数定位对话、多组学结果链接）失败测试并确认红灯。
- [x] 2. 实现五类组学公开数据导入（`research_sources.py`）、单表样本列完整检查与自动切表分组（`input_inspection.py`、`actions.py`、`research.py`、`turns.py`）。
- [x] 3. 实现中台与 Agent 双向联动（`control_center/models.py`、`control_center_routes.py`、`controlCenter.ts`、`ControlCenter.tsx`、`Dashboard.tsx`、`App.tsx`、`ChatResearch.tsx`）。
- [x] 4. 运行 pytest、Ruff、mypy、Vitest、TypeScript typecheck 与前端 production build 验证全部绿灯。
- [x] 5. 热更新本地 8000 服务、更新本计划与 `docs/progress/current-state.md`，精确暂存并提交 Task83。
