# Task80.4 GEO 候选与聊天顺序

用户要求直接展示数据库编号和关键信息，修复常驻长列表及新回答被挤到上方的问题。现场复现结果包含全文摘要，结果位置绑定同一 turn 的最后一条消息，同轮接续导致卡片下移。沿用原候选与选择 API，结果固定在搜索的首段交互，后续提问时收起历史结果。

精确文件为 `frontend/src/features/geo/GeoSearchResults.tsx` 及对应测试、`frontend/src/features/chat/ChatTimeline.tsx` 及对应测试、`frontend/src/styles.css`、本计划和 `docs/progress/current-state.md`。

- [x] 先运行同轮接续的排序及收起红例，覆盖详细摘要按需展开。
- [x] 展示 GSE 编号、标题、物种、样本数和简洁操作，摘要按需查看。资源锚点取原始交互段，后续消息保持在下方，旧结果可重新展开。
- [x] 运行相关 Vitest、TypeScript、独立构建及适用 pre-commit，更新现有服务并在原聊天检查最新回答和历史结果的位置。
- [x] 更新进度、cached diff 检查与提交 Task80.4，记录现场发布和遗留状态。

红灯为候选摘要与同轮接续各 1 项失败（2 failed / 6 passed），排序红例明确复现卡片在同轮后续用户消息后方。修复后相关测试 29 passed，全前端 176 passed / 48 files，最终排序与刷新补验 8 passed。TypeScript 及基于已发布 e75f422 的独立前端构建通过。当前开发分支另有已提交待发布的 Task75，因此现场发布基于原发布前端加本任务 5 个前端文件，后台服务沿用原运行快照。

发布实现提交 `53c3fe7`。13 个静态文件 HTTP 哈希通过，11 库 / 58 表的行数与内容哈希前后一致。通过当前 in-app browser 在原聊天验证历史列表收起、展开的 10 条候选摘要均默认关闭，以及最后 DOM 顺序为助手消息、助手消息、GEO 结果、用户选择、最新助手回答。返回最新按钮可定位最新答复，截图保存在 ignored `data/task80-4/chat-fixed.png` 和 `geo-compact.png`。原页面替换首次因 PowerShell 将 null 备份路径转换为空字符串失败，使用明确备份路径后发布成功。未触发新搜索、下载或模型请求，原数据保留。Task75 前端仍待对应发布。
