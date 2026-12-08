# 中台评测中心

入口为中台「评测中心」（`/control-center/#evaluations`），覆盖 RAG 与 Agent 的在线执行、结果管理和人工评审。页面载入、刷新及预检都不会请求真实模型；点击「启动真实评测」才会排队执行。

## 运行真实评测

1. 在「模型与 API」保存共享模型及凭据。DeepSeek 的有界评测要求官方端点、受支持模型 ID 和「思考模式：关闭」，修改后须保存。评测模型由同一个中台目录选择，不另存 Key。
2. 选择 RAG 或 Agent。RAG 再选择已有知识库和检索模式，知识库需已有 READY 文档及有效索引。每行输入一题；也可在「使用已有题集 / 协议」载入 JSON。Agent 可加载现有 8 题策略题集，加载本身不运行模型。
3. 设置总调用上限、每题输入字节与输出 Token 上限，点击「预检真实评测」。预检冻结当前模型修订、完整题集、RAG 文档/parse/index/Wiki generation；展示题目数和最多占用的额度。修改表单会使预检失效，启动前服务端再次核验冻结标识。
4. 核对配置后点击「启动真实评测」。下方显示状态、已处理题目、已占用额度、真实模型请求及 Token/估算费用。取消只中断当前任务并停止派发后续题；已发请求仍可能计费。离开页面不会取消任务。
5. 终态点击「查看逐题结果」跳转到报告，逐题核对答案、引用和评分。未运行题仍保留，失败不会显示为完成。取消/重启后的未知用量不猜成零。

上限：最多 100 题、100 次额度；一个运行任务及一个等待任务；每题 60 秒、整场 30 分钟；不自动重试。额度在派发前持久化保留，失败、无证据、取消不退回，因此「额度」不等于实际模型请求数。输入是 UTF-8 字节界限，输出由供应商参数限制，这些并非金额硬预算。Token 与费用来自 Task60 台账及对应价格版本；缺少价格/用量保留未知，不追算未采集历史。

当前执行器只允许已有明确控制的配置：官方 DeepSeek 的 `deepseek-v4-flash` / `deepseek-flash` / `deepseek-v4-pro` 且 thinking=disabled；官方 OpenAI 的固定 GPT-4o/GPT-4.1 修订。模型 ID 按原样发送，是否仍可用取决于供应商。Agent 另支持本地 Ollama（num_predict、think=false），RAG 不放宽现有 Ollama 限制。不支持的兼容端点在预检拒绝，不静默切换模型。

RAG 复用实际问答/检索/引用校验；手工问题生成 `rag-live.v1` unlabelled 题集，标准 `literature-eval.v1` 可按 development/heldout/all 选题。Agent 复用实际聊天与动作解析，只记录回答与拟议动作，不执行 GEO、MCP、分析或 R。其 dataset_ids 只是题目上下文，内置题集使用合成 ID。简易题集和 Agent 运行整份题集，split 仅作标签，不宣称正式保留集泛化质量。参考事实与 rubric 只供评审，不发送给生成模型。自动检查仅核对 expected_action，质量仍需人工评分。

运行记录另存 `evaluation-jobs.sqlite3`，终态报告进入 `evaluations.sqlite3`；重复启动 ID 不会产生第二场，重启把在途任务标记 INTERRUPTED，不自动继续付费，崩溃恢复不会重复创建报告。结果保存模型/协议/实现指纹，严格配对要求冻结配置一致。

## 离线与导入

- 「运行 Agent 离线回归」使用既有 `evals/cases.yaml` 的8个固定案例，调用与自动测试共用的 Planner/审批 Harness；执行器为 Mock，不运行 R 或分析任务。自动检查通过率只表明代码边界通过，不能证明真实 Agent 模型的选择质量。
- 「运行 RAG 合成协议预检」使用两题合成契约示例，校验协议与冻结题集，结果为 NOT_RUN，无模型分数。自行上传 literature-eval.v1 协议也可预检 development/heldout/all。
- 「导入评测结果」接收协议 JSON 和结果 JSON。RAG 使用既有 `scripts/evaluate_literature.py` 的 literature-results.v1；必须与协议 hash、生成配置、split、完整题集和引用版本一致。缺题/重题/未知状态/不匹配拒绝；NO_EVIDENCE 为有效拒答终态。外部导入始终标记未经系统认证，不把声明的 live 当成本机已核验。
- 选择记录后逐题查看答案、参考事实、rubric 和引用元数据；评分为0/0.5/1或留空。不适用指标留空。未运行题不能评分，失败/取消不能被评为正确。已评分均值与覆盖率分开，全题评分齐全前全题均值未知。评分有修订冲突保护和SQLite历史审计；失败保留当前草稿。
- 同协议配对比较只接受相同冻结配置/题集/split，缺少模型快照的 live 报告不作配对。未评分配对不按0算。不同 RAG 路线可在其余冻结配置相同条件下比较；自动Mock检查与人工质量不混算。

单文件不超过700KB，输入仅解析JSON，不执行代码、不读取上传内容指定的服务器路径。两个文件在点击按钮前不提交。结果快照下载格式为 evaluation-center.v1，供审阅/归档；不是原始CLI报告的替代品。SQLite为工作台DB同目录的 `evaluations.sqlite3`，不自动扫描用户历史评测文件。

Agent外部协议为 `agent-eval.v1`：`dataset_id`、`kind`（synthetic_example/pilot/formal）、`questions`（id/question/category/rubric/reference_claims，最后一项默认空），另可选 expected_action 和 dataset_ids。结果为 `agent-results.v1`，含 `protocol_sha256`、`execution`（live/mock/dry-run）、`split`、完整 `results`（question_id/status/answer/reason/elapsed_seconds），以及可选无凭据 `model_snapshot`。协议hash是经过 `AgentDataset.model_validate(...).model_dump(mode="json")` 规范化后，`json.dumps(..., sort_keys=True, default=str)` 的UTF-8 SHA256。可选新字段全为空时也接受 Task59 未包含这两字段的旧哈希；非空字段必须计入哈希。Agent split 是整个冻结题集的标记，不提供正式保留集划分或泛化结论。

接口统一位于 `/api/v1/control-center/evaluations`：列表GET；`/{id}`详情、`/{id}/export`快照；`/rag-preflight`、`/agent-baseline`、`/import` POST；`/{id}/scores/{question_id}` PATCH（expected_revision/scores）；`/compare?left=UUID&right=UUID` GET。沿用Host/Origin/CSRF，错误固定代码。导入只保留已知字段，不保存Key、请求头或任意diagnostic正文。

在线接口前缀为 `/api/v1/control-center/evaluations/live`：`/preflight` POST、`/jobs` POST/GET、`/jobs/{id}` GET、`/jobs/{id}/cancel` POST、`/agent-template` GET。启动体包含 request、preflight_sha256 和 client_request_id。测试与自动验收全使用 Mock HTTP，不自动发起供应商收费请求。
