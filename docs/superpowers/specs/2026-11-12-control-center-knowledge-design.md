# Task58 知识库运营视图设计

**授权：** 用户确认中台六阶段方案，并在Task57提交后要求“开始做”。本次只实施Task58，延续既有本地单用户与原文证据边界。

## 可交付范围

中台增加“任务中心 / 知识库运营”两个页签。运营页展示库名、资料数与来源状态分布，资料列表支持按库、状态、文件名和“仅失败记录”筛选及服务端分页；资料详情展示原始文件名、SHA256、当前/已发布解析revision、解析器版本、索引revision、已登记embedding模型与维度、最近登记索引任务及失败代码。原文入口使用已有受控PDF API，点击时仍校验来源完整性。

本页只读，不重复实现上传、删除、重试或修改元数据；操作继续使用原知识库管理。无文件扫描、模型/embedding调用、统计计算或数据迁移。不添加token账单、评测、跨机注册或其他分析类型。

## 架构与接口

新增 `bioagent.control_center.knowledge`，通过现有KnowledgeStore受控事务读catalog.sqlite。只查询元数据，不调用document()/parsed()读取全文，不初始化索引/文章表。原有schema由应用正常启动初始化。

`GET /api/v1/control-center/knowledge`：

- `base_id` 可空系统UUIDv4；空值查看全部未删除库，给定已删除/不存在库返回404 BASE_NOT_FOUND，非v4输入422且不回显原值。
- `status` 可空，枚举QUEUED/PARSING/PARSED/INDEXING/READY/FAILED/CANCELLED/UNKNOWN。
- `text` 文件名子串，最多200字符；使用绑定参数与instr/lower，不把百分号或下划线当通配符。
- `failed_only` 默认false，匹配文献FAILED或最近登记索引任务FAILED，保留“文献仍READY但重建失败”的情况。
- `limit` 1–100，默认25；`offset` 0–100000，默认0。按created_at DESC、id ASC稳定分页。

返回同一事务快照：`observed_at`、`bases`（最多500个，另有bases_truncated）、各库total/status_counts、`scope_total`/`status_counts`（只受base_id影响）、`filtered_total`（包含全部筛选）、`items`、limit/offset。全库与分页计数分别标明，失败筛选不将失败索引重建当成原索引不可用。缺少任务/索引登记使用显式issue，不补造版本。

每个文献联结current_revision对应解析job、published_revision登记与活动index登记；最近登记索引job按index_jobs.rowid倒序取一条，避免混算旧重试。取消/重建后仍保留活动旧索引的场景分别展示。索引登记匹配需要index.document_id、parse_revision和文献current/published一致，文献为READY；该标记只说明目录记录一致，不代表磁盘索引/原文/向量本轮已校验。

库与文献删除条件同时用于汇总/分页。查询不读取模型凭据、笔记或回答，不导出文件路径。未知错误代码统一PROCESSING_FAILED；存储故障返回503 KNOWLEDGE_MONITOR_UNAVAILABLE，不序列化异常。Host/Origin/CSRF与输入错误脱敏复用中台既有边界。

## 前端行为

知识库页首次进入加载，修改筛选重置offset/详情；上一页/下一页使用服务端总数。手动刷新与每5秒刷新串行进行；筛选或切换页签时取消请求并忽略旧响应。刷新失败可保留旧列表但明确标历史快照，同时清除详情和原文入口；删除、筛选或分页移除选中文献后详情消失。恢复成功后需要重新选择。

资料列表由当前快照生成详情，无独立无校验正文缓存。原文链接在前端由返回的UUID构造固定本机API路径，使用新标签打开（noopener/noreferrer）；不信任服务端任意URL，不嵌入论文指令。数据库记录/登记匹配文案与真实完整性校验区分。用户文件名/库名经React转义；长hash/ID可换行，390px无横向溢出。

## 验证与交接

失败测试先覆盖：数量/删除一致性、跨库筛选、子串而非SQL通配符、分页、READY伴随重建失败、缺少索引登记、索引job损坏与错误脱敏、元数据查询不读取文件、重启持久。API测试用临时SQLite和TestClient，禁止解析/模型调用。

React验证筛选/分页、迟到返回、断线隐藏原文、刷新删除选中项、空与失败区分、页签接通。Playwright在1280/390px验证完整路径和安全转义。门禁：指定pytest、Ruff、mypy、前端全量/typecheck/build、Task57/58浏览器、精确pre-commit及cached diff。

保留renv原SHA256与会话隔离未提交改动；如其继续写共享文件，按差异块隔离并基于暂存快照验收。完成58后单独提交，下一Task59为评测结果中心；完成57–59后整体复盘。
