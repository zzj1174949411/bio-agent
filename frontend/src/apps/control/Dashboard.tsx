import { AiddAuditCenter } from '../../features/control-center/AiddAuditCenter';
import { EvaluationCenter } from '../../features/control-center/EvaluationCenter';
import { ModelCenter } from '../../features/control-center/ModelCenter';
import { UsageCenter } from '../../features/control-center/UsageCenter';
import { useEffect,useMemo,useRef,useState } from 'react';
import { ApiClient } from '../../api/client';
import { agentConversationHref, sourceNames, taskStage, type TaskStatus } from '../../api/controlCenter';
import type { DocumentStatus } from '../../api/controlKnowledge';
import { TaskMonitor } from '../../features/control-center/ControlCenter';
import { KnowledgeOperations } from '../../features/control-center/KnowledgeOperations';
import { appApiBase,appLinks } from '../links';
import './dashboard.css';

const statusNames:Record<TaskStatus,string>={PREPARING:'准备中',WAITING:'等待处理',QUEUED:'排队中',RUNNING:'运行记录',SUCCEEDED:'已完成',FAILED:'失败',CANCELLED:'已取消',UNKNOWN:'待核验'};
const documentNames:Record<DocumentStatus,string>={READY:'READY',PARSED:'待索引',PARSING:'解析中',INDEXING:'索引中',QUEUED:'排队中',FAILED:'失败',CANCELLED:'已取消',UNKNOWN:'待核验'};
const number=(value:number|null|undefined)=>value==null?'—':value.toLocaleString('zh-CN');

function useFeed<T>(loader:(signal:AbortSignal)=>Promise<T>) {
  const [value,setValue]=useState<T|null>(null),[error,setError]=useState(false),[busy,setBusy]=useState(true);
  const refresh=useRef<()=>void>(()=>{});
  useEffect(()=>{
    let alive=true,loading=false;let timer:ReturnType<typeof setTimeout>|undefined,controller:AbortController|undefined;
    const load=async()=>{if(!alive||loading)return;loading=true;clearTimeout(timer);setBusy(true);controller=new AbortController();
      try{const result=await loader(controller.signal);if(alive){setValue(result);setError(false);}}
      catch{if(alive)setError(true);}finally{loading=false;if(alive){setBusy(false);timer=setTimeout(()=>void load(),5000);}}
    };
    refresh.current=()=>void load();void load();return()=>{alive=false;clearTimeout(timer);controller?.abort();};
  },[loader]);
  return {value,error,busy,refresh};
}

function Mark({kind}:{kind:'agent'|'knowledge'|'control'}) {
  return <svg viewBox="0 0 64 64" fill="none" aria-hidden="true"><path d="M32 3 58 18v28L32 61 6 46V18Z" stroke="currentColor" opacity=".35"/>{kind==='agent'?<><path d="M22 13c0 16 20 22 20 38M42 13c0 16-20 22-20 38M24 19h16M24 45h16M24 32h16" stroke="currentColor" strokeWidth="2"/><circle cx="32" cy="32" r="5" fill="currentColor" opacity=".2"/></>:kind==='knowledge'?<><path d="M18 21c8-7 20-7 28 0v24c-8-7-20-7-28 0Z M32 17v24" stroke="currentColor" strokeWidth="2"/><path d="M23 26h4m-4 7h4m10-7h4m-4 7h4" stroke="currentColor"/></>:<><circle cx="32" cy="32" r="12" stroke="currentColor" strokeWidth="2"/><path d="M32 11v10m0 22v10M11 32h10m22 0h10" stroke="currentColor"/></>}</svg>;
}

