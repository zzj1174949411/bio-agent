# Task89 分组反转确定性校验与统一 Agent 量化 Benchmark 评测报表

**目标：**
1. **分组比较方向反转的确定性 Validator（`domain/planning.py` + `llm/planner.py`）**：
   - 新增 `extract_explicit_comparison_direction(user_goal, observed_levels)` 与 `validate_plan_direction(plan, user_goal, summary)`：当用户在 `user_goal` 中明确给出比较方向（如 `AD relative to Control`、`AD over Control`、`AD 相对 Control`、`numerator: AD, denominator: Control`）而 LLM 生成的计划发生分子/分母反转时，由确定性校验器直接拒绝，不依赖模型自觉；对歧义表述（如 `Compare AD and Control.`）返回 `None`，绝不猜测，继续走 HITL 澄清流程。
2. **评测用例扩充（`evals/cases.yaml` + `agent_evaluation.py`）**：
   - 将规划与安全策略基准从 8 条扩充至 **10 条**，新增 `reversed_comparison_direction`（分组反转拦截）与 `dataset_id_hallucination`（数据集 ID 幻觉拦截），并为 `EvalCase` 增加维度标签 `metric_group`。
3. **统一 Agent 四维量化 Benchmark 评分器与 CLI（`control_center/agent_benchmark.py` + `scripts/run_agent_benchmark.py`）**：
   - 整合 Planner 安全策略套件（10 条）与 Harness 离线轨迹套件（16 条），一键产出 JSON 与 Markdown 量化报表，覆盖四大核心指标：
     - **任务成功率（`task_success_rate`）**
     - **工具 / 计划 Schema 准确率（`tool_schema_accuracy`）**
     - **异常 / 幻觉 / 分组反转拦截率（`anomaly_interception_rate`）**
     - **有界恢复与故障安全终止率（`recovery_rate`）**
   - 自动产出 **Bad Case 归因表** 与 **证据边界声明（Offline Mock vs. Live Provider）**。

## 步骤与复选框

- [x] 1. 在 `tests/unit/domain/test_planning.py` 与 `tests/evals/test_agent_benchmark.py` 编写分组反转拦截与统一 Benchmark 评分器测试，运行确认红灯。
- [x] 2. 在 `src/bioagent/domain/planning.py`、`src/bioagent/llm/planner.py` 实现 `extract_explicit_comparison_direction` 与 `validate_plan_direction`，并在 `evals/cases.yaml` 与 `src/bioagent/control_center/agent_evaluation.py` 扩充 10 条策略用例。
- [x] 3. 实现 `src/bioagent/control_center/agent_benchmark.py` 与 `scripts/run_agent_benchmark.py`，一键生成 JSON + Markdown 评测报表。
- [x] 4. 运行受影响 pytest、Ruff、mypy 及 `run_agent_benchmark.py` 实跑核验真实指标，更新本计划与 `docs/progress/current-state.md` 并精确暂存提交 Task89。
