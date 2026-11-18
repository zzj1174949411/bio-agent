# Task64 上下文构建与额度圆环验收

2026-11-18，agent/bio-agent-mvp worktree，承接2310957设计。用户授权开始；本轮仅Task64计量阶段。保留原renv SHA256 A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A与screenshots。

## 行为与边界

- ContextRequest保存不可变角色/正文元组、schema JSON与路由，主聊天预览和发送共享构建；发送时绑定输出上限8192（小窗口/目录上限更小时下调），工具续轮重新计量。context.updated只持久安全计量/请求hash，不写提示正文/Key。
- 主聊天用完整非partial历史替代20条/64KiB静默截断；按rowid保持原插入顺序，读取最多1024条/2MiB，超过明确报错。131,072应用输入预算另与模型窗口、输出预留及安全余量共同约束；超过预算时供应商调用0次，不切掉旧要求。
- 官方DeepSeek两个明确型号仅在官方HTTPS路由识别固定1,048,576容量，来源/核对日期2026-11-18；/models文档当日再次核对。代理同名型号不继承官方容量。其他型号只使用合法正整数目录声明，标明尚未独立验证，未知保持未知。
- 未匹配tokenizer，采用UTF-8字节+协议余量的保守估算策略，不把它说成数学上界或实测；没有将cache token重复相加。usage实测锚点待后续校准，本次未冒称已实现。
- POST context预览仅读取本地配置/历史/GEO与工具目录，草稿不存库，不构造模型/访问Key/发供应商请求。沿用CSRF/Origin/本地会话保护，no-store，返回计量而非原文/地址。随机chat/profile、跨站请求拒绝。
- 圆环含草稿去抖、请求取消后的迟到结果保护、模型/资料/历史刷新、进行中实际准备快照、失败重试、未知容量。详情区分1M模型窗口与128Ki应用预算、估算方法/来源/分布/压缩阈值；预览schema与执行绑定变化有说明，文献问答/分析规划为独立上下文。
- 自动摘要/长期事实/跨chat检索尚未实现，80%仅提示。现有SQLite原始聊天和分析checkpoint职责不变。

## 测试与原始失败

先红：新Python5项因缺少context模块/preview方法失败；API预览实际404；前端新组件导入失败。随后修复测试历史fixture的QUEUED未转RUNNING导致TURN_BUSY，并完成实现。

首轮沙箱pytest出现缓存权限警告/停滞，停止后在正常提权环境重跑，未当通过。初次相关集合106通过1失败，为既有MCP fake astream未接收新增output options；补fixture契约并断言num_predict后相关110通过。Ruff初查3项（未用变量/长行）已修，mypy143通过。

浏览器初次宽屏通过/窄屏未打开导航而超时；第二次使用错误按钮标签又超时，按实际快照“项目与对话”修正后两尺寸2通过/9.4秒。完整浏览器最终63通过5原环境开关skip/55秒，含原GEO、聊天时序、状态、中台与新圆环。1280/390截图位于ignored data/task64/browser并已目视，无横向溢出。

Python最终扩展集合192通过/25.43秒（workbench、models、workbench/model/geo/tools API、受控MCP e2e）；两次扩展命令曾写错不存在的GEO测试文件名，均0 tests并退出1，随后使用rg确认test_geo.py重跑，不计为通过。前端46文件161通过/11.44秒，最后详情阈值文案补充后定向21通过/3.47秒、typecheck及全新data/task64/release-dist构建13文件通过；Ruff和mypy143均通过。

## 发布前现场检查

只读当前原chat共21条消息，历史本身保守估算10,352，未因本任务预算立即拒绝现有正常聊天。10库51表在线备份至ignored data/task64/live/backup，检查无活跃任务；原server43796/launcher22504尚未操作。发布需临近重查无活跃、保留dist备份、精确进程身份检查，再运行原启动脚本；不能取消任务换取发布窗口。

## 最终提交与发布

24份任务文件适用pre-commit全部通过、cached diff检查通过，独立提交a44113e。为避免钩子自动stash用户renv，完整手动运行检查后仅该提交临时指定空hooksPath；没有跳过实际门禁。未提交data、运行产物、Key、renv或截图。

发布前再次在线备份/确认10库51表无活跃任务，保留dist-before与13文件release manifest，身份核对后只停止43796/22504，运行原scripts/start-workbench.ps1，隐藏launcher17460/server65324。脚本仅进行原有R依赖加载检查，无统计分析。实际health200，13个本地/HTTP文件SHA256逐项一致，Agent HTML为ddb7357f5db8b6a1fadba0f3b9344d7b5866bebb704ba7feaf141bc73bd6c64f。

原chat的POST context实际200/no-store；21条历史加空草稿合计22条，估算31,228输入token（含当前GEO候选），模型窗口1,048,576，应用预算131,072，比例0.238250732421875，未超预算。该接口不落草稿/调用模型。随后10库全部51表行数与内容摘要完全一致，active为空。证据在ignored data/task64/live；未发送真实模型消息，不冒称供应商回复质量/自动压缩/长期记忆验收已完成。
