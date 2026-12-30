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


class ReasoningController:
    """Select and sequence bounded operations without owning inference logic."""

    def __init__(
        self,
        interface: DeveloperInterface,
        operations: tuple[ReasoningOperation, ...] | None = None,
    ) -> None:
        self.interface = interface
        self.operations = (
            (
                EvidenceContrastOperation(),
                RegisteredRuleInferenceOperation(),
                RuleDiscoveryOperation(),
                AbductiveExplanationOperation(),
                GoalPlanningOperation(),
                QueryPatternLookupOperation(),
            )
            if operations is None
            else operations
        )
        names = [operation.name for operation in self.operations]
        if len(names) != len(set(names)):
            raise ValueError("reasoning operation names must be unique")

    def review_feedback(self, feedback: FeedbackRecord) -> CorrectionReview:
        """Analyze a recorded correction and nearby claims without accepting it."""
        if feedback not in self.interface.workspace.adaptation.feedback:
            raise ValueError("feedback must be recorded before it can be reviewed")

        core = self.interface.workspace.reasoner.core
        actual_id = PropositionId(feedback.actual_proposition_id)
        actual = core.get_proposition(actual_id)
        if actual is None:
            raise RuntimeError(f"feedback target disappeared: {actual_id}")
        challenge = next(
            (
                item
                for item in core.evidence_for(actual_id)
                if str(item.id) == feedback.challenging_evidence_id
            ),
            None,
        )
        if challenge is None or challenge.stance is not EvidenceStance.CHALLENGES:
            raise RuntimeError(
                f"feedback challenge evidence is missing or inconsistent: {feedback.challenging_evidence_id}"
            )

        corrected_analysis = None
        if feedback.corrected_proposition_id is not None:
            corrected_id = PropositionId(feedback.corrected_proposition_id)
            corrected = core.get_proposition(corrected_id)
            if corrected is None:
                raise RuntimeError(f"corrected proposition disappeared: {corrected_id}")
            supporting = next(
                (
                    item
                    for item in core.evidence_for(corrected_id)
                    if str(item.id) == feedback.supporting_evidence_id
                ),
                None,
            )
            if supporting is None or supporting.stance is not EvidenceStance.SUPPORTS:
                raise RuntimeError(
                    "feedback correction evidence is missing or inconsistent: "
                    f"{feedback.supporting_evidence_id}"
                )
            corrected_analysis = self.interface.analyze_error(corrected_id)

        related_claims = tuple(
            GoalAssessment(
                str(proposition.id),
                core.assessment_for(proposition.id),
                self.interface.workspace.reasoner.explainability(
                    proposition.id
                ).steps,
            )
            for proposition in core.propositions()
            if proposition.context == actual.context
            and proposition.subject == actual.subject
            and proposition.predicate.casefold() == actual.predicate.casefold()
            and proposition.scope is actual.scope
            and proposition.quantification is actual.quantification
            and proposition.polarity is Polarity.POSITIVE
        )
        original_analysis = self.interface.analyze_error(actual_id)
        current_trace = snapshot_reasoning_trace(
            self.interface.workspace.reasoner,
            actual_id,
        )
        if feedback.previous_analysis is None:
            change_summary = (
                "No pre-feedback analysis was preserved, so the change in assessment cannot be compared."
            )
        else:
            change_summary = (
                f"Original assessment changed from "
                f"{feedback.previous_analysis.assessment.value} to "
                f"{original_analysis.assessment.value} after feedback was recorded."
            )
        trace_changes = _trace_changes(feedback.previous_trace, current_trace)
        root_cause_candidates = _potential_reasoning_errors(
            self.interface,
            feedback,
            current_trace,
        )
        rule_validations = _validate_feedback_rules(
            self.interface,
            feedback,
        )
        prior_ratings_by_id: dict[str, CorrectionDiagnosisRating] = {}
        for candidate in root_cause_candidates:
            for rating in self.interface.workspace.adaptation.correction_diagnosis_precedents(
                candidate.kind,
                candidate.rule_name,
            ):
                prior_ratings_by_id[rating.rating_id] = rating

        if corrected_analysis is not None:
            recommendation = (
                "The proposed correction currently has direct support. Review the original derivation and related claims; no claim was automatically accepted or withdrawn."
                if corrected_analysis.assessment is PropositionAssessment.SUPPORTED
                else "The proposed correction is not currently supported. Gather or review evidence before revising the original conclusion."
            )
        else:
            recommendation = (
                "The original claim is challenged without a replacement. Review its provenance and seek evidence; do not infer a corrected value."
            )
        return CorrectionReview(
            feedback,
            feedback.previous_analysis,
            feedback.previous_trace,
            original_analysis,
            current_trace,
            corrected_analysis,
            related_claims,
            root_cause_candidates,
            rule_validations,
            change_summary,
            trace_changes,
            recommendation,
            tuple(
                prior_ratings_by_id[key]
                for key in sorted(prior_ratings_by_id)
            ),
        )

    def record_review_candidate_rating(
        self,
        review: CorrectionReview,
        candidate: PotentialReasoningError,
        reward: float,
        *,
        rating_id: str,
        reviewer: str,
        notes: str | None = None,
    ) -> CorrectionDiagnosisRating:
        """Retain explicit feedback about a diagnostic lead, without applying it."""
        if review.feedback not in self.interface.workspace.adaptation.feedback:
            raise ValueError("review feedback must be recorded in this workspace")
        fresh_review = self.review_feedback(review.feedback)
        if candidate not in fresh_review.root_cause_candidates:
            raise ValueError("diagnostic candidate is stale or not part of this review")
        previous_trace = review.feedback.previous_trace
        if previous_trace is None:
            raise ValueError("diagnostic rating requires a saved pre-feedback trace")
        root = next(
            (
                node for node in previous_trace.nodes
                if node.proposition_id == previous_trace.root_proposition_id
            ),
            None,
        )
        if root is None:
            raise ValueError("diagnostic rating trace has no root proposition")
        return self.interface.workspace.adaptation.record_correction_diagnosis_rating(
            rating_id,
            review.feedback.challenging_evidence_id,
            candidate.kind,
            candidate.proposition_id,
            candidate.derivation_id,
            candidate.rule_name,
            root.context,
            reward,
            reviewer=reviewer,
            evidence_ids=candidate.evidence_ids,
            notes=notes,
        )

    def test_rule_revision(
        self,
        feedback: FeedbackRecord,
        revised_rule: TripleRule,
        *,
        max_conclusions: int = 100,
        generated_examples: int = 10,
    ) -> RuleRevisionTestResult:
        """Test a proposed rule revision in a disposable copy of the workspace."""
        if feedback not in self.interface.workspace.adaptation.feedback:
            raise ValueError("feedback must be recorded before a rule revision can be tested")
        if max_conclusions < 1:
            raise ValueError("maximum test conclusions must be positive")
        if not 1 <= generated_examples <= 20:
            raise ValueError("generated example count must be between 1 and 20")

        previous_trace = feedback.previous_trace
        if previous_trace is None:
            raise ValueError("feedback has no preserved reasoning trace")
        implicated_rule_names = {
            derivation.rule
            for node in previous_trace.nodes
            for derivation in node.derivations
        }
        saved_definitions = dict(feedback.previous_rule_definitions)
        if revised_rule.name not in implicated_rule_names or revised_rule.name not in saved_definitions:
            raise ValueError(
                "revised rule must match a rule in the feedback-time derivation"
            )

        raw_definition = json.loads(saved_definitions[revised_rule.name])
        if not isinstance(raw_definition, dict):
            raise RuntimeError(
                f"saved rule definition is invalid: {revised_rule.name}"
            )
        original_rule = TripleRule.from_dict(raw_definition)
        core = self.interface.workspace.reasoner.core
        target = core.get_proposition(
            PropositionId(feedback.actual_proposition_id)
        )
        if target is None:
            raise RuntimeError(
                f"feedback target disappeared: {feedback.actual_proposition_id}"
            )

        def finish(result: RuleRevisionTestResult) -> RuleRevisionTestResult:
            self.interface.workspace.adaptation.record_rule_revision_test(
                RuleRevisionTestRecord(
                    feedback.challenging_evidence_id,
                    revised_rule.name,
                    json.dumps(
                        revised_rule.to_dict(),
                        sort_keys=True,
                        separators=(",", ":"),
                    ),
                    result.evaluated,
                    result.conclusion_count,
                    result.conclusions,
                    result.directly_supported_prediction_ids,
                    result.counterexample_proposition_ids,
                    result.inconclusive_predictions,
                    result.generated_example_results,
                    result.truncated,
                    result.note,
                    result.related_rule_results,
                    result.held_out_results,
                )
            )
            return result

        if not _rules_scoped_to((revised_rule,), target.context):
            return finish(RuleRevisionTestResult(
                revised_rule.name,
                False,
                0,
                (),
                (),
                (),
                (),
                (),
                (),
                False,
                "Revision was not tested because its patterns are not all explicitly scoped to the feedback context.",
            ))
        current_rule = next(
            (
                rule
                for rule in self.interface.rules()
                if rule.name == original_rule.name
            ),
            None,
        )
        if current_rule != original_rule:
            return finish(RuleRevisionTestResult(
                revised_rule.name,
                False,
                0,
                (),
                (),
                (),
                (),
                (),
                (),
                False,
                "Revision was not tested because the feedback-time rule is no longer registered unchanged.",
            ))

        sandbox = TripleReasoner.from_dict(
            self.interface.workspace.reasoner.to_dict()
        )
        sandbox.core.remove_rule_engine_derivations(
            (revised_rule.name,),
            context_scope=(target.context,),
        )
        results = TripleRuleEngine(sandbox).apply(
            revised_rule,
            max_new=max_conclusions + 1,
        )
        truncated = len(results) > max_conclusions
        tested_results = results[:max_conclusions]
        existing_predictions = tuple(
            existing
            for result in tested_results
            if (existing := _matching_proposition(core, result.conclusion))
            is not None
        )
        predicted_ids = tuple(
            str(proposition.id) for proposition in dict.fromkeys(existing_predictions)
        )
        direct_support_ids = tuple(
            str(proposition.id)
            for proposition in dict.fromkeys(existing_predictions)
            if _has_direct_support(core, proposition.id)
        )
        counterexample_ids = tuple(
            sorted(
                {
                    str(candidate.id)
                    for result in tested_results
                    for candidate in core.propositions()
                    if _are_opposite_claims(candidate, result.conclusion)
                    and core.assessment_for(candidate.id)
                    is PropositionAssessment.SUPPORTED
                    and _has_direct_support(core, candidate.id)
                }
            )
        )
        inconclusive_predictions = tuple(
            _render_proposition(sandbox, result.conclusion.id)
            for result in tested_results
            if not (
                (existing := _matching_proposition(core, result.conclusion))
                is not None
                and _has_direct_support(core, existing.id)
            )
            and not any(
                _are_opposite_claims(candidate, result.conclusion)
                and core.assessment_for(candidate.id)
                is PropositionAssessment.SUPPORTED
                and _has_direct_support(core, candidate.id)
                for candidate in core.propositions()
            )
        )
        generated_results = _test_generated_rule_examples(
            self.interface,
            revised_rule,
            target.context,
            generated_examples,
        )
        related_rule_results = _compare_related_rule_predictions(
            self.interface,
            original_rule,
            revised_rule,
            target.context,
            max_conclusions=max_conclusions,
        )
        held_out_results = _test_held_out_predictions(
            self.interface,
            revised_rule,
            target.context,
            direct_support_ids,
            max_conclusions=max_conclusions,
        )
        return finish(RuleRevisionTestResult(
            revised_rule.name,
            True,
            len(tested_results),
            tuple(
                _render_proposition(sandbox, result.conclusion.id)
                for result in tested_results
            ),
            predicted_ids,
            direct_support_ids,
            counterexample_ids,
            inconclusive_predictions,
            generated_results,
            truncated,
            "Revision was tested against existing supported/inferred premises in an isolated copy. Direct support and opposite-claim matches are evidence checks, not approval; inconclusive predictions remain unresolved, and the proposed rule was not installed. Related-rule results compare bounded isolated replays of predicate-connected rules. Held-out results remove each target conclusion's evidence and derivations before reapplying the proposed rule.",
            related_rule_results,
            held_out_results,
        ))

    def run(
        self, task: ReasoningTask, *, task_id: str | None = None
    ) -> ReasoningReport:
        """Run and persist a task summary that can be inspected or resumed."""
        self._validate_task(task)
        stable_id = str(uuid4()) if task_id is None else task_id
        task_record = {
            "objective": task.objective,
            "goal_ids": list(task.goal_ids),
            "context": task.context,
            "focus_referents": list(task.focus_referents),
            "max_steps": task.max_steps,
            "max_inferences": task.max_inferences,
            "explain_supported_goals": task.explain_supported_goals,
            "plan_unresolved_goals": task.plan_unresolved_goals,
            "query_patterns": [
                {
                    "subject": item.subject,
                    "predicate": item.predicate,
                    "object": item.object,
                    "predicate_any": list(item.predicate_any),
                }
                for item in task.query_patterns
            ],
        }
        run_number = self.interface.begin_reasoning_run(stable_id, task_record)

        def checkpoint(progress: dict[str, object]) -> None:
            self.interface.record_reasoning_run(
                stable_id,
                task_record,
                progress,
                run_number=run_number,
            )

        report = self._run(task, checkpoint=checkpoint)
        report = replace(report, task_id=stable_id)
        self.interface.record_reasoning_run(
            stable_id,
            task_record,
            {
                "status": report.status.value,
                "stop_reason": report.stop_reason.value,
                "adequacy": {
                    "status": report.adequacy.status.value,
                    "resolved_goal_ids": list(report.adequacy.resolved_goal_ids),
                    "unresolved_goal_ids": list(report.adequacy.unresolved_goal_ids),
                    "unresolved_query_count": report.adequacy.unresolved_query_count,
                    "unresolved_query_descriptions": list(report.adequacy.unresolved_query_descriptions),
                    "limitations": list(report.adequacy.limitations),
                },
                "selection_records": [
                    {
                        "selected_operation": item.selected_operation,
                        "rationale": item.rationale,
                        "applicability_diagnostics": [
                            {
                                "operation": diagnostic.operation,
                                "status": diagnostic.status,
                                "reason": diagnostic.reason,
                                "checked_conditions": list(diagnostic.checked_conditions),
                            }
                            for diagnostic in item.applicability_diagnostics
                        ],
                        "candidates": [
                            {
                                "name": candidate.name,
                                "rationale": candidate.rationale,
                                "expected_progress": candidate.expected_progress,
                                "relevance": candidate.relevance,
                                "risk": candidate.risk,
                                "cost": candidate.cost,
                                "base_utility": candidate.base_utility,
                                "feedback_count": candidate.feedback_count,
                                "feedback_mean_reward": candidate.feedback_mean_reward,
                                "feedback_adjustment": candidate.feedback_adjustment,
                                "final_utility": candidate.final_utility,
                            }
                            for candidate in item.candidates
                        ],
                    }
                    for item in report.selection_records
                ],
                "goals": [
                    {
                        "proposition_id": item.proposition_id,
                        "assessment": item.assessment.value,
                        "explanation": list(item.explanation),
                    }
                    for item in report.goals
                ],
                "steps": [
                    {
                        "operation": item.operation,
                        "rationale": item.rationale,
                        "utility": item.utility,
                        "summary": item.summary,
                        "made_progress": item.made_progress,
                        "feedback_count": item.feedback_count,
                        "feedback_mean_reward": item.feedback_mean_reward,
                        "feedback_scope": item.feedback_scope,
                    }
                    for item in report.steps
                ],
                "unresolved_goal_ids": list(report.unresolved_goal_ids),
                "query_results": [
                    {
                        "pattern": {
                            "subject": item.pattern.subject,
                            "predicate": item.pattern.predicate,
                            "object": item.pattern.object,
                        },
                        "matches": [
                            {
                                "proposition_id": match.proposition_id,
                                "claim": match.claim,
                                "assessment": match.assessment.value,
                                "evidence": [list(pair) for pair in match.evidence],
                                "explanation": list(match.explanation),
                                "source_reliability_note": match.source_reliability_note,
                                "source_profiles": [
                                    {
                                        "source": profile.source,
                                        "evidence_ids": list(profile.evidence_ids),
                                        "stances": list(profile.stances),
                                        "origins": list(profile.origins),
                                        "confidence_values": list(profile.confidence_values),
                                        "contents": list(profile.contents),
                                        "reliability_review_count": profile.reliability_review_count,
                                        "reliability_mean_reward": profile.reliability_mean_reward,
                                        "reliability_scope": profile.reliability_scope,
                                        "reliability_review_ids": list(profile.reliability_review_ids),
                                    }
                                    for profile in match.source_profiles
                                ],
                            }
                            for match in item.matches
                        ],
                        "resolved": item.resolved,
                        "next_question": item.next_question,
                    }
                    for item in report.query_results
                ],
                "unresolved_query_patterns": [
                    {
                        "subject": item.subject,
                        "predicate": item.predicate,
                        "object": item.object,
                    }
                    for item in report.unresolved_query_patterns
                ],
                "information_gaps": [
                    {
                        "proposition_id": item.proposition_id,
                        "assessment": item.assessment.value,
                        "evidence": [list(pair) for pair in item.evidence],
                        "next_question": item.next_question,
                        "source_reliability_note": item.source_reliability_note,
                        "source_profiles": [
                            {
                                "source": profile.source,
                                "evidence_ids": list(profile.evidence_ids),
                                "stances": list(profile.stances),
                                "origins": list(profile.origins),
                                "confidence_values": list(profile.confidence_values),
                                "contents": list(profile.contents),
                                "reliability_review_count": profile.reliability_review_count,
                                "reliability_mean_reward": profile.reliability_mean_reward,
                                "reliability_scope": profile.reliability_scope,
                                "reliability_review_ids": list(profile.reliability_review_ids),
                            }
                            for profile in item.source_profiles
                        ],
                    }
                    for item in report.information_gaps
                ],
            },
            run_number=run_number,
        )
        return report

    def resume(self, task_id: str) -> ReasoningReport:
        """Reassess current knowledge and continue a previously saved task."""
        record = self.interface.reasoning_task(task_id)
        raw = record["task"]
        if not isinstance(raw, dict):
            raise RuntimeError("saved reasoning task definition is invalid")
        task = ReasoningTask(
            str(raw["objective"]),
            tuple(str(item) for item in raw["goal_ids"]),
            raw["context"],
            tuple(str(item) for item in raw.get("focus_referents", [])),
            int(raw.get("max_steps", 8)),
            int(raw.get("max_inferences", 1_000)),
            bool(raw.get("explain_supported_goals", False)),
            bool(raw.get("plan_unresolved_goals", False)),
            tuple(
                ReasoningQueryPattern(
                    item.get("subject"), item.get("predicate"), item.get("object"),
                    tuple(item.get("predicate_any", [])),
                )
                for item in raw.get("query_patterns", [])
            ),
        )
        self.interface.mark_unfinished_reasoning_runs_interrupted(task_id)
        return self.run(task, task_id=task_id)

    def _operation_feedback(
        self,
        task: ReasoningTask,
        operation_name: str,
    ) -> tuple[int, float, str]:
        count, score, scope = self.interface.workspace.adaptation.reasoning_feedback_value(
            context=task.context or "__unscoped__",
            action=f"reasoning-operation:{operation_name}",
            strategy="reasoning-controller-v1",
        )
        if scope == "exact rule":
            scope = "exact operation"
        elif scope == "strategy":
            scope = "controller strategy"
        return count, float(score), scope

    def _run(
        self,
        task: ReasoningTask,
        *,
        checkpoint: Callable[[dict[str, object]], None] | None = None,
    ) -> ReasoningReport:
        self._validate_task(task)
        completed: set[str] = set()
        steps: list[ReasoningStep] = []
        contrasts: list[EvidenceContrast] = []
        discovered_rules: list[DeliberatedRule] = []
        abductive_candidates: list[AbductiveCandidate] = []
        plans: list[ReasoningPlan] = []
        query_results: list[QueryPatternResult] = []
        inference_incomplete = False
        selection_records: list[OperationSelectionRecord] = []

        def persist_progress(current_goals: tuple[GoalAssessment, ...]) -> None:
            if checkpoint is None:
                return
            partial_gaps = self._information_gaps(task, current_goals)
            checkpoint(
                {
                    "status": "RUNNING",
                    "stop_reason": "IN_PROGRESS",
                    "selection_records": [
                        {
                            "selected_operation": item.selected_operation,
                            "rationale": item.rationale,
                            "applicability_diagnostics": [
                                {
                                    "operation": diagnostic.operation,
                                    "status": diagnostic.status,
                                    "reason": diagnostic.reason,
                                    "checked_conditions": list(diagnostic.checked_conditions),
                                }
                                for diagnostic in item.applicability_diagnostics
                            ],
                            "candidates": [
                                {
                                    "name": candidate.name,
                                    "base_utility": candidate.base_utility,
                                    "feedback_adjustment": candidate.feedback_adjustment,
                                    "final_utility": candidate.final_utility,
                                }
                                for candidate in item.candidates
                            ],
                        }
                        for item in selection_records
                    ],
                    "goals": [
                        {
                            "proposition_id": item.proposition_id,
                            "assessment": item.assessment.value,
                            "explanation": list(item.explanation),
                        }
                        for item in current_goals
                    ],
                    "steps": [
                        {
                            "operation": item.operation,
                            "rationale": item.rationale,
                            "utility": item.utility,
                            "summary": item.summary,
                            "made_progress": item.made_progress,
                            "feedback_count": item.feedback_count,
                            "feedback_mean_reward": item.feedback_mean_reward,
                            "feedback_scope": item.feedback_scope,
                        }
                        for item in steps
                    ],
                    "unresolved_goal_ids": [
                        item.proposition_id
                        for item in current_goals
                        if item.assessment
                        not in {
                            PropositionAssessment.SUPPORTED,
                            PropositionAssessment.INFERRED,
                        }
                    ],
                    "query_results": [
                        {
                            "pattern": {
                                "subject": item.pattern.subject,
                                "predicate": item.pattern.predicate,
                                "object": item.pattern.object,
                                "predicate_any": list(item.pattern.predicate_any),
                            },
                            "matches": [
                                {
                                    "proposition_id": match.proposition_id,
                                    "claim": match.claim,
                                    "assessment": match.assessment.value,
                                    "evidence": [list(pair) for pair in match.evidence],
                                }
                                for match in item.matches
                            ],
                            "resolved": item.resolved,
                            "next_question": item.next_question,
                        }
                        for item in query_results
                    ],
                    "information_gaps": [
                        {
                            "proposition_id": gap.proposition_id,
                            "assessment": gap.assessment.value,
                            "evidence": [list(pair) for pair in gap.evidence],
                            "next_question": gap.next_question,
                        }
                        for gap in partial_gaps
                    ],
                }
            )

        while True:
            goals = self._assess_goals(task)
            state = ReasoningState(
                self.interface, task, goals, frozenset(completed)
            )
            operation_evaluations = [
                (
                    operation,
                    proposal := operation.propose(state),
                    _operation_applicability_diagnostic(
                        operation, state, proposal
                    ),
                )
                for operation in self.operations
            ]
            applicability_diagnostics = tuple(
                item[2] for item in operation_evaluations
            )
            proposals = [
                (proposal, operation)
                for operation, proposal, _diagnostic in operation_evaluations
                if proposal is not None and operation.name not in completed
            ]
            if not proposals:
                selection_records.append(OperationSelectionRecord(
                    (),
                    None,
                    "No registered operation declared itself applicable to the current task state.",
                    applicability_diagnostics,
                ))
                break

            evaluated_proposals = []
            for proposal, operation in proposals:
                count, mean_reward, scope = self._operation_feedback(
                    task, proposal.name
                )
                adjustment = 0.1 * mean_reward if count else 0.0
                evaluated_proposals.append(
                    (
                        proposal,
                        operation,
                        proposal.utility + adjustment,
                        count,
                        mean_reward if count else None,
                        scope,
                    )
                )
            candidate_scores = tuple(
                OperationCandidateScore(
                    item[0].name,
                    item[0].rationale,
                    item[0].expected_progress,
                    item[0].relevance,
                    item[0].risk,
                    item[0].cost,
                    item[0].utility,
                    item[3],
                    item[4],
                    item[2] - item[0].utility,
                    item[2],
                )
                for item in sorted(
                    evaluated_proposals,
                    key=lambda value: (-value[2], value[0].name),
                )
            )
            if len(steps) >= task.max_steps:
                selection_records.append(OperationSelectionRecord(
                    candidate_scores,
                    None,
                    "Useful operations remained applicable, but the task step budget was exhausted before another could run.",
                    applicability_diagnostics,
                ))
                return self._report(
                    task,
                    goals,
                    contrasts,
                    steps,
                    ReasoningStatus.BUDGET_EXHAUSTED,
                    StopReason.STEP_BUDGET_EXHAUSTED,
                    discovered_rules,
                    abductive_candidates,
                    plans,
                    query_results,
                    selection_records,
                )

            (
                proposal,
                selected,
                selected_utility,
                feedback_count,
                feedback_mean_reward,
                feedback_scope,
            ) = max(
                evaluated_proposals,
                key=lambda item: (
                    item[2],
                    item[0].relevance,
                    item[0].expected_progress,
                    item[0].name,
                ),
            )
            selection_records.append(OperationSelectionRecord(
                candidate_scores,
                selected.name,
                "Selected the highest adjusted utility; ties are resolved by relevance, expected progress, then operation name.",
                applicability_diagnostics,
            ))
            step_rationale = (
                proposal.rationale
                if not feedback_count
                else (
                    f"{proposal.rationale} Historical evaluator feedback: "
                    f"{feedback_count} rating(s), mean reward "
                    f"{feedback_mean_reward:.3f} ({feedback_scope}); "
                    "bounded selection adjustment applied."
                )
            )
            steps.append(
                ReasoningStep(
                    selected.name,
                    step_rationale,
                    selected_utility,
                    "Operation started; outcome not yet recorded.",
                    False,
                    feedback_count,
                    feedback_mean_reward,
                    feedback_scope,
                )
            )
            persist_progress(goals)
            try:
                outcome = selected.execute(state)
            except Exception as error:
                steps[-1] = ReasoningStep(
                    selected.name,
                    step_rationale,
                    selected_utility,
                    f"Operation failed ({type(error).__name__}); no outcome was recorded.",
                    False,
                    feedback_count,
                    feedback_mean_reward,
                    feedback_scope,
                )
                persist_progress(goals)
                raise
            completed.add(selected.name)
            contrasts.extend(outcome.contrasts)
            discovered_rules.extend(outcome.discovered_rules)
            abductive_candidates.extend(outcome.abductive_candidates)
            plans.extend(outcome.plans)
            query_results.extend(outcome.query_results)
            if outcome.inference is not None and not outcome.inference.converged:
                inference_incomplete = True
            updated_goals = self._assess_goals(task)
            made_progress = self._goal_progress(goals, updated_goals)
            if outcome.contrasts:
                made_progress = True
            if outcome.discovered_rules:
                made_progress = True
            if outcome.abductive_candidates:
                made_progress = True
            if any(item.result.found for item in outcome.plans):
                made_progress = True
            if outcome.inference is not None and outcome.inference.inferences:
                made_progress = True
            if outcome.query_results:
                made_progress = True
            steps[-1] = ReasoningStep(
                selected.name,
                step_rationale,
                selected_utility,
                outcome.summary,
                made_progress,
                feedback_count,
                feedback_mean_reward,
                feedback_scope,
            )
            persist_progress(updated_goals)
            if inference_incomplete:
                break
            if updated_goals and all(
                item.assessment
                in {PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED}
                for item in updated_goals
            ) and (
                not task.query_patterns
                or "lookup_goal_patterns" in completed
            ):
                break

        final_goals = self._assess_goals(task)
        unresolved = tuple(
            item.proposition_id
            for item in final_goals
            if item.assessment
            not in {PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED}
        )
        query_results_by_pattern = {item.pattern: item for item in query_results}
        unresolved_patterns = tuple(
            pattern
            for pattern in task.query_patterns
            if pattern not in query_results_by_pattern
            or not query_results_by_pattern[pattern].resolved
        )
        if inference_incomplete:
            status = ReasoningStatus.BUDGET_EXHAUSTED
            stop_reason = StopReason.OPERATION_BUDGET_EXHAUSTED
        elif not unresolved and not unresolved_patterns:
            status = ReasoningStatus.COMPLETE
            stop_reason = StopReason.ALL_GOALS_SUPPORTED
        else:
            status = ReasoningStatus.UNRESOLVED
            stop_reason = StopReason.NO_APPLICABLE_OPERATION
        return self._report(
            task,
            final_goals,
            contrasts,
            steps,
            status,
            stop_reason,
            discovered_rules,
            abductive_candidates,
            plans,
            query_results,
            selection_records,
        )

    def _validate_task(self, task: ReasoningTask) -> None:
        core = self.interface.workspace.reasoner.core
        for proposition_id in task.goal_ids:
            proposition = core.get_proposition(PropositionId(proposition_id))
            if proposition is None:
                raise KeyError(f"unknown goal proposition ID: {proposition_id}")
            if proposition.context != task.context:
                raise ValueError(
                    "each goal proposition context must match the reasoning task context"
                )
        for referent_id in task.focus_referents:
            core.resolve_referent(referent_id)

    def _assess_goals(self, task: ReasoningTask) -> tuple[GoalAssessment, ...]:
        reasoner = self.interface.workspace.reasoner
        assessments = []
        for raw_id in task.goal_ids:
            proposition_id = PropositionId(raw_id)
            explanation = reasoner.explainability(proposition_id)
            assessments.append(
                GoalAssessment(
                    raw_id,
                    self.interface.inspect(proposition_id).assessment,
                    explanation.steps,
                )
            )
        return tuple(assessments)

    @staticmethod
    def _goal_progress(
        before: tuple[GoalAssessment, ...],
        after: tuple[GoalAssessment, ...],
    ) -> bool:
        return any(
            previous.assessment
            not in {PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED}
            and current.assessment
            in {PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED}
            for previous, current in zip(before, after, strict=True)
        )

    def _report(
        self,
        task: ReasoningTask,
        goals: tuple[GoalAssessment, ...],
        contrasts: list[EvidenceContrast],
        steps: list[ReasoningStep],
        status: ReasoningStatus,
        stop_reason: StopReason,
        discovered_rules: list[DeliberatedRule],
        abductive_candidates: list[AbductiveCandidate],
        plans: list[ReasoningPlan],
        query_results: list[QueryPatternResult],
        selection_records: list[OperationSelectionRecord],
    ) -> ReasoningReport:
        unresolved = tuple(
            item.proposition_id
            for item in goals
            if item.assessment
            not in {PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED}
        )
        query_results_by_pattern = {item.pattern: item for item in query_results}
        unresolved_patterns = tuple(
            pattern
            for pattern in task.query_patterns
            if pattern not in query_results_by_pattern
            or not query_results_by_pattern[pattern].resolved
        )
        return ReasoningReport(
            task.objective,
            status,
            stop_reason,
            goals,
            tuple(contrasts),
            tuple(steps),
            unresolved,
            self._information_gaps(task, goals),
            tuple(discovered_rules),
            tuple(abductive_candidates),
            tuple(plans),
            None,
            tuple(query_results),
            unresolved_patterns,
            tuple(selection_records),
            self._adequacy_review(
                status, stop_reason, goals, unresolved_patterns, query_results
            ),
        )

    @staticmethod
    def _adequacy_review(
        status: ReasoningStatus,
        stop_reason: StopReason,
        goals: tuple[GoalAssessment, ...],
        unresolved_patterns: tuple[ReasoningQueryPattern, ...],
        query_results: list[QueryPatternResult],
    ) -> ReasoningAdequacyReview:
        resolved_ids = tuple(
            item.proposition_id
            for item in goals
            if item.assessment in {
                PropositionAssessment.SUPPORTED,
                PropositionAssessment.INFERRED,
            }
        )
        unresolved_ids = tuple(
            item.proposition_id
            for item in goals
            if item.assessment not in {
                PropositionAssessment.SUPPORTED,
                PropositionAssessment.INFERRED,
            }
        )
        assessments = {item.assessment for item in goals}
        unresolved_results = tuple(
            item for item in query_results if not item.resolved
        )
        query_assessments = {
            match.assessment
            for result in unresolved_results
            for match in result.matches
        }
        query_has_supported_dispute = any(
            result.matches
            and all(
                match.assessment in {
                    PropositionAssessment.SUPPORTED,
                    PropositionAssessment.INFERRED,
                }
                for match in result.matches
            )
            for result in unresolved_results
        )
        all_assessments = assessments | query_assessments
        if status is ReasoningStatus.BUDGET_EXHAUSTED:
            adequacy_status = ReasoningAdequacyStatus.BUDGET_EXHAUSTED
        elif status is ReasoningStatus.COMPLETE:
            adequacy_status = ReasoningAdequacyStatus.TASK_CRITERIA_MET
        elif (
            PropositionAssessment.CONFLICTING in all_assessments
            or query_has_supported_dispute
        ):
            adequacy_status = ReasoningAdequacyStatus.CONFLICTING_EVIDENCE
        elif PropositionAssessment.CHALLENGED in all_assessments:
            adequacy_status = ReasoningAdequacyStatus.CHALLENGED_EVIDENCE
        elif unresolved_ids or any(result.matches for result in unresolved_results):
            adequacy_status = ReasoningAdequacyStatus.UNRESOLVED_EVIDENCE
        else:
            adequacy_status = ReasoningAdequacyStatus.SEARCH_EXHAUSTED
        descriptions = tuple(
            " ".join(
                value or "?"
                for value in (
                    pattern.subject,
                    pattern.predicate or "|".join(pattern.predicate_any) or None,
                    pattern.object,
                )
            )
            for pattern in unresolved_patterns
        )
        return ReasoningAdequacyReview(
            adequacy_status,
            resolved_ids,
            unresolved_ids,
            len(unresolved_patterns),
            descriptions,
            stop_reason,
        )

    def _information_gaps(
        self,
        task: ReasoningTask,
        goals: tuple[GoalAssessment, ...],
    ) -> tuple[InformationGap, ...]:
        core = self.interface.workspace.reasoner.core
        gaps: list[InformationGap] = []
        for goal in goals:
            if goal.assessment not in {
                PropositionAssessment.UNKNOWN,
                PropositionAssessment.CHALLENGED,
                PropositionAssessment.CONFLICTING,
            }:
                continue
            proposition = core.get_proposition(PropositionId(goal.proposition_id))
            if proposition is None:
                raise RuntimeError(
                    f"reasoning goal disappeared during execution: {goal.proposition_id}"
                )
            arguments = {
                argument.role: _referent_label(core, str(argument.referent))
                for argument in proposition.arguments
            }
            claim = (
                f"({arguments.get('SUBJECT', '?')} {proposition.predicate} "
                f"{arguments.get('OBJECT', '?')}"
            )
            extra_roles = sorted(set(arguments) - {"SUBJECT", "OBJECT"})
            if extra_roles:
                claim += "".join(
                    f" {role}={arguments[role]}" for role in extra_roles
                )
            claim += ")"
            evidence = tuple(
                (str(item.id), item.stance.value)
                for item in core.evidence_for(proposition.id)
            )
            evidence_by_source: dict[str, list[Evidence]] = {}
            for item in core.evidence_for(proposition.id):
                evidence_by_source.setdefault(item.source, []).append(item)
            source_profiles = tuple(
                _evidence_source_profile(
                    self.interface, source, records, task.context
                )
                for source, records in sorted(evidence_by_source.items())
            )
            source_reliability_note = _source_reliability_note(source_profiles)
            if goal.assessment is PropositionAssessment.UNKNOWN:
                next_question = f"What direct source or observation bears on {claim}?"
            elif goal.assessment is PropositionAssessment.CHALLENGED:
                next_question = f"What additional evidence could assess the challenge to {claim}?"
            else:
                next_question = f"Which sources should be reviewed to resolve conflicting evidence about {claim}?"
            gaps.append(
                InformationGap(
                    goal.proposition_id,
                    claim,
                    task.context,
                    goal.assessment,
                    evidence,
                    next_question,
                    source_profiles,
                    source_reliability_note,
                )
            )
        return tuple(gaps)



