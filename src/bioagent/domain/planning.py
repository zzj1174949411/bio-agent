"""Deterministic metadata and comparison rules shared by planning and execution gates."""

import re
from collections.abc import Mapping
from types import MappingProxyType
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from bioagent.domain.plans import AnalysisPlan

_FACTOR_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]*$")
ObservedLevel = Annotated[
    str, Field(min_length=1, max_length=128, pattern=r"^[^\x00-\x1f\x7f]+$"),
]


class PlanningDatasetSummary(BaseModel):
    """Minimal immutable dataset metadata suitable for the planner."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    dataset_id: str = Field(min_length=36, max_length=36)
    feature_count: int = Field(gt=0)
    sample_count: int = Field(gt=0)
    categorical_levels: Mapping[str, tuple[ObservedLevel, ...]]

    @field_validator("categorical_levels")
    @classmethod
    def categorical_levels_must_be_clean(
        cls, value: Mapping[str, tuple[str, ...]]
    ) -> Mapping[str, tuple[str, ...]]:
        for factor, levels in value.items():
            if not _FACTOR_PATTERN.fullmatch(factor):
                raise ValueError("categorical factor name is invalid")
            if len(levels) != len(set(levels)):
                raise ValueError("categorical levels must be unique")
            if any(level != level.strip() for level in levels):
                raise ValueError("categorical levels must not have surrounding whitespace")
        return MappingProxyType(dict(value))

    @field_serializer("categorical_levels")
    def serialize_categorical_levels(
        self, value: Mapping[str, tuple[str, ...]]
    ) -> dict[str, tuple[str, ...]]:
        return dict(value)


def validate_plan_summary(plan: AnalysisPlan, summary: PlanningDatasetSummary) -> None:
    if plan.dataset_id != summary.dataset_id:
        raise ValueError("plan dataset_id does not match dataset summary")
    factor = plan.comparison.factor
    if factor not in summary.categorical_levels:
        raise ValueError("plan factor is not present in dataset summary")
    observed_levels = summary.categorical_levels[factor]
    if len(observed_levels) != 2 or len(set(observed_levels)) != 2:
        raise ValueError("planning factor must have exactly two observed levels")
    if {plan.comparison.numerator, plan.comparison.denominator} != set(observed_levels):
        raise ValueError("plan comparison levels do not match observed levels")


def extract_explicit_comparison_direction(
    user_goal: str, observed_levels: tuple[str, ...]
) -> tuple[str, str] | None:
    """Return explicit (numerator, denominator) when user_goal states direction unambiguously."""
    if len(observed_levels) != 2 or len(set(observed_levels)) != 2:
        return None
    left, right = observed_levels
    matches: set[tuple[str, str]] = set()
    connectors = (
        r"relative\s+to",
        r"compared\s+to",
        r"over",
        r"相对于",
        r"相对",
    )
    connector_expr = "|".join(connectors)
    for num, den in ((left, right), (right, left)):
        num_esc = re.escape(num)
        den_esc = re.escape(den)
        direct_pattern = re.compile(
            rf"(?<![A-Za-z0-9_]){num_esc}(?![A-Za-z0-9_])\s*(?:{connector_expr})\s*"
            rf"(?<![A-Za-z0-9_]){den_esc}(?![A-Za-z0-9_])",
            re.IGNORECASE,
        )
        explicit_fields_pattern = re.compile(
            rf"numerator\s*[:=]\s*{num_esc}\b.*denominator\s*[:=]\s*{den_esc}\b",
            re.IGNORECASE,
        )
        if direct_pattern.search(user_goal) or explicit_fields_pattern.search(user_goal):
            matches.add((num, den))
    if len(matches) == 1:
        return next(iter(matches))
    return None


def validate_plan_direction(
    plan: AnalysisPlan, user_goal: str, summary: PlanningDatasetSummary
) -> None:
    """Reject a plan whose numerator/denominator is reversed relative to an explicit user goal."""
    observed_levels = summary.categorical_levels.get(plan.comparison.factor)
    if observed_levels is None:
        return
    expected = extract_explicit_comparison_direction(user_goal, observed_levels)
    if expected is None:
        return
    observed = (plan.comparison.numerator, plan.comparison.denominator)
    if observed != expected:
        raise ValueError(
            "plan comparison direction is reversed relative to user goal: "
            f"expected {expected[0]} relative to {expected[1]}, "
            f"got {observed[0]} relative to {observed[1]}"
        )
