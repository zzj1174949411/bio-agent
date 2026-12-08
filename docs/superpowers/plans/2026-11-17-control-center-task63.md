# Task63 服务连接与模型目录实现计划

用户已批准此结构；当前会话内按一个编号任务实现，使用writing-plans、TDD和executing-plans流程。保留现有worktree、renv、62及GEO补修，不派子代理、不重复设计确认。

**目标：** 一份API连接/Key可管理多个型号，统一发现/调用和三应用选择，旧profile与历史快照兼容。
**架构：** 新连接表和发现缓存复用workbench SQLite；profile引用连接但保持原UUID。凭据只在连接层解析，统一客户端按协议调用。
**技术栈：** Python/Pydantic/SQLite/httpx/FastAPI、React/TypeScript、pytest/Vitest/Playwright。

## 文件与顺序

- 新增models/connections.py：连接记录、事务CRUD、旧配置迁移、共享凭据与目录缓存；新增models/discovery.py：有界统一模型列表HTTP。
- 修改models/profiles.py/store.py：connection_id/元数据、旧API兼容、按连接启用型号、路由快照隔离。统一adapters.py保持调用入口。
- 新增api/connection_routes.py；model_routes.py或app.py接入路由和固定错误码，使用既有依赖/CSRF。
- 前端api/modelConnections.ts、client/types；新增ConnectionEditor与ConnectionManager，ModelCenter接入，ModelSettings/App兼容入口及Composer实际型号显示。
- 对应unit/models、integration/api、组件与e2e测试；docs/model-directory.md、本计划/规格/review/current-state。

- [x] 先写迁移、同连接多型号共享/轮换Key、型号删除不清连接Key、连接删除依赖、固定快照路由拒绝的失败测试；`uv run --offline pytest tests/unit/models/test_model_connections.py -q`确认红灯。
- [x] 实现连接表/迁移与profile引用，保留UUID/revision和旧接口；相同URL不自动合并，事务/修订与幂等型号启用通过上述测试。
- [x] 先写Mock HTTP模型发现测试（OpenAI/DeepSeek/Ollama、401/404/重定向/超量/重复项/缺能力/迟到）；实现统一发现缓存，不调用生成接口。
- [x] 先写API失败测试，再实现连接CRUD/凭据/发现/启用型号接口，沿用Host/Origin/CSRF；运行integration/api/test_model_connections.py。
- [x] 先写组件行为测试，完成连接编辑/型号目录/手工兜底/错误重试与修订草稿；三应用型号显示，验证无自动探测和共享目录同步。
- [x] 运行模型/中台/评测/API、必要工作台/Ask/Wiki回归，前端全量/typecheck、隔离build、宽窄屏及完整浏览器，Ruff/mypy；无真实供应商生成请求。
- [x] 更新指南/进度/review，精确暂存63文件、pre-commit/cached检查、独立63提交，原renv哈希复核；交接统一部署，保持活跃任务。

主要断言示例：
```python
connection = store.connections.create(label='gateway', provider='openai_compatible', base_url='https://fixture.invalid/v1')
connection = store.connections.set_credential(connection.id, SecretStr('synthetic-test-value'), expected_revision=connection.revision)
a = store.add_model(connection.id, 'model-a', expected_revision=connection.revision)
b = store.add_model(connection.id, 'model-b', expected_revision=connection.revision)
assert store.request_config(a.id)[1] == store.request_config(b.id)[1]
store.delete(a.id, expected_revision=a.revision)
assert store.request_config(b.id)[1] is not None
```

验收命令：`uv run --offline pytest tests/unit/models tests/unit/control_center tests/integration/api/test_model_profiles.py tests/integration/api/test_model_connections.py -q -p no:cacheprovider`；`uv run --offline ruff check src tests`、`uv run --offline mypy src`；`npm --prefix frontend run test -- --run`、`npm --prefix frontend run typecheck`、`npm --prefix frontend run build -- --outDir ../data/task63/dist`；既有独立Playwright配置运行新增model-connections及完整e2e。所有退出码和实际失败/通过记录如实保留。

- [x] 用户明确选择结束fe3...当前等待并保留历史后，通过现有取消API处理，再确认无活跃任务、备份10库48表/旧dist、发布schema2及13产物；原profile字段/Key引用和其他46表保全，生产宽窄屏只读界面验收完成。见63 review及ignored data/task63/live证据。
