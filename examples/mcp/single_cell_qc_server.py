"""Run an explicitly configured, read-only single-cell counts QC tool over stdio."""

import argparse
from pathlib import Path

from mcp.server import MCPServer

from bioagent.tools.single_cell_qc import QCError, summarize_counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--counts-dir", type=Path, required=True)
    root = parser.parse_args().counts_dir.resolve(strict=True)
    server = MCPServer("bioagent-single-cell-qc", version="1.0.0")

    @server.tool(
        name="single_cell_counts_qc",
        description=(
            "Compute QC on the user-configured 10x Gene Expression raw count matrix. "
            "Returns aggregate counts, detected features and MT-prefix metrics; no clustering."
        ),
        structured_output=True,
    )
    def qc() -> dict[str, object]:
        try:
            return summarize_counts(root)
        except QCError as error:
            return {"status": "failed", "error_code": str(error)}

    server.run("stdio")


if __name__ == "__main__":
    main()
