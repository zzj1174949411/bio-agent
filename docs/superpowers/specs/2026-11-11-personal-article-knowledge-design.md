# 个人文章知识库与 Bio-Agent 证据接入设计

日期：2026-11-11。

状态：用户于2026-11-11批准本书面规格，并授权按设计逐项实施，每个编号任务新建聊天，由原聊天统筹。批准不代表功能已实现、问答质量或外部模型能力已验收。

开发基线：`agent/bio-agent-mvp`，worktree `.worktrees/bio-agent-mvp`，提交 `1f82f19`。保留用户已有 `renv/activate.R` 改动、主目录 data/runs 和已有服务。本文为新增扩展规格，不改写原 bulk RNA-seq MVP 的统计执行契约。

## 1. 目标与首轮边界

将现有文献 RAG 产品化为本地单用户个人文章知识库：用户管理文章、记录阅读笔记、选择原文证据，在 Bio-Agent 对话中使用证据，并显式保存研究笔记。

首轮只复用现有 PDF 导入、Docling、BM25/E5/Qdrant、Wiki、原文预览和工作台。交付文章元数据/标签/阅读状态、原文批注/个人笔记、有限证据包与工作台接入；用户无需另行部署知识库服务。

Markdown/网页导入、Zotero 同步、Obsidian 双向编辑、Jev 供应商接入、重排模型、GraphRAG、多模态读图各自属于后续独立范围。本文明确其接口位置，不在首轮安装依赖、调用服务或开放任意网络抓取。文章管理不增加统计方法，也不开放任意代码执行。

## 2. 已有能力与设计选择

已核对源码及 knowledge-ingestion/retrieval/workbench/wiki/hybrid 使用说明：

- `knowledge/models.py`、`store.py` 保存 PDF、解析版本与任务；同库原始文件 SHA256 去重。
- `retrieval_models.py` 已有 LocalEvidence、SourceSpan、SearchHit、ContextAudit，包含原文位置与 parse/index revision。
- `retrieval.py` 提供 snapshot、search、validate；`answers.py` 核对任务引用和来源存活。
- `workbench/knowledge.py` 已将 knowledge_ask 绑定到服务端冻结的 turn，消息仅存任务引用。
- Wiki 是带原文来源和版本依赖的 AI 派生内容；Markdown 下载不是规范数据存储。

候选方案：仓库内模块、外部 Zotero/Obsidian 主库、独立知识服务。选择仓库内独立模块，复用现有认证/归属、事务、撤销和部署。后续外部连接器经相同服务契约进入，不直接改库或绕过校验。

原文 RAG 继续默认；现有小规模评测未显示 Wiki 混合的稳定优势。新增文章管理不自动换模型、改变分块或触发 Wiki 构建。

## 3. 数据分层与文章管理

### 3.1 ArticleMetadata

每份现有 document 对应一份可编辑元数据，document UUID 继续作为身份；不新建第二套文章/附件身份。

- title：可空、去首尾空白，非空最多 500 字符；展示时为空则使用原 filename。
- authors：有序作者名列表，最多 100 项，每项非空且最多 200 字符。
- doi：可空，最多 255 字符；接受 DOI 或 doi.org 前缀，确定性去前缀、去首尾空白并转小写。只作标识，不自动联网验证或补全元数据。
- year：可空，整数 1000–9999；不把未来年份自动判为无效。
- tags：最多 32 个非空标签，每项最多 64 字符；去首尾空白，按 casefold 去重，保留首次显示形式。
- reading_status：unread / reading / read，默认 unread。
- favorite：布尔，默认 false。
- revision、updated_at：服务端维护，用于乐观并发控制；默认记录 revision=0、updated_at=null，首次编辑后 revision=1。

增加独立 article_metadata 表，复用 catalog.sqlite 和 KnowledgeStore 事务边界。老文献没有元数据行时返回确定性默认值；首次编辑创建，读操作不隐式写库。元数据变化不改变原文 hash、parse/index revision，不撤销有效原文引用或触发重索引。Wiki 中旧标题仍是构建时的文本，原文预览使用当前元数据，不声称 Wiki 已同步更新。

