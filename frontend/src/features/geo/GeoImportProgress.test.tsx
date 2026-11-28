import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { GeoImportProgress } from "./GeoImportProgress";

test("shows the real saved location while keeping inspection details collapsed", () => {
  render(<GeoImportProgress status="DOWNLOADED" bytesDownloaded={512} totalBytes={512}
    fileName="expression.tsv" fileUrl="/file" savedPath="C:/project/downloads/GSE349075/expression.tsv"
    inspection={{ summary: "已识别为 TPM 表" }} rawSha="abc" />);
  expect(screen.getByText("C:/project/downloads/GSE349075/expression.tsv")).toBeVisible();
  expect(screen.getByText("已识别为 TPM 表")).not.toBeVisible();
  expect(screen.getByRole("link", { name: "保存原文件" })).toBeVisible();
  fireEvent.click(screen.getByText("文件详情", { selector: "summary" }));
  expect(screen.getByText("已识别为 TPM 表")).toBeVisible();
});

test("does not claim the destination was saved when export fails", () => {
  render(<GeoImportProgress status="DOWNLOADED" bytesDownloaded={512} totalBytes={512}
    fileName="expression.tsv" fileUrl="/file" exportErrorCode="DOWNLOAD_EXPORT_FAILED" />);
  expect(screen.getByRole("alert")).toHaveTextContent("已下载，保存到目标目录失败");
  expect(screen.queryByText(/已保存到/)).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: "保存原文件" })).toBeVisible();
});
