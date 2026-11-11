# Task55 有限证据包与有来源批注复核

日期2026-11-11；执行聊天01a1ca44-de0f-7d71-90f7-07f9d08f93df；统筹01a1ca18-8649-74c0-966f-ebb324c0592a。分支agent/bio-agent-mvp，既有worktree，起点9c1c08f。唯一实现写入者为本聊天，无新聊天/子代理、无push/merge。

## 实现与接口

EvidenceService接收WorkbenchKnowledge，复用task/hit、AnswerService.get、engine.validate与来源epoch。create输入仅turn_id/ask_id/1–6个chunk_ids；只接受实际citations，拒绝检索但未引用的候选。服务端固定scope、revision、requested/actual mode、fallback、Wiki快照与原ContextAudit。来源SHA256与LocalEvidence/SourceSpan坐标固定；正文每次从经哈希验证的索引/解析来源解析，不信任客户端或ask里的正文副本。

新增evidence_bundles仅保存UUID/时间、会话/turn/ask、chunk IDs、原文身份/坐标、快照/数值审计和hash。Wiki导航只存base/generation/page/chunk IDs与导航规范hash，不存title/statements。规范SHA256覆盖版本化动态payload，sort_keys/紧凑JSON/UTF8/exclude_none；读取不产生新时间。整个items规范JSON计入24000字节，包括重复SourceSpan.text与JSON开销，比单算quote/context更保守。

article_notes原source_reference_json仅存能力ID与类型，无body/回答/原文；用户body单独保存。source_comment只返回选择的chunk；research可关联bundle或已完成ask，也可加当前会话run。关联run时先查WorkbenchStore归属，再核验完成manifest、计划hash、GEO原始来源和每个产物hash；读取时也验证。缺run验证器失败关闭。notes无owner能力则隐藏系统来源正文，保留可编辑用户文字。删除库/文章仍不可见。精确接口及JSON见docs/personal-articles.md，Task56可直接调用。

## 事务、撤销与限制

锁顺序与AnswerService最终发布一致：engine锁→KnowledgeStore BEGIN IMMEDIATE；嵌套同线程复用事务，创建前后重复核验，读取发布前再次检查。失败读取使用_publication提交已观察的Ask撤销状态，再向调用方报错，避免外层回滚导致恢复磁盘文件后旧包复活。来源笔记事务沿用同一规则。SQLite快照与磁盘不可能原子锁定外部编辑；沿用已有文件hash/来源epoch与发布前校验，后续每次公开使用重新核验，不能声称OS文件系统沙盒或外部修改绝对原子。

仅交付后端，无聊天上下文、前端多选/保存按钮或模型自动笔记。Task56须冻结选择并在模型前/发布前调用get；不得将正文复制进普通Message或事件。基础安装重依赖导入回归沿用test_articles.py::test_base_imports_do_not_load_optional_rag，包含在完整集合中。无实际供应商、下载/升级依赖或统计运行；run测试是本地合成manifest和产物，不是R结果质量验收。

## 失败测试与修复

Python统一前缀`uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline`；pytest附加`-q -p no:cacheprovider --basetemp data/task55/<轮次> --tb=short`。

- 初次test_evidence.py与test_workbench_evidence.py：2个收集错误，EvidenceService模块不存在；包含实际业务断言与基于既有embedding/SQLite/AnswerService Mock模型的fixture。实现首轮9 passed in10.46s。
- 统筹预审Wiki导航复制及SourceSpan预算：先补测试，2 failed in6.51s（导航陈述确实出现在持久记录、缺预算函数）；修正为导航身份/hash与完整items预算。扩展到26 passed in19.49s。
- 恢复被篡改原文测试先1 failed in6.24s，证明失败读取事务回滚撤销可复活。修正_publication提交撤销后报错；补失败批注创建也不复活、无半成品笔记。
- 六条真实引用测试使用两份合成PDF/解析、本地真实索引与Mock模型完成ask，验证6条可用、7条拒绝、新文章不扩大旧包。核心fixture定义create_bundle/create_source_note/rebuild_source/read_note等真实服务辅助方法，无目标状态桩。
- 真正TestClient/SQLite路径覆盖创建/读取/批注/重建、Host边界、Origin/CSRF/owner；研究笔记测试使用合成完整manifest和真实文件SHA256，结果篡改后隐藏正文。
- 一次pytest临时目录父目录缺失（2 passed/6 errors）、Windows沙盒异步初始化阻塞均为环境故障，创建ignored目录/按权限流程正常本地重跑，不充当业务红灯；未跳检查。一次研究产物测试辅助模块导入错误（28 passed/1 failed），修正测试路径后通过。静态检查初轮发现类型/格式问题，修正后通过。

## 精确文件清单

- src/bioagent/knowledge/evidence_models.py
- src/bioagent/knowledge/evidence.py
- src/bioagent/knowledge/article_models.py
- src/bioagent/knowledge/articles.py
- src/bioagent/api/workbench_evidence_routes.py
- src/bioagent/api/knowledge_article_routes.py
- src/bioagent/api/app.py
- tests/unit/knowledge/test_evidence.py
- tests/integration/api/test_workbench_evidence.py
- docs/personal-articles.md
- docs/reviews/2026-11-11-task55-evidence.md
- docs/superpowers/plans/2026-11-11-personal-article-knowledge.md
- docs/progress/current-state.md

最终验收与收尾结果见下方追加记录。所有测试产物ignored data/task55；未暂存renv/数据/凭据/科研产物。用户renv SHA256为A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A，与起点一致。用户8000服务、根data/runs及旧付费额度未操作。

## 最终验收

- 指定完整集合：`pytest tests/unit/knowledge tests/integration/api/test_knowledge_articles.py tests/integration/api/test_workbench_evidence.py tests/integration/api/test_workbench_knowledge.py tests/integration/api/test_knowledge_retrieval.py tests/integration/api/test_wiki.py -q -p no:cacheprovider --basetemp data/task55/final --tb=short`：152 passed in60.49s，退出0，无跳过；5条既有matrix路由重复OpenAPI operation ID警告。初轮完整集合149 passed，新增验收用例后最终152。
- `ruff check .`：All checks passed，退出0；既有目录ACL warning。
- `mypy src`：121 source files通过，退出0。
- 无前端修改，按计划不重复浏览器测试。完整集合含基础安装导入测试。既有用户renv哈希未变。

收尾：13份任务文件pre-commit退出0，5 hooks Passed，YAML/TOML/JSON因无适用文件3项Skipped；首次共享缓存只读失败，按工具权限流程正常本地重跑通过，无依赖下载。指定文件diff检查退出0。明确暂存/cached检查与任务提交后以Git最终状态为准；仅保留用户renv改动。

## 统筹独立验收

执行聊天停写后，统筹核对提交7b52561及13份文件，复核持久记录不含Wiki正文、完整SourceSpan预算、来源批注范围、锁顺序和持久撤销实现。独立运行test_evidence.py、test_workbench_evidence.py、test_knowledge_articles.py，隔离`data/task55/parent-acceptance`：31 passed in23.49s，退出0。提交diff检查退出0，工作区只保留用户renv且SHA256与起点一致。结合执行聊天完整152项与静态检查证据，同意进入Task56；未运行外部模型或统计拟合。
