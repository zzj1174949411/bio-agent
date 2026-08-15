import pytest

from bioagent.config import Settings
from bioagent.domain.qc import QCIssue, QCReport, QCStatus
from bioagent.domain.runs import RunStatus, ensure_transition


def test_running_requires_queued_state() -> None:
    ensure_transition(RunStatus.QUEUED, RunStatus.RUNNING)
    with pytest.raises(ValueError, match="invalid run transition"):
        ensure_transition(RunStatus.DRAFT, RunStatus.RUNNING)


def test_qc_report_records_structured_evidence() -> None:
    issue = QCIssue(
        code="LOW_REPLICATION",
        status=QCStatus.WARN,
        message="one comparison group has two samples",
        evidence={"sample_count": 2},
    )

    report = QCReport(status=QCStatus.WARN, issues=[issue])

    assert report.status == QCStatus.WARN
    assert report.issues[0].evidence == {"sample_count": 2}


def test_settings_have_expected_execution_boundaries() -> None:
    settings = Settings(_env_file=None)

    assert settings.llm_provider == "deepseek"
    assert settings.rscript == "Rscript"
    assert settings.runs_dir.as_posix() == "runs"
