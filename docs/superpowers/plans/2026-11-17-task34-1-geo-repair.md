# Task34.1 GEO 现场故障补修

用户2026-11-17截图反馈优先于原下一Task62。本次仅修GEO，不改菜单/评测在途功能，不重启8000、不覆盖shared dist、不操作现场聊天数据库。

- [x] 核对开发worktree/用户改动，复现截图错误，确认系统DNS返回198.18.0.38、DOWNLOAD_HOST_REJECTED被错误映射为GEO_SEARCH_INVALID。
- [x] 先红后绿：Fake-IP安全DNS兜底、非公网答案拒绝、错误码、常见查询>100条、关键词整句匹配、失败澄清卡片。
- [x] 仅NCBI allowlist且系统全部为198.18/15时走固定Cloudflare HTTPS DNS，TLS验证、10秒超时、16KiB响应、禁止重定向，仍验证公网并绑定IP/TLS；普通私网/回环不放行。
- [x] 宽查询最多前100项、分页请求不越界；关键词逐词AND、筛选短语保留；错误说明及无结果引导、去掉重复选择澄清卡片。
- [x] 定向Python/前端回归、Ruff/mypy/typecheck/隔离build、GEO浏览器、真实公开数据联网及缓存真实R验收；原始失败与局限见review。
- [x] 精确暂存本任务文件及进度，pre-commit --files、cached检查、独立commit并向统筹交接待发布。

本任务文件：src/bioagent/geo/{search,transport}.py、tests/unit/geo/test_geo_search.py、tests/integration/test_geo_transport.py、frontend/src/features/{geo/GeoSearchResults,chat/ChatWorkspace}.{tsx,test.tsx}、本计划、docs/reviews/2026-11-17-task34-1-geo-repair.md、docs/progress/current-state.md。额外纳入tests/e2e/test_geo_search_workflow.py的有界等待/失败状态诊断，原始失败和最终结果在review注明。

## 同任务补修：历史GEO搜索恢复（2026-11-17）

用户反复出现“无法核验当前对话资源”并明确要求现在修。基于e70e63d，仅前端，现有API双向谱系不放宽，现场服务/用户DB/WAITING_USER不操作。

- [x] 取消前备份只读核验：da旧搜索seq370–375，585重试seq395–400，持久pointer585正确；新搜索69ce seq414–419正确。根因SSE从0回放旧id，并非数据库损坏。
- [x] 红灯：旧A/currentB组件用例实际请求A失败；同步器测试先因模块不存在失败，再实现generation/coalesce/dispose，验证迟到成功/失败、替换404/真实404、卸载、建联时序。
- [x] 复用项目聊天分页读取当前关联；事件仅触发权威刷新，input.required与focus重验；GEO错误成功恢复独立清除，不影响其他错误。
- [x] 全前端149通过/typecheck/build，完整浏览器57通过5原环境跳过；1280/390连续两次搜索/两次刷新只请求当前id、无误报；Ruff/mypy138通过。修正手机fixture导航步骤原失败如实保留。
- [x] 更新本计划/current-state及补修review，精确9文件pre-commit/cached检查与独立任务34.1提交。
- [x] 统筹备份/核验14文件后仅静态发布；原chat连续重载两次恢复当前10/60候选，旧search GET0、当前GET200、写请求0；保持后端53764和用户轮次不动，证据见补修review。

补修文件：frontend/src/features/chat/{ChatWorkspace.tsx,ChatWorkspace.test.tsx,geoSearchSync.ts,geoSearchSync.test.ts}，frontend/e2e/{geo-search.spec.ts,geo-search-restore.spec.ts}，本计划、docs/reviews/2026-11-17-task34-1-geo-restore.md、docs/progress/current-state.md。
