# Bio-Agent harness 改进实施计划（Task80.7–80.9）

> **面向 AI 代理的工作者：** 使用 superpowers-zh:executing-plans 在当前 worktree 逐任务内联实施。步骤使用复选框跟踪；每次只领取一个编号任务，不能把复选框拆成独立会话。完成三个编号任务后整体复盘。

**目标：** 让正常聊天入口完成规则与历史组装、模型工具调用、受控执行与观察反馈，最终从已核验的证据生成回答。

**架构：** 沿用 ConfiguredChatFactory、TurnService、ToolLoop、WorkbenchStore 和既有科研服务。新增小型 harness 模块承载协议、历史投影、步骤账本、预算与回答审查；不另建一个竞争的 Agent 主循环。模型层历史与界面 Message 分开，由同一持久化记录生成请求和 SSE 投影。

**技术栈：** 现有 Python 3.12、Pydantic、SQLite、LangChain/ModelAdapter、FastAPI REST/SSE、React/TypeScript、pytest、Vitest、Playwright；不增加框架依赖。

**依据：** [设计规格](../specs/2026-11-24-harness-loop-design.md) · [官方资料对照研究](../../research/2026-11-24-harness-comparison.md)。用户已同意原设计并授权改进计划。本文件描述预期实现和验收，Task80.7–80.9 已完成实现、自动验收和整体复盘；新建 turn 默认 v2，未部署后台服务。

## 执行环境与共同约束

工作目录固定为 `C:/Users/zake/Desktop/ai_study/bio_agent/.worktrees/bio-agent-mvp`，分支为 `agent/bio-agent-mvp`。起点 `f790b40`。保留用户 `renv/activate.R`，其 SHA-256 为 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`，以及未跟踪的 screenshots。

所有自动模型测试用 Mock/MockTransport，不读真实 Key，不访问真实账户；任务产物写入 ignored `data/task80-7`、`data/task80-8`、`data/task80-9`。Task80.6 的十次额度不能复用。需要新的真实联调时，完成可审查的用例与限额后单独申请预算。

新流程由 `Settings.harness_v2` / `BIOAGENT_HARNESS_V2` 控制，Task80.7–80.8 默认 false，定向测试显式打开。每个新 turn 保存 `harness_version`；旧 turn 固定 legacy。Task80.9 门禁通过后将新建 turn 的默认值改为 true；设置 false 仅影响之后的新 turn，不能使进行中的 turn 换引擎。

现有 UsageStore 只记用量元数据；请求内容保存在本地 harness 记录，不进入通用 usage 日志、Git、manifest 或 SSE。凭据、HTTP 认证头和环境密钥永不进入步骤记录。沿用原所有权及本机访问策略，不新增不必要的认证关口。

## 文件与接口分工

新增目录 `src/bioagent/workbench/harness/`，包含 `__init__.py`：

| 文件 | 职责 | 最早任务 |
| --- | --- | --- |
| `contracts.py` | 冻结的 ToolCall、ProtocolMessage、AssistantStep、Observation、RequestSnapshot | 80.7 |
| `protocol.py` | 完整流解析、批次验证、请求前调用/结果配对检查与供应商能力合同 | 80.7 |
| `projection.py` | 原界面历史、新协议记录、指令及证据来源合成不可变模型上下文 | 80.7 |
| `store.py` | 同一工作台 SQLite 内的步骤/调用/请求/审查记录与事务操作 | 80.7 |
| `budget.py` | 基础调用计数；80.8 扩展全入口预留、恢复和停滞检测 | 80.7 |
| `memory.py` | 当前聊天任务摘要、证据索引和受控引用读取 | 80.8 |
| `recovery.py` | 未结算调用分类、审批重核与后台 job 重新绑定 | 80.8 |
| `claims.py` | 严格事实引用、权威证据解析、数值和比较方向校验 | 80.9 |
| `finalize.py` | 候选回答、审查、一次修订与确定性事实展示 | 80.9 |

既有 `ToolLoop.run` 继续驱动循环；`TurnService` 管理路线、等待、取消与输出。只把当前改动需要的协议和记录逻辑移出 turns.py，不顺便重构其他模块。

### Task80.7：输入快照与原生工具反馈闭环

交付：显式开启新流程的聊天，能保存自定义指令并在原生 assistant/tool 协议中连续使用工具。基础上限和结果落库在本任务就生效；进程崩溃恢复的完整策略由 Task80.8 验收。

**新增文件：** 上表的 80.7 模块；`tests/unit/workbench/test_harness_protocol.py`、`test_harness_store.py`、`test_harness_prompt.py`；`tests/integration/api/test_harness_chat.py`；`tests/unit/models/test_harness_adapters.py`；`frontend/src/features/chat/AgentInstructions.tsx`、`AgentInstructions.test.tsx`。

**修改文件：** `src/bioagent/config.py`、`api/dependencies.py`、`api/workbench_routes.py`、`workbench/models.py`、`store.py`、`context.py`、`turns.py`、`tool_loop.py`、`models/adapters.py`；`frontend/src/api/types.ts`、`client.ts`、`features/chat/ChatWorkspace.tsx`。扩展现有 `test_context_meter.py`、`test_tool_loop.py`、`test_workbench_store.py`、`ChatWorkspace.test.tsx`；补齐 `frontend/src/features/models/errors.ts` 与 `errors.test.ts` 的明确错误提示，以及 `frontend/e2e/context-meter.spec.ts` 的本轮回归。

- [x] 先新增以下协议红例并运行。完整模型批次应保留不同 ID 的同参调用；传入未配对结果必须拒绝。`validate_history` 只用于下一次模型请求前，故不接受悬空工具调用。

```python
import pytest

