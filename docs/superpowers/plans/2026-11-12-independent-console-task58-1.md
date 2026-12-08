# Task58.1 独立大屏与三应用入口实施计划

> 使用writing-plans组织，executing-plans内联执行；本任务不调度子代理/新聊天。

**目标：** 交付独立数字大屏、Agent和知识库三页面入口与可配置双向跳转。

**架构：** Vite多页入口隔离挂载，沿用FastAPI只读中台API与原业务API。中台无Agent项目/聊天初始化。

**技术栈：** 既有React/TypeScript/Vite8、CSS/SVG、Vitest/Playwright、FastAPI静态资源。

## 文件

- 新建`frontend/src/apps/links.ts`、`links.test.ts`：部署链接与API地址校验。
- 新建`frontend/src/apps/control/main.tsx`、`Dashboard.tsx`、`dashboard.css`、`Dashboard.test.tsx`：独立大屏。
- 新建`frontend/src/apps/knowledge/main.tsx`、`KnowledgePortal.tsx`、`portal.css`、`KnowledgePortal.test.tsx`：独立知识库壳。
- 新建`frontend/agent/index.html`、`frontend/knowledge/index.html`、`frontend/control-center/index.html`，修改`frontend/index.html`、`vite.config.ts`：四HTML/三应用入口。
- 修改`frontend/src/App.tsx`、`App.test.tsx`、`features/projects/ProjectSidebar.tsx`、`features/knowledge/KnowledgeManager.tsx`（可选关闭按钮文案）、`features/control-center/ControlCenter.tsx`（导出TaskMonitor供独立中台复用）、`styles.css`（侧栏链接样式）。不改client.ts、owner或聊天执行组件。
- 修改`frontend/e2e`中旧根路径导航用例；新建`independent-console.spec.ts`，旧中台用例直接进入中台；原知识库用例直接进入独立知识库。
- 修改`src/bioagent/api/app.py`（仅FrontendStaticFiles深链回退）与`tests/integration/api/test_workbench_static.py`，更新`docs/control-center.md`、`docs/progress/current-state.md`；新增本规格/计划及`docs/reviews/2026-11-12-task58-1-independent-console.md`。
- 更新`README.md`和`docs/getting-started.md`的应用入口说明；owner-session.spec.ts属于Task56提交，不混本任务。

## 步骤

- [x] 1. 编写并运行链接/大屏/知识库/App导航失败测试。

```tsx
render(<Dashboard api={api} />);
expect(await screen.findByRole('link',{name:'进入 Bio-Agent'})).toHaveAttribute('href','/agent/');
expect(api.bootstrap).not.toHaveBeenCalled();
```

验证API单来源失败时未知数不显示零；Agent页面只有跳转链接，没有内嵌中台标题。

`npm --prefix frontend test -- --run src/apps src/App.test.tsx`预期新模块缺失/旧内嵌入口测试失败。

- [x] 2. 实现三个入口、可配置链接与大屏；组件测试绿灯。

```typescript
export const appLinks = applicationLinks(import.meta.env);
```

三个HTML各引用自身main；Agent main仍挂载App；root/control-center引用control main；knowledge引用knowledge main。配置支持安全http(s)/绝对路径，非法值回退默认。数据来自`controlSnapshot()`与`controlKnowledge(new URLSearchParams({limit:'5'}))`，不生成假历史和token。

- [x] 3. 更新旧e2e所属URL，并验证静态多页路由。

Agent用例改为`/agent/`；知识库/文章/Wiki用例进入`/knowledge/`；中台用例进入`/control-center/`。新增1280/390与1920大屏截图、双向往返/刷新/无Agent初始化测试。FastAPI静态fixture用不同HTML内容验证三个路径不会错回同一Agent壳。

- [x] 4. 完整门禁。

```powershell
npm --prefix frontend test -- --run
npm --prefix frontend run typecheck
npm --prefix frontend run build
uv run --offline pytest tests/integration/api/test_workbench_static.py tests/unit/control_center tests/integration/api/test_control_center.py tests/integration/api/test_control_center_knowledge.py -q -p no:cacheprovider --basetemp=data/task58-1/final
uv run --offline ruff check tests/integration/api/test_workbench_static.py
uv run --offline mypy src/bioagent
```

frontend运行Playwright独立入口/中台/知识库运营/工作台/文章/凭据回归用例。核对生产dist/index.html、agent/index.html、knowledge/index.html、control-center/index.html存在且三应用脚本不同。检查1920/1280/390截图、真实图表分母、断线/未知、无横向溢出。

- [x] 5. 更新进度与57/58/58.1复盘，精确暂存和pre-commit，`git diff --cached --check`后提交`feat(任务58.1): 拆分独立科研大屏与三应用入口`。保留用户/并行任务改动，不重启8000、不push/merge，下一59评测另行实施。

最终门禁：前端91通过/typecheck；Python35通过/Ruff/mypy129；完整浏览器31通过/5真实环境跳过。统筹Task56已提交8f573be并交出独占窗口后，本任务最终生产构建通过，四HTML/三应用脚本分别输出，产物hash与提交结果见review/Git。
