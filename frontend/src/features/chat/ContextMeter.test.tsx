import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { ApiClient } from "../../api/client";
import { ContextMeter } from "./ContextMeter";

const reading = (model = "deepseek-flash", changes = {}) => ({
  profile_id: "m", model, provider: "deepseek", phase: "preview", profile_revision: 1,
  estimated: true, estimation_method: "utf8_conservative_v1", estimated_input_tokens: 32768,
  breakdown: { system: 4096, history: 24576, geo: 2048, tools: 2048 },
  context_window: 1048576, capacity_source: "deepseek_official", capacity_checked_at: "2026-11-18",
  app_input_budget: 131072, effective_input_budget: 131072, output_reserve: 8192,
  safety_headroom: 4096, ratio: 0.25, compression_threshold: 104857,
  compression_enabled: false, threshold_reached: false, over_budget: false,
  request_hash: "h", message_count: 21, summary_revision: null, ...changes,
});

test("ring shows estimated request percentage and explains actual model versus app capacity", async () => {
  const api = new ApiClient();
  vi.spyOn(api, "contextPreview").mockResolvedValue(reading());
  render(<ContextMeter api={api} conversationId="c" profileId="m" text="草稿" datasetIds={[]} refreshKey="1" />);
  const button = await screen.findByRole("button", { name: "上下文额度：25%，估算" });
  fireEvent.click(button);
  expect(screen.getByText(/1,048,576/)).toBeInTheDocument();
  expect(screen.getByText(/预计输入 32,768 \/ 131,072/)).toBeInTheDocument();
  expect(screen.getByText(/自动压缩尚未启用/)).toBeInTheDocument();
  expect(screen.queryByText(/UTF-8|tokenizer|协议余量/)).not.toBeInTheDocument();
  expect(api.contextPreview).toHaveBeenCalledWith("c", "草稿", [], "m");
});

test("unknown capacity does not draw a percentage and preview failure can retry", async () => {
  const api = new ApiClient();
  vi.spyOn(api, "contextPreview").mockRejectedValueOnce(new Error("offline")).mockResolvedValue(
    reading("local", { context_window: null, ratio: null, capacity_source: "unknown" })
  );
  render(<ContextMeter api={api} conversationId="c" profileId="m" text="" datasetIds={[]} refreshKey="1" />);
  fireEvent.click(await screen.findByRole("button", { name: "上下文计量失败，点击重试" }));
  await screen.findByRole("button", { name: "上下文容量未知" });
  expect(screen.queryByText("25%")).not.toBeInTheDocument();
});

test("late old model response cannot replace current model reading", async () => {
  const api = new ApiClient(); let old!: (value: ReturnType<typeof reading>) => void;
  vi.spyOn(api, "contextPreview").mockImplementationOnce(() => new Promise(resolve => { old = resolve; }))
    .mockResolvedValue(reading("small", { profile_id: "new", ratio: 0.75 }));
  const props = { api, conversationId: "c", text: "", datasetIds: [], refreshKey: "1" };
  const view = render(<ContextMeter {...props} profileId="m" />);
  await waitFor(() => expect(api.contextPreview).toHaveBeenCalledTimes(1));
  view.rerender(<ContextMeter {...props} profileId="new" />);
  await screen.findByRole("button", { name: "上下文额度：75%，估算" });
  await act(async () => { old(reading()); });
  expect(screen.getByRole("button", { name: "上下文额度：75%，估算" })).toBeInTheDocument();
});

test("manual compaction reports real before/after usage and keeps the draft", async () => {
  const api = new ApiClient();
  vi.spyOn(api, "contextPreview").mockResolvedValueOnce(reading("mock", { compression_enabled: true }))
    .mockResolvedValue(reading("mock", { compression_enabled: true, ratio: 0.23, summary_revision: 1 }));
  const compact = vi.fn().mockResolvedValue({ status: "SUCCEEDED", before_tokens: 120000,
    after_tokens: 30000, summary_revision: 1, usage: reading("mock", { ratio: 0.23, summary_revision: 1 }) });
  Object.assign(api, { compactContext: compact });
  render(<ContextMeter api={api} conversationId="c" profileId="m" text="保留草稿" datasetIds={[]} refreshKey="1" />);
  fireEvent.click(await screen.findByRole("button", { name: "上下文额度：25%，估算" }));
  fireEvent.click(screen.getByRole("button", { name: "压缩当前聊天" }));
  await screen.findByText(/120,000 → 30,000/);
  expect(compact).toHaveBeenCalledWith("c", "m");
  await screen.findByRole("button", { name: "上下文额度：23%，估算" });
});

test("late manual preview cannot replace a newer draft reading", async () => {
  const api = new ApiClient(); let old!: (value: ReturnType<typeof reading>) => void;
  vi.spyOn(api, "contextPreview").mockResolvedValueOnce(reading("mock", { compression_enabled: true }))
    .mockImplementationOnce(() => new Promise(resolve => { old = resolve; }))
    .mockResolvedValue(reading("mock", { compression_enabled: true, ratio: 0.5 }));
  Object.assign(api, { compactContext: vi.fn().mockResolvedValue({ status: "SUCCEEDED", before_tokens: 120000, after_tokens: 30000 }) });
  const props = { api, conversationId: "c", profileId: "m", datasetIds: [], refreshKey: "1" };
  const view = render(<ContextMeter {...props} text="D1" />);
  fireEvent.click(await screen.findByRole("button", { name: "上下文额度：25%，估算" }));
  fireEvent.click(screen.getByRole("button", { name: "压缩当前聊天" }));
  await waitFor(() => expect(api.contextPreview).toHaveBeenCalledTimes(2));
  view.rerender(<ContextMeter {...props} text="D2" />);
  await screen.findByRole("button", { name: "上下文额度：50%，估算" });
  await act(async () => { old(reading("old", { ratio: 0.1 })); });
  expect(screen.getByRole("button", { name: "上下文额度：50%，估算" })).toBeInTheDocument();
});
