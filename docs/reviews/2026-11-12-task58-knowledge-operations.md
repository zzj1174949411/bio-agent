# Task58 知识库运营验收

## 交付与边界

用户在Task57提交后要求开始下一项。起点fb053c5，使用既有agent/bio-agent-mvp/worktree，只完成58。新增独立元数据查询/契约/API与React页签，19份任务文件见实施计划文件清单。未修改知识库执行、解析、embedding、原文哈希校验、引用撤销、模型凭据或科研审批契约。

同一SQLite事务获得库/状态汇总与服务端筛选分页；只读未删除库/文献，按current_revision找解析任务。活动索引与最近登记索引任务分开，READY可同时有FAILED重建任务。版本匹配只说明登记关系，不声称物理/语义校验。未知错误代码降为PROCESSING_FAILED；坏索引任务保留资料并标INDEX_JOB_INVALID。前端支持串行刷新、取消旧请求、隐藏迟到响应，断线/删除移除详情和原文入口，文件名经React转义。

## 红绿与修正

- 后端初次16 failed：13项因KnowledgeOperations模块缺失，API预期接口尚404；故障测试的monkeypatch还影响了退出清理，改为局部context恢复后再退出TestClient，该环境/fixture问题不作为业务红灯。
- 首轮实现15 passed/1 failed：合成文献被应用启动的背景解析Worker领取，QUEUED变FAILED。源码确认原文_verify只检查文件、不改状态；真正状态变化来自KnowledgeService._loop。新API测试显式Mock停用KnowledgeService/RetrievalEngine.start，保持真实SQLite/TestClient，避免任务竞争与模型环境依赖。此修正未改生产Worker。
- UUIDv1额外回归1 failed（原先进入底层ID校验后503），使用API UUID4约束后422且输入脱敏。
- 前端红灯为KnowledgeOperations缺失与知识库页签不存在；新增组件/页签10项通过。首次失败页签测试的act警告随异步组件正常完成消失，未当作功能证据。
- Ruff初次修正import顺序；mypy发现冗余Literal cast、IndexTaskSummary时间字段传入str两处，移除cast并显式datetime.fromisoformat，最后Ruff/mypy通过。

## 验证命令

```powershell
uv run --offline pytest tests/unit/control_center tests/integration/api/test_control_center.py tests/integration/api/test_control_center_knowledge.py tests/unit/knowledge/test_store.py tests/unit/knowledge/test_articles.py tests/integration/api/test_knowledge_articles.py -q -p no:cacheprovider --basetemp=data/task58/final-02 --tb=short
uv run --offline ruff check src/bioagent/control_center src/bioagent/api/control_center_routes.py src/bioagent/api/control_center_knowledge_routes.py tests/unit/control_center tests/integration/api/test_control_center_knowledge.py
uv run --offline mypy src/bioagent
npm --prefix frontend test -- --run
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

pytest使用项目UV缓存与basetemp；Windows TestClient本机socketpair经批准在沙箱外执行。前端TEMP/TMP设为`data/task58/tmp`。浏览器在frontend运行`npm exec -- playwright test e2e/control-center.spec.ts e2e/control-knowledge.spec.ts`。

首次完整Python集合66 passed/21.85s；时间类型修正后最终结果见收尾追加。前端全量31文件85 passed/9.67s；typecheck/build退出0。Ruff退出0，mypy129源文件通过。Task57/58浏览器1280/390px共4 passed/4.0s，无跳过；覆盖页签、筛选、分页、原文固定路径、文件名安全转义、版本信息、无横向溢出及断线关闭。ignored `data/task58/screenshots`保存4张运营页/详情截图，已目视检查。浏览器为Mock HTTP，不能替代真实元数据/资源校验；API测试真实检测合成PDF篡改后原接口503，元数据GET仍200，证明两种检查边界不同。

最终收尾追加：时间字段修正后的规定Python集合66 passed/15.08s，无跳过或警告；Ruff再次退出0，mypy129源文件通过。代码在此前前端/浏览器门禁后未再修改前端实现。仅暂存Task58清单，精确pre-commit和cached diff通过后本地提交；钩子与最终提交状态见Git。

精确19文件pre-commit退出0：Ruff、冲突标记、大小写冲突、大文件、私钥5项Passed；YAML/TOML/JSON无适用文件3项Skipped。指定任务文件diff（排除既有renv空白）与cached diff检查通过。工作区未提交业务代码均已在前述授权修复提交中收尾，Task58只提交自身清单，renv不入暂存。

没有使用真实供应商模型、没有执行统计分析、没有以界面或Mock分数宣称RAG质量提升。新API测试后台Worker停用；使用真实临时SQLite及合成目录/版本记录，不把合成登记当真实解析或向量验证。

## 部署窗口与仓库边界

执行过程中，统筹请求暂停写入/Git，为此前会话凭据修复部署。按请求暂停并只读排查；收到结束通知后恢复。修复提交08ccf43、验收47cae12已由统筹完成，现场检查与部署说明见`docs/progress/2026-11-12-chat-owner-repair.md`。本聊天未重启/请求用户8000，不重做凭据恢复；Task58提交建立在47cae12之后，不混入其修复。

保留用户renv/activate.R原SHA256 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`，根data/runs和旧付费台账不动，无push/merge。前端已按计划重新构建，但本轮验收为隔离环境，不声称在用户服务完成全套手工验收。

## 自检与下一步

字段、状态、计数与分页口径已对照规格。计数覆盖当前库范围，筛选总数单独返回；索引重建失败不撤销仍有效的活动目录。直接查询不进行schema初始化、解析文件读取、自动修复或任意URL访问。目录不含索引表时返回503，不伪造可用。SQLite lower仅保证ASCII大小写折叠，中文等按原子串匹配；offset分页为本机规模设计，不承诺大规模检索性能。

下一项仅Task59评测结果中心，另行细化规格/实施计划；完成57–59后整体复盘。本次不实现59，不恢复旧真实模型调用预算。提交与最终未提交状态以Git为准。
