# Bio-Agent harness 对照研究

查阅日期：2026-11-24。用途：改进已获用户同意的 harness 设计与实施计划。本文记录官方文档和仓库说明的对照，不是各框架的性能排名，也不表示已经运行过这些框架。

## 选择依据与来源

选择 DeepSeek Harness、Codex、Claude Agent SDK 的工程实践、OpenHands，以及本仓库已使用的 LangGraph。前四者分别提供循环协议、客户端事件、长任务上下文和有类型的状态设计参考；LangGraph 用来核对恢复语义。它们适用场景不同，不据此认定某一种对生信任务效果最好。

| 来源 | 官方材料中可以确认的设计 | 本项目采纳的做法 | 保留的边界 |
| --- | --- | --- | --- |
| DeepSeek Harness | prompt、tools、session、agent-loop 分工；步骤冻结请求，由会话记录重建历史 | 单步请求快照；调用与结果严格配对；模型可见数据可追溯 | 不移植 Cordis 或增加插件运行时 |
| Codex App Server | Thread/Turn/Item 及 started/delta/completed 生命周期 | 复用 conversation/turn/event，以类型化步骤驱动 SSE；重连读取已提交事件 | 不改用 JSON-RPC，不把 MCP 当成整个聊天协议 |
| Anthropic 上下文工程 | 轻量索引、按需读取、压缩与结构化笔记 | 提示词放相关事实和证据目录；原结果通过受控读取取得 | 不把所有原始数据塞进上下文，不引入跨聊天个人记忆 |
| Anthropic 长任务 harness | 明确任务清单、进度材料、端到端验收，防止过早宣布完成 | 研究目标、待办与已验证结果分开保存；完成由验收条件决定 | 不复制其网页开发初始化脚本或多 Agent 演示 |
| OpenHands SDK | 不可变类型与单一 conversation state；Action/Observation/Executor；未匹配 action 可恢复检查 | 使用严格模型表达工具调用、观察与执行结果，避免多处各存一份状态 | 不采用其凭据持久化或默认执行环境策略 |
| LangGraph | interrupt 恢复会重跑节点；checkpoint 不保证外部副作用只执行一次 | 审批与提交分离；执行前持久化幂等键；恢复重读权威审批记录 | 不再建设第二套图运行时或第二份科研运行账本 |

来源链接：

