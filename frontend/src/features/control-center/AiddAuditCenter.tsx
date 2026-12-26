import { useEffect, useMemo, useState, type FormEvent } from 'react';
import type { ApiClient } from '../../api/client';
import type {
  AiddAuditRun,
  AiddDecision,
  AiddMdAuditReport,
  AiddRow,
  AiddRunSummary,
  AiddSplitEvalReport,
} from '../../api/aidd';
import './aidd-audit.css';

type FilterBucket = 'ALL' | 'RECOMMEND' | 'REVIEW' | 'OOD' | 'PAINS' | 'LEAKAGE' | 'QC';
type AiddLayerTab = 'triage' | 'splits' | 'md';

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
  const [runs, setRuns] = useState<AiddRunSummary[]>([]);
  const [active, setActive] = useState<AiddAuditRun | null>(null);
  const [selectedId, setSelectedId] = useState<string>('');
  const [bucket, setBucket] = useState<FilterBucket>('ALL');
  const [query, setQuery] = useState('');
  const [showUpload, setShowUpload] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [layerTab, setLayerTab] = useState<AiddLayerTab>('triage');
  const [splitEval, setSplitEval] = useState<AiddSplitEvalReport | null>(null);
  const [mdAudit, setMdAudit] = useState<AiddMdAuditReport | null>(null);

  const loadSplitEval = async () => {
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

  const loadMdAudit = async () => {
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

  const handleSelectLayer = (tab: AiddLayerTab) => {
    setLayerTab(tab);
    if (tab === 'splits' && !splitEval) void loadSplitEval();
    if (tab === 'md' && !mdAudit) void loadMdAudit();
  };

  const [label, setLabel] = useState('ABL1 候选库审计');
  const [inDomain, setInDomain] = useState('0.40');
  const [borderline, setBorderline] = useState('0.30');
  const [maxRmsd, setMaxRmsd] = useState('2.0');
  const [candFile, setCandFile] = useState<File | null>(null);
  const [trainFile, setTrainFile] = useState<File | null>(null);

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
      const detail = await api.runAiddDemo();
      applyRun(detail);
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

  const handleUpload = async (event: FormEvent) => {
    event.preventDefault();
    if (!candFile) {
      setError('请先选择包含 smiles 列的候选分子 CSV 文件。');
      return;
    }
    setBusy(true);
    setError('');
    try {
      await api.bootstrap();
      const form = new FormData();
      form.append('candidates', candFile);
      if (trainFile) form.append('training', trainFile);
      form.append('label', label);
      form.append('in_domain', inDomain);
      form.append('borderline', borderline);
      form.append('max_redock_rmsd', maxRmsd);
      const detail = await api.runAiddUpload(form);
      applyRun(detail);
      setShowUpload(false);
    } catch (err) {
      setError(err instanceof Error ? `上传审计失败：${err.message}` : '上传审计失败。');
    } finally {
      setBusy(false);
    }
  };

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
      { id: 'in', label: '1. 输入候选分子', count: c.input_molecules, note: '原始 CSV 全部条目', final: false },
      {
        id: 'qc',
        label: '2. 合法有机小分子',
        count: validSmall,
        note: `剔除非法 ${c.invalid_smiles} · 盐 ${c.multicomponent_excluded} · 非小分子 ${c.non_small_molecule_excluded}`,
        final: false,
      },
      {
        id: 'dedup',
        label: '3. 结构去重与防泄漏',
        count: uniqueNoLeak,
        note: `剔除重复 ${c.duplicates_excluded} · 训练集重叠 ${c.training_overlap_excluded}`,
        final: false,
      },
      {
        id: 'pains',
        label: '4. PAINS 洁净通过',
        count: painsClean,
        note: `拦截 PAINS 风险 ${c.pains_excluded}`,
        final: false,
      },
      {
        id: 'ad',
        label: '5. 适用域 (AD) 达标',
        count: inDomainOrBorder,
        note: `拦截域外 OOD ${c.ood_excluded}`,
        final: false,
      },
      {
        id: 'rec',
        label: '6. 推荐进入对接/MD',
        count: c.recommended,
        note: `总通过率 ${((c.recommended / total) * 100).toFixed(1)}%`,
        final: true,
      },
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
    <section className="aidd-workbench" aria-label="AIDD 分子审计工作台">
      <header className="aidd-header">
        <div className="aidd-header-meta">
          <span className="aidd-overline">AIDD CANDIDATE TRIAGE · DETERMINISTIC GUARDRAILS</span>
          <h2>AIDD 分子筛选与适用域审计台</h2>
          <p>
            借鉴 LiveDesign / Benchling 科学筛选台设计：由确定性化学引擎完成 SMILES 清洗、6 轮 WL
            结构级防泄漏去重、图模式 PAINS 过滤与最近邻 Tanimoto 适用域门控，绝不由 LLM 猜测分子属性。
          </p>
        </div>
        <div className="aidd-actions">
          <button
            type="button"
            className="aidd-btn-primary"
            disabled={busy}
            onClick={() => void handleDemo()}
          >
            {busy ? '审计执行中…' : '运行 ABL1 激酶示例审计'}
          </button>
          <button
            type="button"
            className="aidd-btn-secondary"
            disabled={busy}
            onClick={() => setShowUpload((v) => !v)}
          >
            {showUpload ? '收起上传表单' : '上传自定义 CSV'}
          </button>
          {runs.length > 0 && (
            <select
              aria-label="切换历史审计记录"
              className="aidd-history-select"
              value={active?.run_id ?? ''}
              onChange={(e) => void handleSelectHistory(e.target.value)}
            >
              {runs.map((item) => (
                <option key={item.run_id} value={item.run_id}>
                  {item.label} ({item.counts.recommended}/{item.counts.input_molecules})
                </option>
              ))}
            </select>
          )}
        </div>
      </header>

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

      {layerTab === 'splits' && (
        <section className="aidd-layer-panel" aria-label="Layer 1 模型划分与偏移归因">
          {!splitEval ? (
            <div className="aidd-empty">
              <p>{busy ? '正在加载 ABL1 13 折划分基准…' : '点击加载已核实的 ABL1_OpenCADD 13 折划分基准与来源偏差归因。'}</p>
              <button type="button" className="aidd-btn-primary" disabled={busy} onClick={() => void loadSplitEval()}>
                加载 ABL1 划分评测
              </button>
            </div>
          ) : (
            <div className="aidd-eval-stack">
              <div className={`aidd-callout ${splitEval.architecture_inversion.detected ? 'is-warn' : ''}`}>
                <strong>{splitEval.architecture_inversion.detected ? '检测到分布偏移架构反转' : '未检测到架构反转'}</strong>
                <p>{splitEval.architecture_inversion.summary}</p>
                <small>{splitEval.evidence_boundary.note}</small>
              </div>

              <div className="aidd-eval-table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>划分方式</th>
                      <th>模型架构</th>
                      <th>样本量</th>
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
                        <td className="aidd-mono">
                          {m.out_of_ad_rate == null ? '—' : `${(m.out_of_ad_rate * 100).toFixed(1)}%`}
                        </td>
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
                      <th>样本量</th>
                      <th>MAE</th>
                      <th>Mean Bias</th>
                      <th>Debiased MAE</th>
                      <th>|Bias|/MAE</th>
                      <th>主导误差模式</th>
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
          )}
        </section>
      )}

      {layerTab === 'md' && (
        <section className="aidd-layer-panel" aria-label="Layer 3 MD 稳定性与 MM-GBSA 物理对比">
          {!mdAudit ? (
            <div className="aidd-empty">
              <p>{busy ? '正在加载 3.2 ns Amber 18 MD 审计…' : '点击加载已核实的 ABL1 3.2 ns 显式水 MD 与 MM-GBSA 物理审计。'}</p>
              <button type="button" className="aidd-btn-primary" disabled={busy} onClick={() => void loadMdAudit()}>
                加载 MD / MM-GBSA 物理审计
              </button>
            </div>
          ) : (
            <div className="aidd-eval-stack">
              <div className="aidd-callout is-warn">
                <strong>物理证据边界护栏</strong>
                <p>{mdAudit.evidence_boundary.note}</p>
              </div>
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
                      <div><dt>Net Polar (ΔEEL+ΔEGB)</dt><dd>{c.net_polar_kcal > 0 ? `+${c.net_polar_kcal.toFixed(2)}` : c.net_polar_kcal.toFixed(2)}</dd></div>
                      <div><dt>MM-GBSA ΔG_bind</dt><dd>{c.dg_bind.toFixed(2)} kcal/mol</dd></div>
                      <div><dt>Vina 对接</dt><dd>{c.vina_score == null ? '—' : `${c.vina_score.toFixed(2)}`}</dd></div>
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
          )}
        </section>
      )}

      {layerTab === 'triage' && showUpload && (
        <form className="aidd-upload-card" onSubmit={(e) => void handleUpload(e)}>
          <label>
            批次名称
            <input type="text" value={label} onChange={(e) => setLabel(e.target.value)} />
          </label>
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
          <label>
            In-Domain Tanimoto 阈值
            <input
              type="number"
              step="0.05"
              min="0.1"
              max="1"
              value={inDomain}
              onChange={(e) => setInDomain(e.target.value)}
            />
          </label>
          <label>
            Borderline Tanimoto 阈值
            <input
              type="number"
              step="0.05"
              min="0.05"
              max="1"
              value={borderline}
              onChange={(e) => setBorderline(e.target.value)}
            />
          </label>
          <label>
            重对接 RMSD 上限 (Å)
            <input
              type="number"
              step="0.1"
              min="0.5"
              max="10"
              value={maxRmsd}
              onChange={(e) => setMaxRmsd(e.target.value)}
            />
          </label>
          <button type="submit" className="aidd-btn-primary" disabled={busy}>
            提交确定性审计
          </button>
        </form>
      )}

      {layerTab === 'triage' && (!active ? (
        <div className="aidd-empty-hero">
          <h3>尚未载入 AIDD 分子审计批次</h3>
          <p>
            点击上方「运行 ABL1 激酶示例审计」即可立即查看 10 个典型候选分子（含伊马替尼类似物、训练集泄漏、高分域外陷阱与
            PAINS 假阳性）的漏斗统计、适用域刻度条与 SHA-256 证据链。
          </p>
        </div>
      ) : (
        <>
          <div className="aidd-provenance" aria-label="证据边界与产物溯源">
            <div className="aidd-provenance-meta">
              <span className="aidd-backend-badge" title="实际使用的确定性化学计算后端">
                backend: {active.chemistry_backend}
              </span>
              <span className="aidd-hash-chip">
                candidates SHA-256: {shortHash(active.inputs.candidates_sha256)}
              </span>
              <span className="aidd-hash-chip">
                training SHA-256: {shortHash(active.inputs.training_sha256)}
              </span>
            </div>
            <div className="aidd-downloads">
              <a href={api.aiddArtifactUrl(active.run_id, 'aidd_audit_results.csv')} download>
                下载 CSV 结果表
              </a>
              <a href={api.aiddArtifactUrl(active.run_id, 'aidd_audit_report.md')} download>
                下载 Markdown 报告
              </a>
              <a href={api.aiddArtifactUrl(active.run_id, 'manifest.json')} download>
                下载 SHA-256 Manifest
              </a>
            </div>
          </div>

          <section className="aidd-funnel" aria-label="分子筛选漏斗">
            {funnelSteps.map((step) => {
              const pct = Math.min(
                100,
                Math.round((step.count / Math.max(1, active.counts.input_molecules)) * 100),
              );
              return (
                <article
                  key={step.id}
                  className={`aidd-funnel-step${step.final ? ' is-final' : ''}`}
                >
                  <span className="aidd-funnel-label">{step.label}</span>
                  <strong className="aidd-funnel-count">{step.count}</strong>
                  <div className="aidd-funnel-bar">
                    <i style={{ width: `${pct}%` }} />
                  </div>
                  <span className="aidd-funnel-sub">{step.note}</span>
                </article>
              );
            })}
          </section>

          <div className="aidd-toolbar">
            <div className="aidd-filter-chips" role="group" aria-label="按决策状态筛选">
              {(
                [
                  ['ALL', '全部'],
                  ['RECOMMEND', '推荐候选'],
                  ['REVIEW', '待人工复核'],
                  ['OOD', '域外拦截'],
                  ['PAINS', 'PAINS 拦截'],
                  ['LEAKAGE', '重复/泄漏'],
                  ['QC', 'QC 剔除'],
                ] as const
              ).map(([id, text]) => (
                <button
                  key={id}
                  type="button"
                  className="aidd-chip"
                  aria-pressed={bucket === id}
                  onClick={() => setBucket(id)}
                >
                  {text} ({filterCounts[id]})
                </button>
              ))}
            </div>
            <input
              type="search"
              className="aidd-search"
              placeholder="搜索 Molecule ID / SMILES / 风险标签…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>

          <div className="aidd-grid-layout">
            <div className="aidd-table-wrap">
              <table className="aidd-table">
                <thead>
                  <tr>
                    <th>Molecule ID</th>
                    <th>决策状态</th>
                    <th>Tanimoto 适用域 (AD)</th>
                    <th>pIC50 / Vina</th>
                    <th>MW / Lipinski</th>
                    <th>PAINS</th>
                    <th>风险警报</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredRows.map((row) => {
                    const simPct =
                      row.max_tanimoto == null ? 0 : Math.min(100, Math.round(row.max_tanimoto * 100));
                    return (
                      <tr
                        key={row.molecule_id}
                        className={selectedRow?.molecule_id === row.molecule_id ? 'is-selected' : ''}
                        onClick={() => setSelectedId(row.molecule_id)}
                      >
                        <td>
                          <strong className="aidd-mono">{row.molecule_id}</strong>
                        </td>
                        <td>
                          <span className="aidd-decision" data-decision={row.decision}>
                            {decisionLabels[row.decision]}
                          </span>
                        </td>
                        <td>
                          <div className="aidd-ad-meter">
                            <span className="aidd-mono">
                              {row.max_tanimoto == null ? '—' : row.max_tanimoto.toFixed(3)}{' '}
                              <small>{row.applicability_domain}</small>
                            </span>
                            <div className="aidd-ad-track" aria-hidden="true">
                              <div
                                className="aidd-ad-fill"
                                data-tier={row.applicability_domain}
                                style={{ width: `${simPct}%` }}
                              />
                              <span
                                className="aidd-ad-tick"
                                style={{ left: `${active.thresholds.borderline_tanimoto * 100}%` }}
                              />
                              <span
                                className="aidd-ad-tick"
                                style={{ left: `${active.thresholds.in_domain_tanimoto * 100}%` }}
                              />
                            </div>
                          </div>
                        </td>
                        <td className="aidd-mono">
                          {fmtNum(row.predicted_pic50, 2)} / {fmtNum(row.vina_score, 1)}
                        </td>
                        <td className="aidd-mono">
                          {fmtNum(row.molecular_weight, 1)} Da
                          {row.lipinski_violations != null && (
                            <small> · Ro5:{row.lipinski_violations}</small>
                          )}
                        </td>
                        <td>
                          {row.pains_clean === null
                            ? '—'
                            : row.pains_clean
                              ? 'Clean'
                              : row.pains_alerts.join(', ')}
                        </td>
                        <td>
                          <div className="aidd-flag-list">
                            {row.audit_flags.length === 0 ? (
                              <span>—</span>
                            ) : (
                              row.audit_flags.map((flag) => (
                                <span key={flag} className="aidd-flag">
                                  {flag}
                                </span>
                              ))
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                  {filteredRows.length === 0 && (
                    <tr>
                      <td colSpan={7}>当前筛选条件下没有匹配分子。</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            {selectedRow && (
              <aside className="aidd-inspector" aria-label="分子审计详情">
                <div>
                  <span className="aidd-overline">MOLECULE INSPECTOR</span>
                  <h3 className="aidd-mono">{selectedRow.molecule_id}</h3>
                </div>
                <span className="aidd-decision" data-decision={selectedRow.decision}>
                  {decisionLabels[selectedRow.decision]}
                </span>
                <div>
                  <small className="aidd-funnel-label">SMILES 结构</small>
                  <div className="aidd-smiles-box">{selectedRow.smiles}</div>
                </div>
                <dl className="aidd-kv-grid">
                  <div>
                    <dt>分子量 (MW)</dt>
                    <dd>{fmtNum(selectedRow.molecular_weight, 2)} Da</dd>
                  </div>
                  <div>
                    <dt>重原子 / 环数</dt>
                    <dd>
                      {selectedRow.heavy_atoms ?? '—'} / {selectedRow.ring_count ?? '—'}
                    </dd>
                  </div>
                  <div>
                    <dt>HBD / HBA</dt>
                    <dd>
                      {selectedRow.hbd ?? '—'} / {selectedRow.hba ?? '—'}
                    </dd>
                  </div>
                  <div>
                    <dt>最大 Tanimoto</dt>
                    <dd>{fmtNum(selectedRow.max_tanimoto, 4)}</dd>
                  </div>
                  <div>
                    <dt>最近邻训练分子</dt>
                    <dd className="aidd-mono">{selectedRow.nearest_train_id ?? '—'}</dd>
                  </div>
                  <div>
                    <dt>Redock RMSD</dt>
                    <dd>
                      {selectedRow.redock_rmsd == null ? '—' : `${selectedRow.redock_rmsd} Å`}
                    </dd>
                  </div>
                </dl>
                {selectedRow.canonical_key && (
                  <div>
                    <small className="aidd-funnel-label">结构哈希（置换不变 WL / Canonical Key）</small>
                    <div className="aidd-smiles-box">{selectedRow.canonical_key}</div>
                  </div>
                )}
                {selectedRow.audit_flags.length > 0 && (
                  <div>
                    <small className="aidd-funnel-label">确定性审计风险标记</small>
                    <div className="aidd-flag-list">
                      {selectedRow.audit_flags.map((flag) => (
                        <span key={flag} className="aidd-flag">
                          {flag}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </aside>
            )}
          </div>
        </>
      ))}
    </section>
  );
}
