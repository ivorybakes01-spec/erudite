"""One explicit, inspectable cycle coordinating Eru's reasoning services.

The cycle selects only operations for which the caller supplied structured inputs.
It does not infer missing scenario branches, probabilities, consequence assessments,
or action models from prose. Planning is delegated to ReasoningController when
explicitly requested by its ReasoningTask. Decisions are reports, never execution.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from uuid import uuid4

from eru.dev.interface import DeveloperInterface
from eru.ethics.decision_integration import (
    EthicalDecisionCoordinator,
    EthicalDecisionResult,
    EthicalDecisionStatus,
)
from eru.ethics.deliberation import (
    DeliberationCase,
    DeliberationEngine,
    DeliberationReport,
    possibilities_from_scenario_run,
)
from eru.ethics.principles import MoralPrincipleRegistry
from eru.knowledge.core.reasoning_controller import (
    ReasoningController,
    ReasoningReport,
    ReasoningTask,
)
from eru.knowledge.core.planning import PlanningPattern
from eru.knowledge.core.scenario_reasoner import (
    ScenarioAction,
    ScenarioChange,
    ScenarioReasoner,
    ScenarioState,
)
from eru.knowledge.core.uncertain_decisions import (
    DecisionContext,
    UncertainAction,
    UncertainDecisionPolicy,
)
from eru.runtime.output_intelligence import OutputPlan
from eru.runtime.pre_output import (
    PreOutputDeliberation,
    PreOutputDeliberator,
)


class CycleStageStatus(str, Enum):
    COMPLETED = "COMPLETED"
    SKIPPED = "SKIPPED"
    BLOCKED = "BLOCKED"


@dataclass(frozen=True)
class CycleStage:
    name: str
    status: CycleStageStatus
    rationale: str
    summary: str


@dataclass(frozen=True)
class ReasoningCycleRequest:
    """Structured inputs for one bounded cycle; omitted services are skipped."""

    question: str
    draft: str
    upstream_status: str
    answer_basis: str
    incoming_act: str = "QUESTION"
    outgoing_act: str = "ANSWER"
    reasoning_task: ReasoningTask | None = None
    scenario_run: object | None = None
    scenario_initial_state: ScenarioState | None = None
    scenario_actions: tuple[ScenarioAction, ...] | None = None
    scenario_changes: tuple[ScenarioChange, ...] = ()
    scenario_goal: PlanningPattern | None = None
    scenario_max_depth: int = 4
    scenario_max_scenarios: int = 256
    deliberation_case: DeliberationCase | None = None
    principles: MoralPrincipleRegistry | None = None
    uncertain_actions: tuple[UncertainAction, ...] | None = None
    decision_context: DecisionContext | None = None
    ethical_assessment_complete: bool | None = None
    decision_policy: UncertainDecisionPolicy = UncertainDecisionPolicy()
    context_considerations: tuple[str, ...] = ()
    output_plan: OutputPlan | None = None

    def __post_init__(self) -> None:
        for name in ("question", "draft", "upstream_status", "answer_basis",
                     "incoming_act", "outgoing_act"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty text")
        if self.output_plan is not None and not isinstance(self.output_plan, OutputPlan):
            raise TypeError("output_plan must be an OutputPlan or None")
        if not isinstance(self.context_considerations, tuple) or any(
            not isinstance(item, str) or not item.strip()
            for item in self.context_considerations
        ):
            raise ValueError("context_considerations must be a tuple of non-empty strings")

        if (self.deliberation_case is None) != (self.principles is None):
            raise ValueError("deliberation_case and principles must be supplied together")
        if (self.scenario_initial_state is None) != (self.scenario_actions is None):
            raise ValueError(
                "scenario exploration requires both an initial state and action tuple"
            )
        if self.scenario_run is not None and self.scenario_initial_state is not None:
            raise ValueError("supply either a precomputed scenario_run or scenario inputs, not both")
        if not isinstance(self.scenario_changes, tuple):
            raise TypeError("scenario_changes must be a tuple")
        if self.scenario_changes and self.scenario_initial_state is None:
            raise ValueError("counterfactual changes require explicit scenario inputs")
        if self.scenario_max_depth < 0 or self.scenario_max_scenarios < 1:
            raise ValueError("scenario limits must be non-negative depth and positive scenario count")

        decision_fields = (
            self.uncertain_actions,
            self.decision_context,
            self.ethical_assessment_complete,
        )
        if any(value is not None for value in decision_fields):
            if self.deliberation_case is None or any(
                value is None for value in decision_fields
            ):
                raise ValueError(
                    "decision evaluation requires a case, principles, actions, "
                    "explicit context, and completeness attestation"
                )
            if not isinstance(self.decision_context, DecisionContext):
                raise TypeError("decision_context must be an explicit DecisionContext")
            if not isinstance(self.ethical_assessment_complete, bool):
                raise TypeError("ethical_assessment_complete must be a bool")
            if not isinstance(self.uncertain_actions, tuple):
                raise TypeError("uncertain_actions must be a tuple")


@dataclass(frozen=True)
class ReasoningCycleReport:
    cycle_id: str
    stages: tuple[CycleStage, ...]
    reasoning: ReasoningReport | None
    possibilities: tuple[object, ...]
    deliberation: DeliberationReport | None
    ethical_decision: EthicalDecisionResult | None
    pre_output: PreOutputDeliberation
    final_status: str
    external_action_executed: bool = False

    def explain(self) -> str:
        lines = [
            f"REASONING CYCLE {self.cycle_id}",
            *(
                f"{index}. {stage.name}: {stage.status.value} — "
                f"{stage.rationale} {stage.summary}"
                for index, stage in enumerate(self.stages, start=1)
            ),
            f"Final status: {self.final_status}",
            "External action executed: False",
            "The communication draft is preserved; the cycle does not rewrite it.",
            self.pre_output.explain(),
        ]
        return "\n".join(lines)


class ReasoningCycle:
    """Coordinate evidence reasoning, possibilities, planning, ethics and output."""

    def __init__(
        self,
        interface: DeveloperInterface,
        *,
        style_id: str = "dry_analytical",
        reasoning_controller: ReasoningController | None = None,
        deliberation_engine: DeliberationEngine | None = None,
        ethical_coordinator: EthicalDecisionCoordinator | None = None,
        pre_output_deliberator: PreOutputDeliberator | None = None,
    ) -> None:
        if not isinstance(style_id, str) or not style_id.strip():
            raise ValueError("style_id must be non-empty text")
        self.interface = interface
        self.style_id = style_id
        self.reasoning_controller = reasoning_controller or ReasoningController(interface)
        self.deliberation_engine = deliberation_engine or DeliberationEngine()
        self.scenario_reasoner = ScenarioReasoner()
        self.ethical_coordinator = ethical_coordinator or EthicalDecisionCoordinator(
            self.deliberation_engine
        )
        self.pre_output_deliberator = pre_output_deliberator or PreOutputDeliberator()

    def run(
        self,
        request: ReasoningCycleRequest,
        *,
        cycle_id: str | None = None,
    ) -> ReasoningCycleReport:
        if not isinstance(request, ReasoningCycleRequest):
            raise TypeError("request must be a ReasoningCycleRequest")
        stable_id = str(uuid4()) if cycle_id is None else cycle_id
        if not isinstance(stable_id, str) or not stable_id.strip():
            raise ValueError("cycle_id must be non-empty text")

        stages: list[CycleStage] = []
        reasoning_report = None
        if request.reasoning_task is None:
            stages.append(CycleStage(
                "evidence_reasoning", CycleStageStatus.SKIPPED,
                "No structured ReasoningTask was supplied.",
                "No evidence-reasoning operation was invoked.",
            ))
        else:
            reasoning_report = self.reasoning_controller.run(
                request.reasoning_task, task_id=f"{stable_id}:reasoning"
            )
            stages.append(CycleStage(
                "evidence_reasoning", CycleStageStatus.COMPLETED,
                "The supplied bounded ReasoningTask was passed to ReasoningController.",
                f"Status={reasoning_report.status.value}; "
                f"steps={len(reasoning_report.steps)}; "
                f"unresolved_goals={len(reasoning_report.unresolved_goal_ids)}.",
            ))

        possibilities: tuple[object, ...] = ()
        scenario_run = request.scenario_run
        if request.scenario_initial_state is not None:
            if request.scenario_changes:
                scenario_run = self.scenario_reasoner.simulate_counterfactual(
                    request.scenario_initial_state,
                    request.scenario_changes,
                    request.scenario_actions,
                    goal=request.scenario_goal,
                    max_depth=request.scenario_max_depth,
                    max_scenarios=request.scenario_max_scenarios,
                )
            else:
                scenario_run = self.scenario_reasoner.simulate(
                    request.scenario_initial_state,
                    request.scenario_actions,
                    goal=request.scenario_goal,
                    max_depth=request.scenario_max_depth,
                    max_scenarios=request.scenario_max_scenarios,
                )
        if scenario_run is None:
            stages.append(CycleStage(
                "possibility_exploration", CycleStageStatus.SKIPPED,
                "No explicit scenario run or initial-state/action model was supplied.",
                "No hypothetical branches or likelihoods were generated.",
            ))
        else:
            possibilities = possibilities_from_scenario_run(scenario_run)
            scenario_kind = getattr(scenario_run, "kind", "SUPPLIED_RUN")
            scenario_truncated = getattr(scenario_run, "truncated", False)
            stages.append(CycleStage(
                "possibility_exploration", CycleStageStatus.COMPLETED,
                "ScenarioReasoner explored only the caller's declared state and action outcomes, then adapted leaf states.",
                f"Kind={scenario_kind}; leaves={len(possibilities)}; "
                f"truncated={scenario_truncated}. No probabilities were invented and "
                "no hypothetical leaf was treated as observed fact.",
            ))

        planning_requested = (
            request.reasoning_task is not None
            and request.reasoning_task.plan_unresolved_goals
        )
        if request.reasoning_task is None:
            plan_status = CycleStageStatus.SKIPPED
            plan_rationale = "Planning requires a supplied ReasoningTask."
            plan_summary = "No planning operation was invoked."
        elif not planning_requested:
            plan_status = CycleStageStatus.SKIPPED
            plan_rationale = "The task did not request planning."
            plan_summary = "No plan was generated."
        elif reasoning_report is not None and reasoning_report.plans:
            plan_status = CycleStageStatus.COMPLETED
            plan_rationale = "The task explicitly requested planning and GoalPlanningOperation returned plan assessments."
            plan_count = len(reasoning_report.plans)
            plan_summary = (
                f"Planning returned {plan_count} plan result(s). "
                "Plans are hypothetical and were not executed."
            )
        else:
            plan_status = CycleStageStatus.SKIPPED
            plan_rationale = "Planning was requested, but no grounded unresolved goal and registered action schema made the planning operation applicable."
            plan_summary = "No plan operation ran; the controller's operation-selection trace remains authoritative."
        stages.append(CycleStage(
            "planning", plan_status, plan_rationale, plan_summary
        ))

        deliberation_report = None
        ethical_result = None
        if request.deliberation_case is None:
            stages.append(CycleStage(
                "ethical_deliberation", CycleStageStatus.SKIPPED,
                "No structured DeliberationCase and principle registry were supplied.",
                "No ethical impacts were inferred from prose.",
            ))
            stages.append(CycleStage(
                "decision_evaluation", CycleStageStatus.SKIPPED,
                "Decision evaluation requires explicit outcomes, utilities, and context.",
                "No action was selected.",
            ))
        elif request.uncertain_actions is None:
            deliberation_report = self.deliberation_engine.evaluate(
                request.deliberation_case, request.principles
            )
            stages.append(CycleStage(
                "ethical_deliberation", CycleStageStatus.COMPLETED,
                "Explicit possibilities and principle impacts were reviewed.",
                f"Reviewed {len(deliberation_report.reviews)} option(s); "
                f"conflicts={len(deliberation_report.conflicts)}. "
                "Deliberation does not select an option.",
            ))
            stages.append(CycleStage(
                "decision_evaluation", CycleStageStatus.SKIPPED,
                "No uncertain-action models and decision policy inputs were supplied.",
                "The deliberation report is not an action decision.",
            ))
        else:
            ethical_result = self.ethical_coordinator.decide(
                request.deliberation_case,
                request.principles,
                request.uncertain_actions,
                context=request.decision_context,
                ethical_assessment_complete=request.ethical_assessment_complete,
                policy=request.decision_policy,
            )
            deliberation_report = ethical_result.deliberation
            stages.append(CycleStage(
                "ethical_deliberation", CycleStageStatus.COMPLETED,
                "EthicalDecisionCoordinator evaluated the supplied case and principles.",
                f"Reviewed {len(deliberation_report.reviews)} option(s); "
                f"conflicts={len(deliberation_report.conflicts)}.",
            ))
            decision_status = (
                CycleStageStatus.BLOCKED
                if ethical_result.status is EthicalDecisionStatus.REVIEW_REQUIRED
                else CycleStageStatus.COMPLETED
            )
            decision_summary = (
                f"Status={ethical_result.status.value}; "
                f"selected_action={ethical_result.selected_action or 'NONE'}; "
                f"blockers={len(ethical_result.blockers)}; "
                f"warnings={len(ethical_result.warnings)}. "
                "No action was executed and decision evaluation did not mutate knowledge."
            )
            stages.append(CycleStage(
                "decision_evaluation", decision_status,
                "The existing ethical gate and uncertain-action evaluator were used.",
                decision_summary,
            ))

        ethical_findings: list[str] = []
        if ethical_result is not None:
            ethical_findings.extend(ethical_result.blockers)
            ethical_findings.extend(ethical_result.warnings)
            ethical_findings.append(
                f"Ethical decision evaluation status: {ethical_result.status.value}; "
                f"selected action: {ethical_result.selected_action or 'NONE'}; "
                "no external action was executed."
            )
        elif deliberation_report is not None:
            ethical_findings.append(
                "Ethical alternatives were reviewed, but deliberation alone does not select an action."
            )
            if deliberation_report.conflicts:
                ethical_findings.append(
                    f"{len(deliberation_report.conflicts)} approved-principle conflict(s) were identified."
                )

        upstream_status = request.upstream_status
        if ethical_result is not None and ethical_result.status is EthicalDecisionStatus.REVIEW_REQUIRED:
            upstream_status = "NEEDS_REVIEW"
        elif ethical_result is not None and ethical_result.status is EthicalDecisionStatus.ABSTAINED:
            upstream_status = "NEEDS_REVIEW"
        elif ethical_result is not None:
            upstream_status = "ETHICAL_DECISION_EVALUATED"
        elif deliberation_report is not None:
            upstream_status = "DELIBERATION_REVIEWED"

        basis_parts = [request.answer_basis]
        if reasoning_report is not None:
            basis_parts.append(
                f"ReasoningController: {reasoning_report.status.value}; "
                f"{len(reasoning_report.steps)} operation(s); "
                f"{len(reasoning_report.information_gaps)} information gap(s); "
                f"adequacy={reasoning_report.adequacy.status.value if reasoning_report.adequacy else 'UNAVAILABLE'}; "
                f"selection_reviews={len(reasoning_report.selection_records)}."
            )
        if possibilities:
            basis_parts.append(
                f"Scenario exploration supplied {len(possibilities)} qualitative leaf possibility/possibilities."
            )
        if deliberation_report is not None:
            basis_parts.append(deliberation_report.conclusion)
        if ethical_result is not None:
            basis_parts.append(
                f"Ethical decision status: {ethical_result.status.value}."
            )

        pre_output = self.pre_output_deliberator.review(
            question=request.question,
            draft=request.draft,
            upstream_status=upstream_status,
            answer_basis=" ".join(basis_parts),
            incoming_act=request.incoming_act,
            outgoing_act=request.outgoing_act,
            style_id=self.style_id,
            context_considerations=request.context_considerations,
            ethical_findings=tuple(ethical_findings),
            ethical_review_required=(
                request.deliberation_case is not None
            ),
            output_plan=request.output_plan,
        )
        stages.append(CycleStage(
            "communication_review", CycleStageStatus.COMPLETED,
            "The shared three-part pre-output review ran after all selected reasoning services.",
            f"Disposition={pre_output.disposition.value}; "
            "the original draft was not rewritten.",
        ))
        return ReasoningCycleReport(
            stable_id,
            tuple(stages),
            reasoning_report,
            possibilities,
            deliberation_report,
            ethical_result,
            pre_output,
            pre_output.disposition.value,
        )
