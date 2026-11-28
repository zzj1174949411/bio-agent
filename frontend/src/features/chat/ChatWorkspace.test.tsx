import * as ownerSession from "../../api/ownerSession";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { expect, test, vi } from "vitest";
import { ApiClient, ApiError } from "../../api/client";
import { ChatWorkspace, emptyDraft, type ChatDraft } from "./ChatWorkspace";

const chat = (id: string) => ({ id, project_id: "p", title: id, archived: false, selected_profile_id: "model" });
function apiFixture() {
  vi.spyOn(ownerSession, "ensureOwnerSession").mockResolvedValue(undefined);
  const api = new ApiClient();
  vi.spyOn(api, "messages").mockResolvedValue({ items: [] });
  vi.spyOn(api, "conversations").mockResolvedValue({ items: [chat("a"), chat("b")] });
  vi.spyOn(api, "matrixLatest").mockResolvedValue(null);
  vi.spyOn(api, "events").mockImplementation(async function* () {});
  vi.spyOn(api, "submitTurn").mockResolvedValue({ id: "t", status: "WAITING_USER", run_id: "r", input_revision: 0, pending_input: null });
  vi.spyOn(api, "runPlan").mockResolvedValue({ run_id: "r", plan_revision: 7, plan: { comparison: { factor: "condition", numerator: "treated", denominator: "control" }, options: { alpha: 0.05 } } });
  vi.spyOn(api, "run").mockResolvedValue({ status: "AWAITING_APPROVAL" });
  vi.spyOn(api, "artifacts").mockResolvedValue({ run_id: "r", artifacts: [{ artifact_id: "file", sha256: "hash", name: "results.csv", media_type: "text/csv" }] } as never);
  vi.spyOn(api, "approveRun").mockResolvedValue({ status: "QUEUED" });
  vi.spyOn(api, "cancelRun").mockResolvedValue({ status: "CANCELLED" });
  return api;
}
const profiles = [{ id: "model", label: "Mock", provider: "ollama", model: "mock", base_url: "http://localhost", credential_configured: false }];

test("instruction editor uses the server feature flag and revision", async () => {
  const api = apiFixture(); api.harnessV2Enabled = true;
  const save = vi.spyOn(api, "updateConversation").mockResolvedValue({
    ...chat("a"), agent_instructions: "中文回答", instructions_revision: 1,
  });
  render(<Harness api={api} />);
  expect(screen.queryByLabelText("Agent 指令")).not.toBeInTheDocument();
  fireEvent.click(await screen.findByRole("button", { name: "对话设置" }));
  expect(screen.getByRole("dialog", { name: "对话设置" })).toBeVisible();
  fireEvent.click(await screen.findByText("Agent 指令", { selector: "summary" }));
  fireEvent.change(screen.getByLabelText("Agent 指令"), { target: { value: "中文回答" } });
  fireEvent.click(screen.getByRole("button", { name: "保存指令" }));
  await waitFor(() => expect(save).toHaveBeenCalledWith("a", {
    agent_instructions: "中文回答", expected_instructions_revision: 0,
  }));
});

test("legacy mode does not expose an ineffective instruction editor", async () => {
  render(<Harness api={apiFixture()} />);
  await waitFor(() => expect(screen.getByRole("button", { name: "分析流程" })).not.toBeDisabled());
  expect(screen.queryByLabelText("Agent 指令")).not.toBeInTheDocument();
});

