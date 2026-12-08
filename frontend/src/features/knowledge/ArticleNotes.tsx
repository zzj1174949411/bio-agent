import { useEffect, useState } from 'react';
import { ApiClient } from '../../api/client';
import type { ArticleNote } from '../../api/articles';

function NoteSource({value}:{value:unknown}) {
 if (!value || typeof value !== 'object') return null;
 const content=value as {answer?:unknown;items?:Array<{quote?:string;context?:string;section?:string[];reference?:{page?:number}}> ;bundle?:{items?:Array<{quote?:string;context?:string;section?:string[];reference?:{page?:number}}>}};
 const items=content.items??content.bundle?.items??[];
 return <details><summary>已核验来源</summary>{typeof content.answer==='string'&&<p>{content.answer}</p>}{items.map((item,index)=><article key={index}><p>PDF 第 {item.reference?.page} 页 · {item.section?.join(' › ')}</p><blockquote>{item.quote}</blockquote>{item.context&&<p>{item.context}</p>}</article>)}</details>;
}
function NoteEditor({note,busy,onSave,onDelete}:{note:ArticleNote;busy:boolean;onSave:(text:string,revision:number)=>void;onDelete:()=>void}) {
 const [draft,setDraft]=useState({text:note.body,baseBody:note.body,revision:note.revision});
 useEffect(()=>{
   setDraft(current=>current.text===current.baseBody || current.text===note.body
     ? {text:note.body,baseBody:note.body,revision:note.revision} : current);
 },[note.body,note.revision]);
 return <article><label>编辑个人笔记<textarea disabled={busy} maxLength={16000} value={draft.text} onChange={e=>setDraft({...draft,text:e.target.value})}/></label><p className='article-note-text'>{note.body}</p>{draft.revision!==note.revision&&<p role='status'>服务端版本已变化；保留草稿与原版本号，请先复制草稿再重新打开文章。</p>}<button disabled={busy} onClick={()=>onSave(draft.text,draft.revision)}>保存笔记</button><button disabled={busy} onClick={onDelete}>删除笔记</button><small>{note.kind === 'personal' ? '我的笔记' : note.kind === 'research' ? '研究笔记' : '原文批注'} · 版本 {note.revision} · {note.source_status === 'valid' ? '来源有效' : note.source_status === 'stale' ? '来源失效' : ''}</small>{note.source_status === 'valid' && note.source_content != null && <NoteSource value={note.source_content}/>}</article>;
}
export function ArticleNotes({api,documentId}:{api:ApiClient;documentId:string}) {
 const [notes,setNotes]=useState<ArticleNote[]>([]);const [draft,setDraft]=useState('');const [error,setError]=useState('');const [busy,setBusy]=useState(false);const [offset,setOffset]=useState(0);const [total,setTotal]=useState(0);const [reload,setReload]=useState(0);
 useEffect(()=>{let live=true;setError('');void api.articleNotes(documentId,offset).then(p=>{if(live){setNotes(p.items);setTotal(p.total);}}).catch(()=>{if(live){setError('笔记读取失败，请重试。');setNotes(current=>current.map(n=>({...n,source_status:'stale',source_content:null})));}});return()=>{live=false;};},[api,documentId,offset,reload]);
 useEffect(()=>{const refresh=()=>{if(!busy)setReload(v=>v+1);};const timer=setInterval(refresh,2000);window.addEventListener('focus',refresh);return()=>{clearInterval(timer);window.removeEventListener('focus',refresh);};},[busy]);
 // Parent keys this component by document: pending writes never update another article.
 const [life] = useState(()=>({live:true}));useEffect(()=>{life.live=true;return()=>{life.live=false;};},[life]);
 const act=async(op:()=>Promise<unknown>,created=false)=>{if(busy)return;setBusy(true);setError('');try{await op();if(!life.live)return;if(created)setDraft('');setReload(v=>v+1);}catch(e){if(life.live)setError(`${e instanceof Error?e.message:'保存失败'}；未保存文字已保留。`);}finally{if(life.live)setBusy(false);}};
 return <section aria-label='个人笔记'><h3>我的笔记</h3><p>个人文本不参与检索或 Wiki，也不作为原文证据。</p>{error&&<p role='alert'>{error}</p>}<label>新个人笔记<textarea disabled={busy} maxLength={16000} value={draft} onChange={e=>setDraft(e.target.value)}/></label><button disabled={busy||!draft.trim()} onClick={()=>void act(()=>api.createArticleNote(documentId,draft),true)}>添加个人笔记</button><button disabled={busy} onClick={()=>setReload(v=>v+1)}>重新读取笔记</button>{notes.map(note=><NoteEditor key={note.id} note={note} busy={busy} onSave={(text,revision)=>void act(()=>api.updateArticleNote(documentId,note.id,text,revision))} onDelete={()=>void act(()=>api.deleteArticleNote(documentId,note.id,note.revision))}/>)}<button disabled={offset===0||busy} onClick={()=>setOffset(v=>Math.max(0,v-50))}>上一页笔记</button><button disabled={offset+50>=total||busy} onClick={()=>setOffset(v=>v+50)}>下一页笔记</button></section>;
}
