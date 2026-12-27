import { useEffect, useMemo, useState } from 'react';
import type { ApiClient } from '../../api/client';
import type {
  AiddAuditRun,
  AiddDecision,
  AiddMdAuditReport,
  AiddPocket3D,
  AiddRow,
  AiddRunSummary,
  AiddSplitEvalReport,
} from '../../api/aidd';
import { handoffResultToAgent } from '../../apps/handoff';
import { ToolWorkbench } from '../../components/ToolWorkbench';
import { MdEnergyChart, SourceBiasBarChart, SplitInversionChart } from './AiddCharts';
import { PocketViewer3D } from './PocketViewer3D';
import './aidd-audit.css';

type FilterBucket = 'ALL' | 'RECOMMEND' | 'REVIEW' | 'OOD' | 'PAINS' | 'LEAKAGE' | 'QC';
type AiddLayerTab = 'triage' | 'splits' | 'md';
type TriageInputMode = 'smiles' | 'csv';

const decisionLabels: Record<AiddDecision, string> = {
  RECOMMEND: '推荐进入对接/MD',
  REVIEW_BORDERLINE: '待人工复核',
  REJECT_OOD: '域外拦截 (OOD)',
  REJECT_PAINS: 'PAINS 警报拦截',
  REJECT_TRAINING_OVERLAP: '训练集泄漏拦截',
  REJECT_DUPLICATE: '结构重复剔除',
  REJECT_QC: 'QC 清洗剔除',
};

const shortHash = (value: string | null | undefined) => (value ? `${value.slice(0, 12)}…` : '未提供');
const fmtNum = (value: number | null | undefined, digits = 2) =>
  value == null ? '—' : value.toFixed(digits);

function matchesBucket(row: AiddRow, bucket: FilterBucket): boolean {
  if (bucket === 'ALL') return true;
  if (bucket === 'RECOMMEND') return row.decision === 'RECOMMEND';
  if (bucket === 'REVIEW') return row.decision === 'REVIEW_BORDERLINE';
  if (bucket === 'OOD') return row.decision === 'REJECT_OOD';
  if (bucket === 'PAINS') return row.decision === 'REJECT_PAINS';
  if (bucket === 'LEAKAGE') {
    return row.decision === 'REJECT_TRAINING_OVERLAP' || row.decision === 'REJECT_DUPLICATE';
  }
  return row.decision === 'REJECT_QC';
}

