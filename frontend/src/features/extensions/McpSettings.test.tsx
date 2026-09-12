import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { McpSettings } from "./McpSettings";

it("clears a credential value after saving and requires a saved server before connect", () => {
  const onSave = vi.fn();
  const onConnect = vi.fn();
  render(<McpSettings servers={[]} onSave={onSave} onConnect={onConnect} />);

  const credential = screen.getByLabelText("凭据值");
  expect(screen.getByRole("button", { name: "连接" })).toBeDisabled();
  fireEvent.change(credential, { target: { value: "secret-never-rendered" } });
  fireEvent.click(screen.getByRole("button", { name: "保存 MCP 服务" }));
  expect(onSave).toHaveBeenCalledWith(expect.objectContaining({ credentialValue: "secret-never-rendered" }));
  expect(credential).toHaveValue("");
  expect(document.body.textContent).not.toContain("secret-never-rendered");
});
