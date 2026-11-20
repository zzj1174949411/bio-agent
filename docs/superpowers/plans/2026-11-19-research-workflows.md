# 用户指定工具与论文计算复现实施路线

> **面向 AI 代理的工作者：** 按编号逐任务实施；可使用 superpowers:executing-plans，每次先写失败测试，再完成实现、检查与独立提交。每完成3个编号任务按仓库约定整体复盘。此文是实施路线，不表示下列功能已经实现。

**目标：** 用户通过对话指定工具、依照有出处的方法指导，推进可恢复的多步骤分析；论文复现逐图逐表给出真实验收结果。

**架构：** 单 Agent 生成有类型的 WorkflowPlan，确定性服务校验依赖、资源、工具和证据，持久化 WorkflowRun/StepRun。执行复用原 DESeq2 服务或已注册 MCP 网关；长作业由任务状态驱动，聊天只呈现进度及必要决策。保持现有 bulk 入口兼容。

**技术栈：** 现有 Python/Pydantic、SQLite、FastAPI、React/TypeScript、MCP ToolGateway、产物manifest和文献证据；不新增任意脚本入口。参考[平台设计](../specs/2026-11-19-bioinformatics-platform-design.md)。

## 本次设计核对

- 当前`domain/plans.py`的AnalysisPlan仍只接受bulk_differential_expression和deseq2。
- `extensions/gateway.py`已有MCP schema、能力revision和调用确认；工具能否实际使用取决于本机配置与连接。
- `workbench/tool_loop.py`限定8动作、120秒、最多3个Skill；它不承担长期论文任务。
- `knowledge/evidence_models.py`已有带来源定位和摘要的EvidenceBundle；它不等同于执行方法或结果校验。
- 现有执行registry在`tools/registry.py`，不是execution/tool_registry.py；规划前曾读错后者，已根据rg文件列表纠正。

## Task67：通用能力合同与用户工具约束（已完成）

2026-11-20优先级调整：用户要求学习其他Agent、简洁明了且实际能分析。本任务提前Task66，不能只交付抽象能力目录。需同时核验一条当前方法支持的完整计算链路与用户可理解的任务界面，形成真实工具/QC/图表/报告证据。外部数据连通、实际统计执行、外部模型与Mock结果分别记录；尚未接入的方法不列为已支持。借鉴与现场事实见[产品复核](../../research/2026-11-20-agent-product-review.md)。Task67开始时据此细化独立计划，限定一个可验收的纵向任务，不混入整个Task68–72。

**文件：** 新建`src/bioagent/workflows/__init__.py`、`capabilities.py`、`constraints.py`；新建`src/bioagent/api/workflow_routes.py`；修改`api/dependencies.py`和`api/app.py`绑定只读能力目录；测试`tests/unit/workflows/test_capabilities.py`、`test_constraints.py`及`tests/integration/api/test_workflows.py`。

- [x] 先写并运行失败测试：DESeq2为已验收内置能力；MCP仅被发现不能冒充已验证；能力revision变化失效；用户指定edgeR时不可替换为DESeq2；未知版本/能力输出明确缺口。
- [x] 实现Capability含任务/输入输出/环境/QC合同和planned/connected/verified/unavailable状态；ToolConstraint含required/preferred/auto、工具ID、版本与方法证据。
- [x] 适配既有DESeq2和MCP目录，不修改原统计执行权限。用户自然语言约束经模型提出、确定性检查；明确指定工具默认required，不适用时报告原因而非绕过。
- [x] 验证同名不同MCP服务、禁用/断开、schema变化、跨项目资源和伪造能力ID；能力目录不暴露凭据或原始私有配置。
- [x] 运行上述测试、Ruff/mypy及接口回归，更新进度、独立提交`feat(任务67): ...`。本任务产出是可查询且能强制工具约束的基础能力，不宣称整篇论文已能执行。

## Task68：可恢复的多步骤工作流与内置DESeq2适配（已完成）

**文件：** 新建`workflows/models.py`、`store.py`、`service.py`、`adapters.py`；修改`api/workflow_routes.py`、`api/dependencies.py`；测试`tests/unit/workflows/test_plans.py`、`test_store.py`、`test_service.py`及`tests/integration/api/test_workflows.py`。

- [x] 失败测试覆盖依赖成环、重复步骤ID、悬空产物、错误输入类型、required工具不符、未审批运行、重复恢复、过期计划版本。
- [x] WorkflowPlan保存目标/步骤/DAG/输入引用/工具快照/方法证据/QC/预期产物；WorkflowRun与StepRun独立于聊天turn，SQLite事务维护revision和事件，恢复不丢进度。
- [x] 内置DESeq2步骤经现有AnalysisService/执行审批运行，登记run_id和产物引用；不另写统计实现。MCP长作业只通过声明的submit/status/cancel适配器处理，未知结果进入需核对状态，不自动重复提交。
- [x] 参数或数据变更创建新版本，失效受影响步骤及下游，保留旧产物；验证断电恢复、取消、并发更新、失败重试及已完成步骤的安全复用。
- [x] 先Mock验证状态机，再真实固定小型counts完成DESeq2适配验收；两种证据分开记录。按Task68独立提交。

## Task69：对话规划与工作流进度界面（已完成）

**文件：** 新建`workflows/planner.py`、`workbench/workflow_actions.py`、`frontend/src/features/workflows/WorkflowCard.tsx`及相应测试；修改`workbench/actions.py`、`workbench/turns.py`、`frontend/src/api/client.ts`、`frontend/src/api/types.ts`及`ChatWorkspace.tsx`。

