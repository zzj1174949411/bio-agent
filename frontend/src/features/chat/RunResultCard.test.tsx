import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { RunResultCard } from "./RunResultCard";

test("keeps the report accessible and groups figures behind a collapsed list", () => {
  const files = [
    { name: "report.html", media_type: "text/html", url: "/report" },
    { name: "pca.png", media_type: "image/png", url: "/pca" },
    { name: "volcano.png", media_type: "image/png", url: "/volcano" },
  ];
  const { container } = render(<RunResultCard run={{ status: "COMPLETED" }} files={files as never} busy={false} onStop={vi.fn()} />);
  expect(screen.getByRole("link", { name: "下载 report.html" })).toBeVisible();
  expect(screen.getByRole("link", { name: "下载 pca.png" })).not.toBeVisible();
  const summary = screen.getByText("图表（2）", { selector: "summary" });
  expect(summary.closest("details")).not.toHaveAttribute("open");
  expect(container.querySelector("img")).toBeNull();
  fireEvent.click(summary);
  expect(screen.getByRole("link", { name: "下载 pca.png" })).toBeVisible();
});