test("shows the persisted routing stage after a live decision event", async () => {
  const api = apiFixture();
  let decide!: () => void;
  const decision = new Promise<void>(resolve => { decide = resolve; });
  const running = { id: "jev-turn", status: "RUNNING", run_id: null, input_revision: 0, pending_input: null };
  vi.mocked(api.submitTurn).mockResolvedValue(running);
  vi.spyOn(api, "turn").mockResolvedValue({
    ...running,
    routing: { route: "rag_then_workflow", source: "jev", reason_code: "JEV_INTENT",
               workflow_status: "pending_plan" },
  });
  vi.mocked(api.events).mockImplementation(async function* () {
    await decision;
    yield { seq: 1, kind: "route.updated", payload: { turn_id: "jev-turn" } };
  });
  render(<Harness api={api}/>);
  fireEvent.change(screen.getByLabelText("消息"), { target: { value: "比较论文并草拟方案" } });
  fireEvent.click(screen.getByRole("button", { name: "发送" }));
  await screen.findByText("正在处理请求并检查工具…");
  await act(async () => { decide(); });
  expect(await screen.findByText("Jev · 文献问答与分析草案")).not.toBeVisible();
  fireEvent.click(screen.getByText("运行轨迹", { selector: "summary" }));
  expect(screen.getByText("Jev · 文献问答与分析草案")).toBeVisible();
  expect(screen.getByText("正在根据已核验引用准备方案")).toBeVisible();
});

test("composer continues a pending GEO clarification without another form", async () => {
  const api = apiFixture();
  vi.mocked(api.submitTurn).mockResolvedValue({ id: "geo", status: "WAITING_USER", run_id: null, input_revision: 3, pending_input: { request_id: "request", revision: 3, question: "请选择 GEO 数据集" } });
  vi.spyOn(api, "respondToTurn").mockResolvedValue({ id: "geo", status: "QUEUED", run_id: null, input_revision: 3, pending_input: null });
  render(<Harness api={api} />);
  fireEvent.change(screen.getByLabelText("消息"), { target: { value: "搜索肺癌数据" } });
  fireEvent.click(screen.getByRole("button", { name: "发送" }));
  await screen.findByText("请选择 GEO 数据集");
  fireEvent.change(screen.getByLabelText("消息"), { target: { value: "选第1个" } });
  fireEvent.click(screen.getByRole("button", { name: "发送" }));
  await waitFor(() => expect(api.respondToTurn).toHaveBeenCalledWith("geo", "request", 3, "选第1个", []));
  expect(api.submitTurn).toHaveBeenCalledTimes(1);
});

test("composer text cannot approve a pending tool call", async () => {
  const api = apiFixture();
  vi.mocked(api.submitTurn).mockResolvedValue({ id: "tool", status: "WAITING_USER", run_id: null, input_revision: 1, pending_input: { request_id: "approval", revision: 1, question: "TOOL_APPROVAL:{}" } });
  vi.spyOn(api, "respondToTurn");
  render(<Harness api={api} />);
  fireEvent.change(screen.getByLabelText("消息"), { target: { value: "运行工具" } });
  fireEvent.click(screen.getByRole("button", { name: "发送" }));
  await waitFor(() => expect(api.submitTurn).toHaveBeenCalledTimes(1));
  fireEvent.change(screen.getByLabelText("消息"), { target: { value: "批准" } });
  await waitFor(() => expect(screen.getByRole("button", { name: "发送" })).toBeEnabled());
  fireEvent.click(screen.getByRole("button", { name: "发送" }));
  await screen.findByText("请在工具确认卡中批准或拒绝本次调用。");
  expect(api.respondToTurn).not.toHaveBeenCalled();
  expect(api.submitTurn).toHaveBeenCalledTimes(1);
});

test("replaying older messages missing from a paginated snapshot keeps chronological order", async () => {
  const api = apiFixture(); let replay!: () => void;
  const ready = new Promise<void>(resolve => { replay = resolve; });
  vi.mocked(api.messages).mockResolvedValue({ items: [{ id: "new", role: "assistant", content: "newest saved answer", partial: false, dataset_ids: [] }] });
  vi.mocked(api.events).mockImplementation(async function* () {
    await ready;
    yield { seq: 1, kind: "message.completed", payload: { message_id: "old", role: "user", text: "old paginated question" } };
    yield { seq: 2, kind: "message.completed", payload: { message_id: "new", role: "assistant", text: "newest saved answer" } };
  });
  render(<Harness api={api} />);
  await screen.findByText("newest saved answer");
  await act(async () => { replay(); });
  await screen.findByText("old paginated question");
  const rows = [...document.querySelectorAll(".message")];
  expect(rows[0]).toHaveTextContent("old paginated question");
  expect(rows.at(-1)).toHaveTextContent("newest saved answer");
});

