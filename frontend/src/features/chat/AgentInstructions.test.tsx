import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { AgentInstructions } from "./AgentInstructions";

test("saves an instruction revision and keeps failed edits", async () => {
  const save = vi.fn().mockRejectedValueOnce(new Error("conflict")).mockResolvedValue(undefined);
  render(<AgentInstructions value="旧指令" revision={2} onSave={save} />);
  fireEvent.click(screen.getByText("Agent 指令", { selector: "summary" }));
  fireEvent.change(screen.getByLabelText("Agent 指令"), { target: { value: "中文回答" } });
  fireEvent.click(screen.getByRole("button", { name: "保存指令" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("保存失败");
  expect(screen.getByLabelText("Agent 指令")).toHaveValue("中文回答");
  fireEvent.click(screen.getByRole("button", { name: "保存指令" }));
  expect(save).toHaveBeenLastCalledWith("中文回答", 2);
});

test("limits UTF-8 bytes and can clear instructions", () => {
  render(<AgentInstructions value="旧指令" revision={0} onSave={vi.fn()} />);
  fireEvent.click(screen.getByText("Agent 指令", { selector: "summary" }));
  fireEvent.change(screen.getByLabelText("Agent 指令"), { target: { value: "中".repeat(3000) } });
  expect(screen.getByRole("button", { name: "保存指令" })).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "清除指令" }));
  expect(screen.getByLabelText("Agent 指令")).toHaveValue("");
  expect(screen.getByText(/下轮生效/)).toBeVisible();
});
