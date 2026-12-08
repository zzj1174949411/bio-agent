"""Bounded content detection and deterministic advice before choosing an analysis."""

import csv
import gzip
import math
import re
import zlib
from collections import Counter
from io import BytesIO
from pathlib import Path

from bioagent.services.datasets import DatasetImportError

_INSPECTION_BYTES = 128 * 1024


def _column_prefix_counts(sample_headers: list[str]) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for col in sample_headers:
        token = col.split(" ")[0].strip()
        match = re.match(r"^([A-Za-z]+)", token)
        if match:
            counts[match.group(1).upper()] += 1
    return {k: v for k, v in counts.items() if v >= 2}


def inspect_download(path: Path) -> dict[str, object]:
    """Read a bounded prefix of a downloaded file, without extracting archives."""
    try:
        with path.open("rb") as stream:
            compressed = stream.read(2) == b"\x1f\x8b"
            stream.seek(0)
            if compressed:
                with gzip.GzipFile(fileobj=stream) as decoded:
                    raw = decoded.read(_INSPECTION_BYTES + 1)
            else:
                raw = stream.read(_INSPECTION_BYTES + 1)
    except (EOFError, gzip.BadGzipFile, zlib.error):
        return {"code": "INPUT_INVALID_GZIP", "summary": "无法解压文件前缀。"}
    truncated = len(raw) > _INSPECTION_BYTES
    prefix = raw[:_INSPECTION_BYTES]
    sample = prefix.rsplit(b"\n", 1)[0] if truncated and b"\n" in prefix else prefix
    scope = {
        "bytes_read": len(prefix), "prefix_only": truncated,
        "compression": "gzip" if compressed else None,
    }
    if prefix[257:262] == b"ustar":
        return {**scope, "code": "INPUT_SPECIAL_FORMAT", "summary": "检测到 TAR 归档。"}
    if b"^SERIES = GSE" in prefix and b"!Series_title" in prefix:
        lines = sample.decode("utf-8", errors="replace").splitlines()
        return {
            **scope, "format": "GEO SOFT",
            "summary": "已识别 GEO SOFT 研究和样本元数据。",
            "samples_in_scope": sum(line.startswith("^SAMPLE = GSM") for line in lines),
            "series_title": next(
                (line.partition(" = ")[2][:512] for line in lines
                 if line.startswith("!Series_title = ")), None,
            ),
            "recommendations": ["可核对实验设计与样本标签。表达矩阵需另行获取和检查。"],
        }
    try:
        content, delimiter = table_content(sample, _INSPECTION_BYTES)
        rows = list(csv.reader(content.decode().splitlines(), delimiter=delimiter, strict=True))
        if len(rows) < 2 or any(len(row) != len(rows[0]) for row in rows):
            raise DatasetImportError("MATRIX_RAGGED_OR_EMPTY")
    except (DatasetImportError, csv.Error) as error:
        code = error.code if isinstance(error, DatasetImportError) else "MATRIX_INVALID_CSV"
        return {**scope, **unreadable_advice(sample, code)}
    sample_headers = [cell[:80] for cell in rows[0][1:201]]
    return {
        **scope, **inspection_advice(rows),
        "summary": (
            f"已检查{'文件前缀的' if truncated else ''} {len(rows) - 1} 行、{len(rows[0])} 列。"
        ),
        "headers": [cell[:160] for cell in rows[0][:12]],
        "all_sample_headers": sample_headers,
        "column_prefix_counts": _column_prefix_counts(sample_headers),
        "preview": [[cell[:160] for cell in row[:12]] for row in rows[1:4]],
    }