export function Dashboard({api:supplied}:{api?:ApiClient}) {
  const api=useMemo(()=>supplied??new ApiClient(appApiBase),[supplied]);
  const taskLoader=useMemo(()=>()=>api.controlSnapshot(),[api]);
  const knowledgeLoader=useMemo(()=>(signal:AbortSignal)=>api.controlKnowledge(new URLSearchParams({limit:'5'}),signal),[api]);
  const tasks=useFeed(taskLoader),knowledge=useFeed(knowledgeLoader);
  const [view,setView]=useState<'overview'|'tasks'|'knowledge'|'models'|'usage'|'evaluations'|'aidd'>(()=>window.location.hash==='#models'?'models':window.location.hash==='#usage'?'usage':window.location.hash==='#evaluations'?'evaluations':window.location.hash==='#aidd'?'aidd':'overview'),[clock,setClock]=useState(()=>new Date());
  useEffect(()=>{const sync=()=>{if(window.location.hash==='#models')setView('models');else if(window.location.hash==='#usage')setView('usage');else if(window.location.hash==='#evaluations')setView('evaluations');else if(window.location.hash==='#aidd')setView('aidd');};window.addEventListener('hashchange',sync);return()=>window.removeEventListener('hashchange',sync);},[]);
  useEffect(()=>{document.title='科研智能管理中台';const timer=setInterval(()=>setClock(new Date()),1000);return()=>clearInterval(timer);},[]);
  const bioAvailable=tasks.value&&!tasks.value.sources.some(s=>s.id!=='rag'&&s.availability==='UNAVAILABLE');
  const running=bioAvailable?tasks.value!.tasks.filter(t=>t.source_id!=='rag'&&t.status==='RUNNING').length:null;
  const waiting=bioAvailable?tasks.value!.tasks.filter(t=>t.source_id!=='rag'&&t.status==='WAITING').length:null;
  const counts=knowledge.value?.status_counts;
  const distribution=Object.entries(counts??{}).filter(([,n])=>n>0) as Array<[DocumentStatus,number]>;
  const total=distribution.reduce((sum,[,n])=>sum+n,0);
  const bars=Object.entries(tasks.value?.counts??{}).filter(([,n])=>n>0) as Array<[TaskStatus,number]>;
  const barMax=Math.max(1,...bars.map(([,n])=>n));
  const partial=tasks.error||knowledge.error||tasks.value?.sources.some(s=>s.availability!=='AVAILABLE');
  let accumulated=0;
  return <main className="operations-wall" aria-label="科研管理中台">
    <header className="wall-header"><a className="wall-brand" href={appLinks.control}><span className="wall-brand-icon"><Mark kind="control"/></span><span>BIO<span className="brand-slash"> / </span>OPS<small>RESEARCH OPERATIONS</small></span></a><div className="wall-title"><h1>科研智能管理中台</h1><p>任务监控、知识资产与应用管理</p></div><div className="wall-clock"><time>{clock.toLocaleTimeString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false})}</time><span>{clock.toLocaleDateString('zh-CN',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit'})} · CST</span></div></header>
    <div className="wall-nav"><nav role="tablist" aria-label="中台视图">{([['overview','全局总览'],['tasks','任务监控'],['knowledge','知识运营'],['aidd','AIDD 分子审计'],['models','模型与 API'],['usage','用量与费用'],['evaluations','评测中心']] as const).map(([id,label])=><button key={id} role="tab" aria-selected={view===id} onClick={()=>{setView(id);window.history.replaceState(null,'',id==='models'||id==='usage'||id==='evaluations'||id==='aidd'?'#'+id:window.location.pathname+window.location.search);}}>{label}</button>)}</nav><div className="wall-live"><span className={`live-dot${partial?' warning':''}`}/>{partial?'部分数据待恢复':tasks.busy||knowledge.busy?'正在同步':'观测已连接'}<span className="wall-divider"/><button aria-label="刷新大屏" disabled={tasks.busy&&knowledge.busy} onClick={()=>{tasks.refresh.current();knowledge.refresh.current();}}>↻ 刷新数据</button></div></div>
    {view==='overview'?<>
      <section className="wall-intro"><div><p className="wall-overline">WORKSPACE OVERVIEW</p><h2>研究运营总览</h2><p>集中查看任务进展与知识资产，快速进入研究工作区。</p></div><div className="wall-scope"><span>本机工作区</span><strong>数据自动同步</strong><small>每 5 秒更新 · 只读观测</small></div></section>
      {(tasks.error||knowledge.error)&&<div className="wall-alert" role="alert">{tasks.error&&<span>任务数据暂不可用{tasks.value?' · 当前显示历史快照':''}</span>}{knowledge.error&&<span>知识数据暂不可用{knowledge.value?' · 当前显示历史快照':''}</span>}</div>}
      <section className="wall-metrics" aria-label="全局指标">{[
        {id:'analysis-running',label:'分析运行记录',value:running,unit:'个任务',note:'Bio-Agent · RUNNING'},
        {id:'analysis-waiting',label:'等待人工处理',value:waiting,unit:'个任务',note:'保留原审批边界'},
        {id:'library-total',label:'已登记知识库',value:knowledge.value?.bases.length,unit:'个知识库',note:knowledge.value?.bases_truncated?'仅展示前 500 个库':'未删除库的目录记录'},
        {id:'document-total',label:'已收录资料',value:knowledge.value?.scope_total,unit:'份资料',note:'全部知识库 · 目录计数'},
        {id:'ready-total',label:'READY 状态资料',value:counts?.READY,unit:'份资料',note:'就绪记录 · 非质量评分'},
      ].map(metric=><article key={metric.id}><span>{metric.label}</span><div><strong data-testid={metric.id}>{number(metric.value)}</strong><small>{metric.unit}</small></div><p>{metric.note}</p></article>)}</section>
      <section className="wall-portals" aria-label="应用入口"><a href={appLinks.agent} className="wall-portal agent-portal" aria-label="进入 Bio-Agent"><div className="portal-icon"><Mark kind="agent"/></div><div><span className="wall-overline">INTELLIGENT RESEARCH</span><h2>Bio-Agent<span>智能研究工作区</span></h2><p>从问题出发，审阅计划、运行分析、追踪研究结果。</p></div><span className="portal-action">进入工作区 <b>↗</b></span></a><a href={appLinks.knowledge} className="wall-portal knowledge-portal" aria-label="进入知识库"><div className="portal-icon"><Mark kind="knowledge"/></div><div><span className="wall-overline">YOUR KNOWLEDGE, CONNECTED</span><h2>Knowledge Hub<span>个人知识库</span></h2><p>收录文献、整理文章、管理原文与可追溯证据。</p></div><span className="portal-action">进入知识库 <b>↗</b></span></a></section>
      <div className="wall-grid"><section className="wall-panel wall-task-distribution"><header><div><span className="wall-overline">EXECUTION STATUS</span><h2>任务运行态势</h2></div><button onClick={()=>setView('tasks')}>查看明细 ↗</button></header>{tasks.value?<>{bars.length?<div className="wall-bars">{bars.map(([status,n])=><div key={status} className="control-status" data-status={status}><span>{statusNames[status]}</span><div><i style={{width:`${n/barMax*100}%`}}/></div><strong>{n}</strong></div>)}</div>:<div className="wall-empty">当前快照暂无任务记录</div>}<p className="wall-footnote">当前返回集合的状态分布；来源记录不证明进程仍存活。</p></>:<div className="wall-empty">{tasks.error?'任务来源未连接':'正在读取任务状态…'}</div>}</section>
      <section className="wall-panel wall-knowledge-distribution"><header><div><span className="wall-overline">KNOWLEDGE ASSETS</span><h2>知识资产分布</h2></div><button onClick={()=>setView('knowledge')}>资料运营 ↗</button></header><div className="wall-donut-layout"><div className="wall-donut"><svg viewBox="0 0 200 200" role="img" aria-label="资料状态分布环形图"><circle cx="100" cy="100" r="76" fill="none" stroke="#edf1f6" strokeWidth="15"/>{distribution.map(([status,n])=>{const length=n/total*477.522,offset=accumulated;accumulated+=length;return <circle key={status} className="control-status" data-status={status} cx="100" cy="100" r="76" fill="none" strokeWidth="15" strokeDasharray={`${length} ${477.522-length}`} strokeDashoffset={-offset} transform="rotate(-90 100 100)"/>;})}</svg><div><strong>{number(knowledge.value?.scope_total)}</strong><span>收录资料</span></div></div><ul className="wall-legend">{distribution.length?distribution.map(([status,n])=><li key={status} className="control-status" data-status={status}><i/><span>{documentNames[status]}</span><strong>{n}</strong></li>):<li>{knowledge.error?'资料来源未连接':'暂无状态分布'}</li>}</ul></div><p className="wall-footnote">READY 为目录状态，原文与索引完整性在原业务接口校验。</p></section>
      <section className="wall-panel wall-recent"><header><div><span className="wall-overline">LATEST RECORDS</span><h2>近期任务记录</h2></div><span className="wall-subtle">按来源更新时间</span></header><div className="wall-record-table"><div className="record-head"><span>任务 / 当前步骤</span><span>状态</span><span>最近更新</span></div>{tasks.value?.tasks.slice(0,5).map(task=>{const href=agentConversationHref(appLinks.agent,task);return <div key={task.id} className="record-row"><div><strong>{task.title || sourceNames[task.source_id]}</strong>{task.project_title && <small>{[task.project_title,task.conversation_title].filter(Boolean).join(' / ')}{href && <> · <a href={href}>在 Agent 中打开对话 ↗</a></>}</small>}<small>{taskStage(task)}</small></div><span className="record-status control-status" data-status={task.status}>{statusNames[task.status]}</span><time>{task.updated_at?new Date(task.updated_at).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'来源未提供'}</time></div>;})}{!tasks.value?.tasks.length&&<div className="wall-empty">{tasks.error?'等待恢复任务数据':'当前没有任务记录'}</div>}</div></section>
      <section className="wall-panel wall-sources"><header><div><span className="wall-overline">OBSERVABILITY</span><h2>数据接入状态</h2></div></header>{tasks.value?.sources.map(source=><div className="wall-source" key={source.id}><span className={`live-dot${source.availability!=='AVAILABLE'?' warning':''}`}/><strong>{source.label}</strong><span>{source.availability==='AVAILABLE'?'可读取':source.availability==='DEGRADED'?'数据待核验':'不可读取'}</span></div>)}<div className="wall-source"><span className={`live-dot${knowledge.error?' warning':''}`}/><strong>知识库目录</strong><span>{knowledge.error?'连接中断':knowledge.value?'可读取':'同步中'}</span></div></section></div>
    </>:<section className="wall-detail-view">{view==='tasks'?<TaskMonitor api={api}/>:view==='knowledge'?<KnowledgeOperations api={api}/>:view==='aidd'?<AiddAuditCenter api={api}/>:view==='usage'?<UsageCenter api={api}/>:view==='evaluations'?<EvaluationCenter api={api}/>:<ModelCenter api={api}/>}</section>}
    <footer className="wall-footer"><span>BIO / OPS <b>科研智能管理中台</b></span><span>调用可追踪 · 结果可复核 · 人工审批</span><nav><a href={appLinks.agent}>Agent ↗</a><a href={appLinks.knowledge}>知识库 ↗</a></nav></footer>
  </main>;
}
