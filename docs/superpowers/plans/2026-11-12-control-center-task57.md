# Task57 中台总览与任务中心实施计划

> **面向 AI 代理的工作者：** 使用 executing-plans 内联执行本任务；不派子代理、不新建聊天。使用复选框跟踪步骤。

**目标：** 在现有工作台查看本机 Bio-Agent 和 RAG 当前任务，保留真实状态、证据等级和观测限制。

**架构：** 固定本地适配器读取现有领域服务，FastAPI 返回只读快照，React 独立页面串行轮询。原索引/SQLite 为持久来源，不建立第二份执行状态。

**技术栈：** Python 3.12/uv、FastAPI/Pydantic、React/TypeScript、pytest、Vitest、Playwright。

## 文件与职责

- 创建 `src/bioagent/control_center/__init__.py`、`models.py`、`service.py`：摘要契约与纯状态聚合。
- 创建 `src/bioagent/api/control_center_routes.py`：组合已有 run 证据列表和 RAG 元数据适配器。
- 修改 `src/bioagent/api/app.py`、`local_access.py`：注册路由并纳入本机请求边界。
- 修改 `src/bioagent/knowledge/store.py`：有界只读当前 job 元数据查询，不读原文。
- 创建 `tests/unit/control_center/test_service.py`、`tests/integration/api/test_control_center.py`：状态、故障、真实存储与本机安全回归。
- 创建 `frontend/src/api/controlCenter.ts`、`frontend/src/features/control-center/ControlCenter.tsx`、`ControlCenter.test.tsx`、`control-center.css`：类型、页面、样式与组件验收。
- 修改 `frontend/src/api/client.ts`、`frontend/src/App.tsx`、`frontend/src/features/projects/ProjectSidebar.tsx`，新增入口测试于 `frontend/src/App.test.tsx`。
- 创建 `frontend/e2e/control-center.spec.ts`：宽/窄屏与断线浏览器用例。
- 创建 `docs/control-center.md`、`docs/reviews/2026-11-12-task57-control-center.md`，更新本计划和 `docs/progress/current-state.md`。

## 步骤

- [x] **1. 写后端失败测试并执行。**

核心断言：

```python
def test_parsed_waits_for_index_and_invalid_completed_is_unknown():
    assert normalize_status("rag", "PARSED", "SOURCE_RECORD") == "WAITING"
    assert normalize_status("bioagent", "COMPLETED", "INVALID") == "UNKNOWN"
    assert normalize_status("bioagent", "COMPLETED", "VERIFIED") == "SUCCEEDED"
```

补充来源失败不影响另一来源、只允许固定错误码、500 条上限与截断、同时间稳定排序。API 用临时 Settings 与真实 KnowledgeStore 建库/import_pdf（不启动 worker），断言当前 job、删除后消失、重启持久；run 只写合成索引，不执行 R。恶意 Host/Origin 返回403；接口没有客户端过滤参数，筛选在前端进行。

```powershell
uv run --offline pytest tests/unit/control_center tests/integration/api/test_control_center.py -q -p no:cacheprovider
```

预期缺少 control_center 模块/404，记录真实红灯。

- [x] **2. 实现只读聚合与路由，运行后端定向绿灯。**

`normalize_status(source_id, raw_status, evidence_status)` 按规格表映射。`build_snapshot(readers)` 对每个固定来源分别读，捕获存储/校验异常后返回 UNAVAILABLE 与固定问题码，不返回异常字符串。摘要 Pydantic 使用 extra=forbid。API reader 将已有 `list_runs(deps)` 的验证结果转成 TaskSummary；RAG reader调用新的 `monitor_jobs(limit=501)`，只联结有效当前 revision。两个适配器不调用任何执行函数。

```python
@router.get("/snapshot", response_model=ControlSnapshot)
def snapshot(deps: Deps) -> ControlSnapshot:
    return build_snapshot({"bioagent": lambda: read_runs(deps), "rag": lambda: read_rag(deps)})
```

运行步骤1命令，预期全部通过。坏 run 仍以 UNKNOWN 和问题计数出现；RAG PARSED 不伪造 READY。

- [x] **3. 写前端失败测试并执行。**

