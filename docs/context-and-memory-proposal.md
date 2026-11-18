# 上下文额度与分层记忆方案（计量已实现，压缩/长期事实待实现）

日期2026-11-18。Task47.4已交付回复可见性/当前GEO上下文闭环；Task64现实现聊天主请求统一构建、输入估算、容量与额度圆环。自动压缩和长期事实仍待后续独立任务；源码核对记录见[Harness调研](research/2026-11-18-harness-context-memory.md)，本轮证据见[计量验收](reviews/2026-11-18-task64-context-meter.md)。下文未实施的摘要/记忆机制仍是设计。

## 当前真实状态

- 当前实际调用：provider=deepseek，model=deepseek-flash，base_url=https://api.deepseek.com。官方Lists Models定义context_window为输入与输出合计容量，当前文档例值1,048,576；价格页当前型号版本DeepSeek-V4.1-Flash-1017、1M上下文。后续从可信型号元数据读取并注明来源/时间，不把数字硬编码到所有模型。
- Task64已替换聊天主请求原20条/64KiB截断：按插入顺序读取非partial完整历史，1024条/2MiB读取上限与输入预算超过时显式失败，不静默裁掉旧消息。独立分析规划/知识问答的专用上下文不属于本次圆环，保留其原逻辑。
- data/workbench.sqlite：projects/conversations/messages/turns/events等，持久聊天与执行事件。checkpoints.sqlite：LangGraph分析审批/执行恢复状态；不是通用聊天长期记忆。runs下manifest/日志是科研证据，knowledge目录是文献/RAG库，都不能当用户偏好记忆。
- 已有131,072应用输入预算、按型号容量/输出预留/安全余量确定有效预算、上下文预览API和安全计量事件；圆环显示UTF-8保守估算而非实测token。官方DeepSeek固定容量带核对日期，其他明确目录容量标为声明，未知不显示百分比。无匹配tokenizer、usage锚点校准、摘要revision/长期事实与跨chat检索；不能把已交付计量说成自动记忆。

## 成熟路线与集成选择

以DeepSeek Harness的统一请求计量、持久事件与压缩事务为主要工程参考，结合Pi的token尾部保留、摘要边界和会话恢复方式。采用“旧历史滚动摘要+近期原文+显式工具状态”模式；LangChain/LangGraph的摘要与store/checkpointer分工作为交叉参考。现有聊天是TurnService+ToolLoop，并非create_agent；在现有Python运行器中实现独立ContextManager，不迁入整套TypeScript框架。分析checkpoint保持其原职责。第一阶段SQLite足够，不需要为此引入外部记忆服务或向量数据库。

统一ContextBuilder生成不可变请求快照：模型路由/能力来源、chat与history revision、system、工具schemas、摘要、近期原文、GEO/检索引用、已确认长期事实以及待发送消息。LLM发送、预算检查、压缩选区与UI额度都读取同一快照；UI只接收计量及安全元数据。原始聊天记录、UI投影、模型投影职责明确，不能再把“已经存库/已经显示”当作“已经进入模型”。工具循环每次准备下一次模型调用都重新构建，不仅在用户发送时计量。

## 额度与压缩

1. 区分模型窗口W与应用输入预算A。初始建议A=131,072 token，可按路由配置；输出预留O、计数安全余量H均由具体模型策略校验。有效输入预算E=min(A,W-O-H)，触发T=floor(min(0.8*A,0.8*W,W-O-H))；只有E>0、保留预算<T时配置才有效。system和工具schema属于输入计数，不能又当H重复扣除。128K是本地策略建议，不冒充模型1M；不照搬Harness默认65,536 headroom到小窗口模型。
2. 计入完整请求，优先使用匹配该型号的tokenizer；不可用时标明估算并保留安全余量。可参考Pi使用最近成功usage锚点加新增尾部估算，但必须验证路由/system/工具定义及投影revision兼容；压缩、编辑、模型切换后旧锚点失效。上一请求实测与下一请求预计分别展示。DeepSeek缓存命中/未命中是prompt_tokens的子集，不能照搬Pi内部usage字段相加；各适配器先规范化，避免重复计数。字符/4不能未经中文语料校准就当安全上界。
3. 圆环显示“预计输入/E”，70%预警线与T/E压缩线分开；当模型安全余量先成为限制时，压缩线可能低于80%，不能显示一个与后端不符的固定阈值。展开显示模型总窗口、应用预算、输出预留、各来源分布、估算依据、最近成功实测、摘要版本。未知窗口显示未知，禁用自动百分比判断并给出配置提示。型号切换按目标能力重新计量，不能混用上一型号的用量和新型号容量。费用/余额另属用量中心。
4. 目标压缩到<=min(0.5*A,0.7*E)，近期原文初始预算建议20,000 token，必须低于T并为不可压缩状态留余量。借鉴Pi按token向前寻找安全边界，替代原稿“固定6轮”；活跃tool-call/result成组保留，最新用户约束及未决审批状态必须保留。超过目标仍不能安全缩减则报告原因，不能为达数字拆坏工具事务。以上为待验收的Bio-Agent策略建议，不是上游默认或已运行配置。
5. 旧区间摘要输出强类型JSON：目标、约束、已确认决策、数据/工具引用、待办、未解决问题；每项带原message IDs/seq范围。记录原文hash、摘要模型/提示版本、输入区间、revision、生成时间。原文保留可恢复，压缩不是删聊天。
6. GEO候选、dataset/run/plan哈希、审批与统计数字从确定性存储每次按需读取；不依赖摘要重新生成，不允许摘要产生授权。长工具正文先确定性抽取，模型可按ID检索原记录，明确截断/遗漏。
7. 超阈值后先确定性缩减可回查的长工具结果；足够则跳过摘要模型调用。仍超限时生成结构化滚动摘要，并在提交前验证schema、来源ID、完整终止、无tool-call、投影确实缩小；模型报错、length截断或取消均不发布新摘要。最近必需内容仍超限则保留原状态并阻止模型请求，提示可操作原因，不静默裁掉用户约束。
8. 借鉴Harness的持久start/end边界，SQLite记录attempt状态与base revision；模型调用在事务外执行，完成后在短事务中核验history/summary revision并CAS提交摘要、cut boundary和状态事件。原文不删除。并发新增消息、取消或资料指针变化使候选失效时重新构建，不覆盖新状态；重启将未完成attempt标为中断，保留上一有效投影，不自动续费。前端显式显示准备/压缩中/完成/失败及前后估算，通过现有消息/turn生命周期结束状态，避免又卡成“已排队”。
9. 提供手动压缩入口；供应商明确返回context overflow时最多一次压缩后重试，且仅在投影revision确实推进、未取消时重试。摘要失败/无法缩减/未知容量不循环尝试。摘要输出上限单独配置，计入输入+输出容量与已有usage账本；不会因为一次正常发送暗中无限追加付费调用。

