import type { GeoCandidate } from "../../api/types";

type Props = {
  candidates: GeoCandidate[];
  onConfirm: (candidateId: string, confirmedUnknown: boolean) => void;
  accession?: string;
  title?: string | null;
  organisms?: string[];
  platforms?: string[];
  officialUrl?: string;
  maxBytes?: number;
  disabled?: boolean;
};

const byteText = (value: number | null) => value === null ? "大小未知" : `${value.toLocaleString()} B`;

export function GeoSourceCard({ candidates, onConfirm, accession, title, organisms = [], platforms = [], officialUrl, maxBytes = 100 * 1024 * 1024, disabled = false }: Props) {
  const recordUrl = officialUrl ?? (accession ? `https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=${encodeURIComponent(accession)}` : undefined);
  return <section className="card geo-source" aria-label="GEO 来源候选">
    <h3>GEO 来源</h3>
    {accession && <p><strong>{accession}</strong>{title ? ` · ${title}` : ""}</p>}
    {organisms.length > 0 && <p>物种：{organisms.join("；")}</p>}
    {platforms.length > 0 && <p>平台：{platforms.join("；")}</p>}
    <p className="hint">下载上限 {maxBytes.toLocaleString()} B</p>
    {recordUrl && <a href={recordUrl} target="_blank" rel="noreferrer">查看官方记录</a>}
    {candidates.length === 0 && <p role="status">目录未列出可获取的文件。</p>}
    <ul className="geo-candidates">{candidates.map(candidate =>
      <li key={candidate.id}>
        <strong>{candidate.file_name}</strong>
        <span>{candidate.data_kind} · {byteText(candidate.size_bytes)}</span>
        <small>{candidate.evidence.join("；")}</small>
        <button type="button" disabled={disabled} onClick={() => onConfirm(candidate.id, false)}>
          下载 {candidate.file_name}
        </button>
      </li>
    )}</ul>
  </section>;
}
