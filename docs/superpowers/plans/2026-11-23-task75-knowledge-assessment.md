# Task75 知识库导入与自动评测实施计划

> 审查稿。以一个编号实施。按下列复选框完成红灯、实现与验收，审查通过前保持在设计阶段。

**目标**　从 `/knowledge/` 一次提交 PDF、已有题集及预算，离页后继续解析、结构分块、建索引、测试问答并生成可回源的报告。

**架构**　给现有知识库增加一个 SQLite 持久化编排器，复用解析队列、索引发布、固定版本检索、正式问答的提示与引用验证、模型适配器及用量账本。工程指标、参考证据检索指标和模型评审使用各自的定义和分母。生产入口与正常知识库操作共存。

**技术栈**　FastAPI、SQLite、Pydantic、现有本机 PDF 与向量组件、现有模型适配器、React、Vitest、Playwright。

## 路线与范围

- 基于 `936fb37` 起草，工作区为 `.worktrees/bio-agent-mvp` 的 `agent/bio-agent-mvp`。原 `renv/activate.R` 及 `screenshots/` 属于用户现场改动。
- Task74 接通了 Agent 对话的 Jev 路由及复用既有知识，`/knowledge/` 主页仍由 `KnowledgePortal` 挂载 `KnowledgeManager`。现有上传提交解析任务，解析完成后由用户手动建索引。已有 `EvaluationDataset` 适合索引就绪后的离线协议，其原生证据依赖文档、索引、分块标识。现有中台 `LiveEvaluationService` 是按已冻结目标运行的线上评测，本任务复用其边界和接缝，保留原协议与 API。
- 建议 Task75 交付导入到报告闭环。将原 Task75「召回、重排及面向问题的证据选择，包括 Jev 原文片段分类的固定语料对照」改挂为独立 Task75.1，保持未完成。Task75 用当前 `bm25+dense-rrf60` 作为确定的基线。Task75 收尾立即作 Task73–75 三任务复盘，复核冻结语料、检索基线与各类评分证据，复盘前不开始 Task75.1。Task76–78 继续按原个人知识路线安排。
- 现在支持用户的问答 JSON 和小型合成示例。正式题库由后续单独交付，采用同一格式并给出题目来源、校对证据和适用语料。Task75.1 的真实对比需要事先具备冻结的参考题集和文献。当前任务不领取题库建设或重排。
- 主页提供三种提交方式。**导入并评测**选择现有库和 1–4 篇 PDF，按本次上传范围进行评测。**仅入库**无需题集和模型，自动完成解析、结构分块及索引，报告标为待评测。**评测已索引文献**点选所选库中 1–4 篇 READY 文献，立即冻结版本，无需再次上传。每题集支持 1–20 题，上传采用现有单次上限，同库相同 SHA-256 原文可复用。用户可沿用现有入口创建库和管理所有资料。

## 文件职责

