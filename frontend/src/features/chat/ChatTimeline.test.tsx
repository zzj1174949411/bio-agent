import { render, screen } from "@testing-library/react";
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
  expect(card.compareDocumentPosition(screen.getByText("later reply")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(screen.getByText("looked up source").compareDocumentPosition(card) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});
