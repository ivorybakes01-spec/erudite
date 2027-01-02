"""Integrated advanced reasoning over Eru's existing symbolic services.

This coordinator combines bounded logical inference, dependency-aware problem
decomposition, critical premise review, structural pattern comparison, cautious
causal assessment, and explicit hypothetical scenario exploration.

It is an orchestration layer, not a second knowledge store. It never treats
similarity, temporal order, a scenario, or an unverified assumption as fact.
Only the existing ReasoningController may add its normal traceable inferences.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable
from uuid import uuid4

from eru.dev.interface import DeveloperInterface
from eru.knowledge.causal_reasoning import CausalAssessment, CausalMechanism, assess_causality
from eru.knowledge.core.cbit_comparison import CBitComparison, compare_cbits
from eru.knowledge.core.reasoning_controller import ReasoningController
from eru.knowledge.core.planning import PlanningPattern
from eru.knowledge.core.reasoning_models import (
    ReasoningQueryPattern,
    ReasoningReport,
    ReasoningStatus,
    ReasoningTask,
)
from eru.knowledge.core.scenario_reasoner import (
    ScenarioAction,
    ScenarioChange,
    ScenarioReasoner,
    ScenarioRun,
    ScenarioState,
)
from eru.knowledge.core.semantic_core import (
    EvidenceStance,
    PropositionAssessment,
    PropositionId,
)


@dataclass(frozen=True)
class ProblemPart:
    """A subproblem with explicit dependencies and canonical query targets."""

    part_id: str
    objective: str
    goal_ids: tuple[str, ...] = ()
    query_patterns: tuple[ReasoningQueryPattern, ...] = ()
    depends_on: tuple[str, ...] = ()
    focus_referents: tuple[str, ...] = ()
    plan_unresolved_goals: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.part_id, str) or not self.part_id.strip():
            raise ValueError("problem part ID must be non-empty")
        if not isinstance(self.objective, str) or not self.objective.strip():
            raise ValueError("problem part objective must be non-empty")
        for name in ("goal_ids", "query_patterns", "depends_on", "focus_referents"):
            if not isinstance(getattr(self, name), tuple):
                raise TypeError(f"{name} must be a tuple")
        if not self.goal_ids and not self.query_patterns:
            raise ValueError("each problem part needs a goal or query pattern")
        if any(not isinstance(item, str) or not item.strip() for item in self.goal_ids):
            raise ValueError("problem part goal IDs must be non-empty text")
        if not all(isinstance(item, ReasoningQueryPattern) for item in self.query_patterns):
            raise TypeError("problem part query patterns must be ReasoningQueryPattern records")
        if any(not isinstance(item, str) or not item.strip() for item in self.depends_on):
            raise ValueError("problem part dependencies must be non-empty IDs")
        if any(not isinstance(item, str) or not item.strip() for item in self.focus_referents):
            raise ValueError("focus referents must be non-empty IDs")
        if not isinstance(self.plan_unresolved_goals, bool):
            raise TypeError("plan_unresolved_goals must be bool")
        if len(set(self.goal_ids)) != len(self.goal_ids):
            raise ValueError("problem part goal IDs must be unique")
        if len(set(self.depends_on)) != len(self.depends_on):
            raise ValueError("problem part dependencies must be unique")
        if self.part_id in self.depends_on:
            raise ValueError("a problem part cannot depend on itself")


@dataclass(frozen=True)
class ProblemDecomposition:
    """A directed acyclic dependency graph of independently reasoned subproblems."""

    parts: tuple[ProblemPart, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.parts, tuple) or not self.parts:
            raise ValueError("decomposition requires a non-empty tuple of problem parts")
        if not all(isinstance(item, ProblemPart) for item in self.parts):
            raise TypeError("decomposition parts must be ProblemPart records")
        ids = tuple(item.part_id for item in self.parts)
        if len(set(ids)) != len(ids):
            raise ValueError("problem part IDs must be unique")
        known = set(ids)
        for part in self.parts:
            missing = set(part.depends_on) - known
            if missing:
                raise ValueError(
                    f"problem part {part.part_id} has unknown dependencies: "
                    + ", ".join(sorted(missing))
                )
        self.topological_order()

    def topological_order(self) -> tuple[ProblemPart, ...]:
        by_id = {item.part_id: item for item in self.parts}
        remaining = {item.part_id: set(item.depends_on) for item in self.parts}
        ordered: list[ProblemPart] = []
        while remaining:
            ready = sorted(key for key, deps in remaining.items() if not deps)
            if not ready:
                raise ValueError("problem decomposition contains a dependency cycle")
            for key in ready:
                ordered.append(by_id[key])
                del remaining[key]
            for deps in remaining.values():
                deps.difference_update(ready)
        return tuple(ordered)


@dataclass(frozen=True)
class CriticalPremiseReview:
    proposition_id: str
    assessment: str
    active_support_evidence_ids: tuple[str, ...]
    active_challenge_evidence_ids: tuple[str, ...]
    exact_opposite_proposition_ids: tuple[str, ...]
    concerns: tuple[str, ...]


@dataclass(frozen=True)
class CriticalThinkingReview:
    premises: tuple[CriticalPremiseReview, ...]
    assumptions: tuple[str, ...]
    overall_status: str
    limitations: tuple[str, ...]


@dataclass(frozen=True)
class CausalQuestion:
    cause_id: str
    effect_id: str
    cause_observed_at: datetime | None = None
    effect_observed_at: datetime | None = None
    temporal_evidence_ids: tuple[str, ...] = ()
    co_observation_evidence_ids: tuple[str, ...] = ()
    reported_claim_id: str | None = None
    mechanism: CausalMechanism | None = None
    alternative_cause_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if (
            not isinstance(self.cause_id, str) or not self.cause_id.strip()
            or not isinstance(self.effect_id, str) or not self.effect_id.strip()
        ):
            raise ValueError("causal endpoint IDs must be non-empty text")
        if self.cause_id == self.effect_id:
            raise ValueError("cause and effect IDs must be different")
        for name in ("temporal_evidence_ids", "co_observation_evidence_ids",
                     "alternative_cause_ids"):
            values = getattr(self, name)
            if not isinstance(values, tuple) or any(
                not isinstance(item, str) or not item.strip() for item in values
            ):
                raise ValueError(f"{name} must be a tuple of non-empty IDs")
        if len(set(self.temporal_evidence_ids)) != len(self.temporal_evidence_ids):
            raise ValueError("temporal evidence IDs must be unique")
        if len(set(self.co_observation_evidence_ids)) != len(self.co_observation_evidence_ids):
            raise ValueError("co-observation evidence IDs must be unique")
        if len(set(self.alternative_cause_ids)) != len(self.alternative_cause_ids):
            raise ValueError("alternative cause IDs must be unique")
        for name in ("cause_observed_at", "effect_observed_at"):
            value = getattr(self, name)
            if value is not None and not isinstance(value, datetime):
                raise TypeError(f"{name} must be a datetime or None")
        if self.reported_claim_id is not None and (
            not isinstance(self.reported_claim_id, str) or not self.reported_claim_id.strip()
        ):
            raise ValueError("reported claim ID must be non-empty text when supplied")
        if self.mechanism is not None and not isinstance(self.mechanism, CausalMechanism):
            raise TypeError("mechanism must be a CausalMechanism or None")


@dataclass(frozen=True)
class PatternPair:
    left_cbit_id: str
    right_cbit_id: str

    def __post_init__(self) -> None:
        if (
            not isinstance(self.left_cbit_id, str) or not self.left_cbit_id.strip()
            or not isinstance(self.right_cbit_id, str) or not self.right_cbit_id.strip()
        ):
            raise ValueError("pattern pair CBit IDs must be non-empty text")
        if self.left_cbit_id == self.right_cbit_id:
            raise ValueError("pattern pair must reference two different CBits")


@dataclass(frozen=True)
class PatternCluster:
    predicate: str
    context: str | None
    roles: tuple[str, ...]
    cbit_ids: tuple[str, ...]
    assessments: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class EntityConnection:
    referent_id: str
    label: str
    context: str | None
    appearances: tuple[tuple[str, str, str], ...]


@dataclass(frozen=True)
class PatternDiscovery:
    clusters: tuple[PatternCluster, ...]
    connections: tuple[EntityConnection, ...]
    included_assessments: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class ProblemPartResult:
    part_id: str
    status: str
    report: ReasoningReport | None
    blocked_by: tuple[str, ...] = ()


@dataclass(frozen=True)
class AdvancedReasoningRequest:
    decomposition: ProblemDecomposition
    premise_ids: tuple[str, ...] = ()
    assumptions: tuple[str, ...] = ()
    pattern_pairs: tuple[PatternPair, ...] = ()
    pattern_context: str | None = None
    include_inferred_patterns: bool = False
    causal_questions: tuple[CausalQuestion, ...] = ()
    scenario_initial_state: ScenarioState | None = None
    scenario_actions: tuple[ScenarioAction, ...] = ()
    scenario_goal: PlanningPattern | None = None
    scenario_changes: tuple[ScenarioChange, ...] = ()
    context: str | None = None
    max_steps_per_part: int = 12
    max_inferences_per_part: int = 2_000
    scenario_max_depth: int = 6
    scenario_max_count: int = 512

    def __post_init__(self) -> None:
        if not isinstance(self.decomposition, ProblemDecomposition):
            raise TypeError("decomposition must be a ProblemDecomposition")
        for name in ("premise_ids", "assumptions", "pattern_pairs", "causal_questions",
                     "scenario_actions", "scenario_changes"):
            if not isinstance(getattr(self, name), tuple):
                raise TypeError(f"{name} must be a tuple")
        if any(not isinstance(item, str) or not item.strip() for item in self.premise_ids):
            raise ValueError("premise IDs must be non-empty text")
        if len(set(self.premise_ids)) != len(self.premise_ids):
            raise ValueError("premise IDs must be unique")
        if any(not isinstance(item, str) or not item.strip() for item in self.assumptions):
            raise ValueError("assumptions must be non-empty text")
        if not all(isinstance(item, PatternPair) for item in self.pattern_pairs):
            raise TypeError("pattern_pairs must contain PatternPair records")
        if not all(isinstance(item, CausalQuestion) for item in self.causal_questions):
            raise TypeError("causal_questions must contain CausalQuestion records")
        if not all(isinstance(item, ScenarioAction) for item in self.scenario_actions):
            raise TypeError("scenario_actions must contain ScenarioAction records")
        if not all(isinstance(item, ScenarioChange) for item in self.scenario_changes):
            raise TypeError("scenario_changes must contain ScenarioChange records")
        if self.context is not None and (
            not isinstance(self.context, str) or not self.context.strip()
        ):
            raise ValueError("context must be non-empty text or None")
        if self.pattern_context is not None and (
            not isinstance(self.pattern_context, str) or not self.pattern_context.strip()
        ):
            raise ValueError("pattern_context must be non-empty text or None")
        if not isinstance(self.include_inferred_patterns, bool):
            raise TypeError("include_inferred_patterns must be bool")
        for name in ("max_steps_per_part", "max_inferences_per_part", "scenario_max_count"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if (
            isinstance(self.scenario_max_depth, bool)
            or not isinstance(self.scenario_max_depth, int)
            or self.scenario_max_depth < 0
        ):
            raise ValueError("scenario_max_depth must be a non-negative integer")
        if self.scenario_initial_state is not None and not isinstance(
            self.scenario_initial_state, ScenarioState
        ):
            raise TypeError("scenario_initial_state must be a ScenarioState")
        if self.scenario_goal is not None and not isinstance(self.scenario_goal, PlanningPattern):
            raise TypeError("scenario_goal must be a PlanningPattern or None")
        if (self.scenario_initial_state is None) != (not self.scenario_actions):
            raise ValueError("scenario state and non-empty action models must be supplied together")
        if self.scenario_changes and self.scenario_initial_state is None:
            raise ValueError("counterfactual changes require a scenario state")


@dataclass(frozen=True)
class AdvancedReasoningReport:
    part_results: tuple[ProblemPartResult, ...]
    critical_review: CriticalThinkingReview
    pattern_comparisons: tuple[tuple[PatternPair, CBitComparison], ...]
    pattern_discovery: PatternDiscovery
    causal_assessments: tuple[CausalAssessment, ...]
    scenario_run: ScenarioRun | None
    overall_status: str
    limitations: tuple[str, ...]

    @property
    def completed_parts(self) -> tuple[str, ...]:
        return tuple(item.part_id for item in self.part_results if item.status == "COMPLETE")

    @property
    def blocked_parts(self) -> tuple[str, ...]:
        return tuple(item.part_id for item in self.part_results if item.status == "BLOCKED")


class AdvancedReasoningCoordinator:
    """Integrate Eru's reasoning systems into one auditable problem-solving pass."""

    def __init__(
        self,
        interface: DeveloperInterface,
        *,
        controller: ReasoningController | None = None,
        scenario_reasoner: ScenarioReasoner | None = None,
    ) -> None:
        if not isinstance(interface, DeveloperInterface):
            raise TypeError("interface must be a DeveloperInterface")
        self.interface = interface
        self.controller = controller or ReasoningController(interface)
        self.scenario_reasoner = scenario_reasoner or ScenarioReasoner()

    def review_premises(
        self, premise_ids: Iterable[str], assumptions: tuple[str, ...] = ()
    ) -> CriticalThinkingReview:
        core = self.interface.workspace.reasoner.core
        reviews: list[CriticalPremiseReview] = []
        for raw_id in premise_ids:
            proposition_id = PropositionId(raw_id)
            proposition = core.get_proposition(proposition_id)
            if proposition is None:
                reviews.append(CriticalPremiseReview(
                    str(proposition_id), "UNKNOWN", (), (), (),
                    ("PREMISE_NOT_REGISTERED",),
                ))
                continue
            evidence = core.active_evidence_for(proposition_id)
            support = tuple(sorted(
                str(item.id) for item in evidence
                if item.stance is EvidenceStance.SUPPORTS
            ))
            challenge = tuple(sorted(
                str(item.id) for item in evidence
                if item.stance is EvidenceStance.CHALLENGES
            ))
            assessment = core.assessment_for(proposition_id)
            opposite = tuple(sorted(
                str(candidate.id)
                for candidate in core.propositions()
                if candidate.id != proposition.id
                and candidate.subject == proposition.subject
                and candidate.predicate.casefold() == proposition.predicate.casefold()
                and candidate.object == proposition.object
                and candidate.context == proposition.context
                and candidate.scope is proposition.scope
                and candidate.quantification is proposition.quantification
                and candidate.polarity is not proposition.polarity
            ))
            concerns: list[str] = []
            if assessment is PropositionAssessment.UNKNOWN:
                concerns.append("PREMISE_UNESTABLISHED")
            if assessment is PropositionAssessment.CHALLENGED:
                concerns.append("PREMISE_CHALLENGED")
            if assessment is PropositionAssessment.CONFLICTING:
                concerns.append("PREMISE_CONFLICTING")
            if assessment is PropositionAssessment.SUPPORTED and not support:
                concerns.append("SUPPORTED_ASSESSMENT_WITHOUT_ACTIVE_SUPPORT")
            if assessment is PropositionAssessment.INFERRED and not core.derivations_for(proposition_id):
                concerns.append("INFERRED_PREMISE_HAS_NO_DERIVATION")
            if challenge:
                concerns.append("ACTIVE_CHALLENGE_EVIDENCE_PRESENT")
            if opposite:
                concerns.append("EXACT_OPPOSITE_PROPOSITION_EXISTS")
            reviews.append(CriticalPremiseReview(
                str(proposition_id), assessment.value, support, challenge,
                opposite, tuple(concerns),
            ))
        statuses = {item.assessment for item in reviews}
        if any(item.concerns for item in reviews):
            overall = "REVIEW_REQUIRED"
        elif statuses and statuses.issubset({"SUPPORTED", "INFERRED"}):
            overall = "PREMISES_CURRENTLY_SUPPORTED_OR_INFERRED"
        elif not reviews:
            overall = "NO_PREMISES_SUPPLIED"
        else:
            overall = "REVIEW_REQUIRED"
        return CriticalThinkingReview(
            tuple(reviews), assumptions, overall,
            (
                "Assumptions are listed as assumptions; they are not asserted or added to SemanticCore.",
                "A current assessment is scoped to the available evidence and is not a guarantee of universal truth.",
                "Exact opposite propositions are reported; broader predicate-specific exclusivity is not inferred.",
            ),
        )

    def discover_patterns(
        self, *, context: str | None = None, include_inferred: bool = False
    ) -> PatternDiscovery:
        """Find recurring CBit frames and shared-entity connections in one context."""
        core = self.interface.workspace.reasoner.core
        allowed = {PropositionAssessment.SUPPORTED}
        if include_inferred:
            allowed.add(PropositionAssessment.INFERRED)
        grouped: dict[tuple[str, str | None, tuple[str, ...]], list[tuple[str, str]]] = {}
        entity_uses: dict[tuple[str, str | None], list[tuple[str, str, str]]] = {}
        included: list[tuple[str, str]] = []
        labels: dict[tuple[str, str | None], str] = {}
        for cbit in core.cbits():
            proposition = cbit.proposition
            if proposition.context != context:
                continue
            assessment = core.assessment_for(proposition.id)
            if assessment not in allowed:
                continue
            cbit_id = str(cbit.id)
            included.append((cbit_id, assessment.value))
            roles = tuple(sorted(argument.role for argument in proposition.arguments))
            key = (proposition.predicate.casefold(), proposition.context, roles)
            grouped.setdefault(key, []).append((cbit_id, assessment.value))
            for argument in proposition.arguments:
                referent = core.resolve_referent(argument.referent)
                label = getattr(referent, "label", None)
                if not isinstance(label, str) or not label.strip():
                    label = str(argument.referent)
                entity_key = (str(argument.referent), proposition.context)
                labels[entity_key] = label
                entity_uses.setdefault(entity_key, []).append(
                    (cbit_id, argument.role, proposition.predicate)
                )
        clusters = tuple(
            PatternCluster(
                predicate=key[0],
                context=key[1],
                roles=key[2],
                cbit_ids=tuple(sorted(item[0] for item in values)),
                assessments=tuple(sorted(values)),
            )
            for key, values in sorted(
                grouped.items(),
                key=lambda item: (
                    "" if item[0][1] is None else item[0][1],
                    item[0][0], item[0][2],
                ),
            )
            if len(values) >= 2
        )
        connections = tuple(
            EntityConnection(
                referent_id=key[0],
                label=labels[key],
                context=key[1],
                appearances=tuple(sorted(set(uses))),
            )
            for key, uses in sorted(
                entity_uses.items(),
                key=lambda item: ("" if item[0][1] is None else item[0][1], item[0][0]),
            )
            if len({item[0] for item in uses}) >= 2
        )
        return PatternDiscovery(clusters, connections, tuple(included))

    def reason(self, request: AdvancedReasoningRequest) -> AdvancedReasoningReport:
        if not isinstance(request, AdvancedReasoningRequest):
            raise TypeError("request must be an AdvancedReasoningRequest")
        results: list[ProblemPartResult] = []
        completed: set[str] = set()
        for part in request.decomposition.topological_order():
            blocked_by = tuple(
                dependency for dependency in part.depends_on
                if dependency not in completed
            )
            if blocked_by:
                results.append(ProblemPartResult(
                    part.part_id, "BLOCKED", None, blocked_by
                ))
                continue
            task = ReasoningTask(
                objective=part.objective,
                goal_ids=part.goal_ids,
                context=request.context,
                focus_referents=part.focus_referents,
                max_steps=request.max_steps_per_part,
                max_inferences=request.max_inferences_per_part,
                plan_unresolved_goals=part.plan_unresolved_goals,
                query_patterns=part.query_patterns,
            )
            report = self.controller.run(
                task, task_id=f"advanced:{part.part_id}:{uuid4().hex}"
            )
            status = "COMPLETE" if report.status is ReasoningStatus.COMPLETE else "UNRESOLVED"
            results.append(ProblemPartResult(part.part_id, status, report))
            if status == "COMPLETE":
                completed.add(part.part_id)

        critical = self.review_premises(request.premise_ids, request.assumptions)
        core = self.interface.workspace.reasoner.core
        comparisons: list[tuple[PatternPair, CBitComparison]] = []
        for pair in request.pattern_pairs:
            left = core.get_cbit(PropositionId(pair.left_cbit_id))
            right = core.get_cbit(PropositionId(pair.right_cbit_id))
            if left is None or right is None:
                raise KeyError(
                    f"pattern pair references unknown CBit: {pair.left_cbit_id}, {pair.right_cbit_id}"
                )
            comparisons.append((pair, compare_cbits(left, right)))

        pattern_discovery = self.discover_patterns(
            context=request.pattern_context,
            include_inferred=request.include_inferred_patterns,
        )

        causal = tuple(
            assess_causality(
                core,
                PropositionId(item.cause_id),
                PropositionId(item.effect_id),
                cause_observed_at=item.cause_observed_at,
                effect_observed_at=item.effect_observed_at,
                temporal_evidence_ids=item.temporal_evidence_ids,
                co_observation_evidence_ids=item.co_observation_evidence_ids,
                reported_claim_id=None if item.reported_claim_id is None
                else PropositionId(item.reported_claim_id),
                mechanism=item.mechanism,
                alternative_cause_ids=tuple(
                    PropositionId(value) for value in item.alternative_cause_ids
                ),
            )
            for item in request.causal_questions
        )

        scenario = None
        if request.scenario_initial_state is not None:
            if request.scenario_changes:
                scenario = self.scenario_reasoner.simulate_counterfactual(
                    request.scenario_initial_state,
                    request.scenario_changes,
                    request.scenario_actions,
                    goal=request.scenario_goal,
                    max_depth=request.scenario_max_depth,
                    max_scenarios=request.scenario_max_count,
                )
            else:
                scenario = self.scenario_reasoner.simulate(
                    request.scenario_initial_state,
                    request.scenario_actions,
                    goal=request.scenario_goal,
                    max_depth=request.scenario_max_depth,
                    max_scenarios=request.scenario_max_count,
                )

        unresolved = any(item.status != "COMPLETE" for item in results)
        critical_issue = critical.overall_status == "REVIEW_REQUIRED"
        truncated = scenario is not None and scenario.truncated
        overall = (
            "REVIEW_REQUIRED" if critical_issue
            else "INCOMPLETE" if unresolved or truncated
            else "COMPLETED_WITH_LIMITATIONS"
        )
        return AdvancedReasoningReport(
            tuple(results), critical, tuple(comparisons), pattern_discovery,
            causal, scenario, overall,
            (
                "Completion means the supplied subproblem goals were resolved by the configured operations; it is not a universal proof of correctness.",
                "Causal assessments remain candidate classifications and do not establish causation.",
                "Pattern comparison establishes structural similarity only, not semantic equivalence.",
                "Scenario leaves are hypothetical alternatives, never observations or probabilities.",
                "No external action is executed by this coordinator.",
                "ReasoningController may add its normal traceable inferences; this coordinator does not directly assert or promote knowledge.",
            ),
        )
