import { useEffect,useMemo,useState } from 'react';
import { ApiClient } from '../../api/client';
import { KnowledgeManager } from '../../features/knowledge/KnowledgeManager';
import { appApiBase,appLinks } from '../links';
import './portal.css';
export function KnowledgePortal({api:supplied}:{api?:ApiClient}) {
  const api=useMemo(()=>supplied??new ApiClient(appApiBase),[supplied]);
  const [ready,setReady]=useState(false),[error,setError]=useState(false);
  useEffect(()=>{let alive=true;document.title='Knowledge Hub · 知识库';void api.bootstrap().then(()=>{if(alive)setReady(true);}).catch(()=>{if(alive)setError(true);});return()=>{alive=false;};},[api]);
  return <main className="knowledge-portal-page"><header className="knowledge-portal-header"><div><span>KNOWLEDGE HUB</span><strong>个人知识工作区</strong></div><nav aria-label="应用导航"><a href={`${appLinks.control}#models`} target="_blank" rel="noopener noreferrer">模型与 API</a><a href={appLinks.control} target="_blank" rel="noopener noreferrer">返回管理中台</a><a href={appLinks.agent} target="_blank" rel="noopener noreferrer">进入 Agent</a></nav></header><div className="knowledge-portal-content">{error?<p role="alert">知识库后端未连接，请检查服务后刷新页面。</p>:ready?<KnowledgeManager api={api} onChanged={()=>{}} onClose={()=>window.location.assign(appLinks.control)} closeLabel="返回管理中台"/>:<p role="status">正在连接知识库…</p>}</div></main>;
}
