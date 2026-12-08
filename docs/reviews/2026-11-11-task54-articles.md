# Task54 文章管理与个人笔记复核

日期：2026-11-11。分支agent/bio-agent-mvp；起点61c6f77；既有.worktrees/bio-agent-mvp。执行聊天01a1ca2a-4b0b-7041-90cd-bf83896f033c；统筹01a1ca18-8649-74c0-966f-ebb324c0592a。只执行54，使用executing-plans；用户已批准，不另派代理/聊天、不push/merge。

## 交付与取舍

ArticleStore接收KnowledgeStore，共享同一catalog.sqlite与BEGIN IMMEDIATE事务。元数据默认值不插行，编辑在事务内比较revision再写入；两实例同时写只能一方成功。元数据与文档记录独立，不写filename/hash/parse/index，不触发解析或Wiki。列表在当前库活跃文档中做参数化SQL查询、计数与稳定分页；SQL注册确定性casefold函数保证Unicode标签一致。元数据payload使用Pydantic JSON，保持字段约束与升级边界。

个人笔记按文档/库归属检查，服务端UUID、时间及revision，增改删与可见性检查处于同一事务。独立source_reference_json列为NULL，不复制来源正文；公开模型当前只有personal。来源批注/研究笔记请求明确422/NOTE_KIND_UNSUPPORTED，额外路径/AI标记/来源字段拒绝；没有Task55/56证据或上下文能力。

API沿用原本机Host/Origin/CSRF与请求字节限制；新增OpenAPI记录与错误模型。无Docling/Torch导入，缺失可选依赖时仍可管理已有文献，测试阻断重依赖并模拟transformers/Qdrant缺失；不改变旧LangChain的可选导入逻辑。

文章管理作为KnowledgeManager子模块，原上传/解析/索引/Wiki操作保留。前端集中API调用；筛选/分页限定当前库；详情/笔记纯文本转义。保存期间禁用编辑字段，服务端规范值回填；冲突保留草稿。笔记刷新按正文/修订处理dirty状态，保留未保存文字与其原expected_revision，不能把新服务端revision静默附加给旧草稿。

## 精确文件清单（21份）

- src/bioagent/knowledge/article_models.py
- src/bioagent/knowledge/articles.py
- src/bioagent/api/knowledge_article_routes.py
- src/bioagent/api/app.py
- tests/unit/knowledge/test_articles.py
- tests/integration/api/test_knowledge_articles.py
- frontend/src/api/articles.ts
- frontend/src/api/client.ts
- frontend/src/features/knowledge/ArticleLibrary.tsx
- frontend/src/features/knowledge/ArticleLibrary.test.tsx
- frontend/src/features/knowledge/ArticleDetail.tsx
- frontend/src/features/knowledge/ArticleDetail.test.tsx
- frontend/src/features/knowledge/ArticleNotes.tsx
- frontend/src/features/knowledge/ArticleNotes.test.tsx
- frontend/src/features/knowledge/KnowledgeManager.tsx
- frontend/src/styles.css
- frontend/e2e/articles.spec.ts
- docs/personal-articles.md
- docs/reviews/2026-11-11-task54-articles.md
- docs/superpowers/plans/2026-11-11-personal-article-knowledge.md
- docs/progress/current-state.md

没有改dependencies、锁文件、原统计执行或source撤销实现。

## 红灯和修复证据

Python命令统一前缀：`uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline`。pytest使用`-q -p no:cacheprovider --basetemp data/task54/<轮次> --tb=short`，所有产物ignored。

