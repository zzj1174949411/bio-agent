import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { WorkflowCard } from "./WorkflowCard";
import type { ResearchWorkflow } from "../../api/types";
import { ApiClient } from "../../api/client";

const draft = {
  id: "run", conversation_id: "chat", title: "分步骤分析", revision: 2, state_version: 1,
  status: "AWAITING_APPROVAL", cancel_requested: false,
  plan: { sha256: "hash", steps: [{
    tool_id: "deseq2", tool_version: "1.50.2",
    step: { id: "fit", title: "差异分析", depends_on: [],
      input: { kind: "raw_counts", dataset_id: "dataset" }, tool: { method_evidence: [] },
      comparison: { numerator: "AD", denominator: "Control", factor: "condition" },
      options: { alpha: 0.05, lfc_shrink: false }, outputs: [],
    },
  }] },
  steps: [{ step_id: "fit", state: "PENDING", artifacts: [], error_code: null }],
} as ResearchWorkflow;

it("requires explicit confirmation and exposes the actual approved method", () => {
  const approve = vi.fn();
  render(<WorkflowCard run={draft} api={new ApiClient()} busy={false} onApprove={approve} onCancel={vi.fn()} />);
  expect(screen.getByText("DESeq2 1.50.2")).toBeInTheDocument();
  expect(screen.getByText(/AD 相对 Control/)).toBeInTheDocument();
  const button = screen.getByRole("button", { name: "批准工作流" });
  expect(button).toBeDisabled();
  fireEvent.click(screen.getByLabelText("我已核对工作流方案"));
  fireEvent.click(button);
  expect(approve).toHaveBeenCalledTimes(1);
});