| 文件 | 变更职责 |
| --- | --- |
| `src/bioagent/knowledge/assessment_models.py` | 新增版本化题集、证据锚点、预算、运行状态与严格评审档案合同 |
| `src/bioagent/knowledge/assessment_store.py` | 新增题集版本、运行、逐题与付费阶段预留的仓储，复用知识库数据库 |
| `src/bioagent/knowledge/assessment.py` | 新增持久编排、启动恢复、取消、记录、来源绑定与版本保护 |
| `src/bioagent/knowledge/assessment_scoring.py` | 新增参考证据定位及排名指标、自动评审提示与结果校验、报告聚合 |
| `src/bioagent/knowledge/index_catalog.py`、`src/bioagent/knowledge/retrieval.py`、`src/bioagent/knowledge/retrieval_models.py` | 绑定已有索引 Job，记录真实分块与索引阶段，沿用已有工作线程与版本保护 |
| `src/bioagent/knowledge/hybrid.py` | 从同一次原文检索保留按排名返回的候选，与实际送入生成的片段分开 |
| `src/bioagent/knowledge/answers.py` | 抽出最小共用纯函数，构造正式 RAG 输入并验证输出引用，以便评测使用同一合同 |
| `src/bioagent/api/knowledge_assessment_routes.py`、`src/bioagent/api/app.py`、`src/bioagent/api/dependencies.py`、`src/bioagent/api/local_access.py` | 新增同源 API 和后台生命周期，沿用 Host/Origin/CSRF，并在旧 32 KiB 默认前应用精确路径的 PDF 与 JSON 读取上限 |
| `src/bioagent/api/knowledge_routes.py` | 共用已有的批量 PDF 校验，保持普通上传合同 |
| `src/bioagent/models/store.py` | 模型快照、连接修订与凭据读取共用事务，嵌套读取用 SQLite savepoint |
| `src/bioagent/control_center/live_agent.py` | 修复 `InputBoundModel.astream` 接收 `turns.py` 的调用参数并维持评测线载荷控制 |
| `frontend/src/api/knowledgeAssessment.ts`、`frontend/src/api/client.ts`、`frontend/src/apps/knowledge/KnowledgePortal.tsx`、`frontend/src/apps/knowledge/portal.css` | 增加入口、状态导航、请求与轮询，复用同源 ApiClient 和初始化握手 |
| `frontend/src/features/knowledge/KnowledgeAssessment.tsx`、`frontend/src/features/knowledge/AssessmentReport.tsx` | 新增导入表单、任务恢复和逐题报告，普通管理组件及 ArticleLibrary、Wiki 路径在独立入口保留 |
| `tests/unit/knowledge/test_assessment_scoring.py`、`tests/integration/api/test_knowledge_assessment.py`、`tests/unit/control_center/test_live_agent.py` | 确定性分数与输入合同、完整持久流程及线载荷回归 |
| `frontend/src/apps/knowledge/KnowledgePortal.test.tsx`、`frontend/e2e/knowledge-assessment.spec.ts`、`frontend/e2e/knowledge.spec.ts` | 真实主页入口、表单状态、刷新恢复、桌面与窄屏逐题回源 |
| `docs/knowledge-assessment.md` | 操作说明与指标口径。下载模板由 `knowledge_assessment_routes.py` 提供并由测试读取 |
| 本计划、`docs/superpowers/plans/2026-08-15-bio-agent-mvp.md`、`docs/progress/current-state.md` | 记录路线变更、真实测试与交付状态 |

## `/knowledge/` 首页布局

| 区域 | 默认内容与操作 |
| --- | --- |
| 左侧库导航 | 知识库名称、当前选择及文献数。顶部保留易见的「文章」「Wiki」，库新建、改名和删除收进「管理知识库」。 |
| 中间工作区 | 首屏突出「导入并评测」，旁边切换「仅入库」「评测已索引文献」。提交卡按 PDF、题集、模型和预算排列。卡片下方显示当前任务的「解析 → 分块 → 索引 → 评测」状态、原因、耗时与可执行操作，随后是文献列表和历史运行。分块与索引若共用一个既有 worker，按实际事件展示状态，不虚构独立耗时。 |
| 右侧质量报告 | 宽屏显示所选任务的入库和质量摘要，可进入独立报告视图。逐题报告先呈现问题、结果与状态，展开后按参考、实际回答、检索候选、使用的上下文与引用、评审理由排列。报告 ID 在 URL 中可定位，历史运行可直接打开。 |
| 窄屏 | 库选择、主操作、当前进度、质量摘要、文献和历史按顺序堆叠，逐题报告独立打开。页内无横向滚动。 |

沿用现有浅色/深色主题和绿色强调色。依赖就绪状态只影响对应操作，详细诊断放入可展开的「运行环境」，旧安装命令移出首屏。文献条目优先显示文件、工作状态和「原文」路径，其他管理操作可从次级菜单到达。加载、缺题集、缺模型、未评分、取消、待继续、运行失败和完成均以文字表达。保留旧的 Agent 内嵌管理界面及其操作。

