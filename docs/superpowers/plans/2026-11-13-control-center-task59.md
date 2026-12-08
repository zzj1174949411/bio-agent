# Task59 统一评测结果中心实施计划

沿用既有worktree，用户已授权开始。逐项TDD，当前只59。真实模型有界运行另属62；UI明确区分。

- [x] 新增结果规范化/完整分母/空分数/冲突/严格比较的失败测试，并运行确认缺失模块失败。
- [x] 实现 `control_center/evaluations.py` 的协议验证、白名单结果存储、评分修订和比较；增加 `agent_evaluation.py` 提取既有Planner/审批Harness，保留原eval用例回归。
- [x] 新增 `api/evaluation_routes.py`：列表/详情/导出、RAG协议预检、Agent离线回归、协议+报告导入、逐题人工评分、严格比较。依赖容器生命周期管理独立SQLite。
- [x] 集成测试验证CSRF、恶意报告拒绝、无自动真实调用、人工评分限制与修订冲突。
- [x] 前端EvaluationCenter与API类型/方法、中台页签，区分RAG/Agent/预检/Mock/导入，提供文件导入、逐题评分和比较。组件测试覆盖空白/失败分数、草稿冲突、切换与旧请求隔离。
- [x] 运行新模块/原eval/API受影响回归、前端全量、typecheck/隔离build、宽窄屏浏览器、Ruff/mypy，截图目视。
- [x] 更新指南/review/current-state，精确暂存、pre-commit/cached验证、任务59独立提交，交接部署及62边界。
