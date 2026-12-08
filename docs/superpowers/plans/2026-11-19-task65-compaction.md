# Task65 可恢复的上下文压缩

承接已批准的[记忆方案](../../context-and-memory-proposal.md)、Task64统一投影和Task47.5对话接续。只执行Task65，不实现长期事实或新统计工具。使用writing-plans、executing-plans和TDD；当前worktree已有，不新建分支。

## 合同与取舍

新增`workbench/compaction.py`（强类型摘要、选区、模型调用和投影）及`compaction_store.py`（WorkbenchStore的短事务存储方法）。SQLite追加`chat_summaries`和`context_compaction_attempts`，不改原消息。摘要六类条目各带message IDs，保存累计来源ID、原文SHA256、边界、模型/提示版本、revision、时间。滚动摘要保留旧来源并由原文重新验证。摘要是参考数据，不能产生审批、工具权限或统计事实。

统一`ConfiguredChatFactory._request`读取摘要并投影近期原文，预览/实际发送/工具续轮共用；计量包含summary和authority并带revision。有效预算E沿用Task64；触发沿用T，目标min(0.5A,0.7E)，近期预算min(20000,0.2E)，摘要输出最多4096 token且按窗口缩小。按完整turn保留尾部，最新用户所在turn和活跃turn绝不分割；不可压缩部分过大明确失败。未知窗口不自动/手动收费压缩。

模型调用前持久attempt和base revision/全历史及资料状态hash；调用在事务外，最多一次摘要调用。短事务CAS复查消息/摘要/聊天指针/turn取消状态，以及重新构建的资料投影hash后发布。失败、截断、非法schema/来源、变大、取消、并发冲突均保留上个摘要。启动将RUNNING attempt记INTERRUPTED，不自动重付费。工具结果只对非活跃旧轮次的长正文以原消息ID替代，足够则发布确定性缩减而不调摘要模型。供应商明确context overflow且未输出任何正文时，最多一次成功压缩后重试；其他错误不重试。

手动入口`POST conversations/{id}/compact`复用本地owner/CSRF；不保存草稿，活跃轮次拒绝。返回安全状态/前后计量，不返回摘要原文。前端详情提供按钮、压缩中/成功/失败及前后额度，取消HTTP/服务关闭不发布迟到结果；自动压缩使用context.updated事件显示状态，原turn生命周期保持。

## 步骤与验收

- [x] 失败测试：新模块/迁移缺失；来源可回溯、跨chat拒绝、完整turn尾部、原文保持、滚动摘要、投影真实缩小及预览/发送一致。
- [x] 存储与投影：短事务attempt、CAS和summary revision；取消/消息变更/资料指针/模型变化/重启中断；摘要失败/截断/超长保持旧投影。
- [x] 接入自动/手动压缩、确定性工具缩减、有界overflow恢复和usage账本；模型调用Mock，不访问真实Key。
- [x] 前端状态/手动按钮/前后计量、迟到隔离、宽窄屏，原GEO/上传/审批回归。
- [x] 聚焦Python单元/API，原workbench/extension/上传/GEO回归；`uv --cache-dir data/geo-fix-20261117/uv-cache run --offline --no-sync pytest ... -q -p no:cacheprovider`。串行浏览器和重解析Python集合，保留真实失败记录。
- [x] Ruff、mypy src；frontend的test/typecheck/build（outDir为ignored data/task65/dist），Playwright context-meter及对话审批流程；精确pre-commit与`git diff --cached --check`。
- [x] 独立规格/质量审查，更新本计划/方案/current-state/review，明确文件暂存并`feat(任务65): 实现可恢复上下文压缩`独立提交。
- [x] 发布前重新核对8000/进程命令行/无活跃，新data/task65/live目录备份SQLite和旧dist；原脚本隐藏启动。逐表核对旧数据保持、预期新增表/版本，以及静态HTTP/hash、原chat只读计量。不得向原chat发消息、压缩、取消或调用收费模型。

全任务完成后下一Task66；Task64–66三任务整体复盘在66完成后进行。真实供应商摘要质量与统计计算不冒充Mock验收。

实现4579659已提交；最终后端289通过/1skip、前端165通过、浏览器64通过/5skip及静态检查完成。最后发布复选框保持未勾：数据库/旧dist备份已完成，但停止8000/替换前端/重启在执行前被自动审批拒绝，等待用户明确部署授权。现场schema仍3、51表完整，Task65未上线。详细原因与后续防覆盖备份要求见review/current-state。

2026-11-20补记：用户明确授权发布并打开页面；原服务已不监听，无需停止进程。全新data/task65/live-20261120备份后启动launcher7716/server27612，13静态HTTP/hash、原chat计量与compression_enabled核验通过。schema3→4预期两空表、原51表完整保持，发布复选框现已完成。浏览器可见原chat及27%额度/手动压缩入口；未触发真实摘要/消息/统计分析。上段“未上线”为11月19日的历史状态，现已解除。
