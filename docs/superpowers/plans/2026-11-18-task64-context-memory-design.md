# Task64 上下文与分层记忆：设计阶段

用户在47.4之后要求额度圆环、阈值压缩与长期记忆，并明确参考DeepSeek Harness和Pi。本轮只完成该编号任务的设计调研阶段，不把设计状态标记为实现完成，不修改当前运行服务。

- [x] 复核既有架构、当前进度、开发worktree与未提交改动；保留renv与screenshots。
- [x] 读取Pi技能与官方固定提交源码，对照Harness计量/压缩/投影机制。
- [x] 明确上游默认与本地策略不同，修订按token保留、统一快照、失效usage、输出预留、CAS和长期事实边界。
- [x] 增补源码链接与调研记录，更新current-state；核对来源、相对链接和diff，执行适用pre-commit门禁及cached检查。
- [x] 用户批准后按同编号[计量实施计划](2026-11-18-task64-context-meter.md)完成ContextBuilder/计量API/额度圆环，先运行失败测试；自动摘要与长期事实仍未实施。

本阶段精确文件：docs/context-and-memory-proposal.md、docs/research/2026-11-18-harness-context-memory.md、本计划、docs/progress/current-state.md。文档改动不运行模型、R或功能测试，不宣称产品行为通过。