test("queued message switches to processing when the server starts it", async () => {
  const api = apiFixture(); let start!: () => void;
  const started = new Promise<void>(resolve => { start = resolve; });
  vi.mocked(api.submitTurn).mockResolvedValue({ id: "live", status: "QUEUED", run_id: null, input_revision: 0, pending_input: null });
  vi.spyOn(api, "turn").mockResolvedValue({ id: "live", status: "RUNNING", run_id: null, input_revision: 0, pending_input: null });
  vi.mocked(api.events).mockImplementation(async function* () {
    await started;
    yield { seq: 1, kind: "turn.started", payload: { turn_id: "live", status: "RUNNING" } };
  });
  render(<Harness api={api} />);
  fireEvent.change(screen.getByLabelText("消息"), { target: { value: "你好" } });
  fireEvent.click(screen.getByRole("button", { name: "发送" }));
  await screen.findByText("已排队，等待处理…");
  await act(async () => { start(); });
  await screen.findByText("正在处理请求并检查工具…");
  expect(screen.queryByText("已排队，等待处理…")).not.toBeInTheDocument();
});

test("late queued submission cannot overwrite an already started turn", async () => {
  const api = apiFixture(); let finish!: (value: never) => void; let start!: () => void;
  const started = new Promise<void>(resolve => { start = resolve; });
  vi.mocked(api.submitTurn).mockImplementation(() => new Promise(resolve => { finish = resolve; }));
  vi.spyOn(api, "turn").mockResolvedValue({ id: "live", status: "RUNNING", run_id: null, input_revision: 0, pending_input: null });
  vi.mocked(api.events).mockImplementation(async function* () {
    await started;
    yield { seq: 1, kind: "turn.started", payload: { turn_id: "live" } };
  });
  render(<Harness api={api} />);
  fireEvent.change(screen.getByLabelText("消息"), { target: { value: "你好" } });
  fireEvent.click(screen.getByRole("button", { name: "发送" }));
  await waitFor(() => expect(finish).toBeDefined());
  await act(async () => { start(); });
  await waitFor(() => expect(api.turn).toHaveBeenCalledWith("live"));
  await act(async () => { finish({ id: "live", status: "QUEUED", run_id: null, input_revision: 0, pending_input: null } as never); });
  await screen.findByText("正在处理请求并检查工具…");
  expect(screen.queryByText("已排队，等待处理…")).not.toBeInTheDocument();
});

test("historical start events read current completed state instead of reviving a task", async () => {
  const api = apiFixture();
  vi.spyOn(api, "turn").mockResolvedValue({ id: "old", status: "COMPLETED", run_id: null, input_revision: 0, pending_input: null });
  vi.mocked(api.events).mockImplementation(async function* () {
    yield { seq: 1, kind: "turn.started", payload: { turn_id: "old", status: "RUNNING" } };
  });
  render(<Harness api={api} />);
  await waitFor(() => expect(api.turn).toHaveBeenCalledWith("old"));
  expect(screen.getByLabelText("消息")).toBeEnabled();
  expect(screen.queryByText("正在处理请求并检查工具…")).not.toBeInTheDocument();
});

