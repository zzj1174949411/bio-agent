# 模型诊断与文献评测

任务42提供工程工具；真实供应商故障尚未复现，真实效果基线为 **REAL_BASELINE_PENDING**。本任务没有读取真实 Key、调用付费模型或用户 PDF，没有改变用户模型配置。Mock 成功只说明执行与边界正确。

## 安全诊断

聊天、Ask 和显式连接探测统一区分连接、超时、401/403认证、402计费请求、404模型/路由、429限流、400/422协议、5xx服务端、输出/动作校验及未知内部异常。402本身不能证明余额不足；404也不能确定究竟模型名还是路由不正确。原 `MODEL_UNAVAILABLE` 历史记录不回填原因。

新增可空 diagnostic 保存阶段、允许列表异常类别、HTTP status 和固定格式 opaque request ID；不保存原异常类名/消息、响应体、URL、Key、提示词、聊天正文、traceback 或本机路径。request ID 仅接受可选 req_ 前缀加32位小写hex，其余丢弃。旧 JSON 缺字段仍可读。固定 `ValueError("MODEL_ACTION_INVALID")` 保持动作语义，附加任意文本不成为错误码。前端共享错误解释；诊断可从模型探测、turn 或 Ask 的 JSON 查看。

## 默认 dry-run

在开发 worktree 运行（Python 一律 uv run）：

```powershell
uv run --offline python scripts/evaluate_literature.py --dataset evals/literature/example.json --dry-run --output data/task42/dry-run
```

不写 `--dry-run` 也默认 dry-run；默认只列 development。`--split all` 列全部题，`--split heldout` 仅在协议锁定后用于保留集。输出 `results.json` 保存实际模式、协议/实现 SHA256、依赖版本、冻结语料、生成配置、预算与全部逐题状态。dry-run 没有模型分数、用量或真实正确率。

## 有界 live runner

真实执行必须先由用户明确指定可发送的文献范围与预算。以下仅为命令模板，不是本任务实际执行记录：

```powershell
uv run --offline python scripts/evaluate_literature.py --dataset data/literature-eval/locked.json --live --model-profile-id <UUID> --max-calls 15 --max-input-tokens 480000 --max-output-tokens 30000 --split development --output data/literature-eval/rag-dev
```

CLI 不接受 Key。仅连接 `http://127.0.0.1:8000`（可用 `--api-url` 指定本机 localhost/::1 与端口），不跟随重定向；bootstrap 获得 cookie/token 后使用同一客户端和 Origin/X-CSRF-Token 提交 Ask。它不会启动/停止/重启后端。公开 profile metadata 冻结为 ModelSnapshot；后端通过原有凭据服务取 Key。文献仍本地解析检索，仅实际选入的有限文本/表格/图注进入模型，没有 PDF/图像上传。

每题的生成配置固定 temperature=0、seed=42、rag-answer.v1、context_max_bytes 和 input/output_tokens_per_question。同一协议比较使用相同配置与模型快照。上下文只选完整chunk，不截坏表头/相邻上下文；超过上下文上限的chunk跳过，全部超限则失败。源 hash、所属、parse/index revision 在提交、检索、生成、发布及历史读取再次核验；语料变更必须新协议运行。

本轮只对官方 `https://api.openai.com/v1` 的 `gpt-4o-2024-08-06` / `gpt-4.1-2025-04-14` 开放预算受控生成；这些文本模型采用 byte-level tokenizer，无隐藏推理，支持 max_tokens。输入以实际两条消息的 UTF-8 字节数加1024协议余量作为保守token上界，不下载tokenizer。不是实际token计数。DeepSeek/Ollama/自定义兼容endpoint/其他模型尚未建立可靠约束，API返回 EVALUATION_LIMITS_UNSUPPORTED，模型调用前拒绝。本限制仅针对评测live控制，不改变已有聊天配置或普通Ask。

