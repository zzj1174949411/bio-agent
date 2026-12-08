import { useState } from 'react';
import type { ApiClient } from '../../api/client';
import type { EvidenceRef } from '../../api/knowledge';
import { assessmentLabel, type AssessmentRun } from '../../api/knowledgeAssessment';

const grade = (value: string | null) => ({ correct: '正确', partial: '部分正确', incorrect: '错误' }[value ?? ''] ?? '不可评分');

export function AssessmentReport({run, api, expanded, onOpen}: {
  run: AssessmentRun; api: ApiClient; expanded: boolean; onOpen: () => void;
}) {
  const [sourceStatus, setSourceStatus] = useState('');
  const rows = Object.values(run.questions);
  const scored = rows.flatMap((row) => row.metrics ? [row.metrics] : []);
  const counts = new Map<string, number>();
  rows.forEach((row) => {
    const reason = row.metrics ? '' : assessmentLabel(
      row.ranked ? row.anchor_status ?? 'NOT_RUN' : row.status,
    );
    if (reason) counts.set(reason, (counts.get(reason) ?? 0) + 1);
  });
  const judgments = rows.flatMap((row) => row.phases.judge?.judgment ? [row.phases.judge.judgment] : []);
  const percent = (n: number, d: number) => d ? `${(100 * n / d).toFixed(1)}%` : '不可评分';
  const grades = ['correctness', 'faithfulness', 'numbers_and_units', 'abstention'] as const;
  const labels = ['答案正确性', '证据忠实性', '数值和单位', '合理拒答'];
  const dimensions: [string, string, number][] = grades.map((key, index) => {
    const applicable = judgments.flatMap((item) => item[key] === null ? [] : [item[key]]);
    const sum = applicable.reduce((n, value) => n + (value === 'correct' ? 1 : value === 'partial' ? 0.5 : 0), 0);
    return [labels[index], percent(sum, applicable.length), applicable.length];
  });
  const facts = rows.flatMap((row) => {
    const factsCovered = row.phases.judge?.judgment?.covered_claims;
    return factsCovered == null ? [] : [[factsCovered.length, row.reference.reference_claims.length]];
  });
  const citations = rows.flatMap((row) => {
    const citationsSupported = row.phases.judge?.judgment?.supported_citations;
    return citationsSupported == null ? [] : [[citationsSupported.length, row.phases.generate?.citations?.length ?? 0]];
  });
  for (const [name, values] of [['参考事实覆盖', facts], ['引用支持', citations]] as const) {
    const n = values.reduce((sum, pair) => sum + pair[0], 0);
    const d = values.reduce((sum, pair) => sum + pair[1], 0);
    dimensions.push([name, d ? `${n}/${d} · ${percent(n, d)}` : '不可评分', values.length]);
  }
  const unsupported = judgments.flatMap((item) => item.unsupported_claims == null ? [] : [item.unsupported_claims.length]);
  dimensions.push(['无依据主张', unsupported.length ? `${unsupported.reduce((a, b) => a + b, 0)} 条` : '不可评分', unsupported.length]);
  const documents = Object.values(run.documents);
  const sources = Object.values(run.sources ?? {});
  const parsed = documents.filter((doc) => doc.parse_seconds !== undefined);
  const ready = documents.filter((doc) => doc.status === 'READY');
  const duration = run.stages.EVALUATING
    ? Math.max(0, (Date.parse(run.updated_at) - Date.parse(run.stages.EVALUATING)) / 1000)
    : null;
  const showSource = async (ref: EvidenceRef) => {
    setSourceStatus('正在核对原文版本…');
    try {
      await api.validateAssessmentEvidence(ref);
      setSourceStatus('原文版本已核对。');
      window.location.assign(api.assessmentPdfUrl(ref.document_id, ref.page));
    } catch {
      setSourceStatus('这条历史引用对应的原文版本已撤销或不可验证。');
    }
  };
  const reference = (ref: EvidenceRef) => <button type="button" key={ref.chunk_id}
    onClick={() => void showSource(ref)}>{run.documents[ref.document_id]?.filename ?? '原文'} · 第 {ref.page} 页</button>;

  return <section className="assessment-card assessment-report" aria-label="质量报告">
    <h2>质量报告</h2>
    {run.base_name && <p>{run.base_name}</p>}
    <div className="assessment-kpis">
      <div><strong>{ready.length}/{documents.length}</strong><span>索引覆盖 · 篇</span></div>
      <div><strong>{sources.reduce((n, item) => n + item.chunks, 0)}</strong><span>已冻结片段</span></div>
    </div>
    <p>已提交 {run.submitted} 份 · 去重后 {documents.length} 篇 · 已解析 {parsed.length} 篇 ·
      失败 {documents.filter((doc) => doc.status === 'FAILED').length} 篇 ·
      已冻结 {sources.reduce((n, item) => n + item.page_count, 0)} 页</p>
    <details><summary>处理耗时与版本</summary>
      <p>解析任务 {parsed.length ? `${parsed.reduce((n, doc) => n + (doc.parse_seconds ?? 0), 0).toFixed(1)} 秒` : '待记录'} ·
        索引任务 {documents.some((doc) => doc.index_seconds !== undefined)
          ? `${documents.reduce((n, doc) => n + (doc.index_seconds ?? 0), 0).toFixed(1)} 秒` : '待记录'}
        {duration !== null && <> · 本场评测 {duration.toFixed(1)} 秒</>}</p>
      <p>解析和索引任务时长含排队。复用文献展示历史处理时长。</p>
      {Object.entries(run.models ?? {}).map(([phase, model]) => <p key={phase}>
        {phase === 'generate' ? '生成模型' : '评审模型'} · {model.snapshot.model} · 修订 {model.snapshot.revision}
        {model.connection_revision != null ? ` · 连接修订 ${model.connection_revision}` : ''}
      </p>)}
      <ul>{Object.entries(run.sources ?? {}).map(([key, source]) => {
        const doc = run.documents[key];
        return <li key={key}>{doc.filename} · {source.page_count} 页 · {source.chunks} 个片段 ·
          {source.parser_version} · {source.chunking_algorithm}
          {doc.index_reused ? ' · 复用历史索引' : ''}
          {doc.chunking_seconds != null ? ` · 分块 ${doc.chunking_seconds.toFixed(2)} 秒` : ''}
          {doc.vector_index_seconds != null ? ` · 向量索引 ${doc.vector_index_seconds.toFixed(2)} 秒` : ''}
        </li>;
      })}</ul>
    </details>
    {run.dataset ? <>
      <h3>文档级检索</h3>
      <dl className="assessment-metrics">
        {['Recall@6', 'MRR@6'].map((label, index) => <div key={label}><dt>{label}</dt>
          <dd>{scored.length ? (scored.reduce((sum, value) => sum + value[index], 0) / scored.length).toFixed(2) : '不可计算'}</dd></div>)}
      </dl>
      <p>已评分 {scored.length}/{rows.length} 题{[...counts].map(([reason, count]) => ` · ${reason} ${count}`)}</p>
      <details open={expanded || undefined}><summary>指标定义</summary>
        <p>取检索前 6 个片段，按所属文档首次出现的顺序去重。Recall@6 是命中相关文档数除以已验证的参考文档数。MRR@6 是第一个相关文档的名次倒数。成功检索且无命中记 0，场次分数取可评分题的均值。</p>
      </details>
      <h3>模型自动评审 · 待人工复核</h3>
      <p>题集 {run.dataset.name} · v{run.dataset.version}。正确、部分正确、错误分别记 1、0.5、0。百分比按已评分题平均，事实与引用按条累计。括号内为已评分题数 / 本场总题数。</p>
      <dl className="assessment-metrics">{dimensions.map(([label, value, count]) =>
        <div key={label}><dt>{label}</dt><dd>{value} <small>（{count}/{rows.length} 题）</small></dd></div>)}</dl>
      {!expanded && <button type="button" onClick={onOpen}>查看逐题报告</button>}
      {expanded && <><p role="status">{sourceStatus}</p>{rows.map((row) => {
        const generated = row.phases.generate;
        const judged = row.phases.judge;
        const result = judged?.judgment;
        return <details className="assessment-question" key={row.reference.id}>
          <summary>{row.reference.question} · {assessmentLabel(row.status)}</summary>
          <h4>人工参考</h4><p>{row.reference.reference_answer ?? (row.reference.answerable === false ? '题集标为不可答' : '参见参考事实')}</p>
          {!!row.reference.reference_claims.length && <ol>{row.reference.reference_claims.map((fact) => <li key={fact}>{fact}</li>)}</ol>}
          {row.anchors?.map((anchor, i) => <p key={i}>已定位 · {run.documents[anchor.document_id]?.filename} · 第 {anchor.page} 页 {anchor.quote}</p>)}
          <h4>真实答复</h4><p>{generated?.answer ?? assessmentLabel(generated?.status ?? 'NOT_RUN')}</p>
          {generated?.usage && <p>生成用量 {generated.usage.input_tokens} 输入 / {generated.usage.output_tokens} 输出 Token</p>}
          <h4>检索候选</h4><p>{row.metrics ? `Recall@6 ${row.metrics[0].toFixed(2)} · MRR@6 ${row.metrics[1].toFixed(2)}` : assessmentLabel(row.anchor_status ?? row.status)}</p>
          <ol>{row.ranked?.map((ref) => <li key={ref.chunk_id}>{reference(ref)}
            {row.anchors?.some((anchor) => anchor.document_id === ref.document_id) && ' · 命中参考文档'}
          </li>)}</ol>
          <h4>{generated?.answer ? '实际发送的片段' : '检索上下文候选'}</h4>
          {row.context?.evidence.map((item) => <blockquote key={item.chunk_id}>{item.text}{item.context && <p>{item.context}</p>}</blockquote>)}
          <h4>回答实际引用</h4><div className="assessment-actions">{generated?.citations?.map(reference)}</div>
          <h4>模型自动评审 · 待人工复核</h4>
          {result ? <>
            <p>正确性 {grade(result.correctness)} · 忠实性 {grade(result.faithfulness)} ·
              数值和单位 {grade(result.numbers_and_units)} · 合理拒答 {grade(result.abstention)}</p>
            <p>{result.covered_claims ? `参考事实覆盖 ${result.covered_claims.length}/${row.reference.reference_claims.length}` : row.reference.reference_claims.length ? "参考事实覆盖不可评分" : '未标注参考事实，覆盖度不可计算'}</p>
            <p>{result.supported_citations ? `引用支持 ${result.supported_citations.length}/${generated?.citations?.length ?? 0}` : generated?.citations?.length ? "引用支持不可评分" : '无回答引用，引用支持不可评分'}</p>
            <p>无依据主张 {result.unsupported_claims?.length ?? '不可评分'}</p>
            {!!result.unsupported_claims?.length && <ul>{result.unsupported_claims.map((claim) => <li key={claim}>{claim}</li>)}</ul>}
            <p>{result.reason}</p>
          </> : <p>未评分 · {assessmentLabel(judged?.status ?? generated?.status ?? row.status)}</p>}
          {judged?.usage && <p>评审用量 {judged.usage.input_tokens} 输入 / {judged.usage.output_tokens} 输出 Token</p>}
        </details>;
      })}</>}
    </> : <p>待评测。索引完成后可选「评测已索引文献」。</p>}
  </section>;
}