- 初始`pytest tests/unit/knowledge/test_articles.py tests/integration/api/test_knowledge_articles.py`：1个收集错误，article_models不存在。新契约未实现的预期红灯，不是语法失败。实现后初次指定集合34 passed in8.50s。
- 新ArticleDetail/ArticleLibrary前端测试分别在目标组件不存在时收集失败，Vitest各1 failed suite。补组件后通过；原用户场景断言覆盖空默认、作者/标签、409和迟到读取。
- 统筹预审草稿竞态后先新增测试：`npm --prefix frontend test -- --run src/features/knowledge/ArticleDetail.test.tsx src/features/knowledge/ArticleNotes.test.tsx`，3 failed /2 passed（刷新覆盖草稿、保存未锁字段），修复后5 passed。
- 明确笔记种类错误码：API专项1 failed in7.10s（REQUEST_INVALID不满足NOTE_KIND_UNSUPPORTED），修复后纳入最终36项。
- 中途缺依赖测试过度禁止LangChain尝试导入可选transformers，1 failed/35 passed；修正测试为模拟其不存在，同时禁止Torch/Docling加载，最终通过。这不是产品依赖回归。一次PowerShell替换引号造成测试语法错误，已修正，不作红灯证据。
- 首次Vitest沙盒临时目录ENOENT、Python TestClient在24项后阻塞；中止该进程，按权限流程在正常本地执行通过，不跳测试。不安装/升级包。首次前端全量1 failed/60 passed来自测试文字匹配同时命中textarea/p，限定p修正；typecheck夹具类型错误已修正。
- 首次浏览器2 failed（阅读状态select缺少明确可访问名、手机入口须先打开原项目抽屉），补aria-label与正确手机步骤后最终2 passed。

## 最终检查

| 命令（Python加上述前缀） | 真实结果 |
| --- | --- |
| pytest tests/unit/knowledge/test_articles.py tests/unit/knowledge/test_store.py tests/integration/api/test_knowledge_articles.py tests/integration/api/test_knowledge.py -q -p no:cacheprovider --basetemp data/task54/final-python --tb=short | 36 passed in12.89s，退出0 |
| pytest tests/unit/knowledge/test_retrieval.py tests/unit/knowledge/test_wiki.py tests/unit/knowledge/test_hybrid.py tests/integration/api/test_workbench_knowledge.py -q -p no:cacheprovider --basetemp data/task54/source-regression --tb=short | 55 passed in30.91s，退出0 |
| ruff check . | All checks passed，退出0；既有目录ACL warning |
| mypy src | 118 source files通过，退出0 |
| npm --prefix frontend test -- --run | 26 files /63 passed，退出0 |
| npm --prefix frontend run typecheck | 退出0 |
| npm --prefix frontend run build | 退出0 |
| npm --prefix frontend run e2e -- articles.spec.ts --workers=1 | 2 passed in3.4s，退出0 |

最终测试无跳过。浏览器为fixture API，不是实际Docling/供应商/统计端到端；1280/390px均实际编辑/冲突/规范回填、笔记增改删、文本转义和标签收藏筛选，断言无水平溢出。截图ignored data/task54/screenshots/，已查看两个宽度。个人管理基础安装测试仅模拟缺依赖，不卸载本机包。未运行无关R拟合或真实文献质量评测。

## 收尾与后续契约

指定21份文件的pre-commit退出0：Ruff、冲突标记、大小写冲突、大文件、私钥检查5项Passed；YAML/TOML/JSON没有适用文件3项Skipped。首次缓存SQLite只读失败，经工具权限流程在正常本地缓存执行通过，不绕过检查。cached diff检查、提交及最终状态以Git收尾为准。保留用户renv/activate.R的SHA256 A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A。根data/runs、科研产物与旧调用台账未操作；没有用户8000、真实Key/模型、网络下载、push/merge。

Task55可扩展ArticleStore与NoteRecord/source_reference_json，但来源正文必须动态核验及撤销，不能将引用复制为个人文本来绕过校验。文档UUID为唯一文章身份。元数据编辑不撤销原文；原文删除和重建继续沿用旧版本边界。Task55/56均未开始，54提交后停写，统筹验收后再派发。

限制：单本地用户；全量字段替换，省略恢复默认；切换文章/库不会保存未提交草稿，需先保存或复制。冲突不自动合并。PDF入口复用已有受控原文接口，不另建预览缓存。相同DOI只是提示。本文工程验收不说明文献问答质量提高。

## 统筹独立验收

统筹在执行聊天停写后核对提交c67d797的21份文件与源代码，预审发现的两处草稿竞态已补红绿回归。独立重新运行本任务指定Python四文件集合，使用隔离`data/task54/parent-acceptance`：36 passed in13.09s；重新运行ArticleDetail/ArticleNotes/ArticleLibrary前端测试：3文件、6项通过。提交差异`git diff HEAD~1 HEAD --check`退出0，最终工作区只有既有renv/activate.R且SHA256与起点一致。执行聊天记录的全量前端、静态与宽窄屏浏览器证据已核对。统筹同意进入Task55；本轮未重复真实供应商或统计运行。
