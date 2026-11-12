import { useEffect, useRef, useState } from 'react';
import type { ApiClient } from '../../api/client';
import type { ControlSnapshot, TaskStatus } from '../../api/controlCenter';
import './control-center.css';
import './status-colors.css';
import { KnowledgeOperations } from './KnowledgeOperations';

const labels: Record<TaskStatus, string> = {
  PREPARING: '准备中', WAITING: '等待处理', QUEUED: '排队中', RUNNING: '来源记录运行中',
  SUCCEEDED: '已完成', FAILED: '失败', CANCELLED: '已取消', UNKNOWN: '待核验',
};
const availability = { AVAILABLE: '可读取', DEGRADED: '存在数据问题', UNAVAILABLE: '不可读取' };
const evidence = { VERIFIED: 'manifest 一致性已核验', INDEX_ONLY: '运行索引记录', INVALID: '记录校验未通过', SOURCE_RECORD: '知识库状态记录' };
const stamp = (value: string | null) => value ? new Date(value).toLocaleString() : '来源未提供';

export function ControlCenter({ api, onClose }: { api: ApiClient; onClose: () => void }) {
  const [tab,setTab] = useState<'tasks'|'knowledge'>('tasks');
  return <section className="control-center" aria-label="科研管理中台">
    <header className="control-heading"><div><p className="control-eyebrow">RESEARCH OPERATIONS</p><h1>科研管理中台</h1><p>在同一处查看分析与文献处理任务。</p></div><button onClick={onClose}>返回聊天</button></header>
    <nav className="control-center-tabs" role="tablist" aria-label="中台模块"><button id="control-tasks-tab" role="tab" aria-controls="control-panel" aria-selected={tab==='tasks'} onClick={()=>setTab('tasks')}>任务中心</button><button id="control-knowledge-tab" role="tab" aria-controls="control-panel" aria-selected={tab==='knowledge'} onClick={()=>setTab('knowledge')}>知识库运营</button></nav>
    <div id="control-panel" role="tabpanel" aria-labelledby={tab==='tasks'?'control-tasks-tab':'control-knowledge-tab'}>{tab==='tasks'?<TaskMonitor api={api}/>:<KnowledgeOperations api={api}/>}</div>
  </section>;
}

export function TaskMonitor({api}:{api:ApiClient}) {
  const [snapshot, setSnapshot] = useState<ControlSnapshot | null>(null);
  const [error, setError] = useState(false), [busy, setBusy] = useState(true);
  const [source, setSource] = useState(''), [status, setStatus] = useState(''), [selected, setSelected] = useState('');
  const reload = useRef<() => void>(() => {});
  useEffect(() => {
    let alive = true, loading = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    setSnapshot(null); setError(false); setSelected('');
    const load = async () => {
      if (!alive || loading) return;
      clearTimeout(timer); loading = true; setBusy(true);
      try {
        const value = await api.controlSnapshot();
        if (alive) { setSnapshot(value); setError(false); }
      } catch { if (alive) setError(true); }
      finally {
        loading = false;
        if (alive) { setBusy(false); timer = setTimeout(() => void load(), 5000); }
      }
    };
    reload.current = () => void load();
    void load();
    return () => { alive = false; clearTimeout(timer); };
  }, [api]);
  const tasks = snapshot?.tasks.filter(task => (!source || task.source_id === source) && (!status || task.status === status)) ?? [];
  const detail = tasks.find(task => task.id === selected);
  return <>
    <div className="control-toolbar"><button onClick={() => reload.current()} disabled={busy}>刷新任务</button><span aria-live="polite">{busy ? '正在读取…' : '每 5 秒刷新'}{snapshot && ` · 最近观测 ${stamp(snapshot.observed_at)}`}</span></div>
    {error && <p className="control-notice error" role="alert">{snapshot ? '连接中断，以下为历史快照。' : '无法读取任务，请检查本地后端后重试。'}</p>}
    {snapshot && <>
      <div className="control-sources">{snapshot.sources.map(item => <article key={item.id}><strong>{item.label}</strong><span>{availability[item.availability]}</span><small>观测：{stamp(item.observed_at)}</small>{item.issue_count > 0 && <small>数据问题：{item.issue_count}</small>}{item.truncated && <small>仅展示最近 500 条</small>}</article>)}</div>
      {snapshot.sources.some(item => item.availability === 'UNAVAILABLE') && <p className="control-notice" role="status">部分来源不可用，计数仅覆盖已读取任务。</p>}
      {snapshot.sources.some(item => item.truncated) && <p className="control-notice">来源结果已截断，计数和筛选只覆盖当前返回集合。</p>}
      <div className="control-metrics" aria-label="任务概况">{(['RUNNING', 'QUEUED', 'WAITING', 'FAILED', 'UNKNOWN'] as const).map(key => <article key={key}><span>{labels[key]}</span><strong>{snapshot.counts[key]}</strong></article>)}</div>
      <p className="control-caption">这是来源状态快照，不证明进程仍存活。无可靠计数时不显示百分比；“解析完成”仍需等待索引。</p>
      <div className="control-filters"><label>任务来源<select aria-label="任务来源" value={source} onChange={event => setSource(event.target.value)}><option value="">全部来源</option>{snapshot.sources.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}</select></label><label>任务状态<select aria-label="任务状态" value={status} onChange={event => setStatus(event.target.value)}><option value="">全部状态</option>{Object.entries(labels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label><span>{tasks.length} 条记录</span></div>
      {!tasks.length && <p className="control-empty">{snapshot.tasks.length ? '没有符合筛选条件的任务。' : '当前可读取来源没有任务记录。'}</p>}
      <div className="control-body"><ul className="control-tasks" aria-label="任务列表">{tasks.map(task => <li key={task.id}><div><span className="control-badge control-status" data-status={task.status}>{labels[task.status]}</span><span>{task.source_id === 'bioagent' ? 'Bio-Agent 分析' : 'RAG 文献处理'}</span></div><button aria-label={`查看任务 ${task.native_id}`} aria-pressed={selected === task.id} onClick={() => setSelected(task.id)}>{task.native_id}</button><small>来源更新：{stamp(task.updated_at)}</small></li>)}</ul>
      {detail && <aside className="control-detail" aria-label="任务详情"><h2>任务详情</h2><dl><dt>任务 ID</dt><dd>{detail.native_id}</dd><dt>原始状态</dt><dd>{detail.raw_status}</dd><dt>当前阶段</dt><dd>{detail.stage}</dd><dt>QC</dt><dd>{detail.qc_status ?? '未提供'}</dd><dt>记录依据</dt><dd>{evidence[detail.evidence_status]}</dd><dt>来源更新时间</dt><dd>{stamp(detail.updated_at)}</dd><dt>执行开始时间</dt><dd>{detail.started_at ? stamp(detail.started_at) : '来源未提供'}</dd></dl><p>本页只查看状态。审批和执行操作保留在原分析流程。</p></aside>}</div>
    </>}
  </>;
}
