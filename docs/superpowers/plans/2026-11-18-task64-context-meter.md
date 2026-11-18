# Task64 统一聊天上下文与额度圆环

用户已批准开始实施，承接同编号设计阶段。本任务交付统一请求构建、明确估算、模型容量与额度圆环；自动摘要/长期事实仍按后续独立编号实施。原renv与screenshots保持。

- [x] 先运行失败测试：完整历史超过20条、system/工具/GEO计入同一请求、未知容量/切换型号、超预算不调用模型、API无凭据/网络副作用。
- [x] 统一ContextBuilder生成可哈希请求与公开计量，发送使用同一内容；每次工具续轮重算，持久context.updated事件只含安全计量。
- [x] 历史读取有明确上限且不静默截断；型号容量优先明确目录声明/官方固定能力，标注来源与核对日期；未知保持未知。无匹配tokenizer时使用明确命名的保守UTF-8估算与协议余量，不冒充实测。
- [x] 实现只读语义的POST计量预览（草稿不存库），沿用本地会话/CSRF保护；不创建模型/访问Key。超过有效预算阻止供应商请求，80%只提示待压缩，不假称自动摘要已启用。
- [x] 前端圆环/详情显示应用预算、模型窗口、输出预留、来源分布和估算依据；草稿去抖、路由/事件刷新、迟到结果保护、失败/未知状态可重试，不阻断正常输入。
- [x] Python定向单元/API192通过、前端161/最终定向21通过、typecheck/隔离release-dist13文件、宽窄屏Mock与完整63通过5skip、Ruff/mypy143通过；适用pre-commit/cached门禁在提交前执行，原始失败记录在review。
- [x] 更新方案状态/计划/进度，24文件独立提交a44113e并完成适用pre-commit/cached检查。临近再次无活跃/备份后发布8000，新launcher17460/server65324，13静态HTTP哈希一致、原51表摘要全部保持、原chat计量API200；未取消任务或调用真实模型/R分析。

验收命令：uv run pytest tests/unit/workbench tests/integration/api/test_workbench.py tests/integration/api/test_context_meter.py；uv run ruff check src tests；uv run mypy src；frontend目录npm test -- --run、npm run typecheck、npm run build（隔离outDir）、npx playwright test e2e/context-meter.spec.ts。均使用本地缓存/Mock，不运行R或收费模型。
