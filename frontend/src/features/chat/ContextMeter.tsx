import { useEffect, useId, useRef, useState } from "react";
import { ApiClient, ApiError } from "../../api/client";
import type { ContextUsage } from "../../api/types";

type Props = {
  api: ApiClient; conversationId: string; profileId?: string | null; text: string;
  datasetIds: string[]; refreshKey: string; busy?: boolean; live?: ContextUsage | null;
};
const number = (value: number) => value.toLocaleString("en-US");

export function ContextMeter({ api, conversationId, profileId, text, datasetIds, refreshKey, busy, live }: Props) {
  const id = useId();
  const [reading, setReading] = useState<ContextUsage | null>(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState(false);
  const [retry, setRetry] = useState(0);
  const [compacting, setCompacting] = useState(false);
  const [compactionNote, setCompactionNote] = useState("");
  const identity = `${conversationId}:${profileId}`;
  const current = useRef(identity);
  const generation = useRef(0);
  current.current = identity;
  const latestDraft = useRef({ text, datasetIds });
  latestDraft.current = { text, datasetIds };
  useEffect(() => { current.current = identity; generation.current++; setCompacting(false); setCompactionNote(""); return () => { current.current = ""; }; }, [identity]);
  async function compact() {
    if (!profileId || compacting || busy) return;
    const selected = identity;
    const version = generation.current;
    const active = () => current.current === selected && generation.current === version;
    setCompacting(true); setCompactionNote("");
    try {
      const result = await api.compactContext(conversationId, profileId);
      if (!active()) return;
      setCompactionNote(`压缩完成：${number(result.before_tokens)} → ${number(result.after_tokens)} token，原文保留。`);
      const draft = latestDraft.current;
      const preview = await api.contextPreview(conversationId, draft.text, draft.datasetIds, profileId);
      if (active() && latestDraft.current.text === draft.text &&
        latestDraft.current.datasetIds.join(",") === draft.datasetIds.join(",")) setReading(preview);
    } catch {
      if (active()) setCompactionNote("压缩失败，已保留聊天记录。");
    } finally { if (active()) setCompacting(false); }
  }
  const datasets = datasetIds.join(",");
  useEffect(() => {
    let current = true;
    setReading(null); setError("");
    if (!profileId || busy) return;
    const timer = setTimeout(() => {
      void api.contextPreview(conversationId, text, datasets ? datasets.split(",") : [], profileId)
        .then(value => { if (current) setReading(value); })
        .catch(cause => { if (current) setError(cause instanceof ApiError ? cause.code : "CONTEXT_UNAVAILABLE"); });
    }, 300);
    return () => { current = false; clearTimeout(timer); };
  }, [api, conversationId, profileId, text, datasets, refreshKey, retry, busy]);

  const value = busy && live?.profile_id === profileId ? live : reading;
  const percent = value?.ratio == null ? null : Math.round(value.ratio * 100);
  const label = !profileId ? "上下文：请选择模型" : error ? "上下文计量失败，点击重试"
    : !value ? "正在估算上下文" : percent == null ? "上下文容量未知" : `上下文额度：${percent}%，估算`;
  const tone = value?.over_budget ? "over" : value?.threshold_reached ? "high" : (value?.ratio ?? 0) >= 0.7 ? "warn" : "normal";
  return <div className={`context-meter ${tone}`} onKeyDown={event => { if (event.key === "Escape") setOpen(false); }}>
    <button className="context-ring-button" type="button" aria-label={label} title={label}
      aria-expanded={open} aria-controls={id} onClick={() => { if (error) setRetry(value => value + 1); else setOpen(value => !value); }}>
      <svg viewBox="0 0 36 36" aria-hidden="true"><circle className="context-ring-track" cx="18" cy="18" r="15" />
        <circle className="context-ring-value" cx="18" cy="18" r="15" pathLength="100"
          strokeDasharray={`${Math.max(0, Math.min(100, percent ?? 0))} 100`} /></svg>
      <span>{error ? "!" : percent == null ? "?" : `${percent}%`}</span>
    </button>
    {open && <section id={id} className="context-details" aria-label="上下文额度详情">
      <header><strong>上下文额度</strong><button type="button" aria-label="关闭额度详情" onClick={() => setOpen(false)}>×</button></header>
      {(compacting || compactionNote || value?.compaction_status) && <p role="status">{compacting ? "正在压缩上下文。" : compactionNote || (value?.compaction_status === "RUNNING" ? "正在自动压缩上下文。" : value?.compaction_status === "SUCCEEDED" ? `压缩完成：${number(value.before_tokens ?? 0)} → ${number(value.after_tokens ?? 0)} token。` : "压缩失败，已保留聊天记录。")}</p>}
      {!value ? <p>{profileId ? "等待计量结果。" : "选择模型后显示上下文估算。"}</p> : <>
        <p>预计输入 {number(value.estimated_input_tokens)} / {number(value.effective_input_budget)} token</p>
        <p>模型窗口 {value.context_window == null ? "未知" : number(value.context_window)}</p>
        {value.compression_enabled && <button type="button" disabled={busy || compacting || value.context_window == null}
          onClick={() => void compact()}>{compacting ? "正在压缩…" : "压缩当前聊天"}</button>}
        {value.over_budget && <p role="status">已超出输入预算，请缩短消息或开启新聊天。</p>}
        <p>{value.compression_enabled ? "达到阈值后自动压缩。原始聊天记录保留。" : "自动压缩尚未启用。"}</p>
      </>}
    </section>}
    {error && <span className="sr-only" role="status">{error === "CONTEXT_HISTORY_TOO_LARGE" ? "历史超过本次读取上限，请另开聊天；未裁掉历史。" : "上下文估算暂不可用，可点击重试；消息输入保留。"}</span>}
  </div>;
}