from bioagent.workbench.harness.contracts import ProtocolMessage, ToolCall
from bioagent.workbench.harness.protocol import validate_history


def test_same_arguments_keep_both_call_ids():
    messages = (
        ProtocolMessage(role="assistant", content="", tool_calls=(
            ToolCall(id="a", name="lookup", arguments_json='{"id":"x"}'),
            ToolCall(id="b", name="lookup", arguments_json='{"id":"x"}'),
        )),
        ProtocolMessage(role="tool", content='{"ok":true}', tool_call_id="a"),
        ProtocolMessage(role="tool", content='{"ok":true}', tool_call_id="b"),
    )
    validate_history(messages)
    assert tuple(call.id for call in messages[0].tool_calls) == ("a", "b")


def test_unknown_tool_result_is_rejected():
    with pytest.raises(ValueError, match="TOOL_RESULT_UNMATCHED"):
        validate_history((ProtocolMessage(
            role="tool", content="result", tool_call_id="missing",
        ),))
```

```powershell
uv run --offline --no-sync pytest tests/unit/workbench/test_harness_protocol.py -q -p no:cacheprovider
```

预期首次因 harness 模块不存在收集失败。记录真实输出后才编写实现；以后补的边界测试也先确认失败。

- [x] 定义上述两个类型：`ToolCall(id: str, name: str, arguments_json: str)`；`ProtocolMessage(role, content, tool_calls=(), tool_call_id=None, provider_state_json=None)`。全部 frozen/extra=forbid；JSON 字符串先严格解析，拒绝重复键、NaN、Infinity 和超限参数。限制每个调用参数 16 KiB，每批最多 8 个调用，原生模型响应的累计解析缓冲上限 256 KiB；超限在执行前失败。`validate_history(tuple[ProtocolMessage, ...]) -> None` 检查同一批次 ID 唯一、结果匹配、工具名称稳定及下一次用户/模型消息前全部闭合。

- [x] 实现 `AssistantStep(content, tool_calls, provider_state_json, finish_reason)`：完整流先缓存、解析和校验整个批次，再交给 ToolLoop。生产原生输出以此类型交付，不再仅输出丢失 ID 的动作 dict；旧测试/legacy 动作通过明确兼容适配器处理。严禁流式参数前缀触发执行。同参调用可复用一次执行结果，但给两个 ID 分别生成 Observation。

- [x] 在 Conversation 增加 `agent_instructions` 和 `instructions_revision`，Turn 增加冻结文本、revision 与 `harness_version`。`PATCH /conversations/{id}` 增加文本和 `expected_instructions_revision`，使用事务比较修订，过期返回 409；空字符串可清除，UTF-8 超过 8192 bytes 返回 422。`begin_turn` 在持有同一事务时读取并冻结指令；重复 client_request_id 返回原 turn，不能因为指令后来编辑而重冻。普通标题更新不要求指令 revision。

- [x] 实现指令编辑组件：保存、清除、字节计数、失败保留输入、成功使用服务端 revision。现有启动信息返回 harness_v2_enabled；未启用时不显示可生效的编辑入口，避免保存了却未应用的假象。新聊天不继承其他聊天指令；当前 turn 显示“下轮生效”。模型模式和能力设置继续取现有配置；自定义提示词不得改变实际工具权限。先跑组件红例，再接入 ChatWorkspace。

- [x] 新增 `HarnessStore`，由 `WorkbenchStore.harness` 持有，沿现有 `_MIGRATIONS` 新增表：`harness_steps`、`harness_attempts`、`harness_calls`。分别以 turn/step 序号、attempt UUID、turn/step/call ID 为唯一键；FK 绑定当前 conversation/turn。每条 call 保存参数 hash、工具 revision、状态、结果及观察来源。请求、工具开始/结束和对应公开事件在同一 SQLite 事务内提交。公开 payload 只含阶段、ID、状态和安全摘要。补旧数据库顺序升级、重复打开、过新 schema 拒绝、聊天删除/清空与新表级联清理测试，不能让新 FK 破坏原 purge。工具 ID 只要求在其响应批次内唯一，不把供应商局部 ID 当成全局主键。

- [x] 请求快照引用不可变 `ProtocolMessage` 与工具 schemas，保留原始模型层控制参数和适配器协议版本。`projection.py` 依既有 event seq 合并用户输入、新步骤与最终显示消息；模型回复和最终 UI 消息有来源关联，不能重复进入历史。legacy 隐藏上下文保持兼容、不伪造成工具消息。新协议结果只写 harness 记录，停止双写 `CompactionStore.remember`。

- [x] 更新 ContextRequest、容量预览和实际发送共用同一投影；计量覆盖角色、调用 ID、参数、工具结果及协议字段。新增测试：仅改变 tool_call_id 时 request_hash 改变；当前用户消息只出现一次；未选 GEO 仍有实际科研能力；预览不访问模型或凭据。不改变既有使用量日志的隐私合同。

- [x] ToolLoop 对内置 GEO、Skills、read_context、MCP 和科研准备动作产生 Observation，使用原有服务完成调用；回答、澄清和准备方案的终止语义保留。批量调用先全部校验，按顺序执行；遇审批持久化当前索引及未执行余项，批准后继续，不丢弃余项。审批服务仍是批准与执行的唯一权威。

- [x] 基础门禁就地加入：请求发出前在账本预留，最多 12 次；工具调用前预留，最多 8 次；聊天活动时限 120 秒，所有失败计数。限额取服务端政策，不接受模型设置。Task80.7 先覆盖主循环；路由/压缩等全部入口在 Task80.8 验收前不允许把该模式作为默认流程。

- [x] 对三种配置协议使用本地 Mock transport 检查实际 JSON：DeepSeek 非思考/思考、OpenAI-compatible、Ollama；检查 assistant.tool_calls 与 tool_call_id、输出上限及供应商状态回传。适配能力未知时返回 `HARNESS_PROTOCOL_UNSUPPORTED`，不能静默丢失字段或更换模型模式。DeepSeek 的 reasoning_content 仅存受限协议快照并回传，不进入 UI、摘要或报告；不新增额外思维链生成请求。

- [x] 新增正常 API 轨迹：第一步 lookup，第二步读取其结果再调用另一个工具，第三步回答；断言实际载荷含匹配的原生消息，权限拒绝与未知工具零执行。混合有效/损坏调用的整个批次执行次数为零。工具阶段使用进度事件，候选最终回答先缓存在受限记录中；前端尚未启用新默认。

- [x] 执行验收，更新本节和 current-state，并明确默认仍关闭。精确暂存 Task80.7 文件，运行适用 hooks 与 cached diff 检查后提交 `feat(Task80.7): 接通指令快照与原生工具反馈循环`。

```powershell
uv run --offline --no-sync pytest --import-mode=importlib tests/unit/workbench tests/unit/models/test_harness_adapters.py tests/integration/api/test_harness_chat.py tests/integration/api/test_workbench_tools.py tests/integration/api/test_context_meter.py tests/integration/api/test_workbench_geo_conversation.py tests/integration/api/test_research_workbench.py -q --tb=short -p no:cacheprovider
uv run --offline --no-sync ruff check src tests
uv run --offline --no-sync mypy src
npm --prefix frontend run test -- --run
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

