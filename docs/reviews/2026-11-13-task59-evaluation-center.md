# Task59 统一评测结果中心验收

## 统筹统一发布与现场验收（2026-11-13）

- 代码e98bbe9包含独立Task60 b44d0ef；发布前确认旧PID8764命令属于本worktree，分析/文献/聊天/Ask/Wiki无活跃状态。SQLite在线backup保存7个原库，40表内容指纹冻结后停止旧服务。
- 独立复跑台账/回调/评测/API共17通过/7.89s。首轮沙箱进程6项后停滞，被中止无最终结果；本机重跑禁用追踪，退出0，不隐去首轮。执行聊天原有全量验证记录仍按下文保留。
- 组合产物data/task59/dist共16文件逐项SHA256相同后复制至frontend/dist，HTML入口校验值与交接一致；旧静态文件备份保留，无递归删除。现有启动脚本隐藏后台启动，新uvicorn PID57732、PowerShell62584，本机绑定127.0.0.1:8000。
- 四入口/、/agent/、/knowledge/、/control-center/，以及usage/evaluations/prices三API均200。Chrome现场点击Agent离线回归生成8题、自动检查8/8、人工评分0/8；点击RAG合成预检生成2题NOT_RUN、人工评分0/2、控件禁用。两记录导出均200；execution分别mock/dry-run，不冒充真实质量。没有模型/价格/凭据写入或真实供应商调用，usage.total仍0。
- 原7库40表的行数与内容SHA256发布前后全部相同；新增usage/evaluations后共9库46表。新Agent侧栏和设置→数据管理仍存在，现场只读确认归档test，不修改原项目、聊天与文献。
- 现场证据位于ignored data/task59/live：before/after.json、backup、build-manifest.json、api-evidence.json、production-usage.jpg、production-agent-evaluation.jpg、production-rag-preflight.jpg。Chrome评测页保留给用户检查。62在线预算/取消执行未实现。

起点b44d0ef，沿用agent/bio-agent-mvp worktree。用户将评测最终改回中台，同时覆盖Agent/RAG；只实现59结果/评分/离线校验，不实现62真实在线执行。与统筹协调共享窗口，实际8000/PID8764、用户SQLite和生产dist未操作；原renv SHA256未变。

## 红绿与修正

1. 结果存储模块缺失导致收集错误，随后完整分母、未知评分、修订冲突、严格比较4通过；Agent Harness从原eval测试提取后原8例共用同一实现，无R/真实模型。
2. API初始404；接入后列表/本机边界/CSRF、Agent离线8例、RAG预检NOT_RUN、禁止未运行评分、导出及零模型账目通过。布尔评分先被Pydantic转成1，补红灯（期望422实际200）后改strict finite float，拒绝后通过。
3. 前端初始模块缺失；实现期间一处JSX闭合错误由typecheck暴露并修正。原2组件测试通过，补迟到报告不得覆盖新选择、目录刷新不覆盖评分草稿后3通过。
4. 浏览器评分后停“保存中”，定位到StrictMode的effect清理将alive置false且重新挂载未置true；先补StrictMode组件回归1失败3通过，再修复为4通过，1280/390浏览器2通过。
5. 全浏览器首轮50通过/1失败/5环境跳过，失败为旧workbench模型HTTP fixture：DELETE未修改profiles，后续统一目录GET复活了已删除模型。只修fixture的DELETE持久化为204并移除记录，不改Agent实现；完整复跑51通过/5跳过/18.4s。
6. 复审发现原AskTask有合法NO_EVIDENCE，ResultRow未接纳；先补红灯1失败5通过，再接入并增加拒答配色/人工拒答评分。最终中台/用量/新API/Agent/原文献评测组合72通过/10.35s。

## 最终证据

- 前端42文件130通过/7.29s，最终组件4通过/1.50s；typecheck/隔离production build通过，77模块，产物在ignored data/task59/dist。
- 默认完整浏览器51通过、5项真实环境开关跳过；最终新增评测/用量和原模型设置定向5通过/3.8s。1280/390无横向溢出，截图已目视：中台入口、列表、未评分、NOT_RUN禁评分、独立自动检查。截图位于ignored data/task59/screenshots。
- Ruff src/tests通过，mypy135源文件通过。精确暂存pre-commit/cached及提交结果见Git，数据/产物/Key/renv不提交。
- 独立构建index SHA256 BFD141915640DFCECE37C81C523D700B50CB8CBA603480D80317FEC5163E0514；Agent HTML SHA256 0733284F2BCAF5694C51F1B446312C7A53DCFE9400ACA497BD2D99D9E13B9B50（最终产物如重新构建以逐文件manifest为准）。

## 实现边界

RAG协议预检/原报告导入、Agent离线回归/agent-results.v1报告导入、逐题人工评分/版本与审计、严格配置比较、快照导出已实现。外部报告不认证来源；正式质量取决于实际题集/冻结语料/模型及人工评分，不以Mock通过率替代。结果快照是中台视图，不冒充CLI原始包；Agent外部split是整集标签，正式heldout划分与在线协议待62。

Task60的已知组合回归结果仍如实保留：85通过1既有openai_compatible间歇失败，隔离1通过；不把本任务的通过记录改写成那次全量无失败。Agent生产App/sidebar/navigation/草稿源码未改，全浏览器已保留相关回归。

## 61/60/59整体复盘

单一模型目录、单一调用台账、冻结评测结果三者分别负责配置/实际消耗/质量证据。配置存在不等于已调用，调用返回不等于答案正确，Mock回归不等于模型质量；未知数据应保留未知。三应用仍共享本机后端；分服务网关与身份另行设计。用户原文件与科研审批边界保持。本次额外对61/60/59整体复盘，本轮顺序完成60与59两个编号任务。交统筹统一部署60+59，再按独立编号任务安排62，不把在线执行混进59提交。
