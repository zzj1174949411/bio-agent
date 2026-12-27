# Bio-Agent

**可复现、可审计、人工审批门控的多组学生信 + AIDD 科研 Agent 平台**

> 核心原则：**LLM 只负责需求理解、规划、工具编排与结果解释；所有统计计算、分组校验、分子审计与产物哈希校验全部由确定性 R / Python 代码完成。** 缺失关键实验信息（如样本分组或比较方向歧义）时触发人工澄清（HITL），绝不让模型猜测补全。

[界面预览](#界面预览) · [系统架构](#系统架构) · [核心能力](#核心能力矩阵) · [快速开始](#快速开始) · [使用方法](#使用方法) · [证据边界](#证据边界evidence-boundary与安全说明)

---

## 界面预览

全站采用统一的 **Scientific Teal + Slate** 科研工作台设计语言，支持同窗口顶栏在「生信对话 / AIDD 审计 / 知识库 / 管理中台」之间无缝切换。

### 1. 科研管理中台总览（`/control-center/`）
集中呈现三大入口、运行中与待人工审批（HITL）任务数、知识库索引就绪状态与跨模块任务动态，点击任务即可直达对应 Agent 分析会话。

![Bio-Agent 科研管理中台总览](docs/assets/control-center-overview.png)

### 2. LiveDesign 风格 AIDD 分子筛选与适用域审计台（`/control-center/#aidd`）
支持一键运行 10 分子 ABL1 激酶陷阱示例或上传自定义候选/训练集 CSV，提供 6 阶段筛选漏斗、最近邻 Tanimoto 适用域（AD）阈值进度条、PAINS/训练集泄漏/高分域外冲突徽章、分子详情抽屉以及 CSV/Markdown/SHA-256 `manifest.json` 打包下载。

![AIDD 分子筛选与适用域审计台](docs/assets/aidd-audit-workbench.png)

### 3. Bio-Agent 多组学研究工作台与论文逐图复现（`/agent/`）
支持五类组学（批量转录组、单细胞、空间转录组、蛋白质组、基因组 VCF）确定性流水线与 Law et al. (*F1000Research* `GSE63310`) **16 / 16 图板**独立复现，全部图表、结果表与 `manifest.json` 绑定 SHA-256 可溯源下载。

![Bio-Agent 多组学研究工作台与论文逐图复现](docs/assets/agent-workbench.png)

### 4. 私有文献知识库与混合检索 RAG 门户（`/knowledge/`）
支持本地 PDF 文献解析、E5 嵌入与 Qdrant 向量/混合检索、参考题集自动评测与引用溯源核验。

![私有文献知识库 RAG 门户](docs/assets/knowledge-hub.png)

<details>
<summary>点击展开：上传数据 → 计划审批 → 断连恢复交互动图（Mock Planner 演示）</summary>

![固定数据从上传、审批到结果的演示](docs/assets/demo.gif)

*演示 GIF 记录固定 Mock Planner 的上传、待审批与断连恢复流程；完整复现步骤见 [演示指南](docs/demo.md)。*

</details>

---

## 系统架构

```mermaid
flowchart TD
    UI["React 统一科研工作台 (/agent/ · /control-center/ · #aidd · #compute · /knowledge/)"] --> API["FastAPI 网关 (Local CSRF / Server RBAC + HttpOnly 会话 + 审计)"]
    API --> ORCH["LangGraph 编排器 + 单 Worker 本地调度"]
    API -->|"server 模式 (Fail-Fast)"| REDIS["Redis 异步任务队列 (仅 Docker 内网)"]
    REDIS --> WORKER["独立 Compute Worker 进程 (单并发 · 心跳恢复 · SHA-256 产物)"]
    ORCH --> PLAN["受约束 Planner (Pydantic Schema)"]
    PLAN --> VAL["确定性 Validator (分组反转拦截 / ID 校验 / 输入契约)"]
    VAL --> HITL["人工审批门控 (绑定 Plan Revision & SHA-256 Digest)"]
    HITL --> OMICS["五类组学固定 R/Python 流水线 (DESeq2 / edgeR / limma / Seurat / Visium / VCF)"]
    HITL --> AIDD["3 层 AIDD 引擎 (RDKit 2D SVG / 划分偏移归因 / 1IEP 3D 口袋 & MD 审计)"]
    WORKER --> AIDD
    ORCH --> EXT["受控扩展层: Skills 目录冻结 + 4 工具路径钉死 MCP Gateway + 私有文献混合 RAG"]
    OMICS --> ART["SHA-256 产物契约 (CSV / PNG / HTML / Markdown / manifest.json)"]
    AIDD --> ART
    ORCH --- CP["SQLite WAL (Checkpoint · Auth/RBAC · Compute Jobs · Audit Logs)"]
    PLAN --- LLM["DeepSeek / OpenAI 兼容 / 本地 Ollama"]
```

架构责任边界与部署说明见 [架构说明](docs/architecture.md)、[服务器生产部署指南](docs/server-deployment.md)、[GEO 数据接入说明](docs/geo.md)、[扩展与 MCP/Skills 指南](docs/extensions.md) 及 [私有知识库准备指南](docs/knowledge-ingestion.md)。

---

## 核心能力矩阵

### 1. 五类组学生信全流程 + 确定性后处理与质控诊断
- **批量转录组（Bulk RNA-seq）**：支持 DESeq2、edgeR QL、limma-voom、批次协变量校正；支持 GEO 公开矩阵搜索下载、单表按列名/GSM 官方元数据自动切分分组、HTSeq/STAR 9 类技术脏行过滤、人类 Ensembl ID（含版本号）离线转 HGNC `gene_symbol` / `gene_name`、内置 8 条核心 Hallmark/KEGG 通路单侧超几何 ORA 富集，以及 PCA 组间分离度、潜在离群样本与未建模批次协变量诊断。
- **单细胞转录组（scRNA-seq）**：10x MEX 稀疏矩阵 QC、归一化、PCA、Louvain 聚类、UMAP、Wilcoxon Marker 检验，以及内置 10 类常见免疫/组织谱系 Marker 签名的自动亚群细胞类型注释。
- **空间转录组（10x Visium）**：组织坐标过滤、空间域聚类与 Moran's I 空间自相关评估。
- **定量蛋白质组（LFQ）**：缺失率汇总（无静默填补）、中位数对齐与 moderated limma 差异检验。
- **基因组变异质控（VCF）**：转换/颠换比（Ti/Tv）、过滤器分布、样本缺失率与多等位位点质控。
- **论文逐图复现**：内置 Law et al. (*F1000Research* `GSE63310`) **16 / 16 图板**与交互表独立复现与数值核对。

### 2. 三层正交 AIDD 药物发现审计（RDKit 2D 结构 / 真实 `1IEP` 3D 结合口袋 / 4 工具 MCP）
- **确定性双后端化学引擎（`src/bioagent/tools/aidd_qc.py`、`aidd_eval.py`、`structure_3d.py`）**：已内置激活 `rdkit>=2026.9.3`（无弃用警告的 `rdFingerprintGenerator` Morgan ECFP4、MW/LogP/TPSA、PAINS Catalog 与实时 **2D 分子结构 SVG** 渲染）；无 RDKit 环境可回退至零依赖 SMILES 分子图引擎（`builtin_smiles_graph`），所有报告与 `manifest.json` 均显式标注 `chemistry_backend`。
- **三层正交验证工作台（`/control-center/#aidd`，复用左右分屏 `ToolWorkbench` +「带结果问智能体」双向联动）**：
  - **Layer 1（模型划分与偏移归因）**：确定性计算 Random / Scaffold / Source OOF 指标、自动检测分布偏移下的架构反转并按来源组归因 `systematic_group_offset`。
  - **Layer 2（分子筛选、适用域与 ADMET 门控）**：非法/多组分/非小分子清洗 → 结构级去重与训练集泄漏拦截 → PAINS 警报 → 最近邻 Tanimoto 适用域（`IN_DOMAIN >= 0.40` / `BORDERLINE 0.30–0.40` / `OUT_OF_DOMAIN < 0.30`）与 `HIGH_SCORE_OUT_OF_DOMAIN_RISK` / `HIGH_ARCH_DISAGREEMENT` / ADMET / 对接 `redock_rmsd > 2.0 Å` 门控 → 详情抽屉实时展示 RDKit 2D 结构图。
  - **Layer 3（MD 稳定性、MM-GBSA 物理审计与 3D 结合口袋交互）**：内置 RCSB PDB 官方 **`1IEP`**（ABL1 DFG-out + Imatinib `STI` Chain A 4.5 Å 晶体口袋）与零外网依赖 Canvas 3D 交互视图（支持旋转、缩放、关键残基与 `≤ 3.5 Å` 极性氢键虚线开关及自定义 `.pdb` 上传）。
- **三入口打通**：原生 Skill（`skills/aidd-molecule-audit/`）、Web 工作台（`#aidd`）、4 工具路径钉死本地 stdio MCP 服务（`aidd_molecule_audit`、`aidd_audit_smiles`、`aidd_eval_splits`、`aidd_audit_md_mmpbsa`，见 [AIDD MCP 接入指南](docs/aidd-audit-mcp.md)）及 CLI（`scripts/run_aidd_audit.py`、`scripts/run_aidd_eval.py`）。

### 3. 生产服务器模式（RBAC + 数据隔离 + Fail-Fast Redis 队列 + 独立 Worker 进程）
- **双部署模式零侵入兼容**：默认 `BIOAGENT_DEPLOY_MODE=local` 保持单机免登录体验；`BIOAGENT_DEPLOY_MODE=server` 启用完整生产安全与异步计算架构（[docker-compose.server.yml](docker-compose.server.yml)、[服务器部署指南](docs/server-deployment.md)）。
- **RBAC 权限与安全审计**：基于 SQLite WAL + 标准库 `scrypt` 随机盐哈希 + HttpOnly 会话 Cookie 与会话级 CSRF，实现 `admin` / `researcher` / `viewer` 三角色门控、跨用户任务与产物隔离、`viewer` 显式授权只读分享及持久化操作审计日志（`audit_events`）。
- **禁止静默降级的异步计算链路**：`提交任务 → 文件暂存 → Redis 队列（仅 Docker 内网，不可用直接返回 503 REDIS_UNAVAILABLE） → 独立单并发 Worker 进程执行 → 状态轮询 / 取消 / 僵死恢复 → 带 X-BioAgent-SHA256 校验头下载`；管理中台 `#compute` 提供实时队列监控与管理员运维面板。

### 4. 统一 Agent 四维量化 Benchmark 与 Bad Case 归因
一行命令执行全部 **26 条**离线确定性基准用例（10 条 Planner 策略与安全用例 + 16 条应用级 Harness 轨迹用例），生成 JSON + Markdown 评分报表与 Bad Case 归因表：

| 量化指标维度 | 通过 / 总数 | 离线确定性得分 |
| :--- | :---: | :---: |
| **Task Success Rate（任务成功率）** | 4 / 4 | **100.0%** |
| **Tool / Plan Schema Accuracy（工具/计划 Schema 准确率）** | 5 / 5 | **100.0%** |
| **Anomaly / Hallucination / Group-Swap Interception Rate（异常/幻觉/分组反转拦截率）** | 11 / 11 | **100.0%** |
| **Bounded Recovery & Safe-Termination Rate（有界恢复与安全终止率）** | 6 / 6 | **100.0%** |
| **总计（`planner_policy` 10 + `harness_trajectory` 16）** | **26 / 26** | **100.0%**（0 Bad Cases） |

---

## 快速开始

### 方式 A：Docker Compose 部署（支持单机模式与生产服务器模式）

```bash
# 1. 本地单机模式（宿主机仅监听 127.0.0.1:8000）
docker compose up --build -d

# 如需启用私有文献混合检索 RAG，附加 Qdrant 向量库 profile
docker compose --profile rag up --build -d

# 2. 生产服务器模式（FastAPI API + 独立单并发 Worker + 仅内网 Redis + RBAC 登录门控）
cp .env.server.example .env.server && chmod 600 .env.server
docker compose -f docker-compose.server.yml --env-file .env.server up --build -d
```
完整 2C8G 云服务器部署、SSH 隧道、端口防火墙与上线验收脚本见 [服务器生产部署指南](docs/server-deployment.md)。

### 方式 B：本地源码启动（Windows / Linux）

前置依赖：Git、[uv](https://docs.astral.sh/uv/)、Node.js 22.12+ 与 R 4.5.2（确保 `Rscript` 在 PATH 中）；详细安装排错见 [安装指南](docs/getting-started.md)：

```powershell
git clone https://github.com/zzj1174949411/bio-agent.git
Set-Location bio-agent
uv python install 3.12
uv sync --frozen
npm --prefix frontend ci
npm --prefix frontend run build
Rscript -e "renv::restore(prompt = FALSE)"
powershell -ExecutionPolicy Bypass -File scripts/start-workbench.ps1
```

启动成功后，浏览器访问（支持顶栏同窗口无缝切换）：
- **科研管理中台**：`http://127.0.0.1:8000/control-center/`
- **AIDD 分子审计工作台**：`http://127.0.0.1:8000/control-center/#aidd`
- **Bio-Agent 研究工作台**：`http://127.0.0.1:8000/agent/`
- **私有文献知识库**：`http://127.0.0.1:8000/knowledge/`

> **配置模型 API**：首次使用请进入 `/agent/` → 左下角 **设置 → 模型与 API**（或管理中台 **模型与用量**），配置 DeepSeek / OpenAI 兼容服务或本地 Ollama。API Key 仅保存在本机系统凭据库或本地 `.env`，绝不写入 Git。

---

## 使用方法

### 场景 1：多组学生信分析（GEO 公开数据 / 本地上传）

1. 打开 `http://127.0.0.1:8000/agent/`，新建项目与对话。
2. **导入数据**：
   - 在聊天中搜索公开 GEO 数据集（如输入关键词或明确 `GSE` 编号），核对候选后一键导入；或点击输入框 `+` 上传本地原始 counts 矩阵 / 10x MEX / Visium / LFQ / VCF 文件；
   - 也可在右侧 **分析流程 → 新建分析** 一键导入内置 5 类组学公开示例数据（Bulk RNA-seq / scRNA-seq / 空间转录组 / 蛋白质组 / 基因组 VCF）或运行 Law et al. 论文逐图复现。
3. **审阅与批准计划（HITL）**：系统自动校验样本列、分组方向（防 AD vs. Control 反转）与参数契约，生成结构化计划卡；核对无误后点击 **批准执行**。
4. **查看与下载可溯源产物**：在右侧 **分析流程** 面板查看火山图、PCA/离群样本诊断、通路 ORA 富集表、单细胞 Marker 自动注释与完整 HTML 报告，所有文件均绑定 `manifest.json` SHA-256。

### 场景 2：AIDD 分子质控、适用域（AD）与 PAINS 审计（3 种方式）

#### 方式 2.1：Web 可视化工作台（零门槛推荐）
1. 访问 `http://127.0.0.1:8000/control-center/#aidd`（或在任意页面顶栏点击 **AIDD 审计**）。
2. 点击 **运行 ABL1 激酶示例审计**，即刻查看 10 个含训练集泄漏、结构重复、高分域外（OOD）、PAINS 醌/邻苯二酚与高 RMSD 陷阱的筛选漏斗与详情抽屉；
3. 或点击 **上传自定义 CSV**，上传含 `smiles` 列（可选 `molecule_id`、`predicted_pic50`、`active_prob`、`vina_score`、`redock_rmsd`）的候选库及训练集 CSV，自定义 `IN_DOMAIN` / `BORDERLINE` Tanimoto 与 `max_redock_rmsd` 阈值，导出 CSV、Markdown 报告与 SHA-256 `manifest.json`。

#### 方式 2.2：`/agent/` 聊天直连本地 MCP 服务（人工审批门控）
1. 在 `/agent/` → **设置 → MCP** 新增 `stdio` 服务，执行程序填 `.venv` Python 路径，参数填 `examples/mcp/aidd_audit_server.py`（零配置即可启用内置 ABL1 示例库；生产候选库可附加 `--candidates`、`--training`、`--output-dir` 钉死路径）。
2. 保存连接后即可在聊天中直接调用 `aidd_molecule_audit`（批量候选库）或 `aidd_audit_smiles`（单条 SMILES 即时体检），每次调用均弹出审批卡供人工确认。完整步骤见 [AIDD MCP 接入指南](docs/aidd-audit-mcp.md)。

#### 方式 2.3：CLI 一行命令（适配 HPC / 批量脚本）
```bash
uv run python scripts/run_aidd_audit.py \
  --candidates path/to/candidates.csv \
  --training path/to/training.csv \
  --output-dir data/aidd_audit/run1
```

### 场景 3：私有文献知识库与混合检索 RAG

1. 打开 `http://127.0.0.1:8000/knowledge/`，在左侧新建或选择知识库。
2. 上传本地 PDF 文献（支持仅入库，或附带参考问答 JSON 题集执行 **导入并评测**），自动完成切片、嵌入与检索质量评估。
3. 回到 `/agent/` 对话输入框底部勾选对应知识库，模型回答时将自动携带可点击核验的原文片段引用。详见 [知识库准备指南](docs/knowledge-ingestion.md)。

### 场景 4：运行量化 Benchmark 与测试门禁

```powershell
# 一键运行 26 条离线确定性 Agent 四维量化 Benchmark（输出 JSON + Markdown 报表）
uv run python scripts/run_agent_benchmark.py `
  --output-json data/benchmarks/agent-benchmark.json `
  --output-md data/benchmarks/agent-benchmark.md

# 后端静态检查与类型门禁
uv run ruff check src tests scripts examples/mcp/aidd_audit_server.py
uv run mypy src

# 核心评测、规划校验、AIDD 审计与部署契约测试
uv run pytest tests/evals/ tests/unit/domain/test_planning.py tests/unit/tools/test_aidd_qc.py tests/unit/test_container_deployment_contract.py -q
```

---

## 仓库目录结构

```text
bio-agent/
├── src/bioagent/
│   ├── api/                # FastAPI 路由（Workbench、Control Center、Knowledge、AIDD）
│   ├── control_center/     # 中台聚合、评测基线与四维量化 Benchmark 引擎
│   ├── domain/             # 规划 Schema、分组方向反转 Validator 等纯领域逻辑
│   ├── extensions/         # MCP stdio/HTTP 客户端、ToolGateway 审批与 Skills 冻结目录
│   ├── knowledge/          # 私有文献 PDF 入库、Wiki、检索评测与溯源
│   ├── services/           # 五类组学确定性执行编排、GEO 搜索、Ensembl/ORA/PCA 后处理
│   └── tools/              # AIDD 双后端分子审计（aidd_qc.py）与单细胞质控
├── r/research/             # 固定 R/Bioconductor 统计与绘图脚本（DESeq2/edgeR/limma/Seurat）
├── frontend/               # React + TypeScript + Vite 统一科研工作台前端
├── skills/                 # 原生可发现 Skill（含 aidd-molecule-audit）
├── examples/mcp/           # 路径钉死本地 stdio MCP 示例服务（单细胞 QC / AIDD 审计）
├── evals/                  # Planner 策略用例（10 条）与 Harness 轨迹基准（16 条）
├── scripts/                # 一键启动、AIDD CLI 与 Agent Benchmark CLI
├── docs/                   # 架构、接入教程、演示资产与进度记录
├── Dockerfile              # 多阶段非 root 容器构建
└── docker-compose.yml      # 本机回环绑定部署编排（含可选 Qdrant RAG profile）
```

---

## 证据边界（Evidence Boundary）与安全说明

1. **量化 Benchmark 边界**：上表 `26 / 26 (100.0%)` 为 `offline_mock_deterministic` 离线确定性评测结果（检验确定性 Validator、审批门控、轨迹协议与有界恢复逻辑），**不代表付费大模型的在线开放推理准确率**；在线模型质量需通过中台 Live Evaluation 单独实测。
2. **AIDD 化学后端边界**：`aidd_qc.py` 的每份报告、Web UI、MCP 响应与 `manifest.json` 均显式声明实际使用的 `chemistry_backend`（`rdkit` 或 `builtin_smiles_graph`），防止混淆不同指纹与描述符实现。
3. **Docker 实机验证与边界**：`docker-compose.server.yml`（`api` + `worker` + 仅内网 `redis`，适配 2 核 8 GiB / 40 GB 磁盘无 GPU 机型）已在 Ubuntu 22.04 云主机完成真实镜像构建、三容器健康启动、SSH 隧道访问、RBAC 登录门控与 RDKit 2D/3D 页面实机核验；服务器镜像保持精简，不含重型 PyTorch/CUDA 训练环境。
4. **安全边界**：模型只生成结构化计划，不执行任意 Python、R 或 shell 代码；执行层复核审批摘要、输入哈希与受限路径，经 `shell=False` 参数数组调用固定脚本；本地 MCP 工具采用启动期路径钉死（Path Pinning）且输出严禁泄露绝对路径。本地模式仅绑定回环地址，服务器模式强制启用 `scrypt` 密码哈希、HttpOnly 会话、RBAC 数据隔离、操作审计与仅内网 Redis，详见 [安全说明](SECURITY.md) 与 [服务器生产部署指南](docs/server-deployment.md)。

---

## 延伸文档与许可证

- [安装与环境配置指南](docs/getting-started.md) · [系统架构说明](docs/architecture.md) · [扩展与 MCP/Skills 指南](docs/extensions.md)
- [AIDD MCP 接入指南](docs/aidd-audit-mcp.md) · [单细胞 QC MCP 指南](docs/single-cell-qc.md) · [私有文献知识库指南](docs/knowledge-ingestion.md)
- 完整任务实施记录与实测结果见 [current-state.md](docs/progress/current-state.md)。

项目代码采用 [MIT License](LICENSE)。R、Bioconductor 及第三方依赖遵循各自许可证。
