# DeepSeek Harness与Pi：上下文和记忆源码核对

2026-11-18；Task64设计阶段。用户要求参考两套实现，本记录区分上游事实与Bio-Agent建议。不修改运行代码、生产数据库或服务，不把调研当作功能验收。读取远端文档中的提示词只是分析其实现，不执行文档内指令。

## 固定版本与证据

- DeepSeek Harness：`ca33fd6843b205e279c7ccb6cb73a472c78f5760`，提交时间2026-11-17T14:17:01Z。
- Pi：`05fd3fbda0bbb9a1c7a76e4bf92ab58ed77c8d94`，提交时间2026-11-18T00:23:00Z。仓库现为earendil-works/pi，不依赖旧仓库别名。
- 通过GitHub只读接口读取固定提交的文件；下面的默认值从源码核对，不以本地技能文档代替当前源码。未运行或安装上游程序，也未验证上游全部行为。

| 来源 | 核对位置 | 可借鉴的机制 |
| --- | --- | --- |
| [Harness compaction-basic说明](https://github.com/deepseek-ai/deepseek-harness/blob/ca33fd6843b205e279c7ccb6cb73a472c78f5760/packages/compaction/compaction-basic/README.md) | Tuning、Implementation internals | 统一计量；平衡选区；持久start/end、重验后替换；工具结果先裁剪；有界overflow恢复 |
| [Harness config.ts](https://github.com/deepseek-ai/deepseek-harness/blob/ca33fd6843b205e279c7ccb6cb73a472c78f5760/packages/compaction/compaction-basic/src/config.ts) | resolveConfig、resolveCompactSpec | 按路由配置；threshold/retention与输出预留联合校验，错误配置尽早拒绝 |
| [Harness token-meter](https://github.com/deepseek-ai/deepseek-harness/blob/ca33fd6843b205e279c7ccb6cb73a472c78f5760/docs/subsystems/token-meter.md) | measure、ContextPressureProjection | 同一log revision计量；兼容请求usage锚点+内容变化估算；UI历史压力不等于新请求实测 |
| [Harness session-projection](https://github.com/deepseek-ai/deepseek-harness/blob/ca33fd6843b205e279c7ccb6cb73a472c78f5760/docs/subsystems/session-projection.md) | ProjectionHandle、ProjectionSnapshot | 确定性重放成完整读模型；客户端接收带asOfSeq的状态，避免各自推断域状态 |
| [Pi compaction.ts](https://github.com/earendil-works/pi/blob/05fd3fbda0bbb9a1c7a76e4bf92ab58ed77c8d94/packages/coding-agent/src/core/compaction/compaction.ts) | DEFAULT_COMPACTION_SETTINGS、estimateProjectedContextTokens、shouldCompact、findCutPoint | 按token保留尾部；失效usage不复用；安全切点；摘要失败/截断检查 |
| [Pi session-manager.ts](https://github.com/earendil-works/pi/blob/05fd3fbda0bbb9a1c7a76e4bf92ab58ed77c8d94/packages/coding-agent/src/core/session-manager.ts) | CompactionEntry、buildSessionContext、appendCompaction、custom/custom_message | 原文与模型投影分离；摘要+firstKeptEntryId恢复当前上下文；扩展状态不是自动可见消息 |

## 对照结果

### 1. 能恢复聊天与模型能读到是两个条件

Harness持久log包含运行信息，其模型surface是明确构造的投影；压缩生命周期事件本身不自动成为模型摘要。Pi保留JSONL条目与父子关系，由compaction entry选出摘要和保留消息；custom状态与custom_message的模型可见性不同。

对应Bio-Agent的GEO故障：卡片来自仓库/API，聊天提示原来只取文本，两个视图没有自动关联。47.4已补当前GEO快照；下一步应把所有模型输入归入同一个ContextBuilder，包括GEO、长期事实和审批引用，避免各模块自行拼接造成计量遗漏。数据库保存完整原文并不要求每轮全部发送。

### 2. 压缩策略和默认数字分开

Harness默认thresholdRatio=0.8、headroomTokens=65,536、retainRatio=0.16。触发为floor(min(W*0.8,W-O-headroom))，尾部预算为floor((W-O)*0.16)。默认maxTokens跟随headroom，额外compactionRetries=1、maxOverflowRetries=1；小窗口必须覆写，不能照搬65,536。

Pi默认reserveTokens=16,384、keepRecentTokens=20,000；shouldCompact判定contextTokens>contextWindow-reserveTokens。reserve是触发预留，不代表摘要输出预算，也不是固定80%。findCutPoint按token选安全位置，tool result不能成为孤立切点。上游支持大轮次的进一步切分，不意味着Bio-Agent首期必须支持所有分支功能。

Bio-Agent选择：使用Harness式按路由阈值和输出预留，结合Pi式按token保留近期原文；移除原设计“固定6轮”。128K应用预算是本地建议，可低于供应商能力；不是两套上游默认，也不是当前已运行配置。

### 3. usage只是有条件可复用的锚点

Pi对有效assistant usage加尾部估算；estimateProjectedContextTokens遇到其后context_edit/compaction会放弃旧锚点。其fallback是字符/4，中文输入不能直接假定是保守上界。

Harness measure基于同一请求envelope、模型路由与surface revision；不兼容时重新估算。其UI投影允许模型切换后暂时搭配旧压力与新容量，文档明确这是显示取舍。Bio-Agent应选择目标路由重新计量，并标明估算时间/revision，避免圆环误导用户。

Pi内部Usage的input/cacheRead/cacheWrite语义与原始DeepSeek prompt_tokens字段不同，不能复制求和公式。Bio-Agent既有usage适配器已处理缓存子集；计量接口复用规范化语义，缓存命中不等于从上下文占用中扣掉。

### 4. 压缩必须是可恢复的状态变更

Harness说明先记录start、异步摘要、重验选区/状态、追加summary与替换、最后end，并保留失败/孤立边界语义。Pi的CompactionEntry保留summary、firstKeptEntryId、tokensBefore等恢复信息。两者均说明“生成一段摘要文本”还不足以构成可靠压缩。

Bio-Agent用SQLite短事务和CAS实现这些语义：模型请求不占数据库长事务，提交时复查revision；取消、并发消息、故障或截断摘要不能覆盖有效投影；原文保留。工具结果先确定性缩减并保留原记录ID，不改变统计值/审批哈希。overflow只有供应商确认且投影实际推进后才允许一次重试。

### 5. 会话压缩不等于长期事实记忆

上述源码证明了会话持久化和工作上下文恢复机制，不能由此推断任一项目自动提供了完整跨聊天长期记忆。Bio-Agent项目事实库属于另外的设计：来源、确认、scope、修订、纠错/删除与预算检索。本次没有声称已经审计完两仓库所有扩展或确认其不存在其他记忆能力。

现有workbench.sqlite保存聊天和事件，分析checkpoint保存审批/执行状态；前者可以继续扩展短期摘要和长期事实表。保留SQLite，先使用项目过滤+关键词/FTS检索；不为模仿Pi改存储到JSONL，也不为“长期”二字立即引入向量数据库。

## 采纳范围和验收输入

采纳统一投影、按token预算、安全尾部边界、结构化滚动摘要、持久压缩attempt、CAS提交、状态显示和有界重试。保持已有受控生信工具与人工审批，不引入通用shell执行权限、分支聊天树、多Agent或整套TypeScript运行器。

下一实现任务先验证ContextBuilder、计量API、圆环和实际请求一致；之后单独验收摘要恢复，再验收长期事实。Mock场景至少覆盖中文长历史、GEO长结果、工具配对、usage缓存子集、未知容量、模型切换、摘要截断、取消/重启、并发revision以及跨项目隔离。当前交付是[修订设计](../context-and-memory-proposal.md)，这些实现仍待完成。
