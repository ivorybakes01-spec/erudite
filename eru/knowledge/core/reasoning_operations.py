"""Built-in bounded reasoning operations and applicability diagnostics."""

"""Bounded, inspectable orchestration of existing reasoning services."""

from __future__ import annotations

from dataclasses import dataclass, replace
import json
import re
from typing import TYPE_CHECKING, Callable
from uuid import uuid4

if TYPE_CHECKING:
    from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.adaptation import (
    CorrectionDiagnosisRating,
    ErrorAnalysis,
    FeedbackRecord,
    ReasoningTraceSnapshot,
    RuleRevisionTestRecord,
    snapshot_reasoning_trace,
)
from eru.knowledge.core.abduction import AbductiveCandidate
from eru.knowledge.core.deliberation import (
    DeliberatedRule,
    deliberate_on_query,
)
from eru.knowledge.core.planning import PlanResult, PlanningPattern
from eru.knowledge.core.operation_selection import OperationProposal
from eru.knowledge.core.semantic_core import (
    Argument,
    Concept,
    Evidence,
    EvidenceOrigin,
    EvidenceStance,
    Polarity,
    Proposition,
    PropositionAssessment,
    PropositionId,
    Quantification,
    ReferentId,
    SemanticCore,
    Scope,
)
from eru.knowledge.core.triple_rules import (
    InferenceRun,
    PatternTerm,
    TriplePattern,
    TripleRule,
    TripleRuleEngine,
    Variable,
)
from eru.knowledge.core.triple_reasoner import TripleReasoner
from eru.knowledge.core.reasoning_models import (
    CorrectionReview,
    EvidenceContrast,
    EvidenceSourceProfile,
    GoalAssessment,
    InformationGap,
    OperationApplicabilityDiagnostic,
    OperationCandidateScore,
    OperationOutcome,
    OperationSelectionRecord,
    PotentialReasoningError,
    QueryMatch,
    QueryPatternResult,
    ReasoningAdequacyReview,
    ReasoningAdequacyStatus,
    ReasoningOperation,
    ReasoningPlan,
    ReasoningQueryPattern,
    ReasoningReport,
    ReasoningState,
    ReasoningStatus,
    ReasoningStep,
    ReasoningTask,
    RuleRevisionTestResult,
    RuleValidationResult,
    StopReason,
)


from eru.knowledge.core.reasoning_support import (
    _evidence_source_profile,
    _source_reliability_note,
    _focused_propositions,
    _referent_label,
    _planning_pattern_for_goal,
    _are_opposite_claims,
    _has_direct_support,
    _matching_proposition,
    _render_proposition,
    _find_evidence_contrasts,
    _shared_positive_facts,
    _rules_scoped_to,
)

class EvidenceContrastOperation:
    """Find explicit polarity contrasts among the task's focused entities."""

    name = "compare_direct_evidence"

    def propose(self, state: ReasoningState) -> OperationProposal | None:
        if self.name in state.completed_operations or len(state.task.focus_referents) < 2:
            return None
        relevant = _focused_propositions(state)
        if len(relevant) < 2:
            return None
        return OperationProposal(
            self.name,
            "Compare directly supported claims about the focused referents without generalizing from one example.",
            expected_progress=0.65,
            relevance=0.9,
            risk=0,
            cost=0.1,
        )

    def execute(self, state: ReasoningState) -> OperationOutcome:
        contrasts = _find_evidence_contrasts(state)
        summary = (
            f"Found {len(contrasts)} directly evidenced contrast(s)."
            if contrasts
            else "No directly evidenced polarity contrast was found among the focused referents."
        )
        return OperationOutcome(summary, contrasts=contrasts)


class RegisteredRuleInferenceOperation:
    """Apply only registered rules explicitly scoped to this task's context."""

    name = "apply_context_scoped_rules"

    def propose(self, state: ReasoningState) -> OperationProposal | None:
        if (
            self.name in state.completed_operations
            or not state.unresolved_goal_ids
            or not state.interface.rules()
        ):
            return None
        rules = _rules_scoped_to(state.interface.rules(), state.task.context)
        if not rules:
            return None
        return OperationProposal(
            self.name,
            "Some unresolved goals may be supported by registered rules whose premises and conclusion are explicitly restricted to this context.",
            expected_progress=0.8,
            relevance=0.9,
            risk=0.2,
            cost=0.2,
        )

    def execute(self, state: ReasoningState) -> OperationOutcome:
        rules = _rules_scoped_to(state.interface.rules(), state.task.context)
        run = state.interface.infer(
            rule_names=tuple(rule.name for rule in rules),
            max_inferences=state.task.max_inferences,
            context_scope=(state.task.context,),
        )
        summary = (
            f"Recorded {len(run.inferences)} inference(s); "
            f"converged={run.converged}"
            + ("" if run.stopped_reason is None else f"; stopped={run.stopped_reason}")
        )
        return OperationOutcome(summary, inference=run)


