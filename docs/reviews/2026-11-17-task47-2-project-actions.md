# Task47.2 项目内建聊与回收站永久删除

用户2026-11-17明确反馈覆盖旧只恢复限制；起点7dc8b35，agent/bio-agent-mvp既有worktree。范围为项目…菜单内建聊、设置数据管理回收站永久删除，不扩科研/模型能力。

## 实现与取舍

项目菜单新建聊天固定使用该行project.id，成功更新active project/list/selected，折叠与草稿及navigation.current防迟到保护保留。顶部快捷入口仍可用。菜单内表单沿用Panel锁与错误反馈。

POST /api/v1/workbench/projects/{id}/purge及/conversations/{id}/purge，JSON confirmation=permanent_delete，204成功；非回收站409 PURGE_REQUIRES_TRASH，active仍409 DELETE_ACTIVE_TURN，已永久删除404。数据库BEGIN IMMEDIATE重新检查状态并按依赖顺序删除events/messages/turns/owners/conversations，项目最后删除；不需要迁移/新字段。恢复与永久删除跨连接只有一方成功。只删除工作台记录，独立科研记录/产物/文献和其他数据库不清理；界面明确说明该边界，不声称安全擦除磁盘或全部关联内容。

回收站每项支持恢复与永久删除，只有trash显示删除入口，二次确认可取消/Esc，失败保持确认和提示，提交锁防重复，成功立即移除本地项并递增catalogRevision，项目清除子聊天。窄屏动作换行，不暴露UUID。不提供批量清空。所有实际删除测试仅使用临时SQLite或浏览器Mock，没有操作用户项目。

## 红绿与验证

- 2个Store回归因缺purge失败；1个项目菜单回归因缺目标项目内建聊失败；1个DataManagement回归因缺永久删除失败，修复后全部通过。初次basetemp父目录缺失为环境错误，创建ignored任务目录后重跑取得真实红灯；测试QUEUED→COMPLETED初写不合法，改为经RUNNING再取得缺功能红灯。
- Store另验父子/兄弟隔离、消息/事件/owner/FK/重启、active拒绝、restore/purge跨SQLite连接竞态。API测试确认字段、非回收站拒绝、CSRF/Origin、永久删除后restore/messages404。
- 以git archive HEAD生成ignored data/task47-2/isolated，叠加本任务13源码文件；共享App剥离Task62 thinking改动，client剥离其6个live方法，其他文件沿用HEAD。复用现有node_modules junction，无依赖安装或新worktree。Python PYTHONPATH/MYPYPATH指向隔离src。
- 工作台unit+API+owner集合：103 passed/17.59s；命令使用uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline pytest及本任务basetemp。Windows TestClient需要授权沙箱外运行。
- Ruff指定4份Python文件通过；隔离mypy全src135文件通过。
- 隔离frontend完整Vitest：42文件135 passed/76.61s；typecheck与Vite build通过，输出data/task47-2/dist。首次共享typecheck遇Task62 thinking在途类型错误，未改对方代码，隔离后通过。
- 隔离4177端口Chrome/Mock全套：53 passed/5 skipped/49.7s；原真实hybrid/knowledge/wiki与public matrix证据2尺寸开关未启用。新增项目内建聊在A选中时绑定B、B自动展开、chat取消/永久删除、项目级联删除及1280/390无横溢出通过。截图在data/task47-2/isolated/screenshots/project-menu-{1280,390}.png和trash-confirm-{1280,390}.png，四图已目视。没有真实模型/R调用。

## 并发与交付

用户明确授权向其他聊天协调；Task62确认不写App/client且让出索引，GEO已通知避开共享边界。保留Task62 App思考配置两处、client六live方法与其全部其他在途文件，GEO文件/用户renv也保留。本任务App/client从已验证隔离副本写入索引，工作区不回滚对方内容；其余文件按精确列表暂存。pre-commit --files模式不会stash未暂存内容，所有适用门禁正常运行；commit单命令空hooksPath仅避免自动stash竞态，不跳过已运行门禁。没有修改仓库hooks配置。

精确18文件：frontend/src/App.tsx、api/client.ts、agent-shell.css、SidebarNavigation.test.tsx、features/projects/ProjectSidebar.tsx/test、DataManagement.tsx/test、e2e/project-actions.spec.ts；src/bioagent/workbench/store.py、api/workbench_routes.py；tests/unit/workbench/test_sidebar_lifecycle.py、integration/api/test_workbench.py；本review、current-state、sidebar-management、原MVP计划、单任务47.2计划。

产物data/task47-2/dist，基线7dc8b35+仅本修复，未混入62/GEO在途实现。index.html SHA256=525462BF8D76AEC23009B560862226F3962B8987AF221113EBA2D4C2883653AE；agent/index.html SHA256=35747824D869E534861924179634E322CF218D9BC0583D639E2F555C35625EA6。需要后续统一发布；本聊天未更新8000/用户SQLite/共享dist。renv SHA256=A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A保持。最终门禁与提交结果以收尾输出及Git为准；无push/merge。

收尾门禁：精确18文件cached diff退出0；pre-commit --files适用5项Passed、3项无适用文件Skipped，未stash其他聊天改动。提交后实际commit/status见Git，工作区继续保留并发Task62/GEO与原renv。