## Task75 接口和数据

- `POST /api/v1/knowledge/assessment-datasets` 导入 JSON，`GET /api/v1/knowledge/assessment-datasets` 列出版本。沿用同源保护。首期 256 KiB JSON 上限，服务端限制原始请求体并验证内容。相同名字可以有多个明确版本，规范化 JSON 内容指纹相同则复用；一场只引用一个不可变版本。浏览器显示题号和字段级错误，题集文本保留在其独立表。
- `POST /api/v1/knowledge/assessments` 接收 multipart 的 `options`（含 `mode`、`base_id`、请求键及对应题集、模型、预算）与上传方式必填的 `files`。已索引方式只提交明确的文献 ID，服务在同库检查 READY 并冻结版本。仅入库方式无需评测配置，评测方式须指定已导入的版本。返回 202 和运行 ID。`GET /api/v1/knowledge/assessments` 分页列出最近任务；`GET .../assessments/{id}` 返回冻结清单、进度、统计与逐题报告；`POST .../{id}/cancel` 持久记取消意图；`POST .../{id}/resume` 只恢复允许继续的本地阶段或从未占用的模型阶段。相同请求键和规范化配置/PDF 哈希返回原运行；同键异内容 409。连接断开后凭相同键查回，刷新可依后台列表重连。禁止在日志回显参考答案、模型负载、凭据或用户路径。
- 题集格式严格字段、低上限、显式版本。`questions` 按顺序冻结，问题和 ID 去首尾空白后不可重复。默认 `answerable` 为未知，用户提供该字段时才评合理拒答；可答/未知题至少有 `reference_answer` 或一条 `reference_claims`，明确不可答题允许以 `answerable:false` 单独表达预期。证据给 SHA-256（64 位十六进制）、1-based PDF 页码、可选连续原文片段。规范化只做 Unicode NFC 与空白折叠，分隔不同的源元素，无法唯一定位、仅独立 OCR/图视图、页/哈希不匹配时给出可诊断原因。合成样例可用一个带参考答案、一个验证合理拒答的题；说明可选证据如何补录。

```json
{
  "schema_version": "knowledge-assessment.v1",
  "name": "合成示例",
  "questions": [
    {"id": "q1", "question": "示例文献中的质控温度是多少？", "reference_answer": "20 °C", "reference_claims": ["质控温度为 20 °C"], "answerable": true, "category": "数值与单位"},
    {"id": "q2", "question": "文中是否给出了第二次复测的具体日期？", "answerable": false}
  ]
}
```

- 冻结运行配置含启动方式、库 ID、提交或所选文献 SHA-256、可选题集版本和哈希、已选生成及评审模型的 profile ID/安全快照/修订、固定检索算法、`k=6`、上下文/提示/评审规则版本、预算与 UTC 时间。解析和索引发布后一次性补齐 `{document_id, source_sha256, parse_revision, index_revision, embedding_identity, chunking_algorithm}`。再校验每题检索前、每次模型调用前及发布结果前的原文与版本，对删除、重索引或修订变化输出明确状态，停止相关工作，禁止混入新版本。历史报告只展示存档文本和引用标识，点击源走旧校验入口，已撤销的原文显示不可回源。
- 选择生成/评审模型并说明实际发往各模型的数据与上限。允许显式选择省略模型，生成缺失时仍运行检索，评审缺失时仍展示真实回答，缺少生成或参考资料时按项显示不评分。生成/评审都选中时显示最多 `2 × 题目数` 调用的自然上限，用户可设更低总次数与总输入字节、总输出 Token，界面同时显示各次输入和输出上限。沿用 `validate_limits`/`bind_output_limit` 验证可执行的模型控制。使用最终序列化消息计算输入字节，按最大输出上限预留 Token，先持久扣减再调用，保留超时、取消、无供应方用量时的预留，不承诺字节等于 Token 或实际价格。每调用独立记 `usage_scope("evaluation", task_id=<运行 ID>)`；报告按题和阶段记录实际提供商 Token 或未知状态。部署和验收禁止真实模型调用。

