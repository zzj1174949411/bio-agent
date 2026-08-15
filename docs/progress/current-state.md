# Bio-Agent 当前状态

**最后更新：** 2026-08-15

**当前分支：** `agent/bio-agent-mvp`

**开发 worktree：** `.worktrees/bio-agent-mvp`

**当前阶段：** Task 1 已实现并通过验证，等待在新会话开始 Task 2

## 恢复工作时先做什么

1. 进入 `.worktrees/bio-agent-mvp`。
2. 阅读根目录 `AGENTS.md`、已批准设计、实施计划和本文件。
3. 运行 `git status --short --branch` 和 `git log -5 --oneline`。
4. 确认当前任务仍是「任务 2：定义强类型计划、运行和 QC 模型」。
5. 只执行任务 2，不提前实现任务 3。

## 已完成

- 已批准 Bio-Agent MVP 架构设计；设计提交为 `c996ca2`。
- 已创建包含 15 个编号任务的实施计划；计划提交为 `5d59be6`。
- 已忽略 `.worktrees/` 和本地文件 `BIO_AGENT_ARCHITECTURE_MEMORY.md`。
- 已创建分支 `agent/bio-agent-mvp` 及项目本地隔离 worktree。
- 已通过 `AGENTS.md` 固化跨会话读取、执行、验证和交接协议。
- 已把 Task 0 登记到实施计划并标记完成。
- 已安装 `uv` 和 uv 管理的 Python 3.12，并将项目固定到 Python 3.12。
- 已建立 `src/bioagent` 包、项目依赖、开发工具配置和 `uv.lock`。
- 已通过先失败后通过的包版本测试验证 `bioagent.__version__ == "0.1.0"`。
- 已启用 pytest、ruff 和 mypy 质量门禁，并补齐本地环境、缓存和运行产物忽略规则。

## 当前环境

- 系统 Python：`3.10.11`。
- `uv`：`0.12.5`，通过 Astral 官方 Windows 独立安装器安装；当前 shell 使用绝对路径调用。
- uv 管理的 Python：`3.12.14`。
- 项目虚拟环境：`.venv`，已按 `uv.lock` 同步开发依赖。
- Rscript：`R 4.5.2`。
- DeepSeek：用户有 API，但测试必须使用 Mock，不依赖真实密钥。
- Ollama：保留接入边界，本地没有模型不影响 MVP 测试。

## 最近验证

- `uv python find 3.12` 返回 uv 管理的 Python 3.12.14 路径；`.python-version` 内容为 `3.12`。
- 红灯测试使用临时 pytest 环境运行，因 `ModuleNotFoundError: No module named 'bioagent'` 按预期失败。
- `uv lock` 成功解析 108 个包，`uv sync --dev` 成功安装项目及 107 个依赖包。
- `uv run pytest tests/unit/test_package.py -v`：1 passed，0 warnings。
- `uv run ruff check .`：All checks passed。
- `uv run mypy src`：Success，1 个源文件无问题。
- `pyproject.toml` 显式设置 `tool.uv.build-backend.module-name = "bioagent"`，避免发行名 `bio-agent` 默认映射到不存在的 `src/bio_agent`。

## 阻塞项

无。

## 下一任务

任务 2：定义强类型计划、运行和 QC 模型。

下一会话应先确认 Task 1 的提交和 Git 状态，再按 TDD 创建任务 2 的计划约束测试；不要提前实现 Dataset 解析或校验。

## 新会话启动提示词

```text
继续 Bio-Agent 项目。请先遵循 AGENTS.md，在 .worktrees/bio-agent-mvp 的
agent/bio-agent-mvp 分支读取设计、实施计划和 docs/progress/current-state.md，
检查 Git 状态后只执行任务 2。过程中解释关键 Agent 工程概念，完成测试、
更新进度文件并提交，但不要开始任务 3。
```