@dataclass(frozen=True)
class _GoalQuery:
    subject: str | None
    predicate: str | None
    object: str | None
    context: str | None


class RuleDiscoveryOperation:
    """Reuse bounded, counterexample-aware deliberation for an open goal."""

    name = "discover_candidate_rules"

    def propose(self, state: ReasoningState) -> OperationProposal | None:
        if (
            self.name in state.completed_operations
            or not state.unresolved_goal_ids
            or not self._has_direct_examples(state)
        ):
            return None
        return OperationProposal(
            self.name,
            "Search direct, context-matched examples for a query-relevant rule candidate; candidates remain inactive and are checked against counterexamples.",
            expected_progress=0.7,
            relevance=0.85,
            risk=0.3,
            cost=0.4,
        )

    def execute(self, state: ReasoningState) -> OperationOutcome:
        queries = self._queries(state)
        if not queries:
            return OperationOutcome(
                "The unresolved goal has no simple subject-predicate-object query shape; no candidate rule was generated."
            )
        reports = tuple(
            deliberate_on_query(
                state.interface,
                query,
                max_facts=2_000,
                max_candidates=20,
                max_results=10,
            )
            for query in queries
        )
        candidates_by_id = {
            candidate.hypothesis_id: candidate
            for report in reports
            for candidate in report.candidates
        }
        candidates = tuple(candidates_by_id.values())
        summary = (
            f"Checked {sum(report.scanned_claim_count for report in reports)} direct claim/query pair(s); "
            f"found {len(candidates)} query-relevant candidate rule(s). "
            "Candidates remain inactive until explicitly approved."
        )
        if any(report.truncated for report in reports):
            summary += " Search limits were reached; discovery is not exhaustive."
        return OperationOutcome(summary, discovered_rules=candidates)

    @staticmethod
    def _queries(state: ReasoningState) -> tuple[_GoalQuery, ...]:
        core = state.interface.workspace.reasoner.core
        queries = []
        for goal_id in state.unresolved_goal_ids:
            proposition = core.get_proposition(PropositionId(goal_id))
            if (
                proposition is None
                or proposition.subject is None
                or proposition.object is None
                or proposition.polarity is not Polarity.POSITIVE
                or len(proposition.arguments) != 2
            ):
                continue
            queries.append(
                _GoalQuery(
                    _referent_label(core, str(proposition.subject)),
                    proposition.predicate,
                    _referent_label(core, str(proposition.object)),
                    state.task.context,
                )
            )
        return tuple(queries)

    @staticmethod
    def _has_direct_examples(state: ReasoningState) -> bool:
        core = state.interface.workspace.reasoner.core
        for goal_id in state.unresolved_goal_ids:
            goal = core.get_proposition(PropositionId(goal_id))
            if (
                goal is None
                or goal.subject is None
                or goal.object is None
                or goal.polarity is not Polarity.POSITIVE
                or len(goal.arguments) != 2
            ):
                continue
            subjects = {
                str(proposition.subject)
                for proposition in core.propositions()
                if proposition.context == state.task.context
                and proposition.predicate.casefold() == goal.predicate.casefold()
                and proposition.object == goal.object
                and proposition.scope is Scope.INDIVIDUAL
                and proposition.quantification is Quantification.NONE
                and proposition.polarity is Polarity.POSITIVE
                and core.assessment_for(proposition.id) is PropositionAssessment.SUPPORTED
                and any(
                    item.stance is EvidenceStance.SUPPORTS
                    for item in core.evidence_for(proposition.id)
                )
            }
            if len(subjects) >= 2:
                return True
        return False


