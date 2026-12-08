"""Fixed operation names and bounded, non-executable R progress events."""

import json
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator

from bioagent.domain.progress import ProgressStep, TaskProgress

_TITLES = {
    "check_inputs": "核验获批输入与执行环境", "load": "读取输入数据与依赖",
    "qc": "校验样本与输入数据", "normalize": "过滤与标准化",
    "fit": "拟合统计模型并计算差异", "batch": "执行批次效应校正",
    "pca": "高变特征选择与 PCA 降维", "neighbors": "构建邻居图并聚类",
    "umap": "计算 UMAP 坐标", "markers": "计算聚类标记基因",
    "annotations": "计算候选签名注释", "cluster": "计算空间表达域",
    "pathways": "计算通路富集与多重检验校正",
    "export": "导出结果表与图像", "environment": "保存分析摘要与软件版本",
    "publish": "核验产物并生成报告",
    "spatial_gene": "计算基因空间表达与 Moran’s I",
    "figure1": "Figure 1 低表达过滤与密度图",
    "figure2": "Figure 2 TMM 标准化前后对照",
    "figure3": "Figure 3 样本与测序批次 MDS",
    "figure4": "Figure 4 voom 拟合与方差诊断",
    "figure5": "Figure 5 差异检验与基因交集",
    "figure6": "Figure 6 MD 与 Clu 表达图",
    "figure7": "Figure 7 差异基因热图",
    "figure8": "Figure 8 CAMERA 检验与条码图",
}
_OPERATIONS = {
    "edger": ("qc", "normalize", "fit", "export"),
    "limma-voom": ("qc", "normalize", "fit", "export"),
    "batch": ("qc", "normalize", "batch", "export"),
    "pathway": ("qc", "pathways", "export"),
    "scrna": ("qc", "normalize", "pca", "neighbors", "umap", "markers", "export"),
    "spatial": ("qc", "normalize", "pca", "cluster", "export"),
    "proteomics": ("qc", "normalize", "fit", "export"),
    "genome": ("qc", "export"),
    "paper": ("qc", *tuple(f"figure{i}" for i in range(1, 9)), "export"),
}


class _Event(BaseModel):
    model_config = ConfigDict(extra="forbid")
    step: str = Field(pattern=r"^[a-z][a-z0-9_]{0,47}$")
    at: datetime

    @field_validator("at")
    @classmethod
    def timezone_required(cls, value: datetime) -> datetime:
        if value.utcoffset() is None:
            raise ValueError("TIMEZONE_REQUIRED")
        return value


def research_steps(
    kind: str, *, with_gene_sets: bool = False, with_spatial_gene: bool = False,
) -> tuple[ProgressStep, ...]:
    operations = list(_OPERATIONS[kind])
    if with_gene_sets and kind in {"edger", "limma-voom"}:
        operations.append("pathways")
    if with_gene_sets and kind == "scrna":
        operations.insert(operations.index("export"), "annotations")
    if with_spatial_gene and kind == "spatial":
        operations.append("spatial_gene")
    ids = ["check_inputs", "load", *operations, "environment", "publish"]
    steps = tuple(ProgressStep(id=identity, title=_TITLES[identity]) for identity in ids)
    if kind == "genome":
        steps = tuple(
            step.model_copy(update={"title": "校验 VCF 并逐位点质控"})
            if step.id == "qc" else step for step in steps
        )
    return steps


def record_progress(directory: Path, step: str) -> None:
    event = _Event(step=step, at=datetime.now(UTC))
    with (directory / "progress.jsonl").open("a", encoding="utf-8") as output:
        output.write(event.model_dump_json() + "\n")


def load_progress(
    directory: Path, kind: str, status: str, *, with_gene_sets: bool = False,
    with_spatial_gene: bool = False, finished_at: datetime | None = None,
) -> TaskProgress | None:
    path = directory / "progress.jsonl"
    try:
        if path.is_symlink():
            return None
        with path.open("rb") as stream:
            data = stream.read(65537)
        if len(data) > 65536:
            return None
        lines = data[:data.rfind(b"\n") + 1].splitlines()
        planned = research_steps(
            kind, with_gene_sets=with_gene_sets, with_spatial_gene=with_spatial_gene,
        )
        if not lines or len(lines) > len(planned):
            return None
        events = [_Event.model_validate(json.loads(line)) for line in lines]
        if [event.step for event in events] != [step.id for step in planned[:len(events)]]:
            return None
        if any(a.at > b.at for a, b in zip(events, events[1:], strict=False)):
            return None
        if status == "COMPLETED" and len(events) != len(planned):
            return None
    except (OSError, ValueError, KeyError):
        return None
    steps = []
    for index, step in enumerate(planned):
        if index >= len(events):
            steps.append(step)
            continue
        next_event = events[index + 1] if index + 1 < len(events) else None
        state = "COMPLETED" if next_event is not None or status == "COMPLETED" else {
            "FAILED": "FAILED", "INTERRUPTED": "INTERRUPTED",
        }.get(status, "RUNNING")
        steps.append(step.model_copy(update={
            "state": state, "started_at": events[index].at,
            "finished_at": next_event.at if next_event else finished_at,
        }))
    return TaskProgress(steps=tuple(steps), updated_at=finished_at or events[-1].at)
