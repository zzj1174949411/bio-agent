import { useState } from "react";
import type { ApiClient } from "../../api/client";
import type { Artifact, DatasetOption, ResearchWorkflow } from "../../api/types";
import { FileButton } from "../../components/FilePreview";

const statusText: Record<string, string> = {
  AWAITING_APPROVAL: "待批准", APPROVED: "等待执行", RUNNING: "执行中",
  COMPLETED: "工作流完成", FAILED: "执行失败", CANCELLED: "已停止", NEEDS_REVIEW: "需要核对",
  PENDING: "待执行", STARTING: "正在准备",
};

export function workflowFiles(api: ApiClient, run: ResearchWorkflow | null): Artifact[] {
  if (!run) return [];
  return run.plan.steps.flatMap(({ step }, index) => {
    const result = run.steps[index];
    return step.outputs.flatMap(output => {
      const artifact = result?.artifacts.find(item => item.output_id === output.id);
      return artifact ? [{
        artifact_id: artifact.artifact_id, sha256: artifact.sha256, name: output.name,
        url: api.artifactUrl(artifact.run_id, artifact.artifact_id),
      }] : [];
    });
  });
}

type Props = {
  run: ResearchWorkflow; api: ApiClient; busy: boolean; datasets?: DatasetOption[];
  onApprove: () => void; onCancel: () => void;
};

export function WorkflowCard({ run, api, busy, datasets = [], onApprove, onCancel }: Props) {
  const [confirmed, setConfirmed] = useState(false);
  const completed = run.steps.filter(step => step.state === "COMPLETED").length;
  const completedFiles = new Map(workflowFiles(api, run).map(file => [file.artifact_id, file]));
  return <section className="card workflow-card" aria-label="分析工作流">
    <h3>{run.title}</h3>
    <p role="status">{statusText[run.status]} · {completed}/{run.steps.length} 步</p>
    <ol>
      {run.plan.steps.map(({ step, tool_id, tool_version }, index) => {
        const progress = run.steps[index];
        const comparison = step.comparison;
        const dataset = datasets.find(item => item.id === step.input.dataset_id);
        return <li key={step.id}>
          <strong>{step.title}</strong>
          <p>{tool_id === "deseq2" ? "DESeq2" : tool_id}{tool_version ? ` ${tool_version}` : ""}</p>
          {step.input.dataset_id && <p>{dataset?.label ?? `数据集 ${step.input.dataset_id.slice(0, 8)}`}</p>}
          <p>{comparison.numerator} 相对 {comparison.denominator} · 分组列 {comparison.factor}
            {step.options?.alpha !== undefined && ` · FDR ${step.options.alpha}`}
          </p>
          {step.options && <p>{step.options.lfc_shrink ? "启用效应量收缩" : "关闭效应量收缩"}</p>}
          <p>{statusText[progress.state]}{progress.qc_status && (
            progress.qc_status === "PASS" ? " · 质量检查通过" :
            progress.qc_status === "WARN" ? " · 质量检查有提示" : " · 质量检查失败"
          )}</p>
          {step.tool.method_evidence.length > 0 &&
            <p>方法依据来自 {step.tool.method_evidence.length} 组已选文献证据</p>}
          {progress.error_code && <p role="alert">这一步需要核对（{progress.error_code}）</p>}
          {progress.artifacts.map(output => {
            const file = completedFiles.get(output.artifact_id);
            return file && <div className="result-file" key={output.output_id}>
              <FileButton file={file} /><a href={file.url} download>下载 {file.name}</a>
            </div>;
          })}
        </li>;
      })}
    </ol>
    {run.status === "AWAITING_APPROVAL" && <>
      <label>
        <input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} />
        我已核对工作流方案
      </label>
      <div>
        <button type="button" disabled={!confirmed || busy} onClick={onApprove}>批准工作流</button>
        <button type="button" disabled={busy} onClick={onCancel}>拒绝工作流</button>
      </div>
    </>}
    {["APPROVED", "RUNNING"].includes(run.status) && <button type="button"
      disabled={busy || run.cancel_requested} onClick={onCancel}>停止工作流</button>}
  </section>;
}
