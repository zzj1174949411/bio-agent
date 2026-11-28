"""Narrow, trusted download commands, separate from model interpretation."""

import re
from pathlib import Path

from bioagent.workbench.models import Message

_ACCESSION = re.compile(r"(?<![A-Za-z0-9_])GSE[1-9][0-9]*(?![A-Za-z0-9])", re.I)
_FILENAME = re.compile(
    r"(?<![A-Za-z0-9_.-])([A-Za-z0-9][A-Za-z0-9_.-]*\."
    r"(?:csv|tsv|txt|tab|vcf|bed|bam|cram|soft|mtx|h5ad|h5|rds|xlsx|zip|tar|fastq|fq)"
    r"(?:\.gz)?)(?![A-Za-z0-9_.-])", re.I,
)


def accessions(text: str) -> set[str]:
    return {value.upper() for value in _ACCESSION.findall(text)}


def requested_filenames(text: str) -> set[str]:
    request = re.split(r"下载到|保存到|存到|放到|save\s+to|download\s+to", text,
                       maxsplit=1, flags=re.I)[0]
    return set(_FILENAME.findall(request))


def is_download_command(text: str) -> bool:
    """Recognize an imperative, not questions about download or quoted instructions."""
    if re.match(r"\s*(?:我给|当我|如果|假如|以后|用户说|用户要求|这个功能|你应该)", text):
        return False
    if re.search(r"不(?:要|用|必|需要|能)?下载|别下载|暂不下载|"
                 r"\b(?:don't|do not|without)\s+(?:download|fetch)\b", text, re.I):
        return False
    if re.match(r"\s*(?:请)?(?:为什么|为何|怎么|如何|能否|是否|解释|介绍|讨论|"
                r"why\b|how\b|explain\b)", text, re.I):
        return False
    first_clause = re.split(r"[,，;；]|(?:然后|并|再)", text, maxsplit=1)[0]
    if re.search(r"什么意思|是什么意思|(?:步骤|方法).*(?:什么|哪些|吗|[?？])", first_clause):
        return False
    return bool(re.search(
        r"^\s*(?:GSE[1-9][0-9]*\s*[,，:：]?\s*)?"
        r"(?:请|帮我|替我|我要|我需要|麻烦(?:你)?)?\s*(?:下载|获取)|"
        r"(?:请|帮我|替我|你把|把).{0,60}?下载|(?:并|然后|再|直接)\s*下载|"
        r"^\s*(?:GSE[1-9][0-9]*\s+)?(?:(?:please|can you)\s+)?(?:download|fetch)\b",
        text, re.I,
    ))


def selected_accession(messages: tuple[Message, ...], current: Message) -> str | None:
    """Only a user's explicit latest selection can override the selected source."""
    current_ids = accessions(current.content)
    if current_ids:
        return next(iter(current_ids)) if len(current_ids) == 1 else None
    for message in sorted(messages, key=lambda row: row.created_at, reverse=True):
        if message.role != "user" or message.id == current.id or message.context_only:
            continue
        ids = accessions(message.content)
        if not ids:
            continue
        # A subsequent ambiguous or rejected dataset cannot revive an older choice.
        if len(ids) != 1 or re.search(r"不要|别用|不选|不用|放弃", message.content):
            return None
        if is_download_command(message.content) or re.search(
            r"(?:我)?(?:选择|选用|选定|用|使用|选的|选择的|选中)|就这个|"
            r"\b(?:choose|use|selected)\b", message.content, re.I,
        ):
            return next(iter(ids))
        return None
    return None


def destination(text: str, default: Path) -> Path:
    """Read paths from the actual user's text, never an assistant or tool result."""
    match = re.search(
        r"(?:下载到|保存到|存到|放到|save\s+to|download\s+to|\bto\b|到)\s*"
        r"(?:[\"“]([^\"”\r\n]+)[\"”]|`([^`\r\n]+)`|([^，。；;\r\n]+))",
        text, re.I,
    )
    if match is None:
        if re.search(r"(?:指定|目标|保存)(?:的)?(?:目录|文件夹|路径)|保存为", text):
            raise ValueError("DOWNLOAD_DIRECTORY_MUST_BE_ABSOLUTE")
        return default.resolve()
    value = next(group for group in match.groups() if group is not None).strip()
    if value in {"项目目录", "项目地址", "项目默认目录", "默认目录", "项目", "project", "default"}:
        return default.resolve()
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise ValueError("DOWNLOAD_DIRECTORY_MUST_BE_ABSOLUTE")
    return path.absolute()


def choose_candidates(source: dict[str, object], text: str) -> list[dict[str, object]]:
    payload = source.get("source")
    values = payload.get("candidates", []) if isinstance(payload, dict) else []
    rows = [row for row in values if isinstance(row, dict)]
    requested = requested_filenames(text)
    if requested - {str(row.get("file_name")) for row in rows}:
        return []
    named = [row for row in rows if str(row.get("file_name", "")) in text]
    if named:
        return named
    expression = [row for row in rows if row.get("data_kind") in {"RAW_COUNTS", "NORMALIZED"}
                  or re.search(r"counts?|matrix|expression|TPM|FPKM|RPKM",
                               str(row.get("file_name")), re.I)]
    if expression:
        # Prefer the complete set of count matrices; normalized data remain downloadable.
        raw = [row for row in expression if row.get("data_kind") == "RAW_COUNTS"]
        return raw or expression
    return rows if len(rows) == 1 else []
