import type { GeoSearchState } from "../../api/types";

type Props = {
  search: GeoSearchState;
  onSelect: (accession: string, revision: number) => void;
  onNext: (pageToken: string, revision: number) => void;
  onCancel: () => void;
  onRetry: () => void;
  collapsed?: boolean;
};

const filterText = (label: string, value: string | null) => value ? `${label}：${value}` : null;

const failureText: Record<string, string> = {
  GEO_SEARCH_HOST_REJECTED: "NCBI 地址被安全校验拒绝，请检查代理的 Fake-IP / DNS 设置后重试。",
  GEO_SEARCH_UNAVAILABLE: "暂时无法连接 NCBI，请检查网络或代理后重试。",
  GEO_SEARCH_TIMEOUT: "NCBI 搜索超时，请稍后重试。",
  GEO_SEARCH_NO_RESULTS: "没有找到匹配的数据集。请在聊天中用简短关键词重新搜索，例如 lung cancer；过长的研究描述可能没有匹配结果。",
  GEO_SEARCH_RATE_LIMITED: "NCBI 请求过于频繁，请稍后重试。",
};

export function GeoSearchResults({ search, onSelect, onNext, onCancel, onRetry, collapsed = false }: Props) {
  const active = ["QUEUED", "SEARCHING", "AWAITING_SELECTION"].includes(search.status);
  return <section className="geo-search" aria-label="GEO 搜索结果"><details open={!collapsed}>
    <summary>GEO 搜索结果 · {search.result_count ?? search.items.length} 个候选</summary>
    <h3>GEO 关键词搜索</h3>
    <p><strong>{search.query.text}</strong></p>
    {[filterText("物种", search.query.organism), filterText("组织", search.query.tissue), filterText("技术", search.query.technology)].filter((value): value is string => value !== null).map((value) => <p className="hint" key={value}>{value}</p>)}
    {search.status === "FAILED" && <><p role="alert">{failureText[search.error_code ?? ""] ?? "GEO 搜索失败，请重试。"} <small>（{search.error_code ?? "GEO_SEARCH_FAILED"}）</small></p><button type="button" onClick={onRetry}>重试搜索</button></>}
    {search.total === 100 && <p className="hint">最多展示前 100 个候选，可增加物种、组织或技术条件缩小范围。</p>}
    {["QUEUED", "SEARCHING"].includes(search.status) && <p role="status">正在搜索 GEO…</p>}
    {search.status === "SELECTED" && <p role="status">已选择数据集，正在检查可分析文件。</p>}
    {search.status === "CANCELLED" && <p role="status">GEO 搜索已取消。</p>}
    {search.status === "AWAITING_SELECTION" && <><p className="hint">检索到 {search.result_count} / {search.total} 个候选。也可以在聊天中说“选第 1 个”或“帮我选一个”，查看样本与文件后确定适用分析。</p><ol className="geo-search-hits">{search.items.map((hit) => <li key={hit.source_id}><div className="geo-hit-heading"><a href={hit.source_uri} target="_blank" rel="noreferrer"><strong>{hit.source_id}</strong></a><span className="geo-hit-title">{hit.title}</span></div><small>{hit.organisms.join("；") || "物种未提供"} · {hit.sample_count === null ? "样本数未提供" : `${hit.sample_count} 个样本`}</small><div className="geo-hit-actions"><button type="button" aria-label={`检查 ${hit.source_id} 的可分析文件`} onClick={() => onSelect(hit.source_id, search.revision)}>查看样本与文件</button>{(hit.summary || hit.platforms.length > 0) && <details><summary>研究详情</summary>{hit.platforms.length > 0 && <p>平台 {hit.platforms.join("；")}</p>}{hit.summary && <p>{hit.summary}</p>}</details>}</div></li>)}</ol>{search.next_page_token && <button type="button" onClick={() => onNext(search.next_page_token as string, search.revision)}>下一页</button>}</>}
    {active && <button type="button" onClick={onCancel}>取消搜索</button>}
  </details></section>;
}
