import { useEffect, useState } from "react";
import type { ApiClient } from "../../api/client";
import type { ResearchRun } from "../../api/research";

type Props = {
  api: ApiClient; chat: string; revision: number; busy: boolean; onRevise: () => void;
};

const mainFileLabels = new Map([
  ["report.html", "查看分析报告"],
  ["differential.csv", "差异表达结果"],
  ["volcano.png", "查看火山图"],
  ["umap.png", "查看单细胞 UMAP 图"],
  ["markers.csv", "细胞簇特征基因"],
  ["spatial_domains.png", "查看空间表达域图"],
  ["spatial_gene.png", "查看空间基因表达图"],
  ["variants.png", "查看变异质控图"],
  ["missingness.png", "查看缺失率图"],
  ["pathways.png", "查看通路富集图"],
]);

export function ChatResearch({ api, chat, revision, busy, onRevise }: Props) {
  const [run, setRun] = useState<ResearchRun | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const active = run?.status === "QUEUED" || run?.status === "RUNNING";
  useEffect(() => {
    const controller = new AbortController();
    let next: ReturnType<typeof setTimeout> | undefined;
    const load = async () => {
      try {
        const records = await api.researchHistory(chat, controller.signal);
        if (controller.signal.aborted) return;
        const current = records.find(record => record.chat_binding) ?? records[0] ?? null;
        setRun(current);
        if (current?.status === "QUEUED" || current?.status === "RUNNING") {
          next = setTimeout(() => void load(), 1000);
        }
      } catch {
        if (!controller.signal.aborted && active) setError("暂时无法读取科研任务进度。");
      }
    };
    void load();
    return () => { controller.abort(); clearTimeout(next); };
  }, [api, chat, revision, active]);
  if (!run) return null;
  const binding = run.chat_binding;
  const mainFiles = [...mainFileLabels.keys()].flatMap(name =>
    run.artifacts.filter(file => file.name === name));
  const otherFiles = run.artifacts.filter(file => !mainFileLabels.has(file.name));
  const decide = async (approve: boolean) => {
    setSubmitting(true);
    setError("");
    try { setRun(await (approve ? api.approveResearch(chat, run.id, run.digest)
      : api.rejectResearch(chat, run.id, run.digest))); }
    catch { setError("当前方案无法处理。请检查输入和运行环境，或在聊天中修订方案。"); }
    finally { setSubmitting(false); }
  };
  return <section className="card" aria-label="科研方案">
    <h3>{run.plan.kind} {run.status === "COMPLETED" ? "结果" : "方案"}</h3>
    {binding ? <>
      <p>{binding.goal}</p>
      <p>{binding.rationale}</p>
    </> : run.source ? <p>{run.source.accession} · {run.source.processing}</p> : null}
    <details><summary>方法参数、输入与软件版本</summary>
      <dl>{Object.entries(run.plan).filter(([key]) => key !== "kind").map(([key, value]) =>
        <div key={key}><dt>{key}</dt><dd>{String(value)}</dd></div>)}</dl>
      {binding && <ul>{Object.entries(binding.environment).map(([name, version]) =>
        <li key={name}>{name} {version}</li>)}</ul>}
      <ul>{Object.entries(binding ? binding.files : run.input_hashes).map(([slot, value]) =>
        <li key={slot}>{slot} · <code>{Array.isArray(value) ? value[1] : value}</code></li>)}</ul>
    </details>
    {run.status === "AWAITING_APPROVAL" && <div>
      <button type="button" disabled={busy || submitting} onClick={() => void decide(true)}>批准并运行科研方案</button>
      <button type="button" disabled={busy || submitting} onClick={onRevise}>在聊天中修改</button>
      <button type="button" disabled={busy || submitting} onClick={() => void decide(false)}>暂停此方案</button>
    </div>}
    {active && <p role="status">{run.status === "QUEUED" ? "等待执行" : "统计正在运行"}</p>}
    {run.status === "CANCELLED" && <p role="status">方案已暂停</p>}
    {run.error && <p role="alert">{run.error}</p>}
    {error && <p role="alert">{error}</p>}
    {run.status === "COMPLETED" && <>
      {mainFiles.length > 0 && <ul>{mainFiles.map(file =>
        <li key={file.name}><a href={api.researchArtifactUrl(chat, run.id, file.name)} target="_blank" rel="noreferrer">{mainFileLabels.get(file.name)}</a></li>)}</ul>}
      {otherFiles.length > 0 && <details><summary>更多文件</summary><ul>{otherFiles.map(file =>
        <li key={file.name}><a href={api.researchArtifactUrl(chat, run.id, file.name)} target="_blank" rel="noreferrer">{file.name}</a></li>)}</ul></details>}
    </>}
  </section>;
}
