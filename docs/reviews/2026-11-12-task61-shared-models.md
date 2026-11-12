# Task61 统一模型目录验收

本次用户明确批准中台管理统一模型，Agent与RAG自动同步，并将评测放RAG。按用户追加需求，先Task61目录，再Task60用量；59/62评测归RAG后续实施。规格见shared-model-directory-design，计划见control-center-task61。

## 实现与范围

中台“模型与API”页及`#models`直达；共用原model-profiles/credential API与keyring，无新模型数据库或Key分发。所有生成模型配置在同一目录，支持DeepSeek/OpenAI兼容/Ollama。Agent与Wiki共享目录hook，完整翻页、同源nonce通知、焦点及30秒可见页轮询，旧API/卸载响应忽略；不会自动替换用户选择。中台编辑快照保留草稿并提交原revision；凭据失败保留创建ID用于重试。Wiki预检在模型修订变化后失效。新增页面提示Embedding使用独立版本，不自动重建；连接探测仍需用户点击。

Agent原兼容配置入口保留，同样通过该目录API写入并通知其他页面；编辑模型期间暂停目录自动刷新以保留草稿。目录没有声称模型具备未经验证的工具能力。未实现多后端远程网关、费用台账/预算或评测执行。

## 验证记录

- 初始新组件/hook收集因模块尚不存在失败；实现后6项通过。
- 目录API3项先失败（只拿第一页、重复游标未拒绝、写入无通知）后3通过。重复游标测试首次绿灯运行因复用Response导致body已读的测试fixture错误，改为每次返回新Response后通过，未据此改生产行为。
- 隐藏页不轮询先1失败/3通过，修复调度后4通过。
- 8a88dfc隔离副本全量39文件115通过，随后加入隐藏页回归；基于最新00ab737隔离副本只最小合并App目录hook，保留新DataManagement与AgentUI。该轮40文件121 passed/10.35s、typecheck/build通过；补充隐藏页明确变更通知和凭据库不可用状态2项红灯后，最终40文件122 passed/9.63s、typecheck/build通过。
- 原模型store/API回归 `uv run --offline pytest tests/unit/models/test_model_profiles.py tests/integration/api/test_model_profiles.py -q -p no:cacheprovider --basetemp=data/task61/model-api-01 --tb=short`：50 passed/10.35s，Mock供应商与临时库。
- 独立4317端口浏览器三页同步1280/390：2 passed/3.6s。首次用例误点已展开项目和手机隐藏侧栏而超时，改为初始化测试聊天选择，不混修侧栏。新增/更新→Agent与Wiki同步；保留原选择与草稿；修订变化隐藏旧Wiki确认；删除清空Wiki选择；探测/构建计数均0。

并行47.1尚在部署/现场验收时，本任务所有写入均在ignored `data/task61/draft`与`latest`；未动共享源/Git/current-state/dist/用户服务。隔离依赖用junction复用本地node_modules，无安装下载。自有测试服务4317隐藏启动，切换目录前验证记录PID和vite端口，不操作用户8356/8000。

最新00ab737合并副本完整浏览器最终47 passed/29.2s、5 skipped（未开启真实环境），包括47.1新设置与生命周期、中台/原文/审批回归。1280/390模型目录截图已目视，截图输出规范到ignored data/task61/screenshots。截图为合成数据，不视为真实模型或RAG质量验证。

## 最终共享与现场验证

统筹完成47.1现场验收并提交bae135d后，释放全部共享窗口。本任务将00ab737最小合并副本写回；先对7份既有源码做换行归一比较，内容与基线一致，保留DataManagement/agent-shell/catalogWrite/导航门禁和草稿契约。原始SHA比较曾因LF/CRLF差异失败，归一后核对内容无分歧，未覆盖未知修改。

最后检查发现快速打开Agent兼容设置可能中止首次目录写回，补测试1 failed/4 passed后修复：暂停自动刷新时仍完成首次读取。最终共享源码40文件123 passed/6.34s；typecheck及生产build退出0。该补修后共享源码模型目录/工作台/扩展/跨浏览器定向7 passed/6.4s，验证与旧设置衔接；未重复Python统计回归。

生产构建输出中台`main-DxswewEi.js`、Agent`agent-C3UvzR0h.js`、RAG`knowledge-CSTHcPOr.js`；没有重启8356/8000。新Chrome context只读验证：根/三入口HTTP200，中台目录、Agent已保存模型和RAG Wiki下拉框均为相同3个ID，Agent数据管理选项卡保留，API Key输入为空，写请求总数0。真实截图`data/task61/screenshots/production-models-1600.png`已查看，未创建/修改用户模型、未探测真实供应商或启动Wiki构建。

共享最终改动15源/测试＋7文档，共22文件。精确文件pre-commit退出0：冲突/大小写/大文件/私钥4项通过，Ruff/YAML/TOML/JSON无适用文件跳过；任务diff检查退出0。cached检查与commit结果以Git为准，只创建本地Task61提交。原renv SHA256保持`A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`。

58.2/58.3/61整体复盘：状态语义、可读性和共享配置均应复用同一权威来源；页面拆分不应复制数据库或供应商Key。当前共享后端边界清晰，但尚非分布式模型网关；费用要逐次真实采集，不能把共享配置误当已经记账。评测功能归RAG，任务/用量汇总归中台。此轮只交付61，下一60需先写采集契约和失败/重试测试，不自动跨任务实施。

## 精确边界

实现/测试：api/client.ts、types.ts、modelDirectoryEvents.ts、modelDirectory.test.ts；App.tsx；apps/control/Dashboard.tsx与dashboard.css；apps/knowledge/KnowledgePortal.tsx；features/knowledge/KnowledgeWiki.tsx；features/models/modelDirectory.ts及测试；features/control-center/ModelCenter.tsx/model-center.css/ModelCenter.test.tsx；e2e/model-directory.spec.ts。文档为本review、规格、计划、模型指南、中台指南、原中台设计追加变更与current-state。

不提交isolated config/node_modules/dist/截图，不访问真实Key或启动付费探测，不执行R/分析，不push/merge。用户renv原SHA256应保持不变；最终commit/index状态以Git为准。
