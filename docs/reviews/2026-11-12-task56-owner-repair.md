# Task56 聊天授权修复审查

本修复按systematic-debugging/TDD执行，无子代理。根因、红绿和门禁见[修复进度](../progress/2026-11-12-chat-owner-repair.md)，操作说明见[恢复帮助](../workbench-owner-recovery.md)。本文是执行聊天的范围与质量自查；统筹独立验收另行记录。

## 设计核对

- Cookie期限与长期聊天归属不一致是根因。续期保存原token，不迁移已有owner；GET初始化不绑定/认领任何chat，也不返回token或hash。Max-Age一年，HttpOnly、SameSite Strict保持；返回no-store。
- 工作台挂载先等待同源初始化，之后才读历史/矩阵/GEO资源、启动事件流并挂载证据选择。并发初始化按ApiClient的在途Promise去重；后续进入/刷新、提交和配置更新可续期。初始化失败不继续提交，草稿保留。
- 提交和知识选择的归属冲突在路由侧只把已知CONVERSATION_OWNER_CONFLICT转为409；_knowledge资源所属校验仍403。app.py、client.ts、local_access.py不由本修复改动，Host/Origin/CSRF原边界保持。
- 错误按明确code映射，KNOWLEDGE_TURN_MISMATCH/CONVERSATION_OWNER_CONFLICT给授权恢复，Origin/Host/CSRF给独立校验提示，网络失败保留连接提示。帮助页仅渲染转义的本地Markdown，固定CSP且no-store，不暴露DB信息。
- 恢复工具只在本机CLI显式调用；要求明确target/source和本机手输target UUID。由操作者先核验来源chat当前可访问，工具本身不声称能从UUID证明浏览器授权。mode=rw防止路径拼错创建库；完整SQLite backup后事务CAS校验两条原归属，只更新target一行。任意一个归属变化即拒绝，其他记录/统计审批不改。不会批量扫描认领、不打印凭据/hash、不连接HTTP/模型。

## 文件清单

后端：`src/bioagent/api/workbench_owner.py`、`src/bioagent/api/workbench_routes.py`、`src/bioagent/workbench/owner_recovery.py`。

前端：`frontend/src/api/ownerSession.ts`及其test、`frontend/src/features/chat/ChatWorkspace.tsx`及其test、`frontend/src/features/knowledge/EvidenceSelection.tsx`及其test、`frontend/e2e/owner-session.spec.ts`。

Python测试：`tests/integration/api/test_workbench_owner_session.py`、`tests/unit/workbench/test_owner_recovery.py`。文档：本review、独立progress与`docs/workbench-owner-recovery.md`。不暂存current-state、其他新任务文档、renv、用户DB或测试产物。

## 限制与验收归属

清Cookie/换浏览器仍可能失去凭据，恢复必须显式授权。浏览器用例是Mock HTTP，不能代替真实服务端验证；Cookie/SQLite/CAS/资源隔离用真实TestClient和临时数据库测试。用户8000上的旧聊天现场恢复、服务重启及重新发送消息验收由统筹负责，本聊天不触碰。Task57并行提交后继续，最终应交统筹停写复验。

## 验证结果

相关Python **242 passed /82.52s**；后补备份失败测试后的授权/恢复独立集合 **10 passed /8.70s**，与前集合重叠。Ruff和mypy（修复3源文件）通过；CLI帮助烟测退出0。

前端全量 **30 files /79 passed**、tsc/build通过。最终Task58写入产生在途红灯时，在fb053c5导出的临时前端快照上仅叠加本修复复验，仍为 **79 passed /5.11s**及build成功。活跃工作区的Task58失败测试不改动、不冒称通过。浏览器相关四文件 **12 passed /9.4s**，390px截图已目视核对。全部命令、基线和限制见独立进度。

15份文件显式pre-commit：5 hooks通过、3种无适用文件跳过；tracked diff检查通过。统筹要求等待Task58暂停再提交，当前尚未暂存、cached检查或commit。未修改current-state/app.py/client.ts或Task58文件；renv原SHA256未变。

提交窗口已由统筹在Task58停写后开放。最终提交前授权/恢复回归10 passed/12.85s，Ruff/mypy通过；隔离fb053c5＋修复的前端79 passed/5.81s及tsc/build通过。该dist已复制到活跃worktree `frontend/dist`，3个产物与隔离构建逐文件SHA256一致；没有打包Task58在途实现。部署/重启由统筹处理。精确提交仅包含上述15份修复文件，提交前pre-commit/cached检查与commit结果以Git为准。

## 统筹独立验收与现场应用

修复提交08ccf43，15份文件，未包含Task58或renv。统筹独立运行owner-session与owner-recovery两个测试文件：10 passed/8.42s，使用隔离目录与Mock，无真实模型请求。

用户在本聊天明确要求恢复并防止复发后，统筹先完整SQLite备份，再以事务/CAS仅修改旧聊天chat的一行归属，使其关联当前浏览器已可读取的“连接检查”聊天凭据；未打印Cookie/hash，未改消息/文件/分析数据。备份位于ignored data/task56/owner-recovery。现场切回旧chat后原两条资源错误消失。

Task58确认停写后，核对8000监听进程确属指定worktree的uvicorn，读取工作台记录确认RUNNING/QUEUED/WAITING_USER均为0，才重启原服务；启动脚本隐藏运行，日志仅留ignored data/task56/owner-repair/service。新服务health=200、owner-session=204；Set-Cookie的一年Max-Age、HttpOnly、SameSite=strict属性均只读验证为true，没有输出凭据值。浏览器旧chat刷新后标题/历史正常、无提交或资源连接错误，输入草稿保留。现场没有发送测试消息，真实模型调用数为0；提交接受路径由Mock/API测试覆盖。

现场截图为ignored data/task56/owner-repair/old-chat-restored.jpg。正常关闭重开浏览器的预防机制是持久Cookie并滑动续期；主动清Cookie、换浏览器或超期仍需显式恢复，不能承诺任何情况下永不丢失凭据。Task58在途修改完整保留，部署窗口结束后可继续其实现；没有将其未完成前端打包发布。
