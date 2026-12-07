# Task91 Docker 容器化一键部署、作品集 README 架构文档与 Task89–91 整体复盘

**目标：**
1. **生产级多阶段 Docker 容器配置（`Dockerfile` + `.dockerignore` + `docker-compose.yml`）**：
   - `Dockerfile`：采用 Node 22 前端构建阶段 + Python 3.12 / `uv` / R 运行时阶段，打包 `src/`、`r/`、`skills/`、`tool_specs/` 与构建好的 `frontend/dist`，创建非 root 用户运行，暴露 `8000` 端口并配置 `/health` 容器健康检查；
   - `.dockerignore`：严格排除 `.env`、`.git`、`.venv`、`data/`、`runs/`、`*.sqlite*`、`frontend/node_modules`、`screenshots/` 等敏感与本地大体积文件；
   - `docker-compose.yml`：宿主机端口严格绑定 `127.0.0.1:8000:8000`（符合 `SECURITY.md` 单用户本机安全边界），默认挂载 `/app/data` 与 `/app/runs` 持久卷，设置 `BIOAGENT_SKILL_ROOT=/app/skills` 直接启用 AIDD Skill，并通过 `profiles: ["rag"]` 提供可选 Qdrant 向量库服务。
2. **面向招聘方与开源展示的 `README.md` 升级**：
   - 更新 Mermaid 系统架构图（覆盖 5 类组学 + AIDD 分子审计 Skill + 私有 RAG/MCP + 四维量化 Benchmark + 中台联动）；
   - 完整呈现已实测验证的 **Task 89 26/26 离线量化 Benchmark 报表**、**Task 90 AIDD 分子 QC/AD/PAINS 审计算子与 Skill 用法** 以及 **Docker / 本地一键启动步骤**；
   - 严格标注每一项指标与部署配置的 **Evidence Boundary（证据边界）**（例如明确声明本机未安装 Docker daemon，容器配置通过确定性契约测试核验，尚未执行本机 `docker build`）。
3. **完成 Task 89–91 三任务整体复盘并同步推送至 GitHub 远端**。

## 步骤与复选框

- [x] 1. 在 `tests/unit/test_container_deployment_contract.py` 编写 Dockerfile、`.dockerignore`、`docker-compose.yml` 与作品集 `README.md` 契约测试，运行确认红灯。
- [x] 2. 新增 `Dockerfile`、`.dockerignore`、`docker-compose.yml` 并升级 `README.md`。
- [x] 3. 运行受影响 pytest、全仓 Ruff、mypy 及 pre-commit 校验，确认全部绿灯。
- [x] 4. 更新本计划与 `docs/progress/current-state.md`（含 Task89–91 三任务整体复盘），精确暂存提交 Task91 并推送 `agent/bio-agent-mvp` 至 GitHub。
