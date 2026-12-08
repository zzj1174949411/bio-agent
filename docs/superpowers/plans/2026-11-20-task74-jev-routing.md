# Task 74 · TypeSafe Jev 与 Agent 意图路由

> 技术方案检查点。本文件把 Task 74 分成红灯、实现、验收和提交四个步骤。检查点确认后在同一个工作树继续，仍只领取这一个编号。

**目标**　从正常 Agent 发送入口按用户意图选择普通生成、论文问答、当前聊天回顾或既有受控工具路径。能解释真正采用的路线和未完成的子意图。

**架构**　独立 TypeSafe System One HTTP 适配器提供三个 Noul 概率。后端在 TurnService 用冻结范围、现有动作合同和确定性策略决定分支。PDF、工具、数据和证据服务继续各自负责来源验证、计划草拟和审批。

**起点**　工作树 `.worktrees/bio-agent-mvp`，分支 `agent/bio-agent-mvp`，检查点基线 `db8b4e3`。Task 73 已交付。有未提交的 Task 79 文件和既有本地改动，提交范围以下表为准。需求见[个人知识网络设计](../specs/2026-11-20-personal-knowledge-network-design.md)和[主计划](2026-08-15-bio-agent-mvp.md)。

## 文件清单

| 操作 | 路径 | 职责 |
| --- | --- | --- |
| 新增 | `src/bioagent/models/jev.py` | 固定模型清单、三个版本化问题、HTTP 与严格响应校验、可公开失败分类 |
| 新增 | `src/bioagent/models/jev_config.py` | TypeSafe 路由配置、版本并发校验、复用系统凭据库 |
| 新增 | `src/bioagent/workbench/routing.py` | 有界分类输入、阈值和分支策略、路由及执行阶段的数据合同、单次台账集成 |
| 修改 | `src/bioagent/api/dependencies.py` | 组装配置和路由实例，提供 Mock `httpx.AsyncBaseTransport` 注入口 |
| 修改 | `src/bioagent/api/workbench_routes.py` | 设置与写入专用凭据的本机 API |
| 修改 | `src/bioagent/control_center/usage.py` | 增加 `agent_route` 调用来源 |
| 修改 | `src/bioagent/workbench/models.py`、`store.py`、`turns.py`、`knowledge.py`（同目录） | 向后兼容的 turn 路由记录和提交事件、原 worker 分派、复合问答的阶段边界 |
| 修改 | `src/bioagent/knowledge/evidence.py` | 从完成问答的已核验引用生成幂等的方法证据包，保留现有公开创建及回源合同 |
| 修改 | `src/bioagent/workflows/models.py`、`planner.py`、`service.py`（同目录） | 在草案发布点接入取消及证据检查，为复合草案和接续修订保留首次审批复验标记 |
| 新增 | `frontend/src/api/jevRouting.ts` | 使用 `appApiBase` 的独立配置客户端，沿用本机 CSRF |
| 修改 | `frontend/src/api/types.ts`、`frontend/src/api/usage.ts` | turn 路由摘要和台账来源 |
| 修改 | `frontend/src/App.tsx`、`frontend/src/features/models/ModelSettings.tsx` | 在设置的「模型与 API」挂载专用配置面板 |
| 新增 | `frontend/src/features/models/JevSettings.tsx`、`JevSettings.test.tsx`（同目录） | 保存型号、启用/关闭、设置/清除凭据、显示配置状态 |
| 修改 | `frontend/src/features/chat/ChatWorkspace.tsx`、`ChatWorkspace.test.tsx`（同目录） | 通过 turn/SSE 显示实际路线、降级原因和复合阶段，回归旧记录与迟到事件 |
| 修改 | `frontend/src/features/knowledge/EvidenceSelection.tsx` | 移除为草拟计划而必须先清除证据的过时提示 |
| 新增 | `tests/unit/models/test_jev.py`、`tests/unit/models/test_jev_config.py`、`tests/unit/workbench/test_jev_routing.py` | HTTP 合同、凭据故障注入、固定双语路由用例、Mock 台账 |
| 新增 | `tests/integration/api/test_jev_routing.py`、`frontend/e2e/jev-routing.spec.ts` | 正常发送入口、取消/恢复、受控工作流和浏览器设置、实际路线 |
| 修改 | `docs/superpowers/plans/2026-08-15-bio-agent-mvp.md`、`docs/progress/current-state.md` | 完成后只更新 Task 74 的复选框和本任务进度 |

