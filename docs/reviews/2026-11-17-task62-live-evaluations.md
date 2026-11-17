# Task62 真实评测执行验证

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
