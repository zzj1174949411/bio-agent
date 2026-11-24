"""Model-layer request controls; full cross-route budgeting is Task80.8."""

from typing import Any

from bioagent.workbench.models import TurnModelSnapshot


def output_options(
    snapshot: TurnModelSnapshot, reserve: int, *, native: bool = False,
) -> dict[str, Any]:
    if snapshot.provider == "ollama":
        return {"options": {"num_predict": reserve}}
    if native and snapshot.provider == "deepseek":
        return {"extra_body": {"max_tokens": reserve, "thinking": {
            "type": "disabled" if snapshot.thinking == "disabled" else "enabled"}}}
    return {"max_tokens": reserve}
