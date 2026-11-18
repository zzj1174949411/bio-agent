# Task47.4 可见性与GEO上下文验收

## 已证实问题

用户真实截图为127.0.0.1:8000/agent/，旧GEO卡片一直位于底部。ChatTimeline原实现先渲染全部messages、再渲染所有GEO卡片；没有跟随滚动。模型最新两轮已完成且助手文字已落库，后台完成不能代替前端看见回复。超过历史分页大小后，SSE旧消息缺于首屏快照会被直接append到新消息之后。GEO搜索只向界面发布候选，ConfiguredChatFactory原prompt只有最近聊天/工具目录，没有当前候选，故后续无法基于真实返回值推荐。

## 改动及边界

前端维护message首事件seq排序，搜索/source/import事件turn映射；各卡片留在自己的turn最后一条消息后，缺锚时放历史前部而非最新尾部。聊天自身滚动容器默认跟随最新，发送触发回到底部；手动上翻停止跟随且提供查看最新，ResizeObserver跟随流式/异步高度变化。卡片/历史不删除。

后端ConfiguredChatFactory绑定现有GeoSearchRepository；每次prompt从chat当前pointer重读并双向校验conversation_id和Agent所有权，结构化候选最多16KiB、字段长度截断、omitted_count明确。提供accession/title/summary/organism/sample_count/readiness/officialURL及状态/修订，过滤owner、token、文件路径，不把目录当raw-count或统计证据。未知/失败明确传状态，不编候选，不跨chat。固定提示说明untrusted参考数据，允许依据真实候选解释/推荐，仍由卡片确认检查/下载；无新增任意代码执行或自动统计权限。

新增上下文/记忆设计稿来自用户追加要求。实际型号deepseek-flash官方1,048,576 tokens，代码原近期消息20条/64KiB，不是token管理。原SQLite持久历史和分析checkpoint已存在；独立长期记忆/自动摘要/圆环未实现。建议成熟running-summary+近期完整轮次+确定性工具状态，明确应用预算/真实型号窗口/输出预留/估算与usage。详见设计稿一手来源；本任务不冒称记忆功能交付。

## 验证

- 红灯：卡片次序、旧分页回放2失败；模型上下文4项因缺构造参数/模块失败。最小实现后通过；后加100条长元数据预算与当前pointer替换测试，helper最终5通过。
- Python相关workbench/geo/API集合182 passed/20.22s；最终helper5 passed/6.60s，全Mock/临时SQLite，无真实Key/模型/GEO网络。
- 前端45文件158 passed/6.79s，typecheck通过；Ruff src/tests通过，mypy142通过。首轮旧App test创建聊天竞态1失败，隔离2通过，完整复跑157、加直接来源位置回归后158通过；保留原失败。
- 浏览器完整61 passed/5原环境skip/44.8s；最终定向可见性/搜索/来源/历史恢复6 passed/5.5s。10条长GEO摘要、后续已有回复、新发送、流式更新、上翻不抢位置、查看最新、完成均验证两尺寸；保留结果卡DOM。截图在ignored data/chat-context-20261118/browser。旧5skip为原真实hybrid/knowledge/wiki/public-matrix开关，不宣称真实模型质量。
- 中途TSX拼接多花括号导致一次编译失败，已修；第一次从仓库根误用npm --prefix exec构建找不到index，改frontend工作目录后build成功；这两次不算通过。最新产物13文件agent-Bfro5J7L.js。
- 原用户renv SHA256仍A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A；screenshots为已有测试产物，保留不提交。

## 部署准备

只读核对当前uvicorn41636/launcher62264正确身份与worktree。使用既有guard复制到本任务ignored目录在线backup，10库51表无活跃，before.json/backup已写，原库只读。代码涉及后端prompt需安全重启；操作前再次检查无活跃，不会取消用户任务或自动发真实模型请求。部署后表摘要/新静态hash/当前候选context只读验证会补记；未验收前不声称上线。
