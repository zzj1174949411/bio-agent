import type { GeoImportState } from "../../api/types";

type Props = {
  status: string; bytesDownloaded: number; totalBytes: number | null;
  errorCode?: string | null; onCancel?: () => void; onMap?: () => void;
  inspection?: GeoImportState["inspection"]; rawSha?: string | null;
  fileName?: string; fileUrl?: string;
  savedPath?: string | null; exportErrorCode?: string | null;
};
const bytes = (value: number) => `${value.toLocaleString()} B`;

export function GeoImportProgress({ status, bytesDownloaded, totalBytes, errorCode, onCancel, onMap, inspection, rawSha, fileName, fileUrl, savedPath, exportErrorCode }: Props) {
  const terminal = ["DOWNLOADED", "READY", "FAILED", "CANCELLED"].includes(status);
  const progress = totalBytes === null || totalBytes === 0 ? null : Math.min(100, Math.round((bytesDownloaded / totalBytes) * 100));
  return <section className="card geo-progress" aria-live="polite">
    <h3>{fileName ?? "GEO 导入"}</h3>
    {status === "DOWNLOADING" && <><p>已下载 {bytes(bytesDownloaded)}{totalBytes === null ? "（总大小未知）" : ` / ${bytes(totalBytes)} (${progress}%)`}</p>{progress !== null && <progress value={bytesDownloaded} max={totalBytes ?? undefined} aria-label="下载进度" />}</>}
    {status === "CANCELLED" && <p>下载已取消</p>}
    {status === "FAILED" && <p role="alert">导入失败：{errorCode ?? "GEO_IMPORT_FAILED"}</p>}
    {status === "READY" && <p>样本映射已验证</p>}
    {status === "DOWNLOADED" && <><p>已下载并检查 · {bytes(bytesDownloaded)}</p>
      {exportErrorCode ? <p role="alert">已下载，保存到目标目录失败（{exportErrorCode}）。可保存原文件或重试。</p>
        : savedPath && <p className="download-location">已保存到 <code>{savedPath}</code></p>}
      {fileUrl && <a href={fileUrl} download>保存原文件</a>}
      {(inspection || rawSha || onMap) && <details><summary>文件详情</summary>
        {inspection && <p>{inspection.summary}{inspection.prefix_only ? "（仅检查前缀）" : ""}</p>}
        {rawSha && <p>SHA-256：<code>{rawSha}</code></p>}
        {onMap && <button type="button" onClick={onMap}>配置原始 counts 的样本映射</button>}
      </details>}
    </>}
    {!terminal && onCancel && <button type="button" onClick={onCancel}>取消下载</button>}
  </section>;
}
