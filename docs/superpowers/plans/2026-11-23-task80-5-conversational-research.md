# Task80.5 对话式数据准备与科研审批实施计划

**目标**　用户在同一个聊天澄清研究问题、选择公开数据、获取和检查实际文件、审阅适用的统计方案，再决定是否执行。

**实现边界**　本任务复用 Workbench turn、GEO source/import、工作流与 ResearchService 的现有记录。模型输出受约束动作和科学建议。来源、输入适用性、实际版本、审批与执行由服务核验。Task80.3 文件检查和 Task80.4 时间线行为属于回归门禁。

### Task80.5

- [x] 先写并运行正常聊天入口的失败测试。通过 `POST /conversations/{chat}/turns` 和现有 turn 响应入口发送目标、搜索、选择、方法修订与结果追问。Mock 模型根据当轮真实工具证据继续，断言未选择数据时下载次数为零、选择后同轮读取文件目录、用户授权后非 counts 文件可下载并进入原聊天、审批前统计调用次数为零。对照 GEO 导入与历史时间线已有测试。
- [x] 实现用户选择与工具接续。修改 `workbench/turns.py`、`workbench/actions.py`、`workbench/tool_loop.py` 和 `workbench/geo_context.py`。研究目标保留在当前聊天与生成的计划证据中。选择依据使用当前用户消息、当前搜索的 accession/序号与冻结修订，已选来源从当前聊天持久记录读取。区分只查看与请求获取；把目录、下载检查与能力作为带来源的工具结果供同一 turn 的下一次模型调用读取。选择多个文件时只允许来自当前来源的有界候选列表。按动作和内容去重，限定当轮调用次数；用户可取消或提出下一问题，失败进入可见状态。发现阶段有界等待，超时留下可恢复的来源状态。
- [x] 分离获取与方法输入检查。修改 `geo/client.py`、`geo/service.py`、`geo/models.py`、`geo/repository.py` 与 `api/geo_routes.py` 的相关合同。服务按来源归属、候选 ID 和快照修订解析 URL，继续用已有受限传输和取消机制。下载完成发布稳定的源文件、字节数、SHA-256、来源、时间以及有界内容检查。下载按来源、候选和修订幂等。检查记载数据刻度的已知证据、样本或表头等已读范围，以及解析缺口。保留原 counts 映射入口，只有进入适用方法准备时才应用样本配对、数值尺度和分组规则。文件变化及跨聊天引用拒绝进入计划。
- [x] 暴露实际运行环境并连接既有计算能力。修改 `workflows/capabilities.py`、`services/research.py`、`api/dependencies.py` 与聊天动作。由固定的 Rscript 探针和 Python distribution metadata 读取实际版本，按已登记分析输入合同关联所需包。目录分别呈现已安装版本、已注册执行方法和当前输入能否满足方法合同。登记 DESeq2、edgeR、limma-voom、批次校正、ORA、Seurat、Visium、蛋白 limma、VCF QC 与固定论文复现。模型选择方法及参数，服务用各入口的强类型合同核验；未满足输入或缺包时给出具体缺口。运行前复核工具及依赖版本。
- [x] 从聊天提议、修订和解释可审批方案。研究运行复用 `ResearchService`，DESeq2 与多步方案沿用相应现有审批状态。准备阶段绑定当前聊天、来源原始哈希和导入映射、受控输入副本、参数、工具/包版本、用户科学选择与修订。方案持久化后由原审批接口校验当前摘要和输入完整性并提交一次工作。准备、恢复、模型工具接续均不得调用审批。重复响应、过期摘要、输入/环境变化及中断不重复提交。模型仅解释可验证的结构化结果摘要、实际 QC 和可读产物，注明数据适用性和研究设计局限。
- [x] 聊天显示准备状态、原文件检查、方案审批与结果。修改 `frontend/src/features/geo/GeoSourceCard.tsx`、`GeoImportProgress.tsx`、`frontend/src/features/chat/ChatWorkspace.tsx` 和对应 API 类型。移除下载时 counts 复选框及类型过滤。沿用 Task80.4 的资源锚点和折叠，下载状态与后续回复顺序正确，正常刷新可恢复已完成检查与待审批方案。补前端状态和拒绝/修改/继续场景测试。
- [x] 用 Mock 模型和隔离 API 验收一组真实 GEO 下载，记录候选、原始文件哈希、字节数与检查范围。使用仓库已有公开来源证据的 GSE60450，验收官方 SOFT 及表达附件的实际 HTTP 结果。使用 Task67 已核验的固定六样本输入重验审批后的 edgeR 比较方向、数值和产物，另用固定 VCF 验收方法选择、修订、审批拦截和真实结果追问。实测证据存 ignored `data/task80-5`。模型供应商调用全部 Mock。
- [x] 运行 `uv run --offline pytest --import-mode=importlib tests/integration/api/test_workbench_geo_conversation.py tests/integration/api/test_research_workbench.py tests/unit/geo tests/unit/workbench tests/unit/workflows -q -p no:cacheprovider`、`uv run --offline ruff check .`、`uv run --offline mypy src`、前端 `npm run test -- --run`、`npm run typecheck`、`npm run build` 与 GEO/研究聊天相关 Playwright 测试。补齐多类型、过期与跨聊天引用、取消、下载失败、输入变化、重复与刷新等回归。记录硬门禁结果，精确暂存本任务文件，运行 `uv run --offline pre-commit run` 与 `git diff --cached --check`，以 Task80.5 提交并复核 Git 工作区。计划和进度记录发布状态及实际源码目录，使用隔离服务用于本次验收。

公开 SOFT 验收由 `BIOAGENT_TASK805_PUBLIC=1` 开启，使用正常聊天 API，GEO HTTP 与下载器使用真实实现。GSE60450 表达附件在本机通过官方 URL 重定向后返回 HTTP 403。SOFT 取得 6,986,139 字节并通过哈希复核。后端完整集合额外运行 `tests/integration/api/test_geo.py`，浏览器覆盖 `geo.spec.ts`、`geo-search.spec.ts`、`geo-search-restore.spec.ts` 和 `research.spec.ts`。实测结果见 [当前进度](../../progress/current-state.md)。
