from __future__ import annotations

import json
import os
from pathlib import Path
from typing import cast
from uuid import uuid4

from pydantic import JsonValue

from bioagent.domain.runs import RunStatus
from bioagent.workflow.state import ensure_json_safe, validate_run_id


class RunRepository:
    """Atomically persist the small API-facing run index outside checkpoints."""

    def __init__(self, runs_dir: Path) -> None:
        self._runs_dir = runs_dir.resolve()

    def write(self, run_id: str, state: dict[str, JsonValue]) -> Path:
        run_dir = self._run_dir(run_id)
        self._validate_state(run_id, state)
        run_dir.mkdir(parents=True, exist_ok=True)
        target = run_dir / "run.json"
        temporary = run_dir / f".run-{uuid4().hex}.tmp"
        payload = json.dumps(state, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        try:
            with temporary.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(payload + "\n")
                stream.flush()
                os.fsync(stream.fileno())
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
        return target

    def read(self, run_id: str) -> dict[str, JsonValue]:
        target = self._run_dir(run_id) / "run.json"
        payload = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("run index must contain a JSON object")
        state = cast(dict[str, JsonValue], payload)
        self._validate_state(run_id, state)
        return state

    def exists(self, run_id: str) -> bool:
        return (self._run_dir(run_id) / "run.json").is_file()

    def _run_dir(self, run_id: str) -> Path:
        validate_run_id(run_id)
        run_dir = (self._runs_dir / run_id).resolve()
        if self._runs_dir not in run_dir.parents:
            raise ValueError("invalid run path")
        return run_dir

    @staticmethod
    def _validate_state(run_id: str, state: dict[str, JsonValue]) -> None:
        ensure_json_safe(state)
        if state.get("run_id") != run_id:
            raise ValueError("run index run_id does not match target run")
        try:
            RunStatus(str(state.get("status")))
        except ValueError as error:
            raise ValueError("run index has invalid status") from error
