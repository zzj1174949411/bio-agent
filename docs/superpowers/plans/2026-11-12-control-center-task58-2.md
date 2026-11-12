# Task58.2 中台状态颜色修复

用户反馈任务列表“失败”和“已完成”同为绿色。本任务为 58.1 的体验修复，不启动 Task59。

根因：大屏 `.operations-wall .control-badge` 覆盖状态规则；图表按数组位置取色；近期任务将失败与未知混用，运营资料没有状态配色。

设计：状态是配色唯一依据。完成/READY 绿色，失败红色，运行/解析/索引蓝色，等待/待核验琥珀色，排队/准备紫色，取消灰色。文字标签保留；浅色与深色背景分别保证可读性。共享 CSS 状态变量同时驱动徽标、条形图、环形图及图例，避免数据顺序影响颜色。

文件范围：`frontend/src/features/control-center/status-colors.css`、`ControlCenter.tsx`、`control-center.css`、`KnowledgeOperations.tsx`、`knowledge-operations.css`、`frontend/src/apps/control/Dashboard.tsx`、`dashboard.css`、`frontend/e2e/status-colors.spec.ts`，本计划、进度、验收记录及中台指南。不改 API/后端/会话规则。

- [x] 先写浏览器失败测试：任务失败/完成颜色不同、状态文字对比度 ≥4.5；全局图表和近期记录一致；资料状态区分。1280/390px 验证。
- [x] 实现共享状态配色，移除统一绿色覆盖和按位置取色。测试刷新后重排/缺失状态仍保持配色。
- [x] `npm --prefix frontend test -- --run` 与 `npm --prefix frontend run typecheck`；frontend 下 `npm exec -- playwright test status-colors.spec.ts independent-console.spec.ts control-center.spec.ts control-knowledge.spec.ts --workers=2`。检查截图、窄屏无横向溢出。
- [x] 与统筹协调独占生产构建/Git 窗口，`npm --prefix frontend run build`，更新指南/进度/验收。精确暂存，`uv run --offline pre-commit run --files <任务文件>` 和 `git diff --cached --check`，提交 `fix(任务58.2): 统一中台状态语义颜色`。

使用合成 HTTP fixture，无真实模型调用。保留原 renv 修改；不 push/merge，用户服务若需重启由统筹协调。

最终验证：前端91 passed/typecheck/build；浏览器14 passed，最终颜色集合6 passed；真实8000页面失败红/完成绿、四入口200，无需重启。精确12文件pre-commit四项通过、四项无适用文件跳过；cached检查与本地提交以Git为准。