class AbductiveExplanationOperation:
    """Offer rule-backed explanations for directly supported goal outcomes."""

    name = "generate_explanation_candidates"

    def propose(self, state: ReasoningState) -> OperationProposal | None:
        if (
            self.name in state.completed_operations
            or not state.task.explain_supported_goals
        ):
            return None
        supported_goal_ids = {
            goal.proposition_id
            for goal in state.goals
            if goal.assessment is PropositionAssessment.SUPPORTED
        }
        eligible_rules = _rules_scoped_to(
            state.interface.rules(), state.task.context
        )
        if not supported_goal_ids or not eligible_rules:
            return None
        engine = TripleRuleEngine(state.interface.workspace.reasoner)
        if not any(
            match.triple_id == PropositionId(goal_id)
            for goal_id in supported_goal_ids
            for rule in eligible_rules
            for match in engine.match(rule.conclusion, supported_only=True)
        ):
            return None
        return OperationProposal(
            self.name,
            "Check whether explicitly registered, context-matched rules offer missing conditions that could explain a directly supported goal outcome.",
            expected_progress=0.55,
            relevance=0.75,
            risk=0.25,
            cost=0.25,
        )

    def execute(self, state: ReasoningState) -> OperationOutcome:
        eligible_rules = _rules_scoped_to(
            state.interface.rules(), state.task.context
        )
        candidates = tuple(
            candidate
            for goal in state.goals
            if goal.assessment is PropositionAssessment.SUPPORTED
            for candidate in state.interface.abduce(
                goal.proposition_id,
                rule_names=tuple(rule.name for rule in eligible_rules),
            )
        )
        summary = (
            f"Found {len(candidates)} rule-backed explanation candidate(s)."
            if candidates
            else "No missing antecedent conditions were found under the registered rules."
        )
        if candidates:
            summary += " Candidates are hypotheses; no missing condition was asserted."
        return OperationOutcome(summary, abductive_candidates=candidates)


class GoalPlanningOperation:
    """Request hypothetical plans for explicitly selected, unknown goals."""

    name = "plan_for_unresolved_goals"

    def propose(self, state: ReasoningState) -> OperationProposal | None:
        if (
            self.name in state.completed_operations
            or not state.task.plan_unresolved_goals
            or not state.interface.actions()
        ):
            return None
        if not any(
            goal.assessment is PropositionAssessment.UNKNOWN
            and _planning_pattern_for_goal(state, goal.proposition_id) is not None
            for goal in state.goals
        ):
            return None
        return OperationProposal(
            self.name,
            "Search registered action schemas for bounded hypothetical plans to explicitly requested, currently unknown goals; planning does not execute actions or establish facts.",
            expected_progress=0.65,
            relevance=0.9,
            risk=0.1,
            cost=0.25,
        )

    def execute(self, state: ReasoningState) -> OperationOutcome:
        plans = tuple(
            ReasoningPlan(
                goal.proposition_id,
                state.interface.plan(pattern, context=state.task.context),
            )
            for goal in state.goals
            if goal.assessment is PropositionAssessment.UNKNOWN
            and (
                pattern := _planning_pattern_for_goal(
                    state, goal.proposition_id
                )
            )
            is not None
        )
        found = sum(item.result.found for item in plans)
        summary = (
            f"Found hypothetical plans for {found} of {len(plans)} requested goal(s)."
            if plans
            else "No requested goal could be represented as a grounded planning pattern."
        )
        summary += " Plans are advisory and do not execute actions or support goals."
        return OperationOutcome(summary, plans=plans)


