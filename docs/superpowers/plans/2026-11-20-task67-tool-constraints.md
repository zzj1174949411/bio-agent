# Task 67 指定工具与真实分析验收

使用现有 Task 67 路线及产品复核。内置执行仍由原 DESeq2 服务负责，Task 68 的持久工作流不在本任务范围。

- [x] 首先增加目录、工具选择、对话边界、浏览器方案/产物和真实 R 验收断言并运行红灯。
- [x] 在 `workflows/{__init__,capabilities,constraints}.py` 实现目录与约束，复用 `tools/registry.py` 和受控 MCP 描述符及连接状态。目录区分已验证合同、当前连接、规划、不可用，只返回公开合同及修订。通过 `api/{workflow_routes,dependencies,app,local_access}.py` 提供只读目录和纯校验。
- [x] 在 `workbench/{actions,turns}.py`、`services/analysis.py` 接入约束。已知方法的明确文本指令不能被模型遗漏或降为可替换。原对话数据归属与审批继续生效。MCP 发现不能使其在 bulk 路径中作为 DESeq2 替代。证据引用由对话范围校验。
- [x] 在 `frontend/src/features/analysis/ApprovalCard.tsx` 和 `frontend/src/features/chat/{ChatWorkspace,ContextMeter,RunResultCard}.tsx`、`useRun.ts` 及运行错误文案中简化审批、上下文详情和结果入口。审批突出方法、比较方向和参数；结果突出报告、差异表和图，保留其余下载入口。
- [x] 运行 `tests/unit/workflows`、`tests/integration/api/test_workflows.py`、受影响 API/工作台/MCP 测试。复用 `tests/e2e/test_workbench_workflow.py` 验证固定 counts 的收缩关闭和开启两条路径、真实 R、QC、结果方向、报告和产物哈希。模型使用 Mock，不请求真实 GEO 或本机线上聊天。
- [x] 运行 Ruff、mypy、前端测试/typecheck/build、有关宽窄屏 Playwright、精确 pre-commit 和暂存检查。记录独立执行证据并提交 Task 67。

测试文件包括上述 Python 测试、`frontend/src/features/analysis/ApprovalCard.test.tsx`、`tests/unit/workbench` 及 `frontend/src/features/chat/ContextMeter.test.tsx`、`frontend/e2e/{chat-workspace,geo,geo-search,matrix}.spec.ts` 的相关定向覆盖；MCP 连接状态通过 `extensions/mcp_client.py` 只读访问。构建与验收输出在 ignored `data/task67`。已有服务待单独发布。

## 验收记录

- 首次 Python 收集因新合同不存在失败，旧额度详情因仍包含 tokenizer 和协议余量失败。后续回归复现了单次运行 QC 字段读错、GEO 工具缺口误报为模型内部错误、英文句末工具名漏判，均已修正。
- `uv run --offline --no-sync --no-env-file pytest tests/unit/workflows tests/unit/workbench tests/unit/extensions tests/integration/api/test_workflows.py tests/integration/api/test_workbench_analysis.py tests/integration/api/test_extensions.py tests/e2e/test_workbench_workflow.py -q -p no:cacheprovider --basetemp data/task67/acceptance` 最终 **221 passed, 1 skipped in 182.16s**。Windows 目录符号链接测试因主机权限跳过。Python SQLite 和浏览器回环地址测试在默认沙盒遇到停滞或超时，最终用隔离目录及本机审批执行。
- 两次真实计算均为 R 4.5.2 / DESeq2 1.50.2、QC PASS、200 行结果、24 个 manifest 产物，含 PCA、报告和 QC JSON。测试另下载 manifest 并校验所有下载 SHA‑256。外部模型使用 Mock，浏览器使用本地 HTTP fixtures。没有获取公开 GEO 输入或调用真实模型。
- Vitest 最终以 4 worker 完成 **165 passed / 46 files**。高并发一轮出现已有侧栏测试时序失败，限并发重跑通过。定向 Playwright **12 passed**，覆盖 320/390/1280/1440px，并目视桌面与 390px 结果；Ruff、mypy（149 个源文件）、typecheck 和生产构建（13 个文件）通过。
- 能力目录版本依据项目 `renv.lock`，实际执行版本从上述两次 `session_info.txt` 核对。MCP 连接只证明可发现。任意自然语言工具名由模型生成结构化建议，常见明确指令及“工具：名称”同时由确定性逻辑检查。GSE287471、公开数据连通、任务级工作流及论文复现留待后续验收。
