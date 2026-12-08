import type { Artifact, RunSummary } from "../../api/types";
import { FileButton } from "../../components/FilePreview";

const statusLabels: Record<string, string> = {
  AWAITING_APPROVAL: "等待批准",
  VALIDATING: "正在验证数据",
  VALIDATION_FAILED: "数据校验失败",
  QUEUED: "等待开始分析",
  RUNNING: "正在计算",
  COMPLETED: "分析完成",
  FAILED: "分析失败",
  CANCELLED: "分析已取消",
};
const qualityLabels: Record<string, string> = {
  PASS: "质量检查通过",
  WARN: "质量检查有提示，详见报告",
  FAIL: "质量检查未通过",
};

function ResultFile({ file }: { file: Artifact }) {
  return <div className="result-file">
    <FileButton file={file} />
    <a href={file.url} download>下载 {file.name}</a>
  </div>;
}

export function RunResultCard({ run, files, busy, onStop }: {
  run: RunSummary; files: Artifact[]; busy: boolean; onStop: () => void;
}) {
  if (run.status === "AWAITING_APPROVAL") return null;
  const mainTable = files.find(file => file.name === "all_results.csv")
    ?? files.find(file => file.media_type === "text/csv" || file.name.endsWith(".csv"));
  const report = files.find(file => file.media_type === "text/html");
  const figures = files.filter(file => file.media_type === "image/png");
  const main = [report, mainTable].filter((file): file is Artifact => !!file);
  const other = files.filter(file => !main.includes(file) && !figures.includes(file));
  return <article className="message assistant run-message" aria-label="分析结果">
    <p role="status"><strong>{statusLabels[run.status] ?? "正在准备分析"}</strong></p>
    {run.qc_status && <p>{qualityLabels[run.qc_status] ?? "质量检查结果见报告"}</p>}
    {["QUEUED", "RUNNING"].includes(run.status) && <button disabled={busy} onClick={onStop}>停止运行</button>}
    {main.map(file => <ResultFile key={file.url} file={file} />)}
    {figures.length > 0 && <details><summary>图表（{figures.length}）</summary>
      {figures.map(file => <ResultFile key={file.url} file={file} />)}
    </details>}
    {other.length > 0 && <details><summary>其他下载</summary>
      {other.map(file => <ResultFile key={file.url} file={file} />)}
    </details>}
  </article>;
}