class QueryPatternLookupOperation:
    """Retrieve matching propositions for open-slot goals without asserting facts."""

    name = "lookup_goal_patterns"

    def propose(self, state: ReasoningState) -> OperationProposal | None:
        if not state.task.query_patterns or self.name in state.completed_operations:
            return None
        return OperationProposal(
            self.name,
            "Retrieve existing propositions matching the task's constrained query slots; an empty result remains unknown.",
            expected_progress=0.8,
            relevance=0.95,
            risk=0,
            cost=0.1,
        )

    def execute(self, state: ReasoningState) -> OperationOutcome:
        core = state.interface.workspace.reasoner.core
        results: list[QueryPatternResult] = []
        for pattern in state.task.query_patterns:
            matches: list[QueryMatch] = []
            matched_propositions: list[Proposition] = []
            for proposition in core.propositions():
                if proposition.context != state.task.context:
                    continue
                if (
                    (pattern.predicate is not None or pattern.predicate_any)
                    and proposition.predicate.casefold()
                    not in {
                        value.casefold()
                        for value in (
                            (() if pattern.predicate is None else (pattern.predicate,))
                            + pattern.predicate_any
                        )
                    }
                ):
                    continue
                arguments = {
                    argument.role: argument.referent
                    for argument in proposition.arguments
                }
                subject = arguments.get("SUBJECT", arguments.get("INSTANCE"))
                obj = arguments.get("OBJECT", arguments.get("KIND"))
                if subject is None or obj is None:
                    continue
                if pattern.subject is not None and _referent_label(
                    core, str(subject)
                ).casefold() != pattern.subject.casefold():
                    continue
                if pattern.object is not None and _referent_label(
                    core, str(obj)
                ).casefold() != pattern.object.casefold():
                    continue
                evidence = tuple(
                    (str(item.id), item.stance.value)
                    for item in core.evidence_for(proposition.id)
                )
                evidence_by_source: dict[str, list[Evidence]] = {}
                for item in core.evidence_for(proposition.id):
                    evidence_by_source.setdefault(item.source, []).append(item)
                source_profiles = tuple(
                    _evidence_source_profile(
                        state.interface, source, records, state.task.context
                    )
                    for source, records in sorted(evidence_by_source.items())
                )
                source_reliability_note = _source_reliability_note(source_profiles)
                matches.append(
                    QueryMatch(
                        str(proposition.id),
                        _render_proposition(
                            state.interface.workspace.reasoner, proposition.id
                        ),
                        core.assessment_for(proposition.id),
                        evidence,
                        source_profiles,
                        state.interface.workspace.reasoner.explainability(
                            proposition.id
                        ).steps,
                        source_reliability_note,
                    )
                )
                matched_propositions.append(proposition)
            resolved = bool(matches) and all(
                item.assessment
                in {PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED}
                for item in matches
            )
            if resolved and any(
                _are_opposite_claims(left, right)
                for index, left in enumerate(matched_propositions)
                for right in matched_propositions[index + 1 :]
            ):
                resolved = False
            query_text = " ".join(
                value or "?"
                for value in (
                    pattern.subject,
                    pattern.predicate or "|".join(pattern.predicate_any) or None,
                    pattern.object,
                )
            )
            next_question = None
            if not matches:
                next_question = (
                    f"What direct evidence or source could answer the query ({query_text})?"
                )
            elif not resolved:
                next_question = (
                    f"What additional evidence could assess the matching claims for ({query_text})?"
                )
            results.append(
                QueryPatternResult(pattern, tuple(matches), resolved, next_question)
            )
        return OperationOutcome(
            f"Retrieved matches for {len(results)} open-slot query pattern(s).",
            query_results=tuple(results),
        )


