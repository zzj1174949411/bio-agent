# Task56 聊天授权丢失故障修复

日期：2026-11-12。执行聊天：01a1ce84-1f77-7f20-948d-441cb9f7b7c1；统筹：01a1ca18-8649-74c0-966f-ebb324c0592a。

本项为已授权 Task56 故障修复，不是 Task57/58 新功能。按仓库协议读取原架构、实施计划、current-state 和 Git；worktree `.worktrees/bio-agent-mvp`，分支 `agent/bio-agent-mvp`，起点 b657fac。并行 Task57 写入时遵守文件边界，暂停等待其 fb053c5 提交后继续。共享 current-state 不由本聊天编辑，统筹汇总本记录。

## 根因与范围

`ensure_workbench_owner` 原来仅在无 token 时写会话 Cookie，没有 Max-Age；聊天归属持久保存在 `conversation_owners`。浏览器丢失会话 Cookie 后，新 token 与旧归属冲突。后端缺少稳定 409 映射，前端统一显示网络错误。不是模型、统计或消息内容问题。

统筹已备份并按用户授权恢复单条现场聊天；本聊天不操作用户数据库和8000服务。正常重开浏览器应保留并续期凭据；清 Cookie、换浏览器/配置或凭据过期仍需显式恢复，不承诺永不丢失。

## 本次单任务计划

- [x] 复现 Cookie 初始化404、提交冲突422，以及前端通用网络错误/资源失效提示。
- [x] Cookie 设置一年 Max-Age、HttpOnly、SameSite Strict，已有有效 token 同值续期。
- [x] 新增同源 owner-session；聊天资源加载、配置更新与提交等待初始化，拒绝失败后继续资源请求，保留草稿。
- [x] 路由侧已知 owner 绑定冲突映射409，资源跨 owner仍403，不修改app.py或放松Host/Origin/CSRF。
- [x] 区分明确归属错误、Origin、CSRF与连接故障；提供可点击本地帮助。
- [x] 显式单聊天本机恢复工具：本机交互确认、SQLite先备份、目标/来源CAS、恰好更新一行，不扫描认领或输出凭据。
- [x] 完成最终 Python/前端/浏览器和静态门禁，记录真实结果。
- [x] 精确文件 pre-commit、cached检查与任务56提交，停写交统筹独立验收（提交结果以Git为准）。

## 红灯证据

- 隔离 TestClient 新测试：**2 failed / 1 passed**。owner-session 为404而非204；owner冲突为422而非409。
- ChatWorkspace 新回归：**1 failed / 6 passed**。归属冲突显示“消息提交失败，请检查连接后重试”，未显示恢复授权。
- EvidenceSelection 新回归：**1 failed / 2 passed**。403显示普通来源失效信息。
- 新 ownerSession 和恢复工具测试分别因缺少新模块收集失败；环境/导入配置错误不算业务红灯。
- 本地帮助路由补测：**1 failed / 8 passed**，help为404；随后实现帮助路由。
- 统筹预审补对照：Origin/CSRF误归恢复授权，helper **1 failed / 2 passed**；现改为按明确code分流。

第一次默认沙盒API运行受socketpair限制阻塞，后续使用已授权沙盒外离线命令；前端曾有沙盒临时缓存文件访问失败。另修正Mock提交缺profile参数和浏览器夹具刷新期间旧轮询竞态，均不作为功能红灯。临时产物在ignored `data/task56/owner-repair`。

## 验证与交接

