import { useEffect, useRef, useState } from 'react';
import type { ApiClient } from '../../api/client';
import type { KnowledgeBase, KnowledgeDocument, KnowledgeReady } from '../../api/knowledge';
import {
  assessmentActive, assessmentLabel, type AssessmentMode, type AssessmentModel,
  type AssessmentRun, type AssessmentSummary, type ReferenceDataset,
} from '../../api/knowledgeAssessment';
import { ArticleLibrary } from './ArticleLibrary';
import { AssessmentReport } from './AssessmentReport';
import { KnowledgeManager } from './KnowledgeManager';
import { KnowledgeWiki } from './KnowledgeWiki';

const modes = {import: '导入并评测', ingest: '仅入库', indexed: '评测已索引文献'} as const;
const budgetDefaults = { calls: 40, input_bytes: 1000000, output_tokens: 40000,
  per_input_bytes: 32000, per_output_tokens: 1000 };
const budgetFields = [
  ['calls', '总模型调用次数', 0, 40], ['input_bytes', '总输入字节', 0, 2560000],
  ['output_tokens', '总输出 Token', 0, 80000], ['per_input_bytes', '单次输入字节', 1000, 64000],
  ['per_output_tokens', '单次输出 Token', 1, 2000],
] as const;

function query() {
  return new URLSearchParams(window.location.search);
}

