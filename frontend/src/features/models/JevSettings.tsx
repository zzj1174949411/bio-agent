import { useEffect, useRef, useState } from "react";
import {
  jevModels, jevRoutingApi, JevSettingsFailure, type JevModel, type JevSettings as Settings,
} from "../../api/jevRouting";

const statusLabel: Record<Settings["status"], string> = {
  disabled: "Jev 已关闭，将使用原路由。",
  missing_credential: "缺少 TypeSafe 凭据，将使用原路由。",
  secret_store_unavailable: "系统凭据库不可用，将使用原路由。",
  configured: "Jev 已配置。",
};

export function JevSettings({ api = jevRoutingApi }: { api?: typeof jevRoutingApi }) {
  const [settings, setSettings] = useState<Settings>();
  const [enabled, setEnabled] = useState(false);
  const [model, setModel] = useState<JevModel>(jevModels[0]);
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const controller = useRef<AbortController | null>(null);
  const writing = useRef(false);

  const load = (current: Settings) => {
    setSettings(current);
    setEnabled(current.enabled);
    setModel(current.model);
  };

  useEffect(() => {
    const request = new AbortController();
    controller.current = request;
    void api.get(request.signal).then(current => {
      if (!request.signal.aborted) load(current);
    }).catch(() => {
      if (!request.signal.aborted) setError("无法读取 Jev 设置。");
    });
    return () => request.abort();
  }, [api]);

  const apply = async (change: () => Promise<Settings>, updateDraft: boolean) => {
    if (writing.current) return;
    const request = controller.current;
    writing.current = true;
    setBusy(true);
    setError("");
    setKey("");
    try {
      const current = await change();
      if (request?.signal.aborted) return;
      if (updateDraft) load(current);
      else setSettings(current);
    } catch (failure) {
      if (request?.signal.aborted) return;
      if (failure instanceof JevSettingsFailure && failure.status === 409) {
        setError("Jev 设置已在其他窗口更新，请重新核对后保存。");
        try {
          const current = await api.get(request?.signal);
          if (!request?.signal.aborted) load(current);
        } catch {
          if (!request?.signal.aborted) setError("无法重新读取 Jev 设置。");
        }
      } else {
        setError("无法保存 Jev 设置或凭据，请检查本机凭据库。");
      }
    } finally {
      writing.current = false;
      if (!request?.signal.aborted) setBusy(false);
    }
  };

  return <section className="card settings" aria-labelledby="jev-routing-heading">
    <h2 id="jev-routing-heading">TypeSafe Jev 意图路由</h2>
    <p className="hint">启用后，TypeSafe 会收到当前消息和可用能力标记，用于选择回答方式。</p>
    {settings && <>
      <p role="status">{statusLabel[settings.status]}</p>
      <label><input type="checkbox" checked={enabled} disabled={busy}
        onChange={event => setEnabled(event.target.checked)} />启用 Jev 意图路由</label>
      <label>Jev 型号
        <select value={model} disabled={busy} onChange={event => setModel(event.target.value as JevModel)}>
          {jevModels.map(value => <option key={value}>{value}</option>)}
        </select>
      </label>
      <button type="button" disabled={busy || (enabled === settings.enabled && model === settings.model)}
        onClick={() => void apply(() => api.save({ enabled, model }, settings.revision), true)}>
        保存 Jev 设置
      </button>
      <label>TypeSafe API Key
        <input type="password" autoComplete="off" value={key} disabled={busy}
          onChange={event => setKey(event.target.value)} />
      </label>
      <p className="hint">{settings.credential_configured ? "凭据已保存在系统凭据库。" : "尚未保存凭据。"}</p>
      <div className="button-row">
        <button type="button" disabled={busy || !key}
          onClick={() => void apply(() => api.saveCredential(key, settings.revision), false)}>
          保存 TypeSafe 凭据
        </button>
        <button type="button" disabled={busy || !settings.credential_configured}
          onClick={() => void apply(() => api.clearCredential(settings.revision), false)}>
          清除 TypeSafe 凭据
        </button>
      </div>
      {settings.credential_cleanup_pending && <p className="hint">旧凭据已停用，等待系统凭据库清理。</p>}
    </>}
    {!settings && !error && <p role="status">正在读取 Jev 设置…</p>}
    {error && <p role="alert" className="error">{error}</p>}
  </section>;
}
