# Task63.1 移除环境模型目录入口

用户明确要求移除 `Environment / deepseek` 和 `Environment / ollama`。停止虚拟型号与连接注入，重启不再生成，旧虚拟ID不能再用于新请求。正常连接、共享Key、已启用型号、历史快照及默认环境运行配置保留；不修改env文件或科研数据。

- [x] 先运行失败回归：有环境配置也只列持久目录，旧虚拟ID不可调用，正常连接/共享凭据与历史快照跨重启保持。
- [x] 移除后端虚拟注入；三端共用目录，已删除选择沿用明确重新选择提示，不静默换型号。
- [x] 模型/中台/API回归、Ruff、mypy及前端现有缺失选择检查；更新指南/进度并精确提交。
- [x] 检查无活跃任务、只读备份，重启后通过实际API/页面验证仅保留用户的连接与型号，无真实生成调用。

验收命令：`uv run --offline pytest tests/unit/models tests/unit/control_center tests/integration/api/test_model_profiles.py tests/integration/api/test_model_connections.py tests/integration/api/test_evaluation_center_api.py tests/integration/api/test_live_evaluation_api.py tests/integration/api/test_control_center.py tests/integration/api/test_control_center_knowledge.py -q -p no:cacheprovider`；`uv run --offline ruff check src tests`；`uv run --offline mypy src`；前端既有Composer/目录测试；精确文件pre-commit与cached diff检查。真实模型调用使用Mock。
