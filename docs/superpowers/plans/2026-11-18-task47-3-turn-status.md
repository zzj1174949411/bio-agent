# Task47.3 聊天执行状态同步

用户2026-11-18反馈每发消息都显示已排队。基于a30d83c，仅修前端状态事件接入，保留63连接目录/GEO恢复、原renv及并发63.1文件。不发真实消息、不调用模型、不取消轮次、不改用户DB。

- [x] 只读核对最近3条实际turn：入队4–7ms后开始、2.6–4.8s完成，当前QUEUED/RUNNING为0；确认后端写turn.started但ChatWorkspace未处理。
- [x] 先红后绿：QUEUED收到started后显示处理中、迟到POST QUEUED不覆盖已开始状态、历史started读取当前COMPLETED不复活任务。
- [x] 将turn.started纳入现有权威turn读取/版本保护路径，不凭历史事件直接设RUNNING。
- [x] 全前端155通过、typecheck/独立build通过；浏览器定向5通过，完整59通过5原环境skip。全仓Ruff遇并发63.1测试E501，不改他人文件；其他静态情况见review。
- [x] 更新current-state，精确本任务文件门禁/cached检查及独立Task47.3提交。
- [x] 协调仅静态发布、hash校验和生产只读验证，不重启后端、不修改用户任务。

任务文件：frontend/src/features/chat/ChatWorkspace.tsx、frontend/src/features/chat/ChatWorkspace.test.tsx、frontend/e2e/turn-status.spec.ts、本计划、docs/reviews/2026-11-18-task47-3-turn-status.md、docs/progress/current-state.md。并发63.1和原renv不得纳入。