- [x] 失败测试覆盖“用指定工具”“可以替代”“你帮我选”的约束保留、对话修改只影响后续正确步骤、步骤结果进入下一步、旧事件不复活已完成任务；选择论文证据后仍能规划分析，不被当前frozen_evidence只路由knowledge_ask的分支阻断。
- [x] 模型生成WorkflowPlan草稿，服务验证能力/输入/约束并列出阻塞；论文证据可作为方法依据，执行授权仍由任务计划维护；主聊天可查看或调整计划、询问方法理由。用户不需把每步已知信息重复录入表单。
- [x] 界面展示步骤/数据/工具/方法出处/状态/真实产物、可恢复进度和必要确认；聊天关闭不取消任务，任务停止不删除历史证据。
- [x] 验收对话→计划→审批→执行→QC→报告，以及工具缺失、恢复、用户换方法的宽窄屏流程。Python/TypeScript/浏览器分开验证，按Task69提交；随后整体复盘Task67–69。

## Task70 原计划：论文方法与图表复现目标提取（后移）

**文件：** 新建`workflows/reproduction.py`、`method_evidence.py`；修改`knowledge/evidence.py`的明确适配边界、`api/workflow_routes.py`；测试`tests/unit/workflows/test_reproduction.py`、`test_method_evidence.py`及小型合成论文夹具。

- [ ] 失败测试覆盖原文缺失参数、主文与补充方法冲突、仅凭摘要推断方法、不可取得数据、文档提示注入、把实验操作当软件执行。
- [ ] 从用户论文及可访问补充材料生成ReproductionTarget清单：图/表/结论、证据页码/章节、数据编号、样本/分组、工具/版本/参数、参考数据库和原始代码来源。
- [ ] 每个事实标记paper/documentation/user/recommendation/unknown；原文未说明参数不补成作者事实。方法建议解释依据、假设及替代取舍，用户确认后纳入计划版本。
- [ ] 同一目标保留原文方法与替代方案；缺少数据或工具成为显式阻塞，能继续其他独立步骤。完成语义/安全/证据隔离测试后按Task70提交。

## Task71：图表/统计目标比较与复现报告

**文件：** 新建`workflows/comparisons.py`、`reproduction_report.py`；修改`artifacts/manifest.py`的可选工作流谱系合同；测试`tests/unit/workflows/test_comparisons.py`、`test_reproduction_report.py`及报告集成测试。

- [ ] 失败测试覆盖只运行成功却标为复现、缺失图表被算完成、改变数据后仍声称原文数值复现、由模型凭图片外观判定统计结果一致。
- [ ] 执行前登记比较目标与容差，确定性代码计算可量化差异，保留原/新数据和图表引用；对需人工解释的结果保留待核验状态。
- [ ] 逐目标输出已复现/部分复现/不一致/受阻/未验证；分别描述相同数据复跑、方法替代、使用自有数据验证。保存输入hash、环境、版本、参数、随机种子、日志、QC和来源。
- [ ] 合成正反例验收并按Task71独立提交，不把合成报告当真实论文复现成功。

## Task72：公开论文的真实端到端验收

**文件：** 新建`docs/reviews/YYYY-MM-DD-paper-reproduction.md`与去数据化验收manifest说明；在`evals/`加入资源引用和预期断言，不提交受限全文、大型原始数据、运行产物或凭据。

- [ ] 选择可取得全文/补充材料、公开输入数据、明确工具版本和有限计算成本的论文作为首个验收对象；记录选择依据、预期可复现目标和材料缺口。
- [ ] 从对话入口完整执行当前已接入工具覆盖的所有计算目标，保留实际数据/软件/资源/费用证据与每项比较结论；不能完成的目标如实标记，不以另一个更容易的分析替代原目标。
- [ ] 用户指定工具路径和Agent依文献推荐路径都验证；实际工具、统计计算、外部模型和Mock测试分别记录。按Task72提交验收文档；随后复盘Task70–72。

## 检查命令与交付顺序

新增单元/集成路径须在所属任务创建后再运行：`uv run pytest tests/unit/workflows tests/integration/api/test_workflows.py`；涉及执行适配时补原`tests/integration/api/test_workbench_analysis.py`，涉及聊天补`tests/unit/workbench`，涉及MCP补`tests/unit/extensions`。Python检查`uv run ruff check <本任务精确文件>`、`uv run mypy src/bioagent`；前端`npm test -- --run`、`npm run typecheck`及所属Playwright场景。外部模型单元测试使用Mock，真实统计/论文验收另记，不伪造成功。

每个任务按实际修改精确pre-commit、git diff --cached --check、更新计划/进度、独立提交；发布前备份且不打断现有分析。本文未创建上述未来模块，也未运行不存在的测试。Task65/66的压缩与长期事实继续保留为当前已批准实施顺序，Task67起按依赖接入本路线；用户后续明确调整优先级时更新进度后执行。

2026-11-20 更新：Task65 已发布，Task67 按用户调整的优先级完成本地验收，详见[独立计划及实际证据](2026-11-20-task67-tool-constraints.md)。Task68 已通过 API 完成两步真实 DESeq2 验收，详见[独立计划](2026-11-20-task68-workflow-runs.md)。Task69 已完成对话及真实计算验收，见[独立计划](2026-11-20-task69-chat-workflows.md)。用户随后明确先在工作台直接运行 edgeR、limma、独立批次校正、通路富集与单细胞流程，按[调整后的 Task70](2026-11-20-task70-workbench-research.md)交付。原论文提取及 Task71–72 仍待实施，Task66 后移。