test("old GEO events restore the current search without requesting superseded IDs", async () => {
  const api = apiFixture();
  vi.mocked(api.conversations).mockResolvedValue({ items: [{ ...chat("a"), geo_search_id: "B" }] });
  const current = { id: "B", status: "FAILED", error_code: "GEO_SEARCH_NO_RESULTS", query: { text: "current search" }, items: [] };
  vi.spyOn(api, "geoSearch").mockImplementation(async id => {
    if (id !== "B") throw new ApiError("GEO_SEARCH_NOT_FOUND", 404);
    return current as never;
  });
  vi.mocked(api.events).mockImplementation(async function* () {
    yield { seq: 1, kind: "geo.search.updated", payload: { id: "A", status: "FAILED" } };
    yield { seq: 2, kind: "geo.search.updated", payload: { id: "B", status: "FAILED" } };
  });
  render(<Harness api={api} />);
  await screen.findByText("current search");
  expect(api.geoSearch).not.toHaveBeenCalledWith("A", "a");
  expect(screen.queryByText("无法核验当前对话资源，请检查连接。")).not.toBeInTheDocument();
});

test("a search notification before linking is refreshed again after input.required", async () => {
  const api = apiFixture(); let release!: () => void;
  const linked = new Promise<void>(resolve => { release = resolve; });
  vi.spyOn(api, "geoSearch").mockResolvedValue({ id: "B", status: "FAILED", error_code: "GEO_SEARCH_NO_RESULTS", query: { text: "newly linked" }, items: [] } as never);
  vi.spyOn(api, "turn").mockResolvedValue({ id: "t", status: "WAITING_USER", run_id: null, input_revision: 0, pending_input: null });
  vi.mocked(api.events).mockImplementation(async function* () {
    yield { seq: 1, kind: "geo.search.updated", payload: { id: "B", status: "QUEUED" } };
    await linked;
    yield { seq: 2, kind: "input.required", payload: { turn_id: "t" } };
  });
  render(<Harness api={api} />);
  await waitFor(() => expect(api.conversations).toHaveBeenCalled());
  expect(api.geoSearch).not.toHaveBeenCalled();
  vi.mocked(api.conversations).mockResolvedValue({ items: [{ ...chat("a"), geo_search_id: "B" }] });
  await act(async () => { release(); });
  await screen.findByText("newly linked");
  expect(screen.queryByText("无法读取当前 GEO 搜索，请检查连接后重试。")).not.toBeInTheDocument();
});

test("current GEO read failure remains visible and clears after a successful focus refresh", async () => {
  const api = apiFixture();
  vi.mocked(api.conversations).mockResolvedValue({ items: [{ ...chat("a"), geo_search_id: "B" }] });
  vi.spyOn(api, "geoSearch").mockRejectedValue(new ApiError("GEO_SEARCH_NOT_FOUND", 404));
  vi.mocked(api.events).mockImplementation(async function* () {
    yield { seq: 1, kind: "geo.search.updated", payload: { id: "B" } };
  });
  render(<Harness api={api} />);
  expect(await screen.findByRole("alert")).toHaveTextContent("无法读取当前 GEO 搜索");
  vi.mocked(api.geoSearch).mockResolvedValue({ id: "B", status: "FAILED", error_code: "GEO_SEARCH_NO_RESULTS", query: { text: "recovered" }, items: [] } as never);
  fireEvent(window, new Event("focus"));
  await screen.findByText("recovered");
  expect(screen.queryByText("无法读取当前 GEO 搜索，请检查连接后重试。")).not.toBeInTheDocument();
});

test("failed GEO search does not ask users to select nonexistent results", async () => {
  const api = apiFixture();
  vi.mocked(api.conversations).mockResolvedValue({ items: [{ ...chat("a"), geo_search_id: "s" }] });
  vi.spyOn(api, "geoSearch").mockResolvedValue({ id: "s", status: "FAILED", error_code: "GEO_SEARCH_HOST_REJECTED", query: { text: "lung cancer" }, items: [] } as never);
  vi.mocked(api.submitTurn).mockResolvedValue({ id: "t", status: "WAITING_USER", run_id: null, input_revision: 1, pending_input: { request_id: "q", revision: 1, question: "请从 GEO 搜索结果中选择一个数据集继续。" } });
  render(<ChatWorkspace api={api} conversation={{ ...chat("a"), geo_search_id: "s" }} profiles={profiles} knowledgeBases={[]} draft={{ ...emptyDraft(), text: "搜索 lung cancer" }} onDraftChange={vi.fn()} onConversationChange={vi.fn()} onOpenSettings={vi.fn()} onOpenKnowledge={vi.fn()} />);
  await screen.findByRole("button", { name: "重试搜索" });
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "发送" })); });
  await waitFor(() => expect(api.submitTurn).toHaveBeenCalled());
  expect(screen.queryByText("需要澄清")).not.toBeInTheDocument();
});

