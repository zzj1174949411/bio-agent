# Task56 访问体验修复计划

规格：../specs/2026-11-12-task56-workspace-access.md。用户已批准设计与旧绑定兼容；一个编号任务，不派代理、不启动59。

## Task56 本机工作区访问

- [x] 核对原设计/计划/进度/Git与renv原哈希；记录范围。
- [x] 先补并运行旧绑定、独立浏览器、清 Cookie、重启红灯；前端错误文案红灯。
- [x] 统一显式本机聊天检查，保留旧绑定而正常路由不再依赖；覆盖知识、证据、笔记、矩阵、GEO。
- [x] 移除前端授权恢复入口；更新正常访问说明和旧版维护说明。
- [x] 验证真实后端关联/撤销/请求防护、Mock 提交、前端测试/typecheck、独立输出构建和两 context 浏览器。
- [x] 合并最新进度、记录真实结果，协调Git窗口后精确暂存、pre-commit、cached diff检查及任务56本地提交。

验收命令（Python统一前缀 uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline）：pytest tests/unit/workbench tests/unit/knowledge/test_evidence.py tests/integration/api/test_workbench*.py tests/integration/api/test_knowledge_articles.py tests/integration/api/test_matrices.py tests/integration/api/test_geo.py tests/integration/api/test_matrix_summary_boundary.py -q；ruff check src tests；mypy src；frontend npm test -- --run，npm run typecheck，npx vite build --outDir ../data/task56/workspace-access/dist；npx playwright test e2e/owner-session.spec.ts。必要时使用Windows沙箱外运行，全部离线Mock。具体真实命令/结果及环境限制写入review。
