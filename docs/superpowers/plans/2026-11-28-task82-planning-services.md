# Task82 重复计划校验与依赖装配收敛

**授权：** 用户确认开始第一轮代码瘦身。只执行本编号任务，不启动执行内核迁移、前端重构或数据库优化。

**目标：** 同一计划语义规则只实现一次；聊天上下文和执行端共享构造时确定的不可变规划依赖，移除事后 bind 与双向私有字段写入。

**架构：** 将 PlanningDatasetSummary 和确定性校验移入 domain，llm 保留原导入路径的可用性。PlanningServices 只描述 analysis/research/knowledge/workflow_planner，内部服务仍拥有原有状态。DependencyContainer 先装配这些服务，再构造 factory 与 TurnService；GEO 等原有构造参数直接注入，删除只用于补装配的 setter。ConfiguredChatFactory override 用新实例注入服务，不修改原实例。

**工作区：** 既有 `.worktrees/bio-agent-mvp` / `agent/bio-agent-mvp`，起点 `60e826f`。另一聊天的 Task80.11 在修改 turns.py 的提示/意图区域及相关文件，仅对本任务构造/装配区域做精确编辑；不覆盖、代提交其改动。起始哈希和副本在 ignored `data/task82/`。

## 文件范围

- 新增 `src/bioagent/domain/planning.py`：摘要契约与共享计划语义校验。
- 修改 `src/bioagent/llm/planner.py`、`src/bioagent/workflow/nodes.py`：调用共享规则，保留两处边界校验。
- 新增 `src/bioagent/workbench/services.py`：不可变 PlanningServices。
- 修改 `src/bioagent/workbench/turns.py`、`src/bioagent/api/dependencies.py`：构造注入、消除 setter 和重复存储字段。
- 新增 `tests/unit/domain/test_planning.py`、`tests/unit/workbench/test_planning_services.py`：领域契约与装配一致性/隔离回归。
- 迁移现用测试中的旧注入调用：unit/workbench 的 test_turn_service、test_compaction、test_harness_recovery、test_harness_budget；unit/geo/test_geo_service；unit/knowledge/test_evidence；integration/api 的 test_workbench_evidence、test_workbench_knowledge、test_harness_recovery、test_chat_workflow，以及 e2e/test_harness_workflow 的动态调用参数。保留其原有科学/审批/取消/恢复断言。test_chat_workflow 的 dict 响应夹具显式固定 legacy，避免默认 v2 协议在首断言处遮蔽后续知识/审批回归。
- 固定 integration/api/test_workflows 的缺包夹具：重构前 c83d198 同样因本机已安装 edgeR 失败；明确 mock 包探测，保留原拒绝与零执行断言。
- 更新本计划及 current-state 的 Task82 段；先前评估草案仍单独保留，不混入实现提交。

## 唯一编号任务 Task82

- [x] 编写并运行新契约失败测试，确认缺少领域模块及构造注入 API 的红例。
- [x] 移入不可变摘要与共享校验，保留原错误消息、验证顺序和比较方向。
- [x] 构造共享 PlanningServices，重排应用装配、迁移调用者，删除相应 bind 方法与旧私有属性。
- [x] 运行定向及受影响回归、Ruff/mypy、固定 harness 评测，独立审查并处理发现。
- [x] 记录实际净行数、验证及已有门禁限制，精确提交 Task82，核对未提交状态。

## 新测试要点

```python
validate_plan_summary(plan, summary)  # 错误 dataset/factor/levels 必须抛原 ValueError
services = PlanningServices(research=research)
factory = ConfiguredChatFactory(profiles, services=services)
service = TurnService(store, factory, services=services)
assert service.services is factory.services
# 与不同 factory services 混装应拒绝；services 字段不能重新赋值。
```

生产 SDK/Mock HTTP、审批前零统计调用、恢复原审批与预算、GEO 来源、知识库冻结与取消、压缩时重新读取 run 状态均沿用现有行为测试。只使用 Mock/本地 fixture，不调用真实模型、不重启 8000 或安装环境。

## 验证命令

PowerShell 局部设置 `UV_CACHE_DIR=data/task82/uv-cache`，`PYTHONPATH=src;tests/unit/knowledge;tests/unit/reporting;tests/integration;tests/e2e`，R_LIBS 指向既有项目 R 4.5 库。涉及 async socketpair/MCP/硬链接时使用已授权的正常本机执行权限，设独立 basetemp 和总时限。

