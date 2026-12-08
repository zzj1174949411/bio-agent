# Task 68 可恢复工作流与 DESeq2 适配

本任务为论文逐图复现提供独立于聊天的执行记录。当前验证的统计适配器为原双组 DESeq2。能力目录、审批、输入完整性和产物校验沿用现有服务。

- [x] 用失败测试固定 DAG 合同、审批、并发、重启、修订与产物边界。
- [x] 在 `workflows/models.py`、`store.py`、`service.py` 保存不可变计划版本、步骤状态、审批和事件。创建或修订返回待审计划，按当前版本和计划哈希批准。只提交所有依赖已完成的步骤。
- [x] 在 `workflows/adapters.py` 复用 AnalysisService，绑定已批准的确定性 AnalysisPlan 和既有分析审批，保存子 run 与产物哈希。在依赖容器及 `api/workflow_routes.py` 接入工作流接口。未知结果等待核对，不重复提交。
- [x] 验证停止、崩溃后恢复、并发请求、版本冲突和安全复用；使用固定 counts 经真实应用接口完成最少两步并核验真实 DESeq2 产物。批准前无统计执行。更新进度并独立提交。

## 交付及证据

- 实现文件为 `workflows/{models,store,service,adapters}.py` 及 `api/{app,dependencies,workflow_routes}.py`。新接口保存办法、工具版本、输入哈希、审批摘要和步骤记录，显式推进已批准修订。没有注册已验证 MCP 长作业适配器，发现阶段的 MCP 能力保持不可调度。
- 初始失败测试因缺少工作流模块无法收集。另用失败测试复现绑定前重启后无法创建新修订，修正后仅绑定之前的中断可重批重试，已经绑定且状态未知的子任务继续要求核对。
- `uv run --offline --no-sync --no-env-file pytest tests/unit/workflows tests/integration/api/test_workflows.py tests/integration/api/test_workbench_analysis.py -q -p no:cacheprovider --basetemp data/task68/final` 为 **44 passed in 145.82s**。末次恢复边界修正后 `uv run --offline --no-sync --no-env-file pytest tests/unit/workflows -q -p no:cacheprovider --basetemp data/task68/final-unit` 为 **33 passed in 0.46s**。全仓 Ruff 及 mypy（153 个源文件）通过。
- 两步固定 counts 通过 Bio-Agent API 执行真实 DESeq2。应用重建后恢复审批，运行保留两组子任务，核验 6 个下载产物以及各步骤的完成事件。证据在 ignored `data/task68/final`。这里使用合成输入；真实论文的图没有纳入该次验证。
- 本机服务和持久数据留作独立发布。后续 Task69–72 接入对话规划、证据与真实论文逐图验收。
