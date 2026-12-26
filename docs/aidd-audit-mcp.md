# AIDD 分子审计本地 MCP 服务

Bio-Agent 同时提供**管理中台交互工作台**（`/control-center/#aidd`）与**聊天工作台 MCP 直连**（`/agent/`）两种 AIDD 分子审计入口。本指南说明如何将 `examples/mcp/aidd_audit_server.py` 接入 `/agent/` 对话界面，使模型在**人工审批门控（`ToolPolicy.CONFIRM`）**下调用确定性分子质控、去重、PAINS 与 Tanimoto 适用域（AD）审计。

## 暴露的四个结构化工具（3 层 AIDD 闭环）

1. **`aidd_molecule_audit`（Layer 2 候选库门控）**：审计启动时绑定的候选分子库 CSV（若未指定 `--candidates`，自动运行内置 10 分子 ABL1 激酶示例库），返回过滤漏斗统计、Top 10 推荐分子、跨架构分歧度（`arch_disagreement`）/ADMET（`hERG`/`Ames`/`DILI`/`LogS`）与风险拦截清单。
2. **`aidd_audit_smiles`（Layer 2 单分子即时审计）**：在内存中即时审计聊天输入的单条 SMILES，对照启动时绑定的训练集指纹返回结构泄漏、PAINS 警报、最近邻 Tanimoto 相似度、AD 分级与决策结论。
3. **`aidd_eval_splits`（Layer 1 模型划分评测与偏移归因）**：对 Random / Scaffold / Source OOF 预测执行确定性 MAE/RMSE/R²/Spearman/Bias/Debiased MAE/Out-of-AD 评测，自动识别分布偏移下的**架构反转**与高误差来源组（`systematic_group_offset` vs `ranking_or_domain_collapse`）；未指定 `--oof-predictions` 时默认返回 `ABL1_OpenCADD` 13 折已核实基准摘要。
4. **`aidd_audit_md_mmpbsa`（Layer 3 物理稳定性与 MM-GBSA 审计）**：确定性检验 MD 配体构象漂移、持续氢键留存与 MM-GBSA 极性去溶剂化代价（`ΔEEL + ΔEGB`），自动触发短时 MD（`< 10 ns`）与净电荷可比性警示；未指定 `--md-summary` 时默认审计 `ABL1_OpenCADD` 3.2 ns Amber 18 已核实数据。

## 在 `/agent/` 工作台连接

1. 在仓库目录运行 `uv run python -c "import sys; print(sys.executable)"`，复制输出的 Python 解释器路径。
2. 打开 `http://127.0.0.1:8000/agent/` → 左下角 **设置 → MCP**，新增一个 `stdio` 服务：
   - **名称**：`AIDD 分子审计`
   - **执行程序**：上一步复制的 Python 路径
   - **工作目录**：本仓库绝对路径
3. 按需填写启动参数（每行一个）：

### 模式 A：零配置 ABL1 示例模式（推荐首次体验）

```text
<仓库绝对路径>/examples/mcp/aidd_audit_server.py
```

无需准备 CSV，即可直接在聊天中对内置 10 分子 ABL1 激酶候选库或任意单条 SMILES 执行审计。

### 模式 B：自定义候选库模式（如 `ABL1_OpenCADD` 候选库）

```text
<仓库绝对路径>/examples/mcp/aidd_audit_server.py
--candidates
<候选库 CSV 绝对路径>
--training
<训练集 CSV 绝对路径>
--output-dir
<产物输出目录绝对路径>
```

> 候选库 CSV 需包含 `smiles` 列，可选列：`molecule_id`、`predicted_pic50`、`active_prob`、`vina_score`、`redock_rmsd`。训练集 CSV 需包含 `smiles` 列（可选 `molecule_id`）。

4. 点击**保存并连接**，工具目录中会出现 `aidd_molecule_audit`、`aidd_audit_smiles`、`aidd_eval_splits` 与 `aidd_audit_md_mmpbsa`（默认策略均为 `confirm`，每次调用均需人工点击审批）。更多配置细节见 [扩展与 MCP/Skills 指南](extensions.md)。

## 示例对话指令

- **批量候选库审计**：「请使用已连接的 `aidd_molecule_audit` 工具审计当前 ABL1 候选库，总结过滤漏斗，列出推荐进入对接复筛的分子与被拦截的高风险陷阱。」
- **单分子 SMILES 即时审计**：「请调用 `aidd_audit_smiles` 审计这个化合物（`predicted_pic50=8.4`）是否触发 PAINS 或超出 ABL1 训练集适用域：`O=C1C=CC(=O)C=C1CCc1ccccc1`」

## 安全与证据边界

- **路径钉死（Path Pinning）**：MCP 工具参数不接受文件路径或 shell 命令，模型只能审计服务启动时由人工显式绑定的文件或内置示例库，且返回 JSON 绝不泄露本机绝对路径（仅返回输入 SHA-256 摘要与产物文件名）。
- **双后端声明**：返回结果与 `manifest.json` 始终显式声明 `chemistry_backend`（安装 RDKit 时为 `rdkit`，否则自动使用内置零依赖图引擎 `builtin_smiles_graph`），防止不同指纹实现混淆。