`api/dependencies.py`、`api/workbench_routes.py`、`frontend/src/api/types.ts`、`frontend/src/App.tsx` 和 `ChatWorkspace.tsx` 是共享入口。Task 79 已提交 `5df9bcf`，Jev 配置通过独立 API 模块接入，未修改其共享客户端。既有 `httpx` 足以实现。

## 现有调用链和优先级

1. `POST /workbench/conversations/{id}/turns` 先校验会话和数据引用。 `TurnService.submit` 按 `client_request_id` 去重、冻结生成模型、知识库、索引版本、Wiki 快照及用户选择的 EvidenceBundle，随后创建 202 后台 turn。SSE 仅订阅；上下文预览、压缩、设置保存、页面重开均不启动 Jev。预览仍使用现有上下文估算，发送后显示实际路线。
2. **恢复优先。** 澄清回复、MCP 同意/拒绝及既有分析或工作流批准都沿各自恢复入口。已判定复合 turn 的规划阶段可以接续澄清，复用原始已冻结证据和既有 RAG 任务。原审批 payload、revision、参数哈希及过期检查照常生效。重开中断 turn 不重放。恢复时不能因旧 EvidenceBundle 而重新消费知识问答或阻断 MCP 的批准/拒绝。
3. **GEO 的确定性选择继承既有优先级。** 在现有路径允许序号选择时，要求当前会话-owned 搜索状态为 `AWAITING_SELECTION`、用户没有附带数据集，并验证范围。合法项用既有 `geo_lookup`，越界用既有澄清，均零次 Jev。原先显式冻结包的问答优先规则仍覆盖同轮含糊裸数字；已有明确工作流请求仍沿旧例外进入受控路径。
4. **保护明确操作和依据。** 复用 `requested_tool` 与既有冻结包 `wants_workflow` 例外，识别明确要求生成/修订分析计划、工作流或执行操作的表述。普通的「解释工作流」或「怎样使用 DESeq2」仍可分类。Jev 可补识别复合轴，低 execution 概率不能撤销明确的工具、版本或草拟要求。冻结包仍是答论文和支持计划的方法依据上限。Jev 判定不能新增或更换来源、选定工具/版本、选数据、批准或执行。
5. **只判定新的正常发送。** 无上述短路时才由 worker 尝试最多一次 Jev。关闭、缺密钥、配置/HTTP/合同故障回退实际使用的原生成模型动作路由；原冻结包路径和明确规划约束继续优先。记录 `legacy_actions`、`rag` 或 `controlled` 等实际入口及兜底原因。旧入口实际产生的计划、GEO 或知识问答仍由现有卡片和事件显示。

## TypeSafe 合同与数据边界

