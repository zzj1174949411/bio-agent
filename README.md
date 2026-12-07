# Bio-Agent

**可复现、可审计、人工审批门控的多组学生信 + AIDD 科研 Agent 平台**

> 核心原则：**LLM 只负责需求理解、规划、工具编排与结果解释；所有统计计算、分组校验、分子审计与产物哈希校验全部由确定性 R / Python 代码完成。** 缺失关键实验信息（如样本分组或比较方向歧义）时触发人工澄清（HITL），绝不让模型猜测补全。

![固定数据从上传、审批到结果的演示](docs/assets/demo.gif)

*演示 GIF 记录固定 Mock Planner 的上传、待审批与断连恢复流程；完整复现步骤见 [演示指南](docs/demo.md)。*

---

## 系统架构

```mermaid
flowchart TD
    UI["React 研究工作台 (/agent/) · 管理中台 (/control-center/) · 知识库 (/knowledge/)"] --> API["FastAPI 后端 + SSE + CSRF/Origin 门控"]
    API --> ORCH["LangGraph 编排器 + 单 Worker 作业调度"]
    ORCH --> PLAN["受约束 Planner (Pydantic Schema)"]
    PLAN --> VAL["确定性 Validator (分组反转拦截 / ID 校验 / 输入契约)"]
    VAL --> HITL["人工审批门控 (绑定 Plan Revision & SHA-256 Digest)"]
    HITL --> OMICS["五类组学固定 R/Python 流水线 (DESeq2 / edgeR / limma / Seurat / Visium / VCF)"]
    HITL --> AIDD["AIDD 分子审计工具 & Skill (SMILES QC / Tanimoto AD / PAINS / 对接 RMSD)"]
    ORCH --> EXT["受控扩展层: Skills 目录冻结 + MCP Gateway + 私有文献混合 RAG (E5 + Qdrant)"]
    OMICS --> ART["SHA-256 产物契约 (CSV / PNG / HTML 报告 / manifest.json)"]
    AIDD --> ART
    ORCH --- CP["SQLite Checkpoint & Evidence Provenance"]
    PLAN --- LLM["DeepSeek / OpenAI 兼容 / 本地 Ollama"]
```

架构责任边界与恢复策略见 [架构说明](docs/architecture.md)、[GEO 数据接入说明](docs/geo.md)、[扩展与 MCP/Skills 指南](docs/extensions.md) 及 [私有知识库准备指南](docs/knowledge-ingestion.md)。

---

## 核心能力矩阵

### 1. 五类组学生信全流程 + 确定性后处理与质控诊断
- **批量转录组（Bulk RNA-seq）**：支持 DESeq2、edgeR QL、limma-voom、批次协变量校正；支持 GEO 公开矩阵搜索下载、单表按列名/GSM 官方元数据自动切分分组、HTSeq/STAR 9 类技术脏行过滤、人类 Ensembl ID（含版本号）离线转 HGNC `gene_symbol` / `gene_name`、内置 8 条核心 Hallmark/KEGG 通路单侧超几何 ORA 富集，以及 PCA 组间分离度、潜在离群样本与未建模批次协变量诊断。
- **单细胞转录组（scRNA-seq）**：10x MEX 稀疏矩阵 QC、归一化、PCA、Louvain 聚类、UMAP、Wilcoxon Marker 检验，以及内置 10 类常见免疫/组织谱系 Marker 签名的自动亚群细胞类型注释。
- **空间转录组（10x Visium）**：组织坐标过滤、空间域聚类与 Moran's I 空间自相关评估。
- **定量蛋白质组（LFQ）**：缺失率汇总（无静默填补）、中位数对齐与 moderated limma 差异检验。
- **基因组变异质控（VCF）**：转换/颠换比（Ti/Tv）、过滤器分布、样本缺失率与多等位位点质控。
- **论文逐图复现**：内置 Law et al. (*F1000Research* `GSE63310`) 16 / 16 图板与交互表独立复现与数值核对。

