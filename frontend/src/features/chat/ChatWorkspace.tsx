import { appendEvent, type WorkbenchEvent } from "../../api/events";
import { ensureOwnerSession, accessFailure } from "../../api/ownerSession";
import { EvidenceSelection } from "../knowledge/EvidenceSelection";
import { MatrixImport } from "./MatrixImport";
import { useEffect, useRef, useState } from "react";
import { ApiClient } from "../../api/client";
import type { Conversation, DatasetOption, GeoImportState, GeoSearchState, GeoSelection, GeoSourceState, McpServer, Message, ModelProfile, ToolApprovalRequest, ToolDescriptor, Turn } from "../../api/types";
import type { KnowledgeBase } from "../../api/knowledge";
import { FilePreviewProvider, useFilePreview } from "../../components/FilePreview";
import { StepArtifactDrawer } from "../../components/StepArtifactDrawer";
import type { SelectedArtifactRef, StepArtifactGroup } from "../../api/stepArtifacts";
import { AiddQuickTools } from "./AiddQuickTools";
import { ApprovalCard } from "../analysis/ApprovalCard";
import { modelFailure } from "../models/errors";
import { ChatTimeline } from "./ChatTimeline";
import { ClarificationCard } from "./ClarificationCard";
import { Composer } from "./Composer";
import { useRun } from "./useRun";
import { RunResultCard } from "./RunResultCard";
import { createGeoSearchSync } from "./geoSearchSync";
import { ContextMeter } from "./ContextMeter";
import { AgentInstructions } from "./AgentInstructions";
import { WorkflowCard, workflowFiles } from "../workflows/WorkflowCard";
import { useWorkflow } from "../workflows/useWorkflow";
import { ResearchPanel } from "../research/ResearchPanel";
import { ChatResearch } from "../research/ChatResearch";
import type { ContextUsage, TurnRouting } from "../../api/types";

export type ChatDraft = { text: string; counts: File | null; metadata: File | null; datasets: DatasetOption[]; selectedDatasetIds: string[]; selectedArtifacts?: SelectedArtifactRef[] };
export const emptyDraft = (): ChatDraft => ({ text: "", counts: null, metadata: null, datasets: [], selectedDatasetIds: [], selectedArtifacts: [] });
type Props = { api: ApiClient; conversation: Conversation; domainMode?: "all" | "omics" | "aidd"; profiles: ModelProfile[]; knowledgeBases: KnowledgeBase[]; draft: ChatDraft; onDraftChange: (draft: ChatDraft) => void; onConversationChange: (chat: Conversation) => void; onOpenSettings: () => void; onOpenKnowledge: () => void; tools?: ToolDescriptor[]; mcpServers?: McpServer[] };
function FilesToggle() { const preview = useFilePreview(); return <button onClick={() => preview?.openList()}>文件</button>; }

function ConversationSettings({ api, conversation, onSaved }: {
  api: ApiClient; conversation: Conversation; onSaved: (value: Conversation) => void;
}) {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const close = () => { setOpen(false); trigger.current?.focus(); };
  return <div className="conversation-settings">
    <button ref={trigger} aria-expanded={open} aria-haspopup="dialog" onClick={() => setOpen(value => !value)}>对话设置</button>
    {open && <section role="dialog" aria-label="对话设置" className="conversation-settings-panel" onKeyDown={event => {
      if (event.key === "Escape") { event.stopPropagation(); close(); }
    }}>
      <header><strong>对话设置</strong><button autoFocus aria-label="关闭对话设置" onClick={close}>关闭</button></header>
      <AgentInstructions key={conversation.id} value={conversation.agent_instructions ?? ""}
        revision={conversation.instructions_revision ?? 0} onSave={async (agent_instructions, expected_instructions_revision) => {
          await ensureOwnerSession(api);
          onSaved(await api.updateConversation(conversation.id, { agent_instructions, expected_instructions_revision }));
        }} />
    </section>}
  </div>;
}

const routeTitles: Record<NonNullable<TurnRouting["route"]>, string> = {
  llm: "普通回答", rag: "文献问答", chat_memory: "当前聊天回顾",
  controlled: "受控工具", rag_then_workflow: "文献问答与分析草案",
  clarify: "等待补充信息", legacy_actions: "生成模型动作", geo_selection: "GEO 序号选择",
  resume: "接续本轮", not_dispatched: "处理已停止",
};

