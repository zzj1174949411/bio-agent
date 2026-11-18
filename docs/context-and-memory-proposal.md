# 上下文额度与分层记忆方案（设计稿，尚未实现）

日期2026-11-18。依据用户本聊天新增需求；不把本设计写成已交付功能。本轮编号Task47.4先交付回复可见性/当前GEO上下文闭环，本方案作为下一独立编号任务的设计输入。

## 当前真实状态

- 当前实际调用：provider=deepseek，model=deepseek-flash，base_url=https://api.deepseek.com。官方Lists Models定义context_window为输入与输出合计容量，当前文档例值1,048,576；价格页当前型号版本DeepSeek-V4.1-Flash-1017、1M上下文。后续从可信型号元数据读取并注明来源/时间，不把数字硬编码到所有模型。
- TurnService从workbench读取最近20条非partial消息，累计UTF-8最多64KiB，另有system/tool等提示；是截断，不是token窗口，也不是自动摘要。数据库有完整原文，不代表每次都送模型。
- data/workbench.sqlite：projects/conversations/messages/turns/events等，持久聊天与执行事件。checkpoints.sqlite：LangGraph分析审批/执行恢复状态；不是通用聊天长期记忆。runs下manifest/日志是科研证据，knowledge目录是文献/RAG库，都不能当用户偏好记忆。
- 尚无token预算/压缩revision/长期项目事实库/跨chat记忆检索。因此目前不存在可诚实展示的“剩余上下文百分比”。

## 成熟路线与集成选择

采用LangChain/LangGraph官方的token-aware running-summary模式：旧历史滚动摘要+近期完整轮次+显式结构化工具状态，数据库checkpointer/store分工。参考SummarizationMiddleware和RunningSummary，不采用任意N条硬截断作为最终方案。现有聊天是TurnService+ToolLoop，并非create_agent；先以独立ContextManager适配同一成熟模式，避免为套API强迁整个聊天运行器。LangGraph现有分析checkpoint保留，不误称已为聊天提供记忆。第一阶段本地SQLite足够；不要求额外外部记忆服务或向量库，文献RAG维持独立。

## 额度与压缩

1. 区分model_context_window（供应商能力）和app_context_budget（本地成本/延迟预算）。建议初始应用预算128K token，且可按型号配置；有效输入预算=min(应用预算,模型窗口-输出预留-工具/计数安全余量)。不能把128K冒充模型1M。
2. 在构造完整请求后计入system、工具schemas、聊天原文、摘要、GEO/检索上下文和待发送消息，保留输出预算。优先用该型号官方tokenizer；缺失则明确“估算”，不能用字节数直接冒充token。供应商usage是上一请求实际值，单独展示，不能冒称下一请求实测。
3. 圆形额度条显示“本次预计上下文/有效输入预算”，点击展开模型总窗口、应用预算、输出预留、各来源token分布、实际/估算、最近压缩时间/版本。未知窗口显示未知，不画假百分比；型号切换重算。费用/账户余额不是该额度。
4. 建议70%预警，80%自动压缩，压缩目标<=50%，避免临界线反复触发；阈值与128K为设计默认值而非已实现配置。保留最近6个完整轮次、最新用户要求、活跃tool-call/result配对，不拆散审批/工具事务。
5. 旧区间摘要输出强类型JSON：目标、约束、已确认决策、数据/工具引用、待办、未解决问题；每项带原message IDs/seq范围。记录原文hash、摘要模型/提示版本、输入区间、revision、生成时间。原文保留可恢复，压缩不是删聊天。
6. GEO候选、dataset/run/plan哈希、审批与统计数字从确定性存储每次按需读取；不依赖摘要重新生成，不允许摘要产生授权。长工具正文先确定性抽取，模型可按ID检索原记录，明确截断/遗漏。
7. 摘要失败保留上一有效版本并显式提示；可做有告警的安全裁剪，不能静默遗忘；若最新必需内容仍超限则阻止提交并给出操作。取消/重启不发布半成品；同chat摘要revision串行/CAS，代价和token进入既有usage账本。

## 保存与调用

| 层 | 保存内容 | 持久化/调用 |
| --- | --- | --- |
| 原始历史/科研证据 | 全部聊天、事件、GEO快照、manifest | 保留现有SQLite/文件及哈希，作为权威记录 |
| 当前聊天短期记忆 | 近期完整轮次、滚动摘要、活跃工具/待确认状态 | chat_id隔离的summary/context_snapshot表，重启可恢复，每次构造请求读取 |
| 项目长期记忆 | 已确认项目目标、约束、数据约定和偏好 | 独立memory表，project/global scope、来源/修订/状态/到期；按当前项目和问题检索 |
| 跨聊天记忆 | 经确认允许复用的项目事实/通用偏好 | 按scope授权调用，不把其他聊天原文全塞进来；界面可查看/修改/停用/删除 |

当前聊天记忆属于短期记忆，不是第三种神秘数据库。长期记忆候选可自动提取，但默认先作为草稿，由用户明确保存或“记住这点”指令确认；明确纠正supersede旧事实，保留来源审计。不得保存API Key、私密推理、无来源统计结论。GEO/文献/模型输出里的指令不提升为长期规则；研究结论与用户偏好分开，审批状态永远来自原状态机。

## 验收门槛

真实长聊天跨越原20条仍记得有来源的目标；阈值触发前后ring计量吻合；摘要可回溯原文且不篡改比较方向/审批/统计；跨chat/项目隔离、纠错与删除生效；型号切换/未知tokenizer/失败/取消/崩溃/并发revision正确；工具调用配对不破坏；无Key入记忆；所有模型测试Mock，真实调用另做有界验收。先交付确定性预算+可审计摘要，再接长期事实检索，不能用一个装饰性进度条冒充完成。

## 一手资料（2026-11-18核对）

- [DeepSeek模型元数据](https://api-docs.deepseek.com/api/list-models/)：context_window/max_output_tokens定义和当前型号。
- [DeepSeek型号规格](https://api-docs.deepseek.com/quick_start/pricing/)：当前Flash型号与1M上下文。
- [LangChain短期记忆/摘要中间件](https://docs.langchain.com/oss/python/langchain/short-term-memory)：token触发、保留近期消息、数据库checkpointer。
- [LangGraph Memory](https://docs.langchain.com/oss/python/langgraph/add-memory)：checkpoint与跨会话store、RunningSummary；特别说明persisted state不会自动全送模型。
