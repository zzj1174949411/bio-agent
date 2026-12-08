import {useState} from 'react';
import type {ModelProfile} from '../../api/types';

export function ModelVariantEditor({profile,busy,onSave}:{profile:ModelProfile;busy:boolean;onSave:(payload:Record<string,unknown>)=>void}){
 const [label,setLabel]=useState(profile.label),[method,setMethod]=useState(profile.structured_method??'function_calling'),[thinking,setThinking]=useState(profile.thinking??'default');
 return <div className="variant-editor"><p>型号 {profile.model} · 配置版本 {profile.revision}</p><div className="connection-fields"><label>型号显示名称<input value={label} disabled={busy} onChange={e=>setLabel(e.target.value)}/></label><label>结构化输出方式<select value={method} disabled={busy||profile.provider!=='openai_compatible'} onChange={e=>setMethod(e.target.value)}><option value="function_calling">工具调用</option><option value="json_schema">JSON Schema</option></select></label>{profile.provider==='deepseek'&&<label>思考模式<select value={thinking} disabled={busy} onChange={e=>setThinking(e.target.value)}><option value="default">默认</option><option value="disabled">关闭（支持有界评测）</option></select></label>}</div><button disabled={busy||profile.read_only} onClick={()=>onSave({label,structured_method:method,thinking})}>保存型号参数</button></div>;
}