const legacyReasons: Record<string, string> = {
  JEV_DISABLED: "Jev 已关闭", JEV_MISSING_CREDENTIAL: "Jev 未配置",
  JEV_SECRET_STORE_UNAVAILABLE: "系统凭据库不可用", JEV_AUTH: "TypeSafe 凭据验证失败",
  JEV_RATE_LIMIT: "TypeSafe 请求受限", JEV_TIMEOUT: "Jev 请求超时",
  JEV_INVALID_RESPONSE: "Jev 响应未通过校验", JEV_UNAVAILABLE: "TypeSafe 暂时不可用",
  JEV_REQUEST_REJECTED: "TypeSafe 拒绝了请求", JEV_INPUT_TOO_LARGE: "消息超出 Jev 路由上限",
  JEV_INPUT_CONTAINS_CREDENTIAL: "本轮消息未发送给 TypeSafe",
};

const workflowStages: Record<NonNullable<TurnRouting["workflow_status"]>, string> = {
  pending_evidence: "正在检索并核验论文引文",
  pending_plan: "正在根据已核验引用准备方案",
  awaiting_approval: "分析草案已生成，进度见审批卡",
  blocked: "未能生成分析草案",
  cancelled: "分析草案准备已取消",
};

function RoutingStatus({ routing }: { routing?: TurnRouting | null }) {
  if (!routing?.route) return null;
  const source = routing.source === "jev" ? "Jev" :
    routing.source === "legacy" ? "原路由" : "工作台";
  const reason = routing.source === "legacy" ? legacyReasons[routing.reason_code] : null;
  const stage = routing.workflow_status ? workflowStages[routing.workflow_status] : null;
  return <div className="turn-status" role="status" aria-label="本轮路由">
    <span>{source} · {routeTitles[routing.route]}</span>
    {reason && <small> · {reason}</small>}
    {stage && <p>{stage}</p>}
  </div>;
}

