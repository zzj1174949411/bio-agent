import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { GeoSourceCard } from "./GeoSourceCard";

const candidates = [
  { id: "raw", file_name: "counts.tsv.gz", data_kind: "RAW_COUNTS" as const, size_bytes: 1200, evidence: ["integer count matrix"], compression: "GZIP" as const },
  { id: "tpm", file_name: "TPM.tsv", data_kind: "NORMALIZED" as const, size_bytes: null, evidence: ["提交者注明 TPM"], compression: "NONE" as const },
  { id: "unknown", file_name: "matrix.txt", data_kind: "UNKNOWN" as const, size_bytes: null, evidence: ["类型未声明"], compression: "NONE" as const },
];

describe("GeoSourceCard", () => {
  it("allows downloading normalized data before method selection", () => {
    const onConfirm = vi.fn();
    render(<GeoSourceCard candidates={candidates} onConfirm={onConfirm} />);
    fireEvent.click(screen.getByRole("button", { name: "下载 TPM.tsv" }));
    expect(onConfirm).toHaveBeenCalledWith("tpm", false);
  });

  it("allows downloading unknown formats without declaring a method input", () => {
    const onConfirm = vi.fn();
    render(<GeoSourceCard candidates={candidates} onConfirm={onConfirm} />);
    const download = screen.getByRole("button", { name: "下载 matrix.txt" });
    expect(download).toBeEnabled();
    fireEvent.click(download);
    expect(onConfirm).toHaveBeenCalledWith("unknown", false);
  });

  it("shows source evidence, limits, and an unknown size without inventing a size", () => {
    render(<GeoSourceCard accession="GSE123" title="study" organisms={["Homo sapiens"]} platforms={["GPL1"]} officialUrl="https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE123" maxBytes={5000} candidates={candidates} onConfirm={vi.fn()} />);
    expect(screen.getByText("GSE123")).toBeInTheDocument();
    expect(screen.getAllByText(/大小未知/)).not.toHaveLength(0);
    expect(screen.getByText(/上限 5,000 B/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "查看官方记录" })).toHaveAttribute("href", expect.stringContaining("GSE123"));
  });

  it("explains when discovery found no files", () => {
    render(<GeoSourceCard candidates={[]} onConfirm={vi.fn()} />);
    expect(screen.getByText("目录未列出可获取的文件。")).toBeInTheDocument();
  });
});
