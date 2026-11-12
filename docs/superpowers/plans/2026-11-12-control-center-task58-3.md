# Task58.3 浅色中台实施计划

> 使用 writing-plans 组织；内联完成，不新建聊天或派子代理。

**目标：** 按用户选择改为清晰浅色控制台，提高字号、对比度和明细扫描效率。

**架构：** 保持现有独立 React 页面与只读 API；替换 scoped CSS 和少量展示文案。遵循[58.3设计](../specs/2026-11-12-control-center-readability-design.md)。

**技术栈：** 既有 React/TypeScript/CSS、Vitest/Playwright，无新依赖。

## 文件

- `frontend/src/apps/control/Dashboard.tsx`：简化展示文案、移除装饰性指标序号，保留数据/交互。
- `frontend/src/apps/control/dashboard.css`：整体浅色布局、字号/对比度、任务/知识运营 scoped 样式与响应式。
- `frontend/src/features/control-center/status-colors.css`：去除中台深色专用覆盖，使用浅底语义配色。
- `frontend/e2e/console-readability.spec.ts`：宽窄屏实际字号/颜色/列表宽度/键盘焦点及截图。
- 本规格、本计划、`docs/reviews/2026-11-12-task58-3-console-readability.md`、`docs/control-center.md`、`docs/progress/current-state.md`。

## 步骤

- [x] 先运行 `npm exec -- playwright test console-readability.spec.ts --workers=2`，确认浅底/字号/列表填充的功能红灯。
- [x] 实现浅灰底白卡蓝主色、易读文本和紧凑明细；保留语义状态和三应用跳转。
- [x] 前端 `npm --prefix frontend test -- --run`、`npm --prefix frontend run typecheck`；浏览器 `npm exec -- playwright test console-readability.spec.ts status-colors.spec.ts independent-console.spec.ts control-center.spec.ts control-knowledge.spec.ts --workers=2`。检查1920/1280/390截图。
- [x] 统筹授予窗口后更新进度与指南，生产构建与只读验证8000实际页面。精确暂存本任务文件、pre-commit、`git diff --cached --check`、提交 `style(任务58.3): 提升独立中台布局与可读性`。

并行 Task47.1 持有 Agent 文件/当前进度/Git 窗口，本任务实现期间不碰其文件、索引、`frontend/dist` 或8000。构建可先独立输出 ignored 目录；真实模型/运行数据不参与验收，保留原renv修改。

隔离验收：从e59c29c导出frontend，覆盖本任务3实现文件，node_modules junction复用既有依赖；91测试/typecheck/build均通过，20项浏览器回归通过。共享工作区首轮typecheck因并行侧栏在途字段/测试类型失败，未改对方文件。

最终由统筹授予短窗口，采用上述隔离生产构建而不编入47.1在途代码。只发布中台两HTML和新main JS/CSS，公共文件hash一致、Agent/KB保留；8000四入口200、浅底/红绿/列表宽度实测正确，无需重启。完整结果见58.3 review。