export function KnowledgeAssessment({api}: {api: ApiClient}) {
  const [bases, setBases] = useState<KnowledgeBase[]>([]);
  const [base, setBase] = useState('');
  const [docs, setDocs] = useState<KnowledgeDocument[]>([]);
  const [datasets, setDatasets] = useState<ReferenceDataset[]>([]);
  const [models, setModels] = useState<AssessmentModel[]>([]);
  const [recent, setRecent] = useState<AssessmentSummary[]>([]);
  const [run, setRun] = useState<AssessmentRun | null>(null);
  const [id, setId] = useState(() => query().get('run') ?? '');
  const [expanded, setExpanded] = useState(() => query().has('report'));
  const [mode, setMode] = useState<AssessmentMode>('import');
  const [dataset, setDataset] = useState('');
  const [generate, setGenerate] = useState('');
  const [judge, setJudge] = useState('');
  const [budget, setBudget] = useState(budgetDefaults);
  const [pdfs, setPdfs] = useState<File[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [panel, setPanel] = useState<'articles' | 'wiki' | 'manage' | ''>('');
  const [runtime, setRuntime] = useState<KnowledgeReady[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const pending = useRef<FormData | null>(null);
  const [retry, setRetry] = useState(false);
  const [pollRevision, setPollRevision] = useState(0);

  function choose(key: string, report = false) {
    const url = new URL(window.location.href);
    if (key) url.searchParams.set('run', key); else url.searchParams.delete('run');
    if (report) url.searchParams.set('report', '1'); else url.searchParams.delete('report');
    window.history.replaceState(null, '', url);
    if (key !== id) setRun(null);
    setId(key);
    setExpanded(report);
  }
  useEffect(() => {
    let live = true;
    const load = async () => {
      try {
        const [libraries, questions, configured, history] = await Promise.all([
          api.knowledgeBases(), api.assessmentDatasets(), api.assessmentModels(), api.assessments(),
        ]);
        if (!live) return;
        setBases(libraries.items);
        setBase((current) => libraries.items.some((item) => item.id === current)
          ? current : libraries.items[0]?.id ?? '');
        setDatasets(questions.items);
        setModels(configured.items);
        setRecent(history.items);
      } catch { if (live) setError('知识库信息读取失败，请刷新后重试。'); }
    };
    void load();
    return () => { live = false; };
  }, [api, panel]);
  useEffect(() => {
    if (!base) return;
    let live = true;
    const load = () => api.knowledgeDocuments(base).then(({items}) => {
      if (live) setDocs(items);
    }).catch(() => {
      if (live) setError('文献列表读取失败，请刷新后重试。');
    });
    void load();
    const timer = window.setInterval(() => void load(), 4000);
    return () => { live = false; window.clearInterval(timer); };
  }, [api, base]);
  useEffect(() => {
    if (!id) return;
    let live = true;
    let timer = 0;
    const poll = async () => {
      try {
        const record = await api.assessment(id);
        if (!live) return;
        setRun(record);
        setRecent((list) => [record, ...list.filter((entry) => entry.id !== record.id)]);
        if (assessmentActive.has(record.status)) timer = window.setTimeout(() => void poll(), 1000);
      } catch {
        if (live) {
          setError('无法读取本场任务，正在重新连接。');
          timer = window.setTimeout(() => void poll(), 3000);
        }
      }
    };
    void poll();
    return () => { live = false; window.clearTimeout(timer); };
  }, [api, id, pollRevision]);

  async function act(action: () => Promise<void>) {
    setBusy(true); setError('');
    try { await action(); }
    catch (reason) { setError(reason instanceof Error ? assessmentLabel(reason.message) : '操作失败，请重试。'); }
    finally { setBusy(false); }
  }

  async function send(form: FormData) {
    setRetry(false);
    try {
      const record = await api.submitAssessment(form);
      pending.current = null;
      choose(record.id);
      setRun(record);
    } catch (reason) {
      setRetry(true);
      throw reason;
    }
  }

  function submit() {
    if (pending.current) return;
    const form = new FormData();
    form.append('options', JSON.stringify({
      mode, base_id: base, request_id: crypto.randomUUID(),
      ...(mode === 'indexed' ? {document_ids: selected} : {}),
      ...(mode === 'ingest' ? {} : {dataset_id: dataset, generate_model_id: generate || null,
        judge_model_id: generate && judge || null, budget}),
    }));
    if (mode !== 'indexed') pdfs.forEach((file) => form.append('files', file));
    pending.current = form;
    void act(() => send(form));
  }

  const active = run && assessmentActive.has(run.status);
  const fileIssue = pdfs.length > 4 || pdfs.some((file) =>
    !file.name.toLowerCase().endsWith('.pdf') || file.size > 50 * 1024 * 1024);
  const numSelected = mode === 'indexed' ? selected.length : pdfs.length;
  const ready = base && numSelected > 0 && numSelected <= 4 &&
    (mode === 'indexed' || !fileIssue) && (mode === 'ingest' || dataset);
  const choice = datasets.find((entry) => entry.id === dataset);
  const promise = mode === 'ingest' ? '本场仅入库，完成后可另选题集评测。'
    : !generate ? '本场仅检索，不生成答复，答案质量不评分。'
    : !judge ? '本场生成答复，不进行模型评分。'
    : '本场将自动生成答复并评分，评分待人工复核。';
  const history = recent.filter((entry) => !base || base === entry.options.base_id);

  return <>
    <div className="assessment-heading">
      <div><h1>文献知识库</h1><p>从 PDF 建立可检索的文献库，用参考问答验证检索和回答质量。</p></div>
      <nav aria-label="知识库功能" className="assessment-actions">
        <button type="button" onClick={() => setPanel(panel === 'articles' ? '' : 'articles')} disabled={!base}>文章</button>
        <button type="button" onClick={() => setPanel(panel === 'wiki' ? '' : 'wiki')} disabled={!base}>Wiki</button>
        <button type="button" onClick={() => setPanel(panel === 'manage' ? '' : 'manage')}>管理知识库</button>
      </nav>
    </div>
    {error && <p role="alert" className="assessment-error">{error}</p>}
    {panel === 'manage' && <KnowledgeManager api={api} onChanged={() => {}} onClose={() => setPanel('')} closeLabel="关闭管理"/>}
    {panel === 'articles' && base && <ArticleLibrary api={api} baseId={base}/>}
    {panel === 'wiki' && base && <KnowledgeWiki api={api} base={base}/>}
    {!panel && expanded && run ? <>
      <button type="button" onClick={() => choose(id)}>返回导入工作区</button>
      <div className="assessment-full"><AssessmentReport api={api} run={run} expanded onOpen={() => {}}/></div>
    </> : !panel && <div className="assessment-layout">
      <aside className="assessment-card assessment-libraries">
        <h2>知识库</h2>
        {bases.length ? <nav aria-label="选择知识库">{bases.map((item) =>
          <button key={item.id} type="button" aria-pressed={base === item.id}
            onClick={() => {
              setBase(item.id); setDocs([]); setSelected([]);
              if (run?.options.base_id !== item.id) choose('');
            }}>
            {item.name}{item.id === base && <small>{docs.length} 篇</small>}
          </button>)}</nav> : <p>请先创建知识库。</p>}
        <details onToggle={(event) => {
          if (event.currentTarget.open && !runtime.length) void act(async () =>
            setRuntime(await Promise.all([api.knowledgeReadiness(), api.knowledgeReadiness(true)])));
        }}><summary>运行环境</summary>
          {runtime.map((item, index) => <p key={index}>{index ? '向量索引' : 'PDF 解析'} ·
            {item.ready ? '已就绪' : item.code}</p>)}
        </details>
      </aside>
      <div className={`assessment-workspace${active ? ' assessment-workspace-active' : ''}`}>
        <section className="assessment-card" aria-label="评测入口">
          <div className="assessment-modes" aria-label="运行方式">
            {Object.entries(modes).map(([key, title]) => <button key={key} type="button"
              aria-pressed={key === mode} disabled={busy || retry}
              onClick={() => setMode(key as AssessmentMode)}>{title}</button>)}
          </div>
          <h2>{modes[mode]}</h2>
          <form className="assessment-form" onSubmit={(event) => { event.preventDefault(); submit(); }}>
            <fieldset disabled={busy || retry}>
              {mode === 'indexed' ? <div className="assessment-choose-docs" aria-label="已索引文献">
                {docs.filter((doc) => doc.status === 'READY').map((doc) => <label key={doc.id}>
                  <input type="checkbox" checked={selected.includes(doc.id)} onChange={(event) =>
                    setSelected((old) => event.target.checked ? [...old, doc.id] : old.filter((key) => key !== doc.id))}/>
                  {doc.filename}</label>)}
                {!docs.some((doc) => doc.status === 'READY') && <p>这个库还没有已索引文献。</p>}
              </div> : <label className="assessment-file">PDF 文件 <small>1–4 份 · 每份最多 50 MiB</small>
                <input type="file" aria-label="PDF 文件" accept=".pdf,application/pdf" multiple
                  onChange={(event) => setPdfs(Array.from(event.target.files ?? []))}/>
              </label>}
              {fileIssue && mode !== 'indexed' && <p>请检查 PDF 数量、文件格式及大小。</p>}
              {mode !== 'ingest' && <>
                <label>参考题集 <select value={dataset} onChange={(event) => setDataset(event.target.value)}>
                  <option value="">选择已导入的 JSON 题集</option>
                  {datasets.map((entry) => <option key={entry.id} value={entry.id}>{entry.name} · v{entry.version} · {entry.questions} 题</option>)}
                </select></label>
                <div className="assessment-actions">
                  <label>导入题集 JSON<input type="file" aria-label="导入题集 JSON" accept=".json,application/json"
                    onChange={(event) => {
                      const file = event.target.files?.[0];
                      event.target.value = '';
                      if (!file) return;
                      void act(async () => {
                        if (file.size > 256 * 1024) throw new Error('题集 JSON 最多 256 KiB。');
                        const entry = await api.importAssessmentDataset(await file.text());
                        setDatasets((old) => [entry, ...old.filter((item) => item.id !== entry.id)]);
                        setDataset(entry.id);
                      });
                    }}/></label>
                  <a href={api.assessmentExampleUrl()}>下载合成模板</a>
                </div>
                <div className="assessment-fields">
                  {([['生成模型', generate, setGenerate], ['评审模型', judge, setJudge]] as const)
                    .map(([label, value, setter]) => <label key={label}>{label}
                      <select disabled={label === '评审模型' && !generate} value={value} onChange={(event) => {
                        setter(event.target.value);
                        if (label === '生成模型' && !event.target.value) setJudge('');
                      }}>
                        <option value="">跳过</option>
                        {models.map((item) => <option key={item.id} value={item.id} disabled={!item.supported}>
                          {item.label} · {item.model}{!item.supported ? `（${item.reason}）` : ''}
                        </option>)}
                      </select></label>)}
                </div>
                <details open={Boolean(generate) || undefined}><summary>用量预算</summary>
                  <div className="assessment-fields">{budgetFields.map(([key, title, min, max]) =>
                    <label key={key}>{title}<input type="number" min={min} max={max} required value={budget[key]}
                      onChange={(event) => setBudget({...budget, [key]: Number(event.target.value)})}/></label>)}</div>
                  <p>本场最多 {Math.min(budget.calls, (choice?.questions ?? 0) * (Number(Boolean(generate)) + Number(Boolean(judge))))} 次模型调用。输入按字节，输出按请求上限预留 Token。</p>
                </details>
                <p>生成模型接收问题和检索片段。评审模型还接收参考答案、实际答复和引用。提交会按所选预算开始调用。</p>
              </>}
            </fieldset>
            <p>{promise}{mode !== 'ingest' && ' 文档级检索分数需要已验证的参考证据。'}</p>
            <button className="assessment-primary" type="submit" disabled={!ready || busy || retry}>{modes[mode]}</button>
            {retry && <div className="assessment-actions">
              <button type="button" onClick={() => {if (pending.current) void act(() => send(pending.current!));}}>重试同一请求</button>
              <button type="button" onClick={() => {pending.current = null; setRetry(false);}}>返回修改</button>
            </div>}
          </form>
        </section>
        <section className="assessment-card assessment-progress" aria-label="当前进度">
          <h2>当前进度</h2>
          {run ? <>
            <p role="status">{run.base_name ? `${run.base_name} · ` : ''}{assessmentLabel(run.status)}{run.error_code ? ` · ${assessmentLabel(run.error_code)}` : ''}</p>
            <ol className="assessment-steps">{(['PARSING', 'INDEXING', 'EVALUATING'] as const).map((step) =>
              <li aria-current={run.status === step ? 'step' : undefined} key={step}>{assessmentLabel(step)}
                <small>{run.stages[step] ? new Date(run.stages[step]).toLocaleTimeString() : '—'}</small>
              </li>)}</ol>
            <ul>{Object.values(run.documents).map((doc) => <li key={doc.filename}>{doc.filename} · {assessmentLabel(doc.status)}
              {doc.stage === 'chunking' ? ' · 结构分块' : doc.stage === 'indexing' ? ' · 写入向量索引' : ''}
              {doc.progress !== undefined ? ` ${doc.progress}%` : ''}{doc.reused ? ' · 复用原文' : ''}
              {doc.error_code ? ` · ${assessmentLabel(doc.error_code)}` : ''}</li>)}</ul>
            <p>已预留 {run.reserved.calls} 次调用 · {run.reserved.input_bytes} 输入字节 · {run.reserved.output_tokens} 输出 Token</p>
            {active && <>
              <button disabled={busy} type="button" onClick={() => void act(async () =>
                setRun(await api.changeAssessment(run.id, 'cancel')))}>取消任务</button>
              <p>取消会停止本场及本场独占的工作。共享解析或索引可继续。</p>
            </>}
            {(run.status === 'INTERRUPTED' || run.status === 'FAILED' && !run.sources) &&
              <button type="button" disabled={busy} onClick={() => void act(async () => {
                setRun(await api.changeAssessment(run.id, 'resume'));
                setPollRevision((value) => value + 1);
              })}>继续可恢复步骤</button>}
          </> : <p>提交后可在这里或历史记录中查看任务。离开页面后后台继续运行。</p>}
        </section>
      </div>
      <aside className="assessment-sidebar-report">{run
        ? <AssessmentReport api={api} run={run} expanded={false} onOpen={() => choose(id, true)}/>
        : <section className="assessment-card"><h2>质量报告</h2><p>提交任务后，这里会显示索引覆盖、检索指标和逐题评审。</p></section>}</aside>
      <div className="assessment-archive">
        <section className="assessment-card"><h2>库内文献</h2>
          {docs.length ? <ul>{docs.map((doc) => <li key={doc.id}>{doc.filename} · {assessmentLabel(doc.status)}
            {' · '}<a href={api.assessmentPdfUrl(doc.id)} target="_blank" rel="noreferrer">原文</a></li>)}</ul>
          : <p>所选库暂无文献。</p>}
        </section>
        <section className="assessment-card"><h2>历史运行</h2>
          {history.length ? <ul>{history.map((item) => <li key={item.id}>
            <button type="button" onClick={() => choose(item.id)}>{modes[item.options.mode]} · {assessmentLabel(item.status)}
              {' · '}{new Date(item.created_at).toLocaleString()}</button></li>)}</ul> : <p>暂无运行记录。</p>}
        </section>
      </div>
    </div>}
  </>;
}