Mock 仅 HTTP/ApiClient：显示运行任务、筛选、零结果、UNKNOWN、来源不可用、刷新失败保留历史快照并标识断线；卸载/迟到请求不覆盖页面，App侧栏入口可打开和关闭。

```powershell
npm --prefix frontend test -- --run src/features/control-center/ControlCenter.test.tsx src/App.test.tsx
```

预期组件不存在或入口缺失，记录真实红灯。

- [x] **4. 实现页面、类型和入口，运行前端绿灯。**

ApiClient 使用既有 request() 调用 `/control-center/snapshot`；页面用5秒串行setTimeout，cleanup停止轮询，手动刷新在进行中禁用。使用来源和状态筛选、语义化列表与详情；上次快照只保留内存，断线显著提示，空/失败/部分结果分开。来源和状态文案本地映射，不把元数据作为 HTML。入口与设置/知识库互斥，聊天组件保留挂载。

运行步骤3命令，预期全部通过。

- [x] **5. 规定门禁与浏览器验收。**

```powershell
uv run --offline pytest tests/unit/control_center tests/integration/api/test_control_center.py tests/unit/storage/test_runs.py tests/integration/api/test_runs.py tests/unit/knowledge/test_store.py tests/integration/api/test_workbench_static.py tests/integration/api/test_model_profiles.py -q -p no:cacheprovider
uv run --offline ruff check src/bioagent/control_center src/bioagent/api/control_center_routes.py src/bioagent/api/app.py src/bioagent/api/local_access.py src/bioagent/knowledge/store.py tests/unit/control_center tests/integration/api/test_control_center.py
uv run --offline mypy src/bioagent
npm --prefix frontend test -- --run
npm --prefix frontend run typecheck
npm --prefix frontend run build
npm --prefix frontend exec -- playwright test e2e/control-center.spec.ts
```

浏览器采用隔离Vite和Mock HTTP fixture，不接触用户8000；1280/390px分别验证任务可读、长ID不撑页面、详情/筛选、断线提示。浏览器证据不能替代真实存储/API验收。不跑R/付费模型/模型下载。

- [x] **6. 文档、进度、精确暂存与提交。**

记录功能红绿、门禁真实结果、覆盖限制、精确文件与下一Task58。每个新文档检查占位符、状态映射一致性、规格覆盖与数据边界。仅暂存上方本任务文件，保留renv与根data/runs。

```powershell
git diff --check -- src/bioagent/control_center src/bioagent/api frontend/src frontend/e2e/control-center.spec.ts docs/control-center.md docs/reviews/2026-11-12-task57-control-center.md docs/superpowers/specs/2026-11-12-research-control-center-design.md docs/superpowers/plans/2026-11-12-control-center-task57.md docs/progress/current-state.md
git diff --cached --check
git commit -m "feat(任务57): 添加科研中台总览与只读任务中心"
git status --short --branch
```

pre-commit对精确暂存文件运行，所有适用检查必须通过。Task57结束后停止，不在本聊天混入Task58。

## 执行环境与并发收尾

UV_CACHE_DIR使用项目内`data/task57/uv-cache`；pytest显式`--basetemp=data/task57/pytest-final-02`，避开沙箱临时目录ACL。Windows TestClient socketpair需经批准在沙箱外执行。Vitest使用项目内TEMP/TMP，避免跨工具调用临时路径失效。浏览器命令在frontend目录执行`npm exec -- playwright test e2e/control-center.spec.ts`。

用户与统筹已协调会话归属隔离聊天停写并让出Git索引。其未提交修改不属于本任务；精确暂存后导出索引快照，在该快照的frontend目录复跑全量测试/typecheck/build，避免把另一任务正在开发的测试纳入Task57提交验收。快照只含已跟踪文件与Task57暂存内容，node_modules使用现有依赖目录链接，不安装或升级依赖。

收尾结果：Python69通过/1权限跳过；Ruff和mypy125源文件通过；独立索引前端快照29文件71通过，typecheck/build通过；浏览器2通过；23文件pre-commit适用5项通过、3项无适用文件跳过。精确提交与最终未提交状态以Git为准，详见Task57验证记录。