同库 SHA256 相同仍沿用已有去重行为。DOI 相同只提示疑似同一文章，不自动合并、替换 PDF 或跨库共享记录。跨库迁移/合并首轮不提供。

列表支持 title/filename/author/doi 文本匹配、标签 AND 过滤、阅读状态和收藏过滤；仅在当前库内查询。分页 limit 默认 50、最大 100，offset 非负；稳定排序为 created_at DESC、document_id DESC。筛选参数在服务端规范化并使用参数化 SQL。

### 3.2 用户笔记与原文批注

Note 使用 UUID，归属 base/document，可为 personal（我的想法）、source_comment（对原文的批注）、research（关联分析的研究笔记）。保存纯文本，最多 16000 字符；服务端维护 revision/created_at/updated_at，新建 revision=1。笔记列表分页沿用 limit 默认50/最大100、offset 非负，排序 created_at DESC、note_id DESC。

personal 不要求原文锚点；source_comment 必须绑定实际命中的 LocalEvidence、SourceSpan 与原文 quote，服务端验证范围和逐字匹配，不接受任意来源 URL/主机路径。research 可保存用户明确选择的已完成知识回答引用、证据包引用和归属当前会话的 run ID。模型不得自动保存笔记。

用户输入文本与系统保存的来源依赖分开。删除/重建原文后，个人文本仍可编辑，但系统提取的 quote、回答正文和预览不能通过笔记接口绕过撤销；只返回失效标记与无正文的来源标识。已失效锚点不自动迁移到新索引。删除 document/base 后其元数据和笔记都不再通过公开接口可见。

笔记首轮不参与 RAG/Wiki 构建，不把个人推测当作论文证据；用户自己写入的内容按不可信文本展示，不成为 Agent 指令。

## 4. 有限证据包契约

新增 `evidence-bundle.v1`，通过内部 EvidenceService 创建和核验。该服务不调用 LLM；知识解释继续由已有 AnswerService 负责。

输入来自用户显式选择的已完成 knowledge_ask 引用：ask_id、选中 chunk IDs（1–6 个）和当前会话/轮次。服务端从 turn 恢复库范围和模式，不允许模型指定任意库、run、文件路径或扩大范围。选择必须属于该任务的实际 citations，而非仅属于检索候选。

包内保存：

- bundle UUID、schema、创建时间、所属 conversation/turn/ask；
- 固定库、source SHA256、parse/index revision、source epoch，以及使用过的 Wiki 快照；
- LocalEvidence、实际原文 SourceSpan、quote、章节/页码和上下文；
- requested/actual mode、fallback、原检索 ContextAudit 与证据选择审计；
- 规范 JSON SHA256，按 sort_keys、紧凑分隔符、UTF-8、exclude_none 序列化。

原文与上下文序列化上限沿用 24000 UTF-8 bytes，最多 6 项；超限整体拒绝并提示减少选择，不静默截断。创建所需的状态校验与写入使用一致的事务快照；读取、预览、送给模型前及发布解释前重新验证来源和归属。原始来源的物理篡改沿用现有哈希校验，不仅检查数据库字段。

无证据时不创建空成功包。持久记录保存引用和哈希，公开正文由核验后的来源解析生成，不将易失效文本复制到工作台事件、消息或新的导出缓存。来源撤销后返回 409/EVIDENCE_STALE，隐藏系统派生正文；证据包无法恢复旧答案或绕过旧 Wiki 撤销。规范哈希用于完整性审计，不等于来源仍存活或语义结论正确。

元数据/个人笔记更新不让原文证据包失效；原文删除、重建或既有撤销事件必须让其失效。创建后新增文章不会扩大该包。

## 5. 接入 Bio-Agent 的用户流程

