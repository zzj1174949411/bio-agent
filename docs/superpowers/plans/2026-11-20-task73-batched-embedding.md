# Task73 有界批量嵌入与离线基线

使用 writing-plans 编制，当前会话内联执行。设计见 `../specs/2026-11-20-personal-knowledge-network-design.md`。用户已授权按检索优化方向开始，当前任务只交付该路线的首项。起点 `c1ac582`，分支 `agent/bio-agent-mvp`。

## 文件和职责

- `src/bioagent/knowledge/embedding.py` 改为每次最多 8 个窗口的真实前向批处理，保持既有公式与 identity。
- `tests/unit/knowledge/test_embedding.py` 使用真实 tensor 运算及确定性模型替身比较串行参考，覆盖 padding、顺序、跨批次长文、前缀和空输入。
- `scripts/verify_embedding_batching.py` 仅使用合成文本与本地已下载模型，计时切分、两种嵌入及 Qdrant 建库，输出到显式指定的 ignored 目录。
- 本计划、总体规格、主实施计划和 current-state 记录范围及真实验证结果。

## 步骤与门禁

- [x] 先编写回归测试并运行，确认旧实现会在前向调用数检查处失败。

测试将 17 条短文本送入 `LocalE5.encode`，要求模型调用批次为 `[8, 8, 1]`。同批不同长度和超出 480 token 的文本必须与每文本串行参考满足 `torch.testing.assert_close(rtol=1e-5, atol=1e-6)`。空列表返回空列表且模型调用为零。

运行 `uv run --offline pytest tests/unit/knowledge/test_embedding.py -q -p no:cacheprovider`。若本环境可选包缺失，使用已锁定 rag extra。

- [x] 实现批处理。

先编码 query/passage 前缀，对每份文本按原 480-token 窗口建立 special-token 序列和所属文本 ID。每组最多 8 个窗口按当前组最大长度 pad，attention mask 只标记实际 token。模型前向后按 mask 均值池化、逐窗口 L2 normalize，再按所属文本均值并 L2 normalize。输出按输入顺序还原。空文本仍有前缀与 special token。

- [x] 编写离线验收脚本并运行。

命令 `uv run --offline python scripts/verify_embedding_batching.py --models-dir data/embedding-models --output data/task73/acceptance`。脚本用固定合成方法段落验证向量误差、输出顺序与非空单位向量，记录模型加载、切分、串行嵌入、批量嵌入和 Qdrant create 耗时。运行本地模型，不访问外部服务，输出 JSON 留在 ignored data。

- [x] 运行回归与静态检查。

```powershell
uv run --offline pytest tests/unit/knowledge/test_embedding.py tests/unit/knowledge/test_chunks.py tests/unit/knowledge/test_retrieval.py tests/unit/knowledge/test_hybrid.py tests/integration/api/test_workbench_knowledge.py -q -p no:cacheprovider
uv run --offline ruff check src/bioagent/knowledge/embedding.py tests/unit/knowledge/test_embedding.py scripts/verify_embedding_batching.py
uv run --offline mypy src
```

均要求退出 0。验收使用替身模型和本地 E5，不发送供应商请求。数值一致与批次上限必须通过，速度实测如实报告。

- [x] 更新状态与计划，精确暂存上述文件，运行适用 pre-commit 与 `git diff --cached --check`，使用含任务73的 message 提交。核对 status，记录用户原 `renv/activate.R` 与 `screenshots/`。

## 结果

红灯为4 failed/2 passed，修复后新增6通过，最终合并回归50通过/18.91s。Ruff通过，mypy155个源文件通过。真实E5/Qdrant验收报告位于ignored `data/task73/acceptance/report.json`。12段合成语料切分0.075s、首次初始化9.272s，热路径3轮中位串行0.920s、批量0.918s，无明显提速。最大向量误差5.22e-8，额外中英/空文/长窗口query与passage探针最大误差1.27e-7。实际收益和生产瓶颈需更大范围分阶段测量。已有服务未发布，Task74–78的个人知识能力仍按路线分别实现。