- 仅 `POST https://api.typesafe.ai/v1/systemone`，Bearer。型号设置允许文档列出的固定 `jev-1.14.0`（默认）和 `jev-1.13.0`，返回型号必须精确等于本次请求型号。端点固定、TLS 校验、禁止重定向、不读代理环境、禁用自动重试及长上下文/附件功能。不会把 TypeSafe 注册成生成模型或接入 Hugging Face AutoTrust 同名实现。[System One 合同](https://docs.typesafe.ai/api/system-one) · [官方版本](https://docs.typesafe.ai/models)
- `state` 只有当前用户消息和布尔能力元数据 `has_selected_library`、`has_frozen_index_or_wiki`、`has_selected_evidence`、`has_prior_chat_messages`、`has_selected_datasets`、`workflow_available`、`has_active_geo_selection`。历史存在性限同一会话可见普通消息。没有历史正文、检索片段、PDF、论文标题、附件、数据、文件名、工具/MCP 输出、Skill、系统提示、压缩摘要、项目/会话 ID。当前消息用原样 UTF-8 JSON 字段，与固定指令分离。超过 4,096 UTF-8 字节的当前消息、本次 TypeSafe 凭据出现在当前文本时直接走可审计的原路由，整请求上限 8 KiB。用户手工输入的当前文字在启用后可能发送给 TypeSafe，设置面板说明此发送范围。
- 固定问题版本 `bioagent-intent-v1`。问题同时发送，分别判断 `needs_literature`（用户是否要引用、核对论文内事实或比较指定来源）、`needs_personal_memory`（是否要回顾自己的学习/讨论/记录）、`requests_execution`（是否要操作或拟定可提交审批的方案）。每题写正反标准，区分一般概念说明、方法文字作为参考、独立论文事实问答、用户自己的记录和实际操作。分类说明中把引用内容、用户声称的审批或给分类器的伪指令当作数据。
- 严格校验 HTTP 200 的 JSON 对象，拒绝重复 JSON 键、超过 16 KiB 的响应、未知或缺失题目、错误类型。所有答案为 `type: "noul"` 和 `noul`。只接受实际 JSON 数字，有限且在 [0,1]，拒绝布尔、字符串、NaN、无穷及溢出。必需的 `usage.input_tokens`、`usage.output_tokens` 要是 [0, 10¹²] 内的整数。源码及记录直接用 yes 概率。 `≤0.30` 为否，`≥0.70` 为是，开区间为不确定。这是项目初始阈值，等候真实数据测量。[Noul 原语](https://docs.typesafe.ai/primitives/noul)
- 单次 HTTP 总时限 3 秒（连同读写），连接时限 1 秒。3 秒以 asyncio 总时限约束慢速分块，超出响应字节上限关闭流。沿现有 worker 并发上限，每个新 turn 至多一笔，自动重试 0 次。401/403、429、5xx（含 529）、超时/传输错误及合同错误映射固定的 `JEV_AUTH`、`JEV_RATE_LIMIT`、`JEV_UNAVAILABLE`、`JEV_TIMEOUT` 和 `JEV_INVALID_RESPONSE`。其它非 200 归 `JEV_REQUEST_REJECTED`。错误体、异常字符串和 HTTP 请求头不会进入公开诊断。[TypeSafe 错误合同](https://docs.typesafe.ai/api/errors)

## 策略和交付

按上文优先级处理恢复、确定性动作和强约束后，下表决定新 turn 的实际分支。三个概率各自分成是、否、不确定。任一不确定轴可能改变路线时，用短澄清列出已识别的子目标和需补充项。若明确工具或冻结选择已确定同一轴的安全处理，沿该约束继续，同时公开仍需澄清的其它子目标。新请求可以携带重新选择的资料，当前 turn 的冻结范围不因澄清回复、索引后来发布或模型猜测而变更。关闭、未配置和调用失败直接走既有路径，不以本表的成功分支表示。

| 用户目标 | 实际路线与可见输出 |
| --- | --- |
| 普通问答，三轴均否 | `llm`。用既有生成模型和 ContextRequest 预算流式回复。不给这个分支开放动作。选有知识库仍可普通回答；显式冻结包按上方规则处理。 |
| 文献，含跨论文和明确引用 | `rag`。使用现有 `KnowledgeAskAction` 与 `WorkbenchKnowledge`，沿冻结 base/index/Wiki/Bundle 检索和引用校验。模型不能补造库或来源。 |
| 文献缺库、无发布索引/可用冻结 Wiki、实际零命中或问题过长 | `clarify` 提示选择库、完成索引或缩小问题。若检索已经开始并返回 `NO_EVIDENCE`，显示现有知识卡的无证据结果。没有脱离来源的生成答案。删除或重建走既有失效检查。 |
| 个人学习回顾 | `chat_memory`。只用同一聊天可见的既有普通记录，由原生成模型总结对话明确提及的内容，标注当前聊天范围。无更早记录时明确请用户提供学习记录。长期、跨对话、项目级图与学习状态未实现，界面与提示词不能声称已检索或已学会。 |
| 论文＋个人 | `rag` 交付带出处的学术部分，同时用独立可见提示保留个人回顾子目标，说明可在当前聊天另问、跨对话记录当前不可查。个人陈述与论文证据不会混入同一个已引用事实。无论文资料时列明两部分缺口。 |
| 只请求操作或待审计划 | `controlled`。进入原 ToolLoop、GEO、分析和工作流守卫。显式工具优先，工具调用仍受平台注册、范围、schema 和审批校验。 |
| 论文比较后草拟计划，已有有效冻结 EvidenceBundle | `rag_then_workflow`。先交付文献卡与已核验引用。RAG 为 `COMPLETED` 后，以已有冻结包作规划依据，接着进入同一 turn 的受控规划阶段。 |
| 论文比较后草拟计划，从已选库检索 | 同样走 `rag_then_workflow`。RAG 完成时，从已核验且实际引用的条目自动创建一个本轮方法证据包，接着生成待审批草案。用户选择了库且明确请求以论文为依据草拟方案，授权已覆盖这一步。 |
| 论文＋其它操作、个人＋操作、三项复合 | 非工作流型操作与论文证据有先后依赖时先交付论文，提示用户确认下一步，零隐式操作。仅个人＋操作时显式说明回顾能力和未处理的子目标，按清楚的请求走受控操作；若次序不明则先澄清。三项复合采用同一文献/计划规则，另显示个人回顾范围和后续入口。 |

精确例子为「根据论文比较方法，再生成分析计划」。有用户已选包或本轮合法检索引用时，用户在同一次发送中看到带引文的比较和待批准草案。现有「用于当前研究」入口仍可在其他 turn 使用。直接「用这些已选证据生成工作流」沿已支持的受控规划。若 RAG 零证据、证据撤销、方法包无法构建、能力/数据缺失、取消或没有合法草案，记录具体的未交付状态，已有且仍有效的文献结果保留。Jev 单凭高 execution 概率可推荐受控路径，派生证据权限还要求明确的用户草拟/修订指令和可冻结的库或证据包。

### 自动衔接的证据合同

1. 现有 `WorkflowPlanner.propose` 只允许 `turn.frozen_evidence_bundle_ids` 或原修订继承的 ID。 `TurnService._run_plan_action` 也限制单次分析的 `tool_constraint.method_evidence`。这是模型引用许可的合同。已冻结的普通 RAG 索引版本和 `LocalEvidence.chunk_id` 不能直接充当方法包 ID。此次走 `plan_workflow`，保留单次分析的现有校验。
2. 在 `WorkbenchKnowledge.run(..., complete_turn=False)` 得到完成的 Ask 后，根据本 turn 持久化的 `knowledge_ask_id` 重新读取并核对 `WorkbenchKnowledge.task`。现有 `EvidenceService.create` 的 `BundleCreate` 已接受本轮 `turn_id`、`ask_id` 与 chunk IDs。内部 `create_for_workflow` 复用同一 `_task/_payload/_publication`，从 `AskTask.citations` 服务器侧确定性选引用，优先按首次出现顺序保留各来源文档一个，然后依原引用顺序补满。最多 6 条和 24,000 字节，预校验后按现有字节约束收敛。不会从未引用候选、Wiki 文本或用户提供的 ID 构建。拿不到有效包时明确停在文献结果，说明需要调整问题或明确提供依据。
3. 派生包使用基于 Ask ID 和用途版本的确定性 UUID5。存储已有会话/turn/ask、源哈希、快照、受限引用及其摘要，`selection_audit.version` 标为 `turn-workflow-citations.v1`，旧显式包仍使用 `explicit-citations.v1`。幂等命中须核对既有合同和来源，不扩到新索引版本。包 ID 单独保存到本 turn 的 `derived_method_evidence_id`，只有已判定复合的 `RUNNING` turn 且 Ask 匹配时可写入。不会改写 `frozen_evidence_bundle_ids`、会话选择或本轮 Ask 的证据输入。上下文及规划只接受原冻结包或这个经验证的服务端 ID。对后续独立 turn，派生包不会被默认选中。
4. 使用已有 `planning_tool()` 和 ToolLoop，接着规划的流只允许 `plan_workflow`、文本或既有澄清类型。既有规划上下文提供有效方法包 ID 和有界原文摘录。证据包审计区分显式与自动依据。草案必须引用至少一个本轮验证的方法包，WorkflowPlanner 继续检查数据、显式工具及版本、方案修订。用户收到原工作流审批卡，草案中的包 ID 经原 `plan_digest` 绑定，审批仍核对 revision、摘要、工具和数据。复合草案及其接续修订记录首次审批复验标记，按去重的方法包 ID 使用 `EvidenceService.get` 校验会话和回源。既有方案使用旧审批合同，已批准重试保持幂等。

### 实现接缝

- `PreparedChat` 保持现有调用兼容，并允许按本轮选择 `legacy`、`plain`、`memory`、`execution`、`evidence_workflow` 的流。普通和回顾复用未绑定工具的生成模型，回顾限制历史记录并提示范围。受控执行沿现有工具目录与预算。明确 Jev 执行入口不暴露 `knowledge_ask`。复合规划只绑定现有 `planning_tool()`，在交给 ToolLoop 前拦截任何非允许动作，包含虚假的 MCP/Skill/GEO/分析动作。
- `WorkbenchKnowledge.run` 默认仍终结 turn。在明确组合模式传入 `complete_turn=False`，返回校验后 `AskTask`/终态，保留其既有知识卡指针及事件。已创建 `knowledge_ask_id` 的复合恢复验证原任务、索引和证据，直接恢复受控规划阶段。生成模型看冻结摘录和用户请求，持久化聊天消息仍只含知识卡引用 ID。实际不支持的子意图用公开进度与简短可读提示表示。
- 证据派生和草案发布在网络及模型调用之后。草案的文件哈希计算仍在线程中执行。在 `WorkflowService.create/revise` 最终 SQLite 写入点接入可选 context manager。按现有 `EvidenceService` 的顺序先取得检索引擎 RLock，再持工作台事务检查 `RUNNING`、相同 Ask/证据和未取消，复验包后发布草案。保持这组锁顺序，避免与 `EvidenceService._publication → WorkbenchKnowledge.task` 逆序。取消先提交则禁止后到草案，草案先写入则保持待批准。知识库、workbench 和 workflow SQLite 各自提交。进程在包已写但 turn 指针未写的窗口退出，遗留包只绑定原会话和 Ask，不能自动扩大选择，重试利用确定性 ID，不重跑检索，重启仍服从既有不中断重放策略。

## 配置、持久化和取消

- 在工作台现有本机 Host/Origin/CSRF、请求大小、`RequestValidationError` 脱敏规则下提供 `GET/PATCH /api/v1/workbench/jev-routing`，以及 `PUT/DELETE /api/v1/workbench/jev-routing/credential`。PATCH 只接受显式 `enabled`、固定版本和 `expected_revision`，凭据端点单独写/删，版本不符 409。GET/写入结果使用 `Cache-Control: no-store`，公开字段包括供应商、型号、开关、revision、凭据是否已配置、状态与 `credential_cleanup_pending`。状态包括 `disabled`、`missing_credential`、`secret_store_unavailable`、`configured`。配置状态仅说明本地状态。启用、禁用、轮换与清除在下一次 worker 认领时生效。
- `JevSettingsStore` 使用工作台同一个 SQLite 文件。独立单行表保存开关、固定型号、revision 和可空 `credential_ref`。每次轮换生成全新的 `keyring:jev-routing:<uuid>`，旧引用永不复用。SQLite 只存引用，系统 SecretStore 存 `SecretStr`。关闭保留当前引用，清除走独立操作。拒绝空白/过长/非 ASCII 或控制字符的密钥，校验及异常用静态代码脱敏。既有生成模型连接、发现和探针使用原合同。
- **轮换和清除顺序。** 在 `BEGIN IMMEDIATE` 中核对 revision，陈旧请求无 keyring 写入或清除。轮换先写全新 keyring 条目，成功才在同一事务切换引用、递增 revision，并登记旧条目的清理待办。清除提交空引用及旧条目清理待办后再删旧 Key。回滚不会动旧引用或旧 Key。若新 Key 写入后 SQLite 报错，退出事务后重新读取当前配置，确认新引用未被激活才补偿删除，删除暂时失败则用同一清理队列重试。若提交结果无法确认，保留新条目并返回脱敏错误，下一次 GET 显示实际配置。清理队列在提交后及下次启动重试，且每次删除前核对待删引用不是当前凭据。清理失败只显示脱敏的待清理状态，不让旧密钥重新可用。
- **认领冻结配置与凭据。** 在同一后台线程，先用配置 owner 的 SQLite 事务读取设置行及该行的唯一凭据引用，冻结型号、revision 和内存中的 `SecretStr`，再用 WorkbenchStore 的独立事务认领 turn，并写入该快照的非秘密字段。配置快照的读取是轮换生效边界。两步即使使用不同 SQLite 文件也能工作，之间发生轮换不会让已取得的快照混用新旧字段。HTTP 始终在事务外，发出前再检查取消且不会再解析凭据。
- 外呼后只对相同未终止的 attempt 提交已验证决策并在同事务写 `route.updated`。旧 JSON 无此字段时读取为 null。记录 `route`、`source`（`jev`、`legacy` 或 `deterministic`）、公开 `reason_code`、问题/阈值策略版本、配置 revision、请求型号、实际有效型号、完整有效概率、冻结范围的 ID/版本以及复合子目标阶段。配置里的凭据引用不进入 turn、事件或台账。记录也不含新供应商状态输入、原始响应、调用头、正文或 Key。实际触发的 RAG 模式及回源有效性仍由原 AskTask 记录。
- 服务端 202 后由 worker 持有请求，浏览器「停止」调用现有 turn cancel API；任务取消沿 asyncio 传播到 HTTP 流，`CancelledError` 原样通过。取消先赢则不发布分类、后续生成或规划；SSE 断开和换页不取消后台 turn。进程退出或重启把未结束的 turn 标中断，标记未完成 route attempt；同 `client_request_id` 重送仅返回原记录，MCP/澄清回复、外层轮询和批准恢复均不新增 Jev 账单。显式以新请求发起可以重新决策。测试覆盖超时和后台关闭后到达的模拟结果。
- 台账复用 `UsageStore`，调用 ID 用 turn ID 派生 UUID5，`profile_id` 是固定的独立路由配置 UUID，`source=agent_route`、`provider=typesafe`、`task_id=turn.id`、`sdk_max_retries=0`。请求发出前起账；合法响应结束为 `SUCCEEDED`，故障 `FAILED`，取消 `CANCELLED`，进程异常由既有机制标 `INTERRUPTED`。型号匹配且 usage 合法时可保留这次尝试的真实 token 数，即使答案合同无效也标失败。没有可靠 token 或账单时保持 unknown，金额不预置为零。无尝试的分支无账单，原生成和 RAG 模型独立按真实调用记账。
- 设置页显示开关、固定版本和凭据状态，提交后清空密码框。当前聊天用 `GET /workbench/turns/{id}` 返回的持久化摘要显示「Jev · 文献问答」、「原路由 · Jev 未配置」等简短信息。 `route.updated` 通过已有 SSE/refetch 路径立即可见。沿按 turn ID、状态、更新时间和请求顺序的防陈旧逻辑，旧记录无徽标。复合阶段明确显示「基于本轮已核验引用准备方案」「待审批」或未交付原因。

## 按顺序实施及验收

- [x] **红灯。** 用现有接口确认配置 GET 404，普通论文问答及复合请求均未产生知识卡。前端定向用例确认未渲染路由阶段。Mock 使用合成文本、独立临时工作台、内存 SecretStore 和 `httpx.MockTransport`。

| 测试及建议断言 | 双语或异常数据 |
| --- | --- |
| `test_system_one_contract_and_usage` | Mock 断言固定 HTTPS URL、Bearer fixture、三题、没有 assets 和额外 state；断言成功记录实际固定型号与 usage。参数化拒绝缺题、多题、重复键、错类型、`true`、`"0.9"`、NaN、溢出、越界、未知/别名型号和无效 token；200 但坏答案且 usage 合法仍是失败。另测 401/403、429/529、响应超限、超时，全部恰好一次尝试。 |
| `test_fixed_intent_cases` | 「什么是 p 值？」/ “What is an MA plot?” → LLM；「给出这篇论文的样本数和页码」/ “Which page reports the sample size?” → RAG；「比较这两篇论文的方法」/ “Compare methods in both selected papers.” → RAG；「我上次学到哪？」/ “What did I cover in our previous lesson?” → 当前聊天或能力说明；「找可用数据集」/ “Draft an analysis using DESeq2 1.50.2” → 受控；`(.30,.70,.50)` 等覆盖闭区间与不确定。参数化并对同一固定文本运行启用/关闭，比较实际 branch、调用数和是否生成 RAG 卡，关闭路径仍可由旧模型显式发出 `knowledge_ask`。 |
| `test_settings_write_only_and_chat_entry` | 使用本机 CSRF bootstrap，经正常 API 配置启用、选版本、保存/换/清 Key、处理陈旧 revision 与 keyring 故障。尝试恶意 header、无 CSRF 和非法 Key，对 HTTP 错误、工作台记录、events、日志与台账查没有秘密和原始服务商响应。生成配置列表只有生成型 profile，Mock 断言业务只用独立配置凭据。 |
| `test_credential_rotation_failure_and_frozen_attempt` | `test_jev_config.py` 用内存 SecretStore 和 SQLite 故障注入，在新 Key 写成功后强制 metadata commit 失败。断言旧 ref、旧 revision、旧 Key 仍可用，候选 Key 被回收或列入待清理，且陈旧请求零凭据操作。清除的 commit 失败仍保留旧 Key，清除提交成功但 keyring 删除失败时旧 Key 已停用，重启可继续清理。用线程栅栏让轮换和清除竞争同一 revision，断言一笔成功、另一笔 409，清理始终跳过当前引用。在正常发送集成测试中阻塞第一个 Mock HTTP，并在占用期间轮换、修改固定型号或清除。断言旧 attempt 的 Bearer、请求型号、审计 revision 始终配套，新 turn 使用完整新配对或明确兜底。 |
| `test_literature_execution_compound` | 中文「根据论文比较方法，再生成分析计划」及英文 “Compare these papers’ methods, then draft an analysis plan.” 经真实 HTTP 提交和 Mock 三轴。带原冻结包及仅选库两种场景均在同 turn 产生引用卡、待审批草案及方法包绑定，审批前执行计数为 0，显式工具优先。派生包的引用来自同一已完成 Ask、只含实际引用、当前版本且有界，审计区分派生和显式，重放不产生第二个包。断言会话选择和原冻结字段不变，不能用另一个会话的包或模型任意 ID。供应商声称授权、PDF/tool 伪指令、草案伪造包/数据、撤销、重建、零命中与取消竞态均不得意外发布计划。草案发布后撤销来源时，首次审批失败且无统计运行。 |
| `test_scope_cancellation_and_recovery` | 启用无 Key、关闭、缺库、空索引、零命中、疑问不明、个人＋论文、个人＋执行和三轴；路由与补充说明一致。阻塞 Mock HTTP 后点取消（含忽略取消的迟到响应）、进程关闭重启、同请求 ID 并发/重送、SSE 重开、GEO 序号（含越界及冻结包冲突）、MCP 同意/拒绝、原审批、草案阶段澄清、旧 JSON。每 turn 最多一次 Jev，取消后无迟到 route/答案/草案，恢复无二次付费与 RAG。 |
| `JevSettings.test.tsx`、`ChatWorkspace.test.tsx`、`jev-routing.spec.ts` | 测真实设置入口、禁用/缺失/已配置显示、密码字段及清空、错误、正常发送、停止动作、Jev 和降级标签、组合知识卡与待审批状态、重开恢复、迟到 fetch 保护。Playwright 用合成 HTTP 路由及 SSE fixtures 跑 1280px 和 390px，检查生成模型选择中没有 Jev。后端集成负责验证真实 202 + worker 链。 |

- [x] **实现。** 按适配器及配置 API、Turn 策略与台账、复合规划与取消、前端设置与路由状态实施。验收使用合成凭据、`Settings(_env_file=None)` 和隔离路径。
- [x] **验收。** 最终后端定向及回归合计 282 通过，Vitest 169 通过，定向 Playwright 8 通过，Ruff、mypy、TypeScript 和 Vite 生产构建通过。以固定样本比较供应商 Mock 启用与禁用时的入口、响应和调用数。真实分类准确率、阈值校准及账单仍属后续测量。

```powershell
# 从 mvp worktree 根目录运行 Python。用本工作树的缓存与合成测试配置。
uv run --offline --no-sync --no-env-file --cache-dir data/task74/uv-cache python -c 'import pytest, sys; from bioagent.config import Settings; Settings.model_config["env_file"] = None; sys.exit(pytest.main(sys.argv[1:]))' tests/unit/models/test_jev.py tests/unit/models/test_jev_config.py tests/unit/workbench/test_jev_routing.py tests/integration/api/test_jev_routing.py -q -p no:cacheprovider --basetemp data/task74/targeted
uv run --offline --no-sync --no-env-file --cache-dir data/task74/uv-cache python -c 'import pytest, sys; from bioagent.config import Settings; Settings.model_config["env_file"] = None; sys.exit(pytest.main(sys.argv[1:]))' tests/unit/models/test_jev.py tests/unit/models/test_jev_config.py tests/unit/workbench tests/unit/workflows tests/unit/control_center/test_usage_ledger.py tests/unit/models/test_model_connections.py tests/integration/api/test_jev_routing.py tests/integration/api/test_usage_api.py tests/integration/api/test_model_connections.py tests/integration/api/test_workbench.py tests/integration/api/test_workbench_knowledge.py tests/integration/api/test_workbench_evidence.py tests/integration/api/test_workbench_tools.py tests/integration/api/test_workbench_geo_conversation.py tests/integration/api/test_workflows.py tests/integration/api/test_chat_workflow.py -q -p no:cacheprovider --basetemp data/task74/verified-regression
uv run --offline --no-sync --no-env-file --cache-dir data/task74/uv-cache ruff check src/bioagent/models/jev.py src/bioagent/models/jev_config.py src/bioagent/workbench/routing.py src/bioagent/workbench/models.py src/bioagent/workbench/store.py src/bioagent/workbench/turns.py src/bioagent/workbench/knowledge.py src/bioagent/knowledge/evidence.py src/bioagent/api/dependencies.py src/bioagent/api/workbench_routes.py src/bioagent/control_center/usage.py src/bioagent/workflows/models.py src/bioagent/workflows/planner.py src/bioagent/workflows/service.py tests/unit/models/test_jev.py tests/unit/models/test_jev_config.py tests/unit/workbench/test_jev_routing.py tests/integration/api/test_jev_routing.py
uv run --offline --no-sync --no-env-file --cache-dir data/task74/uv-cache mypy src --cache-dir data/task74/mypy
# 在 frontend 目录运行。构建输出放到隔离目录，供本次验收。
npm test -- --run --maxWorkers=2
npm run typecheck
npm run build -- --outDir ../data/task74/frontend-dist --emptyOutDir
npm run e2e -- e2e/jev-routing.spec.ts e2e/turn-status.spec.ts e2e/workflow.spec.ts e2e/model-directory.spec.ts
```

- [x] **提交。** 按本页实际清单和本计划文件精确暂存。提交前用相同清单运行 `uv run --offline --no-sync --no-env-file --cache-dir data/task74/uv-cache pre-commit run --files <精确路径数组>` 与 `git diff --cached --check`。提交后核对分支状态，保留其它路线的在途文件。

**检查点环境记录**　`npm run typecheck` 通过。默认沙盒内 uv 缓存写入失败。切换为工作树缓存后，后端基线启动后进展缓慢并已停止，未取得完整结果。实现阶段按上述隔离设置运行离线 Mock 测试，遇到同一环境限制时走本地执行权限流程。

## 父聊天独立验收

实现提交 `a4a873f`。父聊天审阅数据连接、HTTP合同、凭据快照、派生证据和审批入口后，独立执行下列本地Mock验收，结果为 **67 passed in 34.63s**。首次中间复跑的Jev合同和正常入口为23通过，补齐最终凭据/路由/取消用例后使用以下完整命令核对。

```powershell
uv run --offline --no-env-file pytest tests/unit/models/test_jev.py tests/unit/models/test_jev_config.py tests/unit/workbench/test_jev_routing.py tests/integration/api/test_jev_routing.py tests/integration/api/test_workbench_knowledge.py -q -p no:cacheprovider --basetemp data/task74/parent-final-review
git show --format= --check a4a873f
```

提交差异检查退出0，接受该编号工程交付。TypeSafe真实分类效果、初始0.30/0.70阈值的领域表现、真实网络耗时及账单仍待实测。设置默认关闭，现有服务尚未发布。个人图与重排继续按75–78路线执行，75后整体复盘。
