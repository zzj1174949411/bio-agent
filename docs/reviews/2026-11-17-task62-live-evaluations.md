# Task62 真实评测执行验证

## 统筹发布与现场验收（2026-11-17）

组合提交96c1e05承接88ade5d与7a58aa0，git show --check及control HTML SHA256与交接一致。独立运行在线评测job/Agent/API三个测试模块，8 passed/7.92s；全部Mock HTTP及临时数据库。

发布检查发现原聊天turn67205816-b561-49b9-af9b-60c7dfbac937为WAITING_USER，因启动恢复会清除pending并标记中断，统筹先暂停切换；用户明确回复“允许结束这轮等待并更新”。保存取消前备份后，通过既有cancel API只将该轮次转CANCELLED，历史保留；重新确认原9库46表无活跃状态、在线backup及指纹冻结后，只停止核验命令属于本worktree的旧服务30732。组合产物14文件逐项hash一致，旧dist保留备份，无递归删除；现有启动脚本启动uvicorn53764/launcher28836，绑定127.0.0.1:8000。

四页面/、/agent/、/knowledge/、/control-center/及usage/evaluations/live jobs/agent-template接口共8项均200。Chrome现场确认首页无“后续接入”、3个共享模型、思考模式“关闭（支持有界评测）”选项；Agent选择环境Ollama、单题/1调用额度，点击预检200，显示冻结模型/额度并启用启动按钮，但未点击启动。在线jobs仍0；未新增模型评测调用、未修改凭据或价格。项目菜单“在1中新建聊天”、设置数据管理与回收站永久删除按钮可见，未创建或删除现场对象。截图data/task62/live/preflight-production.jpg已目视。

服务刚启动并预检后的首次比对：原9库46表全部指纹一致，新增evaluation-jobs后共10库48表。随后用户继续使用原聊天，日志出现新的turn POST及一项新增usage（3→4），全库最终指纹自然变化，未把后一次比对失败伪称全库不变。补充逐行比对确认备份中44条messages、3833条events、23条turns在当前库全部原样保留。取消前快照到发布前快照期间也存在用户项目/聊天修改，故不将其差异全部归为授权取消。现场未再次重启或结束新轮次。

证据在ignored data/task62/live：backup-before-ending-wait、backup、before-ending-wait.json、before.json、ended-wait.json、build-manifest.json、endpoint-evidence.json、api-summary.json、history-preservation.json、after-user-activity.json及服务日志。实际供应商在线执行本轮未启动，预算/取消/真实HTTP参数由Mock回归覆盖。

现场另发现GEO历史回放对已替换的旧search发请求，被严格双向关联API正确404后显示泛化连接错误；已交原34.1聊天独立补修，不混入62实现或声称GEO聊天全流程验收。此问题不阻止本评测表单预检，原GEO网络与R分层结论保留。

用户要求删除首页多余“后续接入”提示并实现中台功能。原worktree/agent分支，起点7dc8b35；期间协调保留47.2的88ade5d与GEO补修7a58aa0，各自独立提交。本任务只实现62，不改统计执行范围。

## 实现

- 独立中台真实评测表单：共享模型目录、RAG知识库/模式、每行问题或协议JSON、Agent八题模板、限额、冻结预检、显式启动、任务分页轮询、进度/取消、逐题结果跳转。首页重复卡片删除。DeepSeek设置支持显式保存关闭思考模式，Agent和中台保存路径均保留此字段。
- 独立evaluation-jobs.sqlite3；一个运行+一个等待，幂等请求ID，100题/100额度上限、每题60秒/运行30分钟、无自动重试、派发前保留额度。取消处理所属Ask及迟到响应；重启中断不续付费，UUID5结果ID防止崩溃后重复报告。
- RAG复用AnswerService/EvaluationControls，冻结文档来源/parse/index/Wiki；Agent复用真实ConfiguredChatFactory及原动作解析，只记录动作、不执行工具/分析。最终prompt和tool schema在模型回调/HTTP前检查；保留SDK上限、工具和用量回调。参考事实和rubric不送入生成模型。
- evaluation_id贯穿内层scope，真实请求进入60台账并归属job；报告进入59评审库。未知Token/费用保留未知，额度与真实请求数区分。未运行题保留完整分母，失败/取消不冒充成功；旧Agent协议哈希保持导入兼容。
- 模型、协议及启动时实现指纹进入冻结配置和严格比较键。模型/语料变化拒绝原预检；正式质量仍需真实题集和人工评分。现有受支持模型约束不放宽；Ollama仅新增Agent控制。