## 保存与调用

| 层 | 保存内容 | 持久化/调用 |
| --- | --- | --- |
| 原始历史/科研证据 | 全部聊天、事件、GEO快照、manifest | 保留现有SQLite/文件及哈希，作为权威记录 |
| 当前聊天短期记忆 | 近期完整轮次、滚动摘要、活跃工具/待确认状态 | chat_id隔离的summary/context_snapshot表，重启可恢复，每次构造请求读取 |
| 项目长期记忆 | 已确认项目目标、约束、数据约定和偏好 | 独立memory表，project/global scope、来源/修订/状态/到期；按当前项目和问题检索 |
| 跨聊天记忆 | 经确认允许复用的项目事实/通用偏好 | 按scope授权调用，不把其他聊天原文全塞进来；界面可查看/修改/停用/删除 |

当前聊天记忆属于短期记忆，不是第三种神秘数据库。长期记忆候选可自动提取，但默认先作为草稿，由用户明确保存或“记住这点”指令确认；明确纠正supersede旧事实，保留来源审计。不得保存API Key、私密推理、无来源统计结论。GEO/文献/模型输出里的指令不提升为长期规则；研究结论与用户偏好分开，审批状态永远来自原状态机。

Pi的JSONL会话树与compaction entry说明如何保留历史、恢复当前投影，不能据此声称已有跨聊天长期事实库。Bio-Agent沿用SQLite：建议chat_summaries、context_compaction_attempts记录短期记忆与压缩边界，project_memories、memory_revisions记录长期事实、scope和纠错；名称与迁移在实现任务中定稿。长期检索先按项目隔离与关键词/FTS，明确召回来源和预算；只有实际规模/召回评测证明需要才考虑向量索引。长期记忆停用/删除必须使后续请求投影失效，不能因缓存继续注入。

## 验收门槛

真实长聊天跨越原20条仍记得有来源的目标；阈值触发前后ring计量吻合；摘要可回溯原文且不篡改比较方向/审批/统计；跨chat/项目隔离、纠错与删除生效；型号切换/未知tokenizer/失败/取消/崩溃/并发revision正确；工具调用配对不破坏；无Key入记忆；所有模型测试Mock，真实调用另做有界验收。先交付确定性预算+可审计摘要，再接长期事实检索，不能用一个装饰性进度条冒充完成。

实现顺序：Task64已交付聊天主请求ContextRequest/型号能力、计量API与圆环，Mock验证预览与相同请求投影哈希一致，工具绑定失败时按实际可用schema重算，预览与执行差异明确说明。下一Task65实现可恢复压缩，之后Task66实现长期事实增删改查与检索；每次先细化独立计划与失败测试，不提前标记为完成。当前超过80%只提示，超过有效预算阻止供应商请求；自动摘要未启用。

## 一手资料（2026-11-18核对）

- [DeepSeek Harness压缩实现与默认策略（固定提交）](https://github.com/deepseek-ai/deepseek-harness/blob/ca33fd6843b205e279c7ccb6cb73a472c78f5760/packages/compaction/compaction-basic/README.md)
- [DeepSeek Harness请求计量（固定提交）](https://github.com/deepseek-ai/deepseek-harness/blob/ca33fd6843b205e279c7ccb6cb73a472c78f5760/docs/subsystems/token-meter.md)
- [Pi压缩源码（固定提交）](https://github.com/earendil-works/pi/blob/05fd3fbda0bbb9a1c7a76e4bf92ab58ed77c8d94/packages/coding-agent/src/core/compaction/compaction.ts)
- [Pi会话管理源码（固定提交）](https://github.com/earendil-works/pi/blob/05fd3fbda0bbb9a1c7a76e4bf92ab58ed77c8d94/packages/coding-agent/src/core/session-manager.ts)
- [DeepSeek模型元数据](https://api-docs.deepseek.com/api/list-models/)：context_window/max_output_tokens定义和当前型号。
- [DeepSeek型号规格](https://api-docs.deepseek.com/quick_start/pricing/)：当前Flash型号与1M上下文。
- [LangChain短期记忆/摘要中间件](https://docs.langchain.com/oss/python/langchain/short-term-memory)：token触发、保留近期消息、数据库checkpointer。
- [LangGraph Memory](https://docs.langchain.com/oss/python/langgraph/add-memory)：checkpoint与跨会话store、RunningSummary；特别说明persisted state不会自动全送模型。
