import { useEffect, useState } from 'react';
import { ApiClient } from '../../api/client';
import type { Article } from '../../api/articles';
import { ArticleDetail } from './ArticleDetail';

export function ArticleLibrary({api,baseId}:{api:ApiClient;baseId:string}) {
 const [text,setText]=useState('');const [tags,setTags]=useState('');const [status,setStatus]=useState('');const [favorite,setFavorite]=useState(false);const [offset,setOffset]=useState(0);const [total,setTotal]=useState(0);const [items,setItems]=useState<Article[]>([]);const [selected,setSelected]=useState<Article|null>(null);const [error,setError]=useState('');const [loading,setLoading]=useState(true);const [revision,setRevision]=useState(0);
 useEffect(()=>{setSelected(null);setOffset(0);},[baseId]);
 useEffect(()=>{let live=true;setLoading(true);setError('');setItems([]);
 const q=new URLSearchParams({text,offset:String(offset),limit:'50'});tags.split(/[,，]/).map(t=>t.trim()).filter(Boolean).forEach(t=>q.append('tags',t));if(status)q.set('reading_status',status);if(favorite)q.set('favorite','true');
 void api.articles(baseId,q).then(p=>{if(live){setItems(p.items);setTotal(p.total);setLoading(false);}}).catch(()=>{if(live){setError('文章列表读取失败，请重试。');setLoading(false);}});return()=>{live=false;};
 },[api,baseId,text,tags,status,favorite,offset,revision]);
 return <section aria-label='文章管理' className='article-library'><h2>个人文章</h2><div className='article-filters'>
 <label>搜索文章<input maxLength={1000} value={text} onChange={e=>{setText(e.target.value);setOffset(0);}} placeholder='标题、文件名、作者或 DOI'/></label>
 <label>筛选标签（逗号分隔）<input value={tags} onChange={e=>{setTags(e.target.value);setOffset(0);}}/></label>
 <label>筛选阅读状态<select value={status} onChange={e=>{setStatus(e.target.value);setOffset(0);}}><option value=''>全部状态</option><option value='unread'>未读</option><option value='reading'>在读</option><option value='read'>已读</option></select></label>
 <label><input type='checkbox' checked={favorite} onChange={e=>{setFavorite(e.target.checked);setOffset(0);}}/>仅收藏</label></div>
 {error&&<p role='alert'>{error}</p>}<button onClick={()=>setRevision(v=>v+1)}>刷新文章列表</button>
 {loading?<p>正在读取文章…</p>:<p>找到 {total} 篇文章</p>}
 {items.map(a=><article key={a.id}><button onClick={()=>setSelected(a)}>{a.metadata.title||a.filename}</button><span> · {a.metadata.reading_status==='read'?'已读':a.metadata.reading_status==='reading'?'在读':'未读'}{a.metadata.favorite?' · 已收藏':''} · {a.metadata.tags.join(', ')}</span>{a.duplicate_doi&&<p>DOI 相同，可能重复；未合并文献。</p>}</article>)}
 <button disabled={loading||offset===0} onClick={()=>setOffset(v=>Math.max(0,v-50))}>上一页文章</button><button disabled={loading||offset+50>=total} onClick={()=>setOffset(v=>v+50)}>下一页文章</button>
 {selected&&<><button onClick={()=>setSelected(null)}>关闭文章详情</button><ArticleDetail key={`${baseId}:${selected.id}`} api={api} documentId={selected.id} filename={selected.filename} onSaved={()=>setRevision(v=>v+1)}/></>}
 </section>;
}
