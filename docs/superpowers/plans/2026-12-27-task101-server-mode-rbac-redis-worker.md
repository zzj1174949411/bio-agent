# Task 101: Bio-Agent 生产部署升级（服务器模式、RBAC 与数据隔离、Redis 异步队列与独立 Worker 进程）

**日期：** 2026-12-27
**分支 / 工作区：** `agent/bio-agent-mvp`（`.worktrees/bio-agent-mvp`）
**定位：** 独立的生产部署升级任务（保持原始 MVP 本地模式 100% 向后兼容），面向 2 核 8GB / 40GB 磁盘 / 无 GPU 的阿里云 ECS 服务器与目标岗位 JD「任务提交 → 文件暂存 → 消息入队 → Worker 执行 → 状态查询与结果下载、用户鉴权与 RBAC、Docker 封装部署」要求。

## 架构硬约束（用户审查确认）

1. **队列禁止静默降级**：`BIOAGENT_DEPLOY_MODE=local` 保留既有本地行为；`BIOAGENT_DEPLOY_MODE=server` 强制依赖 Redis + 独立 Worker，Redis 不可用时直接返回 `503 REDIS_UNAVAILABLE`，严禁静默退回 SQLite 或进程内执行；任务状态与元数据持久化在 SQLite，不依赖 Redis 单独保存。
2. **2C8G 轻量化资源约束**：API（FastAPI）与单并发 Worker（`BIOAGENT_WORKER_CONCURRENCY=1`）分离部署；保持精简 `Dockerfile`（不塞入重型 PyTorch/CUDA 依赖，LLM 继续走外部 API）。
3. **完整 RBAC、数据隔离与操作审计**：实现 `admin` / `researcher` / `viewer` 三角色、scrypt 密码哈希、HttpOnly 会话 + CSRF 保护、跨用户任务与产物隔离、Viewer 显式授权共享及持久化审计日志。

## 实施清单

- [x] **1. 依赖与 TDD 红灯测试**：通过 `uv add redis` 引入轻量 Redis 客户端；先编写失败测试 `tests/unit/test_auth_rbac.py`、`tests/integration/api/test_server_compute_pipeline.py` 与 `tests/unit/test_container_deployment_contract.py` 生产 Compose 契约用例并确认红灯。
- [x] **2. 配置与服务器模式访问边界（`src/bioagent/config.py`、`src/bioagent/api/local_access.py`）**：新增 `deploy_mode`（`local`/`server`）、`allowed_hosts`、`redis_url`、`worker_concurrency`、`cookie_secure`、`trust_proxy_headers`、`bootstrap_admin_*`；在 `server` 模式下放行配置的 `allowed_hosts` 并校验反向代理头与会话鉴权。
- [x] **3. 认证、RBAC、数据隔离与操作审计（`src/bioagent/auth/store.py`、`src/bioagent/api/auth_routes.py`）**：实现 `users` / `sessions` / `audit_events` 持久化表、scrypt 哈希、登录/登出/当前用户/管理员用户管理/审计日志查询路由，以及 `admin`/`researcher`/`viewer` 权限依赖。
- [x] **4. 持久化计算任务存储、Fail-Fast Redis 队列、独立 Worker 与 Compute API（`src/bioagent/compute/`、`src/bioagent/api/compute_routes.py`、`src/bioagent/api/app.py`）**：实现任务提交（文件暂存 + 入队）、状态查询、取消、僵死任务恢复、Viewer 授权共享、带 SHA-256 校验头的产物下载，以及独立进程入口 `python -m bioagent.compute.worker`。
- [x] **5. 生产 Docker Compose 与阿里云部署文档（`docker-compose.server.yml`、`.env.server.example`、`docs/server-deployment.md`）**：编排 `api` + `worker` + 仅内网 `redis`（`8000` 仅绑 `127.0.0.1` 供 SSH 隧道或反代，绝不暴露 `6379`/`6333`），编写 2C8G 部署与磁盘监控手册。
- [x] **6. 全量验证与提交**：运行新增及回归测试（含 `test_auth_rbac.py`、`test_server_compute_pipeline.py`、`test_container_deployment_contract.py`、`test_aidd_api.py`、`test_aidd_qc.py`、`test_structure_3d.py`）、`ruff check`、`mypy --no-incremental` 与 `git diff --cached --check`，更新 `docs/progress/current-state.md` 并提交 Task 101。
