"""Shared, inspectable scoring for candidate operations and tasks."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class OperationProposal:
    """A candidate decision with explicit, inspectable scoring inputs."""

    name: str
    rationale: str
    expected_progress: float
    relevance: float
    risk: float
    cost: float

    def __post_init__(self) -> None:
        if not self.name.strip() or not self.rationale.strip():
            raise ValueError("operation proposal needs a name and rationale")
        for field_name, value in (
            ("expected_progress", self.expected_progress),
            ("relevance", self.relevance),
            ("risk", self.risk),
        ):
            if not 0 <= value <= 1:
                raise ValueError(f"{field_name} must be between 0 and 1")
        if self.cost < 0:
            raise ValueError("operation cost must not be negative")

    @property
    def utility(self) -> float:
        """A transparent, common ranking for otherwise incomparable actions."""
        return self.expected_progress * self.relevance - self.risk * 0.5 - self.cost * 0.1
