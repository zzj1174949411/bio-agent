# Task80.1 中台与 Agent 任务接通

用户于 2026-11-23 反馈新页面数据为空，要求 Agent 任务能在管理中台看到。本任务承接 Task80 的现场反馈，优先于后续编号。工作区为既有 `agent/bio-agent-mvp`。

## 已确认原因

8342 使用 Task80 独立数据库。原 8000 当前没有监听。中台 snapshot 只读取原 RunRepository 和 RAG，遗漏 WorkflowStore 及 ResearchService 持久化记录。

## 实施与验收

- [x] 先运行失败测试，复现科研运行与工作流遗漏、首页指标漏计及来源标签错误。
- [x] 增加只读持久记录适配器，工作流仅显示最新修订，逐来源隔离读取错误。完成记录保留来源状态证据语义。GET 不推进或批准任务。
- [x] 前端统一展示四种来源，首页指标覆盖三类 Agent 分析，保留筛选、刷新和原审批入口。有历史记录时收起新建表单，让历史和运行状态先进入可见区域。
- [x] 运行定向 Python、Vitest、Playwright、Ruff、mypy、TypeScript 与隔离构建，记录真实结果。
- [x] 备份原数据库与静态文件。核对无活跃任务后恢复统一 8000 服务，共用原项目、知识库和模型配置。将已验收公开数据示例的项目、聊天及科研运行按原 ID 无覆盖导入，保留原审批与全部产物哈希。
- [x] 浏览器确认中台、Agent、知识库共用原数据，原记录保持，公开论文任务在中台可见。检查来源筛选、刷新和报告下载。
- [x] 更新进度，精确暂存，适用 pre-commit 与 `git diff --cached --check` 后单独提交 Task80.1。

## 文件范围

后端 `control_center/models.py`、`control_center/service.py`、`api/control_center_routes.py`、`services/research.py`、`workflows/store.py`。

前端 `api/controlCenter.ts`、`apps/control/Dashboard.tsx`、`features/control-center/ControlCenter.tsx`、`features/research/ResearchPanel.tsx`、`features/research/research.css` 及对应回归。后端回归限中台与工作流存储测试。另更新 `docs/control-center.md`、本计划与 `docs/progress/current-state.md`。运行数据、备份与现场脚本仅存 ignored `data/task80-1`。

定向命令使用 `uv run --offline --no-sync pytest tests/integration/api/test_control_center.py tests/unit/control_center tests/unit/workflows -q -p no:cacheprovider`，`uv run --offline --no-sync ruff check` 受影响文件，`uv run --offline --no-sync mypy src`，`npm --prefix frontend run test -- --run --maxWorkers=2`，`npm --prefix frontend run e2e -- --grep "control center"` 及隔离 TypeScript/Vite 构建。涉及真实统计方法的实现保持原任务验收结果。

## 验证结果

后端新增 6 个预期红灯，前端 2 个预期红灯，历史首屏浏览器 2 个预期红灯。直接相关后端集合加 `--import-mode=importlib` 后 60 passed。中台全目录扩大回归 91 passed / 2 failed，原 HEAD 源码独立复核确认两项在线评测兼容性失败，详见进度。前端 171 passed，浏览器最终通过中台及科研流程桌面/手机 4 例，类型与构建通过。

原 10 库 54 表已备份，导入 3 项目 10 条实际完成运行。统一服务启动后 11 库 58 表，全部原行哈希保持，原项目/聊天各增加 3。现场 Chrome 验收可见 8 项目、1 库、5 文献、3 型号，13 个发布静态文件及既有科研产物哈希通过。原在线评测兼容性问题保留为后续编号。