要求以上命令退出 0；预期失败是实现前的红例，不能把红例失败当作最终验收通过。未经本任务真实执行，不填写测试数量。

### Task80.8：任务记忆、恢复与共享预算

依赖 Task80.7 的协议、步骤账本与指令快照完成。交付：上下文压缩/读取和新 turn 的中断恢复有明确语义，所有模型入口都受同一预算限制；默认仍关闭。

**新增文件：** `harness/memory.py`、`recovery.py`；`src/bioagent/models/call_budget.py`；`tests/unit/workbench/test_harness_memory.py`、`test_harness_recovery.py`、`test_harness_budget.py`；`tests/integration/api/test_harness_recovery.py`。

**修改文件：** `harness/store.py`、`budget.py`、`projection.py`、`workbench/store.py`、`turns.py`、`compaction.py`、`compaction_store.py`、`tool_loop.py`、`routing.py`、`knowledge.py`、`api/workbench_routes.py`、`models/usage.py`、`models/jev.py`、`models/adapters.py`、`knowledge/answers.py`、`services/research.py`；若既有业务服务无需改变，仅通过调用边界注入预算，不为凑清单修改。扩展 `tests/unit/workbench/test_compaction.py`、`test_jev_routing.py`。

- [x] 先新增预算红例并运行。`HarnessLimitError` 继承 ValueError；`ProgressGuard(limit)` 的相同指纹连续计数在持久化账本中存取，以下单元测试验证纯规则。

