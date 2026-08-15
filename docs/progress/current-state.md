# Bio-Agent 当前状态

**最后更新：** 2026-08-15

**当前分支：** `agent/bio-agent-mvp`

**开发 worktree：** `.worktrees/bio-agent-mvp`

**当前阶段：** Task 0 已完成，等待在新会话开始 Task 1

## 恢复工作时先做什么

1. 进入 `.worktrees/bio-agent-mvp`。
2. 阅读根目录 `AGENTS.md`、已批准设计、实施计划和本文件。
3. 运行 `git status --short --branch` 和 `git log -5 --oneline`。
4. 确认当前任务仍是「任务 1：建立 Python 3.12 项目与质量门禁」。
5. 只执行任务 1，不提前实现任务 2。

## 已完成

- 已批准 Bio-Agent MVP 架构设计；设计提交为 `c996ca2`。
- 已创建包含 15 个编号任务的实施计划；计划提交为 `5d59be6`。
- 已忽略 `.worktrees/` 和本地文件 `BIO_AGENT_ARCHITECTURE_MEMORY.md`。
- 已创建分支 `agent/bio-agent-mvp` 及项目本地隔离 worktree。
- 已通过 `AGENTS.md` 固化跨会话读取、执行、验证和交接协议。
- 已把 Task 0 登记到实施计划并标记完成。

## 当前环境

- 系统 Python：`3.10.11`。
- Rscript：`R 4.5.2`。
- `uv`：尚未安装，属于任务 1 的预期前置工作。
- DeepSeek：用户有 API，但测试必须使用 Mock，不依赖真实密钥。
- Ollama：保留接入边界，本地没有模型不影响 MVP 测试。

## 最近验证

- `git rev-parse --git-dir` 与 `git rev-parse --git-common-dir` 不同，确认当前目录是 linked worktree。
- `git check-ignore -v .worktrees/sentinel` 命中 `.gitignore`，确认 worktree 内容不会被主仓库跟踪。
- 当前尚无 `pyproject.toml` 或测试套件；基线测试将在任务 1 建立后运行。

## 阻塞项

无。`uv` 尚未安装不是 Task 0 阻塞项，由任务 1 处理。

## 下一任务

任务 1：建立 Python 3.12 项目与质量门禁。

计划中的第一步会安装 `uv` 和 Python 3.12，这可能需要网络和系统安装权限。开始前应重新确认本机是否已存在 `uv`，避免重复安装。

## 新会话启动提示词

```text
继续 Bio-Agent 项目。请先遵循 AGENTS.md，在 .worktrees/bio-agent-mvp 的
agent/bio-agent-mvp 分支读取设计、实施计划和 docs/progress/current-state.md，
检查 Git 状态后只执行任务 1。过程中解释关键 Agent 工程概念，完成测试、
更新进度文件并提交，但不要开始任务 2。
```
