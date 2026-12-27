import { useModelDirectory } from './features/models/modelDirectory';
import { useEffect, useMemo, useRef, useState } from "react";
import { ApiClient } from "./api/client";
import type { Conversation, McpServer, Project, ToolDescriptor } from "./api/types";
import type { KnowledgeBase } from "./api/knowledge";
import "./agent-shell.css";
import { DataManagement } from "./features/projects/DataManagement";
import { ProjectSidebar } from "./features/projects/ProjectSidebar";
import { ModelSettings, type ModelPayload } from "./features/models/ModelSettings";
import type {ModelConnection} from './api/modelConnections';
import { modelFailure as turnFailure } from "./features/models/errors";
import { SkillSettings, type SkillView } from "./features/extensions/SkillSettings";
import { McpSettings, type McpDraft } from "./features/extensions/McpSettings";

import { appApiBase, appLinks } from "./apps/links";
import { buildHandoffPrompt, consumeAgentHandoff } from "./apps/handoff";
import { ChatWorkspace, emptyDraft, type ChatDraft } from "./features/chat/ChatWorkspace";
import { DryLabHome } from "./features/home/DryLabHome";

export function App({ api: suppliedApi }: { api?: ApiClient }) {

  const navigation = useRef(0);
  const defaultApi = useMemo(() => new ApiClient(appApiBase), []); const api = suppliedApi ?? defaultApi;
  const [projects, setProjects] = useState<Project[]>([]), [activeProjectId, setActiveProjectId] = useState("");
  const [conversations, setConversations] = useState<Conversation[]>([]), [selected, setSelected] = useState<Conversation | null>(null);
  const activeProjectRef=useRef(activeProjectId); activeProjectRef.current=activeProjectId;
  const selectedRef=useRef(selected); selectedRef.current=selected;
  const projectsRef=useRef(projects); projectsRef.current=projects;
  const [drafts, setDrafts] = useState<Record<string, ChatDraft>>({});
  const [editingProfileId, setEditingProfileId] = useState("");
  const [skillRoot, setSkillRoot] = useState(""), [skills, setSkills] = useState<SkillView[]>([]), [skillErrors, setSkillErrors] = useState<Array<{ relative_path: string; code: string }>>([]);
  const [mcpServers, setMcpServers] = useState<McpServer[]>([]), [tools, setTools] = useState<ToolDescriptor[]>([]);
  const [showExtensions, setShowExtensions] = useState(false), [extensionTab, setExtensionTab] = useState<"models" | "skills" | "mcp" | "data">("models");
  const [showCatalog, setShowCatalog] = useState(false);
  const [domainMode, setDomainMode] = useState<"all" | "omics" | "aidd">(() => {
    const param = new URLSearchParams(window.location.search).get("domain");
    if (param === "omics" || param === "aidd" || param === "all") return param;
    const saved = localStorage.getItem("bioagent.domain_mode");
    return saved === "omics" || saved === "aidd" ? saved : "all";
  });
  const switchDomain = (next: "all" | "omics" | "aidd") => {
    setDomainMode(next);
    localStorage.setItem("bioagent.domain_mode", next);
  };
  const [projectsLoaded, setProjectsLoaded] = useState(false);
  const { profiles, setProfiles } = useModelDirectory(api, !(showExtensions && extensionTab === "models"));
  const [modelConnections,setModelConnections]=useState<ModelConnection[]>([]);
  useEffect(()=>{let alive=true;void api.modelConnections().then(value=>{if(alive)setModelConnections(value.items);}).catch(()=>{});return()=>{alive=false;};},[api,profiles]);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false), [error, setError] = useState("");
  const [notice,setNotice]=useState("");
  const [catalogRevision,setCatalogRevision]=useState(0);
  async function catalogWrite<T>(write:()=>Promise<T>):Promise<T> {
    const value=await write(); setCatalogRevision(revision=>revision+1); return value;
  }
  const applyProjectState=(value:Project)=>{
    setProjects(items=>items.map(item=>item.id===value.id?value:item));
    if(value.archived||value.deleted){
      if(activeProjectRef.current===value.id){navigation.current++;setConversations([]);setActiveProjectId(projectsRef.current.find(item=>item.id!==value.id&&!item.archived&&!item.deleted)?.id??'');}
      setSelected(current=>current?.project_id===value.id?null:current);
    }
  };
  const [knowledgeBases, setKnowledgeBases] = useState<KnowledgeBase[]>([]);
  const refreshKnowledge = () => void api.knowledgeBases().then((result) => setKnowledgeBases(result.items)).catch(() => undefined);
  const projectRefresh = useRef(0);
  const urlTarget = useMemo(() => {
    const params = new URLSearchParams(window.location.search);
    return { project: params.get("project") ?? "", chat: params.get("chat") ?? "" };
  }, []);
  const refreshProjects = async () => { const request = ++projectRefresh.current; const result = await api.projects(); if(request !== projectRefresh.current) return; setProjects(result.items); const visible=result.items.filter(p=>!p.archived&&!p.deleted); setActiveProjectId(id=> { if(visible.some(p=>p.id===id))return id; if(urlTarget.project && visible.some(p=>p.id===urlTarget.project)) return urlTarget.project; let remembered=''; try { remembered=JSON.parse(localStorage.getItem('bioagent.workbench.chat')??'null')?.project; } catch {} return visible.find(p=>p.id===remembered)?.id??visible[0]?.id??''; }); setSelected(current=>current&&visible.some(p=>p.id===current.project_id)?current:null); };
  useEffect(() => { void api.bootstrap().then(() => { void refreshProjects().catch(()=>setError("无法读取项目列表。")).finally(()=>setProjectsLoaded(true)); refreshKnowledge(); }).catch(() => { setError("后端尚未连接，请检查本地 API。"); setProjectsLoaded(true); }); }, [api]);
  useEffect(() => { if (!activeProjectId) { setConversations([]); setSelected(null); return; } let live = true; const version=navigation.current; void api.conversations(activeProjectId).then((result) => { if (!live || version!==navigation.current) return; const items = result.items.filter((item) => !item.archived && !item.deleted && item.project_id === activeProjectId); setConversations(items); let remembered = urlTarget.chat && items.some(item => item.id === urlTarget.chat) ? urlTarget.chat : ""; if (!remembered) { try { const saved = JSON.parse(localStorage.getItem("bioagent.workbench.chat") ?? "null"); if (saved?.project === activeProjectId) remembered = saved.chat; } catch {} } setSelected((current) => current?.project_id === activeProjectId && items.some((item) => item.id === current.id) ? current : items.find((item) => item.id === remembered) ?? null); }).catch(() => { if (live) setError("无法读取项目对话。"); }); return () => { live = false; }; }, [api, activeProjectId]);
  useEffect(() => { if (selected) localStorage.setItem("bioagent.workbench.chat", JSON.stringify({ project: selected.project_id, chat: selected.id })); }, [selected?.id]);
  const updateConversation = (value: Conversation) => { setConversations((items) => items.map((item) => item.id === value.id ? value : item)); setSelected((current) => current?.id === value.id ? value : current); };
  const chooseProject = (project: Project) => { navigation.current++; if (project.id !== activeProjectId) { setSelected(null); setConversations([]); setActiveProjectId(project.id); } setMobileSidebarOpen(false); };
  const createProject = async (title: string) => { const version = navigation.current; const project=await api.createProject(title); setProjects(items=>[...items,project]); if(version!==navigation.current)return; navigation.current++; setSelected(null); setConversations([]); setActiveProjectId(project.id); };
  const renameProject = async (id:string,title:string) => { const value=await catalogWrite(()=>api.updateProject(id,{title})); setProjects(items=>items.map(p=>p.id===id?value:p)); setNotice("项目已改名。"); };
  const hideProject = async (id:string,trash:boolean) => {
    const value=await catalogWrite(()=>trash?api.deleteProject(id):api.updateProject(id,{archived:true}));
    applyProjectState(value); setNotice(trash?'项目已移入回收站，可在设置 → 数据管理 → 回收站恢复。':'项目已归档，可在设置 → 数据管理 → 已归档恢复。');
    try{await refreshProjects();}catch{setError('项目操作已保存，但项目列表刷新失败。请稍后刷新列表。');}
  };
  const createConversation = async (projectId:string,title:string) => {
    const version=navigation.current;
    let targetProjectId=projectId||activeProjectRef.current||projectsRef.current.find(p=>!p.archived&&!p.deleted)?.id||"";
    if(!targetProjectId){
      const createdProject=await api.createProject("默认科研项目");
      setProjects(items=>[...items,createdProject]);
      targetProjectId=createdProject.id;
    }
    const value=await api.createConversation(targetProjectId,title);
    if(version!==navigation.current)return;
    navigation.current++;
    setActiveProjectId(targetProjectId);
    setConversations(items=>items.filter(item=>item.project_id===targetProjectId).concat(value));
    setSelected(value);
    setMobileSidebarOpen(false);
  };
  const renameConversation = async(id:string,title:string)=>{updateConversation(await catalogWrite(()=>api.updateConversation(id,{title})));setNotice("聊天已改名。");};
  const hideConversation = async(id:string,trash:boolean)=>{await catalogWrite(()=>trash?api.deleteConversation(id):api.updateConversation(id,{archived:true}));if(selectedRef.current?.id===id)navigation.current++;setConversations(items=>items.filter(c=>c.id!==id));setSelected(current=>current?.id===id?null:current);setNotice(trash?'聊天已移入回收站，可在设置 → 数据管理 → 回收站恢复。':'聊天已归档，可在设置 → 数据管理 → 已归档恢复。');};
  const lifecycle = async(action:()=>Promise<unknown>)=>{try { await action(); } catch(e) { const code=e instanceof Error?e.message:''; throw new Error(code==='DELETE_ACTIVE_TURN'?'请先处理进行中的任务（排队、运行或待审批），再删除。':code==='PURGE_REQUIRES_TRASH'?'该项目或聊天已不在回收站，请刷新列表后重试。':code==='WORKBENCH_DELETED'?'该项目或聊天已在回收站，请先恢复。':'操作失败，请重试。'); }};
  const loadLibrary = async()=>{const {items}=await api.projects(); const pages=await Promise.all(items.map(p=>api.conversations(p.id)));return {projects:items,conversations:pages.flatMap(p=>p.items)};};
  const restore = async(item:Project,chat:boolean,trash:boolean)=>{
    const version=navigation.current;
    await lifecycle(async()=>{
      if(chat){
        const value=await catalogWrite(()=>trash?api.restoreConversation(item.id):api.updateConversation(item.id,{archived:false}));
        const projectId=value.project_id;
        if(version===navigation.current&&projectId===activeProjectRef.current)setConversations(items=>[...items.filter(current=>current.id!==value.id),...(!value.archived&&!value.deleted?[value]:[])]);
        try{const result=await api.conversations(projectId);if(version===navigation.current&&projectId===activeProjectRef.current)setConversations(result.items.filter(current=>!current.archived&&!current.deleted));}
        catch{setError('聊天已恢复，但对话列表刷新失败。请稍后刷新列表。');}
      }else{
        const value=await catalogWrite(()=>trash?api.restoreProject(item.id):api.updateProject(item.id,{archived:false}));applyProjectState(value);
        if(!activeProjectRef.current&&version===navigation.current&&!value.archived&&!value.deleted){navigation.current++;setActiveProjectId(value.id);}
        try{await refreshProjects();}catch{setError('项目已恢复，但项目列表刷新失败。请稍后刷新列表。');}
      }
      setNotice(trash&&item.archived?'已恢复到已归档，请在设置 → 数据管理 → 已归档继续恢复。':'已恢复到所属项目的正常列表。');
    });
  };
  const purge = async(item:Project,chat:boolean)=>lifecycle(async()=>{
    await catalogWrite(()=>chat?api.purgeConversation(item.id):api.purgeProject(item.id));
    if(!chat)setProjects(items=>items.filter(current=>current.id!==item.id));
    setConversations(items=>items.filter(current=>chat?current.id!==item.id:current.project_id!==item.id));
    setNotice('已永久删除工作台记录，无法恢复。独立科研分析记录和产物保留。');
  });
  const openKnowledge = () => { window.open(appLinks.knowledge, "_blank", "noopener,noreferrer"); };
  const openSettings = () => { setShowExtensions(true); setShowCatalog(false); setMobileSidebarOpen(false); };
  const launchPrompt = async (prompt: string, title?: string) => {
    try {
      await api.bootstrap();
      let target = selectedRef.current;
      if (!target) {
        let projectId = activeProjectRef.current || projectsRef.current.find((p) => !p.archived && !p.deleted)?.id || "";
        if (!projectId) {
          const createdProject = await api.createProject("科研工作区");
          setProjects((items) => [...items, createdProject]);
          projectId = createdProject.id;
          setActiveProjectId(projectId);
        }
        const cleanTitle = (title?.trim() || "新建科研对话").slice(0, 32);
        const createdChat = await api.createConversation(projectId, cleanTitle);
        setConversations((items) => items.filter((item) => item.project_id === projectId).concat(createdChat));
        setSelected(createdChat);
        target = createdChat;
      }
      setDrafts((current) => ({ ...current, [target.id]: { ...(current[target.id] ?? emptyDraft()), text: prompt } }));
      setShowCatalog(false);
      setShowExtensions(false);
    } catch {
      setError("无法自动创建对话，请先在左侧选择或新建项目。");
    }
  };
  const refreshExtensions = () => void (async () => { try { const [root, records, servers, directory] = await Promise.all([api.skillRoot(), api.skills(), api.mcpServers(), api.tools()]); const details = await Promise.all(records.items.map((record) => api.skill(record.id).catch(() => ({ record })))); setSkillRoot(root.root); setSkills(details.map((detail) => ({ ...detail.record, preview: "snapshot" in detail ? detail.snapshot?.content : undefined, references: "snapshot" in detail ? detail.snapshot?.references : undefined }))); setMcpServers(servers.items); setTools(directory.items); } catch { setError("无法读取扩展设置。"); } })();
  useEffect(() => { refreshExtensions(); }, [api]);
  const handoffConsumed = useRef(false);
  useEffect(() => {
    if (!projectsLoaded || handoffConsumed.current) return;
    const params = new URLSearchParams(window.location.search);
    if (params.get("handoff") !== "1") return;
    const payload = consumeAgentHandoff();
    if (!payload) return;
    handoffConsumed.current = true;
    void launchPrompt(buildHandoffPrompt(payload), `AIDD 交接 · ${payload.toolName}`);
  }, [projectsLoaded, activeProjectId]);
  const persistModel = async (payload: ModelPayload, id?: string, revision?: number) => {
    const configuration = { label: payload.label, provider: payload.provider, model: payload.model, base_url: payload.baseUrl, structured_method: "function_calling", thinking: payload.thinking ?? "default" };
    let createdId = id;
    try {
      const profile = id && revision ? await api.updateProfile(id, revision, configuration) : payload.connectionId && payload.connectionRevision ? await api.enableConnectionModel(payload.connectionId,{model:payload.model,label:payload.label,expected_revision:payload.connectionRevision,structured_method:'function_calling',thinking:payload.thinking??'default'}) : await api.saveProfile(configuration);
      createdId = profile.id;
      const saved = payload.apiKey && payload.provider !== "ollama" ? await api.saveCredential(profile.id, payload.apiKey) : profile;
      setProfiles((items) => [...items.filter((item) => item.id !== saved.id), saved]);
      setEditingProfileId(saved.id);
      setError("模型配置已保存，请在聊天输入区选择使用。 ");
    } catch {
      try { setProfiles((await api.profiles()).items); if (createdId) setEditingProfileId(createdId); } catch { /* Preserve existing state if backend is offline. */ }
      throw new Error("配置或凭据保存失败，请检查后端连接及系统凭据库后重试。部分配置可能已保存，请确认凭据状态。");
    }
  };
  const saveModel = (payload: ModelPayload) => persistModel(payload);
  const updateModel = (id: string, revision: number, payload: ModelPayload) => persistModel(payload, id, revision);
  const saveMcp = async (draft: McpDraft) => { try { const payload = { label: draft.label, transport: draft.transport, ...(draft.transport === "stdio" ? { stdio: { executable: draft.executable, argv: draft.argv, cwd: draft.cwd, env_refs: draft.credentialRef ? { MCP_CREDENTIAL: draft.credentialRef } : {} } } : { http: { endpoint: draft.endpoint, header_refs: draft.credentialRef ? { Authorization: draft.credentialRef } : {} } }) }; const server = draft.serverId && draft.revision !== undefined ? await api.updateMcpServer(draft.serverId, draft.revision, payload) : await api.createMcpServer(payload); if (draft.credentialValue) await api.setMcpCredential(server.id, draft.credentialRef, draft.credentialValue); refreshExtensions(); } catch { setError("MCP 服务保存失败。"); } };
  const rescanSkills = () => void api.rescanSkills().then((result) => { setSkills((current) => result.items.map((record) => ({ ...record, changed: current.some((skill) => skill.id === record.id && skill.sha256 !== record.sha256) }))); setSkillErrors(result.errors); if (result.errors.length) setError("Skills 扫描发现校验错误。"); }).catch(() => setError("Skills 扫描失败。"));
  const activeProject = projects.find((item) => item.id === activeProjectId);
  return <div className="app-shell"><ProjectSidebar projects={projects} activeProjectId={activeProjectId} selectedConversationId={selected?.id} conversations={conversations} mobileOpen={mobileSidebarOpen} onMobileClose={() => setMobileSidebarOpen(false)} onProject={chooseProject} onConversation={(chat) => { navigation.current++; setSelected(chat); setShowCatalog(false); setMobileSidebarOpen(false); }} onCreateProject={createProject} onRenameProject={renameProject} onArchiveProject={(id)=>lifecycle(()=>hideProject(id,false))} onDeleteProject={(id)=>lifecycle(()=>hideProject(id,true))} onCreateConversation={createConversation} onRenameConversation={renameConversation} onArchiveConversation={(id)=>lifecycle(()=>hideConversation(id,false))} onDeleteConversation={(id)=>lifecycle(()=>hideConversation(id,true))} onOpenSettings={openSettings} /><main className="conversation"><header className="workspace-topbar"><button className="mobile-sidebar-toggle" onClick={() => setMobileSidebarOpen(true)}>项目与对话</button><span title={`${activeProject?.title??"本地工作台"} / ${selected?.title??"干实验目录"}`}>{activeProject?.title ?? "本地工作台"} / {selected?.title ?? "干实验目录"}</span><div className="domain-switcher" role="group" aria-label="科研领域一键切换">{([["all", "全领域"], ["omics", "多组学生信"], ["aidd", "AIDD 药物发现"]] as const).map(([id, label]) => <button key={id} type="button" className={domainMode === id ? "is-active" : undefined} aria-pressed={domainMode === id} onClick={() => switchDomain(id)}>{label}</button>)}</div>{selected && <button type="button" className={showCatalog ? "is-active" : undefined} onClick={() => { setShowExtensions(false); setShowCatalog((value) => !value); }}>{showCatalog ? "返回当前对话" : "干实验目录"}</button>}<nav className="workspace-switcher" aria-label="工作区切换"><span className="is-current">科研对话</span><a href={appLinks.knowledge}>知识库</a><a href={appLinks.control}>管理中台</a></nav>{(error||notice) && <button onClick={() => {setError("");setNotice("");}}>清除提示</button>}</header>{error && <p className="error" role="alert">{error}</p>}{notice&&<p className="hint sidebar-notice" role="status">{notice}</p>}<div className="chat-host" hidden={showExtensions}>{selected && !showCatalog ? <ChatWorkspace key={selected.id} api={api} conversation={selected} domainMode={domainMode} profiles={profiles} knowledgeBases={knowledgeBases} draft={drafts[selected.id] ?? emptyDraft()} onDraftChange={(value) => setDrafts((current) => ({ ...current, [selected.id]: value }))} onConversationChange={updateConversation} onOpenSettings={openSettings} onOpenKnowledge={openKnowledge} tools={tools} mcpServers={mcpServers} /> : <DryLabHome domainMode={domainMode} mcpCount={mcpServers.length} skillCount={skills.length} onLaunchPrompt={(prompt, title) => void launchPrompt(prompt, title)} onOpenSettings={openSettings} />}</div>{showExtensions && <section className="settings-view" aria-label="设置"><div className="settings-header"><h1>设置</h1><button type="button" onClick={() => setShowExtensions(false)}>返回聊天</button></div><div className="extension-tabs" role="tablist" aria-label="设置分类"><button type="button" role="tab" aria-selected={extensionTab === "models"} onClick={() => setExtensionTab("models")}>模型与 API</button><button type="button" role="tab" aria-selected={extensionTab === "skills"} onClick={() => setExtensionTab("skills")}>Skills</button><button type="button" role="tab" aria-selected={extensionTab === "mcp"} onClick={() => setExtensionTab("mcp")}>MCP</button><button type="button" role="tab" aria-selected={extensionTab === "data"} onClick={() => setExtensionTab("data")}>数据管理</button></div>{extensionTab === "data" ? <DataManagement revision={catalogRevision} load={loadLibrary} restore={restore} purge={purge}/> : extensionTab === "models" ? <ModelSettings includeJev connections={modelConnections} onSave={saveModel} profiles={profiles} selectedProfileId={editingProfileId} onSelectProfile={setEditingProfileId} onUpdate={updateModel} onDelete={(id, revision) => api.deleteProfile(id, revision).then(() => { setProfiles((items) => items.filter((item) => item.id !== id)); setEditingProfileId(""); }).catch(() => { throw new Error("删除模型失败，请重试。"); })} onClearCredential={(id) => api.clearCredential(id).then((profile) => setProfiles((items) => items.map((item) => item.id === id ? profile : item))).catch(() => { throw new Error("清除凭据失败，请重试。"); })} onProbe={(id) => api.probeProfile(id).then((result) => { if (!result.ok) throw new Error(turnFailure(result.code)); setError("连接及结构化输出探测成功；尚未验证全部工具能力。"); })} /> : extensionTab === "skills" ? <SkillSettings root={skillRoot} skills={skills} errors={skillErrors} onRescan={rescanSkills} onSetRoot={(root) => void api.setSkillRoot(root).then((result) => setSkillRoot(result.root)).catch(() => setError("Skill 根目录保存失败。"))} onSetEnabled={(skill, enabled) => void api.setSkillEnabled(skill.id, enabled, skill.sha256).then(refreshExtensions).catch(() => setError("Skill 状态更新失败。"))} /> : <McpSettings servers={mcpServers} tools={tools} onSave={saveMcp} onConnect={(id) => void api.connectMcpServer(id).then((connection) => { setMcpServers((items) => items.map((server) => server.id === id ? { ...server, protocol_version: connection.protocol_version ?? null } : server)); void api.tools().then((directory) => setTools(directory.items)); }).catch(() => setError("MCP 连接失败。"))} onDisconnect={(id) => void api.disconnectMcpServer(id).then(() => setMcpServers((items) => items.map((server) => server.id === id ? { ...server, protocol_version: null } : server))).catch(() => setError("MCP 断开失败。"))} onPolicyChange={(tool, policy) => void api.setToolPolicy(tool.qualified_name, policy, tool.capability_revision).then(refreshExtensions).catch(() => setError("工具权限更新失败。"))} />}</section>}</main></div>;
}
