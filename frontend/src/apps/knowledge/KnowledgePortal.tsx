import { useEffect,useMemo,useState } from 'react';
import { ApiClient } from '../../api/client';
import { KnowledgeAssessment } from '../../features/knowledge/KnowledgeAssessment';
import { appApiBase,appLinks } from '../links';
import './portal.css';
export function KnowledgePortal({api:supplied}:{api?:ApiClient}) {
  const api=useMemo(()=>supplied??new ApiClient(appApiBase),[supplied]);
  const [ready,setReady]=useState(false),[error,setError]=useState(false);
  useEffect(()=>{let alive=true;document.title='Knowledge Hub · 知识库';void api.bootstrap().then(()=>{if(alive)setReady(true);}).catch(()=>{if(alive)setError(true);});return()=>{alive=false;};},[api]);
  return <main className="knowledge-portal-page"><header className="knowledge-portal-header"><div><span>KNOWLEDGE HUB</span><strong>私有文献知识库</strong></div><nav aria-label="应用导航"><a href={appLinks.agent}>生信对话</a><a href={`${appLinks.control}#aidd`}>AIDD 审计</a><span className="is-current">知识库</span><a href={appLinks.control}>管理中台</a></nav></header><div className="knowledge-portal-content">{error?<p role="alert">知识库后端未连接，请检查服务后刷新页面。</p>:ready?<KnowledgeAssessment api={api}/>:<p role="status">正在连接知识库…</p>}</div></main>;
}
