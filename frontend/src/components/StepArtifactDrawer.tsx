import { useEffect, useState } from 'react';
import type { AiddMdAuditReport, AiddPocket3D, AiddSplitEvalReport } from '../api/aidd';
import type { ApiClient } from '../api/client';
import type {
  SelectedArtifactRef,
  StepArtifactGroup,
  StepArtifactItem,
} from '../api/stepArtifacts';
import { MdEnergyChart, SourceBiasBarChart, SplitInversionChart } from '../features/control-center/AiddCharts';
import { PocketViewer3D } from '../features/control-center/PocketViewer3D';
import './step-artifact-drawer.css';

interface StepArtifactDrawerProps {
  api: ApiClient;
  steps: StepArtifactGroup[];
  selectedRefs: SelectedArtifactRef[];
  onToggleSelect: (ref: SelectedArtifactRef) => void;
  onAskAgentAudit: (refs: SelectedArtifactRef[]) => void;
  onClose: () => void;
}

function parseCsvObjects(text: string): Array<Record<string, string>> {
  const lines = text.split(/\r?\n/).filter((l) => l.trim().length > 0);
  if (lines.length < 2) return [];
  const parseLine = (line: string) => {
    const cells: string[] = [];
    let cur = '';
    let quoted = false;
    for (let i = 0; i < line.length; i++) {
      const ch = line[i];
      if (ch === '"') {
        if (quoted && line[i + 1] === '"') {
          cur += '"';
          i++;
        } else {
          quoted = !quoted;
        }
      } else if (ch === ',' && !quoted) {
        cells.push(cur);
        cur = '';
      } else {
        cur += ch;
      }
    }
    cells.push(cur);
    return cells;
  };
  const header = parseLine(lines[0]).map((h) => h.trim());
  return lines.slice(1, 51).map((line) => {
    const vals = parseLine(line);
    const obj: Record<string, string> = {};
    header.forEach((key, idx) => {
      obj[key] = (vals[idx] ?? '').trim();
    });
    return obj;
  });
}

function computeMpoScore(
  row: Record<string, string>,
  weights: { pic50: number; ad: number; vina: number; safety: number },
): number {
  const sum = weights.pic50 + weights.ad + weights.vina + weights.safety;
  if (sum <= 0) return 0;
  const pic50Raw = Number.parseFloat(row.predicted_pic50 ?? '');
  const adRaw = Number.parseFloat(row.max_tanimoto ?? '');
  const vinaRaw = Number.parseFloat(row.vina_score ?? '');
  const lipRaw = Number.parseInt(row.lipinski_violations ?? '0', 10);

  const pic50Norm = Number.isFinite(pic50Raw) ? Math.max(0, Math.min(1, (pic50Raw - 4) / 5)) : 0.5;
  const adNorm = Number.isFinite(adRaw) ? Math.max(0, Math.min(1, adRaw)) : 0.5;
  const vinaNorm = Number.isFinite(vinaRaw) ? Math.max(0, Math.min(1, (-vinaRaw - 4) / 10)) : 0.5;
  const painsClean = (row.pains_clean ?? 'True').toLowerCase() !== 'false';
  const overlap = (row.in_training_set ?? 'False').toLowerCase() === 'true';
  const safetyNorm =
    !painsClean || overlap || (row.decision ?? '').startsWith('REJECT')
      ? 0.05
      : Math.max(0.2, 1 - (Number.isFinite(lipRaw) ? lipRaw : 0) * 0.25);

  const weighted =
    (pic50Norm * weights.pic50 +
      adNorm * weights.ad +
      vinaNorm * weights.vina +
      safetyNorm * weights.safety) /
    sum;
  return Math.round(weighted * 100);
}

