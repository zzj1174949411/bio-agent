# Task34.1 GEO 现场故障补修

用户2026-11-17截图反馈优先于原下一Task62。本次仅修GEO，不改菜单/评测在途功能，不重启8000、不覆盖shared dist、不操作现场聊天数据库。

- [x] 核对开发worktree/用户改动，复现截图错误，确认系统DNS返回198.18.0.38、DOWNLOAD_HOST_REJECTED被错误映射为GEO_SEARCH_INVALID。
- [x] 先红后绿：Fake-IP安全DNS兜底、非公网答案拒绝、错误码、常见查询>100条、关键词整句匹配、失败澄清卡片。
- [x] 仅NCBI allowlist且系统全部为198.18/15时走固定Cloudflare HTTPS DNS，TLS验证、10秒超时、16KiB响应、禁止重定向，仍验证公网并绑定IP/TLS；普通私网/回环不放行。
- [x] 宽查询最多前100项、分页请求不越界；关键词逐词AND、筛选短语保留；错误说明及无结果引导、去掉重复选择澄清卡片。
- [x] 定向Python/前端回归、Ruff/mypy/typecheck/隔离build、GEO浏览器、真实公开数据联网及缓存真实R验收；原始失败与局限见review。
- [x] 精确暂存本任务文件及进度，pre-commit --files、cached检查、独立commit并向统筹交接待发布。

本任务文件：src/bioagent/geo/{search,transport}.py、tests/unit/geo/test_geo_search.py、tests/integration/test_geo_transport.py、frontend/src/features/{geo/GeoSearchResults,chat/ChatWorkspace}.{tsx,test.tsx}、本计划、docs/reviews/2026-11-17-task34-1-geo-repair.md、docs/progress/current-state.md。额外纳入tests/e2e/test_geo_search_workflow.py的有界等待/失败状态诊断，原始失败和最终结果在review注明。
