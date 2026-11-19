# Task47.5 对话式GEO选择与已知数据上下文

用户提供真实失败对话，要求直接从消息/文件进入分析，并明确目标为可扩展的全领域生信平台。本次用户新优先级覆盖原下一Task65；只完成本编号故障闭环和平台扩展设计输入，不把多分析工具实现混入补修。

- [x] 用原句复现中文相邻GSE丢失，先写失败测试；同时测当前列表数字选择、来源文件/样本进入模型以及跨chat隔离。
- [x] 可靠识别中文边界，当前显式编号仍高于历史；多编号/模型不匹配只澄清，不猜测。
- [x] 当前已绑定列表的数字/明确序号可由确定性代码选择，沿用搜索revision/provenance与metadata-only来源发现；不另要求抄GSE。不从无关/他人/浏览器私有搜索取编号。
- [x] 模型看见当前来源文件名/类型/证据/样本字段、明确遗漏与状态，所有参考有界并与额度计量共用；候选列表提供完整紧凑序号索引，避免长摘要挤掉编号。
- [x] 用户直接提及当前数据集/文件的后续问答不要求重复转贴；仍以原始count校验、已注册执行工具和最终分析审批为准。不自动执行模型产生的任意代码。
- [x] 复核现有上传→对话→计划路径，记录真实可用边界；编写全领域能力注册/执行路线图，明确“规划/接入/可执行/已验收”，不伪称全部已支持。
- [x] Python/前端/Mock浏览器与静态检查、原始失败记录；更新进度并精确独立提交。无活跃/备份后发布，原聊天/数据不删除、不取消任务。

初始验收：uv run pytest tests/unit/workbench/test_geo_conversation.py tests/unit/workbench/test_geo_context.py tests/unit/geo/test_geo_service.py tests/unit/workbench/test_context_meter.py；扩大workbench/geo相关API与上传规划回归，Ruff/mypy，前端typecheck/单元/浏览器；外部模型使用Mock。

补充：完整API暴露WAITING_USER/主输入框TURN_BUSY问题，纳入同一故障链修复；普通responses可携带dataset_ids，工具审批不可混入附件。真实失败与最终结果见[复核记录](../../reviews/2026-11-19-task47-5-conversational-geo.md)。

完成：679038f，最终后端分组231+10 passed，前端163 passed，完整浏览器63 passed/5原skip后新增定向2 passed；Ruff/mypy/typecheck/build与精确pre-commit/cached diff通过。本机发布launcher51520/server40896，13静态文件HTTP/hash核验、原chat计量200，10库51表上线前后内容摘要完全相同。
