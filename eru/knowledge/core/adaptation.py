"""Auditable feedback, outcome, rule-candidate, and learning-gap records."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json

from eru.knowledge.core.hypotheses import HypothesisRegistry
from eru.knowledge.core.semantic_core import (
    EvidenceOrigin,
    EvidenceStance,
    PropositionAssessment,
    PropositionId,
    Proposition,
    SemanticCore,
)
from eru.knowledge.core.triple_reasoner import (
    ReasoningTrace,
    SelfEvaluation,
    TripleReasoner,
)


@dataclass(frozen=True)
class FeedbackRecord:
    actual_proposition_id: str
    corrected_proposition_id: str | None
    challenging_evidence_id: str
    supporting_evidence_id: str | None
    source: str
    notes: str | None
    previous_analysis: ErrorAnalysis | None = None
    previous_trace: ReasoningTraceSnapshot | None = None
    previous_rule_definitions: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class TraceEvidenceSnapshot:
    id: str
    stance: str
    source: str
    confidence: float
    origin: str
    content: str | None


@dataclass(frozen=True)
class TraceDerivationSnapshot:
    id: str
    rule: str
    confidence: float | None
    premise_ids: tuple[str, ...]
    cyclic_premises: tuple[bool, ...]


@dataclass(frozen=True)
class TraceArgumentSnapshot:
    role: str
    referent_id: str
    referent_label: str


@dataclass(frozen=True)
class TraceComponentSnapshot:
    kind: str
    role: str
    value: str


@dataclass(frozen=True)
class TraceNodeSnapshot:
    proposition_id: str
    predicate: str
    arguments: tuple[TraceArgumentSnapshot, ...]
    polarity: str
    scope: str
    quantification: str
    context: str | None
    data_kind: str | None
    data_value: str | None
    components: tuple[TraceComponentSnapshot, ...]
    assessment: PropositionAssessment
    evidence: tuple[TraceEvidenceSnapshot, ...]
    derivations: tuple[TraceDerivationSnapshot, ...]
    cycle: bool


@dataclass(frozen=True)
class ReasoningTraceSnapshot:
    root_proposition_id: str
    nodes: tuple[TraceNodeSnapshot, ...]


def snapshot_reasoning_trace(
    reasoner: TripleReasoner,
    proposition_id: PropositionId,
) -> ReasoningTraceSnapshot:
    """Capture a compact, serializable graph of one proposition's provenance."""
    root = reasoner.explain(proposition_id)
    nodes: dict[str, TraceNodeSnapshot] = {}

    def visit(trace: ReasoningTrace) -> None:
        key = str(trace.proposition_id)
        if key in nodes:
            return
        proposition = reasoner.core.get_proposition(trace.proposition_id)
        if proposition is None:
            raise RuntimeError(f"trace proposition disappeared: {trace.proposition_id}")
        derivations = tuple(
            TraceDerivationSnapshot(
                str(derivation.id),
                derivation.rule,
                derivation.confidence,
                tuple(str(premise.proposition_id) for premise in derivation.premises),
                tuple(premise.cycle for premise in derivation.premises),
            )
            for derivation in trace.derivations
        )
        nodes[key] = TraceNodeSnapshot(
            key,
            proposition.predicate,
            tuple(
                TraceArgumentSnapshot(
                    argument.role,
                    str(argument.referent),
                    _referent_snapshot_label(reasoner, argument.referent),
                )
                for argument in proposition.arguments
            ),
            proposition.polarity.value,
            proposition.scope.value,
            proposition.quantification.value,
            proposition.context,
            None if proposition.data is None else proposition.data.kind,
            None if proposition.data is None else proposition.data.value,
            tuple(
                TraceComponentSnapshot(
                    component.kind.value,
                    component.role,
                    str(component.value),
                )
                for component in trace.statement.components
            ),
            trace.statement.assessment,
            tuple(
                TraceEvidenceSnapshot(
                    str(item.id),
                    item.stance.value,
                    item.source,
                    item.confidence,
                    item.origin.value,
                    item.content,
                )
                for item in trace.evidence
            ),
            derivations,
            trace.cycle,
        )
        for derivation in trace.derivations:
            for premise in derivation.premises:
                visit(premise)

    visit(root)
    return ReasoningTraceSnapshot(str(proposition_id), tuple(nodes.values()))


def _referent_snapshot_label(
    reasoner: TripleReasoner,
    referent_id: object,
) -> str:
    referent = reasoner.core.resolve_referent(referent_id)
    return (
        getattr(referent, "label", None)
        or getattr(referent, "action", None)
        or str(referent_id)
    )


@dataclass(frozen=True)
class DecisionOutcome:
    decision_id: str
    context: str
    action: str
    reward: Decimal
    source: str
    evidence_ids: tuple[str, ...] = ()
    notes: str | None = None
    strategy: str | None = None


@dataclass(frozen=True)
class ActionValue:
    context: str
    action: str
    observations: int
    mean_reward: Decimal


@dataclass(frozen=True)
class SourceReliabilityReview:
    review_id: str
    source: str
    reward: Decimal
    reviewer: str
    evidence_ids: tuple[str, ...]
    context: str | None = None
    notes: str | None = None


@dataclass(frozen=True)
class CorrectionDiagnosisRating:
    rating_id: str
    challenging_evidence_id: str
    diagnosis_kind: str
    proposition_id: str
    derivation_id: str
    rule_name: str
    context: str | None
    reward: Decimal
    reviewer: str
    evidence_ids: tuple[str, ...] = ()
    notes: str | None = None


@dataclass(frozen=True)
class RuleDemonstration:
    premise_ids: tuple[str, ...]
    conclusion_id: str
    context: str | None
    signature: str


@dataclass(frozen=True)
class LearnedRuleCandidate:
    id: str
    context: str | None
    signature: str
    demonstrations: tuple[RuleDemonstration, ...]


@dataclass(frozen=True)
class ErrorAnalysis:
    proposition_id: str
    follows: bool
    assessment: PropositionAssessment
    causes: tuple[str, ...]
    suggested_next_steps: tuple[str, ...]


@dataclass(frozen=True)
class LearningGap:
    kind: str
    target_id: str
    context: str | None
    reason: str
    priority: int


