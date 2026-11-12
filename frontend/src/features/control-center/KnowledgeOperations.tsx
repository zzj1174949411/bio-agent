import { useEffect, useRef, useState } from 'react';
import type { ApiClient } from '../../api/client';
import type { DocumentStatus, KnowledgeSnapshot, OperationDocument } from '../../api/controlKnowledge';
import './knowledge-operations.css';
import './status-colors.css';

const statuses:Record<DocumentStatus,string> = {
  QUEUED:'排队中', PARSING:'解析中', PARSED:'已解析，等待索引', INDEXING:'索引中',
  READY:'READY 记录', FAILED:'失败', CANCELLED:'已取消', UNKNOWN:'待核验',
};
const shown = (value:string|number|null) => value ?? '来源未提供';

function DocumentDetails({item}:{item:OperationDocument}) {
  return <aside className="knowledge-operation-detail" aria-label="资料版本详情"><h3>资料版本详情</h3>
    <dl><dt>原始文件名</dt><dd>{item.filename}</dd><dt>文献 ID</dt><dd>{item.id}</dd>
      <dt>原文 SHA256</dt><dd>{item.source_sha256}</dd>
      <dt>当前解析版本</dt><dd>{item.current_revision}</dd>
      <dt>已发布解析版本</dt><dd>{shown(item.published_revision)}</dd>
      <dt>解析器版本</dt><dd>{shown(item.parser_version)}</dd>
      <dt>解析状态 / 阶段</dt><dd>{shown(item.parse_status)} / {shown(item.parse_stage)}</dd>
      <dt>解析错误代码</dt><dd>{item.parse_error ?? '无记录'}</dd>
      <dt>已发布索引版本</dt><dd>{shown(item.index_revision)}</dd>
      <dt>索引模型 / 维度</dt><dd>{shown(item.index_model)} / {shown(item.index_dimension)}</dd>
      <dt>索引目录关系</dt><dd>{item.index_record_matches ? '登记版本匹配' : '未登记或版本未匹配'}</dd>
      <dt>最近登记索引任务</dt><dd>{item.index_job?.id ?? '无记录'}</dd>
      <dt>索引任务状态 / 错误</dt><dd>{item.index_job?.status ?? '无记录'} / {item.index_job?.error_code ?? '无记录'}</dd>
      <dt>索引任务模型</dt><dd>{item.index_job?.model_identity ?? '无记录'}</dd>
    </dl>
    {item.issues.length > 0 && <p className="control-notice">目录问题：{item.issues.join(' / ')}</p>}
    <a href={`/api/v1/knowledge/documents/${encodeURIComponent(item.id)}/pdf`} target="_blank" rel="noopener noreferrer">打开原始 PDF</a>
    <p>打开原文时重新校验来源。目录版本匹配不代表本轮已检查磁盘索引、向量或回答质量。</p>
  </aside>;
}