1. 在知识库里维护文章字段、标签、阅读状态与笔记；点击文章能回到既有 PDF 证据预览。
2. 聊天选库并提问，沿用 knowledge_ask 和现有引用校验。完成后用户勾选引用并点击“用于当前研究”，由服务端生成证据包。
3. 服务端将包 ID 绑定当前会话；下一轮提交冻结选中包 ID，重新验证来源。模型只能使用该轮允许的包内容。
4. 方案讨论可以引用文献并解释理由，但数值来自原文或已验证结果。文献条件与当前数据条件分开展示；单纯关联不描述为因果或临床验证。
5. 涉及统计执行时仍通过现有结构化计划、人工审批和 Execution Controller。证据包不授予执行权限，不修改获批参数，不改变 plan hash。
6. 用户显式点击“保存研究笔记”，保存个人文字与来源引用。界面分别标注我的笔记、AI 整理、原文证据；不把模型回答循环当成独立来源写回 Wiki。

第一轮接入只扩展知识对话上下文与引用预览，不自动让 Planner 从论文修改参数，也不新增自动结果解读工作流。研究笔记可关联已有 run；读取 run 仍走原权限和结果完整性校验。

证据绑定作为独立上下文引用记录保存，不向原科研 manifest 嵌入论文全文。原分析产物不可变；未来独立解释产物需单独版本化，不能覆盖原报告。

## 6. 服务、API 和界面边界

新增职责建议：

- `knowledge/article_models.py`、`articles.py`：元数据与笔记契约、SQL 存储和并发控制。
- `knowledge/evidence_models.py`、`evidence.py`：有限证据包、规范哈希、来源核验；复用既有撤销机制。
- `api/knowledge_article_routes.py`：文章字段、筛选和笔记操作。
- `workbench/knowledge.py` 与工作台路由：对话归属、选择证据与冻结上下文。
- `frontend/src/features/knowledge/`：文章详情、筛选、笔记和证据包选择，API client 继续集中维护。

拟新增 HTTP 契约，实施计划须按现有路由参数核对后逐条落地：

| 方法 | 路径 | 行为 |
| --- | --- | --- |
| GET/PATCH | `/api/v1/knowledge/documents/{document_id}/metadata` | 默认值读取、带 expected_revision 的全量字段更新 |
| GET | `/api/v1/knowledge/bases/{base_id}/articles` | 元数据筛选与分页；旧 documents 列表不变 |
| GET/POST | `/api/v1/knowledge/documents/{document_id}/notes` | 有界列表、创建个人笔记或原文批注 |
| PATCH/DELETE | `/api/v1/knowledge/documents/{document_id}/notes/{note_id}` | revision 匹配后更新/删除 |
| POST | `/api/v1/workbench/conversations/{conversation_id}/evidence-bundles` | 从当前会话已完成 ask 的有效引用创建 |
| GET | `/api/v1/workbench/conversations/{conversation_id}/evidence-bundles/{bundle_id}` | 核验归属和来源后读取 |

研究笔记创建复用 notes，但 ask/bundle/run 的归属必须在服务端核验；笔记所属文章必须是选中证据来源之一。提供个人文本的请求不允许伪造 AI 生成标志。文献列表不返回笔记全文。

所有新增路由沿用本机 Host/Origin/CSRF 与 owner 边界。404 用于不存在/跨归属；409 用于 REVISION_CONFLICT、EVIDENCE_STALE 或不适用任务状态；422 用于非法字段或来源选择；超请求字节限制沿用既有 413。错误正文使用稳定代码，不含主机路径或供应商异常。

基础安装不导入 Torch/Docling；元数据与个人笔记在缺少 rag 依赖时仍可用。证据操作缺依赖时沿用明确不可用状态，不隐式准备模型。

## 7. Jev 与后续技术的位置

Jev 作为候选结构化意图识别适配器，位置在聊天入口：收藏/搜索/比较文献/解释结果/分析请求。支持复合请求的候选动作，不强制互斥单标签。代码验证动作 schema、所选库和注册工具，模型置信度不作为安全授权。

