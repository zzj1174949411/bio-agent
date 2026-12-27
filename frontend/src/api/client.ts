import { announceModelsChanged } from './modelDirectoryEvents';
import type { MatrixDraft } from "../features/chat/MatrixImport";
import type { Article, ArticleMetadata, ArticleNote, ArticlePage, MetadataUpdate } from './articles';
import type { Conversation, GeoImportState, GeoSearchState, GeoSelection, GeoSourceState, McpServer, Message, ModelProfile, Project, SkillDetail, SkillRecord, ToolDescriptor, ToolPolicy, Turn } from "./types";
import { parseEventBlock, type WorkbenchEvent } from "./events";
import { wikiPath, type WikiRequest, type WikiPreflight, type WikiList, type WikiPage, type WikiJob } from "./wiki";
import { knowledgeTurnPath, readKnowledgeEvents, type KnowledgeBase, type KnowledgeDocument, type KnowledgeJob, type IndexState, type KnowledgeReady, type KnowledgeTask, type EvidencePreview, type KnowledgeUploadLimits } from "./knowledge";

type ErrorBody = { detail?: { code?: string } };

export class ApiError extends Error {
  constructor(public readonly code: string, public readonly status: number) { super(code); }
}

export class ApiClient {
  modelConnections():Promise<{items:import('./modelConnections').ModelConnection[]}> {return this.request('/model-connections');}
  createModelConnection(payload:import('./modelConnections').ConnectionPayload):Promise<import('./modelConnections').ModelConnection> {return this.mutateModel('/model-connections',{method:'POST',body:JSON.stringify(payload)});}
  updateModelConnection(id:string,revision:number,payload:import('./modelConnections').ConnectionPayload):Promise<import('./modelConnections').ModelConnection> {return this.mutateModel(`/model-connections/${id}`,{method:'PATCH',body:JSON.stringify({...payload,expected_revision:revision})});}
  deleteModelConnection(id:string,revision:number):Promise<void> {return this.mutateModel(`/model-connections/${id}?expected_revision=${revision}`,{method:'DELETE'});}
  saveConnectionCredential(id:string,revision:number,key:string):Promise<import('./modelConnections').ModelConnection> {return this.mutateModel(`/model-connections/${id}/credential`,{method:'PUT',body:JSON.stringify({expected_revision:revision,key})});}
  clearConnectionCredential(id:string,revision:number):Promise<import('./modelConnections').ModelConnection> {return this.mutateModel(`/model-connections/${id}/credential?expected_revision=${revision}`,{method:'DELETE'});}
  discoverConnectionModels(id:string,revision:number):Promise<import('./modelConnections').ModelCatalog> {return this.request(`/model-connections/${id}/discover`,{method:'POST',body:JSON.stringify({expected_revision:revision})});}
  modelConnectionCatalog(id:string):Promise<import('./modelConnections').ModelCatalog> {return this.request(`/model-connections/${id}/catalog`);}
  enableConnectionModel(id:string,payload:import('./modelConnections').EnableModelPayload):Promise<ModelProfile> {return this.mutateModel(`/model-connections/${id}/models`,{method:'POST',body:JSON.stringify(payload)});}
  liveEvaluationJobs(offset=0,signal?:AbortSignal):Promise<{items:import('./liveEvaluations').LiveJob[];total:number}> {return this.request(`/control-center/evaluations/live/jobs?limit=25&offset=${offset}`,{signal});}
  liveEvaluationJob(id:string,signal?:AbortSignal):Promise<import('./liveEvaluations').LiveJob> {return this.request(`/control-center/evaluations/live/jobs/${id}`,{signal});}
  liveAgentTemplate():Promise<object> {return this.request('/control-center/evaluations/live/agent-template');}
  preflightLiveEvaluation(payload:import('./liveEvaluations').LiveRequest):Promise<import('./liveEvaluations').LivePreflight> {return this.request('/control-center/evaluations/live/preflight',{method:'POST',body:JSON.stringify(payload)});}
  startLiveEvaluation(payload:object):Promise<import('./liveEvaluations').LiveJob> {return this.request('/control-center/evaluations/live/jobs',{method:'POST',body:JSON.stringify(payload)});}
  cancelLiveEvaluation(id:string):Promise<import('./liveEvaluations').LiveJob> {return this.request(`/control-center/evaluations/live/jobs/${id}/cancel`,{method:'POST',body:'{}'});}
  evaluations(query:string,signal?:AbortSignal):Promise<{items:import('./evaluations').EvaluationSummary[];total:number}> {return this.request(`/control-center/evaluations?${query}`,{signal});}
  evaluation(id:string):Promise<import('./evaluations').EvaluationDetail> {return this.request(`/control-center/evaluations/${id}`);}
  agentEvaluation():Promise<import('./evaluations').EvaluationDetail> {return this.request('/control-center/evaluations/agent-baseline',{method:'POST'});}
  ragEvaluationPreflight(dataset:object,split:string):Promise<import('./evaluations').EvaluationDetail> {return this.request('/control-center/evaluations/rag-preflight',{method:'POST',body:JSON.stringify({dataset,split})});}
  importEvaluation(target:string,dataset:object,report:object):Promise<import('./evaluations').EvaluationDetail> {return this.request('/control-center/evaluations/import',{method:'POST',body:JSON.stringify({target,dataset,report})});}
  saveEvaluationScore(id:string,question:string,scores:object,revision:number):Promise<import('./evaluations').EvaluationDetail> {return this.request(`/control-center/evaluations/${id}/scores/${encodeURIComponent(question)}`,{method:'PATCH',body:JSON.stringify({scores,expected_revision:revision})});}
  compareEvaluations(left:string,right:string):Promise<import('./evaluations').EvaluationComparison> {return this.request(`/control-center/evaluations/compare?${new URLSearchParams({left,right})}`);}
  evaluationExample():Promise<object> {return this.request('/control-center/evaluations/example');}
  evaluationExportUrl(id:string):string {return `${this.base}/control-center/evaluations/${id}/export`;}
  usage(query:string,signal?:AbortSignal):Promise<import('./usage').UsagePage> {return this.request(`/control-center/usage?${query}`,{signal});}
  prices():Promise<{items:import('./usage').PriceVersion[]}> {return this.request('/control-center/prices');}
  savePrice(payload:import('./usage').PricePayload):Promise<import('./usage').PriceVersion> {return this.request('/control-center/prices',{method:'POST',body:JSON.stringify(payload)});}
  controlKnowledge(query: URLSearchParams, signal?: AbortSignal): Promise<import('./controlKnowledge').KnowledgeSnapshot> { return this.request(`/control-center/knowledge?${query}`, { signal }); }
  controlSnapshot(): Promise<import('./controlCenter').ControlSnapshot> { return this.request('/control-center/snapshot'); }
  aiddRuns(): Promise<{ items: import('./aidd').AiddRunSummary[] }> { return this.request('/control-center/aidd/runs'); }
  aiddRun(runId: string): Promise<import('./aidd').AiddAuditRun> { return this.request(`/control-center/aidd/runs/${encodeURIComponent(runId)}`); }
  runAiddDemo(conversationId?: string): Promise<import('./aidd').AiddAuditRun> {
    const q = conversationId ? `?conversation_id=${encodeURIComponent(conversationId)}` : '';
    return this.request(`/control-center/aidd/demo${q}`, { method: 'POST', body: '{}' });
  }
  runAiddInlineSmiles(payload: {
    smiles_text: string;
    use_demo_training?: boolean;
    label?: string;
    in_domain?: number;
    borderline?: number;
    max_redock_rmsd?: number;
    max_arch_disagreement?: number;
    conversation_id?: string;
  }): Promise<import('./aidd').AiddAuditRun> {
    return this.request('/control-center/aidd/smiles', { method: 'POST', body: JSON.stringify(payload) });
  }
  runAiddEvalDemo(conversationId?: string): Promise<import('./aidd').AiddSplitEvalReport> {
    const q = conversationId ? `?conversation_id=${encodeURIComponent(conversationId)}` : '';
    return this.request(`/control-center/aidd/eval-demo${q}`, { method: 'POST', body: '{}' });
  }
  async runAiddEvalUpload(form: FormData): Promise<import('./aidd').AiddSplitEvalReport> {
    const response = await fetch(`${this.base}/control-center/aidd/eval-splits`, {
      method: 'POST',
      headers: this.csrf ? { 'X-CSRF-Token': this.csrf } : {},
      body: form,
    });
    if (!response.ok) {
      const body = (await response.json().catch(() => ({}))) as ErrorBody;
      throw new ApiError(body.detail?.code ?? 'REQUEST_FAILED', response.status);
    }
    return (await response.json()) as import('./aidd').AiddSplitEvalReport;
  }
  runAiddMdDemo(conversationId?: string): Promise<import('./aidd').AiddMdAuditReport> {
    const q = conversationId ? `?conversation_id=${encodeURIComponent(conversationId)}` : '';
    return this.request(`/control-center/aidd/md-demo${q}`, { method: 'POST', body: '{}' });
  }
  async runAiddPocketRun(conversationId?: string, pdbFile?: File): Promise<import('./aidd').AiddPocket3D & { run_id: string }> {
    const q = conversationId ? `?conversation_id=${encodeURIComponent(conversationId)}` : '';
    const form = new FormData();
    if (pdbFile) form.append('pdb_file', pdbFile);
    const response = await fetch(`${this.base}/control-center/aidd/pocket-run${q}`, {
      method: 'POST',
      headers: this.csrf ? { 'X-CSRF-Token': this.csrf } : {},
      body: form,
    });
    if (!response.ok) {
      const body = (await response.json().catch(() => ({}))) as ErrorBody;
      throw new ApiError(body.detail?.code ?? 'REQUEST_FAILED', response.status);
    }
    return (await response.json()) as import('./aidd').AiddPocket3D & { run_id: string };
  }
  stepArtifacts(conversationId: string): Promise<{ conversation_id: string; steps: import('./stepArtifacts').StepArtifactGroup[] }> {
    return this.request(`/workbench/conversations/${encodeURIComponent(conversationId)}/step-artifacts`, { cache: 'no-store' });
  }
  artifactAuditContext(
    conversationId: string,
    items: Array<{ source_kind: 'aidd' | 'research'; run_id: string; filename: string }>,
  ): Promise<import('./stepArtifacts').ArtifactAuditContext> {
    return this.request(`/workbench/conversations/${encodeURIComponent(conversationId)}/artifact-audit-context`, {
      method: 'POST',
      body: JSON.stringify({ items }),
    });
  }
  async runAiddMdUpload(form: FormData): Promise<import('./aidd').AiddMdAuditReport> {
    const response = await fetch(`${this.base}/control-center/aidd/md-audit`, {
      method: 'POST',
      headers: this.csrf ? { 'X-CSRF-Token': this.csrf } : {},
      body: form,
    });
    if (!response.ok) {
      const body = (await response.json().catch(() => ({}))) as ErrorBody;
      throw new ApiError(body.detail?.code ?? 'REQUEST_FAILED', response.status);
    }
    return (await response.json()) as import('./aidd').AiddMdAuditReport;
  }
  async runAiddUpload(form: FormData): Promise<import('./aidd').AiddAuditRun> {
    const response = await fetch(`${this.base}/control-center/aidd/audit`, {
      method: 'POST',
      headers: this.csrf ? { 'X-CSRF-Token': this.csrf } : {},
      body: form,
    });
    if (!response.ok) {
      const body = (await response.json().catch(() => ({}))) as ErrorBody;
      throw new ApiError(body.detail?.code ?? 'REQUEST_FAILED', response.status);
    }
    return (await response.json()) as import('./aidd').AiddAuditRun;
  }
  aiddArtifactUrl(runId: string, name: string): string { return `${this.base}/control-center/aidd/runs/${encodeURIComponent(runId)}/artifacts/${encodeURIComponent(name)}`; }
  aiddDepictUrl(smiles: string, width = 300, height = 190): string {
    const q = new URLSearchParams({ smiles, width: String(width), height: String(height) });
    return `${this.base}/control-center/aidd/depict?${q}`;
  }
  aiddPocketDemo(): Promise<import('./aidd').AiddPocket3D> { return this.request('/control-center/aidd/pocket-demo'); }
  async aiddPocketUpload(pdbFile: File): Promise<import('./aidd').AiddPocket3D> {
    const form = new FormData();
    form.append('pdb_file', pdbFile);
    const response = await fetch(`${this.base}/control-center/aidd/pocket-parse`, {
      method: 'POST',
      headers: this.csrf ? { 'X-CSRF-Token': this.csrf } : {},
      body: form,
    });
    if (!response.ok) {
      const body = (await response.json().catch(() => ({}))) as ErrorBody;
      throw new ApiError(body.detail?.code ?? 'REQUEST_FAILED', response.status);
    }
    return (await response.json()) as import('./aidd').AiddPocket3D;
  }
  evidenceSelection(chat:string):Promise<Conversation> {return this.request(`/workbench/conversations/${chat}/evidence-selection`);}
  evidenceBundle(chat:string,id:string):Promise<import('./evidence').EvidenceBundle> {return this.request(`/workbench/conversations/${chat}/evidence-bundles/${id}`);}
  createEvidenceBundle(chat:string,turn:string,ask:string,ids:string[]):Promise<import('./evidence').EvidenceBundle> {return this.request(`/workbench/conversations/${chat}/evidence-bundles`,{method:'POST',body:JSON.stringify({turn_id:turn,ask_id:ask,chunk_ids:ids})});}
  createSourceNote(doc:string,payload:Record<string,unknown>):Promise<ArticleNote> {return this.request(`/knowledge/documents/${doc}/notes`,{method:'POST',body:JSON.stringify(payload)});}
  articleMetadata(id: string): Promise<ArticleMetadata> { return this.request(`/knowledge/documents/${id}/metadata`); }
  saveArticleMetadata(id: string, payload: MetadataUpdate): Promise<ArticleMetadata> { return this.request(`/knowledge/documents/${id}/metadata`, {method:'PATCH', body:JSON.stringify(payload)}); }
  articles(base: string, query: URLSearchParams): Promise<ArticlePage<Article>> { return this.request(`/knowledge/bases/${base}/articles?${query}`); }
  articleNotes(id: string, offset=0): Promise<ArticlePage<ArticleNote>> { return this.request(`/knowledge/documents/${id}/notes?offset=${offset}`); }
  createArticleNote(id: string, body: string): Promise<ArticleNote> { return this.request(`/knowledge/documents/${id}/notes`, {method:'POST',body:JSON.stringify({body,kind:'personal'})}); }
  updateArticleNote(id: string, note: string, body: string, revision: number): Promise<ArticleNote> { return this.request(`/knowledge/documents/${id}/notes/${note}`, {method:'PATCH',body:JSON.stringify({body,expected_revision:revision})}); }
  deleteArticleNote(id: string, note: string, revision: number): Promise<void> { return this.request(`/knowledge/documents/${id}/notes/${note}?expected_revision=${revision}`, {method:'DELETE'}); }
  private csrf: string | null = null;
  private sessionCsrfLocked = false;
  constructor(private readonly base = "/api/v1") {}

