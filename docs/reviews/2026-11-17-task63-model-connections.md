# Task63 配置层拆分验证

用户明确批准服务连接+型号目录。当前agent/bio-agent-mvp worktree，起点e70e63d；统筹先完成GEO d5d6267及a7d66ed静态发布后释放共享窗口。本任务保留这两提交、62与47.2，不混改GEO恢复逻辑，只将ChatWorkspace给Composer的profile映射改为保留真实型号信息。

## 行为与取舍

连接保存地址/协议/凭据，profile引用connection_id保存型号及参数，沿用统一ModelAdapter而不按公司增加调用类。一次Key可启用多个型号，按型号独立计价/选择；禁用型号不删Key，删除空连接才清Key。旧CRUD兼容，Agent旧设置可复用连接；三应用/用量选择明确显示连接+实际型号。原单profile删除清Key的测试契约随授权结构调整，新增连接删除与共享Key保留测试覆盖。

schema1→2及新增model_connections/model_catalog/model_connection_version在事务迁移，旧profile原字段/UUID/revision/凭据引用保留，各自建连接，不猜相同URL就是同一账号。迁移不接触Keyring，失败整体回滚，重启幂等。环境连接只读、原profile ID稳定，可附加其他型号。旧版本会拒绝schema2，降级需使用升级前备份及相应数据恢复方案，不能只复制旧代码。

统一元数据发现支持DeepSeek/OpenAI兼容models与Ollama tags；自动推断可手动修正，不宣称原生Anthropic/Gemini全部适配。10秒/1MiB/1000项，不跟随重定向，不自动调用生成；列表失败保留已有型号，手动添加复用连接。已声明元数据才显示能力，未知不当支持，不放宽62评测限制。型号启用幂等，长ID完整发送，仅默认显示名截至80字符。

Key仅系统凭据库。连接路由/Key解析事务一致，跨实例编辑不能穿过读取窗口；固定快照的地址/协议变化时先拒绝再读Key。目录迟到响应按连接revision拒绝。外部目录刷新保留编辑草稿与原修订；创建成功后凭据失败选中已创建连接重试，Key输入立即清空。价格/旧账和运行快照不改写。

## 红绿与证据

- 迁移/连接共享4例先因缺connection_id/connections失败，后通过；目录9例先因模块缺失失败，再通过。新API先404，接入后暴露CSRF未纳入前缀的真实失败，补local_access保护后通过；非法URL先抛ValueError后改固定422。
- 配置页4例先缺客户端方法失败，再通过；Agent复用连接/实际型号显示先失败→通过。新增草稿原revision、长型号、schema升级、跨实例路由/Key原子读取均先失败后修复。迁移失败回滚有显式测试。
- 最终相关Python集合124 passed / 12.67s，mypy141通过。模型、连接、发现、用量/价格/评测和API均在集合内；原工作台/分析/Ask/Wiki/knowledge组合253 passed / 140.10s。
- 前端全量44文件152 passed / 6.49s；typecheck及隔离build通过。首轮全前端150通过1旧计价locator重复，按计价选择框作用域修正后全量通过。
- 浏览器62项，最终57 passed / 25.3s、5原环境跳过。新宽窄屏一次配置Key/两个型号、跨Agent/RAG同步、草稿/选择保持、连接路由变化让Wiki预检失效、禁用一个保留另一个、无额外Key/无自动probe/build通过。首轮56通过1旧布局fixture计数竞态：运行结果卡也用.message，定位后限定60条持久聊天消息，独立3通过再全量通过；未改变生产聊天逻辑。
- Ruff最终通过结果收尾记录；完整自动验收使用Mock供应商HTTP，无真实模型生成、R或GEO操作。

隔离构建data/task63/dist，13产物，control-center HTML SHA256 4EEDB6E7378FC9BE9F6B37A6721E9E3615CA52FCD6BF8C1DFDE4FCB6A8653654；含GEO当前关联恢复，宽窄屏截图data/task63/screenshots已目视。未覆盖共享dist或重启53764/28836。

只读SQLite备份后在data/task63/migration-rehearsal.sqlite演练：现场1条持久profile原字段全保留，Keyring读写0，15张其他表内容不变，schema2且新增三表，二次打开全指纹一致；结果在migration-rehearsal.json。没有在生产路径实例化新Store或修改用户库。原renv SHA256保持A36F28F84219B6B9A89C4E5EB365A0F44D2F01F4FB9CFEDB0940D1CC7D09103A。

## 提交与发布

只精确暂存本任务文件，不包含原renv、截图/数据、Key。pre-commit --files与cached检查收尾后独立63提交，不push/merge。现场另有新WAITING_USER fe3...，未沿用上次取消许可，不提前重启。统筹完成备份及明确等待处理决定后再上线，检查旧profile仅新增connection_id、schema升级以及聊天/价格/usage逐行保留，补记最终现场证据。

收尾门禁：Ruff src/tests通过，mypy141通过，TypeScript通过；精确39文件cached check退出0，pre-commit --files适用5项通过、3项无适用跳过。提交仅单命令空hooksPath避免自动stash用户renv/并行产物，所有适用门禁已显式执行，不改仓库hooks设置。

## 最终发布与实际页面验收

实现已02fe98b独立提交。用户随后明确选择「结束这轮等待并上线，保留历史消息」，仅授权fe3a7374-847f-4264-a4db-2a318da2a154这一WAITING_USER且无run_id轮次；统筹使用现有cancel API处理，保留历史后重新确认无其他活跃任务，备份10库48表及旧dist，再停止旧实例并启动uvicorn65252/8000。

真实迁移schema1→2、原持久profile1条的旧字段与凭据引用全部保留，新增model_connections/model_catalog/model_connection_version；其他46张原表保全。before-ending-wait/before/after/after-confirmed、ended-wait、migration-verification及备份在ignored data/task63/live，未将合法迁移误当成整库字节不变。独立复跑新连接/发现/API18 passed/7.28s，生产13文件对build-manifest逐项匹配，control HTML仍为上段4EED...3654；health、Agent、知识库、中台、connections、profiles、usage、live jobs共8项200。

GUI浏览器因Chrome关闭/应用内连接不可用未完成，未反复要求用户提供权限。当前任务改用现有Playwright+全新headless Chrome读取实际生产#models，1280及390均验证3连接（持久deepseek及2环境）、原deepseek-v4-flash/凭据已配状态、获取可用型号/手动型号/已启用1型号入口，主容器无横向溢出。脚本只允许本机静态及白名单API GET/HEAD，拦截所有写请求、外部网络、bootstrap/discover/probe；最终writes=[]/unexpected=[]，没有生成或远程型号请求，没有新增/编辑/删除现场连接及Key。真实界面截图production-connections-1280/390、production-models-1280/390已目视，headless-ui-evidence.json及ui-check.mjs记录完整操作，全部位于ignored live目录。

本次上线及只读验收不代表已验证所有供应商实际模型能力；已保存账号的型号列表由用户主动获取，自动化路径用Mock验证。原renv哈希保持、原未跟踪screenshots保留，最终仅提交本任务部署文档，不push/merge、不继续下一任务。