## 流水线与恢复

1. 先校验题集、模型配置、预算和整批 PDF，再复用知识库对原文的 UUID 路径与 SHA-256 去重。文献记录、解析任务、运行清单和幂等请求键在同一知识库事务中提交。提交完成后解析线程才能领取任务。进程在文件写入后、事务提交前中断可能留下未引用的原文文件；这些文件不会进入知识库索引或触发调用。
2. 在 FastAPI 生命周期内运行一个持久调度器，启动时恢复可继续本地阶段。SQLite CAS 领取，关闭 await 停止，解析和索引仍由各原有 worker 执行。文档解析任务和索引任务的「接受或复用并绑定」与任务记录更新用同一知识库数据库事务，产物本体走现有发布边界。指定版本已发布且可验证则复用。关联他处已提交任务时只观察，取消只传播给可以确认归属的未完成子任务；取消和发布竞争时持久状态以 CAS 为准。解析失败与索引失败区分，保留部分已入库与失败原因。只有全部目标索引校验通过才进入评测。仅入库场次产出索引结果并标为待评测。恢复在冻结前只重试失败或中断的本地阶段；已冻结来源需要重建时开新场次。
3. 评测启动后先在冻结语料上解析并绑定参考锚点，再开始逐题检索。逐题分别持久记录排序后的 top-6 检索结果、截断后真正送入生成的上下文、以及回答实际引用。沿用原文问答模式的上下文选择和共用问答提示、JSON 输出及引用检查，构造阶段参数时只把问题和真实检索上下文交给被测模型。索引只处理 PDF。评审模型另收问题、参考答案/事实、真实回答、上下文与有效引用，使用固定规则、禁工具、严格解析结构化输出。参考和 PDF 片段视为数据。
4. 逐题分别在 SQLite 运行记录的题目与阶段映射内建立唯一的 `(run_id, question_id, phase)` 持久预留。调用前检查预算、取消位、来源版本及模型快照，在唯一键事务成功后最多发送一次，适配器传输层重试为 0。结果原子提交时再核对取消和来源；重启发现预留无结果则 `interrupted_unknown`，保守占预算，允许用户恢复从未发起的阶段。取消标记未运行的题、关闭等待中的模型调用，保留已写有效结果和尝试用量，不接受迟到模型结果。失败留在报告，恢复动作不会自动重复已预留的付费请求。

## 报告口径

- 入库独立展示提交与去重文献数、解析/索引成功失败数、PDF 页数、chunks、解析器和切分版本、解析/索引/评测各阶段实际 elapsed（复用已有版本独立标记）及覆盖率。文献覆盖率 = 本次通过验证的可检索文献数 / 本次去重文献总数，共享库其他文献不入分母。
- 首期展示 **文档级 Recall@6 和 MRR@6**。只有参考证据全部绑定到此场原文、解析内容、固定索引且能验证时，该题方可评分。重复锚点或分块重叠不得增加 gold 文档数。检索排名由实际前 6 个 chunk 产生，按首次出现去重为文档排名。逐题 `Recall = |命中的相关文档| / |唯一相关参考文档|`，`MRR = 1 / 第一个相关文档名次`，执行成功且无命中为 0。宏平均除以实际具备有效标注和检索结果的题数，邻近明确显示该分母、总题数及无标注、锚点无效、未运行、取消、检索失败的计数。逐条显示页与使用的真实引用。首期不将页码／短句定位结果解释为段落级 Recall。

```python
ranks = list(dict.fromkeys(top_chunk_document_ids[:6]))
recall = len(set(ranks) & verified_reference_documents) / len(verified_reference_documents)
mrr = next((1 / rank for rank, doc in enumerate(ranks, 1)
            if doc in verified_reference_documents), 0.0)
```

