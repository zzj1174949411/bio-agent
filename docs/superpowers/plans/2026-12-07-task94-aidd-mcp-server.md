# Task 94: AIDD 分子审计本地 MCP Server（`/agent/` 对话审批直连）

## 背景与目标

在 Task 90 与 Task 92 中，AIDD 分子审计引擎已落地 CLI（`scripts/run_aidd_audit.py`）、原生 Skill（`skills/aidd-molecule-audit/`）以及管理中台 Web UI（`/control-center/#aidd`）。为进一步打通 `/agent/` 对话工作台与 AIDD 确定性工具链，本任务按 `examples/mcp/single_cell_qc_server.py` 的安全范式，把 `aidd_qc.py` 封装为标准本地 stdio **MCP Server**，使用户在聊天界面中即可通过 `ToolGateway` + `ToolPolicy.CONFIRM` 人工审批门控调用批量候选库审计与单分子 SMILES 即时审计。

## 安全与工程设计要点

1. **启动期路径钉死（Path Pinning）**：候选库（`--candidates`）、训练集（`--training`）与可选产物目录（`--output-dir`）仅在 MCP 服务启动参数配置，LLM 工具参数不接受任意文件路径或 shell 命令，杜绝路径穿越与越权读取。
2. **返回载荷去路径化**：工具 JSON 输出只返回 `chemistry_backend`、输入 SHA-256 摘要、统计漏斗、有界 Top 推荐与风险清单，严禁泄露本机绝对路径。
3. **零配置 Demo 开箱即用**：未传入 `--candidates` 时自动回退到内置 10 分子 ABL1 激酶示例库（与 Web UI 共享同一单一数据源），方便用户在 `设置 → MCP` 连接后立即在聊天中验证审批与工具调用闭环。
4. **单分子即时审计（`aidd_audit_smiles`）**：在内存中安全解析用户对话输入的单条 SMILES（限制最大长度），对照已配置的训练集指纹实时返回 PAINS、训练集泄漏、最近邻 Tanimoto 适用域与放行决策。

## 实施清单

- [x] 编写 Task 94 计划与失败测试（`tests/e2e/test_aidd_mcp_workflow.py`），覆盖 `audit_single_smiles` 单元测试、真实 stdio MCP 子进程 + `McpClientAdapter` + `ToolGateway` + `TurnService` 人工审批闭环、路径防泄露与零配置 Demo 模式，并运行确认 RED。
- [x] 重构并扩展 `src/bioagent/tools/aidd_qc.py`：提取共享 `DEMO_ABL1_TRAINING_CSV` / `DEMO_ABL1_CANDIDATES_CSV`、新增 `TrainingReferenceIndex` / `load_training_index` / `audit_single_smiles` / `run_aidd_demo_audit` 及阈值合法性校验；同步复用 `aidd_routes.py` 常量。
- [x] 新建 `examples/mcp/aidd_audit_server.py`，基于 `mcp.server.MCPServer` 暴露 `aidd_molecule_audit` 与 `aidd_audit_smiles` 两个结构化 stdio 工具。
- [x] 新增使用文档 `docs/aidd-audit-mcp.md` 并在 `README.md` 补充 MCP 与 Web UI 入口说明。
- [x] 运行测试（`test_aidd_mcp_workflow.py`、`test_aidd_qc.py`、`test_aidd_api.py`、`test_container_deployment_contract.py`）、`ruff check` 与 `mypy src`，全部通过。
- [x] 更新 `docs/progress/current-state.md`（含 Task 92–94 整体复盘）与 `handoff_context.md`，按规则仅暂存本任务文件、`git diff --cached --check`、提交并推送至 `origin/agent/bio-agent-mvp`。

## 验收命令

```powershell
uv run pytest tests/e2e/test_aidd_mcp_workflow.py tests/unit/tools/test_aidd_qc.py tests/integration/api/test_aidd_api.py tests/unit/test_container_deployment_contract.py -q
uv run ruff check src tests scripts examples/mcp/aidd_audit_server.py
uv run mypy src
```
