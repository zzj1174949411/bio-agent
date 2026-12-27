# Bio-Agent 服务器生产部署指南（2 vCPU / 8 GB RAM / 40 GB Disk）

本指南用于将 Bio-Agent 以**生产服务器模式**（FastAPI API 网关 + 独立单并发 Compute Worker + 仅内网 Redis）部署到 Linux 云主机（如阿里云 ECS 2C8G 无 GPU 机型），同时保持本地开发模式（`BIOAGENT_DEPLOY_MODE=local`）100% 兼容。

## 1. 架构与资源边界

```text
Browser ──(SSH Tunnel or HTTPS Reverse Proxy 443)──▶ FastAPI API (127.0.0.1:8000, 2 GB limit)
                                                          │
                                                          ├── SQLite WAL (/app/data: auth.sqlite, compute_jobs.sqlite)
                                                          └── Redis Queue (redis:6379, internal network only, NO host port)
                                                                    │
                                                                    ▼
                                                       Separate Worker Process (concurrency=1, 3 GB limit)
                                                                    │
                                                                    ▼
                                                    Shared Artifacts (/app/runs/compute/<job_id>/outputs + manifest.json)
```

- **禁止静默降级**：当 `BIOAGENT_DEPLOY_MODE=server` 时，提交计算任务前强校验 Redis 连通性；若 Redis 不可用直接返回 `503 REDIS_UNAVAILABLE`，绝不退回进程内或 SQLite 执行。
- **2C8G 轻量化边界**：镜像仅包含 FastAPI、RDKit 与核心 R 统计依赖，**不内置重型 PyTorch/CUDA 环境**；LLM 继续调用外部 API。
- **权限与隔离（RBAC）**：
  - `admin`：创建/管理用户与角色、查看审计日志、触发僵死任务恢复、查看所有任务。
  - `researcher`：提交/取消自己的计算任务、共享任务给指定 `viewer`、下载自己的带 SHA-256 校验产物。
  - `viewer`：仅只读查看并下载被显式授权的任务产物，禁止提交或取消任务。

## 2. 端口与防火墙安全策略

| 端口 | 策略 | 说明 |
|---|---|---|
| `22` (SSH) | 仅允许本人固定 IP | 建议使用 SSH 密钥登录并关闭密码登录 |
| `80` (HTTP) | 配置反代时开放 | 自动 301 跳转至 `443` |
| `443` (HTTPS) | 正式公网入口 | Nginx/Caddy 反向代理至 `127.0.0.1:8000` |
| `8000` (API) | **禁止对公网开放** | Compose 仅绑定 `127.0.0.1:8000`，初期通过 SSH 隧道访问 |
| `6379` (Redis) | **仅 Docker 内网** | `docker-compose.server.yml` 不映射宿主机端口 |
| `6333` (Qdrant) | **仅 Docker 内网** | 如启用可选 RAG，严禁暴露公网 |

## 3. 快速部署步骤

1. **在服务器准备 `.env.server`（严禁提交到 Git）**：
   ```bash
   cp .env.server.example .env.server
   chmod 600 .env.server
   # 编辑 .env.server，填入强密码 BIOAGENT_BOOTSTRAP_ADMIN_PASSWORD 与外部 LLM API Key
   ```
2. **（2C8G 推荐）配置 2 GB Swap 防止镜像构建峰值 OOM**：
   ```bash
   sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
   sudo mkswap /swapfile && sudo swapon /swapfile
   ```
3. **构建并启动 API + Worker + Redis**：
   ```bash
   docker compose -f docker-compose.server.yml --env-file .env.server up -d --build
   docker compose -f docker-compose.server.yml ps
   ```
4. **初期通过 SSH 隧道在本机安全访问（无需先开公网 80/443）**：
   ```bash
   ssh -N -L 8000:127.0.0.1:8000 <username>@<server-ip>
   ```
   然后在本机浏览器打开 `http://127.0.0.1:8000/health` 或 `http://127.0.0.1:8000/control-center/#aidd`。

## 4. 端到端上线验收清单

1. **健康检查**：`curl -fsS http://127.0.0.1:8000/health` 返回 `200`。
2. **登录获取会话与 CSRF**：`POST /api/v1/auth/login` 使用初始化管理员登录，保存 cookie 与 `csrf_token`。
3. **提交异步任务并验证独立 Worker 消费**：
   - `POST /api/v1/compute/jobs`（`job_type=aidd_molecule_audit`, `use_demo=true`）返回 `202` 与 `status=QUEUED`。
   - 查看 Worker 日志确认由独立进程消费：`docker compose -f docker-compose.server.yml logs -f worker`。
   - 轮询 `GET /api/v1/compute/jobs/<job_id>` 直至 `status=COMPLETED`，确认 `worker_id` 非空且产物包含 `manifest.json`。
4. **下载并校验 SHA-256**：
   - `GET /api/v1/compute/jobs/<job_id>/artifacts/aidd_audit_report.md`，核对响应头 `X-BioAgent-SHA256` 与本地 `sha256sum` 一致。
5. **审计日志核验**：`GET /api/v1/auth/audit-logs` 可见 `login_success`、`job_submit`、`job_completed`、`artifact_download`。

## 5. 40 GB 磁盘运维监控

定期检查宿主机与 Docker 卷占用，避免构建缓存和历史产物占满 40 GB 系统盘：

```bash
df -h /
docker system df
# 安全清理无用构建缓存（不影响持久化卷 bioagent_data / bioagent_runs）
docker builder prune -f
```