// Mounted by conversation ID: every request, stream and preview has one conversation owner.
export function ChatWorkspace({ api, conversation, domainMode = "all", profiles, knowledgeBases, draft, onDraftChange, onConversationChange, onOpenSettings, onOpenKnowledge, tools = [], mcpServers = [] }: Props) {
  const [ownerReady, setOwnerReady] = useState(false);
  const [showMatrix, setShowMatrix] = useState(false);
  const [showResearch, setShowResearch] = useState(false);
  const [showStepDrawer, setShowStepDrawer] = useState(false);
  const [stepGroups, setStepGroups] = useState<StepArtifactGroup[]>([]);
  const [messages, setMessages] = useState<Message[]>([]); const [turn, setTurn] = useState<Turn | null>(null); const turnRef = useRef<Turn | null>(null);
  const [geoSearch, setGeoSearch] = useState<GeoSearchState | null>(null); const [geoSource, setGeoSource] = useState<GeoSourceState | null>(null); const [geoImport, setGeoImport] = useState<GeoImportState | null>(null);
  const [geoDownloads, setGeoDownloads] = useState<GeoImportState[]>([]);
  const [researchRevision, setResearchRevision] = useState(0);
  const savedSource = useRef("");
  const [unknown, setUnknown] = useState(false); const [error, setError] = useState(""); const [saving, setSaving] = useState(false); const [uploading, setUploading] = useState(false); const [submitting, setSubmitting] = useState(false); const [validation, setValidation] = useState<Record<string, unknown> | null>(null);
  const alive = useRef(true); const requestVersion = useRef(0); const draftRef = useRef(draft); draftRef.current = draft; const updateRef = useRef(onDraftChange); updateRef.current = onDraftChange;
  const conversationRef = useRef(conversation); conversationRef.current = conversation;
  const openedAt = useRef(Date.now());
  const messageOrder = useRef(new Map<string, number>());
  const geoTurns = useRef(new Map<string, string>());
  const [geoTurnId, setGeoTurnId] = useState<string | null>(null);
  const [geoSourceTurnId, setGeoSourceTurnId] = useState<string | null>(null);
  const [followRequest, setFollowRequest] = useState(0);
  const [resuming, setResuming] = useState(false);
  const resumeRequests = useRef(new Map<string, string>());
  const [liveContext, setLiveContext] = useState<(ContextUsage & { turn_id?: string }) | null>(null);
  const chronological = (rows: Message[]) => rows.sort((a, b) => (messageOrder.current.get(a.id) ?? Number.MAX_SAFE_INTEGER) - (messageOrder.current.get(b.id) ?? Number.MAX_SAFE_INTEGER));
  const [geoError, setGeoError] = useState("");
  const searchSync = useRef<ReturnType<typeof createGeoSearchSync> | null>(null);
  const [runId, setRunId] = useState<string | null>(null); const runRef = useRef<string | null>(null);
  const analysis = useRun(api, runId);
  const workflow = useWorkflow(api, conversation.id, ownerReady);
  const patchDraft = (changes: Partial<ChatDraft>) => { const next = { ...draftRef.current, ...changes }; draftRef.current = next; updateRef.current(next); };
  const refreshSteps = () => {
    if (typeof api.stepArtifacts !== "function") return;
    void api.stepArtifacts(conversation.id).then((res) => { if (alive.current) setStepGroups(res.steps); }).catch(() => undefined);
  };
  useEffect(() => { refreshSteps(); }, [api, conversation.id, researchRevision]);
  const toggleArtifactRef = (ref: SelectedArtifactRef) => {
    const current = draftRef.current.selectedArtifacts ?? [];
    const exists = current.some((r) => r.source_kind === ref.source_kind && r.run_id === ref.run_id && r.filename === ref.filename);
    patchDraft({ selectedArtifacts: exists ? current.filter((r) => !(r.source_kind === ref.source_kind && r.run_id === ref.run_id && r.filename === ref.filename)) : [...current, ref].slice(0, 5) });
  };
  const askAgentAudit = (refs: SelectedArtifactRef[]) => {
    const merged = [...(draftRef.current.selectedArtifacts ?? [])];
    for (const ref of refs) {
      if (!merged.some((r) => r.source_kind === ref.source_kind && r.run_id === ref.run_id && r.filename === ref.filename)) {
        merged.push(ref);
      }
    }
    const defaultPrompt = draftRef.current.text.trim()
      ? draftRef.current.text
      : "请基于已勾选的步骤产物做确定性科学审计：核查其中的高风险异常、分布偏移或物理边界，并给出下一步实验建议。";
    patchDraft({ selectedArtifacts: merged.slice(0, 5), text: defaultPrompt });
    setShowResearch(false);
  };
  const applyTurn = (next: Turn) => {
    if (!alive.current) return;
    const previous = turnRef.current;
    if (previous?.id === next.id && previous.updated_at && next.updated_at &&
        Date.parse(next.updated_at) < Date.parse(previous.updated_at)) return;
    turnRef.current = next;
    setTurn(next);
    if (next.run_id) { runRef.current = next.run_id; setRunId(next.run_id); }
    // The event stream replays saved failures. Use the persisted turn time to show only new failures.
    if (next.status === "FAILED" && next.error_code && next.updated_at &&
        Date.parse(next.updated_at) >= openedAt.current) {
      setError(modelFailure(next.error_code));
    }
  };
  const fetchTurn = async (id: string) => { const version = ++requestVersion.current; try { const next = await api.turn(id); if (alive.current && version === requestVersion.current) applyTurn(next); } catch { if (alive.current) setError("无法恢复当前轮次，请检查连接。"); } };
  const safe = <T,>(promise: Promise<T>, apply: (value: T) => void) => { void promise.then((value) => { if (alive.current) apply(value); }).catch((cause) => { if (alive.current) setError(accessFailure(cause, "无法核验当前对话资源，请检查连接。")); }); };
  const rememberDownload = (item: GeoImportState) => setGeoDownloads(current => [
    ...current.filter(value => value.id !== item.id), item,
  ]);
  const applyImport = (item: GeoImportState) => { rememberDownload(item); setGeoImport(item); };
  const applySource = (source: GeoSourceState) => {
    setGeoSource(source); setGeoSourceTurnId(geoTurns.current.get(source.id) ?? null);
    if (savedSource.current !== source.id) {
      savedSource.current = source.id;
      safe(api.geoSourceImports(source.id, conversation.id), items => {
        if (savedSource.current !== source.id) return;
        setGeoDownloads(current => [...new Map([...items, ...current].map(item => [item.id, item])).values()]);
        setGeoImport(current => current?.source_id === source.id ? current : items.at(-1) ?? null);
      });
    }
  };
  const applySearch = (search: GeoSearchState) => { setGeoTurnId(geoTurns.current.get(search.id) ?? null); setGeoSearch(search); onConversationChange({ ...conversationRef.current, geo_search_id: search.id, geo_source_id: search.source_id ?? conversationRef.current.geo_source_id }); if (search.source_id) { const origin = geoTurns.current.get(search.id); if (origin) geoTurns.current.set(search.source_id, origin); safe(api.geoSource(search.source_id), applySource); } };
  const [harnessEvents, setHarnessEvents] = useState<WorkbenchEvent[]>([]);
  useEffect(() => {
    alive.current = true; const controller = new AbortController(); let sequence = 0;
    let geoObserved = !!conversation.geo_search_id;
    const sync = createGeoSearchSync(api, conversation.project_id, conversation.id,
      search => { setGeoError(""); if (search) applySearch(search); else setGeoSearch(null); },
      cause => setGeoError(accessFailure(cause, "无法读取当前 GEO 搜索，请检查连接后重试。")));
    searchSync.current = sync;
    const refreshGeo = () => { geoObserved = true; sync.refresh(); };
    const focusGeo = () => { if (geoObserved) sync.refresh(); };
    void ensureOwnerSession(api).then(() => {
    if (!alive.current || controller.signal.aborted) return;
    setOwnerReady(true);
    void api.messages(conversation.id).then((result) => { if (!alive.current) return; setMessages((current) => chronological([...new Map([...result.items.slice().reverse(), ...current].map((message) => [message.id, message])).values()])); const ids = [...new Set(result.items.map((message) => message.turn_id).filter((id): id is string => !!id))];
      if (ids[0] && !turnRef.current) void fetchTurn(ids[0]);
      // Keep the latest analysis visible even when later ordinary turns have no run_id.
      void (async () => { for (const id of ids) { if (!alive.current || runRef.current) break; try { const saved = await api.turn(id); if (!alive.current || runRef.current) break; if (saved.run_id) { runRef.current = saved.run_id; setRunId(saved.run_id); break; } } catch { if (alive.current) setError("无法恢复历史分析文件，请检查连接。"); break; } } })(); }).catch(() => { if (alive.current) setError("无法读取对话消息。"); });
    safe(api.matrixLatest(conversation.id), (value) => { if (value?.id) setShowMatrix(true); });
    if (conversation.geo_search_id) refreshGeo();
    window.addEventListener("focus", focusGeo);
    if (conversation.geo_source_id) safe(api.geoSource(conversation.geo_source_id), applySource);
    void (async () => { try { for await (const event of api.events(conversation.id, controller.signal)) {
      if (!alive.current || controller.signal.aborted) return; if (event.seq <= sequence) continue; sequence = event.seq;
      const payload = event.payload;
      if (event.kind.startsWith("harness.")) setHarnessEvents(items => appendEvent(items, event));
      if (event.kind === "research.prepared") setResearchRevision(value => value + 1);
      if (event.kind === "context.updated" && typeof payload.request_hash === "string") {
        setLiveContext(payload as unknown as ContextUsage & { turn_id?: string });
      }
      if (event.kind === "route.updated" && typeof payload.turn_id === "string" &&
          (!turnRef.current || turnRef.current.id === payload.turn_id)) {
        void fetchTurn(payload.turn_id);
      }
      if (["message.completed", "message.delta"].includes(event.kind)) {
        const id = typeof payload.message_id === "string" ? payload.message_id : `event-${event.seq}`; const text = typeof payload.text === "string" ? payload.text : "";
        if (!messageOrder.current.has(id)) messageOrder.current.set(id, event.seq);
        setMessages((current) => { const existing = current.find((item) => item.id === id); if (existing) return chronological(current.map((item) => item.id === id ? { ...item, turn_id: typeof payload.turn_id === "string" ? payload.turn_id : item.turn_id, content: event.kind === "message.delta" ? item.content + text : text, partial: event.kind === "message.delta" } : item));
          return chronological([...current, { id, role: payload.role === "user" ? "user" : "assistant", content: text, partial: event.kind === "message.delta", dataset_ids: Array.isArray(payload.dataset_ids) ? payload.dataset_ids.filter((item): item is string => typeof item === "string") : [], turn_id: typeof payload.turn_id === "string" ? payload.turn_id : undefined, knowledge_ask_id: typeof payload.knowledge_ask_id === "string" ? payload.knowledge_ask_id : null }]); });
      }
      if (["turn.started", "input.required", "turn.completed", "turn.failed", "turn.cancelled", "run.updated"].includes(event.kind)) {
        if (geoObserved) sync.refresh();
        if (event.kind !== "turn.failed" && typeof payload.error_code === "string") setError(modelFailure(payload.error_code));
        const id = typeof payload.turn_id === "string" ? payload.turn_id : turnRef.current?.id;
        if (id) { const status = event.kind === "turn.completed" ? "COMPLETED" : event.kind === "turn.failed" ? "FAILED" : event.kind === "turn.cancelled" ? "CANCELLED" : null;
          if (status) applyTurn({ ...(turnRef.current?.id === id ? turnRef.current : { id, run_id: null, input_revision: 0, pending_input: null }), status });
          void fetchTurn(id);
        }
      }
      if (event.kind === "geo.source" && typeof payload.source_id === "string") {
        if (typeof payload.turn_id === "string") geoTurns.current.set(payload.source_id, payload.turn_id);
        safe(api.geoSource(payload.source_id), applySource);
      }
      if (["geo.search.updated", "geo.search.selected"].includes(event.kind)) {
        if (typeof payload.id === "string" && typeof payload.turn_id === "string") geoTurns.current.set(payload.id, payload.turn_id);
        refreshGeo();
      }
      if (event.kind === "geo.updated" && typeof payload.id === "string") {
        if (payload.resource === "source") { if (typeof payload.turn_id === "string") geoTurns.current.set(payload.id, payload.turn_id); safe(api.geoSource(payload.id), applySource); }
        if (payload.resource === "import") safe(api.geoImport(payload.id), applyImport);
      }
    } } catch { if (!controller.signal.aborted && alive.current) setError("事件连接已断开，请检查本地 API。"); } })();
    }).catch((cause) => { if (alive.current) setError(accessFailure(cause, "无法连接本机工作区，请检查连接后刷新。")); });
    return () => { sync.dispose(); if (searchSync.current === sync) searchSync.current = null; window.removeEventListener("focus", focusGeo); alive.current = false; requestVersion.current++; controller.abort(); };
  }, [api, conversation.id]);

  const changeConversation = async (changes: Parameters<ApiClient["updateConversation"]>[1]) => { if (saving) return; setSaving(true); onConversationChange({ ...conversation, ...changes }); try { await ensureOwnerSession(api); if (!alive.current) return; const value = await api.updateConversation(conversation.id, changes); if (alive.current) onConversationChange(value); } catch (cause) { if (alive.current) { onConversationChange(conversation); setError(accessFailure(cause, "对话配置保存失败，请重试。")); } } finally { if (alive.current) setSaving(false); } };
  const send = async (text: string) => { if (submitting) return; if (!profiles.some((profile) => profile.id === conversation.selected_profile_id)) { setError("请选择已保存的模型，或进入设置添加配置。"); patchDraft({ text }); return; } setSubmitting(true); setFollowRequest(value => value + 1); setError(""); const version = requestVersion.current;
    try {
      await ensureOwnerSession(api); if (!alive.current) return;
      const current = turnRef.current;
      const pending = current?.status === "WAITING_USER" ? current.pending_input : null;
      if (current?.harness_version === "v2" && current.resumable && current.status === "WAITING_USER" && !pending) {
        setError("请先点击“继续中断的回答”接续原任务。"); patchDraft({ text }); return;
      }
      if (pending?.question.startsWith("TOOL_APPROVAL:")) {
        setError("请在工具确认卡中批准或拒绝本次调用。"); patchDraft({ text }); return;
      }
      let finalText = text;
      const chosenArtifacts = draftRef.current.selectedArtifacts ?? [];
      if (chosenArtifacts.length > 0 && typeof api.artifactAuditContext === "function") {
        const ctx = await api.artifactAuditContext(
          conversation.id,
          chosenArtifacts.map((r) => ({ source_kind: r.source_kind, run_id: r.run_id, filename: r.filename })),
        );
        finalText = `${ctx.audit_context_markdown}\n\n---\n用户审计要求：${text}`;
      }
      const next = current && pending
        ? await api.respondToTurn(current.id, pending.request_id, pending.revision, finalText, draftRef.current.selectedDatasetIds)
        : await api.submitTurn(conversation.id, finalText, draftRef.current.selectedDatasetIds, conversation.selected_profile_id ?? undefined);
      if (chosenArtifacts.length > 0) patchDraft({ selectedArtifacts: [] });
      if (!alive.current) return;
      if (version === requestVersion.current || turnRef.current?.id !== next.id) applyTurn(next);
    }
    catch (cause) { if (alive.current) { setError(accessFailure(cause, "消息提交失败，请检查连接后重试。")); patchDraft({ text }); } } finally { if (alive.current) setSubmitting(false); }
  };
  const stop = () => { if (turn) safe(api.cancelTurn(turn.id), applyTurn); };
  const resume = async () => {
    const current = turnRef.current;
    if (resuming || !current || current.harness_version !== "v2" || !current.resumable || current.status !== "WAITING_USER" || current.pending_input || current.recovery_revision === undefined) return;
    const key = `${current.id}:${current.recovery_revision}`;
    const request = resumeRequests.current.get(key) ?? crypto.randomUUID();
    resumeRequests.current.set(key, request);
    setResuming(true); setError("");
    try { await ensureOwnerSession(api); const next = await api.resumeTurn(current.id, current.recovery_revision, request); if (alive.current) applyTurn(next); }
    catch (cause) { if (alive.current) setError(accessFailure(cause, "无法继续原任务，请核对当前状态后重试。")); }
    finally { if (alive.current) setResuming(false); }
  };
  const respond = (requestId: string, revision: number, value: string) => { if (turn) safe(api.respondToTurn(turn.id, requestId, revision, value), applyTurn); };
  const upload = async (counts: File, metadata: File) => { if (uploading) return; setUploading(true); setError(""); try { const result = await api.uploadDataset(counts, metadata); if (!alive.current) return;
    patchDraft({ counts: null, metadata: null, datasets: [...draftRef.current.datasets, { id: result.dataset_id, label: `${counts.name} / ${metadata.name}` }], selectedDatasetIds: [...draftRef.current.selectedDatasetIds, result.dataset_id] });
    safe(api.datasetValidation(result.dataset_id), setValidation);
  } catch { if (alive.current) setError("数据集上传或校验失败，文件保留在本对话待导入区。"); } finally { if (alive.current) setUploading(false); } };
  const searchSelect = (accession: string, revision: number) => { if (geoSearch) safe(api.selectGeoSearchResult(geoSearch.id, accession, revision, conversation.id), () => searchSync.current?.refresh()); };
  const searchNext = (token: string, revision: number) => { if (geoSearch) safe(api.nextGeoSearchPage(geoSearch.id, token, revision, conversation.id), () => searchSync.current?.refresh()); };
  const searchCancel = () => { if (geoSearch) safe(api.cancelGeoSearch(geoSearch.id, conversation.id), () => searchSync.current?.refresh()); };
  const searchRetry = () => { if (turn?.pending_input) respond(turn.pending_input.request_id, turn.pending_input.revision, "请重试刚才的 GEO 搜索。"); else setError("请发送新的 GEO 搜索请求。"); };
  const confirm = (candidate: string, raw: boolean) => { if (geoSource) { setUnknown(raw); safe(api.createGeoImport(geoSource.id, candidate, geoSource.revision), applyImport); } };
  const mapCounts = (id: string) => { setUnknown(false); safe(api.prepareGeoMapping(id, conversation.id), applyImport); };
  const selectGroups = (selection: GeoSelection) => { if (geoImport) safe(api.submitGeoSelection(geoImport.id, selection), applyImport); };
  const cancelImport = () => { if (geoImport) safe(api.cancelGeoImport(geoImport.id), applyImport); };
  const pending = turn?.pending_input; const isTool = !!pending?.question.startsWith("TOOL_APPROVAL:"); const operationBusy = submitting || !!turn && ["RUNNING", "QUEUED"].includes(turn.status) && (!turn.run_id || !["COMPLETED", "FAILED", "CANCELLED"].includes(analysis.run?.status ?? ""));
  let toolApproval: ToolApprovalRequest | null = null;
  const tool = turn?.pending_tool_call;
  if (tool && typeof tool.approval_id === "string" && typeof tool.qualified_name === "string" && typeof tool.capability_revision === "string" && typeof tool.arguments_hash === "string") {
    const descriptor = tools.find((item) => item.qualified_name === tool.qualified_name); const server = mcpServers.find((item) => item.id === descriptor?.server_id);
    toolApproval = { id: tool.approval_id, tool: tool.qualified_name, target: server?.http?.endpoint ?? (server?.stdio ? `${server.stdio.executable} ${server.stdio.argv.join(" ")}` : "已保存的 MCP 服务"), arguments: {}, capabilityRevision: tool.capability_revision, currentCapabilityRevision: descriptor?.capability_revision, argumentsHash: tool.arguments_hash, expiresAt: typeof tool.expires_at === "string" ? tool.expires_at : "" };
  }
  const decideTool = (_id: string, decision: "approve" | "deny") => { if (pending) respond(pending.request_id, pending.revision, decision); };
  const historyDatasets = messages.flatMap((message) => message.dataset_ids ?? []).map((id) => ({ id, label: `数据集 ${id.slice(0, 8)}` }));
  const datasets = [...new Map([...historyDatasets, ...draft.datasets].map((item) => [item.id, item])).values()];
  const selectedBases = conversation.selected_knowledge_base_ids ?? [];
  const knowledge = <details className="composer-knowledge"><summary>知识库{selectedBases.length ? ` (${selectedBases.length})` : " · 未选择"}</summary><fieldset aria-label="对话知识库"><legend>对话知识库</legend>{knowledgeBases.map((base) => <label key={base.id}><input type="checkbox" aria-label={`知识库 ${base.name}`} checked={selectedBases.includes(base.id)} disabled={saving || operationBusy} onChange={(event) => void changeConversation({ selected_knowledge_base_ids: event.target.checked ? [...selectedBases, base.id] : selectedBases.filter((id) => id !== base.id) })} />{base.name}</label>)}{selectedBases.some((id) => !knowledgeBases.some((base) => base.id === id)) && <p>已选库已删除，请清除选择。</p>}<button disabled={saving || operationBusy || !selectedBases.length} onClick={() => void changeConversation({ selected_knowledge_base_ids: [] })}>清除知识库选择</button><label>知识检索模式<select aria-label="知识检索模式" value={conversation.knowledge_mode ?? "rag"} disabled={saving || operationBusy} onChange={(event) => void changeConversation({ knowledge_mode: event.target.value as "rag" | "hybrid" })}><option value="rag">原文 RAG（默认）</option><option value="hybrid">原文 + Wiki 混合</option></select></label><small>仅文献问题使用所选库；普通对话和 GEO 入口照常可用。</small></fieldset></details>;
  return <FilePreviewProvider api={api} files={[...analysis.files, ...workflowFiles(api, workflow.run)]}><div className={`workspace-split${showStepDrawer ? " preview-open" : ""}`}><section className="chat-workspace"><header className="chat-heading"><h1>{conversation.title}</h1><div>{operationBusy && !turn?.run_id && <button onClick={stop}>停止</button>}<button disabled={!ownerReady} aria-pressed={showResearch} onClick={() => setShowResearch(value => !value)}>分析流程</button><button type="button" aria-pressed={showStepDrawer} onClick={() => { setShowStepDrawer(v => !v); refreshSteps(); }}>步骤产物{stepGroups.length ? ` (${stepGroups.length})` : ""}</button><FilesToggle />{ownerReady && api.harnessV2Enabled && <ConversationSettings api={api} conversation={conversation} onSaved={value => { if (alive.current) onConversationChange(value); }} />}</div></header>{(error || geoError || analysis.error || workflow.error) && <p role="alert" className="error">{error || geoError || analysis.error || workflow.error}</p>}{ownerReady && !showResearch && <EvidenceSelection key={conversation.id} api={api} conversationId={conversation.id}/>} {showResearch && <>{domainMode !== "omics" && <AiddQuickTools api={api} conversationId={conversation.id} onStepCreated={() => { refreshSteps(); setShowResearch(false); setShowStepDrawer(true); }} />}{domainMode !== "aidd" && <ResearchPanel chat={conversation.id} api={api} />}</>}<div className="chat-content" hidden={showResearch}><ChatTimeline traceTurnId={turn?.id} traceDetails={turn?.routing?.route ? <RoutingStatus routing={turn.routing} /> : null} harnessEvents={harnessEvents} followRequest={followRequest} api={api} conversationId={conversation.id} messages={messages} geo={{ turnId: geoTurnId, sourceTurnId: geoSourceTurnId, search: geoSearch, source: geoSource, imported: geoImport, downloads: geoDownloads, onMap: mapCounts, confirmedUnknown: unknown, onSearchSelect: searchSelect, onSearchNext: searchNext, onSearchCancel: searchCancel, onSearchRetry: searchRetry, onConfirm: confirm, onSelection: selectGroups, onCancel: cancelImport, onBack: cancelImport }} toolApproval={toolApproval} onToolDecision={decideTool}>
    {ownerReady && turn?.harness_version === "v2" && turn.resumable && turn.status === "WAITING_USER" && !pending && <button disabled={resuming} onClick={() => void resume()}>继续中断的回答</button>}
    {operationBusy && !analysis.run && <p className="turn-status" role="status">{turn?.status === "QUEUED" ? "已排队，等待处理…" : "正在处理请求并检查工具…"}</p>}
    {ownerReady && showMatrix && <MatrixImport onQuestion={(text) => patchDraft({ text: [draftRef.current.text.trim(), text].filter(Boolean).join("\n\n") })} api={api} chat={conversation.id} profile={conversation.selected_profile_id ?? ""} onConfirmed={(value) => { if (value.dataset_id) patchDraft({ datasets: [...draftRef.current.datasets.filter((d) => d.id !== value.dataset_id), { id: value.dataset_id, label: "已确认单矩阵" }], selectedDatasetIds: [value.dataset_id] }); if (value.turn_id) void fetchTurn(value.turn_id); }} />}
    {validation && <details className="card"><summary>本次数据集校验结果</summary><pre>{JSON.stringify(validation, null, 2)}</pre></details>}
    {pending && !isTool && !(turn?.run_id && pending.question.includes("分析审批卡")) && !(geoSearch && pending.question === "请从 GEO 搜索结果中选择一个数据集继续。") && <ClarificationCard requestId={pending.request_id} revision={pending.revision} question={pending.question} onRespond={respond} />}
    {analysis.plan && <ApprovalCard key={`${analysis.plan.run_id}:${analysis.plan.plan_revision}`} revision={analysis.plan.plan_revision} plan={analysis.plan.plan} busy={analysis.busy} onApprove={(revision) => void analysis.approve(revision)} onReject={() => void analysis.cancel()} />}
    {workflow.run && <WorkflowCard key={`${workflow.run.id}:${workflow.run.revision}`}
      api={api} run={workflow.run} busy={workflow.busy || operationBusy} datasets={datasets}
      onApprove={() => void workflow.decide("approve")} onCancel={() => void workflow.decide("cancel")} />}
    {analysis.run && <RunResultCard run={analysis.run} files={analysis.files} busy={analysis.busy} onStop={() => void analysis.cancel()} />}
    {ownerReady && <ChatResearch api={api} chat={conversation.id} revision={researchRevision} busy={operationBusy} onRevise={() => patchDraft({ text: [draftRef.current.text.trim(), "请修改科研方案。"].filter(Boolean).join("\n\n") })} />}
    </ChatTimeline><Composer value={draft.text} onValueChange={(text) => patchDraft({ text })} counts={draft.counts} metadata={draft.metadata} onFilesChange={(counts, metadata) => patchDraft({ counts, metadata })} onSend={(text) => void send(text)} disabled={saving || uploading} sending={operationBusy} datasets={datasets} selectedDatasetIds={draft.selectedDatasetIds} onDatasetChange={(selectedDatasetIds) => patchDraft({ selectedDatasetIds })} selectedArtifacts={draft.selectedArtifacts ?? []} onRemoveArtifact={toggleArtifactRef} profiles={profiles} selectedProfileId={conversation.selected_profile_id ?? ""} onProfileChange={(id) => void changeConversation({ selected_profile_id: id || null })} onOpenSettings={onOpenSettings} onOpenMatrix={() => setShowMatrix(true)} onOpenKnowledge={onOpenKnowledge} onUpload={(a, b) => void upload(a, b)} knowledge={<>{knowledge}{ownerReady && <ContextMeter api={api} conversationId={conversation.id} profileId={conversation.selected_profile_id} text={draft.text} datasetIds={draft.selectedDatasetIds} refreshKey={`${messages.length}:${messages.at(-1)?.id}:${messages.at(-1)?.partial}:${geoSearch?.revision}:${geoSource?.revision}:${conversation.selected_knowledge_base_ids?.join(",")}:${profiles.find(p => p.id === conversation.selected_profile_id)?.revision}`} busy={operationBusy || saving} live={liveContext?.turn_id === turn?.id ? liveContext : null} />}</>} /></div></section>{showStepDrawer && <StepArtifactDrawer api={api} steps={stepGroups} selectedRefs={draft.selectedArtifacts ?? []} onToggleSelect={toggleArtifactRef} onAskAgentAudit={askAgentAudit} onClose={() => setShowStepDrawer(false)} />}</div></FilePreviewProvider>;
}
