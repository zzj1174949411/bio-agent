import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { ApiClient } from "../../api/client";
import type { ResearchRun } from "../../api/research";
import { ChatResearch } from "./ChatResearch";

const draft: ResearchRun = {
  id: "draft", digest: "a".repeat(64), created_at: "2026-11-23T00:00:00Z",
  status: "AWAITING_APPROVAL", plan: { kind: "genome", pass_only: true },
  input_hashes: {}, summary: null, error: null, artifacts: [],
  chat_binding: {
    turn_id: "turn", user_message_id: "user", goal: "比较过滤前后变异数量",
    rationale: "当前文件是 VCF", environment: { R: "4.5.2" }, files: {},
  },
};

test("the restored chat draft only executes after explicit approval", async () => {
  const api = new ApiClient();
  const result: ResearchRun = { ...draft, status: "COMPLETED",
    artifacts: [{ name: "report.html", sha256: "b".repeat(64), size: 512 }] };
  vi.spyOn(api, "researchHistory").mockResolvedValue([draft]);
  const approve = vi.spyOn(api, "approveResearch").mockResolvedValue(result);
  render(<ChatResearch api={api} chat="chat" revision={0} busy={false} onRevise={vi.fn()} />);
  const button = await screen.findByRole("button", { name: "批准并运行科研方案" });
  expect(approve).not.toHaveBeenCalled();
  expect(screen.queryByRole("link", { name: "查看分析报告" })).toBeNull();
  fireEvent.click(button);
  expect(approve).toHaveBeenCalledExactlyOnceWith("chat", draft.id, draft.digest);
  expect(await screen.findByRole("link", { name: "查看分析报告" })).toBeVisible();
});

test("restored results show the report, differential table and volcano link with other files collapsed", async () => {
  const api = new ApiClient();
  const result: ResearchRun = { ...draft, status: "COMPLETED", artifacts: [
    "report.html", "differential.csv", "volcano.png", "significant.csv", "pca.csv", "pca.png",
    "analysis_summary.json", "parameters.json", "sessionInfo.txt", "stdout.log", "stderr.log",
    "input-counts.csv", "input-metadata.csv",
  ].map(name => ({ name, sha256: "b".repeat(64), size: 512 })) };
  vi.spyOn(api, "researchHistory").mockResolvedValue([result]);
  const { container, unmount } = render(
    <ChatResearch api={api} chat="chat" revision={0} busy={false} onRevise={vi.fn()} />,
  );
  expect(await screen.findByRole("link", { name: "查看分析报告" })).toBeVisible();
  expect(screen.getByRole("link", { name: "stdout.log" })).not.toBeVisible();
  expect(screen.getByRole("link", { name: "差异表达结果" })).toBeVisible();
  expect(screen.getByRole("link", { name: "查看火山图" })).toBeVisible();
  expect(container.querySelector("img")).toBeNull();
  const toggle = screen.getByText("更多文件", { selector: "summary" });
  expect(toggle.closest("details")).not.toHaveAttribute("open");
  fireEvent.click(toggle);
  expect(screen.getByRole("link", { name: "stdout.log" })).toBeVisible();
  expect(screen.getByRole("link", { name: "input-counts.csv" })).toBeVisible();
  unmount();
  render(<ChatResearch api={api} chat="chat" revision={0} busy={false} onRevise={vi.fn()} />);
  expect(await screen.findByRole("link", { name: "查看火山图" })).toBeVisible();
  expect(screen.getByText("更多文件", { selector: "summary" }).closest("details"))
    .not.toHaveAttribute("open");
});