test('lineage error retains the message draft and explains resource selection', async () => {
  const api = apiFixture();
  vi.mocked(api.submitTurn).mockRejectedValue(new ApiError('KNOWLEDGE_TURN_MISMATCH',403));
  render(<Harness api={api}/>);
  fireEvent.change(screen.getByLabelText('消息'), {target:{value:'保留我的草稿'}});
  fireEvent.click(screen.getByLabelText('发送'));
  expect(await screen.findByRole('alert')).toHaveTextContent('资源关联校验失败');
  expect(screen.queryByRole('link', {name:'查看访问恢复步骤'})).toBeNull();
  expect(screen.getByLabelText('消息')).toHaveValue('保留我的草稿');
});

test('workspace initializes ownership before reading protected resources', async () => {
  const api = apiFixture(); let ready!: () => void;
  vi.spyOn(ownerSession, 'ensureOwnerSession').mockImplementation(() => new Promise<void>(resolve => {ready = resolve;}));
  vi.spyOn(api, 'evidenceSelection').mockResolvedValue(chat('a'));
  render(<Harness api={api}/>);
  expect(api.messages).not.toHaveBeenCalled();
  expect(api.matrixLatest).not.toHaveBeenCalled();
  expect(api.evidenceSelection).not.toHaveBeenCalled();
  await act(async () => {ready();});
  await waitFor(() => expect(api.messages).toHaveBeenCalledWith('a'));
  expect(api.evidenceSelection).toHaveBeenCalledWith('a');
});

test('network failure keeps connection guidance and draft', async () => {
  const api = apiFixture();
  vi.mocked(api.submitTurn).mockRejectedValue(new TypeError('offline'));
  render(<Harness api={api}/>);
  fireEvent.change(screen.getByLabelText('消息'), {target:{value:'离线草稿'}});
  fireEvent.click(screen.getByLabelText('发送'));
  expect(await screen.findByRole('alert')).toHaveTextContent('请检查连接');
  expect(screen.getByLabelText('消息')).toHaveValue('离线草稿');
});

test('initialization failure prevents resource reads and submission while retaining draft', async () => {
  const api = apiFixture();
  vi.spyOn(ownerSession, 'ensureOwnerSession').mockRejectedValue(new TypeError('offline'));
  vi.spyOn(api, 'evidenceSelection');
  render(<Harness api={api}/>);
  await screen.findByText(/无法连接本机工作区/);
  fireEvent.change(screen.getByLabelText('消息'), {target:{value:'初始化失败草稿'}});
  fireEvent.click(screen.getByLabelText('发送'));
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('请检查连接'));
  expect(api.messages).not.toHaveBeenCalled();
  expect(api.matrixLatest).not.toHaveBeenCalled();
  expect(api.evidenceSelection).not.toHaveBeenCalled();
  expect(api.submitTurn).not.toHaveBeenCalled();
  expect(screen.getByLabelText('消息')).toHaveValue('初始化失败草稿');
});
function Harness({ api }: { api: ApiClient }) {
  const [id, setId] = useState("a"); const [drafts, setDrafts] = useState<Record<string, ChatDraft>>({});
  return <><button onClick={() => setId("a")}>聊天A</button><button onClick={() => setId("b")}>聊天B</button><ChatWorkspace key={id} api={api} conversation={chat(id)} profiles={profiles} knowledgeBases={[]} draft={drafts[id] ?? emptyDraft()} onDraftChange={(draft) => setDrafts((current) => ({ ...current, [id]: draft }))} onConversationChange={vi.fn()} onOpenSettings={vi.fn()} onOpenKnowledge={vi.fn()} /></>;
}

