"""
answer.py
---------
Answer/evidence aggregation above retrieval, satisfaction, and inference.

This layer does not score confidence or interpret missing evidence as false.
It only groups supporting evidence paths by conclusion identity.
"""

from __future__ import annotations

from dataclasses import dataclass

from eru.contracts.context import InformationNeed
from eru.runtime.discourse import WorkingContext
from eru.knowledge.graph.inference import (
    DIRECT,
    INFERRED,
    UNKNOWN,
    InferenceAnswer,
    InferenceEvaluation,
    OneHopInference,
)
from eru.language.parser import Triple


SUPPORTED = "SUPPORTED"


@dataclass(frozen=True)
class AnswerEvidence:
    """One preserved direct or inferred path supporting a conclusion."""

    kind: str
    answer: InferenceAnswer

    @property
    def provenance(self):
        return self.answer.provenance

    @property
    def direct_evidence(self):
        return self.answer.direct_evidence


@dataclass
class SupportedConclusion:
    conclusion: Triple
    evidence: list[AnswerEvidence]

    @property
    def direct_evidence(self) -> list[AnswerEvidence]:
        return [item for item in self.evidence if item.kind == DIRECT]

    @property
    def inferred_evidence(self) -> list[AnswerEvidence]:
        return [item for item in self.evidence if item.kind == INFERRED]


@dataclass
class Answer:
    query: InformationNeed
    state: str
    conclusions: list[SupportedConclusion]

    @property
    def supported(self) -> bool:
        return self.state == SUPPORTED

    @property
    def evidence(self) -> list[AnswerEvidence]:
        return [
            item
            for conclusion in self.conclusions
            for item in conclusion.evidence
        ]

    def explain(self) -> str:
        lines = [f"Query: {self.query.explain()}", f"State: {self.state}"]
        if not self.conclusions:
            lines.append("No supporting evidence; answer remains UNKNOWN.")
            return "\n".join(lines)
        for conclusion in self.conclusions:
            lines.append(f"Conclusion: {conclusion.conclusion}")
            for evidence in conclusion.evidence:
                lines.append(f"  {evidence.kind}:")
                if evidence.provenance is not None:
                    lines.append(
                        "    "
                        + evidence.provenance.explain().replace("\n", "\n    ")
                    )
                else:
                    lines.append("    direct contextual fact")
        return "\n".join(lines)


class AnswerLayer:
    """Turn controlled inference evidence into an explicit answer state."""

    def __init__(self, inference: OneHopInference | None = None) -> None:
        self.inference = inference or OneHopInference()

    def evaluate(
        self,
        context: WorkingContext,
        query: InformationNeed,
        limit: int | None = None,
    ) -> Answer:
        evaluation = self.inference.evaluate(context, query, limit=limit)
        return self.aggregate(evaluation)

    @staticmethod
    def aggregate(evaluation: InferenceEvaluation) -> Answer:
        grouped: dict[tuple[str, str, str], SupportedConclusion] = {}
        for candidate in evaluation.answers:
            key = (
                candidate.conclusion.subject,
                candidate.conclusion.relation,
                candidate.conclusion.obj,
            )
            conclusion = grouped.setdefault(
                key,
                SupportedConclusion(candidate.conclusion, []),
            )
            conclusion.evidence.append(
                AnswerEvidence(candidate.status, candidate)
            )
        conclusions = list(grouped.values())
        state = SUPPORTED if conclusions else UNKNOWN
        return Answer(evaluation.query, state, conclusions)
