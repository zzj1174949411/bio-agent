import { fireEvent, render, screen } from "@testing-library/react";
import { test, expect, vi } from "vitest";
import { ChatTimeline } from "./ChatTimeline";
import type { Message } from "../../api/types";

test("GEO results stay with their originating turn before newer conversation messages", () => {
  const geo = { search: { id: "s", status: "FAILED", query: { text: "old GEO result" }, items: [] }, turnId: "old", source: null, imported: null, onSearchSelect: vi.fn(), onSearchNext: vi.fn(), onSearchCancel: vi.fn(), onSearchRetry: vi.fn(), onConfirm: vi.fn(), onCancel: vi.fn(), onSelection: vi.fn(), onBack: vi.fn(), confirmedUnknown: false };
  const messages: Message[] = [
    { id: "a", role: "assistant", content: "searched GEO", turn_id: "old", partial: false, dataset_ids: [] },
    { id: "b", role: "user", content: "new question", turn_id: "new", partial: false, dataset_ids: [] },
    { id: "c", role: "assistant", content: "new answer", turn_id: "new", partial: false, dataset_ids: [] },
  ];
  render(<ChatTimeline geo={geo as never} messages={messages} />);
  const card = screen.getByRole("region", { name: "GEO 搜索结果" });
  expect(card.compareDocumentPosition(screen.getByText("new question")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(screen.getByText("searched GEO").compareDocumentPosition(card) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});

test("direct GEO source cards also stay with their own turn", () => {
  const geo = { search: null, sourceTurnId: "lookup", source: { id: "source", accession: "GSE12345", status: "AWAITING_SELECTION", source: { candidates: [], samples: [] } }, imported: null, onConfirm: vi.fn(), confirmedUnknown: false };
  render(<ChatTimeline geo={geo as never} messages={[
    { id: "a", role: "assistant", content: "looked up source", turn_id: "lookup", partial: false, dataset_ids: [] },
    { id: "b", role: "assistant", content: "later reply", turn_id: "later", partial: false, dataset_ids: [] },
  ]} />);
  const card = screen.getByRole("region", { name: "GEO 来源候选" });
  expect(screen.getByRole("heading", { name: "GEO 来源" })).not.toBeVisible();
  const toggle = screen.getByText("数据来源 · GSE12345", { selector: "summary" });
  expect(toggle.closest("details")).not.toHaveAttribute("open");
  fireEvent.click(toggle);
  expect(screen.getByRole("heading", { name: "GEO 来源" })).toBeVisible();
  expect(card.compareDocumentPosition(screen.getByText("later reply")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(screen.getByText("looked up source").compareDocumentPosition(card) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});

test("same-turn continuation keeps the search before the follow-up and collapses old results", () => {
  const geo = { search: { id: "s", status: "AWAITING_SELECTION", revision: 1, query: { text: "lung" }, result_count: 1, total: 1, items: [] }, turnId: "shared", source: null, imported: null, onSearchSelect: vi.fn(), onSearchNext: vi.fn(), onSearchCancel: vi.fn(), onSearchRetry: vi.fn(), onConfirm: vi.fn(), onCancel: vi.fn(), onSelection: vi.fn(), onBack: vi.fn(), confirmedUnknown: false };
  const messages: Message[] = [
    { id: "u1", role: "user", content: "search lung", turn_id: "shared", partial: false, dataset_ids: [] },
    { id: "a1", role: "assistant", content: "search returned", turn_id: "shared", partial: false, dataset_ids: [] },
    { id: "u2", role: "user", content: "use GSE123", turn_id: "shared", partial: false, dataset_ids: [] },
    { id: "a2", role: "assistant", content: "latest answer", turn_id: "shared", partial: false, dataset_ids: [] },
  ];
  const { rerender, unmount } = render(<ChatTimeline messages={messages.slice(0, 2)} geo={geo as never} />);
  rerender(<ChatTimeline messages={messages} geo={geo as never} />);
  const card = screen.getByRole("region", { name: "GEO 搜索结果" });
  expect(card.compareDocumentPosition(screen.getByText("use GSE123")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(card.querySelector("details")).not.toHaveAttribute("open");
  expect(card.compareDocumentPosition(screen.getByText("latest answer")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  unmount();
  render(<ChatTimeline messages={messages} geo={geo as never} />);
  const restored = screen.getByRole("region", { name: "GEO 搜索结果" });
  expect(restored.querySelector("details")).not.toHaveAttribute("open");
  expect(restored.compareDocumentPosition(screen.getByText("latest answer")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});

test("restored downloads stay between the selection message and the inspection reply", () => {
  const messages: Message[] = [
    { id: "u1", role: "user", content: "搜索数据", turn_id: "shared", partial: false, dataset_ids: [] },
    { id: "a1", role: "assistant", content: "找到一项", turn_id: "shared", partial: false, dataset_ids: [] },
    { id: "u2", role: "user", content: "选第一个", turn_id: "shared", partial: false, dataset_ids: [] },
    { id: "a2", role: "assistant", content: "报告文件类型", turn_id: "shared", partial: false, dataset_ids: [] },
  ];
  const geo = {
    source: { id: "source", accession: "GSE12345", status: "AWAITING_SELECTION", source: { candidates: [], samples: [] } },
    sourceTurnId: "shared", imported: null, onConfirm: vi.fn(), confirmedUnknown: false,
    downloads: [{ id: "file", source_id: "source", status: "DOWNLOADED", user_message_id: "u2",
      bytes_downloaded: 512, inspection: { summary: "文件已识别为 TPM 表" } }],
  };
  render(<ChatTimeline messages={messages} geo={geo as never} />);
  const inspection = screen.getByText("文件已识别为 TPM 表");
  expect(screen.getByText("选第一个").compareDocumentPosition(inspection) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(inspection.compareDocumentPosition(screen.getByText("报告文件类型")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});
