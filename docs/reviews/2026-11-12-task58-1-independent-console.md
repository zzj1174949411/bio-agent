# Task58.1 独立中台与三入口验收

## 用户纠正与最终边界

用户要求中台不能放在Agent内，应为独立数字大屏；中台跳转Agent/知识库，两业务应用也能返回中台，以后分别部署。本任务取代此前内嵌式页面边界，作为58.1修正，不占用59评测任务。

根`/`与`/control-center/`挂载Dashboard，`/agent/`挂载Agent App，`/knowledge/`挂载KnowledgePortal，各自HTML与入口脚本。Agent移除内嵌ControlCenter/KnowledgeManager，导航为原生链接。Agent出站新页打开保留当前聊天内存草稿；独立知识库无项目/聊天初始化。中台仅消费control-center两个只读API，无Agent bootstrap/项目/模型初始化。

大屏深色网格、青绿/蓝数据色、真实中国时区时钟，包含全局指标、两应用入口、状态分布条形图/环形图、近期记录与来源读取状态。图表由返回的目录计数计算，时间序列与Token/评测未接入不补造数据。断线保留历史值并标注；首次未连接值为横线。1920宽屏提高密度，1280两列，390单列滚动，无整屏缩放。

通过VITE_CONTROL_CENTER_URL/VITE_AGENT_URL/VITE_KNOWLEDGE_URL与VITE_API_BASE_URL预留不同部署地址；地址限制http(s)或单斜杠绝对路径，拒绝凭据/query/hash/协议相对地址。未拆后端、数据库、仓库，不扩大CORS/权限，也不声称三套独立服务已部署。

## 红绿与修正

- 先运行新apps/App测试：3个新模块不存在，原Agent没有独立中台链接导致1项失败，既有对话竞态测试通过。
- 实现后8项组件测试通过，但测试fixture缺少base.status_counts导致一次异步未处理错误，补齐合法快照并等待加载后退出，生产代码不因此放宽契约。
- 类型检查发现Mock void返回需要显式undefined；Vite配置缺少node:url类型。使用URL路径规范化适配Windows/POSIX，未添加依赖。随后生产构建成功，四HTML与三应用脚本分别输出。
- 静态深链回归先失败：`/agent/nested/view`错误返回根中台HTML；新增分应用fallback后Windows仍失败，确认StaticFiles传入反斜杠路径，统一路径分隔符后绿灯。API未知路径仍404，HTML no-store与JS MIME策略保留。
- 旧浏览器导航迁移到所属URL；知识库相关用例直接进入/knowledge/并回/agent/。一次usability窄屏用例因迁移时误删设置前的手机侧栏展开步骤而超时，恢复该步骤后3项通过，不修改产品侧栏逻辑。

## 当前验证证据

- 前端全量34文件91项通过/9.40s，typecheck退出0。
- Python指定静态/中台集合35 passed/11.40s，无跳过/警告；Ruff通过，mypy129源文件通过。
- 独立大屏1920/1280/390与往返导航4项、原中台/运营4项、文章2项、工作台2项共12 passed/14.0s。
- 后续密度优化的独立大屏4项、证据2项通过，usability修正后3 passed/9.1s。截图在ignored `data/task58-1/screenshots`，1920/390已目视；数据为合成HTTP fixture，不能当真实生产任务/知识资产数量。
- 暂未重新覆盖dist或启动用户8000；最后生产构建早于统筹要求暂停覆盖dist，随后仅运行dev浏览器与类型检查。提交/最终构建与组合验收收尾追加。

ready检查点：完整Playwright36例，31 passed/28.3s、5 skipped（hybrid/knowledge/wiki真实本地模型样本环境3项、public matrix真实服务开关2项）。owner-session由另一修复聊天维护，本次仅组合运行、不暂存其改动；当前浏览器集合通过不替代其独立后端验收。全量导航、上传、证据、审批卡及三入口均通过，随后停止写入等待提交窗口。

最终构建：统筹先提交Task56的8f573be后，明确开放本任务独占写入/Git/最终build窗口。本任务恢复，保留Task56进度顶段，更新README与getting-started入口。最终typecheck/Vite生产build退出0（64模块），四HTML存在且模块脚本全部指向已输出文件；根与control-center加载相同中台脚本，Agent/知识库/中台应用脚本分别为agent-Cgeonh8b.js、knowledge-CfYyOFVi.js、main-BDwoTS4o.js，公共运行时单独共享。产物位于`frontend/dist`。

产物SHA256：index.html=`1daeef085f59e0be9e15e0bad35abcce50a745334958094e82627f6ecb9316f6`；control-center/index.html=`a77e8fae9aa4ab6824672600af49edd25360a53f0672d6caba7650714ad144ae`；agent/index.html=`b093365469c6a1b870877fcca86eb62da2933c30eceab555dfc66f491274bf73`；knowledge/index.html=`0f78e9ed8d107eb447e4d745af06990d6be36b1aa7270be85d962f0cbb43312c`。精确清单46文件；完成pre-commit/cached检查后本地提交并停写，将部署窗口交还统筹，本聊天不重启8000。

46文件精确pre-commit退出0：Ruff/冲突标记/大小写冲突/大文件/私钥5项通过，YAML/TOML/JSON无适用文件3项跳过；cached diff检查通过。最终Git状态保留原renv改动，提交号以Git为准。README/启动说明、中台指南与current-state已同步三入口，并保留Task56顶段。

## 并行边界

同期Task56由统筹另行实施本机单用户工作区访问修复。本聊天避开owner/API/ChatWorkspace/EvidenceSelection与client.ts，app.py只改静态回退。owner-session.spec.ts由修复聊天负责迁移/agent/，不混本任务暂存。用户已明确授权直接发送协调消息；按统筹要求在ready checkpoint交出写入/索引/dist窗口，依次提交再组合验收，不在对方提交时触发hook stash。

原renv SHA256保持`A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`。不读Key、不调用真实模型、不执行统计、不push/merge。本聊天不擅自重启8000。

## 57/58/58.1整体复盘

57任务摘要与58目录运营数据层可复用，问题在最初把控制面放入Agent壳。本次把入口与生命周期真正分开，而非只换标题或隐藏侧栏。三个前端应用仍共享仓库、公共依赖、API和数据，这一部署边界明确保留给后续服务拆分。任务状态、证据校验、审批、目录失效与单用户访问由原服务继续负责，中台只读观察。

下一项59仍为RAG评测结果中心，须独立设计/计划；此时已完成一轮三项交付/修正与整体复盘，不自动启动下一项。未来拆后端时先明确统一身份、跨域和API来源，再迁移数据，不靠前端跳转假装完成服务拆分。
