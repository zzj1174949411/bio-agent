# Task56 本机工作区访问修复验收

分支 agent/bio-agent-mvp，worktree .worktrees/bio-agent-mvp，起点 cf0804a。用户已批准本机单用户工作区语义及必要旧绑定兼容；本项不启动59，无子代理/新聊天。规格与单任务计划为2026-11-12-task56-workspace-access。

## 实现及兼容

正常API统一require_local_conversation检查当前工作台真实聊天，不再依赖或写入conversation_owners；旧表、Store归属接口及维护CLI保留，无数据改写/迁移。Cookie仍可初始化/续期为不透明访问会话，不授予资料归属。无万能hash/特殊Store通行值，不向客户端暴露内部owner。知识问答、证据选择/包及来源笔记沿用此边界；矩阵仍由chat/id查真实所属；GEO带聊天时双向校验聊天指针和搜索记录，未带聊天时仍验证独立search Cookie。不同数据库仍是不同工作区，不新增远程账户认证。

证据conversation-turn-ask-bundle-source/run完整性、撤销和实际索引校验保留；Host/Origin/Sec-Fetch-Site/CSRF、分析和MCP人工审批不改。前端不再把KNOWLEDGE_TURN_MISMATCH误判为Cookie，去掉恢复步骤链接，连接/资源/安全错误分别解释并保留草稿。文档优先说明刷新、选择历史聊天即可继续，旧CLI仅为旧版本维护。

## 红绿与验证

Python命令统一前缀 `uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline`。TestClient/前端测试在Windows沙箱外离线运行；首次嵌套TestClient lifespan触发INDEX_OWNER_CONFLICT、重开连接路径类型错误与脚本GBK错误均是夹具问题，不计业务红灯。修正夹具后 workspace-red3 为3 failed/6 passed：独立jar受保护资源403、清Cookie保存409、旧绑定重开连接403。前端三文件红灯3 failed/13 passed：旧授权文案和链接不满足新规范。

主后端：`pytest tests/unit/workbench tests/unit/knowledge/test_evidence.py tests/integration/api/test_workbench.py tests/integration/api/test_workbench_owner_session.py tests/integration/api/test_workbench_evidence.py tests/integration/api/test_workbench_knowledge.py tests/integration/api/test_knowledge_articles.py tests/integration/api/test_matrices.py tests/integration/api/test_geo.py tests/integration/api/test_matrix_summary_boundary.py -q -p no:cacheprovider --basetemp data/task56/workspace-final`：162 passed/213.34s，无跳过或警告。前轮2失败是旧资源不存在断言，应由Cookie拒绝改成真实EVIDENCE_NOT_FOUND/TURN_NOT_FOUND 404，修正后主集合通过。

最后补测 `test_workbench_owner_session.py test_workbench_tools.py`：13 passed/9.54s。覆盖两个独立TestClient jar、Cookie缺失/畸形/改变、同chat读/保存/Mock提交、旧绑定及未绑定重开SQLite、原浏览器可用；同chat真实知识/包读取、保存选择及来源笔记、冻结Mock回答/撤销链保留；不存在chat、跨chat turn/bundle/选择、矩阵id/版本、源hash仍拒绝。GEO追加owns=False/True参数化，即使有效standalone Cookie也不能绕过错误聊天读及cancel修改；聊天指针单独匹配不足以放行。独立搜索仍需有效Cookie。

扩展审批/检索集首次2 failed/21 passed：一处旧GEO独立浏览器拒绝断言，已改为同chat200、错误chat选择404，并在最后13项中通过；另一处既有openai_compatible Mock分析用例失败。重跑扩展三文件12 passed/1 failed/5条已有matrix OpenAPI重复ID警告，失败位于该Mock分析测试的延迟GEO run绑定断言；隔离重跑该openai_compatible用例：1 passed/35.98s（workspace-profile-isolated）；前两次失败仍如实保留，不能声称扩展集合从未失败。未修改该测试/模型/分析生产代码。

前端 `npm test -- --run`：34文件91 passed/6.55s（包含并发58.1的当前组合）；定向三文件16 passed/1.75s；`npm run typecheck`退出0。`npx vite build --outDir ../data/task56/workspace-access/dist`退出0，含并发中台多入口；仅提示目录在项目外不清空，未覆盖frontend/dist。