首轮不新增 Jev 凭据或调用。独立接入前锁定意图集、复合请求/歧义样本、原路由基线、错误率与延迟指标，比较后决定是否默认使用。供应商故障时只能回到现有路由或澄清，不能产生新的统计权限。

Zotero 是后续导入连接器，外部 item ID 与内部 document ID 明确映射；不得直接把外部删除传播为本地不可逆删除。Markdown/网页需要独立来源类型、定位和下载策略，不冒充 PDF 页码。重排先评测原文召回与最终上下文质量；GraphRAG 等图组件以实际跨文献检索缺口为依据独立立项。

## 8. 验收与测试目的

实施前必须先写失败测试，运行并记录红灯，再实现相应功能。模型使用 Mock；首轮无需真实 Jev、DeepSeek、Zotero 或下载模型。

| 验收项 | 关键断言与目的 |
| --- | --- |
| 老库兼容 | 旧 PDF 返回默认字段；重启后编辑保存；源/parse/index hash 不变 |
| 元数据 | 字段限额、标签/DOI 规范化、DOI 疑似重复不合并；筛选/分页稳定且不越库 |
| 并发 | 旧 expected_revision 写入返回 409，不覆盖较新笔记或文章编辑 |
| 批注 | 非命中引用、伪造 quote、跨文献/跨库和路径字段被拒绝 |
| 证据包 | 只允许实际 citations；有界、规范哈希稳定、创建/读取归属正确 |
| 撤销 | 删除/重建/磁盘篡改及并发迟到结果均不能返回旧正文；笔记不能复制复活旧答案 |
| 上下文 | 选中包按提交时冻结；新增文章不扩范围；预览和模型输入使用相同有效证据 |
| 执行隔离 | 文献或笔记中“跳过审批”不产生执行；选择证据不改变计划或调用统计工具 |
| UI | 编辑/筛选/批注/选择证据/保存笔记，错误与失效状态，宽屏/移动端和文本转义 |
| 可选依赖 | 无 rag 安装仍能启动与管理元数据；缺模型不会隐式联网 |

实施计划需给出精确 pytest、Ruff、mypy、前端单测/typecheck/build 和相关 Playwright 命令。沿用检索/Wiki/工作台撤销回归；元数据测试不需要重新运行真实统计拟合。每次只执行一个编号任务；若拆成三个编号任务，则第三项后整体复盘。

质量改进另行评测：召回与最终上下文分开统计，引用存活与语义支持分开统计，保留无答案和条件冲突案例。首轮通过不等于问答准确率提升。

## 9. 文档与交付顺序

设计阶段已提交规格与进度，不宣称完成 Task 54 功能，不更新旧 MVP 已完成项的含义。书面规格现已获用户批准，执行计划为 `../plans/2026-11-11-personal-article-knowledge.md`：Task54文章管理、Task55证据包、Task56工作台连接；每项包含文件清单、红绿测试和验收命令。每个编号任务新建聊天依次实施，由统筹聊天独立验收；完成三项后整体复盘。

无付费模型测试、push/merge、依赖升级、服务器重启或用户数据迁移。已有用户改动不入暂存。

## 10. 参考与解释

- [现有文献工作台](../../knowledge-workbench.md)、[原文检索](../../knowledge-retrieval.md)、[Wiki](../../knowledge-wiki.md)、[混合问答](../../knowledge-hybrid.md)：既有能力和限制。
- [Karpathy LLM Wiki 原始说明](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)：采用持续整理、链接和更新日志的模式；不据此推断本项目效果。
- [TypeSafe Jev 官方说明](https://typesafe.ai/blog/introducing-system-one-models-and-jev)：候选结构化决策接口，不把供应商能力声明当本地验收证据。
- [Zotero API](https://www.zotero.org/support/dev/web_api/v3/)：后续外部导入接口。