预算为整个命令的上限。每次Ask提交前预留1次调用及完整的每题输入/输出限额；失败、超时、无证据和usage缺失都不退还。max_tokens由服务端绑定，模型客户端无SDK自动重试；下一题无法完整预留即标NOT_RUN/BUDGET_STOP。实际usage单独保存，未提供为null/unknown，不能当零成本，也不编造金额。保守预留可造成预算较早耗尽，这是有意取舍。服务器返回终态模型失败可继续下一题；传输/轮询超时是可能已接受请求的不确定状态，立即停止后续题目，有ask ID时尝试取消，不自动重试。不要通过循环重启命令绕过用户总预算。

全部成功、FAILED、CANCELLED、NO_EVIDENCE、NOT_RUN都保留在results及计数中；首状态响应耗时与总耗时、实际证据、引用、usage和诊断逐题记录。bootstrap前预写全部选题为NOT_RUN/RUN_INTERRUPTED，提交前把当题保存为FAILED/EVALUATION_INTERRUPTED_UNKNOWN及预留预算；提交响应后保存ask ID，终态原位更新，任何checkpoint均保留完整分母。runner_finished区分命令正常结束与中断；未知中断可能已产生供应商费用，需先在本地Ask API核查，不能重试当作未调用。供应商价格未给出时仅报告token。实现hash和依赖版本必须与比较运行匹配；当前尚无Wiki构建费用，因为Wiki未实现。

## 人工盲评与配对

```powershell
uv run --offline python scripts/evaluate_literature.py blind --dataset data/literature-eval/locked.json --reports data/literature-eval/rag-dev/results.json --output data/literature-eval/blind
uv run --offline python scripts/evaluate_literature.py score --reports data/literature-eval/rag-dev/results.json --scores data/literature-eval/blind/scores.csv --key data/literature-eval/blind/manager-key.json --output data/literature-eval/scored
```

blind-packet.json 打乱顺序且仅保留随机 blind ID、问题、答案、状态及原文证据；reference-sheet.json 以blind ID提供参考事实、证据和rubric，不含模式/模型。manager-key.json 单独交评测管理员保管，评分员不看模型/模式/运行映射。scores.csv 初始为空：人工填写，程序不自动评价事实是否被证据支持。

六个评分字段：correct 为逐题完全正确0/1；claim_coverage 为必需事实覆盖比例；numeric_units 为适用题数值与单位正确比例；citation_support 为引用实际支持陈述的比例；unsupported_claims 为无依据陈述比例（越低越好）；correct_abstention 为无答案题正确拒答0/1。采用锁定rubric逐条核对，非适用指标留空并说明notes，不能把空当0。失败/取消的correct只能为0或待评；未运行题不能评分，仍留在总分母并阻止完整准确率。NO_EVIDENCE需人工判断是否正确拒答，不能自动算正确。

汇总逐类输出各指标sum/scored/total、已评分均值与完整分母均值。尚有空评分时完整均值为null；质量状态仍待人工评分。失败不会被删除后算成功子集准确率。ID存活仅工程完整性，不是事实正确性。

后续另一模式产生真实结果后可执行：

```powershell
uv run --offline python scripts/evaluate_literature.py pair --reports data/literature-eval/rag/results.json data/literature-eval/hybrid/results.json --scores data/literature-eval/blind/scores.csv --key data/literature-eval/blind/manager-key.json --output data/literature-eval/paired
```

pair要求同一协议hash、实现hash、依赖版本、模型、生成配置、split和问题集合；按题输出右组胜/平/负、均值差、逐类分母及2000次固定seed配对bootstrap区间。未配齐评分会标provisional并显示缺失对数；区间只针对已评分对，不能解读为完整质量结论。正式60题仍是试验性样本。盲评导出对照数据集检查完整选题集合，汇总对照报告question_ids检查集合，截断成功前缀会拒绝。未来Wiki/hybrid须连接同一契约并记录自己的实际证据/构建成本，当前 `--mode wiki/hybrid` 明确拒绝，没有占位分数。
