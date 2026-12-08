import { useEffect, useRef, useState } from 'react';
import { ApiClient } from '../../api/client';
import type { ArticleMetadata, MetadataUpdate } from '../../api/articles';
import { ArticleNotes } from './ArticleNotes';

export function ArticleDetail({api,documentId,filename,onSaved}:{api:ApiClient;documentId:string;filename:string;onSaved:()=>void}) {
  const [value,setValue] = useState<ArticleMetadata|null>(null);
  const [authors,setAuthors] = useState(''); const [tags,setTags] = useState('');
  const [error,setError] = useState(''); const [busy,setBusy] = useState(false); const generation=useRef(0);
  const accept=(m:ArticleMetadata) => {setValue(m);setAuthors(m.authors.join('\n'));setTags(m.tags.join(', '));};
  useEffect(() => {const g=++generation.current;setValue(null);setError('');setBusy(false);
    void api.articleMetadata(documentId).then(m=>{if(g===generation.current)accept(m);}).catch(()=>{if(g===generation.current)setError('文章信息读取失败，请重新打开详情。');});
    return()=>{generation.current++;};
  },[api,documentId]);
  const save=async()=>{if(!value||busy)return;const g=generation.current;setBusy(true);setError('');
    const {revision,updated_at,...fields}=value; void updated_at;
    const payload:MetadataUpdate={...fields,authors:authors ? authors.split('\n'):[],tags:tags ? tags.split(/[,，]/):[],expected_revision:revision};
    try {const m=await api.saveArticleMetadata(documentId,payload);if(g===generation.current){accept(m);onSaved();}}
    catch(e){if(g===generation.current)setError(`${e instanceof Error?e.message:'保存失败'}；编辑内容已保留。版本冲突时请另存草稿后重新读取。`);}
    finally{if(g===generation.current)setBusy(false);}
  };
  return <section aria-label='文章详情' className='article-detail'><h2>{filename}</h2>
    {error&&<p role='alert'>{error}</p>}
    {value&&<form onSubmit={e=>{e.preventDefault();void save();}}>
      <fieldset disabled={busy} className="article-fields"><label>文章标题<input maxLength={500} value={value.title??''} onChange={e=>setValue({...value,title:e.target.value})}/></label>
      <label>作者（每行一位）<textarea value={authors} onChange={e=>setAuthors(e.target.value)}/></label>
      <label>DOI<input maxLength={255} value={value.doi??''} onChange={e=>setValue({...value,doi:e.target.value})}/></label>
      <label>年份<input type='number' min={1000} max={9999} value={value.year??''} onChange={e=>setValue({...value,year:e.target.value?Number(e.target.value):null})}/></label>
      <label>标签（逗号分隔）<input value={tags} onChange={e=>setTags(e.target.value)}/></label>
      <label>阅读状态<select aria-label="阅读状态" value={value.reading_status} onChange={e=>setValue({...value,reading_status:e.target.value as ArticleMetadata['reading_status']})}><option value='unread'>未读</option><option value='reading'>在读</option><option value='read'>已读</option></select></label>
      <label><input type='checkbox' checked={value.favorite} onChange={e=>setValue({...value,favorite:e.target.checked})}/>收藏文章</label>
      <button disabled={busy}>保存文章信息</button>
      <button type='button' disabled={busy} onClick={()=>{const g=generation.current;setBusy(true);void api.articleMetadata(documentId).then(m=>{if(g===generation.current){accept(m);setError('');}}).catch(()=>{if(g===generation.current)setError('文章信息读取失败，编辑内容已保留。');}).finally(()=>{if(g===generation.current)setBusy(false);});}}>重新读取文章信息</button>
      <p>版本 {value.revision}；修改信息不会重建索引。Wiki 标题仍保留构建时文本。</p>
    </fieldset></form>}
    <a href={`/api/v1/knowledge/documents/${encodeURIComponent(documentId)}/pdf`} target='_blank' rel='noreferrer'>查看原文 PDF</a>
    <ArticleNotes key={documentId} api={api} documentId={documentId}/>
  </section>;
}