```python
import pytest

from bioagent.workbench.harness.budget import HarnessLimitError, ProgressGuard


def test_three_unchanged_observations_stop_loop():
    guard = ProgressGuard(limit=3)
    guard.observe(tool="lookup", arguments_json='{"id":"x"}', revision="r1")
    guard.observe(tool="lookup", arguments_json='{"id":"x"}', revision="r1")
    with pytest.raises(HarnessLimitError, match="NO_PROGRESS"):
        guard.observe(tool="lookup", arguments_json='{"id":"x"}', revision="r1")


def test_changed_revision_is_progress():
    guard = ProgressGuard(limit=3)
    for revision in ("r1", "r2", "r3", "r4"):
        guard.observe(tool="lookup", arguments_json='{"id":"x"}', revision=revision)
```

```powershell
uv run --offline --no-sync pytest tests/unit/workbench/test_harness_budget.py -q -p no:cacheprovider
```

预期新增规则未实现导致失败。崩溃回归另用 fixture 驱动持久化服务，不能只测试内存字典。

- [x] 任务记忆包含目标、约束、用户确认、未完成项、已完成且可验证项与证据引用，全部带 message/event ID 和 revision。`memory.py` 只管理当前聊天；从实际原记录校验引用，不允许模型摘要覆盖审批或统计。工具结果保存完整原文引用，模型可见摘要保持合法 JSON、标注已读范围与未读内容。

- [x] 扩展 read_context 为受控 ID、字段与有界分页读取，不接受任意本机路径或 URL。读取跨聊天、不存在、已删除、hash 变化的证据稳定拒绝；限制每次返回 16 KiB，并以完整 JSON 页及 continuation token 表达余项。压缩不丢未配对调用，旧调用/结果闭合组可替换为带引用摘要；重建后必须通过 validate_history。供应商连续性字段不能由普通文本摘要重写；压缩整组协议历史时须按适配器合同创建新上下文，并用 Mock 实际发送载荷验证，不能只删 reasoning_content 而保留要求该字段的消息。

- [x] 预算账本为每次调用保存 purpose（route/chat/compact/plan/knowledge/repair）、预留序号、attempt ID、结果状态和用量引用。`models/call_budget.py` 提供可选上下文传递，既有非聊天评测保持原控制。模型回调与 Jev HTTP 请求在真正请求前原子预留；如果重启前已预留但响应未落库，仍占用额度。异步知识任务显式绑定父 turn 的预算，不依赖碰巧继承 contextvar。

- [x] 针对所有入口验证实际模型/HTTP 调用次数：第 13 次在网络前拒绝；重试、压缩失败与最终修订同样计数。SDK max_retries=0，禁止隐含请求绕开账本。路由失败回退也消耗一次；自动压缩最多一次触发且必须减少估算占用。工具次数与模型次数独立，错误观察和模型文本不能重置预算。用单调时钟记录当前进程活动，定期持久化消耗；未知中断时间保守计入，不以重建 deadline 清零。

- [x] 实现 ProgressGuard，把规范参数与当前证据 revision 作为状态指纹。连续三次相同观察触发 NO_PROGRESS，终止后额外模型请求为零。相同调用从持久化结果复用时不重新执行副作用；新 ID 仍写独立结果。真正状态刷新可继续，但不能绕过硬上限。

- [x] 调用开始前持久化执行意图、稳定幂等键与 read_only/idempotent/external_write 分类。恢复时原子补齐 NOT_STARTED、OUTCOME_UNKNOWN、ABORTED_BEFORE_DISPATCH；已经结算的结果不得覆盖。没有外部幂等保证的未知写入不重试。并发取消和迟到结果都使用 compare-and-set，确保不会把 CANCELLED 改成成功。

- [x] 调整 interrupt_unfinished 的新版本 turn 路径：保存等待批准者；正在执行者结算未知调用并保留可继续标记，不在启动时自动调用模型。提供 `POST /api/v1/workbench/turns/{id}/resume`，请求仅允许 expected_revision 与 client_request_id。服务重读 turn、审批、工具 revision、run/job 状态和预算；重复 resume 幂等；未知副作用需先核实，不能由 resume 参数宣称成功。旧版本继续原恢复策略。

- [x] 科研长任务继续使用原 job/run ID；聊天超时不重复提交或谎称统计取消。取消聊天和取消科研 job 分别按原接口确认状态。审批前统计次数零，审批过期、原文件或包版本变化仍拒绝执行。恢复不生成新的科研 manifest 或复制出第二份权威运行记录。

- [x] 崩溃注入测试分别停在请求预留后、工具意图提交前、外部副作用后但结果落库前、结果落库后、审批暂停、最终回答写入前。关闭并重新打开同一个 SQLite 再恢复，检查预算不清零、结果配对完整、已完成操作执行次数不增加、未知写入未重试、过期审批未提交。

