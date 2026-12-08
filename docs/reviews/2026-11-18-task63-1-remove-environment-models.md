# Task63.1 验证记录

用户明确移除两个Environment入口。根因：它们不在持久配置表，而是每次list/get时由环境配置注入，故界面只读且无法删除。移除型号/连接的生成与解析路径；不依赖前端过滤，不修改env、普通连接、共享凭据、默认环境执行路径或历史快照。无schema迁移。

## 红绿与回归

- 新契约测试首先4失败/8.35s：连接/型号列表实际仍多出两个环境入口。
- 最终模型单元、中台单元、型号/连接/评测/中台API组合126 passed/13.52s。覆盖有环境Key仍不注入，两个旧ID不能调用/添加隐藏型号，普通连接3型号共用Key跨重开保持，旧turn快照保持，分页不计虚拟记录；所有模型请求Mock。
- `uv run --offline ruff check src tests`最终通过；初轮测试函数名E501已修正。`uv run --offline mypy src`通过141文件。
- 全前端44文件155 passed/23.25s。共享树包含另一聊天47.3的3个新增回归；其文件完全排除本提交。原Composer已有缺失型号提示，本次未改前端源码/构建。未重复执行无关统计或真实模型。
- 最终精确文件pre-commit与`git diff --cached --check`通过；不使用自动stash，避免触及其他聊天未提交源码和原renv修改。

## 本机发布

只读确认无活跃任务后，在线SQLite backup备份10库51表，再次检查无活跃后仅重启本应用。旧uvicorn16896/launcher50632停止，新uvicorn41636/launcher62264启动。所有51表的行数/逐行摘要保持，包括model_profiles/model_connections及Key引用；没有读取或输出原始Key。

health、Agent、中台、知识库及两目录接口共6项200。两个旧环境连接的catalog GET404。实际只保留正常deepseek连接与deepseek-v4-pro、deepseek-flash、deepseek-v4-flash三个原型号，公开字段/凭据状态保持。PowerShell基线会重写ISO时间表示，比较前按日期值统一，并用数据库原表摘要复核。

全新headless Chrome只读访问实际中台1280/390两尺寸，已目视截图：1连接/3型号、凭据已配置、没有Environment入口和横向溢出。路由拦截所有非GET/HEAD、非白名单API和外部请求；写请求0/外部请求0，无bootstrap/discover/probe/聊天/评测生成。没有操作用户登录浏览器或自动替换聊天选择。

首次进程身份保护因uvicorn.exe路径与预期短命令不匹配而停止，未杀进程；核对完整路径后执行。启动初始化期间首次HTTP/页面探测连接拒绝，等待实际startup complete后重跑成功。API基线初轮仅日期表示差异，修正比较方式后通过，未修改生产数据来迁就检查。

备份、guard.py、before/after.json、endpoint-evidence.json、headless-ui-evidence.json、宽窄屏截图和启动日志均在ignored `data/task63-1/live`，不提交。原renv SHA256为A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A，保持原值。原47.3在途源码/plan/review及screenshots保留。生产dist完全未动；Git/progress窗口释放后由其聊天独立发布状态修复。