1. [DeepSeek Harness 架构](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/architecture.md)
2. [DeepSeek agent-loop 包说明](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/core/agent-loop/README.md)，重点为 Failure and cancellation、Model Experience 和 Known Limitations。
3. [DeepSeek Tool Calls](https://api-docs.deepseek.com/guides/tool_calls/)
4. [DeepSeek Thinking Mode](https://api-docs.deepseek.com/guides/thinking_mode/)
5. [Codex App Server 工程说明](https://openai.com/index/unlocking-the-codex-harness/)
6. [Codex app-server 仓库说明](https://github.com/openai/codex/blob/main/codex-rs/app-server/README.md)，其中部分接口明确标为 experimental，不作为稳定接口依赖。
7. [Anthropic context engineering](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents)
8. [Anthropic long-running harnesses](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents)
9. [OpenHands 架构](https://docs.openhands.dev/sdk/arch/overview)、[设计原则](https://docs.openhands.dev/sdk/arch/design)、[确认策略](https://docs.openhands.dev/sdk/guides/security)
10. [OpenHands ConversationState 实现](https://github.com/OpenHands/software-agent-sdk/blob/main/openhands-sdk/openhands/sdk/conversation/state.py)，重点为 get_unmatched_actions 与最新批次未结算调用。
11. [LangGraph fault tolerance](https://docs.langchain.com/oss/python/langgraph/fault-tolerance)、[interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)

以上为查阅当天的在线文档或默认分支，链接内容可能继续变动。本任务没有把这些仓库作为可执行依赖；实施仍受本仓库 uv.lock 约束。当前锁文件为 LangGraph 1.2.11、langchain-core 1.5.5、langchain-openai 1.5.1、Pydantic 2.13.4。协议兼容性必须由本地 Mock transport 的实际发送载荷验证，不能从文档版本推断已经可用。

## 对原设计的八项改进

### 1. 上下文处理不增加一层无条件模型调用

上下文组装使用确定性代码完成：读取冻结指令、已确认任务、当前能力目录、历史和证据引用。简单聊天只需要原本的一次模型调用；只有触发压缩或修订时才增加请求。科研能力在尚未选中 GEO 数据时也必须可见，避免重现 Task80.6 的能力误判。

### 2. 保留原生协议，区分界面消息和模型历史

公开 Message 继续服务用户/助手聊天界面。模型历史使用单独的严格 ProtocolMessage，保留 tool_calls、tool_call_id 和供应商连续性字段，由持久化步骤投影。模型同一响应给出的两个同参调用也有不同 ID；不能像当前 turns.py 那样按动作 JSON 去重后丢失其中一个协议结果。执行可复用，但每个模型调用仍须取得配对观察。

工具参数收到完整流后再解析、验证和执行；部分 JSON、工具名变化、重复 ID 和超限参数不能触发执行。一个响应中的调用先全部校验，再按序执行；首版不增加工具并行度。审批暂停保留未执行的批次余项，结果全部结算后才进入下一次模型请求。

DeepSeek 思考模式的工具历史还涉及 reasoning_content 的回传规则，必须与当前 SDK 做发送载荷测试。该字段仅作为模型协议状态处理，不显示为用户消息，不加入最终报告，不要求模型额外输出思维链。不能通过静默关闭用户选择的模式掩盖不兼容。

### 3. 用持久化事件描述真实进度

模型请求、工具开始、工具观察、审批等待与最终回答审查分别记录。SSE 是只读投影，页面断开不拥有任务，也不应重新创建任务。实际发送请求保留无凭据的模型层快照和 hash；通用 usage 记录仍只保留元数据，不扩展为提示词日志。界面显示可公开的阶段和结果引用，不广播完整原始请求或协议状态。

### 4. 恢复先判断执行到了哪里

未开始的调用记为 NOT_STARTED；已开始但结果缺失的调用记为 OUTCOME_UNKNOWN；已完成的调用复用已保存结果。未知外部写操作不得自动重试。恢复审批时从原审批服务重新读取当前摘要、修订、输入哈希和包版本，不能把客户端 resume=true 当成批准。长任务通过已有 job/run ID 查询，不因聊天循环重新启动统计。

### 5. 所有模型请求共享上限

模型主循环、路由、压缩、规划、知识回答和最终修订都登记在同一 turn 的请求账本，供应商 SDK 自动重试必须为零或逐次可计数。工具动作上限和模型请求上限分开，不因一个请求没有工具就允许无限续写。请求、动作与活动时间在恢复后不重置。

DeepSeek 当前 agent-loop 说明列出没有内置 turn budget，因此预算限制是本项目自己的必要政策，不是照搬后自然获得的功能。首版保留 8 次工具动作、120 秒聊天活动时间，加入 12 次模型请求；后台科研 job 使用原有超时。字节估算不是供应商实际 token 数，预留金额也不是实际扣费。

### 6. 防止没有进展的循环

相同工具、规范参数与证据 revision 连续三次没有产生新状态时，返回 NO_PROGRESS 并停止继续采样。同参只读调用可复用结果；明确的刷新动作只有观察到 job/source revision 变化才算进展。次数上限仍是硬边界。不能把“已连续输出文字”当成科学任务进展。

### 7. 最终回答采用证据绑定的事实块

模型给出证据引用和拟用事实，确定性代码从权威产物重读数值、单位、比较和运行状态，再生成事实块。Clu 的负 log2FC 必须结合已登记比较方向解释；显著性不能证明绝对表达量，也不能证明每个样本均有同方向关系。

模型自由解释与已核验事实分开标记。只校验结构化 claims 不能证明任意自然语言全文正确，也不能通过正则保证发现所有反向解释。最多一次修订失败后，给出受控事实摘要及未验证项。通过校验的数字不再交给一个额外“润色模型”改写。

### 8. 用失败轨迹验收改进

固定 Mock 轨迹覆盖工具反馈、批量调用、恶意结果、崩溃窗口、过期审批、上下文压缩、模型请求上限、Clu 数值与方向。检查正常聊天 API 的实际模型载荷和用户看到的输出；不能只测试纯函数或报告模型声称通过。真实模型评测是独立验收，需新的请求/费用额度。

## 明确不加入本轮

不引入多 Agent、模型私有思维链展示、任意 Python/R/shell 执行、自主安装任意依赖、跨聊天个人记忆、外部 tracing 服务或新的框架依赖。这些都不属于当前 harness 改进的必要前提。

具体合同和任务顺序见 [设计](../superpowers/specs/2026-11-24-harness-loop-design.md) 与 [实施计划](../superpowers/plans/2026-11-24-harness-loop.md)。
