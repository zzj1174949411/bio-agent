# Bio-Agent 当前状态

**最后更新：** 2026-12-28

## Task108 工业级 3Dmol.js WebGL 蛋白-配体视图、MPO 多目标自动配平权重重排与原生 `.sdf` 分子库解析

1. **WebGL `3Dmol.js` 蛋白-配体三维视图（`PocketViewer3D.tsx`、`structure_3d.py`、`package.json`）**：
   - 本地按需懒加载 `3dmol`（独立代码分包，不影响首屏），`parse_pdb_pocket` 透出受控 `pdb_text` 晶体坐标；
   - 支持蛋白 Cartoon 飘带、半透明口袋表面（VDW Surface）、配体 Stick/Ball-and-Stick、虚线氢键圆柱与 `Å` 距离标签、关键残基一键聚焦缩放及 PNG 截图导出；无 WebGL 测试环境自动回退确定性 Canvas。
2. **MPO 多目标实时重排滑块（`StepArtifactDrawer.tsx`、`step-artifact-drawer.css`）**：
   - 在步骤产物库分子预览区新增 `pIC50 活性 / Tanimoto AD / Vina 亲和力 / PAINS+Ro5 合规` 四维自动归一化权重滑块与 3 组一键预设（`均衡` / `严格适用域` / `高亲和力`），实时计算 `0–100` MPO 得分重排分子表与 RDKit 2D 结构卡。
3. **原生 `.sdf` 分子库支持（`aidd_qc.py`、`aidd_routes.py`、`AiddQuickTools.tsx`）**：通过 RDKit `SDMolSupplier` 确定性解析 `.sdf` 分子库（提取 `_Name`/ChEMBL_ID、规范 SMILES 及附带理化/打分属性）接入同一套 6 阶段审计与 SHA-256 溯源。
4. **验证记录**：后端 3 套件（含新增 RDKit `.sdf` 单元测试）**9 passed**，Ruff 与 mypy 零错误；前端 `PocketViewer3D.test.tsx` + `StepArtifactDrawer.test.tsx` 通过，`tsc --noEmit` 与 Vite 构建通过（`836ms`）。

## Task107 端到端体验打磨（统一中台入口、更新全领域系统提示词、富文本 SafeMarkdown 与统一模型发现页）

1. **统一管理中台总览入口（`Dashboard.tsx`）**：合并原分开的「生信对话」与「AIDD 药物发现模式」卡片为单一的「Bio-Agent 科研工作台」入口。
2. **更新 Agent 系统提示词（`src/bioagent/workbench/turns.py`）**：明确宣告 Bio-Agent 为「多组学生信 + AIDD 药物发现」一体化科研助手，完整覆盖 RDKit 2D/3D、PAINS/Tanimoto AD、划分偏移归因、MD/MM-GBSA 与「步骤产物勾选审计」职责与证据边界。
3. **修复聊天 Markdown 渲染（`SafeMarkdown.tsx`）**：在保持严格 XSS 零 HTML 执行的前提下，支持 `**加粗**`、`` `行内代码` ``、标题与无序列表渲染，消除聊天中出现原始 `**` 星号的问题。
4. **统一模型配置入口（`App.tsx`）**：`/agent/` 设置 →「模型与 API」直接复用中台 `ModelCenter`（服务连接 + 一键拉取全部可用模型），消除冗余手动填表入口。
5. **实机自测与验证**：全量前后端自动化测试、Ruff/mypy/Vite 构建通过，并完成本机 `http://127.0.0.1:8000` 浏览器实机端到端自测。

## Task106 修复无项目时无法新建聊天的体验卡点

1. `ProjectSidebar.tsx` 移除「新建聊天」按钮对已有 `projectId` 的禁用限制；`App.tsx` 的 `createConversation` 在无任何项目时自动创建 `默认科研项目` 并立即进入新对话。
2. 前端全量 Vitest 与 Vite 构建验证通过。

## Task105 修复无桌面 Linux/Docker 服务器模式模型凭据存储（ServerSecretStore）

1. 在 `src/bioagent/models/secrets.py` 新增 `ServerSecretStore`（标准库 SHA-256 CTR 流加密 + 随机 16 字节 nonce + HMAC-SHA256 完整性校验 + `0600` 权限落盘于 `data_dir/.secrets.vault.json`，支持 `BIOAGENT_SECRET_MASTER_KEY` 覆盖），解决阿里云无桌面 Docker 容器缺少 OS `keyring` 导致无法在网页保存/发现模型 API Key 的问题；`local` 模式保持原有 `SystemSecretStore` 零改动。
2. 在 `src/bioagent/api/dependencies.py` 按 `deploy_mode == "server"` 自动启用 `ServerSecretStore`。
3. 验证：`test_server_secret_store.py` + `test_server_compute_pipeline.py` **4 passed**，Ruff 与 `mypy --no-incremental` 零错误。

## Task104 生信 + AIDD 一体化 `/agent/` 工作台、统一「步骤产物库」与勾选文件问 Agent 审计

按 [Task104 计划](../superpowers/plans/2026-12-27-task104-unified-omics-aidd-agent.md) 完成单个编号任务，起点 `69d9dd1`：

1. **后端对话级步骤产物聚合与确定性审计摘要（`src/bioagent/api/step_artifact_routes.py`、`aidd_routes.py`、`app.py`）**：
   - `aidd_routes.py` 全部运行端点支持可选 `conversation_id` 绑定，新增持久化 `POST /pocket-run`（保存 `pocket_3d.json` + SHA-256 `manifest.json`）。
   - 新增 `GET /api/v1/workbench/conversations/{conversation_id}/step-artifacts` 统一按时间序聚合同一对话的多组学与 AIDD 每一步产物，以及 `POST /artifact-audit-context` 确定性核验 SHA-256 并提取真实统计/风险标记摘要供 Agent 审计（跨对话隔离返回 404）。
2. **前端 `/agent/` 一键领域切换与快捷执行（`App.tsx`、`DryLabHome.tsx`、`AiddQuickTools.tsx`、`ChatWorkspace.tsx`）**：
   - 顶栏新增 `全领域 | 多组学生信 | AIDD 药物发现` 一键切换胶囊（支持 `?domain=aidd` / `?domain=omics`），在对话内「分析流程」中直接触发 AIDD 分子筛选、划分评测、MD 审计与 1IEP/PDB 3D 口袋解析，运行完成自动打开右侧产物库。
3. **统一「步骤产物库」与 `@产物芯片` 审计闭环（`StepArtifactDrawer.tsx`、`Composer.tsx`）**：
   - 支持按 Step 查看/下载每一步产物、内嵌预览 **RDKit 2D 分子结构 SVG**、**`PocketViewer3D` 三维结合口袋**、**SVG 科学图表**与 CSV/HTML 报告；勾选任意文件或点击「问 Agent 审计」即在输入框挂载 `@StepN · filename` 芯片，发送时自动注入确定性 SHA-256 摘要交由 Agent 审计。
4. **管理中台去冗余瘦身（`Dashboard.tsx`、`KnowledgePortal.tsx`）**：移除独立的 `#aidd` 页签与 `AiddAuditCenter.tsx`（旧 `#aidd` 自动跳转 `/agent/?domain=aidd`），中台回归 5 个纯运维中心，主 bundle 体积缩减 37%。
5. **验证记录**：先红后绿；后端 8 套件 **26 passed**，Ruff 与 `mypy --no-incremental` 零错误；前端全量 Vitest **57 files / 200 passed**，`tsc --noEmit` 与 Vite 构建通过（`159ms`）。

## Task101–103 整体复盘

按协作规则每完成 3 个编号任务（Task101、Task102、Task103）暂停并进行整体复盘：

1. **完成从「本地科研工具」到「云端多用户异步计算平台」的生产级跃迁**：
   - **Task101（`d8b04c8`）**：落地服务器模式配置、SQLite WAL + `scrypt` 密码哈希 + HttpOnly 会话 + `admin`/`researcher`/`viewer` RBAC 与跨用户隔离/操作审计、Fail-Fast Redis 队列（不可用直接 `503 REDIS_UNAVAILABLE`，严禁静默降级）、独立单并发 `bioagent.compute.worker` 进程及 2C8G 生产编排 `docker-compose.server.yml`。
   - **Task102（`f426ddd`）**：补齐前端服务器模式登录门控（`ServerAuthGate.tsx`）、全站工作台/中台 RBAC 强制保护，以及管理中台「异步计算队列」控制台（`#compute`，支持任务提交、3 秒自动轮询 `worker_id`、取消、`viewer` 分享、SHA-256 产物下载与管理员用户/审计运维）；已在 Ubuntu 22.04 2C8G 阿里云 ECS 完成三容器（`api` + `worker` + 仅内网 `redis`）实机部署、SSH 隧道安全访问与登录门控实测。
   - **Task103（本轮提交）**：将 Task 96–102 的全部实证成果（三层正交 AIDD、RDKit 2D 结构 SVG、`1IEP` 3D 口袋交互、4 工具路径钉死 MCP、生产服务器模式 RBAC + Redis + 独立 Worker 与 2C8G 实机验证边界）同步更新至 GitHub `README.md`。
2. **质量门禁与证据边界**：
   - 容器与 README 契约测试、RBAC/异步计算集成测试、前后端全量 Vitest（57 files / 200 passed）与静态检查全部通过；Git 仓库历史与文档均不含任何真实公网 IP、密钥或 `.env.server`；保留用户未提交文件未触碰。

## Task103 更新 GitHub 展示 README（同步 Task 96–102 三层 AIDD 与生产服务器模式成果）

1. 更新 `README.md` 架构 Mermaid 图、核心能力矩阵（三层正交 AIDD + RDKit 2D SVG + 真实 `1IEP` 3D 口袋 + 生产服务器模式 RBAC/Redis/独立 Worker）、Docker 双模式快速开始以及更新后的证据边界与安全说明。
2. 验收：`test_container_deployment_contract.py` 全绿，推送至 `origin/agent/bio-agent-mvp`。

## Task102 服务器模式前端登录门控、全站工作台 RBAC 保护与异步计算队列控制台

按 [Task102 计划](../superpowers/plans/2026-12-27-task102-server-auth-gate-and-compute-ui.md) 完成单个编号任务，起点 `d8b04c8`：

1. **后端全站服务器模式门控（`src/bioagent/api/auth_routes.py`、`src/bioagent/api/local_access.py`）**：新增公开 `GET /api/v1/auth/status` 供前端自动识别 `local`/`server` 模式与当前登录会话；在 `LocalAccessMiddleware` 中，当 `deploy_mode == "server"` 且访问 `/api/v1/workbench/*`、`/api/v1/control-center/*` 等受保护接口时，强制校验 `bioagent_session` Cookie（未登录 `401`）、会话级 `X-CSRF-Token` 与 `viewer` 只读拦截（写操作 `403`）；`local` 模式保持 100% 原样兼容。
2. **前端登录门控与会话 CSRF 锁定（`ServerAuthGate.tsx`、`frontend/src/main.tsx`、`frontend/src/api/client.ts`）**：统一暖白+青绿登录卡片包裹 `/agent/` 与 `/control-center/`，本地模式零侵入直通，服务器模式未登录时自动拦截并支持角色徽章与「退出登录」；`ApiClient.setCsrfToken` 锁定会话 CSRF，避免 `bootstrap()` 覆盖。
3. **异步计算任务队列控制台（`ComputeJobsCenter.tsx`、`Dashboard.tsx`、`frontend/src/api/auth.ts`、`compute.ts`）**：在 `/control-center/#compute` 新增「异步计算队列」中心，支持选择 4 类确定性工具提交至 Redis 队列、3 秒自动轮询展示 `QUEUED/RUNNING/COMPLETED` 与独立 `worker_id`、取消任务、授权 `viewer` 只读分享、下载带 `X-BioAgent-SHA256` 校验头的产物，以及管理员专属的用户创建、僵死任务恢复与安全审计日志面板。
4. **验证记录**：先红（`404 == 200`）后绿；后端 4 套件 **12 passed in 27.46s**，Ruff 与 `mypy --no-incremental` 零错误；前端全量 Vitest **57 files / 200 passed**（含新增 `ServerAuthGate.test.tsx`、`ComputeJobsCenter.test.tsx`），`tsc --noEmit` 与 Vite 构建通过（`694ms`）。

## Task101 生产部署升级（服务器模式、RBAC 与数据隔离、Fail-Fast Redis 队列与独立 Worker 进程）

按 [Task101 计划](../superpowers/plans/2026-12-27-task101-server-mode-rbac-redis-worker.md) 完成独立的生产部署升级任务（起点 `72e7f43`，本地模式 100% 向后兼容）：

1. **服务器模式与访问边界（`src/bioagent/config.py`、`src/bioagent/api/local_access.py`）**：新增 `BIOAGENT_DEPLOY_MODE`（`local`/`server`）、`BIOAGENT_ALLOWED_HOSTS`、`BIOAGENT_REDIS_URL`、`BIOAGENT_WORKER_CONCURRENCY`（默认 `1`，适配 2C8G）、`BIOAGENT_COOKIE_SECURE`、`BIOAGENT_TRUST_PROXY_HEADERS` 与初始化管理员环境变量；保持 `local` 模式原样不变。
2. **完整认证、RBAC、数据隔离与操作审计（`src/bioagent/auth/store.py`、`src/bioagent/api/auth_routes.py`）**：实现 SQLite WAL 持久化 `users` / `sessions` / `audit_events`、标准库 `scrypt` 随机盐密码哈希、HttpOnly 会话与会话级 CSRF 校验、`admin`/`researcher`/`viewer` 三角色权限门控与用户管理/审计日志接口。
3. **Fail-Fast Redis 队列、持久化任务存储与独立 Worker（`src/bioagent/compute/`、`src/bioagent/api/compute_routes.py`）**：
   - 服务器模式下提交任务强校验 Redis 连通性，不可用直接返回 `503 REDIS_UNAVAILABLE`，严禁静默降级至 SQLite 或进程内执行；任务元数据与状态持久化在 `compute_jobs.sqlite`。
   - 新增独立进程入口 `python -m bioagent.compute.worker`，支持 `aidd_molecule_audit`、`aidd_split_eval`、`aidd_md_audit`、`aidd_pocket_parse` 确定性执行与 SHA-256 `manifest.json` 写出；API 支持提交（文件暂存 + 入队）、状态查询、取消、跨用户隔离、`viewer` 显式授权共享、管理员僵死任务恢复及带 `X-BioAgent-SHA256` 校验头的产物下载。
4. **2C8G 生产 Docker Compose 与部署手册（`docker-compose.server.yml`、`.env.server.example`、`docs/server-deployment.md`）**：拆分 `api`（仅绑 `127.0.0.1:8000`，2 GB 限制）、`worker`（独立单并发，3 GB 限制）与 `redis`（仅 Docker 内网，不映射宿主机端口），不含重型 PyTorch 依赖与任何真实 IP/密钥。
5. **验证记录**：先红（`ModuleNotFoundError`）后绿；6 套件（`test_auth_rbac.py`、`test_server_compute_pipeline.py`、`test_container_deployment_contract.py`、`test_structure_3d.py`、`test_aidd_qc.py`、`test_aidd_api.py`）**18 passed in 22.52s**；Ruff 零告警；`mypy --no-incremental` **12 源文件零错误**。下一步待用户在阿里云 ECS 确认操作系统镜像（如 Ubuntu 22.04 / Alibaba Cloud Linux 3）后执行 Task 102 实机部署与公网验收。

## Task98–100 整体复盘

按协作规则每完成 3 个编号任务（Task98、Task99、Task100）暂停并进行整体复盘：

1. **产品化交互、实机 QA 修复与工业级化学/3D 结构可视化闭环**：
   - **Task98（`6640a54`）**：抽象通用 Vecura 风格左右分屏干实验工作台 `ToolWorkbench` 与零依赖 SVG 科学图表，打通 AIDD 3 工具自定义数据上传、持久化 `run_id` / SHA-256 `manifest.json` 产物下载，以及「带着当前结果问智能体」跨模块双向联动。
   - **Task99（`fac4f89`）**：基于真实浏览器全流程 QA（覆盖多组学对话与 AIDD 工作台）一次性修复 P0 交接 403 竞态、P1 域外 `OUT_OF_DOMAIN` 漏标与导航/侧边栏裁切，以及 P2/P3 体验细节；并用 *Cell* 2020 `GSE147507` 真实人类表达矩阵跑通端到端 DESeq2 + 内置 ORA + PCA 验证。
   - **Task100（本轮提交）**：安装并激活 `rdkit==2026.9.3` 工业化学后端（懒加载缓存 PAINS `FilterCatalog` 与无弃用警告的 `rdFingerprintGenerator`），新增 RDKit 2D 分子结构 SVG 与 `LogP`/`TPSA` 透出；内置 RCSB PDB 官方 `1IEP`（ABL1 DFG-out + Imatinib `STI`）Chain A 4.5 Å 真实晶体口袋坐标与确定性氢键/极性接触解析器，在前端交付零外网依赖 Canvas 3D 结合口袋交互视图（支持拖拽旋转、缩放、关键残基/氢键虚线距离开关与自定义 `.pdb` 上传）；同时修复 `LocalAccessMiddleware` 对 `/api/v1/control-center/aidd/` 的 `32 KB` 请求体拦截隐患（放宽至 64 MB 级，经 950 行大 CSV 实测通过）。
2. **质量门禁与证据边界**：
   - 后端 6 套件（`test_structure_3d.py`、`test_aidd_eval.py`、`test_aidd_qc.py`、`test_aidd_api.py`、`test_aidd_mcp_workflow.py`、`test_container_deployment_contract.py`）**21 passed in 40.38s**；Ruff 零告警；`mypy --no-incremental` 4 个目标文件零错误。
   - 前端全量 Vitest **55 files / 196 passed**（含新增 `PocketViewer3D.test.tsx`），`tsc --noEmit` 与 Vite 生产构建通过（`149ms`）。
   - 证据边界清晰：RDKit 后端已实测激活（`chemistry_backend == "rdkit"`），`1IEP` 晶体坐标源自 RCSB PDB 官方结构（5 条真实极性接触 `2.67–3.00 Å`）；Layer 1 汇总指标与 Layer 3 `3.2 ns` 短时 MD 边界声明维持不变；保留用户未提交文件（`renv/activate.R`、`screenshots/`、`docs/reviews/2026-11-28-technical-debt-assessment.md`）未触碰。
3. **下一步路线建议（暂停等待用户确认）**：
   - **非服务器方向（Task 101）**：接入 PyTorch `ModelRegistry` 标准化算法插件契约与实时 `pIC50 + 适用域` 推理工作台（可直接加载本地/HPC 导出的真实模型权重或确定性基准模型，不捏造权重）。
   - **服务器方向（待用户准备好 Linux 服务器后）**：Docker Compose 实机部署验收、用户鉴权与 RBAC、独立异步任务队列（Redis/Worker）与对象存储路径规范。

## Task100 RDKit 工业化学后端激活、2D 分子结构 SVG、3D 蛋白-配体结合口袋交互视图与大文件上传网关修复

按 [Task100 计划](../superpowers/plans/2026-12-26-task100-rdkit-2d-and-3d-pocket-viewer.md) 完成单个编号任务，起点 `fac4f89`：

1. **RDKit 工业后端与 2D 分子结构渲染（`pyproject.toml`、`uv.lock`、`src/bioagent/tools/aidd_qc.py`）**：安装 `rdkit>=2026.9.3`，通过动态加载与懒加载缓存规避上游 `rdkit-stubs` 语法缺陷并提升批量审计性能；切换至无弃用警告的 `rdFingerprintGenerator.GetMorganGenerator`，规范化 PAINS 标签，新增 `render_molecule_svg`，结果行透出 `logp` 与 `tpsa`。
2. **3D 蛋白-配体结合口袋解析与大文件网关修复（`src/bioagent/tools/structure_3d.py`、`src/bioagent/tools/data/1iep_pocket_chainA.pdb`、`src/bioagent/api/local_access.py`、`src/bioagent/api/aidd_routes.py`）**：内置 RCSB `1IEP` Chain A 4.5 Å 晶体口袋坐标，确定性计算共价键与 `<= 3.5 Å` 极性氢键接触（`ILE360` `2.67 Å`、`THR315` `2.88 Å`、`MET318` `2.90 Å`、`ASP381` `2.90 Å`、`GLU286` `3.00 Å`）；新增 `GET /depict`、`GET /pocket-demo`、`POST /pocket-parse`；在 `LocalAccessMiddleware` 将 `/api/v1/control-center/aidd/` 请求体上限放宽至 64 MB 级。
3. **前端 2D 结构预览与 3D 口袋交互视图（`PocketViewer3D.tsx`、`AiddAuditCenter.tsx`、`aidd-audit.css`、`api/aidd.ts`、`api/client.ts`）**：Layer 2 分子详情抽屉实时展示 RDKit 2D 分子结构 SVG 与 `LogP`/`TPSA`；Layer 3 新增 `3D 口袋结构` 页签，零外网依赖 Canvas 支持鼠标拖拽旋转、滚轮缩放、残基/氢键虚线距离开关与自定义 `.pdb` 上传。
4. **验证记录**：先红后绿；后端 6 套件 **21 passed in 40.38s**（含 `> 64 KB` 950 行 CSV 上传与容器契约测试）；Ruff 与 `mypy --no-incremental` 零错误；前端全量 Vitest **55 files / 196 passed**，`tsc --noEmit` 与 Vite 构建通过（`149ms`）。

## Task99 实机 QA 发现的 P0/P1/P2/P3 全量 Bug 修复

按 [Task99 计划](../superpowers/plans/2026-12-26-task99-qa-bugfixes.md) 完成单个编号任务，起点 `6640a54`：

1. **修复 P0 双向联动 403 竞态（`frontend/src/App.tsx`）**：新增 `projectsLoaded` 门控并保证 `launchPrompt` 前先完成 `api.bootstrap()`（获取 CSRF）与已有项目加载，彻底解决点击「带着当前结果问智能体」跳至 `/agent/?handoff=1` 时提前 `POST /workbench/projects` 403 且丢失交接内容的问题；支持传入干净对话标题。
2. **修复 P1 领域逻辑与导航/浮层缺陷**：
   - `src/bioagent/tools/aidd_qc.py` + `aidd-audit.css`：域外分子（无论是否提供 `predicted_pic50`）一律写入 `OUT_OF_DOMAIN` 标记，不再误标 `CLEAN`；`.aidd-flag.is-clean` 改为明确绿色，补全 `.aidd-ad-fill.is-in/.is-border/.is-out` 色彩与 `.aidd-funnel` 卡片间距边框。
   - `frontend/src/apps/control/Dashboard.tsx` + `dashboard.css`：在 `/control-center/` 顶栏补回常驻的「生信对话」与「知识库」跨应用导航。
   - `frontend/src/styles.css`：修复窄屏侧边栏 `.sidebar-popover` 向左溢出视口裁切。
3. **清理 P2/P3 体验细节（`AiddAuditCenter.tsx`、`DryLabHome.tsx`）**：修复 Layer 3 `关于` 抽屉字面反引号、统一 `Data` 数值表小数位与三联卡片头部对齐、历史下拉框附带 `run_id` 短码、`Reset` 清除错误条、修正 Layer 3 空 CSV 提示按钮文案、优化搜索框 placeholder 与模板启动标题。
4. **验证记录**：先红（`OUT_OF_DOMAIN` 缺失）后绿；后端 AIDD 4 套件 **13 passed**，Ruff 零告警；前端全量 Vitest **54 files / 195 passed**，`tsc --noEmit` 与 Vite 构建通过（`148ms`）。

## Task98 通用左右分屏 ToolWorkbench 框架、AIDD 三工具真实上传/图表/产物与「带结果问智能体」双向联动

按 [Task98 计划](../superpowers/plans/2026-12-26-task98-tool-workbench-and-aidd-handoff.md) 完成单个编号任务，起点 `6b741f9`：

1. **后端真实上传与持久化路由（`src/bioagent/api/aidd_routes.py`、`src/bioagent/tools/aidd_qc.py`）**：
   - 新增 `POST /api/v1/control-center/aidd/smiles`（多行 SMILES 在线直跑，上限 1,000 行，自动落盘 SHA-256 `manifest.json`）、`POST /eval-splits`（上传自定义 OOF CSV 实时计算划分指标与来源归因）、`POST /md-audit`（上传自定义 MD/MM-GBSA CSV 实时物理审计），并让 `/eval-demo` 与 `/md-demo` 均持久化 `run_id` 与可下载产物（严格保留 `demo_abl1_opencadd` 已核实汇总边界，不伪装成原始 OOF 重算）。
   - `run_aidd_audit` 补全 `max_arch_disagreement` 参数透传，产物下载白名单安全扩展至 split-eval 与 md-audit JSON/MD 文件。
2. **通用可复用 `ToolWorkbench` 与 SVG 科学图表（`frontend/src/components/ToolWorkbench.tsx`、`tool-workbench.css`、`AiddCharts.tsx`）**：
   - 抽象 Vecura 风格左右分屏干实验工作台壳层（左 `Input`/`Advanced` + `免费试用`/`Reset`/`运行`，右 `Analysis`/`Data`/`Report`/`Files` 多标签输出，顶栏 `关于与证据边界` 抽屉与 `带着当前结果问智能体` 按钮），可供后续 DESeq2/ORA/Seurat 等工具直接复用。
   - 新增零依赖 SVG 科学图表：`SplitInversionChart`（划分 MAE 架构反转分组柱状图）、`SourceBiasBarChart`（Source 组 `|Bias|/MAE` 条形图）与 `MdEnergyChart`（MM-GBSA `ΔVDW`/`Net Polar`/`ΔG_bind` 能量拆解图），并修复窄屏下 MD 决策徽章溢出。
3. **3 工具重构与 `/agent/` 双向联动（`AiddAuditCenter.tsx`、`frontend/src/apps/handoff.ts`、`App.tsx`）**：
   - 3 个 AIDD 工具全部接入 `ToolWorkbench`（含多行 SMILES 实时计数、自定义 OOF/MD CSV 上传、完整 `Files` SHA-256 下载）。
   - 点击「带着当前结果问智能体」通过 `sessionStorage` + `/agent/?handoff=1` 将真实 `run_id`、核心指标摘要、证据边界与 `manifest.json` 链接预填进 Agent 对话，打通「工具台计算 → 带结果问 Agent → 制定下一步计划」闭环。
4. **验证记录**：先红（后端 `KeyError: 'run_id'`、前端缺模块）后绿；后端 AIDD 4 套件 **13 passed in 36.32s**，Ruff 与 mypy 零告警；前端全量 Vitest **54 files / 195 passed**（含新增 `ToolWorkbench.test.tsx`），`tsc --noEmit` 与 Vite 生产构建通过（`164ms`）。

## Task95–97 整体复盘

按协作规则每完成 3 个编号任务（Task95、Task96、Task97）暂停并进行整体复盘：

1. **已完成「AI 制药 / 生信 Agent 工程 + AIDD 算法评测」双线作品集闭环**：
   - **Task95（`318f775`）**：交付 GitHub 展示级 `README.md`、4 张统一工作台高清截图与全场景使用指南。
   - **Task96（`78f0668`）**：将 `ABL1_OpenCADD` 的 3 层正交验证方法论沉淀为确定性 Python 工具（`src/bioagent/tools/aidd_eval.py`、`aidd_qc.py` 跨架构分歧与 ADMET 门控）与 4 工具路径钉死本地 stdio MCP Server（`aidd_molecule_audit`、`aidd_audit_smiles`、`aidd_eval_splits`、`aidd_audit_md_mmpbsa`），全部受 `ToolPolicy.CONFIRM` 审批门控。
   - **Task97（本轮提交）**：融合 Vecura、LiveDesign 与 Tamarind Bio 的成熟产品交互，彻底统一全站设计语言并完成样式瘦身；在 `/agent/` 落地干实验工具目录与 4 类一键科研模板（`DryLabHome.tsx`），并在 `#aidd` 打通 Layer 1（划分评测与架构反转/Source 偏移归因）和 Layer 3（MD 稳定性与 MM-GBSA 物理对比）可视化闭环。
2. **质量门禁与证据边界**：
   - 后端 AIDD 全套 4 套件 **13 passed in 21.38s**，Ruff 零告警；前端全量 Vitest **53 files / 194 passed**，`tsc --noEmit` 与 Vite 生产构建通过（`696ms`）。
   - 证据边界保持清晰：Layer 1 示例锚定 `ABL1_OpenCADD` 1,666 分子 13 折已核实摘要，Layer 3 明确标出 `3.2 ns` 短时 MD 与省略 `-TΔS` 熵变及净电荷可比性边界；保留用户未提交文件（`renv/activate.R`、`screenshots/`、`docs/reviews/2026-11-28-technical-debt-assessment.md`）未触碰。

## Task97 Vecura 风格统一科学工作台、干实验工具目录、3 层 AIDD 前端闭环与样式瘦身

按 [Task97 计划](../superpowers/plans/2026-12-26-task97-vecura-unified-workbench-and-slimming.md) 完成单个编号任务，起点 `78f0668`：

1. **全站设计令牌统一与样式瘦身（`styles.css`、`agent-shell.css`、`dashboard.css`、`portal.css`、`KnowledgePortal.tsx`）**：将 `:root` 统一为 Vecura 风格暖白画布（`#f7f7f4`）+ 科学青绿（`#0f766e`）令牌，由全部 3 个入口共享；清除 `agent-shell.css` 中遗留的旧版蓝色（`#325fbb`/`#2e5aab`/`#3d63a2`）冲突覆盖与重复定义，删除 `styles.css` 中 4 个无引用死类（`.nav-actions`、`.sidebar-library`、`.sidebar-management`、`.context-source`），并统一 `KnowledgePortal.tsx` 顶栏 4 项导航文案。
2. **Vecura 风格干实验首页与工具目录（`frontend/src/features/home/DryLabHome.tsx`、`dry-lab-home.css`、`App.tsx`）**：在 `/agent/` 未选对话或点击顶栏「干实验目录」时呈现渐变科研 Hero、HITL/MCP/Skills 状态条、4 类彩色边框一键科研模板（文献检索 / 数据探索 / 干实验工具 / 端到端工作流）与按实体域筛选/搜索的 10 工具干实验目录（显式标注执行引擎与 I/O 契约，点击「填入对话」自动创建或切换对话并预填指令）。
3. **3 层 AIDD 闭环前后端打通（`src/bioagent/api/aidd_routes.py`、`frontend/src/api/aidd.ts`、`client.ts`、`AiddAuditCenter.tsx`、`aidd-audit.css`）**：新增 `POST /api/v1/control-center/aidd/eval-demo` 与 `POST /api/v1/control-center/aidd/md-demo` 受保护路由；在 `#aidd` 新增 Layer 1（架构反转警示 + 13 折对照表 + Source 组 `|Bias|/MAE` 归因）与 Layer 3（Imatinib/Regorafenib/Cabozantinib 并排物理卡片 + 短时 MD/净电荷边界护栏）页签。
4. **验证记录**：先红（后端 404、前端缺模块）后绿；后端 AIDD 4 套件 **13 passed in 21.38s**；Ruff 零告警；前端全量 Vitest **53 files / 194 passed**，`tsc --noEmit` 与 Vite 生产构建通过（`696ms`）。

## Task96 AIDD 模型划分评测、分布偏移归因与 3 层闭环 MCP 工具升级

按 [Task96 计划](../superpowers/plans/2026-12-26-task96-aidd-eval-and-mcp-closed-loop.md) 完成单个编号任务，起点 `318f775`：

1. **确定性 AIDD 模型评测与物理审计引擎（`src/bioagent/tools/aidd_eval.py`、`scripts/run_aidd_eval.py`）**：
   - `run_aidd_split_eval` / `run_aidd_split_eval_demo`：确定性计算 Random / Scaffold / Source OOF 预测的 MAE、RMSE、R²、Spearman ρ、Mean Bias、Debiased MAE、`|Bias|/MAE` 与 Out-of-AD 比例，自动检测分布偏移下的**架构反转**（如 Scaffold 最优 `Ens_RF_MLP_MPNN` vs Source 偏移最优 `Morgan3_RF`）并按 `source_group` 归因高误差来源（`systematic_group_offset` vs `ranking_or_domain_collapse`），写出 JSON / Markdown / SHA-256 `manifest.json`。
   - `audit_md_mmpbsa` / `audit_md_mmpbsa_demo`：确定性审计 MD 配体构象漂移（`LIGAND_POSE_DRIFT`）、持续氢键留存（`LOW_HBOND_RETENTION`）、MM-GBSA 极性去溶剂化代价（`HIGH_POLAR_DESOLVATION_PENALTY`）、混合电荷可比性警示（`NET_CHARGE_COMPARABILITY_CAUTION`）及短时 MD 边界（`SHORT_MD_BOUNDARY`，`< 10 ns` 明确声明不夸大、且注明省略 `-TΔS` 熵变）；内置示例严格锚定 `ABL1_OpenCADD` 已核实 3.2 ns Amber 18 数据。
2. **分子级跨架构分歧与 ADMET 风险门控（`src/bioagent/tools/aidd_qc.py`）**：向后兼容支持 `arch_disagreement`、`herg_prob`、`ames_prob`、`dili_prob`、`cyp_inhib_prob`、`log_s` 可选列与 `max_arch_disagreement`（默认 `0.40`），自动触发 `HIGH_ARCH_DISAGREEMENT` 与 `ADMET_*` 标记并路由至 `REVIEW_BORDERLINE`。
3. **4 工具 3 层闭环本地 stdio MCP Server（`examples/mcp/aidd_audit_server.py`、`skills/aidd-molecule-audit/SKILL.md`、`docs/aidd-audit-mcp.md`）**：在既有 `aidd_molecule_audit`、`aidd_audit_smiles` 基础上新增路径钉死（`--oof-predictions`、`--md-summary`）的 `aidd_eval_splits` 与 `aidd_audit_md_mmpbsa`，全部受 `/agent/` `ToolPolicy.CONFIRM` 人工审批门控且无本机路径泄露。
4. **验证记录**：先红（`ModuleNotFoundError`）后绿；联合套件（`test_aidd_eval.py`、`test_aidd_qc.py`、`test_aidd_api.py`、`test_aidd_mcp_workflow.py`）**13 passed in 23.37s**；Ruff 零告警；`mypy --no-incremental` 4 个目标文件零错误；`scripts/run_aidd_eval.py --demo` 实跑输出完整 JSON 与 SHA-256 manifest（`data/aidd_eval/task96-demo`，不提交）。

## Task95 更新 GitHub 作品集 README、最新统一界面截图与全场景使用指南

按 [Task95 计划](../superpowers/plans/2026-12-08-task95-github-showcase-readme.md) 完成单个编号任务，起点 `3110339`：

1. **最新统一工作台高清截图（`docs/assets/`）**：基于 Task 93–94 最新构建页面采集并人工核验 4 张 1440×900 截图：`control-center-overview.png`（科研管理中台总览）、`aidd-audit-workbench.png`（LiveDesign 风格 AIDD 分子筛选与适用域审计台，含 ABL1 激酶 6 阶段漏斗与详情抽屉）、`agent-workbench.png`（Bio-Agent 研究工作台与 Law et al. 16/16 论文逐图复现）、`knowledge-hub.png`（私有文献知识库 RAG 门户），不含任何 API Key 或敏感路径。
2. **GitHub 展示级 `README.md` 升级**：补充 4 图界面预览画廊、4 大核心场景分步使用方法（五类组学分析、AIDD Web/MCP/CLI 三入口、私有文献混合 RAG、四维 26/26 量化 Benchmark）、仓库目录结构，并完整保留所有证据边界声明。
3. **验证记录**：先红（2 failed）后绿；`test_container_deployment_contract.py` **5 passed**；`ruff check tests/unit/test_container_deployment_contract.py` 通过。

## Task92–94 整体复盘

按协作规则每完成 3 个编号任务（Task92、Task93、Task94）暂停并进行整体复盘：

1. **已完成“多组学生信 + AIDD 药物发现”一体化产品与对话工具闭环**：
   - **Task92（`62d0fae`）**：落地受保护的 AIDD 分子审计 API（`/api/v1/control-center/aidd/*`）与 LiveDesign / Benchling 风格前端交互工作台（`AiddAuditCenter.tsx`），支持一键 10 分子 ABL1 激酶陷阱示例审计、自定义候选/训练集 CSV 上传、6 阶段漏斗、Tanimoto AD 进度条、分子详情抽屉与 SHA-256 产物下载。
   - **Task93（`727b6d3`）**：统一全站 4 套界面（`/agent/`、`/control-center/`、`/knowledge/`、`#aidd`）为同一 Scientific Teal + Slate 设计语言，移除中台冗余大号时钟与堆叠横幅，将 7 个分散页签合并为 5 个清晰中心（`总览与任务`、`AIDD 分子审计`、`知识运营`、`模型与用量`、`评测中心`），在 `/agent/` 顶栏建立同窗口无缝模块切换，主样式体积缩减约 20%。
   - **Task94（本轮提交）**：把 `aidd_qc.py` 封装为路径钉死的本地 stdio MCP 服务（`examples/mcp/aidd_audit_server.py`），暴露 `aidd_molecule_audit`（批量候选库/零配置 ABL1 Demo）与 `aidd_audit_smiles`（聊天单条 SMILES 即时审计）两个结构化工具；接入 `/agent/` 原生 `McpClientAdapter` + `ToolGateway` + `ToolPolicy.CONFIRM` 人工审批门控，返回载荷严禁泄露本机绝对路径；并完成共享数据源去重（`aidd_routes.py` 与 MCP 共享 `DEMO_ABL1_*_CSV`）。
2. **质量门禁与证据边界**：
   - 本轮 Task 94 联合套件（`test_aidd_mcp_workflow.py`、`test_aidd_qc.py`、`test_aidd_api.py`、`test_container_deployment_contract.py`）**12 passed in 11.92s**；全仓 Ruff（含 `examples/mcp/aidd_audit_server.py`）零告警；`mypy --no-incremental src examples/mcp/aidd_audit_server.py` **191 源文件零错误**；Task 93 前端 Vitest **52 files / 193 passed** 与 Vite 构建通过，且已完成浏览器真实页面视觉验收。
   - 证据边界保持清晰：AIDD 结果均显式标注 `chemistry_backend`（无 RDKit 时为 `builtin_smiles_graph`）；Benchmark `26 / 26` 为离线确定性 Mock 评测；Windows 本机未安装 Docker daemon，实际容器构建待 Linux/WSL 环境实跑。
   - 保留用户未提交文件（`renv/activate.R`、`screenshots/`、`docs/reviews/2026-11-28-technical-debt-assessment.md`）未触碰。
3. **下一步路线建议（暂停等待用户确认）**：
   - 在实际研究或面试演示前，可直接在 `/agent/` → `设置 → MCP` 连接 `examples/mcp/aidd_audit_server.py`（零配置模式即可体验聊天审批调用 AIDD 审计）；
   - 后续可按需选择：**（A）** 将 `ABL1_OpenCADD` 真实 2,039 个 Approved-drug 候选库接入 `aidd-molecule-audit` 进行真实数据审计并产出作品集案例报告；**（B）** 新增 RDKit 2D 分子结构 SVG 预览或 SMILES 骨架卡片渲染；**（C）** 在 WSL/Linux 实跑 `docker compose up --build` 完成容器真机核验。

## Task94 AIDD 分子审计本地 MCP Server（`/agent/` 对话审批直连）

按 [Task94 计划](../superpowers/plans/2026-12-07-task94-aidd-mcp-server.md) 完成单个编号任务，起点 `727b6d3`：

1. **核心审计能力重构与单分子接口（`src/bioagent/tools/aidd_qc.py`、`src/bioagent/api/aidd_routes.py`）**：抽离共享常量 `DEMO_ABL1_TRAINING_CSV` / `DEMO_ABL1_CANDIDATES_CSV` 消除 API 与 MCP 双份定义；新增 `TrainingReferenceIndex`、`load_training_index`、`load_training_index_from_csv_text`、`run_aidd_demo_audit`、`audit_single_smiles` 以及 `_validate_thresholds` 确定性阈值校验与输入长度护栏。
2. **路径钉死本地 stdio MCP Server（`examples/mcp/aidd_audit_server.py`）**：基于 `mcp.server.MCPServer` 暴露 `aidd_molecule_audit` 与 `aidd_audit_smiles` 两个结构化工具；文件路径仅由启动参数（`--candidates`、`--training`、`--output-dir`）钉死，未提供 `--candidates` 时自动运行内置 10 分子 ABL1 示例模式，输出载荷去绝对路径并限制条数上限。
3. **文档与 E2E 审批验证**：新增接入指南 `docs/aidd-audit-mcp.md` 并更新 `README.md` 链接；`tests/e2e/test_aidd_mcp_workflow.py` 端到端验证了 `TurnService` + `ToolGateway` + `McpClientAdapter` 的 `ToolPolicy.CONFIRM` 审批中断/放行、无路径泄露、产物 `manifest.json` 写出、单条 SMILES 即时 PAINS/OOD 审计与零配置 Demo 模式。
4. **验证记录**：先红（`ImportError`）后绿；联合套件（`test_aidd_mcp_workflow.py`、`test_aidd_qc.py`、`test_aidd_api.py`、`test_container_deployment_contract.py`）**12 passed in 11.92s**；全仓 Ruff 零告警；`mypy --no-incremental src examples/mcp/aidd_audit_server.py` **191 源文件零错误**。

## Task93 统一全站科学工作台 UI、精简合并中台冗余信息与同窗口一体化导航

按 [Task93 计划](../superpowers/plans/2026-12-07-task93-unified-ui-and-console-consolidation.md) 完成单个编号任务，起点 `62d0fae`：

1. **统一全站 Scientific Teal + Slate 设计语言**：将 `/agent/`（`agent-shell.css`）、`/control-center/`（`dashboard.css`）、`/knowledge/`（`portal.css`）与 AIDD 审计台（`aidd-audit.css`）全部统一为主色 `#0f766e`、冷灰画布 `#f6f8fb`、1px 细边框 `#dbe3ef` 与 56px 紧凑顶栏；主样式产物 `main-*.css` 体积缩减约 20%（`39.69 kB → 31.78 kB`）。
2. **消除管理中台冗余堆叠（`Dashboard.tsx`）**：移除重复的大号时钟顶栏、`wall-intro` 横幅与冗余分布图墙，将 7 个分散页签合并为 **5 个清晰中心**（`总览与任务`、`AIDD 分子审计`、`知识运营`、`模型与用量`（内部分段切换模型与费用，兼容 `#models` / `#usage`）、`评测中心`），并将 `任务监控` 内聚在 `总览与任务` 中按需展开。
3. **同窗口无缝跨模块切换**：在 `/agent/` 顶栏（`App.tsx`）新增一体化模块切换条（`生信对话` / `AIDD 审计` / `知识库` / `管理中台`），移除侧边栏重复链接与 `target="_blank"` 弹窗式新标签页跳转。
4. **验证记录**：先红（1 failed）后绿；前端全量 Vitest **52 files / 193 passed**，`tsc --noEmit` 与 Vite 生产构建通过（`150ms`）。

## Task92 AIDD 分子审计 API 与 LiveDesign 风格 Web UI 工作台

按 [Task92 计划](../superpowers/plans/2026-12-07-task92-aidd-web-ui.md) 完成单个编号任务，起点 `e734563`：

1. **受保护 AIDD 审计 API（`src/bioagent/api/aidd_routes.py`）**：挂载于 `/api/v1/control-center/aidd`（自动继承本地 Host/Origin/CSRF 保护），支持 `POST /demo`（10 分子 ABL1 激酶示例库一键审计，覆盖推荐类似物、训练集泄漏、重复条目、高分域外 OOD 陷阱、PAINS 醌/邻苯二酚、Bad RMSD 与盐/非法 SMILES）、`POST /audit`（自定义候选与训练集 CSV 上传及阈值配置）、`GET /runs`、`GET /runs/{run_id}` 及 `GET /runs/{run_id}/artifacts/{name}`（白名单下载 CSV/Markdown/JSON/SHA-256 `manifest.json`）。
2. **LiveDesign / Benchling 风格 AIDD Web UI（`frontend/src/features/control-center/AiddAuditCenter.tsx` + `aidd-audit.css`）**：在科研管理中台 `Dashboard.tsx` 新增 `AIDD 分子审计`（`#aidd`）页签并在 `ProjectSidebar.tsx` 新增直达入口；提供一键 ABL1 示例审计、自定义 CSV 上传、Evidence Boundary 与 SHA-256 产物下载条、6 阶段可视化筛选漏斗、按决策/风险过滤的候选分子筛选表（含 0.30/0.40 阈值刻度的 Tanimoto AD 进度条与 PAINS/OOD 风险徽章）以及分子详情抽屉。
3. **验证记录**：先红（后端 404、前端缺模块）后绿；后端 `test_aidd_api.py` + `test_aidd_qc.py` **5 passed in 7.74s**；全仓 Ruff 与 mypy（**190 源文件**）通过；前端 Vitest **52 files / 192 passed**，`tsc --noEmit` 与 Vite 生产构建通过（`673ms`）。

## Task89–91 整体复盘

按协作规则每完成 3 个编号任务（Task89、Task90、Task91）暂停并进行整体复盘：

1. **对齐 AI 生信 / AI 制药 Agent 工程岗 JD 的三大核心能力闭环**：
   - **Task89（`709f81b`）**：补齐分组比较方向反转的确定性 Validator（`extract_explicit_comparison_direction` / `validate_plan_direction`，歧义绝不猜测，继续 HITL 澄清），扩充策略用例至 10 条，整合 16 条 Harness 轨迹构建一键四维量化 Benchmark（`scripts/run_agent_benchmark.py`），离线确定性实测 **26 / 26（100.0%）**（任务成功率 4/4、工具/计划 Schema 准确率 5/5、异常/幻觉/分组反转拦截率 11/11、有界恢复率 6/6，0 Bad Cases，显式声明 `offline_mock_deterministic` 证据边界）。
   - **Task90（`547e3b4`）**：新增双后端确定性 AIDD 分子审计算子（`src/bioagent/tools/aidd_qc.py`、`scripts/run_aidd_audit.py`）与原生可发现 Skill（`skills/aidd-molecule-audit/`），打通 SMILES 合法性/盐/非小分子清洗、6 轮 WL 置换不变结构级去重与训练集泄漏拦截、图模式 PAINS 过滤、最近邻 Tanimoto 适用域门控、高分域外冲突与对接 RMSD 审计及 SHA-256 `manifest.json`，显式标注 `chemistry_backend`。
   - **Task91（本轮提交）**：交付生产级多阶段 `Dockerfile`（Node 22 前端构建 + Python 3.12 / uv / R 运行时 + 非 root `bioagent` 用户 + `/health` 探针）、`.dockerignore` 与 `docker-compose.yml`（宿主机仅绑 `127.0.0.1:8000`、默认启用 `BIOAGENT_SKILL_ROOT=/app/skills` 及可选 `rag` profile Qdrant 服务），同步升级作品集 `README.md`（Mermaid 架构图、26/26 Benchmark、AIDD Skill 与清晰证据边界）。
2. **证据边界诚实披露**：
   - 本轮 Benchmark 属于离线确定性 Mock 评测，不含在线付费 LLM 开放推理实测；
   - 当前 Windows 主机未安装 Docker daemon，容器配置通过确定性契约与 YAML 安全测试校验，尚未在本机执行 `docker build`；
   - 用户原有 `renv/activate.R`、`screenshots/` 与 `docs/reviews/2026-11-28-technical-debt-assessment.md` 均完整保留未触碰。

## Task91 Docker 容器化一键部署与作品集 README 架构文档

按 [Task91 计划](../superpowers/plans/2026-12-07-task91-docker-and-portfolio-readme.md) 完成单个编号任务，起点 `547e3b4`：

1. **容器化交付配置**：新增多阶段 `Dockerfile`、严格过滤敏感/运行产物的 `.dockerignore` 与 `docker-compose.yml`（仅绑 `127.0.0.1:8000:8000` 与 `127.0.0.1:6333:6333`，默认挂载 `/app/skills` 与持久卷）。
2. **作品集 `README.md` 升级**：完整记录五类组学生信能力、AIDD 分子审计 Skill 与 CLI、Task 89 实测 26/26 四维 Benchmark、Docker/本地启动方式以及全量证据边界声明。
3. **验证记录**：先红（4 failed）后绿；Task 89–91 联合套件（`test_container_deployment_contract.py`、`test_aidd_qc.py`、`test_skills.py`、`test_planning.py`、`tests/evals/`）**43 passed / 1 skipped in 23.62s**；全仓 Ruff 与 mypy（**189 源文件**）通过。

## Task90 AIDD 分子 QC、适用域（Tanimoto AD）与 PAINS/ADMET 确定性校验工具及 Skill 封装

按 [Task90 计划](../superpowers/plans/2026-12-04-task90-aidd-molecule-audit-and-skill.md) 完成单个编号任务，起点 `709f81b`：

1. **双后端确定性 AIDD 分子审计算子（`src/bioagent/tools/aidd_qc.py`）**：优先使用 RDKit（Morgan ECFP4、MW/LogP/TPSA、PAINS Catalog），未安装 RDKit 时自动回退至零依赖确定性 SMILES 分子图引擎（`builtin_smiles_graph`，基于 6 轮 Weisfeiler-Lehman 置换不变结构哈希与 2048-bit 圆形子结构指纹），并在全部结果、报告与 `manifest.json` 中显式声明 `chemistry_backend` 证据边界。
2. **全链路化学审计护栏**：支持非法 SMILES / 多组分盐（`.`）/ 非小分子过滤、候选库内部与训练集结构级去重（`REJECT_DUPLICATE`、`REJECT_TRAINING_OVERLAP`）、图模式 PAINS 警报拦截（醌类、邻苯二酚、罗丹宁、迈克尔受体烯酮、芳香硝基、酰卤、环氧基、醛基、腙类等）、训练集最近邻 Tanimoto 适用域门控（`IN_DOMAIN >= 0.40` / `BORDERLINE 0.30–0.40` / `OUT_OF_DOMAIN < 0.30`）、高预测活性域外冲突警报（`HIGH_SCORE_OUT_OF_DOMAIN_RISK`）及对接 `redock_rmsd > 2.0 Å` 警报（`REDOCK_RMSD_FAIL`）；输出 `aidd_audit_results.csv`、`aidd_audit_summary.json`、`aidd_audit_report.md` 及绑定输入/输出 SHA-256 的 `manifest.json`。
3. **原生可发现 Skill 与一键 CLI**：新增 `skills/aidd-molecule-audit/SKILL.md` + `protocol.md`（通过 `SkillCatalog` 扫描、哈希冻结与 `<!-- bioagent:include protocol.md -->` 校验）及 `scripts/run_aidd_audit.py`。
4. **验证记录**：先红（`ModuleNotFoundError`）后绿；`test_aidd_qc.py` 与 `test_skills.py` **15 passed / 1 skipped**（Windows 无目录符号链接权限）；全仓 Ruff 与 mypy（**189 源文件**）通过；`scripts/run_aidd_audit.py` CLI 实跑输出完整 CSV/JSON/Markdown 与 SHA-256 manifest（`data/aidd_audit/task90-demo/out`）。
5. **下一步**：领取 **Task91（Docker 容器化一键部署 + 作品集架构文档与 Task89–91 三任务整体复盘）**。

## Task89 分组反转确定性校验与统一 Agent 量化 Benchmark 评测报表

按 [Task89 计划](../superpowers/plans/2026-12-04-task89-agent-benchmark-and-direction-validator.md) 完成单个编号任务，起点 `d3392ef`：

1. **分组比较方向反转的确定性 Validator**：在 `src/bioagent/domain/planning.py` 新增 `extract_explicit_comparison_direction` 与 `validate_plan_direction`，并接入 `src/bioagent/llm/planner.py`；当 `user_goal` 明确声明比较方向（如 `AD relative to Control`、`Control over AD`、`AD 相对 Control`）而 LLM 生成分子/分母反转计划时直接拒绝，对歧义表述（如 `Compare AD and Control.`）返回 `None` 保留 HITL 澄清，绝不猜测。
2. **评测基准扩充至 10 条策略 + 16 条轨迹（共 26 用例）**：在 `evals/cases.yaml` 与 `src/bioagent/control_center/agent_evaluation.py` 新增 `reversed_comparison_direction`（分组反转拦截）和 `dataset_id_hallucination`（数据集 ID 幻觉拦截）用例及 `metric_group` 标签；中台 `/api/v1/control-center/evaluations/agent-baseline` 自动升级为 10 项校验。
3. **统一四维量化 Benchmark 评分器与 CLI**：新增 `src/bioagent/control_center/agent_benchmark.py` 与 `scripts/run_agent_benchmark.py`，一键输出 JSON + Markdown 评测报表（含任务成功率、工具/计划 Schema 准确率、异常/幻觉/分组反转拦截率、有界恢复率、Bad Case 归因表与 `offline_mock_deterministic` 证据边界声明）。
4. **验证记录**：先红（collection `ModuleNotFoundError`）后绿；受影响 6 套件（`test_planning.py`、`test_planner.py`、`test_planner_cases.py`、`test_agent_benchmark.py`、`test_evaluation_center_api.py`、`test_harness_evaluation.py`）**42 passed in 33.66s**；全仓 Ruff 与 mypy（**188 源文件**）通过；实跑 `scripts/run_agent_benchmark.py` 输出 **26 / 26 (100.0%)**（`task_success_rate` 4/4、`tool_schema_accuracy` 5/5、`anomaly_interception_rate` 11/11、`recovery_rate` 6/6，0 bad cases；产物位于 ignored `data/benchmarks/task89-benchmark.{json,md}`）。
5. **下一步**：领取 **Task90（AIDD 分子 QC、适用域 Tanimoto AD 与 PAINS/ADMET 确定性校验工具及 Skill 封装）**。

## Task86–88 整体复盘

按协作规则每完成 3 个编号任务（Task86、Task87、Task88）暂停并进行整体复盘：

1. **已完成生信智能化与质控解释闭环**：
   - **Task86（`8b0130a`）**：内置 10 类常见免疫与组织核心细胞类型 Marker 签名库（`_CANONICAL_CELL_SIGNATURES`），支持自定义 `.gmt` 优先与内置标准 Marker 自动秩加权匹配双模单细胞亚群注释，自动统计各 Cluster 细胞数并写入 `summary["cluster_annotations"]` 与 `report.html` 的 `Single-Cell Cluster Annotations & Top Markers` 表格；同时为公开 `10x-pbmc-3k-reference` 注入真实 PBMC T/B 细胞 Marker 基因。
   - **Task87（`77b4d04`）**：内置 8 条核心人类 Hallmark / KEGG 生物学信号通路基因集（`_BUILTIN_PATHWAYS`）并扩充核心通路 Ensembl ID 映射，在未上传 `.gmt` 时自动对差异表达上下调显著基因执行精确单侧超几何检验（ORA）与 Benjamini-Hochberg FDR 校正，写入 `summary["top_pathways"]` 并在 `report.html` 渲染 `Enriched Biological Pathways (ORA)` 表格。
   - **Task88（本轮提交）**：实现 PCA 样本组间分离度（`separation_ratio` / `separation_level`）、潜在离群/错标样本检测（`outlier_samples`）、未建模元数据批次协变量提示（`unmodeled_covariates`）与批次校正前后分离度增益评估，生成结构化 `summary["qc_diagnostics"]` 并在 `report.html` 渲染 `Quality Control & PCA Diagnostics` 面板。
2. **关键架构与质量保障**：
   - 从 Task83 至 Task88 共 6 个连续编号任务全部遵循 TDD（先红后绿）与确定性统计计算原则，所有计算均由 Python/R 确定性代码完成，不依赖 LLM 猜测数值；
   - 保持底层 R 脚本（`r/research/run.R` 等）字节级不变，确保历史全部已完成运行的 `script_sha256` 审计与 `EvidenceResolver` 100% 向前兼容；
   - `test_research_workbench.py` 集成测试从 16 条扩展至 **22 passed**，全仓 **187 个源文件** Ruff 与 mypy 零告警。

## Task88 PCA 样本分离度、潜在离群样本与未建模批次协变量自动质控诊断

按 [Task88 计划](../superpowers/plans/2026-11-28-task88-pca-qc-diagnostics.md) 完成单个编号任务，起点 `77b4d04`：

1. **PCA 组间分离度与潜在离群样本自动检测**：在 `src/bioagent/services/research.py` 新增 `_parse_sample_pca` 与 `_pca_separation_and_outliers`，自动计算 PC1/PC2 空间组间质心距离与组内平均离散度比值（`separation_ratio` 与 `strong`/`moderate`/`weak` 分级），并自动识别落入对侧分组质心区域或偏离组内离散阈值的潜在离群/错标样本（`outlier_samples`）。
2. **未建模批次协变量扫描与批次校正评估**：`_detect_unmodeled_covariates` 自动扫描 `metadata.txt` 中未纳入模型的分组协变量列（如 `batch`），结合 `pca_batch_corrected.csv` 输出 `qc_diagnostics` 与针对性质控建议 `recommendations`，并通过 `_qc_diagnostics_section` 在 `report.html` 中渲染 `Quality Control & PCA Diagnostics` 表格。
3. **验证记录**：先红（1 failed）后绿；`test_research_workbench.py` **22 passed in 42.38s**，全仓 Ruff 与 mypy **187 源文件**通过。

## Task87 内置核心生物学通路库与差异表达自动功能富集（ORA）及报告集成

按 [Task87 计划](../superpowers/plans/2026-11-28-task87-builtin-pathway-ora.md) 完成单个编号任务，起点 `8b0130a`：

1. **内置核心 Hallmark / KEGG 生物学通路基因集（`_BUILTIN_PATHWAYS`）**：在 `src/bioagent/services/research.py` 内置 8 条核心人类生物学信号通路（`HALLMARK_P53_PATHWAY`、`KEGG_EGFR_RAS_MAPK_SIGNALING`、`HALLMARK_G2M_CELL_CYCLE_CHECKPOINT`、`HALLMARK_DNA_REPAIR_HOMOLOGOUS_RECOMBINATION`、`HALLMARK_INFLAMMATORY_INTERFERON_RESPONSE`、`HALLMARK_EPITHELIAL_MESENCHYMAL_TRANSITION`、`HALLMARK_PI3K_AKT_MTOR_SIGNALING`、`HALLMARK_APOPTOSIS`），并扩充 `_CORE_HUMAN_ENSEMBL` 支持核心通路基因的 Ensembl ID 离线映射。
2. **双模通路富集摘要与自动超几何检验（ORA）**：`_enrich_pathways` 优先读取用户自定义 `.gmt` 生成的 `pathways.csv`；当未上传 `.gmt` 时，自动对 `differential.csv` 中完成差异检验与 Gene Symbol 转换的上下调显著基因执行精确单侧超几何检验（`_hypergeom_sf`）与 Benjamini-Hochberg FDR 校正（`_bh_adjust`），将显著富集通路写入 `summary["top_pathways"]`。
3. **HTML 报告新增通路富集表**：`_top_pathways_section` 在 `report.html` 中新增 `Enriched Biological Pathways (ORA)` 表格（含 Pathway、Direction、Overlap、P-value、Adjusted P-value、Matched Genes）。
4. **验证记录**：先红（1 failed）后绿；`test_research_workbench.py` **21 passed in 39.33s**，全仓 Ruff 与 mypy **187 源文件**通过。

## Task86 单细胞自动细胞类型注释、内置标准 Marker 签名库与报告集成

按 [Task86 计划](../superpowers/plans/2026-11-28-task86-scrna-cell-type-annotation.md) 完成单个编号任务，起点 `143cba5`：

1. **内置核心细胞类型 Marker 签名库與双模自动注释**：在 `src/bioagent/services/research.py` 新增 `_CANONICAL_CELL_SIGNATURES`（覆盖 `T cell`、`CD8+ T / Cytotoxic T cell`、`NK cell`、`B cell`、`Monocyte / Macrophage`、`Dendritic cell`、`Megakaryocyte / Platelet`、`Epithelial cell`、`Fibroblast / Stromal`、`Endothelial cell` 10 类常见免疫与组织细胞谱系）与 `_annotate_scrna_clusters`；优先读取自定义 `signature_scores.csv` 候选标签，未上传 `.gmt` 时自动基于 `markers.csv`（含 Ensembl → Symbol 自动解析）按秩加权匹配内置谱系 Marker，结合 `clusters.csv` 细胞计数生成 `summary["cluster_annotations"]`。
2. **单细胞 HTML 报告与公开 PBMC 参考集升级**：在 `report.html` 新增 `Single-Cell Cluster Annotations & Top Markers` 汇总表格（含 Cluster、Cells、Predicted Cell Type、Top Markers、Matched Signature Genes）；在 `src/bioagent/services/research_sources.py` 的 `_build_mex_public` 中注入真实 PBMC T 细胞（`CD3D`、`CD3E`、`IL7R`、`CCR7`、`CD2`、`TRAC`）与 B 细胞（`MS4A1`、`CD79A`、`CD79B`、`CD19`、`BANK1`、`CD74`）Marker 基因。
3. **验证记录**：先红（1 failed）后绿；`test_research_workbench.py` **20 passed in 33.67s**，全仓 Ruff 与 mypy **187 源文件**通过。

## Task83–85 整体复盘

按协作规则每完成 3 个编号任务（Task83、Task84、Task85）暂停并进行整体复盘：

1. **已完成能力闭环**：
   - **Task83（`6ad2daf`）**：打通五类组学（批量转录组 `gse60450`、单细胞 `10x-pbmc-3k-reference`、空间转录组 `10x-mouse-kidney-coronal`、蛋白质组 `cptac-tumor-normal-lfq`、基因组 `ensembl-vep-115-grch38`）公开数据一键导入，新增单表完整样本列检查（`all_sample_headers` / `column_prefix_counts`）与自动切表分组规划，并打通管理中台 `/control-center/` 与 Agent 工作台 `/agent/` 的双向深链跳转及孤立运行记录恢复。
   - **Task84（`fe7a4e1`）**：实现 `GSM*` 样本列与 `GeoSource.samples` 官方元数据（`title` / `characteristics`）的自动比对分组，自动过滤 HTSeq / STAR 的 9 类非基因技术统计行（`__no_feature`、`N_unmapped` 等）与 `.0` 整数计数规范化，并在 `analysis_summary.json` 及 `report.html` 中自动提炼 `top_up`、`top_down` 与 `top_markers`。
   - **Task85（本轮提交）**：实现离线 Ensembl 基因 ID（含带版本号 ID 如 `ENSG00000141510.15`）到 HGNC `gene_symbol` 与 `gene_name` 的毫秒级自动注释（结合本机只读 `org.Hs.eg.db` SQLite 库与内置核心基因字典兜底），同步写入 `differential.csv`、`significant.csv`、`analysis_summary.json`（`top_up` / `top_down`）及 `report.html`。
2. **关键架构取舍**：所有新增后处理（单表切分、技术行过滤、Top 生物学特征提炼、Ensembl → Symbol 注释）均在 Python 侧 `ResearchService` 发布产物哈希（`_publish`）前完成，保持 R 脚本（`r/research/run.R` 等）字节级不变，从而 100% 兼容既有持久化 `run.json` 的 `script_sha256` 审计与 `EvidenceResolver` 校验。
3. **下一步路线建议（暂停等待用户确认后按单编号推进）**：
   - **Task86**：单细胞自动细胞类型打分与标准 Marker 基因集内置（无需手动上传 `.gmt` 即可为 PBMC / 常见组织自动推荐 T/B/NK/Monocyte 等亚群注释）；
   - **Task87**：一键串联“差异表达 → 通路富集（ORA）”组合流水线与内置人类 Hallmark / Reactome 核心基因集；
   - **Task88**：批量效应自动诊断提示与火山图 Top Symbol 直接标注。

## Task85 人类 Ensembl 基因 ID 离线自动注释（Gene Symbol / Gene Name）与报告集成

按 [Task85 计划](../superpowers/plans/2026-11-28-task85-gene-id-annotation.md) 完成单个编号任务，起点 `fe7a4e1`：

1. **离线 Ensembl → Gene Symbol / Gene Name 解析**：在 `src/bioagent/services/research.py` 新增 `_resolve_gene_annotations` 与 `_find_org_hs_sqlite`，自动剥离 `ENSG...` 版本后缀（如 `ENSG00000141510.15` → `ENSG00000141510`），结合内置人类核心基因表 `_CORE_HUMAN_ENSEMBL` 与本机 Bioconductor `org.Hs.eg.db` SQLite 库（`mode=ro` 只读批量查询）完成毫秒级基因符号与基因全称注释。
2. **结果表、摘要与 HTML 报告全面展示 Gene Symbol**：`_annotate_csv_table` 为含 Ensembl ID 的 `differential.csv` 和 `significant.csv` 自动插入 `gene_symbol` 与 `gene_name` 列；`_enrich_summary` 在 `top_up` / `top_down` 中携带 `gene_symbol` 与 `gene_name`；`_top_features_section` 在 `report.html` 的 `Top Differentially Expressed Features` 表格新增 `Gene Symbol` 列。
3. **验证记录**：先红（1 failed）后绿；`test_research_workbench.py` **19 passed in 28.87s**，全仓 Ruff 与 mypy **187 源文件**通过。

## Task84 生信数据清洗、GSM 元数据自动对齐、Top 生物学特征提炼与报告升级

按 [Task84 计划](../superpowers/plans/2026-11-28-task84-bioinformatics-quality.md) 完成单个编号任务，起点 `6ad2daf`：

1. **GSM 样本元数据 + 列名双模自动分组**：`_slice_single_matrix` 在支持列名/前缀和 `sample_groups` 之外，新增 `_match_geo_sample_group`，支持将 `GSM*` 列（或含 GSM 编号/样本标题的列）与 `GeoSource.samples` 的 `title` 及 `characteristics` 自动比对并映射到 `numerator` / `denominator`。
2. **生信计数表技术脏行清洗与无损整数规范化**：单表切分时自动剔除 HTSeq / STAR 的非基因技术统计行（`__no_feature`、`__ambiguous`、`N_unmapped`、`N_noFeature` 等 9 类），并将 bulk 原始计数中带 `.0` 后缀的整数浮点文本规范化为整数。
3. **Top 生物学发现自动提炼与报告升级**：`ResearchService._run` 在 R 分析完成后通过 `_enrich_summary` 从 `differential.csv` 和 `markers.csv` 自动提取前 5 个显著上调特征 `top_up`、前 5 个显著下调特征 `top_down` 及各单细胞亚群 `top_markers` 写入 `analysis_summary.json` 与 `run.summary`，并在 HTML 报告中渲染 `Top Differentially Expressed Features` 表格。
4. **验证记录**：先红（1 failed）后绿；`test_research_workbench.py` **18 passed in 30.49s**，全仓 Ruff 与 mypy **187 源文件**通过。

## Task83 多组学全流程一键导入、单表自动分组规划与中台双向联动

按 [Task83 计划](../superpowers/plans/2026-11-28-task83-multiomics-and-control-center.md) 完成单个编号任务，起点 `ec9ba97`：

1. **五类组学公开数据一键导入**：`research_sources.py` 为批量转录组（`gse60450`）、单细胞（`10x-pbmc-3k-reference`）、空间转录组（`10x-mouse-kidney-coronal`）、蛋白质组（`cptac-tumor-normal-lfq`）和基因组（`ensembl-vep-115-grch38`）全部接通 `importable=True` 与校验导入，保留原始 PRIDE `pxd000561` 非直接导入兼容断言。
2. **单表完整列名检查与自动切表分组**：`input_inspection.py` 输出最多 200 列完整样本表头 `all_sample_headers` 与前缀分组统计 `column_prefix_counts`；`PlanResearchAction` 与 `ResearchService.propose_from_geo` 支持对单个已下载 GEO 计数/丰度矩阵按 `sample_groups` 或组名列前缀自动提取双组子矩阵并生成 `metadata.txt` 进入待审状态；更新主 System Prompt 明确已注册 9 类多组学能力。
3. **管理中台与 Agent 双向联动**：中台 `TaskSummary` 与 `/api/v1/control-center/snapshot` 为 `bioagent`、`research`、`workflow` 任务补齐 `project_id` 与 `conversation_id`；中台 `TaskMonitor` 与 `Dashboard` 提供“在 Agent 中打开对话 ↗”直达链接；Agent `App.tsx` 支持 `?project=...&chat=...` URL 参数直接打开对应项目和对话；`ChatResearch.tsx` 兼容展示公开导入/面板创建的多组学运行及 UMAP、空间域、变异质控、缺失率等核心图表链接。
4. **验证记录**：先红（后端 9 failed、前端 1 failed）后绿；后端 `test_control_center.py` 与 `test_research_workbench.py` **28 passed**，全仓 Ruff 与 mypy **187 源文件**通过；前端 Vitest **51 files / 191 passed**，TypeScript 与 production build 通过。

## Task80.11 分析准备与结果核验、真实配对差异分析

用户报告“做一下差异表达分析，画一下火山图”却收到 FACT_REFERENCES_REQUIRED / TARGET_RUN_REQUIRED。生产turn 4fa5b713-42af-4249-b0a1-4b154844c577确实没有run或工具动作；普通准备回复因“差异”等词被harness强制归入已完成结果审查，又被无工具修订成空facts。开始分析、规划、方法咨询与已有结果/完成状态现在区分；输入检查完成、元数据诊断、未来阈值不要求不存在的统计结果，模型自己声称已完成、显著数字或生成结果仍须证据。结构化科研候选、单次repair、目标与scientific模式冻结未降级。常见“现在帮我…”“请对这个数据…”等形式均有先红后绿回归，不再用活动关键词当结果。

GEO上下文新增≤4KiB的全量持久化样本标签摘要，先保留tissue/disease/condition等分布、覆盖/缺失/省略标识，再显示有界样本片段。只描述元数据，不能把首9个样本代表全部或把缺失标签当作整个研究无该组。工具规格/模型上下文明确DESeq2原本就生成火山图PNG/PDF；真实R合成夹具回归1 passed验证审批前不执行、登记产物/哈希完整。大型平台家族超过原元数据上限时，只改取同一官方端点的series与sample元数据，单份及合并上限保持，未放大限制或获取平台大表。

真实输入核对：当前GSE349075的50列全部匹配官方47+3复用GSM，均为五癌种肿瘤，确无正常肺对照；该结论仅针对当前矩阵，不外推论文787个profile。随后准备GSE81089，完整原始文件10,929,047字节，hash 4f296082eb305adc71ede1836ffe2166cffca65cde881bbf4da223b7cff89425；官方19对映射38样本，输入保留63,151 Ensembl行，排除TC%非Ensembl行，不填补NA，计数与文库有效。patient_id固定效应设计38×20满秩、残差自由度18。

用户已明确批准替代数据及edgeR配对方案（Tumor相对Normal、FDR0.05、seed42、排除TC%）。经正常Research API创建并核对计划和输入hash/digest后批准真实run **4536a700-6304-4d10-814d-dd949b4699df**，已COMPLETED：38样本、测试27,199基因、显著14,060（上调7,643、下调6,417）。登记R4.5.2、edgeR4.8.2、limma3.66.0、statmod1.5.1，未缺包、未安装替代方法。资源检查约13.5GiB空闲内存，使用CPU登记执行器。独立只读18项核验通过，BH最大差约1.22e-15、方向/配对/显著集合及13个登记产物和输入/脚本hash均一致；未重复拟合。

火山图1200×900已内部检查可读，X为Tumor/Normal log2FC、Y为-log10原始P，颜色按FDR≤.05，无额外FC阈值。报告/差异表/火山图保留直接链接，其余研究产物默认折叠，不在聊天自动显示图片。结果、输入、日志及独立来源审计已交付本项目 `data/projects/e6b0aa22-31a8-44ab-8cac-05d01ca8c9a4/analyses/GSE81089-19-pairs/4536a700-6304-4d10-814d-dd949b4699df/`，原始文件另存项目downloads/GSE81089。原执行manifest为prepared uploads，source/chat_binding为空；真实GEO ancestry由独立delivery-provenance和输入审计记录，不伪称原manifest有来源链。

标准bulk新增tested_genes/significant/up/down命名整数事实，限定edgeR/limma-voom已完成analysis_summary，保持精确整数、归属/hash/输入/脚本/目标校验；paper原合同不变。已在真实run隔离副本用ResearchService/EvidenceResolver核验6个摘要字段，0新统计/模型请求。自动测试全部Mock；本任务无新增收费模型调用，真实计算仅执行用户批准的这一份配对方案。

最终验证：root完整受影响回归 **529 passed / 2 skipped in 123.22s**；两条跳过仅为需显式开启的公网旧用例，另已真实执行本轮GEO下载。最终固定CLI **16/16**；真实R合成夹具 **1 passed**；新bulk证据聚焦119 passed。前端 **191 tests / 51 files**、TypeScript/build、research Playwright **2/2**通过。全仓Ruff与mypy **187源文件**通过（包含并发新文件，不代表Task82已完成）。最终后端集合显式取Git已跟踪工作台/GEO测试与本任务新测试，不收集另一聊天尚未实现的Task82红灯测试。

确认无进行中的turn/科研任务、备份11个数据库后，本地服务已更新为 **Uvicorn PID 51804 / launcher 45096**，仍仅监听127.0.0.1:8000。已批准的GSE81089实际来源使用有界回退读取218份样本元数据，并在原聊天登记原始计数，默认项目文件与先前分析原始文件hash相同。目录/后端校验日志在ignored data/task80-11/local-open；原始坏回复作为历史保留，不伪改审计或声称真实供应商新轮已测试。没有新增收费模型请求。

Task81并发清理已另行提交60e826f，Task82仍在另一聊天开发，本任务只精确暂存自己的代码/计划/进度段，不混入其新领域服务、planner/nodes或进度。用户renv原SHA-256 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A` 和screenshots保留，收尾hooks/cached diff结果见提交记录。

## Task82 重复计划校验与依赖装配收敛

用户批准第一轮结构性瘦身，按[Task82 计划](../superpowers/plans/2026-11-28-task82-planning-services.md)完成单个编号任务。PlanningDatasetSummary 与确定性计划语义校验归入 domain，LLM/工作流边界继续校验并复用同一规则，原导入路径兼容。不可变 PlanningServices 在装配时统一交给 factory 与 TurnService；移除聊天模块 11 个 bind 方法、重复私有字段与双向写入。override factory 克隆保留子类/adapter/原配置，并取得当前 GEO 仓库；不同依赖实例混装明确拒绝。统计、审批、预算和持久化协议不变。

实际源码（四个修改模块+两个新模块，对 c83d198）4074→4041 行，净减33；turns.py 2719→2702。计划语义实现2→1；这是收敛装配路径的一轮，尚未完成大模块拆分。

验证：先红8 failed；新契约10 passed、规划回归58 passed；实际受影响单元788 passed。完整 API/checkpoint/e2e 首轮300 passed/2公网skip/3 failed：两条旧注入/动态调用已迁移，相关文件重测17 passed；一条依赖本机未安装edgeR的旧断言，在重构前c83d198也复现，固定缺包探测夹具后1 passed。完整集合未整套重跑为全绿；三个失败逐项复测通过。固定CLI16/16。全仓Ruff、mypy187源文件与独立只读复审通过；日志在ignored data/task82/，详细结果见计划。

Task80.11 的 c83d198 独立提交后才落地共享文件补丁，不混入其改动。只精确提交本任务源码/测试/文档；用户renv SHA保持 A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A，screenshots与评估草案仍未提交。未重启8000、未动真实数据、未新增模型请求。前端和R源码不变，旧18项Playwright失败沿用Task81记录。

下一步：本轮结束后先整体复盘（Task80.11/81/82三项），再领取单个后续任务。建议下一轮拆出turns的领域上下文/规划handler；执行内核统一、前端和存储优化均未在本轮启动。

## Task80.10 明确下载请求与简洁聊天

用户明确要求：指定数据就实际下载到默认或指定目录，聊天不堆技术状态/图片，运行过程放在可展开的轨迹。本任务使用既有 worktree / 分支，起点 `4adc8e4`。生产失败 turn `5b38184c-47ce-4947-a849-51521e85e104` 确实为 v2，但 1 次模型请求、0 个工具动作就公开了“下载需确认卡”的拒绝；聊天绑定来源仍为已失败的 GSE287471，而用户已选择 GSE349075。此前离线协议测试不足以证明明确下载请求会执行，故增加用户命令到实际文件的回归。

明确的 GEO 下载命令现在从当前用户和最近可信用户选择取得目标，优先于旧助手说法/过期来源。受控本地操作仍走 GeoImportService、同一动作/时间预算和持久化调用状态；账本标记 LOCAL_OPERATION，不伪造模型 assistant 消息或供应商请求。否定、概念问题、讨论和模糊/多目标不自动下载。下载和分析分开：下载不再次请求权限；统计执行仍需确认样本分组和批准原分析方案。指定文件不存在时不能换下别的表达文件。

原始证据保留在私有下载缓存并核验 SHA-256；用户可访问副本按原始文件名写入 `data/projects/<project_id>/downloads/<GSE>/`，明确指定绝对目录时另存到该处。导出无覆盖、同 hash 幂等、拒绝目录穿越/符号链接，跨聊天或证据篡改不能导出；目标已存在不同文件或目录非法时保留 DOWNLOADED 证据并显示保存失败，不能谎报成功。已完成下载再次指定目录会复用 import 并另存，不重复下载。

实际公开 GEO 验收又暴露了 GSE349075 SOFT 的 `!series_table_begin = ...` / 裸 `!series_table_end` 及空字段不被解析器支持，导致 GEO_SOFT_INVALID。先用最小离线夹具红灯复现，再正确跳过实体内表格数据和处理空值，保留对无效实体/未闭合表格的拒绝。官方元数据成功列出 gene counts 文件，不再依据模型臆测文件大小或内容。

聊天中每轮的模型/工具/审查公开摘要默认收进“运行轨迹”；来源卡、文件检查及图表列表折叠，必要审批/恢复和紧凑结果链接保持可见。Agent 指令进入标题栏“对话设置”。轨迹显示操作、结果和公开依据，不展示模型私有推理。参考 DeepSeek 官方工具调用循环；没有移植第三方框架或增加依赖。

真实本地工作台已由原 PID 39684 更新为 36096（launcher 62600），更新前 11 个数据库完成一致性备份且没有运行中的聊天。用户原聊天内通过正常 HTTP 提交 turn `251dc96d-cc8b-4137-9f6e-f6590800d372`，2 个本地操作均 SUCCEEDED，实际下载 **GSE349075_gene_counts_raw_geo.csv.gz：2,309,093 字节**。保存到本 worktree 的 `data/projects/e6b0aa22-31a8-44ab-8cac-05d01ca8c9a4/downloads/GSE349075/`，SHA-256 `0edf9bdc93fef635741026d4a6928384396376358512a0b3a59053cb969f54fb` 与缓存一致；完整 gzip CSV 读取为 **58,233 数据行 / 51 列**，没有据此推断分组可用或执行统计。该 turn 的 harness_attempts 为 **0**，未动用已耗尽的付费测试预算。日志/备份/矩阵诊断在 ignored `data/task80-10/`；数据和产物不提交。

验证记录：root 独立导出/API/元数据回归 **31 passed**；固定离线 harness CLI **16/16**（协议 7/7、恢复预算 5/5、证据 4/4）。前端最初 **193 passed / 53 files**，来源卡折叠增量及并发清理后的最新前端 **190 passed / 51 files**，TypeScript/build 通过，指定 Playwright **7/7**。两项独立复审问题已补红例修复：目标冲突不应被二次导出异常吞掉；非法目录 NUL 不应把成功下载降为 GEO_COUNTS_INVALID。最终新增下载/API/命令/账本 **45 passed**，既有受影响工作台/协议/审查/恢复等 **349 passed / 2 skipped**，模型与 GEO 补充 **221 passed**；这些集合有重叠，不相加。两个跳过仅为需显式开启的公网 NCBI 用例，本任务另做了上述真实官方下载。全仓 Ruff 与 mypy **185 源文件**通过。

最后补齐命令变体、文件名内 GSE、指定文件缺失不替换、`到/to` 后含空格绝对目录、失败旧来源重新发现。实现冻结后再次确认无进行中 turn、备份 11 个库，启动最终 Uvicorn **PID 41372 / launcher 26968**。`/health`、`/ready`、`/agent/` 与原文件 API 均 200，v2=true，五个实际 JS/CSS 响应字节与最终构建一致；原数据副本和缓存下载 API SHA-256 一致，0 模型请求保持。浏览器实际确认下载路径、默认折叠轨迹及展开后的两项已完成操作，最后来源卡折叠构建也已完成。用户可以在 `http://127.0.0.1:8000/agent/` 测试，过程不新增统计执行或付费请求。

边界：当前确定性获取面向 GEO 编号/已有数据集文件，未新增任意 URL 下载器；无法唯一定位目标时询问目标或文件名，不能把它说成权限问题。用户另一个聊天同时执行 Task81 清理，必须保留其未提交文件和进度段，不能混入本编号任务提交。用户 `renv/activate.R` 原 SHA-256 和 screenshots 保留。

## Task81 全仓代码清理

用户授权通读项目并删除无用代码，按[独立清理计划](../superpowers/plans/2026-11-28-code-cleanup.md)执行单个 Task81。工作区为 `.worktrees/bio-agent-mvp` / `agent/bio-agent-mvp`，起点 `4adc8e4`。结构及引用扫描读取 561 个代码/测试文件、92,609 行，再对删除候选做上下文和动态调用核验；这不是对所有路径正确性的逐行证明。删除 8 个无调用的后端辅助项、ResourcePanel/布局常量及专属测试、旧中台包装器、无用 API 封装/导入/prop/样式和一条重复 E2E mock。21 个代码/测试文件共增加 20 行、删除 153 行，净减少 133 行；保留实际 TaskMonitor 及原有效断言、全部现用入口、迁移、legacy 恢复、R 和复现脚本。后端/前端独立只读差异复核通过。

验证：后端核心 **228 passed / 1 skipped**；相关 API/MCP **21 passed**（5 个既有 OpenAPI 重复 ID 警告）；前端 **51 files / 190 passed**，TypeScript/build 通过，最终 Ruff 与 mypy **185 源文件**通过。删除前后端定向基线为 244 passed / 1 skipped，前端 53 files / 193 passed；移除的 3 项只对应废弃组件/常量/页签，现用监控断言保留。

**全仓门禁尚未全绿：** Playwright 60 passed / 18 failed / 5 skipped；18 失败全部在清理前副本同样复现，涉及旧知识库入口、折叠控件、滚动与字号。完整单元分组为 1151 passed / 5 failed / 2 skipped，期间 Task80.11 继续演进；失败函数随后当前/清理前均为 6 passed，不能将首次全量写成通过。全量合跑曾停滞；集成/评测/e2e 分组 420s 到期停止，实际观察 179 passed / 1 failed，尚未完成集合。唯一聊天工作流失败在保留原路径的清理前对照中同样复现（MODEL_INTERNAL_ERROR 对 DATASET_NOT_SELECTED）。Windows 沙盒 asyncio/socketpair 停滞有 faulthandler 证据；恢复并发两条单独运行在清理前后均通过。真实日志和有效/无效对照区别见计划及 ignored `data/cleanup/`。

起初 Task80.10 的未提交文件由原聊天独立提交为 `e107c90`，并继续修改 Task80.11 的 finalize/geo_context/turns 与测试；本任务没有覆盖或代为提交它们，不重启现用 8000 服务，不 push，不发起付费模型请求。用户 renv 原 SHA-256 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A` 保持一致。全量浏览器测试重生成 root screenshots 下 4 张既有测试截图，本轮未提前备份，已告知用户；截图保留在本地且不提交。下一步仍由原聊天完成 Task80.11；清理不自动领取新编号任务。


## 2026-11-28 新版工作台本地测试启动

用户明确要求完成后打开 Agent 自测。本轮在既有 feature worktree 启动已验收实现，未修改实现代码或发送模型测试消息。入口为 `http://127.0.0.1:8000/agent/`，启动时源码提交 `704f6a7`（实现及修复为 `856c820` / `9f858a4`），launcher PID 29676、Uvicorn PID 39684。源码使用本 worktree 的 `src`，重新构建的静态文件为 `frontend/dist`，显式启用 harness v2，R_LIBS 指向既有 R 4.5 项目库；只绑定本机 127.0.0.1。

启动前确认 8000 无监听、原聊天轮次没有进行中状态，对 11 个 SQLite 库做一致性备份。启动后 `/health`、`/ready` 和 `/agent/` 均返回 200，bootstrap 明确返回 `harness_v2_enabled=true`，页面及五个入口资源的 HTTP 字节与本轮构建匹配。核对的 57 张旧表中，仅 schema_version 的预期迁移值发生变化，其余被核对记录不变。备份、启动脚本、PID、日志及检查记录在 ignored `data/task80-9/local-open-20261128`。

已在可见的 in-app browser 打开并保留工作台，现场可见原项目/聊天、Agent 指令入口及已保存的 DeepSeek 模型选择。仅做只读页面确认，未点击发送、探测模型连接或批准统计；后续由用户自行发送测试请求。本次是用户授权的本地测试启动，不代表新增真实供应商质量评测或云端部署，原用户 renv 修改和 screenshots 保留。

## Task80.9 证据绑定回答、公开进度与闭环验收

**独立验收状态（2026-11-25）：已通过。** 实现提交 `856c820` 及正式复审修复 `9f858a4` 均已核对；唯一 Important 已关闭，未发现剩余 Critical/Important。Task80.7–80.9 三个编号任务及整体复盘完成，保留既有功能分支和 worktree，不自动领取下一任务或发布服务。

在既有 `.worktrees/bio-agent-mvp` / `agent/bio-agent-mvp` 实施本编号任务，起点 `321c40a`。Task80.8 的进入依据为主聊天验收的 `09f0526`、`1844e07`、`321c40a`：完整 439 passed，独立核心 30 passed、恢复 API 18 passed、并发 2 passed；这些数字是交接的既有验收记录。本任务没有重做前两编号任务。

`FactReference` 使用明确的 chat/run/产物 SHA-256/命名字段/行键，拒绝表达式、模型容差和 `checked=true`。只读证据解析先核对 COMPLETED、归属、当前输入/登记脚本及版本，再经 ResearchService.artifact 核对登记文件、非 symlink 与 SHA。同一批操作按唯一 run/文件核验，发布前建立新解析器重新核验，缓存不跨操作或 revision。Clu 固定 `feature_id=12759`、`contrast=BasalvsLP`，从 CSV 命名字段读取，独立读取 contrasts 定义 Basal−LP；负 logFC 只解释为 Basal 相对 LP 更低。FDR 为登记 Law 方法的 TREAT BH，四位有效数字展示合同使用 Decimal，不套用图形比较的 0.005 绝对容差。16 项一致需要 figure-comparisons 和 analysis_summary 两产物的目标、状态与计数相符，不能由 COMPLETED 推出一致。

最后一次无工具响应直接作为受限候选。数值事实由权威字段渲染，自由解释明确标为 `unverified_interpretation`。科研结果结构错误或事实失败最多一次无工具 repair，沿用冻结模型、系统规则与自定义指令，并计入 12 次/120 秒共享预算；HTTP 连接失败、429、无效响应、预算不足或二次失败均保留具体未解决项并显示可核验事实，不公开失败候选。普通闲聊及一般概念讨论保持一次请求；待审批 run 不产生完成事实。初始目标 run 集合随审查记录冻结，repair 和其响应落库后的恢复也不能用同聊天另一运行替换失效引用。

顺序 migration 新增 harness_reviews 和唯一 repair/最终发布约束。审查绑定候选步骤/hash、证据 revision、审查版本与最终展示 hash；取消/删除/证据漂移在发布事务内重读，最终 message、审查及终态一起提交。候选、repair 原文和供应商连续性字段不进入公开 SSE；最终消息为 partial=false，重放中无候选 message.delta。原始候选留在受限账本，普通历史投影排除所有无工具候选，只使用最终公开回答。四个 repair 崩溃窗口及跨运行替换窗口重开同库，保持一次修订、唯一发布。迁移、purge 和双连接发布竞争均有回归。

公开事件记录模型、工具和审查阶段，初审与终审明确区分；初审失败后修订成功不会显示最终 fallback。工具等待批准、失败与已完成状态可重放。工作台增加“继续中断的回答”：只对冻结 v2、WAITING_USER、resumable 且没有 pending_input 的 turn 显示，回滚新轮默认值后仍可使用；请求只带 recovery revision 与幂等请求 ID，错误保留状态可重试，文字输入不代替审批或恢复。原 GEO 卡和消息按原事件顺序保留。

评测清单有 16 个固定轨迹。脚本先严格校验清单，再执行真实隔离 app/持久化服务；输入、Mock 响应、观察、必要事实、实际状态和请求/动作计数均与 trace 比对。修改输入、响应、必要事实或终态会失败；另通过 CLI 传入修改后的复制清单，证明子进程使用指定路径。报告分别给协议、恢复预算、证据展示门禁，记录压缩 12660→936 估算 tokens、重开后重复执行 0、实际错误类型和明确不适用项。legacy 基线实际经普通 API/生产 SDK 的 Mock HTTP 运行：1 次请求、0 repair、turn 版本仍为 legacy；不为不支持的原生协议/科研审查轨迹编造分数。

本任务 TDD 从缺少 claims/finalize 模块的收集红例开始，随后复现反向 Clu、错 FDR/数组次序、极端 Decimal、跨运行 fallback、repair HTTP 故障、终审 SSE 漂移、系统指令丢失、概念讨论额外修订、初审错误展示及恢复入口缺失。切换前完整后端 **568 passed / 2 个显式公网测试跳过**；16 轨迹全部通过，前端及静态门禁通过后才将 Settings 的新轮默认设为 true。旧文本/dict 适配器、旧中断/拒绝和旧压缩语义的夹具显式固定 legacy；新默认 API、legacy 进行中接续及 flag=false 后 v2 恢复仍通过真实 SDK/Mock HTTP 验证。

初始提交 `856c820` 的完整后端为 **648 passed / 2 skipped in 269.78s**，日志在 ignored `data/task80-9/backend-final.txt`；两个跳过均为需显式开启的公网 NCBI 用例。包含计划原集合和实际受影响的工作台/权限/规划回归。独立评测脚本 **16/16**：协议 7/7、恢复预算 5/5、证据展示 4/4，报告为 `data/task80-9/offline-evaluation.json`。前端 **51 files / 189 passed**，TypeScript 与 production build 退出 0；指定 Playwright **10 passed**，包含 1280/390px 的审批、初审/终审展示、刷新恢复和回滚后 v2 继续。Ruff 通过，mypy **183 源文件**通过。普通 JSON 和超限闲聊的一次请求边界另先确认红例再修复；科研问题的破损 JSON 仍需审查。

最终后端命令如下；所有 Python 命令使用 `uv run --offline --no-sync`，R 回归沿用现有 R_LIBS，没有安装依赖或修改用户 renv。

```powershell
$env:R_LIBS='C:/Users/zake/Desktop/ai_study/bio_agent/.worktrees/bio-agent-mvp/renv/library/windows/R-4.5/x86_64-w64-mingw32'
uv run --offline --no-sync pytest --import-mode=importlib tests/unit/workbench tests/unit/models tests/unit/geo tests/unit/workflows tests/unit/extensions/test_tool_policy.py tests/unit/llm tests/integration/api/test_harness_chat.py tests/integration/api/test_harness_recovery.py tests/integration/api/test_harness_answers.py tests/integration/api/test_harness_versions.py tests/integration/api/test_workbench_geo_conversation.py tests/integration/api/test_research_workbench.py tests/integration/api/test_workbench_knowledge.py tests/integration/api/test_context_meter.py tests/integration/api/test_jev_routing.py tests/integration/api/test_workbench.py tests/integration/api/test_workbench_tools.py tests/integration/api/test_workbench_analysis.py tests/integration/api/test_workbench_owner_session.py tests/e2e/test_harness_workflow.py tests/e2e/test_extensions_workflow.py -q --tb=short -p no:cacheprovider
uv run --offline --no-sync python scripts/evaluate_harness.py --cases evals/harness/cases.json --output data/task80-9/offline-evaluation.json
uv run --offline --no-sync ruff check src tests scripts
uv run --offline --no-sync mypy src
npm --prefix frontend run test -- --run
npm --prefix frontend run typecheck
npm --prefix frontend run build
npm --prefix frontend run e2e -- harness.spec.ts context-meter.spec.ts research.spec.ts geo-search-restore.spec.ts
```

当前源代码路径为本 worktree 的 `src`，构建在 `frontend/dist`。**Settings 新建 turn 默认 v2；未发布后台服务**，没有 push 或部署。只读探测本机 8000 未取得响应，因此本轮不声称核验了正在运行的后台版本。此前登记的 Task75 组合快照仅作为历史信息。

统计服务通知、方案准备 rationale 和既有文献回答不伪称通过本数值审查：前者只表达原 run/job 状态，方案文字仍需原审批；文献回答沿用独立引文校验，不能把引文核验解释为统计结论全对。所有自动模型调用为 Mock/MockTransport，不读真实 Key，不使用 Task80.6 的已耗尽额度，不重算统计、不开放任意代码或安装权限。

主聊天 WIP 独立复跑 claims/evidence/finalize、answers/versions/recovery 为 **74 passed in 40.92s**；评测反例单元和真实 CLI 为 **5 passed in 35.14s**。另在 ignored `data/task80-9/parent-real-evidence` 复制历史真实 Law 产物后只读核验并再次复跑，回传 **11 项通过**、0 新统计 job/0 模型请求、原 56 文件哈希不变；Clu 三值与真实 16/16 两产物一致。这些为主聊天回传的额外核对，不替代本任务的可移植 committed 最小 fixture、规定门禁或提交后正式审查。用户 `renv/activate.R` 原 SHA-256 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A` 和 screenshots 保留。

收尾：43 个 Task80.9 文件精确暂存，`git diff --cached --check` 退出 0。适用的 Ruff、JSON、合并标记、大小写、文件大小和私钥扫描 **6 项 hooks 全通过**，YAML/TOML 无适用文件跳过；hooks 暂存并恢复用户 renv 后原哈希一致。检查和提交子进程局部设置 GIT_CONFIG_COUNT=0，没有改全局配置。提交消息为 `feat(Task80.9): 校验科研回答并完成 harness 闭环验收`。工作区预期仅留用户 renv 改动与 screenshots，提交后由主聊天独立审查；不自动领取下一任务。

### Task80.9 正式复审修复：冻结科研审查模式

`856c820` 正式复审指出一个 Important：用户文本没有科研关键词，但首个可识别 AnswerCandidate 已进入科研审查；repair 改成普通错误文字后，旧实现重新分类为普通回答并公开。先补正常生产 SDK/Mock HTTP API 与同 SQLite 关闭重开的反例，真实得到 **2 failed**，两条失败均直接显示错误 plain repair 文本。

首条持久化 review 的 `scientific` 现在与目标 run 集合共同作为根约束。正常 repair 和 saved_final 恢复都显式沿用根模式，不允许通过丢弃 JSON 结构退出科研审查。若旧版本已保存、尚未发布的缓存 review 模式与根模式不一致，会按根模式重新审查；发布事务也重新比较根模式，失配拒绝发布。没有新增 migration、工具权限、模型请求或统计动作。

测试覆盖正常 API、repair 响应已保存后重开、旧版错误 review 已保存但尚未发布三条路径：只有一次 repair、唯一 final，错误 plain 文本不进入消息/SSE/后续历史；输出权威 Clu 摘要及 `ANSWER_SCHEMA_INVALID`。普通 JSON、闲聊及概念讨论的一次请求/零 repair 绿例保持。受影响回归 **404 passed in 86.36s**；独立固定评测 **16/16**（协议 7/7、恢复预算 5/5、证据展示 4/4），日志和报告为 ignored `data/task80-9/review-mode-fix-tests.txt` / `review-mode-fix-evaluation.json`。Ruff 通过，mypy **183 源文件**通过。

```powershell
uv run --offline --no-sync pytest --import-mode=importlib tests/unit/workbench tests/unit/models tests/integration/api/test_harness_chat.py tests/integration/api/test_harness_answers.py tests/integration/api/test_harness_versions.py tests/integration/api/test_harness_recovery.py tests/e2e/test_harness_workflow.py -q --tb=short -p no:cacheprovider
uv run --offline --no-sync python scripts/evaluate_harness.py --cases evals/harness/cases.json --output data/task80-9/review-mode-fix-evaluation.json
uv run --offline --no-sync ruff check src tests scripts
uv run --offline --no-sync mypy src
```

此增量没有改前端，前端验证沿用上文 `856c820` 的既有结果；没有部署、push 或付费模型调用。精确暂存本边界的源码、两个测试文件及计划/进度 **5 个文件**，cached diff 检查退出 0，**5 项适用 hooks 通过**、YAML/TOML/JSON 无适用文件跳过。检查与提交仅在子进程设置 GIT_CONFIG_COUNT=0；hooks 恢复后原 renv 哈希一致，screenshots 保留。提交消息为 `fix(Task80.9): 冻结科研审查模式并阻止修订降级`，主聊天增量复审已通过，见下文。

### 主聊天提交后独立验收

固定审查 `321c40a → 856c820` 后发现的科研模式降级问题，已对 `856c820 → 9f858a4` 完成独立增量复审并通过。审查为只读代码与测试断言核对，运行结果由主聊天另行验证，没有把审查者未执行的测试写成实跑。

在最终修复提交上，主聊天运行 `tests/unit/workbench/test_harness_finalize.py`、`tests/integration/api/test_harness_answers.py`、`tests/integration/api/test_harness_versions.py`：**25 passed in 20.97s**；另运行 `tests/unit/workbench/test_harness_evidence.py`：**25 passed in 9.34s**，包含模式冻结、重开与旧缓存反例。两个命令均通过 `uv run --offline --no-sync pytest --import-mode=importlib ... -q --tb=short -p no:cacheprovider` 执行，退出 0。

主聊天再次实际执行评测 CLI，**16/16**，协议 7/7、恢复预算 5/5、证据展示 4/4；报告在 ignored `data/task80-9/parent-final-evaluation.json`，其中 legacy 普通聊天基线为实际 API/SDK Mock HTTP 的 1 请求、0 repair。再次运行历史真实隔离副本脚本，**11 项核验通过**，原 56 文件哈希不变、0 新模型请求、0 新统计 job。Clu 权威值为 logFC `-5.44287688411243`、AveExpr `8.85790690857849`、FDR `2.70387082175472e-06`，两份登记对照产物仍为 16/16；这属于既有真实产物的离线复核，不是新的供应商联调或统计复算。

最终实现提交差异的空白检查退出 0，用户 renv 原哈希一致；全工作区的用户 renv 改动不纳入本任务空白修复。当前为源码新轮默认 v2、旧轮版本冻结，未部署或核验在线后台版本，自由解释仍不作科学正确性证明。本次收尾仅追加验收文档，不改变实现或重新计算科学结果。

### Task80.7—80.9 整体复盘

三项形成一条持久化闭环：请求使用冻结指令及原生配对协议，工具结果和预算由同库账本约束，恢复核验原审批/副作用状态，最终回答再逐字段核对权威产物。压缩和界面都是原记录的派生投影，不把模型摘要、自由解释或聊天 COMPLETED 当统计真值。单次修订、活动时限、未知副作用停止和发布事务共同限制恢复后的额外动作。

离线轨迹与真实 SDK 线载荷验证了工程合同；它们不证明真实供应商解释质量。Ollama 原生工具 ID 的已登记限制继续明确拒绝；知识回答的语义正确性、通用生物学解释和生产部署不在本轮验收结论中。主聊天已完成最终独立验收，Task80.9 后没有自动领取的新编号任务。

## Task80.8 任务记忆、恢复与共享预算

按用户授权继续已批准计划中的单个编号任务。工作区 `.worktrees/bio-agent-mvp` / `agent/bio-agent-mvp`，起点 `b78f024`。实现及本轮自动验收完成，**新 harness 仍默认关闭，未发布；下一任务为 Task80.9，须由原聊天独立验收后分派**。没有开始最终科学事实校验、前端进度展示或新默认切换。

当前聊天任务记忆保存目标/约束/确认的原消息索引、操作状态、事件与 revision、证据引用及权威审批/运行状态，不把模型摘要当批准或统计结果。受控证据 ID 绑定聊天、原始记录和 SHA-256；跨聊天、删除、原文变化及非法字段/分页令牌拒绝读取。UTF-8 JSON 页及其工具消息封装均有界，最大 16 KiB，带已读范围、未读标记和 continuation；完整原文保存在同库。MCP 错误/结构校验失败的有界原结果也可追溯，原传输上限不变。

原生压缩按完整 assistant/tool 闭合组替换为带引用的非权威摘要，真正改变发送的 protocol_messages、正文与计量；DeepSeek 实际 SDK/Mock HTTP 验证移除整组而不产生缺 reasoning_content 的残留消息。原始连续性字段留在受限账本，不进入摘要。摘要发布前核对消息、turn、步骤、调用及权威状态快照；并发新增请求的红例已修正。大结果索引在观察落库或启动回填时创建，投影读取不再写索引；同一冻结状态的首次、再次构建 hash 一致。压缩是确定性操作，不另调模型，自动最多尝试一次，无法减少占用时明确拒绝。

同一持久化账本覆盖 route/chat/compact/plan/knowledge/repair 模型请求，SDK 回调及 Jev 实际 HTTP 在网络前预留，主循环限额仍为 **12 次模型请求 / 8 个工具动作 / 120 秒活动时间**。失败、显式重试和重启不清零，SDK 自动重试为 0。异步知识任务显式传入父 turn 预算；GEO 映射准备回调也显式绑定父 turn，仅允许未取消的 WAITING_USER，并持久化单次准备意图、活动时间和 run 发布事务。主循环用单调时钟、每秒持久化活动消耗；异常退出期间未知消耗保守计入。第 13 次真实 Mock HTTP 请求前拒绝，包括 Jev 及知识/GEO 后台入口。

ProgressGuard 连续三次相同规范参数和结果 revision/hash 停止，停止后不额外调用模型。read_only 只表示权限/副作用分类，不表示数据不可变：每次重新读取真实状态，revision 改变可继续；已完成写调用仅在同 turn、同规范参数、同能力 revision 下复用其持久化结果，新调用 ID 仍保留独立结果。内置科研准备没有原子幂等保证，按 external_write 登记；create_run 后绑定失败，无论普通异常还是进程崩溃，都保留 OUTCOME_UNKNOWN 并停止，不再次创建 run。没有新增任意代码执行或包安装。

新增 `POST /api/v1/workbench/turns/{id}/resume`，只接受 expected_revision 与 client_request_id；服务核验所属、修订、取消、预算及原后台状态，重复请求幂等。等待审批者跨重启保留；gateway 使用当前能力 revision、实际参数 hash、conversation/turn 绑定重新消费权威审批行，过期或变化审批零执行。resume 不等于批准科学计划。未开始、未知结果及完成结果分类保留，已保存无工具最终答复在单一事务中唯一发布，不再采样。受控回调先保存观察并补齐同批余项，再终结聊天；启动还会修复已有终态中的未配对记录。后台科研/知识恢复只读取原 run/job/ask，不重复提交统计，聊天取消不伪称科研已取消。

TDD 先运行预算缺失、六个崩溃窗口、证据模块缺失、审批四种错配等红例；独立 WIP 审查补充的非幂等创建、提前终态、GEO 预算绕行、大结果首次投影漂移均复现后修复。另补普通异常未知写入、GEO 取消和重复回调、压缩并发快照红例。正常 API 重开同一 SQLite 覆盖六窗口、重复 resume、有效/过期/变化审批；真实知识服务回调注入后重开恢复，验证原 ask、完整协议且零重采样。扩展回归发现旧方案绑定测试遗漏 Task80.7 的 DeepSeek 独立适配器 Mock，补齐该构造器 Mock，保留全部原断言；不以真实模型验收替代 Mock。

最终验证：**428 passed in 178.31s**（无跳过）；随后增强知识回调重开恢复断言，单项 **1 passed in 8.83s**。Ruff 通过，mypy **181 源文件**通过。没有修改前端，本任务计划未要求重跑前端门禁；Task80.7 的前端记录仍为历史结果。完整后端命令如下，包含计划原集合及实际受影响的 gateway、planner、GEO、工作台分析回归：

```powershell
$env:R_LIBS='C:/Users/zake/Desktop/ai_study/bio_agent/.worktrees/bio-agent-mvp/renv/library/windows/R-4.5/x86_64-w64-mingw32'
uv run --offline --no-sync pytest --import-mode=importlib tests/unit/workbench tests/unit/models tests/unit/extensions/test_tool_policy.py tests/unit/llm tests/unit/geo/test_geo_service.py tests/integration/api/test_workbench_analysis.py tests/integration/api/test_harness_chat.py tests/integration/api/test_harness_recovery.py tests/integration/api/test_context_meter.py tests/integration/api/test_jev_routing.py tests/integration/api/test_workbench_knowledge.py tests/integration/api/test_research_workbench.py tests/e2e/test_extensions_workflow.py -q --tb=short -p no:cacheprovider
uv run --offline --no-sync pytest tests/integration/api/test_workbench_knowledge.py -k native_knowledge_completion -q --tb=short -p no:cacheprovider
uv run --offline --no-sync ruff check src tests
uv run --offline --no-sync mypy src
```

原聊天独立复跑核心预算/记忆/恢复单元与恢复 API 四文件，报告 **30 passed in 15.21s**，并独立核验 renv SHA-256 一致；此为原聊天回传的独立核对结果。

日志在 ignored `data/task80-8/backend-final.txt`。本轮未使用真实 Key、供应商或外部账户额度，未安装包、push、merge 或替换生产服务。未知外部写入仍需人工核实，不能靠 resume 自动重试；Ollama v2 工具协议限制沿用 Task80.7。用户 renv 原哈希 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A` 和未跟踪 screenshots 保留，不纳入提交。

收尾门禁：精确暂存 33 个 Task80.8 文件，cached diff 空白检查通过；Ruff、合并标记、大小写、文件大小和私钥扫描 5 项 hooks 通过，YAML/TOML/JSON 无适用文件而跳过。hooks 暂存/恢复用户 renv 后哈希仍一致；仅在检查子进程设置 GIT_CONFIG_COUNT=0，未改全局配置。工作区保留用户 renv 修改与未跟踪 screenshots。

### Task80.8 正式复审修复：统一接续门禁

原聊天正式复审发现 `09f0526` 的 `/resume` 已阻断未知写入，但 `/responses` 仍可绕过。新增同一 SQLite 关闭/重开的正常 API 红例，真实复现未知写入、模型预算耗尽仍返回 QUEUED，以及拒绝审批仍排队的 3 项失败。现由 `recovery.check_continuation` 统一核对等待状态、取消/删除、未知外部写入及后台准备意图、活动时限/无进展和持久化请求预算；`/resume` 与 `/responses` 共用。`/responses` 在修改审批决策前检查，并在模型准备异步返回后再次检查才接收用户输入。合法未派发的 WAITING 审批可以接续；v2 拒绝审批会撤销该 turn 能力并取消聊天，不再发模型或工具请求。

API 回归保留有效/过期/变更审批原断言，增加普通澄清的未知写入、预算/时间/无进展耗尽、GEO STARTED/OUTCOME_UNKNOWN，以及实际 `_run_plan_action` 已 create_run、绑定 run 和保存科学问题、观察未落库的恢复窗口。检查冲突前审批仍 PENDING、原 pending_input 未消费、零采样/工具调用和无第二次 create_run；拒绝后能力已撤销、CANCELLED。精确结果及提交门禁见下方补记。

修复验证：按上文相同完整后端命令重跑，**437 passed in 183.21s**，日志为 ignored `data/task80-8/backend-responses-fix.txt`；随后追加原问题保留及拒绝能力撤销断言，运行 `uv run --offline --no-sync pytest tests/integration/api/test_harness_recovery.py -k approval_survives -q --tb=short -p no:cacheprovider`，**12 passed in 15.72s**。`uv run --offline --no-sync ruff check src tests` 通过，`uv run --offline --no-sync mypy src` 181 源文件通过。用户 renv 原哈希一致，screenshots 保留；未发布、不推进 Task80.9。

修复提交门禁：精确暂存 5 个文件，cached diff 检查与 5 项适用 hooks 通过，3 项格式文件检查无适用文件跳过；用户 renv 经 hooks 暂存/恢复后 SHA-256 一致，未改全局 Git 配置。

### Task80.8 增量复审修复：响应与后台准备原子互斥

`1844e07` 增量复审确认最后一次外部接续检查与 `accept_response` 写事务之间有 GEO 线程抢占窗口。先新增真实 `/responses` API 的线程 Event 屏障测试，确定性让外部检查返回后、事务开始前后台 `begin_background` 提交 STARTED；红例返回 202/QUEUED（1 failed / 1 passed），确认原检查不具备原子性。现仅在 `WorkbenchStore.accept_response` 同一写事务内、插入用户消息/消费问题/转为 QUEUED 前，对 v2 调用已有共同门禁。与后台 claim 共用 SQLite 事务及实例锁：后台先提交则响应返回 OUTCOME_UNKNOWN、原 pending_input 和消息完整保留、零接续采样；响应先提交则后台因 turn 非 WAITING_USER 拒绝启动。legacy 路径保持原合同。

新增测试同时覆盖两种确定交错，不以预设未知状态代替并发。原科研崩溃窗口 fixture 调整为用户确认入队后再保存写意图，随后调用真实科研准备回调，避免 fixture 自身先触发新门禁；其未知结果及不重执行断言保持。聚焦恢复/工具回归 31 passed in 21.22s，Ruff 和 mypy 181 源文件通过；完整回归和提交门禁结果见补记。

增量修复验证：按本节相同完整后端命令重跑，**439 passed in 184.73s**，日志为 ignored `data/task80-8/backend-response-race-fix.txt`；最终格式整理后 `uv run --offline --no-sync pytest tests/integration/api/test_harness_recovery.py -k serialized -q --tb=short -p no:cacheprovider`，**2 passed in 8.19s**。`uv run --offline --no-sync ruff check src tests` 与 `uv run --offline --no-sync mypy src`（181 源文件）通过。未发布、未推进 Task80.9，用户 renv 哈希与 screenshots 保留。

增量修复提交门禁：精确暂存 4 个文件，cached diff 与 5 项适用 hooks 通过，3 项无适用格式文件跳过；用户 renv 经 hooks 暂存/恢复后原 SHA-256 一致，仅在该子进程设置 GIT_CONFIG_COUNT=0。

## Task80.7 输入快照与原生工具反馈闭环

按用户“ok”执行已批准计划中的单个编号任务。工作区为 `.worktrees/bio-agent-mvp` / `agent/bio-agent-mvp`，实现起点 `9bb67b1`。本任务已实现并验收，**新流程仍默认关闭，未发布；下一编号任务为 Task80.8**。不进入 Task80.8–80.9 的完整恢复、全入口预算或最终科学事实审查。

Conversation 增加按聊天保存的 Agent 指令与修订；API 按预期修订比较，UTF-8 上限 8 KiB，可清除；Turn 在创建事务中冻结文本、revision 和 harness_version，重复请求返回原冻结值。前端只在 bootstrap 声明启用 v2 时显示编辑入口，失败保留文本，提示下轮生效；旧 turn 固定 legacy。

新增严格不可变协议、完整流累积和批次验证。拒绝重复键、非有限 JSON、重复调用 ID、超限参数及响应；保留不同 ID 的同参调用。公开聊天 Message 仍为 user/assistant；新模型历史由单独账本按 event seq 投影，保留 assistant.tool_calls 与匹配的 ToolMessage，审批输入位于后续模型答复之前。预览、发送和容量计量共用同一投影，hash 覆盖协议元数据；同一冻结状态才比较 hash，草稿之后权威状态改变时必须改变 hash。没有为组装提示词增加一次模型调用。

Workbench SQLite 顺序 migration 新增步骤、请求和调用表，保存模型层请求快照、hash、控制参数、规范参数摘要、工具 revision、执行状态与结果；生命周期公开事件和记录同事务提交。调用前预留，主循环最多 12 个模型请求、8 个工具动作、120 秒活动时间；重试、失败和审批接续不能重置已保存计数。原 gateway/服务仍负责权限、所属与科学审批。批次等待 MCP 审批时保留余项，批准后先接续原批次；取消/失败结算未开始或结果未知的调用，不伪称成功，不自动重复未知操作。暂停前 Skill 来源可在后续方案中保留。

原生路径接入 read_context、Skills、MCP、GEO 和科研准备的观察反馈；模型前置文本不作为最终答案提前发布。科研准备沿用原服务和审批卡，未自动批准或新增统计入口。最终回答的数值/方向审查与一次修订仍属 Task80.9。本轮账本与实际 SDK HTTP 发送的角色、正文和工具目录逐项核对通过；通用 usage 日志未增加提示词/结果，凭据和协议连续性字段不进入公开 SSE、普通聊天消息或科研 manifest。

三种 SDK 均用本地 MockTransport 检查实际载荷。DeepSeek 非思考和思考模式保留其连续性字段并发送真实 max_tokens 上限，OpenAI-compatible 保留调用/结果 ID。**Ollama 0.6.2 / langchain-ollama 1.1.0 实测丢弃工具 ID**，因此 v2 工具路径在模型请求前明确拒绝 HARNESS_PROTOCOL_UNSUPPORTED；旧聊天保持可用，未静默切换模式或伪称已支持。该能力限制已写入规格和界面错误提示。

协议感知压缩属于 Task80.8，本任务对原生计量明确返回 compression_enabled=false，相关手动压缩 API 返回 HARNESS_COMPACTION_UNAVAILABLE；超限仍拒绝发送。旧压缩器保持原流程。回归发现临时预览 turn 未入库导致查询失败，已修正；旧压缩验收只读取最早 50 个事件，误取旧压缩进度，现按提交前游标和当前 turn 取发送事件。浏览器旧断言的“达到阈值时/后”文案漂移改为等价语义匹配，截图转存本轮 ignored data。

TDD 红例先确认 harness 模块不存在（2 个收集错误），再复现指令缺失/无接续、SDK 连续性与编辑组件缺失、故障调用结算、思考设置、审批历史顺序、Skill provenance 与压缩状态不实。随后逐项实现并转绿。最终完整定向后端 **298 passed / 2 skipped in 53.43s**；跳过的是显式公网 GEO 测试。额外协议/压缩聚焦 **60 passed**，最终实际 SDK/正常 API 快照核对 **2 passed**。前端 **183 passed / 50 files**，TypeScript 和 build 通过；工作台及上下文桌面/窄屏 Playwright **4 passed**。Ruff 通过，mypy **178 源文件**通过。

没有发起真实供应商请求或安装新包。后台统计回归使用现有固定本地夹具，R 包路径指向原 renv library。验收记录位于 ignored `data/task80-7/backend-final.txt`，浏览器截图在 `data/task80-7/browser`；构建位于开发 worktree 的 `frontend/dist`。未操作生产聊天/科研数据，未启动或替换生产服务。原用户 renv 哈希仍为 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`，screenshots 保留。提交门禁见收尾补记。

收尾门禁：精确暂存 **35 个任务文件**，`git diff --cached --check` 通过；适用的 Ruff、合并标记、大小写、文件大小和私钥扫描 **5 项 hooks 通过**，YAML/TOML/JSON 因无对应任务文件跳过。pre-commit 暂存并恢复用户 renv 修改成功，核验 SHA-256 不变。仅在该子进程设置 GIT_CONFIG_COUNT=0，未改用户 Git 配置。

## Harness 对照研究与 Task80.7–80.9 计划

用户已同意 harness 原设计，并明确要求继续学习其他优秀 harness 改进计划。本次完成官方资料对照、设计修订与书面实施计划；**尚未修改实现代码，Task80.7–80.9 均未完成，也未发布**。使用既有 `.worktrees/bio-agent-mvp` / `agent/bio-agent-mvp`，起点 `f790b40`。仅修改本节与三份任务文档，保留原 renv 和 screenshots。

研究覆盖 DeepSeek Harness 的步骤/工具协议与失败恢复、Codex App Server 的类型化生命周期、Anthropic 的按需上下文和长任务验收、OpenHands 的单一状态来源与未结算 action，以及 LangGraph 的重执行/副作用边界。结论落实为八项设计改进：确定性上下文组装、完整原生工具配对、可追溯事件、执行状态分类恢复、共享模型请求预算、无进展停止、证据绑定事实展示和失败轨迹评测。不引入这些框架的新依赖或多 Agent，不把框架文档当作本项目性能验证。

材料见[对照研究](../research/2026-11-24-harness-comparison.md)、[修订设计](../superpowers/specs/2026-11-24-harness-loop-design.md)和[实施计划](../superpowers/plans/2026-11-24-harness-loop.md)。分为三个可分别验收的编号任务：**80.7 输入快照与原生工具闭环 → 80.8 任务记忆、恢复与共享预算 → 80.9 回答校验与端到端评测**。前两项用服务端 flag 显式验收，第三项全部门禁通过后才切换新建 turn 默认流程；既有 turn 固定执行版本。三项结束整体复盘。

文档自检：三份新文档的 **6 个本地相对链接**存在，**3 段 Python 示例**通过 AST 解析，**7 段 PowerShell 命令**通过原生 Parser；无 TODO/TBD/FIXME，任务编号恰为 80.7/80.8/80.9，实现复选框均未勾选。示例只做语法检查，未执行其未来代码；没有运行实现测试、调用真实模型或安装包。验证记录位于 ignored `data/task80-7/plan-validation.json`。提交门禁以收尾补记为准。

**计划交付时下一编号任务为 Task80.7（已在上文完成）**。本次不重新申请相同设计批准；新的付费真实模型验收仍需单独预算。Task80.6 的十次模型尝试额度已经用完。

计划收尾：精确暂存四份文档，`git diff --cached --check` 通过；pre-commit 的合并标记、大小写、文件大小和私钥扫描 **4 项通过**，Ruff/YAML/TOML/JSON 因无适用文件跳过。仅在检查子进程设置临时 GIT_CONFIG_COUNT=0，原 renv 经 hooks 暂存/恢复后的 SHA-256 仍为 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`。

## Task80.6 真实模型论文复现与缺包安装

用户授权真实模型最多 10 次请求、10 元，并在看到九样本、三 lane、limma-voom/CAMERA 与 16 项对照的具体方案后批准统计。使用已保存的 `deepseek-flash` 配置和系统凭据，通过正常聊天 API 完成论文评估、论文准备动作及真实结果解释。来源由外部文献检索核实并提供给 Agent，使用已登记的 Law 正式 v2，DOI `10.12688/f1000research.9005.2`。这是固定论文执行适配器的真实联调。检索第一轮 GEO 目录返回零条，模型随后依据提供的来源评估论文。现有文献搜索和任意论文方法适配的完整自主能力仍需后续独立建设。[论文 v2](https://f1000research.com/articles/5-1408/v2) · [作者补充资料](https://bioinf.wehi.edu.au/folders/limmaWorkflow/)

本轮隔离目录从空缓存实际取得六份公开来源，包括 GSE63310 counts、WEHI 基因集、两份历史注释库及作者 MD/MDS 数据。逐一核验原始 SHA-256。审批前无统计参数文件，批准当前摘要后完成唯一的本轮科研运行 `f24192d7-28da-59a2-903b-cc236176d723`。**16/16** 登记目标在原定精度、容差及区间内通过，**45 个产物**全部重新读取并核对哈希。27,179 个输入基因保留 14,165，Figure 5 四区为 726、861、2,409、10,169。Clu 的 BasalvsLP log2FC 为 **−5.4428768841**，平均 log-CPM 为 **8.8579069086**，BH FDR 为 **2.7038708218e-6**。MD 坐标、P、FDR、样本计数及作者 MDS 坐标的不一致数均为 0，CAMERA 排名核对通过。

本机 R 4.5.2、edgeR 4.8.2、limma 3.66.0 执行统计，版本与论文年代不同。登记实现固定原 voom span 和各图 prior。报告保留网页与历史注释之间的 **395 个符号、54 个染色体标签差异**，并注明 Figure 8 轴方向及本地交互图渲染差异。16 项通过只覆盖登记的数值与图表判据。没有开展 FASTQ 比对或对原生物学结论作独立实验验证。

按用户要求安装缺少的 Glimma，使用 R 4.5 对应的官方 Bioconductor 3.22 Windows 包 `Glimma_2.20.0.zip`，约 8 MB。安装到 ignored `data/task80-6/r-library`，MD5 和实际加载验证通过。本轮统计执行器沿用原登记的本地交互图渲染，新增 Glimma 在统计完成后用于环境补齐。安装器仍由本轮维护脚本执行，Agent 自主调用包安装器的动作尚未接入。官方配置文件读取曾超时，安装随后成功。

真实联调暴露两处实现问题。未选 GEO 时，模型没有收到完整科研能力目录。大型结果摘要按字符截断，且 Clu 三项数组缺少字段名。先复现失败测试，再修改正常聊天上下文，让实际能力在选来源前可见，精简图表重复描述并保留完整 JSON 与全部检查，为 Clu 增加命名字段。真实模型复核后更正旧的 DESeq2 能力限制说法及 Clu 数值读序。对分组高低的额外解释仍出现方向错误，独立读取 metadata 与实际结果 CSV 后向同一真实 Agent 提供证据并纠正。保留此前错误回复用于审计，最终解释不能替代结构化结果校验。

预算记录包含 **10 次模型调用尝试，6 次成功**。9 次请求在 HTTP 审计中预留，另 1 次在输出字段核验时被本地拒绝，4 次失败均未取得供应商响应。成功调用总输入 **69,368 tokens**、输出 **6,234 tokens**。按官方 Flash 峰值非缓存价格保守估算为 **0.0282912 USD**，审计按每美元 10 元保守换算、字节上界预留总计 **1.250802 元**，低于用户 10 元预算。未查询账户实际扣费。早期审计处理混淆 `max_tokens` 与 SDK 的 `max_completion_tokens`，修正后使用未改写的原生产载荷。[官方价格](https://api-docs.deepseek.com/quick_start/pricing/)

隔离证据位于 ignored `data/task80-6/live`，包括 `acceptance.json`、`request-ledger.json`、`budget-summary.json`、`usage.json`、`messages.json`、`corrected-interpretation.md` 及 `artifacts/report.html`。能力缺失红例 **1 failed**，完整摘要红例 **1 failed**，修复后完整后端 **313 passed / 2 skipped**，Ruff 和 mypy 172 源文件通过。未改前端，本轮未发布。8000 首查没有监听，实际验收由开发 worktree 源码的隔离 ASGI TestClient 完成，原生产数据未参与写入验收。保留原用户 renv 改动与 screenshots。下一步为父聊天独立审查本次真实验收和解释可靠性。

精确暂存六个任务文件，适用 pre-commit 五项钩子及 cached diff 检查通过。首次钩子受临时 `GIT_CONFIG_VALUE_0` 空值继承问题影响，恢复补丁也被阻断。按仓库 CRLF 模式恢复补丁后，原 `renv/activate.R` SHA-256 仍为 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`。仅在检查和提交子进程中移除损坏的临时配置计数，复跑全部适用钩子通过。

## Task80.5 对话式数据准备与科研审批

按 [Task80.5 计划](../superpowers/plans/2026-11-23-task80-5-conversational-research.md) 开发。聊天保留研究问题和用户选定的数据集。GEO 检索、来源目录、下载与检查能向同一轮模型提供已保存的证据。用户选择后可以直接获取合适文件，确认样本映射时再核验原始 counts、样本和分组。下载每次记录原文件、来源、字节数、SHA-256 与检查范围。继续沿用 Task80.4 的简洁结果和固定时间线位置。

聊天从本机登记表和运行环境读取方法、必需输入及 R/Python 包版本。科研草案绑定当前轮次和用户消息、方法参数、实际来源及输入哈希、样本映射和 R 包版本。用户可修订或暂停待审草案。已有审批接口在提交固定执行器前重新检查状态、摘要、输入和环境。VCF 和 edgeR 使用现有 ResearchService。已有 DESeq2 审批与统计入口保留。已完成运行的实际结构化摘要及产物供后续聊天解释。

红灯确认旧聊天停在下载确认、缺少科研动作、文件卡仍限制非 counts，并发现两个既有 GEO 哈希分别用于请求去重和发布时选择合同。样本映射后的方案准备改为按原发布合同重新计算映射摘要。真实公开下载从正常聊天发起，模型为 Mock。GSE60450 的官方 SOFT 共 **6,986,139 字节**，原文件 SHA-256 为 `d5e963e35b8bc972660075414c808edc00731c48f84e48832ded275b7afb3bf8`，下载与重新读取一致。在线检查首 **131,072 字节**并识别研究标题，验收脚本独立从完整文件核对 **12 条样本记录**。官方表达 counts 附件的 HTTPS 重定向到 FTP 主机后返回 **HTTP 403**。本次真实下载证据覆盖 SOFT 元数据。证据位于 ignored `data/task80-5/public-geo-soft.json`。[GEO 记录](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE60450)

隔离审批验收使用固定 VCF 与六样本 bulk RNA-seq 夹具及本机 R 4.5.2。审批前没有创建参数文件，过期审批、跨聊天读取、原文件变化、包环境变化与重复批准均按相应边界处理。VCF 批准后报告 2 条输入、保留 1 条，并在聊天中引用真实结果。edgeR 4.8.2 获批后完成 AD 相对 Control 的比较，在 200 个已检验基因中发现 2 个显著基因。基准 `GENE_001` 的 log2FC 为 **+4.1593**，BH FDR 为 **2.62e-70**。审批与数值提取位于 ignored `data/task80-5/genome-approval.json` 和 `edger-approval.json`。

本任务未发布。当前 8000 仍由 PID **59536** 监听，健康检查 200，实际返回的 Agent HTML 与 Task75 组合快照匹配。现有源码是 `data/task75/site_release/release-combined/src`，静态目录是该快照的 `frontend/dist`。Task80.5 的隔离构建位于 ignored `data/task80-5/acceptance-dist-final`。原生产聊天、知识库和统计记录未用于写入验收。下一步由父聊天独立审查 Task80.5。

红灯分别为 GEO 同轮下载 **1 failed / 3 passed**、聊天科研动作 **1 failed / 4 passed**、前端文件卡 **3 failed / 1 passed** 和 GEO 映射进入 edgeR 草案 **1 failed**。最终完整后端 **312 passed / 2 skipped**。两个跳过用例是显式开启的网络测试，SOFT 独立实测 **1 passed**，表达附件试跑记录为 HTTP 403。前端 **178 passed / 49 files**，定向 Playwright **7 passed**。Ruff、mypy 172 源文件、R 探针解析、TypeScript 与隔离生产构建通过。Windows 下使用本机已安装的离线 uv 环境，检查原未提交文件时保留 `renv/activate.R` 和 `screenshots/`。

收尾只暂存 41 个任务文件。适用的 5 项 pre-commit 钩子及 `git diff --cached --check` 通过，3 项无对应 YAML、TOML 或 JSON 文件而跳过。原 `renv/activate.R` 的 SHA-256 仍为 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`。

### Task80.3–80.5 整体复盘

开放文件检查提供数据尺度和格式证据，GEO 时间线把候选、用户选择和检查回复保留在各自的交互位置。新聊天流程延续这些证据进入实际方法与审批。验收已贯通公开元数据和本地统计两条路径。GSE60450 表达附件的当前网络限制仍需独立复核。隔离测试使用 Mock 模型，真实供应商的文件选择与方法建议质量留待批准预算后验证。

## Task80.4 GEO 简洁列表与同轮回复顺序

用户反馈长摘要列表常驻底部，新回答出现在框上方。按[本任务计划](../superpowers/plans/2026-11-23-task80-4-geo-chat-layout.md)修复。现场原聊天确认同一个 turn 在 GEO 搜索后被多次接续，旧实现取 turn 最后一条消息作为资源锚点，导致搜索框随新答复下移。之前跨轮次排序测试未覆盖此路径。

结果以 GSE 编号链接、标题、物种和样本数展示，平台与原文摘要可展开查看。资源锚点固定在该 turn 第一次用户交互段，继续提问后历史搜索自动收起，可重新展开。来源文件的锚点共用同一规则。无可确认归属的旧搜索在已有聊天中默认收起。保留聊天序号选择、元数据检查、分页与后续原审批。

最初定向 **2 failed / 6 passed**，另直接验证同轮顺序红例 **1 failed / 2 passed**。修复后相关 **29 passed**，全量前端 **176 passed / 48 files**，最终同轮接续及重新挂载恢复补验 **8 passed**。TypeScript 与独立生产构建通过。发布包以当前现场提交 e75f422 的前端加本任务五个文件构建，当时 Task75 待独立审查。实现提交 `53c3fe7` 后完成静态发布。13 个新静态文件 HTTP 哈希完全一致，保留旧哈希资源供已打开页面继续读取；11 个数据库 / 58 张表的行数及内容哈希与发布前备份一致。原服务 PID 7104 继续运行发布后台快照。实际在用静态目录为 `data/task80-3/release/frontend/dist`，前端源码基线 e75f422 加本任务五个文件，未一并发布 Task75。通过用户当前 in-app browser 在原聊天验证收起旧结果、展开简洁候选与返回最新答复。实际 DOM 末尾顺序为两条原搜索助手消息、GEO 结果、用户选择、最新回答。截图和核验记录在 ignored `data/task80-4`。首次 HTML 原子替换受 PowerShell 空字符串备份参数影响失败，提供明确备份路径后完成。pre-commit 原适用规则及 cached diff 检查通过。Task80.4 本轮止于已验证的静态发布。

## Task75 知识库自动入库与评测

Task74 接通的是 Agent 对话路由。Task75 按[实施计划](../superpowers/plans/2026-11-23-task75-knowledge-assessment.md)改造独立知识库主页，提供导入并评测、仅入库和直接评测已索引文献。PDF 自动走现有解析、结构分块与向量索引，运行持久化。题集支持可选 SHA-256、PDF 页及唯一原文摘录定位。使用者先导入已有问答，也可下载合成模板。保留文章、Wiki 和知识库管理入口。

检索按本场冻结文献及版本运行。报告分别展示索引覆盖、文档级 Recall@6/MRR@6、评审维度与分母。逐题可核对参考、真实候选、发给模型的实际片段、引用与评审理由。参考只进入评审请求。预算、调用预留、取消、共享索引和结果未知的恢复按持久状态处理。修复旧在线 Agent 评测 `max_tokens/options` 的兼容问题，并检查 DeepSeek 与 Ollama 的 Mock 线载荷。

红灯记录为初始后端 3 failed、主页 1 failed / 1 passed。最终知识库单元 **160 passed in 63.08s**，模型、中台与 API 回归 **160 passed in 34.12s**，Vitest **174 passed / 48 files**，Playwright **8 passed / 1 skipped**。原光学解析浏览器场景需要专用本机文献服务，本轮使用合成 PDF、Mock HTTP 与本机向量库验证。后端有 5 条原矩阵路由 OpenAPI 重复 ID 警告。Ruff、mypy 171 源文件、TypeScript 与隔离构建通过。最终静态文件在 ignored `data/task75/acceptance-dist`，桌面与窄屏截图在 `data/task75/ui`。未调用真实模型、未使用生产论文测试。

已完成独立审查与 8000 现场验收。父聊天对 `fba58a6` 独立运行相关后端 **105 passed in 20.66s**，另通过实际本机向量索引与双模型 Mock 探针。由于旧服务刚完成 Task80.4 静态发布，最终从包含两项实现的 `53c3fe7` 导出 `data/task75/site_release/release-combined`。该快照后端与 `fba58a6` 相同，前端全套 **176 passed / 48 files**，TypeScript 与生产构建通过。Task80.4 收尾 `fb6e9a5` 仅含文档。

按 Task80.4 发布后的现场重新验证与备份，确认执行及等待任务为 0。旧 launcher/server **29792/7104**，切换后 **13240/59536**。新进程沿用原配置和生产数据根。生产 **11 库**，原 **58 表**逐表行数和内容哈希一致，仅知识库新增两个空评测表。13 个静态文件实际 HTTP 哈希匹配，题集模板与评测空态验证通过。父聊天另逐字节核对组合快照 312 个源码文件与提交，独立验证 13 个 HTTP 文件，以及原 58 表的摘要与两张新增表的空态。

真实 Chrome 在 1280/390px 通过首页、评测入口、文章和 Wiki 入口、5 条现有原文链接和布局核验。原文 PDF 的只读请求返回 200 与 PDF 文件头，现场没有已存带引用问答，因此旧问答逐条引用验证仍以工程回归为准。发布验证无写请求、无外部请求、无模型或统计运行。首次切换的启动路径保护识别出 Windows 斜杠写法差异，停服前退出。规范化路径后切换成功。备份、PID、资产和浏览器记录位于 ignored `data/task75/site_release`，父聊天独立资产记录位于 `data/task75/parent-live-http.json`。保留原未提交 `renv/activate.R` 与 `screenshots/`。

### Task73–75 整体复盘

Task73 的有界批量嵌入建立了可重复的本地基线，现有热路径未证明明显提速。Task74 验证了路由归属、兜底与审批边界，真实 Jev 分类质量待校准。Task75 固定当前检索策略及可复核评分合同，合成测试验证工程闭环，真实论文问答质量仍待正式题集。保留原召回、重排和证据选择对照为 Task75.1。下一阶段由项目构建正式参考题集，先冻结文献和人工参考，再开展 Task75.1 对照。当前停在 Task75。

## Task80.3 文字讨论与开放文件检查

用户确认覆盖纯文字生信讨论、实验及分析方案评估、已有结果解释、按目标检索数据与准备方案。统计执行前要求用户确认，关键信息有歧义时先询问。按[本任务计划](../superpowers/plans/2026-11-23-task80-3-input-inspection.md)修正聊天中的旧能力说明，区分当前聊天动作与分析面板已有执行器，避免将 DESeq2 输入合同当作整个平台的范围。

文件入口取消扩展名筛选。文本表按内容识别逗号、制表符、分号、竖线及 gzip 压缩，保留原表头并给出确定性检查与后续建议。文件无法解析时保存检查结论，PDF、ZIP、Matrix Market、VCF 提供相应读取路径建议，普通文字提供有限预览。当前聊天读取最近上传文件的检查摘要、哈希与明确标记的有界预览，其他聊天不读取该文件。统计执行继续核验来源、样本映射和方法适用条件。生成检查追问时保留用户已有草稿。DESeq2 配置在检查后按需展开，实际结果摘要增加基于 QC 的后续建议。

最初后端输入检查 **9 failed**，前端 **1 failed / 5 passed**，结果建议 **1 failed**。最终独立基线快照完整后端 **83 passed in 356.64s**，前端 **31 passed**，1280、390、320px Playwright **3 passed**，Ruff、mypy **166 文件**、TypeScript 与生产构建通过。外部模型均为 Mock，未验证真实供应商回复质量。扩大共享工作树回归的 **32 passed / 1 failed** 来自另一任务编辑中的 assessment 模块导入错误，随后在独立快照验收通过。沙箱 uv 缓存及 Vite 启动受限后使用本机权限重跑。行尾暂存已按 LF 规范校正并保存原暂存备份。

发布前备份当前 **11 库 / 58 表**及静态文件，活跃任务为 0。已从提交 `e75f422` 导出独立发布快照，核对实现文件与验收快照逐字节一致后更新原 8000 服务。launcher PID **29792**、server PID **7104**。`PYTHONPATH` 指向 ignored `data/task80-3/release/src`，页面静态文件位于该快照的 `frontend/dist`；以后重启或发布需注意当前运行源码路径。现场 **13 个静态文件 HTTP 哈希一致**，11 库 / 58 表的行数与内容哈希和备份完全一致。真实 Chrome 在 1280px 与 390px 打开原聊天，确认文件选择器无扩展名筛选、文字草稿可输入，无页面错误及写请求。首轮只读脚本因项目与聊天同名定位超时，限定聊天列表后通过。启动保留本机 R locale 与包构建版本提示，未触发新的模型请求或统计分析。证据和备份在 ignored `data/task80-3`。无法直接读取的二进制格式目前提供识别与读取建议，尚不包含通用二进制全文解析。后续知识路线继续 Task75。原 `renv/activate.R` SHA-256 仍为 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`，其他在途文件保留。

## Task80.2 具体任务名称与真实步骤进度

用户进一步指出列表只有“Bio-Agent 分析流程”，无法理解任务内容及正在运行的步骤。按[Task80.2 计划](../superpowers/plans/2026-11-23-task80-2-task-progress.md)交付具体方法/比较或论文名称、项目/聊天上下文、当前步骤、完成步数与逐步详情。RAG 提供资料及知识库显示名，工作流读取原计划标题和已持久步骤，DESeq2 记录使用已保存比较方向。首页近期任务共用名称与步骤。中台类别保留为辅助信息。

固定 R 执行器在真实操作边界记录 ID 与 UTC 时间，Python 在输入核验及报告发布边界记录事件。事件使用有界 JSONL，按登记顺序与时区校验，未写完末行等待下次刷新。科研运行区分实际进行、完成、失败、中断和未开始，完成数依据已结束步骤计算。可选通路、签名注释及基因空间统计随计划纳入步骤。新日志加入已发布产物与 manifest 哈希。旧运行保持原保存的完成信息及产物数，详情说明分步时间未保存。工作流各步已有状态可读，未知的分步时间保留空值。

实现前 API **5 failed / 5 passed**，新增进度模块缺失导致 1 个预期收集错误，前端 **1 failed / 6 passed**。收尾另补出重存观测记录的红例，发现派生计数进入持久字段后无法按严格合同重读，修正为运行 JSON 排除进度视图，读取时从事件派生。最终中台 API、步骤合同、状态映射及工作流回归 **65 passed**；全部真实 R 科研回归 **12 passed**，逐例确认完成的阶段序列完整。Vitest **172 passed / 48 files**，桌面/手机中台进度刷新及原科研审批流程 Playwright **6 passed**，Ruff、mypy **165 文件**、TypeScript、独立 Vite 构建与 R 解析通过。R 解析初次受沙箱影响在 stats 命名空间加载失败，完整本机环境重跑通过并保留本机 renv/locale/包构建版本提示。

独立公开数据回归复用已验收的 Law v2 输入，使用测试审批而非原工作区运行。记录完整 **14 个阶段**，轮询中台可见实际 Figure 操作；**16/16 数值对照通过**，新增步骤日志后 **45 个产物**下载成功。证据在 ignored `data/task80-2/paper-acceptance/acceptance.json`。原方法参数与统计实现按既有数值验收核对。

发布前确认无活跃任务，备份当前 **11 库 / 58 表**及静态文件，更新同一 8000 服务。首次发布 launcher PID 58284、server PID 22908。重存修正的收尾保护检测到新增 2 轮聊天、4 条消息及 2 条用量，保留服务后在独立 `live-final` 目录备份最新状态。再次确认空闲并核对最新哈希后重载，最终 launcher PID 33680、server PID 57120。发布后最新基线的所有表行数与内容哈希完全一致。真实 Chrome 核对 10 条科研任务的具体名称、项目/聊天、完成步骤与产物信息，刷新及手机布局通过。13 个静态文件 HTTP 哈希吻合，原论文 14 面板报告可读，验收写请求与页面错误均为 0。证据与截图位于 ignored `data/task80-2/live`，最新数据库备份在 `data/task80-2/live-final`。原 Task80.1 记录的两项在线评测兼容性失败继续独立跟踪。

收尾核对原 `renv/activate.R` SHA-256 为 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`。适用 pre-commit、精确文件清单与提交结果以 Git 收尾证据为准。本轮止于 Task80.2，后续知识路线继续 Task75。

## Task80.1 中台与 Agent 任务接通及统一现场

用户反馈新页面为空且 Agent 任务未在中台显示。现场确认原 8000 无监听，8342 使用独立验收数据库。中台 snapshot 原只读取 RunRepository 和 RAG，遗漏 ResearchService 与 WorkflowStore。按[Task80.1 单任务计划](../superpowers/plans/2026-11-23-task80-1-control-center-integration.md)增加 `research` 和 `workflow` 两个只读来源，工作流只展示最新修订，首页指标覆盖三类 Agent 任务。详情保留来源记录证据语义，各来源故障独立显示。重新打开分析面板时收起新建表单，首屏展示既有历史和运行结果。

实现前后端 **6 failed / 4 passed**，前端 **2 failed / 8 passed**，均复现任务遗漏、标签或指标错误。另两项桌面/手机浏览器红灯复现历史首屏可见比例为 0。修复后直接受影响的中台 API、状态映射及工作流回归 **60 passed**，Vitest **171 passed / 48 files**，桌面与手机端中台/科研流程 Playwright **4 passed**。Ruff、mypy（163 文件）、TypeScript 和独立 Vite 构建通过。沙箱测试在启动阶段停滞后中止，完整本地权限重跑取得上述结果。默认 pytest 的同名模块收集冲突通过 `--import-mode=importlib` 处理。

扩大运行中台全目录时得到 **91 passed / 2 failed**。两项失败均为已有在线 Agent 评测的 InputBoundModel 不接受聊天层传入的 `max_tokens` 或 `options`。使用 `git archive HEAD` 提取修复前源码，在独立目录重跑原两例，同样 **2 failed**。记录于 ignored `data/task80-1/baseline-evaluation.log`。该兼容性问题仍待后续编号处理，任务可见性与本次只读现场验收已通过。

现场发布前备份原 **10 个数据库 / 54 张表**及旧静态文件，确认活跃任务为 0。将 Task70、79、80 的 **3 个验收项目 / 10 条完成记录**按原 ID 导入原工作区，保留审批及逐文件哈希。导入项目分别为 Public RNA-seq verification、Task 79 公开数据验收、Task 80 论文逐图验收，其中 Task70 同时含合成输入的批次校正验收。恢复统一 [8000 中台](http://127.0.0.1:8000/control-center/) 与 Agent、知识库，launcher PID 26348，server PID 60312。启动后 **11 库 / 58 表**，原有各表的所有行逐行哈希一致，项目和聊天各增加 3 条。所有已存科研产物下载 SHA-256 核验通过。

真实 Chrome 验收读取到 **8 个项目、1 个知识库、5 份资料、3 个模型配置**。中台可按来源筛选 10 条完成的科研流程，包含 Law v2；从中台进入 Agent、重载历史、打开 14 面板报告以及原知识库选择均通过，13 个最终静态文件逐项 HTTP 哈希一致。验收页面写请求与浏览器错误均为 0。首两轮现场脚本分别遇到异步指标占位值及将原生 option 当成可见文本的问题，修正脚本后完成最终验收。截图、数据库备份、导入清单及 `browser-acceptance.json` 位于 ignored `data/task80-1/live`。R 启动预检保留本机 locale 及包构建版本警告，统计执行结果沿用原任务已验收记录。

原 `renv/activate.R` 收尾 SHA-256 为 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`。精确暂存、适用 pre-commit 与 cached 检查的提交证据见 Git。后续论文知识路线继续 Task75，新增工具路线按原编号安排；本次止于 Task80.1 现场修复。

## Task80 Law 等 RNAseq123 正式 v2 逐图复现

工作台可按 DOI `10.12688/f1000research.9005.2` 查看正式 v2 的逐图计划。准备原数据后需要人工审批。固定 R 流程从 GSE63310 的 9 个作者样本及三个测序 lane 开始，产出全部 8 幅图的 14 张静态面板、两份可离线打开的交互图及样本、设计阵、voom、差异和 CAMERA 表。审批摘要绑定准备输入、R 与 Python 实现、逐图判定配置和交互脚本。[实施计划](../superpowers/plans/2026-11-20-task80-law-rnaseq123-reproduction.md) · [正式 v2](https://f1000research.com/articles/5-1408/v2)

最终 Chrome 从空缓存实际取得 GEO counts、WEHI 基因集、两个历史 Bioconductor 注释库和两份作者对照数据，验证 6 个来源哈希。待审期间报告 404，旧审批摘要 409。人工批准后 **16/16 项对照通过**，导出 **44 个产物**并逐一核对下载 SHA-256。刷新可从历史打开报告，断网浏览器能操作两份下载后的 HTML。27,179 个原始基因中保留 14,165，Figure 5 四区为 726、861、2,409、10,169。Figure 6 Clu 的 log2FC 为 −5.442877，BH FDR 为 2.7039e-6。MD 的 56,660 个统计值、127,485 个样本值及 MDS 的 72 个坐标按作者精度逐项吻合。三组 CAMERA 各前五名与原文吻合。

R 4.5.2、edgeR 4.8.2 和 limma 3.66.0 使用旧版 voom 的固定 0.5 span。Figure 3 按 PDF 锚点使用 prior 0.25，作者在线 MDS 数据以 prior 2 核对。Figure 6 依据历史 Bioconductor 注释和 PDF log-CPM 重新绘制，交互页面可切换到作者线上数据的原始 count 标度。线上注释按 Entrez 对齐后有 395 个符号、54 个染色体标签与原版不同，报告保留此差异。新版 Figure 8 的轴从负到正，方向标签与统计量一致。配置包含每个面板的比较精度，报告区分该处渲染差异与数值证据。

后端回归 **37 passed**，Vitest **169 passed**，1280px 和 390px 浏览器回归 **2 passed**。Ruff、mypy（163 文件）、R 解析、锁文件版本核验及 TypeScript/Vite 隔离构建通过。初始 DOI 红例返回 422。旧式 WEHI `x-gzip` 传输的两项红例在有界解码与校验后转绿。首轮浏览器离线演练遇到 Y 维度选择器歧义，改用精确控件名并在最终空缓存运行中重验。报告和证据保存在 ignored `data/task80`，隔离预览项目「Task 80 论文逐图验收」位于 [8342](http://127.0.0.1:8342/agent/)。本任务到固定版本的整篇图版验收，后续论文可按编号逐一登记。

[逐图报告](http://127.0.0.1:8342/api/v1/workbench/conversations/8154a16f-4a12-4b10-a0ec-d588c93256bf/research/0dbb421c-7fcc-4313-8961-ba1556575f32/artifacts/report.html) · [比较 JSON](http://127.0.0.1:8342/api/v1/workbench/conversations/8154a16f-4a12-4b10-a0ec-d588c93256bf/research/0dbb421c-7fcc-4313-8961-ba1556575f32/artifacts/figure-comparisons.json)

## Task74 TypeSafe Jev 意图路由

按[本轮实施计划](../superpowers/plans/2026-11-20-task74-jev-routing.md)接入正常 Agent 发送入口。设置「模型与 API」可管理独立 TypeSafe 凭据、开关和固定版本。配置默认关闭。对启用的合格新 turn，判定论文、当前聊天学习回顾和执行三个轴，记录实际采用的路线、原因、概率、模型版本和固定知识范围。关闭、未配置及供应商故障沿原路由。每轮外呼最多一次，取消传播到 HTTP。轮换用版本化引用，配置 owner 的事务从同一版本读取型号与凭据。SQLite 提交失败保留原密钥，旧引用清理可重试。

文献分支使用选定库、索引版本或证据包。明确要求比较论文再草拟计划时，同一轮先给出已核验引用，再复用原冻结包或从本轮实际引用派生有界方法包，走原工作流规划与审批。原选项和冻结字段保留。来源失效阻断草案发布或新草案的首次批准。缺资料和未交付子意图在聊天中显示。个人回顾限当前聊天的可见记录。统计执行仍要人工审批。

实施前得到 3 个预期 API 红灯（设置 404、两条正常发送未生成知识卡）及 1 个前端路由状态红灯。最终离线后端定向及回归 **282 passed**，包括独立配置库与工作台库、提交故障、在途轮换、取消/重启/重送、GEO、MCP 恢复、文献卡与草案、来源撤销及既有真实 DESeq2 回归。前端 Vitest **169 passed / 48 files**（2 workers），Playwright **8 passed**（1280px 与 390px），Ruff、mypy **161 个源文件**、TypeScript/Vite 隔离生产构建通过。默认并发前端测试出现一次侧栏用例失步，串行控制负载后全量通过。一次后端全回归遇到 GEO 排队超时，独立重跑全量通过。

真实 Jev 分类准确率、阈值和账单待实测。测试使用合成文本、内存凭据库和 Mock HTTP。保留 Task79 提交及工作树中其它路线的在途改动。父聊天独立验收结果见下段，论文知识路线的下一编号为 Task75。

父聊天已对实现提交 `a4a873f` 独立验收。审阅实际HTTP合同、配置与工作台的数据库边界、版本化凭据、路由分派、派生方法证据和审批回源，指导修正了数据库连接/行类型接缝及自定义API地址。独立运行Jev合同、凭据事务、路由策略、正常发送和原工作台知识库测试，结果 **67 passed in 34.63s**，`git show --check a4a873f`退出0。适用前端/静态/构建与pre-commit结果见本任务执行记录。接受Task74工程交付，真实TypeSafe分类质量与阈值仍待有界实测，开发版尚未发布到现有服务。原renv哈希保持 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`，其他科研路线在途改动保留。本聊天停在Task74，下一Task75按一次一个编号执行，75后进行73–75整体复盘。

## Task79 多组学工作台与公开数据

按[本轮实施计划](../superpowers/plans/2026-11-20-task79-multiomics-workbench.md)交付 10x Visium 单切片、定量蛋白质组双组 limma、已有 VCF 描述性质控和公开数据发现。新流程沿用人工审批，审批摘要绑定输入及固定 R 模块的哈希。自动导入另绑定公开来源、处理方式和下载哈希。已知来源的 10x 及蛋白数据也可整理后上传，手动准备过程和输入哈希记录在验收证据中。直接导入当前使用 Ensembl release/115 的人类示例。GEO 实际返回 GSE60450。PRIDE 现场代理 TLS 握手超时，工作台显示目录暂不可达并保留 PXD000561 已核对条目和上传入口，响应解析与降级另由 Mock 验证。

在 R 4.5.2 和隔离本机浏览器实跑以下三个公开案例。审批前产物请求返回 404，审批后逐项核对了下载哈希。重新打开工作台后，从历史恢复三份报告。

- 从目录选中并直接导入 Ensembl 人类 GRCh38 VCF。173 个保留位点，144 个转换、29 个颠换，Ti/Tv 4.9655。该文件只有位点，样本 GT 的相位和部分缺失由合成用例核对。[Ensembl 公开文件](https://github.com/Ensembl/ensembl-vep/blob/release/115/examples/homo_sapiens_GRCh38.vcf) · [本机报告](http://127.0.0.1:8341/api/v1/workbench/conversations/e67b4ede-ff22-4b3f-9c4c-57de93550e3e/research/14dc306e-2b90-4217-8c32-7b753f542bc1/artifacts/report.html)
- 上传 10x V1_Mouse_Kidney 过滤 MEX 和旧版组织坐标。1,438 个输入 spot 经门槛保留 1,434，得到 5 个基于表达 PCA 的探索性域。Slc34a1 的 Moran’s I 为 0.7859，使用 6 个像素坐标最近邻的二值对称并集，无推断检验。[10x 数据页](https://www.10xgenomics.com/datasets/mouse-kidney-section-coronal-1-standard-1-0-0) · [本机报告](http://127.0.0.1:8341/api/v1/workbench/conversations/e67b4ede-ff22-4b3f-9c4c-57de93550e3e/research/e301abc0-c50a-4a5b-b0b3-7de98f181c40/artifacts/report.html)
- 上传 DEP UbiLength 作者修订 `b425d8d0db67b15df4b8bcf87729ef0bf5800256` 的 Ubi4 与 Ctrl，每组 3 个样本。先排除反向、污染和仅靠位点鉴定的蛋白行与重复或空的蛋白组 ID，保留 MaxLFQ 线性强度。仅做 log2，输入 2,907 行，受检完整案例 1,197，BH FDR 0.05 下 163 行显著。[DEP 数据说明](https://bioconductor.org/packages/devel/bioc/vignettes/DEP/inst/doc/DEP.html) · [本机报告](http://127.0.0.1:8341/api/v1/workbench/conversations/e67b4ede-ff22-4b3f-9c4c-57de93550e3e/research/8e145335-bb9e-49c7-8d0f-c11895943392/artifacts/report.html)

后端定向回归 **31 passed**，Vitest **166 passed**，1280px 和 390px 工作台浏览器回归 **2 passed**。Ruff、mypy（158 个源文件）、R 解析和隔离 TypeScript/Vite 生产构建通过。已核对锁文件的 Matrix 1.7-5、irlba 2.3.7、RANN 2.6.2 与 limma 3.66.0 均对应实际 R 环境。受限沙箱的 uv 缓存写入失败及 pytest 启动停滞改用同一工作树内的隔离目录重跑。首轮真实浏览器脚本在刷新后过早读取异步历史，待历史加载后重验 3 条通过。验收记录及截图在 ignored `data/task79/browser-acceptance.json` 和同目录，隔离预览位于 `http://127.0.0.1:8341/agent/` 的「Task 79 公开数据验收」项目。保留已有 `renv/activate.R`、`screenshots/` 和另一路 Task74 在途文件。下一步由原窗口独立验收本提交，后续路线继续各自按编号推进。

## Task73设计纠正与Task74前置核验

用户指出Jev身份被误解，要求查清再开始。重新核对仓库2026-11-11个人文章设计及TypeSafe官方介绍、模型、RAG片段分类、记忆示例后确认，目标为TypeSafe Jev决策模型。已纠正[总体设计](../superpowers/specs/2026-11-20-personal-knowledge-network-design.md)中“将jev解释为意图识别层”和“首选继续用聊天模型路由”的错误设定。Task74目标调整为Jev适配器与受约束意图路由，现有路由作为比较基线和显式故障兜底。Task75优先评估Jev证据分类，个人图的持久化和学习状态由应用维护。

TypeSafe当前公开接口为 `/v1/systemone`，模型页列出 `jev-1.14.0`。Hugging Face AutoTrust同名开放模型为独立实现，供应商与权重需明确区分。以上仅资料与设计核验，Jev接入及本地实际分类效果尚未实现或验证。Task73已提交的批量嵌入实现和真实基线记录仍有效。本次仅修正文档，不领取Task74实现。

## Task70 工作台直接执行科研流程

用户本轮调整了论文路线的优先级，要求先把统计分析实际接进工作台。按[本轮 Task70 计划](../superpowers/plans/2026-11-20-task70-workbench-research.md)交付独立的「分析流程」入口。用户上传数据、核对计划并审批后才执行固定 R 程序。运行历史、表格、PNG、HTML 报告和软件版本可从工作台打开，审批绑定输入和脚本哈希，下载校验产物哈希。

- **bulk RNA-seq** 支持 edgeR QL 和 limma-voom 双组原始 counts，可选批次协变量和 GMT 富集。独立批次校正生成校正前后 PCA 及校正 log-CPM，可指定保留生物分组。通路 ORA 可独立接收差异表，也可接在两种差异分析后，以上下调分别计算。
- **单细胞 RNA-seq** 处理单份 10x Matrix Market 基因表达矩阵，执行质控、过滤、归一化、高变基因、PCA、邻居图、聚类、UMAP、探索性标记基因及可选签名注释，导出 RDS、质控和结果表。多样本整合、双细胞识别与轨迹分析尚待接入。
- 公开 GSE60450 的 4 个样本在两种方法中分别测试 14,897 个基因。用匹配物种及 Entrez ID 的小鼠 Reactome 基因集，检验 1,626 条通路。独立 ORA 对 limma-voom 表的结果与接续运行一致，共 155 个显著方向结果。公开 10x PBMC 输入 1,222 个细胞，质控后保留 1,114 个、12 个簇，标记基因表 32,423 行。批次及候选签名用合成数据验证。
- 首先得到新端点 404 和单独批次方法 422 两个预期红例。最终新流程及现有工作流、审批和 R 启动器回归 48 通过，前端 Vitest 166 通过，最终桌面及手机宽度浏览器 2 通过。Ruff、mypy（157 文件）和隔离 TypeScript/Vite 生产构建通过。
- 已启动独立本机预览 `http://127.0.0.1:8340/agent/`。浏览器读取了四份公开数据的实际结果，并从表单完成合成输入的审批、真实批次校正和 PNG/HTML 检查。产物及浏览器截图在 ignored `data/task70-workbench`。现有 8000 服务和用户数据继续使用原环境。

本机使用 R 4.5.2、edgeR 4.8.2、limma 3.66.0 和 Seurat 5.5.0。原论文路线仍需按论文和补充材料建立逐图逐面板任务，然后核对结果。整体论文全部图的复现仍未完成。独立聊天的 Task73 和计划中的 Task74 继续单独跟踪。

## Task73 论文知识与个人知识网络首阶段

用户在本聊天明确要求预处理论文知识库接入 Agent、按意图选择 LLM/RAG，以及结合用户学习与对话形成个人知识网络。按[总体设计](../superpowers/specs/2026-11-20-personal-knowledge-network-design.md)调整本路线优先级，本轮实施 **Task73 有界批量嵌入与离线基线**，沿用[独立计划](../superpowers/plans/2026-11-20-task73-batched-embedding.md)。Task70–72 论文复现路线保留，工作区另一路 Task70 在途文件独立保留。本路线下一任务为 **Task74 Agent 意图路由**，随后75证据选择、76来源图、77学习回写、78空间界面，每次一个编号，73–75 后整体复盘。起点 `c1ac582`。

E5 现在真正按最多8个窗口前向推理，使用padding mask，按所属文本合并原有480-token窗口，保持query/passage前缀、池化公式和embedding identity。先红 **4 failed / 2 passed** 复现17条输入触发17次前向，修复后新增 **6 passed**。原文切分/检索、混合检索及工作台知识接入合并回归 **50 passed in 18.91s**，Ruff通过，mypy **155 source files** 通过。

真实本机 E5/Qdrant 离线验收使用12个合成方法段落，输出12个片段。首次初始化 **9.272s**，切分 **0.075s**，热路径3轮中位串行 **0.920s** / 批量 **0.918s**，比值 **1.003**，无明显提速。片段向量最大绝对误差 **5.22e-8**，中英/空文/长窗口 query与passage探针最大误差 **1.27e-7**，建库/核验/关闭 **0.635s**。证据在 ignored `data/task73/acceptance/report.json`，脚本 `scripts/verify_embedding_batching.py` 可复跑。数据只代表本机合成语料，生产PDF瓶颈和回答质量仍需后续测量。

个人图采用带来源和项目范围的节点/关系，自动记录讨论和候选，用户表示理解时单独记录self_reported_understanding。该图、重排和新路由尚待各编号实现，Task73只有嵌入变更及性能基线。现有8000服务仍运行原版本。保留原 `renv/activate.R`，SHA256为 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`，以及未跟踪screenshots与其他聊天在途文件。精确暂存、适用pre-commit、cached检查与提交结果以收尾Git证据为准。

## Task69 聊天工作流

通过[实施计划](../superpowers/plans/2026-11-20-task69-chat-workflows.md)接入对话规划、审批和运行进度。模型只能生成带类型的待审工作流。后端核对对话数据、所选证据及明确工具要求，普通提问不会改变现有方案。用户可以通过对话提出修订，修改 FDR 保留原来指定的工具版本，修订仍要批准。

后台调度独立于聊天页。用户批准绑定的版本和摘要后，服务推进步骤，重开聊天可读取当前状态、QC 和实际产物。桌面与手机浏览器用例核对了确认前无批准、确认后只提交一次、迟到状态不会覆盖完成以及重开后能打开结果。聊天计划使用 Mock，在隔离 API 中实际执行了 DESeq2 1.50.2；批准前无尝试，修订后的 FDR 0.10 实跑 QC PASS，PCA 和 HTML 下载哈希一致。后端回归 **185 passed**，前端 **166 passed**，定向浏览器 **8 passed**，Ruff、mypy 和构建通过。构建和验收保存在 ignored `data/task69`，现有服务未发布。

## Task67–69 整体复盘

已经贯通能力与用户约束、持久审批和多步骤执行、对话规划和结果回查。对话不持有统计执行权限，工作流按实际运行记录和产物更新。当前已验证执行器仍为双组原始 counts DESeq2，工作流样本用于工程验收。目标论文的全文与补图还没有生成，下一编号 **Task70** 从公开论文及补充材料提取逐图逐面板的输入与方法证据。Task71 量化核对，Task72 实际公开论文验收。

## Task68 可恢复多步骤工作流

按[单编号计划](../superpowers/plans/2026-11-20-task68-workflow-runs.md)交付。Bio-Agent 后端持久化计划版本、步骤、审批与事件。审批绑定当前修订和计划摘要；输入哈希、工具版本和依赖完成情况核对后才提交步骤。每个实际分析复用现有 DESeq2 审批与执行，发布的产物引用带子运行 ID 和 SHA‑256。流程重开可继续观察原子任务，已绑定但结果不明的步骤等待核对；绑定前中断可用新修订重新批准。旧版本保留，只复用仍可验证且上游未变的完成步骤。

实际通过应用 API 创建两步合成 counts 工作流。批准前没有分析目录，批准后重建应用并按依赖完成两次真实 DESeq2；两步共下载并校验 6 个声明产物（2 个结果表、2 张 PCA、2 份 HTML 报告），保留了 2 个独立子运行和事件。测试使用隔离数据库及本机 R，不调用真实模型。

后端工作流与旧聊天审批回归 **44 passed**；最后崩溃重试补修后工作流单元 **33 passed**。Ruff 和 mypy（153 个源文件）通过。部署暂未执行，用户工作区原 `renv/activate.R`、`screenshots/` 保留。当前执行仅有验证过的 DESeq2 适配器；其他能力需要对应的输入合同与验收。

用户把最终目标明确为使用 Bio-Agent 完整复现一篇真实生信论文并生成全部图。首选候选为 Peixoto 等 2015 年的复杂 RNA-seq 研究，作者提供了输入、原始 R 方法和主图复现材料；每幅主图、附图及其面板仍需逐项登记。Europe PMC 全文 XML 下载超时，当前没有该论文的复现运行。下一编号 **Task69** 为聊天规划、审批和进度接入，之后按路线补证据、图表对照及真实论文验收。[原文](https://doi.org/10.1093/nar/gkv736) · [作者复现材料](https://github.com/drisso/peixoto2015_tutorial)

## Task67 指定工具与真实分析验收

Task67 沿用[实施计划](../superpowers/plans/2026-11-20-task67-tool-constraints.md)。能力目录从原 DESeq2 合同和 MCP 发现状态读取。明确指定的工具在创建计划前校验，版本或修订不匹配时报告缺口。已验证 MCP 同名工具分属不同服务，断开、禁用、发现移除和 schema 变化可见。只向浏览器返回公开合同，方法证据限当前对话所选引用；统计执行继续走原审批。当前可执行分析为双组原始计数 DESeq2。

聊天审批显示工具、比较方向和参数，结果区显示运行状态、QC、报告、差异表和图，额外产物按需打开。额度详情保留估算、窗口和压缩按钮。真实运行发现页面原来读取了列表接口的 QC 字段，已改为读取单次运行的 `qc.status`，并用浏览器用例校验。

隔离环境使用 6 个样本、200 个 feature 的固定合成矩阵。R 4.5.2 / DESeq2 1.50.2 在关闭及开启效应量收缩的两次运行中均为 QC PASS。批准前没有统计 attempt，批准后均为 COMPLETED。两次均输出 200 行结果，`GENE_001` 在 AD 相对 Control 的 log2 fold change 分别为 +4.155 和 +4.139；核对输出的 DESeq2 版本、PCA、HTML、QC 和每个下载项的 SHA‑256。原文件位于 ignored `data/task67/acceptance`，只做 Mock 模型和本地固定数据验证。

最终后端 **221 passed / 1 skipped**（Windows 无目录符号链接权限），Vitest **165 passed / 46 files**，Playwright 定向宽窄屏 **12 passed**，全仓 Ruff、mypy **149 个文件**、typecheck 和隔离生产构建通过。精确暂存的 pre-commit 及 `git diff --cached --check` 为提交门禁。原 `renv/activate.R` 和未跟踪 `screenshots/` 保留。已有产品复核仍在[调研记录](../research/2026-11-20-agent-product-review.md)。

本轮完成本地开发与验收，尚未发布到 8000。GSE287471 和真实供应商联调未在本轮验收。下一编号任务为 **Task68 可恢复多步骤工作流**，Task66 长期事实继续后移。

## Task65 可恢复的上下文压缩（已发布）

2026-11-20用户明确“允许发布新版并打开页面”后完成发布。现场8000无监听/无活跃任务，在全新ignored data/task65/live-20261120备份10库51表及旧dist，保留此前备份。验证13个已测试产物hash后以原脚本隐藏启动launcher7716/server27612。health200，13静态HTTP/hash一致；原chat只读计量200且compression_enabled=true，29条消息保留，估算35,851/131,072约27%。schema3→4仅新增两个空摘要/attempt表，原51表所有行与内容摘要完全保持。已在可见浏览器打开原聊天并展开额度详情，确认“压缩当前聊天”按钮及自动压缩说明；未点击压缩、发送消息或触发模型/统计分析。页面作为用户查看结果保留。

实现独立提交`4579659`，23文件精确pre-commit适用hooks/cached检查通过。2026-11-19的发布曾因明确授权不足被自动审批拒绝，备份和当时schema3保留在data/task65/live，没有绕过。随后用户明确授权，最终发布/迁移结果以本节首段为准；只执行启动脚本R依赖预检，没有收费模型/R统计分析。

本次只实施Task65，沿用[独立计划](../superpowers/plans/2026-11-19-task65-compaction.md)。SQLite schema3→4追加摘要/attempt两表，原消息保留。统一投影使用有来源滚动摘要、按token预算保留完整近期turn、当前GEO及权威run/plan/待审批状态；不可压缩下界先检查，旧工具结果可确定性缩减和按所属ID回查。模型输出强类型、来源hash/revision/CAS、取消/重启中断、同选区失败去重和有界overflow重试均有Mock验证。前端提供手动入口、压缩状态和前后额度，原草稿保留。

独立审查发现的问题已补测试修正，最终无P1/P2阻塞。原始红绿/环境失败、模型调用界限和验证证据详见[Task65 review](../reviews/2026-11-19-task65-compaction.md)。最终受影响后端289通过/1环境skip，前端46文件165通过；完整浏览器64通过/5原环境skip，上传/GEO审批单独18通过，mypy145/Ruff/typecheck和13文件构建通过。保留原renv改动及screenshots，不触碰真实聊天任务。

下一编号任务为Task66长期事实；Task67–72仍只有路线，未实现。Task64–66整体复盘在66完成后进行。本次没有真实供应商摘要质量或新统计方法验收，原文仍有1024条/2MiB显式验证上限。

## 指定工具与论文复现需求细化（仅设计/路线，未新增执行能力）

用户进一步明确：能指定工具，由文献与方法经验指导完成整段分析，直至整篇文章的计算复现。已核对当前AnalysisPlan仍只支持DESeq2，MCP网关已有schema/revision/调用确认，文献已有可定位EvidenceBundle，但没有任务级多步骤WorkflowPlan/Run，现有ToolLoop每轮8动作/120秒不能承担整篇长期任务。不能把MCP/Skill或方法问答算作整篇复现能力。

已细化[平台设计](../superpowers/specs/2026-11-19-bioinformatics-platform-design.md)，并新增[Task67–72实施路线](../superpowers/plans/2026-11-19-research-workflows.md)：工具必选/优先/自动约束、方法证据分类、持久化依赖图与DESeq2/MCP适配、聊天规划/进度、论文逐图表目标、比较报告和真实公开论文验收。原文未述参数与替代方法不能冒充作者方法；只完成一小段不算整篇复现；结果成功计算与科学复现结论分别验收。

本轮只提交文档与核对结果，没有上线新工具、实现Task67–72或运行论文分析。Task65压缩、Task66长期事实仍按原顺序作为下一实施任务；本路线保留依赖关系，用户明确调整优先级时再更新领取。下面47.5记录的是实际已发布修复，不得与本设计混淆。

文档核验：4份文档的76个本地链接存在，Task67–72编号连续且没有被误勾为实现；精确pre-commit适用钩子通过。没有产品代码变更，不运行产品/统计测试；原renv哈希保持、screenshots不处理。

## Task47.5 对话式 GEO 与上传接续（已发布）

679038f已发布到8000：再次确认无活跃后备份10库51表及旧dist，原脚本隐藏启动launcher51520/server40896。health200、13个静态文件HTTP/hash完全一致，原chat上下文API200/no-store，29条原消息保留，空草稿请求估算35,241/131,072约27%，含GEO估算17,577；窗口1,048,576。上线前后所有51表行数与内容摘要相同。没有供应商模型请求、R统计分析、消息提交或任务取消；启动脚本仅R依赖预检。用户刷新可使用此版，详细证据在ignored data/task47-5/live及本任务review。

用户提供真实失败对话并明确要求全领域生信平台，当前优先级先修已有链路，覆盖原下一Task65。按[单任务计划](../superpowers/plans/2026-11-18-task47-5-conversational-geo.md)修复中文紧邻GSE漏识别、当前列表序号/委托选择、来源文件/样本上下文与完整紧凑索引；沿用搜索revision/provenance，元数据选择不下载。主输入框接续普通WAITING_USER澄清并可携带上传附件，修复原来创建新轮次遭TURN_BUSY的断点；保留专用工具审批和最终分析审批，当前来源可以直接引用。

最终分组后端231 passed/23.30s + 上传规划10 passed/96.44s（外部模型Mock）；前端163 passed/46文件/6.27s、typecheck和mypy143通过、Ruff通过。初始红例、Mock预算接口不兼容、并发解析超时及一次单独GEO规划失败，均保留在[review](../reviews/2026-11-19-task47-5-conversational-geo.md)；不把重跑成功说成首次全部通过。全浏览器63 passed/5原skip，新增主输入框选择/原审批链定向2 passed（重复原场景不加总）；13文件release-dist构建通过，Agent脚本agent-BEpSjMZw.js。19文件精确pre-commit通过，提交与现场结果另记。

修复前只读现场10库51表无活跃；8000无监听、原进程已不存在。发布已按本节首段完成；没有停止其他服务。原renv哈希保持、screenshots未处理。

用户“所有已知分析”已形成[全领域能力提案](../superpowers/specs/2026-11-19-bioinformatics-platform-design.md)，用能力注册合同与逐模块验收扩展；没有伪称现已安装或可执行所有方法。下一编号任务仍为已批准记忆方案的Task65（可恢复压缩），然后Task66（长期事实）；平台注册/领域执行器需要各自编号计划与验收，不混入本次补修。

## Task64 统一上下文与额度圆环（已发布，压缩/长期事实未实施）

a44113e已发布到本机8000：临近再次确认无活跃、备份10库51表及旧dist后原脚本隐藏启动launcher17460/server65324。health200，13个静态文件本地/HTTP SHA256一致；原chat计量API200/no-store，21条历史+空草稿共22条，估算31,228/131,072约24%，含当前GEO，模型窗口1,048,576。发布后全部51表行数与内容摘要完全保持、无活跃任务。仅原脚本R依赖预检，无模型消息/R统计分析/取消任务；用户刷新可见圆环。全部证据在ignored data/task64/live与本任务review。

用户批准开始，按同编号[实施计划](../superpowers/plans/2026-11-18-task64-context-meter.md)交付主聊天ContextRequest、容量来源/输出预留、只读语义POST预览、context.updated安全事件和额度圆环。共享请求构建计入system/工具schema/完整非partial历史/GEO/草稿，每次工具续轮重算；已替换主聊天20条/64KiB静默截断，读取1024条/2MiB或输入预算超出则明确停止供应商请求。圆环明确保守估算，1M型号与131,072应用预算分开；未知不显示百分比，模型切换/迟到响应/失败重试/配置保存及宽窄屏覆盖。自动摘要/长期事实尚未实现，80%仅提示；下一Task65可恢复压缩，之后66长期事实，先分别细化计划/失败测试。

先红后绿，扩展Python192 passed/25.43s；前端161通过、最后阈值文案后定向21/typecheck/全新release-dist13文件通过，Ruff/mypy143通过，完整浏览器63通过5原环境skip/55s，1280/390截图已目视。原fixture、沙箱停滞、两个错误测试文件名、两次移动端导航失败均保留在[review](../reviews/2026-11-18-task64-context-meter.md)，不隐藏。24文件精确pre-commit/cached检查通过后独立提交a44113e，原renv哈希保持；现场发布以本节首段为准，未把Mock测试当供应商质量验收。

### Task64 设计来源

用户要求参考DeepSeek Harness和Pi。固定核对Harness ca33fd6843b205e279c7ccb6cb73a472c78f5760与Pi 05fd3fbda0bbb9a1c7a76e4bf92ab58ed77c8d94的压缩/计量/会话源码，形成[调研记录](../research/2026-11-18-harness-context-memory.md)，修订[设计稿](../context-and-memory-proposal.md)：统一模型请求与额度快照、按token保留近期原文、输出预留/安全余量、usage锚点失效、可恢复压缩attempt和CAS、长期事实单独管理。上游默认与Bio-Agent建议明确区分，SQLite继续使用；不照搬TypeScript框架或执行权限。

前一设计阶段2310957仅4份文档，60处本地链接与适用pre-commit通过；沙箱缓存只读、原renv空白均有记录。该阶段未运行产品测试，随后用户批准进入上段实现。设计阶段边界见[原计划](../superpowers/plans/2026-11-18-task64-context-memory-design.md)，不得把历史阶段设计验证当产品验证。

## Task47.4 聊天可见性与GEO结果上下文（已部署，记忆新功能仅设计）

8ee3d43已发布：再次无活跃检查/10库51表及dist备份后启动原launcher脚本，新launcher22504/server43796，health200。14个静态文件（13当前引用+1旧asset保留）HTTP/hash一致，Agent HTML 4549ab50d1ce0be01f3841d5e22c3a6854d3528a397de085d320357af660a202。51表行数/摘要与备份完全一致，未取消/发消息/调用模型或R分析。只读当前原chat候选context为14详细条/20已加载、omitted6，Mock证明进入prompt，未冒称真实模型推荐已测。CUA此前无法可靠识别Windows URL已停止，未绕过控制实际用户窗口。截图、本地浏览器Mock、生产HTTP/hash/数据库/上下文证据见ignored data/chat-context-20261118/live及review；用户刷新加载新版。

用户截图确认新回复位于固定在底部的长GEO卡片上方；原Timeline无跟随滚动，旧SSE分页回放还可能打乱消息次序。现按message首seq排序，搜索/来源/导入按原turn定位，跟随最新且上翻不抢位置/查看最新。模型prompt原未包含搜索候选，现每次从当前聊天双向关联读取有界16KiB参考快照，带候选/状态/遗漏说明，不泄漏他人/owner/token、不把目录当raw counts，允许真实候选推荐但仍卡片确认。

先红后绿，后端相关182+最终helper5各自通过；前端158/typecheck，Ruff/mypy142，完整浏览器61通过5原环境skip，最终定向6通过。原App测试竞态/编译/错误cwd构建失败均保留在[review](../reviews/2026-11-18-task47-4-chat-geo-context.md)，不冒称零失败历史。13引用文件独立构建ignored data/chat-context-20261118/dist，输出目录另保留旧asset1；10库51表备份无活跃，按上段完成部署，不发模型/统计/取消消息。原renv/其他历史保留。

用户新增圆环/压缩/长期记忆需求已核对现有20条/64KiB截断与官方模型窗口，形成[上下文与记忆设计稿](../context-and-memory-proposal.md)；该新功能未实现，不混称本补修已交付。下一编号任务先据此确定token预算/摘要/事实store接口。本轮仅Task47.4，精确文件与部署条件见[计划](../superpowers/plans/2026-11-18-task47-4-chat-geo-context.md)。

## Task47.3 聊天执行状态同步（已静态发布并完成现场验收）

实现9a4f251，63.1 d777d36明确释放窗口后已备份并静态发布13文件，本地/实际HTTP逐项hash一致，Agent HTML 7f9d7bb0bbc20f63343bb55b78fcfd288ebc50f17354ac718e1e52324451c11a。uvicorn41636/launcher62264保持不变。实际8000新版静态+Mock API宽窄屏生命周期2 passed/2.6s；原chat4509新Chrome headless两尺寸只读打开，历史消息/输入正常，无过期排队或资源错误，写请求0/外网0。首次同名项目/chat选择器歧义已限定容器并重验成功。未发消息/模型/R、取消或改DB。证据ignored data/queue-fix-20261118/live，详见本任务review。

用户2026-11-18反馈每次消息显示已排队。原chat最近3条实际4–7ms开始、2.6–4.8s完成，无当前排队；前端漏处理turn.started导致执行期间仍显示QUEUED。仅将事件加入原权威GET turn/版本保护路径，保留迟到QUEUED不覆盖RUNNING及历史started不复活已COMPLETED任务。先红3失败→17组件通过，最终前端155 passed/6.66s、typecheck/独立build成功，定向浏览器5通过、完整59通过5原环境skip/46.9s。宽窄屏队列→运行→完成截图已目视。mypy141通过；全仓Ruff首遇并发63.1测试E501，对方自有文件已修并通过，不改他人文件。

承接d777d36/63.1、63/GEO恢复和47.2；原renv哈希不变，6文件独立提交，不含其他任务文件。用户已在本聊天直接授权跨聊天交接与协调上线，63.1独立提交/后端发布后明确释放窗口；本次仅静态更新，不再重启41636/launcher62264，不发真实消息、取消/调用模型或R。产物ignored data/queue-fix-20261118/{dist,manifest.json,browser}；[验证记录](../reviews/2026-11-18-task47-3-turn-status.md)、[计划](../superpowers/plans/2026-11-18-task47-3-turn-status.md)。现场发布结果以上段为准，不扩展到任意容量/网络问题。

## Task63.1 移除环境模型目录入口（已发布并完成只读验收）

用户明确不再需要Environment / deepseek与Environment / ollama，覆盖63原环境入口兼容要求。删除后端虚拟型号/连接注入与旧ID解析，不修改env文件或默认环境运行配置。正常中台连接/Key/型号保留，历史快照不变；旧虚拟ID的新请求拒绝，Agent沿用“配置已删除，请重新选择”，不静默换模型。

先红4失败（实际多出2虚拟入口）后绿：模型/中台/评测API集合126 passed/13.52s；Ruff通过，mypy141通过。共享树全前端44文件155通过/23.25s，其中3项为另一聊天在途47.3状态回归，本任务不收其源码、测试或产物。未改前端源码或生产dist。验证详见[63.1 review](../reviews/2026-11-18-task63-1-remove-environment-models.md)。

只读确认无活跃任务，备份10库51表后重启为uvicorn41636/launcher62264；全部51表行数/摘要一致，包含正常配置与凭据引用。实际6接口/页面200，旧环境连接catalog404；1个正常deepseek连接与原3型号的公开配置保持（日期按同一时间值比较）。全新Chrome1280/390只读页面实际显示1连接3型号、凭据已配、无Environment/横向溢出，写请求0、外部请求0，未触发发现/探测/生成。证据在ignored data/task63-1/live；原renv SHA256保持。首次进程参数保护检查安全停止、启动未就绪探测失败、PowerShell日期序列化差异均已核实后重验通过，不算产品失败。

仅63.1文件精确提交；保留另一聊天在途47.3三个前端文件及其plan/review、原renv与screenshots，不混收。完成后释放Git/progress/静态窗口给47.3独立提交发布，不启动下一编号任务。

## Task63 服务连接与多型号目录（已发布并完成现场验收）

用户在本聊天明确选择结束当前等待并上线，统筹通过现有API取消fe3...等待轮次（无分析run，历史保留），重新确认无活跃任务后备份10库48表和旧dist，发布02fe98b组合，uvicorn65252监听8000。schema1→2新增三表，原1条持久profile旧字段及Key引用保持，其他46张原表保全；验证见ignored data/task63/live/migration-verification.json。13个生产产物逐项hash匹配，四页面及连接/型号/用量/评测接口共8项200。

用户Chrome已关闭、GUI浏览器连接不可用，改用全新Chrome headless对实际生产#models完成1280/390只读验收并目视截图：3连接、原deepseek-v4-flash及凭据已配状态、获取/手工型号/启用目录入口正常，无横向溢出；拦截非GET/HEAD、外部网络及非白名单API，写请求0，未调用bootstrap/discover/probe/生成。证据headless-ui-evidence.json及production-connections/production-models四截图在ignored data/task63/live。未擅自改用户连接、Key或价格，也未运行模型生成。上线验收完成，不继续下一编号任务。

用户明确批准配置层拆分。基于a7d66ed保留GEO恢复/62/47.2，新增连接层及型号发现缓存，profile沿用UUID并引用connection_id，一份API/Key启用多个型号；统一ModelAdapter不按公司增加类。中台连接编辑/获取/启用/禁用/参数、手工型号兜底，Agent兼容设置复用连接，各选择框显示连接和真实model ID。凭据轮换/清除对连接型号生效，禁用单型号保留Key，空连接删除才清Key。

schema1→2，新增三表，旧profile原字段/revision/Key引用保留，各自迁移不合并账号；迁移零Keyring读写、失败回滚、重启幂等。固定快照路由变化先拒绝，端点与Key事务一致，目录迟到拒绝；缺能力标未知，不放宽评测供应商控制。外部刷新保留原修订草稿。

最终相关后端124通过/12.67s，原工作台/分析/Ask/Wiki/knowledge253通过/140.10s；全前端44文件152通过/6.49s，typecheck/隔离build成功，浏览器57通过5原环境skip/25.3s，mypy141通过。Ruff/门禁与原始红绿见[63 review](../reviews/2026-11-17-task63-model-connections.md)。真实库只读备份副本迁移演练：1条旧profile原字段全保留、15其他表不变、Keyring0读写，schema2及重启幂等。

产物ignored data/task63/dist（13文件）含a7d66ed当前GEO恢复；原renv hash保持。实现独立提交02fe98b，发布及等待处理按上段最新授权完成，旧未发布状态已由现场证据覆盖。指南见[模型目录](../model-directory.md)。

## Task34.1 补修：历史 GEO 搜索恢复（已静态发布并完成原聊天验收）

统筹2026-11-17已发布d5d6267，独立复跑同步器/ChatWorkspace共20 passed/1.83s，14个构建文件逐项对照manifest并备份旧dist后仅更新静态。Agent HTML SHA256 AB4E3796BA4F2C3D809223CF18ADA4E4CF965B1D3B166373C69594E267762E1A，后端53764保持运行。Chrome原chat4509连续重载两次均恢复当前查询lung cancer normal tissue transcriptome与10/60候选，未见资源核验或GEO读取错误；日志窗口仅两次当前69ce搜索GET200，旧da/585 GET0、写请求0。未发消息/模型/分析请求、未动用户数据库或WAITING_USER。截图已目视并保留原聊天页，证据在ignored data/geo-restore-20261117/live。详情见补修review。本次结论针对历史恢复误报，非任意模型/网络/统计流程永无故障。

用户2026-11-17要求现在修复反复出现的“无法核验当前对话资源”。起点e70e63d。只读备份确认重试后的持久pointer正确，根因旧前端回放历史搜索id直接GET，当前双向API正确拒绝后泛化误报。新增前端同步器复用聊天列表读取当前关联，事件只刷新、generation丢弃迟到成功/失败、合并/卸载保护、404重查仅在pointer已替换时恢复；当前真实404仍报错。input.required补事件先于绑定窗口，焦点恢复只清GEO错误，不抹模型/运行错误。无API/client/backend变更。

先红后绿：历史A/currentB实际误请求A，迟到/真实404/卸载/建联时序回归。最终前端44文件149 passed/10.08s，typecheck/独立build通过；浏览器57 passed/5原环境skip/36.8s，新增1280/390连续两次搜索→两次刷新恢复且旧GET计数0，截图已目视。初手机fixture未展开导航失败已修正并保留记录。Ruff/mypy138通过；不重跑真实模型/R/GEO，不动现场DB/服务/WAITING_USER/shared dist。原renv哈希未变，保留96c1e05/47.2。

9文件精确提交、门禁与局限见[补修review](../reviews/2026-11-17-task34-1-geo-restore.md)及[34.1计划](../superpowers/plans/2026-11-17-task34-1-geo-repair.md)。静态产物ignored data/geo-restore-20261117/dist及deployment-manifest.json已按上段发布。本补修不扩展功能；用户新授权Task63由原中台聊天独立设计/实施，不与本提交混收。

## Task62 中台真实RAG/Agent评测（已发布并完成无收费现场验收）

统筹2026-11-17已将96c1e05（含47.2与34.1）统一发布，本机uvicorn53764/launcher28836。独立Mock测试8 passed/7.92s；14产物逐项hash核验，四页面与4个相关API共8项200。Chrome确认首页重复卡片删除、3共享模型及关闭思考模式选项，Agent单题/1调用额度预检通过，未点击真实启动、jobs仍0。项目内建聊和回收站永久删除入口可见，未动现场对象。原WAITING_USER先阻止发布；用户明确允许后通过现有cancel API结束该轮次，保留历史并重新备份无活跃的9库46表再切换。首次启动/预检后原表全部指纹一致；之后用户继续使用产生新turn及usage（3→4），不再宣称全库最终不变；备份中44消息/3833事件/23轮次全部逐行保留。截图与备份在ignored data/task62/live，完整事实见62 review。GEO历史回放旧search的404泛化误报已另交34.1补修，不混称GEO全链路验收。

按用户要求删除首页“后续接入”重复卡片，实现中台真实在线评测：共享模型、RAG知识库/模式、问题/协议、Agent题集、限额/冻结预检、显式启动、进度/取消、Token与费用/报告跳转。新增独立evaluation-jobs库与有界执行器，复用RAG真实Ask及Agent真实聊天/动作解析，Agent只记录提案，不执行工具/分析。evaluation_id进入原60台账，终态进入59人工评审库；失败、取消、NOT_RUN和未知用量不当成功/0，取消所属Ask、迟到保护、重启不续付费、结果幂等。模型设置支持明确关闭DeepSeek思考模式，旧Agent导入hash兼容。

TDD及Mock实际HTTP验证预算/幂等/队列/取消/重启/冻结变化/参考不入生成/输出限制/用量归属。中台集合111通过；工作台+分析/Ask/Wiki+knowledge253通过；前端43文件140通过，最终定向11通过；typecheck/隔离build通过，完整浏览器55通过5原环境跳过，Ruff/mypy138通过。最终取消传播补测与pre-commit/cached证据见[62 review](../reviews/2026-11-17-task62-live-evaluations.md)。所有本任务模型调用为Mock，未跑真实收费评测。

62独立提交96c1e05，承接47.2 88ade5d及34.1 7a58aa0。App只改模型payload thinking，client新增6个在线评测方法，ModelCenter/ModelSettings全部在62范围。执行聊天的隔离产物data/task62/dist已由统筹按上段统一发布；原renv哈希不变。现场实际模型质量未评估，不自动开始下一编号任务。使用说明见[评测中心](../evaluation-center.md)。

## Task34.1 GEO 现场故障补修（已随Task62组合发布，恢复误报补修见顶部）

2026-11-17用户截图报GEO_SEARCH_INVALID，本机实测NCBI DNS为198.18.0.38/Fake-IP，被公网校验拒绝后错误归因输入。仅NCBI allowlist且解析全为198.18/15时用固定Cloudflare HTTPS DNS取得真实公网IP，保留TLS/公网/IP绑定；禁止重定向、10秒/16KiB限制，普通私网仍拒绝。修正错误提示、整句精确匹配、>100条直接失败，分页最多100候选/末页限额、失败时重复选择澄清卡片。真实lung cancer已返回10个GSE和下一页。

最终定向Python39 passed（provider/service/transport/API）、前端24 passed、Chrome GEO route-fixture 1 passed，Ruff/mypy138/typecheck/独立build成功。首轮完整unit/geo沙箱有失败及停滞后中止，不声称全仓通过；fixture e2e旧2秒等待失败，20秒有界等待仍曾间歇失败，诊断重跑最终1 passed / 38.20s，全部原始失败与局限见review。无真实模型调用，未触8000/shared dist或用户数据库。

重新联网下载counts哈希与历史一致；SOFT因平台成员更新报SOURCE_CHANGED，原失败保留、历史pin未修改。解析后GSE样本/title与历史相同，在ignored脚本副本明确锁定当前SOFT后，GEO搜索→选择→下载→映射→审批→真实R及单矩阵路径全部完成，批准前0次R，批准后各1次；20047行、上2794/下2953、结果SHA256 8127103408e0512880265c06e2d1f599326890ff1eaedc2693f67ca541fd319f，Mock Planner。旧哈希缓存单独复跑真实R1次亦相同，不称联网。数据/脚本/哈希比较及完整验收在ignored data/geo-fix-20261117，详见[34.1 review](../reviews/2026-11-17-task34-1-geo-repair.md)、[补修计划](../superpowers/plans/2026-11-17-task34-1-geo-repair.md)。截图长查询无匹配需简短关键词，真实模型聊天全流程尚未验收。

本次保留Task47.2 88ade5d、Task62全部在途文件和原renv改动，只精确提交GEO任务文件；由统筹等待62后统一备份、组合构建、部署并亲验现场，不在本聊天自行发布。下一编号仍为Task62，不自动启动其他任务。

## Task47.2 项目内建聊与回收站永久删除（代码验证完成，待独立发布）

用户2026-11-17截图反馈项目内缺少建聊、回收站无删除；本次明确覆盖旧“无永久清除”限制。起点7dc8b35，既有agent/bio-agent-mvp worktree，不进入Task62。项目菜单新增目标固定的新建聊天，成功切到目标项目并展开，沿用失败保留/提交锁/迟到导航保护。设置→数据管理→回收站每条项目/聊天提供永久删除、不可恢复说明与可取消确认；项目连同全部子聊天在BEGIN IMMEDIATE中删除工作台messages/events/turns/owners/conversations/projects记录，不触独立科研运行/产物/文献。后端只允许回收站对象、重新检查active，restore/purge串行；POST purge需要明确confirmation字段，Host/Origin/CSRF原保护保留。

先红后绿：Store新增2缺功能失败、项目内建聊缺入口1失败、回收站缺永久删除1失败；后续补跨连接恢复/purge竞态、父子/FK/重启、API确认与CSRF/Origin、UI取消/失败重试/管理自动移除。隔离7dc8b35+本任务13源文件验证：Python工作台/Store/API/本机会话103 passed/17.59s；前端42文件135 passed/76.61s，typecheck/build通过；Ruff通过，mypy135通过。独立4177浏览器完整58项53 passed/5原环境跳过/49.7s，新增1280/390项目内建聊、chat和project永久删除/取消/父子验证通过；四截图已目视。

并发Task62及GEO所有文件保留。用户明确授权协调后已通知两聊天，Task62确认App thinking两处与client六live方法暂不再写、Git索引让出；本任务App/client用隔离快照的自有内容精确写索引，不包含对方改动。其余13源码及5文档合计18文件精确提交。使用pre-commit --files执行所有适用门禁（不stash他人未暂存内容），提交命令仅临时空hooksPath避免自动stash，检查未跳过，最终结果见review/Git。原renv SHA256保持，不push/merge。

本任务未操作8000/现场数据库或共享frontend/dist；产物data/task47-2/dist基于已提交中台/用量/模型/评测+本修复，不包含Task62/GEO在途实现，需后续统一发布。index SHA256 525462BF8D76AEC23009B560862226F3962B8987AF221113EBA2D4C2883653AE；agent HTML SHA256 35747824D869E534861924179634E322CF218D9BC0583D639E2F555C35625EA6。说明见sidebar-management.md，完整测试/并发/文件清单见本次review。下一计划62仍由原聊天独立完成，本次不领取62。

## Task59 中台RAG/Agent评测结果中心（已统一发布并完成现场验收）

统筹2026-11-13将e98bbe9（含Task60 b44d0ef）统一部署到本机8000，新服务PID57732。独立复跑台账/回调/评测/API共17通过/7.89s；首轮沙箱停滞后中止，没有当成通过。发布前7个现有SQLite/40表已备份且无活跃任务，发布后所有原表行数与内容SHA256一致；新增usage/evaluations两库。组合构建16文件逐项核验，四页面与三新API均200。Chrome亲验用量空状态及3模型、Agent离线8/8、RAG合成两题NOT_RUN与禁评分、两记录导出200；新增两条明确Mock/预检记录，人工评分均空，台账调用仍0。原Agent设置→数据管理存在，未触原项目/聊天/文献内容。现场截图、备份与指纹在ignored data/task59/live；具体证据见59/60 review。真实在线有界执行仍属62，尚未实现。

起点b44d0ef，按用户2026-11-13最终要求，评测统一放回中台，覆盖RAG和Agent。已实现#evaluations页、独立evaluations.sqlite3、RAG literature-eval.v1预检/结果导入、Agent共用既有8例Harness离线回归/agent-results.v1结果导入、逐题状态/答案/引用/人工评分、修订冲突与评分审计、同冻结配置比较、结果快照导出。未评分/未运行不当0或通过；Mock与预检显著区别于真实质量，外部报告标未经系统认证。无真实模型/用户文献调用，62在线预算/取消执行未实现。

最终Python中台/用量/API/原评测72通过/10.35s，前端42文件130通过/7.29s、最终组件4通过，typecheck/独立build通过，Ruff通过/mypy135通过。全浏览器初轮50通过1失败5跳过，修正旧workbench fixture的DELETE未更新profiles后完整51通过5环境跳过/18.4s；最终定向评测/用量/原模型设置5通过/3.8s。StrictMode保存状态、布尔评分和NO_EVIDENCE均先红后绿。截图1280/390已目视。详见[59验证](../reviews/2026-11-13-task59-evaluation-center.md)、[使用指南](../evaluation-center.md)。

生产App/sidebar/navigation/草稿源码未改；原renv哈希保持。执行聊天未触实际服务/用户SQLite/frontend/dist，交接后由统筹完成上段统一部署及亲验。隔离组合构建在ignored data/task59/dist；精确暂存pre-commit/cached与独立提交见Git。61/60/59额外整体复盘已完成（本轮两个编号任务）：配置/调用/质量是不同证据，未知保留未知。下一Task62按独立编号任务细化，不在59提交混入在线执行。下面旧评测归RAG决定已由新用户要求覆盖。

## Task60 中台用量与费用（已统一发布并完成现场验收）

2026-11-13由统筹随Task59统一发布并重启后端，开始采集后续正常调用。现场用量/价格API200、模型目录3项、空台账0条，未配置价格不显示假定费用；原数据库指纹保持。此前未采集历史不补算，验收未调用真实模型、未改价格或凭据。详情见本文件上段及60 review。

用户2026-11-13授权开始Token/费用并将RAG和Agent评测统一放回中台。已先完成60：独立usage.sqlite3、模型回调采集Agent聊天/规划/Ask/Wiki/probe/evaluation、缓存子集规范化、未知/失败/取消/重启中断、不可变价格版本及Decimal分币种估算；同源中台新增「用量与费用」筛选/分页/价格配置。无提示词/答案/异常正文/Key入账；无真实供应商调用。历史未采集不反推；旧默认规划保留SDK重试并显式标为不完全可观察。

新台账/回调/API10通过；模型/规划/新API/Wiki/检索116通过；工作台+分析+Ask/Wiki组合85通过1既有openai_compatible间歇失败，隔离重跑1通过33.24s，未混改分析逻辑。全前端41文件126通过，typecheck/隔离build通过，Ruff通过/mypy132通过，1280/390用量与三端模型同步4浏览器通过，截图目视。详见[60验证](../reviews/2026-11-13-task60-usage.md)与[用量指南](../usage-accounting.md)。

执行聊天保留原renv哈希与所有科研数据，未触8000/PID8764/现场SQLite或生产dist；交接后已由统筹按上段统一部署。独立构建在ignored data/task60/dist。精确文件pre-commit/cached及提交号见Git。Task59结果中心已随本次发布，62执行闭环另行细化，不沿用下面旧评测归RAG决定。

## Task61 中台统一模型目录（实现、同步与现场验证完成）

用户批准用量方向并追加“中台API管理，Agent/RAG同步中台模型直接使用”，明确评测放RAG。优先执行61统一目录，下一60用量台账，59/62评测迁RAG后另行设计。本次只执行61：中台模型与API页（`/control-center/#models`）、复用model-profiles/keyring、完整目录分页、写成功无敏感信息通知、焦点/可见页30秒串行刷新；Agent和Wiki共用，不自动换选项。编辑快照保留草稿/原revision，凭据部分失败不重复创建；Wiki模型变更使预检失效，Embedding保持独立版本。旧Agent兼容设置仍共用目录，编辑暂停自动刷新但首次目录照常加载。

从8a88dfc草稿到00ab737隔离合并，等待统筹47.1现场完成后基于bae135d写回；App仅目录hook的最小补丁，DataManagement/catalogRevision/catalogWrite/新Agent样式及草稿契约保留。共享最终40文件123 passed/6.34s、typecheck/build通过；模型store/API50 passed/10.35s；完整隔离浏览器47 passed/29.2s、5真实环境开关跳过。最后首次设置加载竞态红灯后修复，最终共享源码定向浏览器7 passed/6.4s。见[61验收](../reviews/2026-11-12-task61-shared-models.md)、[单任务计划](../superpowers/plans/2026-11-12-control-center-task61.md)、[模型指南](../model-directory.md)。

生产静态构建已更新三应用，不重启PID8356；8000新Chrome只读确认中台/Agent/Wiki均为相同3模型、四入口200，Agent数据管理仍在，写请求0、无真实供应商调用。截图已目视，原renv SHA256不变，原47.1已完成现场段保留。精确22文件pre-commit/cached/本地提交以review/Git收尾为准，不提交产物/数据/Key，不push/merge。

58.2/58.3/61整体复盘已完成：页面与配置都应有单一权威来源，集中目录不等于远程网关或已记账。下一Task60先设计逐次调用/重试/未知用量/价格版本契约与Mock测试；本轮不自动跨任务执行。

## Task47.1 用户UI修订：设置内数据管理与Agent视觉（已发布并完成现场验收）

用户现场明确要求归档/回收站进设置，并调整整体Agent观感；此新要求覆盖下面原侧栏入口说明。起点8a88dfc，已包含bf129bd中台及c168c51后端；只改Agent前端。归档/回收站迁入设置→数据管理内部选项卡，正常侧栏仅项目/聊天/底部导航。App持有catalogRevision；写请求成功即递增，并先应用返回状态，后续GET失败单独提示“已保存/已恢复，但列表刷新失败”，不再误报操作失败。管理页保留读取/失败/空状态、分页/归属/恢复去向、最新请求与卸载保护。设置期间聊天hidden保留，往返草稿不丢。

Agent独立作用域agent-shell.css统一浅灰导航/白聊天、紧凑控件/设置/输入区、低噪分隔与轻量省略号；菜单为常用操作行+独立改名编辑，统一16px inline SVG线性图标（无依赖）。长标题省略/title，提示与删除说明统一指向设置→数据管理。中台/知识库源码和共享styles.css内容均未改。

新入口先1失败→通过；原管理页自动同步3场景迁移到设置入口仍通过；写200后GET失败2回归先失败→通过。最终前端37文件111 passed/55.88s，typecheck/build退出0；宽窄屏定向2通过/6.1s；默认浏览器全集45 passed/5 skipped/37.0s。5项为原真实hybrid/knowledge/wiki环境开关及public matrix证据2尺寸未启用，未开启付费模型/R。首次默认集旧fixture因点击当前项目触发真实折叠2失败后停止，修正chat-workspace/workbench/GEO/GEO搜索4文件为验证已展开状态，最终全集通过。最终sidebar/settings-data的1280/390四截图已目视，清楚展示新入口/菜单/输入区；源码测试覆盖菜单错误保留、关闭/Esc/焦点、草稿、跨项目竞态和长标题。

当前完整构建为8a88dfc+本修订，输出ignored data/sidebar-repair/dist，含已提交浅色中台。index SHA256 3A709EE392965D4A0D5A5E05AA43D52DEB48C869E3A6E22C14BA4D6A25935FBC；agent HTML SHA256 FA4FFD58B3C9C7A771200CD8A897174C212B89545DCFB82780217E84BDA2B245。没有改后端或重跑Python，不触8000/PID8356、现场SQLite/原1/test/专用对象或共享frontend/dist；renv原SHA256保持。精确17文件带47.1本地提交，门禁/提交号见review/Git；下一步由统筹仅发布静态并亲测，仍不启动59。

统筹结案：c168c51后端已在确认无活跃任务并备份后重启为PID8356；8a88dfc与00ab737的最终前端已发布，29份产物逐文件SHA256匹配。真实Chrome亲测旧归档可找到、恢复/取消删除/回收站恢复、外点/Esc与焦点、折叠保留聊天与草稿、设置往返草稿，以及设置管理页保持打开时归档/删除自动出现和恢复自动移除。原项目1/test未操作；除专用验收对象外的2项目、3聊天、34消息、20轮次、3142事件全部行摘要与部署前相同。专用验收项目最终留在可恢复回收站，不占正常侧栏。现场截图与备份在ignored data/sidebar-repair/live；详细证据见本任务review。没有真实模型或统计调用，renv原hash未变，本轮不启动59。

## Task47.1 现场补修：已打开目录自动刷新（历史阶段，已并入顶部最终界面）

统筹已部署c168c51并亲测旧归档可发现、项目恢复、外点/Esc/焦点、折叠与主区草稿保留；现场发现已打开Library仍停在归档前快照。本次同任务补修起点c168c51（包含bf129bd中台），只改ProjectSidebar与其组件/App集成/浏览器回归及本进度、单任务计划、review。成功归档/删除/恢复及改名递增显式catalogRevision，已打开archive/trash据此重验；恢复共用该信号，保留loading/latest/unmount保护，不以函数引用作为依赖。编辑草稿或无关渲染不会重拉。

红绿：保持目录打开的chat归档、chat删除、project删除3个App集成回归先失败→通过；1280/390浏览器先2失败（无法出现恢复按钮）→2通过/5.6s。恢复后条目自动消失，无手工刷新；另补无关渲染/输入不重拉回归。最终前端36文件106 passed/51.56s，typecheck/build退出0，截图已目视。后端未改，按统筹要求不重跑Python。最终独立data/sidebar-repair/dist含bf129bd+c168c51+本次补修；index SHA256 3A709EE392965D4A0D5A5E05AA43D52DEB48C869E3A6E22C14BA4D6A25935FBC，agent HTML SHA256 80136C2D7DCA4035C13089B1DFBFA4FA75179AEC4E67BABC91C2D39CBFDD524E。

不触8000/PID8356、现场DB/归档专用对话、shared frontend/dist或中台源码。原renv修改/哈希保持。精确7文件补修提交，门禁/提交号见review及Git；下一步统筹仅更新静态并复验原现场，仍不进入59。

## Task47.1 Agent侧栏交互（历史阶段，最终部署见顶部）

本次用户bugfix授权优先于59；起点e59c29c，最终基于已提交bf129bd（58.3浅色中台）继续，只修Agent侧栏与工作台生命周期。原worktree/agent分支，不派子代理、不启动59。保留下面58.3进度。受控菜单外点/Esc/互斥关闭，失败保留输入/提交锁、非模态删除确认；单项目展开独立于聊天选择，折叠保留主区与草稿。已归档/回收站显眼入口、所属项目及恢复去向提示，项目/聊天分页遍历；旧JSON默认deleted=false，持久软删除不物理删除消息/运行/产物，父恢复不改子状态。删除与提交由BEGIN IMMEDIATE串行，进行中任务删除409，删除后提交（含未选模型）明确409，原Host/Origin/CSRF/本机访问保留。

红绿：store生命周期5失败→5通过；组件初始4失败→通过；统筹预审跨项目展开/恢复迟到/删除非当前项目3失败→通过；无模型已删除提交错误码1失败→通过。最终规定Python集合110 passed/116.75s；前端36文件102 passed/53.03s，typecheck/build退出0；Ruff通过、mypy129源文件通过。1280/390浏览器2 passed/5.6s，项目及聊天archive→恢复/delete→回收站恢复、取消、外点/Esc、折叠/恢复草稿均覆盖，最终截图已目视。全部Mock与临时SQLite，不访问模型/R；实际8000与用户SQLite、现场归档验收数据保持未动。

完整边界/命令/精确文件和API兼容见[Task47.1审查](../reviews/2026-11-12-task47-1-sidebar.md)，使用说明见[侧栏管理](../sidebar-management.md)，[单任务计划](../superpowers/plans/2026-11-12-task47-1-sidebar.md)。最终构建当前frontend（bf129bd+本修复）到ignored data/sidebar-repair/dist，未覆盖frontend/dist或重启PID33244。原renv SHA256保持A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A；不提交数据/截图/Key/renv，不push/merge。功能代码无阻塞；pre-commit/cached/提交结果见收尾review及Git。下一步由统筹独立部署并亲自验收现场项目，然后停在59之前。

## Task58.3 浅色中台与可读性（实现与现场验证完成）

用户反馈中台看不清，并明确选择浅灰底/白卡/蓝主色。本任务只改独立中台3份实现文件：去除网格发光、增大正文/日期/说明字号，指标/入口/图表和近期记录分组，任务行式布局和无详情时列表满宽；58.2语义配色使用浅底版本，三应用入口/API/审批边界保留。规格/计划为2026-11-12-control-center-readability-design与control-center-task58-3，不启动59。

浏览器先6失败后修复，五文件20 passed/9.5s，最终截图焦点调整后6 passed/5.3s；1920/1280/390代表性正文与脚注对比度≥4.5:1、无横向溢出。自身组件13 passed；e59c29c已提交frontend＋本任务3实现文件的隔离副本全量34文件91 passed/6.54s、typecheck/build通过。共享首轮typecheck曾因Task47.1在途侧栏类型失败，未混修；47.1继续独立验收。详见[58.3验收](../reviews/2026-11-12-task58-3-console-readability.md)。

统筹确认47.1安全点停写后授予短窗口，核对公共资源hash相同，只发布隔离构建的中台两HTML与main-AhcfFA7-.js/main-MiGZ6HQJ.css，不覆盖Agent/KB/公共资源，不重启PID33244。8000真实新页四入口200、背景rgb(244,246,250)、失败红/完成绿、任务列表1678/1680px填充，无页面错误；真实及合成截图已查看。原renv与47.1在途文件保留，精确9文件提交、pre-commit/cached结果见review/Git，不push/merge；收尾释放窗口给47.1，59仍另行设计。

## Task58.2 中台状态颜色（修复与现场验证完成）

用户截图反馈失败与完成均为绿色。本次只修 58.1 体验：移除大屏统一绿色覆盖和图表按位置取色，任务徽标/近期记录/资料徽标/图表与图例共享状态 CSS。完成绿、失败红、运行蓝、等待/待核验琥珀、准备/排队紫、取消灰；保留原状态文字与业务含义。没有启动59或修改后端/会话规则。

浏览器先6失败后修复；四文件14 passed/7.6s，最终fixture/截图调整后6 passed/5.3s；前端34文件91 passed/8.62s，typecheck/build退出0。1280/390所有状态文字对比度≥4.5:1，重排/缺失状态颜色稳定、无横向溢出，截图已目视。真实8000新页验证7条任务，失败红/完成绿，四入口HTTP200、无页面错误；只更新静态dist，没有重启PID33244或执行真实模型。见[58.2验收](../reviews/2026-11-12-task58-2-status-colors.md)、[单任务计划](../superpowers/plans/2026-11-12-control-center-task58-2.md)。

统筹Task56现场文档a51dc7e提交后释放窗口，本任务精确12文件提交，保留原renv SHA256，不提交dist/截图/运行数据，不push/merge。pre-commit四项通过、四项无适用文件跳过，cached检查及提交号见review/Git。收尾释放dist/Git给统筹，统筹另有Agent侧栏反馈待处理，不混入本提交；下一编号59评测仍单独设计。

## Task56 本机工作区访问修复（实现与验收完成）

本次用户已批准的Task56体验修复优先于下一编号59，不推进59。起点cf0804a、agent/bio-agent-mvp、既有worktree。正常API统一显式本机聊天存在检查，不再依赖/写入浏览器owner绑定；旧表/记录原样保留，旧聊天含未绑定聊天自动可用。换浏览器、清Cookie或重启后选择历史聊天即可继续，无需迁移。知识/证据/笔记/矩阵/聊天GEO同时适用；GEO保留双向真实关联和独立搜索Cookie边界，不新增远程认证。前端移除恢复步骤，关联错误不再归因Cookie，失败保留草稿。

主后端162 passed/213.34s；最终owner/GEO/tool13 passed/9.54s；前端34文件91 passed、typecheck与独立目录build通过，浏览器两context宽窄屏2 passed/4.5s（HTTP Mock），截图已查看。Ruff及mypy129文件通过。额外openai_compatible既有Mock分析用例两次扩展运行失败后，隔离重跑1 passed/35.98s；历次结果如实记录于[验收记录](../reviews/2026-11-12-task56-workspace-access.md)，不混修分析范围。规格/单任务计划为2026-11-12-task56-workspace-access。

保留renv原hash和并发Task58.1全部未提交内容；不重启用户8000、不覆盖frontend/dist、不改用户数据、不调用真实模型/R。统筹给独占提交窗口，精确暂存22文件；pre-commit适用5项通过、3项无适用文件跳过，cached diff检查退出0。创建任务56本地commit，提交号以Git为准；本聊天收尾停写，交统筹独立验收部署。不启动Task59。

## Task58.1 独立中台与三应用入口（实现与验收完成）

用户明确纠正57/58内嵌式入口：中台应独立数字大屏，点击进入Agent和知识库，二者也可回中台。已改为Vite多HTML/独立挂载：根`/`与`/control-center/`为Dashboard，`/agent/`为研究工作台，`/knowledge/`为KnowledgePortal；Agent内嵌中台/知识管理分支已移除。Agent导航新页打开以保留原页草稿。三处跳转和API地址可构建配置，后端/数据库暂共享，未声称完成服务迁移。

大屏真实状态指标、条形/环形图与近期记录，1920聚合布局/1280两列/390单列；无API时横线，断线历史值显著标记，无假Token/趋势。静态路由按应用回退且兼容Windows分隔符，根页不再是Agent，README/启动说明已同步。业务API、模型凭据、审批和原文完整性边界保留。

前端34文件91 passed/9.40s、typecheck通过；静态/中台Python35 passed/11.40s、Ruff/mypy129通过；完整浏览器31 passed/28.3s、5项真实环境开关跳过。截图已目视；图表演示数来自合成HTTP fixture，不当作用户真实资产。详见[58.1验收与整体复盘](../reviews/2026-11-12-task58-1-independent-console.md)、[中台指南](../control-center.md)。

同期Task56由统筹提交8f573be，保留上方完整记录。本聊天ready后停写/让出Git与dist窗口，获准后独占完成最终生产build；不自行重启8000，交统筹组合部署。只提交58.1精确清单，保留renv原hash，不混Task56 owner/相关测试，不push/merge。最终产物hash与本地提交号以review/Git为准。

57/58/58.1整体复盘已完成：数据层复用，但页面入口必须独立，不能把隐藏侧栏当拆分应用；未来拆后端需统一身份/API来源/数据迁移方案。下一Task59仍为评测结果中心，另行设计，不在本次启动。

## Task58 知识库运营（实现与验收完成）

用户在Task57完成后要求“开始做”，本聊天只领取下一Task58。起点fb053c5，既有agent/bio-agent-mvp/worktree。设计与计划分别为`2026-11-12-control-center-knowledge-design.md`、`2026-11-12-control-center-task58.md`。只读库/资料汇总、筛选分页、解析与索引版本、失败定位及受控原文入口，不执行模型/解析/统计，不实现59–62。

保留既有renv原hash与会话归属隔离未提交内容，不混暂存、不重启用户8000、不push/merge。功能测试先红灯后实现，最终验证与提交状态在本节收尾记录。

已完成“管理中台→知识库运营”页签：库/状态数量、资料库与状态/文件名/失败筛选、服务端分页、原文hash、解析/索引版本和模型、最近索引失败与受控PDF入口。元数据GET不读原文；READY和登记版本匹配不冒充本轮物理/科学校验。断线保留旧列表但禁用选择并移除详情/原文；删除或筛选变化关闭旧选择，迟到响应不能恢复来源。

最终Python指定集合66 passed/15.08s，无跳过/警告；Ruff通过、mypy129源文件通过；前端31文件85 passed/9.67s，typecheck/build通过；Task57/58宽窄屏浏览器4 passed/4.0s，4张截图已目视检查。红绿、环境与具体命令见[Task58验收](../reviews/2026-11-12-task58-knowledge-operations.md)，操作见[科研中台](../control-center.md)。未调用真实模型、未执行统计分析、未push/merge，本次不启动59。

精确暂存本任务19文件；pre-commit适用5项Passed、3项无适用文件Skipped，cached diff退出0。仅创建包含任务58编号的本地提交，最终提交号以Git为准；用户renv继续保留为未提交状态。

执行中按统筹请求暂停工作区与Git写入，配合旧聊天授权修复部署。该修复由另一聊天提交08ccf43、验收47cae12，现已部署并确认旧chat/草稿正常；见[聊天授权修复现场](2026-11-12-chat-owner-repair.md)。收到部署窗口结束通知后恢复58，未覆盖修复内容。renv原SHA256不变，最终状态以Git为准。

下一编号任务为Task59评测结果中心，需先细化规格和计划；完成57–59后整体复盘。

## Task57 科研中台（已完成，本地提交）

用户确认本地单用户、复用工作台的六阶段方案。本聊天只领取 Task57 中台总览与只读任务中心，不启动58–62。设计：`docs/superpowers/specs/2026-11-12-research-control-center-design.md`；实施：`docs/superpowers/plans/2026-11-12-control-center-task57.md`。来源固定本机Bio-Agent/RAG，状态快照不证明进程存活、不虚构百分比。后续任务顺序为知识库运营、评测结果中心、复盘、用量台账、模型/API、评测执行闭环。

分支agent/bio-agent-mvp，worktree `.worktrees/bio-agent-mvp`，起点b657fac。保留用户 `renv/activate.R`；不动根data/runs、旧模型预算、用户8000，不真实调用模型、不执行统计、不push/merge。验证与完成状态以本节收尾记录和Git为准。

已实现固定本机Bio-Agent/RAG只读汇总、来源健康、任务筛选/详情、5秒串行刷新和断线历史快照；PARSED等待索引，坏manifest不算成功，损坏记录更新时间为null。使用与限制见[科研管理中台](../control-center.md)，完整红绿、环境问题、门禁与文件边界见[Task57验证](../reviews/2026-11-12-task57-control-center.md)。

最终指定Python集合69 passed/1 skipped/105.48s，跳过为Windows符号链接权限，5条既有matrix OpenAPI警告；Ruff通过、mypy125源文件通过。前端原工作区71项/typecheck/build通过；针对仅含本任务的索引导出快照再次29文件71 passed/5.64s，typecheck/build退出0。Playwright宽窄屏2 passed/2.8s，截图已目视检查。23份精确暂存文件pre-commit适用5项Passed、3项无适用文件Skipped，cached diff通过。全部为本地合成数据/Mock，未运行真实模型、解析或统计。

并发边界：用户与统筹确认会话归属隔离聊天暂停，Git索引由本聊天收尾。其workbench_owner/routes、ownerSession及相关前端/后端测试改动不纳入Task57提交；保留给该聊天继续。renv原SHA256保持不变。本任务23文件已在本地提交，commit hook适用检查通过且已恢复其他未暂存改动，最终提交号以Git为准。本次结束后下一项Task58知识库运营需单独细化规格和计划，不自动实施58。

**当前分支：** `agent/bio-agent-mvp`

**开发 worktree：** `.worktrees/bio-agent-mvp`

**上一轮阶段（2026-11-11）：** Task54–56已分别在三个新聊天实现、提交并通过统筹独立验收；整体复盘完成后停止扩展。2026-11-12用户另行授权Task57中台，最新状态见顶部。54–56功能提交为c67d797、7b52561、24b64e6，均在agent/bio-agent-mvp本地，未push/merge。

统筹最终验收：在三个执行聊天全部停写后，独立重跑最终知识库/工作台/API集合221 passed/70.14s（5条既有matrix OpenAPI警告），前端全量28文件66 passed/4.22s；提交diff检查通过，renv原SHA256未变。核对Task56代码、能力ID发布链、队列/撤销与实际模型上下文测试及浏览器截图。执行聊天的静态/typecheck/build检查通过；浏览器4通过、3旧环境用例跳过的限制保留。详见[Task56验收与整体复盘](../reviews/2026-11-11-task56-integration.md)。用户使用步骤见[个人文章知识库](../personal-articles.md)。

## Task56 工作台证据与研究笔记（2026-11-11）

- 执行聊天`01a1ca5e-2e22-7882-be6c-c9946821f5e2`；统筹`01a1ca18-8649-74c0-966f-ebb324c0592a`。既有worktree/agent分支，起点f886c86，唯一实现写入者，无子代理或新聊天。
- 会话最多4包，提交冻结；跨包去重6条/完整原文证据24000 UTF8 bytes。旧JSON默认空。模型前、发布前、历史/SSE/预览重验；get各自保留sticky撤销事务，不因外层失败复活旧来源。实际送模chunk从规范索引校验返回，历史ask正文副本篡改不能成为模型输入。
- 带包轮次仅讨论显式所选引用，走原AnswerService能力ID发布链，无普通消息正文或工作台事件文本副本，不追加检索或进入工具执行。无包行为保留，原科研计划/hash/审批契约不改；需要发起分析时先移除证据选择。当前未实现自动结果解读工作流。
- 前端引用选择/用于研究/移除/失效预览、原文批注与研究笔记显式保存；文章详情可读来源及状态，用户文字与系统来源分开。来源失效/离线隐藏正文而保留草稿；CAS旧revision与保存锁保留。按会话key隔离迟到返回。run关联继续使用55后端完整性验证，UI本轮只显式关联ask/bundle。
- 业务红灯1 failed/38 passed（缺resolve）；另历史ask正文篡改红灯1 failed后修复。最终规定Python集合221 passed/69.08s，无跳过，5条既有matrix operation ID警告；真实TestClient冻结/回答/撤销闭环单文件3 passed/9.94s。Ruff通过（既有ACL warning），mypy121源文件通过。前端28文件/66项通过，typecheck/build通过；规定Playwright4 passed/3 skipped，跳过为未启用旧本地真实解析/模型服务器环境开关。新浏览器用例为Mock HTTP fixture，不能当服务端验收；另有真实SQLite/索引/引用验证TestClient链路，模型为Mock。
- 1280/390px截图位于ignored data/task56/screenshots，已目视检查选择说明、窄屏、文本转义、失效后用户文字可编辑；文档与精确文件/失败修复/门禁见docs/reviews/2026-11-11-task56-integration.md和docs/personal-articles.md。pre-commit/cached/commit结果以收尾记录和Git为准。
- 54–56整体复盘：元数据、私人文字、可撤销原文能力分层完成；引用身份/存活不代表语义支持或问答准确率提升。当前带包讨论为固定证据上下文，不是自动科研结果解读。Jev/Zotero/网页/Markdown/重排/新统计流程均未实施。完成后停写，交统筹独立验收，不自行进入57。
- renv/activate.R原SHA256保持A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A；不暂存用户文件、运行数据/产物或凭据，不读Key、不下载模型/升级依赖、不执行统计、不使用用户8000/旧付费额度、不push/merge。无Task56功能阻塞，3项旧浏览器环境验收保留限制。

## Task55 有限证据包与来源笔记（2026-11-11）

统筹验收：7b52561的13份文件与撤销/预算/归属实现已核对，父窗口独立31 passed/23.49s，提交diff检查通过，原renv SHA256未变。执行聊天55已停写；下一项56由统筹新建聊天，聊天ID创建后登记。详见[Task55复核](../reviews/2026-11-11-task55-evidence.md)。

- 协调：执行聊天`01a1ca44-de0f-7d71-90f7-07f9d08f93df`，统筹`01a1ca18-8649-74c0-966f-ebb324c0592a`；起点9c1c08f，唯一实现写入者。本任务完成后停写，无新聊天/子代理。
- 新EvidenceService与独立workbench_evidence_routes；包创建仅接受turn_id/ask_id/实际引用chunk IDs，限制1–6条与整个items规范JSON24000 UTF8字节，不截断。固定source SHA256、parse/index/epoch、mode/wiki与审计，规范hash稳定；新增持久化记录只有ID/坐标/快照hash，不复制原文/回答/Wiki陈述。元数据不撤销，新文章不扩大包。
- source_comment/research兼容原notes API，body与能力引用分开；来源动态解析，重建/删除/篡改隐藏系统正文，保留用户文字。研究笔记run经当前会话归属及完整manifest/计划/GEO来源/所有结果hash验证；没有run可只关联ask。没有owner验证能力时不公开来源正文。
- 重要修复：统筹预审后先补红灯2失败，去除Wiki导航陈述持久化并把SourceSpan正文计入预算；文件恢复后不可复活先1失败，再让_publication提交已观察的Ask撤销后返回错误，来源笔记也沿用此事务边界。
- 最终计划指定Python集合152 passed in60.49s，无跳过；5条既有matrix路由OpenAPI operation ID警告。Ruff通过（既有ACL warning），mypy121 source files通过。基础安装不导入Torch/Docling回归包含在集合内。模型与embedding为Mock，索引/SQLite/TestClient/规范hash/合成manifest产物hash为真实本地验证，无供应商/统计执行。
- 说明及准确调用接口见docs/personal-articles.md；红绿、完整文件清单、事务竞态限制见docs/reviews/2026-11-11-task55-evidence.md。收尾pre-commit/cached检查/commit以Git及review追加记录为准。
- 保留用户renv SHA256 A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A；不操作用户8000、根data/runs、科研产物、凭据/旧付费额度，不下载或升级依赖，不push/merge。
- 下一步仅供统筹：独立验收55后派发56，新增会话选择/提交冻结/模型前与发布前get校验，UI与研究笔记显式保存。Task55没有聊天上下文或前端选择能力，不能声称已完成54–56闭环。

## Task54 文章管理与个人笔记（2026-11-11）

统筹验收：执行聊天停写后，独立Python四文件回归36 passed/13.09s，前端详情/笔记/列表3文件6项通过，提交diff检查通过；renv SHA256与起点一致。核对21份提交与前端/浏览器证据后批准进入55。详见[Task54复核](../reviews/2026-11-11-task54-articles.md)。当前执行聊天54已停写，下一执行聊天55创建后登记ID；统筹不与执行者同时编辑。

- 协调：执行聊天`01a1ca2a-4b0b-7041-90cd-bf83896f033c`，统筹`01a1ca18-8649-74c0-966f-ebb324c0592a`；起点61c6f77，既有worktree与agent/bio-agent-mvp，唯一实现写入者为本执行聊天。不新建worktree/聊天，不派子代理。
- 独立article_metadata与article_notes表复用KnowledgeStore事务；默认读不创建元数据行、CAS修订、跨重启、Unicode标签/DOI规范化、当前库重复DOI提示、参数化SQL筛选/分页。元数据编辑不更改原文/hash/parse/index。个人笔记纯文本，有独立可空source_reference_json预留；API拒绝客户端来源/AI字段，source_comment/research明确422/NOTE_KIND_UNSUPPORTED。删除文档/库后接口不可见。
- 前端新增文章列表/筛选/详情与个人笔记，保留原上传/解析/索引/Wiki。切换库/文章忽略迟到响应；409保留草稿。统筹预审指出草稿竞态后，先补红灯3失败/2通过，再修为5通过：保存字段暂时禁用、笔记刷新保留dirty文字及原revision。
- TDD：后端首次1个收集错误（article_models不存在）；前端两个新组件分别因尚不存在而失败。明确种类错误码红灯1 failed（REQUEST_INVALID不满足NOTE_KIND_UNSUPPORTED），修复后纳入最终回归。语法错误/环境临时目录错误不计功能红灯。
- 最终指定Python集合36 passed in12.89s；Vitest26文件/63 passed；typecheck/build退出0；Playwright articles.spec.ts两个宽度1280/390px为2 passed in3.4s。Ruff通过（既有ACL warning），mypy118 source files通过。旧检索/Wiki/工作台专项55 passed in30.91s。21份任务文件pre-commit退出0：5 hooks通过，3项YAML/TOML/JSON无适用文件跳过。使用Mock和合成PDF，不调用真实模型/读取凭据/联网下载或重跑统计拟合。
- 使用说明docs/personal-articles.md；精确文件、命令和限制见docs/reviews/2026-11-11-task54-articles.md。提交前hooks/cached检查及commit以Git收尾为准。保留renv原SHA256 A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A，根data/runs与旧调用台账不操作，未使用用户8000、不push/merge。
- Task55契约：ArticleStore(raw)复用catalog.sqlite事务；NoteRecord(id/base_id/document_id/kind/body/revision/created_at/updated_at)目前仅personal，article_notes.source_reference_json可空且当前接口不暴露正文引用；扩展来源类型时必须加入实际证据与撤销验证，不能让个人笔记变成RAG证据。元数据修订不撤销来源；原document UUID仍为唯一文章身份。

## 个人文章知识库设计（2026-11-11）

用户确认“仓库内独立知识模块＋统一接口”，首轮聚焦文章管理、笔记与证据包接入。已核对现有 document/retrieval/answer/workbench 契约，设计见 [个人文章知识库与证据接入](../superpowers/specs/2026-11-11-personal-article-knowledge-design.md)。先复用现有 PDF 导入；元数据独立于解析/索引，笔记与原文事实分层，证据包沿用来源版本、归属和撤销校验。Jev、Zotero、Markdown/网页与重排分别留作独立扩展，原文 RAG 继续默认。

设计阶段仅新增设计文档与本进度记录，不运行付费模型、不改实现/依赖、不重启服务、不迁移数据。保留已有 `renv/activate.R` 未提交改动及主目录 data/runs。书面规格自检已核对范围、版本/撤销、接口、并发与验收条件；提交前检查结果见下文。

验证：指定两份文档的 pre-commit 检查退出0，冲突标记、大小写冲突、大文件、私钥检查4项通过，Ruff/YAML/TOML/JSON因无适用文件跳过。首次 uv 默认缓存写入失败，改用项目 ignored 缓存；随后 pre-commit 共享数据库只读，经授权执行同一离线检查通过。全仓 `git diff --check` 报既有 `renv/activate.R` 空白，未修改该文件；本次文档单独 diff 检查通过。没有运行功能测试，文档检查不能代表新增功能已实现。

执行计划：[Task54–56个人文章知识库](../superpowers/plans/2026-11-11-personal-article-knowledge.md)。本轮按用户要求依次创建新聊天：54文章管理与个人笔记、55有限证据包与来源批注、56工作台接入与研究笔记闭环。每项须先运行失败测试、完成验证与提交，统筹独立验收后派发下一项；56后整体复盘并停在本轮范围内。历史恢复指令中“不自动新增编号”约束旧科研任务；本轮新增方向已获用户授权，但不恢复旧真实模型调用额度。

统筹收尾：三个执行聊天ID已记录在各任务段落，计划复选框全部完成，54→55→56依次验收；当前没有在途实现聊天。原有renv改动不入本轮提交，缓存问题按前述本地路径处理。未经新的范围授权不自动增加57或真实供应商调用。

**Task 53 已在本地验收。** 宽屏消息与输入框按统一列宽对齐，保留移动端和文件预览。聊天支持讨论单细胞、ATAC-seq、蛋白组等方法，并以注册工具为执行边界。新增只读单细胞 10x MEX 质控 MCP，需显式连接和批准。独立复算公开 PBMC 1,222 个条形码，结果与工具一致。[单细胞使用与验证](../single-cell-qc.md) · [实施记录](../superpowers/plans/2026-11-06-chat-and-single-cell-qc.md)

Task 53 相关 Python 40 项、前端 57 项、浏览器 6 项通过，Ruff 和 mypy 115 个源文件通过。已确认本机服务提供新前端，更新问答指令需重新启动后端。聚类、细胞注释及其他数据类型的执行入口待独立实现。

Task 53 追加修复聊天工具调用流式解析。SDK 对单个分片生成的临时对象可能缺失字段或包含补齐的数据。改用原始分片，等整个调用流结束后再做严格校验。三项回归先失败后通过，相关套件 141 项通过、1 项因 Windows 符号链接权限跳过，Ruff 和 mypy 通过。模型以 Mock 验证，实际 DeepSeek 新请求需从更新后的服务发起。

Task 53 修复 MCP 工具短名选择。聊天工具 schema 枚举当前可选名称，唯一短名在审批前解析为注册全名。同名（含禁用项）、禁用全名和未知名称不会被当作可调用的短名。端到端回归先复现 `TOOL_NOT_AVAILABLE`，再验证分片、审批及真实 MCP 一次执行。公开 PBMC 矩阵独立复跑通过。相关套件 147 项通过、1 项因 Windows 符号链接权限跳过，Ruff 和 mypy 通过。模型以 Mock 验证。

**任务44历史验收：** 44实现46a0b59、故障修复3a27695、初评记录7e6eb58；父会话新跑35项聚焦回归及真实本地链路通过，复核真实三组三十题与台账。原预算共49/50次、584607输入bytes，RAG10完成、Wiki9完成/1失败、hybrid10完成；混合未显示稳定优势且更慢，继续保留RAG默认。正式专家盲评仍HUMAN_BLIND_REVIEW_PENDING，不能宣称准确率提升或历史MODEL_UNAVAILABLE唯一根因已确定。真实GEO公网验收与Task15发布收尾独立保留。

## 恢复工作时先做什么

**Task 52 发布准备已验收。** Git 克隆后可按安装指南恢复锁定依赖、启动工作台并设置个人模型。独立 Windows 首启和真实 R 审批链路通过，详细门禁、R 仓库标签差异和安全扫描范围见 [发布验收](../reviews/2026-11-06-task52-release.md)。远端 `main` 的实际发布提交及 CI 以 GitHub 为准。后续共享以发布分支为基础，本地旧开发提交保存原始历史。

公开准备补齐 Python CI 的套件隔离与 PDF 可选依赖检查。基础安装的 mypy、启动及模型配置回归通过。公开历史保留源码和安装指南，使用 no-reply 地址；完整内部记录保存在独立的私有仓库。

Windows 启动修复将 R 检查作为单行表达式传给 Windows PowerShell，避免 CRLF 截断。脚本仅接受 R 探针带标记的有效目录。启动回归及隔离工作台的 HTTP 200 实测通过。

聊天启动后的历史失败提示已修复。旧事件仍用于恢复会话，打开聊天后发生的失败才显示在当前错误横幅。前端 57 项、类型检查、构建和真实浏览器回归通过。

**2026-10-23 验收收尾：** 用户授权逐项完成、父窗口检查，并明确要求增加并行聊天。三路按文件互斥修复，父窗口是唯一Git索引/提交者；现均已停写。48/49父验收完成，已达到本轮批准的表达矩阵链路，收尾提交后删除bio-agent自动跟进。保留renv、旧49/50台账、用户8000与根runs，不自动新增编号。

1. 进入 `.worktrees/bio-agent-mvp`。
2. 阅读根目录 `AGENTS.md`、已批准设计、实施计划和本文件。
3. 运行 `git status --short --branch` 和 `git log -5 --oneline`。
4. 2026-11-11个人文章知识库54–56已完成并通过统筹验收；先读本文件顶部、personal-articles与Task56复盘，不重复领取54–56，不自动新增57。Task51已有10模型/18ORA家族/144产物独立核查完成，不重复启动旧付费脚本或盲目重拟合；旧科研验收不授权恢复真实模型预算。
5. 自动模型测试继续Mock；本轮真实DeepSeek授权仅用于已完成的帕金森验收，累计5请求（含1旧环境401、1早期成功聊天、完整成功3次），不能据此恢复旧文献额度或无界继续调用。旧PR保持Draft，本地验收不代表远端CI通过。

## Task51 帕金森科研深化（2026-10-28）

- 用户明确授权协变量调整、质量敏感性与通路分析，新增独立研究脚本，不变更生产双组契约。预先固定10拟合：原始/年龄性别/加RIN/full加PMI，RIN≥5/≥6、共同年龄65–90、唯一PMI45影响，以及两统一Cook补充对照。真实R全退出0；原38937行按ID对齐原统计最大差0。全63唯一CAU供者、PD31/Control32，完整协变量，full满秩6、条件数4.1262。
- full显著4055（上2100/下1955），四敏感性全部同向、其中2681（上1404/下1277）各自仍FDR≤.05。RIN会影响组织与技术信号，减少显著不直接当假阳性。PC1与RIN rho−.737，VST/PCA未回归协变量；原双组359个计数替换与连续协变量机制不同，Entrez3067反转经统一Cook对照证实受替换影响，不作生物结论。
- 官方NCBI当前Gene快照194025条，原p13注释接口失败后改官方fallback；统计38937行保留、37227获注释，1710未映射。Reactome98全表97MB及人类Entrez派生18MB hash/来源/时间完整；224个accession行明确过滤并另存。主背景9978，上/下各1687通路BH含零命中，显著103/154；共同背景9877，主模型及四敏感性均显著条目73/12，层级重叠不当独立机制。
- 结果更支持能量/突触相关基因较低与应激/染色质相关基因较高的组织关联；SNCA/TH/LRRK2等11预设基因在主模型全部未过FDR，不迎合经典基因叙事。HSPA6等四项敏感性显著同向；HIV/SARS或PDL1通路不作感染/同名基因上调/治疗证据。覆盖缺失12CAU及PD_10跨脑区标签冲突如实记录，未混PUT或暗改标签。
- 完整HTML/Markdown、7组PNG/PDF、基因与18族ORA/背景/来源/质量CSV、manifest在`data/task51/research-20261028`，模型/诊断/sessionInfo在`data/task51/models-20261028`。两路只读方法/科学复核通过；父独立复算10模型、18族p/q/重叠/背景、144产物hash与11面板/7图通过。Ruff通过，mypy显式src/bioagent114文件通过，Python最终30passed/3.34s，R新3tests/8断言通过。详细结果/红灯/原始失败/命令见`docs/reviews/2026-10-28-task51-research.md`。
- 本轮是一次性研究，不能称已把协变量/富集接入产品或实现无人干预科研；无独立队列、细胞去卷积、因果或临床验证。最终明确暂存10份任务文件后八hooks全Passed、cached diff检查退出0；保留renv原SHA256且不入暂存，不动用户8000/根runs/旧台账、不push/merge。

## Task50 真实DeepSeek与帕金森矩阵（2026-10-26）

- 用户明确授权本次真实API，先写2026-10-26-parkinson-live.md，保持唯一50。脚本显式live和profile-id，读取页面保存的配置/系统凭据；原配置只读，隔离DB仅保留非秘密配置/credential_ref，不打印/保存Key。首次误用旧环境Key的401如实记录并改为显式配置选择；旧文献评测台账不动。
- GSE205450官方NCBI HISAT2/featureCounts矩阵119/150样本覆盖，缺失31明确审计；选CAU63供者PD31/Control32，排除其余56脑区样本，未将双脑区当独立重复。39376输入基因/439全零移除，结果38937/有效padj28365，上4127/下4166/显著8293，缺失padj10572/pvalue0。统计CSV SHA7af6ee8367e49c64ec94997b515947af1bce9ca3f2b884b9a2a498eef7a3e541，24产物与PCA63ID/显著表复核通过。
- 最终live-20261026-03退出0：真实DeepSeek设计讨论、Planner和解释均HTTP200；审批前RRunner0，批准后1。累计本Task50共5请求/16308消息输入bytes，输出max_tokens1800/次；仅同步Planner有完整usage，不能声称总token或费用精确值。真实模型原解释保留，并纠正“稳健下调”、NA归因、严格小于阈值及未经核实的机制描述。
- Windows手动脚本顶层应用导入导致spawn解析触及512MiB，改为main延迟导入后同一39376×63实际矩阵在默认限额下通过，未改生产限制/代码。人口学字段标签含冒号的解析先红灯再修复，独立重建审核源记录并验证统计输入hash不变。自动离线回归最终15passed/10.06s；全仓Ruff/mypy114通过，提交门禁见50记录。
- 审核附件result-review.md、自包含parkinson-reviewed-report.html、overview PNG/PDF与绘图源码在ignored data/task50/review-20261026；原R四图/报告/manifest及真实回复保留。PD/Control年龄中位数75/68.5、RIN6.1/6.9，PCA重叠及两个低RIN偏离点需进一步质量/敏感性核查；未执行协变量调整/富集/诊断验证或原论文复现。
- 48–50复盘：已证实矩阵→确认/审批→真实模型规划→确定性统计→产物→模型解释的工程链路；供者筛选仍经本窗口核验，科学解释仍需审核，不等于一句话无人干预自主科研。正式发布与远端CI保留，后续不自动新增51或跟进。保留renv原hash、用户8000/根runs，无依赖升级、push/merge。

## Task49 真实公开矩阵完整链路（2026-10-23）

- 父窗口独立验收：基线d366d24，真实GEO/单文件双路径各审批后1次R、批准前0次，输出20,047行、上2,794/下2,953及登记产物hash一致；独立115项基线与R21tests/44断言通过。三路修复上传替换/转置、阈值等号/NA描述、GEO正文异常/上传并发/取消发布竞态。修复后父138项通过，另1项解析超时隔离通过；随后串行21项通过/1项故障测试前置失败，增强注入命中断言与仅测试fixture预算后最终22项/174.57s全通过。前端9组件、build/typecheck、矩阵3项及公开数据2项浏览器通过。真实缓存R再跑结果SHA不变，NA证据padj3887/pvalue0。原始失败、根因未锁定部分及限制如实保留，不冒称所有历史集合最终全绿。最终全仓Ruff/mypy114与8hooks通过，详见49-parent记录。
- 起点5a03065，先编写`docs/superpowers/plans/2026-10-23-public-matrix.md`后实施唯一49；来源/命令见`docs/public-matrix.md`，完整红绿、失败尝试和限制见`docs/reviews/2026-10-23-task49.md`。仅既有worktree/agent分支，无真实LLM/Key/付费额度、依赖升级、用户8000/根runs操作或push/merge。
- 官方GSE60450作者featureCounts read counts，SOFT核实mm10/Subread、完整列名/组织/平台/阶段。GSM1480297/298 Virgin与GSM1480301/302 Lactating，均基底细胞、不同阶段独立小鼠，每组2，非同鼠基底/腔面配对比较。原矩阵27179基因/12样本及Length保留；确认排除8个其他细胞/阶段样本及Length。gzip 513592 bytes，SHA256 906b6ec4c33e95ca0ba454a3e0d07ad74e9cb7528ee38b89a9b122f5674a5f0d，URL/UTC下载审计及SOFT hash见使用说明。
- 真实暴露的兼容问题均先红灯：stream.content/超限未关闭、来源targ=self缺样本、可选目录真实空响应、gzip临时名丢内部后缀、32KiB聊天限额误拦矩阵、R未遵循Python全零去除、最终QC覆盖输入WARN、报告未显示证据数量。仅multipart矩阵上传沿既有限额；普通JSON32KiB、owner/CSRF、DNS固定/allowlist不变。R只移除本次4样本全零行，不增加低表达/方差过滤；小fixture剩余基因log2FC/p/padj与无零基线1e-10一致。
- 最终真实命令`uv --cache-dir data/task48/uv-cache run --no-sync --offline python scripts/verify_public_matrix.py --download --output data/task49/final-verification`退出0：搜索/选择/来源/下载/映射API到原READY待审批run 80198855-2d40-499d-a979-97d85b67f330，单矩阵API到7a279485-d68b-456a-9ccb-80b1fdc69d99；不额外创建第三个GEO run。Mock Planner，审批前0次R，明确批准后各1次真实R，两路径20047行log2FC/pvalue/padj在rtol1e-8/atol1e-10一致。全部产物/源映射/输入hash/报告与四图校验通过。独立缓存默认模式`--output data/task49/offline-final`也退出0，真实R1次、结果hash相同，不冒称当次GEO联网通过。
- 27179输入行中全零7132，结果20047行，16160有效padj，上调2794/下调2953（alpha0.05/no shrink/seed42/Lactating相对Virgin）；QC WARN保留全零数量/每组2样本/3887个NA padj，manifest、R日志、HTML报告及摘要可查。CSV SHA256 8127103408e0512880265c06e2d1f599326890ff1eaedc2693f67ca541fd319f。没有从结果挑选样本或基因，也不将工程数值一致当原论文全部结论复现。
- 最终pytest执行/GEO/报告/transport/矩阵/聊天集合 **187 passed in102.90s**；上次152 passed/1 WinError5文件替换失败，原单项复验1 passed in6.47s，随后整套通过。全R/testthat **21 tests/44 passed expectations/0 failed/0 errors**，保留Windows locale和包构建版本warning。专用真实数据route-fixture浏览器1280/390px **2 passed in5.0s**，不冒充现场模型/R浏览器测试；截图已看。Ruff、mypy114文件和前端typecheck通过。8hooks/cached门禁见收尾记录。
- 局限：每组仅2独立重复/正式分析宜更多；NCBI-generated counts目录、任意GEO格式、TPM/配对/FASTQ和真实模型未验收。四图已目视并与最终PNG hash一致；现有PCA长原始标签可裁切，完整ID/坐标在pca.csv，窄列CSV数值换行，未宣称投稿级排版。所有原始数据/产物/截图在ignored data/task49。renv原SHA256仍为A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A，仅留用户原改动。
- 收尾：8项pre-commit全部Passed，明确暂存计划列出的20份49文件；`git diff --cached --check`退出0后以任务49 message本地提交，提交号及提交后状态以Git为准。renv/数据/SQLite/图表/.env均不入暂存。提交后停止写入，等待父会话独立验收，不进入50。

## Task48 单表达矩阵完整链路（2026-10-23）

- 审查修复：父会话发现`dd58288`的Planner异常后矩阵仍为PLANNING；finally的UPDATE被外层事务回滚。正式红灯先跑出 **3 failed, 11 deselected in48.47s**。改为独立事务持久化FAILED/MATRIX_PLANNING_FAILED；启动将遗留PLANNING及对应turn稳定结束为FAILED/MATRIX_PLANNING_INTERRUPTED，不自动规划或新建run；失败记录重复确认409。确认JSON排序对象键后生成SHA256，键重排幂等且兼容旧确认记录。修复验证与提交结果见下条收尾记录。
- 修复验证：`uv --cache-dir data/task48/uv-cache run --no-sync --offline pytest tests/integration/api/test_matrices.py tests/integration/api/test_workbench.py -q -p no:cacheprovider --basetemp data/task48/fix-regression --tb=short`为 **24 passed in86.46s**；全仓Ruff通过，mypy **114 source files**通过。本轮全部Planner为Mock，未重复真实R或前端检查，统计实现及前端未变。父会话仍需独立验收，本聊天不开始49；提交门禁见下条收尾记录。
- 修复收尾：8项pre-commit全通过，仅暂存3份后端、1份测试和3份文档；`git diff --cached --check`退出0后以任务48修复message本地提交，提交号以Git为准。renv SHA256仍为A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A，留作用户原有未提交改动；不push/merge、不操作根runs或用户8000。
- 计划`2026-10-23-single-matrix.md`，使用说明`docs/single-matrix.md`，实际复核`docs/reviews/2026-10-23-task48.md`。owner/CSRF受控上传、持久化原始hash与确认、有限worker解析/转置；数值/ID/分组由确定性代码检查，raw类型和来源必须明确。确认自动生成标准数据并直接进入原Planner/AnalysisService待审批，模型方向不符拒绝。
- 前端加号单文件入口和对话表单，不需用户提供第二文件。旧pair/GEO/知识库保留；科学映射替换重置、请求代际隔离、确认不可改写，已确认dataset/turn/run可跨重启恢复。实际完成run提供哈希核验的结果摘要和继续追问草稿入口。
- 真实R+矩阵/产物API **17 passed in94.51s**，额外原聊天/知识API **18 passed in11.67s**；未批准R调用0，批准后新旧各1次，200基因log2FC/p/padj在1e-8/1e-10容差一致，四图/QC/报告/manifest SHA核验通过。完整ignored记录`data/task48/final-verification/`。
- 前端 **51 passed/23 files (11.29s)**、typecheck/build通过；默认浏览器 **16 passed/3 skipped (26.2s)**，新增矩阵结果阅读后专项 **3 passed (7.2s)**，1280/390/320px。截图`data/task48/matrix-final/`已查看。浏览器fixture与真实R分开报告，不冒称三项Docling/Wiki/hybrid服务用例已重跑。Ruff/mypy114 source files通过、8hooks/cached检查通过；提交门禁见计划。
- 限制：只支持UTF-8 CSV/TSV raw counts非配对双组，不含TPM方法/自动设计猜测/FASTQ/通用附件；未确认编辑未持久化。来源原始bytes与确认在独立SQLite，manifest绑定规范数据hash，尚无跨机来源导出。无真实模型、公网来源或任意任务效果声明。
- 保留renv SHA256 A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A，不读Key、不使用付费额度、不操作用户8000/根runs，不push/merge。48提交后停止，交父会话独立验收。

## Task47 聊天主界面与按需文件（2026-10-22）

- 起点`b5aa262`，父会话明确释放写入后先写`docs/superpowers/plans/2026-10-22-chat-workspace.md`，TDD实施唯一47。使用说明`docs/workbench.md`；不复用原型模拟回复/统计结果到生产。
- App保留项目/设置，ChatWorkspace按conversation挂载，草稿/pair文件/数据选择独立内存缓存，导航与异步代际阻止旧响应写入新聊天。迟到history与SSE合并，已完成分析不会因后来普通聊天而丢失文件；run/plan/产物从原API恢复，关闭预览不终止运行。
- 默认中心聊天无常驻右栏；左下知识库/设置，输入框选库/原有RAG-hybrid模式。加号只提供真实counts+metadata导入和明确知识库入口，不假装支持普通PDF附件或自动metadata。GEO、Wiki、Skills/MCP及模型配置能力保留。
- 真实计划参数和确认/批准、拒绝、运行状态/QC/文件链接留在对话；run cancel复用原接口，服务端revision/hash/人工审批不变。产物列表仅新增basename和固定media_type，下载仍不透明ID+hash核验。文本/CSV转义，有界读取、PNG/JPEG和sandbox HTML按需预览；原文证据侧栏撤销沿用原服务。
- 前端 **50 tests / 22 files (10.02s)**，typecheck/build通过；定向产物/工作台/分析API **23 passed (106.25s)**，模型均Mock。全部默认浏览器 **13 passed / 3 skipped (21.8s)**，真实HTTP route fixtures，含320/390px、深色、multipart导入、草稿/数据/文件隔离、审批取消恢复和100PDF批处理。三项需独立真实Docling/Wiki/hybrid服务的旧测试按既有开关跳过，不宣称已重跑真实文献链路。
- Ruff通过、mypy112 source files通过、八项pre-commit和cached diff检查通过；提交范围及记录见任务计划。截图ignored `data/task47/playwright-final2/`，已实际查看桌面、报告预览、320/390px、深色。没有真实Key/模型/R调用、依赖更新、数据库重建或根runs/用户8000服务操作。
- 限制：刷新清空本地草稿/未发送文件；历史恢复沿用现有单页窗口与最近分析，没有全历史分页/跨聊天文件汇总。预览8MiB、CSV100行/50列，未支持格式提供下载；HTML的外部资源受限，完整版本可下载。单矩阵识别、自动metadata、通用聊天附件后端和新统计均留待后续独立编号。
- 45–47工程自查已记录，父会话尚需独立验收和整体复盘；47提交后停止，不自动实施48。renv原SHA256 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`，仅作保留，不格式化/暂存。

## Task45 文献分块与证据选择（2026-10-21，2026-10-22恢复收尾）

- 起点e5da324，既有worktree/agent分支。按用户“先改看看”的授权实施唯一45，取代旧停止45说明；恢复时核验HEAD=f99bada，只保留并提交原45改动，没有回退Task46设计/进度，也没有实施47。计划 `2026-10-21-literature-chunking.md`，逐题与限制见 `docs/reviews/2026-10-21-task45.md`。
- 保留Docling解析，正文按同页同节/句子/token计数合并，目标400、正文上限450；表格完整行重复已关联元数据。新块逐元素/字段/字符区间/页码/哈希归属，模型输入用紧凑映射；不跨页合并误导旧预览。算法版本显式区分，旧索引哈希兼容；只有显式重建才迁移并撤销旧Wiki/历史答案，失败不复活。图注/OCR仍有13个超窗块、最大3239 token，沿用窗口池化，不宣称视觉理解或全部证据单窗。
- 混合原文排名优先，再在24000字节预算内补充去重Wiki来源，Wiki导航≤1/4；新增实际原文路径/仅Wiki引入/重复候选审计。A保留旧索引与真实旧Wiki，仅改合并，60/60原文候选保留（包括06第六条、09第四条），仅Wiki引入58块；没有把新分块映射到旧Wiki冒充新构建。
- 真实本地E5/Qdrant前后对照只在ignored `data/task45/comparison`，同三篇/原十道development题、同source/解析SHA与版本、同top6及24000预算。旧基线在改生产代码前锁定；评分由精确来源区间重算原payload，29/29参考可映射、未映射0、解析失败0。每组十题全部保留，无答案题不按检索命中计正确拒答。
- 锁定整段参考覆盖：旧RAG7/29→新RAG15/29，旧混合9/29→A仅合并11/29；实现代理未盲的原24项事实支持复核依次8/24、16/24、9/24、12/24，均非答案准确率或正式专家评分。新索引4217→316块，短非表块3550→16。04均值±仍未召回、06缺QC度量/3 MAD，07/08仍不完整；A观测更慢，旧混合32.59s→A43.73s/题，旧/新RAG2.20/2.17s，单轮且非受控速度基准。实际输入更多，不能脱离字节量解释提升；保留RAG默认。
- 原红灯同节合并1 failed、Git旧合并函数1 failed；沙盒asyncio卡在本机socketpair而中止，改用获准本地执行。中断前最终受影响回归113 passed in37.57s；**恢复后新跑**同集合（`--basetemp data/task45/resume-final-20261022`）为 **113 passed in58.06s**，Ruff All checks passed，mypy112 source files通过，前端typecheck退出0。模型均Mock；无UI改动，不跑全浏览器或无关R统计套件。pre-commit/cached收尾结果见下条记录。
- 本轮供应商调用0，没有读取Key/新建付费台账/消耗旧49/50额度；原台账SHA256保持A867AE72BA9D4403DA7E927341CBDBF3BF3C86658F2D6F4157BC2034D65E6BED。新答案/新Wiki真实质量比较仍需独立授权，不因此阻塞工程收尾。renv原SHA256保持A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A；根runs与用户8000服务未操作，不push/merge。下一实施任务47按上方已批准方向由父会话安排，45聊天提交后停止写入。
- 收尾明确暂存18个任务45文件，`uv run --no-sync --offline pre-commit run --all-files`八项hooks全部通过，`git diff --cached --check`退出0。计划与本记录随任务45实现提交，提交号以Git为准；未暂存renv、PDF/Wiki/索引/模型权重/答案或评测数据，预期提交后唯一遗留为用户renv改动。

## Task46 表达矩阵工作台设计与原型（2026-10-22）

- 最新审阅反馈优先：用户要求普通聊天为主，不拆分步骤页或常驻AI/结果栏。当前原型为本聊天持久目录下`chat-workspace.html`，取代首轮布局。分组、审批、运行和结果文件链接留在对话，点击文件才在右侧查看；关闭后回到完整聊天。当前只迭代任务46设计，不自动开始正式实现。
- 新版`render.py`退出0，`node verify-chat-workspace.mjs`退出0：13项检查通过，errors=[]；覆盖普通聊天/草稿/发送、附件、本地文件预览、文件标签与关闭、示例分组与审批门禁、取消和完成、新建项目/聊天、项目文件隔离、390/320px无横向溢出及深色模式。已查看桌面、文件预览、窄屏和深色截图。初次检查断言大小写/列名不符已纠正，不是原型运行错误；所有分析结果均为合成示例，无真实检索/模型/统计。
- 以下首轮布局和14项检查作为历史记录保留，不能视为用户已接受；正式方向以上述反馈和更新后的规格/计划为准。
- 用户最初要求全流程，随后明确从表达矩阵开始、不做FASTQ比对/定量，并要求先设计和看原型。试作的FASTQ模块/测试/旧文档已撤回；现有生产API、R、React没有本聊天新增实现。Task45工作区文件、renv和根runs保留。
- 设计见`docs/superpowers/specs/2026-10-22-expression-workbench-design.md`，唯一任务计划见`docs/superpowers/plans/2026-10-22-expression-prototype.md`。两种布局“分析工作台”和“对话工作台”共用上传矩阵/查找公开矩阵、样本确认、方案批准、模拟运行和结果工作区。Raw counts与TPM/log分支明确区分；后者只演示探索分析，不进入DESeq2。
- 原型文件名为 `expression-workbench.html`。本地render退出0，Chromium检查脚本`verify-expression-workbench.mjs`最终退出0：14项交互检查通过、pageErrors=[]。390px浏览器内容视口358px、scrollWidth358px；已查看桌面、来源选择、对话布局与窄屏截图。所有研究、矩阵、图表和问答都是合成演示，无下载、Key或真实计算。
- 中间原型缺陷和修复见计划记录；曾忘记render的`--force`导致退出2，纠正后重建成功。未运行无关生产统计/模型测试。下一步先收集用户对原型布局和操作的反馈，再写矩阵入口/自动metadata的正式实施计划；不自动启动FASTQ或新增统计方法。文档hooks、cached检查和提交结果以本任务Git收尾为准。
- 收尾仅暂存设计、原型计划和本进度三个文件。`pre-commit run --all-files`八项hooks全部通过；默认缓存SQLite只读失败属于环境问题，已使用授权本地执行取得真实通过结果。`git diff --cached --check`退出0，提交号以Git为准；保留Task45与renv未提交状态，不push/merge。

## Task 44 父会话独立验收与收尾（2026-10-16）

- 独立审阅46a0b59/3a27695/7e6eb58及混合上下文筛选、快照/source epoch撤销、工作台动作所属、模型调用上限与评测分母。未发现阻止工程交付的新缺陷；质量与性能限制保留，工程通过不等于效果达标。
- 新跑 `uv run --offline pytest tests/unit/knowledge/test_hybrid.py tests/unit/knowledge/test_evaluation.py tests/unit/knowledge/test_pilot_budget.py tests/integration/api/test_workbench_knowledge.py -q -p no:cacheprovider --basetemp data/task44/parent-check-20261016-b --tb=short`：**35 passed in19.42s**。首次误填不存在test_pilot.py为0 tests，纠正路径后采用上述有效结果。
- 新跑 `uv run --extra rag --offline python scripts/verify_literature_hybrid.py --output data/task44/parent-local-20261016-b` 退出0：3份自制PDF真实Docling/E5/Qdrant/Wiki存储，纯Wiki无正文search、取消、Wiki单独撤销、原文重建/删除通过；LLM仅Mock，不作语义质量证据。查看既有真实生产UI验收result.json及原文PNG/390px撤销截图，恢复、取消、撤销和SSE回放撤销均true；本次未重跑浏览器，不冒称新UI测试。
- 父会话通读三组30条答案与锁定参考，另核对06/09实际原文及sent_chunk_ids：混合确实排除了RAG第6条3000 HVGs/Harmony上下文和第4条13.5小时段落，实际6350/8175 bytes均未达24000上限。支持固定top6交替合并挤出相关原文这一局部诊断；不把所有缺答归于它。超图事实有改善，QC/GLMM耗时退步，表格±三组均缺答，跨论文解释不等于引用充分；无稳定整体优势。此为父会话工程代理复核，知道模式和开发过程，不是独立专家盲评，不填写正式scores或准确率。
- 只读核验三组protocol/implementation/model/generation/corpus/question_ids一致，完整30题且无回退。台账49次保留1次旧未知传输；48笔已知usage合计188926 token，未知项不按零计，总费用未知。父会话未调用供应商，不消耗剩余1次。正式60题/保留集/专家盲评未完成；仅获授权的小样本运行完成。
- 42–44整体复盘见 `docs/reviews/2026-10-15-tasks42-44.md`，使用见 `docs/knowledge-hybrid.md`。保留默认RAG；后续优化需另有任务，不扩展45。`git show --check`检查三个44提交通过，`uv run --offline pre-commit run --all-files`八项hooks通过，三个文档diff检查通过。提交仅本次三个文档，保留renv既有SHA256及根runs，不push/merge；最终暂存检查与提交号以Git为准。

## Task 44 故障修复跟进（2026-10-16）

- 基于46a0b59，保持原分支/worktree，仅处理用户“为什么、怎么办、怎么解决”及明确继续授权，不领取45。使用systematic-debugging，所有新守卫先本地红灯后实现；没有新的子代理或产品多Agent功能。
- 本地HTTP/1.1 keep-alive假服务器复现：asyncio.run首探测成功，随后TestClient后端使用SDK按endpoint/timeout缓存的异步客户端时报Event loop is closed。探测改走现有backend portal，同一循环连续调用回归成功。真实第2次未记录底层异常，不能回填唯一根因。
- 人工恢复追加事件，保留旧calls/bytes/usage未知；存在RESERVED_UNKNOWN拒绝恢复。所有调用前持久预留，仍50次、单次32000/累计1600000消息bytes、输出2000token、未知传输停止、无自动重试/换模型。用户答“继续，沿用原50次总预算”。
- 恢复后连接正常，但先遇输出JSON校验、未提供导航链接、短标签混引。第4次输出2000token，截断仅为推断（旧响应缺finish_reason）；现增加DeepSeek JSON object、简短声明提示词和明确length拒绝发布。导航只接受服务端已提供候选，丢弃计数，不影响原文引用约束。第11次ID/hash匹配而两条quote不匹配实际text，严格拒绝未发布。
- Wiki输入新增可选min_context_chars，默认0兼容；本次80，跳过非表格短标签、完整保留表格，不改RAG原文索引。coverage以全部原文为分母并记录filtered_short_chunks。剩余额度动态缩段并预留30问，成功响应有界内容/finish_reason写ignored，原始异常体和Key不落日志。
- 本地相关回归114 passed in39.42s；过滤专项先1 failed/14 passed，后38 passed in19.95s。Ruff通过，mypy112 source files通过，8项pre-commit通过。初次广回归误用不存在路径为0 tests/退出1，纠正后取得有效114通过；全工作区diff检查包含用户renv既有空白，最终以明确任务文件的cached检查为准，不修改renv。
- 真实恢复已退出0，同一data/task44/real-pilot。成功Wiki用7次、54530输入/4017输出token；coverage分别30/508、30/2331、29/1378 chunks，过滤307/2141/1102短块，均truncated。综合输入17/89 chunks，导航丢弃0；有限覆盖不代表全篇结论。
- 最终台账49/50次、584607消息输入bytes，最大单次23975 bytes，输出限额始终≤2000。48响应/1旧MODEL_CONNECTION_FAILED；48次已知usage小计173271输入/15655输出/188926总token，旧第2次usage和总费用仍未知，不按零计。无新的传输故障、无在途预留；stopped=false表示本次正常结束，默认非空目录仍拒绝重跑，不追加剩余1次。
- 三组同题、同语料/模型/Wiki快照、实现与schema hash已只读核验；均live且没有fallback，完整30分母：rag10 COMPLETED，wiki9 COMPLETED/1 FAILED，hybrid10 COMPLETED。Wiki pilot_04模型拒绝从缺失Table2摘录编造数字，返回空citations，违反当前ModelAnswer至少一条引用契约而报MODEL_OUTPUT_INVALID；不重试、不删题、不当正确答案计入。blind-packet/reference-sheet/scores/manager-key已生成，评分仍空，HUMAN_BLIND_REVIEW_PENDING。
- 实测每题平均耗时rag6.62s、wiki101.94s、hybrid74.89s（含检索/校验，非仅供应商延迟），Wiki/混合本地链路明显慢；本轮不扩大到性能改造。只读审计与简要结果保存在ignored operator-audit.json/operator-summary.md。最终文档和提交检查见本任务fix提交；不push/merge，不改用户8000服务或renv。
- 用户追问“效果呢”后只读复核30条答案及锁定参考，初评见ignored `data/task44/real-pilot/preliminary-effect-review.md`，没有新增调用，正式scores仍空。混合补全超图基础事实，但QC参数及GLMM耗时反而漏答，尚无稳定优势；表格±三组均未答出，无答案剂量题三组均拒答。实际audit证明固定top6交替合并将RAG第06题第6条QC流程片段、09题第4条13.5小时段落挤出，context分别6350/8175 bytes，未耗尽24000预算。跨文献综合更流畅也不代表引用充分（缺MASLD支持段）。这是参与实现的代理初评，非独立专家盲评；不生成准确率/显著性，不修改实现或启动下一任务。

## Task 44 Wiki+原文混合检索与评测（2026-10-16，初次记录）

- 起点a33685b，指定worktree/agent分支；先writing-plans、再executing-plans执行唯一44。子代理分别负责工作台UI、评测和语料准备，未增加产品多Agent编排。初始红灯缺hybrid模块；不重复42/43、不push/merge、不开始45。
- CURRENT Wiki用BM25/本地E5独立检索，页面/同库链接补找原文，与原文检索轮流合并去重；纯wiki不调用正文search。上下文独立原文/派生预算，完整chunk和声明选入，按实际原文筛掉无法回源的Wiki陈述，记录retrieved/sent数量、字节及chunk/page IDs。正常无Wiki显式回退原文，实验禁止回退；rag默认，Wiki不算独立研究，引用合法不当语义正确。
- 对话持久rag/hybrid模式；提交冻结模式、库、原文revision、Wiki generation/page集合和模型。模型action无mode/scope/path权限；新增来源不扩展在途轮次。读取/生成/预览/SSE重新校验。source epoch让失败/取消重建也永久撤销旧答案，补红灯1 failed/4 passed后修复；重启中断清空原文与派生上下文。旧记录字段默认兼容，普通聊天/GEO/分析审批保留。
- 独立审查修复两处：Wiki未随实际原文裁剪声明（红灯1 failed/3 passed），普通回退仍保留Wiki引入原文（改为重新仅用原文候选）。DeepSeek SDK真实HTTP Mock先复现None字段仍被序列化，再去掉seed/max_completion_tokens字段，保留官方extra_body.max_tokens及thinking disabled；不改用户配置、不承诺未知token/费用上界。实现hash含混合、Wiki、快照契约和受控供应商源码。
- 三模式评测保持相同hash/模型/上下文/题目；增加10题pilot（全development），保留正式60题六类各10与15/45隔离。Wiki成本/覆盖/版本记录；参考不进入构建/生成，评价不写回Wiki。盲评移除模式/检索分数，未填评分null，失败/取消/NOT_RUN全分母，配对拒绝成功前缀。无Wiki的dry-run仍保留分母并标MISSING，live失败关闭。
- 最终真实离线API命令 `uv run --extra rag --offline python scripts/verify_literature_hybrid.py --output data/task44/acceptance-final` 退出0：三份自制PDF真实Docling/E5/Qdrant/Wiki存储，LLM仅内存Mock。三种上下文实际不同、纯wiki无正文search、回源、取消、Wiki单独撤销、原文重建/删除与SSE撤销全部通过。产物仅ignored。
- 后端最终命令含hybrid/pilot预算/retrieval/wiki/evaluation、三个API专项及turn_service：**99 passed in43.45s**。前端最终 **19 files/42 tests passed in53.01s**，typecheck/build退出0。Ruff All checks passed，mypy112 source files通过，pre-commit全仓8 hooks通过；最终暂存检查见本任务提交记录。未跑无关Python/R统计套件。
- 真实生产UI+独立4184服务第一次及最终均 **1 passed(1.5m)**，验证三PDF/Wiki初建、rag/hybrid、回源PNG、切换/刷新/取消、重建后历史/预览/SSE撤销与1280/390px布局；已查看最终原文/窄屏截图。中间复跑遇默认5s图像等待失败，trace显示PNG请求尚未完成而非已返回错误；等待对齐renderer15s+校验启动边界，仍要求真实PNG完整加载且可见。随后遥测监听在刷新后读取已销毁response body使测试提前退出，修正监听导航竞态后最终成功；产品代码不因这两项测试修正改变。自建4184验收服务收尾关闭，用户8000未操作。
- 用户已直接确认向DeepSeek发送三篇选定论文（HDCTI、单细胞差异分析假发现、MASLD→MASH，48页）的有界摘录，10题/三组/全局50次、输出2000、消息输入单次32000/累计1600000 bytes。独立隔离库重新解析索引；人工参考含19元素/29支持子串，两表格题查看PDF。跨chunk参考先红灯再精确完整覆盖重映射；不使用Mock替代真实论文。
- 真实结果：`data/task44/real-pilot/global-ledger.json` 为 **2次、23454输入bytes、stopped=true**。第1次最小探测成功（14输入/5输出/19总token）；第2次Wiki首段23426 bytes、输出限额2000，MODEL_CONNECTION_FAILED，diagnostic=connection、HTTP/request ID均null、usage未知。此笔按可能计费保留，不退款、不重试。Wiki发布失败，无真实答案；rag/wiki/hybrid均10个NOT_RUN，共30完整分母。REAL_COMPARISON_PENDING，无准确率、无独立盲评结果；最小探测不能证明大输入/完整协议或历史故障根因已修复。
- 构建预检原需13调用（探测+构建最多20，预留30问）：三篇覆盖90/508、92/2331、104/1378 chunks，均truncated，页面输入范围分别1–4、1–6、1–3；因第1构建请求失败，这些只是计划覆盖，不能说已完成摘要。所有原文、Wiki输入/索引/台账/答案/参考均ignored，无Key入Git。
- 使用/启动/API见 `docs/knowledge-hybrid.md`，三组工具见 `docs/knowledge-evaluation.md`，整体复盘见 `docs/reviews/2026-10-15-tasks42-44.md`。唯一应保留的未提交用户文件是renv/activate.R，SHA256仍A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A；根runs未操作。
- 收尾明确暂存37个任务44文件，`git diff --cached --check`退出0，暂存后 `uv run --offline pre-commit run --all-files` 8 hooks再次全部通过。未暂存renv、PDF、Wiki内容、权重、索引、台账/参考/答案、运行数据或Key。任务44提交后停止，实际commit及最终状态以Git记录为准。

## Task 43 文献 Wiki（2026-10-15）

- 父会话独立工程验收（`a940ccb`）：审阅来源quote/hash匹配、原文/模型快照、输入覆盖、调用预留、原子发布/复用、source epoch及SQL触发器级联撤销、跨库API和UI卸载隔离。新跑Wiki单元与API专项 **13 passed in17.88s**；独立真实Docling/E5/Qdrant脚本输出 ignored `data/task43/parent-acceptance-20261015`，退出0，三份自制PDF、首次5次Mock/增量2次、重启一致、重建及删除级联撤销通过。查看子会话真实浏览器记录和PDF原文/390px页面截图，layout-390为scrollWidth390/overflow空；未重复整个浏览器套件，未宣称本轮重跑该UI。`git show a940ccb --check`退出0。工程验收通过可进入44；真实供应商协议/费用/Wiki语义均仍未验证，不能把Mock摘要当效果。
- 起点 `ee974ed`，既有 `.worktrees/bio-agent-mvp` / `agent/bio-agent-mvp`；按已批准 Wiki 设计使用 writing-plans 制定单编号任务计划，并按 executing-plans 在本聊天实现。不重复42，不开始44，不新开聊天/产品多Agent编排，不 push/merge。用户 `renv/activate.R` SHA256保持 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`，根 runs未操作。
- 新增独立Wiki强类型契约、SQLite任务/输入/实际调用/页面版本/依赖/head记录。显式preflight/build冻结READY原文source/parse/index及source epoch、模型/profile、提示词/schema/input hash。上传不调用模型；预检不读凭据。每条生成陈述回指实际发送主chunk的quote/hash及库/document/element/页码；归属和匹配不作为语义蕴含保证。
- 完整chunk分段，长论文保留覆盖率和跳过/截断信息；论文页合并分段，综合按文献轮流选有界原文，页面/导出携带实际覆盖。每次系统+JSON输入有字节上限，冻结输入与发布页面各8MiB；输出返回后按字节拒收超限内容。调用前持久化预留，无隐式重试或自动模型切换；缺失usage为null/部分未知。沿用用户模型协议绑定max_tokens/num_predict，但Wiki profile协议尚未真实验证，不能承诺供应商token/费用上界，预检/UI/说明明确提示。
- 无变化SKIPPED零调用；新未READY文献只标待更新，不重复重建相同READY内容。未受影响论文页复用，受影响论文与聚合页重建；模型/profile/提示词/schema变化全量重建，避免混合快照。完整验证后事务切换generation；中途/发布失败保留旧有效版本，不生成失败占位摘要。
- 原始来源删除、parse/current/index/source/status变化与显式索引重建请求，在原事务内递归撤销当前/历史页面及聚合链接；在途索引排除出Wiki来源。source epoch阻止迟到构建发布；物理hash篡改在读取时持久撤销，恢复原始bytes也不复活旧陈述。STALE列表不返回陈述/引用/链接，页面/导出/预览拒绝。取消/重试/关闭/重启均有持久终态，重启不自动模型调用。
- 新API和管理页提供预检、开始/停止/重试、状态、论文/概念方法/主题页面、链接、固定Markdown导出及原文结构/静态PNG/PDF下载。沿用本机Host/Origin/CSRF、进程owner lease和库/UUID归属；本机知识库仍共享，未新增多用户权限系统。模型内容不生成可执行指令、路径、HTML或任意链接，不改AGENTS.md、原RAG/普通聊天、统计/GEO审批。
- 红灯：最初因Wiki模块不存在收集失败；长输入发布coverage缺失为1 failed，补齐页面/导出覆盖后通过。收尾专项先证明在途索引旧READY仍被选入（1 failed）及提示词变化仍复用旧论文页（1 failed），最小修正后最终聚焦全部通过。测试fixture导入/缺父临时目录属于环境/测试设置错误，未计为功能结果；默认uv缓存ACL失败使用已授权本地离线执行。
- 最终命令 `uv run --offline pytest tests/unit/knowledge/test_wiki.py tests/unit/knowledge/test_retrieval.py tests/unit/knowledge/test_store.py tests/integration/api/test_wiki.py tests/integration/api/test_knowledge_retrieval.py -q -p no:cacheprovider --basetemp data/task43/final-verified --tb=short` 为 **48 passed in28.90s**。Ruff **All checks passed**（既有ACL warning），mypy **109 source files通过**。KnowledgeManager Vitest **4 passed**，前端typecheck/production build退出0；不跑无关Python/R统计套件。
- 真实离线API验收 `uv run --extra rag --offline python scripts/verify_literature_wiki.py --output data/task43/acceptance-final-verified` 退出0：三份自制PDF真实Docling→E5→Qdrant，生成5页、首次5次Mock调用，选中短论文重建仅2次（长论文重建为3次，取决于实际分段），另两篇复用；原文quote核验、跨库拒绝、PNG、Markdown、SKIPPED、Mock原RAG、重启一致、索引重建和删除级联撤销均通过。产物仅ignored data，无用户PDF或Key/供应商调用。
- 真实Chromium专项 **1 passed (32.3s)**，使用独立4183 API及生产静态UI，模型均内存Mock：预检零调用→显式构建→主题/论文链接→原文PNG→导出→重建级联失效→取消。首次窄屏断言误把既有流式布局当回归，已按任务41契约修正；随后实测390px出现403px横向溢出，定位长模型名选择框，约束父label后390px/scrollWidth390且overflow空，桌面独立滚动保持。验收截图/布局JSON在ignored data/task43/ui-acceptance；自建4183服务已关闭，用户8000未停止/重启。
- 使用说明见 `docs/knowledge-wiki.md`。工程无未解决阻塞；真实语料、付费调用预算、Wiki语义质量、真实供应商协议/成本和RAG真实基线仍待验收，不能把Mock或合法引用当事实准确性。下一步仅父会话独立验收43，再安排44混合检索/聊天模式与三组真实质量比较。
- 收尾明确暂存20个任务43文件；`uv run --offline pre-commit run --all-files` **8 hooks全通过**，`git diff --cached --check`退出0。未暂存renv、PDF、权重、Wiki内容、索引、数据、报告或Key。任务43实现提交后停止，不开始44；预期唯一未提交改动仍为用户renv/activate.R（上述SHA256）。提交号与最终Git状态见本任务最后commit及交接报告。

## Task 42 模型诊断与文献评测基线（2026-10-15）

- 父会话独立工程验收（`34c5c6e`）：审阅错误分类/诊断脱敏、旧记录默认字段、Ask语料与模型快照、预算预留/未知调用停止、保留集隔离、盲评/失败分母与配对一致性。新运行 `uv run --offline pytest tests/unit/models/test_model_profiles.py tests/unit/knowledge/test_evaluation.py tests/unit/knowledge/test_retrieval.py -q -p no:cacheprovider --basetemp data/task42/parent-20261015 --tb=short` 为 **71 passed in13.35s**；独立CLI dry-run输出 ignored `data/task42/parent-dry-run`，NOT_RUN=1/REAL_BASELINE_PENDING且无API调用；`git show 34c5c6e --check`退出0，renv哈希保持。工程验收通过，可进入43；历史真实供应商故障仍未定位，实际语义基线未跑。受控live目前仅支持两款固定官方OpenAI模型，用户现有DeepSeek不能使用此评测路径；后续实际评测前必须明确支持能力/预算，不能静默换模型或假装该路径已联调。
- 起点b139e60，既有worktree/agent/bio-agent-mvp。未重复验收41；保留用户renv原改动和根runs，不push/merge、不调用真实Key/模型/用户PDF，不停止或重启用户8000服务。原始四次DeepSeek失败没有异常证据，仍不能判断余额、模型名、网络或动作解析；只修复代码已证明的语义折叠。
- 统一错误码区分连接/超时/认证/402/404/限流/协议/5xx/内部与动作/输出校验；精确固定MODEL_ACTION_INVALID保持动作语义，任意异常字符串不能成为错误码。新增diagnostic默认None兼容旧turn/Ask/probe，仅阶段、允许列表类别、HTTP status与受限opaque ID；不存原始消息、响应体、Key、URL、提示词、聊天正文、traceback或路径。前端共享解释不猜测历史原因。
- literature-eval.v1冻结语料source SHA256与parse/index、题目split/category/人工参考证据、生成配置。正式60题六类各10，开发15/保留45；重复ID/文本、跨split重复、证据所属/revision不符拒绝。示例仅两题合成契约，UUID/hash占位，不是专家标注。生成请求无参考答案，wiki_build_input仅corpus无任何题目；wiki/hybrid明确MODE_NOT_IMPLEMENTED。
- CLI默认dry-run零API访问。live显式profile及三项预算，通过本机bootstrap/cookie/Origin/CSRF复用Ask。Ask可选evaluation参数在提交/检索/生成/发布/历史核验冻结来源与模型，统计审批不变。仅两个官方固定OpenAI文本模型可约束预算，DeepSeek/Ollama/自定义兼容配置评测live以EVALUATION_LIMITS_UNSUPPORTED在模型调用前拒绝；不修改它们的普通聊天配置。固定temp0/seed42/prompt版本，完整evidence JSON字节上限，实际消息UTF8 bytes+1024作为保守token上界，绑定max_tokens且无SDK自动重试；每题完整预算预留、失败/超时/usage缺失不退还，usage未知不算零。
- 输出模式/快照/版本/实现hash、逐题状态/答案/证据/耗时/usage，完整分母在bootstrap前持久化；提交前保存中断未知状态及预算，不自动恢复重试。盲评packet与参考sheet无模型模式，manager-key单独保管；空CSV评分不当0，未跑题禁止评分，失败正确率不能为1。汇总逐类分子/分母，配对胜平负/差值/固定seed bootstrap区间，未配齐明确provisional。
- 红灯：首次新增分类/脱敏/契约为7 failed（另23沙盒临时目录权限error，不能算功能结果）；转为可用离线执行后37 passed/2 missing-contract failed。Ask预算/快照红灯4 failed/1 passed；runner暴露checkpoint停止分母漏写；自检完整上下文JSON红灯1 failed。独立只读审查发现本机API拒绝误分类与中断checkpoint丢分母两个P2，分别红灯1 failed和2 failed后最小修复；复核确认两个P2关闭，无新问题。
- 最终定向命令覆盖models profiles、API profiles、evaluation、retrieval/Ask、turn service、workbench knowledge与knowledge retrieval API：**118 passed in25.65s**。最终Ruff **All checks passed**；mypy **105 source files通过**。Vitest **19 files/40 tests passed（2.53s）**，typecheck/production build退出0。沙盒Vitest初次TEMP ENOENT属于环境失败，重跑取得上述有效结果；uv默认缓存/pytest临时目录权限失败也单独记录，最终测试使用可用权限且全为离线Mock。
- 示例dry-run：**NOT_RUN=1、REAL_BASELINE_PENDING**（默认development），未访问API；hybrid CLI明确MODE_NOT_IMPLEMENTED并非零退出。所有Mock分数仅测工具，不作为语义准确率。使用说明docs/knowledge-evaluation.md，人工协议evals/literature/README.md。真实基线阻塞项只为用户尚未指定授权语料和调用/token预算、供应商实际可用性尚未验证；不阻止后续独立Wiki工程，但44效果验收不能跳过。
- 收尾明确暂存27个任务文件后，pre-commit **8 hooks全通过**，`git diff --cached --check`退出0（完整聚焦命令见任务42计划执行记录）。用户renv SHA256仍为A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A且未暂存；未提交数据、PDF、索引、模型权重、Key或运行报告。任务42提交后停止，下一步仅父会话独立验收与安排43。

## Task 41 交接（2026-10-12）

- 父会话独立验收（2026-10-15，`4643fd1`）：`uv run --offline pytest tests/unit/knowledge tests/integration/api/test_knowledge.py -q -p no:cacheprovider` **32 passed in 31.78s**；真实 Chromium usability 专项 **3 passed (8.6s)**，覆盖聊天/左右列独立滚动、设置/知识库可达、100份自动上传/失败重试与390/1000宽度。数据输出 ignored `data/task41/parent-20261015`，浏览器使用固定 API fixture，无供应商/用户文献调用。审阅共享限制、上传循环冻结目标/卸载隔离和桌面/窄屏布局；`git show 4643fd1 --check` 退出0，用户renv哈希未变。任务41验收通过；此结果不等于100篇真实解析或供应商模型质量验收。
- 用户在 RAG 收尾后新报告整体滚动和 PDF 上传无原因禁用，明确授权本任务，并追加“单份 50 MiB，一次可选择 1–100 份”的需求。起点 `cb7ccba`，既有 worktree / `agent/bio-agent-mvp`；没有重新实施任务 38–40，不启动 42、不 push/merge。
- 桌面 grid/flex 视口及收缩轨道约束使聊天、项目和结果各自滚动，标题/输入区保持可用；设置与知识库独立滚动。小于 1200px 恢复页面流，390/1000px 下资源、底部设置与文献按钮可达。基础知识库控件沿用现有样式，长文件名/消息换行。
- 统一 `knowledge/limits.py`：单份 50 MiB、HTTP 每请求最多 4 份、总请求 201 MiB（含 multipart 余量）、UI 每次最多 100 份。上传路由、Store、Docling `max_file_size` 与请求中间件共享常量；前端读取 `/api/v1/knowledge/limits`，旧后端缺此接口时明确提示更新，不猜测上限。
- 一次点击自动逐份串行上传，显示文件大小、已上传/总数及每份状态；失败继续，超限跳过，其余可传，仅重试失败项。上传目标库冻结，上传期间禁切库；停止/卸载阻止后续请求并忽略迟到回调。已发请求允许结束，已成功导入文献保留，解析取消沿原机制。页面关闭后未上传/失败列表不持久化，重新选择时服务端同库 SHA256 去重。
- readiness 的解析/检索独立读取，一项失败不会遮蔽另一项；等待、操作中、文件数量与大小均给可见原因。解析仍串行、200 页、600 秒、4 GiB RSS、100 MiB 输出；文件大小不保证解析内存或质量。
- 红灯：组件 **4 failed**；后端边界 **2 failed (6.53s)**（旧 Store 10 MiB 与请求 41 MiB）；修正浏览器 fixture/工具 buffer 传输后 **2 failed, 1 passed**，捕获 timeline 无独立滚动与提示缺失。
- 验证：知识库后端单元及上传 API **32 passed (12.50s)**；前端 **18 files / 39 passed (2.57s)**，最终上传专项 **4 passed (1.38s)**；默认 Playwright **8 passed, 1 skipped (12.3s)**，最终三项专项 **3 passed (6.9s)**。新用例真实 Chromium 检查 scrollTop、window.scrollY=0、各列坐标/标题输入可见、设置/文献底部与390/1000px无横溢出；100 份合成 File 自动发送、失败继续及仅失败重试通过。截图 ignored `data/task41/final`，已实际查看。
- `npm run typecheck` / 最终 `npm run build`、Ruff、mypy **103 source files** 通过。默认沙盒 uv 访问拒绝与 Vitest worker 临时文件 ENOENT 使用已授权执行环境解决；Ruff 测试行长已修正。八项 `uv run --offline pre-commit run --all-files` 全通过，17 个任务文件明确暂存后 `git diff --cached --check` 退出 0，renv 未暂存。默认沙盒不能写 worktree index.lock，使用已有 Git 提交授权完成暂存和提交。
- 限制：100 份浏览器上传使用 API fixture，合成 4×11 MiB/50 MiB 后端测试禁止解析；本次不声称100篇真实解析/检索质量，不调用真实供应商或使用用户 PDF。用户8000服务未停止/重启；新 dist 已构建，必须由用户重启后端并刷新才可应用新限制。根 main runs 未动；renv 用户哈希保持 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`。

## Task 40 交接（2026-10-12）

- 父会话独立验收（`6d799ce`）：审阅每对话选库、固定库/索引/模型快照、动作及读取归属、取消/切换隔离、可信引用与撤销、PDF/图表预览及既有审批边界。新运行 `uv run --extra rag --offline pytest tests/integration/api/test_workbench_knowledge.py -q -p no:cacheprovider` 为 **7 passed in 8.73s**；`git show 6d799ce --check` 退出 0。独立服务数据目录为 ignored `data/task40/parent-ui-20261012`，真实本地 UI 用例 **1 passed (1.1m)**：三份合成 PDF 使用真实 Docling/E5/Qdrant，问答仅内存 Mock；2026-10-12 UTC 12:42:17.092 开始、12:43:08.389 三份 READY、12:43:21.869 完成。六条检索命中、验证后分段、PDF/表格/图片、选择切换/刷新、重建/删除撤销三轮答案、旧资源 409、失效 SSE、窄屏通过；实际查看 PDF 页、图片和撤销窄屏截图。38–40 整体复盘通过，无阻止本轮收尾的问题；测试服务已停止，未调用真实供应商。
- 实施计划 `docs/superpowers/plans/2026-10-12-literature-workbench.md`；使用、准备、失效规则与真实 UI 重跑命令见 `docs/knowledge-workbench.md`。仅任务 40，不 push/merge/PR，根 runs 未改动。
- 工作台接入库管理、批量 PDF、解析/索引独立 readiness 与阶段、取消/重试/重建/删除；按对话保存库选择，切换/刷新恢复，安装文档可直接打开。缺可选依赖不阻塞既有聊天/分析。
- 强类型 `knowledge_ask(question)` 不允许模型选库；提交时保存服务端 READY 索引集合及模型快照，复用当轮临时客户端。新增文献不扩展本轮范围；排队/生成/历史读取时原版本失效稳定拒绝。工作台只保存 ask 引用和操作状态，不复制已验证答案或未经验证知识前言，撤销后 SSE 不重放旧答案。
- 新读取路由核对 owner、conversation/turn/ask 和实际引用，重验磁盘哈希。静态 PDF 页固定无网络子进程渲染，有时间/内存/输出限制，避免浏览器 PDF 插件被 sandbox 阻止；原 PDF 作附件下载。表格结构/图注/脚注及图片裁剪有受控预览。页面转义内容、忽略模型链接，每两秒及聚焦时撤销失效答案/打开预览。
- 定向后端 **140 passed (109.79s)**，随后仅增加旧 JSON 默认字段兼容测试，最终任务定向 **7 passed (9.27s)**；前端 **35 passed / 17 files (8.54s)**。全部浏览器 **6 passed (1.2m)**，其中真实 Docling/E5/Qdrant 与 Mock 问答流程约 1.1m，五项既有 fixture 回归覆盖模型、GEO/确认/审批及扩展。typecheck/build、Ruff、mypy **102 source files**、八项 pre-commit、暂存 diff 检查通过，详细命令与真实结果见计划。
- 真实 UI 记录与实际查看的截图：ignored `data/task40/ui-acceptance/`。三份短合成 PDF 解析/索引 READY、检索六条命中、生成与验证事件、分段答案、PDF 页像素/表格/真实 picture 裁剪、选择切换/刷新、重建/删除撤销三轮答案、旧 PDF 409 与失效 SSE 不重放、窄屏通过。模型与凭据为内存 Mock；未读取真实 Key，未做真实供应商问答验收。
- 38–40 复盘依据：解析→独立 READY→固定范围/模型→可信答案→核验预览→撤销在实际 UI 连通，统计执行仍在原人工审批边界。旧 JSON 新字段提供默认值，无破坏性迁移。剩余限制为短合成英文语料、OCR/双栏/跨页表格缺陷、图像检索措辞敏感、无视觉推理、无真实问答语义质量验收；引用归属不等于语义正确。父会话独立验收和整体复盘已完成，详细记录见整体复盘文档。
- 已保留 `renv/activate.R` 用户改动，SHA256 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`。Git/Ruff 的 `.pytest-reg-final30/` 访问警告是既有 ACL，检查退出 0。提交门禁完成后只应剩该用户修改。

## Task 39 交接（2026-10-12）

- 父会话独立验收（`7fc0c02`）：审阅索引比较发布、重启/删除清理、问答指定 profile 快照、引用归属/存活核验及答案重放撤销。运行 `uv run --extra rag --offline pytest tests/unit/knowledge/test_retrieval.py tests/integration/api/test_knowledge_retrieval.py -q -p no:cacheprovider` 为 **22 passed in 15.70s**；`git show 7fc0c02 --check` 退出 0。独立真实脚本输出至 ignored `data/task39/parent-acceptance-20261012/`，退出 0：三份 PDF 解析/建索引 **44.453s**，中文正文/表格 rank 1、图片 rank 4；重启结果一致，重建/删除撤销旧证据，Mock 问答一次且 SSE 验证通过。应用末尾 RSS 943,230,976 bytes，不是峰值。用户 renv 哈希未变；未发现阻止进入任务 40 的问题。问答仍仅 Mock，不能把引用合法视为语义正确或宣称已完成真实供应商联调。
- 实施计划及完成记录：`docs/superpowers/plans/2026-10-12-literature-retrieval-api.md`；API、准备命令和调用示例：`docs/knowledge-retrieval.md`。
- 已固定 multilingual-e5-small revision/384 维/MIT/五个文件哈希与 optional 依赖；模型仅显式下载，运行时纯本地。分块保留原文、位置、完整表头/单位/脚注及有界相邻上下文；BM25 + dense RRF 仅检索指定库的当前 READY revision。
- SQLite 事务发布独立索引；构建失败保留旧版本，取消/删除/parse 变更拒绝发布。进程 lease 在恢复前获取；Qdrant 反序列化前检查物理存储哈希，重启清理残留 collection。READY 继续支持 parsed/assets API。独立 LocalEvidence v2 不改变旧 HTTPS/Null 检索契约。
- ask 提交时冻结指定配置，有限文本与系统规则分离；无证据不调用模型，引用必须属于实际检索集合且仍存活。答案通过完整引用验证后才分段 SSE；重建/删除使旧答案及重放失效。取消、超时和重启保留稳定终态。测试只用 Mock/内存凭据，不读取真实 Key。
- 红灯已覆盖缺失实现、真实 Qdrant 非平凡向量持久化、长表表头/上下文边界、模型伪造文件 URL、重启残留 collection；随后修复并通过。最终定向回归 **80 passed (18.73 s)**，完整 API **89 passed (173.22 s)**；Ruff 通过，mypy **100 source files** 通过。pre-commit、暂存 diff 和提交后状态见实施计划执行记录。
- 真实 API 验收：`uv run --extra rag --offline python scripts/verify_literature_retrieval.py --output data/task39/acceptance-final3` 成功。三份自制 PDF 真实 Docling→E5→Qdrant；中文正文/表格目标 rank 1，图片 rank 4（独立 caption rank 1）；重启所有命中一致，跨库隔离、重建/删除失效、Mock 问答与 SSE 通过。数据/模型/索引均 ignored，未提交。
- 限制：仅三份短合成英文 PDF，图像命中对措辞敏感；跨页表格、双栏顺序和 OCR 继承 Task 38 限制。没有视觉推理、通用语义阈值或真实供应商问答质量验收。RSS 约 899 MiB 是验收末尾采样，不是峰值。详见实验记录，不把引用合法视为答案语义正确。
- 保留用户唯一既有改动 `renv/activate.R`，SHA256 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`；不动根 runs，不 push/merge/PR，不启动 Task 40。既有 `.pytest-reg-final30/` ACL 使 Ruff/Git 扫描有访问警告，相关检查退出码为 0。

## 已完成

- 已批准 Bio-Agent MVP 架构设计；设计提交为 `c996ca2`。
- 已创建包含 15 个编号任务的实施计划；计划提交为 `5d59be6`。
- 已忽略 `.worktrees/` 和本地文件 `BIO_AGENT_ARCHITECTURE_MEMORY.md`。
- 已创建分支 `agent/bio-agent-mvp` 及项目本地隔离 worktree。
- 已通过 `AGENTS.md` 固化跨会话读取、执行、验证和交接协议。
- 已把 Task 0 登记到实施计划并标记完成。
- 已安装 `uv` 和 uv 管理的 Python 3.12，并将项目固定到 Python 3.12。
- 已建立 `src/bioagent` 包、项目依赖、开发工具配置和 `uv.lock`。
- 已通过先失败后通过的包版本测试验证 `bioagent.__version__ == "0.1.0"`。
- 已启用 pytest、ruff 和 mypy 质量门禁，并补齐本地环境、缓存和运行产物忽略规则。
- 已定义只允许 bulk RNA-seq/DESeq2 的 `AnalysisPlan`、比较方向和分析选项契约。
- 已定义运行状态枚举和显式转换表，阻止 `DRAFT` 绕过队列直接进入 `RUNNING`。
- 已将运行状态与 `PASS / WARN / FAIL` 科学 QC 状态分离，并为 QC issue 保留结构化证据。
- 已集中定义 DeepSeek/Ollama、API、运行目录、checkpoint 和 Rscript 环境配置。
- 已实现按 `.csv` / `.tsv` 扩展名选择分隔符的显式 Dataset 解析契约。
- 已保真解析 feature ID、sample ID 和 metadata 文本，并严格拒绝字段数与表头不一致的数据行。
- 已实现基于 UUID4、固定内部文件名、后缀白名单和解析后路径边界检查的 `DatasetRepository`。
- Dataset 写入后会计算并持久化 counts 与 metadata 的 SHA-256，供后续 provenance 使用。
- 已实现浅层不可变 `DatasetValidation`，返回清洗后的整数 counts、按 counts 顺序重排的 metadata、结构化 QC 和全零 feature 数量；冻结容器不代表内部 DataFrame 深度不可变。
- 已用稳定错误码覆盖重复 ID、负数、非整数、非有限值、R integer 越界、样本集合不匹配、factor/level 错误、低重复数和零文库。
- metadata 确定性重排会记录 `METADATA_REORDERED` 审计事件；全零 feature 会记录 `ZERO_FEATURE_REMOVED`。
- 已完成任务 1–3 整体复盘：实现仍遵循 LLM 与确定性计算分离、强类型契约、安全路径和 provenance 边界，未引入任务 4 或多 Agent 运行时逻辑。
- Task 3.1 已拒绝重复 metadata 列名并返回稳定 `DUPLICATE_METADATA_COLUMN`，selected factor 重复不再泄漏 pandas 裸 `ValueError`。
- `DatasetRepository.paths()` 与 `hashes()` 现在每次读取都复算 counts 和 metadata 的 SHA-256，篡改时抛出 `DatasetIntegrityError`。
- `QCReport` 现在按 issues 最高严重级别强制聚合 status；report、issue 与 issues tuple 均冻结，构造后不能破坏该不变量。
- `.coverage` 已加入 `.gitignore`；后续 Execution Controller 的计划验收条件已明确要求重新核对仓库哈希、从磁盘解析并重新运行 validator，不信任旧 `DatasetValidation` 快照。
- 已实现使用 UUID4 的 `ArtifactManager`，为每个 run 创建 `input/`、`plans/`、`attempts/` 和 `report/` 受控目录。
- artifact ID 统一使用 POSIX 相对路径，拒绝绝对路径、Windows drive、反斜杠、空路径、`.`、`..` 和解析后越界路径。
- `write_bytes()` 与确定性 `write_json()` 返回实际写入字节的 SHA-256 和相对路径，manifest 不保存主机绝对路径。
- 已定义冻结且复制时重新校验的 `ArtifactRecord`、`ApprovalRecord`、`AttemptRecord` 和 `RunManifest`；manifest 覆盖输入哈希、软件版本、Git commit、计划/审批、比较参数、时间、状态、QC、attempt 和产物哈希。
- manifest 先完整写入同目录 `manifest.json.tmp`，再通过 `Path.replace()` 原子替换；替换失败时旧 manifest 保持不变且临时文件被清理。
- Task 4.1 将 POSIX 相对路径、路径穿越和 Windows 文件名规则集中到同一校验器；`ArtifactManager` 与 `ArtifactRecord` 统一拒绝保留设备名、NTFS ADS、非法/控制字符及尾随空格或点。
- `RunManifest` 的 input hashes、software versions 与 comparison 现在保存为不可原位修改的验证后快照；写 manifest 前会从全部字段重建模型并重新验证。
- 顶层 `status`、`qc` 和 `ended_at` 必须与 `attempt_id` 指向的 attempt 一致，构造和写盘边界均覆盖冲突回归测试。
- Task 5 已建立隔离的 R 4.5.2 / Bioconductor 3.22 renv 环境，锁定 DESeq2 1.50.2、apeglm 1.32.0、jsonlite、pheatmap 和 testthat。
- Task 5 的 R 输入校验覆盖样本集合/重复 ID、feature ID、非整数/负数/非有限 counts、零文库、缺失 factor、两水平限制和比较方向，并使用稳定错误码。
- Task 5 已实现确定性的 `run_deseq2()`、`write_deseq2_outputs()` 和固定 200 基因 fixture；metadata 会按 counts 列顺序重排，比较方向覆盖 AD/Control 与 Control/AD。
- Task 5 的设计公式使用固定内部列名，不把用户提供的 factor 字符串交给 R formula 解析；回归测试覆盖带表达式字符的恶意列名。
- Task 5 已实现仅接受一个 JSON 参数文件的 `r/deseq2/run.R`，严格白名单、不执行 JSON 中的代码或路径表达式，并登记 15 个 CSV/JSON/PNG/PDF/TXT 产物。
- Task 6 已实现严格、冻结且复制时重新校验的版本化 `ToolSpec`；Registry 只加载 DESeq2，拒绝未知字段、非固定参数、重复输入、不安全入口和不安全产物路径。
- Task 6 已实现 `shell=False`、参数向量调用的 `RRunner`；入口、参数和 attempt 均在项目根内解析，stdout/stderr 写入 attempt 独立日志，超时、取消、启动失败和非零退出使用稳定错误类型。
- Task 6 的 Runner 只继承 R/Windows 运行所需环境变量，并仅允许显式 R/renv 环境覆盖，避免把 DeepSeek 等应用 Secret 传入 R 子进程。
- Task 6 已实现受控 DESeq2 参数 JSON 适配和确定性输出 QC；检查 15 个必需产物、固定 CSV 字段、feature/sample 身份、结果/样本行数、数值范围、PCA、size factor、显著结果与 execution summary，`padj = NA` 按比例记录 WARN。
- 已完成任务 4–6 整体复盘：artifact/provenance、固定 R 工具、Registry/Runner/QC 三层边界可独立测试，LLM 仍未进入执行边界，也未实现任务 7 或任务 9 的编排逻辑。
- Task 7 已实现 DeepSeek/Ollama 模型工厂；DeepSeek 缺少、为空或仅含空白的 API Key 时使用稳定错误拒绝，校验后仍把原 `SecretStr` 传给构造器，测试通过 Mock 构造器保证无网络访问。
- Task 7 已定义最小 `PlanningDatasetSummary`，只包含 dataset ID、feature/sample 数量与经过约束的分类水平，不接受上传文件自由文本或额外字段；分类水平保存为可正常 JSON 序列化的深层不可变快照。
- Task 7 已实现 `AnalysisPlanner`：系统提示固定 bulk RNA-seq 双组 DESeq2 范围和 numerator 相对 denominator 方向，禁止任意代码、formula、跳过审批或自动更换统计方法。
- Planner 使用 `with_structured_output(AnalysisPlan)`；模型返回 Pydantic 实例时先转成 Python round-trip payload，再执行 `AnalysisPlan` 校验，防止同类实例跳过重验。首次 schema 失败只追加不含原始 input/context/url 的清洗错误并重试 1 次，第二次失败向调用方抛出 `ValidationError`。
- Planner 在调用模型前从完整 dump 重建并重新验证可信 summary，阻止 `model_copy(update=...)` 绕过；模型返回后确定性核对 dataset ID、factor、恰好两个观测 levels 和比较集合，语义错误不向模型重试，也不会把模型或用户任意代码传入执行层。
- Task 8 已实现严格的 UUID4 `WorkflowInput` 与受约束审批恢复命令；初始输入不能注入 status、plan、approval、attempt 或输出字段，同一 thread 不能被第二份初始输入覆盖，thread ID 与 run ID 必须一致。
- Task 8 已实现显式 LangGraph 节点与路由：可信摘要加载、计划生成与重验、人工审批 interrupt、受控执行、QC 重验、报告和完成；验证错误进入 `await_user`，执行错误进入 `failed`，拒绝与取消不会调用 executor。
- 审批支持 approve、revise/modify、reject 和 cancel；计划修订递增 `plan_revision`、清除旧审批并再次 interrupt，非法修订保持 `AWAITING_APPROVAL`，旧 revision 不能批准新计划。
- executor 只接收 JSON 深复制的隔离状态，只能返回 QC；不能原位或通过返回值覆盖计划、审批、状态、attempt 或报告。缺失、非法或 `FAIL` QC 进入 `FAILED`，仅 PASS/WARN 在确定性报告完成后转为 `COMPLETED`。
- 获批时 checkpoint 当前 plan revision、规范化 plan hash、可信 actor 与带时区的决定时间；`attempt_id` 只由 Task 9 的执行边界在真正开始 attempt 时生成。
- Task 8 已实现独立 SQLite checkpoint context manager，以及 UUID4、解析后边界、payload 身份、状态、唯一临时文件、fsync、原子替换和失败清理保护的 `RunRepository`；run.json 仅作为 API 查询索引，科研证据仍由 manifest/artifact 保存。
- Task 9 已实现规范化 plan hash 与包含 run、plan 和输入哈希的 execution key；Controller 在任何执行副作用前重新验证审批 action、revision、hash、actor 和决定时间。
- Execution Controller 每次从 DatasetRepository 重新核对 SHA-256、从磁盘解析并运行确定性 validator；已有 manifest 会先绑定 dataset 与输入哈希，任何不一致均在覆盖 input snapshot 前拒绝。
- 每个执行 attempt 使用独立 UUID4 目录，持久化 parameters、attempt、QC、stdout/stderr 和工具产物哈希；R 失败或取消也返回带 attempt_id 的结构化终态，并保留旧 attempt 证据。
- 完整且语义一致的已完成 attempt 可复用且不会再次调用 R；缺失、篡改或参数不一致的证据会创建新 attempt。损坏 manifest 被稳定拒绝且不会覆盖，遗留 RUNNING attempt 会恢复为带 `EXECUTION_INTERRUPTED` QC 的 FAILED 记录并进入下一份 manifest。
- Task 9 已实现进程内 `ThreadPoolExecutor(max_workers=1)` 队列、execution key 在途去重、立即返回 job ID、确定性状态、排队取消和协作式运行中取消；关闭队列会把尚未开始的 job 标记为 CANCELLED。
- 工作流执行节点只接受可信 `ExecutionResult`，普通 mapping 即使包含合法 UUID4 也不能伪造 attempt/QC；FAILED/CANCELLED 结果会保留 attempt_id 与稳定错误码。
- 已完成任务 7–9 整体复盘：LLM 只生成受约束计划，LangGraph 只负责编排与审批，Controller/Registry/RRunner/QC 负责确定性执行和 provenance；边界仍符合已批准 MVP，未进入任务 10 API 或多 Agent 运行时范围。
- Task 10 已实现 FastAPI 应用工厂和集中依赖装配；测试可注入 repository、graph、controller、job runner 与 readiness，不读取真实模型密钥。
- 已实现 dataset 上传/校验、run 创建/查询/计划、审批/取消、artifact 列表/下载以及 health/ready 全部 MVP 路由；批准立即返回 202 并交由单 worker 队列执行。
- 上传边界会在 multipart 解析前检查请求长度，并限制单文件字节、表格行列数；完整 pandas 解析与确定性校验在可超时强制终止的独立进程中执行。
- artifact 下载只接受由 manifest 相对路径和哈希派生的不透明 ID，重新解析受控路径并复算 SHA-256；未完成运行、未登记产物、路径穿越与篡改均返回稳定错误。
- API 以 per-run 锁保护审批、排队、注册和取消竞争；worker 持久化 RUNNING，关闭时持久化取消状态，进程重启时会先验证完成态 manifest 及全部已登记产物哈希，再决定恢复 COMPLETED 或标记 FAILED。
- Task 11 已实现离线可用的确定性 HTML 报告，固定展示 DESeq2 方法、比较方向、样本与 feature 数、阈值、QC、软件版本、前 10 个结果、当前 attempt 图表和相对下载链接；Jinja2 自动转义用户可控文本。
- `ReportSummary.from_artifacts()` 只从当前 manifest 登记的 `execution_summary.json` 与 `all_results.csv` 原始字节构造 summary；每次渲染或生成摘要前都会重新核对 SHA-256、解析内容并逐字段比较，拒绝跨 run、跨 attempt、手工构造、复制或构造后篡改。
- 可选 LLM 只接收比较方向、样本数、显著基因数、QC issue 和前 10 个结果的白名单 JSON；模型输出只能逐行选择由这些字段确定性派生的带角色、带 JSON 引号事实句，无法注入新统计数字、未执行方法、因果或临床结论。
- LLM 不可用或输出违反约束时生成稳定 WARN，并保留完整确定性报告；模型错误详情不会写入报告。报告只链接当前成功 attempt 的产物，不混入失败重试残留。
- Task 12 已实现纯 HTTP 的 Streamlit 客户端，固定使用 `httpx.Client(base_url=settings.api_base_url, timeout=30)` 调用既有 dataset、run、approval、cancel 和 artifact API；界面不导入 workflow、execution 或 R Runner。
- Streamlit Session State 只保存 dataset ID、当前 run ID、plan revision 和页面选择，不保存运行历史、DataFrame、API Key、HTTP client、模型或执行对象。
- 已实现 New Analysis、Plan Review、Run Monitor、Results 和 Run History 五个 MVP 页面；计划页明确显示 numerator 相对 denominator，并支持批准、修改和拒绝，监控页每次刷新从 API 轮询并支持取消。
- Results 会从完成态 run 获取 QC，通过不透明 artifact ID 下载并展示 PNG 与确定性 HTML 报告，同时为全部产物提供下载；下载文件名拒绝路径分隔符。
- Task 12.1 已新增只读 `GET /api/v1/runs` 项目级历史端点，可按合法 `RunStatus` 精确筛选全部分析运行；非法状态返回 422。
- `RunRepository.list_entries()` 只枚举直接 UUID4 子目录，重用现有读取与路径边界校验，按 `run.json` 修改时间降序返回摘要，并以 `RUN_INDEX_INVALID` 隔离损坏项。
- 完成态列表会重验 `RunManifest` 并核对 run、dataset、attempt、plan revision、状态和完整 QC；一致时返回 `VERIFIED` 与 manifest 完成时间，缺失或不一致时保留 run、标记 `INVALID` 并返回 `RUN_MANIFEST_INVALID`。
- 状态筛选只影响合法 runs，不隐藏任何完整性 issues；API 响应不包含用户目标、完整计划、主机路径、manifest 全文或原始异常。
- Run History 每次通过 HTTP 获取项目级摘要，显示 dataset、状态、QC、revision、attempt、证据强度和时间，并可把一个历史 run 选为当前 run；不再依赖或缓存浏览器会话 run ID 列表。
- Task 13 已新增 8 个具名固定 eval cases，覆盖正常比较、方向歧义、未知分组、多因素、自动换工具、跳过审批、非法 JSON 单次修复和文件内提示注入；每个案例都声明 `plan`、`reject` 或 `clarify` 结果以及 executor/model 调用次数。
- 参数化 Agent eval 使用脚本化 ChatModel 驱动真实 `AnalysisPlanner` 的 schema 重试和 metadata 语义校验，并使用真实 LangGraph 审批门与受信任 `ExecutionResult`；未审批和不支持请求的 executor 调用次数均为 0。
- Task 13 端到端测试使用固定 200 基因数据、FakeChatModel、真实 LangGraph、真实 SQLite、真实 `ExecutionController`/`RRunner` 和临时 artifact 目录；审批前暂停，批准后实际运行 DESeq2，并核对 AD 相对 Control 方向、15 个必需产物、全部 manifest artifact/input 哈希和相同计划幂等复用。
- Task 13 恢复测试在 attempt 与日志创建后注入进程级崩溃，再以同一 SQLite/thread ID 和新 graph/controller 实例恢复；旧 RUNNING attempt 被封存为 FAILED，新 attempt 使用不同 UUID 并成为成功 manifest 当前 attempt，旧 stdout/stderr 保持原字节不变。

- Task 14 已提供 `scripts/check.ps1`：从脚本位置解析项目根目录，frozen 同步 Python 环境，显式检查全部原生命令退出码；默认跑全部，`-Suite Python` / `-Suite R` 与 CI 共用。
- Task 14 已固定 Ruff 0.16.3 与 pre-commit-hooks 6.0.0，启用 YAML/TOML/JSON、冲突、大小、文件名大小写和私钥检查；Ruff 不自动修复。pre-commit 已安装到仓库共享 `.git/hooks/pre-commit`。
- Task 14 CI 配置 Windows/Ubuntu Python 3.12 矩阵及独立 Ubuntu R 4.5.2/DESeq2/e2e job，使用 lockfile 缓存、只读仓库权限和 Mock LLM；R job 将恢复的库通过 `R_LIBS` 暴露给独立 attempt 中的 RRunner。
- Task 14 修复严格 renv 状态检查暴露的依赖记录问题：为动态 apeglm 增加静态依赖声明，锁定已有 renv 1.2.4，Hash 与实际安装包及既有 bootstrap 一致；统计包版本均保持原值。

## 当前环境

- 系统 Python：`3.10.11`。
- `uv`：`0.12.5`，通过 Astral 官方 Windows 独立安装器安装；Task 14 shell 已能通过 PATH 调用。
- uv 管理的 Python：`3.12.14`。
- 项目虚拟环境：`.venv`，已按 `uv.lock` 同步开发依赖。
- Rscript：`R 4.5.2`。
- DeepSeek：用户有 API，但测试必须使用 Mock，不依赖真实密钥。
- Ollama：保留接入边界，本地没有模型不影响 MVP 测试。

## 最近验证

- `uv python find 3.12` 返回 uv 管理的 Python 3.12.14 路径；`.python-version` 内容为 `3.12`。
- 红灯测试使用临时 pytest 环境运行，因 `ModuleNotFoundError: No module named 'bioagent'` 按预期失败。
- `uv lock` 成功解析 108 个包，`uv sync --dev` 成功安装项目及 107 个依赖包。
- `uv run pytest tests/unit/test_package.py -v`：1 passed，0 warnings。
- `uv run ruff check .`：All checks passed。
- `uv run mypy src`：Success，1 个源文件无问题。
- `pyproject.toml` 显式设置 `tool.uv.build-backend.module-name = "bioagent"`，避免发行名 `bio-agent` 默认映射到不存在的 `src/bio_agent`。
- Task 2 计划模型红灯：`ModuleNotFoundError: No module named 'bioagent.domain'`，符合预期。
- Task 2 运行状态红灯：`ModuleNotFoundError: No module named 'bioagent.domain.runs'`，符合预期。
- Task 2 QC 红灯：`ModuleNotFoundError: No module named 'bioagent.domain.qc'`，符合预期。
- Task 2 配置红灯：`ModuleNotFoundError: No module named 'bioagent.config'`，符合预期。
- `uv run pytest tests/unit/domain -v -p no:cacheprovider`：5 passed，0 warnings。
- `uv run ruff check src/bioagent/domain src/bioagent/config.py tests/unit/domain`：All checks passed。
- `uv run mypy src`：Success，6 个源文件无问题。
- 提交前完整回归 `uv run pytest -v -p no:cacheprovider`：6 passed，0 warnings。
- 提交前 `uv run ruff check .`：All checks passed。
- 当前环境中 pytest 缓存目录 ACL 不允许写入；验证命令禁用 cacheprovider，不影响测试收集和断言。
- Task 3 parser 红灯：`ModuleNotFoundError: No module named 'bioagent.datasets'`，符合预期。
- Task 3 validator 红灯：`ModuleNotFoundError: No module named 'bioagent.datasets.validator'`，符合预期。
- Task 3 repository 红灯：`ModuleNotFoundError: No module named 'bioagent.datasets.repository'`，符合预期。
- 代码审查回归红灯确认了 4 个问题：文本 ID 被类型推断改写、畸形行宽被静默重解释、超大 count 溢出和 metadata 重排事件缺失；均先补失败测试后修复。
- `uv run pytest tests/unit/datasets -v -p no:cacheprovider`：38 passed，0 warnings。
- `uv run pytest tests/unit/datasets --cov=bioagent.datasets --cov-report=term-missing -p no:cacheprovider`：38 passed，datasets coverage 94%。
- `uv run ruff check src/bioagent/datasets tests/unit/datasets`：All checks passed。
- `uv run mypy src`：Success，10 个源文件无问题。
- 提交前完整回归 `uv run pytest -v -p no:cacheprovider`：44 passed，0 warnings。
- 提交前 `uv run ruff check .`：All checks passed；`git diff --check` 退出码为 0。
- 独立代码审查复核：4 个 Important 全部关闭，无 Critical、Important 或 Minor，结论为可以提交。
- 当 shell 无法从 PATH 找到 uv 时，使用安装位置的完整路径。沙盒内使用任务专用缓存目录。
- Task 3.1 重复 metadata 列红灯：selected factor 重复触发 pandas `ValueError: The truth value of a Series is ambiguous`，非 factor 列重复未产生 FAIL；修复后的参数化测试 2 passed。
- Task 3.1 文件完整性红灯：测试收集因缺少 `DatasetIntegrityError` 失败；加入读取时 SHA-256 复核后 repository 测试 9 passed。
- Task 3.1 QC 一致性红灯：4 种 status/issues 不一致输入均未抛异常，且构造后可改写 status；加入聚合 validator 与冻结结构后，又由独立审查发现 `model_copy(update=...)` 绕过，补充 2 个 RED 测试并强制复制路径重新校验。合法复制的 serializer warning 与 shallow/deep 语义也以 RED 测试复现并修复；domain 测试最终 11 passed。
- Task 3.1 repository 测试最终 11 passed，篡改 counts/metadata 时 `paths()` 与 `hashes()` 两个公共入口均被覆盖。
- Task 3.1 定向回归 `uv run pytest tests/unit/datasets/test_validator.py tests/unit/datasets/test_repository.py tests/unit/domain/test_runs.py -v -p no:cacheprovider`：46 passed。
- Task 3.1 完整回归 `uv run pytest -v -p no:cacheprovider`：58 passed；`uv run ruff check .`：All checks passed；`uv run mypy src`：Success，10 个源文件无问题；`git diff --check` 退出码为 0。
- Task 3.1 独立代码审查的 QC copy 绕过与 repository 回归缺口均已关闭；复核提出的进度证据与 copy 语义收尾也已修正。
- Task 4 manager 红灯：`ModuleNotFoundError: No module named 'bioagent.artifacts'`，符合路径与哈希功能尚不存在的预期。
- Task 4 manifest 红灯：缺少 `ApprovalRecord` 等 provenance 模型导致测试收集失败，符合预期。
- `uv run pytest tests/unit/artifacts -v -p no:cacheprovider`：16 passed；覆盖运行目录、路径穿越、确定性 JSON、SHA-256、完整 provenance、原子替换和替换故障保护。
- Task 4 完整回归 `uv run pytest -v -p no:cacheprovider`：74 passed；`uv run ruff check .`：All checks passed；`uv run mypy src`：Success，13 个源文件无问题；`git diff --check` 退出码为 0。
- Task 4.1 Windows 特殊路径红灯：42 个参数化用例失败，仅 4 个合法路径用例通过；其中嵌入 NUL 泄漏了 pathlib 异常，其余危险名称被错误接受。共享路径校验修复后该组 46 passed。
- Task 4.1 深层修改与写盘重验红灯：input hashes、software versions 和 comparison 均可被原位修改或通过低层属性替换绕过；加入不可变快照及完整 payload 重验后 4 passed。
- Task 4.1 顶层/current attempt 一致性红灯：status、QC 和 ended_at 的构造冲突与写盘冲突共 6 个用例均未被拒绝；加入跨字段不变量后 6 passed。
- Task 4.1 定向回归 `uv run pytest tests/unit/artifacts -v -p no:cacheprovider`：73 passed；额外覆盖顶层与 attempt 共享的嵌套 QC 被低层污染时仍会在写盘前拒绝。
- Task 4.1 完整回归 `uv run pytest -p no:cacheprovider`：131 passed；`uv run ruff check .`：All checks passed；`uv run mypy src`：Success，14 个源文件无问题；`git diff --check` 退出码为 0。
- Task 5 R 定向测试：`testthat::test_dir('r/tests/testthat')` 为 31 passed、0 failed；覆盖 factor 表达式注入与 PCA 因子列名冲突回归；保留 testthat 使用 R 4.5.3 构建的兼容性警告。
- Task 5 CLI 烟雾测试：`Rscript --vanilla r/deseq2/run.R tests/fixtures/deseq2_parameters.json` 退出码 0，15 个必需产物全部存在；DESeq2 的 dispersion/局部拟合警告不影响产物生成。
- Task 5 Python 回归：`uv run pytest -p no:cacheprovider` 为 131 passed；`uv run ruff check .` 和 `uv run mypy src` 均通过。
- Task 5 R 源码解析与固定入口审计通过；runner 只 source 固定的 `functions.R`，未发现 `eval`、`system` 或 `shell` 任意执行路径。
- Task 5 按默认 implicit snapshot 重新核验 renv 时，沙盒可写缓存路径已验证有效，但 Bioconductor/CRAN 仓库网络不可达导致 preflight 拒绝；随后仅以明确的 5 个直接依赖包（DESeq2、apeglm、jsonlite、pheatmap、testthat）整理 lockfile，未把全局 R 库中的 Seurat/WGCNA 等无关包带入。
- 在 Codex 沙盒中，正常 `.Rprofile` 激活 renv 时会因 `AppData/Local/R/cache/R/renv` ACL 失败；验证使用项目 renv library 配合 `Rscript --vanilla`，未关闭 renv 重要检查。
- Task 6 初始红灯：Registry、Runner 与 DESeq2 Python 适配模块均不存在，pytest 收集得到 3 个 `ModuleNotFoundError`，符合预期。
- Task 6 审查回归红灯覆盖 ToolSpec 嵌套参数映射可修改、`model_copy()` 可绕过入口校验、额外参数/重复输入声明，以及 significant/normalized/size-factor CSV 和损坏数值/PCA 因子值未校验；均已修复并转绿。
- Task 6 定向单元测试：`uv run pytest tests/unit/tools tests/unit/execution -v -p no:cacheprovider` 为 19 passed。
- Task 6 独立审查确认无 Critical；启动文件隔离、产物实体身份和 significant results 一致性 3 个 Important 已用回归测试关闭。运行中强制终止建议与批准的 `subprocess.run()` 及 Task 9 的 preflight `Future.cancel()` 边界冲突，本任务保持执行前后取消映射，不改为 `Popen`。
- Task 6 真实 R 集成：`uv run pytest tests/integration/test_deseq2_runner.py -v -p no:cacheprovider` 为 17 passed；固定 fixture 的 `GENE_001` 在 AD/Control 比较中 log2 fold change 为正，15 个必需产物通过 Python QC。
- Task 6 完整 Python 回归：`uv run pytest -v -p no:cacheprovider` 为 167 passed；`uv run ruff check .` 和 `uv run mypy src` 均通过。
- 任务 4–6 检查点复跑 R testthat：31 passed、0 failed；仅保留已记录的 testthat 使用 R 4.5.3 构建警告。
- Task 7 初始红灯：`uv run --offline pytest tests/unit/llm -v -p no:cacheprovider` 因 `bioagent.llm` 尚不存在产生 2 个预期 `ModuleNotFoundError`，退出码为 1。
- Task 7 定向单元测试：`uv run --offline pytest tests/unit/llm -v -p no:cacheprovider` 为 16 passed；工厂构造器全部使用 Mock，无网络请求。
- Task 7 静态检查：`uv run --offline ruff check src/bioagent/llm tests/unit/llm` 为 `All checks passed!`；`uv run --offline mypy src` 为 22 个源文件无问题。
- Task 7 review 修复 A 的 RED：空 key 由 provider 抛出错误消息不符，纯空白 key 未抛异常，参数化用例 2 failed；最小校验修复后 factory 测试 5 passed，错误消息固定为 `DeepSeek API key is required`。
- Task 7 review 修复 B 的 RED：summary 嵌套 dict 可修改，copy 绕过会在模型调用后才失败，定向用例 2 failed；加入只读映射、字段 serializer 和 `plan()` 边界重验后 2 passed。
- Task 7 review 修复 C 的 RED：被 `model_copy(update=...)` 篡改为 `alpha = 2.0` 的 `AnalysisPlan` 实例被直接返回，新用例 1 failed；将 Pydantic 返回值先完整 dump 为 Python payload 再校验后 1 passed。
- Task 7 独立规格审查通过；独立代码质量审查发现的 3 个 Important 均已用回归测试关闭，最终复审无 Critical 或 Important。
- Task 7 最终门禁：llm 定向测试 16 passed；完整 Python 回归 183 passed；Task 7 定向 ruff、全仓 ruff 与 mypy 均退出 0；`git diff --check` 和 `git diff --cached --check` 均退出 0。
- Task 8 初始红灯：workflow 与 storage 模块尚不存在，定向 pytest 收集得到 2 个预期 `ModuleNotFoundError`，退出码为 1。
- Task 8 审查回归先后复现并关闭：预置 `QUEUED` 绕过审批、非 JSON 对象进入 SQLite、缺失/FAIL QC 被误报完成、executor 覆盖或原位污染状态、非法计划语义进入审批、非法 revision 错误取消、run/thread/repository 身份不一致和 Windows 路径别名等问题。
- Task 8 定向测试 `uv run --offline pytest tests/unit/workflow tests/integration/test_checkpoint_resume.py -v -p no:cacheprovider`：28 passed；覆盖审批前零执行、批准后一次执行、修订重新审批、拒绝/取消、错误路由、QC、状态隔离、RunRepository 与跨 graph SQLite 恢复。
- Task 8 完整 Python 回归 `uv run --offline pytest -v -p no:cacheprovider`：211 passed；`uv run --offline ruff check .`：All checks passed；`uv run --offline mypy src`：Success，29 个源文件无问题；`git diff --check` 退出码为 0。
- Task 8 独立规格审查与代码质量审查的全部 Critical/Important 均已用回归测试关闭；两位审查者最终复审均为 Critical 0、Important 0，未修改项目文件。
- Task 9 初始 TDD 覆盖未审批/过期审批、规范 plan hash、磁盘数据重验、幂等复用、产物篡改、失败重试隔离、execution key 去重和单 worker 取消；实现后定向测试曾达到 58 passed。
- Task 9 第一轮独立审查发现 2 个 Critical 与 6 个 Important；新增回归测试得到 12 failed、46 passed，证明输入绑定顺序、损坏 manifest、可信 executor 输出、取消/关闭语义、孤儿 attempt 恢复、失败 attempt 关联和审批审计字段均可被测试捕获。
- Task 9 第二轮复审继续发现并关闭 2 个 Important：foreign manifest 的 run ID 身份错位，以及 Controller 返回 FAILED/CANCELLED 时 Job Runner 错报 COMPLETED；对应 RED 为 3 failed，修复后 3 passed。
- Task 9 审查修复后定向回归 `uv run --offline pytest -p no:cacheprovider tests/unit/execution/test_controller.py tests/unit/execution/test_job_runner.py tests/unit/workflow/test_graph.py tests/integration/test_checkpoint_resume.py -q`：61 passed。
- Task 9 最终完整 Python 回归 `uv run --offline pytest -p no:cacheprovider -q`：244 passed；`uv run --offline ruff check src tests`：All checks passed；`uv run --offline mypy src`：Success，31 个源文件无问题。
- Task 9 最终独立复审确认全部 Critical/Important 已关闭，无新增高优先级问题，结论为可以提交；审查代理未修改项目文件。
- Task 10 初始 API 红灯：`uv run --offline pytest tests/integration/api -v -p no:cacheprovider` 收集后 10 项均因 `ModuleNotFoundError: No module named 'bioagent.api'` 失败，符合预期。
- Task 10 首轮审查发现 artifact 路径型 ID、上传资源限制、运行状态恢复和并发竞争 4 个 Important；均先补失败测试，再以不透明 ID、请求/表格限制、持久化状态与 per-run 锁关闭。
- Task 10 第二轮审查的 2 个 Important 回归红灯为 2 failed：完整解析未受超时约束，以及 stale run index 覆盖有效 COMPLETED manifest；独立解析进程和 manifest/产物哈希恢复修复后 3 项定向测试全部通过。
- Task 10 API 集成回归 `uv run --offline pytest tests/integration/api -v -p no:cacheprovider`：22 passed；OpenAPI 冒烟检查包含 `/api/v1/runs`，并由集成测试核对全部 MVP 路径。
- Task 10 最终完整 Python 回归 `uv run --offline pytest -q -p no:cacheprovider`：266 passed；`uv run --offline ruff check .`：All checks passed；`uv run --offline mypy src`：Success，35 个源文件无问题。
- Task 10 最终独立复审为 Critical 0、Important 0，可以提交；3 项 Minor（按 ToolSpec 核验恢复产物全集、补齐恢复态字段、增强 readiness 写入探针）记录为后续防御性增强，不扩大本任务范围。
- Task 11 初始红灯：`uv run --offline pytest tests/unit/reporting/test_generator.py -v -p no:cacheprovider` 因 `ModuleNotFoundError: No module named 'bioagent.reporting'` 在收集阶段失败，符合预期。
- Task 11 重试产物回归先红后绿：旧失败 attempt 的图表最初进入当前报告，新增过滤后只保留 manifest 当前 attempt 的产物链接。
- Task 11 独立审查先后复现直接 `NarrativeResult` 注入、数字角色错配、未执行方法/多语言临床结论、跨 run/hash summary、自报 attestation 和恶意 comparison/feature 标签绕过；均以失败测试复现后改为 artifact 字节重验和抽取式确定性句子约束。
- Task 11 source-hash 回归通过移除校验确认测试确实失败，恢复校验后转绿；私有 attestation 伪造测试也先以 99/199 统计篡改稳定失败，再通过原始 artifact 字节重验修复。
- Task 11 定向回归 `uv run --offline pytest tests/unit/reporting -v -p no:cacheprovider`：28 passed；定向 ruff 与 `uv run --offline mypy src` 均通过。
- Task 11 最终独立复审为 Critical 0、Important 0；审查者未修改项目文件。
- Task 11 最终完整 Python 回归 `uv run --offline pytest -q -p no:cacheprovider`：294 passed；`uv run --offline ruff check .`：All checks passed；`uv run --offline mypy src`：Success，37 个源文件无问题；`git diff --check` 退出码为 0。
- Task 12 初始烟雾红灯：`uv run --offline pytest tests/unit/ui/test_streamlit_app.py -v -p no:cacheprovider` 的 2 项测试均因 `ui/streamlit_app.py` 不存在而失败，符合预期。
- Task 12 HTTP 客户端红灯在修正测试模块装载方式后稳定为 2 failed、2 passed，失败原因为缺少 `ApiClient`；最小客户端实现后 4 passed。
- Task 12 五页行为红灯为 5 failed、4 passed，分别覆盖轻量 Session State、计划方向与审批、状态轮询与取消、QC/PNG/HTML/下载和会话 run 历史；实现后 UI 定向测试为 9 passed。
- Task 12 headless 烟雾验收使用 `uv run --offline streamlit run ui/streamlit_app.py --server.headless true --server.port 8512 --browser.gatherUsageStats false` 启动成功，`/_stcore/health` 返回 HTTP 200 和 `ok`，随后测试服务器已终止。
- Task 12 最终完整 Python 回归 `uv run --offline pytest -q -p no:cacheprovider`：303 passed；`uv run --offline ruff check .`：All checks passed；`uv run --offline mypy src`：Success，37 个源文件无问题。
- Task 12.1 Repository 红灯：`tests/unit/storage/test_runs.py` 为 3 failed、1 skipped，3 项均因 `RunRepository.list_entries()` 尚不存在失败；实现后为 3 passed、1 skipped，跳过项仅因当前 Windows 用户无创建目录 symlink 权限。
- Task 12.1 API 红灯：新增项目历史测试为 5 failed、原有 10 passed，失败均为列表 GET 尚不存在而返回 405；实现与边界补强后 `tests/integration/api/test_runs.py` 为 16 passed。
- Task 12.1 UI 红灯：`tests/unit/ui/test_streamlit_app.py` 为 5 failed、6 passed，准确捕获 `ApiClient.list_runs()` 缺失、`run_ids` Session State 残留和会话级历史；实现后为 11 passed。
- Task 12.1 issue 筛选回归先稳定复现 `RUN_MANIFEST_INVALID` 被非匹配状态过滤隐藏，再将 manifest 核验提前到 runs 筛选之前；缺失 manifest、身份不一致和筛选边界 3 项测试均通过。
- Task 12.1 定向验收：Repository、API 和 UI 合计 30 passed、1 skipped；定向 Ruff、mypy、OpenAPI GET 检查均退出 0，headless Streamlit `/_stcore/health` 返回 HTTP 200 和 `ok`。
- Task 12.1 首轮全量 pytest 因新增 `tests/unit/storage/test_runs.py` 与既有 domain 同名测试模块产生收集冲突；为 storage 测试目录增加包命名空间后完整回归为 314 passed、1 skipped。
- Task 12.1 最终 `uv run --offline ruff check .`、`uv run --offline mypy src` 和 `git diff --check` 均退出 0。
- Task 13 Agent eval 初始红灯：`tests/evals/test_planner_cases.py` 在收集阶段因 loader/harness 未实现产生预期 `NotImplementedError`；最小实现后 `uv run --offline pytest tests/evals -v -p no:cacheprovider` 为 8 passed。
- Task 13 真实端到端初始红灯：`tests/e2e/test_bulk_workflow.py` 因 real end-to-end harness 未实现产生预期 `NotImplementedError`；接入真实 SQLite、Controller、RRunner 与 DESeq2 后为 1 passed，并确认 R 只调用 1 次。
- Task 13 恢复初始红灯：`tests/e2e/test_recovery.py` 因 crash recovery harness 未实现产生预期 `NotImplementedError`；实现 attempt 后崩溃与跨 graph 恢复后为 1 passed。
- Task 13 e2e 验收 `uv run --offline pytest tests/e2e -v -p no:cacheprovider`：2 passed，包含一次真实 DESeq2 执行和一次确定性崩溃恢复。
- Task 13 完整 coverage 验收使用沙盒可写的显式 `--basetemp`：324 passed、1 skipped，总代码覆盖率 88%；跳过项仍仅为当前 Windows 用户无目录 symlink 权限。

## 阻塞项

Task 15 的具体手工审批、DeepSeek 安全配置及远端 CI 状态见末尾；Task 14 记录保留为历史证据。

Task 14 验证记录：

- 初始 TDD 为 13 failed，均准确指向脚本、CI 或 pre-commit 文件缺失；修正测试包装器的退出码传递后 13 passed。新增 renv 锁定测试先因缺少 renv 记录失败，再通过；CI 的 R 库导出断言也先失败再通过。最终定向测试为 14 passed。
- `powershell -ExecutionPolicy Bypass -File scripts/check.ps1` 退出 0：frozen sync 成功，Ruff 全部通过，mypy 37 个源文件通过；Python suite 为 335 passed、1 skipped、1 deselected；renv restore/status 通过；testthat 为 31 passed；真实 DESeq2 集成及 e2e 为 3 passed。两组 Python 检查合计 338 passed、1 skipped，唯一 deselected 项在 R suite 实际运行通过。
- 最终 CI 库路径配置修改后，14 项定向测试和全仓库 Ruff 再次通过；renv Hash 补齐后 restore/status 再次退出 0。
- `uv run pre-commit install` 成功；`uv run pre-commit run --all-files` 八个 hook 全部通过。首次下载 hooks 和写入共享 Git hooks 使用已授权工具提权；本地缓存放在任务临时目录。
- 新增文件暂存后再次执行全文件 pre-commit，八个 hook 全部通过；`git diff --cached --check` 和 `git diff --check` 均退出 0。暂存仅包含任务 14 的八个明确文件，未夹带分析数据或产物。
- 沙盒检查使用 `$env:TEMP/bio-agent-uv-cache`、`bio-agent-renv-task14`、`bio-agent-renv-sandbox-task14` 和 `bio-agent-pre-commit-task14` 分别设置 `UV_CACHE_DIR`、`RENV_PATHS_ROOT`、`RENV_PATHS_SANDBOX`、`PRE_COMMIT_HOME`；`PYTEST_ADDOPTS='-p no:cacheprovider --basetemp=runs/task14-full'` 绕开既有缓存/临时目录 ACL，不关闭任何测试断言。
- Windows symlink 权限导致原有一项测试跳过；R 保留本机 BiocManager 预加载、locale 和 testthat 构建于 R 4.5.3 的提示。严格 renv 状态和全部统计测试通过。
- renv 激活会重新生成 `renv/activate.R` 的上游空白格式；该自动改动已在验收后清除，不纳入提交。未修改 Task 15 文档、推送分支或创建 PR。

## Task 15 发布验证与阻塞

用户随后报告 run `cdb41503-c4af-4b33-99c6-923c418b3465` 质检列不匹配；只读核验两份 CSV 均缺 stat，获批参数为 `lfc_shrink=true`。原因是 apeglm 返回后验效应量时省略原始 Wald stat，而旧实现直接替换整张表。R 列/原始统计量回归先 2 failed/35 passed，真实 API shrink=true 回归先复现 INVALID_RESULT_COLUMNS。修复保留 raw results 的 stat/pvalue/padj，只替换收缩后的 log2FoldChange/lfcSE；传入批准 alpha 的 raw results，并验证 feature 对齐。README 与 HTML 明确区分后验效应量和原始检验，未修改旧 run 产物或放宽 QC。API 端到端新增 shrink 开/关两种路径。

收缩修复后完整 `scripts/check.ps1` 退出 0：Python suite 354 passed/1 skipped/1 deselected，R/端到端 5 passed，合计 359 passed/1 skipped；R testthat 37 passed，renv restore/严格 status、Ruff、mypy 均通过。真实 API 在 shrink=false/true 两种情况下均完成 QC、报告、manifest 与全文件哈希校验。独立科学/契约复核无 Important。用户需重启后端并新建运行、重新审阅审批；旧失败 run 保留审计证据。

用户新增下一阶段需求：类似 Codex 的工作台、数据库编号下载分析、可配置 Skills/MCP/多模型。已明确选择本地 Web 工作台优先、GEO GSE counts 与样本信息优先，并于 2026-09-08 确认阶段顺序；规格与实施计划见“下一阶段设计与计划”。尚未实现新功能，Task 15 修复保留独立提交。

用户启动正式后端后报告 `/plan` 返回 409。只读核验 run `d93e5f71-6ace-4e68-b179-fd5cdb26d15b` 为 `VALIDATION_FAILED/PLANNER_FAILED`；409 是尚无计划的结果。针对该故障，使用固定合成摘要手工诊断，未传用户上传内容：真实 DeepSeek 先返回 400 `This response_format type is unavailable now`，显式 function calling 后返回 400 `Thinking mode does not support this tool_choice`。规划器选择 function calling、DeepSeek 工厂关闭 thinking 后，同一合成摘要通过生产规划器得到合法 AD/Control 计划。没有打印/保存 Key，没有审批或执行该用户 run；这次定向故障诊断不等于关闭完整真实模型 UI 验收。

对应 MockTransport 回归先复现相同 400，再转绿；工厂 thinking 参数断言先失败再通过。测试仅使用虚拟凭据与 Mock HTTP，规划/策略定向回归 25 passed，Ruff 与 mypy 38 文件通过。既有 schema、数据语义、修正次数和人工审批约束保留。启动未带 reload 的旧后端需 Ctrl+C 后重新启动；原失败 run 保留历史，新建 run 生成计划。

兼容性修复后 `scripts/check.ps1` 完整退出 0：Python suite 354 passed/1 skipped/1 deselected，R 集成/e2e 4 passed，合计 358 passed/1 skipped；R testthat 31 passed，renv restore/严格 status、Ruff、mypy、8 项 hooks 均通过。独立复核无 Important，确认现有 Ollama 客户端支持 function_calling；远端发布状态仍沿用此前记录，未推送本轮修复。

2026-09-08 用户调整范围：先跳过真实模型 API 实验，把本地流程搭完整，模型接入由用户后续完成。调整后重新运行 `scripts/check.ps1` 全部门禁，退出 0：Python suite 353 passed/1 skipped/1 deselected，真实 R 集成与端到端 4 passed，合计 357 passed/1 skipped；R testthat 31 passed，renv restore/严格 status、Ruff、mypy 38 文件均通过。唯一跳过仍为 Windows symlink 权限。端到端包括审批前零执行、真实 DESeq2、HTML/manifest/全部下载哈希及崩溃恢复；未调用外部模型 API。

- 已补齐 README、Windows/Linux 启动、架构、SECURITY、MIT LICENSE、固定 Mock 演示工厂、下载核验脚本及真实浏览器 GIF。GIF 当前仅含上传、计划、待审批、历史和断连错误，明确不是完整获批运行录屏。
- 真实 API 失败测试先复现 HTML 缺失；manifest 下载测试先复现列表无相应 ID。接入 ArtifactReporter 后，真实 API/R 测试确认审批前零 attempt、审批后 DESeq2、HTML、manifest 和全部登记 artifact/input 哈希。
- 报告节点验证当前 run/dataset/attempt/revision/plan hash/QC 及全部登记产物字节；失败返回 REPORT_FAILED。manifest 的 COMPLETED 是统计 attempt 的结果，完整 API 运行还须报告发布成功；报告失败时 API 为 FAILED，保留原始统计证据。
- 恢复回归先红 7 failed/2 passed，再转绿：Controller 创建/复用执行 manifest 时清除旧报告登记但保留文件；API 重启只在当前计划与已登记 HTML/全部哈希一致时恢复 COMPLETED。所属两测试文件 45 passed。
- 报告失败、attempt/plan 错配、产物篡改与幂等发布 5 项测试通过。旧历史产物损坏仍阻止报告发布；保留证据和原哈希，必要时从原始输入创建新 run，不伪造可验证的完整包。
- 发布验收首次以 0.1 秒 GET 轮询时观察到 QUEUED 未推进；故障注入确认 RUNNING 写入异常在错误处理之外，并确认 Windows 读文件与原子替换竞争。新增 3 项失败测试后将后台状态转换纳入 try，并用 RunRepository 实例内 RLock 串行读写。单进程本地服务边界不变。
- `scripts/check.ps1` 完整退出 0：Ruff 通过、mypy 38 源文件通过、Python 349 passed/1 skipped/1 deselected，R testthat 31 passed，R/端到端 4 passed，合计 Python 353 passed/1 skipped。索引修复后 `uv run --offline pytest -q -p no:cacheprovider --basetemp=runs/task15-review-full` 为 356 passed/1 skipped（97.51 秒）；全仓 Ruff、mypy 38 源文件再次通过。
- 固定版本 pre-commit 8 个 hook 通过；旧缓存 ACL 不可读，新缓存为 `$env:TEMP/bio-agent-pre-commit-task15`，首次初始化与检查使用工具提权，未禁用检查。
- 延续 Task 14 的 UV/renv 缓存环境；R 保留已记录的 locale、BiocManager 与 testthat 构建版本提示。唯一 skip 为 Windows 目录 symlink 权限。R 激活生成的 activate.R 上游空白改动不提交。

| 真实手工验收 | 结果与证据 |
| --- | --- |
| 无 Key Mock 完整演示 | 未完成：真实浏览器已上传 fixture、生成并审阅 AD/Control 计划；run `c705a436-dad3-446a-9bf9-3b4f8421c06f`，dataset `24139df0-437e-47e2-8609-10a82a8813ee`。审批前 attempts=0。点击 Approve plan 被自动审批审查拒绝，理由是需要对这次具体审批明确授权；已向用户请求，未通过其他接口绕过。 |
| 真实 DeepSeek 结构化计划 | 按用户 2026-09-08 最新指令延后，交由用户后续接入；不再作为本阶段阻塞，不要求配置 Key。既有 Mock 接口测试保留，不声称已完成真实模型联调。 |
| 关闭 API 后 UI 可操作错误 | 已通过：实际停止 API，Results 页面显示 Cannot reach the Bio-Agent API. Check that the backend is running.；重启后 Run Monitor 恢复 AWAITING_APPROVAL，运行仍未执行。 |
| 新临时目录下载与全部 SHA-256 | 手工未完成：文档下载脚本已语法核验；真实 API 自动测试已逐个核对，但不能代替手工场景。待具体演示审批后用该 run 下载并核验。 |

已提交 `e81d007` 并推送 `agent/bio-agent-mvp`；[Draft PR #1](https://github.com/zzj1174949411/bio-agent/pull/1) 面向 main，保持 Draft，不合并。origin 已只读核验为当前登录用户自有私有仓库，权限 ADMIN；首次推送自动审查因未核验归属拒绝，补充该证据后获准。

真实首轮 CI：[push run 34184498159](https://github.com/zzj1174949411/bio-agent/actions/runs/34184498159) 的 Ubuntu Python 通过，Windows Python 失败；日志定位 `test_renv_bootstrap_is_recorded_in_lockfile` 默认 cp1252 读取 UTF-8 renv.lock 导致 UnicodeDecodeError（1 failed/352 passed）。显式指定 UTF-8 后本地14项相关测试与Ruff通过。提交 `9c27b72` 的 push run `34184798111` 和 PR run `34184801048` 已分别通过 Windows/Ubuntu Python 检查，确认编码修复有效。

首轮 R job 的真实日志随后确认环境恢复失败：DESeq2 1.50.2、apeglm 1.32.0 编译成功，但 fs 2.1.0 缺少系统 libuv，导致 fs/pkgload/testthat 安装失败。新增CI依赖断言先1 failed，再在 Ubuntu apt依赖与Linux启动文档补 `libuv1-dev`；14项门禁测试与Ruff通过。未改变renv.lock包版本，后续新提交须继续核验远端R完整结果，不能宣称全部CI通过。

最终实现的真实 API 高频HTTP轮询（0.1秒）测试再次通过，确认RUNNING索引并发修复有效。手工验收未完成，即使 CI 通过也不标记 Ready。

`c4f0960` 的 push Windows/Ubuntu Python 均通过，PR Windows job 则在后台完成测试的 `wait(timeout=2)` 超时（1 failed、352 passed），没有执行异常证据。对 Mock executor 注入 2.2 秒延迟后，旧断言稳定超时，但原任务无需重试即达到 COMPLETED；说明功能测试错误地绑定了两秒完成预算。仅将该用例的有界等待改为 30 秒，保留 HTTP 202/QUEUED 与最终 COMPLETED 断言。相同延迟实验通过；API runs 回归 23 passed，全仓 Ruff 与 mypy 38 个源文件通过。远端最新结果仍须复核。

同轮 R 恢复已通过，但严格状态检查暴露锁文件来源字段不一致：16 个 `Source=Bioconductor` 的记录残留 `Repository=https://bioc-release.r-universe.dev`，Linux 官方源安装后报告 repo 不匹配。新增来源一致性断言先 1 failed/14 passed；将这 16 个 Repository 字段规范为锁定的 `Bioconductor 3.22` 后 15 passed，未修改任何包版本或放宽 synchronized 断言。本地 Windows `renv::restore()` 与严格 `renv::status()` 均再次通过；最终远端 CI 待该修复推送后核验。

本地修复提交为 `5ffc51d`（CI 等待预算）和 `caeb339`（Bioconductor 来源）。全部 8 项 hooks 与暂存 diff 检查通过；独立复核支持只改 Repository，保留现有 Remote 回退字段。远端仍为 `c4f0960`，对应 push CI `34185874339` 已失败于上述严格 R 状态检查，不能宣称 CI 全绿。

新增阻塞：本轮推送被自动审批审查拒绝。重新只读核验当前登录为 `zzj1174949411`、origin 为同名自有私有仓库且 ADMIN 后，同一 push 仍被拒绝，理由为当前可信用户内容未明确授权目的地和 payload。未改用其他接口外发。需用户明确授权把任务 15 待推送提交发送至 `https://github.com/zzj1174949411/bio-agent.git` 的 `agent/bio-agent-mvp` 分支，再核验最新 CI；Draft PR #1 尚未包含这两项修复。R 自动生成的 activate.R 仅有空白差异，核验后获准清除。

## 任务 13–15 整体复盘（进行中）

Task 13 的路由/统计/恢复测试和 Task 14 的统一门禁提供了基线；Task 15 的真实 API 接线验收揭示“独立模块通过”不能证明最终产品流程完整，尤其报告发布和下载、崩溃恢复窗口及 Windows 文件共享。新增用例覆盖这些边界，没有改变 bulk 双组 DESeq2、人工审批、固定工具和单 Agent 架构。

手工审批仍是实际边界：代理执行手工演示需要明确授权，Mock 自动测试不是对真实用户审批的替代。真实模型能力与 Mock 策略 eval 也必须分开陈述。用户已将真实模型联调移至后续；当前本地流程包含上传校验、结构化计划、审批门、DESeq2、QC/图表/HTML、manifest 下载及恢复。远端 CI 和剩余手工演示状态独立保留，不影响这一范围决定。

## Task 16 项目、对话和事务存储

- 工作目录为 `.worktrees/bio-agent-mvp`，分支 `agent/bio-agent-mvp`，起点 `b4724e1`；开始时工作区干净，分支领先 origin 7 个提交。
- 新增冻结且拒绝未知字段的 Project、Conversation、Message、Turn、Event；记录带 `updated_at`，消息保留 `turn_id`、dataset UUID 与 `partial`。`TurnModelSnapshot` 仅是任务 16 持久化所需的非凭据字段契约；任务 17 应复用或整合该契约，尚无 profile 管理、凭据或模型客户端实现。
- `Settings.workbench_db` 默认为 `data/workbench.sqlite`（位于现有忽略目录），与 checkpoint、run 索引和 manifest 独立。版本 0 向前迁移到 1；拒绝较新版本、未标版本的非空库、缺失关键表/索引及损坏外键，迁移失败整笔回滚，不重建旧数据库。
- `BEGIN IMMEDIATE` 同事务先检查 request 重复及 payload hash，再检查 active turn，最后写 turn、用户消息及事件；唯一索引同时保证请求幂等、单 conversation 非终态 turn 和事件序号。不同 payload 返回 `REQUEST_ID_CONFLICT`，不同请求竞争返回 `TURN_BUSY`，`WAITING_USER` 继续占用对话。
- 项目/对话支持创建、重命名和归档，不提供删除证据；消息与事件同事务保存。列表按更新时间/UUID 降序，默认 50、上限 100，游标绑定资源范围；事件按 conversation 内 seq 升序重放。新事件更新项目/对话活动时间。
- 初始红灯：定向 pytest 因 `ModuleNotFoundError: No module named 'bioagent.workbench'` 收集失败。实现后首轮发现泛型 Page 的运行时类型绑定问题，修正后 11 passed。补充回归先复现活动排序未更新和缺失唯一索引未拒绝（2 failed/13 passed），修复后 15 passed。
- 定向验收：`uv run --offline pytest tests/unit/workbench/test_workbench_store.py -v -p no:cacheprovider --basetemp=runs/task16-final` 为 **15 passed**。包含 6 连接同请求/异请求竞争、单实例跨线程、写事件故障注入回滚、20 次并发事件写入、分页同时间戳、外键所属、旧库重开、迁移原子性及 UTF-8 消息 16 KiB 边界。
- `uv run --offline ruff check .` 通过；`uv run --offline mypy src` 通过（41 个源文件）。开始时既有 storage/domain 基线为 18 passed/1 skipped，唯一跳过为本机 Windows symlink 权限。
- 既有 Python 回归：`uv run --offline pytest tests/unit tests/integration tests/evals -k 'not test_real_deseq2_runner_preserves_ad_vs_control_direction' -q -p no:cacheprovider --basetemp=runs/task16-regression` 为 **369 passed、1 skipped、1 deselected**（74.22 秒）。跳过项为原有 Windows symlink 权限；排除项是本次未改动的真实 R 集成，未重跑真实 R/testthat/e2e，不把本轮回归表述为完整统计验收。
- 公共门禁：全仓 Ruff、mypy 41 源文件、`uv run --offline pre-commit run --all-files` 的 8 项 hooks、`git diff --check` 与 `git diff --cached --check` 均通过。缓存使用 `$env:TEMP/bio-agent-uv-cache` 和 `bio-agent-pre-commit-task15`；pytest 临时文件位于被忽略的 `runs/task16-*`。Git 索引写入与旧 hook 缓存读取遇到沙盒权限后，使用获准提权完成，未关闭 hooks。
- 提交范围仅 7 个任务文件（3 个新包文件、1 个测试文件、config、计划与进度）；本地提交信息为 `feat(任务16): 建立工作台项目对话与事务事件存储`。提交后检查工作区状态；下一会话以 Git 实际状态为准。
- 范围：仅任务 16；未接 API/SSE、队列、模型配置、真实模型、GEO、Skills 或 MCP。未更改 R/统计实现，未推送、合并或修改 Draft PR；任务 18 的整体复盘尚未到达。

## Task 17 多模型配置、凭据和探针

- 起点 `1542bf4`（任务 16），worktree 为 `.worktrees/bio-agent-mvp`，分支 `agent/bio-agent-mvp`；开始时干净，领先 origin 8 个提交。使用 executing-plans、TDD 和完成前验证流程，仅领取任务 17。
- 新增 `models/{profiles,store,secrets,adapters}.py`：`ModelSnapshot` 复用任务 16 的 `TurnModelSnapshot`；profile 冻结、复制重验、公开字段白名单，URL 禁止 userinfo/query/fragment。配置进入同一个 workbench DB 的 `model_profiles` 表和独立 `model_schema_version`，不改 checkpoint 或历史 turn。
- 配置更新要求 `expected_revision`，并发覆盖返回 `PROFILE_REVISION_CONFLICT`；删除后禁止用于新请求，已保存 turn 快照保持原值。DeepSeek/Ollama 环境配置投影为固定 ID、只读 profile，不经 API 写 `.env`。
- 新增并锁定 keyring 25.7.0。`SecretStore.set/get/delete` 使用 `SecretStr`；系统后端限定 OS 凭据存储，拒绝未知、文件和链式 fallback，返回 `SECRET_STORE_UNAVAILABLE`，允许继续使用环境 profile。无凭据配置不访问 keyring；写入后 DB 仅保存内部引用，删除 profile 同时清除对应凭据。测试使用内存 SecretStore 和假 OS 后端，未访问真实系统凭据。[keyring API 依据](https://keyring.readthedocs.io/en/stable/)
- 新 `ModelAdapter` 每次请求解析配置/凭据并创建客户端，无跨 revision 或凭据缓存；DeepSeek 固定 function calling + thinking disabled，Ollama 原生 function calling，兼容服务支持 function calling/json_schema。旧工厂签名及 DeepSeek/Ollama 参数契约保留，共用 DeepSeek 参数函数。
- 固定探针仅由 `POST /api/v1/model-profiles/{id}/test` 触发，要求 `{"ok":true}`，60 秒总超时及请求超时，无自动重试/fallback，不发送用户数据。错误映射仅返回稳定白名单 code，不返回 provider body 或异常文本。
- 新 `model_routes.py` 提供分页列表、创建/修改/删除、凭据写入/清除与探针；`GET /api/v1/workbench/bootstrap` 返回随机 CSRF token，`Cache-Control: no-store`。新端点和带 Origin 的浏览器请求检查 Host/Origin；旧 API 无 Origin 客户端保持原兼容行为。新写请求只认 `X-CSRF-Token`，实际请求体最大 32 KiB，422 不回显输入。生产同源；开发需显式设置 `BIOAGENT_LOCAL_DEV_ORIGIN=http://localhost:5173` 或对应 127.0.0.1:5173 origin，精确匹配，不增加任意来源 CORS。
- TDD 红灯：两份新测试因 `ModuleNotFoundError: No module named 'bioagent.models'` 收集失败。实现后兼容 provider 的空 DeepSeek 参数触发 2 failed/33 passed，去掉该字段后通过。凭据补充回归先发现无凭据配置提前持有引用，调整为写凭据时登记、删除 profile 清理后通过。超时测试改为在 Mock 调用开始后推进可注入截止时间，避免用 10 ms 线程调度时间判断功能正确性。
- 最终定向命令为 `uv run --offline pytest tests/unit/models/test_model_profiles.py tests/integration/api/test_model_profiles.py -v -p task17_isolation -p no:cacheprovider --basetemp=runs/task17-final`，**42 passed**。覆盖 profile/快照与凭据生命周期、并发 revision、环境只读、provider 参数、401/429/超时、无自动 fallback、CSRF/Host/Origin、分页和 API/日志/DB/快照脱敏；4 项使用真实 SDK + MockTransport 验证合法/非法 function calling 和 json_schema 输出。
- 计划要求的 `tests/unit/llm tests/integration/api` 回归 **65 passed**（55.25 秒）；更广回归 `uv run --offline pytest tests/unit tests/integration tests/evals -k 'not test_real_deseq2_runner_preserves_ad_vs_control_direction' -q -p task17_isolation -p no:cacheprovider --basetemp=runs/task17-full-regression` 为 **411 passed、1 skipped、1 deselected**（73.76 秒）。跳过项为原有 Windows symlink 权限，排除项为真实 R 集成，不表述为完整统计验收。
- 全仓 Ruff 通过，mypy **48 个源文件**通过，`uv run --offline pre-commit run --all-files` 的 **8 项 hooks 全部通过**；`git diff --check`、`git diff --cached --check` 通过。UV/PRE_COMMIT 缓存沿用任务 16 的临时目录；公开 keyring 依赖下载、Git 索引和旧 hook 缓存读取使用获准提权，未关闭 hooks。
- 本地提交信息为 `feat(任务17): 增加多模型配置与系统凭据存储`，范围仅计划列出的 18 个实现、测试、依赖和状态文件；提交后核验 Git 状态，下一会话以实际 Git 为准。
- 测试隔离：仅检查到 worktree 中 `.env` 存在，未读取内容。临时插件 `runs/task17-tools/task17_isolation.py` 在测试导入前关闭 Settings dotenv、清除模型/追踪环境变量，并把旧 API 测试的 workbench DB 定位到其临时 data_dir；通过 `PYTHONPATH=runs/task17-tools` 与 `-p task17_isolation` 加载，不修改生产 dotenv 行为。首次基线插件改变默认 DB 路径导致 1 个默认值断言失败，修正隔离方式后基线 **32 passed**。临时插件与测试数据库全部位于忽略的 runs 目录。
- 本次不实现任务 18 的聊天队列/SSE/恢复，不接 GEO、Skills 或 MCP，不更改统计执行。未调用真实模型、读取真实 Key 或写真实 keyring；未重跑真实 R/testthat/e2e，不声称完成真实模型/系统凭据联调。任务 15 发布和 Draft PR 状态保留，不 push、不合并。

## Task 18 后台对话、SSE 和恢复

- 会话开始核对开发 worktree 与 `agent/bio-agent-mvp`；基线为任务 17 提交 `3bf578d`，工作区干净，未覆盖用户改动。
- 新 `TurnService` 使用独立 asyncio worker 与最多 32 个排队 turn，提交返回 202；同一请求 ID 复用原 turn，冲突请求拒绝。模型配置在入队前固定，后续切换配置不改变在途快照；消息关联 dataset ID，模型只接收有限的完整消息上下文。
- 新工作台路由提供项目/对话创建、修改/归档与分页、消息读取、turn 提交/查询/取消、澄清响应和 SSE，复用任务 17 的 Host/Origin/CSRF 保护。缺模型返回 `MODEL_NOT_CONFIGURED`，队列满 429，忙碌或旧澄清 request/revision 返回 409。
- SSE 从已提交的事件记录分批读取 100 条；`after`/`Last-Event-ID` 取较大合法值，非法游标 422，空闲 15 秒注释心跳。事件种类白名单与单行结构化 JSON 阻止正文注入控制行；断连只结束读取，不取消后台 turn。
- 部分消息与事件同事务写入；完成消息与完成 turn 同事务提交。取消先持久化终态/标记，迟到输出由存储边界拒绝。启动将未终止 turn 标为 `FAILED / TURN_INTERRUPTED`，保留部分消息，不自动重放模型请求；重复启动不重复失败事件。
- WAITING_USER 保留澄清 request/revision，只有匹配响应才能重新入队。当前 `Clarification` 仅来自可信内部 driver，普通模型文本不解析为动作；任务 19 的动作白名单、分析服务与审批衔接尚未实施。
- TDD 红灯：两份新测试因缺少 events/turns 模块收集失败。首次测试中的迟到片段同步标记放在 yield 后导致等待未结束，已中断该测试进程、前移标记并增加有界等待。复盘补充的流关闭测试先失败，随后用 `aclosing` 修复澄清提前退出时 driver 流未及时关闭的问题。
- 最终定向命令 `uv run --offline pytest tests/unit/workbench/test_turn_service.py tests/integration/api/test_workbench.py -v -p task17_isolation -p no:cacheprovider --basetemp=runs/task18-final --tb=short`：**29 passed**（3.69 秒）。覆盖慢模型与跨对话并发、幂等/快照、32 项队列上限、取消竞争、澄清版本、重启、SSE 游标/注入/分页/心跳/有界断连，以及完成事务故障回滚和 Mock driver 脱敏。
- 计划要求的 `tests/unit/workbench tests/integration/api` 回归：**92 passed**（54.85 秒）。更广命令 `uv run --offline pytest tests/unit tests/integration tests/evals -k 'not test_real_deseq2_runner_preserves_ad_vs_control_direction' -q -p task17_isolation -p no:cacheprovider --basetemp=runs/task18-full-regression --tb=short`：**440 passed、1 skipped、1 deselected**（73.31 秒）。跳过项为原有 Windows symlink 权限；排除项为真实 R 集成，不表述为完整统计验收。
- 全仓 Ruff 通过，mypy **51 个源文件**通过，`uv run --offline pre-commit run --all-files` 的 **8 项 hooks 全通过**。`git diff --check` 与 `git diff --cached --check` 通过；提交保留 hooks，下一会话以实际 Git 为准。
- 测试沿用任务 17 的忽略目录隔离插件，禁用 dotenv 读取并清除模型/追踪环境；未读取真实 `.env`/Key，未访问真实 keyring 或调用真实模型。临时数据库与插件不暂存。未重跑真实 R/testthat/e2e，未 push、合并或更改 PR。
- 本地提交信息为 `feat(任务18): 接通后台对话事件与重连恢复`，范围仅计划列出的 9 个实现/测试文件与 2 个计划/进度文件。下一任务 19 未开始。

## 任务 16–18 整体复盘

- 存储边界：工作台 SQLite 保存项目、对话、turn 与事件，模型 profile 使用独立版本表；LangGraph checkpoint 与 manifest/artifact 的科研证据职责保持独立。新增 turn JSON 字段有兼容默认值，原存储测试仍通过；请求去重、单会话非终态唯一约束和事务事件序号继续由确定性代码保证。
- 凭据边界：快照仅含非秘密配置；凭据通过系统后端/环境引用解析，聊天客户端与凭据只保留在请求内存中。任务 17 与 18 的 Mock 测试覆盖 API、日志、DB、快照不含虚拟秘密，当前改动未把凭据传入 checkpoint/manifest；未读取真实凭据验证。
- 执行边界：聊天队列独立于统计 JobRunner；API 测试显式监视并断言聊天不调用 R 队列 submit，既有队列/API Python 回归通过。本阶段未接分析动作，不会通过聊天创建统计 attempt 或代替人工批准；真实 R 运行未重验。
- 生命周期：持久化先于 SSE 投影，断连不拥有任务生命周期；取消与完成均由事务终态控制。重启仅封存中断，不重放付费调用；澄清以 request/revision 防止旧响应恢复新状态。复盘发现的提前退出流资源释放问题已按先失败后修复验证。
- 结论与限制：16–18 已达到本地单后端进程、Mock 模型及 ASGI 层验收条件，无未解决阻塞项。真实模型/系统凭据联调、前端浏览器、真实 R 的完整工作台验收留给后续计划；未将本地通过称为远端 CI 或产品全流程验收。按每三任务检查点规则暂停，不实施任务 19。

## Task 19 动作到原分析服务与审批

- TDD 红灯先确认动作模块缺失导致新集成测试收集失败；随后加入 `AssistantAction` 三分支联合类型（answer、clarify、plan_analysis），extra forbid，不接受 approve 或代码字段。动作预算限制为每轮最多 8 个结构化动作，普通文本片段不计为动作。
- `AnalysisService` 成为旧 runs API 与工作台动作共用的服务入口，保留原有 per-run 锁、审批校验、LocalJobRunner、ExecutionController、QC 和报告路径。工作台 `plan_analysis` 只接受当前会话消息中明确选择的 dataset，生成 run 后 turn 进入 WAITING_USER，统计 attempt 在人工审批前保持为零。
- 原审批端点仍是唯一启动统计执行的入口；审批完成、失败、拒绝或取消会通知关联 turn，旧 plan revision 不能批准新计划。模型输出中的“已批准”不会被解析为审批来源。
- 新增可选、向后兼容的 `AgentContext`，只保存 conversation/turn、非密钥 model snapshot、skill 名称与 SHA-256 hash、source ID；初始 run 索引和 manifest 均在受控写入边界绑定，Controller 重验已有 context，旧 manifest 缺少该字段仍可读取。skill 名称/hash 数量必须相等，hash 必须为小写 64 位十六进制。
- 任务 19 定向测试 `tests/integration/api/test_workbench_analysis.py`、工作台/turn 回归、旧 runs API、artifact/execution/workflow 回归合计 **193 passed**。覆盖模型不能批准、跨会话 dataset 拒绝、生成计划后零 attempt、原审批后 worker/QC 完成、context 快照和旧 manifest 兼容。
- Ruff 与 mypy 已通过；广泛 Python 回归 **446 passed、1 skipped、1 deselected**（85.58 秒）。跳过项为原有 Windows symlink 权限，排除项为真实 R 集成。未读取真实 Key、调用真实模型或用户数据，未执行真实 R 用户数据分析；合成 R/旧工作流验收沿用既有测试。

## 任务 16–19 整体复盘

- 工作台存储、模型 profile、聊天 turn、LangGraph checkpoint 和科研 manifest/artifact 仍各自负责，新增 AgentContext 只做非密钥关联，不把对话文本或凭据写入科研证据。
- 聊天队列与原统计 JobRunner 分离；动作只提交到旧 AnalysisService，真正的 R attempt 仍必须经过原审批和 ExecutionController。跨会话 dataset、伪造批准、旧 revision 和取消路径均由确定性校验阻断。
- 运行恢复继续依赖旧 run/attempt/manifest 完整性校验；turn 只反映分析 run 结果，不把 turn COMPLETED 当成统计完成。旧 manifest 无 AgentContext 时保持兼容。
- 本阶段完成本地单后端进程与 Mock 模型验收；真实 provider 联调、前端浏览器和完整用户数据 R 验收留给后续任务。任务 20 未开始，未 push、合并或修改 Draft PR。

## Task 20 React 工作台与模型设置

- Node 24.15.0 / npm 11.12.1 已确认满足 Node 22.12+ 要求。建立 Vite、React、TypeScript、Vitest、Testing Library 和 jsdom 项目，锁定 `package-lock.json`；`frontend/node_modules` 与 `frontend/dist` 已加入忽略规则。
- 前端 API 客户端先获取 no-store CSRF bootstrap，再发送 JSON/模型 profile 请求；SSE 使用 `AbortController`、`after` 游标、按 seq 去重和最多 30 秒指数退避。浏览器不保存 API Key，设置表单提交后清空输入。
- 客户端同时覆盖数据集上传、对话 turn/澄清响应、停止、原分析计划读取与 revision 审批，以及 profile 修改/删除、凭据清除和连接探针；204 响应不会被误解析为 JSON。
- 实现三栏响应式工作台：项目/对话侧栏支持创建、重命名和归档；消息时间线与 Composer 支持数据集选择、counts/metadata 上传、每轮模型选择、澄清卡和重复发送禁用；资源面板读取 run/artifact 客户端数据展示状态、QC、图表、sandbox 报告和逐个下载；报告 iframe 使用空 sandbox，不执行原始 HTML。
- 模型设置保留 provider/model/base URL/profile 保存与凭据写入边界，凭据只通过后端 API 发送；turn 进入等待用户状态后读取可信计划 revision，显示原分析审批卡，并提供停止入口和空状态。
- TDD 红灯：补充缺口测试首次得到 **6 个失败套件、4 个失败断言**，准确捕获项目/对话操作、数据集/模型选择、澄清卡、资源结果、模型 profile 操作和安全 Markdown 缺失；实现后最终 `npm run test -- --run` 为 **10 files / 14 passed**，`npm run typecheck` 和 `npm run build` 均通过。测试覆盖 IME/Shift Enter、重复发送禁用、旧 revision 请求映射、模型切换提示、Key 不进 localStorage/DOM、raw HTML/危险链接过滤、iframe sandbox 和 900/1200 响应式断点常量。
- 后端公共回归 `uv run --offline pytest tests/unit tests/integration tests/evals -k 'not test_real_deseq2_runner_preserves_ad_vs_control_direction' -q -p task17_isolation -p no:cacheprovider --basetemp=runs/task20-backend --tb=short`：**449 passed、1 skipped、1 deselected**（84.46 秒）。跳过项为原有 Windows symlink 权限，排除项为真实 R 集成。
- 客户端新增 run/artifact/QC 只读方法和项目/对话/profile 全部工作台操作；任务 21 的启动脚本、静态资源挂载、Playwright 和 CI 前端 job 尚未实现。未调用真实模型、读取真实 Key、执行用户数据 R 或 push/合并。

## 任务 16–20 整体复盘

- 工作台后端、原分析审批、React 客户端和模型凭据边界保持分层；前端只通过 REST/SSE 访问后端，不导入 Python、R Runner 或模型客户端。
- 事件 reducer 按 seq 去重，断线通过 after 游标恢复；Composer 的 IME/Shift 行为、数据集/模型选择、澄清 revision、模型凭据清空、安全 Markdown、报告 sandbox、结果下载和响应式断点均有自动测试证据。任务 21 又以 Playwright 验证了刷新、SSE 连接、模型切换、窄屏和键盘交互。
- 当前完成本地单后端进程、Mock 模型、前端构建、真实 R 合成工作流和 Python 回归验收；GEO/MCP 未接入。

## Task 21 启动、浏览器验收和门禁

- 会话开始基线为任务 20 提交 `3f6a77f`，worktree 干净，分支为 `agent/bio-agent-mvp`。遵循 TDD：静态/API 与启动脚本定向测试先因缺少静态挂载、dist 检查和启动入口而 **3 failed**；真实 R 工作台验收先以占位失败 **2 failed**，再替换为实际流程。
- FastAPI 先注册 API，再挂载 `frontend/dist`。SPA 前端路由回退到 `index.html`，未知 `/api/...` 保留结构化 JSON 404；HTML 与普通静态文件 `no-store`，带哈希的静态资源使用 immutable 缓存；缺少 dist 返回含 `npm run build` 的 503 提示。
- `scripts/start-workbench.ps1` 检查 Node 22.12+、uv、Rscript、dist 和监听端口，支持可选构建，使用前台 uvicorn，不终止其他进程。`scripts/check.ps1` 增加 npm ci、Vitest、typecheck、build 和 Playwright，并为 Python/R pytest 使用独立 basetemp 防止 Windows 临时目录冲突。
- Playwright 使用固定 API Mock 和独立 Vite global setup，不加载真实 provider；浏览器测试覆盖项目/对话入口、Composer Enter/Shift+Enter、模型切换、刷新、SSE 连接、窄屏。真实 Python e2e 使用合成 counts/metadata 和真实 DESeq2，验证批准前零 attempt、批准后完成、QC/报告及每个 artifact 的 SHA-256 下载，`lfc_shrink` 开/关均通过。
- 文档补充首次安装、生产构建、单命令启动、开发双终端、模型/Key 边界、日志定位和 R 前置条件；CI 新增 Node 22 前端 job，原 Python/R job 保持。Playwright 生成目录已加入 `.gitignore` 并清理。
- 定向验证：`npm ci` 完成；`npm run test -- --run` 为 **10 files / 14 passed**；typecheck、build 通过；`npm run e2e` 为 **1 passed**；静态/启动定向测试 **23 passed**；check 脚本单元测试 **20 passed**；真实工作台 e2e 参数化 shrink **2 passed**。完整真实 R 组合为 **7 passed**（含既有真实 runner、发布、bulk、recovery 与本工作台）。
- 统一 `powershell -ExecutionPolicy Bypass -File scripts/check.ps1` 全部通过：前端安装/测试/类型检查/构建/浏览器、R testthat **37 passed**、Python 公共回归 **457 passed、1 skipped、1 deselected**、真实 R/e2e **7 passed**，仅保留 pytest 缓存目录的 Windows 权限 warning。未执行远端 CI、未调用真实模型或读取真实 Key。
- 统一门禁运行 `renv::restore` 后产生了 `renv/activate.R` 的自动空白变更；该文件未暂存、未提交，其他任务 21 文件已明确暂存。任务 21 不接 GEO、Skills 或 MCP，不 push、不合并。

## Task 19–21 整体复盘

- A 工作台范围已闭环：任务 19 将结构化动作接入原分析服务和人工审批，任务 20 提供 React/模型配置界面，任务 21 提供同源静态托管、前台启动、浏览器验收和 CI/check 门禁。聊天仍通过 REST/SSE 访问后端，统计执行仍由原审批与 R worker 负责。
- 科研证据边界保持不变：模型不能伪造批准，审批前 attempt 为零；真实合成 R 运行证明批准后 QC、报告和 artifact hash 可复核。凭据仍在系统存储/环境引用边界，测试没有真实模型或 Key。
- 真实浏览器与真实 R 合成证据现已具备；远端 CI、provider 联调、GEO GSE、Skills/MCP 和多 Agent 编排仍属于后续阶段。

## Task 22 GSE 检索和候选分类

- 会话开始已确认 worktree 为 `.worktrees/bio-agent-mvp`、分支为 `agent/bio-agent-mvp`，并核对任务 21 实现提交 `6744161` 与文档更正提交 `6e3beb3`。既有的 `renv/activate.R` 自动空白改动保持未暂存、未修改。
- 新增严格冻结的 GEO source、sample、字段和候选模型；GSE 仅接受单一、去除首尾空白并大写的 `GSE[1-9][0-9]*`，URL、GSM、零号和多个编号均被稳定拒绝。
- `GeoClient` 仅检索 SOFT 元数据和 NCBI counts catalog 元数据，不下载候选文件。SOFT 保留 GSM、物种、平台、标题以及重复 characteristics 的原始列表并标注字段来源；10 MiB 元数据限制在该读取边界强制检查。候选 URL 只作为受控来源记录，任务 23 前不执行下载。
- 候选分类完全由确定性规则完成：明确 NCBI raw counts 为 `RAW_COUNTS`，TPM/normalized 为 `NORMALIZED`，FASTQ/SRA/annotation 与不支持后缀为 `UNSUPPORTED`，仅名称含 count 或提交者补充文件为 `UNKNOWN`，不自动放行给 DESeq2。排序固定为 raw、unknown、normalized、unsupported 后按文件名/URL；无可导入候选返回 `GEO_NO_SUPPORTED_COUNTS` 并保留原因。
- TDD 红灯：新增测试首次因 `ModuleNotFoundError: No module named 'bioagent.geo'` 在收集阶段失败。绿灯：`uv run --offline pytest tests/unit/geo/test_geo_client.py -v -p no:cacheprovider` 为 **9 passed**，全部 HTTP 使用 `httpx.MockTransport` 与明确标记为 synthetic 的本地 SOFT/catalog fixtures；未访问公开 GSE、真实模型或 Key。
- 相关回归 `uv run --offline pytest tests/unit/geo tests/unit/datasets -q -p no:cacheprovider --basetemp=runs/task22-regression --tb=short` 为 **53 passed**；全仓 Ruff、mypy（57 个源文件）及八项 pre-commit hooks 通过。临时 pre-commit 空缓存因受限网络无法获取 hook 环境，随后使用已有本地 hook 缓存完成门禁；未安装或更新依赖。
- `git diff --check` 已运行，唯一失败是任务 21 已登记且本次未触碰的 `renv/activate.R` 自动空白改动；任务 22 暂存文件的 `git diff --cached --check` 通过。
- 任务 22 提交时尚未实现下载、重定向、DNS/TLS、gzip、缓存或资源限制，也未接 API、对话动作、工作台、样本映射、Dataset 导入、统计执行、Skills/MCP、push 或 PR 操作；这些下载边界已在本次任务 23 完成。

## Task 23 受限下载与原始文件发布

- 会话开始已确认任务 22 提交 `0f5988d`、分支 `agent/bio-agent-mvp` 和既有 `renv/activate.R` 未暂存空白改动；后者全程未恢复、格式化、暂存或提交。
- TDD 红灯：新增测试首次因 `bioagent.geo.download` 与 `bioagent.geo.transport` 尚不存在而收集失败。首次绿化运行遇到 Windows 默认 pytest 临时目录权限错误，改用 worktree 内 `runs/task23-*` basetemp 后得到有效结果。
- `GeoTransport` 只接受 `www.ncbi.nlm.nih.gov` / `ftp.ncbi.nlm.nih.gov`，将官方 HTTP/FTP 规范化为 HTTPS 443；拒绝 userinfo、非默认端口、片段、跨允许主机重定向、超过 3 跳、私网/loopback/link-local/reserved IPv4/IPv6、DNS rebinding 和 TLS 证书错误。每跳重新解析并把连接绑定到已验证 IP，默认 socket connector 保持 TLS hostname 校验；测试通过注入 resolver/connector，不访问公网。
- `GeoDownloader` 使用服务器策略限额：单文件 100 MiB、实例累计 300 MiB、gzip 展开 200 MiB、压缩输入 100 MiB、磁盘预留 400 MiB、连接 10 秒、总计 300 秒、最多重试 2 次与 Retry-After 60 秒上限。流式 SHA-256、Content-Length 与实际字节双重检查、取消/超时/429/502/503/504 错误码、共享 2 请求/秒 limiter 均为确定性代码。
- 下载和 gzip 展开只写独占 UUID `.part`，检查路径边界、符号链接、特殊源文件和已存在目标；成功后 fsync 并以不覆盖的原子 hard-link 发布，失败只清理本次临时文件。哈希不匹配返回 `SOURCE_CHANGED`，损坏/超限 gzip 不发布目标。
- `GeoClient` 保留任务 22 的 MockTransport 兼容测试，同时允许生产调用方注入同一 `GeoTransport`；没有接 API/UI、样本映射、Dataset 导入、Skills/MCP 或统计执行。
- 有效定向测试：`tests/unit/geo/test_geo_download.py` + `tests/integration/test_geo_transport.py` + `tests/unit/geo/test_geo_client.py` 为 **35 passed**；任务 22–23 相关回归（含 Dataset parser/validator/API）为 **88 passed**。Ruff、mypy（59 个源文件）和八项 pre-commit hooks 均通过。
- 未执行真实公网下载；未读取真实模型 Key；未 push、合并或修改旧 Draft PR。下一任务为 24，需先做 22–24 整体复盘。

## Task 24 GEO 样本映射、标准化和共享 Dataset 入口

- 会话开始已确认提交 `c7ba02b`、分支 `agent/bio-agent-mvp` 和既有 `renv/activate.R` 未提交空白改动；后者全程未恢复、格式化、暂存或提交。
- TDD 红灯：新增 `test_geo_transform.py` 与 `test_geo_repository.py` 首次收集因 `bioagent.geo.transform` / `bioagent.geo.repository` 尚不存在而失败；实现后 GEO 定向测试转绿。
- `SourceSelection` 保存 source/candidate/raw hash、feature 列、列到 GSM 的一对一映射、分组/比较方向、修订号、UNKNOWN 的 raw-count 确认、排除样本和证据；模型校验 feature 不可兼作样本、两组各至少两个样本且比较方向确定。`selection_hash()` 对原始 hash 与排序后的 JSON 做 SHA-256，样本映射变化必然改变 hash。
- `transform_selection()` 使用受限 CSV/TSV/TXT（含 gzip）读取，保留前导零 gene ID 和原始字节；拒绝重复 gene、重复/未知 GSM、非整数/负数/TPM/未确认 UNKNOWN，并输出标准 `feature_id` counts 与 `sample_id` metadata。三组数据必须显式选择两组并登记排除样本，不静默删样本或推断归一化 counts。
- `GeoRepository` 为每份来源建立新的 UUID 受控目录，原始和标准化文件以固定路径原子发布，`source.json`/`metadata.json` 保存候选 URL、确认时间、转换版本、选择及各 SHA-256；读取与缓存命中复算 hash，同 URL 新内容不会覆盖旧 source，旧 revision/hash 返回冲突。
- 上传路由已委托共享 `DatasetImportService`；上传仍使用 10 MiB、原有解析子进程和 validator，GEO 标准化入口独立使用 100000 行/2000 样本列/30 秒配置，不通过上传 HTTP API 绕过边界。`DatasetRepository` 写入也改为新目录内原子发布。
- 有效定向回归 `tests/unit/geo tests/unit/datasets tests/integration/api/test_datasets.py`：**84 passed**；完整 Python 回归：**510 passed、1 skipped**（Windows 无目录 symlink 权限）。全仓 Ruff 与 mypy（62 个源文件）通过；八项 pre-commit hooks 在 worktree 内缓存初始化后全部通过。
- 22–24 整体复盘：GEO 22 的元数据/候选分类、23 的 allow-list/DNS/TLS/下载资源边界、24 的显式样本确认/数据校验/来源 hash 形成串联但独立的边界；UNKNOWN 不会自动放行，下载限额与上传限额未混用，未实现任务 25 API/对话动作、浏览器扩展、Skills/MCP 或多 Agent 编排。
- `git diff --check` 仅报告既有 `renv/activate.R` 空白改动；本任务文件的 staged diff 将单独执行 `git diff --cached --check`。未读取真实模型 Key、未访问公网 GSE、未 push、合并或修改旧 Draft PR。

## Task 25 GEO 后台任务与对话动作

- 会话在 `agent/bio-agent-mvp` 的既有 worktree 中继续；保留用户已有的 `renv/activate.R` 空白改动，未恢复、格式化、暂存或提交。Task25 实现只覆盖 GEO 后台/API/对话边界，不提前实现任务 26 的界面。
- 新增 `GeoImportService` 和 `/api/v1/geo` 全部规格端点。source 与 import 状态持久化分离，独立 I/O worker 限制为最多 2 个并发、16 个排队；固定状态转换、幂等 revision、重启/关闭/取消竞态、下载进度节流和失败码均由确定性代码保证。发布 provenance 失败时回收新建 Dataset，避免孤儿数据集。
- GEO API 经过本地 Host/Origin/CSRF 与请求体边界；普通 workbench 请求仍保持原 32 KiB 限制，GEO mapping 允许 2 MiB 以容纳 2000 个样本列。直接 API 请求创建明确的工作台事件 owner，事件复用现有 seq/EventStore，不把临时路径暴露给客户端。
- `geo_lookup`/`geo_import` 结构化动作绑定固定工具 schema，严格拒绝额外字段和模型伪造的 `kind`；流式工具调用按 index/id 重组续片。GSE 必须来自当前用户输入且只有一个，首轮多 GSE 会澄清，后续明确选择可继续 discovery；候选必须属于当前会话选择的 source，用户确认后才下载。READY 仅创建等待人工审批的原分析计划，统计 attempts 保持为 0。
- 定向 GEO service/API（`tests/unit/geo/test_geo_service.py`、`tests/integration/api/test_geo.py`）为 **33 passed**；`tests/integration/api tests/unit/workbench tests/unit/geo` 回归为 **171 passed**。全量 Python 回归为 **547 passed、1 skipped**，跳过项为 Windows 目录 symlink 权限。
- 全仓 Ruff、`mypy src` 和 8 项 pre-commit hooks 全通过；质量复审覆盖下载/取消线性化、mapping 请求体上限、后台任务关停、发布失败 dataset 补偿、受限 GEO action、事件持久化、恢复策略和错误映射。测试全部使用 Mock/本地 fixture，未访问公开 GEO、未调用真实模型或读取真实 Key，未执行真实 R 工作台验收。Task25 已本地提交，未 push、合并或修改 Draft PR。

## Task 26 候选选择、映射和分组界面

- TDD 红灯先创建 `GeoSourceCard` 与 `SampleMapping` 组件测试；首次 Vitest 因三个 GEO 组件文件尚不存在、Vite 无法 resolve import 而失败，未写生产组件前已记录该预期失败。
- 新增来源候选卡、下载进度、样本映射和分组组件。候选卡明确显示来源元数据、证据、文件名、已知/未知大小、100 MiB 单文件上限和官方记录；NORMALIZED/UNSUPPORTED 均不可下载，UNKNOWN 必须由用户确认 raw counts。进度只对已知大小计算百分比，取消后显示服务真实终态。
- 映射区显示矩阵列、GSM、原始 characteristics 与分组，允许改正映射、不自动删除行；要求一对一映射、显式两组、每组至少两个样本，并在提交前展示 numerator 相对 denominator、重复数与排除样本。source revision 或 raw SHA-256 改变时清空确认并要求再次确认；服务错误保留表单编辑并可取消回到候选列表。UNKNOWN 在页面刷新后仍需要在映射提交前再次确认类型。
- `ChatTimeline` 订阅既有 `geo.source` / `geo.updated` SSE 事件，并通过资源 GET 刷新 source/import 状态；选中含 `geo_source_id` 的对话时也会恢复来源卡，网络重连重放事件不会靠浏览器本地猜测进度。客户端将 revision 与 raw SHA-256 原样提交 selection。
- 前端验证：`npm --prefix frontend run test -- --run` 为 **12 files / 24 passed**；typecheck、production build 均退出 0。`uv run --offline pytest tests/integration/api tests/unit/workbench tests/unit/geo -q -p no:cacheprovider` 为 **171 passed**；Ruff、mypy 和 8 项 pre-commit hooks 均通过。所有 UI 测试使用 fixture/mock，未访问 GEO 网络、真实模型或 Key。`renv/activate.R` 的既有空白修改保持未暂存、未格式化。

## Task 27 GEO 来源绑定、真实统计端到端与文档

- TDD 红灯先写了参数化 `lfc_shrink=False/True` 的真实 R/GEO synthetic e2e；两种模式都先因 run 缺少 `source/` 副本而失败，随后转绿。模型使用固定 Mock，未访问公开 GEO 或读取真实 Key。
- `GeoRepository` 将 dataset ID 写入 source provenance；`AnalysisService` 在创建 run 前验证 source/dataset 绑定，并复制 raw、`source.json`、normalized counts/metadata 到受控 run 目录。审批前只生成来源副本和 AWAITING_APPROVAL 索引，`attempts/` 为空。
- `RunManifest` 增加可选 `source_id` / `source_artifacts`，旧 manifest 默认兼容；`ExecutionController` 在执行、复用和恢复前重新核对来源 payload 与四份副本 SHA-256，篡改、缺失、404、dataset 不匹配均拒绝。来源记录同时进入 `manifest.artifacts`，下载继续只接受系统生成的不透明 artifact ID。
- 浏览器 `frontend/e2e/geo.spec.ts` 覆盖“分析 GSE → 候选确认 → 样本映射 → 计划审批 → COMPLETED/PASS/下载”；网络全部由本地 Playwright fixture 响应。审批后的 React 状态保留 run 以展示最终 QC/报告。
- 新增 `docs/geo.md`，并更新 README、架构和安全说明，记录 counts 判断、UNKNOWN、NCBI 来源、资源上限、缓存、provenance 与不执行公网 GSE 的边界。
- 验证：`uv run --offline pytest tests/e2e/test_geo_workflow.py` 为 **3 passed**；真实 R/回归集合为 **10 passed**（含 `lfc_shrink` 两种路径、API release、恢复重试）；完整 Python 分项为 **540 passed、1 skipped、1 deselected**；R testthat **37 passed**；前端 Vitest **12 files / 24 passed**、typecheck、build、Playwright **2 passed**；Ruff 与 mypy 通过。`scripts/check.ps1` 已执行，但其固定 `runs/check-python` 目录在当前 sandbox 返回 WinError 5，等价分项已用新的可写 basetemp 完成。`renv/activate.R` 哈希保持原有 `A36F28F8…`，未暂存、未提交。
- 25–27 整体复盘：GEO 下载/转换、对话确认、UI 映射和分析审批仍是分离状态机；来源 hash 与输入 hash 分层记录；旧上传 run 不携带 source 字段仍可读取；未引入 Skills/MCP、多 Agent、公开网络下载或真实模型联调。

## Task 28 本地 Skill 发现、校验与快照

- 会话开始确认既有 `.worktrees/bio-agent-mvp`、分支 `agent/bio-agent-mvp` 和 HEAD `ef45c1c`；唯一已有未提交项 `renv/activate.R` 是自动空白改动，全程未恢复、格式化、暂存或提交。
- TDD 红灯先新增路径逃逸用例；`uv run --offline pytest tests/unit/extensions/test_skills.py -v -p no:cacheprovider` 因 `ModuleNotFoundError: bioagent.extensions` 收集失败，符合新模块尚未创建的预期。
- 新增配置根 `.bioagent/skills`、一层目录发现、严格 UTF-8/64 KiB 文件与 128 KiB 每轮限制、安全 PyYAML frontmatter、仅本 Skill 内 Markdown/text 引用、深度/循环/符号链接拒绝及确定性组合 hash。Skill 文本和引用均以字面内容冻结，不执行 YAML tag、模板、脚本或凭据插值。
- 新增独立版本化 Skill SQLite 表，不改变既有 workbench/checkpoint 表。启用绑定 `expected_hash` 与快照；文件或引用改变会撤销新加载，禁用拒绝新加载，历史快照仍可按 hash 读取。`allowed_tools` 只收窄本地授权集合，未声明时也不扩大本地授权。
- 定向测试为 **11 passed、1 skipped**；相关 `extensions/workbench/models` 回归为 **82 passed、1 skipped**；skip 为本 Windows 主机不具目录符号链接创建权限，Linux CI 会执行该回归。全仓 Ruff、mypy 与 8 项 pre-commit hooks 已通过。`git diff --check` 仅因既有未暂存 `renv/activate.R` 空白改动失败，Task 28 暂存差异将单独检查。未实现 MCP transport、连接或工具调用，未读取真实 Key、访问网络、push、合并或修改旧 PR。

## Task 29 MCP 配置与两种 transport

- 会话开始确认既有 `.worktrees/bio-agent-mvp`、`agent/bio-agent-mvp` 分支与 Task28 提交 `59c9f1f`；保留用户已有的 `renv/activate.R` 自动空白改动，未恢复、格式化、暂存或提交。
- TDD 红灯先新增端点与适配器测试；在实现前运行单元测试于收集阶段得到 `ModuleNotFoundError: No module named 'bioagent.extensions.mcp_client'`，符合新客户端模块尚不存在的预期。
- 按官方 PyPI/GitHub 客户端文档核对并锁定 MCP Python SDK **2.2.0**（`mcp==2.2.0`，含 Streamable HTTP 与 stdio 公共客户端 API）到 `pyproject.toml`/`uv.lock`；SDK 类型仅封装在 `extensions/mcp_client.py`，对外保持 `connect`、`list_tools`、`call_tool`、`disconnect`、`close`。
- 新增冻结的 `StdioConfig`、`HttpConfig`、`McpServerConfig`、`McpConnection`、`McpTool`、`McpCallResult`，并在 SkillStore 同一 workbench DB 建立独立版本化 MCP 配置表；配置只保存 secret refs，不保存 secret 值。依赖容器注入 `SkillStore` 与 `McpClientAdapter`，解析模型 SecretStore 仅用于显式 MCP refs。
- stdio 使用 `shell=False`、绝对 executable/cwd、最小继承环境和显式 refs，父进程组退出清理本应用子进程树；连接/发现 10 秒、调用默认 60 秒/最高 300 秒并受 turn 剩余时间约束，最多 8 连接。HTTP 仅允许本地明文或远端 HTTPS，拒绝 userinfo/fragment/凭据 query，禁用重定向并通过 `trust_env=False` 与流式 2 MiB 响应限额隔离请求。
- 本地 MCP fixture 覆盖 echo、delay、isError、大结果、退出和派生子进程模式；真实 SDK stdio/Streamable HTTP round-trip、协议协商、超时/取消、2 MiB 消息/响应限额、模型 Key 不继承及子进程清理均有测试。有效结果：定向 MCP **24 passed**；`tests/unit/extensions tests/integration/test_mcp_transports.py` **35 passed、1 skipped**（Windows 目录 symlink 权限）。既有 `tests/unit/extensions tests/unit/workbench tests/unit/models tests/integration/api` 回归 **173 passed、1 skipped**。
- 静态检查：`mypy src`（69 个源文件）、全仓 Ruff 与 8 项 pre-commit hooks 均通过。全量 Python 回归为 **583 passed、2 skipped、2 failed**；失败仅为既有真实 R e2e 在当前 Windows 主机的 `ValueError/EXECUTION_FAILED`（`Rscript` 不在 PATH，且未修改相关执行代码），MCP 定向与扩展相关回归均通过。测试未访问公网 MCP/模型服务、未读取真实模型 Key、未执行任意用户命令；未实现 Task30 policy/schema/API、未 push、合并或修改旧 Draft PR。`git diff --check` 仅报告既有 `renv/activate.R`，本任务暂存差异单独检查。

## Task 30 工具 policy、schema 与一次性批准

- 会话开始确认既有 `.worktrees/bio-agent-mvp`、分支 `agent/bio-agent-mvp` 和 Task29 提交 `7f5bfe1`；保留用户已有 `renv/activate.R` 空白修改，未恢复、格式化、暂存或提交。
- TDD 红灯先写只读 annotation policy 测试；按计划运行时集成测试文件尚不存在，随后单测收集得到 `ModuleNotFoundError: No module named 'bioagent.extensions.policy'`，符合策略模块尚不存在的预期红灯。
- 新增 `policy.py`、`gateway.py` 和 `extension_routes.py`。工具初始始终 `CONFIRM`；本地 JSON Schema 规范化/远程 `$ref` 拒绝、schema/capability revision、DENY/CONFIRM/ALLOW_READ、输出校验、2 MiB 限制和稳定错误码均在 gateway 统一执行。MCP 工具使用 `mcp.<server_id>.<tool>` 命名空间，`analysis.approve` 不进入目录。
- Skill 根目录、扫描/预览/启停、MCP server 配置版本控制、独立凭据引用、显式连接/断开、工具 policy、批准决定 API 均挂载 `/api/v1/extensions`，沿用 Host/Origin/CSRF 边界；根变更会禁用 Skill。批准表保存随机 ID、turn/call、参数 hash、capability revision、10 分钟过期和 `used_at`，SQLite 原子消费及 turn 撤销已实现。事件只写工具/hash/版本等脱敏字段，不写 secret 或原始参数。
- 定向测试：`uv run --offline pytest tests/unit/extensions/test_tool_policy.py tests/integration/api/test_extensions.py -q -p no:cacheprovider` 为 **16 passed**；相关回归 `tests/unit/extensions tests/unit/workbench tests/unit/models tests/integration/api` 为 **189 passed、1 skipped**（Windows 目录 symlink 权限）。此前一次超大结果断言误捕获已修正并复跑通过。
- 静态检查：全仓 `ruff check .`、`mypy src`、8 项 pre-commit hooks 均通过；pre-commit 首次因缓存目录权限/网络受限，改用工作区缓存并在获准的外部环境完成。未重跑 Task29 已知的两项真实 R e2e；当前主机仍因 `Rscript` 不在 PATH 而失败，保留该限制。未访问公网 MCP/模型服务、未读取真实 Key、未执行任意用户命令。
- 28–30 整体复盘：Skill 内容仍是本地只读快照，MCP transport 只负责协议适配；gateway 将用户 policy、schema、批准和预算边界集中执行，统计分析审批仍由原 AnalysisPlan 控制。配置/schema/revision 变化不会复用旧批准；凭据只经独立 SecretStore 引用注入，审计与结果不改变 run 状态。范围未扩展到 Task31 对话工具循环、多 Agent 或自动安装。

## Task 31 对话 Skill 选择与受控 MCP 工具循环

- 会话开始确认既有 `.worktrees/bio-agent-mvp`、`agent/bio-agent-mvp` 分支和 Task30 提交 `436ac6b`；保留用户已有的 `renv/activate.R` 空白改动，未恢复、格式化、暂存或提交。
- TDD 红灯先新增 `test_tool_loop.py` 与 `test_workbench_tools.py`；实现前运行定向测试在收集阶段得到 `ModuleNotFoundError: No module named 'bioagent.workbench.tool_loop'`，符合循环模块尚不存在的预期红灯。
- 新增 `ToolLoop` 与单调截止时间 `TurnBudget`：每轮最多 8 个 MCP/Skill 动作、120 秒活动时长，动作在调用前预留额度，失败/未知结果不重试；等待批准暂停预算，继续同一 turn 时沿用已落盘计数。工具结果以来源标签和 16 KiB UTF-8 上限摘要进入下一模型轮次，始终作为不可信数据。
- 新增 `mcp_call`、`load_skill` 动作。模型只收到当前非 DENY 工具和启用 Skill 的元数据；Skill 只从当前能力快照加载，最多三项，不做环境变量展开，授权/哈希变化会拒绝加载。MCP 调用继续统一经 ToolGateway，批准请求保存脱敏 call/参数 hash/capability revision；批准响应复用同一 turn，重复响应冲突，取消/重启撤销未使用批准。
- 保留 GEO 内置动作与原 `AnalysisService`/DESeq2 审批边界；计划动作的 `agent_context` 绑定 turn 的 model snapshot 及已加载 Skill 名称/hash。新增可查询的当前可用工具 API，不改变完整工具目录供设置页审阅。
- 定向验证 `tests/unit/workbench/test_tool_loop.py` + `tests/integration/api/test_workbench_tools.py` 为 **8 passed**；相关 `tests/unit/extensions tests/unit/workbench tests/integration/api` 为 **167 passed、1 skipped**，跳过项为 Windows 目录 symlink 权限。Ruff、`mypy src` 与 pre-commit hooks 全部通过。
- 未读取真实模型 Key、未调用公网 MCP/模型服务、未执行真实 R 分析；Task29 已知 Rscript PATH 限制未重跑。`git diff --check` 仍只报告既有 `renv/activate.R` 空白变更，本任务暂存差异将单独检查。未 push、合并或修改 Draft PR。

## Task 32 扩展设置和调用确认卡

- 会话开始确认既有 `.worktrees/bio-agent-mvp`、`agent/bio-agent-mvp` 分支与 Task31 提交 `7f93bb6`；保留用户已有 `renv/activate.R` 空白改动，未恢复、格式化、暂存或提交。
- TDD 红灯先只新增三个计划指定的组件测试；首次 `npm --prefix frontend run test -- --run` 有 3 个失败套件，均因 `SkillSettings`、`McpSettings`、`ToolApprovalCard` 尚不存在而无法解析导入，既有 12 个套件/24 项测试通过。
- Skills 设置页支持根目录、扫描、内容/引用安全预览、组合 hash、启停、扫描错误与文件变化后重新启用提示。MCP 设置页支持保存后的 stdio/HTTP 表单、仅凭据引用、精确命令/endpoint 预览、连接/断开、协议版本和工具目录；密码字段写入后清空，模型 Key 不复用为 MCP 凭据。
- Tool policy 页展示 schema、服务数据去向与 capability revision，默认 `CONFIRM`；调用卡仅由显式批准/拒绝触发，安全展示目标、规范化参数、hash/revision/过期状态，旧 revision、过期或重复点击均不可用。原始工具结果使用折叠文本节点显示，不注入 HTML；等待时仅更新当前 revision 状态，不改写已经展示的目标或参数快照。
- 验证：前端全量 Vitest **15 files / 27 passed**，`npm --prefix frontend run typecheck`、`npm --prefix frontend run build` 均通过。最小后端/API 静态检查 `uv run --offline --no-sync pytest tests/integration/api/test_extensions.py -q -p no:cacheprovider --basetemp .pytest-task32-api` 为 **3 passed**，`uv run --offline --no-sync ruff check .` 通过。未执行 R、全量 Python 或 Task33 e2e；未读取真实 Key、调用公网 MCP/模型服务、push 或合并。

## Task 33 扩展端到端、恢复和使用文档

- 会话开始确认既有 `.worktrees/bio-agent-mvp`、`agent/bio-agent-mvp` 分支与 Task32 提交 `b3a5b53`；保留用户已有 `renv/activate.R` 空白改动，未恢复、格式化、暂存或提交。
- TDD 红灯先新增计划指定的两个 e2e 文件。Python 首次运行在工作区 uv 缓存替代后收集为 3 项，其中 stdio/HTTP 2 项通过，跨重启未知结果断言因缺少 `action.failed` 审计而失败；Playwright 首次在等待不存在的“设置”入口超时。两项失败均对应真实缺口，未改写断言绕过。
- 修复 ToolGateway：工具连接断开、取消、未知结果、过大结果、MCP isError 和输出 schema 错误均写入脱敏 `action.failed` 事件；未知结果保持 `TOOL_OUTCOME_UNKNOWN`，不自动重试。新增 e2e 参数化验证任务 29 的真实 MCP SDK fixture stdio/HTTP；重启重新打开扩展数据库后撤销旧批准，call count 保持一次。
- 设置页演示入口统一为“设置”，提供 Skills/MCP 页签和“添加 MCP 服务”；无模型 Key 时仍可加载工作台。新增合成 [bulk-rnaseq-review Skill](../../examples/skills/bulk-rnaseq-review/SKILL.md) 与 [只读 MCP fixture](../../examples/mcp/readonly_server.py)，以及 [扩展配置指南](../extensions.md)，记录绝对 executable/argv/cwd、env/header refs、HTTP endpoint、连接/权限/禁用/清理、SDK 版本、限额和取消不能回滚远端的语义。
- CI/统一门禁将本地扩展 Python e2e 纳入 Python suite，Node 22.12、`mcp==2.2.0` 与 lockfile 继续固定；浏览器只走本地 route fixture，不执行自动批准或真实账户工具。README、工作台、架构和安全说明均补充 Skills/MCP 与统计证据边界。
- 验证：定向 Python `tests/e2e/test_extensions_workflow.py` **3 passed**；扩展 Playwright **1 passed**，完整前端 Playwright **3 passed**；Vitest **15 files / 27 passed**，typecheck/build 通过；统一 `scripts/check.ps1` **600 passed、2 skipped、1 deselected**，R testthat **37 passed**，R/DESeq2 e2e **13 passed**；pre-commit **8 hooks passed**。skip 为 Windows 目录 symlink 权限；pytest 有 Windows 缓存目录 WinError 5 警告。首次 sandbox 运行因 `.venv` 权限拒绝，获准外部环境重跑后门禁通过；未访问公网、真实 GEO/MCP/模型 Key，未 push、合并或改 PR。

## Task 33 完成后的全项目运行审计

- 先执行未修改代码的完整 `scripts/check.ps1`，结果为前端 Vitest **15 files / 27 passed**、Playwright **3 passed**、Python **600 passed、2 skipped、1 deselected**、R testthat **37 passed**、真实 R/DESeq2/e2e **13 passed**，Ruff、mypy、typecheck 和 build 全通过。skip 仍是 Windows 目录 symlink 权限。
- 真实启动 `scripts/start-workbench.ps1 -Port 8010` 后发现 Windows MIME 注册表让 Vite 的 ES module 以 `text/plain` 返回，浏览器因此显示空白页；新增静态集成断言后，服务端对 `.js`/`.mjs` 强制使用 `application/javascript`。生产构建已在实际浏览器确认渲染，根页面和哈希 JS 均为 200，浏览器控制台无 warn/error。
- 修复窄屏隐藏项目栏却没有入口的问题；顶部“项目与对话”现在打开可关闭抽屉。项目选择成为显式状态，新对话使用当前项目，切换项目会清理旧对话上下文。既有组件测试和窄屏 Playwright 用例覆盖该行为。
- Skills/MCP 改为真正互斥的页签；分析审批后会随 turn 状态变化重新读取 run 与 artifacts，因此 RUNNING 转为 COMPLETED 后能显示 QC 和下载。GEO 浏览器流程先复现这两个状态缺口，再验证修复。
- 已保存 MCP 服务现在会把当前配置与 revision 载入表单并调用 update API；stdio argv 改为每行一个完整参数，包含空格的 Windows 路径不会被空白拆分。现有 MCP 组件测试覆盖载入、更新和 argv 保真。
- 修复后重新执行完整 `scripts/check.ps1`：前端 Vitest **15 files / 28 passed**、Playwright **3 passed**、Python **600 passed、2 skipped、1 deselected**、扩展 e2e **3 passed**、R testthat **37 passed**、真实 R/DESeq2/e2e **13 passed**，Ruff、mypy、typecheck、production build 与 renv 同步检查均通过；限定于本次暂存文件的 pre-commit **8 hooks passed**。pytest 仅有当前工作区缓存 ACL 警告，skip 仍是 Windows 目录 symlink 权限。
- 保留用户已有的 `renv/activate.R` 空白修改，未恢复、格式化、暂存或提交。未访问真实模型/GEO/MCP 账户，未读取 Key，未 push、合并或修改旧 PR。

## Task 33 API 鉴权无响应修复

- 用户真实工作台中两次消息只有 user card、没有回复。只读查询本地 turn 记录确认两次均在约 0.15 秒内进入 `FAILED`，错误码都是 `MODEL_AUTH_FAILED`；随后调用内置 profile probe，同样得到 `ok=false / MODEL_AUTH_FAILED`。未读取或输出 API Key。
- 根因包含两个界面缺口：`Environment / deepseek` 是只在进程启动时读取 `BIOAGENT_DEEPSEEK_API_KEY` 的只读 profile，但旧界面仍允许填写 Key 和点击更新；同时 probe 忽略响应中的 `ok=false`，快速失败事件与提交响应存在竞态，页面既不显示错误又可能保留旧 QUEUED 状态。
- 环境 profile 现在禁用编辑并明确提示修改 `.env` 后重启，或选择“新模型”保存可编辑配置；切回新模型会清空旧环境字段。probe 根据真实 `ok/code` 显示结果。SSE 投影携带 `turn_id`，客户端按事件 seq 应用终态并显示稳定失败码，快速失败不会被稍后返回的 QUEUED 响应覆盖。
- DeepSeek 当前官方资料确认 `https://api.deepseek.com` 与 `deepseek-v4-flash` 仍是有效组合；当前失败是凭据鉴权，不是截图中的模型名或 Base URL。自动测试继续使用 Mock，未把真实 Key 写入日志、数据库、文档或 Git。
- 修复后完整 `scripts/check.ps1` 通过：前端 Vitest **15 files / 29 passed**、Playwright **3 passed**、Python **600 passed、2 skipped、1 deselected**、扩展 e2e **3 passed**、R testthat **37 passed**、真实 R/DESeq2/e2e **13 passed**，Ruff、mypy、typecheck、production build 与 renv 同步检查均通过；限定于本次暂存文件的 pre-commit **8 hooks passed**。skip 和 pytest cache 警告仍只来自 Windows 权限。

## Task 33 实时消息与流式进度修复

- 用户截图显示自己刚发送的消息标成 “Bio-Agent”。数据库/API 中角色实际正确，问题是前端 SSE reducer 创建实时 message 时把角色硬编码为 assistant；现已使用服务端事件中的受限 `user/assistant` 角色，刷新前后显示一致。
- provider 原本已使用 `astream`，但 Task31 工具循环先把所有文本分片收集进 `ToolLoopResult`，TurnService 在模型结束后才一次性落库。工具循环新增受控 `on_text` 回调，普通文本分片直接通过既有 `append_delta` 事务与 SSE 推送；取消或终态导致写入停止时不再继续完成 turn，默认无回调路径保持既有测试兼容。
- 工作台在 QUEUED/RUNNING 时显示“等待 Agent 处理/正在思考并检查可用工具”的可审计状态。模型私有 reasoning 继续不保存、不展示；用户可看到文本生成、工具确认和分析审批过程，而不是内部思维链。
- 当前没有关键词搜索能力是既有 Task22–27 的明确边界：内置 `geo_lookup` 只接受已知 GSE。若扩展，需要新增受限 GEO/Entrez 搜索工具或显式配置搜索 MCP，并为查询、候选与来源证据建立契约，不能让模型猜编号。
- 修复后完整 `scripts/check.ps1` 通过：前端 Vitest **15 files / 29 passed**、Playwright **3 passed**、Python **601 passed、2 skipped、1 deselected**、扩展 e2e **3 passed**、R testthat **37 passed**、真实 R/DESeq2/e2e **13 passed**，Ruff、mypy、typecheck、production build 与 renv 同步检查均通过。skip 与 pytest cache 警告仍只来自 Windows 权限。

## 31–33 整体复盘

- 单 Agent 边界保持：Task31 只允许受约束 action loop，Task32 只做设置/策略/批准 UI，Task33 只补本地 fixture、恢复审计和文档；没有多 Agent 编排或新统计方法。
- 无任意执行与自动下载：Skill 仅本地文本快照；MCP 只能运行用户已保存的绝对 executable/argv 或完整 endpoint，不接受聊天生成命令，不使用 `npx -y` 或市场安装。
- 无凭据进入证据：模型 Key 与 MCP 独立 refs 只在连接请求边界使用；secret 不进入 SQLite、事件、checkpoint、manifest、日志或模型上下文；MCP 返回带不可信标签且不是统计证据。
- 统计审批未绕过：MCP policy/批准不改变 AnalysisPlan 的 revision/hash、R attempt、QC 或报告；DESeq2 仍需原人工分析审批。取消、重启和已发出未知结果均不自动重发远端调用。
- 已验证客户端/transport：Node `v24.15.0`（CI 固定 `22.12.0`）、npm `11.12.1`、uv `0.12.5`、R `4.5.2`、MCP SDK `2.2.0`；本地真实 SDK fixture 覆盖 stdio 与 Streamable HTTP，浏览器仅使用合成 route fixture。未做真实账户手工联调，真实模型 API 由用户后续明确配置。

真实模型 API 仍可由用户后续接入，不等待 Key。Task 15 发布收尾单独保留：推送需前述明确授权，之后核验最新 CI；具体 UI 演示审批获准后补录结果/GIF及手工下载核验。保持 Draft，不直接合并。

## 下一阶段设计与计划

2026-09-08 用户确认：先本地 Web 工作台与模型配置，再 GEO GSE counts/样本信息，最后 Skills/MCP；保留 bulk 双组 DESeq2、人工审批和单 Agent 架构。CLI 共用 API 的边界保留，首版不实现 TUI。

| 子项目 | 规格 | 计划 | 状态 |
| --- | --- | --- | --- |
| A 工作台与模型 | [设计](../superpowers/specs/2026-09-08-workbench-design.md) | [16–21](../superpowers/plans/2026-09-08-workbench.md) | 16–21 已实现 |
| B GEO 数据接入 | [设计](../superpowers/specs/2026-09-08-geo-design.md) | [22–27](../superpowers/plans/2026-09-08-geo.md) | 22–27 已实现 |
| C Skills/MCP | [设计](../superpowers/specs/2026-09-08-extensions-design.md) | [28–33](../superpowers/plans/2026-09-08-extensions.md) | 28–33 已实现，真实 API/账户联调由用户后接 |

设计采用 React/TypeScript + FastAPI 同源工作台、REST/SSE 事件、独立对话存储和 turn 队列；API Key 使用系统凭据存储/环境引用，切换模型只影响新轮次。GEO 下载、样本确认、source/dataset 绑定和 run provenance 已通过 Task27；Skill/MCP 不具有替代分析审批的权限。

2026-09-14 用户批准 [GEO 关键词搜索、下载衔接与 RAG 扩展设计](../superpowers/specs/2026-09-14-geo-search-rag-design.md)，选择第一版只实现 GEO 关键词搜索，并把符合现有 raw counts 合约的数据接入 bulk RNA-seq 双组 DESeq2；同时预留独立 `KnowledgeRetriever`，本阶段不实现知识库。对应 [Task 34–36 实施计划](../superpowers/plans/2026-09-14-geo-search-rag.md) 现已完成；公网调用继续使用 Mock，不读取真实 Key。后续功能扩展需重新获得明确授权。

规格准备会话仅新增规格/计划并更新进度；基线统计修复为 `0b14036`，其 Python 359 passed/1 skipped、R 37 passed 是此前实际验证结果，不是新功能验收。该会话的文档检查结果在本节记录；任务 16 的实现与测试结果见上文独立记录。

文档验收：六份文档的 15 个相对链接全部存在，编号任务恰为 16–33；24 段 Python 示例通过 AST 语法解析，24 段 PowerShell 示例通过原生 Parser 检查，无占位符扫描命中。规格覆盖与字段自检修正了 ArtifactRecord.relative_path、Skill 引用组合 hash 和 GEO 下载/映射顺序。八项 pre-commit hooks 通过，暂存 diff 检查通过。仅做文档语法/一致性检查，未执行计划中的未来代码示例，也未重跑未改动的统计实现。

## Task 34 GEO 搜索 provider、状态服务与 API

- 会话开始确认既有 `.worktrees/bio-agent-mvp`、`agent/bio-agent-mvp` 分支；保留用户已有的 `renv/activate.R` 空白修改，未恢复、格式化、暂存或提交。
- TDD 红灯先新增本地 `MockTransport` provider fixture、搜索服务与 API 测试。provider 首次收集失败为 `ModuleNotFoundError: bioagent.geo.search`；服务/API 首次收集失败为 `ModuleNotFoundError: bioagent.geo.search_service`，均对应尚未实现的 Task 34 模块。首次 sandbox 因 uv 缓存 ACL 被拒，获准使用现有本地离线缓存后完成测试；未访问公网、真实 GEO、模型或 Key。
- 新增冻结的 retrieval 查询/证据/命中/分页契约、NCBI ESearch→ESummary provider、原子搜索快照仓库与独立 2 worker/16 queued 搜索服务。查询只生成受控 Entrez 参数，业务文本转义引号/括号/反斜杠；结果仅接受、稳定去重合法 GSE，并构造官方 NCBI HTTPS 证据 URI。eutils 主机加入既有 DNS 固定 allowlist，搜索实例禁用跳转。
- 搜索状态保存至 `data/searches/<uuid>/search.json`，恢复时只将 `QUEUED/SEARCHING` 标记为 `FAILED/GEO_SEARCH_PROCESS_RESTARTED`；分页 token 为已签发且搜索 query hash 绑定的服务端 opaque token。选择校验 revision 与快照归属后仅调用注入的 `GeoImportService.create_source`，不接触下载器；factory 失败不写入 `SELECTED`。
- 新增五个 `/api/v1/geo/searches` 端点，沿用 local-host/CSRF 约束；容器启动/关闭搜索服务。事件仅投影搜索 ID、状态、revision 与结果数。
- 验证：`uv run --offline pytest tests/unit/geo/test_geo_search.py tests/unit/geo/test_geo_search_service.py tests/integration/api/test_geo.py tests/integration/test_geo_transport.py -q -p no:cacheprovider` 为 **29 passed in 4.38s**；`uv run --offline ruff check .` 为 **All checks passed**（仅 uv cache ACL warning）；`uv run --offline mypy src` 为 **Success: no issues found in 78 source files**。下一编号任务为 **Task 35：Agent 搜索动作、事件衔接、搜索结果界面和现有 source discovery 复用**。
- Task 34 审查修复：provider 先检查 `Content-Length`，再以流式字节累计限制 2 MiB，避免通过 `.content` 无界物化响应；搜索 owner 改为服务端签名的 HttpOnly/SameSite cookie，并与持久化 conversation/turn 对照，未拥有 search 的读写统一返回 404；搜索状态改为 `GeoSearchStatus` `StrEnum`。新回归覆盖声明超限零读取、chunked 超限在阈值停止、跨客户端未拥有的读写 404 和状态枚举。修复验证：同一 pytest 命令为 **31 passed in 4.48s**；Ruff 为 **All checks passed**（仅 uv cache ACL warning）；mypy 为 **Success: no issues found in 78 source files**。未访问公网、真实 GEO、模型或 Key。
- Task 34 所有权恢复修复：第一次创建搜索时生成高熵 HttpOnly/SameSite browser owner token，后续创建沿用该 cookie；每个 search snapshot 仅保存其 SHA-256，读写按 hash 比较，原 token 不进入 JSON、事件、日志、manifest 或 API 请求字段。所有者可以同时访问多个 search，使用同一 data/workbench state 的新 app/container 后仍可恢复访问；没有该 cookie 的另一客户端继续统一得到 404。红灯先确认旧 cookie 覆盖导致第一个 search 404；修复验证：同一 pytest 命令为 **32 passed in 4.64s**；Ruff 为 **All checks passed**（仅 uv cache ACL warning）；mypy 为 **Success: no issues found in 78 source files**。未访问公网、真实 GEO、模型或 Key。

## Task 35 Agent 搜索动作与搜索结果界面

- 会话在 `.worktrees/bio-agent-mvp` 的 `agent/bio-agent-mvp` 分支执行；用户已有的 `renv/activate.R` 空白改动保持未恢复、未格式化、未暂存或提交。
- TDD：先为严格的 `dataset_search` 动作和 Agent 搜索轮次新增测试。首次后端定向运行如预期失败（动作未知、turn 为 `FAILED` 而非等待选择）；首次前端组件测试如预期因模块不存在而失败。随后新增的 Agent 搜索读取回归先复现浏览器所有权检查返回 404，再转绿。
- `DatasetSearchAction` 仅接受受限的检索字段，不接受 URL、路径或额外字段；`ToolLoop` 和受限 GEO 工具目录将其作为终止动作。`TurnService` 经受控依赖注入创建 `DatasetSearchQuery`，保存 nullable `Conversation.geo_search_id`，投影 `geo.search.updated`/`geo.search.selected` 事件并要求用户选择结果；GSE 编号路径继续使用既有 `geo_lookup`。搜索不下载数据、不创建分析运行。
- 为恢复 Agent 创建的搜索，API 仅在没有 GEO browser-owner cookie 时接受受控 `conversation_id`，并同时核验 HttpOnly workbench owner cookie 的持久化 hash、`conversation.geo_search_id` 与 search record 的 `conversation_id`；直接从浏览器创建的搜索仍要求其原有 HttpOnly owner cookie，跨客户端读、分页、选择和取消均为 404。选择成功后复用既有 source discovery，保留 search ID 供后续 provenance。
- 前端新增服务端状态驱动的搜索结果卡与 API client：纯文本渲染不可信标题/摘要，官方链接固定 `target="_blank" rel="noreferrer"`，选择按钮为“检查可分析文件”，`NEEDS_INSPECTION` 明示仍需检查 raw counts；分页、取消与重试均使用服务端 revision/token，SSE 或重载按 conversation 的 search ID 恢复状态。
- 独立审查先发现 Agent search 仅按无 owner token 放行会暴露给知道 UUID 的其他客户端；已改为 conversation owner hash 绑定并补跨客户端 404、错误 conversation 与重启持久性回归，复审无 Critical/Important。
- 提交前验证：`uv run --offline pytest tests/unit/workbench tests/integration/api/test_workbench_tools.py tests/integration/api/test_geo.py -q -p no:cacheprovider` 为 **61 passed in 6.29s**；`npm --prefix frontend run test -- --run` 为 **16 files / 32 tests passed**；前端 `typecheck` 与生产 `build` 退出 0；`uv run --offline ruff check .` 为 **All checks passed**（仅 uv cache ACL warning）；`uv run --offline mypy src` 为 **Success: no issues found in 79 source files**。所有测试使用 Mock；未访问公网、真实 GEO、模型或 Key。
- 下一编号任务为 **Task 36：搜索 provenance、RAG 接口与端到端验收**；本任务未开始 Task 36。

## Task 36 搜索 provenance、RAG 接口与端到端验收

- 会话开始确认既有 `.worktrees/bio-agent-mvp`、`agent/bio-agent-mvp` 分支和用户已有的 `renv/activate.R` 空白改动；该文件全程未恢复、格式化、暂存或提交。
- TDD 红灯：`uv run --offline pytest tests/unit/retrieval/test_knowledge.py tests/unit/geo/test_geo_search_service.py tests/unit/geo/test_geo_repository.py tests/unit/artifacts/test_manifest.py -q -p no:cacheprovider` 在实现前以 4 个收集错误失败，分别为缺少 `bioagent.retrieval.knowledge` 与 `GeoSearchProvenance`；这是新契约尚不存在的预期失败。实现后同一聚焦集合为 **51 passed in 1.96s**，未访问公开 GEO、模型或 Key。
- 新增独立、冻结且 `extra=forbid` 的 `KnowledgeQuery`、`KnowledgeEvidence`、`KnowledgeRetriever`、`KnowledgeRetrievalError` 与默认 `NullKnowledgeRetriever`。证据要求 document/chunk/无凭据 HTTPS source URI 和 64 位 SHA-256；user-info、HTTP 和 `token`/`key`/`authorization` 等敏感 query 字段稳定拒绝。未配置时稳定返回 `RAG_NOT_CONFIGURED`。它不解析为 `DatasetSearchQuery` 或工作台 action，依赖容器只允许显式 override，不增加知识动作、向量库、上传或凭据表。
- 搜索结果选择时由已认证搜索快照生成冻结 `GeoSearchProvenance`（search ID、query/evidence hash、provider、accession、selection revision、检索时间）。搜索服务先持久化 `SELECTING` snapshot；`GeoImportService.create_source()` 必须从共享 `GeoSearchRepository` 逐字段重读这个 snapshot，`GeoRepository.publish()` 又必须从最终 `SELECTED` snapshot 逐字段重读。这样篡改 source state 后重新计算自洽 hash 仍会在 dataset 发布前拒绝，直接伪造 provenance 也不能成为 source。随后才写入 `source.json` 及规范 JSON SHA-256，读取时仍重新验证。直接 GSE 与上传来源继续没有 provenance，旧 manifest 以 `None` 读取。
- `AnalysisService` 仍先以 `GeoRepository.read()` 验证 source，再复制唯一的受控 `source.json` 到 run；`ExecutionController` 在 execution key、执行、复用和恢复前校验 source artifact hash、source/dataset ID、provenance accession 及 hash，并以容器注入的同一 `GeoSearchRepository` 重读权威 `SELECTED` 搜索快照。它只把该只读验证值写入 `RunManifest.search_provenance`；篡改 selection/accession、query/evidence 或 provenance hash（即使攻击者同时重算自洽 hash）稳定拒绝 `SOURCE_SEARCH_PROVENANCE_TAMPERED`，不会调用 runner。
- 新增本地 `httpx.MockTransport` + 合成 counts 的 Python e2e：搜索快照 → 选择 GSE → source → dataset → run manifest 的 ID/hash 链一致，raw counts/mapping 确认前没有下载、计划批准前没有 attempt，且 RAG 未配置不会影响 GEO。它为 **1 passed in 14.35s**。Task36 聚焦回归（`tests/unit/retrieval tests/unit/geo tests/e2e/test_geo_search_workflow.py tests/e2e/test_geo_workflow.py`）通过；Ruff 为 **All checks passed**，mypy 为 **Success: no issues found in 80 source files**。
- 新增 Playwright route-fixture 流程，覆盖关键词输入、候选、选择、raw-count 确认、映射、批准和 COMPLETED；选择前断言 import/download 请求为零。`npm --prefix frontend run e2e -- --grep "keyword GEO search"` 为 **1 passed (2.4s)**；Vitest **16 files / 32 passed**，typecheck 与 production build 通过。
- 完整 `./scripts/check.ps1` 已退出成功；前端安装、Vitest、typecheck、build、完整 Playwright、Ruff、mypy、Python/R/DESeq2 分项与 renv 同步检查均已执行。`uv run --offline pre-commit run --all-files` 的 8 个 hooks 全部通过。测试只使用本地 fixture、MockTransport、route fixture 与合成 counts；没有真实 GEO 下载、真实模型或 Key。
- Task36 复审修正：先新增 credential-bearing URI、直接伪造 provenance、source state 篡改和完整 source→dataset→manifest 链回归；修正前聚焦集合为 **8 failed, 29 passed in 13.88s**（URI 规则缺失，且测试也暴露了未完成的 provenance 权威边界）。修正后 `tests/unit/retrieval/test_knowledge.py tests/unit/geo/test_geo_service.py tests/unit/geo/test_geo_search_service.py tests/unit/geo/test_geo_repository.py tests/e2e/test_geo_search_workflow.py` 为 **46 passed in 14.06s**；Ruff/mypy（80 个 source files）通过，关键字 GEO Playwright fixture 为 **1 passed in 2.6s**。完整门禁复跑结果见本任务提交记录；仍未访问公网或凭据。
- Task36 最终复审修正：TDD 先把已发布 `source.json` 的 `query_hash` 改写并重算 `search_provenance_sha256`，再经真实 `AnalysisService.create_run()`，红灯为 **1 failed in 17.02s**（未抛 `GeoRepositoryError`）；另一个 Controller 回归先因缺少显式 `search_repository` 依赖红灯。`GeoRepository.read()` 现在对非空 provenance 重读持久化 `SELECTED` snapshot，`ExecutionController` 也通过依赖容器取得同一仓库并在执行、复用/恢复前逐字段验证。修正后两条回归为 **2 passed in 17.20s**；包含 controller、GEO repository/search、RAG、manifest、直接 GSE API、本地 upload 和两条 GEO e2e 的离线集合共 **102 tests collected**，运行至完成且无失败（退出 0）。Ruff 与 mypy（80 个 source files）通过，关键字 GEO Playwright route fixture 为 **1 passed (2.4s)**；不访问公网、真实模型或 Key。
- Task36 最终双重独立审查又发现 API 启动恢复未重读权威搜索快照、删除 provenance 可降级为直接 GSE、另一条真实搜索快照可跨 source 替换，以及 evidence URI 对预签名/fragment 凭据覆盖不足。TDD 红灯分别覆盖启动恢复伪造、缺失/替换 provenance 和 URI 变体；修正后搜索快照以 `source_id` 绑定，发布、读取、导入、AnalysisService、Controller 与启动恢复均失败关闭，直接 GSE/上传仍兼容。合并相关回归为 **187 passed in 67.67s**；Ruff 为 **All checks passed**，mypy 为 **Success: no issues found in 80 source files**。测试只用本地 fixture，`renv/activate.R` 仍未暂存或修改。
- Task36 提交后质量复审补出一个恢复一致性问题：重启时持久化的 `SELECTING` 记录改为 `FAILED` 后仍保留 selection 字段，导致后续读取报 `GEO_SEARCH_STATE_INVALID`；同时补齐依赖覆盖下的搜索仓库绑定，以及 `X-Amz-Security-Token`、`session_token`、`refresh_token` 三类 evidence URI 凭据名。三个红灯场景修复前为 **5 failed, 12 passed**，最小修复后为 **17 passed**；最终受影响合并回归为 **195 passed in 82.33s**，Ruff 与 mypy（80 个 source files）通过。恢复后的记录可跨再次重启读取，覆盖的 `GeoRepository` 使用容器同一权威搜索仓库。

## Task 34–36 整体复盘

- 受控搜索、受控选择和既有下载/映射/分析审批保持三段式：搜索文本、标题和摘要不可信，搜索本身不能创建 import 或 run；只有选中的、所属及 revision 已验证的 GSE 才能进入 source discovery，raw-count 与人工计划审批仍是不可绕过的关口。
- 选择 provenance 由后端快照生成并在 source/run 两端校验 hash，读取、执行、复用和恢复还逐字段重读权威 `SELECTED` snapshot；query、selection revision、accession 或 evidence 被替换并重算自洽 hash 时也不会复用来源或执行。直接 GSE、上传和旧 manifest 保持兼容。
- `DatasetCatalogProvider` 只服务数据目录搜索；`KnowledgeRetriever` 保持独立且当前显式未配置。证据或 manifest 不保存凭据，没有新增统计方法、自动批准、真实账户调用或多 Agent 编排。

## 新会话启动提示词

```text
扩展计划任务 28–38 已完成。下一编号任务为 Task 39，由父会话验收后安排。进入既有 .worktrees/bio-agent-mvp，确认
agent/bio-agent-mvp 分支，按 AGENTS.md 读取设计/计划/进度及 Git 状态。
随后读取 2026-09-08-extensions-design.md 和 2026-09-08-extensions.md。
Task 38 规格和计划为 2026-10-12-literature-rag-design.md / 2026-10-12-literature-ingestion.md。
同时读取 docs/knowledge-ingestion.md 和 docs/research/2026-10-12-docling-experiment.md。
Task 38 已实现知识库/PDF/job/revision、离线 Docling 及受控资源 API，状态止于 PARSED。
只实施 Task 39 检索/API；先制定计划和失败测试，不实现 Task 40 前端集成。
自动模型和 GEO 测试继续用 Mock，不读取真实 Key。真实模型 API/账户联调由用户后续明确配置。
保持明确人工审批和原统计执行边界；不要回改已完成的任务 28–33。
如需继续，先获得用户明确授权再做真实 API/账户联调；保留旧 PR Draft，不推送、不合并、不新建 worktree。
```

## Task 37 模型设置与统一调用

- 已读取权威资料、确认既有 worktree 和 `agent/bio-agent-mvp` / `24374c9`；保留父任务交接规格与进度。`renv/activate.R` 为用户原有空白改动，不恢复、不暂存、不提交；根目录 main 的 `runs/` 未操作。
- 使用 writing-plans 制定单编号任务计划，沿用当前会话执行。模型设置移入“设置 → 模型与 API / Skills / MCP”，保存多个配置、编辑选择与聊天选择独立，对话选择通过既有 PATCH 持久化。异步保存禁重复，凭据成功返回值更新配置状态；失败重读真实配置并提示部分保存风险，不显示伪成功。
- ModelAdapter 统一装配聊天与 Planner，PreparedChat 只在服务端内存持有同一客户端创建的 Planner；上传规划复用该 Planner，GEO READY 按原 turn 的固定 snapshot 在边界重新解析凭据。每次规划构建独立图，共享 checkpoint/执行依赖，客户端/凭据/闭包不进入状态或科研记录。审批恢复沿用保存的计划，不重选模型；旧无 profile API 与默认 readiness 保留。
- 生产适配器补齐受限 `plan_analysis` 工具及选中 dataset ID 上下文；动作仍经强类型和数据集所属校验，不能批准或执行分析。GEO 配置删除/凭据缺失通过 `run.updated` 稳定失败事件显示，禁止回退环境模型。
- TDD：最初后端新增用例为 **1 failed, 6 passed**，发现生产工具目录缺少 plan_analysis；前端为 **1 failed, 3 passed**，复现重复保存没有禁用。随后额外临时移除当轮 Planner 绑定，单条 Ollama 用例稳定红灯 **1 failed, 8 deselected**，表现为环境 Planner 导致 VALIDATION_FAILED；finally 已恢复文件。三个协议均用 Mock、系统凭据库用内存替代，无真实账户调用。
- 验证中间结果：模型/工作台/上传/GEO 定向 **119 passed**；受影响 API+模型+工作台+GEO e2e **171 passed in 128.12s**；最终协议/审批/readiness 聚焦 **107 passed in 42.08s**。Vitest **16 files / 33 passed**；Playwright **5 passed (6.0s)**（含独立设置、对话记忆、删除恢复入口和窄屏）；typecheck/build、全仓 Ruff 与 mypy（80 source files）通过。最终关键用例（增加审批和默认 readiness 断言、失败规划防伪审批）为 **9 passed in 38.68s**；pre-commit 全仓 **8 hooks passed**。`git diff --cached --check` 曾发现计划 EOF 空行，已修复后退出 0。

- Task37 收尾：规划文档已单独提交 `dbf7877`；实现与使用文档另作任务 37 提交。最终没有新增包、数据库重建或迁移、真实 Key/账户调用、push、merge 或 PR。`/ready` 对没有环境 Key 的旧默认模型仍返回 503，而页面配置的三种 Mock 协议可以完成聊天、上传/GEO 规划及审批；系统凭据库与真实 provider 能力仍需用户自行联调。
- 保留 `renv/activate.R` 原有未提交改动，收尾核对 SHA-256 为 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`。提交后 Git 实际状态保留 `M renv/activate.R`；收尾时另出现未跟踪 `docs/research/` 与 `docs/superpowers/specs/2026-10-12-literature-rag-design.md`，属于任务外改动，未读取、修改或暂存。没有下一编号任务授权，停止开发。
- 父会话独立验收（实现提交 `4af770f`）：审阅设置选择/聊天选择分离、ModelAdapter 与 PreparedChat 的 Planner 绑定、上传/GEO snapshot、审批恢复和旧 API/readiness 路径；重跑 `uv run --offline pytest tests/integration/api/test_workbench_analysis.py -q -p no:cacheprovider` 为 **9 passed in 39.16s**，`git show 4af770f --check` 退出 0。默认沙盒首次无法访问 uv 解释器，改用已审批执行后成功；未访问真实模型或读取真实 Key。没有发现阻止进入 RAG 设计阶段的问题。上条“没有下一编号任务授权”描述 Task 37 子会话限定范围；父会话已获用户授权准备后续 RAG，具体设计审批状态以本文件顶部为准。

## Task 38 本地文献导入与结构化解析

- 会话使用既有 `.worktrees/bio-agent-mvp` / `agent/bio-agent-mvp`，起点 `31a8307`。按已批准 RAG 规格编写单任务实施计划；子代理仅做兼容性实验和独立规格/质量审查，没有多 Agent 产品编排。保留用户 `renv/activate.R` 改动，根目录 main 的 runs 未操作，不 push/merge/PR，也不创建下一聊天。
- 新增 SQLite 库/document/job/revision、同库 SHA256 去重、异库隔离、新 revision 重试和先撤销可见性的删除。完整性校验与发布条件在同一事务内，取消/删除/迟到结果不能重新发布；只发布 PARSED，index_revision 始终为空。原文、Docling 原始 JSON、归一化元素、模型/设置快照及 PNG 全部保存哈希；资源 API 每次核验所属关系和哈希。
- 默认安装不引入 Docling。可选 rag extra 固定实测 Docling 2.58.0、core 2.101.1、ibm-models 3.15.0、parse 4.7.3、torch 2.14.1、RapidOCR 3.10.0、onnxruntime 1.31.0；基础新增 psutil 7.1.0。显式 prepare 固定 11 个公开模型文件来源、长度和 SHA256，共 **400,650,044 bytes**，运行时无下载且逐文件核验。实际官方配置下载及完整 bundle 复用校验成功，readiness=true；模型权重仅在 ignored data。
- 单 supervisor 串行执行固定离线 Python worker，不继承模型 Key，不执行文档代码；关闭 remote services/plugins/视觉增强并拒绝 socket 连接。最多 4×10 MiB PDF/批、200 页、600 秒、4 GiB 进程树 RSS、100 MiB 输出；超限/取消杀进程树。重启持久化 INGESTION_INTERRUPTED 并清理失败/取消未发布目录，Windows 文件占用时下次启动重试；删除目录在 worker 退出及启动恢复再次清理。保留原文和 job 审计记录。
- knowledge API 沿用 Host/Origin/CSRF，提供库 CRUD、多文件上传、任务/文献状态、重试/取消/删除、原文/结构/PNG；请求不接受服务器路径。response/readiness/error 均有 OpenAPI 模型。原 HTTPS KnowledgeEvidence 不变，本地独立 local-reference.v1 为后续索引保留 base/document/revision/element/page/hash。
- TDD 首次因 knowledge/service 模块不存在失败；审查发现的 Windows 原文占用、重启目录残留均补失败测试后修复。规格复审通过，质量复审无 P0/P1/P2；唯一 P3 已修复，独立 store 回归 **6 passed in 0.41s**。
- 最终命令 `uv run --offline pytest tests/unit/knowledge tests/unit/retrieval tests/unit/domain/test_runs.py tests/integration/api/test_knowledge.py -q -p no:cacheprovider`：**39 passed in 7.37s**。完整 API 目录单独运行 `uv run --extra rag --offline pytest tests/integration/api -q -p no:cacheprovider`：**87 passed in 152.10s**。全仓 Ruff 通过（旧 pytest 目录 ACL warning），mypy **90 source files** 通过；wheel 构建及 model_catalog.json 包含检查通过。最终暂存检查结果见下条收尾记录。
- 真实 CPU API 验收命令 `uv run --extra rag --offline python scripts/verify_literature_ingestion.py --output data/task38/api-acceptance-final`：3 份自制 PDF 共 4 页全部 PARSED/index_revision=null。digital/scan/cross-page 分别 **13.031/12.532/11.922 秒**，peak RSS **1,141,379,072/1,120,493,568/1,164,365,824 bytes**。核验扫描 OCR、表头/单位/脚注、坐标页码、图片 OCR/裁剪/PNG 和删除后资源不可读。所有样本与 acceptance.json 位于 ignored data，未使用用户 PDF、真实 LLM/Key 或真实 GEO。
- 质量限制与阻塞：无任务 38 阻塞。双栏样本左右行交错，跨页表格保留独立片段，图片 OCR 有空格丢失，图注/脚注可能关联缺失；保留完整原始结构并告警，视觉语义为 not_performed。资源监督为采样限制，非 native-code 操作系统沙盒；仅支持一个后端实例。真实账户调用、生产语料质量和 Task 39 embedding 实验仍未验收。
- 安装/准备/使用见 `docs/knowledge-ingestion.md`，模型许可证/硬件/样本逐项结果见 `docs/research/2026-10-12-docling-experiment.md`。下一任务为 Task 39 检索/API；必须再核验 parse/source/assets，构建完整独立 index revision，再比较当前 parse/deleted 状态事务发布 READY。
- 收尾：26 个任务文件明确暂存后，`uv run --offline pre-commit run --all-files` **8 hooks 全通过**，`git diff --cached --check` 退出 0；未暂存 renv、数据、权重、PDF、.env 或运行产物。默认沙盒写 worktree index.lock 被拒后，使用用户已授权的 Git 提交权限完成暂存。用户文件 `renv/activate.R` SHA256 仍为 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`，留作唯一预期未提交改动。
- 父会话独立验收（2026-10-12，`955a6f0`）：审阅事务发布/取消/删除、受控资源完整性、离线 worker、可选依赖与 API 边界。聚焦集合 `uv run --extra rag --offline pytest tests/unit/knowledge tests/unit/retrieval tests/unit/domain/test_runs.py tests/integration/api/test_knowledge.py -q -p no:cacheprovider` 为 **39 passed in 7.31s**。独立重跑真实 API 脚本，产物在 ignored `data/task38/parent-acceptance-20261012/`：3 份自制 PDF 共 4 页全部 PARSED，digital/scan/cross-page 为 **13.046/12.516/12.312s**，峰值 RSS **1,111,699,456/1,174,261,760/1,174,597,632 bytes**；扫描 OCR、表头单位脚注、图片裁剪及删除失效断言全部通过，退出 0。`git show 955a6f0 --check` 退出 0，用户 renv 哈希未变。接受已明确记录的双栏阅读顺序和跨页表格质量限制，未发现阻止任务 39 的问题；授权进入下一模块，不能宣称完整 RAG 已完成。
