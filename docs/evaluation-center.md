# 中台评测中心

入口为中台「评测中心」（`/control-center/#evaluations`），覆盖 RAG 与 Agent。当前版本是结果管理与离线校验，不会自动发起真实模型调用。

- 「运行 Agent 离线回归」使用既有 `evals/cases.yaml` 的8个固定案例，调用与自动测试共用的 Planner/审批 Harness；执行器为 Mock，不运行 R 或分析任务。自动检查通过率只表明代码边界通过，不能证明真实 Agent 模型的选择质量。
- 「运行 RAG 合成协议预检」使用两题合成契约示例，校验协议与冻结题集，结果为 NOT_RUN，无模型分数。自行上传 literature-eval.v1 协议也可预检 development/heldout/all。
- 「导入评测结果」接收协议 JSON 和结果 JSON。RAG 使用既有 `scripts/evaluate_literature.py` 的 literature-results.v1；必须与协议 hash、生成配置、split、完整题集和引用版本一致。缺题/重题/未知状态/不匹配拒绝；NO_EVIDENCE 为有效拒答终态。外部导入始终标记未经系统认证，不把声明的 live 当成本机已核验。
- 选择记录后逐题查看答案、参考事实、rubric 和引用元数据；评分为0/0.5/1或留空。不适用指标留空。未运行题不能评分，失败/取消不能被评为正确。已评分均值与覆盖率分开，全题评分齐全前全题均值未知。评分有修订冲突保护和SQLite历史审计；失败保留当前草稿。
- 同协议配对比较只接受相同冻结配置/题集/split，缺少模型快照的 live 报告不作配对。未评分配对不按0算。不同 RAG 路线可在其余冻结配置相同条件下比较；自动Mock检查与人工质量不混算。

单文件不超过700KB，输入仅解析JSON，不执行代码、不读取上传内容指定的服务器路径。两个文件在点击按钮前不提交。结果快照下载格式为 evaluation-center.v1，供审阅/归档；不是原始CLI报告的替代品。SQLite为工作台DB同目录的 `evaluations.sqlite3`，不自动扫描用户历史评测文件。

Agent外部协议为 `agent-eval.v1`：`dataset_id`、`kind`（synthetic_example/pilot/formal）、`questions`（id/question/category/rubric/reference_claims，最后一项默认空）。结果为 `agent-results.v1`，含 `protocol_sha256`、`execution`（live/mock/dry-run）、`split`、完整 `results`（question_id/status/answer/reason/elapsed_seconds），以及可选无凭据 `model_snapshot`。协议hash是经过 `AgentDataset.model_validate(...).model_dump(mode="json")` 规范化后，`json.dumps(..., sort_keys=True, default=str)` 的UTF-8 SHA256。当前Agent外部协议的split是整个冻结题集的标记；不提供正式保留集划分或泛化结论。真实Agent在线协议/控制与预算在Task62单独细化。

接口统一位于 `/api/v1/control-center/evaluations`：列表GET；`/{id}`详情、`/{id}/export`快照；`/rag-preflight`、`/agent-baseline`、`/import` POST；`/{id}/scores/{question_id}` PATCH（expected_revision/scores）；`/compare?left=UUID&right=UUID` GET。沿用Host/Origin/CSRF，错误固定代码。导入只保留已知字段，不保存Key、请求头或任意diagnostic正文。

下一Task62才接页面内真实调用：RAG冻结来源/模型与预算，Agent规划/工具选择和审批测试隔离执行，统一记账、取消和总调用上限。不得把本版本预检或Mock结果当作其已实现。