test("drafts, import files and late responses belong to their conversation", async () => {
  const api = apiFixture(); let resolveA!: (value: never) => void;
  vi.mocked(api.messages).mockImplementation((id) => id === "a" ? new Promise((resolve) => { resolveA = resolve; }) : Promise.resolve({ items: [] }));
  render(<Harness api={api} />);
  fireEvent.change(screen.getByLabelText("消息"), { target: { value: "A草稿" } });
  fireEvent.click(screen.getByRole("button", { name: "添加" })); fireEvent.click(screen.getByRole("button", { name: "导入分析数据" }));
  fireEvent.change(screen.getByLabelText("counts 文件"), { target: { files: [new File(["a"], "a.csv")] } });
  await waitFor(() => expect(resolveA).toBeDefined());
  fireEvent.click(screen.getByText("聊天B"));
  expect(screen.getByLabelText("消息")).toHaveValue("");
  expect(screen.queryByText("a.csv")).toBeNull();
  await waitFor(() => expect(resolveA).toBeDefined());
  resolveA({ items: [{ id: "late", role: "assistant", content: "A迟到消息", dataset_ids: [], partial: false }] } as never);
  await waitFor(() => expect(screen.queryByText("A迟到消息")).toBeNull());
  fireEvent.click(screen.getByText("聊天A"));
  expect(screen.getByLabelText("消息")).toHaveValue("A草稿");
  fireEvent.click(screen.getByRole("button", { name: "添加" })); fireEvent.click(screen.getByRole("button", { name: "导入分析数据" }));
  expect(screen.getByText("a.csv")).toBeInTheDocument();
});

test("restores an existing run, requires explicit approval and cancels the real run", async () => {
  const api = apiFixture();
  vi.mocked(api.messages).mockResolvedValue({ items: [{ id: "m", role: "assistant", turn_id: "t", content: "已准备计划", partial: false, dataset_ids: [] }] });
  vi.spyOn(api, "turn").mockResolvedValue({ id: "t", status: "WAITING_USER", run_id: "r", input_revision: 0, pending_input: null });
  render(<Harness api={api} />);
  expect(screen.queryByRole("complementary", { name: "文件预览" })).toBeNull();
  const approve = await screen.findByRole("button", { name: "批准分析" });
  expect(approve).toBeDisabled(); expect(api.approveRun).not.toHaveBeenCalled();
  expect(screen.getByText(/treated 相对 control/)).toBeInTheDocument();
  fireEvent.click(screen.getByLabelText("我已核对本次方案"));
  vi.mocked(api.run).mockResolvedValue({ status: "RUNNING" }); fireEvent.click(approve);
  await waitFor(() => expect(api.approveRun).toHaveBeenCalledWith("r", 7));
  fireEvent.click(await screen.findByRole("button", { name: "停止运行" }));
  await waitFor(() => expect(api.cancelRun).toHaveBeenCalledWith("r"));
  expect(api.submitTurn).not.toHaveBeenCalled();
});

test("a late history response does not overwrite a newer SSE message", async () => {
  const api = apiFixture(); let finish!: (value: { items: [] }) => void;
  vi.mocked(api.messages).mockImplementation(() => new Promise((resolve) => { finish = resolve; }));
  vi.mocked(api.events).mockImplementation(async function* () { yield { seq: 1, kind: "message.completed", payload: { message_id: "new", role: "assistant", text: "新的真实事件", turn_id: "t" } }; });
  render(<Harness api={api} />);
  await screen.findByText("新的真实事件"); await act(async () => { finish({ items: [] }); });
  expect(screen.getByText("新的真实事件")).toBeInTheDocument();
});

