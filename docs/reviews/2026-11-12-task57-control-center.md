# Task57 科研中台验证记录

## 范围与实现

起点b657fac，分支agent/bio-agent-mvp，既有worktree。用户确认六阶段方案后，本次只实施57。固定本机Bio-Agent/RAG接入、元数据摘要、状态筛选、详情、5秒串行刷新与断线历史快照。无第二份任务数据库，无可执行输入，无模型调用、统计执行、解析或embedding。

Bio适配复用已有run列表的manifest一致性检查；RAG用只读SQL列当前revision的非删除任务，避免读取parsed.json及原文。PARSED为WAITING，READY是来源记录，坏COMPLETED不算成功。缺失来源更新时间为null，不能用刷新时间补写。无进程心跳、虚构百分比或历史时间线；任务动作仍在原服务。

## 红绿证据

- 后端首次执行因`bioagent.control_center`不存在产生1个收集错误，随后实现11项单元测试通过。首次API执行因沙箱临时目录ACL产生3个setup错误，不计功能红灯。
- 改用项目内basetemp后，TestClient在Windows asyncio `_fallback_socketpair`/accept挂起，faulthandler显示业务代码尚未进入；中止两次挂起进程，经批准在沙箱外运行本机测试。
- 前端红灯为新组件不存在及App找不到“管理中台”入口；实现后定向2文件6项通过。一次Vitest因沙箱临时目录失效产生ENOENT，改用项目内TEMP/TMP后通过。
- 损坏索引更新时间额外回归先1失败（错误使用当前观测时间），改为null后纳入最终绿灯。
- 首次扩展回归因新测试错误预期未知POST返回405而实际404失败，修正测试为接受既有404/405行为，无修改原API回退逻辑。
- 后续扩展集合出现旧`test_running_index_write_failure_reaches_failed_without_execution`创建响应缺run_id：1失败/68通过/1跳过。单独重跑1通过/19.70s；完整重跑69通过/1跳过/105.48s。该次失败未保留响应体，不能断言根因已定位；无据此修改生产代码。

## 最终验证

```powershell
uv run --offline pytest tests/unit/control_center tests/integration/api/test_control_center.py tests/unit/storage/test_runs.py tests/integration/api/test_runs.py tests/unit/knowledge/test_store.py tests/integration/api/test_workbench_static.py tests/integration/api/test_model_profiles.py -q -p no:cacheprovider --basetemp=data/task57/pytest-final-02 --tb=short
```

69 passed、1 skipped、5 warnings，105.48s。新中台11项单元与4项真实存储/API测试均通过。跳过为Windows无目录符号链接权限；5警告为既有matrix路由重复OpenAPI operation ID。本轮没有运行真实R或全仓科研拟合。

指定新模块/API/app/local_access/KnowledgeStore及本任务测试的Ruff通过；mypy125个源文件通过。前端全量29文件71项通过/8.87s；typecheck/build退出0。Playwright两项1280/390px通过/2.8s，含筛选、详情、长ID无横向溢出及断线保留；截图位于ignored `data/task57/screenshots`，已目视检查。浏览器HTTP为Mock；真实SQLite、索引、manifest不一致判定与本机Host/Origin由TestClient测试负责。未使用真实模型或宣称RAG准确率提升。

## 协调与提交边界

执行中检测到另一聊天写入会话归属隔离相关文件。用户确认先收尾中台；统筹聊天01a1ca18-8649-74c0-966f-ebb324c0592a确认修复执行聊天01a1ce84-1f77-7f20-948d-441cb9f7b7c1停写，不操作Git索引。app.py/client.ts核对只有Task57差异；workbench_owner.py、workbench_routes.py、ownerSession及相关聊天/证据测试均保留且不纳入本提交。

提交前精确暂存本计划文件清单，并对索引导出快照执行前端全量验收；其结果、pre-commit和cached diff以本记录收尾追加及Git为准。保留renv/activate.R原SHA256 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`；不纳入根data/runs、旧付费台账或凭据，不push/merge，不重启用户8000。

收尾追加：索引前端导出至ignored `data/task57/index-frontend/frontend`，依赖目录链接需要获准的Windows权限；首次沙箱拒绝创建junction，随后经批准成功。该快照只含HEAD前端与Task57差异，不含另一任务的ownerSession新测试。重新执行全量29文件71 passed/5.64s，typecheck/build退出0。精确23文件pre-commit退出0：Ruff、冲突标记、大小写冲突、大文件、私钥5项通过，YAML/TOML/JSON因无适用文件跳过。指定文件diff与cached diff检查退出0。更新本记录、进度和计划后重新执行同一pre-commit与cached检查，再提交。

## 自检结论与下一步

规格覆盖Task57所有文件与测试；状态枚举、未知时间、截断与部分来源失败口径一致。已知规模限制：Bio适配仍由既有RunRepository扫描运行目录后再截断；当前列表适合本机规模，不宣称大规模分页性能。当前只展示文献当前处理任务，Ask/Wiki/聊天调用统一观测随后续专项设计。

下一项为Task58知识库运营视图，需独立细化计划后领取；不在本次继续实现58。58/59后进行三任务整体复盘。