- [x] 运行验收，更新计划/进度并提交 `feat(Task80.8): 补齐任务记忆与受控恢复预算`。默认仍关闭，不提前宣称完整 harness 完成。

```powershell
uv run --offline --no-sync pytest --import-mode=importlib tests/unit/workbench tests/unit/models tests/integration/api/test_harness_chat.py tests/integration/api/test_harness_recovery.py tests/integration/api/test_context_meter.py tests/integration/api/test_jev_routing.py tests/integration/api/test_workbench_knowledge.py tests/integration/api/test_research_workbench.py tests/e2e/test_extensions_workflow.py -q --tb=short -p no:cacheprovider
uv run --offline --no-sync ruff check src tests
uv run --offline --no-sync mypy src
```

### Task80.9：证据绑定回答、进度展示与端到端评测

依赖前两任务完成。交付：完成原用户要求的闭环，候选最终回答通过校验后呈现；整体门禁通过才切换新建 turn 默认路径。

**新增文件：** `harness/claims.py`、`finalize.py`；`tests/unit/workbench/test_harness_claims.py`、`test_harness_finalize.py`；`tests/integration/api/test_harness_answers.py`；`tests/e2e/test_harness_workflow.py`；`evals/harness/cases.json`；`scripts/evaluate_harness.py`；`frontend/src/features/chat/HarnessProgress.tsx`、`HarnessProgress.test.tsx`；`frontend/e2e/harness.spec.ts`。

**修改文件：** `harness/contracts.py`、`store.py`、`projection.py`、`workbench/models.py`、`turns.py`、`tool_loop.py`、`events.py`、`api/workbench_routes.py`、`api/dependencies.py`、`config.py`、`frontend/src/api/types.ts`、`client.ts`、`events.ts`、`features/chat/ChatWorkspace.tsx`、`ChatTimeline.tsx`；扩展相应已有测试。权威科研结果通过已有 ResearchService 只读接口取得，不重算统计。

- [x] 先定义并运行 Clu 比较方向红例。`FactReference` 表达当前聊天可见的结果 ID、严格字段路径、展示值、单位、比较名称和方向。验证函数返回 `CheckResult(ok, errors)`，错误为稳定代码。

```python
from uuid import UUID

from bioagent.workbench.harness.claims import FactReference, check_numeric_fact


def test_negative_fold_change_cannot_be_labelled_higher():
    claim = FactReference(
        chat_id=UUID(int=1), run_id=UUID(int=2), artifact="differential.csv",
        artifact_sha256="a" * 64, row_key="12759", field="logFC",
        value="-5.4428768841", unit="log2", comparison="BasalvsLP",
        numerator="Basal", denominator="LP", direction="higher",
    )
    result = check_numeric_fact(claim, authoritative={
        "value": "-5.44287688411243", "unit": "log2",
        "comparison": "BasalvsLP", "numerator": "Basal", "denominator": "LP",
    })
    assert result.ok is False
    assert "COMPARISON_DIRECTION_MISMATCH" in result.errors
```

```powershell
uv run --offline --no-sync pytest tests/unit/workbench/test_harness_claims.py -q -p no:cacheprovider
```

预期因 claims 模块未实现失败。另加错误字段次序、错误 FDR、跨聊天引用、hash 变化和 WAITING_USER 却声称完成的失败用例。

- [x] `AnswerCandidate` 定义 `facts: tuple[FactReference, ...]`、`interpretation: str`、`limitations: tuple[str, ...]`，均有条数/字节限制。`FactReference` 的字段路径只允许从权威结果 schema 中选择，不接受表达式、文件路径或 eval。`CheckResult` 分别记录证据、数值、单位、比较、运行状态与引用的核对结果；容差来自方法登记合同，模型不能设置。

- [x] 权威证据解析先核对聊天归属、run 状态、输入/结果 hash、实际产物字段与版本。数值使用 Decimal 或适用的固定容差计算，拒绝非有限值；log2FC 必须带 numerator/denominator；显著性不用于推断绝对表达量。事实块由权威值渲染，模型填写错误字段触发修订；不能只校验其自报 checked=true。

- [x] 最终回答阶段复用最后一次无工具响应作为候选，不再无条件请求一个“总结模型”。科研候选执行确定性审查；失败只允许一次 repair 请求，携带具体错误和权威证据引用，使用同一被冻结配置并计入总预算。repair 不开放工具执行，不改变审批，也不放宽容差。普通闲聊不要求科研结构或 repair 请求。

- [x] 二次失败或剩余预算不足时，输出确定性事实摘要和具体未验证项，不发布失败候选。模型自由解释以 unverified_interpretation 标明范围；不能声称校验了所有自然语言或全部生物学结论。保留原候选和审查记录，UI 只呈现最终事实块、解释与适当局限。审查通过后不再额外调用润色模型，确定性排版不改数值和方向。

