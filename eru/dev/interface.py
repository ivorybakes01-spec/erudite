"""Typed Python developer interface over Eru's modular reasoning workspace."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
import json
from typing import Callable, Iterable

from eru.contracts.cbit import CBitInput, PropositionRecord
from eru.ethics.decision_integration import (
    EthicalDecisionCoordinator,
    EthicalDecisionResult,
)
from eru.ethics.deliberation import DeliberationCase
from eru.ethics.principles import MoralPrincipleRegistry
from eru.knowledge.core.uncertain_decisions import DecisionContext
from eru.knowledge.core.adaptation import (
    ActionValue,
    DecisionOutcome,
    ErrorAnalysis,
    FeedbackRecord,
    LearnedRuleCandidate,
    LearningGap,
    SourceReliabilityReview,
    snapshot_reasoning_trace,
)
from eru.knowledge.core.abduction import (
    AbductiveCandidate,
    abduce_supported_proposition,
)
from eru.knowledge.core.induction import InductiveCandidate, induce_supported_patterns
from eru.knowledge.core.relationship_pattern_discoverer import (
    RelationshipPattern,
    RelationshipPatternDiscovery,
    RelationshipPatternDiscoverer,
)
from eru.knowledge.core.relationship_pattern_validator import (
    RelationshipPatternValidation,
    RelationshipPatternValidator,
    RelationshipValidationStatus,
)
from eru.knowledge.core.planning import (
    ActionSchema,
    PlanResult,
    PlanningPattern,
    plan_to_goal,
    plan_to_goals,
)
from eru.knowledge.core.scenario_reasoner import (
    ScenarioAction,
    ScenarioChange,
    ScenarioReasoner,
    ScenarioRun,
    ScenarioState,
)
from eru.knowledge.core.planning_decisions import (
    DecisionEvaluation,
    GoalAgenda,
    GoalPlan,
    GoalRecord,
    MotivatedDecisionEvaluation,
    PlanOption,
    PlanRisk,
    ReplanReport,
    describe_replan,
    evaluate_decisions,
    evaluate_motivated_decisions as rank_motivated_decisions,
    evaluate_plan_risk,
    plan_agenda,
)
from eru.knowledge.core.uncertain_decisions import (
    UncertainAction,
    UncertainDecision,
    UncertainDecisionPolicy,
    evaluate_uncertain_actions as compare_uncertain_actions,
)
from eru.knowledge.core.quantity_units import unit_definition
from eru.knowledge.core.quantitative_reasoning import (
    QuantityComparison,
    QuantityResult,
    add_quantities,
    compare_quantities,
    ratio_quantities,
    subtract_quantities,
)
from eru.knowledge.core.spatial_reasoning import (
    SpatialComparison,
    compare_positions,
    point_within_region,
    regions_overlap,
)
from eru.knowledge.core.cbit_comparison import CBitComparison
from eru.knowledge.core.creativity import (
    ConceptAssociation,
    CreativeIdea,
    DesignCandidate,
    DesignEvaluation,
    HypotheticalScenario,
    InnovationAssessment,
)
from eru.knowledge.core.social_reasoning import (
    ConversationGuidance,
    ConversationOption,
    EmotionReading,
    IntentReading,
    NegotiationReport,
    PerspectiveRecord,
    ReputationRating,
    ReputationSummary,
    RelationshipRecord,
    SocialInferenceCandidate,
    SocialMemory,
)
from eru.knowledge.core.self_reasoning import (
    BeliefRevisionCandidate,
    BeliefRevisionReview,
    CapabilityDeclaration,
    CapabilityStatus,
    DecisionAssessment,
    DecisionReflection,
    MotivationRecord,
    SelfReflectionReport,
    SelfModelCandidate,
)
from eru.knowledge.core.emotional_reasoning import (
    AffectValence,
    EmotionalInterpretation,
    EmotionalStateRecord,
    MotivationConflict,
    MotivationKind,
    MotivationRecord as AffectiveMotivationRecord,
    PreferenceRecord,
    RegulationSuggestion,
)
from eru.knowledge.core.communication import (
    CommunicationMode,
    CommunicationPlan,
    CommunicationTiming,
    FactualDraft,
    FactualResponse,
)
from eru.knowledge.core.hypotheses import (
    HypothesisComparison,
    HypothesisStatus,
    SemanticHypothesis,
)
from eru.knowledge.core.reasoning_workspace import (
    CBitObservation,
    ReasoningWorkspace,
)
from eru.knowledge.core.semantic_core import (
    Argument,
    CBit,
    ConceptId,
    Evidence,
    EvidenceId,
    EvidenceOrigin,
    EvidenceStance,
    FrequencyQualifier,
    KnowledgeStatus,
    Polarity,
    Proposition,
    PropositionAssessment,
    PropositionId,
    PrevalenceQualifier,
    Quantification,
    QuantityMeasurement,
    Scope,
    SpatialPosition,
    SpatialRegion,
    StructuredData,
)
from eru.knowledge.core.triple_reasoner import (
    EvidenceSummary,
    ExplanationReport,
    PolarityConflict,
)
from eru.knowledge.core.unary_property_rules import (
    UnaryPropertyInferenceRun,
    UnaryPropertyRule,
    UnaryPropertyRuleEngine,
)
from eru.knowledge.core.triple_rules import (
    InferenceRun,
    TriplePattern,
    TripleRule,
    TripleRuleEngine,
)
from eru.knowledge.native_cbit_dataset import read_native_dataset
from eru.knowledge.lexical_base import OpenEnglishWordNet
from eru.dev.persistence import load_snapshot, save_snapshot


def _normalize_reasoning_objective(objective: str) -> str:
    if not isinstance(objective, str):
        raise TypeError("reasoning objective must be text")
    return " ".join(objective.casefold().split())


class DeveloperInterface:
    """Application-facing API; no terminal, UI toolkit, or network server required.

    The interface owns a workspace and named explicit rules. Callers can use
    the focused workspace services directly when they need lower-level access.
    """

    FORMAT = "eru.developer-interface"
    VERSION = 11

    def __init__(
        self,
        workspace: ReasoningWorkspace | None = None,
        *,
        lexical_base: OpenEnglishWordNet | None = None,
    ) -> None:
        self.workspace = workspace or ReasoningWorkspace(lexical_base=lexical_base)
        if workspace is not None and lexical_base is not None:
            self.workspace.lexical_base = lexical_base
        # Registered interface rules have their own inference ownership scope.
        # Direct workspace inference must not retract registered-rule outputs,
        # or vice versa, even when both operate on the same SemanticCore.
        self._registered_rule_engine = TripleRuleEngine(self.workspace.reasoner)
        self._rules: dict[str, TripleRule] = {};
        self._candidate_rules: dict[str, TripleRule] = {}
        self._unary_candidate_rules: dict[str, UnaryPropertyRule] = {}
        self._unary_rules: dict[str, UnaryPropertyRule] = {}
        self._actions: dict[str, ActionSchema] = {}
        self._scenario_actions: dict[str, ScenarioAction] = {}
        self._goals = GoalAgenda()
        self._reasoning_tasks: dict[str, dict[str, object]] = {}
        self._checkpoint_callback: Callable[[], None] | None = None

    def set_checkpoint_callback(
        self,
        callback: Callable[[], None] | None,
    ) -> None:
        """Configure optional durable checkpoints after reasoning progress."""
        self._checkpoint_callback = callback

    def _checkpoint_reasoning_progress(self) -> None:
        if self._checkpoint_callback is not None:
            self._checkpoint_callback()

    def begin_reasoning_run(
        self,
        task_id: str,
        task: dict[str, object],
    ) -> int:
        """Create an in-progress run before any reasoning operation executes."""
        if not task_id.strip():
            raise ValueError("reasoning task ID must not be empty")
        if not isinstance(task, dict):
            raise TypeError("reasoning task record must be an object")
        for goal_id in task.get("goal_ids", []):
            if not isinstance(goal_id, str) or self.workspace.reasoner.core.get_proposition(
                PropositionId(goal_id)
            ) is None:
                raise ValueError(f"reasoning task references unknown goal: {goal_id}")
        existing = self._reasoning_tasks.get(task_id)
        if existing is not None and existing.get("task") != task:
            raise ValueError("reasoning task ID is already used for a different task")
        if existing is None:
            existing = {"task": deepcopy(task), "runs": []}
            self._reasoning_tasks[task_id] = existing
        runs = existing.get("runs")
        if not isinstance(runs, list):
            raise RuntimeError("stored reasoning task has invalid run history")
        for previous in runs:
            if isinstance(previous, dict) and previous.get("status") == "RUNNING":
                previous["status"] = "INTERRUPTED"
                previous["stop_reason"] = "A later run replaced this unfinished run."
        runs.append(
            {
                "status": "RUNNING",
                "stop_reason": "IN_PROGRESS",
                "goals": [],
                "steps": [],
                "unresolved_goal_ids": list(task.get("goal_ids", [])),
                "query_results": [],
                "information_gaps": [],
            }
        )
        self._checkpoint_reasoning_progress()
        return len(runs)

    def record_reasoning_run(
        self,
        task_id: str,
        task: dict[str, object],
        run: dict[str, object],
        *,
        run_number: int | None = None,
    ) -> None:
        """Append or update an inspectable controller run in task history."""
        if not task_id.strip():
            raise ValueError("reasoning task ID must not be empty")
        if not isinstance(task, dict) or not isinstance(run, dict):
            raise TypeError("reasoning task and run records must be objects")
        for goal_id in task.get("goal_ids", []):
            if not isinstance(goal_id, str) or self.workspace.reasoner.core.get_proposition(
                PropositionId(goal_id)
            ) is None:
                raise ValueError(f"reasoning task references unknown goal: {goal_id}")
        existing = self._reasoning_tasks.get(task_id)
        if existing is not None and existing.get("task") != task:
            raise ValueError("reasoning task ID is already used for a different task")
        if existing is None:
            existing = {"task": deepcopy(task), "runs": []}
            self._reasoning_tasks[task_id] = existing
        runs = existing.get("runs")
        if not isinstance(runs, list):
            raise RuntimeError("stored reasoning task has invalid run history")
        if run_number is None:
            runs.append(deepcopy(run))
        else:
            if run_number < 1 or run_number > len(runs):
                raise ValueError(f"unknown reasoning run number: {run_number}")
            runs[run_number - 1] = deepcopy(run)
        self._checkpoint_reasoning_progress()

    def mark_unfinished_reasoning_runs_interrupted(self, task_id: str) -> None:
        """Mark stale in-progress runs before reassessing their saved task."""
        record = self._reasoning_tasks.get(task_id)
        if record is None:
            raise KeyError(f"unknown reasoning task ID: {task_id}")
        runs = record.get("runs")
        if not isinstance(runs, list):
            raise RuntimeError("stored reasoning task has invalid run history")
        changed = False
        for run in runs:
            if isinstance(run, dict) and run.get("status") == "RUNNING":
                run["status"] = "INTERRUPTED"
                run["stop_reason"] = "Run was unfinished when the task was resumed."
                changed = True
        if changed:
            self._checkpoint_reasoning_progress()

    def reasoning_task(self, task_id: str) -> dict[str, object]:
        """Return a copy of one saved task record, including its run history."""
        try:
            record = self._reasoning_tasks[task_id]
        except KeyError as error:
            raise KeyError(f"unknown reasoning task ID: {task_id}") from error
        return {
            "task": deepcopy(record["task"]),
            "runs": deepcopy(record["runs"]),
        }

    def reasoning_tasks(self) -> tuple[tuple[str, dict[str, object]], ...]:
        """List saved task IDs and their current run counts."""
        return tuple(
            (task_id, {"run_count": len(record["runs"])})
            for task_id, record in self._reasoning_tasks.items()
        )

    def reasoning_tasks_matching_objective(self, objective: str) -> tuple[str, ...]:
        """Find saved tasks by exact objective text, ignoring case/whitespace."""
        key = _normalize_reasoning_objective(objective)
        if not key:
            raise ValueError("reasoning objective must not be empty")
        matches = []
        for task_id, record in self._reasoning_tasks.items():
            task = record.get("task")
            saved_objective = task.get("objective") if isinstance(task, dict) else None
            if (
                isinstance(saved_objective, str)
                and _normalize_reasoning_objective(saved_objective) == key
            ):
                matches.append(task_id)
        return tuple(matches)

    def run_reasoning_task(
        self,
        objective: str,
        goal_ids: tuple[str, ...],
        context: str | None,
        focus_referents: tuple[str, ...] = (),
        max_steps: int = 8,
        max_inferences: int = 1_000,
        explain_supported_goals: bool = False,
        plan_unresolved_goals: bool = False,
    ) -> object:
        """Run a structured objective with the general controller and save it."""
        from eru.knowledge.core.reasoning_controller import (
            ReasoningController,
            ReasoningTask,
        )

        return ReasoningController(self).run(
            ReasoningTask(
                objective,
                goal_ids,
                context,
                focus_referents,
                max_steps,
                max_inferences,
                explain_supported_goals,
                plan_unresolved_goals,
            )
        )

    def resume_reasoning_task(self, task_id: str) -> object:
        """Reassess and continue a previously saved structured objective."""
        from eru.knowledge.core.reasoning_controller import ReasoningController

        return ReasoningController(self).resume(task_id)

    def resume_reasoning_task_by_objective(self, objective: str) -> object:
        """Resume one exact objective match; ambiguity requires an explicit ID."""
        matches = self.reasoning_tasks_matching_objective(objective)
        if not matches:
            raise KeyError("no saved reasoning task matches that objective")
        if len(matches) > 1:
            raise ValueError(
                "multiple saved tasks match that objective: "
                + ", ".join(matches)
                + "; use tasklist and resume with a task ID"
            )
        return self.resume_reasoning_task(matches[0])

    def run_reasoning_question(
        self,
        question: str,
        context: str | None = None,
        max_steps: int = 8,
        max_inferences: int = 1_000,
    ) -> object:
        """Run a supported English yes/no question or open-slot lookup."""
        from eru.adapters.reasoning_question import task_from_english_question
        from eru.knowledge.core.reasoning_controller import ReasoningController

        task = task_from_english_question(
            self,
            question,
            context=context,
            max_steps=max_steps,
            max_inferences=max_inferences,
        )
        return ReasoningController(self).run(task)

    def run_reasoning_pattern_query(
        self,
        objective: str,
        subject: str | None = None,
        predicate: str | None = None,
        object_label: str | None = None,
        context: str | None = None,
        max_steps: int = 8,
        max_inferences: int = 1_000,
    ) -> object:
        """Search stored propositions matching explicitly constrained slots."""
        from eru.knowledge.core.reasoning_controller import (
            ReasoningController,
            ReasoningQueryPattern,
            ReasoningTask,
        )

        task = ReasoningTask(
            objective,
            (),
            context,
            max_steps=max_steps,
            max_inferences=max_inferences,
            query_patterns=(
                ReasoningQueryPattern(subject, predicate, object_label),
            ),
        )
        return ReasoningController(self).run(task)

    def observe(self, value: CBitInput, *, markers: tuple[str, ...] = ()) -> CBitObservation:
        """Store an observation's structure without asserting it as true."""
        if value.extra_proposition is not None:
            nested_subject, nested_predicate, nested_object = value.extra_proposition
            nested_observation = self.workspace.observe_cbit(
                nested_subject,
                nested_predicate,
                nested_object,
                context=value.context,
            )
            reasoner = self.workspace.reasoner
            subject = reasoner.entity(value.subject)
            obj = reasoner.entity(value.object)
            modifier = (
                None if value.modifier is None else reasoner.entity(value.modifier)
            )
            cbit = reasoner.create_cbit(
                subject,
                value.predicate,
                obj,
                fourth_component=nested_observation.cbit.proposition.id,
                fourth_role=value.extra_role,
                modifier=modifier,
                frequency=(
                    None
                    if value.frequency is None
                    else reasoner.entity(value.frequency.value)
                ),
                prevalence=(
                    None
                    if value.prevalence is None
                    else reasoner.entity(value.prevalence.value)
                ),
                context=value.context,
                data=value.data,
            )
            return CBitObservation(
                cbit,
                self.workspace.understand(
                    cbit,
                    context=value.context,
                    markers=markers,
                ),
            )
        return self.workspace.observe_cbit(
            value.subject,
            value.predicate,
            value.object,
            fourth_component=value.extra_value,
            fourth_role=value.extra_role,
            modifier=value.modifier,
            frequency=value.frequency,
            prevalence=value.prevalence,
            context=value.context,
            markers=markers,
            data=value.data,
        )

    def assert_cbit(
        self,
        value: CBitInput,
        *,
        source: str,
        confidence: float = 1.0,
        origin: EvidenceOrigin = EvidenceOrigin.UNSPECIFIED,
    ) -> tuple[CBit, Evidence]:
        """Record explicit supporting evidence separately from its confidence."""
        if not source.strip():
            raise ValueError("source must not be empty")
        observation = self.observe(value)
        evidence = self.add_evidence(
            observation.cbit.id,
            EvidenceStance.SUPPORTS,
            source,
            confidence,
            origin=origin,
        )
        return observation.cbit, evidence

    def add_evidence(
        self,
        proposition_id: PropositionId | str,
        stance: EvidenceStance,
        source: str,
        confidence: float,
        *,
        origin: EvidenceOrigin = EvidenceOrigin.UNSPECIFIED,
        content: str | None = None,
    ) -> Evidence:
        """Attach provenance-typed evidence to exactly one known proposition."""
        return self.workspace.reasoner.add_evidence(
            PropositionId(str(proposition_id)),
            stance,
            source,
            confidence,
            content=content,
            origin=origin,
        )

    def record_belief(
        self,
        agent: str,
        proposition_id: PropositionId | str,
        *,
        source: str,
        confidence: float,
        origin: EvidenceOrigin = EvidenceOrigin.UNSPECIFIED,
        context: str | None = None,
    ) -> tuple[Proposition, Evidence]:
        """Represent an evidenced belief attitude without supporting its content."""
        target_id = PropositionId(str(proposition_id))
        if self.workspace.reasoner.core.get_proposition(target_id) is None:
            raise KeyError(f"unknown proposition ID: {target_id}")
        agent_concept = self.workspace.reasoner.entity(agent)
        belief = self.workspace.reasoner.core.create_proposition(
            "BELIEVES",
            (
                Argument("SUBJECT", agent_concept.id),
                Argument("OBJECT", target_id),
            ),
            polarity=Polarity.POSITIVE,
            scope=Scope.INDIVIDUAL,
            quantification=Quantification.NONE,
            context=context,
        )
        evidence = self.add_evidence(
            belief.id,
            EvidenceStance.SUPPORTS,
            source,
            confidence,
            origin=origin,
        )
        return belief, evidence

    def record_invention(
        self,
        invention_id: str,
        description: str,
        *,
        context: str | None = None,
    ) -> SemanticHypothesis:
        """Store an invented idea as a candidate, never as a world proposition."""
        return self.workspace.hypotheses.propose(
            "INVENTION", invention_id, description, context=context
        )

    def assert_text(self, text: str, *, source: str = "developer_input"):
        """Parse supported text and store its direct evidence through the adapter."""
        return self.workspace.promote_text(text, source=source)

    def register_rule(self, rule: TripleRule) -> None:
        """Install an inspectable rule; registration is the explicit opt-in."""
        existing = self._rules.get(rule.name)
        if existing is not None and existing != rule:
            raise ValueError(f"rule name already registered with different content: {rule.name}")
        self._rules[rule.name] = rule

    def rules(self) -> tuple[TripleRule, ...]:
        return tuple(self._rules.values())

    def propose_inductive_rule(
        self,
        rule: TripleRule,
        *,
        interpretation: str,
        supporting_evidence_ids: Iterable[str],
        challenging_evidence_ids: Iterable[str] = (),
    ) -> SemanticHypothesis:
        """Store an inspectable learned rule as a hypothesis, not an active rule."""
        if not isinstance(rule, TripleRule):
            raise TypeError("rule must be a TripleRule")
        if not isinstance(interpretation, str) or not interpretation.strip():
            raise ValueError("rule interpretation must not be empty")

        supporting = tuple(supporting_evidence_ids)
        challenging = tuple(challenging_evidence_ids)
        for evidence_id in (*supporting, *challenging):
            if not isinstance(evidence_id, str) or not evidence_id.strip():
                raise ValueError("rule evidence IDs must be non-empty strings")
        if len(supporting) != len(set(supporting)):
            raise ValueError("supporting evidence IDs must be unique")
        if len(challenging) != len(set(challenging)):
            raise ValueError("challenging evidence IDs must be unique")
        overlap = set(supporting) & set(challenging)
        if overlap:
            raise ValueError("the same evidence cannot both support and challenge a rule")
        known_evidence = {
            str(evidence.id)
            for proposition in self.workspace.reasoner.core.propositions()
            for evidence in self.workspace.reasoner.core.evidence_for(proposition.id)
        }
        unknown = (set(supporting) | set(challenging)) - known_evidence
        if unknown:
            raise ValueError(
                "rule hypotheses can reference only stored semantic evidence: "
                + ", ".join(sorted(unknown))
            )

        context = rule.premises[0].context
        existing = next(
            (
                item for item in self.workspace.hypotheses.all()
                if item.target_kind == "INDUCTIVE_RULE"
                and item.target_id == rule.name
                and item.context == context
                and item.status not in {
                    HypothesisStatus.REJECTED,
                    HypothesisStatus.SUPERSEDED,
                }
            ),
            None,
        )
        if existing is None:
            hypothesis = self.workspace.hypotheses.propose(
                "INDUCTIVE_RULE",
                rule.name,
                interpretation,
                context=context,
            )
        else:
            hypothesis = existing
            stored_rule = self._candidate_rules.get(hypothesis.id)
            if stored_rule is None:
                raise RuntimeError(
                    "existing inductive-rule hypothesis has no stored candidate definition"
                )
            if stored_rule != rule:
                raise ValueError(
                    "a rule candidate's definition is immutable; propose a separately named "
                    "candidate or an explicit rule revision"
                )
        self._candidate_rules[hypothesis.id] = rule
        if hypothesis.status not in {
            HypothesisStatus.CONFIRMED,
            HypothesisStatus.REJECTED,
            HypothesisStatus.SUPERSEDED,
        }:
            for evidence_id in supporting:
                hypothesis = self.workspace.hypotheses.attach_evidence(
                    hypothesis.id, evidence_id, supports=True
                )
            for evidence_id in challenging:
                hypothesis = self.workspace.hypotheses.attach_evidence(
                    hypothesis.id, evidence_id, supports=False
                )
        return hypothesis

    def candidate_rule(self, hypothesis_id: str) -> TripleRule:
        """Return a stored, not-yet-promoted candidate rule by hypothesis ID."""
        try:
            return self._candidate_rules[hypothesis_id]
        except KeyError as error:
            raise KeyError(f"unknown candidate rule hypothesis: {hypothesis_id}") from error

    def propose_rule_revision(
        self,
        feedback: FeedbackRecord,
        rule: TripleRule,
        *,
        rationale: str,
    ) -> SemanticHypothesis:
        """Retain a tested revision as an inactive, explicitly reviewable candidate."""
        if feedback not in self.workspace.adaptation.feedback:
            raise ValueError("feedback must be recorded before proposing its rule revision")
        if not rationale.strip():
            raise ValueError("rule revision rationale must not be empty")
        definition = json.dumps(
            rule.to_dict(),
            sort_keys=True,
            separators=(",", ":"),
        )
        test = next(
            (
                record
                for record in reversed(self.workspace.adaptation.rule_revision_tests)
                if record.feedback_challenging_evidence_id
                == feedback.challenging_evidence_id
                and record.rule_name == rule.name
                and record.rule_definition == definition
                and record.evaluated
                and not record.truncated
            ),
            None,
        )
        if test is None:
            raise ValueError(
                "rule revision needs a completed, non-truncated test for this feedback"
            )

        fingerprint = sha256(
            f"{feedback.actual_proposition_id}\0{definition}".encode("utf-8")
        ).hexdigest()[:20]
        target_id = f"{feedback.challenging_evidence_id}:{rule.name}:{fingerprint}"
        existing = next(
            (
                hypothesis
                for hypothesis in self.workspace.hypotheses.all()
                if hypothesis.target_kind == "RULE_REVISION"
                and hypothesis.target_id == target_id
                and hypothesis.context
                == (rule.premises[0].context if rule.premises else None)
            ),
            None,
        )
        if existing is not None:
            if self._candidate_rules.get(existing.id) != rule:
                raise RuntimeError("stored rule revision candidate does not match its hypothesis")
            return existing

        test_summary = (
            f"Tested revision {rule.name!r} against {test.conclusion_count} conclusions; "
            f"{len(test.directly_supported_prediction_ids)} matched direct support, "
            f"{len(test.counterexample_proposition_ids)} directly supported counterexamples, "
            f"{len(test.inconclusive_predictions)} remain inconclusive. "
            f"Generated example outcomes: {'; '.join(test.generated_example_results)}. "
            f"Related-rule replay: {'; '.join(test.related_rule_results)}. "
            f"Held-out checks: {'; '.join(test.held_out_results)}."
        )
        hypothesis = self.workspace.hypotheses.propose(
            "RULE_REVISION",
            target_id,
            f"{rationale.strip()} {test_summary} This remains a candidate and requires explicit review.",
            context=rule.premises[0].context if rule.premises else None,
        )
        self._candidate_rules[hypothesis.id] = rule
        return hypothesis

    def approve_candidate_rule(self, hypothesis_id: str) -> TripleRule:
        """Explicitly promote one reviewed candidate rule into the active rule set."""
        hypothesis = self.workspace.hypotheses.get(hypothesis_id)
        if hypothesis.target_kind not in {"INDUCTIVE_RULE", "RULE_REVISION"}:
            raise ValueError("the selected hypothesis is not a learned rule")
        if hypothesis.status in {
            HypothesisStatus.REJECTED,
            HypothesisStatus.SUPERSEDED,
        }:
            raise ValueError("rejected or superseded rule candidates cannot be approved")
        rule = self.candidate_rule(hypothesis_id)
        if hypothesis.target_kind == "RULE_REVISION":
            challenge_id, _, _ = hypothesis.target_id.split(":", 2)
            feedback = next(
                (
                    item
                    for item in self.workspace.adaptation.feedback
                    if item.challenging_evidence_id == challenge_id
                ),
                None,
            )
            if feedback is None:
                raise ValueError("rule revision candidate has no matching feedback record")
            original_definition = dict(feedback.previous_rule_definitions).get(
                rule.name
            )
            if original_definition is None:
                raise ValueError("rule revision candidate has no feedback-time rule")
            raw_original = json.loads(original_definition)
            if not isinstance(raw_original, dict):
                raise ValueError("feedback-time rule definition is invalid")
            original_rule = TripleRule.from_dict(raw_original)
            if self._rules.get(rule.name) != original_rule:
                raise ValueError(
                    "active rule changed since the revision was proposed; review and test again"
                )
            self.workspace.reasoner.core.remove_rule_engine_derivations(
                (rule.name,),
                context_scope=(hypothesis.context,),
            )
            self._rules[rule.name] = rule
        else:
            self.register_rule(rule)
        if hypothesis.status is not HypothesisStatus.CONFIRMED:
            self.workspace.hypotheses.adjudicate(
                hypothesis_id,
                HypothesisStatus.CONFIRMED,
                reason="Explicitly approved by the user in CBIT chat",
            )
        return rule

    def infer(
        self,
        *,
        rule_names: Iterable[str] | None = None,
        max_rounds: int | None = None,
        max_inferences: int = 10_000,
        context_scope: tuple[str | None, ...] | None = None,
    ) -> InferenceRun:
        if rule_names is None:
            selected = tuple(self._rules.values())
        else:
            names = tuple(rule_names)
            missing = [name for name in names if name not in self._rules]
            if missing:
                raise KeyError(f"unregistered reasoning rules: {', '.join(missing)}")
            selected = tuple(self._rules[name] for name in names)
        return self._registered_rule_engine.run(
            selected,
            max_rounds=max_rounds,
            max_inferences=max_inferences,
            context_scope=context_scope,
        )

    def abduce(
        self,
        proposition_id: PropositionId | str,
        *,
        rule_names: Iterable[str] | None = None,
    ) -> tuple[AbductiveCandidate, ...]:
        """Propose rule-backed explanation hypotheses for a supported proposition."""
        if rule_names is None:
            selected = tuple(self._rules.values())
        else:
            names = tuple(rule_names)
            missing = [name for name in names if name not in self._rules]
            if missing:
                raise KeyError(f"unregistered abduction rules: {', '.join(missing)}")
            selected = tuple(self._rules[name] for name in names)
        return abduce_supported_proposition(
            self.workspace.reasoner,
            self.workspace.hypotheses,
            PropositionId(str(proposition_id)),
            selected,
        )

    def induce_patterns(
        self,
        *,
        predicate: str | None = None,
        min_examples: int = 2,
    ) -> tuple[InductiveCandidate, ...]:
        """Find recurring supported CBit structures as unasserted hypotheses."""
        return induce_supported_patterns(
            self.workspace.reasoner,
            self.workspace.hypotheses,
            predicate=predicate,
            min_examples=min_examples,
        )

    def discover_relationship_patterns(
        self,
        *,
        minimum_examples: int = 2,
    ) -> RelationshipPatternDiscovery:
        """Discover evidence-backed property associations as provisional hypotheses."""
        return RelationshipPatternDiscoverer(
            self.workspace.reasoner.core,
            self.workspace.hypotheses,
            minimum_examples=minimum_examples,
        ).discover()

    def validate_relationship_pattern(
        self,
        pattern: RelationshipPattern,
        validation_subject_ids: Iterable[ConceptId | str],
    ) -> RelationshipPatternValidation:
        """Validate a discovered association on caller-selected held-out concepts."""
        return RelationshipPatternValidator(
            self.workspace.reasoner.core,
            self.workspace.hypotheses,
        ).validate(pattern, validation_subject_ids)

    def search_relationship_counterexamples(
        self,
        pattern: RelationshipPattern,
    ) -> RelationshipPatternValidation:
        """Search all currently known non-discovery concepts for counterexamples."""
        return RelationshipPatternValidator(
            self.workspace.reasoner.core,
            self.workspace.hypotheses,
        ).search_counterexamples(pattern)

    def propose_unary_property_rule(
        self,
        pattern: RelationshipPattern,
        validation: RelationshipPatternValidation,
        *,
        minimum_validation_examples: int = 2,
    ) -> SemanticHypothesis:
        """Freeze a discovered association as a review-only executable candidate.

        The candidate requires independent held-out matches and zero observed
        mismatches. This is a conservative review gate, not proof of universality.
        """
        if not isinstance(pattern, RelationshipPattern):
            raise TypeError("pattern must be a RelationshipPattern")
        if not isinstance(validation, RelationshipPatternValidation):
            raise TypeError("validation must be a RelationshipPatternValidation")
        if (
            isinstance(minimum_validation_examples, bool)
            or not isinstance(minimum_validation_examples, int)
            or minimum_validation_examples < 2
        ):
            raise ValueError("minimum validation examples must be at least two")
        if not pattern.hypotheses:
            raise ValueError("pattern has no discovery hypothesis")
        discovery_hypothesis = self.workspace.hypotheses.get(
            pattern.hypotheses[0].id
        )
        if discovery_hypothesis.target_kind != "PROPERTY_ASSOCIATION":
            raise ValueError("pattern does not reference a property-association hypothesis")
        # Report the concrete discovery-set failure before the broader status
        # consequence. The status gate below remains mandatory.
        if pattern.independent_challenge_count:
            raise ValueError("unary rule candidate has discovery-set counterexamples")
        if discovery_hypothesis.status not in {
            HypothesisStatus.SUPPORTED,
            HypothesisStatus.CONFIRMED,
        }:
            raise ValueError("discovery hypothesis is not currently supported")
        if validation.hypothesis_id != discovery_hypothesis.id:
            raise ValueError("validation report belongs to a different discovery hypothesis")
        if validation.discovery_subject_ids != pattern.discovery_subject_ids:
            raise ValueError("validation report discovery boundary does not match pattern")
        if validation.discovery_evidence_ids != pattern.discovery_evidence_ids:
            raise ValueError("validation report discovery evidence does not match pattern")
        independently_recomputed = RelationshipPatternValidator(
            self.workspace.reasoner.core,
            self.workspace.hypotheses,
        ).validate(
            pattern,
            (
                *(item.subject_id for item in validation.cases),
                *(item.subject_id for item in validation.excluded_subjects),
            ),
        )
        if independently_recomputed != validation:
            raise ValueError("validation report does not match current held-out evidence")
        exhaustive_validation = RelationshipPatternValidator(
            self.workspace.reasoner.core,
            self.workspace.hypotheses,
        ).search_counterexamples(pattern)
        if exhaustive_validation != validation:
            raise ValueError(
                "unary rule validation must cover every currently known "
                "non-discovery concept"
            )
        if validation.mismatch_count:
            raise ValueError("unary rule candidate has held-out counterexamples")
        if validation.match_count < minimum_validation_examples:
            raise ValueError(
                "unary rule candidate requires at least two independent held-out "
                f"matches (configured minimum: {minimum_validation_examples})"
            )
        if len({item.subject_id for item in validation.cases}) != len(validation.cases):
            raise ValueError("validation cases must represent independent subjects")
        validation_evidence = tuple(sorted({
            evidence_id for case in validation.cases
            for evidence_id in case.evidence_ids
        }))
        if not validation_evidence:
            raise ValueError("held-out validation cases need evidence provenance")
        core = self.workspace.reasoner.core
        known_evidence = {
            str(item.id)
            for proposition in core.propositions()
            for item in core.evidence_for(proposition.id)
        }
        discovery_evidence = tuple(sorted(pattern.discovery_evidence_ids))
        referenced = set(discovery_evidence) | set(validation_evidence)
        if referenced - known_evidence:
            raise ValueError("unary rule references evidence absent from the semantic core")
        target_id = (
            f"{pattern.antecedent!r}->{pattern.consequent!r}:"
            f"{pattern.expected_polarity.value}"
        )
        existing = next(
            (
                item for item in self.workspace.hypotheses.all()
                if item.target_kind == "UNARY_PROPERTY_RULE"
                and item.target_id == target_id
                and item.context == pattern.antecedent.context
                and item.status not in {HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED}
            ),
            None,
        )
        if existing is not None:
            candidate = UnaryPropertyRule(
                existing.id,
                discovery_hypothesis.id,
                pattern.antecedent,
                pattern.consequent,
                pattern.expected_polarity,
                discovery_evidence,
                validation_evidence,
                tuple(item.subject_id for item in validation.cases),
                pattern.discovery_subject_ids,
                pattern.supporting_subject_ids,
                pattern.challenging_subject_ids,
                pattern.ambiguous_subject_ids,
            )
            stored = self._unary_candidate_rules.get(existing.id)
            if stored != candidate:
                raise ValueError("unary rule candidate identity is immutable")
            return existing
        interpretation = (
            f"Observed association: when {pattern.antecedent.predicate!r} is "
            f"supported, {pattern.consequent.predicate!r} was observed as "
            f"{pattern.expected_polarity.value.lower()}; validated on "
            f"{validation.match_count} independent held-out subjects with no "
            "observed mismatches. This is defeasible and context-scoped."
        )
        hypothesis = self.workspace.hypotheses.propose(
            "UNARY_PROPERTY_RULE",
            target_id,
            interpretation,
            context=pattern.antecedent.context,
        )
        candidate = UnaryPropertyRule(
            hypothesis.id,
            discovery_hypothesis.id,
            pattern.antecedent,
            pattern.consequent,
            pattern.expected_polarity,
            discovery_evidence,
            validation_evidence,
            tuple(item.subject_id for item in validation.cases),
            pattern.discovery_subject_ids,
            pattern.supporting_subject_ids,
            pattern.challenging_subject_ids,
            pattern.ambiguous_subject_ids,
        )
        self._unary_candidate_rules[hypothesis.id] = candidate
        for evidence_id in (*candidate.discovery_evidence_ids, *candidate.validation_evidence_ids):
            hypothesis = self.workspace.hypotheses.attach_evidence(
                hypothesis.id, evidence_id, supports=True
            )
        return hypothesis

    def unary_property_candidate(self, hypothesis_id: str) -> UnaryPropertyRule:
        try:
            return self._unary_candidate_rules[hypothesis_id]
        except KeyError as error:
            raise KeyError(f"unknown unary-property rule candidate: {hypothesis_id}") from error

    def approve_unary_property_rule(self, hypothesis_id: str) -> UnaryPropertyRule:
        """Activate a reviewed unary rule only after explicit user approval."""
        candidate = self.unary_property_candidate(hypothesis_id)
        hypothesis = self.workspace.hypotheses.get(hypothesis_id)
        if hypothesis.target_kind != "UNARY_PROPERTY_RULE":
            raise ValueError("selected hypothesis is not a unary-property rule")
        if hypothesis.status in {HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED}:
            raise ValueError("rejected or superseded unary rules cannot be approved")
        discovery_hypothesis = self.workspace.hypotheses.get(
            candidate.discovery_hypothesis_id
        )
        if discovery_hypothesis.target_kind != "PROPERTY_ASSOCIATION":
            raise ValueError("unary rule no longer references a property-association hypothesis")
        if discovery_hypothesis.status not in {
            HypothesisStatus.SUPPORTED,
            HypothesisStatus.CONFIRMED,
        }:
            raise ValueError("unary rule discovery hypothesis is no longer supported")
        pattern = RelationshipPattern(
            candidate.antecedent,
            candidate.consequent,
            candidate.expected_polarity,
            candidate.supporting_subject_ids,
            candidate.challenging_subject_ids,
            candidate.ambiguous_subject_ids,
            (discovery_hypothesis,),
            candidate.discovery_subject_ids,
            candidate.discovery_evidence_ids,
        )
        current_validation = RelationshipPatternValidator(
            self.workspace.reasoner.core,
            self.workspace.hypotheses,
        ).search_counterexamples(pattern)
        if current_validation.mismatch_count:
            raise ValueError("new counterexamples appeared after unary rule proposal")
        current_cases = {item.subject_id: item for item in current_validation.cases}
        if any(
            subject_id not in current_cases
            or current_cases[subject_id].status is not RelationshipValidationStatus.MATCH
            for subject_id in candidate.validation_subject_ids
        ):
            raise ValueError("held-out validation evidence changed before approval")
        if len(current_validation.cases) < 2:
            raise ValueError("unary rule no longer has two independent held-out matches")
        if hypothesis.status is not HypothesisStatus.CONFIRMED:
            self.workspace.hypotheses.adjudicate(
                hypothesis_id,
                HypothesisStatus.CONFIRMED,
                reason="Explicitly approved by the user",
            )
        existing = self._unary_rules.get(hypothesis_id)
        if existing is not None and existing != candidate:
            raise ValueError("active unary rule differs from its frozen candidate")
        self._unary_rules[hypothesis_id] = candidate
        return candidate

    def unary_property_rules(self) -> tuple[UnaryPropertyRule, ...]:
        return tuple(self._unary_rules.values())

    def infer_unary_properties(
        self,
        *,
        hypothesis_ids: Iterable[str] | None = None,
        context_scope: tuple[str | None, ...] | None = None,
        max_inferences: int = 10_000,
    ) -> UnaryPropertyInferenceRun:
        if hypothesis_ids is None:
            selected = tuple(self._unary_rules.values())
        else:
            ids = tuple(hypothesis_ids)
            missing = [item for item in ids if item not in self._unary_rules]
            if missing:
                raise KeyError("unapproved unary rules: " + ", ".join(missing))
            selected = tuple(self._unary_rules[item] for item in ids)
        for rule in selected:
            candidate_hypothesis = self.workspace.hypotheses.get(rule.hypothesis_id)
            discovery_hypothesis = self.workspace.hypotheses.get(
                rule.discovery_hypothesis_id
            )
            if candidate_hypothesis.status is not HypothesisStatus.CONFIRMED:
                raise ValueError("unary rule is no longer explicitly confirmed")
            if discovery_hypothesis.status not in {
                HypothesisStatus.SUPPORTED,
                HypothesisStatus.CONFIRMED,
            }:
                raise ValueError("unary rule discovery hypothesis is no longer supported")
        return UnaryPropertyRuleEngine(self.workspace.reasoner.core).run(
            selected,
            context_scope=context_scope,
            max_inferences=max_inferences,
        )

    def register_action(self, action: ActionSchema) -> None:
        """Register an explicit action schema for hypothetical planning only."""
        existing = self._actions.get(action.name)
        if existing is not None and existing != action:
            raise ValueError(
                f"action name already registered with different content: {action.name}"
            )
        self._actions[action.name] = action

    def actions(self) -> tuple[ActionSchema, ...]:
        return tuple(self._actions.values())

    def register_scenario_action(self, action: ScenarioAction) -> None:
        """Register an explicit qualitative transition model for scenario exploration."""
        existing = self._scenario_actions.get(action.name)
        if existing is not None and existing != action:
            raise ValueError(
                f"scenario action name already registered with different content: {action.name}"
            )
        self._scenario_actions[action.name] = action

    def scenario_actions(self) -> tuple[ScenarioAction, ...]:
        return tuple(self._scenario_actions.values())

    def _scenario_models(
        self,
        overrides: tuple[ScenarioAction, ...] | None,
    ) -> tuple[ScenarioAction, ...]:
        if overrides is not None:
            return tuple(overrides)
        models = {
            action.name: ScenarioAction.from_action_schema(action)
            for action in self.actions()
        }
        # Explicit multi-outcome models take precedence over deterministic planning adapters.
        models.update(self._scenario_actions)
        return tuple(models.values())

    def plan(
        self,
        goal: PlanningPattern,
        *,
        context: str | None = None,
        max_depth: int = 8,
        max_states: int = 2_000,
        max_cost: float | None = None,
        max_plans: int = 1,
    ) -> PlanResult:
        """Search explicitly registered actions without changing asserted facts."""
        return plan_to_goal(
            self.workspace.reasoner,
            self.actions(),
            goal,
            context=context,
            max_depth=max_depth,
            max_states=max_states,
            max_cost=max_cost,
            max_plans=max_plans,
        )

    def plan_all(
        self,
        goals: tuple[PlanningPattern, ...],
        *,
        context: str | None = None,
        max_depth: int = 8,
        max_states: int = 2_000,
        max_cost: float | None = None,
        max_plans: int = 1,
    ) -> PlanResult:
        """Search explicitly registered actions until every goal is satisfied."""
        return plan_to_goals(
            self.workspace.reasoner,
            self.actions(),
            goals,
            context=context,
            max_depth=max_depth,
            max_states=max_states,
            max_cost=max_cost,
            max_plans=max_plans,
        )

    def simulate_scenarios(
        self,
        *,
        context: str | None = None,
        goal: PlanningPattern | None = None,
        action_models: tuple[ScenarioAction, ...] | None = None,
        max_depth: int = 4,
        max_scenarios: int = 256,
    ) -> ScenarioRun:
        """Explore registered actions from a snapshot of supported knowledge.

        Only directly supported positive individual facts in the exact requested
        context enter the scenario. By default, registered ActionSchemas become
        deterministic one-outcome models. Supplying action_models replaces those
        defaults and permits explicitly declared multiple outcomes.
        """
        initial = ScenarioState.from_reasoner(
            self.workspace.reasoner,
            context=context,
        )
        actions = self._scenario_models(action_models)
        return ScenarioReasoner().simulate(
            initial,
            actions,
            goal=goal,
            max_depth=max_depth,
            max_scenarios=max_scenarios,
        )

    def simulate_counterfactual_scenarios(
        self,
        changes: tuple[ScenarioChange, ...],
        *,
        context: str | None = None,
        goal: PlanningPattern | None = None,
        action_models: tuple[ScenarioAction, ...] | None = None,
        max_depth: int = 4,
        max_scenarios: int = 256,
    ) -> ScenarioRun:
        """Explore registered or explicitly modeled actions from altered supported facts.

        Supplying action_models replaces the registered deterministic defaults and
        permits explicitly declared multiple outcomes.
        """
        initial = ScenarioState.from_reasoner(
            self.workspace.reasoner,
            context=context,
        )
        actions = self._scenario_models(action_models)
        return ScenarioReasoner().simulate_counterfactual(
            initial,
            changes,
            actions,
            goal=goal,
            max_depth=max_depth,
            max_scenarios=max_scenarios,
        )

    def create_goal(
        self,
        goal_id: str,
        pattern: PlanningPattern,
        *,
        context: str | None,
        priority: int,
        description: str,
        source: str = "developer",
    ) -> GoalRecord:
        """Store an explicitly stated goal; no goal is inferred automatically."""
        return self._goals.add(
            goal_id,
            pattern,
            context=context,
            priority=priority,
            description=description,
            source=source,
        )

    def goals(self, *, prioritized: bool = False) -> tuple[GoalRecord, ...]:
        return self._goals.prioritized() if prioritized else self._goals.all()

    def plan_goal_agenda(
        self,
        *,
        max_depth: int = 8,
        max_states: int = 2_000,
        max_cost: float | None = None,
        max_plans: int = 1,
    ) -> tuple[GoalPlan, ...]:
        """Return independent plan reports in explicit priority order."""
        return plan_agenda(
            self._goals,
            self.plan,
            max_depth=max_depth,
            max_states=max_states,
            max_cost=max_cost,
            max_plans=max_plans,
        )

    def evaluate_plan_risk(
        self,
        result: PlanResult,
        *,
        action_risks: dict[str, float],
    ) -> tuple[PlanRisk, ...]:
        if not result.found:
            return ()
        plans = (
            PlanOption(result.steps, result.total_cost or 0.0),
            *result.alternatives,
        )
        return tuple(
            evaluate_plan_risk(plan, action_risks=action_risks)
            for plan in plans
        )

    def decide_ethically(
        self,
        case: DeliberationCase,
        principles: MoralPrincipleRegistry,
        actions: tuple[UncertainAction, ...],
        *,
        context: DecisionContext,
        ethical_assessment_complete: bool,
        policy: UncertainDecisionPolicy = UncertainDecisionPolicy(),
    ) -> EthicalDecisionResult:
        """Review supplied possibilities and principles before choosing an action.

        This is a decision report only. It does not execute the selected action
        or alter asserted knowledge. The caller must explicitly declare the
        decision context and whether the ethical assessment is complete.
        """
        return EthicalDecisionCoordinator().decide(
            case,
            principles,
            actions,
            context=context,
            ethical_assessment_complete=ethical_assessment_complete,
            policy=policy,
        )

    def decide_under_uncertainty(
        self,
        actions: tuple[UncertainAction, ...],
        *,
        policy: UncertainDecisionPolicy = UncertainDecisionPolicy(),
    ) -> UncertainDecision:
        """Choose among uncertain actions without changing knowledge state."""
        return compare_uncertain_actions(actions, policy=policy)

    def evaluate_decisions(
        self,
        result: PlanResult,
        *,
        action_risks: dict[str, float],
        cost_weight: float = 1.0,
        risk_weight: float = 1.0,
    ) -> DecisionEvaluation:
        if not result.found:
            return evaluate_decisions(
                (),
                action_risks=action_risks,
                cost_weight=cost_weight,
                risk_weight=risk_weight,
            )
        plans = (
            PlanOption(result.steps, result.total_cost or 0.0),
            *result.alternatives,
        )
        return evaluate_decisions(
            plans,
            action_risks=action_risks,
            cost_weight=cost_weight,
            risk_weight=risk_weight,
        )

    def evaluate_motivated_decisions(
        self,
        result: PlanResult,
        subject_id: ConceptId | str,
        *,
        context: str | None,
        action_risks: dict[str, float],
        cost_weight: float = 1.0,
        risk_weight: float = 1.0,
        preference_weight: float = 1.0,
        motivation_weight: float = 1.0,
    ) -> MotivatedDecisionEvaluation:
        """Rank plans using explicit motivation, returning its exact rationale."""
        self._require_social_concept(subject_id, "decision subject")
        if result.context != context:
            raise ValueError("decision context must match the plan context")
        plans = (
            ()
            if not result.found
            else (
                PlanOption(result.steps, result.total_cost or 0.0),
                *result.alternatives,
            )
        )
        return rank_motivated_decisions(
            plans,
            action_risks=action_risks,
            preferences=self.workspace.emotional.preferences,
            motivations=self.workspace.emotional.motivations,
            subject_id=str(subject_id),
            context=context,
            cost_weight=cost_weight,
            risk_weight=risk_weight,
            preference_weight=preference_weight,
            motivation_weight=motivation_weight,
        )

    def replan(
        self,
        previous: PlanResult,
        goal: PlanningPattern,
        *,
        context: str | None = None,
        max_depth: int = 8,
        max_states: int = 2_000,
        max_cost: float | None = None,
        max_plans: int = 1,
    ) -> ReplanReport:
        """Plan again against current supported facts and report plan changes."""
        updated = self.plan(
            goal,
            context=context,
            max_depth=max_depth,
            max_states=max_states,
            max_cost=max_cost,
            max_plans=max_plans,
        )
        return describe_replan(previous, updated)

    def record_quantity(
        self,
        proposition_id: PropositionId | str,
        evidence_id: str,
        value: int | float | str,
        unit: str,
    ) -> QuantityMeasurement:
        """Attach a finite, unit-checked measurement to supporting CBit evidence."""
        unit_definition(unit)
        return self.workspace.reasoner.core.record_quantity_measurement(
            PropositionId(str(proposition_id)),
            self._evidence_id(evidence_id),
            value,
            unit.strip().upper(),
        )

    def quantity_measurements(
        self,
        proposition_id: PropositionId | str,
    ) -> tuple[QuantityMeasurement, ...]:
        identifier = PropositionId(str(proposition_id))
        if self.workspace.reasoner.core.assessment_for(identifier) is not PropositionAssessment.SUPPORTED:
            return ()
        return self.workspace.reasoner.core.quantity_measurements_for(identifier)

    def compare_quantities(
        self,
        left: QuantityMeasurement,
        right: QuantityMeasurement,
    ) -> QuantityComparison:
        self._require_supported_measurement(left)
        self._require_supported_measurement(right)
        return compare_quantities(left, right)

    def add_quantities(
        self,
        left: QuantityMeasurement,
        right: QuantityMeasurement,
    ) -> QuantityResult:
        self._require_supported_measurement(left)
        self._require_supported_measurement(right)
        return add_quantities(left, right)

    def subtract_quantities(
        self,
        left: QuantityMeasurement,
        right: QuantityMeasurement,
    ) -> QuantityResult:
        self._require_supported_measurement(left)
        self._require_supported_measurement(right)
        return subtract_quantities(left, right)

    def ratio_quantities(
        self,
        numerator: QuantityMeasurement,
        denominator: QuantityMeasurement,
    ) -> QuantityResult:
        self._require_supported_measurement(numerator)
        self._require_supported_measurement(denominator)
        return ratio_quantities(numerator, denominator)

    def record_position(
        self,
        proposition_id: PropositionId | str,
        evidence_id: str,
        *,
        frame: str,
        coordinates: tuple[int | float | str, ...],
        unit: str,
    ) -> SpatialPosition:
        if unit_definition(unit).dimension != "length":
            raise ValueError("spatial coordinates must use a length unit")
        return self.workspace.reasoner.core.record_spatial_position(
            PropositionId(str(proposition_id)),
            self._evidence_id(evidence_id),
            frame=frame,
            coordinates=coordinates,
            unit=unit.strip().upper(),
        )

    def spatial_positions(
        self,
        proposition_id: PropositionId | str,
    ) -> tuple[SpatialPosition, ...]:
        identifier = PropositionId(str(proposition_id))
        if self.workspace.reasoner.core.assessment_for(identifier) is not PropositionAssessment.SUPPORTED:
            return ()
        return self.workspace.reasoner.core.spatial_positions_for(identifier)

    def compare_positions(
        self,
        first: SpatialPosition,
        second: SpatialPosition,
        *,
        near_threshold: QuantityMeasurement | None = None,
    ) -> SpatialComparison:
        self._require_supported_position(first)
        self._require_supported_position(second)
        if near_threshold is not None:
            self._require_supported_measurement(near_threshold)
        return compare_positions(first, second, near_threshold=near_threshold)

    def record_region(
        self,
        proposition_id: PropositionId | str,
        evidence_id: str,
        *,
        frame: str,
        minimum: tuple[int | float | str, ...],
        maximum: tuple[int | float | str, ...],
        unit: str,
    ) -> SpatialRegion:
        if unit_definition(unit).dimension != "length":
            raise ValueError("spatial regions must use a length unit")
        return self.workspace.reasoner.core.record_spatial_region(
            PropositionId(str(proposition_id)),
            self._evidence_id(evidence_id),
            frame=frame,
            minimum=minimum,
            maximum=maximum,
            unit=unit.strip().upper(),
        )

    def spatial_regions(
        self,
        proposition_id: PropositionId | str,
    ) -> tuple[SpatialRegion, ...]:
        identifier = PropositionId(str(proposition_id))
        if self.workspace.reasoner.core.assessment_for(identifier) is not PropositionAssessment.SUPPORTED:
            return ()
        return self.workspace.reasoner.core.spatial_regions_for(identifier)

    def point_within_region(
        self,
        point: SpatialPosition,
        region: SpatialRegion,
    ) -> bool:
        self._require_supported_position(point)
        self._require_supported_region(region)
        return point_within_region(point, region)

    def regions_overlap(
        self,
        first: SpatialRegion,
        second: SpatialRegion,
    ) -> bool:
        self._require_supported_region(first)
        self._require_supported_region(second)
        return regions_overlap(first, second)

    def _evidence_id(self, evidence_id: str) -> EvidenceId:
        return EvidenceId(evidence_id)

    def _require_social_concept(self, concept_id: ConceptId | str, label: str) -> None:
        identifier = ConceptId(str(concept_id))
        if self.workspace.reasoner.core.get_concept(identifier) is None:
            raise KeyError(f"unknown social {label} concept ID: {identifier}")

    def _validate_social_evidence(self, evidence_ids: tuple[str, ...]) -> None:
        known = {
            str(evidence.id)
            for proposition in self.workspace.reasoner.core.propositions()
            for evidence in self.workspace.reasoner.core.evidence_for(proposition.id)
        }
        for evidence_id in evidence_ids:
            if evidence_id not in known:
                raise ValueError(f"unknown social evidence ID: {evidence_id}")

    def _require_supported_measurement(self, value: QuantityMeasurement) -> None:
        if value not in self.quantity_measurements(value.proposition_id):
            raise ValueError("quantitative reasoning requires currently supported measurements")

    def _require_supported_position(self, value: SpatialPosition) -> None:
        if value not in self.spatial_positions(value.proposition_id):
            raise ValueError("spatial reasoning requires currently supported positions")

    def _require_supported_region(self, value: SpatialRegion) -> None:
        identifier = value.proposition_id
        core = self.workspace.reasoner.core
        if core.assessment_for(identifier) is not PropositionAssessment.SUPPORTED:
            raise ValueError("spatial reasoning requires a currently supported region")
        if value not in core.spatial_regions_for(identifier):
            raise ValueError("spatial region is not stored in this workspace")

    def inspect(self, proposition_id: PropositionId | str) -> PropositionRecord:
        identifier = PropositionId(str(proposition_id))
        proposition = self.workspace.reasoner.core.get_proposition(identifier)
        if proposition is None:
            raise KeyError(f"unknown proposition ID: {identifier}")
        return PropositionRecord(
            proposition,
            self.workspace.reasoner.core.assessment_for(identifier),
            self.workspace.reasoner.core.status_for(identifier),
            self.workspace.reasoner.core.evidence_for(identifier),
        )

    def evidence_summary(
        self,
        *,
        supported_only: bool = False,
    ) -> tuple[EvidenceSummary, ...]:
        """Report direct evidence without aggregating it into a probability."""
        return self.workspace.reasoner.evidence_summary(
            supported_only=supported_only
        )

    def uncertain_propositions(
        self,
        *,
        supported_only: bool = False,
    ) -> tuple[EvidenceSummary, ...]:
        """List propositions whose evidence assessment has uncertainty reasons."""
        return self.workspace.reasoner.uncertain_propositions(
            supported_only=supported_only
        )

    def explain(self, proposition_id: PropositionId | str) -> ExplanationReport:
        return self.workspace.reasoner.explainability(PropositionId(str(proposition_id)))

    def polarity_conflicts(self) -> tuple[PolarityConflict, ...]:
        """Return exact-frame positive/negative claim pairs for review."""
        return self.workspace.reasoner.polarity_conflicts()

    def load_native_knowledge(self, path: str) -> dict[str, int]:
        """Load an Eru-native CBit dataset; the source lexicon is not consulted."""
        return self.workspace.install_native_knowledge(read_native_dataset(path))

    def compare(
        self,
        left_id: PropositionId | str,
        right_id: PropositionId | str,
    ) -> CBitComparison:
        left = self.workspace.reasoner.core.get_cbit(PropositionId(str(left_id)))
        right = self.workspace.reasoner.core.get_cbit(PropositionId(str(right_id)))
        if left is None or right is None:
            raise ValueError("both proposition IDs must resolve to valid CBits")
        return self.workspace.compare(left, right)

    def hypothesize(
        self,
        target_kind: str,
        target_id: str,
        interpretation: str,
        *,
        context: str | None = None,
    ) -> SemanticHypothesis:
        return self.workspace.hypotheses.propose(
            target_kind, target_id, interpretation, context=context
        )

    def associate_concepts(
        self,
        concept_id: ConceptId | str,
        *,
        context: str | None = None,
        limit: int = 50,
    ) -> tuple[ConceptAssociation, ...]:
        """Return evidence-backed, one-hop concept links in the requested context."""
        return self.workspace.creativity.associations(
            self.workspace.reasoner.core,
            ConceptId(str(concept_id)),
            context=context,
            limit=limit,
        )

    def generate_ideas(
        self,
        concept_ids: tuple[ConceptId | str, ...],
        *,
        prompts: tuple[str, ...],
        context: str | None = None,
        max_ideas: int = 20,
    ) -> tuple[CreativeIdea, ...]:
        """Create bounded combination candidates; no candidate becomes a fact."""
        if not prompts or any(not prompt.strip() for prompt in prompts):
            raise ValueError("idea prompts must be non-empty")
        if max_ideas < 1:
            raise ValueError("idea limit must be positive")
        ideas: list[CreativeIdea] = []
        for prompt in prompts:
            remaining = max_ideas - len(ideas)
            if remaining <= 0:
                break
            ideas.extend(self.workspace.creativity.generate_ideas(
                self.workspace.reasoner.core,
                self.workspace.hypotheses,
                tuple(ConceptId(str(item)) for item in concept_ids),
                prompt=prompt,
                context=context,
                max_ideas=remaining,
            ))
        return tuple(ideas[:max_ideas])

    def combine_concepts(
        self,
        concept_ids: tuple[ConceptId | str, ...],
        *,
        prompt: str,
        context: str | None = None,
        max_ideas: int = 20,
    ) -> tuple[CreativeIdea, ...]:
        """Create explicit, provenance-linked combinations of existing concepts."""
        return self.workspace.creativity.generate_ideas(
            self.workspace.reasoner.core,
            self.workspace.hypotheses,
            tuple(ConceptId(str(item)) for item in concept_ids),
            prompt=prompt,
            context=context,
            max_ideas=max_ideas,
        )

    def imagine(
        self,
        premise_ids: tuple[PropositionId | str, ...],
        *,
        assumptions: tuple[str, ...],
        possibilities: tuple[str, ...],
        context: str | None = None,
        max_items: int = 20,
    ) -> HypotheticalScenario:
        """Record a caller-described hypothetical without asserting its contents."""
        identifiers = tuple(PropositionId(str(item)) for item in premise_ids)
        core = self.workspace.reasoner.core
        for identifier in identifiers:
            if core.get_proposition(identifier) is None:
                raise KeyError(f"unknown scenario premise proposition: {identifier}")
        return self.workspace.creativity.imagine(
            identifiers,
            assumptions=assumptions,
            possibilities=possibilities,
            context=context,
            max_items=max_items,
        )

    def create_design(
        self,
        component_ids: tuple[ConceptId | str, ...],
        *,
        context: str | None = None,
    ) -> DesignCandidate:
        """Store a candidate design using known concept IDs, not inferred meanings."""
        return self.workspace.creativity.create_design(
            self.workspace.reasoner.core,
            self.workspace.hypotheses,
            tuple(ConceptId(str(item)) for item in component_ids),
            context=context,
        )

    def evaluate_design(
        self,
        design_id: str,
        *,
        required_components: tuple[ConceptId | str, ...] = (),
        forbidden_components: tuple[ConceptId | str, ...] = (),
        aesthetic_ratings: tuple[tuple[str, float], ...] = (),
    ) -> DesignEvaluation:
        """Evaluate explicit component constraints and caller-rated aesthetic criteria."""
        return self.workspace.creativity.evaluate_design(
            design_id,
            required_components=tuple(str(item) for item in required_components),
            forbidden_components=tuple(str(item) for item in forbidden_components),
            aesthetic_ratings=aesthetic_ratings,
        )

    def generate_design_alternatives(
        self,
        design_id: str,
        substitute_ids: tuple[ConceptId | str, ...],
        *,
        max_alternatives: int = 20,
    ) -> tuple[DesignCandidate, ...]:
        """Generate bounded one-component substitutions of an existing design."""
        return self.workspace.creativity.alternatives(
            self.workspace.reasoner.core,
            self.workspace.hypotheses,
            design_id,
            tuple(ConceptId(str(item)) for item in substitute_ids),
            max_alternatives=max_alternatives,
        )

    def assess_innovation(self, design_id: str) -> InnovationAssessment:
        """Compare a candidate's component set with this ledger's designs only."""
        return self.workspace.creativity.assess_innovation(design_id)

    def recognize_intent_candidates(
        self,
        speaker_id: ConceptId | str,
        utterance: str,
        candidate_intents: tuple[str, ...],
        *,
        evidence_ids: tuple[str, ...] = (),
        context: str | None = None,
    ) -> IntentReading:
        """Store alternative intent readings without selecting one as true."""
        self._require_social_concept(speaker_id, "speaker")
        self._validate_social_evidence(evidence_ids)
        return self.workspace.social.record_intent_candidates(
            str(speaker_id), utterance, candidate_intents,
            evidence_ids=evidence_ids, context=context,
        )

    def record_perspective(
        self,
        agent_id: ConceptId | str,
        proposition_id: PropositionId | str,
        *,
        source: str,
        context: str | None = None,
    ) -> PerspectiveRecord:
        """Attribute a proposition to a perspective; this does not assert it."""
        self._require_social_concept(agent_id, "agent")
        identifier = PropositionId(str(proposition_id))
        if self.workspace.reasoner.core.get_proposition(identifier) is None:
            raise KeyError(f"unknown perspective proposition ID: {identifier}")
        return self.workspace.social.record_perspective(
            str(agent_id), str(identifier), source=source, context=context
        )

    def perspective(
        self,
        agent_id: ConceptId | str,
        *,
        context: str | None = None,
    ) -> tuple[PerspectiveRecord, ...]:
        """Return only propositions attributed to this agent and exact context."""
        self._require_social_concept(agent_id, "agent")
        return self.workspace.social.perspective(str(agent_id), context=context)

    def propose_social_inference(
        self,
        subject_id: ConceptId | str,
        interpretation: str,
        premise_ids: tuple[PropositionId | str, ...],
        *,
        context: str | None = None,
    ) -> SocialInferenceCandidate:
        """Create a review-only social inference from directly supported premises."""
        self._require_social_concept(subject_id, "subject")
        identifiers = tuple(PropositionId(str(item)) for item in premise_ids)
        if not identifiers:
            raise ValueError("social inference requires at least one premise")
        for identifier in identifiers:
            proposition = self.workspace.reasoner.core.get_proposition(identifier)
            if proposition is None:
                raise KeyError(f"unknown social inference premise: {identifier}")
            if self.workspace.reasoner.core.assessment_for(identifier) is not PropositionAssessment.SUPPORTED:
                raise ValueError("social inference premises must be directly supported")
            if proposition.context != context:
                raise ValueError("social inference premise context must match the candidate context")
        hypothesis = self.workspace.hypotheses.propose(
            "SOCIAL_INFERENCE",
            "|".join(str(item) for item in identifiers),
            interpretation,
            context=context,
        )
        return self.workspace.social.record_inference_candidate(
            str(subject_id), interpretation, tuple(str(item) for item in identifiers),
            context=context, hypothesis_id=hypothesis.id,
        )

    def record_relationship(
        self,
        first_id: ConceptId | str,
        relation: str,
        second_id: ConceptId | str,
        *,
        source: str,
        evidence_ids: tuple[str, ...] = (),
        context: str | None = None,
    ) -> RelationshipRecord:
        """Record an attributed relationship observation, preserving source and scope."""
        self._require_social_concept(first_id, "first participant")
        self._require_social_concept(second_id, "second participant")
        self._validate_social_evidence(evidence_ids)
        return self.workspace.social.record_relationship(
            str(first_id), relation, str(second_id), source=source,
            evidence_ids=evidence_ids, context=context,
        )

    def relationships(
        self,
        person_id: ConceptId | str,
        *,
        context: str | None = None,
    ) -> tuple[RelationshipRecord, ...]:
        self._require_social_concept(person_id, "person")
        return self.workspace.social.relationships(str(person_id), context=context)

    def guide_conversation(
        self,
        recipient_id: ConceptId | str,
        communication_goal: str,
        options: tuple[ConversationOption, ...],
        *,
        context: str | None = None,
        no_response_allowed: bool = False,
        max_options: int = 20,
    ) -> ConversationGuidance:
        """Rank caller-supplied response strategies; does not generate or send text."""
        self._require_social_concept(recipient_id, "recipient")
        return self.workspace.social.guide_conversation(
            str(recipient_id), communication_goal, options,
            context=context, no_response_allowed=no_response_allowed,
            max_options=max_options,
        )

    def interpret_emotion_candidates(
        self,
        person_id: ConceptId | str,
        observed_signal: str,
        candidate_emotions: tuple[tuple[str, float], ...],
        *,
        source: str,
        context: str | None = None,
    ) -> EmotionReading:
        """Record caller-proposed emotion readings, not a diagnosis or certainty."""
        self._require_social_concept(person_id, "person")
        return self.workspace.social.record_emotion_candidates(
            str(person_id), observed_signal, candidate_emotions,
            source=source, context=context,
        )

    def remember_interaction(
        self,
        participants: tuple[ConceptId | str, ...],
        description: str,
        *,
        source: str,
        evidence_ids: tuple[str, ...] = (),
        context: str | None = None,
    ) -> SocialMemory:
        """Persist a sourced interaction summary without inferred motive."""
        for participant in participants:
            self._require_social_concept(participant, "participant")
        self._validate_social_evidence(evidence_ids)
        return self.workspace.social.record_interaction(
            tuple(str(item) for item in participants), description,
            source=source, evidence_ids=evidence_ids, context=context,
        )

    def negotiate(
        self,
        first_party: ConceptId | str,
        second_party: ConceptId | str,
        first_positions: tuple[tuple[str, str], ...],
        second_positions: tuple[tuple[str, str], ...],
    ) -> NegotiationReport:
        """Report exact position overlap; no agreement or commitment is made."""
        self._require_social_concept(first_party, "first party")
        self._require_social_concept(second_party, "second party")
        return self.workspace.social.negotiate(
            str(first_party), str(second_party), first_positions, second_positions
        )

    def record_reputation_rating(
        self,
        target_id: ConceptId | str,
        rater_id: ConceptId | str,
        dimension: str,
        rating: float,
        *,
        source: str,
        evidence_ids: tuple[str, ...] = (),
        context: str | None = None,
    ) -> ReputationRating:
        """Store an attributed, context-scoped rating without a global reputation score."""
        self._require_social_concept(target_id, "reputation target")
        self._require_social_concept(rater_id, "reputation rater")
        self._validate_social_evidence(evidence_ids)
        return self.workspace.social.record_reputation_rating(
            str(target_id), str(rater_id), dimension, rating,
            source=source, evidence_ids=evidence_ids, context=context,
        )

    def reputation_summary(
        self,
        target_id: ConceptId | str,
        dimension: str,
        *,
        context: str | None = None,
    ) -> ReputationSummary:
        self._require_social_concept(target_id, "reputation target")
        return self.workspace.social.reputation_summary(
            str(target_id), dimension, context=context
        )

    def introspect_proposition(
        self, proposition_id: PropositionId | str
    ) -> tuple[ExplanationReport, ErrorAnalysis]:
        """Return proof explanation and conservative support audit for a claim."""
        identifier = PropositionId(str(proposition_id))
        explanation = self.workspace.reasoner.explainability(identifier)
        review = self.workspace.adaptation.analyze_error(
            self.workspace.reasoner, identifier
        )
        return explanation, review

    def self_reflection_report(
        self,
        *,
        context: str | None = None,
        subject_id: ConceptId | str | None = None,
        decision_id: str | None = None,
        previous_proposition_id: PropositionId | str | None = None,
    ) -> SelfReflectionReport:
        """Assemble attributed self-records and revision status without changing them."""
        normalized_subject_id = (
            None if subject_id is None else str(subject_id)
        )
        if normalized_subject_id is not None:
            self._require_social_concept(normalized_subject_id, "reflection subject")
        if decision_id is not None and not decision_id.strip():
            raise ValueError("decision ID must not be empty")
        previous_id = (
            None
            if previous_proposition_id is None
            else PropositionId(str(previous_proposition_id))
        )
        current_assessment = None
        if previous_id is not None:
            proposition = self.workspace.reasoner.core.get_proposition(previous_id)
            if proposition is None:
                raise KeyError(f"unknown proposition ID: {previous_id}")
            if proposition.context != context:
                raise ValueError("reflection context must match the proposition")
            current_assessment = self.workspace.reasoner.core.assessment_for(
                previous_id
            )

        ledger = self.workspace.self_reasoning
        revisions = tuple(
            BeliefRevisionReview(
                item,
                self.workspace.hypotheses.get(item.hypothesis_id).status,
                self.workspace.hypotheses.get(item.hypothesis_id).history,
            )
            for item in ledger.belief_revisions
            if item.context == context
            and (
                previous_id is None
                or item.previous_proposition_id == str(previous_id)
            )
        )
        return SelfReflectionReport(
            context,
            normalized_subject_id,
            decision_id,
            None if previous_id is None else str(previous_id),
            current_assessment,
            ledger.self_model(context=context),
            ledger.capability_assessments(context=context),
            tuple(
                item
                for item in ledger.motivations
                if item.context == context
                and (decision_id is None or item.decision_id == decision_id)
            ),
            tuple(
                item
                for item in ledger.decision_reflections
                if item.context == context
                and (decision_id is None or item.decision_id == decision_id)
            ),
            revisions,
            tuple(
                item
                for item in self.workspace.emotional.emotional_states
                if item.context == context
                and (
                    normalized_subject_id is None
                    or item.subject_id == normalized_subject_id
                )
            ),
            tuple(
                item
                for item in self.workspace.emotional.interpretations
                if item.context == context
                and (
                    normalized_subject_id is None
                    or item.subject_id == normalized_subject_id
                )
            ),
            tuple(
                item
                for item in self.workspace.emotional.motivations
                if item.context == context
                and (
                    normalized_subject_id is None
                    or item.subject_id == normalized_subject_id
                )
            ),
            tuple(
                item
                for item in self.workspace.emotional.preferences
                if item.context == context
                and (
                    normalized_subject_id is None
                    or item.subject_id == normalized_subject_id
                )
            ),
        )

    def record_self_model_candidate(
        self,
        self_id: ConceptId | str,
        aspect: str,
        interpretation: str,
        *,
        source: str,
        evidence_ids: tuple[str, ...] = (),
        context: str | None = None,
    ) -> SelfModelCandidate:
        """Record a sourced, review-only description of Eru's own state or trait."""
        self._require_social_concept(self_id, "self")
        self._validate_social_evidence(evidence_ids)
        return self.workspace.self_reasoning.propose_self_model(
            str(self_id), aspect, interpretation, source=source,
            evidence_ids=evidence_ids, context=context,
            hypotheses=self.workspace.hypotheses,
        )

    def self_model(
        self, *, context: str | None = None
    ) -> tuple[SelfModelCandidate, ...]:
        return self.workspace.self_reasoning.self_model(context=context)

    def assess_capability(
        self,
        capability: str,
        status: CapabilityStatus,
        *,
        limitations: tuple[str, ...] = (),
        source: str,
        evidence_ids: tuple[str, ...] = (),
        context: str | None = None,
    ) -> CapabilityDeclaration:
        """Record an attributed capability assessment; no capability is auto-certified."""
        self._validate_social_evidence(evidence_ids)
        return self.workspace.self_reasoning.declare_capability(
            capability, status, limitations, source=source,
            evidence_ids=evidence_ids, context=context,
        )

    def capability_assessments(
        self, *, context: str | None = None
    ) -> tuple[CapabilityDeclaration, ...]:
        return self.workspace.self_reasoning.capability_assessments(context=context)

    def record_motivation(
        self,
        decision_id: str,
        goal_id: str,
        reasons: tuple[str, ...],
        *,
        source: str,
        evidence_ids: tuple[str, ...] = (),
        context: str | None = None,
    ) -> MotivationRecord:
        """Attribute declared reasons to an explicitly registered goal and decision."""
        goal = next(
            (item for item in self._goals.all() if item.id == goal_id), None
        )
        if goal is None:
            raise KeyError(f"unknown goal ID: {goal_id}")
        if goal.context != context:
            raise ValueError("motivation context must match the registered goal")
        if not decision_id.strip():
            raise ValueError("decision ID must not be empty")
        self._validate_social_evidence(evidence_ids)
        return self.workspace.self_reasoning.record_motivation(
            decision_id, goal_id, reasons, source=source,
            evidence_ids=evidence_ids, context=context,
        )

    def evaluate_own_decision(
        self,
        decision_id: str,
        assessment: DecisionAssessment,
        rationale: str,
        *,
        source: str,
        evidence_ids: tuple[str, ...] = (),
        context: str | None = None,
    ) -> DecisionReflection:
        """Store an attributed decision review; no success metric is inferred."""
        self._validate_social_evidence(evidence_ids)
        return self.workspace.self_reasoning.reflect_on_decision(
            decision_id, assessment, rationale, source=source,
            evidence_ids=evidence_ids, context=context,
        )

    def revise_self_model(
        self,
        previous_proposition_id: PropositionId | str,
        interpretation: str,
        reason: str,
        *,
        source: str,
        evidence_ids: tuple[str, ...] = (),
        context: str | None = None,
    ) -> BeliefRevisionCandidate:
        """Propose a revised self-belief while preserving the previous record."""
        return self._propose_belief_revision(
            previous_proposition_id, interpretation, reason,
            target_kind="SELF_BELIEF_REVISION",
            source=source, evidence_ids=evidence_ids, context=context,
        )

    def revise_belief(
        self,
        previous_proposition_id: PropositionId | str,
        interpretation: str,
        reason: str,
        *,
        source: str,
        evidence_ids: tuple[str, ...] = (),
        context: str | None = None,
    ) -> BeliefRevisionCandidate:
        """Propose a candidate reinterpretation without overwriting prior belief."""
        return self._propose_belief_revision(
            previous_proposition_id, interpretation, reason,
            target_kind="BELIEF_REVISION",
            source=source, evidence_ids=evidence_ids, context=context,
        )

    def _propose_belief_revision(
        self,
        previous_proposition_id: PropositionId | str,
        interpretation: str,
        reason: str,
        *,
        target_kind: str,
        source: str,
        evidence_ids: tuple[str, ...],
        context: str | None,
    ) -> BeliefRevisionCandidate:
        identifier = PropositionId(str(previous_proposition_id))
        proposition = self.workspace.reasoner.core.get_proposition(identifier)
        if proposition is None:
            raise KeyError(f"unknown previous proposition ID: {identifier}")
        if proposition.context != context:
            raise ValueError("revision context must match the previous proposition")
        self._validate_social_evidence(evidence_ids)
        return self.workspace.self_reasoning.propose_belief_revision(
            str(identifier), interpretation, reason, source=source,
            evidence_ids=evidence_ids, context=context,
            hypotheses=self.workspace.hypotheses,
            target_kind=target_kind,
        )

    def record_emotional_state(
        self,
        subject_id: ConceptId | str,
        label: str,
        valence: AffectValence,
        intensity: float,
        *,
        source: str,
        evidence_ids: tuple[str, ...] = (),
        context: str | None = None,
        observed_at: str | None = None,
    ) -> EmotionalStateRecord:
        """Store an explicitly attributed affect label and bounded intensity."""
        self._require_social_concept(subject_id, "emotional-state subject")
        self._validate_social_evidence(evidence_ids)
        return self.workspace.emotional.record_state(
            str(subject_id), label, valence, intensity,
            source=source, evidence_ids=evidence_ids, context=context,
            observed_at=observed_at,
        )

    def emotional_state_history(
        self,
        subject_id: ConceptId | str,
        *,
        context: str | None = None,
    ) -> tuple[EmotionalStateRecord, ...]:
        self._require_social_concept(subject_id, "emotional-state subject")
        return self.workspace.emotional.state_history(str(subject_id), context=context)

    def interpret_emotional_signal(
        self,
        subject_id: ConceptId | str,
        signal: str,
        candidate_labels: tuple[str, ...],
        *,
        source: str,
        evidence_ids: tuple[str, ...] = (),
        context: str | None = None,
    ) -> EmotionalInterpretation:
        """Record candidate interpretations without asserting an emotion."""
        self._require_social_concept(subject_id, "emotional-signal subject")
        self._validate_social_evidence(evidence_ids)
        return self.workspace.emotional.interpret_signal(
            str(subject_id), signal, candidate_labels, source=source,
            evidence_ids=evidence_ids, context=context,
        )

    def form_preference(
        self,
        subject_id: ConceptId | str,
        target: str,
        direction: str,
        strength: float,
        *,
        source: str,
        evidence_ids: tuple[str, ...] = (),
        context: str | None = None,
    ) -> PreferenceRecord:
        """Store an attributed preference without using it to rank goals/actions."""
        self._require_social_concept(subject_id, "preference subject")
        self._validate_social_evidence(evidence_ids)
        return self.workspace.emotional.record_preference(
            str(subject_id), target, direction, strength, source=source,
            evidence_ids=evidence_ids, context=context,
        )

    def record_motivation_state(
        self,
        subject_id: ConceptId | str,
        kind: MotivationKind,
        target: str,
        reasons: tuple[str, ...],
        *,
        source: str,
        evidence_ids: tuple[str, ...] = (),
        context: str | None = None,
    ) -> AffectiveMotivationRecord:
        """Record explicit desire/interest/attachment/aversion with provenance."""
        self._require_social_concept(subject_id, "motivation subject")
        self._validate_social_evidence(evidence_ids)
        return self.workspace.emotional.record_motivation(
            str(subject_id), kind, target, reasons, source=source,
            evidence_ids=evidence_ids, context=context,
        )

    def develop_interest(
        self,
        subject_id: ConceptId | str,
        topic: str,
        reasons: tuple[str, ...],
        *,
        source: str,
        evidence_ids: tuple[str, ...] = (),
        context: str | None = None,
    ) -> AffectiveMotivationRecord:
        self._require_social_concept(subject_id, "interest subject")
        self._validate_social_evidence(evidence_ids)
        return self.workspace.emotional.develop_interest(
            str(subject_id), topic, reasons, source=source,
            evidence_ids=evidence_ids, context=context,
        )

    def motivation_conflicts(
        self, *, context: str | None = None
    ) -> tuple[MotivationConflict, ...]:
        return self.workspace.emotional.assess_conflicts(context=context)

    def suggest_emotional_regulation(
        self,
        state_record_id: str,
        strategy: str,
        rationale: str,
        *,
        source: str,
        context: str | None = None,
    ) -> RegulationSuggestion:
        """Store a proposed regulation strategy; it does not apply the strategy."""
        return self.workspace.emotional.suggest_regulation(
            state_record_id, strategy, rationale, source=source, context=context
        )

    def plan_communication(
        self,
        recipient_id: ConceptId | str,
        intended_goal: str,
        *,
        tone: str,
        voice_profile: str,
        timing: CommunicationTiming,
        mode: CommunicationMode,
        selected_proposition_ids: tuple[PropositionId | str, ...] = (),
        disclose_uncertainty: bool = False,
        draft_text: str | None = None,
        framing_label: str | None = None,
        context: str | None = None,
    ) -> CommunicationPlan:
        """Plan caller-authored communication; no content is generated or sent."""
        self._require_social_concept(recipient_id, "communication recipient")
        return self.workspace.communication.plan(
            self.workspace.reasoner,
            str(recipient_id),
            intended_goal,
            context=context,
            tone=tone,
            voice_profile=voice_profile,
            timing=timing,
            mode=mode,
            selected_proposition_ids=tuple(
                PropositionId(str(item)) for item in selected_proposition_ids
            ),
            disclose_uncertainty=disclose_uncertainty,
            draft_text=draft_text,
            framing_label=framing_label,
        )

    def answer_factual_query(
        self,
        query: TriplePattern,
        *,
        context: str | None = None,
        disclose_uncertainty: bool = False,
        max_claims: int = 10,
    ) -> FactualResponse:
        """Find exact supported matches and prepare a cited, non-sent response."""
        return self.workspace.communication.answer_factual_query(
            self.workspace.reasoner,
            self.workspace.rules,
            query,
            context=context,
            disclose_uncertainty=disclose_uncertainty,
            max_claims=max_claims,
        )

    def communication_plan(self, plan_id: str) -> CommunicationPlan:
        return self.workspace.communication.get(plan_id)

    def draft_factual_response(
        self,
        selected_proposition_ids: tuple[PropositionId | str, ...],
        *,
        context: str | None = None,
        disclose_uncertainty: bool = False,
    ) -> FactualDraft:
        """Create a reviewable factual draft from exact selected proposition records."""
        return self.workspace.communication.draft_factual_response(
            self.workspace.reasoner,
            tuple(PropositionId(str(item)) for item in selected_proposition_ids),
            context=context,
            disclose_uncertainty=disclose_uncertainty,
        )

    def compare_hypotheses(
        self, first_id: str, second_id: str
    ) -> HypothesisComparison:
        return self.workspace.hypotheses.compare(first_id, second_id)

    def attach_hypothesis_evidence(
        self,
        hypothesis_id: str,
        evidence_id: str,
        *,
        supports: bool,
    ) -> SemanticHypothesis:
        return self.workspace.attach_hypothesis_evidence(
            hypothesis_id, evidence_id, supports=supports
        )

    def adjudicate_hypothesis(
        self,
        hypothesis_id: str,
        status: HypothesisStatus,
        *,
        reason: str,
    ) -> SemanticHypothesis:
        """Record an explicit, reasoned human/system adjudication event."""
        return self.workspace.hypotheses.adjudicate(
            hypothesis_id, status, reason=reason
        )

    def record_feedback(
        self,
        actual_proposition_id: PropositionId | str,
        corrected_proposition_id: PropositionId | str | None,
        *,
        source: str,
        notes: str | None = None,
    ) -> FeedbackRecord:
        actual = PropositionId(str(actual_proposition_id))
        corrected = (
            None
            if corrected_proposition_id is None
            else PropositionId(str(corrected_proposition_id))
        )
        trace = snapshot_reasoning_trace(self.workspace.reasoner, actual)
        rule_names = {
            derivation.rule
            for node in trace.nodes
            for derivation in node.derivations
        }
        rule_definitions = tuple(
            (
                rule.name,
                json.dumps(rule.to_dict(), sort_keys=True, separators=(",", ":")),
            )
            for rule in self._rules.values()
            if rule.name in rule_names
        )
        return self.workspace.adaptation.record_feedback(
            self.workspace.reasoner,
            actual,
            corrected,
            source=source,
            notes=notes,
            rule_definitions=rule_definitions,
        )

    def record_decision_outcome(
        self,
        decision_id: str,
        context: str,
        action: str,
        reward: Decimal | int | float | str,
        *,
        source: str,
        evidence_ids: tuple[str, ...] = (),
        notes: str | None = None,
        strategy: str | None = None,
    ) -> DecisionOutcome:
        """Store a bounded decision reward; this does not train a model."""
        for evidence_id in evidence_ids:
            if not any(
                str(evidence.id) == evidence_id
                for evidence in self.workspace.reasoner.core.evidences()
            ):
                raise ValueError(f"unknown outcome evidence ID: {evidence_id}")
        return self.workspace.adaptation.record_outcome(
            decision_id,
            context,
            action,
            reward,
            source=source,
            evidence_ids=evidence_ids,
            notes=notes,
            strategy=strategy,
        )

    def record_reasoning_operation_outcome(
        self,
        task_id: str,
        run_number: int,
        operation: str,
        reward: Decimal | int | float | str,
        *,
        source: str,
        evidence_ids: tuple[str, ...] = (),
        notes: str | None = None,
    ) -> DecisionOutcome:
        """Record an explicit evaluator rating for a completed controller choice.

        Ratings are retained in the adaptation ledger and can make a small,
        auditable adjustment to later operation selection in the same context.
        They do not change rules or evidence.
        """
        if run_number < 1:
            raise ValueError("reasoning run number must be positive")
        if not operation.strip():
            raise ValueError("reasoning operation name must not be empty")
        record = self.reasoning_task(task_id)
        task = record["task"]
        runs = record["runs"]
        if not isinstance(task, dict) or not isinstance(runs, list):
            raise ValueError("saved reasoning task record is invalid")
        if run_number > len(runs):
            raise ValueError(f"unknown reasoning run number: {run_number}")
        run = runs[run_number - 1]
        steps = run.get("steps") if isinstance(run, dict) else None
        if not isinstance(steps, list) or not any(
            isinstance(step, dict) and step.get("operation") == operation
            for step in steps
        ):
            raise ValueError(
                f"operation was not selected in reasoning run {run_number}: {operation}"
            )
        raw_context = task.get("context")
        if not isinstance(raw_context, (str, type(None))):
            raise ValueError("saved reasoning task context is invalid")
        context = raw_context or "__unscoped__"
        decision_id = f"reasoning-outcome:{task_id}:{run_number}:{operation}"
        return self.record_decision_outcome(
            decision_id,
            context,
            f"reasoning-operation:{operation}",
            reward,
            source=source,
            evidence_ids=evidence_ids,
            notes=notes,
            strategy="reasoning-controller-v1",
        )

    def action_values(self, *, context: str) -> tuple[ActionValue, ...]:
        return self.workspace.adaptation.action_values(context=context)

    def record_source_reliability_review(
        self,
        review_id: str,
        source: str,
        reward: Decimal | int | float | str,
        *,
        reviewer: str,
        evidence_ids: tuple[PropositionId | str, ...],
        context: str | None = None,
        notes: str | None = None,
    ) -> SourceReliabilityReview:
        """Record explicit reviewer feedback about cited source evidence.

        Scores are evaluator judgments in [-1, 1], not evidence truth values.
        They are retained as source history and never change claim assessments.
        """
        if not evidence_ids:
            raise ValueError("source reliability review needs evidence IDs")
        normalized_ids = tuple(str(item) for item in evidence_ids)
        evidence_by_id = {
            str(item.id): item
            for item in self.workspace.reasoner.core.evidences()
        }
        for evidence_id in normalized_ids:
            item = evidence_by_id.get(evidence_id)
            if item is None:
                raise ValueError(f"unknown source reliability evidence ID: {evidence_id}")
            if item.source != source:
                raise ValueError(
                    f"evidence {evidence_id} was recorded under source {item.source!r}, "
                    f"not {source!r}"
                )
            proposition = self.workspace.reasoner.core.get_proposition(
                item.proposition_id
            )
            if proposition is None:
                raise ValueError(f"source reliability evidence has no proposition: {evidence_id}")
            if context is not None and proposition.context != context:
                raise ValueError(
                    f"evidence {evidence_id} does not belong to context {context!r}"
                )
        return self.workspace.adaptation.record_source_reliability_review(
            review_id,
            source,
            reward,
            reviewer=reviewer,
            evidence_ids=normalized_ids,
            context=context,
            notes=notes,
        )

    def source_reliability_value(
        self,
        source: str,
        *,
        context: str | None,
    ) -> tuple[int, Decimal | None, str, tuple[str, ...]]:
        """Return explicitly reviewed source history in the exact requested scope."""
        return self.workspace.adaptation.source_reliability_value(
            source,
            context=context,
        )

    def recommend_action(self, *, context: str) -> ActionValue | None:
        return self.workspace.adaptation.recommend_action(context=context)

    def learn_rule_candidate(
        self,
        premise_ids: tuple[PropositionId | str, ...],
        conclusion_id: PropositionId | str,
        *,
        minimum_demonstrations: int = 2,
    ) -> LearnedRuleCandidate | None:
        """Generalize repeated supported examples without registering a rule."""
        return self.workspace.adaptation.propose_rule_candidate(
            self.workspace.reasoner,
            self.workspace.hypotheses,
            tuple(PropositionId(str(item)) for item in premise_ids),
            PropositionId(str(conclusion_id)),
            minimum_demonstrations=minimum_demonstrations,
        )

    def analyze_error(
        self,
        proposition_id: PropositionId | str,
    ) -> ErrorAnalysis:
        return self.workspace.adaptation.analyze_error(
            self.workspace.reasoner,
            PropositionId(str(proposition_id)),
        )

    def propose_transfer(
        self,
        proposition_id: PropositionId | str,
        *,
        target_context: str,
    ) -> SemanticHypothesis:
        """Create a review-only transfer candidate; never copy the source fact."""
        identifier = PropositionId(str(proposition_id))
        core = self.workspace.reasoner.core
        proposition = core.get_proposition(identifier)
        if proposition is None:
            raise KeyError(f"unknown proposition ID: {identifier}")
        if core.assessment_for(identifier) is not PropositionAssessment.SUPPORTED:
            raise ValueError("transfer candidates require a currently supported source")
        if not target_context.strip() or target_context == proposition.context:
            raise ValueError("target context must be non-empty and differ from source context")
        return self.workspace.hypotheses.propose(
            "KNOWLEDGE_TRANSFER",
            str(identifier),
            f"Review whether supported proposition {identifier} transfers to context {target_context!r}.",
            context=target_context,
        )

    def learning_gaps(self, *, limit: int = 20) -> tuple[LearningGap, ...]:
        return self.workspace.adaptation.learning_gaps(
            self.workspace.reasoner.core,
            self.workspace.hypotheses,
            limit=limit,
        )

    def supersede_hypothesis(
        self,
        old_id: str,
        new_id: str,
        *,
        reason: str,
    ) -> SemanticHypothesis:
        """Link an older interpretation to its replacement candidate."""
        return self.workspace.hypotheses.supersede(old_id, new_id, reason=reason)

    def snapshot(self) -> dict[str, object]:
        return {
            "format": self.FORMAT,
            "version": self.VERSION,
            "workspace": self.workspace.to_dict(),
            "rules": [rule.to_dict() for rule in self._rules.values()],
            "unary_candidate_rules": [
                {"hypothesis_id": hypothesis_id, "rule": rule.to_dict()}
                for hypothesis_id, rule in self._unary_candidate_rules.items()
            ],
            "unary_rules": [
                {"hypothesis_id": hypothesis_id, "rule": rule.to_dict()}
                for hypothesis_id, rule in self._unary_rules.items()
            ],
            "candidate_rules": [
                {"hypothesis_id": hypothesis_id, "rule": rule.to_dict()}
                for hypothesis_id, rule in self._candidate_rules.items()
            ],
            "actions": [action.to_dict() for action in self._actions.values()],
            "scenario_actions": [action.to_dict() for action in self._scenario_actions.values()],
            "goals": self._goals.to_dict(),
            "reasoning_tasks": [
                {"task_id": task_id, **deepcopy(record)}
                for task_id, record in self._reasoning_tasks.items()
            ],
        }

    def save(self, path: str) -> None:
        """Persist workspace state, declarative data, and controller task history."""
        save_snapshot(self.snapshot(), path)

    @classmethod
    def load(
        cls,
        path: str,
        *,
        lexical_base: OpenEnglishWordNet | None = None,
    ) -> "DeveloperInterface":
        """Restore a saved interface snapshot and its declarative rules."""
        return cls.restore(load_snapshot(path), lexical_base=lexical_base)

    @classmethod
    def restore(
        cls,
        payload: dict[str, object],
        *,
        rules: Iterable[TripleRule] = (),
        lexical_base: OpenEnglishWordNet | None = None,
    ) -> "DeveloperInterface":
        version = payload.get("version")
        if payload.get("format") != cls.FORMAT or version not in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11):
            raise ValueError("unsupported developer-interface snapshot")
        raw_workspace = payload.get("workspace")
        if not isinstance(raw_workspace, dict):
            raise TypeError("workspace snapshot must be an object")
        raw_rules = payload.get("rules", [])
        if not isinstance(raw_rules, list):
            raise TypeError("rules snapshot must be a list")
        raw_candidate_rules = payload.get("candidate_rules", [])
        raw_unary_candidate_rules = payload.get("unary_candidate_rules", [])
        raw_unary_rules = payload.get("unary_rules", [])
        if not isinstance(raw_unary_candidate_rules, list) or not isinstance(raw_unary_rules, list):
            raise TypeError("unary candidate and active rule snapshots must be lists")
        if not isinstance(raw_candidate_rules, list):
            raise TypeError("candidate_rules snapshot must be a list")
        raw_actions = payload.get("actions", [])
        raw_scenario_actions = payload.get("scenario_actions", [])
        raw_goals = payload.get("goals")
        raw_reasoning_tasks = payload.get("reasoning_tasks", [])
        if (
            not isinstance(raw_actions, list)
            or not isinstance(raw_scenario_actions, list)
            or not isinstance(raw_reasoning_tasks, list)
        ):
            raise TypeError("actions, scenario_actions, and reasoning_tasks snapshots must be lists")
        if version == 1:
            goals = GoalAgenda()
        else:
            if not isinstance(raw_goals, dict):
                raise TypeError("goals snapshot must be an object")
            goals = GoalAgenda.from_dict(raw_goals)
        result = cls(ReasoningWorkspace.from_dict(raw_workspace), lexical_base=lexical_base)
        result._goals = goals
        goal_records = {item.id: item for item in goals.all()}
        for motivation in result.workspace.self_reasoning.motivations:
            goal = goal_records.get(motivation.goal_id)
            if goal is None:
                raise ValueError(
                    f"self-reasoning record references unknown goal: {motivation.goal_id}"
                )
            if goal.context != motivation.context:
                raise ValueError("self-reasoning motivation context does not match its goal")
        restored_rules = [TripleRule.from_dict(item) for item in raw_rules]
        for rule in (*restored_rules, *tuple(rules)):
            result.register_rule(rule)
        for raw_candidate in raw_unary_candidate_rules:
            if not isinstance(raw_candidate, dict):
                raise TypeError("unary candidate snapshot entries must be objects")
            hypothesis_id = raw_candidate.get("hypothesis_id")
            raw_rule = raw_candidate.get("rule")
            if not isinstance(hypothesis_id, str) or not isinstance(raw_rule, dict):
                raise TypeError("unary candidate snapshot needs a hypothesis ID and rule")
            hypothesis = result.workspace.hypotheses.get(hypothesis_id)
            if hypothesis.target_kind != "UNARY_PROPERTY_RULE":
                raise ValueError("unary candidate references a non-unary-rule hypothesis")
            rule = UnaryPropertyRule.from_dict(raw_rule)
            if rule.hypothesis_id != hypothesis_id:
                raise ValueError("unary candidate hypothesis ID does not match its rule")
            discovery_hypothesis = result.workspace.hypotheses.get(
                rule.discovery_hypothesis_id
            )
            if discovery_hypothesis.target_kind != "PROPERTY_ASSOCIATION":
                raise ValueError("unary candidate references a non-association discovery hypothesis")
            known_concepts = {
                concept.id for concept in result.workspace.reasoner.core.concepts()
            }
            referenced_subjects = (
                set(rule.discovery_subject_ids)
                | set(rule.validation_subject_ids)
                | set(rule.supporting_subject_ids)
                | set(rule.challenging_subject_ids)
                | set(rule.ambiguous_subject_ids)
            )
            if referenced_subjects - known_concepts:
                raise ValueError("unary candidate references missing semantic concepts")
            known_evidence = {
                str(item.id)
                for proposition in result.workspace.reasoner.core.propositions()
                for item in result.workspace.reasoner.core.evidence_for(proposition.id)
            }
            if (set(rule.discovery_evidence_ids) | set(rule.validation_evidence_ids)) - known_evidence:
                raise ValueError("unary candidate references missing semantic evidence")
            result._unary_candidate_rules[hypothesis_id] = rule
        for raw_active in raw_unary_rules:
            if not isinstance(raw_active, dict):
                raise TypeError("active unary rule snapshot entries must be objects")
            hypothesis_id = raw_active.get("hypothesis_id")
            raw_rule = raw_active.get("rule")
            if not isinstance(hypothesis_id, str) or not isinstance(raw_rule, dict):
                raise TypeError("active unary rule snapshot needs a hypothesis ID and rule")
            hypothesis = result.workspace.hypotheses.get(hypothesis_id)
            if hypothesis.status is not HypothesisStatus.CONFIRMED:
                raise ValueError("active unary rule hypothesis is not explicitly confirmed")
            rule = UnaryPropertyRule.from_dict(raw_rule)
            if rule.hypothesis_id != hypothesis_id or result._unary_candidate_rules.get(hypothesis_id) != rule:
                raise ValueError("active unary rule does not match its frozen candidate")
            discovery_hypothesis = result.workspace.hypotheses.get(
                rule.discovery_hypothesis_id
            )
            if discovery_hypothesis.status not in {
                HypothesisStatus.SUPPORTED,
                HypothesisStatus.CONFIRMED,
            }:
                raise ValueError("active unary rule discovery hypothesis is not supported")
            result._unary_rules[hypothesis_id] = rule
        for raw_candidate in raw_candidate_rules:
            if not isinstance(raw_candidate, dict):
                raise TypeError("candidate rule snapshot must be an object")
            hypothesis_id = raw_candidate.get("hypothesis_id")
            raw_rule = raw_candidate.get("rule")
            if not isinstance(hypothesis_id, str) or not isinstance(raw_rule, dict):
                raise TypeError("candidate rule snapshot needs a hypothesis ID and rule")
            hypothesis = result.workspace.hypotheses.get(hypothesis_id)
            if hypothesis.target_kind not in {"INDUCTIVE_RULE", "RULE_REVISION"}:
                raise ValueError("candidate rule references a non-rule hypothesis")
            result._candidate_rules[hypothesis_id] = TripleRule.from_dict(raw_rule)
        for raw_action in raw_actions:
            if not isinstance(raw_action, dict):
                raise TypeError("action snapshot must be an object")
            result.register_action(ActionSchema.from_dict(raw_action))
        for raw_scenario_action in raw_scenario_actions:
            if not isinstance(raw_scenario_action, dict):
                raise TypeError("scenario action snapshot entries must be objects")
            result.register_scenario_action(ScenarioAction.from_dict(raw_scenario_action))
        for raw_task in raw_reasoning_tasks:
            if not isinstance(raw_task, dict):
                raise TypeError("reasoning task snapshot entries must be objects")
            task_id = raw_task.get("task_id")
            task = raw_task.get("task")
            runs = raw_task.get("runs")
            if (
                not isinstance(task_id, str)
                or not task_id.strip()
                or not isinstance(task, dict)
                or not isinstance(runs, list)
                or any(not isinstance(item, dict) for item in runs)
            ):
                raise TypeError("reasoning task snapshots need an ID, task, and run list")
            if task_id in result._reasoning_tasks:
                raise ValueError("reasoning task snapshot contains duplicate IDs")
            goal_ids = task.get("goal_ids")
            query_patterns = task.get("query_patterns", [])
            context = task.get("context")
            if (
                not isinstance(goal_ids, list)
                or any(not isinstance(item, str) for item in goal_ids)
                or not isinstance(query_patterns, list)
                or not isinstance(context, (str, type(None)))
            ):
                raise TypeError("reasoning task definition has invalid goals or context")
            if not goal_ids and not query_patterns:
                raise ValueError("reasoning task snapshot has no goals or query patterns")
            for goal_id in goal_ids:
                goal = result.workspace.reasoner.core.get_proposition(PropositionId(goal_id))
                if goal is None or goal.context != context:
                    raise ValueError("reasoning task snapshot references a missing or mismatched goal")
            for pattern in query_patterns:
                if not isinstance(pattern, dict):
                    raise TypeError("reasoning query-pattern snapshot entries must be objects")
                slots = (pattern.get("subject"), pattern.get("predicate"), pattern.get("object"))
                predicate_any = pattern.get("predicate_any", [])
                if (
                    not isinstance(predicate_any, list)
                    or not any(item is not None for item in slots) and not predicate_any
                    or any(item is not None and (not isinstance(item, str) or not item.strip()) for item in slots)
                    or any(not isinstance(item, str) or not item.strip() for item in predicate_any)
                ):
                    raise ValueError("reasoning query-pattern snapshot has invalid slots")
            result._reasoning_tasks[task_id] = {
                "task": deepcopy(task),
                "runs": deepcopy(runs),
            }
        return result