```powershell
uv run --offline --no-sync pytest --import-mode=importlib tests/unit/domain/test_planning.py tests/unit/workbench/test_planning_services.py -q -p no:cacheprovider
uv run --offline --no-sync pytest --import-mode=importlib tests/unit/domain tests/unit/llm tests/unit/workflow tests/unit/workbench tests/unit/models tests/unit/geo tests/unit/knowledge tests/unit/workflows -q --tb=short -p no:cacheprovider
uv run --offline --no-sync pytest --import-mode=importlib tests/integration/api tests/integration/test_checkpoint_resume.py tests/e2e/test_harness_workflow.py tests/e2e/test_extensions_workflow.py -q --tb=short -p no:cacheprovider
uv run --offline --no-sync python scripts/evaluate_harness.py --cases evals/harness/cases.json --output data/task82/evaluation.json
uv run --offline --no-sync ruff check src tests scripts ui
uv run --offline --no-sync mypy src
git diff --cached --check
```

已有全仓 Playwright 18 项旧入口/折叠/字号失败不在本任务修复，前端和 R 源码无更改不重复其整套构建/统计验收。并发代码的失败须与稳定快照对照，不能把未完成或超时运行写成通过。

## 实际结果（2026-11-28）

- TDD 首轮 8 failed，缺少新领域模块/不可变依赖 API；实现后新契约 10 passed。领域/原规划/执行节点回归 58 passed。
- 实际源码受影响单元目录 788 passed in 130.36s；全程 Mock 模型和独立临时数据库。
- 完整 API/checkpoint/e2e 集合首轮 300 passed、2 skipped、3 failed in 653.35s。两条为旧测试尚未迁移：chat_workflow 仍取 `_knowledge`，以及 stale 轨迹动态调用漏传新增 monkeypatch。修复消费者后相关两文件重新运行 17 passed in 33.81s（含真实 R 合成夹具）。
- 第三条 catalog 测试假定 edgeR 未安装，但本机已安装。移除 R_LIBS 仍复现；隔离导入重构前 c83d198 四个原生产模块同样失败。仅对本条测试显式模拟研究包探测为空，原 TOOL_UNAVAILABLE、零 run、CSRF、证据权限断言保留；重测 1 passed in 7.31s。没有更改生产能力发现逻辑。完整集合未整套重跑为全绿，三个失败均有逐项修复后通过证据。
- 两条 skipped 是原有需显式开启的公网测试；不调用外部模型、不重新执行用户真实分析。
- 固定 CLI 16/16：protocol 7/7、recovery_budget 5/5、evidence_display 4/4。日志在 ignored data/task82/。
- 独立只读复审检查装配顺序、factory override 克隆、GEO 仓库、不可变身份一致性及取消/恢复/压缩等调用者；发现的旧私有测试调用已处理。缺包夹具增量复审通过，未找到遗漏消费者。
- 最终全仓 Ruff 通过，mypy 187 源文件通过。明确列出的 22 个任务文件运行全部适用 pre-commit 检查通过；首轮因应用注入的 GIT_CONFIG_COUNT 子配置缺值失败，局部设为 0 后通过，未改全局 Git 配置。暂存后另核对精确文件集合与 cached diff check。
- 对 c83d198 比较四个修改的生产模块与两个新生产模块，净 4074 → 4041 行（-33）；turns.py 2719 → 2702。聊天 factory/TurnService 的 bind 方法 11 → 0，计划语义规则实现 2 → 1。新增测试用于验证契约，未将移动代码行数冒充删除收益。
- Task80.11 已独立提交 c83d198 后才落地共享文件补丁；只提交本任务 20 个源码/测试文件与计划、进度。renv 原 SHA、screenshots、未提交评估草案、8000 服务与真实 data 保留。

本轮收益主要是删掉重复规则和可变装配路径，尚未完成大模块拆分。下一编号任务建议按领域拆出 turns 的 prompt/plan handler；执行服务统一、前端与 SQLite 性能仍为独立后续范围。Task80.11/81/82 连续三项后应先整体复盘，再领取下一任务。