- 回答报告按维度列结果及理由。答案正确性用 `正确 / 部分正确 / 错误 / 不可评分`；参考事实覆盖列 `覆盖条数 / 题集参考事实总数`；证据忠实性与引用支持逐项核对实际传入的 chunk，分别报告证据支持等级与受支持引用数；无依据主张列数量和具体句子；数值和单位按题目/参考适用性展示；合理拒答只在显式标注时评分。各维度含 `不可评分` 的原因和各自 `已评分 / 全部题`。结构化返回的事实序号和引用 ID 必须属于该题，错误格式显式失败，不自行猜补。对 `NO_EVIDENCE` 显示正式问答路径的实际行为，只有该场能验证明确的拒答输出时才交给评审。每题展示参考、真实答复、检索排名、实际送入片段、原因及原文入口。自动评审结果明确标「模型自动评审／待人工复核」。不展示综合分数。
- 最小持久计数示例：总计 4 题，2 题有有效参考，其中 1 题完成检索得 Recall=1，另一题取消。显示「Recall@6 1.00，已评分 1/4，其中另有 1 题取消、2 题无标注」，聚合维持「取消/未运行」的原始状态，不将缺失状态记作 0 或从总数隐藏。

## 红灯、实现与验证

- [x] **模型预算接缝先红。** 独立基线 `tests/unit/control_center` 为 48 通过、2 失败，已定位 `test_actual_agent_payload_limits_proposals_and_usage`、`test_ollama_wire_limits_and_usage`；原 Live API 和服务 6 通过。扩展红灯用例，验证 Agent 提供日常 `max_tokens`/`options` 时评测的 DeepSeek `max_tokens=200` 与 Ollama `options.num_predict=200` 仍由评测参数控制，禁止常规 8192 覆盖。以 HTTP mock 检查线载荷及一次调用的用量终态，中途取消时迭代器关闭。将调用方的输出控制字段剔除，再执行已经绑定的严格评测选项。直接调用与带工具的路径都测试，避免改变普通 Agent 设置。
- [x] **版本、工作流、评审与前端先写红灯。** `test_knowledge_assessment.py` 首批提交固定合成 PDF/假 worker、回调模型与屏障。断言同键提交并发只产生单个任务、关闭并重启后恢复原任务、部分入库失败阻断模型、取消守护/崩溃留下预留、仅验证过的该场版本用于回源、仅入库无题集和零模型调用、现有文献评测无重新上传或索引、排序命中/实际发送/实际引用三者可区分、参考答案唯一标记未进入 parser/embedding/answer 消息、无标记证据不评分、模型配置更新阻断新请求、预算耗尽后没有额外 HTTP 请求且报告保留分母。`test_assessment_scoring.py` 覆盖重复文档、多参考、不命中、无标注、检索失败、跨文档/歧义/过期锚点与伪造引用，在同理由重复或错误结构下拒绝。`KnowledgePortal.test.tsx` 先断言主页出现「导入并评测」、预算说明与合成模板，既有管理链接可达。记录首次失败及实际原因，完成失败证据后再修改实现。

```python
async def test_assessment_reference_only_reaches_judge(harness):
    run = await harness.submit_and_finish(reference_answer="REFERENCE_SENTINEL")
    assert run["status"] == "COMPLETED"
    assert len(harness.model_http_calls) == 2
    assert "REFERENCE_SENTINEL" not in harness.model_http_calls[0].body
    assert "REFERENCE_SENTINEL" in harness.model_http_calls[1].body
    assert harness.embedding_inputs == [harness.pdf_text, harness.question]
```

