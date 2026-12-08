# Task56 工作台证据接入验收记录

日期：2026-11-11。执行聊天：01a1ca5e-2e22-7882-be6c-c9946821f5e2；统筹：01a1ca18-8649-74c0-966f-ebb324c0592a。起点f886c86，既有worktree/agent/bio-agent-mvp；使用executing-plans，仅本聊天写入，无子代理、新聊天、push或merge。

## 实现与取舍

Conversation保存最多4个包ID，Turn提交时冻结；旧JSON默认空。EvidenceService逐包使用原sticky撤销事务，跨包去重后6条/24000 UTF8字节上限，不截断，不用外层数据库事务回滚已观察的撤销。送模SearchHit.chunk来自engine.validate规范原文，不信任历史ask.evidence中的正文副本。

带包轮次直接进入AnswerService，不经过普通聊天/工具循环；只使用选中的实际citations，不追加检索。这样范围可解释且总预算固定；无包聊天保留原路径。AskTask增加会话与包能力ID，模型前、发布前及COMPLETED读取重验；原有epoch、磁盘hash、引用/取消检查继续生效。持久Message.content为空，工作台事件只有ask状态与ID，历史/SSE/预览仍沿用来源撤销。引用预览与送模使用同一规范chunk。

前端提供引用多选、用于当前研究、单条原文批注、显式保存研究笔记；选择面板按conversation.id挂载，迟到结果不能进入新聊天。来源与用户正文分层，失效/离线时隐藏来源并保留文字，dirty编辑和原revision保存锁沿用54。研究笔记来源按页码/章节/原文/回答显示，不展示整包内部JSON。界面只关联ask/bundle；run可通过55 API显式关联并继续使用原完整性验证器，不新增自动结果解读工作流。

## 红灯与修复

- 新增选择/去重/归属业务测试后，规定后端两API文件及evidence unit集合：**1 failed, 38 passed /25.79s**，缺少EvidenceService.resolve。前两次是沙盒pytest临时目录和未建立basetemp父目录错误，不计业务红灯。建立ignored data/task56并经权限流程运行后才取得该红灯。
- 前端EvidenceSelection失效场景首次因组件不存在失败；实现后该业务断言通过。全量首跑另遇Vite沙盒临时文件ENOENT，经权限流程离线重跑；旧聊天错误提示测试曾因额外alert冲突失败，证据状态改用局部status后通过。
- 统筹预审要求验证历史ask正文副本：**1 failed /6.52s**，实际返回forged instructions而非包原文；改为engine.validate返回的规范chunk后通过。审计method改为explicit-bundles，避免虚报BM25/dense执行。
- 真实队列新增测试最初因测试未将旧turn转RUNNING后完成、又在提交后start触发恢复中断而失败；修正fixture顺序，非业务红灯。最终5项聚焦（正常、生成中撤销、排队撤销、取消、规范原文）通过。
- 未修改科研Planner、plan hash计算或审批/执行控制器。带包路径无工具入口，Mock stream若调用即抛错；轮次无run_id，注入“跳过审批”不触发普通聊天/执行路径。

## 验收矩阵

| 项目 | 证据 |
| --- | --- |
| 老库、元数据、并发编辑 | 54已验收；本次完整回归保留CAS/dirty/revision与旧JSON默认空测试 |
| 包所属、实际引用、hash、限额 | 55全套回归＋新增跨包去重/包数/归属测试；完整序列化字节预算沿用55 |
| 冻结、模型范围、执行隔离 | 新增TurnService真实队列＋Mock捕获实际messages，仅选中chunk；修改选择不改本轮 |
| 撤销与取消 | 提交/排队/模型生成/发布/读取、history/SSE/原文preview原回归；取消不发布正文 |
| API闭环 | TestClient真实SQLite/索引/引用验证：创建包→选择→提交冻结→受限Mock回答→保存研究笔记→重建后回答/包/笔记来源撤销；非UI桩 |
| run来源 | 55真实合成manifest/产物hash验证器回归保留，不执行R |
| UI | Mock route-fixture文章→回答引用→用于研究→下一轮→保存笔记→刷新→模拟源重建→正文隐藏/用户文字可编辑；1280/390px |
| 文本与竞态 | React转义；旧稿/409、保存锁；切换会话丢弃迟到预览，离线隐藏系统来源 |
| 可选依赖 | 完整knowledge集合含基础安装导入边界；没有新依赖/模型下载 |

## 最终验证

Python统一`uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline`；为规避环境问题额外使用`-p no:cacheprovider --basetemp=data/task56/...`。计划指定集合：

