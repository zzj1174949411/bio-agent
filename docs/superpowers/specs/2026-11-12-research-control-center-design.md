# 科研 AI 管理中台设计

**状态：** 用户于 2026-11-12 确认会话中的六阶段方案；本文将该方案落为工程边界。

**2026-11-12 用户追加修订：** 中台统一管理模型/API，Agent与RAG共用目录；优先Task61统一目录，再Task60用量台账。评测结果/执行（59/62）归RAG应用，中台只聚合其任务和消耗。Task61本轮细化范围为既有生成模型目录与三应用同步，价格/预算策略归60；独立三前端已在58.1完成，浅色样式在58.3完成。下表保留最初阶段编号，后续以本修订与各任务规格为准。

**2026-11-13 用户最终修订：** 评测回到中台，同时覆盖 RAG 和 Agent，明确授权开始 Token/费用与评测。按 Task60 台账 → Task59 结果中心 → Task62 执行闭环顺序，逐任务验证提交。旧评测归RAG说明为历史决定，现以此修订为准。详见 `2026-11-13-usage-evaluation-design.md`。

## 目标与范围

本地单用户统一管理 Bio-Agent 和文献 RAG：看见真实任务和资料状态，追踪模型用量，比较 RAG 质量。复用 React/TypeScript、FastAPI、SQLite 与现有服务，不迁移科研数据，不安装完整第三方平台。当前从已完成并复盘的 Task54–56 后继续编号。

| 阶段 | 编号 | 可交付结果 |
|---|---|---|
| 项目接入与任务中心 | 57 | 内置本机 Bio-Agent/RAG 接入登记、只读任务汇总与总览 |
| 知识库运营 | 58 | 库与资料处理、失败、来源和版本视图 |
| 评测结果中心 | 59 | 既有评测协议、逐题结果与人工评分展示；随后整体复盘 |
| 用量台账 | 60 | 各调用入口的真实 usage、重试、失败与价格版本 |
| 模型与 API 管理 | 61 | 复用 profiles/keyring，项目绑定、显式诊断与预算策略 |
| 评测执行闭环 | 62 | 有界执行、取消、盲评、同协议比较；随后整体复盘 |

每次只实现一个编号任务。58–62 各自细化规格和实施计划后领取，不将本路线图当作已有实现。当前授权不包含真实模型费用、数据迁移、服务重启、远程部署、push 或 merge。

## 架构

浏览器调用 `/api/v1/control-center` 下的只读聚合接口；聚合器使用固定的本地适配器读取现有领域服务，不接收任意 URL、目录、SQL 或脚本。首版接入登记为代码内固定 `bioagent` 和 `rag` 两项，不另建配置数据库，也不与工作台的科研项目 UUID 混为一谈。外部服务注册和多人权限独立设计。

新模块 `bioagent.control_center` 只定义摘要契约、状态映射与汇总规则。API 组合已有已校验 run 列表和 KnowledgeStore 当前任务元数据；不拷贝论文、回答、提示词或科研 manifest。前端入口与聊天/知识库/设置互斥，进入中台不会销毁聊天组件或草稿。

中台只保存必要的管理数据；Task57 不持久化第二份任务状态，以原文件索引和 SQLite 为重启后的来源。用量和评测执行阶段需要自己的可审计台账时再增加持久化。

## Task57 数据与接口

`GET /api/v1/control-center/snapshot` 返回 `observed_at`、`sources`、`tasks`、`counts`。按最近更新时间倒序，以任务 ID 破同时间排序。每个来源最多返回 500 条，来源 `truncated` 明示截断；计数只代表返回集合。状态、来源筛选由前端对本次集合执行。

来源字段：`id`、`label`、`availability`（AVAILABLE/DEGRADED/UNAVAILABLE）、`observed_at`、`truncated`、`issue_count`。来源失败独立处理，另一来源仍可见；不可用时计数覆盖不完整，不能显示系统健康或“全部完成”。仅输出固定错误代码，不返回异常、路径或原始响应。

任务字段：带来源前缀的 `id`、`source_id`、`native_id`、`kind`、`raw_status`、`status`、`stage`、可空 `updated_at`、可空 `started_at`、可空 `qc_status`、`evidence_status`。损坏记录无法确定来源更新时间时为null，排序置后。不暴露原始目标、文档正文、filename、Key、checkpoint 或模型上下文。Task57 不输出未经证明的百分比/剩余时间/进程心跳。

