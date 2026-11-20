# Task 80 从公开计数逐图复现 Law 等 2016 正式 v2

在「分析流程」通过固定论文目录准备材料、审核、一次运行并核对全部图版。论文固定为 DOI `10.12688/f1000research.9005.2`。计算从论文公布的基因计数开始，使用 Sheridan GSE63310 的 9 个 Basal/LP/ML 样本及 L004/L006/L008 测序批次。[正式 v2](https://f1000research.com/articles/5-1408/v2) · [GSE63310](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE63310)

- [x] 先运行 DOI 入口失败用例，锁定论文版本、GEO 记录和所有静态及线上交互目标。固定材料导入覆盖未知 DOI、禁止任意 URL/RData 和输入篡改拒绝。
- [x] 从官方归档准备原始 counts、历史 OrgDb/TxDb SQLite 注释、WEHI 小鼠 MSigDB C2 v5.1 及作者发布的 MD/MDS 比较数字。归档只读取预先登记的成员，作者图的 JavaScript 仅解析为文字中的 JSON。审批摘要绑定五个准备文件和固定实现、比较器以及交互视图的指纹。
- [x] 以 `r/research/paper-law-v2.json` 登记正文 Figure 1A/B、2A/B、3A/B、4A/B、5、6 左/右/表、7、8，以及文章链接的两个交互图。逐项记录输入和方法、原文数值或可测量的原图区间、容差及产物。
- [x] 固定 R 实现生成密度、TMM 示例箱线、分组及 lane MDS、voom/plotSA、TREAT Venn、MD/Clu/基因表、热图及 CAMERA 条形码图，导出设计阵、统计表与坐标。历史 voom 平滑显式固定为 span 0.5。PDF 与交互版 MDS 和 MD 右栏的实际标度分别核对。
- [x] 工作台按 DOI 或登记项查看计划。点击准备只生成待审计划，批准后由固定 R 执行。报告分别显示图版覆盖和证据判定，导出 PNG、比较 JSON、可离线打开的 MD/MDS HTML 和带来源哈希的 manifest。
- [x] 通过 Chrome 从空缓存打开工作台、按 DOI 准备原始资料并审批，对照全部目标，刷新读取历史，下载并逐项对哈希，两份 HTML 离线操作。
- [x] 运行后端回归、前端单元、双宽度浏览器、R 解析与依赖锁核验、Ruff、mypy 和隔离构建。更新进度并提交本任务的精确文件范围。

## 逐图输入和比较

| 目标 | 分析输入 | 证据判定 |
| --- | --- | --- |
| 1A / 1B | 9 个原始 counts 列与按 CPM > 1、至少 3 个样本筛出的 counts | 原始及保留行数、全零行数、原始库大小和密度峰范围 |
| 2A / 2B | 保留过滤后库大小，只扰动样本 1 与 2 的 counts，再计算 TMM | 中位数变化区间与原文九个 TMM 因子 |
| 3A / 3B | TMM log-CPM、prior 0.25、细胞组和测序 lane | PDF 的维度 1–2、3–4 坐标锚点、分组距离及轴反射 |
| 4A / 4B | TMM counts、组别及 lane 的设计阵、voom 权重和 eBayes 拟合 | 原文 Xkr4 权重、残差趋势与三个 contrasts 的 eBayes 计数 |
| 5 | 前两个 basal 对比的 TREAT 判定，log2FC 阈值 1、BH FDR 0.05 | 四个 Venn 区域和全部三个 contrasts 的方向计数 |
| 6 左 / 右 / 表 | Basal vs LP TREAT、历史 Entrez 注释和每个样本的 Clu counts/log-CPM | 原文 Clu 标度、三条基因搜索记录和作者 MD 数据的全量数值 |
| 7 | 按 Basal vs LP TREAT 排序的前 100 个基因、voom 表达和历史符号 | 原文样本组排列与完整的聚类 Z-score 表 |
| 8 | LP vs ML eBayes t 及 WEHI C2 v5.1 成熟 luminal UP/DN 集合 | 条形码范围、集合数与富集方向，三个 CAMERA 前五名 |
| 交互 MDS | TMM log-CPM、prior 2，与论文线上坐标独立核对 | 72 个坐标按作者精度复核，方差比例按发表精度核对 |
| 交互 MD | 全部 14,165 个基因的 Basal vs LP TREAT 和 9 个样本 counts | 四列 MD 数值和 127,485 个作者样本值按四位有效数字核对 |

## 验收命令

```powershell
uv run --offline --no-sync pytest tests/unit/test_research_papers.py tests/integration/api/test_research_workbench.py tests/integration/api/test_workflows.py tests/integration/api/test_chat_workflow.py tests/integration/api/test_workbench_geo_conversation.py tests/unit/execution/test_r_runner.py tests/unit/geo/test_geo_search.py -q
uv run --offline --no-sync ruff check src tests scripts
uv run --offline --no-sync mypy src
Rscript --vanilla -e 'invisible(lapply(list.files("r/research", pattern="[.]R$", full.names=TRUE), parse))'
npm --prefix frontend test -- --run
npm --prefix frontend run e2e -- research.spec.ts --output=../data/task80/playwright
npm --prefix frontend run build -- --outDir ../data/task80/dist
```

## 提交文件

- `r/research/run.R`、`r/research/paper-law-v2.R`、`r/research/paper-law-v2.json`、`r/research/paper-views.js`、`renv.lock`
- `src/bioagent/api/research_routes.py`、`src/bioagent/services/research.py`、`src/bioagent/services/research_papers.py`、`src/bioagent/services/research_paper_report.py`
- `frontend/src/api/client.ts`、`frontend/src/api/research.ts`、`frontend/src/features/research/ResearchPanel.tsx`、`frontend/src/features/research/PaperReproduction.tsx`、`frontend/src/features/research/research.css`
- `frontend/e2e/research.spec.ts`、`tests/integration/api/test_research_workbench.py`、`tests/unit/test_research_papers.py`
- 本计划和 [current-state.md](../../progress/current-state.md)。运行数据在 ignored `data/task80`。提交需精确 pre-commit 与 `git diff --cached --check`。