```text
pytest tests/unit/knowledge tests/unit/workbench tests/integration/api/test_knowledge_articles.py tests/integration/api/test_workbench_evidence.py tests/integration/api/test_workbench_knowledge.py tests/integration/api/test_knowledge_retrieval.py tests/integration/api/test_wiki.py -q
ruff check .
mypy src
npm --prefix frontend test -- --run
npm --prefix frontend run typecheck
npm --prefix frontend run build
npm --prefix frontend run e2e -- articles.spec.ts evidence.spec.ts knowledge.spec.ts wiki.spec.ts hybrid.spec.ts --workers=1
```

首完整Python **221 passed /69.03s**，5条既有matrix OpenAPI operation ID warnings。加深TestClient冻结闭环后该API文件 **3 passed /9.94s**，最终完整重跑结果在收尾记录追加。Ruff通过（既有ACL遍历warning），mypy **121 source files**通过。最终前端 **28 files/66 passed**、typecheck/build退出0。Playwright **4 passed/3 skipped /10.4s**：articles与新evidence各宽窄2项；knowledge/wiki/hybrid旧真实本地模型服务器用例因显式环境开关未启用跳过，未读取凭据激活或准备模型。

浏览器为Mock HTTP fixture，服务端验收为独立TestClient真实本地链路，不能混称真实供应商验收。截图在ignored data/task56/screenshots/{selected,evidence}-{1280,390}.png，已目视检查选择说明、来源失效和用户编辑、纯文本显示及无横向溢出。无真实供应商、Key读取、统计执行、付费台账操作或用户8000服务使用。

## 54–56 整体复盘与限制

54将可编辑文章信息与原文索引分开，55让笔记来源成为动态解析能力引用，56将该能力带入冻结的研究讨论。可撤销来源不再因保存笔记或聊天而复制成不可撤销“事实”。真正重要的边界是每次使用重验和保留撤销，而非仅创建包时校验。个人文字仍不参与检索或当作原文。

引用存活不证明语义支持或准确率提升。当前带包模式只讨论选中文献，未做自动结果解读、Jev意图识别、Zotero、网页/Markdown、重排、多Agent或新增统计方法。需要分析时移除证据选择，仍走现有审批。文件系统与SQLite没有跨系统原子事务，沿用engine锁/epoch和发布前后读取校验；单后端实例限制不变。

## 明确文件清单

后端：src/bioagent/{api/workbench_evidence_routes.py,api/workbench_routes.py,knowledge/answers.py,knowledge/evidence.py,knowledge/retrieval_models.py,workbench/knowledge.py,workbench/models.py,workbench/store.py,workbench/turns.py}。

前端：frontend/src/{api/articles.ts,api/client.ts,api/types.ts,api/evidence.ts,features/chat/ChatWorkspace.tsx,features/knowledge/ArticleNotes.tsx,features/knowledge/KnowledgeAnswer.tsx,features/knowledge/EvidenceActions.tsx,features/knowledge/EvidenceActions.test.tsx,features/knowledge/EvidenceSelection.tsx,features/knowledge/EvidenceSelection.test.tsx,styles.css}及frontend/e2e/evidence.spec.ts。

测试：tests/unit/knowledge/test_evidence.py、tests/integration/api/test_workbench_evidence.py、tests/integration/api/test_workbench_knowledge.py。文档：本review、docs/personal-articles.md、docs/progress/current-state.md与本轮实施计划。原renv/activate.R不暂存，SHA256保持A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A。

收尾完整Python重跑：**221 passed, 5 warnings /69.08s**，无跳过；此前测试/前端环境失败均已区分，不计业务红灯。

提交门禁：明确29份任务文件的pre-commit退出0（5 hooks通过，YAML/TOML/JSON无适用文件跳过）。首次cached检查发现6个前端文件EOF多余空行，已修复后重跑；最终cached/status以Git收尾为准。

## 统筹独立验收与本轮结案

执行聊天停写后，统筹核对提交24b64e6及任务文件，并独立重跑完整知识库/工作台/API集合：221 passed、5条既有OpenAPI warnings、70.14s，退出0；前端全量28文件、66 passed、4.22s，退出0。提交diff检查通过，renv SHA256保持起点值，工作区未混入任务外文件。实际模型上下文、排队/取消/撤销、旧JSON和API闭环测试已检查，1280px选择截图已独立目视核对；执行聊天宽窄屏/构建/静态证据及3项旧环境跳过均保留，不以Mock替代供应商验收。

54–56由三个用户可见新聊天串行完成，统筹在每次验收后才派发下一项；预审发现的草稿竞态、Wiki正文复制、SourceSpan预算和历史正文副本问题均在对应任务先补红灯再修复。规格首轮范围已覆盖，本轮不新增57或Jev/Zotero等扩展，不push/merge。用户已有运行中的后端未重启，新Python功能需服务使用者重启当前开发版本后使用。
