import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { ApprovalCard } from "./ApprovalCard";

it("shows the method and submits the revision only after confirmation", () => {
  const onApprove = vi.fn();
  render(<ApprovalCard revision={2} onApprove={onApprove} plan={{
    tool: "deseq2",
    comparison: { numerator: "AD", denominator: "Control", factor: "condition" },
    options: { alpha: 0.05, lfc_shrink: true },
  }} />);
  expect(screen.getByText("DESeq2")).toBeInTheDocument();
  expect(screen.getByText("AD 相对 Control · 分组列 condition")).toBeInTheDocument();
  expect(screen.getByText("FDR 阈值 0.05 · 启用效应量收缩")).toBeInTheDocument();
  const button = screen.getByRole("button", { name: "批准分析" });
  expect(button).toBeDisabled();
  fireEvent.click(screen.getByLabelText("我已核对本次方案"));
  fireEvent.click(button);
  expect(onApprove).toHaveBeenCalledWith(2);
});