test("opening an old chat does not show a replayed failure as a new error", async () => {
  const api = apiFixture();
  vi.spyOn(api, "turn").mockResolvedValue({
    id: "old", status: "FAILED", run_id: null, input_revision: 0, pending_input: null,
    error_code: "MODEL_UNAVAILABLE", updated_at: new Date(Date.now() - 60_000).toISOString(),
  });
  vi.mocked(api.events).mockImplementation(async function* () {
    yield { seq: 1, kind: "turn.failed", payload: { turn_id: "old", error_code: "MODEL_UNAVAILABLE" } };
    yield { seq: 2, kind: "message.completed", payload: { message_id: "old-user", role: "user", text: "历史消息", turn_id: "old" } };
  });
  render(<Harness api={api} />);
  await screen.findByText("历史消息");
  expect(screen.queryByText(/MODEL_UNAVAILABLE/)).not.toBeInTheDocument();
});

test("a turn that fails after the chat opens still displays its specific error", async () => {
  const api = apiFixture();
  vi.spyOn(api, "turn").mockImplementation(async () => ({
    id: "new", status: "FAILED", run_id: null, input_revision: 0, pending_input: null,
    error_code: "MODEL_AUTH_FAILED", updated_at: new Date().toISOString(),
  }));
  vi.mocked(api.events).mockImplementation(async function* () {
    yield { seq: 1, kind: "turn.failed", payload: { turn_id: "new", error_code: "MODEL_AUTH_FAILED" } };
  });
  render(<Harness api={api} />);
  expect(await screen.findByRole("alert")).toHaveTextContent("MODEL_AUTH_FAILED");
});

test("later ordinary messages do not hide an earlier run's published files on restore", async () => {
  const api = apiFixture();
  vi.mocked(api.messages).mockResolvedValue({ items: [{ id: "new", turn_id: "ordinary", role: "assistant", content: "后续讨论", partial: false, dataset_ids: [] }, { id: "old", turn_id: "analysis", role: "assistant", content: "原分析", partial: false, dataset_ids: [] }] });
  vi.spyOn(api, "turn").mockImplementation(async (id) => ({ id, status: "COMPLETED", run_id: id === "analysis" ? "r" : null, input_revision: 0, pending_input: null }));
  vi.mocked(api.run).mockResolvedValue({ status: "COMPLETED" });
  render(<Harness api={api} />);
  await screen.findByRole("button", { name: "打开 results.csv" });
  vi.mocked(api.submitTurn).mockResolvedValue({ id: "next", status: "RUNNING", run_id: null, input_revision: 0, pending_input: null });
  fireEvent.change(screen.getByLabelText("消息"), { target: { value: "继续讨论" } });
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "发送" })); });
  expect(screen.getByLabelText("消息")).toBeDisabled();
});

test('resumes an interrupted v2 turn after rollback and keeps errors retryable', async () => {
  const api = apiFixture(); api.harnessV2Enabled = false;
  const interrupted = { id: 'interrupted', status: 'WAITING_USER', run_id: null, input_revision: 0,
    pending_input: null, harness_version: 'v2' as const, resumable: true, recovery_revision: 4 };
  vi.mocked(api.messages).mockResolvedValue({items: [{id: 'u', turn_id: interrupted.id,
    role: 'user', content: 'hello', partial: false, dataset_ids: []}]});
  vi.spyOn(api, 'turn').mockResolvedValue(interrupted);
  const resume = vi.spyOn(api, 'resumeTurn').mockRejectedValueOnce(new ApiError('OUTCOME_UNKNOWN', 409))
    .mockResolvedValue({...interrupted, status: 'QUEUED', resumable: false});
  render(<Harness api={api} />);
  const button = await screen.findByRole('button', {name: '继续中断的回答'});
  fireEvent.click(button);
  await screen.findByRole('alert');
  await waitFor(() => expect(button).not.toBeDisabled());
  fireEvent.click(button);
  await waitFor(() => expect(resume).toHaveBeenCalledTimes(2));
  expect(resume.mock.calls[0]).toEqual(resume.mock.calls[1]);
  expect(resume.mock.calls[0]).toEqual([interrupted.id, 4, expect.any(String)]);
  expect(api.submitTurn).not.toHaveBeenCalled();
});