- [x] **完成本地链路和报告。** 按上表新增仓储与服务，保留既有任务和数据模型。更改模型接缝后运行真实适配器 mock HTTP 回归。新流水线持久运行状态至少含 `QUEUED / PARSING / INDEXING / EVALUATING / COMPLETED / FAILED / CANCELLED / INTERRUPTED`，详细阶段及各题终态支撑恢复与报表。逐题运行状态、模型阶段及取消/失败分母对刷新可见。
- [x] **接通主页。** 主表单常驻顶部，支持导入并评测、仅入库、评测已索引文献。评测时选择题集版本或导入、模型及预算，显示生成与评审发送内容。一次提交，结果区显示本场和历史列表。URL 或持久 ID 恢复选中运行。取消、继续、查看报告、展开题目和经验证回源均可操作。下面保留资料管理切换、引用、失败重试、删除、ArticleLibrary 与 Wiki。模板可从页面下载，既有管理界面不承担新流程。Playwright 在 1280 和 390 两宽度模拟 `/knowledge/` 同源请求，断言可见阶段、刷新恢复、键盘可用、逐题证据和无横向溢出。
- [x] **工程验收。** 所有模型测试使用 mock，不读生产库、不加载 `.env`。独立保留红灯和通过产物到 ignored `data/task75/`，记录测试数、退出码和未过项。已有线上评测边界同步验收。

```powershell
uv run --offline --no-sync --no-env-file pytest -q tests/unit/control_center/test_live_agent.py::test_actual_agent_payload_limits_proposals_and_usage tests/unit/control_center/test_live_agent.py::test_ollama_wire_limits_and_usage
uv run --offline --no-sync --no-env-file pytest -q --import-mode=importlib tests/unit/knowledge/test_assessment_scoring.py tests/integration/api/test_knowledge_assessment.py
npm --prefix frontend run test -- --run src/apps/knowledge/KnowledgePortal.test.tsx
uv run --offline --no-sync --no-env-file pytest -q --import-mode=importlib tests/unit/knowledge tests/unit/models tests/unit/control_center tests/integration/api/test_knowledge.py tests/integration/api/test_knowledge_retrieval.py tests/integration/api/test_knowledge_articles.py tests/integration/api/test_workbench_knowledge.py tests/integration/api/test_live_evaluation_api.py tests/integration/api/test_evaluation_center_api.py tests/integration/api/test_control_center_knowledge.py
uv run --offline --no-sync --no-env-file ruff check src tests
uv run --offline --no-sync --no-env-file mypy src
npm --prefix frontend run test -- --run --maxWorkers=2
npm --prefix frontend run e2e -- knowledge-assessment.spec.ts knowledge.spec.ts live-evaluations.spec.ts evaluation-center.spec.ts control-knowledge.spec.ts
npm --prefix frontend run typecheck
npm --prefix frontend run build -- --outDir ../data/task75/dist
```

- [x] **精确提交与审查交接。** 先提交实现供审查，以实现测试记录更新本计划、总计划和进度，Task75.1 保持未完成。按文件职责表逐条核对 `git status --short --branch` 和 diff，只追加本任务的路径；使用 `uv run --offline --no-sync --no-env-file pre-commit run --files @taskFiles` 和 `git diff --cached --check`，提交 `feat(任务75): 接通知识库导入与自动评测`。审查通过之前不替换生产静态目录、停止或重启 8000 服务。
- [x] **审查通过后现场验收。** 沿用 Task80.2 的部署路径。先核对已提交源与隔离构建的资产哈希、实际 8000 监听器及 launcher 路径；只读检查分析、研究、知识解析/索引、问答、Wiki、评测、工作流和 Agent 有无执行或等待提交的工作；有活跃工作则待自然结束或按用户已有授权处理。备份全部生产 SQLite（包括 WAL 中已提交数据）、逐表稳定行数与哈希、原静态目录及旧源版本，禁止输出表内容。停止已核实的服务后再次检查库快照，安装隔离构建产物，从最终提交导出独立 release，使用其源目录和隔离构建静态文件，并延续原生产数据根和现有运行配置启动。Task80.3 已从独立快照运行，须先核实实际 launcher 和 PYTHONPATH。使用 `Get-NetTCPConnection -State Listen -LocalPort 8000`、进程参数和已签出的提交核对服务身份。访问实际 `/knowledge/` 并核对 HTML 和静态资源哈希，桌面/窄屏只读验证新主页及历史回源路径，确认既有数据表摘要一致，新增表和空态正确。现场全程拦截写请求和外网，完整运行链在 Mock 浏览器与 FastAPI 集成测试验证。若版本或数据验证失败，从备份和旧提交恢复原服务；记录根因及复核证据。进度中标明独立审查、实际发布或待发布状态，再核对 Git，完成 Task73–75 复盘。

