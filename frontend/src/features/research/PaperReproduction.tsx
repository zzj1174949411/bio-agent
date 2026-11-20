import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { ApiClient } from "../../api/client";
import { accessFailure } from "../../api/ownerSession";
import type { PaperCatalog } from "../../api/research";

export function PaperReproduction({ api, chat, busy, onPrepare }: {
  api: ApiClient;
  chat: string;
  busy: boolean;
  onPrepare: (paper: string) => Promise<void>;
}) {
  const [request, setRequest] = useState({ doi: "" });
  const [catalog, setCatalog] = useState<PaperCatalog>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    void api.researchPapers(chat, request.doi, controller.signal).then(result => {
      if (!controller.signal.aborted) setCatalog(result);
    }).catch(cause => {
      if (!controller.signal.aborted) {
        setError(accessFailure(cause, "无法读取论文复现目录。"));
      }
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });
    return () => controller.abort();
  }, [api, chat, request]);

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setCatalog(undefined);
    setLoading(true);
    setRequest({ doi: String(new FormData(event.currentTarget).get("doi") ?? "").trim() });
  }

  return <section className="research-card" aria-label="论文复现目录">
    <h3>论文复现目录</h3>
    <form className="research-search" onSubmit={search}>
      <label>论文 DOI<input name="doi" maxLength={200} placeholder="留空查看已登记论文" /></label>
      <button type="submit" disabled={loading || busy}>查找论文版本</button>
    </form>
    {loading && <p role="status">正在读取论文目录</p>}
    {error && <p role="alert" className="error">{error}</p>}
    {catalog?.items.length === 0 && <p>该 DOI 暂无已登记的复现方案。</p>}
    {catalog?.items.map(paper => <article key={paper.id} className="research-paper">
      <h4>{paper.citation}</h4>
      <p>正式 v{paper.version} · {paper.doi} · {paper.accession}</p>
      <p>{paper.preparation}</p>
      <ul className="research-links">
        <li><a href={paper.article} target="_blank" rel="noreferrer">出版页面</a></li>
        <li><a href={paper.pdf} target="_blank" rel="noreferrer">原文 PDF</a></li>
      </ul>
      <details>
        <summary>查看 {paper.targets.length} 项逐图判定标准</summary>
        <ol className="research-sources">
          {paper.targets.map(target => <li key={target.id}>
            <strong>{target.label}</strong>
            <p>{target.method}</p>
            <p>{target.comparison} <a href={target.reference} target="_blank" rel="noreferrer">
              原始证据（正文第 {target.page} 页）
            </a></p>
          </li>)}
        </ol>
      </details>
      <details>
        <summary>查看数据和比较材料</summary>
        <ul className="research-links">{paper.sources.map(source =>
          <li key={source.id}><a href={source.url} target="_blank" rel="noreferrer">
            {source.title}
          </a></li>)}</ul>
      </details>
      <button type="button" disabled={busy} onClick={() => void onPrepare(paper.id)}>
        {busy ? "正在处理…" : "准备原数据并生成待审计划"}
      </button>
    </article>)}
  </section>;
}