`npx playwright test e2e/owner-session.spec.ts --workers=1`：2 passed/4.5s，1280/390px。两个独立context、第二context清Cookie刷新、旧聊天/证据、Mock提交后第一context刷新能继续、断线保留草稿，无恢复入口。首次两失败是空选择时组件正确返回null的夹具问题，改为带有效Mock证据；最终截图workspace-1280.png/workspace-390.png位于ignored data/task56/workspace-access/screenshots，均已目视检查。浏览器HTTP是Mock，只证明UI；真实SQLite/资源链由TestClient及统筹独立parent_acceptance.py验证，不能当真实模型/统计验证。

最终 `ruff check src tests`通过，`mypy src`129源文件通过。任务文件diff --check退出0。renv/activate.R保持用户原SHA256 A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A。不读Key、不联网下载/升级依赖、不改用户data、不执行R/统计、不使用用户8000、不push/merge。统筹独立parent_acceptance.py已报告旧绑定/未绑定/畸形Cookie/独立jar/新app重启/Mock提交/请求安全边界通过；此为统筹报告，不冒充本聊天执行。

## 提交边界

仅本任务API四文件、后端五份测试、ownerSession/ChatWorkspace/EvidenceSelection及测试、owner-session浏览器回归、规格/计划/review/current-state及两份使用文档。中台App/布局/client、静态路由及用户renv不暂存。统筹已给独占提交窗口；pre-commit/cached/commit及隔离测试结果在收尾追加。

## 统筹独立验收与本机部署

修复提交为8f573be；随后独立入口提交6d09eef，双方停写后统一部署。统筹独立静态审查无阻塞项，提出的有效standalone Cookie不能绕过错误聊天关联回归已补充并通过。

ignored `data/task56/workspace-access/parent_acceptance.py`先在旧逻辑复现无Cookie证据选择403，再对最终提交复跑退出0：旧绑定/未绑定、畸形Cookie、清Cookie后的资料读取与保存、Mock消息完成、独立新app重启和请求防护均通过。仅一次合成Mock调用，无真实模型。另导出cf0804a源码并确认实际导入路径，对同一个openai_compatible参数作隔离对照，1 passed/36.41s；新旧隔离均通过，不将此前扩展波动归因于本修复，也不抹去失败记录。

现场先用SQLite backup API备份，确认无QUEUED/RUNNING/WAITING_USER聊天后，仅停止核对过的本项目PID34464，通过既有启动脚本在127.0.0.1:8000启动新PID33244。启动脚本执行R依赖加载检查，未执行统计分析。health200；根、中台、Agent、知识库及Agent深链均200。最终dist/index.html SHA256为1daeef085f59e0be9e15e0bad35abcce50a745334958094e82627f6ecb9316f6，Agent HTML为b093365469c6a1b870877fcca86eb62da2933c30eceab555dfc66f491274bf73，与构建者报告一致。

真实HTTP请求不携带旧Cookie时，旧chat与first的evidence-selection、first矩阵和消息列表均200。真实Chrome从127.0.0.1切换到localhost的独立站点存储后，选择旧first，历史消息正常显示，无原资源核验错误或恢复链接；这是独立站点会话验收，两个浏览器context及清Cookie由前述自动化覆盖。未删除用户浏览器Cookie，未发送实际聊天消息或调用真实模型。截图位于ignored `data/task56/workspace-access/live/clean-session-first.jpg`。

更新前后对conversations、messages、conversation_owners的全部行排序序列化并比较SHA256，三表均完全相同，数量分别3/34/3。备份与仅含计数/摘要的before、after记录保存在ignored `data/task56/workspace-access/live`；用户renv原SHA256不变。后续Task58.2中台状态颜色修复属于另一聊天新范围，不纳入本次访问修复结论。

收尾：精确暂存22文件；pre-commit适用5项Passed、YAML/TOML/JSON无适用文件Skipped，cached diff --check退出0。最后Ruff通过、mypy129源文件通过。已获统筹独占提交窗口，创建含任务56编号的本地commit，提交号及未提交状态以最终Git为准。中台58.1和用户renv保持未提交，不部署，不启动59。
