# Task69 对话规划与工作流进度

- [x] 先验证聊天提出待审工作流、数据/证据所属、用户工具选择覆盖模型提议，及浏览器只在用户点击时提交批准。
- [x] 接入只产出方案的类型化 plan_workflow 动作，保存对话所属和修订约束，展示后端校验失败；保留单分析与文献问答入口。
- [x] 用服务端轮询推动已批准的对话工作流；聊天切换、刷新或关闭不取消。复用原子任务状态、产物预览与下载。
- [x] 在聊天展示当前方案、参数和证据、审批、进度、停止与实际结果。屏蔽迟到读操作覆盖新状态。
- [x] 实际应用中测试 Mock 模型提出方案后，人工审批触发真实 DESeq2，检测重开和下载；用宽窄屏浏览器确认可操作。运行静态、提交门禁，记录 Task67–69 复盘。

## 实施和验收记录

- `workbench/workflow_actions.py`、`workflows/planner.py` 与聊天转接负责类型化方案和用户意图。工作流仍用 Task68 的后端模型、存储和审批服务。后台调度只推动已经批准且属于对话的工作流，直接 API 调用可显式推进，保持既有入口兼容。
- 工作流卡展示数据、工具/版本、分组、FDR、收缩设置、证据数量、进度、QC 和产物。浏览器只读取当前对话的计划，按修订和状态版本丢弃迟到快照。证据显示复用聊天的文献证据区。
- 起始红灯是新聊天动作被视为 MODEL_ACTION_INVALID、前端卡片缺失。后续失败用例发现修改 FDR 会丢失固定版本，已修正。所选证据用于修改方案测试使用受控 Mock；真实供应商和论文证据抽取未验收。
- `uv run --offline --no-sync --no-env-file pytest tests/unit/workflows tests/unit/workbench tests/integration/api/test_chat_workflow.py tests/integration/api/test_workflows.py tests/integration/api/test_workbench_analysis.py -q -p no:cacheprovider --basetemp data/task69/acceptance` 为 **185 passed in 176.33s**。
- 实际运行用真实 R / DESeq2 1.50.2、FDR 0.10、QC PASS，浏览器重开与结果查看用 HTTP fixtures。Playwright **8 passed**（含 1280/390px 两套工作流）；Vitest **166 passed / 47 files**，typecheck 和生产构建通过。Ruff 与 mypy（155 源文件）通过。
- 原始成果在 ignored `data/task69/acceptance`，浏览器截图在 `data/task69/browser-final`，构建在 `data/task69/release-dist`。本机既有服务未发布，真实论文逐图材料解析与定量对照继续在 Task70–72 验收。