- [x] 新增顺序 migration 的 harness_reviews 表，绑定 turn、候选步骤、证据 revision、审查版本、原候选与最终展示 hash。最终发布事务重新检查 turn 未取消、结果 hash 和证据 revision 未变，原子记录审查与唯一 final message；崩溃重试不能重复发布。最终聊天正文保持原 16 KiB 合同，较大内容使用完整事实摘要和报告引用，不截断 JSON 或数值。聊天 purge 一并清理审查记录。

- [x] 增加 harness.step.started/completed、harness.tool.started/completed、harness.review.completed 的公开事件类型，沿用原 event seq。HarnessProgress 只显示阶段、工具名、等待或失败，不展示原始模型协议内容。候选回答校验前不进入 message.delta；最终展示提交一次后才发 message.completed。SSE 重连及页面刷新按 ID/revision 复原，不新增重复消息，也不把旧 GEO 卡移动到新轮次。

- [x] 建立固定轨迹目录及评测脚本。每个 case 有 id、目标、用户输入、Mock 模型响应、Mock 工具观察、预期调用次数、预期终态和必要事实；脚本验证 schema 后执行本地隔离 app。输出各门禁的通过数、请求/动作次数、估算上下文变化、重启重执行次数、错误类型。测试不使用真实 Key，不因模型口头声称成功计为通过。

- [x] 至少覆盖 16 条轨迹：闲聊一次请求；两次不同工具接续；同参不同 ID；多工具审批暂停；损坏批次零执行；未知工具；恶意工具文本；大结果完整分页；压缩保留约束；过期审批；取消后迟到结果；崩溃未知写入；预算耗尽；三次无进展；Clu 一次修订成功；修订再次失败。旧实现仅比较其可适用轨迹；记录旧失败而非给不支持的功能虚构分数。正确配对、审批前零执行、停止后零请求、已结算调用恢复时零重执行为硬门禁。

- [x] 端到端从正常聊天 API 发送请求，用真实模型适配器加本地 Mock HTTP 检查实际消息，再核对最终用户可见输出。Playwright 通过 route fixtures 验证指令保存、工具进度、审批恢复、最终回答、刷新与历史顺序。已有 GEO/科研聊天测试保持通过。

- [x] 跑全部门禁后才将新建 turn 的默认 flag 改为 true；补默认路由与 legacy 继续路径测试并重跑受影响集合。后台服务发布不在本任务自动进行；记录实测源码路径、构建路径与运行版本，不能把本地测试通过写成生产上线。

```powershell
uv run --offline --no-sync pytest --import-mode=importlib tests/unit/workbench tests/unit/models tests/unit/geo tests/unit/workflows tests/integration/api/test_harness_chat.py tests/integration/api/test_harness_recovery.py tests/integration/api/test_harness_answers.py tests/integration/api/test_workbench_geo_conversation.py tests/integration/api/test_research_workbench.py tests/integration/api/test_workbench_knowledge.py tests/integration/api/test_context_meter.py tests/integration/api/test_jev_routing.py tests/e2e/test_harness_workflow.py tests/e2e/test_extensions_workflow.py -q --tb=short -p no:cacheprovider
uv run --offline --no-sync python scripts/evaluate_harness.py --cases evals/harness/cases.json --output data/task80-9/offline-evaluation.json
uv run --offline --no-sync ruff check src tests scripts
uv run --offline --no-sync mypy src
npm --prefix frontend run test -- --run
npm --prefix frontend run typecheck
npm --prefix frontend run build
npm --prefix frontend run e2e -- harness.spec.ts context-meter.spec.ts research.spec.ts geo-search-restore.spec.ts
```

若科研回归需要本地 R 包路径，在同一 PowerShell 进程先设置 `$env:R_LIBS` 为现有 `renv/library/windows/R-4.5/x86_64-w64-mingw32` 的绝对路径；R 调用仍统一走 Rscript。不改动用户 renv 文件。

- [x] 更新 current-state 与本计划的真实结果，完成 Task80.7–80.9 整体复盘：权限与统计边界、实际来源/结果、上下文与预算、恢复的已知限制、是否发布。只暂存本任务文件，适用 hooks 与 cached diff 检查通过后提交 `feat(Task80.9): 校验科研回答并完成 harness 闭环验收`；最后确认 Git 状态与原 renv hash。

## 每项提交的共同检查

逐项列出本编号任务新增/修改文件后执行精确 `git add -- <paths>`，不得使用 `git add .`。先检查暂存清单没有数据、密钥、截图、用户 renv 或其他任务文件，再执行：

