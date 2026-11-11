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