| 来源状态 | 统一筛选状态 |
|---|---|
| Bio DRAFT/VALIDATING | PREPARING |
| Bio AWAITING_APPROVAL | WAITING |
| Bio QUEUED / RUNNING | QUEUED / RUNNING |
| Bio COMPLETED 且 manifest VERIFIED | SUCCEEDED |
| Bio COMPLETED 且 manifest INVALID | UNKNOWN |
| Bio FAILED/VALIDATION_FAILED / CANCELLED | FAILED / CANCELLED |
| RAG QUEUED / PARSING/INDEXING | QUEUED / RUNNING |
| RAG PARSED | WAITING（解析完成，等待索引） |
| RAG READY / FAILED / CANCELLED | SUCCEEDED / FAILED / CANCELLED |
| 索引损坏、未知状态或无效摘要 | UNKNOWN |

`raw_status` 保留来源枚举，不把 QC WARN 当作运行失败。READY 表示来源记录已就绪，不代表本次重新验证全部原文证据。来源可读仅说明观测成功，不证明任务进程存活。

RAG 只读查询联结未删除的 bases/documents 与 current_revision 对应的 job；忽略旧重试与删除内容。返回数据库元数据，不读取 parsed.json，不启动解析、embedding、问答或索引。Bio 复用原 `/runs` 列表的 manifest 一致性检查，不削弱证据等级。损坏 run 作为 UNKNOWN 占位摘要，保留数据问题数量。

## 界面与刷新

侧栏“管理中台”打开总览：来源连接状态、运行/排队/等待/失败计数，任务来源与状态筛选、手动刷新、5 秒刷新、最近观测时间，任务详情显示原始状态、来源阶段、QC、证据等级与更新时间。没有起始时间时不计算持续时间。当前只有状态快照，不生成虚假的历史阶段时间线。

刷新串行执行，卸载时取消定时器并忽略迟到响应；刷新失败保留上次快照但明确标记“连接中断，以下为历史快照”，所有状态不再标为实时。首次失败显示错误，不显示空列表成功。筛选为空与从无任务分别说明。移动端单列布局、长 ID 换行、用户文本由 React 转义。

Task57 仅提供查看和返回聊天，不新增审批/取消/重试动作。未来动作只调用原服务接口，并保留 revision/hash/审批与归属校验。

## 后续模块契约

知识库运营沿用 source hash、parse/index revision、撤销与归属边界。文章元数据和用户笔记不自动变成原文证据。

评测结果中心复用 `literature-eval.v1`、六类题目、development/heldout、冻结语料与 Wiki generation。未评分、未运行和失败不算零分或通过；模型评分与人工评分分别保存。不同协议不混比，参考答案不送入生成。评测执行默认 dry-run/Mock；真实调用需要独立的用途与总预算授权，不恢复旧 49/50 台账。

用量按实际请求/尝试记账，包含聊天、规划、Ask、Wiki、评测和远程 embedding。缓存与输入 Token 按供应商包含关系规范化，禁止重复累计。没有 usage 为 null，标记完整性；估算费用锁定模型、价格版本、币种与计价时间，不等同供应商账单。共享 Wiki 构建成本只记一次。历史未采集用量不反推为精确值。

模型配置复用现有 ModelProfile 与 SystemSecretStore；界面显示是否配置而非秘密，诊断显式发起且提示可能产生调用。预算告警与硬拦截分别声明；硬拦截需要覆盖全部请求和并发预留，不能靠展示图表保证。

## 验证

Task57 先写失败测试，再实现：状态映射、损坏摘要、来源部分失败、截断、稳定排序；真实临时 SQLite 的 RAG 当前 job/删除/重启；TestClient 的本机 Host/Origin、输入错误脱敏与只读性；React 的筛选、断线、迟到响应和入口；Playwright 的 1280/390px。模型全部 Mock，不读取凭据、不执行统计。

运行定向 pytest、Ruff、mypy、前端全量测试/typecheck/build 与新增浏览器验收；pre-commit 指定本任务文件，`git diff --cached --check` 后提交。保留已有 `renv/activate.R`，根目录 data/runs 和用户服务不动。

## 参考与采用边界

- [Langfuse tracing](https://langfuse.com/docs/observability/overview)：借鉴调用链与用量视图，Task57 不安装 SDK。
- [Langfuse usage/cost](https://langfuse.com/docs/observability/features/token-and-cost-tracking)：区分 usage、推算费用与未知；价格更新不覆盖历史。
- [Dify Knowledge Pipeline](https://www.dify.ai/blog/introducing-knowledge-pipeline)：借鉴资料处理阶段与质量检查。
- [LiteLLM virtual keys](https://docs.litellm.ai/docs/proxy/virtual_keys)：后续网关/预算候选，不引入首版运行依赖。
- [Ragas metrics](https://docs.ragas.io/en/latest/concepts/metrics/available_metrics/)：后续评分器适配候选，不能替代领域专家评分。

以上资料已在方案阶段查阅；采用 API/依赖前再次核对版本、许可与部署要求。
