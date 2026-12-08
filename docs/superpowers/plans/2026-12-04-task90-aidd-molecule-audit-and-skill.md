# Task90 AIDD 分子 QC、适用域（Tanimoto AD）与 PAINS/ADMET 确定性校验工具及 Skill 封装

**目标：**
1. **确定性 AIDD 分子审计算子（`src/bioagent/tools/aidd_qc.py`）**：
   - 采用双后端确定性化学引擎：环境安装 `rdkit` 时优先调用 RDKit（Morgan ECFP4、精准 MW/LogP/TPSA、PAINS Catalog），未安装 `rdkit` 时自动回退至零外部依赖的确定性 SMILES 分子图引擎（`builtin_smiles_graph`），并在所有摘要、报告和 `manifest.json` 中显式记录 `chemistry_backend` 证据边界。
   - **分子清洗与结构级去重**：确定性拒绝空/语法非法 SMILES、多组分混合物/盐（`.`）、无机或非小分子（不含碳、重原子数越界、MW > 900），并按结构指纹/规范键检出候选库内部重复（`REJECT_DUPLICATE`）与训练集结构泄漏重叠（`REJECT_TRAINING_OVERLAP`）。
   - **ADMET / Lipinski 与 PAINS 警报过滤**：计算分子量、重原子数、HBD、HBA、环数与 Lipinski 违规数，筛查常见 PAINS / 反应性基团警报（醌类、邻苯二酚、罗丹宁、迈克尔受体烯酮、芳香硝基、酰卤、环氧基、醛基、腙类等），拦截高假阳性风险分子（`REJECT_PAINS`）。
   - **最近邻 Tanimoto 适用域（Applicability Domain）与对接审计**：基于 2048-bit 圆形子结构指纹计算每个候选分子对训练集的最大 Tanimoto 相似度（`IN_DOMAIN >= 0.40`、`BORDERLINE 0.30–0.40`、`OUT_OF_DOMAIN < 0.30`）；对“高预测活性（`predicted_pic50 >= 7.0` 或 `active_prob >= 0.8`）却落于域外（`OUT_OF_DOMAIN`）”自动触发 `HIGH_SCORE_OUT_OF_DOMAIN_RISK` 拦截，并对 `redock_rmsd > 2.0 Å` 标记 `REDOCK_RMSD_FAIL`。
   - **可审计产物与 SHA-256 校验**：输出 `aidd_audit_results.csv`、`aidd_audit_summary.json`、`aidd_audit_report.md` 及绑定输入/输出 SHA-256 哈希的 `manifest.json`。
2. **原生可发现 Skill 封装（`skills/aidd-molecule-audit/SKILL.md` + `protocol.md`）与一键 CLI（`scripts/run_aidd_audit.py`）**：
   - 严格遵循 `bioagent.extensions.skills.SkillCatalog` 规范与 `<!-- bioagent:include protocol.md -->` 引用冻结机制，使 `Bio-Agent` 可在生信之外无缝挂载 AIDD 分子审计 Skill。

## 步骤与复选框

- [x] 1. 在 `tests/unit/tools/test_aidd_qc.py` 编写分子清洗/结构去重、训练集泄漏/适用域/PAINS/对接审计、SHA-256 产物契约与 `SkillCatalog` 发现测试，运行确认红灯。
- [x] 2. 实现 `src/bioagent/tools/aidd_qc.py`、`scripts/run_aidd_audit.py` 以及 `skills/aidd-molecule-audit/SKILL.md` 和 `protocol.md`。
- [x] 3. 运行 pytest、Ruff、mypy 及 `run_aidd_audit.py` 实跑核验，确认全部绿灯。
- [x] 4. 更新本计划与 `docs/progress/current-state.md`，精确暂存提交 Task90。
