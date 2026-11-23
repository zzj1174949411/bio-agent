import { Fragment, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import type { GeoImportState, GeoSearchState, GeoSelection, GeoSourceState, Message, ToolApprovalRequest } from "../../api/types";
import { SafeMarkdown } from "../../components/SafeMarkdown";
import { ToolApprovalCard } from "../extensions/ToolApprovalCard";
import { GeoImportProgress } from "../geo/GeoImportProgress";
import { GeoSearchResults } from "../geo/GeoSearchResults";
import { GeoSourceCard } from "../geo/GeoSourceCard";
import { SampleMapping } from "../geo/SampleMapping";
import { ApiClient } from "../../api/client";
import { KnowledgeAnswer } from "../knowledge/KnowledgeAnswer";

type GeoWorkbench = { turnId?: string | null; sourceTurnId?: string | null; search: GeoSearchState | null; source: GeoSourceState | null; imported: GeoImportState | null; onSearchSelect: (accession: string, revision: number) => void; onSearchNext: (pageToken: string, revision: number) => void; onSearchCancel: () => void; onSearchRetry: () => void; onConfirm: (candidateId: string, confirmedUnknown: boolean) => void; onCancel: () => void; onSelection: (selection: GeoSelection) => void; onBack: () => void; confirmedUnknown: boolean };

function resourceAnchor(messages: Message[], turnId?: string | null) {
  if (!turnId) return -1;
  const start = messages.findIndex(message => message.turn_id === turnId);
  if (start < 0) return -1;
  // A resumed turn can contain later user questions. Keep its resource in the initial exchange.
  const continuation = messages.findIndex((message, index) => index > start && message.role === "user");
  const end = continuation < 0 ? messages.length : continuation;
  return messages.map((message, index) => index < end ? message.turn_id : undefined).lastIndexOf(turnId);
}

export function ChatTimeline({ messages, geo, toolApproval, onToolDecision, api, conversationId, children, followRequest = 0 }: { followRequest?: number; children?: ReactNode; messages: Message[]; geo?: GeoWorkbench; toolApproval?: ToolApprovalRequest | null; onToolDecision?: (id: string, decision: "approve" | "deny", capabilityRevision: string, argumentsHash: string) => void; api?: ApiClient; conversationId?: string }) {
  const source = geo?.source?.source;
  const imported = geo?.imported;
  const selectedCandidate = source?.candidates.find((candidate) => candidate.id === imported?.candidate_id);
  const viewport = useRef<HTMLDivElement>(null);
  const content = useRef<HTMLDivElement>(null);
  const following = useRef(true);
  const previousFollow = useRef(followRequest);
  const [atBottom, setAtBottom] = useState(true);
  const toLatest = () => {
    following.current = true; setAtBottom(true);
    if (viewport.current) viewport.current.scrollTop = viewport.current.scrollHeight;
  };
  useLayoutEffect(() => {
    if (previousFollow.current !== followRequest) { previousFollow.current = followRequest; following.current = true; }
    if (following.current) toLatest();
  }, [messages, geo, children, followRequest]);
  useLayoutEffect(() => {
    if (typeof ResizeObserver === "undefined" || !content.current) return;
    const observer = new ResizeObserver(() => { if (following.current) toLatest(); });
    observer.observe(content.current);
    return () => observer.disconnect();
  }, []);
  const anchor = resourceAnchor(messages, geo?.turnId);
  const latestQuestion = messages.map(message => message.role).lastIndexOf("user");
  const searchCard = <>{geo?.search && <GeoSearchResults search={geo.search} collapsed={anchor < 0 ? messages.length > 0 : latestQuestion > anchor} onSelect={geo.onSearchSelect} onNext={geo.onSearchNext} onCancel={geo.onSearchCancel} onRetry={geo.onSearchRetry} />}</>;
  const sourceAnchor = resourceAnchor(messages, geo?.sourceTurnId ?? geo?.turnId);
  const sourceCards = <>{geo?.source && geo.source.status === "AWAITING_SELECTION" && (!imported || ["CANCELLED", "FAILED"].includes(imported.status)) && <GeoSourceCard accession={source?.accession ?? geo.source.accession} title={source?.title} organisms={source?.organisms} platforms={source?.platforms} candidates={source?.candidates ?? []} onConfirm={geo.onConfirm} />}{imported && imported.status !== "AWAITING_MAPPING" && <GeoImportProgress status={imported.status} bytesDownloaded={imported.bytes_downloaded ?? 0} totalBytes={selectedCandidate?.size_bytes ?? null} errorCode={imported.error_code} onCancel={geo.onCancel} />}{source && imported?.status === "AWAITING_MAPPING" && <SampleMapping source={source} imported={imported} errorCode={imported.error_code} confirmedRawType={geo.confirmedUnknown} requiresRawConfirmation={selectedCandidate?.data_kind === "UNKNOWN"} onSubmit={geo.onSelection} onBack={geo.onBack} />}</>;
  return <div className="timeline-shell"><div className="timeline" aria-live="polite" ref={viewport} onScroll={() => {
    const element = viewport.current;
    if (!element) return;
    const nearBottom = element.scrollHeight - element.scrollTop - element.clientHeight < 64;
    following.current = nearBottom; setAtBottom(nearBottom);
  }}><div ref={content}>
    {anchor < 0 && searchCard}{sourceAnchor < 0 && sourceCards}
    {messages.length === 0 ? <p className="empty">开始一段可审计的分析对话</p> : messages.map((message, index) => <Fragment key={message.id}><article className={`message ${message.role}`}><small>{message.role === "user" ? "你" : "Bio-Agent"}</small><SafeMarkdown source={message.content} />{message.knowledge_ask_id && message.turn_id && api && conversationId && <KnowledgeAnswer api={api} conversationId={conversationId} turnId={message.turn_id} />}{message.partial && <span className="partial">生成中…</span>}</article>{index === anchor && searchCard}{index === sourceAnchor && sourceCards}</Fragment>)}
    {toolApproval && onToolDecision && <ToolApprovalCard request={toolApproval} onDecide={onToolDecision} />}{children}
  </div></div>{!atBottom && <button className="timeline-latest" type="button" onClick={toLatest}>查看最新消息</button>}</div>;
}
