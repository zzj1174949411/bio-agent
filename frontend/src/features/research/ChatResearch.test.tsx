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
