import {useCallback,useEffect,useRef,useState} from 'react';
import type {ApiClient} from '../../api/client';
import type {ModelProfile} from '../../api/types';
import {connectionFailure,type ConnectionPayload,type ModelCatalog,type ModelConnection} from '../../api/modelConnections';
import {useModelDirectory} from './modelDirectory';
import {ConnectionEditor} from './ConnectionEditor';
import {ModelVariantEditor} from './ModelVariantEditor';
import './connections.css';

export function ConnectionManager({api}:{api:ApiClient}){
 const directory=useModelDirectory(api);
 const [connections,setConnections]=useState<ModelConnection[]>([]),[selected,setSelected]=useState<ModelConnection>(),[catalog,setCatalog]=useState<ModelCatalog>(),[manual,setManual]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[loadingError,setLoadingError]=useState(false),[editingModel,setEditingModel]=useState<ModelProfile>();
 const alive=useRef(true),flight=useRef(false),loadVersion=useRef(0),selection=useRef(0);
 useEffect(()=>{alive.current=true;return()=>{alive.current=false;loadVersion.current++;selection.current++;};},[]);
 const load=useCallback(async()=>{const version=++loadVersion.current;try{const result=await api.modelConnections();if(alive.current&&version===loadVersion.current){setConnections(result.items);setLoadingError(false);}}catch{if(alive.current&&version===loadVersion.current)setLoadingError(true);}},[api]);
 useEffect(()=>{void load();},[load,directory.profiles]);
 const refresh=async()=>{await directory.refresh();await load();};
 const run=async(action:()=>Promise<void>)=>{if(flight.current)return;flight.current=true;setBusy(true);setError('');setNotice('');try{await api.bootstrap();await action();}catch(reason){if(alive.current)setError(connectionFailure(reason));}finally{flight.current=false;if(alive.current)setBusy(false);}};
 const choose=(connection?:ModelConnection)=>{const version=++selection.current;setSelected(connection);setEditingModel(undefined);setCatalog(undefined);setError('');setNotice('');setManual('');if(connection)void api.modelConnectionCatalog(connection.id).then(value=>{if(alive.current&&selection.current===version)setCatalog(value);}).catch(()=>{if(alive.current&&selection.current===version)setError('已保存型号目录读取失败，仍可手动添加或重新获取。');});};
 const discover=async(connection:ModelConnection)=>{const version=++selection.current;const result=await api.discoverConnectionModels(connection.id,connection.revision);if(alive.current&&version===selection.current){setCatalog(result);setNotice(`已获取 ${result.items.length} 个型号。选择启用后，Agent、RAG 和评测即可使用。`);}};
 const save=async(payload:ConnectionPayload,key:string)=>run(async()=>{
  let connection=selected?await api.updateModelConnection(selected.id,selected.revision,payload):await api.createModelConnection(payload);
  if(!alive.current)return;selection.current++;setSelected(connection);setCatalog(undefined);setEditingModel(undefined);
  if(key){try{connection=await api.saveConnectionCredential(connection.id,connection.revision,key);if(alive.current)setSelected(connection);}catch(reason){await refresh();throw reason;}}
  await refresh();await discover(connection);
 });
 const enable=async(model:string)=>{if(!selected)return;await run(async()=>{await api.enableConnectionModel(selected.id,{model,expected_revision:selected.revision});await refresh();if(alive.current){setManual('');setNotice(`已启用 ${model}，无需重复填写 API Key。`);}});};
 const enabled=selected?directory.profiles.filter(p=>p.connection_id===selected.id):[];
 const latest=selected&&connections.find(c=>c.id===selected.id);
 const changed=selected&&(!latest||latest.revision!==selected.revision);
 return <section className="model-center" aria-label="统一模型目录"><header className="model-center-heading"><div><h2>模型与服务连接</h2><p>配置一次 API，在同一连接下切换多个型号。</p></div><button disabled={busy} onClick={()=>void refresh()}>刷新连接目录</button></header>
  {(loadingError||directory.error)&&<p role="alert">目录同步失败，当前保留已有记录，请刷新连接目录。</p>}
  <div className="model-center-layout"><aside aria-label="服务连接列表"><button disabled={busy} onClick={()=>choose()}>新增服务连接</button>{connections.map(c=><button disabled={busy} key={c.id} className="model-directory-item" aria-label={`管理连接 ${c.label}`} aria-pressed={selected?.id===c.id} onClick={()=>choose(c)}><strong>{c.label}</strong><span>{c.provider} · {c.model_count} 个型号</span><small>{c.credential_error?'凭据库不可用':c.provider==='ollama'?'本地服务':c.credential_configured?'凭据已配置':'待配置凭据'}{c.read_only?' · 环境只读':''}</small></button>)}</aside><div>
   {changed&&<p className="model-center-notice">连接已变更或移除，当前编辑草稿保留。保存使用原修订号；重新选择连接可载入最新值。</p>}
   <ConnectionEditor connection={selected} busy={busy} onSave={save} onClear={()=>{if(selected)void run(async()=>{const updated=await api.clearConnectionCredential(selected.id,selected.revision);if(alive.current)setSelected(updated);await refresh();if(alive.current)setNotice('连接凭据已清除，所有关联远程型号需重新配置后使用。');});}} onDelete={()=>{if(selected)void run(async()=>{await api.deleteModelConnection(selected.id,selected.revision);if(alive.current)choose();await refresh();});}}/>
   {error&&<p className="error" role="alert">{error}</p>}{notice&&<p className="model-center-notice" role="status">{notice}</p>}
   {selected&&<section className="connection-models" aria-label="连接下的模型型号"><header><div><h3>可用型号</h3><p>列表读取不发送生成请求；无法获取时可手动添加。</p></div><button disabled={busy} onClick={()=>void run(()=>discover(selected))}>获取可用型号</button></header>
    <div className="model-candidate-list">{catalog?.items.map(item=>{const exists=enabled.some(p=>p.model===item.id);return <article className="model-candidate" key={item.id}><div><strong>{item.display_name}</strong><code>{item.id}</code><small>上下文 {item.context_window?.toLocaleString()??'未知'} · 工具调用 {item.tools_supported==null?'未知':item.tools_supported?'已声明支持':'已声明不支持'}</small></div><button disabled={busy||exists} aria-label={`启用型号 ${item.id}`} onClick={()=>void enable(item.id)}>{exists?'已启用':'启用'}</button></article>;})}</div>
    {catalog?.items.length===0&&<p className="hint">暂无缓存型号，点击获取，或填写手动型号。</p>}
    <div className="connection-manual"><label>手动型号 ID<input value={manual} disabled={busy} onChange={e=>setManual(e.target.value)} placeholder="服务商提供的真实 model ID"/></label><button disabled={busy||!manual.trim()} onClick={()=>void enable(manual.trim())}>添加手动型号</button></div>
    <h3>已启用型号 · {enabled.length}</h3><p className="hint">每个型号可独立设置参数和价格，共用此连接的凭据。目录存在不代表模型能力已验证。</p>{enabled.map(profile=><article key={profile.id} className="enabled-variant"><div><strong>{profile.label}</strong><code>{profile.model}</code><small>{profile.provider} · 配置版本 {profile.revision}</small></div><div className="button-row"><button disabled={busy||profile.read_only} onClick={()=>setEditingModel(profile)}>型号参数</button><button disabled={busy} onClick={()=>void run(async()=>{const result=await api.probeProfile(profile.id);if(!result.ok)throw {code:result.code};if(alive.current)setNotice('该型号的连接与结构化输出测试通过。');})}>测试型号（消耗 Token）</button><button disabled={busy||profile.read_only} onClick={()=>void run(async()=>{if(!profile.revision)throw new Error();await api.deleteProfile(profile.id,profile.revision);if(alive.current&&editingModel?.id===profile.id)setEditingModel(undefined);await refresh();if(alive.current)setNotice('型号已禁用，服务连接和共享凭据保留。');})}>禁用型号</button></div></article>)}
    {editingModel&&<ModelVariantEditor key={`${editingModel.id}:${editingModel.revision}`} profile={editingModel} busy={busy} onSave={payload=>void run(async()=>{if(!editingModel.revision)throw new Error();const updated=await api.updateProfile(editingModel.id,editingModel.revision,payload);if(alive.current)setEditingModel(updated);await refresh();if(alive.current)setNotice('型号参数已保存，聊天、RAG 与评测将同步。');})}/>}</section>}
  </div></div><p className="model-center-caption">协议按接口地址推断，也可手动指定；模型 ID 按原样发送。向量索引仍使用独立版本，不会因切换聊天型号而重建。</p>
 </section>;
}