### 2. AIDD 分子审计与原生 Skill（`aidd-molecule-audit`）
- **确定性双后端化学引擎（`src/bioagent/tools/aidd_qc.py`）**：环境安装 RDKit 时优先调用 RDKit（Morgan ECFP4、MW/LogP/TPSA、PAINS Catalog）；未安装时自动回退至零依赖确定性 SMILES 分子图引擎（`builtin_smiles_graph`，基于 6 轮 Weisfeiler-Lehman 置换不变结构哈希与 2048-bit 圆形子结构指纹），并在产物 `manifest.json` 显式标注 `chemistry_backend`。
- **五层护栏**：非法/多组分/非小分子清洗 → 候选库内部与训练集结构级去重（防数据泄漏） → 图模式 PAINS/反应性基团警报拦截 → 训练集最近邻 Tanimoto 适用域门控（`IN_DOMAIN >= 0.40` / `BORDERLINE 0.30–0.40` / `OUT_OF_DOMAIN < 0.30`）与高分域外冲突警报（`HIGH_SCORE_OUT_OF_DOMAIN_RISK`） → 对接 `redock_rmsd > 2.0 Å` 警报。
- **原生 Skill、Web 工作台与本地 MCP 三入口**：位于 `skills/aidd-molecule-audit/`（通过 `SkillCatalog` 扫描与 SHA-256 冻结校验），支持管理中台 [AIDD 分子审计工作台](http://127.0.0.1:8000/control-center/#aidd) 交互审计、`/agent/` 聊天直连本地 stdio MCP 服务（见 [AIDD MCP 接入指南](docs/aidd-audit-mcp.md)），以及一行 CLI 命令审计候选库：

```bash
uv run python scripts/run_aidd_audit.py \
  --candidates path/to/candidates.csv \
  --training path/to/training.csv \
  --output-dir data/aidd_audit/run1
```

### 3. 统一 Agent 四维量化 Benchmark 与 Bad Case 归因
一行命令执行全部 **26 条**离线确定性基准用例（10 条 Planner 策略与安全用例 + 16 条应用级 Harness 轨迹用例），生成 JSON + Markdown 评分报表与 Bad Case 归因表：

```bash
uv run python scripts/run_agent_benchmark.py \
  --output-json data/benchmarks/agent-benchmark.json \
  --output-md data/benchmarks/agent-benchmark.md
```

| 量化指标维度 | 通过 / 总数 | 离线确定性得分 |
| :--- | :---: | :---: |
| **Task Success Rate（任务成功率）** | 4 / 4 | **100.0%** |
| **Tool / Plan Schema Accuracy（工具/计划 Schema 准确率）** | 5 / 5 | **100.0%** |
| **Anomaly / Hallucination / Group-Swap Interception Rate（异常/幻觉/分组反转拦截率）** | 11 / 11 | **100.0%** |
| **Bounded Recovery & Safe-Termination Rate（有界恢复与安全终止率）** | 6 / 6 | **100.0%** |
| **总计（`planner_policy` 10 + `harness_trajectory` 16）** | **26 / 26** | **100.0%**（0 Bad Cases） |

---

## 快速开始

### 方式 A：Docker Compose 一键部署（推荐用于隔离复现）

```bash
# 仅启动 Bio-Agent 主服务（宿主机仅监听 127.0.0.1:8000）
docker compose up --build -d

# 如需启用私有文献混合检索 RAG，附加 Qdrant 向量库 profile
docker compose --profile rag up --build -d
```

启动后访问：
- **管理中台**：`http://127.0.0.1:8000/control-center/`
- **Agent 研究工作台**：`http://127.0.0.1:8000/agent/`
- **私有文献知识库**：`http://127.0.0.1:8000/knowledge/`

### 方式 B：本地源码启动（Windows / Linux）

先安装 Git、uv、Node.js 22.12+ 与 R 4.5.2（确保 `Rscript` 在 PATH 中）；详细步骤见 [安装指南](docs/getting-started.md)：

```powershell
git clone https://github.com/zzj1174949411/bio-agent-private.git
Set-Location bio-agent-private
uv python install 3.12
uv sync --frozen
npm --prefix frontend ci
npm --prefix frontend run build
Rscript -e "renv::restore(prompt = FALSE)"
powershell -ExecutionPolicy Bypass -File scripts/start-workbench.ps1
```

在工作台「设置 → 模型与 API」配置 DeepSeek / OpenAI 兼容服务或本地 Ollama（API Key 保存于本机系统凭据库或本地 `.env`，绝不进入 Git）。

---

## 证据边界（Evidence Boundary）与安全说明

1. **量化 Benchmark 边界**：上表 `26 / 26 (100.0%)` 为 `offline_mock_deterministic` 离线确定性评测结果（检验确定性 Validator、审批门控、轨迹协议与有界恢复逻辑），**不代表付费大模型的在线开放推理准确率**；在线模型质量需通过中台 Live Evaluation 单独实测。
2. **AIDD 化学后端边界**：`aidd_qc.py` 的每份报告和 `manifest.json` 均显式声明实际使用的 `chemistry_backend`（`rdkit` 或 `builtin_smiles_graph`），防止混淆不同指纹与描述符实现。
3. **Docker 配置校验边界**：当前 Windows 开发主机未安装本地 Docker daemon，`Dockerfile`、`.dockerignore` 与 `docker-compose.yml` 已通过确定性契约与安全规则单元测试校验（含非 root 用户、本机 `127.0.0.1` 绑定、无硬编码密钥、`/health` 探针），实际镜像构建需在安装 Docker 的环境执行 `docker compose up --build` 验证。
4. **安全边界**：模型只生成结构化计划，不执行任意 Python、R 或 shell 代码；执行层复核审批摘要、输入哈希与受限路径，经 `shell=False` 参数数组调用固定脚本。当前为单用户本地应用，请仅绑定本机回环地址，详见 [安全说明](SECURITY.md)。

---

## 运行测试与门禁

```powershell
# 后端核心静态检查与类型门禁
uv run ruff check src tests scripts
uv run mypy src

# 一键量化 Benchmark 与 AIDD 审计测试
uv run pytest tests/evals/ tests/unit/domain/test_planning.py tests/unit/tools/test_aidd_qc.py tests/unit/test_container_deployment_contract.py -q
```

完整进度与各任务实测记录见 [current-state.md](docs/progress/current-state.md)。

## 许可证

项目代码采用 [MIT License](LICENSE)。R、Bioconductor 及第三方依赖遵循各自许可证。
