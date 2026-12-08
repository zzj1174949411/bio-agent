# 个人文章与阅读笔记

在左下角打开“知识库”，选择一个库，在“个人文章”中按标题、文件名、作者或 DOI 搜索，按标签（逗号分隔，全部匹配）、阅读状态和收藏筛选。每页50条；筛选始终限定当前库。原上传、解析、索引与 Wiki 管理保留在同页。

点击文章打开详情，可编辑标题、作者（每行一位）、DOI、年份、标签、阅读状态和收藏。空标题展示原文件名；保存后使用服务端规范值。DOI去前缀并转小写，标签去空白并按Unicode casefold去重。当前库内相同DOI显示疑似重复，不合并PDF。更新文章字段不会修改PDF、解析/索引版本或触发Wiki重建；Wiki旧标题仍为构建时文本。“查看原文PDF”走既有受控资源接口。

“我的笔记”只保存个人纯文本，每条最多16000字符，不参与RAG或Wiki，也不是论文证据。可以新增、编辑、删除和翻页。HTML按普通文字显示。首次元数据编辑revision从0变1；笔记新建为1。修改/删除要求当前revision，冲突返回409/REVISION_CONFLICT，界面保留草稿。文章保存期间字段暂时禁用；笔记刷新保留未保存文字和原revision。若服务端版本已变化，先复制草稿，再重新打开文章读取新版本后决定如何合并。切换库或文章会放弃当前未保存编辑，请先保存或复制。

本功能不依赖Docling/Torch、解析权重或LLM；既有文献即使未解析也可管理字段。缺少RAG依赖不会自动准备或下载模型。源文档/库删除后，元数据与笔记接口均不可见。

API（前缀 `/api/v1/knowledge`，沿用本机Host/Origin/CSRF）：

- GET/PATCH `/documents/{id}/metadata`：PATCH为全量字段替换，附JSON `expected_revision`；未提供的字段恢复默认值。
- GET `/bases/{id}/articles`：`text`、可重复`tags`、`reading_status`、`favorite`、`limit`（默认50/最大100）、`offset`（非负）。按created_at、id降序。
- GET/POST `/documents/{id}/notes`：列表同分页规则，POST为`{"kind":"personal","body":"..."}`。
- PATCH `/documents/{id}/notes/{note_id}`：body与expected_revision；DELETE使用查询参数expected_revision。笔记按created_at、id降序。

非法字段/类型/限额返回422/REQUEST_INVALID；source_comment与research创建当前明确返回422/NOTE_KIND_UNSUPPORTED。来源批注、有限证据包和聊天上下文接入留待Task55/56，不是本任务已交付功能。客户端不能写AI标记、来源锚点或主机路径。规范存储位于原知识库catalog.sqlite的独立表；不导出或复制原文/模型回答。

## Task55 后端证据包与来源笔记

证据包只接收当前会话已完成问答的实际引用，最多6项；整个items的规范JSON（包括SourceSpan.text、上下文与JSON开销）最多24000 UTF-8字节，超限整体422/EVIDENCE_LIMIT，不截断。source_status仅说明引用存活，不代表论文支持某个结论。

- POST `/api/v1/workbench/conversations/{conversation_id}/evidence-bundles`，JSON为`{turn_id, ask_id, chunk_ids}`，返回201及evidence-bundle.v1。
- GET 同路径`/{bundle_id}`，重新核验owner、turn冻结范围/mode/wiki、来源epoch、文件哈希及规范包SHA256；失效409/EVIDENCE_STALE。身份与created_at固定。
- POST `/api/v1/knowledge/documents/{document_id}/notes` 保留`{kind:"personal", body}`。原文批注使用`{kind:"source_comment", body, conversation_id, bundle_id, chunk_id}`；来源锚点由服务器解析，不接收quote/偏移/路径。source_content.items只含选中chunk。
- 研究笔记使用`{kind:"research", body, conversation_id, bundle_id? , chunk_id?, turn_id?, ask_id?, run_id?}`。必须提供bundle或完整turn_id/ask_id组合；文章必须是所给包来源之一，或仅提供ask时属于其实际引用。可同时提供bundle与ask。run必须属于当前会话，且已完成manifest、计划、GEO来源及所有结果文件哈希有效。无run可保存知识回答关联。
- GET notes仍分页；返回用户body、source_reference（仅能力ID）、source_status（none/valid/stale）和动态source_content。PATCH body与DELETE仍用expected_revision；失效时可继续编辑用户文字。文档/库删除后笔记不可见。无法核验owner时来源正文隐藏。

包与笔记的新增数据库列不复制原文、回答或Wiki陈述正文。来源重建/删除/篡改撤销；观察到篡改后，即使文件恢复也不复活旧ask。元数据修改不撤销，新文章不扩大旧包。纯文本笔记不参与检索或Wiki。

Task55未修改前端，尚无选择证据用于下一轮、聊天冻结或保存笔记按钮；Task56负责UI和上下文闭环。上述接口沿用本机Host/Origin/CSRF；资料属于本机工作区，Cookie不决定聊天归属，不授予统计执行权限。

## 在研究对话中使用文章证据（Task56）

1. 在聊天中选择知识库并提文献问题，等待“引用验证完成”。在回答下勾选实际引用，点击“用于当前研究”。
2. 对话顶部显示有效来源数与引用数，可展开核验原文，或“移除证据选择”。刷新后从服务端恢复；切换聊天不会带入另一聊天的选择。
3. 下一轮提交冻结当时的选择。最多4包；跨包按chunk去重后最多6条，完整原文证据序列化最多24000 UTF8 bytes，超限拒绝且不截断。相同文章的多个引用不是多项独立研究。
4. **本轮依据所选文献讨论；需要发起分析时先移除证据选择。** 本阶段带包问题只依据显式选中的原文回答，不额外扩库检索、不触发工具或分析。运行中的选择变更只影响下一轮。无包聊天沿用原行为，分析仍需人工计划审批。
5. 在“来源批注或研究笔记”写自己的文字，选一条引用后“保存原文批注”，或选引用后“保存研究笔记”。只有点击保存才创建记录；文章详情中可查看、修改或删除。研究笔记关联本次ask与包，API也支持经完整性校验的同会话run；界面本轮不自动关联结果运行。
6. 重建索引、删除来源或核验失败后，系统来源正文/回答/预览隐藏；用户文字保留。离线时不展示无法核验的系统来源，重新联网可重读。修订冲突保留草稿及原revision，复制草稿后重新读取再编辑。来源草稿仅在当前页面生命周期内缓存，刷新前请显式保存。

会话PATCH新增`selected_evidence_bundle_ids`；GET `/api/v1/workbench/conversations/{id}/evidence-selection`读取归属校验后的选择，Turn返回`frozen_evidence_bundle_ids`。旧JSON缺字段默认空。带包回答仍使用原知识回答端点及可撤销ask ID；普通消息内容与持久工作台事件不保存其正文。来源存活不代表回答语义、因果或统计结论正确。

本机访问：换浏览器、清 Cookie 或重启后，打开工作台并选择旧聊天即可继续，无需迁移；见[本机工作区访问](workbench-owner-recovery.md)。
