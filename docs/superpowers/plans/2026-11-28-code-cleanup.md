# Task81 全仓冗余代码清理

**授权：** 用户于 2026-11-28 要求通读项目代码并删除不需要的代码；本轮只执行此清理任务。

**边界：** 使用既有 `agent/bio-agent-mvp` worktree。Task80.10 下载与聊天改动、`renv/activate.R` 和 screenshots 是既有未提交工作，逐文件记录哈希并保留。早期 MVP 范围不用于删除后续已实现的产品能力。保留迁移、旧 turn 恢复、独立应用入口、R 固定入口、Streamlit 和可复现验收脚本。

**方法：** 后端、前端及 R/脚本分别只读审查；AST 名称/重复函数扫描只产生候选，再用全仓调用、注册、字符串、测试及文档引用确认。纯删除不新增功能，不添加只断言某段源码不存在的测试；复用现有行为回归。若发现需要改变行为的缺陷，先运行失败测试，不混入清理。

## 唯一编号任务：Task81

- [x] 核对规格、计划、实际 Git 状态，记录已有未提交文件和检查基线。
- [x] 核实候选并记录保留理由；检查生产入口、动态注册与持久化兼容路径。
- [x] 运行受影响模块的现有测试基线，删除无调用的封装、旧组件及其专属测试、无用导入和样式。
- [x] 运行后端回归、Ruff、mypy、前端 Vitest、TypeScript、build 和 Playwright；记录原有失败与清理引入问题的区别。
- [x] 更新本计划与进度，核验原有改动哈希，精确暂存、运行 `git diff --cached --check`，用包含 Task81 的消息提交并再次检查 Git 状态。

## 验证命令

命令在 feature worktree 执行；局部设置 `UV_CACHE_DIR=data/cleanup/uv-cache` 以避免默认缓存 ACL 问题。测试局部设置 `PYTHONPATH=src;tests/unit/knowledge;tests/unit/reporting;tests/integration;tests/e2e`，兼容原有测试按裸模块名共享 fixture 的写法；R_LIBS 指向既有项目 R 4.5 库。不安装依赖、不调用真实模型。后端使用独立 `--basetemp=data/cleanup/full-tests`；沙盒阻止硬链接及 MCP 子进程，需在正常本机权限下运行离线测试。

```powershell
uv run --offline --no-sync pytest --import-mode=importlib tests/unit tests/integration tests/evals tests/e2e -q --tb=short -p no:cacheprovider
uv run --offline --no-sync ruff check src tests scripts ui
uv run --offline --no-sync mypy src
npm --prefix frontend run test -- --run
npm --prefix frontend run typecheck
npm --prefix frontend run build
npm --prefix frontend run e2e
git diff --cached --check
```

R 相关回归使用已安装的项目 R 库；R 源码无更改时不恢复/安装 renv，避免覆盖用户改动。

## 初始基线

- 分支 `agent/bio-agent-mvp`，HEAD `4adc8e4`；root/main 不修改。
- Ruff：通过。
- mypy：185 个源文件，已有 `api/geo_routes.py:209` 的 `**dict[str, str]` 参数类型错误，位于 Task80.10 未提交改动。本清理不覆盖它。
- 初始未提交文件哈希及候选扫描保存在 ignored `data/cleanup/`。

## 审查范围与删除依据

结构及引用扫描读取 561 个代码/测试文件、92,609 行。后端审查覆盖 185 个模块；前端审查覆盖生产源码、测试、样式、HTML 入口与配置等 191 个文件；R/脚本/UI/工具规格/CI 审查覆盖 39 个文件，另核验测试辅助入口。扫描结果再对候选做上下文与动态调用检查，不能将扫描等同于所有路径的逐行正确性证明。

| 文件 | 删除项及依据 |
| --- | --- |
| `src/bioagent/api/workbench_owner.py` | 无调用的 `workbench_owner_hash`；保留现用 cookie 创建、解析及本地会话权限路径 |
| `src/bioagent/extensions/mcp_client.py` | 无调用的 `open_mcp_session` 及专属 import；生产仍使用 adapter session factory |
| `src/bioagent/extensions/store.py` | 无调用的 `load_turn_snapshots`、`load_snapshot`；快照表与现用 `load_enabled` 保留 |
| `src/bioagent/geo/download.py` | 无调用的 `download_file` 包装；保留 GeoDownloader 全部实现 |
| `src/bioagent/knowledge/answers.py` | 无调用的 `_evidence`；现用 `hybrid.context_payload` 已统一组织证据 |
| `src/bioagent/knowledge/parser.py` | 未使用的 `LiteratureParser` Protocol；worker 直接使用 DoclingParser |
| `src/bioagent/workbench/tool_loop.py` | 未使用的 `skill_summaries`；当前回合上下文另有实际摘要生成路径 |
| `frontend/src/components/ResourcePanel.tsx` 及专属测试 | 只互相引用，结果展示已由 RunResultCard/FilePreview 承担 |
| `frontend/src/layout.ts` 及专属测试 | 常量只被测试重述，不驱动实际 CSS 布局 |
| `frontend/src/features/control-center/ControlCenter.tsx` | 旧嵌入式包装器无产品入口；保留 Dashboard 使用的 TaskMonitor |
| `frontend/src/features/control-center/ControlCenter.test.tsx` | 监控测试改为直接挂载 TaskMonitor，保留筛选/失败快照/并发/卸载/步骤断言；旧页签测试由 Dashboard 的真实知识运营入口测试替代 |
| `frontend/src/api/client.ts` | 无调用的 createGeoSearch、deleteMcpCredential、decideToolCall，后端对应接口保留 |
| `frontend/src/App.tsx`、`features/knowledge/KnowledgeWiki.tsx` | 未用 ModelProfile import；App 仅去掉侧栏未读的知识库回调传参 |
| `frontend/src/features/projects/ProjectSidebar.tsx` | 未读取的 onOpenKnowledge prop；真实入口仍为 appLinks.knowledge 链接 |
| `frontend/src/features/control-center/{control-center,knowledge-operations,model-center}.css` | 删除旧中台外壳/页签和旧模型编辑表单的无命中选择器 |
| `frontend/e2e/control-knowledge.spec.ts` | 连续重复、第二次不可达的 snapshot mock 分支 |

