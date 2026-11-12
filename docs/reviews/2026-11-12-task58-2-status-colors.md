# Task58.2 状态语义颜色验收

2026-11-12，用户截图显示独立中台“失败”与“已完成”均绿色。分支 `agent/bio-agent-mvp`，既有 worktree，起点 `6d09eef`；统筹短文档窗口提交 `a51dc7e` 后恢复本任务。只修本次 UI 反馈，不启动 Task59。

## 原因与实现

大屏 `.operations-wall .control-badge` 的优先级覆盖旧 `.control-badge.failed`。此外，图表按数组下标取色，状态顺序/缺失会改变颜色；近期任务把失败与待核验合并为琥珀色，资料列表状态统一绿色。

共享 `status-colors.css` 以 `data-status` 生成文字、底色和图表标记变量：完成/READY 绿，失败红，运行/解析/索引蓝，等待/待索引/待核验琥珀，准备/排队紫，取消灰。任务徽标、近期状态、资料徽标、条形图/环形图/图例均使用该映射。保留文字，不以颜色替代状态含义；原状态、API、审批和资料版本规则不变。

## 红绿与检查

- 实现前 `npm exec -- playwright test status-colors.spec.ts --workers=2`：6 failed。1280/390px 的任务与资料失败标签均实测为绿色；近期失败为琥珀色。加强红色判别阈值后再次 6 failed，确认失败来自状态颜色而非缺失选择器。
- 修复后四文件 Playwright（`status-colors`、`independent-console`、`control-center`、`control-knowledge`）：**14 passed / 7.6s**，无跳过。覆盖三应用入口、离线快照、筛选/分页、实际 CSS 颜色、条形/环形/图例一致性，以及刷新后重排和缺失状态。
- 最终仅调整 fixture 的刷新集合一致性和截图滚动位置，再运行 `status-colors.spec.ts`：**6 passed / 5.3s**。检查两宽度所有任务/资料状态与近期五状态文字的实际前景/实色背景，对比度均 ≥4.5:1；窄屏无页面横向溢出。
- `npm --prefix frontend test -- --run`：**34 文件 / 91 passed / 8.62s**。TEMP/TMP 指向 ignored `data/task58-2/tmp`。
- `npm --prefix frontend run typecheck` 与最终 `npm --prefix frontend run build`：退出 0。无后端改动，本任务不重复统计/模型/Python 功能回归。
- 浏览器继承环境提示 `NO_COLOR` 被 `FORCE_COLOR` 覆盖，未影响测试；Git 既有 `.pytest-reg-final30` ACL 警告及 LF/CRLF 提示保留。

截图在 ignored `data/task58-2/screenshots/tasks-1280.png`、`tasks-390.png`；均已目视检查。合成 fixture 只用于测试，不作为真实项目资产。

## 本机现场

统筹释放 dist/Git 窗口后，最终构建由当前 FastAPI 静态服务直接提供，无需重启 PID33244。全新无 Cookie 的 headless Chrome 只读打开 `http://127.0.0.1:8000/control-center/`，点击任务监控并检查真实 7 条记录：

- 失败：文字 `rgb(255, 179, 189)`，底色 `rgb(70, 31, 48)`。
- 已完成：文字 `rgb(139, 225, 205)`，底色 `rgb(25, 68, 62)`。
- `/`、`/agent/`、`/knowledge/`、`/control-center/` 均 HTTP200，页面运行错误为空。
- 真实截图 `data/task58-2/screenshots/production-tasks-1600.png` 已查看，失败和完成在同屏清晰区分。

生产中台脚本 `main-DqriE28L.js`、样式 `main-DcyuBBaN.css`；Agent/知识库脚本仍为 `agent-Cgeonh8b.js`、`knowledge-CfYyOFVi.js`。现场只读，不发聊天消息、不执行模型/解析/统计，不改变用户运行数据。Task56 的聊天访问验收结论由统筹单独记录，不归入本任务。

## 提交边界

精确文件：Dashboard.tsx/dashboard.css、ControlCenter.tsx/control-center.css、KnowledgeOperations.tsx/knowledge-operations.css、status-colors.css、e2e/status-colors.spec.ts，以及本 review、58.2 计划、control-center 指南、current-state，共 12 份。生产 dist 和截图不提交。

保留用户 `renv/activate.R` SHA256 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`。精确12文件pre-commit退出0：冲突/大小写/大文件/私钥四项通过，Ruff/YAML/TOML/JSON无适用文件跳过。cached diff 与提交结果以本地 Git 为准；不 push/merge。完成后向统筹释放文件/Git/dist 窗口，下一 Task59 仍未开始。
