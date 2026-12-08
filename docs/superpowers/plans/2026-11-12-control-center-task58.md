# Task58 知识库运营视图实施计划

> **面向AI代理的工作者：** 使用executing-plans内联执行，不创建聊天/子代理，每次只完成本编号任务。

**目标：** 从中台可靠查看知识库资料、解析/索引状态、来源与版本，定位失败资料。

**架构：** 在既有KnowledgeStore事务中查询元数据，独立API提供一致的汇总/分页快照；React页签展示并通过受控PDF接口打开原文。不读取解析正文，不触发处理任务。

**技术栈：** Python3.12/uv、SQLite、FastAPI/Pydantic、React/TypeScript、pytest、Vitest、Playwright。

## 文件职责

- 新建`src/bioagent/control_center/knowledge_models.py`：库/文献/解析与索引元数据契约。
- 新建`src/bioagent/control_center/knowledge.py`：同一事务汇总、绑定参数筛选/分页、登记关系与错误脱敏。
- 新建`src/bioagent/api/control_center_knowledge_routes.py`：参数验证、固定503，注册至既有`control_center_routes.py`，不改app.py。
- 新建`tests/unit/control_center/test_knowledge.py`、`tests/integration/api/test_control_center_knowledge.py`：真实SQLite与TestClient验收。
- 新建`frontend/src/api/controlKnowledge.ts`、`frontend/src/features/control-center/KnowledgeOperations.tsx`、`KnowledgeOperations.test.tsx`、`knowledge-operations.css`。
- 修改`frontend/src/api/client.ts`（新增方法）、`frontend/src/features/control-center/ControlCenter.tsx`（页签），修改`ControlCenter.test.tsx`（页签验收）。
- 新建`frontend/e2e/control-knowledge.spec.ts`；更新`docs/control-center.md`、`docs/progress/current-state.md`、本计划；新建`docs/reviews/2026-11-12-task58-knowledge-operations.md`。

## 步骤与验收

- [x] **1. 后端红灯。** 先编写测试并运行：

```python
def test_monitor_api_has_no_side_effects(client):
    response = client.get('/api/v1/control-center/knowledge')
    assert response.status_code == 200
    assert response.json()['scope_total'] == 0
```

另用真实临时KnowledgeStore与IndexCatalog写合成目录记录，验证汇总/删除/跨库/SQL子串/分页、重建失败与旧活动索引并存、缺失/损坏索引登记和错误脱敏。禁止调用store.document()/parsed()/原文文件读取，确保元数据列表不受损坏解析文件影响。

```powershell
uv run --offline pytest tests/unit/control_center/test_knowledge.py tests/integration/api/test_control_center_knowledge.py -q -p no:cacheprovider --basetemp=data/task58/red
```

预期接口404及模块缺失。使用项目UV缓存；TestClient按既有已验证方式在获准本机socket权限下运行。

- [x] **2. 后端实现与绿灯。**

`KnowledgeOperations.snapshot(base_id=None, status=None, text='', failed_only=False, limit=25, offset=0)`建立只读CTE，汇总和分页均限定未删除库/文献；`safe_error`只发布固定允许代码。索引JSON经IndexJob校验，损坏保留文献并标记INDEX_JOB_INVALID。

```python
@router.get('/knowledge', response_model=KnowledgeSnapshot)
def snapshot(
    deps: Deps, response: Response, base_id: UUID4 | None = None,
    status: DocumentStatus | None = None, text: Annotated[str, Query(max_length=200)] = '',
    failed_only: bool = False, limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
) -> KnowledgeSnapshot:
    response.headers['Cache-Control'] = 'no-store'
    return KnowledgeOperations(deps.knowledge_service.store).snapshot(
        base_id=str(base_id) if base_id else None, status=status, text=text,
        failed_only=failed_only, limit=limit, offset=offset,
    )
```

实际函数为规格中全部显式Query参数，不接收代码/路径/URL。存储异常转固定503，删除库404。重复步骤1命令，预期全通过。

- [x] **3. 前端红灯。**

```tsx
test('knowledge operations opens from control center', async () => {
  fireEvent.click(screen.getByRole('tab', { name: '知识库运营' }));
  expect(await screen.findByRole('heading', { name: '知识库运营' })).toBeTruthy();
});
```

组件测试以Mock API验证筛选/翻页参数、旧响应忽略、断线移除详情/原文、删除选中项与文件名转义。

```powershell
npm --prefix frontend test -- --run src/features/control-center
```

预期KnowledgeOperations不存在/页签缺失。

- [x] **4. 前端实现与绿灯。**

客户端方法用URLSearchParams构造参数，支持AbortSignal；资料列表每次仅展示当前分页，快照与筛选一致。Effect依赖筛选/分页，cleanup abort并以alive标记忽略迟到请求；刷新串行，失败清详情与原文入口。

```typescript
controlKnowledge(query: URLSearchParams, signal?: AbortSignal): Promise<KnowledgeSnapshot> {
  return this.request(`/control-center/knowledge?${query}`, { signal });
}
```

重复步骤3命令，预期全通过。

- [x] **5. 完整定向门禁和浏览器。**

```powershell
uv run --offline pytest tests/unit/control_center tests/integration/api/test_control_center.py tests/integration/api/test_control_center_knowledge.py tests/unit/knowledge/test_store.py tests/unit/knowledge/test_articles.py tests/integration/api/test_knowledge_articles.py -q -p no:cacheprovider --basetemp=data/task58/final
uv run --offline ruff check src/bioagent/control_center src/bioagent/api/control_center_routes.py src/bioagent/api/control_center_knowledge_routes.py tests/unit/control_center tests/integration/api/test_control_center_knowledge.py
uv run --offline mypy src/bioagent
npm --prefix frontend test -- --run
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

在frontend运行`npm exec -- playwright test e2e/control-center.spec.ts e2e/control-knowledge.spec.ts`。Mock HTTP宽窄屏验证库/状态/失败筛选、详情版本/原文路径、断线隐藏链接、无横向溢出与截图目视检查；不能替代真实SQLite/API验收。不下载模型，不联网执行模型/统计。

- [x] **6. 文档与独立提交。**

记录真实红绿/门禁、已知边界和精确文件；修改计划复选框与进度，下一Task59。仅按上方清单精确暂存，排除已有会话隔离与renv；必要时导出索引快照复验前端。执行精确pre-commit和`git diff --cached --check`，提交`feat(任务58): 添加知识库运营与资料版本视图`，确认`git status --short --branch`。

设计自检：仅运营元数据，无重复执行逻辑；计数与分页口径分开；READY不当作本轮完整性/科学正确证明；版本与撤销边界沿用原系统。当前批准范围内无需重复申请实现权限。

执行收尾：最终Python集合66 passed/15.08s，无跳过/警告；Ruff通过，mypy129源文件通过；前端31文件85 passed，typecheck/build通过；Task57/58浏览器4 passed。执行中暂停配合凭据修复08ccf43/验收47cae12部署，其后恢复且无其他在途写入。精确pre-commit/cached检查和提交结果以Git及验收记录为准。