## 实现验收

- 初始 API 404 及原 Agent 预算接口两处错误，共 3 个红灯。主页新入口红灯 1 failed / 1 passed。集成过程中实测捕获模型 SQLite 事务嵌套冲突与已解析工作在取消时返回 409，修复后复验。
- 因知识库单元测试直接导入相邻测试工具，最终以默认导入方式单独执行 `tests/unit/knowledge`，160 passed in 63.08s。其余主题按计划使用 `--import-mode=importlib`，加入新文件 `tests/integration/api/test_knowledge_assessment.py`，160 passed in 34.12s。OpenAPI 输出 5 条来自既有矩阵路由的重复 Operation ID 警告。Pydantic Settings 和 uv 均禁用 dotenv，测试使用临时数据库、合成文献、模型 Mock HTTP 和本机向量库。
- Vitest 174 passed / 48 files。Playwright 8 passed / 1 skipped，跳过原先要求显式本机文献模型服务的 `knowledge.spec.ts`。新场次 1280/390 px 通过导入、刷新、评审摘要、逐题回源和失效引用。截图在 ignored `data/task75/ui`。Ruff、mypy 171 文件、TypeScript 与隔离 Vite 构建成功，最终产物位于 ignored `data/task75/acceptance-dist`。
- 精确文件的 Ruff、冲突、大小和私钥检查通过，YAML/TOML/JSON 无适用文件。父聊天独立验收 `fba58a6` 定向后端 105 passed in 20.66s，真实本地向量索引与 Mock 双模型独立探针通过。

## 8000 现场验收

- 实际源与静态均使用包含 Task75 和 Task80.4 的 `53c3fe7`，隔离快照为 ignored `data/task75/site_release/release-combined`。Task80.4 收尾 `fb6e9a5` 只有文档。源目录通过启动时 PYTHONPATH 指向快照的 `src`，任务数据路径与原服务一致。组合快照 Vitest 176 passed / 48 files、TypeScript 和独立构建通过。父聊天逐字节核对 312 个源文件等于提交。
- Task80.4 发布完成后重做只读空闲门禁及在线 SQLite 备份。基线为 11 库 / 58 表，待运行或等待提交任务为 0。首次重启保护发现旧 launcher 使用正斜杠，原进程继续服务。规范路径后再次确认摘要并停止原 7104。新 launcher/server 13240/59536。停止后摘要与备份相同，启动后原 58 表逐表行数及内容哈希一致，仅新增 `assessment_datasets`、`assessments` 两张空表。保留实际旧静态文件快照。
- 13 个实际 HTTP 静态文件与组合构建哈希一致，知识库页面及 4 项新评测 GET 可访问。父聊天独立核对同一 13 个文件、评测空态、模板及终态数据库摘要，证据为 ignored `data/task75/parent-live-http.json`。真实 Chrome 1280/390px 各显示新入口和 5 条历史原文链接，无横向溢出、页面错误、站外请求或写请求。现有 PDF 回源 200 并校验文件头。生产库无带引用的历史问答，未执行合成填充，引用修订校验由既有回归覆盖。
- 日志、稳定逐表摘要、数据库与旧静态备份、两张现场截图均在 ignored `data/task75/site_release`。无生产模型或统计请求。Task73–75 整体复盘已记录于进度。下一步由项目构建正式参考题集，接入同一入口。保留 Task75.1，用冻结语料比较召回、重排及证据选择。