function RichArtifactPreview({
  api,
  item,
}: {
  api: ApiClient;
  item: StepArtifactItem;
}) {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [text, setText] = useState('');
  const [imageUrl, setImageUrl] = useState('');
  const [activeMolIdx, setActiveMolIdx] = useState(0);
  const [mpoWeights, setMpoWeights] = useState({ pic50: 35, ad: 30, vina: 20, safety: 15 });

  useEffect(() => {
    const controller = new AbortController();
    let blobUrl = '';
    setLoading(true);
    setError('');
    setText('');
    setImageUrl('');
    setActiveMolIdx(0);

    void api
      .readArtifact(item.download_url, controller.signal)
      .then(async ({ blob, type }) => {
        if (controller.signal.aborted) return;
        if (item.preview_kind === 'image' || type.startsWith('image/')) {
          blobUrl = URL.createObjectURL(blob);
          setImageUrl(blobUrl);
        } else {
          setText(await blob.text());
        }
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setError(err instanceof Error ? err.message : '预览读取失败');
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => {
      controller.abort();
      if (blobUrl) URL.revokeObjectURL(blobUrl);
    };
  }, [api, item.download_url, item.preview_kind]);

  if (loading) return <p className="sad-muted">正在加载产物预览...</p>;
  if (error) return <p role="alert" className="sad-error">{error}</p>;

  if (imageUrl) {
    return <img className="sad-preview-img" src={imageUrl} alt={item.name} />;
  }

  if (item.preview_kind === 'aidd_molecules_2d') {
    const rawRows = parseCsvObjects(text);
    const rankedRows = rawRows
      .map((r) => ({ row: r, mpo: computeMpoScore(r, mpoWeights) }))
      .sort((a, b) => b.mpo - a.mpo);
    const activeEntry = rankedRows[activeMolIdx] ?? rankedRows[0];
    const active = activeEntry?.row;
    const smiles = active?.canonical_smiles || active?.smiles || active?.input_smiles || '';
    const molId = active?.molecule_id || 'MOLECULE';
    const wSum = Math.max(1, mpoWeights.pic50 + mpoWeights.ad + mpoWeights.vina + mpoWeights.safety);
    const pct = (v: number) => `${Math.round((v / wSum) * 100)}%`;

    return (
      <div className="sad-mol-preview">
        <div className="sad-mpo-box" aria-label="MPO 多目标权重重排">
          <div className="sad-mpo-head">
            <strong>MPO 多目标实时重排</strong>
            <div className="sad-mpo-presets">
              <button
                type="button"
                onClick={() => setMpoWeights({ pic50: 35, ad: 30, vina: 20, safety: 15 })}
              >
                均衡
              </button>
              <button
                type="button"
                onClick={() => setMpoWeights({ pic50: 15, ad: 50, vina: 10, safety: 25 })}
              >
                严格适用域
              </button>
              <button
                type="button"
                onClick={() => setMpoWeights({ pic50: 45, ad: 15, vina: 35, safety: 5 })}
              >
                高亲和力
              </button>
            </div>
          </div>
          <div className="sad-mpo-sliders">
            {(
              [
                ['pic50', 'pIC50 活性'],
                ['ad', 'Tanimoto AD'],
                ['vina', 'Vina 亲和力'],
                ['safety', 'PAINS/Ro5'],
              ] as const
            ).map(([key, label]) => (
              <label key={key} className="sad-mpo-slider">
                <span>
                  {label} <b>{pct(mpoWeights[key])}</b>
                </span>
                <input
                  type="range"
                  min={0}
                  max={100}
                  value={mpoWeights[key]}
                  onChange={(e) => {
                    const nextVal = Number(e.target.value);
                    setMpoWeights((prev) => ({ ...prev, [key]: nextVal }));
                    setActiveMolIdx(0);
                  }}
                />
              </label>
            ))}
          </div>
        </div>
        {active && smiles ? (
          <div className="sad-mol-card">
            <div className="sad-mol-card-head">
              <strong>{molId}</strong>
              <span className="sad-badge">
                MPO {activeEntry.mpo} · {active.decision || 'AUDITED'}
              </span>
            </div>
            <img
              className="sad-mol-svg"
              src={api.aiddDepictUrl(smiles, 300, 190)}
              alt={`${molId} 2D 化学结构`}
            />
            <div className="sad-mol-meta">
              {active.max_tanimoto ? <span>Tanimoto: {active.max_tanimoto}</span> : null}
              {active.logp ? <span>LogP: {active.logp}</span> : null}
              {active.tpsa ? <span>TPSA: {active.tpsa}</span> : null}
              {active.audit_flags ? <span>Flags: {active.audit_flags}</span> : null}
            </div>
          </div>
        ) : null}
        <div className="sad-table-wrap">
          <table className="sad-table">
            <thead>
              <tr>
                <th>分子 ID</th>
                <th>MPO</th>
                <th>决策</th>
                <th>Tanimoto</th>
              </tr>
            </thead>
            <tbody>
              {rankedRows.map(({ row: r, mpo }, idx) => (
                <tr
                  key={`${r.molecule_id ?? idx}-${idx}`}
                  className={idx === activeMolIdx ? 'is-active' : undefined}
                  onClick={() => setActiveMolIdx(idx)}
                >
                  <td>{r.molecule_id || `Row ${idx + 1}`}</td>
                  <td>
                    <strong>{mpo}</strong>
                  </td>
                  <td>{r.decision || '—'}</td>
                  <td>{r.max_tanimoto || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    );
  }

  if (item.preview_kind === 'pocket_3d') {
    try {
      const pocket = JSON.parse(text) as AiddPocket3D;
      return (
        <PocketViewer3D
          pocket={pocket}
          busy={false}
          onUploadPdb={() => undefined}
          onResetDemo={() => undefined}
        />
      );
    } catch {
      return <pre className="sad-pre">{text.slice(0, 3000)}</pre>;
    }
  }

  if (item.preview_kind === 'aidd_split_chart') {
    try {
      const report = JSON.parse(text) as AiddSplitEvalReport;
      return (
        <div className="sad-charts">
          <SplitInversionChart rows={report.split_metrics ?? []} />
          <SourceBiasBarChart groups={report.source_bias_attribution ?? []} />
        </div>
      );
    } catch {
      return <pre className="sad-pre">{text.slice(0, 3000)}</pre>;
    }
  }

  if (item.preview_kind === 'aidd_md_chart') {
    try {
      const report = JSON.parse(text) as AiddMdAuditReport;
      return <MdEnergyChart complexes={report.complexes ?? []} />;
    } catch {
      return <pre className="sad-pre">{text.slice(0, 3000)}</pre>;
    }
  }

  if (item.preview_kind === 'html') {
    return (
      <iframe
        title={item.name}
        className="sad-iframe"
        sandbox=""
        srcDoc={
          '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data: blob:; style-src \'unsafe-inline\'">' +
          text
        }
      />
    );
  }

  return <pre className="sad-pre">{text.slice(0, 6000)}</pre>;
}

export function StepArtifactDrawer({
  api,
  steps,
  selectedRefs,
  onToggleSelect,
  onAskAgentAudit,
  onClose,
}: StepArtifactDrawerProps) {
  const [previewItem, setPreviewItem] = useState<StepArtifactItem | null>(null);

  const isSelected = (step: StepArtifactGroup, filename: string) =>
    selectedRefs.some(
      (r) =>
        r.source_kind === step.source_kind && r.run_id === step.run_id && r.filename === filename,
    );

  return (
    <aside className="sad-drawer" aria-label="步骤产物库">
      <header className="sad-header">
        <div>
          <span className="sad-eyebrow">STEP ARTIFACTS · SHA-256</span>
          <h2>步骤产物与可视化</h2>
        </div>
        <button type="button" className="sad-close" onClick={onClose}>
          关闭
        </button>
      </header>

      {selectedRefs.length > 0 ? (
        <div className="sad-selection-bar">
          <span>已勾选 {selectedRefs.length} 个产物文件</span>
          <button
            type="button"
            className="sad-audit-primary"
            onClick={() => onAskAgentAudit(selectedRefs)}
          >
            交给 Agent 审计所选文件
          </button>
        </div>
      ) : null}

      <div className="sad-body">
        {steps.length === 0 ? (
          <p className="sad-muted">
            当前对话尚未生成步骤产物。请在左侧「工具与流程」或聊天中运行生信 / AIDD 分析，每一步产物会自动出现在这里供预览、下载或交给 Agent 审计。
          </p>
        ) : (
          <div className="sad-step-list">
            {steps.map((step) => (
              <section key={`${step.source_kind}-${step.run_id}`} className="sad-step-card">
                <header className="sad-step-head">
                  <span className="sad-step-tag">Step {step.step_index}</span>
                  <strong>{step.title}</strong>
                  <span className="sad-badge">{step.status}</span>
                </header>
                <ul className="sad-file-list">
                  {step.artifacts.map((art) => {
                    const ref: SelectedArtifactRef = {
                      source_kind: step.source_kind,
                      run_id: step.run_id,
                      filename: art.name,
                      step_index: step.step_index,
                      sha256: art.sha256,
                    };
                    return (
                      <li key={art.name} className="sad-file-row">
                        <label className="sad-file-check">
                          <input
                            type="checkbox"
                            checked={isSelected(step, art.name)}
                            onChange={() => onToggleSelect(ref)}
                            aria-label={`选择 ${art.name}`}
                          />
                          <span className="sad-file-name">
                            <strong>{art.name}</strong>
                            <small>
                              {art.label}
                              {art.sha256 ? ` · ${art.sha256.slice(0, 8)}` : ''}
                            </small>
                          </span>
                        </label>
                        <div className="sad-file-actions">
                          <button
                            type="button"
                            aria-label={`预览 ${art.name}`}
                            onClick={() => setPreviewItem(art)}
                          >
                            预览
                          </button>
                          <a
                            href={art.download_url}
                            download={art.name}
                            aria-label={`下载 ${art.name}`}
                          >
                            下载
                          </a>
                          <button
                            type="button"
                            className="is-audit"
                            aria-label={`交给 Agent 审计 ${art.name}`}
                            onClick={() => onAskAgentAudit([ref])}
                          >
                            问 Agent 审计
                          </button>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </section>
            ))}
          </div>
        )}

        {previewItem ? (
          <section className="sad-preview-pane" aria-label="产物预览区">
            <header className="sad-preview-head">
              <strong>{previewItem.name}</strong>
              <button type="button" onClick={() => setPreviewItem(null)}>
                收起预览
              </button>
            </header>
            <RichArtifactPreview api={api} item={previewItem} />
          </section>
        ) : null}
      </div>
    </aside>
  );
}
