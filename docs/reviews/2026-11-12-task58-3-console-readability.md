# Task58.3 浅色中台验收

用户反馈“有点看不清”，并明确选择浅灰背景、白卡、蓝主色。分支 `agent/bio-agent-mvp`、既有 `.worktrees/bio-agent-mvp`，起点 `e59c29c`。本次只改善独立中台呈现，不启动59，不新增API/功能数据或改变三应用边界。

## 设计依据与实现

参考[Ant Design对比原则](https://ant.design/docs/spec/contrast/)建立标题/数值/正文层次，参考[Grafana仪表板实践](https://grafana.com/docs/grafana/latest/visualizations/dashboards/build-dashboards/best-practices/)按总览→明细组织信息并保持状态颜色稳定。不是产品或组件库迁移，没有新增依赖。

页面改为 `#f4f6fa` 底/白色表面，`#172b4d` 正文、`#526174` 辅助文本和蓝色导航。去除网格、渐变发光、指标装饰序号与重复英文小标题；主标题24px/总览28px，指标34px，正文与操作14–15px，说明/日期/脚注至少12px。58.2状态沿用浅底语义配色；图表与图例同源，失败红、完成绿。

总览为指标/应用入口/图表近期记录/来源四组，1920三列、1280两列、390单列。任务明细无详情时填满可用宽度，改为状态来源+ID+更新时间的紧凑记录；选中后仍有详情面板。知识运营同样取消空右栏，输入、文献状态和错误更清楚。全部覆盖在 `.operations-wall` 内，不影响Agent侧栏/知识库独立应用；保留5秒只读刷新、未知值、离线快照、审批与来源校验。

## 红绿验证

- 新 `console-readability.spec.ts` 实现前 **6 failed**：1920/1280任务列表只占容器约60%；浅底检查失败；390筛选标签仅13px。失败来自当前呈现，不是缺失文件/选择器。
- 修复后自身组件3文件 **13 passed / 2.11s**。
- 中台五文件浏览器（可读性、语义状态、独立入口、任务监控、知识运营）**20 passed / 9.5s**。无跳过。覆盖1920/1280/390的纯浅底、代表性正文/说明/时间/脚注的字号与实际背景对比度≥4.5:1、键盘聚焦、无横向溢出、明细填充与选中详情；回归状态全枚举、图表重排、筛选分页/断线和应用入口。
- 最终仅在键盘焦点断言后移开截图焦点框，重新执行可读性集合 **6 passed / 5.3s**；最终截图再次目视检查。
- 共享全仓typecheck首轮遇到并行Task47.1的 `ProjectSidebar` deleted字段/测试ByRoleOptions.exact在途错误，本任务未修改这些文件。该命令失败如实保留，不宣称共享检查通过。
- 隔离检查：`git archive e59c29c frontend` 到 ignored `data/task58-3/verify-01`，只覆盖本任务Dashboard.tsx/dashboard.css/status-colors.css，通过junction复用既有node_modules，无安装/下载。全量 **34文件 / 91 passed / 6.54s**；typecheck与独立生产build退出0。该构建未覆盖共享frontend/dist。

截图 `data/task58-3/screenshots/overview-{1920,1280,390}.png`、`overview-lower-*`、`tasks-*`、`knowledge-*`已目视。计数来自合成HTTP fixture，不代表用户真实资产。测试工具有继承NO_COLOR/FORCE_COLOR提示；既有Git ACL/换行提示不在本次修改。

## 协调与提交

Task47.1由另一聊天持有App/ProjectSidebar/client/types/全局侧栏CSS与后端生命周期、进度/Git/部署窗口。本任务只修改3份中台实现文件、1份新浏览器用例，以及本规格/计划/review/指南/进度，共9文件；不混入侧栏实现。

统筹确认47.1在安全点停写后授予短窗口。以已验收隔离生产构建为来源，对比公共脚本/样式SHA256相同后，仅复制`index.html`、`control-center/index.html`及`assets/main-AhcfFA7-.js`、`assets/main-MiGZ6HQJ.css`。未在包含47.1在途代码的共享frontend构建，不覆盖Agent/KB或公共文件，不重启PID33244。

真实8000新Chrome上下文只读验收：四入口HTTP200；页面背景`rgb(244,246,250)`，失败文字`rgb(172,36,60)`/底`rgb(252,232,236)`，完成文字`rgb(23,100,78)`/底`rgb(227,243,237)`；无详情时任务列表1678px/容器1680px，页面错误为空。真实截图`production-overview-1920.png`与`production-tasks-1920.png`已查看。

精确9文件运行pre-commit/cached检查，最终结果与本地提交号以Git为准。保留renv原SHA256 `A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A`及47.1全部在途内容；收尾立即释放窗口。

不修改用户renv、凭据或运行数据，不调用真实模型/解析/统计，不push/merge，不自行重启8000。Task59评测仍留在下一独立任务。
