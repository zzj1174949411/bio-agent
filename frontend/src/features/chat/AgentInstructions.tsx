import { useEffect, useState } from "react";

type Props = { value: string; revision: number; onSave: (value: string, revision: number) => Promise<void> };

export function AgentInstructions({ value, revision, onSave }: Props) {
  const [text, setText] = useState(value);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { if (!dirty) setText(value); }, [value, dirty]);
  const bytes = new TextEncoder().encode(text).length;
  const save = async () => {
    if (saving || bytes > 8192) return;
    setSaving(true); setError("");
    try { await onSave(text, revision); setDirty(false); }
    catch { setError("保存失败，编辑内容已保留；请核对当前指令后重试。"); }
    finally { setSaving(false); }
  };
  return <details className="card"><summary>Agent 指令</summary>
    <label>Agent 指令<textarea aria-label="Agent 指令" value={text} disabled={saving}
      onChange={event => { setText(event.target.value); setDirty(true); }} /></label>
    <small>{bytes}/8192 字节 · 保存后下轮生效，当前任务继续使用原指令。</small>
    {error && <p role="alert">{error}</p>}
    <button disabled={saving || bytes > 8192 || !dirty} onClick={() => void save()}>保存指令</button>
    <button disabled={saving || !text} onClick={() => { setText(""); setDirty(true); }}>清除指令</button>
  </details>;
}