def _operation_applicability_diagnostic(
    operation: ReasoningOperation,
    state: ReasoningState,
    proposal: OperationProposal | None,
) -> OperationApplicabilityDiagnostic:
    """Explain a built-in operation's proposal decision without guessing."""
    name = operation.name
    completed = name in state.completed_operations
    if completed:
        return OperationApplicabilityDiagnostic(
            name,
            "NOT_APPLICABLE",
            "The operation already ran during this reasoning task.",
            ("operation name is present in completed_operations",),
        )

    if proposal is not None:
        return OperationApplicabilityDiagnostic(
            name,
            "APPLICABLE",
            "The operation declared itself applicable and supplied a proposal.",
            (proposal.rationale,),
        )

    if isinstance(operation, EvidenceContrastOperation):
        if len(state.task.focus_referents) < 2:
            return OperationApplicabilityDiagnostic(
                name, "NOT_APPLICABLE",
                "Evidence comparison requires at least two focused referents.",
                (f"focused referent count is {len(state.task.focus_referents)}",),
            )
        relevant = _focused_propositions(state)
        if len(relevant) < 2:
            return OperationApplicabilityDiagnostic(
                name, "NOT_APPLICABLE",
                "Fewer than two relevant propositions were available for comparison.",
                (f"relevant proposition count is {len(relevant)}",),
            )
        return OperationApplicabilityDiagnostic(
            name, "UNREPORTED",
            "The operation declined despite meeting its visible focus and evidence-count preconditions.",
            (f"relevant proposition count is {len(relevant)}",),
        )

    if isinstance(operation, RegisteredRuleInferenceOperation):
        if not state.unresolved_goal_ids:
            reason = "There are no unresolved goals for rule inference to address."
            checks = ("unresolved goal count is zero",)
        elif not state.interface.rules():
            reason = "No registered rules are available."
            checks = ("registered rule count is zero",)
        else:
            eligible = _rules_scoped_to(state.interface.rules(), state.task.context)
            if eligible:
                return OperationApplicabilityDiagnostic(
                    name, "UNREPORTED",
                    "The operation declined despite registered rules being scoped to the task context.",
                    (f"context-scoped rule count is {len(eligible)}",),
                )
            reason = "No registered rule is explicitly scoped to the task context."
            checks = (
                f"registered rule count is {len(state.interface.rules())}",
                f"context-scoped rule count is {len(eligible)}",
                f"task context is {state.task.context!r}",
            )
        return OperationApplicabilityDiagnostic(name, "NOT_APPLICABLE", reason, checks)

    if isinstance(operation, RuleDiscoveryOperation):
        if not state.unresolved_goal_ids:
            return OperationApplicabilityDiagnostic(
                name, "NOT_APPLICABLE",
                "There are no unresolved goals for candidate-rule discovery.",
                ("unresolved goal count is zero",),
            )
        has_examples = operation._has_direct_examples(state)
        if has_examples:
            return OperationApplicabilityDiagnostic(
                name, "UNREPORTED",
                "The operation declined despite qualifying direct examples being present.",
                ("qualifying direct-example condition is true",),
            )
        return OperationApplicabilityDiagnostic(
            name, "NOT_APPLICABLE",
            "No unresolved goal has the required pair of directly supported, context-matched examples.",
            ("qualifying direct-example condition is false",),
        )

    if isinstance(operation, AbductiveExplanationOperation):
        if not state.task.explain_supported_goals:
            return OperationApplicabilityDiagnostic(
                name, "NOT_APPLICABLE",
                "The task did not request explanations for supported goals.",
                ("explain_supported_goals is false",),
            )
        supported = tuple(
            goal for goal in state.goals
            if goal.assessment is PropositionAssessment.SUPPORTED
        )
        rules = _rules_scoped_to(state.interface.rules(), state.task.context)
        if not supported:
            reason = "There are no directly supported goals to explain."
        elif not rules:
            reason = "No registered rule is explicitly scoped to the task context."
        else:
            engine = TripleRuleEngine(state.interface.workspace.reasoner)
            matching = any(
                match.triple_id == PropositionId(goal.proposition_id)
                for goal in supported
                for rule in rules
                for match in engine.match(rule.conclusion, supported_only=True)
            )
            if matching:
                return OperationApplicabilityDiagnostic(
                    name, "UNREPORTED",
                    "The operation declined despite an eligible rule conclusion matching a directly supported goal.",
                    (f"supported goal count is {len(supported)}", f"context-scoped rule count is {len(rules)}"),
                )
            reason = "No eligible rule conclusion matches a directly supported goal."
        return OperationApplicabilityDiagnostic(
            name, "NOT_APPLICABLE", reason,
            (
                f"supported goal count is {len(supported)}",
                f"context-scoped rule count is {len(rules)}",
            ),
        )

    if isinstance(operation, GoalPlanningOperation):
        if not state.task.plan_unresolved_goals:
            reason = "The task did not request planning for unresolved goals."
            checks = ("plan_unresolved_goals is false",)
        elif not state.interface.actions():
            reason = "No action schemas are registered for planning."
            checks = ("registered action schema count is zero",)
        else:
            eligible = tuple(
                goal for goal in state.goals
                if goal.assessment is PropositionAssessment.UNKNOWN
                and _planning_pattern_for_goal(state, goal.proposition_id) is not None
            )
            if eligible:
                return OperationApplicabilityDiagnostic(
                    name, "UNREPORTED",
                    "The operation declined despite an unknown goal having a grounded planning pattern.",
                    (f"eligible unknown goal count is {len(eligible)}",),
                )
            reason = "No currently unknown goal has a grounded planning pattern."
            checks = ("eligible unknown goal count is zero",)
        return OperationApplicabilityDiagnostic(name, "NOT_APPLICABLE", reason, checks)

    if isinstance(operation, QueryPatternLookupOperation):
        if not state.task.query_patterns:
            reason = "The task contains no open-slot query patterns."
            checks = ("query pattern count is zero",)
        else:
            return OperationApplicabilityDiagnostic(
                name, "UNREPORTED",
                "The operation declined despite open-slot query patterns being present.",
                (f"query pattern count is {len(state.task.query_patterns)}",),
            )
        return OperationApplicabilityDiagnostic(name, "NOT_APPLICABLE", reason, checks)

    custom_diagnostic = getattr(operation, "diagnose_applicability", None)
    if callable(custom_diagnostic):
        diagnostic = custom_diagnostic(state)
        if (
            isinstance(diagnostic, OperationApplicabilityDiagnostic)
            and diagnostic.operation == name
        ):
            return diagnostic
        return OperationApplicabilityDiagnostic(
            name,
            "UNREPORTED",
            "The custom applicability diagnostic returned an invalid record.",
            ("diagnose_applicability did not return a matching OperationApplicabilityDiagnostic",),
        )

    return OperationApplicabilityDiagnostic(
        name,
        "UNREPORTED",
        "The operation returned no proposal and provides no structured non-applicability explanation.",
        ("no proposal was returned", "no built-in or custom diagnostic applies"),
    )


