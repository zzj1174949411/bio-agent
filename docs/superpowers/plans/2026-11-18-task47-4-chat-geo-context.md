# Task47.4 聊天可见性与GEO结果上下文闭环

用户截图确认旧GEO卡片挤占底部、后续回复在上方；追加Agent看不到候选以及上下文/记忆规划问题。本次只完成一个编号任务：修复消息时序/可见性及当前GEO上下文，附后续记忆设计稿，不在本提交实现自动摘要或长期记忆。

- [x] 核对状态/Git及真实记录，先写失败测试：卡片位置与分页回放旧消息顺序；4项GEO上下文测试先缺模块/参数失败。
- [x] GEO搜索/来源/导入按事件原turn定位，消息按原始事件序排序；自动跟随最新、用户上翻保持位置、查看最新按钮，发送主动回到底部。
- [x] 当前GEO候选按双向聊天关联进入模型参考上下文，16KiB硬限/遗漏计数/失败状态，不暴露浏览器owner/cursor或他人结果；来源不可信、推荐不等于raw-count检查，仍用户确认。
- [x] 前端158通过/typecheck，相关后端182通过+新增helper5通过，Ruff/mypy142通过；完整浏览器61通过5skip，最终定向6通过，正确目录build成功。原失败如实记录。
- [x] 核对当前型号官方窗口、现有20条/64KiB截断与SQLite事实，写docs/context-and-memory-proposal.md。圆环/压缩/长期记忆仅为下一任务设计，未实现。
- [x] 更新current-state/review，精确14文件pre-commit/cached检查并独立提交Task47.4。
- [x] 无活跃检查/数据库与dist备份后部署；验证表摘要、静态hash及只读当前GEO上下文，不发模型消息/统计调用。

文件：frontend/src/features/chat/ChatTimeline.tsx、ChatTimeline.test.tsx、ChatWorkspace.tsx、ChatWorkspace.test.tsx；frontend/src/styles.css；frontend/e2e/chat-visibility.spec.ts；src/bioagent/{api/dependencies.py,workbench/turns.py,workbench/geo_context.py}；tests/unit/workbench/test_geo_context.py；本计划、review、current-state、docs/context-and-memory-proposal.md。保留renv与screenshots，不提交data、.env或模型Key。
