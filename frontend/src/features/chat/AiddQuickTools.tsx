import { useState } from 'react';
import type { ApiClient } from '../../api/client';

interface AiddQuickToolsProps {
  api: ApiClient;
  conversationId: string;
  onStepCreated: () => void;
}

export function AiddQuickTools({ api, conversationId, onStepCreated }: AiddQuickToolsProps) {
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');

  const runAction = async (label: string, fn: () => Promise<unknown>) => {
    setBusy(true);
    setError('');
    setStatus(`正在执行：${label}...`);
    try {
      await fn();
      setStatus(`已完成：${label}（产物已写入右侧「步骤产物库」，可直接预览、下载或交给 Agent 审计）`);
      onStepCreated();
    } catch (err) {
      setError(err instanceof Error ? err.message : `${label} 执行失败`);
      setStatus('');
    } finally {
      setBusy(false);
    }
  };

  const handleCsvUpload = async (file: File | null) => {
    if (!file) return;
    const form = new FormData();
    form.append('candidates', file);
    form.append('label', `候选库审计 · ${file.name}`);
    form.append('conversation_id', conversationId);
    await runAction(`分子库 CSV 审计 (${file.name})`, () => api.runAiddUpload(form));
  };

  const handlePdbUpload = async (file: File | null) => {
    if (!file) return;
    await runAction(`3D 口袋解析 (${file.name})`, () => api.runAiddPocketRun(conversationId, file));
  };

  return (
    <section className="aidd-quick-box" aria-label="AIDD 确定性工具快捷入口">
      <div>
        <strong>AIDD 药物发现 · 确定性工具（产出自动归入本对话步骤产物库）</strong>
      </div>
      <div className="aidd-quick-actions">
        <button
          type="button"
          disabled={busy}
          onClick={() => void runAction('ABL1 分子筛选与 ADMET 审计', () => api.runAiddDemo(conversationId))}
        >
          1. 分子筛选与 2D 结构 (ABL1 示例)
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => void runAction('模型划分偏移与架构反转评测', () => api.runAiddEvalDemo(conversationId))}
        >
          2. 划分偏移归因 (Layer 1)
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => void runAction('3.2 ns MD 与 MM-GBSA 物理审计', () => api.runAiddMdDemo(conversationId))}
        >
          3. MD / MM-GBSA 审计 (Layer 3)
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => void runAction('1IEP 3D 结合口袋解析', () => api.runAiddPocketRun(conversationId))}
        >
          4. 1IEP 3D 结合口袋与氢键
        </button>
      </div>
      <div className="aidd-quick-uploads">
        <label>
          上传候选库 CSV / SDF：
          <input
            type="file"
            accept=".csv,.sdf"
            disabled={busy}
            onChange={(e) => void handleCsvUpload(e.target.files?.[0] ?? null)}
          />
        </label>
        <label>
          上传 3D 复合物 PDB：
          <input
            type="file"
            accept=".pdb"
            disabled={busy}
            onChange={(e) => void handlePdbUpload(e.target.files?.[0] ?? null)}
          />
        </label>
      </div>
      {status ? <p className="sad-muted" role="status">{status}</p> : null}
      {error ? <p className="sad-error" role="alert">{error}</p> : null}
    </section>
  );
}
