# Task 100: RDKit 工业化学后端激活、2D 分子结构 SVG、3D 蛋白-配体结合口袋交互视图与大文件上传网关修复

**日期：** 2026-12-26
**分支 / 工作区：** `agent/bio-agent-mvp`（`.worktrees/bio-agent-mvp`）
**定位：** 面向目标岗位 JD「完善分子与蛋白三维结构可视化、多维数据结果表格、分析报告导出」及「熟悉 RDKit 等化学信息学工具」要求，在不依赖外部服务器的前提下把本地科学计算与三维/二维结构交互能力打透，同时修复 `LocalAccessMiddleware` 对 AIDD 路由 `32 KB` 上传拦截隐患。

## 实施清单

- [x] **1. TDD 红灯测试**：新增 `tests/unit/test_structure_3d.py`（RDKit 2D SVG 渲染、真实 `1IEP` 晶体口袋三维坐标与氢键/极性接触解析）、扩展 `tests/integration/api/test_aidd_api.py`（`/depict`、`/pocket-demo`、`/pocket-parse` 及 `> 64 KB` 大 CSV 上传跨过 `LocalAccessMiddleware` 测试）、新增 `frontend/src/features/control-center/PocketViewer3D.test.tsx`。
- [x] **2. 激活 `rdkit` 工业后端与 2D 结构渲染（`pyproject.toml`、`uv.lock`、`src/bioagent/tools/aidd_qc.py`）**：升级至无弃用警告的 `rdFingerprintGenerator.GetMorganGenerator`，规范化 RDKit `FilterCatalog` PAINS 标签（保持 `quinone`/`catechol` 等断言 100% 兼容），新增 `render_molecule_svg` 输出标准 2D 分子结构 SVG，并在结果行透出 `logp` 与 `tpsa`。
- [x] **3. 确定性三维蛋白-配体口袋解析器与大文件上传网关（`src/bioagent/tools/structure_3d.py`、`src/bioagent/tools/data/1iep_pocket_chainA.pdb`、`src/bioagent/api/local_access.py`、`src/bioagent/api/aidd_routes.py`）**：内置 RCSB PDB 官方 `1IEP`（ABL1 DFG-out + Imatinib `STI` Chain A 4.5 Å 口袋子集，243 行真实晶体坐标），确定性推导共价键与 `<= 3.5 Å` 极性氢键接触（`GLU286`、`THR315`、`MET318`、`ILE360`、`ASP381`），支持上传任意自定义 `.pdb` 复合物解析；在 `LocalAccessMiddleware` 放开 `/api/v1/control-center/aidd/*` 请求体上限。
- [x] **4. 前端 2D 分子图与零外网依赖 3D 口袋交互视图（`PocketViewer3D.tsx`、`AiddAuditCenter.tsx`、`aidd-audit.css`、`api/aidd.ts`、`api/client.ts`）**：在 Layer 2 `MOLECULE INSPECTOR` 实时展示 RDKit 2D 分子结构 SVG、`LogP` 与 `TPSA`；在 Layer 3 新增 `3D 口袋结构` 页签，基于原生 Canvas 三维透视投影支持鼠标拖拽旋转、缩放、关键残基标签、氢键虚线距离开关及自定义 `.pdb` 上传。
- [x] **5. 全量验证与三任务复盘提交**：跑通后端 pytest（含容器部署契约）、Ruff、mypy，前端全量 Vitest、`tsc --noEmit` 与 Vite 构建；更新 `docs/progress/current-state.md`（含 **Task 98–100 整体复盘**），提交 Task 100 并重启本地 8000 服务。