@dataclass(frozen=True)
class RuleRevisionTestRecord:
    feedback_challenging_evidence_id: str
    rule_name: str
    rule_definition: str
    evaluated: bool
    conclusion_count: int
    conclusions: tuple[str, ...]
    directly_supported_prediction_ids: tuple[str, ...]
    counterexample_proposition_ids: tuple[str, ...]
    inconclusive_predictions: tuple[str, ...]
    generated_example_results: tuple[str, ...]
    truncated: bool
    note: str
    related_rule_results: tuple[str, ...] = ()
    held_out_results: tuple[str, ...] = ()


def _reward(value: Decimal | int | float | str) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("reward must be a finite number between -1 and 1")
    try:
        normalized = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError("reward must be a finite number between -1 and 1") from error
    if not normalized.is_finite() or not Decimal("-1") <= normalized <= Decimal("1"):
        raise ValueError("reward must be a finite number between -1 and 1")
    return normalized


class AdaptationLedger:
    """Append-only outcome and learning records; it never silently rewrites rules."""

    FORMAT = "eru.adaptation-ledger"
    VERSION = 1

    def __init__(self) -> None:
        self._feedback: list[FeedbackRecord] = []
        self._outcomes: dict[str, DecisionOutcome] = {}
        self._demonstrations: list[RuleDemonstration] = []
        self._rule_revision_tests: list[RuleRevisionTestRecord] = []
        self._source_reliability_reviews: dict[str, SourceReliabilityReview] = {}
        self._correction_diagnosis_ratings: dict[str, CorrectionDiagnosisRating] = {}

    @property
    def feedback(self) -> tuple[FeedbackRecord, ...]:
        return tuple(self._feedback)

    @property
    def outcomes(self) -> tuple[DecisionOutcome, ...]:
        return tuple(self._outcomes.values())

    @property
    def rule_revision_tests(self) -> tuple[RuleRevisionTestRecord, ...]:
        return tuple(self._rule_revision_tests)

    @property
    def source_reliability_reviews(self) -> tuple[SourceReliabilityReview, ...]:
        return tuple(self._source_reliability_reviews.values())

    @property
    def correction_diagnosis_ratings(self) -> tuple[CorrectionDiagnosisRating, ...]:
        return tuple(self._correction_diagnosis_ratings.values())

    def correction_diagnosis_precedents(
        self,
        diagnosis_kind: str,
        rule_name: str,
    ) -> tuple[CorrectionDiagnosisRating, ...]:
        if not diagnosis_kind.strip() or not rule_name.strip():
            raise ValueError("diagnosis kind and rule name must not be empty")
        return tuple(
            item for item in self._correction_diagnosis_ratings.values()
            if item.diagnosis_kind == diagnosis_kind and item.rule_name == rule_name
        )

    def record_correction_diagnosis_rating(
        self,
        rating_id: str,
        challenging_evidence_id: str,
        diagnosis_kind: str,
        proposition_id: str,
        derivation_id: str,
        rule_name: str,
        context: str | None,
        reward: Decimal | int | float | str,
        *,
        reviewer: str,
        evidence_ids: tuple[str, ...] = (),
        notes: str | None = None,
    ) -> CorrectionDiagnosisRating:
        feedback = next(
            (
                item for item in self._feedback
                if item.challenging_evidence_id == challenging_evidence_id
            ),
            None,
        )
        if feedback is None:
            raise ValueError("diagnosis rating must reference recorded correction feedback")
        if not all(
            value.strip()
            for value in (
                rating_id,
                diagnosis_kind,
                proposition_id,
                derivation_id,
                rule_name,
                reviewer,
            )
        ):
            raise ValueError("diagnosis rating identifiers and reviewer must not be empty")
        if context is not None and not context.strip():
            raise ValueError("diagnosis context must not be empty when supplied")
        if len(set(evidence_ids)) != len(evidence_ids) or any(
            not item.strip() for item in evidence_ids
        ):
            raise ValueError("diagnosis evidence IDs must be unique non-empty values")
        if notes is not None and not notes.strip():
            raise ValueError("diagnosis rating notes must not be empty when supplied")
        rating = CorrectionDiagnosisRating(
            rating_id,
            challenging_evidence_id,
            diagnosis_kind,
            proposition_id,
            derivation_id,
            rule_name,
            context,
            _reward(reward),
            reviewer,
            tuple(evidence_ids),
            notes,
        )
        existing = self._correction_diagnosis_ratings.get(rating_id)
        if existing is not None:
            if existing == rating:
                return existing
            raise ValueError(f"correction diagnosis rating already recorded: {rating_id}")
        self._correction_diagnosis_ratings[rating_id] = rating
        return rating

    def record_source_reliability_review(
        self,
        review_id: str,
        source: str,
        reward: Decimal | int | float | str,
        *,
        reviewer: str,
        evidence_ids: tuple[str, ...],
        context: str | None = None,
        notes: str | None = None,
    ) -> SourceReliabilityReview:
        if not review_id.strip() or not source.strip() or not reviewer.strip():
            raise ValueError("review ID, source, and reviewer must not be empty")
        if not evidence_ids or any(not item.strip() for item in evidence_ids):
            raise ValueError("source reliability review needs evidence IDs")
        if len(set(evidence_ids)) != len(evidence_ids):
            raise ValueError("source reliability review evidence IDs must be unique")
        if context is not None and not context.strip():
            raise ValueError("source reliability context must not be empty when supplied")
        if notes is not None and not notes.strip():
            raise ValueError("source reliability notes must not be empty when supplied")
        review = SourceReliabilityReview(
            review_id,
            source,
            _reward(reward),
            reviewer,
            tuple(evidence_ids),
            context,
            notes,
        )
        existing = self._source_reliability_reviews.get(review_id)
        if existing is not None:
            if existing == review:
                return existing
            raise ValueError(f"source reliability review already recorded: {review_id}")
        self._source_reliability_reviews[review_id] = review
        return review

    def source_reliability_value(
        self,
        source: str,
        *,
        context: str | None,
    ) -> tuple[int, Decimal | None, str, tuple[str, ...]]:
        if not source.strip():
            raise ValueError("source must not be empty")
        matching = tuple(
            item for item in self._source_reliability_reviews.values()
            if item.source == source and item.context == context
        )
        if not matching:
            return (0, None, "none", ())
        mean = sum((item.reward for item in matching), Decimal(0)) / len(matching)
        return (
            len(matching),
            mean,
            "context" if context is not None else "unscoped",
            tuple(item.review_id for item in matching),
        )

    def record_rule_revision_test(
        self,
        record: RuleRevisionTestRecord,
    ) -> RuleRevisionTestRecord:
        feedback = next(
            (
                item for item in self._feedback
                if item.challenging_evidence_id
                == record.feedback_challenging_evidence_id
            ),
            None,
        )
        if feedback is None:
            raise ValueError("rule revision test must reference recorded feedback")
        try:
            definition = json.loads(record.rule_definition)
        except json.JSONDecodeError as error:
            raise ValueError("rule revision test definition must be valid JSON") from error
        if not isinstance(definition, dict) or definition.get("name") != record.rule_name:
            raise ValueError("rule revision test definition name does not match")
        feedback_rules = dict(feedback.previous_rule_definitions)
        if record.rule_name not in feedback_rules:
            raise ValueError("rule revision test must reference an implicated feedback rule")
        if record.conclusion_count != len(record.conclusions):
            raise ValueError("rule revision test conclusion count does not match its conclusions")
        if any(not isinstance(item, str) or not item.strip() for item in record.related_rule_results):
            raise ValueError("related rule revision results must be non-empty strings")
        if any(not isinstance(item, str) or not item.strip() for item in record.held_out_results):
            raise ValueError("held-out revision results must be non-empty strings")
        self._rule_revision_tests.append(record)
        return record

    def record_feedback(
        self,
        reasoner: TripleReasoner,
        actual_proposition_id: PropositionId,
        corrected_proposition_id: PropositionId | None,
        *,
        source: str,
        notes: str | None = None,
        rule_definitions: tuple[tuple[str, str], ...] = (),
    ) -> FeedbackRecord:
        if not source.strip():
            raise ValueError("feedback source must not be empty")
        if notes is not None and not notes.strip():
            raise ValueError("feedback notes must not be empty when supplied")
        core = reasoner.core
        if core.get_proposition(actual_proposition_id) is None:
            raise KeyError(f"unknown actual proposition: {actual_proposition_id}")
        if corrected_proposition_id is not None:
            if core.get_proposition(corrected_proposition_id) is None:
                raise KeyError(f"unknown corrected proposition: {corrected_proposition_id}")
            if corrected_proposition_id == actual_proposition_id:
                raise ValueError("corrected proposition must differ from actual proposition")

        previous_evaluation = reasoner.self_evaluate(actual_proposition_id)
        previous_analysis = ErrorAnalysis(
            str(actual_proposition_id),
            previous_evaluation.follows,
            previous_evaluation.assessment,
            (*previous_evaluation.uncertainty, *previous_evaluation.assumptions),
            (),
        )
        previous_trace = snapshot_reasoning_trace(reasoner, actual_proposition_id)
        challenging = reasoner.add_evidence(
            actual_proposition_id,
            EvidenceStance.CHALLENGES,
            source,
            1.0,
            content=notes or "Human feedback corrected this proposition.",
            origin=EvidenceOrigin.HUMAN_REVIEW,
        )
        supporting = None
        if corrected_proposition_id is not None:
            supporting = reasoner.add_evidence(
                corrected_proposition_id,
                EvidenceStance.SUPPORTS,
                source,
                1.0,
                content=notes or "Human feedback supplied this correction.",
                origin=EvidenceOrigin.HUMAN_REVIEW,
            )
        record = FeedbackRecord(
            str(actual_proposition_id),
            None if corrected_proposition_id is None else str(corrected_proposition_id),
            str(challenging.id),
            None if supporting is None else str(supporting.id),
            source,
            notes,
            previous_analysis,
            previous_trace,
            tuple(rule_definitions),
        )
        self._feedback.append(record)
        return record

    def record_outcome(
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
        if not decision_id.strip() or not context.strip() or not action.strip():
            raise ValueError("decision ID, context, and action must not be empty")
        if not source.strip():
            raise ValueError("outcome source must not be empty")
        if notes is not None and not notes.strip():
            raise ValueError("outcome notes must not be empty when supplied")
        if strategy is not None and not strategy.strip():
            raise ValueError("outcome strategy must not be empty when supplied")
        normalized = _reward(reward)
        if decision_id in self._outcomes:
            if self._outcomes[decision_id] == DecisionOutcome(
                decision_id, context, action, normalized, source, evidence_ids,
                notes, strategy,
            ):
                return self._outcomes[decision_id]
            raise ValueError(f"decision outcome already recorded: {decision_id}")
        outcome = DecisionOutcome(
            decision_id, context, action, normalized, source, tuple(evidence_ids),
            notes, strategy,
        )
        self._outcomes[decision_id] = outcome
        return outcome

    def reasoning_feedback_value(
        self,
        *,
        context: str,
        action: str,
        strategy: str,
        minimum_strategy_feedback: int = 3,
    ) -> tuple[int, Decimal, str]:
        """Return exact-rule feedback, falling back to repeated strategy feedback."""
        if not context.strip() or not action.strip() or not strategy.strip():
            raise ValueError("feedback context, action, and strategy must not be empty")
        if minimum_strategy_feedback < 1:
            raise ValueError("minimum strategy feedback must be positive")
        exact = [
            item for item in self._outcomes.values()
            if item.context == context and item.action == action
        ]
        if exact:
            return (
                len(exact),
                sum((item.reward for item in exact), Decimal(0)) / len(exact),
                "exact rule",
            )
        broad = [
            item for item in self._outcomes.values()
            if item.context == context and item.strategy == strategy
        ]
        by_rule: dict[str, list[Decimal]] = {}
        for item in broad:
            by_rule.setdefault(item.action, []).append(item.reward)
        if len(by_rule) >= minimum_strategy_feedback:
            rule_scores = [
                sum(rewards, Decimal(0)) / len(rewards)
                for rewards in by_rule.values()
            ]
            return (
                len(by_rule),
                sum(rule_scores, Decimal(0)) / len(rule_scores),
                "strategy",
            )
        return (0, Decimal(0), "none")

    def action_values(self, *, context: str) -> tuple[ActionValue, ...]:
        if not context.strip():
            raise ValueError("context must not be empty")
        grouped: dict[str, list[Decimal]] = {}
        for outcome in self._outcomes.values():
            if outcome.context == context:
                grouped.setdefault(outcome.action, []).append(outcome.reward)
        return tuple(
            ActionValue(context, action, len(rewards), sum(rewards) / len(rewards))
            for action, rewards in sorted(grouped.items())
        )

    def recommend_action(self, *, context: str) -> ActionValue | None:
        """Return the empirically highest-mean action; ties are name ordered."""
        values = self.action_values(context=context)
        return max(values, key=lambda item: (item.mean_reward, item.action), default=None)

    def propose_rule_candidate(
        self,
        reasoner: TripleReasoner,
        hypotheses: HypothesisRegistry,
        premise_ids: tuple[PropositionId, ...],
        conclusion_id: PropositionId,
        *,
        minimum_demonstrations: int = 2,
    ) -> LearnedRuleCandidate | None:
        if minimum_demonstrations < 2:
            raise ValueError("rule learning requires at least two demonstrations")
        if not premise_ids:
            raise ValueError("rule demonstration requires at least one premise")
        ids = tuple(dict.fromkeys(str(item) for item in premise_ids))
        if len(ids) != len(premise_ids):
            raise ValueError("rule demonstration premises must be distinct")
        propositions = []
        for proposition_id in (*premise_ids, conclusion_id):
            proposition = reasoner.core.get_proposition(proposition_id)
            if proposition is None:
                raise KeyError(f"unknown demonstration proposition: {proposition_id}")
            if reasoner.core.assessment_for(proposition_id) is not PropositionAssessment.SUPPORTED:
                raise ValueError("rule learning requires directly supported examples")
            if not reasoner.core.evidence_for(proposition_id):
                raise ValueError("rule learning requires explicit evidence")
            propositions.append(proposition)
        contexts = {item.context for item in propositions}
        if len(contexts) != 1:
            raise ValueError("one rule demonstration cannot mix contexts")
        context = propositions[0].context
        signature = _demonstration_signature(propositions)
        existing_index = next(
            (
                index for index, item in enumerate(self._demonstrations)
                if item.signature == signature and item.context == context
            ),
            None,
        )
        demonstration = RuleDemonstration(
            tuple(str(item) for item in premise_ids),
            str(conclusion_id),
            context,
            signature,
        )
        if existing_index is None:
            self._demonstrations.append(demonstration)
        elif demonstration not in self._demonstrations:
            self._demonstrations.append(demonstration)
        matches = tuple(
            item for item in self._demonstrations
            if item.signature == signature and item.context == context
        )
        if len(matches) < minimum_demonstrations:
            return None
        fingerprint = sha256(
            f"{context or ''}\0{signature}".encode("utf-8")
        ).hexdigest()[:20]
        candidate_id = f"learned-rule:{fingerprint}"
        hypothesis = next(
            (
                item for item in hypotheses.all()
                if item.target_kind == "LEARNED_RULE" and item.target_id == candidate_id
            ),
            None,
        )
        if hypothesis is None:
            hypotheses.propose(
                "LEARNED_RULE",
                candidate_id,
                f"Candidate rule pattern from {len(matches)} supported demonstration(s): {signature}",
                context=context,
            )
        return LearnedRuleCandidate(candidate_id, context, signature, matches)

    @staticmethod
    def analyze_error(reasoner: TripleReasoner, proposition_id: PropositionId) -> ErrorAnalysis:
        report: SelfEvaluation = reasoner.self_evaluate(proposition_id)
        causes = (*report.uncertainty, *report.assumptions)
        suggestions: list[str] = []
        if any("no evidence" in item or "UNKNOWN" in item for item in causes):
            suggestions.append("collect explicit supporting evidence or mark the claim as unresolved")
        if any("CONFLICTING" in item for item in causes):
            suggestions.append("review supporting and challenging evidence without auto-resolving it")
        if any("cycle" in item for item in causes):
            suggestions.append("inspect derivation premises and remove circular support")
        if any("confidence" in item for item in causes):
            suggestions.append("review the derivation rule and its confidence declaration")
        if not suggestions and report.follows:
            suggestions.append("no proof defect was detected by the current audit")
        elif not suggestions:
            suggestions.append("inspect the explanation and add a reasoned human review")
        return ErrorAnalysis(
            str(proposition_id), report.follows, report.assessment,
            tuple(causes), tuple(dict.fromkeys(suggestions)),
        )

    @staticmethod
    def learning_gaps(
        core: SemanticCore,
        hypotheses: HypothesisRegistry,
        *,
        limit: int = 20,
    ) -> tuple[LearningGap, ...]:
        if limit < 1:
            raise ValueError("learning gap limit must be positive")
        gaps: list[LearningGap] = []
        for proposition in core.propositions():
            assessment = core.assessment_for(proposition.id)
            if assessment is PropositionAssessment.UNKNOWN:
                gaps.append(LearningGap(
                    "MISSING_EVIDENCE", str(proposition.id), proposition.context,
                    f"{proposition.predicate} has no direct evidence or derivation", 1,
                ))
            elif assessment in (PropositionAssessment.CHALLENGED, PropositionAssessment.CONFLICTING):
                gaps.append(LearningGap(
                    "EVIDENCE_REVIEW", str(proposition.id), proposition.context,
                    f"evidence assessment is {assessment.value}", 3,
                ))
        for hypothesis in hypotheses.all():
            if hypothesis.status.value in {"CANDIDATE", "CHALLENGED"}:
                gaps.append(LearningGap(
                    "HYPOTHESIS_REVIEW", hypothesis.id, hypothesis.context,
                    f"{hypothesis.target_kind} hypothesis is {hypothesis.status.value}", 2,
                ))
        gaps.sort(key=lambda item: (-item.priority, item.kind, item.target_id))
        return tuple(gaps[:limit])

    def to_dict(self) -> dict[str, object]:
        return {
            "format": self.FORMAT,
            "version": self.VERSION,
            "feedback": [
                {
                    "actual_proposition_id": item.actual_proposition_id,
                    "corrected_proposition_id": item.corrected_proposition_id,
                    "challenging_evidence_id": item.challenging_evidence_id,
                    "supporting_evidence_id": item.supporting_evidence_id,
                    "source": item.source,
                    "notes": item.notes,
                    "previous_analysis": (
                        None
                        if item.previous_analysis is None
                        else {
                            "proposition_id": item.previous_analysis.proposition_id,
                            "follows": item.previous_analysis.follows,
                            "assessment": item.previous_analysis.assessment.value,
                            "causes": list(item.previous_analysis.causes),
                            "suggested_next_steps": list(
                                item.previous_analysis.suggested_next_steps
                            ),
                        }
                    ),
                    "previous_trace": (
                        None
                        if item.previous_trace is None
                        else {
                            "root_proposition_id": item.previous_trace.root_proposition_id,
                            "nodes": [
                                {
                                    "proposition_id": node.proposition_id,
                                    "predicate": node.predicate,
                                    "arguments": [
                                        {
                                            "role": argument.role,
                                            "referent_id": argument.referent_id,
                                            "referent_label": argument.referent_label,
                                        }
                                        for argument in node.arguments
                                    ],
                                    "polarity": node.polarity,
                                    "scope": node.scope,
                                    "quantification": node.quantification,
                                    "context": node.context,
                                    "data_kind": node.data_kind,
                                    "data_value": node.data_value,
                                    "components": [
                                        {
                                            "kind": component.kind,
                                            "role": component.role,
                                            "value": component.value,
                                        }
                                        for component in node.components
                                    ],
                                    "assessment": node.assessment.value,
                                    "cycle": node.cycle,
                                    "evidence": [
                                        {
                                            "id": evidence.id,
                                            "stance": evidence.stance,
                                            "source": evidence.source,
                                            "confidence": evidence.confidence,
                                            "origin": evidence.origin,
                                            "content": evidence.content,
                                        }
                                        for evidence in node.evidence
                                    ],
                                    "derivations": [
                                        {
                                            "id": derivation.id,
                                            "rule": derivation.rule,
                                            "confidence": derivation.confidence,
                                            "premise_ids": list(derivation.premise_ids),
                                            "cyclic_premises": list(derivation.cyclic_premises),
                                        }
                                        for derivation in node.derivations
                                    ],
                                }
                                for node in item.previous_trace.nodes
                            ],
                        }
                    ),
                    "previous_rule_definitions": [
                        [name, definition]
                        for name, definition in item.previous_rule_definitions
                    ],
                }
                for item in self._feedback
            ],
            "outcomes": [
                {
                    "decision_id": item.decision_id,
                    "context": item.context,
                    "action": item.action,
                    "reward": str(item.reward),
                    "source": item.source,
                    "evidence_ids": list(item.evidence_ids),
                    "notes": item.notes,
                    "strategy": item.strategy,
                }
                for item in self._outcomes.values()
            ],
            "source_reliability_reviews": [
                {
                    "review_id": item.review_id,
                    "source": item.source,
                    "reward": str(item.reward),
                    "reviewer": item.reviewer,
                    "evidence_ids": list(item.evidence_ids),
                    "context": item.context,
                    "notes": item.notes,
                }
                for item in self._source_reliability_reviews.values()
            ],
            "correction_diagnosis_ratings": [
                {
                    "rating_id": item.rating_id,
                    "challenging_evidence_id": item.challenging_evidence_id,
                    "diagnosis_kind": item.diagnosis_kind,
                    "proposition_id": item.proposition_id,
                    "derivation_id": item.derivation_id,
                    "rule_name": item.rule_name,
                    "context": item.context,
                    "reward": str(item.reward),
                    "reviewer": item.reviewer,
                    "evidence_ids": list(item.evidence_ids),
                    "notes": item.notes,
                }
                for item in self._correction_diagnosis_ratings.values()
            ],
            "demonstrations": [
                {
                    "premise_ids": list(item.premise_ids),
                    "conclusion_id": item.conclusion_id,
                    "context": item.context,
                    "signature": item.signature,
                }
                for item in self._demonstrations
            ],
            "rule_revision_tests": [
                {
                    "feedback_challenging_evidence_id": item.feedback_challenging_evidence_id,
                    "rule_name": item.rule_name,
                    "rule_definition": item.rule_definition,
                    "evaluated": item.evaluated,
                    "conclusion_count": item.conclusion_count,
                    "conclusions": list(item.conclusions),
                    "directly_supported_prediction_ids": list(
                        item.directly_supported_prediction_ids
                    ),
                    "counterexample_proposition_ids": list(
                        item.counterexample_proposition_ids
                    ),
                    "inconclusive_predictions": list(item.inconclusive_predictions),
                    "generated_example_results": list(item.generated_example_results),
                    "truncated": item.truncated,
                    "note": item.note,
                    "related_rule_results": list(item.related_rule_results),
                    "held_out_results": list(item.held_out_results),
                }
                for item in self._rule_revision_tests
            ],
        }

    def validate_references(self, reasoner: TripleReasoner) -> None:
        core = reasoner.core
        evidence_by_id = {str(item.id): item for item in core.evidences()}
        proposition_ids = {str(item.id) for item in core.propositions()}
        for item in self._feedback:
            if item.actual_proposition_id not in proposition_ids:
                raise ValueError("feedback references an unknown actual proposition")
            if (
                item.corrected_proposition_id is not None
                and item.corrected_proposition_id not in proposition_ids
            ):
                raise ValueError("feedback references an unknown corrected proposition")
            challenging = evidence_by_id.get(item.challenging_evidence_id)
            if (
                challenging is None
                or challenging.proposition_id != PropositionId(item.actual_proposition_id)
                or challenging.stance is not EvidenceStance.CHALLENGES
                or challenging.origin is not EvidenceOrigin.HUMAN_REVIEW
            ):
                raise ValueError("feedback challenging evidence reference is invalid")
            if item.previous_trace is not None:
                nodes = {
                    node.proposition_id: node
                    for node in item.previous_trace.nodes
                }
                if (
                    len(nodes) != len(item.previous_trace.nodes)
                    or item.previous_trace.root_proposition_id
                    != item.actual_proposition_id
                    or item.previous_trace.root_proposition_id not in nodes
                ):
                    raise ValueError("feedback provenance trace root or nodes are invalid")
                trace_rule_names = {
                    derivation.rule
                    for node in item.previous_trace.nodes
                    for derivation in node.derivations
                }
                snapshot_rule_names = [
                    name for name, _ in item.previous_rule_definitions
                ]
                if (
                    len(snapshot_rule_names) != len(set(snapshot_rule_names))
                    or not set(snapshot_rule_names).issubset(trace_rule_names)
                ):
                    raise ValueError("feedback rule definition references are invalid")
                for name, raw_definition in item.previous_rule_definitions:
                    try:
                        definition = json.loads(raw_definition)
                    except json.JSONDecodeError as error:
                        raise ValueError("feedback rule definition is invalid JSON") from error
                    if not isinstance(definition, dict) or definition.get("name") != name:
                        raise ValueError("feedback rule definition name does not match")
                for node in item.previous_trace.nodes:
                    proposition = core.get_proposition(
                        PropositionId(node.proposition_id)
                    )
                    if proposition is None:
                        raise ValueError("feedback provenance references an unknown proposition")
                    expected_arguments = tuple(
                        (argument.role, str(argument.referent))
                        for argument in proposition.arguments
                    )
                    if (
                        node.predicate != proposition.predicate
                        or tuple(
                            (argument.role, argument.referent_id)
                            for argument in node.arguments
                        ) != expected_arguments
                        or node.polarity != proposition.polarity.value
                        or node.scope != proposition.scope.value
                        or node.quantification != proposition.quantification.value
                        or node.context != proposition.context
                        or node.data_kind
                        != (None if proposition.data is None else proposition.data.kind)
                        or node.data_value
                        != (None if proposition.data is None else proposition.data.value)
                    ):
                        raise ValueError("feedback provenance proposition details are invalid")
                    cbit = core.get_cbit(proposition.id)
                    expected_components = (
                        ()
                        if cbit is None
                        else tuple(
                            (component.kind.value, component.role, str(component.value))
                            for component in cbit.components
                        )
                    )
                    if tuple(
                        (component.kind, component.role, component.value)
                        for component in node.components
                    ) != expected_components:
                        raise ValueError("feedback provenance components are invalid")
                    for evidence_snapshot in node.evidence:
                        evidence = evidence_by_id.get(evidence_snapshot.id)
                        if (
                            evidence is None
                            or str(evidence.proposition_id) != node.proposition_id
                            or evidence.stance.value != evidence_snapshot.stance
                            or evidence.source != evidence_snapshot.source
                            or evidence.confidence != evidence_snapshot.confidence
                            or evidence.origin.value != evidence_snapshot.origin
                            or evidence.content != evidence_snapshot.content
                        ):
                            raise ValueError("feedback provenance evidence reference is invalid")
                    for derivation in node.derivations:
                        if len(derivation.premise_ids) != len(derivation.cyclic_premises) or any(
                            premise_id not in nodes
                            for premise_id in derivation.premise_ids
                        ):
                            raise ValueError("feedback provenance derivation references are invalid")
            if item.supporting_evidence_id is not None:
                supporting = evidence_by_id.get(item.supporting_evidence_id)
                if (
                    supporting is None
                    or supporting.proposition_id != PropositionId(item.corrected_proposition_id)
                    or supporting.stance is not EvidenceStance.SUPPORTS
                    or supporting.origin is not EvidenceOrigin.HUMAN_REVIEW
                ):
                    raise ValueError("feedback supporting evidence reference is invalid")
        for outcome in self._outcomes.values():
            if any(evidence_id not in evidence_by_id for evidence_id in outcome.evidence_ids):
                raise ValueError("decision outcome references unknown evidence")
        for review in self._source_reliability_reviews.values():
            for evidence_id in review.evidence_ids:
                evidence = evidence_by_id.get(evidence_id)
                proposition = (
                    None if evidence is None
                    else core.get_proposition(evidence.proposition_id)
                )
                if evidence is None or proposition is None:
                    raise ValueError("source reliability review references unknown evidence")
                if evidence.source != review.source:
                    raise ValueError("source reliability review evidence source does not match")
                if review.context is not None and proposition.context != review.context:
                    raise ValueError("source reliability review evidence context does not match")
        for rating in self._correction_diagnosis_ratings.values():
            feedback = next(
                (
                    item for item in self._feedback
                    if item.challenging_evidence_id
                    == rating.challenging_evidence_id
                ),
                None,
            )
            if feedback is None or feedback.previous_trace is None:
                raise ValueError("correction diagnosis rating references unknown feedback")
            nodes = {
                item.proposition_id: item for item in feedback.previous_trace.nodes
            }
            derivations = {
                derivation.id: derivation
                for node in feedback.previous_trace.nodes
                for derivation in node.derivations
            }
            derivation = derivations.get(rating.derivation_id)
            root = nodes.get(feedback.previous_trace.root_proposition_id)
            if (
                rating.proposition_id not in nodes
                or derivation is None
                or derivation.rule != rating.rule_name
                or root is None
                or root.context != rating.context
            ):
                raise ValueError("correction diagnosis rating does not match its saved trace")
            if any(item not in evidence_by_id for item in rating.evidence_ids):
                raise ValueError("correction diagnosis rating references unknown evidence")
        for demonstration in self._demonstrations:
            if demonstration.conclusion_id not in proposition_ids or any(
                item not in proposition_ids for item in demonstration.premise_ids
            ):
                raise ValueError("rule demonstration references an unknown proposition")
        for item in self._rule_revision_tests:
            if not any(
                feedback.challenging_evidence_id
                == item.feedback_challenging_evidence_id
                for feedback in self._feedback
            ):
                raise ValueError("rule revision test references unknown feedback evidence")
            if any(
                proposition_id not in proposition_ids
                for proposition_id in (
                    *item.directly_supported_prediction_ids,
                    *item.counterexample_proposition_ids,
                )
            ):
                raise ValueError("rule revision test references an unknown proposition")

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "AdaptationLedger":
        if payload.get("format") != cls.FORMAT or payload.get("version") != cls.VERSION:
            raise ValueError("unsupported adaptation ledger snapshot")
        result = cls()
        feedback = payload.get("feedback")
        outcomes = payload.get("outcomes")
        source_reviews = payload.get("source_reliability_reviews", [])
        diagnosis_ratings = payload.get("correction_diagnosis_ratings", [])
        demonstrations = payload.get("demonstrations")
        revision_tests = payload.get("rule_revision_tests", [])
        if (
            not isinstance(feedback, list)
            or not isinstance(outcomes, list)
            or not isinstance(source_reviews, list)
            or not isinstance(diagnosis_ratings, list)
            or not isinstance(demonstrations, list)
            or not isinstance(revision_tests, list)
        ):
            raise TypeError("adaptation ledger collections must be lists")
        for raw in feedback:
            if not isinstance(raw, dict):
                raise TypeError("feedback snapshot entries must be objects")
            raw_previous_analysis = raw.get("previous_analysis")
            previous_analysis = None
            if raw_previous_analysis is not None:
                if not isinstance(raw_previous_analysis, dict):
                    raise TypeError("feedback previous_analysis must be an object")
                causes = raw_previous_analysis.get("causes")
                next_steps = raw_previous_analysis.get("suggested_next_steps")
                if not isinstance(causes, list) or not isinstance(next_steps, list):
                    raise TypeError("feedback analysis causes and next steps must be lists")
                previous_analysis = ErrorAnalysis(
                    str(raw_previous_analysis["proposition_id"]),
                    bool(raw_previous_analysis["follows"]),
                    PropositionAssessment(str(raw_previous_analysis["assessment"])),
                    tuple(str(item) for item in causes),
                    tuple(str(item) for item in next_steps),
                )
            raw_previous_trace = raw.get("previous_trace")
            previous_trace = None
            if raw_previous_trace is not None:
                if not isinstance(raw_previous_trace, dict):
                    raise TypeError("feedback previous_trace must be an object")
                raw_nodes = raw_previous_trace.get("nodes")
                if not isinstance(raw_nodes, list):
                    raise TypeError("feedback trace nodes must be a list")
                parsed_nodes: list[TraceNodeSnapshot] = []
                for raw_node in raw_nodes:
                    if not isinstance(raw_node, dict):
                        raise TypeError("feedback trace nodes must be objects")
                    raw_evidence = raw_node.get("evidence")
                    raw_derivations = raw_node.get("derivations")
                    raw_arguments = raw_node.get("arguments")
                    raw_components = raw_node.get("components")
                    if (
                        not isinstance(raw_evidence, list)
                        or not isinstance(raw_derivations, list)
                        or not isinstance(raw_arguments, list)
                        or not isinstance(raw_components, list)
                    ):
                        raise TypeError(
                            "feedback trace arguments, components, evidence, and derivations must be lists"
                        )
                    evidence_items = []
                    for raw_evidence_item in raw_evidence:
                        if not isinstance(raw_evidence_item, dict):
                            raise TypeError("feedback trace evidence must be objects")
                        evidence_items.append(
                            TraceEvidenceSnapshot(
                                str(raw_evidence_item["id"]),
                                str(raw_evidence_item["stance"]),
                                str(raw_evidence_item["source"]),
                                float(raw_evidence_item["confidence"]),
                                str(raw_evidence_item["origin"]),
                                None if raw_evidence_item.get("content") is None
                                else str(raw_evidence_item["content"]),
                            )
                        )
                    derivation_items = []
                    for raw_derivation in raw_derivations:
                        if not isinstance(raw_derivation, dict):
                            raise TypeError("feedback trace derivations must be objects")
                        premise_ids = raw_derivation.get("premise_ids")
                        cyclic_premises = raw_derivation.get("cyclic_premises")
                        if not isinstance(premise_ids, list) or not isinstance(cyclic_premises, list):
                            raise TypeError("feedback trace premise references must be lists")
                        derivation_items.append(
                            TraceDerivationSnapshot(
                                str(raw_derivation["id"]),
                                str(raw_derivation["rule"]),
                                None if raw_derivation.get("confidence") is None
                                else float(raw_derivation["confidence"]),
                                tuple(str(item) for item in premise_ids),
                                tuple(bool(item) for item in cyclic_premises),
                            )
                        )
                    argument_items = []
                    for raw_argument in raw_arguments:
                        if not isinstance(raw_argument, dict):
                            raise TypeError("feedback trace arguments must be objects")
                        argument_items.append(
                            TraceArgumentSnapshot(
                                str(raw_argument["role"]),
                                str(raw_argument["referent_id"]),
                                str(raw_argument["referent_label"]),
                            )
                        )
                    component_items = []
                    for raw_component in raw_components:
                        if not isinstance(raw_component, dict):
                            raise TypeError("feedback trace components must be objects")
                        component_items.append(
                            TraceComponentSnapshot(
                                str(raw_component["kind"]),
                                str(raw_component["role"]),
                                str(raw_component["value"]),
                            )
                        )
                    parsed_nodes.append(
                        TraceNodeSnapshot(
                            str(raw_node["proposition_id"]),
                            str(raw_node["predicate"]),
                            tuple(argument_items),
                            str(raw_node["polarity"]),
                            str(raw_node["scope"]),
                            str(raw_node["quantification"]),
                            None if raw_node.get("context") is None
                            else str(raw_node["context"]),
                            None if raw_node.get("data_kind") is None
                            else str(raw_node["data_kind"]),
                            None if raw_node.get("data_value") is None
                            else str(raw_node["data_value"]),
                            tuple(component_items),
                            PropositionAssessment(str(raw_node["assessment"])),
                            tuple(evidence_items),
                            tuple(derivation_items),
                            bool(raw_node["cycle"]),
                        )
                    )
                previous_trace = ReasoningTraceSnapshot(
                    str(raw_previous_trace["root_proposition_id"]),
                    tuple(parsed_nodes),
                )
            raw_rule_definitions = raw.get("previous_rule_definitions", [])
            if not isinstance(raw_rule_definitions, list):
                raise TypeError("feedback rule definitions must be a list")
            rule_definitions = []
            for raw_rule in raw_rule_definitions:
                if (
                    not isinstance(raw_rule, list)
                    or len(raw_rule) != 2
                    or not all(isinstance(item, str) for item in raw_rule)
                ):
                    raise TypeError("feedback rule definitions must be name/content pairs")
                try:
                    decoded_rule = json.loads(raw_rule[1])
                except json.JSONDecodeError as error:
                    raise ValueError("feedback rule definition is invalid JSON") from error
                if not isinstance(decoded_rule, dict) or decoded_rule.get("name") != raw_rule[0]:
                    raise ValueError("feedback rule definition name does not match")
                rule_definitions.append((raw_rule[0], raw_rule[1]))
            result._feedback.append(FeedbackRecord(
                str(raw["actual_proposition_id"]),
                None if raw.get("corrected_proposition_id") is None else str(raw["corrected_proposition_id"]),
                str(raw["challenging_evidence_id"]),
                None if raw.get("supporting_evidence_id") is None else str(raw["supporting_evidence_id"]),
                str(raw["source"]),
                None if raw.get("notes") is None else str(raw["notes"]),
                previous_analysis,
                previous_trace,
                tuple(rule_definitions),
            ))
        for raw in outcomes:
            if not isinstance(raw, dict):
                raise TypeError("outcome snapshot entries must be objects")
            result.record_outcome(
                str(raw["decision_id"]), str(raw["context"]), str(raw["action"]),
                str(raw["reward"]), source=str(raw["source"]),
                evidence_ids=tuple(str(item) for item in raw.get("evidence_ids", [])),
                notes=None if raw.get("notes") is None else str(raw["notes"]),
                strategy=None if raw.get("strategy") is None else str(raw["strategy"]),
            )
        for raw in source_reviews:
            if not isinstance(raw, dict):
                raise TypeError("source reliability review entries must be objects")
            evidence_ids = raw.get("evidence_ids")
            if not isinstance(evidence_ids, list) or not evidence_ids:
                raise ValueError("source reliability review evidence_ids must be a non-empty list")
            result.record_source_reliability_review(
                str(raw["review_id"]),
                str(raw["source"]),
                str(raw["reward"]),
                reviewer=str(raw["reviewer"]),
                evidence_ids=tuple(str(item) for item in evidence_ids),
                context=None if raw.get("context") is None else str(raw["context"]),
                notes=None if raw.get("notes") is None else str(raw["notes"]),
            )
        for raw in diagnosis_ratings:
            if not isinstance(raw, dict):
                raise TypeError("correction diagnosis rating entries must be objects")
            evidence_ids = raw.get("evidence_ids", [])
            if not isinstance(evidence_ids, list):
                raise TypeError("correction diagnosis rating evidence_ids must be a list")
            result.record_correction_diagnosis_rating(
                str(raw["rating_id"]),
                str(raw["challenging_evidence_id"]),
                str(raw["diagnosis_kind"]),
                str(raw["proposition_id"]),
                str(raw["derivation_id"]),
                str(raw["rule_name"]),
                None if raw.get("context") is None else str(raw["context"]),
                str(raw["reward"]),
                reviewer=str(raw["reviewer"]),
                evidence_ids=tuple(str(item) for item in evidence_ids),
                notes=None if raw.get("notes") is None else str(raw["notes"]),
            )
        for raw in demonstrations:
            if not isinstance(raw, dict):
                raise TypeError("demonstration snapshot entries must be objects")
            premises = raw.get("premise_ids")
            if not isinstance(premises, list) or not premises:
                raise ValueError("demonstration premise_ids must be a non-empty list")
            result._demonstrations.append(RuleDemonstration(
                tuple(str(item) for item in premises),
                str(raw["conclusion_id"]),
                None if raw.get("context") is None else str(raw["context"]),
                str(raw["signature"]),
            ))
        for raw in revision_tests:
            if not isinstance(raw, dict):
                raise TypeError("rule revision test snapshot entries must be objects")
            list_fields = (
                "conclusions",
                "directly_supported_prediction_ids",
                "counterexample_proposition_ids",
                "inconclusive_predictions",
            )
            if any(not isinstance(raw.get(field), list) for field in list_fields):
                raise TypeError("rule revision test collections must be lists")
            related_rule_results = raw.get("related_rule_results", [])
            held_out_results = raw.get("held_out_results", [])
            if not isinstance(related_rule_results, list) or not isinstance(held_out_results, list):
                raise TypeError("related and held-out revision results must be lists")
            result.record_rule_revision_test(
                RuleRevisionTestRecord(
                    str(raw["feedback_challenging_evidence_id"]),
                    str(raw["rule_name"]),
                    str(raw["rule_definition"]),
                    bool(raw["evaluated"]),
                    int(raw["conclusion_count"]),
                    tuple(str(item) for item in raw["conclusions"]),
                    tuple(str(item) for item in raw["directly_supported_prediction_ids"]),
                    tuple(str(item) for item in raw["counterexample_proposition_ids"]),
                    tuple(str(item) for item in raw["inconclusive_predictions"]),
                    tuple(
                        str(item)
                        for item in raw.get("generated_example_results", [])
                    ),
                    bool(raw["truncated"]),
                    str(raw["note"]),
                    tuple(str(item) for item in raw.get("related_rule_results", [])),
                    tuple(str(item) for item in raw.get("held_out_results", [])),
                )
            )
        return result


def _demonstration_signature(propositions: list[Proposition]) -> str:
    variable_ids: dict[str, str] = {}

    def variable(referent: object) -> str:
        key = str(referent)
        if key not in variable_ids:
            variable_ids[key] = f"?V{len(variable_ids)}"
        return variable_ids[key]

    rendered: list[str] = []
    for proposition in propositions:
        arguments = getattr(proposition, "arguments")
        roles = ",".join(
            f"{item.role}={variable(item.referent)}"
            for item in sorted(arguments, key=lambda argument: argument.role)
        )
        rendered.append(
            f"{getattr(proposition, 'predicate')}[{roles}]"
            f"/{getattr(proposition, 'polarity').value}"
            f"/{getattr(proposition, 'scope').value}"
            f"/{getattr(proposition, 'quantification').value}"
        )
    return " -> ".join(rendered[:-1]) + " => " + rendered[-1]
