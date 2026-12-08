# Task 95: 更新 GitHub 作品集 README、最新统一界面截图与全场景使用指南

## 背景与目标

在完成 Task 83–94 后，Bio-Agent 已升级为“五类组学生信 + AIDD 分子审计（CLI/Web UI/MCP）+ 私有文献混合 RAG + 统一科研管理中台”的一体化平台，但 `README.md` 仍缺少最新统一工作台截图与分场景使用教程。本任务采集最新 4 套核心界面的高清截图至 `docs/assets/`，并全面升级 `README.md` 的项目展示与上手指南。

## 实施清单

- [x] 采集 4 张最新统一工作台高清截图（1440×900）至 `docs/assets/` 并人工核验无敏感信息与排版异常：
  - `docs/assets/control-center-overview.png`（科研管理中台总览）
  - `docs/assets/aidd-audit-workbench.png`（LiveDesign 风格 AIDD 分子筛选与适用域审计台）
  - `docs/assets/agent-workbench.png`（Bio-Agent 研究工作台与 Law et al. 16/16 论文逐图复现）
  - `docs/assets/knowledge-hub.png`（私有文献知识库 RAG 门户）
- [x] 在 `tests/unit/test_container_deployment_contract.py` 新增契约测试，校验 `README.md` 引用全部 4 张新截图、对应图片文件真实存在且包含完整的使用方法章节，并运行确认 RED。
- [x] 升级 `README.md`：新增界面预览画廊、分场景使用方法（多组学分析、AIDD Web/MCP/CLI 三入口、私有文献 RAG、四维量化 Benchmark）与仓库目录结构，同时完整保留所有证据边界声明。
- [x] 运行 `pytest tests/unit/test_container_deployment_contract.py` 与 `ruff check`，全部通过。
- [x] 更新 `docs/progress/current-state.md`，仅暂存本任务文件、`git diff --cached --check`、提交并推送至 `origin/agent/bio-agent-mvp`。