保留：legacy/v2 turn、数据库迁移、workflow/workflows、独立应用入口、R 固定入口、Streamlit、研究脚本、验收与独立对照实现。`LocalReference`、`RequestSnapshot` 虽无运行引用，但现有文档声明其契约，本轮不删除。用户在途文件中的候选不处理。没有以压缩行数为由把有调用的哈希或模型校验 helper 强行跨层合并。

## 回归与独立复核

- 后端删除前定向基线：244 passed / 1 skipped（Windows 符号链接权限）。
- 前端删除前：53 files / 193 passed；删除后：51 files / 190 passed。移除的 3 项仅为旧组件、固定常量及旧页签测试；现用任务监控断言保留。
- 删除后 TypeScript 和 production build 通过；后端、前端的独立只读差异审查均通过。
- Ruff、mypy（185 源文件）、TypeScript 均通过。开始时 Task80.10 类型错误及中途新增 lint 错误由其原聊天修复并单独提交 `e107c90`，没有混入清理。
- 全量 Playwright：60 passed / 18 failed / 5 skipped。清理前副本分两批复现全部相同 18 个失败（第一批 7 failed / 3 passed，第二批 11 failed / 8 passed）。失败涉及知识库旧入口 8 项、结果折叠 3 项、Jev 详情折叠 2 项、聊天滚动 2 项、任务 footer 12px 与测试 14px 下限冲突 3 项。没有为让门禁变绿删除这些失败测试。完整日志为 ignored `data/cleanup/frontend-e2e*.txt`。
- 后端删除后核心回归：228 passed / 1 skipped，68.89s；受影响 API/MCP：21 passed，26.26s（5 个既有 OpenAPI 重复 Operation ID 警告）。包括 Skills、解析/检索、下载、安全 cookie、扩展审批与传输，不存在失去覆盖后才变绿的情况。
- 全量 pytest 合跑在约 81% 停滞数分钟后中断，未取得最终汇总，不记为通过。沙盒单元分组的 faulthandler 显示卡在 Windows `socket.accept → _fallback_socketpair → asyncio` 自管道初始化；提升正常权限后单元分组完整结束：1151 passed / 5 failed / 2 skipped，206.33s。五个失败位于并发 Task80.11 正在修订的 finalizer；随后同组当前版本 6 passed / 2.81s，清理前对照 6 passed / 2.66s（参数化另增一例），不把首次全量结果改写为通过。最早并发运行时 evaluation/acquisition 的失败也在当前 39 passed 中不再复现。
- 两条恢复并发测试单独对照均通过：True 当前/清理前分别 8.56s/12.25s，False 分别 8.91s/9.01s，未复现合跑停滞。
- 集成/评测/e2e 分组设置 420s 总时限，到期停止并清理该测试进程树；日志实际观察 179 passed / 1 failed，未完成全部集合，因此不是完整验收。唯一失败 `test_chat_proposes_workflow_and_user_approval_runs_real_analysis` 在清理前同样以 `MODEL_INTERNAL_ERROR` 对 `DATASET_NOT_SELECTED` 失败。没有把未运行的余下测试算作通过。
- 后端整树搬移副本最初导致 `__file__` 相对根路径失效，其 evaluation 13 例失败属于无效对照，不能归为业务回归。最终采用 ignored `baseline-hook/sitecustomize.py`，只替换 7 个清理模块的源码，保留原 `__file__`，其他模块仍从实际 src 加载。有效对照 evaluation/acquisition 为 39 passed，旧聊天工作流仍失败。前端副本完整复制相对入口后仅恢复清理文件，18 个浏览器失败的对照有效。所有对照不回滚实际工作区。
- 期间其他聊天完成 Task80.10 `e107c90` 并继续 Task80.11；本清理只提交表中 21 个代码/测试文件和本计划、Task81 进度段，不混入它们的代码或状态。未重启本机 8000 服务、未 push、未调用付费模型。R 脚本无变更，没有执行环境安装/恢复。
- 全量浏览器测试的原有 `project-actions.spec.ts` 重生成 root `screenshots/` 中 project-menu/trash-confirm 的 1280/390px 共 4 张截图。本轮没有提前备份它们，已向用户如实说明；截图不删除、不提交。renv 原 SHA-256 保持 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`。

收尾：精确暂存上述 21 个代码/测试文件、本计划及仅 Task81 的进度段，共 23 文件；cached diff 检查通过。仓库 5 项适用 hooks 均通过，YAML/TOML/JSON 无适用文件。显式使用 pre-commit --files 检查后，提交子进程局部指向空 hooks 目录，避免自动 stash/恢复并发 Task80.11 的未提交改动；没有跳过检查或更改仓库/全局 hooks 配置。提交后仍保留 Task80.11、用户 renv 和 screenshots，未自动领取下一任务。
