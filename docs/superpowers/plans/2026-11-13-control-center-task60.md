# Task60 用量与费用实施计划

采用 writing-plans 与 TDD，在既有 worktree 内执行。用户已明确授权开始，执行中不重复询问。只提交本任务明确文件，不覆盖原 renv 修改，不自行部署实际服务。

- [x] 编写并运行失败测试：usage 规范化、缓存不重复、价格版本冻结/币种、幂等结束、失败未知/重启中断、筛选与分页。
- [x] 实现 `control_center/usage.py` 规范化、价格与 SQLite 台账，以及 `models/usage.py` 无正文模型回调与调用归属 scope。
- [x] 在 adapters/factory/dependencies/turns/planner/answers/wiki 接入；不改变模型响应或审批边界。
- [x] 新增 `/control-center/usage` GET、`/control-center/prices` GET/POST；用集成测试验证 CSRF/过滤/未知/价格生效，Mock 模型回调验证实际流式与异常记账。
- [x] 新增 UsageCenter 前端及 API 类型/方法，中台新增页签；组件测试验证未知/分币种/筛选/价格失败保留输入，浏览器宽窄屏验证无横向溢出。
- [x] 运行聚焦 Python（usage/models/planner/answers/wiki/API）及前端测试、typecheck/build、Ruff/mypy；按结果修复。全部模型调用使用 Mock。
- [x] 更新指南/review/current-state 及本计划；精确暂存、pre-commit、cached check、包含任务60编号提交，检查原renv/工作区并交接证据。

验收命令：`uv run --offline pytest tests/unit/control_center/test_usage_ledger.py tests/unit/models/test_usage_callback.py tests/integration/api/test_usage_api.py -q -p no:cacheprovider`；现有模型/Ask/Wiki聚焦回归；`npm --prefix frontend run test -- --run`；`npm --prefix frontend run typecheck`；`npm --prefix frontend run build`；`uv run --offline ruff check src tests`；`uv run --offline mypy src`。