```powershell
$env:GIT_CONFIG_COUNT = '0'
uv run --offline --no-sync pre-commit run
git diff --cached --check
git status --short --branch
Get-FileHash renv/activate.R -Algorithm SHA256
```

`GIT_CONFIG_COUNT=0` 只在该检查子进程内使用，避免本会话工具注入的空临时配置项破坏 pre-commit 子进程；不写用户全局 Git 配置。若 hooks 暂存/恢复用户修改失败，先恢复并核验原 hash，再继续，不能覆盖原文件。

## 初始计划交付记录（9bb67b1）

本次仅更新研究、规格、实施计划和进度，未修改实现代码；不运行计划中的未来测试命令，不将上述复选框标成完成。执行文档相对链接、代码块语法、占位符、需求覆盖与精确暂存检查。计划交付时下一项为 Task80.7；当前已完成，下一编号任务为 Task80.8。

## Task80.7 实施记录

已完成指令冻结、不可变原生协议、同库步骤账本与基础限额、批量工具反馈与审批暂停、SDK 载荷核对和前端入口。自定义指令只在服务端启用 v2 后显示；旧 turn 固定 legacy。

实测边界：Ollama SDK 丢弃工具 ID，v2 工具路径在请求前明确拒绝，legacy 保留；协议感知压缩尚属 Task80.8，因此计量和 API 明确停用，不用旧摘要替换原生历史。DeepSeek 非思考/思考与 OpenAI-compatible 的配对字段已经本地实际 SDK 验证。

验证：完整后端定向回归 298 passed / 2 skipped；两项跳过为需显式开启的公网 GEO 用例。前端 183 passed / 50 files，TypeScript 与 build 通过，Playwright 工作台/上下文桌面及窄屏 4 passed，Ruff 与 mypy 178 源文件通过。额外压缩与协议聚焦 60 passed；最终正常 API 账本/实际 SDK 载荷核对见进度。没有真实供应商请求或发布。

兼容修复：容量预览的临时 turn 不要求已入库；压缩验收按新 turn 的事件游标读取实际发送计量，避免误取最早 50 条中的旧压缩进度。浏览器旧文案断言的“时/后”差异改为语义匹配，截图归本轮 ignored data。相同冻结状态才比较请求 hash，运行事实变化必须改变 hash。

## Task80.8 实施记录

完成同聊天任务索引、原文受控分页、协议整组压缩、共享持久化模型预算和安全恢复，默认仍关闭。压缩确定性执行，不另调模型；实际 SDK 载荷变小，原文及连续性字段留账，发布 CAS 覆盖 harness 步骤/调用及既有状态。read_only 每次刷新真实观察，不永久缓存；已完成写调用按同 turn、规范参数、能力 revision 和原结果复用。无幂等保证的内置准备登记 external_write，普通异常与崩溃均不重试未知创建。

实际边界扩展：gateway/store 审批重核和错误原文、llm/planner 的父 turn 剩余时限、actions/context/models/API 合同，以及 test_tool_policy、test_workbench_analysis、test_workbench_knowledge、test_harness_prompt；未为清单修改无需变动的科研服务。知识异步任务和 GEO prepare_mapping 回调显式绑定父 turn；GEO 单次意图与 run 发布同步核对取消，仍等待原科学审批。受控服务回调的完成推迟到协议观察落库；已保存最终答复唯一发布。原 job/run/ask 仅重核，不再次提交统计。

红例覆盖预算模块缺失、六崩溃窗口、证据缺失、审批错配；独立审查指出的内置写入非幂等、提前终态、GEO 回调预算、首个大结果 hash 漂移均确认复现并修复，另验证普通异常、取消和压缩期间快照变化。正常服务/API 与真实 SDK MockTransport 验证第 13 次网络前停止、异步父预算、Jev、审批重启重核、重复 resume、原文跨聊天/hash 拒绝、大 JSON 分页及旧回归。

最终扩展后端 428 passed in 178.31s；之后增强知识回调的同 SQLite 重开恢复断言，1 passed in 8.83s。Ruff 通过；mypy 181 源文件通过。完整实际命令与范围见 current-state，日志为 ignored data/task80-8/backend-final.txt。旧工作台方案绑定测试补齐 Task80.7 新增 DeepSeek 适配器的 Mock，未降低原断言。无真实供应商/账户请求或发布，不复用旧真实联调额度；用户 renv 与 screenshots 保留。Task80.9 仍未开始，由原聊天独立验收后分派。

正式复审修复：新增正常 `/responses` 重开同库红例，复现未知写入及预算绕过、拒绝仍排队的 3 项失败。`/resume` 和 `/responses` 现共用持久化接续门禁，审批决策前检查，异步准备返回后再次核验；普通澄清、科研 run 已绑定但观察缺失、GEO 未知准备意图均不能绕过。合法 WAITING 审批继续，拒绝撤销能力并取消聊天，零新请求。完整扩展回归 437 passed in 183.21s；增强状态断言后审批恢复 API 12 passed in 15.72s；Ruff 与 mypy 181 源文件通过。详见 current-state 的正式复审修复记录；Task80.9 仍未开始。

