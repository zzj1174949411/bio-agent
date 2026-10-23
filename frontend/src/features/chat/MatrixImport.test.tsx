import { act, fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { ApiClient } from "../../api/client";
import { MatrixImport } from "./MatrixImport";

test("replacing a matrix clears old mappings and unmount discards late confirmation", async () => {
  const api = new ApiClient(); const confirmed = vi.fn();
  vi.spyOn(api, "matrixLatest").mockResolvedValue(null);
  vi.spyOn(api, "matrixUpload").mockResolvedValue({ id:"x",revision:1,status:"DRAFT",sha256:"hash",headers:["gene","A","B","C","D"],row_count:1,preview:[["g","1","2","3","4"]] });
  const { unmount } = render(<MatrixImport api={api} chat="a" profile="p" onConfirmed={confirmed} />);
  const choose = () => fireEvent.change(screen.getByLabelText("单表达矩阵文件"), { target: { files: [new File(["a"],"m.csv")] } });
  await act(async () => { choose(); }); fireEvent.change(screen.getByLabelText("分组 A"), {target:{value:"old"}});
  await act(async () => { choose(); }); expect(screen.getByLabelText("分组 A")).toHaveValue("");
  fireEvent.change(screen.getByLabelText("数据类型"), {target:{value:"RAW_COUNTS"}}); fireEvent.change(screen.getByLabelText("矩阵来源"),{target:{value:"synthetic"}}); fireEvent.change(screen.getByLabelText("矩阵研究目标"),{target:{value:"test"}});
  let finish!: (value: never) => void; vi.spyOn(api,"matrixConfirm").mockImplementation(() => new Promise((resolve) => {finish=resolve;}));
  fireEvent.click(screen.getByRole("button",{name:"确认分组并生成待审批方案"})); expect(screen.getByLabelText("实验组")).toBeDisabled();
  unmount(); await act(async () => { finish({id:"x",status:"CONFIRMED"} as never); }); expect(confirmed).not.toHaveBeenCalled();
});
