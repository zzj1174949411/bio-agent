# Task80.3 先检查输入并给出建议

用户确认同时覆盖纯文字的生信讨论、方案评估、结果解释以及按目标检索数据和准备方案。先检查、检索并提出方案，执行统计前由用户确认。研究目标、数据含义、分组及方法有影响结论的歧义时询问用户。

本任务覆盖聊天能力说明和附件检查，沿用已有存储与审批流程。文件名及表头不决定是否接收。文本表按内容识别分隔符，gzip 有界解压。无法解析的内容保存检查结论并给出具体后续建议。当前聊天可读取最近上传文件的有界检查上下文。科学数据类型与比较仍在执行前验证。格式尚无法读取时如实报告并询问用途与来源。

- [x] 先写失败测试，覆盖任意扩展名、分隔符、gzip、二进制及不规则内容、重开、检查后建议与执行边界。最初后端 9 failed，前端 1 failed / 5 passed，分析后建议测试 1 failed。
- [x] 实现有界内容识别及检查建议，入口开放选择文件，检查后再展开适用的分析配置。纠正聊天能力提示及结果解释要求。
- [x] 运行定向 pytest、Vitest、Ruff、mypy、TypeScript 及构建，记录结果。
- [x] 更新进度、精确暂存、pre-commit、cached diff 检查并提交 Task80.3。

检查命令使用 `uv run pytest tests/integration/api/test_matrices.py tests/integration/api/test_matrix_summary_boundary.py --import-mode=importlib -q`、`uv run ruff check`（变更 Python 文件）、`uv run mypy src`、`npm test -- --run src/features/chat/MatrixImport.test.tsx src/features/chat/Composer.test.tsx`、`npm run typecheck`、`npm run build -- --outDir ../data/task80-3/dist`。外部模型使用 Mock。

验收在 `data/task80-3/check` 独立基线快照进行，使用现有锁定依赖。完整后端 **83 passed**，前端 **31 passed**，Playwright 三种宽度 **3 passed**，Ruff、mypy **166 文件**、TypeScript 与独立构建通过。外部模型为 Mock。共享工作树首轮扩大回归 **32 passed / 1 failed**，失败栈来自另一任务正在编辑的 assessment 模块；独立快照中的同例及完整回归通过。原沙箱 uv 缓存与浏览器启动失败改用本机权限验收。提交钩子在独立目录执行原 pre-commit 全部适用规则，并逐字节比对待提交清单，避免 stash 在途开发。

本任务精确文件清单为 `frontend/e2e/matrix.spec.ts`、`frontend/e2e/public-matrix.spec.ts`、`frontend/src/features/chat/{ChatWorkspace,Composer,MatrixImport}.tsx`、`frontend/src/features/chat/MatrixImport.test.tsx`、`src/bioagent/api/{dependencies,matrix_routes}.py`、`src/bioagent/services/{input_inspection,matrices}.py`、`src/bioagent/workbench/turns.py`、`tests/integration/api/{test_matrices,test_matrix_summary_boundary}.py`、`tests/unit/test_input_inspection.py`、`tests/unit/workbench/test_turn_service.py`、本计划及 `docs/progress/current-state.md`。

- [x] 从提交 `e75f422` 导出独立发布快照，更新原 8000 服务。13 个静态文件 HTTP 哈希吻合，11 库 / 58 表逐表内容哈希不变，桌面与手机只读浏览器检查通过，写请求为 0。发布源码路径为 `data/task80-3/release/src`。