def _trace_changes(
    previous: ReasoningTraceSnapshot | None,
    current: ReasoningTraceSnapshot,
) -> tuple[str, ...]:
    if previous is None:
        return ("No pre-feedback provenance trace was preserved.",)

    changes: list[str] = []
    previous_nodes = {item.proposition_id: item for item in previous.nodes}
    current_nodes = {item.proposition_id: item for item in current.nodes}
    previous_root = previous_nodes.get(previous.root_proposition_id)
    current_root = current_nodes.get(current.root_proposition_id)
    if previous_root is not None and current_root is not None:
        if previous_root.assessment is not current_root.assessment:
            changes.append(
                f"Root assessment changed from {previous_root.assessment.value} to {current_root.assessment.value}."
            )

    previous_evidence = {
        evidence.id
        for node in previous.nodes
        for evidence in node.evidence
    }
    current_evidence = {
        evidence.id
        for node in current.nodes
        for evidence in node.evidence
    }
    added_evidence = tuple(sorted(current_evidence - previous_evidence))
    removed_evidence = tuple(sorted(previous_evidence - current_evidence))
    if added_evidence:
        changes.append(f"Evidence added since review baseline: {', '.join(added_evidence)}.")
    if removed_evidence:
        changes.append(f"Evidence no longer present: {', '.join(removed_evidence)}.")

    previous_derivations = {
        derivation.id
        for node in previous.nodes
        for derivation in node.derivations
    }
    current_derivations = {
        derivation.id
        for node in current.nodes
        for derivation in node.derivations
    }
    added_derivations = tuple(sorted(current_derivations - previous_derivations))
    removed_derivations = tuple(sorted(previous_derivations - current_derivations))
    if added_derivations:
        changes.append(
            f"Derivations added since review baseline: {', '.join(added_derivations)}."
        )
    if removed_derivations:
        changes.append(
            f"Derivations no longer present: {', '.join(removed_derivations)}."
        )
    return tuple(changes) or ("No provenance changes were detected.",)


