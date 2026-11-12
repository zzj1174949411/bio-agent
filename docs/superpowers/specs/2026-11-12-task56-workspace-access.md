# Task56 本机工作区访问修复（已批准）

本机单用户工具的聊天和资料属于服务连接的本机工作区，浏览器 Cookie 只表示访问会话。换浏览器、清 Cookie、重启后，打开历史聊天即可继续，无需 UUID、开发者工具或迁移命令。本次覆盖 Task56 访问体验修复，不启动59。

正常 API 使用统一 require_local_conversation 检查实际聊天存在；不再以 Cookie hash 校验或写入 conversation_owners。旧表/记录保留给旧版维护工具，升级无数据改写和显式迁移，不向客户端暴露内部凭据。不同数据库仍是不同工作区；本机访问模式不是远程账户认证，不提供账号/云部署。

证据包、来源笔记、知识问答与矩阵仍校验真实 conversation/turn/ask/bundle/source/run 关联和来源撤销。GEO 提供 conversation_id 时必须双向匹配聊天指针和搜索记录，无关独立搜索 Cookie 不能阻断或绕过；未提供聊天时继续执行独立搜索 Cookie 校验。

Host/Origin/Sec-Fetch-Site/CSRF、分析审批和 MCP 工具审批均不变。资源谱系失败不得描述为 Cookie 丢失。前端移除恢复步骤入口，区分连接、资源关联与安全错误，保留草稿；文档优先说明刷新可用，CLI 仅为旧版维护。

验收使用两个独立 TestClient Cookie jar、旧绑定与未绑定聊天、Cookie 缺失/畸形、重启、真实 SQLite/证据链及 Mock 模型；保留跨聊天伪造、来源撤销和请求防护回归。浏览器两 context/清 Cookie 验证注明 HTTP Mock 限制。不得停止用户8000或覆盖共享dist。
