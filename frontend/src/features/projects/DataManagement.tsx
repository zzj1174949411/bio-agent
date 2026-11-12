import { useEffect, useRef, useState } from 'react';
import type { Project, Conversation } from '../../api/types';
export type CatalogData = { projects: Project[]; conversations: Conversation[] };
export type RestoreAction = (item:Project, conversation:boolean, trash:boolean)=>void|Promise<unknown>;
function Library({trash,revision,load,restore}:{trash:boolean;revision:number;load:()=>Promise<CatalogData>;restore:RestoreAction}) {
 const [data,setData]=useState<{projects:Project[];conversations:Conversation[]}>({projects:[],conversations:[]}),[error,setError]=useState(''),[busy,setBusy]=useState(false),[loading,setLoading]=useState(true); const lock=useRef(false),request=useRef(0);
 const refresh=async()=>{const version=++request.current;setLoading(true);setError('');try{const result=await load();if(version===request.current)setData(result);}catch{if(version===request.current)setError('无法读取管理列表，请重试。');}finally{if(version===request.current)setLoading(false);}};
 useEffect(()=>{void refresh();return()=>{request.current++;};},[trash,revision]);
 const recover=async(item:Project,chat:boolean)=>{if(lock.current)return;lock.current=true;setBusy(true);setError('');try{await restore?.(item,chat,trash);}catch(e){setError(e instanceof Error?e.message:'恢复失败');}finally{setBusy(false);lock.current=false;}};
 const projects=data.projects.filter(p=>trash?p.deleted: p.archived&&!p.deleted);
 const chats=data.conversations.filter(c=>trash?c.deleted:c.archived&&!c.deleted);
 return <section className="data-library" aria-label={trash?'回收站列表':'已归档列表'}><p>恢复后回到所属项目；父项目不可见时先恢复父项目。{trash&&'恢复项目不会恢复已单独删除的聊天。'}</p>{loading&&<p role="status">正在读取列表…</p>}{error&&<p role="alert">{error}</p>}<button disabled={busy||loading} onClick={()=>void refresh()}>刷新列表</button>{projects.map(p=><div className="data-record" key={p.id}><span>项目：{p.title}</span><button aria-label={`恢复项目 ${p.title}`} disabled={busy||loading} onClick={()=>void recover(p,false)}>恢复</button></div>)}{chats.map(c=>{const p=data.projects.find(p=>p.id===c.project_id); const blocked=p?.deleted||p?.archived;return <div className="data-record" key={c.id}><span>聊天：{c.title} · 所属项目：{p?.title??'未找到所属项目'}{p?.deleted?'（先去回收站恢复项目）':p?.archived?'（先去已归档恢复项目）':''}</span><button aria-label={`恢复聊天 ${c.title}`} disabled={busy||loading||blocked} onClick={()=>void recover(c,true)}>恢复</button></div>;})}{!loading&&!error&&!projects.length&&!chats.length&&<p>暂无记录。</p>}</section>;
}
export function DataManagement({revision,load,restore}:{revision:number;load:()=>Promise<CatalogData>;restore:RestoreAction}) {
 const [trash,setTrash]=useState(false);
 return <div className="data-management"><header><h2>数据管理</h2><p>整理已归档的项目和聊天，或从回收站找回。历史消息和分析产物会保留。</p></header><div className="data-tabs" role="tablist" aria-label="数据管理分类"><button role="tab" aria-selected={!trash} onClick={()=>setTrash(false)}>已归档</button><button role="tab" aria-selected={trash} onClick={()=>setTrash(true)}>回收站</button></div><Library trash={trash} revision={revision} load={load} restore={restore}/></div>;
}
