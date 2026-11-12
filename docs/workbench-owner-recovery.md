# 聊天访问授权恢复

工作台采用本机浏览器凭据保护聊天中的文献证据等资源。正常重开浏览器时，凭据会保留；进入聊天会把有效凭据续期一年，旧临时 Cookie 也会升级，已有凭据不会旋转。

主动清除 Cookie、无痕窗口结束、换浏览器、换浏览器配置或凭据过期，仍可能导致旧聊天不可访问。`409 CONVERSATION_OWNER_CONFLICT` 或资源请求的 `403` 表示授权校验失败；重复发送或更换模型不能解决。遇到一般 403 时，也应先检查是否使用本机允许的地址与同源页面。

## 用户操作

1. 在当前浏览器新建一个聊天，不需要发送消息或调用模型。刷新后确认它的受保护资源可读、没有授权错误。
2. 记录要恢复的旧聊天 UUID（目标），以及这个当前可访问的新聊天 UUID（来源）。UUID 可从浏览器开发者工具 Network 中 `/workbench/conversations/<UUID>/…` 请求读取；不要复制 Cookie、token 或 hash。
3. 请有本机数据库访问权限的操作者确认你对该旧聊天的授权，执行下方单聊天恢复。页面不会自动认领旧聊天。
4. 恢复后在同一浏览器刷新目标聊天并核验历史、证据和文件。发送消息会正常使用所选模型；恢复操作本身不会调用模型或执行分析。

## 本机操作者

先确认数据库路径是当前服务使用的 `BIOAGENT_WORKBENCH_DB` / `Settings.workbench_db`，默认 `data/workbench.sqlite`；从服务的实际工作目录解析，不能把根仓库与 worktree 的数据库混淆。仅在用户明确授权的单个目标聊天上执行。建议在无进行中任务时操作，必要时由服务操作者安排维护窗口。

在服务使用的 worktree 中执行以下 PowerShell 命令，并替换三个占位值：

```powershell
uv --cache-dir data/task54-planning/uv-cache run --no-sync --offline python -m bioagent.workbench.owner_recovery --database "实际数据库绝对路径" --target "目标旧聊天UUID" --source "当前浏览器已核验可访问的新聊天UUID" --backup-dir "data/task56/owner-recovery"
```

工具会要求在本机交互输入目标聊天的完整 UUID，作为本次授权确认。工具无法代替操作者核验来源聊天确实在当前浏览器可访问；仅知道 UUID 不构成浏览器授权，HTTP API 仍拒绝跨 owner 请求。

确认后先通过 SQLite backup API 创建独立完整备份，再在事务内以 compare-and-swap 校验原目标与来源归属均未变化，只更新目标的一行 `conversation_owners`。目标/来源缺失、相同、已同属或并发变化时拒绝执行。它不扫描其他聊天，不修改消息、文件、运行记录或科研审批，不接收/输出原始凭据或 hash，也不会连接模型。备份包含私人聊天数据，请保存在本机 ignored data 内，不提交 Git。

如果工具失败，先核对路径和两条聊天身份。不要批量更新归属、删除归属表或把 API 的 403/409 改成放行。备份不是自动回滚入口；如需恢复整个数据库，须另行明确授权并由操作者安排停服与数据核验。