最终结果在本节收尾追加。Python统一 `uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline`；所有模型/embedding用Mock，SQLite/归属/哈希验证用真实确定性代码。无真实模型、R、用户数据修改、push或merge；保留Task57中台。renv原SHA256必须保持 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`。

最终验证：

- `pytest tests/unit/workbench tests/unit/knowledge tests/integration/api/test_workbench.py tests/integration/api/test_workbench_owner_session.py tests/integration/api/test_workbench_evidence.py tests/integration/api/test_workbench_knowledge.py tests/integration/api/test_workbench_tools.py tests/integration/api/test_control_center.py -q -p no:cacheprovider --basetemp=data/task56/owner-repair/full-green`：**242 passed /82.52s**。包含旧JSON兼容、原证据包/知识所属校验和中台API。
- 后补备份失败不更新回归后，`pytest tests/unit/workbench/test_owner_recovery.py tests/integration/api/test_workbench_owner_session.py -q -p no:cacheprovider --basetemp=data/task56/owner-repair/final-targeted`：**10 passed /8.70s**。两次集合有重叠，不能相加为总测试数。
- 修复3个Python源文件与2份新测试Ruff：**All checks passed**；修复3个源文件mypy：**Success**。CLI `python -m bioagent.workbench.owner_recovery --help`退出0，未执行现场恢复。
- Task58开始写入前，前端完整 `npm --prefix frontend run test -- --run`：**30 files /79 passed /5.32s**，production build（含tsc）退出0。后续复跑遇到Task58未实现KnowledgeOperations模块及新失败测试，未更改其文件。
- 最终另用`git archive HEAD frontend`导出fb053c5前端到ignored `data/task56/owner-repair/verification`，仅覆盖本修复前端文件，复用现有node_modules。该明确基线的全量单测：**30 files /79 passed /5.11s**；build/tsc退出0。临时验证快照不改变活跃worktree，不能把Task58在途状态称为全绿。
- `npm --prefix frontend run e2e -- owner-session.spec.ts chat-workspace.spec.ts evidence.spec.ts control-center.spec.ts`：**12 passed /9.4s**。Mock HTTP fixture，包含390/1280px owner冲突与网络错误分流、草稿保留和刷新续期；聊天/证据/中台既有回归通过。截图`data/task56/owner-repair/screenshots/owner-conflict-390.png`已目视核对恢复链接及草稿，无横向溢出。
- 15份修复文件显式`pre-commit run --files`退出0：5 hooks通过，YAML/TOML/JSON无适用文件跳过；自身tracked diff检查退出0。未使用自动stash、暂存或提交。renv原SHA256核对未变。

协调检查点：统筹因Task58活跃要求暂不提交，当前为**实现/验证ready，等待提交窗口**。待开放后仅暂存review列出的15份文件，运行cached检查并以任务56提交。用户8000安全重启和现场旧聊天复验仍由统筹负责；本聊天没有现场部署验收结论。

提交窗口收尾：统筹确认Task58已暂停写入/Git后开放窗口。提交前复跑独立授权/恢复集合 **10 passed /12.85s**，Ruff/mypy通过。隔离fb053c5＋最终修复的前端全量 **30 files /79 passed /5.81s**，tsc/build退出0。没有用含Task58在途代码的活跃前端重新build。

验证过的dist位于 `C:/Users/zake/Desktop/ai_study/bio_agent/.worktrees/bio-agent-mvp/data/task56/owner-repair/verification/frontend/dist`，已复制回同worktree的 `frontend/dist`；index、JS和CSS逐文件SHA256相等。index SHA256为 `3998BABDC6B9B70598AB1E7883A6FCAA6618DEA9D3E30520095DC4831BB0221F`，哈希清单保存在ignored `data/task56/owner-repair/deployed-dist-hashes.json`。构建产物不入Git，未重启用户服务。15份文件精确门禁与提交命令见Git结果；提交后停写，由统筹接手现场重启与旧聊天复验。

统筹结案：08ccf43已提交，父窗口独立专项10 passed/8.42s；用户授权后旧chat单行归属恢复（先SQLite备份），消息/产物不改。确认无活跃/待审批对话后重启8000，新服务health200、owner-session204，持久Cookie三项属性验证通过。真实浏览器旧chat刷新后无原报错、草稿保留；没有发送消息或调用模型。现场证据与边界见本任务review追加段落。Task58仍保留在途修改，由其原聊天继续，当前工作区不应被称为全量干净。