def table_content(raw: bytes, max_bytes: int) -> tuple[bytes, str]:
    if raw.startswith(b"\x1f\x8b"):
        try:
            with gzip.GzipFile(fileobj=BytesIO(raw)) as stream:
                raw = stream.read(max_bytes + 1)
        except (OSError, EOFError, zlib.error):
            raise DatasetImportError("INPUT_INVALID_GZIP") from None
    if len(raw) > max_bytes:
        raise DatasetImportError("UPLOAD_TOO_LARGE")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeError:
        raise DatasetImportError("INPUT_BINARY") from None
    if "\x00" in text or text.startswith(
        ("%PDF-", "PK\x03\x04", "%%MatrixMarket", "##fileformat=VCF")
    ):
        raise DatasetImportError("INPUT_SPECIAL_FORMAT")
    try:
        sample = text[:65536]
        if len(text) > len(sample) and "\n" in sample:
            sample = sample.rsplit("\n", 1)[0]
        delimiter = csv.Sniffer().sniff(sample, delimiters=",\t;|").delimiter
    except csv.Error:
        raise DatasetImportError("INPUT_UNRECOGNIZED_TABLE") from None
    return text.encode("utf-8"), delimiter


def inspection_advice(rows: list[list[str]]) -> dict[str, object]:
    headers, values = rows[0], rows[1:]
    fractional = negative = missing = nonnumeric = 0
    for row in values:
        for cell in row[1:]:
            if not cell.strip():
                missing += 1
                continue
            try:
                number = float(cell)
            except ValueError:
                nonnumeric += 1
                continue
            if not math.isfinite(number):
                missing += 1
                continue
            fractional += int(not number.is_integer())
            negative += int(number < 0)
    recommendations = [
        "已按内容识别表格，保留原表头。先结合研究目标确认每列含义、数据来源与样本分组。",
        "请说明希望比较、探索或解释的问题；根据数据类型选择分析流程。",
    ]
    if fractional:
        recommendations.append(
            "数值区有小数，请核实是 TPM、FPKM、归一化表达还是其他测量，再评估适用方法。"
        )
    if negative:
        recommendations.append("数值区有负值，请核实是否经过对数、中心化或批次处理。")
    if missing or nonnumeric:
        recommendations.append("存在空值、非有限值或文本列，请区分注释列与测量列，并检查缺失机制。")
    if not fractional and not negative and not missing and not nonnumeric:
        recommendations.append("数值区呈非负整数；是否为原始计数仍需来源与处理历史证明。")
    if len(set(headers)) != len(headers):
        recommendations.append("表头有重复名称，需要映射到唯一标识后再执行分析。")
    return {
        "summary": (
            f"已识别表格，共 {len(values)} 行、{len(headers)} 列。"
            "数值检查暂按首列为标识，其余列为测量。"
        ),
        "fractional_values": fractional,
        "negative_values": negative,
        "missing_values": missing,
        "nonnumeric_values": nonnumeric,
        "recommendations": recommendations,
    }


def unreadable_advice(raw: bytes, code: str) -> dict[str, object]:
    if raw.startswith(b"\x1f\x8b") and code != "INPUT_INVALID_GZIP":
        with gzip.GzipFile(fileobj=BytesIO(raw)) as stream:
            raw = stream.read(16384)
    summary = "文件已接收，当前内容未解析为规则文本表格。"
    advice = "请提供文件来源、生成软件及研究目标，据此确定读取方式和适用分析。"
    if raw.startswith(b"%PDF-"):
        summary = "检测到 PDF 文档。"
        advice = "可将论文加入知识库，提取研究方法与数据来源后讨论分析方案。"
    elif raw.startswith(b"PK\x03\x04"):
        summary = "检测到 ZIP 容器，可能是工作簿或压缩包。"
        advice = "请说明容器内的数据类型或工作表用途，以确定需要读取的内容。"
    elif raw.startswith(b"%%MatrixMarket"):
        summary = "检测到 Matrix Market 稀疏矩阵。"
        advice = "单细胞或空间分析可在分析流程中配合 features、barcodes 及相应位置资料使用。"
    elif raw.startswith(b"##fileformat=VCF"):
        summary = "检测到 VCF 变异文件。"
        advice = "可使用分析流程中的 VCF 质控，先核实参考基因组与过滤状态。"
    result: dict[str, object] = {
        "summary": summary,
        "code": code,
        "recommendations": [advice],
    }
    if code == "INPUT_UNRECOGNIZED_TABLE":
        text = raw.decode("utf-8-sig", errors="replace")
        result["text_preview"] = text[:4096]
        result["preview_truncated"] = len(text) > 4096 or len(raw) == 16384
    return result