export function KnowledgeOperations({api}:{api:ApiClient}) {
  const [query,setQuery] = useState({base:'',status:'',text:'',failed:false,offset:0});
  const [data,setData] = useState<{key:string;value:KnowledgeSnapshot}|null>(null);
  const [error,setError] = useState(false), [busy,setBusy] = useState(true), [selected,setSelected] = useState('');
  const reload = useRef<()=>void>(()=>{});
  const params = new URLSearchParams({limit:'25',offset:String(query.offset)});
  if(query.base) params.set('base_id',query.base);
  if(query.status) params.set('status',query.status);
  if(query.text) params.set('text',query.text);
  if(query.failed) params.set('failed_only','true');
  const key = params.toString();
  useEffect(()=>{
    let alive=true, loading=false;
    let timer:ReturnType<typeof setTimeout>|undefined, controller:AbortController|undefined;
    setError(false); setSelected('');
    const load=async()=>{
      if(!alive||loading)return;
      clearTimeout(timer); loading=true; setBusy(true); controller=new AbortController();
      try {
        const value=await api.controlKnowledge(new URLSearchParams(key),controller.signal);
        if(alive){setData({key,value});setError(false);setSelected(current=>value.items.some(item=>item.id===current)?current:'');}
      } catch {if(alive){setError(true);setSelected('');}}
      finally {loading=false;if(alive){setBusy(false);timer=setTimeout(()=>void load(),5000);}}
    };
    reload.current=()=>void load(); void load();
    return()=>{alive=false;clearTimeout(timer);controller?.abort();};
  },[api,key]);
  const snapshot=data?.key===key?data.value:null;
  const detail=!error?snapshot?.items.find(item=>item.id===selected):undefined;
  const filter=(change:Partial<typeof query>)=>{setSelected('');setQuery(current=>({...current,...change,offset:0}));};
  return <section className="knowledge-operations" aria-label="知识库运营">
    <div className="knowledge-operation-heading"><div><h2>知识库运营</h2><p>资料收录、处理状态与来源版本。</p></div><button onClick={()=>reload.current()} disabled={busy}>刷新知识库</button></div>
    <p className="control-caption">本页为目录记录，每 5 秒刷新。READY 记录与登记版本匹配均不代表本轮已完成原文、向量和索引完整性校验。</p>
    {error&&<p className="control-notice" role="alert">{snapshot?'连接中断，以下为历史快照；资料详情已关闭。':'无法读取知识库，请检查本地后端后重试。'}</p>}
    <div className="knowledge-operation-filters">
      <label>资料所属库<select aria-label="资料所属库" value={query.base} onChange={e=>filter({base:e.target.value})}><option value="">全部知识库</option>{snapshot?.bases.map(base=><option key={base.id} value={base.id}>{base.name}（{base.total}）</option>)}</select></label>
      <label>资料状态<select aria-label="资料状态" value={query.status} onChange={e=>filter({status:e.target.value})}><option value="">全部状态</option>{Object.entries(statuses).map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label>
      <label>文件名搜索<input aria-label="文件名搜索" value={query.text} maxLength={200} onChange={e=>filter({text:e.target.value})}/></label>
      <label><input type="checkbox" checked={query.failed} onChange={e=>filter({failed:e.target.checked})}/>仅失败记录</label>
    </div>
    {busy&&!snapshot&&<p role="status">正在读取知识库…</p>}
    {snapshot&&<>
      <div className="knowledge-operation-stats" aria-label="资料概况"><article><span>当前库范围资料</span><strong>{snapshot.scope_total}</strong></article><article><span>READY 状态记录</span><strong>{snapshot.status_counts.READY??0}</strong></article><article><span>解析或索引中</span><strong>{(snapshot.status_counts.PARSING??0)+(snapshot.status_counts.INDEXING??0)}</strong></article><article><span>符合筛选</span><strong>{snapshot.filtered_total}</strong></article></div>
      <details className="knowledge-operation-libraries"><summary>知识库与状态分布（{snapshot.bases.length}{snapshot.bases_truncated?'，已截断':''}）</summary>{snapshot.bases.map(base=><article key={base.id}><strong>{base.name}</strong><span>{base.total} 份资料</span><small>{Object.entries(base.status_counts).filter(([,n])=>n>0).map(([s,n])=>`${statuses[s as DocumentStatus]} ${n}`).join(' · ')||'暂无资料'}</small></article>)}</details>
      <p className="control-caption">范围计数只受库选择影响；列表总数受全部筛选影响。“仅失败记录”包括原索引仍有效但重建失败的资料。观测：{new Date(snapshot.observed_at).toLocaleString()}</p>
      {!snapshot.items.length&&<p>{snapshot.scope_total?'没有符合筛选条件的资料。':'当前范围暂无资料。'}</p>}
      <div className="knowledge-operation-body"><ul aria-label="运营资料列表">{snapshot.items.map(item=><li key={item.id}><button disabled={error} aria-label={`查看资料 ${item.filename}`} aria-pressed={selected===item.id} onClick={()=>setSelected(item.id)}>{item.filename}</button><span className="knowledge-status control-status" data-status={item.status}>{statuses[item.status]}</span><small>解析：{item.parse_status??'无记录'} · 最近索引：{item.index_job?.status??'无记录'}</small>{(item.parse_error||item.index_job?.error_code)&&<small className="knowledge-operation-error">{item.parse_error??item.index_job?.error_code}</small>}</li>)}</ul>{detail&&<DocumentDetails item={detail}/>}</div>
      <nav className="knowledge-operation-pagination" aria-label="资料分页"><button disabled={busy||error||!query.offset} onClick={()=>setQuery(current=>({...current,offset:Math.max(0,current.offset-25)}))}>上一页资料</button><span>第 {Math.floor(query.offset/25)+1} 页 · 共 {snapshot.filtered_total} 条</span><button disabled={busy||error||query.offset+snapshot.limit>=snapshot.filtered_total||query.offset+25>100000} onClick={()=>setQuery(current=>({...current,offset:current.offset+25}))}>下一页资料</button></nav>
    </>}
  </section>;
}
