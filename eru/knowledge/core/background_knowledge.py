"""Explicit general-purpose background knowledge for symbolic discovery.

Entries in this catalog are reasoning foundations, not observations about a
particular environment. They are deliberately labeled by epistemic role so a
learner cannot silently present an initial assumption as a discovery.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable


class BackgroundKnowledgeRole(str, Enum):
    """How an entry is allowed to function in reasoning."""

    STRUCTURAL_ASSUMPTION = "STRUCTURAL_ASSUMPTION"
    METHODOLOGICAL_PRINCIPLE = "METHODOLOGICAL_PRINCIPLE"
    DEFINITION = "DEFINITION"


@dataclass(frozen=True)
class BackgroundKnowledgeEntry:
    id: str
    label: str
    statement: str
    role: BackgroundKnowledgeRole
    domain: str
    rationale: str
    limitations: str

    def __post_init__(self) -> None:
        required = (
            self.id, self.label, self.statement, self.domain,
            self.rationale, self.limitations,
        )
        if any(not isinstance(value, str) or not value.strip() for value in required):
            raise ValueError("background knowledge fields must be non-empty strings")
        if not isinstance(self.role, BackgroundKnowledgeRole):
            raise TypeError("role must be a BackgroundKnowledgeRole")


class BackgroundKnowledge:
    """Small explicit catalog of general reasoning foundations.

    This catalog is separate from SemanticCore: its entries are not claims
    about the world, do not acquire observational evidence, and cannot be
    promoted into environment-specific facts through the learning workflow.
    """

    FORMAT = "eru.background-knowledge"
    VERSION = 1

    def __init__(self, entries: Iterable[BackgroundKnowledgeEntry] = ()) -> None:
        self._entries: dict[str, BackgroundKnowledgeEntry] = {}
        for entry in entries:
            self.add(entry)

    def add(self, entry: BackgroundKnowledgeEntry) -> BackgroundKnowledgeEntry:
        if not isinstance(entry, BackgroundKnowledgeEntry):
            raise TypeError("entry must be BackgroundKnowledgeEntry")
        if entry.id in self._entries:
            if self._entries[entry.id] == entry:
                return entry
            raise ValueError(f"background knowledge ID already exists: {entry.id}")
        self._entries[entry.id] = entry
        return entry

    def get(self, entry_id: str) -> BackgroundKnowledgeEntry:
        return self._entries[entry_id]

    def all(self) -> tuple[BackgroundKnowledgeEntry, ...]:
        return tuple(self._entries.values())

    def by_role(
        self, role: BackgroundKnowledgeRole
    ) -> tuple[BackgroundKnowledgeEntry, ...]:
        return tuple(item for item in self._entries.values() if item.role is role)

    def to_dict(self) -> dict[str, object]:
        return {
            "format": self.FORMAT,
            "version": self.VERSION,
            "entries": [
                {
                    "id": item.id,
                    "label": item.label,
                    "statement": item.statement,
                    "role": item.role.value,
                    "domain": item.domain,
                    "rationale": item.rationale,
                    "limitations": item.limitations,
                }
                for item in self._entries.values()
            ],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "BackgroundKnowledge":
        if payload.get("format") != cls.FORMAT or payload.get("version") != cls.VERSION:
            raise ValueError("unsupported background-knowledge snapshot")
        raw_entries = payload.get("entries")
        if not isinstance(raw_entries, list):
            raise TypeError("background-knowledge entries must be a list")
        entries = []
        for raw in raw_entries:
            if not isinstance(raw, dict):
                raise TypeError("background-knowledge entry must be an object")
            entries.append(BackgroundKnowledgeEntry(
                str(raw["id"]), str(raw["label"]), str(raw["statement"]),
                BackgroundKnowledgeRole(raw["role"]), str(raw["domain"]),
                str(raw["rationale"]), str(raw["limitations"]),
            ))
        return cls(entries)


def general_reasoning_foundations() -> BackgroundKnowledge:
    """Return Eru's conservative, environment-independent starting principles.

    These entries describe how to reason and interpret evidence. They do not
    encode the rules of any game, simulator, physical system, or task.
    """
    entries = (
        BackgroundKnowledgeEntry(
            "observation-is-not-truth",
            "Observation is evidence, not automatic truth",
            "A recorded observation is evidence about what was observed; it is not by itself a guarantee that the interpretation is true.",
            BackgroundKnowledgeRole.METHODOLOGICAL_PRINCIPLE,
            "general",
            "Sensors, observers, records, and interpretations can be incomplete or mistaken.",
            "The principle does not identify which particular observation is unreliable.",
        ),
        BackgroundKnowledgeEntry(
            "missing-is-unknown",
            "Missing information remains unknown",
            "The absence of a recorded observation does not establish the opposite of that observation.",
            BackgroundKnowledgeRole.METHODOLOGICAL_PRINCIPLE,
            "general",
            "A system may not have looked, measured, or had access to the relevant information.",
            "An explicit closed-world convention may change this within a clearly declared data domain.",
        ),
        BackgroundKnowledgeEntry(
            "association-not-causation",
            "Association does not establish causation",
            "Repeated co-occurrence or correlation between properties does not by itself establish that one causes the other.",
            BackgroundKnowledgeRole.METHODOLOGICAL_PRINCIPLE,
            "general",
            "Common causes, selection effects, and coincidence can produce associations.",
            "This does not claim that causal relationships cannot be discovered; it requires additional discriminating evidence.",
        ),
        BackgroundKnowledgeEntry(
            "sequence-not-causation",
            "Temporal sequence alone does not establish causation",
            "An event occurring before another event does not by itself establish that the first event caused the second.",
            BackgroundKnowledgeRole.METHODOLOGICAL_PRINCIPLE,
            "general",
            "Temporal order is compatible with coincidence and shared causes.",
            "Controlled interventions and other causal evidence may support a causal explanation.",
        ),
        BackgroundKnowledgeEntry(
            "hypotheses-need-predictions",
            "Explanations should have testable consequences",
            "A useful empirical hypothesis should imply at least one possible observation that could support it and one that could challenge it.",
            BackgroundKnowledgeRole.METHODOLOGICAL_PRINCIPLE,
            "general",
            "Without consequences that differ from alternatives, an experiment cannot discriminate between them.",
            "Some abstract or historical hypotheses may not be experimentally testable with available access.",
        ),
        BackgroundKnowledgeEntry(
            "compare-relevant-conditions",
            "Comparisons require relevant conditions to be tracked",
            "When comparing outcomes, record the starting conditions and actions that may affect the result.",
            BackgroundKnowledgeRole.METHODOLOGICAL_PRINCIPLE,
            "general",
            "Untracked differences can explain an apparent change in outcome.",
            "The relevant variables may initially be unknown; comparisons should state that limitation.",
        ),
        BackgroundKnowledgeEntry(
            "multiple-explanations",
            "Consider competing explanations",
            "A single observation may be compatible with multiple explanations, so alternatives should remain available until evidence distinguishes them.",
            BackgroundKnowledgeRole.METHODOLOGICAL_PRINCIPLE,
            "general",
            "Premature commitment can make later evidence appear to fit an assumed answer.",
            "The catalog does not generate the alternatives; a separate hypothesis-generation component must do so.",
        ),
        BackgroundKnowledgeEntry(
            "actions-may-change-state",
            "Actions may change an environment state",
            "In an interactive environment, an action may be followed by a change in the observed state.",
            BackgroundKnowledgeRole.STRUCTURAL_ASSUMPTION,
            "interactive-environments",
            "This provides a minimal framework for investigating action and outcome relationships.",
            "It does not assert that every action changes state, that the change is caused by the action, or that the environment is deterministic.",
        ),
    )
    return BackgroundKnowledge(entries)