## 验证记录

先红后绿：缺页面/API、默认完成/失败处理、崩溃重复结果、排队取消引用清理、旧Agent协议hash、RAG子任务取消均有失败证据后修复。Agent实际DeepSeek/Ollama请求使用httpx.MockTransport，验证max_tokens/num_predict、thinking/think、Token归属、禁止发送参考答案和超限输入零HTTP/零虚构账目。

- 中台/模型/原RAG评测/API集合111 passed / 11.16s；最终取消传播修订后再跑111 passed / 11.29s。
- 工作台、分析/Ask/Wiki API、knowledge单元组合253 passed / 155.72s。
- 前端全量43文件140 passed / 6.84s；最终结果跳转与表单定向11 passed / 1.54s。typecheck及隔离build退出0。
- 完整浏览器60项：55 passed / 22.6s、5项原环境跳过；含1280/390在线评测显式启动、未知用量、取消与报告/原人工评分/新项目操作。首次新fixture模型目录路径错误4失败，改后旧评测2通过；新定位用隐式label exact导致2超时，改为可访问role定位后2通过，最终全集通过。失败不从记录中抹去。
- Ruff src/tests通过；mypy138源文件通过，最终门禁再次通过。

命令使用uv run --offline pytest、ruff、mypy；npm --prefix frontend run test/typecheck/build/e2e。浏览器使用ignored data/task60/playwright.config.ts（独立4317、禁止复用服务器），TEMP/TMP指向ignored稳定目录。build输出data/task62/dist，不覆盖运行中的frontend/dist；14个产物，control-center/index.html SHA256 9118FF9019100F59703351BD8284EB8F235EA3C2E8D8ADDB2600A1A7C9BCA4B9。最终宽窄屏截图在data/task62/screenshots，已目视；旧项目回归截图移到ignored data/task62/project-actions-screenshots。

所有本任务模型测试为Mock，无供应商收费调用；没有读写用户凭据、改价格或启动真实评测，没有运行统计分析。原renv SHA256保持A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A。精确文件暂存、pre-commit/cached及独立提交见收尾/Git；未push/merge。

## 交接及组合复盘

Task47.2项目内建聊/永久删除、34.1 GEO故障修复与62各自独立提交；最终构建含当前组合源码，保留原Agent设置、草稿、项目导航及科研人工审批。配置存在、实际消耗、模型质量分别用目录、台账与逐题人工评审证据判断。单轮代码回归不能代替现场部署，也不能把Mock成绩当真实质量。

当前源码与隔离验证已完成，实际8000/PID30732、共享dist及用户SQLite保持未动。独立62提交后交原统筹聊天确认无活跃任务、备份全部SQLite、组合发布并现场验收，不发起收费模型调用。部署结果由实际证据补记，完成后不自动开始下一编号任务。

全工作区git diff --check仅报原renv文件既有空白错误，未修改该用户文件；本任务精确暂存后的cached检查另行执行。

收尾门禁：精确34文件，git diff --cached --check退出0；pre-commit --files全部适用5项通过、3项无适用文件跳过。提交仅使用单命令空hooksPath避免自动stash触碰原renv，未改仓库hook配置，所有适用门禁均已实际执行。
