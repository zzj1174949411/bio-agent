"""Construction-time planning dependencies shared by the chat driver and turn runner."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bioagent.services.analysis import AnalysisService
    from bioagent.services.research import ResearchService
    from bioagent.workbench.knowledge import WorkbenchKnowledge
    from bioagent.workflows.planner import WorkflowPlanner


@dataclass(frozen=True)
class PlanningServices:
    analysis: AnalysisService | None = None
    research: ResearchService | None = None
    knowledge: WorkbenchKnowledge | None = None
    workflow_planner: WorkflowPlanner | None = None
