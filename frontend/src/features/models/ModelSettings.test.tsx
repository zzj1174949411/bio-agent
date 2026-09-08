import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ModelSettings } from "./ModelSettings";

describe("ModelSettings", () => { it("clears the credential input after saving", () => { const onSave=vi.fn(); render(<ModelSettings onSave={onSave}/>); const input=screen.getByLabelText("API Key"); fireEvent.change(input,{target:{value:"virtual-key"}}); fireEvent.click(screen.getByRole("button",{name:"保存模型"})); expect(onSave).toHaveBeenCalledWith(expect.objectContaining({apiKey:"virtual-key"})); expect(input).toHaveValue(""); expect(localStorage.getItem("api_key")).toBeNull(); }); });