  setCsrfToken(token: string | null): void {
    this.csrf = token;
    this.sessionCsrfLocked = token !== null;
  }

  authStatus(): Promise<import('./auth').AuthStatus> {
    return this.request('/auth/status', { cache: 'no-store' });
  }
  async authLogin(username: string, password: string): Promise<import('./auth').AuthSession> {
    const session = await this.request<import('./auth').AuthSession>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    });
    this.csrf = session.csrf_token;
    return session;
  }
  async authLogout(): Promise<{ status: string }> {
    const res = await this.request<{ status: string }>('/auth/logout', { method: 'POST', body: '{}' });
    this.csrf = null;
    return res;
  }
  listAuthUsers(): Promise<{ users: import('./auth').AuthUser[] }> {
    return this.request('/auth/users');
  }
  createAuthUser(payload: { username: string; password: string; role: import('./auth').UserRole }): Promise<{ user: import('./auth').AuthUser }> {
    return this.request('/auth/users', { method: 'POST', body: JSON.stringify(payload) });
  }
  listAuditLogs(limit = 50): Promise<{ events: import('./auth').AuditEvent[] }> {
    return this.request(`/auth/audit-logs?limit=${limit}`);
  }
  listComputeJobs(): Promise<{ jobs: import('./compute').ComputeJob[] }> {
    return this.request('/compute/jobs', { cache: 'no-store' });
  }
  async submitComputeJob(form: FormData): Promise<import('./compute').ComputeJob> {
    const response = await fetch(`${this.base}/compute/jobs`, {
      method: 'POST',
      headers: this.csrf ? { 'X-CSRF-Token': this.csrf } : {},
      body: form,
    });
    if (!response.ok) {
      const body = (await response.json().catch(() => ({}))) as ErrorBody;
      throw new ApiError(body.detail?.code ?? 'REQUEST_FAILED', response.status);
    }
    return (await response.json()) as import('./compute').ComputeJob;
  }
  cancelComputeJob(jobId: string): Promise<import('./compute').ComputeJob> {
    return this.request(`/compute/jobs/${encodeURIComponent(jobId)}/cancel`, { method: 'POST', body: '{}' });
  }
  shareComputeJob(jobId: string, username: string): Promise<{ job_id: string; shared_with: string }> {
    return this.request(`/compute/jobs/${encodeURIComponent(jobId)}/share`, {
      method: 'POST',
      body: JSON.stringify({ username }),
    });
  }
  recoverComputeJobs(staleAfterSeconds = 300): Promise<{ recovered_job_ids: string[] }> {
    return this.request('/compute/jobs/recover', {
      method: 'POST',
      body: JSON.stringify({ stale_after_seconds: staleAfterSeconds }),
    });
  }
  computeArtifactUrl(jobId: string, filename: string): string {
    return `${this.base}/compute/jobs/${encodeURIComponent(jobId)}/artifacts/${encodeURIComponent(filename)}`;
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const response = await fetch(`${this.base}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(this.csrf ? { "X-CSRF-Token": this.csrf } : {}), ...init.headers },
    });
    if (!response.ok) {
      const body = (await response.json().catch(() => ({}))) as ErrorBody;
      throw new ApiError(body.detail?.code ?? "REQUEST_FAILED", response.status);
    }
    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  }

  harnessV2Enabled = false;
  async bootstrap(): Promise<void> {
    const status = await this.request<{ csrf_token: string; harness_v2_enabled?: boolean }>("/workbench/bootstrap");
    if (!this.sessionCsrfLocked) {
      this.csrf = status.csrf_token;
    }
    this.harnessV2Enabled = status.harness_v2_enabled === true;
  }
  private researchPath(chat: string): string {
    return `/workbench/conversations/${encodeURIComponent(chat)}/research`;
  }
  researchHistory(chat: string, signal: AbortSignal): Promise<import("./research").ResearchRun[]> {
    return this.request(`${this.researchPath(chat)}/history`, { signal, cache: "no-store" });
  }
  researchRun(chat: string, id: string, signal: AbortSignal): Promise<import("./research").ResearchRun> {
    return this.request(`${this.researchPath(chat)}/${id}`, { signal, cache: "no-store" });
  }
  researchPapers(chat: string, doi: string, signal: AbortSignal): Promise<import("./research").PaperCatalog> {
    return this.request(`${this.researchPath(chat)}/papers?${new URLSearchParams({ doi })}`, {
      signal, cache: "no-store",
    });
  }
  prepareResearchPaper(chat: string, paperId: string): Promise<import("./research").ResearchRun> {
    return this.request(`${this.researchPath(chat)}/papers/prepare`, {
      method: "POST", body: JSON.stringify({ paper_id: paperId }),
    });
  }
  searchPublicResearch(chat: string, kind: import("./research").ResearchKind, q: string,
    signal: AbortSignal): Promise<import("./research").PublicSearch> {
    const query = new URLSearchParams({ kind, q });
    return this.request(`${this.researchPath(chat)}/public?${query}`, { signal, cache: "no-store" });
  }
  importPublicResearch(chat: string, sourceId: string,
    plan: import("./research").ResearchPlan): Promise<import("./research").ResearchRun> {
    return this.request(`${this.researchPath(chat)}/public/import`, {
      method: "POST", body: JSON.stringify({ source_id: sourceId, plan }),
    });
  }
  async createResearch(chat: string, form: FormData): Promise<import("./research").ResearchRun> {
    const response = await fetch(`${this.base}${this.researchPath(chat)}`, {
      method: "POST", body: form, headers: this.csrf ? { "X-CSRF-Token": this.csrf } : {},
    });
    if (!response.ok) {
      const body = (await response.json().catch(() => ({}))) as ErrorBody;
      throw new ApiError(body.detail?.code ?? "REQUEST_FAILED", response.status);
    }
    return response.json();
  }
  approveResearch(chat: string, id: string, digest: string): Promise<import("./research").ResearchRun> {
    return this.request(`${this.researchPath(chat)}/${id}/approve`, {
      method: "POST", body: JSON.stringify({ digest }),
    });
  }
  rejectResearch(chat: string, id: string, digest: string): Promise<import("./research").ResearchRun> {
    return this.request(`${this.researchPath(chat)}/${id}/reject`, {
      method: "POST", body: JSON.stringify({ digest }),
    });
  }
  researchArtifactUrl(chat: string, id: string, name: string): string {
    return `${this.base}${this.researchPath(chat)}/${id}/artifacts/${encodeURIComponent(name)}`;
  }
  matrixResults(chat: string, id: string): Promise<Record<string, unknown>> { return this.request(`/workbench/conversations/${chat}/matrices/${id}/results`); }
  matrixLatest(chat: string): Promise<MatrixDraft | null> { return this.request(`/workbench/conversations/${chat}/matrices`); }
  matrixPreview(chat: string, id: string, direction: string): Promise<MatrixDraft> { return this.request(`/workbench/conversations/${chat}/matrices/${id}?direction=${direction}`); }
  matrixConfirm(chat: string, id: string, payload: Record<string, unknown>): Promise<MatrixDraft> { return this.request(`/workbench/conversations/${chat}/matrices/${id}/confirm`, { method: "POST", body: JSON.stringify(payload) }); }
  async matrixUpload(chat: string, file: File): Promise<MatrixDraft> { const form = new FormData(); form.append("file", file); const response = await fetch(`${this.base}/workbench/conversations/${chat}/matrices`, { method: "POST", body: form, headers: this.csrf ? { "X-CSRF-Token": this.csrf } : {} }); if (!response.ok) { const body = await response.json(); throw new Error(body.detail?.code ?? "MATRIX_UPLOAD_FAILED"); } return response.json(); }
  private async allPages<T>(path: string): Promise<{ items: T[] }> {
    const items: T[] = []; let cursor: string | null | undefined;
    do { const page = await this.request<{ items: T[]; next_cursor?: string | null }>(`${path}${path.includes('?') ? '&' : '?'}limit=100${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ''}`); items.push(...page.items); cursor = page.next_cursor; } while (cursor);
    return { items };
  }
  projects(): Promise<{ items: Project[] }> { return this.allPages('/workbench/projects'); }
  purgeProject(id:string):Promise<void> { return this.request(`/workbench/projects/${id}/purge`,{method:'POST',body:JSON.stringify({confirmation:'permanent_delete'})}); }
  purgeConversation(id:string):Promise<void> { return this.request(`/workbench/conversations/${id}/purge`,{method:'POST',body:JSON.stringify({confirmation:'permanent_delete'})}); }
  deleteProject(id:string):Promise<Project> { return this.request(`/workbench/projects/${id}`, {method:'DELETE'}); }
  restoreProject(id:string):Promise<Project> { return this.request(`/workbench/projects/${id}/restore`, {method:'POST',body:'{}'}); }
  deleteConversation(id:string):Promise<Conversation> { return this.request(`/workbench/conversations/${id}`, {method:'DELETE'}); }
  restoreConversation(id:string):Promise<Conversation> { return this.request(`/workbench/conversations/${id}/restore`, {method:'POST',body:'{}'}); }
  createProject(title: string): Promise<Project> { return this.request("/workbench/projects", { method: "POST", body: JSON.stringify({ title }) }); }
  updateProject(id: string, payload: { title?: string; archived?: boolean }): Promise<Project> { return this.request(`/workbench/projects/${id}`, { method: "PATCH", body: JSON.stringify(payload) }); }
  conversations(projectId: string): Promise<{ items: Conversation[] }> { return this.allPages(`/workbench/conversations?project_id=${encodeURIComponent(projectId)}`); }
  createConversation(projectId: string, title: string): Promise<Conversation> { return this.request("/workbench/conversations", { method: "POST", body: JSON.stringify({ project_id: projectId, title }) }); }
  updateConversation(id: string, payload: { agent_instructions?: string; expected_instructions_revision?: number; title?: string; archived?: boolean; selected_profile_id?: string | null; selected_knowledge_base_ids?: string[]; knowledge_mode?: "rag" | "hybrid"; selected_evidence_bundle_ids?: string[] }): Promise<Conversation> { return this.request(`/workbench/conversations/${id}`, { method: "PATCH", body: JSON.stringify(payload) }); }
  messages(conversationId: string): Promise<{ items: Message[] }> { return this.request(`/workbench/conversations/${conversationId}/messages`); }
  contextPreview(conversationId: string, text: string, datasetIds: string[], profileId: string): Promise<import("./types").ContextUsage> {
    return this.request(`/workbench/conversations/${encodeURIComponent(conversationId)}/context`, {
      method: "POST", body: JSON.stringify({ text, dataset_ids: datasetIds, profile_id: profileId }),
    });
  }
  compactContext(conversationId: string, profileId: string): Promise<{
    status: string; before_tokens: number; after_tokens: number; summary_revision: number; usage: import("./types").ContextUsage;
  }> {
    return this.request(`/workbench/conversations/${encodeURIComponent(conversationId)}/compact`, {
      method: "POST", body: JSON.stringify({ profile_id: profileId }),
    });
  }
  submitTurn(conversationId: string, text: string, datasetIds: string[] = [], profileId?: string): Promise<Turn> {
    return this.request(`/workbench/conversations/${conversationId}/turns`, { method: "POST", body: JSON.stringify({ client_request_id: crypto.randomUUID(), text, dataset_ids: datasetIds, profile_id: profileId }) });
  }
  turn(turnId: string): Promise<Turn> { return this.request(`/workbench/turns/${turnId}`); }
  cancelTurn(turnId: string): Promise<Turn> { return this.request(`/workbench/turns/${turnId}/cancel`, { method: "POST", body: "{}" }); }
  resumeTurn(turnId: string, expectedRevision: number, clientRequestId: string): Promise<Turn> {
    return this.request(`/workbench/turns/${turnId}/resume`, { method: "POST", body: JSON.stringify({ expected_revision: expectedRevision, client_request_id: clientRequestId }) });
  }
  respondToTurn(turnId: string, requestId: string, revision: number, value: string, datasetIds: string[] = []): Promise<Turn> {
    return this.request(`/workbench/turns/${turnId}/responses`, { method: "POST", body: JSON.stringify({ request_id: requestId, revision, action: "clarify", value, ...(datasetIds.length ? { dataset_ids: datasetIds } : {}) }) });
  }
  latestWorkflow(chat: string, signal?: AbortSignal): Promise<import("./types").ResearchWorkflow | null> {
    return this.request(`/workflows/conversations/${encodeURIComponent(chat)}/latest`, { signal, cache: "no-store" });
  }
  decideWorkflow(run: import("./types").ResearchWorkflow, action: "approve" | "cancel"): Promise<import("./types").ResearchWorkflow> {
    const body = action === "approve"
      ? { revision: run.revision, sha256: run.plan.sha256 }
      : { revision: run.revision };
    return this.request(`/workflows/runs/${encodeURIComponent(run.id)}/${action}`, {
      method: "POST", body: JSON.stringify(body),
    });
  }
  approveRun(runId: string, planRevision: number): Promise<Record<string, unknown>> {
    return this.request(`/runs/${runId}/approval`, { method: "POST", body: JSON.stringify({ action: "approve", plan_revision: planRevision }) });
  }
  cancelRun(runId: string): Promise<Record<string, unknown>> {
    return this.request(`/runs/${runId}/cancel`, { method: "POST", body: "{}" });
  }
  runPlan(runId: string): Promise<{ run_id: string; plan_revision: number; plan: Record<string, unknown> }> {
    return this.request(`/runs/${runId}/plan`);
  }
  run(runId: string): Promise<Record<string, unknown>> { return this.request(`/runs/${runId}`); }
  artifacts(runId: string): Promise<{ run_id: string; artifacts: Array<{ artifact_id: string; sha256: string; name?: string; media_type?: string }> }> { return this.request(`/runs/${runId}/artifacts`); }
  async readArtifact(url: string, signal: AbortSignal): Promise<{ blob: Blob; type: string }> {
    const allowedArtifactUrl =
      /^\/api\/v1\/runs\/[\w-]+\/artifacts\/[^/?#]+$/.test(url) ||
      /^\/api\/v1\/control-center\/aidd\/runs\/[\w-]+\/artifacts\/[^/?#]+$/.test(url) ||
      /^\/api\/v1\/workbench\/conversations\/[\w-]+\/research\/[\w-]+\/artifacts\/[^/?#]+$/.test(url);
    if (!allowedArtifactUrl) throw new Error("非受控文件地址");
    const response = await fetch(url, { signal });
    if (!response.ok || !response.body) throw new Error("文件不可用或完整性核验失败");
    const limit = 8 * 1024 * 1024;
    if (Number(response.headers.get("content-length")) > limit) { await response.body.cancel(); throw new Error("文件超过 8 MiB 预览上限，请下载核查"); }
    const reader = response.body.getReader(); const parts: Uint8Array<ArrayBuffer>[] = []; let size = 0;
    try { while (true) { const part = await reader.read(); if (part.done) break; size += part.value.byteLength;
      if (size > limit) throw new Error("文件超过 8 MiB 预览上限，请下载核查");
      parts.push(new Uint8Array(part.value));
    } } finally { await reader.cancel().catch(() => undefined); reader.releaseLock(); }
    const type = response.headers.get("content-type")?.split(";")[0] ?? "application/octet-stream";
    return { blob: new Blob(parts, { type }), type };
  }
  artifactUrl(runId: string, artifactId: string): string { return `${this.base}/runs/${runId}/artifacts/${encodeURIComponent(artifactId)}`; }
  datasetValidation(datasetId: string): Promise<Record<string, unknown>> { return this.request(`/datasets/${encodeURIComponent(datasetId)}/validation`); }
  async uploadDataset(counts: File, metadata: File): Promise<{ dataset_id: string }> {
    const form = new FormData(); form.append("counts", counts); form.append("metadata", metadata);
    const response = await fetch(`${this.base}/datasets`, { method: "POST", body: form, headers: this.csrf ? { "X-CSRF-Token": this.csrf } : {} });
    if (!response.ok) throw new ApiError("DATASET_UPLOAD_FAILED", response.status);
    return (await response.json()) as { dataset_id: string };
  }
  async profiles(): Promise<{ items: ModelProfile[] }> {
    const items = new Map<string, ModelProfile>(), seen = new Set<string>();
    let cursor: string | null | undefined;
    do {
      const query = new URLSearchParams({ limit: '100' });
      if (cursor) query.set('cursor', cursor);
      const page = await this.request<{ items: ModelProfile[]; next_cursor?: string | null }>(`/model-profiles?${query}`);
      for (const item of page.items) items.set(item.id, item);
      cursor = page.next_cursor;
      if (cursor) { if (seen.has(cursor) || seen.size >= 100) throw new Error('MODEL_DIRECTORY_INVALID'); seen.add(cursor); }
    } while (cursor);
    return { items: [...items.values()] };
  }
  private async mutateModel<T>(path: string, init: RequestInit): Promise<T> {
    const value = await this.request<T>(path, init); announceModelsChanged(); return value;
  }
  saveProfile(payload: Record<string, unknown>): Promise<ModelProfile> { return this.mutateModel("/model-profiles", { method: "POST", body: JSON.stringify(payload) }); }
  updateProfile(profileId: string, expectedRevision: number, payload: Record<string, unknown>): Promise<ModelProfile> {
    return this.mutateModel<ModelProfile>(`/model-profiles/${profileId}`, { method: "PATCH", body: JSON.stringify({ ...payload, expected_revision: expectedRevision }) });
  }
  deleteProfile(profileId: string, expectedRevision: number): Promise<void> {
    return this.mutateModel<void>(`/model-profiles/${profileId}?expected_revision=${expectedRevision}`, { method: "DELETE" }).then(() => undefined);
  }
  saveCredential(profileId: string, key: string): Promise<ModelProfile> { return this.mutateModel<ModelProfile>(`/model-profiles/${profileId}/credential`, { method: "PUT", body: JSON.stringify({ key }) }); }
  clearCredential(profileId: string): Promise<ModelProfile> { return this.mutateModel<ModelProfile>(`/model-profiles/${profileId}/credential`, { method: "DELETE" }); }
  probeProfile(profileId: string): Promise<{ ok: boolean; code?: string }> { return this.request<{ ok: boolean; code?: string }>(`/model-profiles/${profileId}/test`, { method: "POST", body: "{}" }); }
  geoSource(sourceId: string): Promise<GeoSourceState> { return this.request(`/geo/sources/${encodeURIComponent(sourceId)}`); }
  private geoSearchPath(searchId: string, suffix = "", conversationId?: string): string {
    return `/geo/searches/${encodeURIComponent(searchId)}${suffix}${conversationId ? `?conversation_id=${encodeURIComponent(conversationId)}` : ""}`;
  }
  geoSearch(searchId: string, conversationId?: string): Promise<GeoSearchState> { return this.request(this.geoSearchPath(searchId, "", conversationId)); }
  nextGeoSearchPage(searchId: string, pageToken: string, revision: number, conversationId?: string): Promise<GeoSearchState> {
    return this.request(this.geoSearchPath(searchId, "/pages", conversationId), { method: "POST", body: JSON.stringify({ page_token: pageToken, revision }) });
  }
  selectGeoSearchResult(searchId: string, accession: string, revision: number, conversationId?: string): Promise<GeoSearchState> {
    return this.request(this.geoSearchPath(searchId, "/selection", conversationId), { method: "POST", body: JSON.stringify({ accession, revision }) });
  }
  cancelGeoSearch(searchId: string, conversationId?: string): Promise<GeoSearchState> { return this.request(this.geoSearchPath(searchId, "/cancel", conversationId), { method: "POST", body: "{}" }); }
  createGeoImport(sourceId: string, candidateId: string, revision: number): Promise<GeoImportState> {
    return this.request(`/geo/sources/${encodeURIComponent(sourceId)}/imports`, { method: "POST", body: JSON.stringify({ candidate_id: candidateId, revision, prepare_mapping: false }) });
  }
  geoSourceImports(sourceId: string, chat: string): Promise<GeoImportState[]> {
    return this.request(`/geo/sources/${encodeURIComponent(sourceId)}/imports?conversation_id=${encodeURIComponent(chat)}`);
  }
  geoOriginalFile(sourceId: string, importId: string, chat: string): string {
    return `${this.base}/geo/sources/${encodeURIComponent(sourceId)}/imports/${encodeURIComponent(importId)}/file?conversation_id=${encodeURIComponent(chat)}`;
  }
  prepareGeoMapping(importId: string, chat: string): Promise<GeoImportState> {
    return this.request(`/geo/imports/${encodeURIComponent(importId)}/mapping?conversation_id=${encodeURIComponent(chat)}`, { method: "POST", body: "{}" });
  }
  geoImport(importId: string): Promise<GeoImportState> { return this.request(`/geo/imports/${encodeURIComponent(importId)}`); }
  submitGeoSelection(importId: string, selection: GeoSelection): Promise<GeoImportState> {
    return this.request(`/geo/imports/${encodeURIComponent(importId)}/selection`, { method: "POST", body: JSON.stringify(selection) });
  }
  cancelGeoImport(importId: string): Promise<GeoImportState> { return this.request(`/geo/imports/${encodeURIComponent(importId)}/cancel`, { method: "POST", body: "{}" }); }
  skillRoot(): Promise<{ root: string; configured: boolean }> { return this.request("/extensions/skill-roots"); }
  setSkillRoot(root: string): Promise<{ root: string; configured: boolean }> { return this.request("/extensions/skill-roots", { method: "PATCH", body: JSON.stringify({ root }) }); }
  skills(): Promise<{ items: SkillRecord[] }> { return this.request("/extensions/skills"); }
  rescanSkills(): Promise<{ items: SkillRecord[]; errors: Array<{ relative_path: string; code: string }> }> { return this.request("/extensions/skills/rescan", { method: "POST", body: "{}" }); }
  skill(skillId: string): Promise<SkillDetail> { return this.request(`/extensions/skills/${encodeURIComponent(skillId)}`); }
  setSkillEnabled(skillId: string, enabled: boolean, expectedHash?: string): Promise<{ record: SkillRecord }> { return this.request(`/extensions/skills/${encodeURIComponent(skillId)}`, { method: "PATCH", body: JSON.stringify({ enabled, ...(enabled ? { expected_hash: expectedHash } : {}) }) }); }
  mcpServers(): Promise<{ items: McpServer[] }> { return this.request("/extensions/mcp/servers"); }
  createMcpServer(payload: Record<string, unknown>): Promise<McpServer> { return this.request("/extensions/mcp/servers", { method: "POST", body: JSON.stringify(payload) }); }
  updateMcpServer(serverId: string, expectedRevision: number, payload: Record<string, unknown>): Promise<McpServer> { return this.request(`/extensions/mcp/servers/${encodeURIComponent(serverId)}`, { method: "PATCH", body: JSON.stringify({ ...payload, expected_revision: expectedRevision }) }); }
  setMcpCredential(serverId: string, ref: string, value: string): Promise<{ configured: boolean; ref: string }> { return this.request(`/extensions/mcp/servers/${encodeURIComponent(serverId)}/credential`, { method: "PUT", body: JSON.stringify({ ref, value }) }); }
  connectMcpServer(serverId: string): Promise<{ server_id: string; protocol_version?: string | null }> { return this.request(`/extensions/mcp/servers/${encodeURIComponent(serverId)}/connect`, { method: "POST", body: "{}" }); }
  disconnectMcpServer(serverId: string): Promise<{ server_id: string; connected: boolean }> { return this.request(`/extensions/mcp/servers/${encodeURIComponent(serverId)}/disconnect`, { method: "POST", body: "{}" }); }
  tools(): Promise<{ items: ToolDescriptor[] }> { return this.request("/extensions/tools"); }
  setToolPolicy(name: string, policy: ToolPolicy, expectedCapabilityRevision: string): Promise<ToolDescriptor> { return this.request(`/extensions/tools/${encodeURIComponent(name)}`, { method: "PATCH", body: JSON.stringify({ policy, expected_capability_revision: expectedCapabilityRevision }) }); }

  assessmentDatasets(): Promise<{ items: import('./knowledgeAssessment').ReferenceDataset[] }> {
    return this.request('/knowledge/assessment-datasets');
  }
  async importAssessmentDataset(body: string): Promise<import('./knowledgeAssessment').ReferenceDataset> {
    const response = await fetch(`${this.base}/knowledge/assessment-datasets`, {
      method: 'POST', body, headers: { 'Content-Type': 'application/json',
        ...(this.csrf ? { 'X-CSRF-Token': this.csrf } : {}) },
    });
    if (!response.ok) {
      const payload = await response.json().catch(() => null) as
        {detail?: {issues?: {field: string; issue: string}[]; code?: string}} | null;
      const fields = payload?.detail?.issues?.map((entry) => `${entry.field} (${entry.issue})`).join('、');
      throw new ApiError(fields ? `题集格式有误 · ${fields}`
        : payload?.detail?.code ?? 'REQUEST_FAILED', response.status);
    }
    return response.json();
  }
  assessmentExampleUrl(): string { return `${this.base}/knowledge/assessment-datasets/example`; }
  assessmentModels(): Promise<{ items: import('./knowledgeAssessment').AssessmentModel[] }> {
    return this.request('/knowledge/assessment-models');
  }
  assessments(): Promise<{ items: import('./knowledgeAssessment').AssessmentSummary[] }> {
    return this.request('/knowledge/assessments', { cache: 'no-store' });
  }
  assessment(id: string): Promise<import('./knowledgeAssessment').AssessmentRun> {
    return this.request(`/knowledge/assessments/${encodeURIComponent(id)}`, { cache: 'no-store' });
  }
  changeAssessment(id: string, action: 'cancel' | 'resume'): Promise<import('./knowledgeAssessment').AssessmentRun> {
    return this.request(`/knowledge/assessments/${encodeURIComponent(id)}/${action}`, { method: 'POST' });
  }
  async submitAssessment(form: FormData): Promise<import('./knowledgeAssessment').AssessmentRun> {
    const response = await fetch(`${this.base}/knowledge/assessments`, {
      method: 'POST', body: form, headers: this.csrf ? { 'X-CSRF-Token': this.csrf } : {},
    });
    if (!response.ok) {
      const body = (await response.json().catch(() => ({}))) as ErrorBody;
      throw new ApiError(body.detail?.code ?? 'REQUEST_FAILED', response.status);
    }
    return response.json();
  }
  assessmentPdfUrl(document: string, page?: number): string {
    return `${this.base}/knowledge/documents/${encodeURIComponent(document)}/pdf${page ? `#page=${page}` : ''}`;
  }
  validateAssessmentEvidence(reference: import('./knowledge').EvidenceRef): Promise<unknown> {
    return this.request('/knowledge/evidence/validate', { method: 'POST', body: JSON.stringify(reference) });
  }
  knowledgeBases(): Promise<{ items: KnowledgeBase[] }> { return this.request("/knowledge/bases"); }
  wikiPreflight(base: string, payload: WikiRequest): Promise<WikiPreflight> { return this.request(`${wikiPath(base)}/preflight`, { method: "POST", body: JSON.stringify(payload) }); }
  wikiBuild(base: string, payload: WikiRequest, retryId?: string): Promise<WikiJob> { return this.request(`${wikiPath(base)}/${retryId ? `jobs/${encodeURIComponent(retryId)}/retry` : "build"}`, { method: "POST", body: JSON.stringify(payload) }); }
  wikiStatus(base: string): Promise<WikiJob | null> { return this.request(`${wikiPath(base)}/status`); }
  wikiCancel(base: string, job: string): Promise<WikiJob> { return this.request(`${wikiPath(base)}/jobs/${encodeURIComponent(job)}/cancel`, { method: "POST", body: "{}" }); }
  wikiPages(base: string): Promise<WikiList> { return this.request(`${wikiPath(base)}/pages`); }
  wikiPage(base: string, page: string): Promise<WikiPage> { return this.request(`${wikiPath(base)}/pages/${encodeURIComponent(page)}`); }
  wikiEvidence(base: string, page: string, chunk: string): Promise<EvidencePreview> { return this.request(`${wikiPath(base)}/pages/${encodeURIComponent(page)}/evidence/${encodeURIComponent(chunk)}`); }
  wikiUrl(base: string, page: string, suffix: string): string { return `${this.base}${wikiPath(base)}/pages/${encodeURIComponent(page)}/${suffix}`; }
  createKnowledgeBase(name: string): Promise<KnowledgeBase> { return this.request("/knowledge/bases", { method: "POST", body: JSON.stringify({ name }) }); }
  renameKnowledgeBase(id: string, name: string): Promise<KnowledgeBase> { return this.request(`/knowledge/bases/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify({ name }) }); }
  deleteKnowledgeBase(id: string): Promise<void> { return this.request(`/knowledge/bases/${encodeURIComponent(id)}`, { method: "DELETE" }); }
  knowledgeDocuments(id: string): Promise<{ items: KnowledgeDocument[] }> { return this.request(`/knowledge/bases/${encodeURIComponent(id)}/documents`); }
  knowledgeReadiness(retrieval = false): Promise<KnowledgeReady> { return this.request(`/knowledge/${retrieval ? "retrieval/" : ""}readiness`); }
  knowledgeUploadLimits(): Promise<KnowledgeUploadLimits> { return this.request("/knowledge/limits"); }
  knowledgeIndex(id: string): Promise<IndexState> { return this.request(`/knowledge/documents/${encodeURIComponent(id)}/index`); }
  indexKnowledgeDocument(id: string): Promise<KnowledgeJob> { return this.request(`/knowledge/documents/${encodeURIComponent(id)}/index`, { method: "POST" }); }
  retryKnowledgeDocument(id: string): Promise<KnowledgeJob> { return this.request(`/knowledge/documents/${encodeURIComponent(id)}/retry`, { method: "POST" }); }
  deleteKnowledgeDocument(id: string): Promise<void> { return this.request(`/knowledge/documents/${encodeURIComponent(id)}`, { method: "DELETE" }); }
  cancelKnowledgeJob(id: string, index = false): Promise<KnowledgeJob> { return this.request(`/knowledge/${index ? "index-jobs" : "jobs"}/${encodeURIComponent(id)}/cancel`, { method: "POST" }); }
  async uploadKnowledgeDocuments(id: string, files: File[]): Promise<unknown> {
    const body = new FormData(); files.forEach((file) => body.append("files", file));
    const response = await fetch(`${this.base}/knowledge/bases/${encodeURIComponent(id)}/documents`, { method: "POST", body, headers: this.csrf ? { "X-CSRF-Token": this.csrf } : {} });
    if (!response.ok) { const failure = await response.json() as ErrorBody; throw new ApiError(failure.detail?.code ?? "PDF_UPLOAD_FAILED", response.status); }
    return response.json();
  }
  knowledgeTask(conversation: string, turn: string): Promise<KnowledgeTask> { return this.request(`${knowledgeTurnPath(conversation, turn)}/knowledge`); }
  knowledgeEvents(conversation: string, turn: string, signal: AbortSignal) { return readKnowledgeEvents(`${this.base}${knowledgeTurnPath(conversation, turn)}/knowledge/events`, signal); }
  evidencePreview(conversation: string, turn: string, chunk: string): Promise<EvidencePreview> { return this.request(`${knowledgeTurnPath(conversation, turn)}/evidence/${encodeURIComponent(chunk)}`); }
  evidenceUrl(conversation: string, turn: string, chunk: string, resource: "pdf" | "image" | "page"): string { return `${this.base}${knowledgeTurnPath(conversation, turn)}/evidence/${encodeURIComponent(chunk)}/${resource}`; }

  async *events(conversationId: string, signal?: AbortSignal): AsyncGenerator<WorkbenchEvent> {
    let after = 0; let delay = 250;
    while (!signal?.aborted) {
      try {
        const response = await fetch(`${this.base}/workbench/conversations/${conversationId}/events?after=${after}`, { headers: this.csrf ? { "X-CSRF-Token": this.csrf } : {}, signal });
        if (!response.ok || !response.body) throw new ApiError("EVENT_STREAM_FAILED", response.status);
        const reader = response.body.getReader(); const decoder = new TextDecoder(); let buffer = "";
        while (!signal?.aborted) {
          const part = await reader.read(); if (part.done) break;
          buffer += decoder.decode(part.value, { stream: true });
          const blocks = buffer.split("\n\n"); buffer = blocks.pop() ?? "";
          for (const block of blocks) { const event = parseEventBlock(block); if (event) { after = Math.max(after, event.seq); delay = 250; yield event; } }
        }
      } catch (error) { if (signal?.aborted) return; if (error instanceof ApiError && error.status === 422) throw error; }
      await new Promise((resolve) => setTimeout(resolve, delay)); delay = Math.min(delay * 2, 30_000);
    }
  }
}