增量复审修复：线程屏障 API 红例确认外部最后检查之后、accept_response 写事务之前可被 GEO 后台抢占。共同接续门禁现位于 accept_response 同一事务内，输入消息、pending_input 消费及 QUEUED 切换与后台准备 claim 原子互斥；覆盖后台先赢和响应先赢两种交错。仅补该窗口，未扩大功能；真实结果记录于 current-state 的增量复审补记。

## Task80.9 实施记录

完成命名字段、明确 chat/run/产物 hash/行键的事实合同、只读来源核验、一次受共享预算控制的无工具修订、确定性事实展示和未验证解释标签。新增审查 migration，保存候选、证据 revision 与展示 hash，并在最终发布事务内重新核验取消/删除/证据漂移和唯一性。初始目标 run 随审查冻结，repair 及其响应已保存后的恢复都不能换用另一条运行。普通 JSON、概念讨论和超限闲聊不会触发科研修订；科研问题的破损 JSON 仍拒绝。

正常 SDK/Mock HTTP 轨迹实际为 read_context → load_skill → 最终回答，不以同一种工具的两次调用冒充两种工具。固定 16 轨迹执行真实隔离 app/服务，输入、响应、观察、终态和必要事实与 trace 比对；改动这些预期会失败，CLI 复制清单反例证明子进程使用指定路径。实际 legacy 普通聊天基线为 1 次请求、0 repair、冻结 legacy；不支持的轨迹不虚构分数。

公开 SSE 和聊天进度区分初审与终审、工具等待/失败及完成；候选在审查前无 message.delta。新增工作台恢复按钮，沿已有 /resume 合同发送 revision/幂等请求 ID，回滚新 turn flag 后原 v2 仍可继续；原审批继续使用原接口。无需为凑清单修改已有工具循环、SSE 编码器或后端审批路由，统计计算仍由原服务负责。

切换前完整 568 passed / 2 显式公网跳过，评测/前端/静态门禁通过后才切换 Settings 新 turn 默认值。最终扩大后端 **648 passed / 2 skipped in 269.78s**，固定评测 **16/16**（协议 7/7、恢复预算 5/5、证据展示 4/4），Vitest **51 files / 189 passed**，TypeScript/build 与指定 Playwright **10 passed**，Ruff/mypy **183 源文件**通过。完整命令、主聊天 WIP 独立核对及 Task80.7–80.9 整体复盘见 current-state；日志位于 ignored data/task80-9。

本轮实现路径为指定 worktree 的 src，构建在 frontend/dist；未部署、push 或复用付费模型额度。8000 只读探测未取得响应，本轮不声称验收了运行后台版本。保留用户 renv 原哈希和 screenshots；只提交 Task80.9 明确文件，最终暂存/hook 结果记于 current-state。

### Task80.9 正式复审修复：科研模式不能由 repair 降级

`856c820` 的正式复审发现：首个结构化候选已进入科研审查，但无科研关键词的用户文本加 plain repair 会让后续审查重判普通回答。正常 SDK/API 与重开同 SQLite 的红例均复现错误文本公开（2 failed）。现以首条持久化 review 的 scientific 模式为根约束，正常修订及恢复均强制沿用；旧版已保存未发布 review 与根模式失配时重审，发布事务再核对模式。目标 run、单次修订预算、唯一发布及原普通 JSON/闲聊路径不变。

受影响回归 **404 passed in 86.36s**，独立固定轨迹 **16/16**，Ruff 与 mypy **183 源文件**通过。验证了 plain repair 不进入消息、SSE 或后续历史，显示权威摘要和 ANSWER_SCHEMA_INVALID；修订响应已保存、旧版错误 review 已保存两个恢复窗口均保持一次 repair/唯一 final。完整命令及收尾检查见 current-state。本增量只修模式冻结，不改前端、不发布或调用付费模型，原聊天增量复审已通过，见下文。

### 主聊天最终验收（2026-11-25）

已对实现 `856c820` 和修复 `9f858a4` 完成固定提交独立审查，唯一 Important 关闭，无剩余 Critical/Important。最终修复上独立复跑 finalize/answers/versions **25 passed**、evidence/重开 **25 passed**；实际评测 CLI **16/16**，另有历史真实隔离产物 **11 项核验通过**、原 56 文件哈希不变、0 新模型请求或统计 job。具体命令、时间、报告路径及验证范围见 current-state 的提交后独立验收。三个编号任务及整体复盘已完成；保留 `agent/bio-agent-mvp` 与原 worktree，未发布，不自动进入新任务。本次收尾仅更新验收记录。