export function AiddAuditCenter({ api }: { api: ApiClient }) {
  const [layerTab, setLayerTab] = useState<AiddLayerTab>('triage');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  // Layer 2: Molecule Triage / Multiline SMILES state
  const [runs, setRuns] = useState<AiddRunSummary[]>([]);
  const [active, setActive] = useState<AiddAuditRun | null>(null);
  const [selectedId, setSelectedId] = useState<string>('');
  const [bucket, setBucket] = useState<FilterBucket>('ALL');
  const [query, setQuery] = useState('');
  const [triageMode, setTriageMode] = useState<TriageInputMode>('smiles');
  const [smilesText, setSmilesText] = useState(
    'IMATINIB_ET,Cc1ccc(NC(=O)c2ccc(CN3CCN(CC)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1\n' +
      'QUINONE_PAINS,O=C1C=CC(=O)C=C1CCc1ccccc1\n' +
      'OOD_ACID,CCCCCCCCCCCC(=O)O',
  );
  const [useDemoTraining, setUseDemoTraining] = useState(true);
  const [label, setLabel] = useState('ABL1 候选库审计');
  const [inDomain, setInDomain] = useState('0.40');
  const [borderline, setBorderline] = useState('0.30');
  const [maxRmsd, setMaxRmsd] = useState('2.0');
  const [maxDisagree, setMaxDisagree] = useState('0.40');
  const [candFile, setCandFile] = useState<File | null>(null);
  const [trainFile, setTrainFile] = useState<File | null>(null);

  // Layer 1: Split Eval state
  const [splitEval, setSplitEval] = useState<AiddSplitEvalReport | null>(null);
  const [oofFile, setOofFile] = useState<File | null>(null);
  const [adThreshold, setAdThreshold] = useState('0.30');
  const [minGroupSize, setMinGroupSize] = useState('10');

  // Layer 3: MD/MM-GBSA & 3D Pocket state
  const [mdAudit, setMdAudit] = useState<AiddMdAuditReport | null>(null);
  const [pocket3d, setPocket3d] = useState<AiddPocket3D | null>(null);
  const [mdFile, setMdFile] = useState<File | null>(null);
  const [maxLigRmsd, setMaxLigRmsd] = useState('2.0');
  const [minHbonds, setMinHbonds] = useState('2');
  const [maxNetPolar, setMaxNetPolar] = useState('18.0');

  useEffect(() => {
    let alive = true;
    void api
      .aiddRuns()
      .then((res) => {
        if (!alive) return;
        setRuns(res.items);
        if (res.items.length > 0 && !active) {
          void api
            .aiddRun(res.items[0].run_id)
            .then((detail) => {
              if (!alive) return;
              setActive(detail);
              setSelectedId(detail.rows[0]?.molecule_id ?? '');
            })
            .catch(() => undefined);
        }
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [api]);

  const applyRun = (detail: AiddAuditRun) => {
    setActive(detail);
    setSelectedId(detail.rows[0]?.molecule_id ?? '');
    setBucket('ALL');
    setRuns((prev) => [
      {
        run_id: detail.run_id,
        label: detail.label,
        generated_at: detail.generated_at,
        chemistry_backend: detail.chemistry_backend,
        counts: detail.counts,
      },
      ...prev.filter((item) => item.run_id !== detail.run_id),
    ]);
  };

  const handleDemo = async () => {
    setBusy(true);
    setError('');
    try {
      await api.bootstrap();
      applyRun(await api.runAiddDemo());
    } catch (err) {
      setError(err instanceof Error ? `示例审计运行失败：${err.message}` : '示例审计运行失败。');
    } finally {
      setBusy(false);
    }
  };

  const handleSelectHistory = async (runId: string) => {
    if (!runId) return;
    setBusy(true);
    setError('');
    try {
      const detail = await api.aiddRun(runId);
      setActive(detail);
      setSelectedId(detail.rows[0]?.molecule_id ?? '');
      setBucket('ALL');
    } catch {
      setError('无法读取该次历史审计记录。');
    } finally {
      setBusy(false);
    }
  };

  const handleRunTriage = async () => {
    setBusy(true);
    setError('');
    try {
      await api.bootstrap();
      if (triageMode === 'smiles') {
        if (!smilesText.trim()) {
          setError('请粘贴至少一条 SMILES（支持 `分子ID,SMILES` 或纯 SMILES 每行一条）。');
          return;
        }
        const detail = await api.runAiddInlineSmiles({
          smiles_text: smilesText,
          use_demo_training: useDemoTraining,
          label,
          in_domain: Number(inDomain),
          borderline: Number(borderline),
          max_redock_rmsd: Number(maxRmsd),
          max_arch_disagreement: Number(maxDisagree),
        });
        applyRun(detail);
      } else {
        if (!candFile) {
          setError('请先选择包含 smiles 列的候选分子 CSV 文件。');
          return;
        }
        const form = new FormData();
        form.append('candidates', candFile);
        if (trainFile) form.append('training', trainFile);
        form.append('label', label);
        form.append('in_domain', inDomain);
        form.append('borderline', borderline);
        form.append('max_redock_rmsd', maxRmsd);
        applyRun(await api.runAiddUpload(form));
      }
    } catch (err) {
      setError(err instanceof Error ? `审计执行失败：${err.message}` : '审计执行失败。');
    } finally {
      setBusy(false);
    }
  };

  const loadSplitEvalDemo = async () => {
    setBusy(true);
    setError('');
    try {
      await api.bootstrap();
      setSplitEval(await api.runAiddEvalDemo());
    } catch (err) {
      setError(err instanceof Error ? `模型划分评测加载失败：${err.message}` : '模型划分评测加载失败。');
    } finally {
      setBusy(false);
    }
  };

  const handleRunSplitEvalUpload = async () => {
    if (!oofFile) {
      setError('请先上传包含 split,model,y_true,y_pred 列的 OOF CSV，或点击「免费试用示例」。');
      return;
    }
    setBusy(true);
    setError('');
    try {
      await api.bootstrap();
      const form = new FormData();
      form.append('oof_predictions', oofFile);
      form.append('ad_threshold', adThreshold);
      form.append('min_group_size', minGroupSize);
      setSplitEval(await api.runAiddEvalUpload(form));
    } catch (err) {
      setError(err instanceof Error ? `OOF 划分评测失败：${err.message}` : 'OOF 划分评测失败。');
    } finally {
      setBusy(false);
    }
  };

  const loadMdAuditDemo = async () => {
    setBusy(true);
    setError('');
    try {
      await api.bootstrap();
      setMdAudit(await api.runAiddMdDemo());
    } catch (err) {
      setError(err instanceof Error ? `MD/MM-GBSA 审计加载失败：${err.message}` : 'MD/MM-GBSA 审计加载失败。');
    } finally {
      setBusy(false);
    }
  };

  const handleRunMdUpload = async () => {
    if (!mdFile) {
      setError('请先上传 MD/MM-GBSA 汇总 CSV，或点击「免费试用（ABL1 3.2 ns Amber 18）」。');
      return;
    }
    setBusy(true);
    setError('');
    try {
      await api.bootstrap();
      const form = new FormData();
      form.append('md_summary', mdFile);
      form.append('max_ligand_rmsd', maxLigRmsd);
      form.append('min_persistent_hbonds', minHbonds);
      form.append('max_net_polar_kcal', maxNetPolar);
      setMdAudit(await api.runAiddMdUpload(form));
    } catch (err) {
      setError(err instanceof Error ? `MD/MM-GBSA 审计失败：${err.message}` : 'MD/MM-GBSA 审计失败。');
    } finally {
      setBusy(false);
    }
  };

  const loadPocketDemo = async () => {
    if (typeof api.aiddPocketDemo !== 'function') return;
    try {
      setPocket3d(await api.aiddPocketDemo());
    } catch {
      // Keep MD audit usable even if pocket demo is mocked out in isolated tests.
    }
  };

  const handleUploadPocketPdb = async (file: File) => {
    if (typeof api.aiddPocketUpload !== 'function') return;
    setBusy(true);
    setError('');
    try {
      await api.bootstrap();
      setPocket3d(await api.aiddPocketUpload(file));
    } catch (err) {
      setError(err instanceof Error ? `PDB 三维口袋解析失败：${err.message}` : 'PDB 三维口袋解析失败。');
    } finally {
      setBusy(false);
    }
  };

  const handleSelectLayer = (tab: AiddLayerTab) => {
    setLayerTab(tab);
    setError('');
    if (tab === 'splits' && !splitEval) void loadSplitEvalDemo();
    if (tab === 'md') {
      if (!mdAudit) void loadMdAuditDemo();
      if (!pocket3d) void loadPocketDemo();
    }
  };

  const smilesLineCount = useMemo(
    () => smilesText.split(/\r?\n/).filter((line) => line.trim().length > 0).length,
    [smilesText],
  );

  const filteredRows = useMemo(() => {
    if (!active) return [];
    const q = query.trim().toLowerCase();
    return active.rows.filter(
      (row) =>
        matchesBucket(row, bucket) &&
        (!q ||
          row.molecule_id.toLowerCase().includes(q) ||
          row.smiles.toLowerCase().includes(q) ||
          row.audit_flags.some((f) => f.toLowerCase().includes(q))),
    );
  }, [active, bucket, query]);

  const selectedRow = useMemo(() => {
    if (!active) return null;
    return active.rows.find((r) => r.molecule_id === selectedId) ?? filteredRows[0] ?? null;
  }, [active, selectedId, filteredRows]);

  const funnelSteps = useMemo(() => {
    if (!active) return [];
    const c = active.counts;
    const total = Math.max(1, c.input_molecules);
    const validSmall =
      c.input_molecules -
      c.invalid_smiles -
      c.multicomponent_excluded -
      c.non_small_molecule_excluded;
    const uniqueNoLeak = c.retained_candidates;
    const painsClean = Math.max(0, uniqueNoLeak - c.pains_excluded);
    const inDomainOrBorder = Math.max(0, painsClean - c.ood_excluded);
    return [
      { id: 'in', label: '1. 输入候选', count: c.input_molecules, note: '原始全部条目', final: false },
      { id: 'qc', label: '2. 合法小分子', count: validSmall, note: `剔除非法 ${c.invalid_smiles} · 盐 ${c.multicomponent_excluded}`, final: false },
      { id: 'dedup', label: '3. 去重防泄漏', count: uniqueNoLeak, note: `重复 ${c.duplicates_excluded} · 训练重叠 ${c.training_overlap_excluded}`, final: false },
      { id: 'pains', label: '4. PAINS 洁净', count: painsClean, note: `拦截 PAINS ${c.pains_excluded}`, final: false },
      { id: 'ad', label: '5. 适用域达标', count: inDomainOrBorder, note: `拦截域外 OOD ${c.ood_excluded}`, final: false },
      { id: 'rec', label: '6. 推荐候选', count: c.recommended, note: `通过率 ${((c.recommended / total) * 100).toFixed(1)}%`, final: true },
    ];
  }, [active]);

  const filterCounts = useMemo(() => {
    const rows = active?.rows ?? [];
    const countFor = (b: FilterBucket) => rows.filter((r) => matchesBucket(r, b)).length;
    return {
      ALL: rows.length,
      RECOMMEND: countFor('RECOMMEND'),
      REVIEW: countFor('REVIEW'),
      OOD: countFor('OOD'),
      PAINS: countFor('PAINS'),
      LEAKAGE: countFor('LEAKAGE'),
      QC: countFor('QC'),
    };
  }, [active]);

  return (
    <section className="aidd-workbench" aria-label="AIDD 3 层闭环工作台">
      <div className="aidd-layer-tabs" role="tablist" aria-label="AIDD 3 层闭环切换">
        <button
          type="button"
          role="tab"
          aria-selected={layerTab === 'triage'}
          onClick={() => handleSelectLayer('triage')}
        >
          Layer 2 · 分子筛选与 ADMET 审计
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={layerTab === 'splits'}
          onClick={() => handleSelectLayer('splits')}
        >
          Layer 1 · 模型划分与偏移归因
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={layerTab === 'md'}
          onClick={() => handleSelectLayer('md')}
        >
          Layer 3 · MD 稳定性与 MM-GBSA 物理对比
        </button>
      </div>

      {error && (
        <p className="aidd-error" role="alert">
          {error}
        </p>
      )}

      {/* TOOL 1: Layer 2 Molecule Triage & Multiline SMILES */}
      {layerTab === 'triage' && (
        <ToolWorkbench
          overline="LAYER 2 · DETERMINISTIC MOLECULAR TRIAGE"
          title="AIDD 分子筛选与适用域审计台"
          subtitle="借鉴 Vecura & LiveDesign 左右分屏工作台：支持多行 SMILES 即时试算或 CSV 批量上传，由确定性化学引擎执行结构防泄漏去重、PAINS、Tanimoto AD、跨架构分歧与 ADMET 门控。"
          runBadge={active ? `run ${active.run_id.slice(0, 8)}` : null}
          busy={busy}
          hasResult={active !== null}
          runLabel={triageMode === 'smiles' ? '运行 SMILES 审计' : '运行 CSV 批量审计'}
          exampleLabel="运行 ABL1 激酶示例审计"
          onRun={() => void handleRunTriage()}
          onReset={() => {
            setError('');
            setInDomain('0.40');
            setBorderline('0.30');
            setMaxRmsd('2.0');
            setMaxDisagree('0.40');
            setCandFile(null);
            setTrainFile(null);
          }}
          onTryExample={() => void handleDemo()}
          onAskAgent={
            active
              ? () =>
                  handoffResultToAgent({
                    runId: active.run_id,
                    toolName: 'aidd_molecule_audit',
                    mode: active.chemistry_backend,
                    summary: `输入 ${active.counts.input_molecules} 分子，推荐 ${active.counts.recommended}，拦截训练集泄漏 ${active.counts.training_overlap_excluded}、PAINS ${active.counts.pains_excluded}、域外 OOD ${active.counts.ood_excluded}。`,
                    evidenceBoundary: `chemistry_backend=${active.chemistry_backend}；分子属性与 Tanimoto AD 均由确定性化学引擎计算，不含未验证实验活性承诺。`,
                    manifestUrl: api.aiddArtifactUrl(active.run_id, 'manifest.json'),
                  })
              : undefined
          }
          headerExtra={
            runs.length > 0 ? (
              <select
                aria-label="切换历史审计记录"
                className="aidd-history-select"
                value={active?.run_id ?? ''}
                onChange={(e) => void handleSelectHistory(e.target.value)}
              >
                {runs.map((item) => (
                  <option key={item.run_id} value={item.run_id}>
                    {item.label} [{item.run_id.slice(0, 8)}] ({item.counts.recommended}/{item.counts.input_molecules})
                  </option>
                ))}
              </select>
            ) : undefined
          }
          aboutContent={
            <>
              <p>
                <strong>确定性化学引擎：</strong>优先调用 RDKit（Morgan ECFP4 + PAINS Catalog），未安装 RDKit 时自动回退至 6 轮 Weisfeiler-Lehman 置换不变分子图引擎（<code>builtin_smiles_graph</code>），并在结果与 <code>manifest.json</code> 中显式声明后端。
              </p>
              <p>
                <strong>输入/输出契约：</strong>支持多行 SMILES（最多 1,000 行）或 CSV（必需 <code>smiles</code>，可选 <code>predicted_pic50</code>、<code>vina_score</code>、<code>redock_rmsd</code>、<code>arch_disagreement</code>、<code>herg_prob</code>/<code>ames_prob</code>/<code>dili_prob</code>/<code>log_s</code>），输出 6 阶段漏斗、候选判决与 SHA-256 校验产物。
              </p>
            </>
          }
          inputPane={
            <>
              <div className="aidd-mode-switch" role="tablist" aria-label="输入方式">
                <button
                  type="button"
                  role="tab"
                  aria-selected={triageMode === 'smiles'}
                  onClick={() => setTriageMode('smiles')}
                >
                  多行 SMILES 粘贴 ({smilesLineCount}/1000)
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={triageMode === 'csv'}
                  onClick={() => setTriageMode('csv')}
                >
                  上传 CSV 文件
                </button>
              </div>

              <label>
                批次名称
                <input type="text" value={label} onChange={(e) => setLabel(e.target.value)} />
              </label>

              {triageMode === 'smiles' ? (
                <>
                  <label>
                    SMILES 列表（支持 `ID,SMILES` 或纯 SMILES，每行一条）
                    <textarea
                      rows={6}
                      className="aidd-smiles-textarea"
                      value={smilesText}
                      onChange={(e) => setSmilesText(e.target.value)}
                    />
                  </label>
                  <label className="aidd-checkbox-row">
                    <input
                      type="checkbox"
                      checked={useDemoTraining}
                      onChange={(e) => setUseDemoTraining(e.target.checked)}
                    />
                    使用内置 ABL1 参考训练集计算 Tanimoto 适用域与泄漏检测
                  </label>
                </>
              ) : (
                <>
                  <label>
                    候选分子 CSV（必需 `smiles` 列）
                    <input
                      type="file"
                      accept=".csv,text/csv"
                      onChange={(e) => setCandFile(e.target.files?.[0] ?? null)}
                    />
                  </label>
                  <label>
                    参考训练集 CSV（可选，用于 AD 与泄漏检查）
                    <input
                      type="file"
                      accept=".csv,text/csv"
                      onChange={(e) => setTrainFile(e.target.files?.[0] ?? null)}
                    />
                  </label>
                </>
              )}
            </>
          }
          advancedPane={
            <>
              <label>
                In-Domain Tanimoto 阈值
                <input type="number" step="0.05" min="0.1" max="1" value={inDomain} onChange={(e) => setInDomain(e.target.value)} />
              </label>
              <label>
                Borderline Tanimoto 阈值
                <input type="number" step="0.05" min="0.05" max="1" value={borderline} onChange={(e) => setBorderline(e.target.value)} />
              </label>
              <label>
                重对接 RMSD 上限 (Å)
                <input type="number" step="0.1" min="0.5" max="10" value={maxRmsd} onChange={(e) => setMaxRmsd(e.target.value)} />
              </label>
              <label>
                跨架构分歧度上限（arch_disagreement）
                <input type="number" step="0.05" min="0.1" max="2" value={maxDisagree} onChange={(e) => setMaxDisagree(e.target.value)} />
              </label>
            </>
          }
          outputTabs={
            active
              ? [
                  {
                    id: 'analysis',
                    label: 'Analysis & 筛选表',
                    content: (
                      <>
                        <div className="aidd-provenance-bar">
                          <div className="aidd-provenance-meta">
                            <span className="aidd-badge aidd-badge-teal">后端：{active.chemistry_backend}</span>
                            <span className="aidd-badge aidd-badge-slate">候选 SHA-256：{shortHash(active.inputs.candidates_sha256)}</span>
                            <span className="aidd-badge aidd-badge-slate">训练集：{shortHash(active.inputs.training_sha256)}</span>
                          </div>
                        </div>

                        <div className="aidd-funnel" aria-label="分子筛选 6 阶段漏斗">
                          {funnelSteps.map((step) => (
                            <div key={step.id} className={`aidd-funnel-card${step.final ? ' is-final' : ''}`}>
                              <span className="aidd-funnel-label">{step.label}</span>
                              <strong className="aidd-funnel-count">{step.count}</strong>
                              <span className="aidd-funnel-note">{step.note}</span>
                            </div>
                          ))}
                        </div>

                        <div className="aidd-toolbar">
                          <div className="aidd-filter-pills" role="group" aria-label="按审计结论筛选">
                            {(
                              [
                                ['ALL', '全部'],
                                ['RECOMMEND', '推荐候选'],
                                ['REVIEW', '待复核'],
                                ['OOD', '域外 OOD'],
                                ['PAINS', 'PAINS'],
                                ['LEAKAGE', '泄漏/重复'],
                                ['QC', 'QC 剔除'],
                              ] as Array<[FilterBucket, string]>
                            ).map(([id, text]) => (
                              <button
                                key={id}
                                type="button"
                                className={`aidd-pill${bucket === id ? ' is-active' : ''}`}
                                onClick={() => setBucket(id)}
                              >
                                {text} ({filterCounts[id]})
                              </button>
                            ))}
                          </div>
                          <input
                            type="search"
                            className="aidd-search"
                            placeholder="搜索分子 ID、SMILES 或风险标志…"
                            value={query}
                            onChange={(e) => setQuery(e.target.value)}
                          />
                        </div>

                        <div className="aidd-workspace-grid">
                          <div className="aidd-table-card">
                            <table className="aidd-table">
                              <thead>
                                <tr>
                                  <th>分子 ID</th>
                                  <th>判决结论</th>
                                  <th>MW</th>
                                  <th>最近邻 Tanimoto (AD)</th>
                                  <th>风险标志</th>
                                </tr>
                              </thead>
                              <tbody>
                                {filteredRows.map((row) => {
                                  const sim = row.max_tanimoto;
                                  const pct = sim == null ? 0 : Math.min(100, Math.round(sim * 100));
                                  const tone =
                                    row.applicability_domain === 'IN_DOMAIN'
                                      ? 'in'
                                      : row.applicability_domain === 'BORDERLINE'
                                        ? 'border'
                                        : 'out';
                                  return (
                                    <tr
                                      key={`${row.molecule_id}-${row.smiles}`}
                                      className={selectedRow?.molecule_id === row.molecule_id ? 'is-selected' : ''}
                                      onClick={() => setSelectedId(row.molecule_id)}
                                    >
                                      <td className="aidd-mono">{row.molecule_id}</td>
                                      <td>
                                        <span className={`aidd-decision is-${row.decision.toLowerCase()}`}>
                                          {decisionLabels[row.decision]}
                                        </span>
                                      </td>
                                      <td className="aidd-num">{fmtNum(row.molecular_weight, 1)}</td>
                                      <td>
                                        <div className="aidd-ad-cell">
                                          <div className="aidd-ad-bar">
                                            <div className={`aidd-ad-fill is-${tone}`} style={{ width: `${pct}%` }} />
                                          </div>
                                          <span className="aidd-ad-val">{fmtNum(sim, 3)}</span>
                                        </div>
                                      </td>
                                      <td>
                                        <div className="aidd-flag-list">
                                          {row.audit_flags.length === 0 ? (
                                            <span className="aidd-flag is-clean">CLEAN</span>
                                          ) : (
                                            row.audit_flags.map((flag) => (
                                              <span key={flag} className="aidd-flag is-warn">
                                                {flag}
                                              </span>
                                            ))
                                          )}
                                        </div>
                                      </td>
                                    </tr>
                                  );
                                })}
                              </tbody>
                            </table>
                          </div>

                          {selectedRow && (
                            <aside className="aidd-inspector" aria-label="候选分子详情">
                              <div className="aidd-inspector-head">
                                <span className="aidd-overline">MOLECULE INSPECTOR</span>
                                <h3>{selectedRow.molecule_id}</h3>
                                <span className={`aidd-decision is-${selectedRow.decision.toLowerCase()}`}>
                                  {decisionLabels[selectedRow.decision]}
                                </span>
                              </div>
                              {selectedRow.canonical_key && typeof api.aiddDepictUrl === 'function' && (
                                <div className="aidd-2d-card">
                                  <img
                                    src={api.aiddDepictUrl(selectedRow.smiles)}
                                    alt={`${selectedRow.molecule_id} 2D 化学结构`}
                                    loading="lazy"
                                  />
                                </div>
                              )}
                              <div className="aidd-inspector-block">
                                <label>输入 SMILES</label>
                                <code className="aidd-smiles-box">{selectedRow.smiles}</code>
                              </div>
                              <dl className="aidd-kv-grid">
                                <div><dt>分子量 (MW)</dt><dd>{fmtNum(selectedRow.molecular_weight, 1)}</dd></div>
                                <div><dt>LogP / TPSA</dt><dd>{fmtNum(selectedRow.logp, 2)} / {fmtNum(selectedRow.tpsa, 1)}</dd></div>
                                <div><dt>重原子 / 环数</dt><dd>{selectedRow.heavy_atoms ?? '—'} / {selectedRow.ring_count ?? '—'}</dd></div>
                                <div><dt>最近邻 Tanimoto</dt><dd>{fmtNum(selectedRow.max_tanimoto, 3)}</dd></div>
                                <div><dt>跨架构分歧</dt><dd>{fmtNum(selectedRow.arch_disagreement, 3)}</dd></div>
                                <div><dt>预测 pIC50</dt><dd>{fmtNum(selectedRow.predicted_pic50, 2)}</dd></div>
                                <div><dt>Vina / RMSD</dt><dd>{fmtNum(selectedRow.vina_score, 1)} / {fmtNum(selectedRow.redock_rmsd, 2)} Å</dd></div>
                                <div><dt>Lipinski 违例</dt><dd>{selectedRow.lipinski_violations ?? '—'}</dd></div>
                              </dl>
                              {selectedRow.audit_flags.length > 0 && (
                                <div className="aidd-inspector-block">
                                  <label>审计风险标记</label>
                                  <div className="aidd-flag-list">
                                    {selectedRow.audit_flags.map((flag) => (
                                      <span key={flag} className="aidd-flag is-warn">{flag}</span>
                                    ))}
                                  </div>
                                </div>
                              )}
                            </aside>
                          )}
                        </div>
                      </>
                    ),
                  },
                  {
                    id: 'report',
                    label: 'Report 边界',
                    content: (
                      <div className="aidd-callout">
                        <strong>确定性化学审计摘要</strong>
                        <p>
                          本次运行（<code>{active.run_id}</code>）使用 <code>{active.chemistry_backend}</code> 后端，共审计 {active.counts.input_molecules} 条分子，推荐 {active.counts.recommended} 条进入下游对接/MD，拦截训练集泄漏 {active.counts.training_overlap_excluded} 条、PAINS {active.counts.pains_excluded} 条、域外 OOD {active.counts.ood_excluded} 条。
                        </p>
                        <small>所有分子描述符、指纹与阈值判决均由确定性代码完成，不依赖 LLM 臆测。</small>
                      </div>
                    ),
                  },
                  {
                    id: 'files',
                    label: 'Files 产物',
                    content: (
                      <div className="aidd-files-grid">
                        {[
                          ['aidd_audit_results.csv', '完整筛选结果表 (CSV)'],
                          ['aidd_audit_report.md', 'Markdown 审计报告'],
                          ['aidd_audit_summary.json', '结构化摘要 (JSON)'],
                          ['manifest.json', 'SHA-256 证据清单 (manifest.json)'],
                        ].map(([name, desc]) => (
                          <a
                            key={name}
                            className="aidd-file-card"
                            href={api.aiddArtifactUrl(active.run_id, name)}
                            download
                          >
                            <strong>{name}</strong>
                            <span>{desc}</span>
                          </a>
                        ))}
                      </div>
                    ),
                  },
                ]
              : []
          }
        />
      )}

      {/* TOOL 2: Layer 1 Split Eval & Source Bias Attribution */}
      {layerTab === 'splits' && (
        <ToolWorkbench
          overline="LAYER 1 · DISTRIBUTION-SHIFT BENCHMARK"
          title="AIDD 模型划分评测与来源偏移归因"
          subtitle="上传任意 Random / Scaffold / Source OOF 预测 CSV，确定性计算 MAE / R² / Spearman / Bias / Out-of-AD 并检测架构反转与高误差来源组偏移。"
          runBadge={
            splitEval
              ? `${splitEval.mode}${splitEval.run_id ? ` · run ${splitEval.run_id.slice(0, 8)}` : ''}`
              : null
          }
          busy={busy}
          hasResult={splitEval !== null}
          runLabel="运行 OOF CSV 评测"
          exampleLabel="免费试用（ABL1 13 折已核实摘要）"
          onRun={() => void handleRunSplitEvalUpload()}
          onReset={() => {
            setError('');
            setOofFile(null);
            setAdThreshold('0.30');
            setMinGroupSize('10');
          }}
          onTryExample={() => void loadSplitEvalDemo()}
          onAskAgent={
            splitEval?.run_id
              ? () =>
                  handoffResultToAgent({
                    runId: splitEval.run_id!,
                    toolName: 'aidd_eval_splits',
                    mode: splitEval.mode,
                    summary: splitEval.architecture_inversion.summary,
                    evidenceBoundary: splitEval.evidence_boundary.note,
                    manifestUrl: api.aiddArtifactUrl(splitEval.run_id!, 'manifest.json'),
                  })
              : undefined
          }
          aboutContent={
            <>
              <p>
                <strong>科学真实性边界：</strong>内置「ABL1 13 折示例」展示的是 <code>ABL1_OpenCADD</code> 已核实汇总指标（1,666 分子），<strong>不会伪装成原始 OOF 逐样本重算</strong>；如需实时重算，请在左侧上传包含 <code>split,model,y_true,y_pred</code>（可选 <code>source_group,max_tanimoto</code>）的真实 OOF CSV。
              </p>
              <p>
                <strong>归因警示：</strong>按高 MAE 挑选出的 Top-5 Source 组存在选择偏差，<code>systematic_group_offset</code> 仅代表组内截距偏移，需结合 ChEMBL assay 元数据才能确认具体成因。
              </p>
            </>
          }
          inputPane={
            <>
              <label>
                上传 OOF 预测表 CSV（必需 `split,model,y_true,y_pred`）
                <input
                  type="file"
                  accept=".csv,text/csv"
                  onChange={(e) => setOofFile(e.target.files?.[0] ?? null)}
                />
                <small>可选列：source_group（来源分组归因）、max_tanimoto（Out-of-AD 比例）</small>
              </label>
            </>
          }
          advancedPane={
            <>
              <label>
                适用域 Tanimoto 截断阈值 (ad_threshold)
                <input type="number" step="0.05" min="0.05" max="1" value={adThreshold} onChange={(e) => setAdThreshold(e.target.value)} />
              </label>
              <label>
                来源组归因最小样本量 (min_group_size)
                <input type="number" step="1" min="2" max="500" value={minGroupSize} onChange={(e) => setMinGroupSize(e.target.value)} />
              </label>
            </>
          }
          outputTabs={
            splitEval
              ? [
                  {
                    id: 'analysis',
                    label: 'Analysis 图表',
                    content: (
                      <div className="aidd-eval-stack">
                        <div className={`aidd-callout ${splitEval.architecture_inversion.detected ? 'is-warn' : ''}`}>
                          <strong>{splitEval.architecture_inversion.detected ? '检测到分布偏移架构反转' : '未检测到架构反转'}</strong>
                          <p>{splitEval.architecture_inversion.summary}</p>
                        </div>
                        <SplitInversionChart rows={splitEval.split_metrics} />
                        <SourceBiasBarChart groups={splitEval.source_bias_attribution} />
                      </div>
                    ),
                  },
                  {
                    id: 'data',
                    label: 'Data 数据表',
                    content: (
                      <div className="aidd-eval-stack">
                        <div className="aidd-eval-table-wrap">
                          <h3>划分基准指标表</h3>
                          <table>
                            <thead>
                              <tr>
                                <th>划分方式</th>
                                <th>模型架构</th>
                                <th>N</th>
                                <th>OOF MAE</th>
                                <th>OOF R²</th>
                                <th>Spearman ρ</th>
                                <th>Out-of-AD</th>
                              </tr>
                            </thead>
                            <tbody>
                              {splitEval.split_metrics.map((m) => (
                                <tr key={`${m.split}-${m.model}`}>
                                  <td>{m.split}</td>
                                  <td className="aidd-mono">{m.model}</td>
                                  <td>{m.n}</td>
                                  <td className="aidd-mono">{fmtNum(m.mae, 3)}</td>
                                  <td className="aidd-mono">{fmtNum(m.r2, 3)}</td>
                                  <td className="aidd-mono">{fmtNum(m.spearman, 3)}</td>
                                  <td className="aidd-mono">{m.out_of_ad_rate == null ? '—' : `${(m.out_of_ad_rate * 100).toFixed(1)}%`}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                        <div className="aidd-eval-table-wrap">
                          <h3>高误差 Source 组偏差归因（|Bias|/MAE）</h3>
                          <table>
                            <thead>
                              <tr>
                                <th>Source Group</th>
                                <th>N</th>
                                <th>MAE</th>
                                <th>Mean Bias</th>
                                <th>Debiased MAE</th>
                                <th>|Bias|/MAE</th>
                                <th>误差模式</th>
                              </tr>
                            </thead>
                            <tbody>
                              {splitEval.source_bias_attribution.map((g) => (
                                <tr key={`${g.source_group}-${g.model}`}>
                                  <td className="aidd-mono">{g.source_group}</td>
                                  <td>{g.n}</td>
                                  <td className="aidd-mono">{fmtNum(g.mae, 3)}</td>
                                  <td className="aidd-mono">{fmtNum(g.mean_bias, 3)}</td>
                                  <td className="aidd-mono">{fmtNum(g.debiased_mae, 3)}</td>
                                  <td className="aidd-mono">{(g.bias_to_mae_ratio * 100).toFixed(1)}%</td>
                                  <td><code>{g.dominant_error_mode}</code></td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    ),
                  },
                  {
                    id: 'report',
                    label: 'Report 边界',
                    content: (
                      <div className="aidd-callout is-warn">
                        <strong>证据边界与统计说明</strong>
                        <p>{splitEval.evidence_boundary.note}</p>
                      </div>
                    ),
                  },
                  {
                    id: 'files',
                    label: 'Files 产物',
                    content: splitEval.run_id ? (
                      <div className="aidd-files-grid">
                        {[
                          ['aidd_split_eval_report.md', 'Markdown 划分评测报告'],
                          ['aidd_split_eval_summary.json', '结构化指标摘要 (JSON)'],
                          ['manifest.json', 'SHA-256 证据清单 (manifest.json)'],
                        ].map(([name, desc]) => (
                          <a
                            key={name}
                            className="aidd-file-card"
                            href={api.aiddArtifactUrl(splitEval.run_id!, name)}
                            download
                          >
                            <strong>{name}</strong>
                            <span>{desc}</span>
                          </a>
                        ))}
                      </div>
                    ) : (
                      <p>当前未生成持久化产物。</p>
                    ),
                  },
                ]
              : []
          }
        />
      )}

      {/* TOOL 3: Layer 3 MD Stability & MM-GBSA Physical Audit */}
      {layerTab === 'md' && (
        <ToolWorkbench
          overline="LAYER 3 · MD STABILITY & MM-GBSA PHYSICS AUDIT"
          title="MD 稳定性与 MM-GBSA 物理机制审计"
          subtitle="上传 MD/MM-GBSA 汇总 CSV，确定性检验配体构象漂移、氢键留存、极性去溶剂化代价（ΔEEL+ΔEGB），自动标注短时 MD 与净电荷可比性护栏。"
          runBadge={
            mdAudit
              ? `${mdAudit.mode}${mdAudit.run_id ? ` · run ${mdAudit.run_id.slice(0, 8)}` : ''}`
              : null
          }
          busy={busy}
          hasResult={mdAudit !== null}
          runLabel="运行 MD CSV 物理审计"
          exampleLabel="免费试用（ABL1 3.2 ns Amber 18）"
          onRun={() => void handleRunMdUpload()}
          onReset={() => {
            setError('');
            setMdFile(null);
            setMaxLigRmsd('2.0');
            setMinHbonds('2');
            setMaxNetPolar('18.0');
          }}
          onTryExample={() => void loadMdAuditDemo()}
          onAskAgent={
            mdAudit?.run_id
              ? () =>
                  handoffResultToAgent({
                    runId: mdAudit.run_id!,
                    toolName: 'aidd_audit_md_mmpbsa',
                    mode: mdAudit.mode,
                    summary: mdAudit.complexes
                      .map((c) => `${c.complex_id}(${c.decision}, RMSD=${c.ligand_rmsd_last_half}Å, NetPolar=${c.net_polar_kcal}, ΔG=${c.dg_bind})`)
                      .join('；'),
                    evidenceBoundary: mdAudit.evidence_boundary.note,
                    manifestUrl: api.aiddArtifactUrl(mdAudit.run_id!, 'manifest.json'),
                  })
              : undefined
          }
          aboutContent={
            <>
              <p>
                <strong>物理边界说明：</strong>单轨迹 <code>igb=2</code> MM-GBSA 省略显式构象熵（<code>-TΔS</code>），绝对值不可等同实验结合自由能；<code>&lt; 10 ns</code> 轨迹属于短时热弛豫与极性氢键留存检验，且带净电荷对照（如 Imatinib <code>+1</code>）须与中性候选分开比较。
              </p>
              <p>
                <strong>阈值性质：</strong>RMSD、持续氢键数与净极性惩罚阈值均为经验默认（heuristic defaults），用于辅助异常预警，不代表普适统计截断。
              </p>
            </>
          }
          inputPane={
            <>
              <label>
                上传 MD/MM-GBSA 汇总 CSV
                <input
                  type="file"
                  accept=".csv,text/csv"
                  onChange={(e) => setMdFile(e.target.files?.[0] ?? null)}
                />
                <small>必需列：complex_id, simulation_ns, ligand_rmsd_last_half, persistent_hbond_count, dvdw, deel, degb, desurf, dg_bind</small>
              </label>
            </>
          }
          advancedPane={
            <>
              <label>
                配体构象漂移上限 (Å，经验阈值)
                <input type="number" step="0.1" min="0.5" max="10" value={maxLigRmsd} onChange={(e) => setMaxLigRmsd(e.target.value)} />
              </label>
              <label>
                最小持续氢键数（经验阈值）
                <input type="number" step="1" min="0" max="20" value={minHbonds} onChange={(e) => setMinHbonds(e.target.value)} />
              </label>
              <label>
                净极性去溶剂化上限 (kcal/mol，经验阈值)
                <input type="number" step="1" min="1" max="100" value={maxNetPolar} onChange={(e) => setMaxNetPolar(e.target.value)} />
              </label>
            </>
          }
          outputTabs={
            mdAudit
              ? [
                  {
                    id: 'analysis',
                    label: 'Analysis 图表与对比',
                    content: (
                      <div className="aidd-eval-stack">
                        <MdEnergyChart complexes={mdAudit.complexes} />
                        <div className="aidd-md-grid">
                          {mdAudit.complexes.map((c) => (
                            <article key={c.complex_id} className={`aidd-md-card ${c.decision === 'PASS_STABLE' ? 'is-pass' : 'is-flag'}`}>
                              <div className="aidd-md-card-head">
                                <div>
                                  <strong>{c.complex_id}</strong>
                                  <small>{c.role} · 净电荷 {c.net_charge > 0 ? `+${c.net_charge}` : c.net_charge} · {c.simulation_ns} ns</small>
                                </div>
                                <span className="aidd-md-badge">{c.decision}</span>
                              </div>
                              <dl className="aidd-md-metrics">
                                <div><dt>Ligand RMSD</dt><dd>{c.ligand_rmsd_last_half.toFixed(2)} Å</dd></div>
                                <div><dt>持续氢键</dt><dd>{c.persistent_hbond_count} 个</dd></div>
                                <div><dt>ΔVDW</dt><dd>{c.dvdw.toFixed(2)}</dd></div>
                                <div><dt>Net Polar</dt><dd>{c.net_polar_kcal > 0 ? `+${c.net_polar_kcal.toFixed(2)}` : c.net_polar_kcal.toFixed(2)}</dd></div>
                                <div><dt>MM-GBSA ΔG_bind</dt><dd>{c.dg_bind.toFixed(2)}</dd></div>
                                <div><dt>Vina 对接</dt><dd>{c.vina_score == null ? '—' : c.vina_score.toFixed(2)}</dd></div>
                              </dl>
                              <div className="aidd-md-flags">
                                {c.audit_flags.map((flag) => (
                                  <span key={flag} className="aidd-md-flag">{flag}</span>
                                ))}
                              </div>
                            </article>
                          ))}
                        </div>
                      </div>
                    ),
                  },
                  {
                    id: 'pocket3d',
                    label: '3D 口袋结构 (1IEP)',
                    content: (
                      <PocketViewer3D
                        pocket={pocket3d}
                        busy={busy}
                        onUploadPdb={(file) => void handleUploadPocketPdb(file)}
                        onResetDemo={() => void loadPocketDemo()}
                      />
                    ),
                  },
                  {
                    id: 'data',
                    label: 'Data 数值表',
                    content: (
                      <div className="aidd-eval-table-wrap">
                        <table>
                          <thead>
                            <tr>
                              <th>Complex</th>
                              <th>Charge</th>
                              <th>Sim (ns)</th>
                              <th>Lig RMSD</th>
                              <th>H-Bonds</th>
                              <th>ΔVDW</th>
                              <th>ΔEEL</th>
                              <th>ΔEGB</th>
                              <th>Net Polar</th>
                              <th>ΔG_bind</th>
                            </tr>
                          </thead>
                          <tbody>
                            {mdAudit.complexes.map((c) => (
                              <tr key={c.complex_id}>
                                <td className="aidd-mono">{c.complex_id}</td>
                                <td>{c.net_charge}</td>
                                <td className="aidd-mono">{c.simulation_ns.toFixed(1)}</td>
                                <td className="aidd-mono">{c.ligand_rmsd_last_half.toFixed(2)}</td>
                                <td className="aidd-mono">{c.persistent_hbond_count}</td>
                                <td className="aidd-mono">{c.dvdw.toFixed(2)}</td>
                                <td className="aidd-mono">{c.deel.toFixed(2)}</td>
                                <td className="aidd-mono">{c.degb.toFixed(2)}</td>
                                <td className="aidd-mono">{c.net_polar_kcal.toFixed(2)}</td>
                                <td className="aidd-mono">{c.dg_bind.toFixed(2)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ),
                  },
                  {
                    id: 'report',
                    label: 'Report 边界',
                    content: (
                      <div className="aidd-callout is-warn">
                        <strong>物理证据边界护栏</strong>
                        <p>{mdAudit.evidence_boundary.note}</p>
                      </div>
                    ),
                  },
                  {
                    id: 'files',
                    label: 'Files 产物',
                    content: mdAudit.run_id ? (
                      <div className="aidd-files-grid">
                        {[
                          ['aidd_md_audit_report.md', 'Markdown 物理审计报告'],
                          ['aidd_md_audit_summary.json', '结构化摘要 (JSON)'],
                          ['manifest.json', 'SHA-256 证据清单 (manifest.json)'],
                        ].map(([name, desc]) => (
                          <a
                            key={name}
                            className="aidd-file-card"
                            href={api.aiddArtifactUrl(mdAudit.run_id!, name)}
                            download
                          >
                            <strong>{name}</strong>
                            <span>{desc}</span>
                          </a>
                        ))}
                      </div>
                    ) : (
                      <p>当前未生成持久化产物。</p>
                    ),
                  },
                ]
              : []
          }
        />
      )}
    </section>
  );
}
