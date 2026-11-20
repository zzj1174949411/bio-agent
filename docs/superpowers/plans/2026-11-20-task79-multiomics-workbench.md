# Task 79 多组学工作台首批执行能力

本任务在已验证的转录组工作台增加三种输入合同。共用文件校验、人工审批、受控 R 执行器和结果历史。

- [x] 先固定三种方法的 API 合同及公开目录接口。交接记录显示三个新方法先返回 422，公开目录红例也返回 422。
- [x] 接入单张 10x Visium 切片的 MEX 与新旧坐标 CSV。按唯一条形码对齐，生成组织内 spot 质控、归一化、PCA 和探索性表达域。指定基因时输出表达图和描述性 Moran’s I，并在结果中记录邻接定义。
- [x] 接入蛋白质组线性丰度和样本表。零值、空白和 NA 计入缺失率。使用全样本完整案例做 log2、可选中位数对齐、PCA 和双组 limma，输出差异表和火山图。
- [x] 接入已有的 VCF 或 VCF.gz。流式读取并限制解压规模、位点数、样本数及 GT 工作量。核对相位、多等位、部分缺失、FILTER 和 Ti/Tv，输出染色体和样本汇总。
- [x] 按所选分析方法和关键词查找公开数据，显示来源、标识、文件类型和准备要求。复用 GEO 搜索并接入 PRIDE，通过登记条目提供 10x、ProteomeXchange 和 Ensembl 示例。按 Ensembl 固定 ID 导入已校验的 VCF，审批摘要及 manifest 记录版本、处理方式、下载和输入哈希。验证外部目录不可达时仍可上传。
- [x] 在隔离预览实测 Ensembl 目录到审批和图表，以及 10x 鼠肾与 DEP 蛋白上传到报告。重开浏览器核对三份历史与报告地址。以合成数据覆盖含样本的 VCF、带表头坐标和中位数对齐。
- [x] 运行工作台、已有审批、GEO 和 R 启动器回归，前端单元和双宽度浏览器验证，Ruff、mypy、R 解析和隔离生产构建。收尾仅提交下列任务文件和进度，提交门禁使用精确 pre-commit 和 `git diff --cached --check`。

## 验收命令

```powershell
uv run --offline --no-sync pytest tests/integration/api/test_research_workbench.py tests/integration/api/test_workflows.py tests/integration/api/test_chat_workflow.py tests/integration/api/test_workbench_geo_conversation.py tests/unit/execution/test_r_runner.py tests/unit/geo/test_geo_search.py -q
uv run --offline --no-sync ruff check src tests scripts
uv run --offline --no-sync mypy src
Rscript --vanilla -e 'invisible(lapply(list.files("r/research", full.names=TRUE), parse))'
npm --prefix frontend test -- --run
npm --prefix frontend run e2e -- research.spec.ts --output=../data/task79/playwright
npm --prefix frontend run build -- --outDir ../data/task79/dist
```

## 提交文件

- `r/research/run.R`、`r/research/spatial.R`、`r/research/proteomics.R`、`r/research/genome.R`、`renv.lock`
- `src/bioagent/api/research_routes.py`、`src/bioagent/services/research.py`、`src/bioagent/services/research_sources.py`
- `frontend/src/api/client.ts`、`frontend/src/api/research.ts`、`frontend/src/features/research/ResearchPanel.tsx`、`frontend/src/features/research/research.css`
- `tests/integration/api/test_research_workbench.py`、`frontend/e2e/research.spec.ts`
- 本计划和 [current-state.md](../../progress/current-state.md)