def _potential_reasoning_errors(
    interface: DeveloperInterface,
    feedback: FeedbackRecord,
    current: ReasoningTraceSnapshot,
) -> tuple[PotentialReasoningError, ...]:
    previous = feedback.previous_trace
    if previous is None:
        return ()

    previous_nodes = {item.proposition_id: item for item in previous.nodes}
    current_nodes = {item.proposition_id: item for item in current.nodes}
    previous_rules = dict(feedback.previous_rule_definitions)
    current_rules = {
        rule.name: json.dumps(rule.to_dict(), sort_keys=True, separators=(",", ":"))
        for rule in interface.rules()
    }
    new_evidence_ids = {
        evidence.id
        for node in current.nodes
        for evidence in node.evidence
    } - {
        evidence.id
        for node in previous.nodes
        for evidence in node.evidence
    }
    findings: list[PotentialReasoningError] = []
    root = previous_nodes.get(previous.root_proposition_id)
    if root is None:
        return ()

    for derivation in root.derivations:
        rule_snapshot = previous_rules.get(derivation.rule)
        current_rule = current_rules.get(derivation.rule)
        if rule_snapshot is not None and current_rule is None:
            findings.append(
                PotentialReasoningError(
                    "RULE_NO_LONGER_REGISTERED",
                    root.proposition_id,
                    derivation.id,
                    derivation.rule,
                    (),
                    "The derivation used a rule that is not currently registered; this is a review lead, not proof the rule was invalid.",
                )
            )
        elif (
            rule_snapshot is not None
            and current_rule is not None
            and rule_snapshot != current_rule
        ):
            findings.append(
                PotentialReasoningError(
                    "RULE_DEFINITION_CHANGED",
                    root.proposition_id,
                    derivation.id,
                    derivation.rule,
                    (),
                    "The registered rule definition differs from its feedback-time snapshot; this does not establish that the earlier application was wrong.",
                )
            )

        for premise_id in derivation.premise_ids:
            before = previous_nodes.get(premise_id)
            after = current_nodes.get(premise_id)
            if before is None or after is None:
                continue
            if (
                before.assessment
                in {PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED}
                and after.assessment
                in {
                    PropositionAssessment.UNKNOWN,
                    PropositionAssessment.CHALLENGED,
                    PropositionAssessment.CONFLICTING,
                }
            ):
                premise_evidence = tuple(
                    evidence.id
                    for evidence in after.evidence
                    if evidence.id in new_evidence_ids
                )
                findings.append(
                    PotentialReasoningError(
                        "PREMISE_SUPPORT_CHANGED",
                        premise_id,
                        derivation.id,
                        derivation.rule,
                        premise_evidence,
                        f"A premise's assessment changed from {before.assessment.value} to {after.assessment.value}; review that premise and its new evidence before attributing the conclusion's error.",
                    )
                )

        if (
            not any(
                item.derivation_id == derivation.id
                for item in findings
            )
            and any(
                evidence.id == feedback.challenging_evidence_id
                for node in current.nodes
                for evidence in node.evidence
            )
        ):
            findings.append(
                PotentialReasoningError(
                    "DERIVATION_REVIEW_REQUIRED",
                    root.proposition_id,
                    derivation.id,
                    derivation.rule,
                    (feedback.challenging_evidence_id,),
                    "The derived conclusion was challenged while no premise-support change or rule-definition change was detected; review rule validity, exceptions, and missing conditions. This is not a root-cause finding.",
                )
            )
    return tuple(findings)



from eru.knowledge.core.reasoning_operations import (
    EvidenceContrastOperation,
    RegisteredRuleInferenceOperation,
    RuleDiscoveryOperation,
    AbductiveExplanationOperation,
    GoalPlanningOperation,
    QueryPatternLookupOperation,
    _operation_applicability_diagnostic,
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
from eru.knowledge.core.reasoning_rule_revision import (
    _validate_feedback_rules,
    _test_held_out_predictions,
    _compare_related_rule_predictions,
    _test_generated_rule_examples,
)
