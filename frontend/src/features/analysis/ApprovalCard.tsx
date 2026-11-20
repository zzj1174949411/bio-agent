import { useState } from "react";

type Props = {
  revision: number;
  plan?: Record<string, unknown>;
  busy?: boolean;
  onApprove: (revision: number) => void;
  onReject?: () => void;
};

export function ApprovalCard({ revision, plan, busy = false, onApprove, onReject }: Props) {
  const [confirmed, setConfirmed] = useState(false);
  const comparison = plan?.comparison as { factor?: string; numerator?: string; denominator?: string } | undefined;
  const options = plan?.options as { alpha?: number; lfc_shrink?: boolean } | undefined;
  const tool = plan?.tool === "deseq2" ? "DESeq2" : typeof plan?.tool === "string" ? plan.tool : null;
  return <section className="card approval">
    <h3>分析计划</h3>
    {tool && <p><strong>{tool}</strong></p>}
    {comparison && <p>{comparison.numerator} 相对 {comparison.denominator} · 分组列 {comparison.factor}</p>}
    {typeof options?.alpha === "number" && <p>FDR 阈值 {options.alpha}
      {typeof options.lfc_shrink === "boolean" && (options.lfc_shrink ? " · 启用效应量收缩" : " · 关闭效应量收缩")}
    </p>}
    <label><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} />我已核对本次方案</label>
    <div>
      <button type="button" disabled={!confirmed || busy} onClick={() => onApprove(revision)}>批准分析</button>
      {onReject && <button type="button" disabled={busy} onClick={onReject}>拒绝</button>}
    </div>
  </section>;
}
