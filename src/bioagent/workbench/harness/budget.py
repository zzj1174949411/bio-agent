"""Model-layer request controls and persisted no-progress fingerprints."""

import json
from dataclasses import dataclass
from hashlib import sha256
from typing import Any

from bioagent.workbench.models import TurnModelSnapshot


class HarnessLimitError(ValueError):
    pass


@dataclass
class ProgressGuard:
    limit: int = 3
    fingerprint: str = ""
    count: int = 0

    def observe(self, *, tool: str, arguments_json: str, revision: str) -> None:
        fingerprint = sha256(json.dumps([tool, json.loads(arguments_json), revision],
            sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        self.count = self.count + 1 if fingerprint == self.fingerprint else 1
        self.fingerprint = fingerprint
        if self.count >= self.limit:
            raise HarnessLimitError("NO_PROGRESS")


def output_options(
    snapshot: TurnModelSnapshot, reserve: int, *, native: bool = False,
) -> dict[str, Any]:
    if snapshot.provider == "ollama":
        return {"options": {"num_predict": reserve}}
    if native and snapshot.provider == "deepseek":
        return {"extra_body": {"max_tokens": reserve, "thinking": {
            "type": "disabled" if snapshot.thinking == "disabled" else "enabled"}}}
    return {"max_tokens": reserve}
