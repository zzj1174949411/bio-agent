"""Independent compute worker process consuming jobs from Redis and producing SHA-256 outputs."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import signal
import socket
import sys
from pathlib import Path
from typing import Any

from bioagent.auth.store import AuthStore
from bioagent.compute.queue import ComputeQueueBackend, RedisComputeQueue
from bioagent.compute.store import ComputeJobRecord, ComputeJobStatus, ComputeStore
from bioagent.config import Settings
from bioagent.tools.aidd_eval import (
    audit_md_mmpbsa,
    audit_md_mmpbsa_demo,
    run_aidd_split_eval,
    run_aidd_split_eval_demo,
)
from bioagent.tools.aidd_qc import (
    DEMO_ABL1_CANDIDATES_CSV,
    DEMO_ABL1_TRAINING_CSV,
    run_aidd_audit,
)
from bioagent.tools.structure_3d import load_demo_1iep_pocket, parse_pdb_pocket

LOGGER = logging.getLogger("bioagent.compute.worker")
SUPPORTED_JOB_TYPES = frozenset(
    {
        "aidd_molecule_audit",
        "aidd_split_eval",
        "aidd_md_audit",
        "aidd_pocket_parse",
    }
)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_manifest(output_dir: Path, job: ComputeJobRecord) -> None:
    artifacts: dict[str, str] = {}
    for entry in sorted(output_dir.iterdir()):
        if entry.is_file() and entry.name != "manifest.json":
            artifacts[entry.name] = _sha256_file(entry)
    manifest = {
        "job_id": job.job_id,
        "job_type": job.job_type,
        "owner_user_id": job.owner_user_id,
        "artifacts": artifacts,
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


class ComputeWorker:
    """Single-concurrency deterministic worker executing queued Bio-Agent compute jobs."""

    def __init__(
        self,
        *,
        store: ComputeStore,
        queue: ComputeQueueBackend,
        auth_store: AuthStore | None = None,
        worker_id: str | None = None,
    ) -> None:
        self._store = store
        self._queue = queue
        self._auth_store = auth_store
        self._worker_id = worker_id or f"worker-{socket.gethostname()}-{os.getpid()}"
        self._stopping = False

    def stop(self) -> None:
        self._stopping = True

    def run_once(self, *, timeout_seconds: float = 1.0) -> str | None:
        job_id = self._queue.dequeue(timeout_seconds=timeout_seconds)
        if not job_id:
            return None
        self.process_job(job_id)
        return job_id

    def run_forever(self, *, poll_timeout_seconds: float = 2.0) -> None:
        self._queue.ping()
        LOGGER.info("ComputeWorker %s connected and waiting for jobs.", self._worker_id)
        while not self._stopping:
            self.run_once(timeout_seconds=poll_timeout_seconds)

    def process_job(self, job_id: str) -> ComputeJobRecord | None:
        job = self._store.get_job(job_id)
        if job is None:
            LOGGER.warning("Ignoring unknown job_id=%s", job_id)
            return None
        if job.status is ComputeJobStatus.CANCELLED or job.cancel_requested:
            return self._store.mark_cancelled(job_id)

        claimed = self._store.mark_running(job_id, self._worker_id)
        if claimed is None:
            return self._store.get_job(job_id)

        try:
            result = self._execute_job(claimed)
            refreshed = self._store.get_job(job_id)
            if refreshed is not None and refreshed.cancel_requested:
                final = self._store.mark_cancelled(job_id)
                self._audit(final, "job_cancelled", "ok", {})
                return final
            output_dir = Path(claimed.output_dir)
            if not (output_dir / "manifest.json").is_file():
                _write_manifest(output_dir, claimed)
            final = self._store.mark_completed(job_id, result)
            self._audit(final, "job_completed", "ok", {"worker_id": self._worker_id})
            return final
        except Exception as exc:
            final = self._store.mark_failed(job_id, type(exc).__name__, str(exc))
            self._audit(
                final,
                "job_failed",
                "error",
                {"worker_id": self._worker_id, "error_code": type(exc).__name__},
            )
            return final

    def _execute_job(self, job: ComputeJobRecord) -> dict[str, Any]:
        input_dir = Path(job.input_dir)
        output_dir = Path(job.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        params = job.params
        self._store.touch_heartbeat(job.job_id, self._worker_id)

        if job.job_type == "aidd_molecule_audit":
            cand_path = input_dir / "candidates.csv"
            train_path = input_dir / "training.csv"
            if not cand_path.is_file() and params.get("use_demo"):
                cand_path.write_text(DEMO_ABL1_CANDIDATES_CSV, encoding="utf-8")
                train_path.write_text(DEMO_ABL1_TRAINING_CSV, encoding="utf-8")
            summary = run_aidd_audit(
                cand_path,
                training_path=train_path if train_path.is_file() else None,
                output_dir=output_dir,
                in_domain_threshold=float(params.get("in_domain_threshold", 0.40)),
                borderline_threshold=float(params.get("borderline_threshold", 0.30)),
                max_redock_rmsd=float(params.get("max_redock_rmsd", 2.0)),
                max_arch_disagreement=float(params.get("max_arch_disagreement", 0.40)),
            )
            return {
                "chemistry_backend": summary["chemistry_backend"],
                "counts": summary["counts"],
                "row_count": len(summary["rows"]),
            }

        if job.job_type == "aidd_split_eval":
            oof_path = input_dir / "oof_predictions.csv"
            if oof_path.is_file():
                result = run_aidd_split_eval(oof_path, output_dir=output_dir)
            else:
                result = run_aidd_split_eval_demo(output_dir=output_dir)
            return {
                "evidence_mode": result.get("evidence_mode"),
                "architecture_inversion": result.get("architecture_inversion"),
            }

        if job.job_type == "aidd_md_audit":
            md_path = input_dir / "md_summary.csv"
            if md_path.is_file():
                result = audit_md_mmpbsa(md_path, output_dir=output_dir)
            else:
                result = audit_md_mmpbsa_demo(output_dir=output_dir)
            return {
                "evidence_mode": result.get("evidence_mode"),
                "system_count": len(result.get("systems", [])),
            }

        if job.job_type == "aidd_pocket_parse":
            pdb_path = input_dir / "complex.pdb"
            if pdb_path.is_file():
                pocket = parse_pdb_pocket(pdb_path.read_text(encoding="utf-8"))
            else:
                pocket = load_demo_1iep_pocket()
            (output_dir / "pocket_3d.json").write_text(
                json.dumps(pocket, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            _write_manifest(output_dir, job)
            return {
                "pdb_id": pocket.get("pdb_id"),
                "ligand_resname": pocket.get("ligand_resname"),
                "interaction_count": len(pocket.get("interactions", [])),
            }

        raise ValueError(f"UNSUPPORTED_JOB_TYPE:{job.job_type}")

    def _audit(
        self,
        job: ComputeJobRecord,
        action: str,
        status: str,
        detail: dict[str, Any],
    ) -> None:
        if self._auth_store is None:
            return
        self._auth_store.record_audit(
            actor_user_id=job.owner_user_id,
            actor_username=job.owner_username,
            actor_role="worker",
            action=action,
            resource_type="compute_job",
            resource_id=job.job_id,
            status=status,
            detail=detail,
        )


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    settings = Settings()
    if settings.deploy_mode != "server" or not settings.redis_url:
        LOGGER.error(
            "bioagent.compute.worker requires BIOAGENT_DEPLOY_MODE=server and BIOAGENT_REDIS_URL."
        )
        return 2
    store = ComputeStore(settings.data_dir / "compute_jobs.sqlite", settings.runs_dir / "compute")
    auth_store = AuthStore(settings.data_dir / "auth.sqlite")
    queue = RedisComputeQueue(settings.redis_url)
    worker = ComputeWorker(store=store, queue=queue, auth_store=auth_store)

    def _handle_signal(_signum: int, _frame: object) -> None:
        LOGGER.info("Shutdown signal received; stopping compute worker after current job.")
        worker.stop()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)
    worker.run_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
