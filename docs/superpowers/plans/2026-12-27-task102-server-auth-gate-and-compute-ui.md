# Task 102: 服务器模式前端登录鉴权门控 + 异步计算任务队列控制台（Redis → 独立 Worker）

**日期：** 2026-12-27
**分支 / 工作区：** `agent/bio-agent-mvp`（`.worktrees/bio-agent-mvp`）
**定位：** 补齐 Task 101 后端服务器模式与前端界面的最后一公里：在 `BIOAGENT_DEPLOY_MODE=server` 下保护 `/agent/` 与 `/control-center/` 全站入口（登录态 + RBAC + 会话级 CSRF），并在管理中台新增「异步计算队列」控制台，让用户直接在浏览器完成任务提交、观察独立 Worker 消费、取消、分享给 Viewer、下载 SHA-256 校验产物以及管理员用户/审计运维；本地开发模式保持 100% 零侵入兼容。

## 实施清单

- [x] **1. TDD 红灯测试**：扩展 `tests/integration/api/test_server_compute_pipeline.py`（验证 `GET /api/v1/auth/status` 与 server 模式下 `/control-center/aidd/demo` 的 `401/403/201` 门控）；新增 `frontend/src/components/ServerAuthGate.test.tsx` 与 `frontend/src/features/control-center/ComputeJobsCenter.test.tsx`。
- [x] **2. 后端全站服务器模式门控（`src/bioagent/api/auth_routes.py`、`src/bioagent/api/local_access.py`）**：新增公开 `GET /api/v1/auth/status`；在 `LocalAccessMiddleware` 中，当 `deploy_mode == "server"` 且访问受保护工作台/中台路由时，强制校验 `bioagent_session` Cookie、会话级 CSRF 与 `viewer` 只读限制（`local` 模式完全不变）。
- [x] **3. 前端认证与异步计算 API（`frontend/src/api/auth.ts`、`frontend/src/api/compute.ts`、`frontend/src/api/client.ts`）**：封装登录/登出/状态查询、用户与审计接口、异步任务提交/查询/取消/分享/恢复/SHA-256 产物链接，并在 `ApiClient` 支持 `setCsrfToken` 与会话状态联动。
- [x] **4. 服务器模式登录门控与异步队列控制台（`ServerAuthGate.tsx`、`ComputeJobsCenter.tsx`、`Dashboard.tsx`、`App.tsx`）**：统一暖白+青绿登录界面与顶栏角色徽章/登出按钮；在 `/control-center/#compute` 交付异步任务提交表单、实时轮询队列列表（含 `worker_id` 标识）、取消/分享/SHA-256 产物下载以及管理员运维（用户管理、僵死任务恢复、审计日志）。
- [x] **5. 全量验证、提交与推送**：运行后端 pytest + Ruff + mypy 与前端全量 Vitest + `tsc --noEmit` + Vite 构建，更新 `docs/progress/current-state.md`，提交 Task 102 并推送至 `origin/agent/bio-agent-mvp` 供阿里云 ECS 一键 `git pull` 更新。
