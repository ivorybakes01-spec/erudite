"""Unified, review-only learning over canonical SemanticCore evidence.

The coordinator composes existing relationship discovery, structural induction,
held-out validation, and learning-gap reporting. It does not create a second
knowledge store, activate rules, or turn missing information into negative
evidence. Missing unary properties are returned as structured proposition
questions, not padded into invented CBit triples.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from eru.knowledge.core.adaptation import LearningGap
from eru.knowledge.core.induction import InductiveCandidate
from eru.knowledge.core.hypotheses import HypothesisStatus
from eru.knowledge.core.relationship_pattern_discoverer import (
    RelationshipPattern,
    RelationshipPatternDiscovery,
)
from eru.knowledge.core.relationship_pattern_validator import (
    RelationshipPatternValidation,
)
from eru.knowledge.core.semantic_core import (
    Argument,
    ConceptId,
    EvidenceStance,
    Polarity,
    PropositionAssessment,
    Quantification,
    Scope,
)


class LearningDisposition(str, Enum):
    DISCOVERY_ONLY = "DISCOVERY_ONLY"
    REPLICATED = "REPLICATED"
    CHALLENGED = "CHALLENGED"
    INSUFFICIENT_VALIDATION = "INSUFFICIENT_VALIDATION"


@dataclass(frozen=True)
class LearningQuestion:
    """A precise missing-property query in canonical one-argument form.

    Unary properties in SemanticCore have one SUBJECT argument. They are not
    converted into triples by inventing an OBJECT or a generic HAS_PROPERTY
    predicate. The record can be routed to a suitable CBit/property question
    interface without losing its actual arity, scope, or context.
    """

    subject_id: ConceptId
    predicate: str
    scope: Scope
    quantification: Quantification
    context: str | None
    expected_polarity: Polarity
    hypothesis_id: str
    antecedent_evidence_ids: tuple[str, ...]
    reason: str
    existing_proposition_ids: tuple[str, ...] = ()

    @property
    def arguments(self) -> tuple[Argument, ...]:
        return (Argument("SUBJECT", self.subject_id),)

    @property
    def proposition_shape(self) -> str:
        return "UNARY_PROPERTY_QUERY"


class LearningAnswerDisposition(str, Enum):
    MATCH = "MATCH"
    COUNTEREXAMPLE = "COUNTEREXAMPLE"


@dataclass(frozen=True)
class LearningAnswerResolution:
    """Evidence-checked resolution of one previously issued learning question."""

    question_id: str
    hypothesis_id: str
    proposition_id: str
    evidence_ids: tuple[str, ...]
    expected_polarity: Polarity
    observed_polarity: Polarity
    disposition: LearningAnswerDisposition
    previous_hypothesis_status: HypothesisStatus
    current_hypothesis_status: HypothesisStatus
    explanation: str


@dataclass(frozen=True)
class LearningCandidateReview:
    pattern: RelationshipPattern
    validation: RelationshipPatternValidation
    disposition: LearningDisposition
    explanation: str
    question_ids: tuple[str, ...]


@dataclass(frozen=True)
class LearningReview:
    """One immutable review assembled from the existing learning services."""

    relationship_discovery: RelationshipPatternDiscovery
    candidate_reviews: tuple[LearningCandidateReview, ...]
    structural_candidates: tuple[InductiveCandidate, ...]
    questions: tuple[LearningQuestion, ...]
    learning_gaps: tuple[LearningGap, ...]


class LearningCoordinator:
    """Coordinate discovery, validation, exceptions, questions, and audit.

    The supplied developer interface remains the owner of the canonical
    workspace and hypothesis registry. Re-running a review does not adjudicate
    hypotheses or install rules. All questions are scoped to explicit
    antecedent evidence and preserve the native proposition arity.
    """

    def __init__(self, developer_interface) -> None:
        self._last_discovery: RelationshipPatternDiscovery | None = None
        required = (
            "discover_relationship_patterns",
            "search_relationship_counterexamples",
            "induce_patterns",
            "learning_gaps",
        )
        if any(not callable(getattr(developer_interface, name, None)) for name in required):
            raise TypeError("developer_interface does not expose the learning API")
        self.interface = developer_interface

    def discover(self, *, minimum_examples: int = 2) -> RelationshipPatternDiscovery:
        """Freeze a discovery population before collecting held-out evidence."""
        self._last_discovery = self.interface.discover_relationship_patterns(
            minimum_examples=minimum_examples
        )
        return self._last_discovery

    def review(
        self,
        *,
        discovery: RelationshipPatternDiscovery | None = None,
        minimum_examples: int = 2,
        minimum_validation_examples: int = 2,
        max_structural_candidates: int = 100,
        learning_gap_limit: int = 20,
    ) -> LearningReview:
        """Discover candidates, audit known exceptions, and identify useful questions.

        REPLICATED means only that the configured number of currently stored,
        held-out concept identities matched. It is not proof of universality,
        causation, or deductive validity.
        """
        if (
            isinstance(minimum_examples, bool)
            or not isinstance(minimum_examples, int)
            or minimum_examples < 2
            or isinstance(minimum_validation_examples, bool)
            or not isinstance(minimum_validation_examples, int)
            or minimum_validation_examples < 1
        ):
            raise ValueError("discovery examples must be >= 2 and validation examples >= 1")
        if (
            isinstance(max_structural_candidates, bool)
            or not isinstance(max_structural_candidates, int)
            or max_structural_candidates < 0
            or isinstance(learning_gap_limit, bool)
            or not isinstance(learning_gap_limit, int)
            or learning_gap_limit < 1
        ):
            raise ValueError("candidate limit must be >= 0 and learning gap limit >= 1")

        if discovery is None:
            discovery = self._last_discovery or self.discover(
                minimum_examples=minimum_examples
            )
        elif not isinstance(discovery, RelationshipPatternDiscovery):
            raise TypeError("discovery must be a RelationshipPatternDiscovery")
        self._last_discovery = discovery
        questions: list[LearningQuestion] = []
        reviews: list[LearningCandidateReview] = []
        seen_questions: set[tuple[object, ...]] = set()

        for pattern in discovery.patterns:
            validation = self.interface.search_relationship_counterexamples(pattern)
            pattern_questions = self._questions_for_pattern(pattern, validation)
            question_ids: list[str] = []
            for question in pattern_questions:
                key = (
                    question.subject_id,
                    question.predicate,
                    question.scope,
                    question.quantification,
                    question.context,
                    question.expected_polarity,
                    question.hypothesis_id,
                )
                if key in seen_questions:
                    continue
                seen_questions.add(key)
                questions.append(question)
                question_ids.append(self._question_id(question))

            if pattern.independent_challenge_count or validation.mismatch_count:
                disposition = LearningDisposition.CHALLENGED
                explanation = (
                    "At least one explicitly observed discovery or held-out "
                    "counterexample challenges this association."
                )
            elif validation.match_count >= minimum_validation_examples:
                disposition = LearningDisposition.REPLICATED
                explanation = (
                    f"{validation.match_count} held-out concept(s) matched and "
                    "no stored mismatch was found; this remains an observational "
                    "candidate, not a universal rule."
                )
            elif validation.match_count:
                disposition = LearningDisposition.INSUFFICIENT_VALIDATION
                explanation = (
                    f"Only {validation.match_count} held-out match(es) were "
                    f"available; {minimum_validation_examples} are required "
                    "for the replicated label."
                )
            else:
                disposition = LearningDisposition.DISCOVERY_ONLY
                explanation = (
                    "No eligible held-out observation was available. Missing or "
                    "ambiguous properties remain unknown, not counterexamples."
                )

            reviews.append(LearningCandidateReview(
                pattern, validation, disposition, explanation, tuple(question_ids)
            ))

        structural = self.interface.induce_patterns(min_examples=minimum_examples)
        structural = tuple(structural[:max_structural_candidates])
        gaps = self.interface.learning_gaps(limit=learning_gap_limit)
        reviews.sort(key=lambda item: (
            item.pattern.antecedent.predicate,
            item.pattern.consequent.predicate,
            item.pattern.expected_polarity.value,
            item.pattern.hypotheses[0].id if item.pattern.hypotheses else "",
        ))
        questions.sort(key=lambda item: (
            str(item.subject_id), item.predicate, item.context or "",
            item.expected_polarity.value, item.hypothesis_id
        ))
        return LearningReview(
            discovery, tuple(reviews), structural, tuple(questions), tuple(gaps)
        )

    def validate_question(self, question: LearningQuestion) -> None:
        """Reject forged, stale, or mismatched learning questions before use.

        The question's antecedent evidence must still be active, directly
        supporting, and attached to one supported positive unary property.
        That property's signature and the questioned consequent must reproduce
        the exact registered PROPERTY_ASSOCIATION target and context.
        """
        from eru.knowledge.core.semantic_core import PropositionId

        if not isinstance(question, LearningQuestion):
            raise TypeError("question must be a LearningQuestion")
        if not question.antecedent_evidence_ids:
            raise ValueError("learning question has no antecedent evidence binding")
        core = self.interface.workspace.reasoner.core
        bound = []
        for raw_id in question.antecedent_evidence_ids:
            matches = []
            for proposition in core.propositions():
                for evidence in core.active_evidence_for(proposition.id):
                    if str(evidence.id) == raw_id:
                        matches.append((proposition, evidence))
            if len(matches) != 1:
                raise ValueError("question antecedent evidence is missing, inactive, or ambiguous")
            proposition, evidence = matches[0]
            if (
                proposition.arguments != (Argument("SUBJECT", question.subject_id),)
                or proposition.polarity is not Polarity.POSITIVE
                or evidence.stance is not EvidenceStance.SUPPORTS
                or core.assessment_for(proposition.id) is not PropositionAssessment.SUPPORTED
            ):
                raise ValueError("question antecedent evidence is no longer directly supported")
            bound.append(proposition)

        first = bound[0]
        antecedent_key = (
            " ".join(first.predicate.casefold().split()),
            first.scope.value,
            first.quantification.value,
            first.context or "",
        )
        for proposition in bound[1:]:
            key = (
                " ".join(proposition.predicate.casefold().split()),
                proposition.scope.value,
                proposition.quantification.value,
                proposition.context or "",
            )
            if key != antecedent_key:
                raise ValueError("question antecedent evidence spans different property signatures")

        consequent_key = (
            " ".join(question.predicate.casefold().split()),
            question.scope.value,
            question.quantification.value,
            question.context or "",
        )
        expected_target = f"{antecedent_key!r}->{consequent_key!r}"
        expected_context = (
            f"scope={first.scope.value}; "
            f"quantification={first.quantification.value}; "
            f"context={first.context!r}"
        )
        try:
            hypothesis = self.interface.workspace.hypotheses.get(question.hypothesis_id)
        except KeyError as exc:
            raise ValueError("question references an unknown hypothesis") from exc
        if (
            hypothesis.target_kind != "PROPERTY_ASSOCIATION"
            or hypothesis.target_id != expected_target
            or hypothesis.context != expected_context
        ):
            raise ValueError("question does not match its referenced property-association hypothesis")
        if hypothesis.status in {HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED}:
            raise ValueError("terminal hypotheses cannot receive a learning answer")

    def resolve_question(
        self,
        question: LearningQuestion,
        proposition_id,
    ) -> LearningAnswerResolution:
        """Link a directly evidenced answer to the question's provisional hypothesis.

        The caller must first record the answer as a canonical unary proposition
        with direct evidence. This method validates exact subject, predicate,
        scope, quantification, and context before attaching that evidence to the
        existing hypothesis. It never creates evidence or confirms a hypothesis.
        """
        from eru.knowledge.core.semantic_core import PropositionId

        if not isinstance(question, LearningQuestion):
            raise TypeError("question must be a LearningQuestion")
        self.validate_question(question)
        core = self.interface.workspace.reasoner.core
        proposition = core.get_proposition(PropositionId(str(proposition_id)))
        if proposition is None:
            raise KeyError(f"unknown answer proposition: {proposition_id}")
        if proposition.arguments != (Argument("SUBJECT", question.subject_id),):
            raise ValueError("answer proposition does not match the question subject or unary shape")
        if (
            proposition.predicate.casefold() != question.predicate.casefold()
            or proposition.scope is not question.scope
            or proposition.quantification is not question.quantification
            or proposition.context != question.context
        ):
            raise ValueError("answer proposition does not match the question's predicate or scope")
        if proposition.polarity not in {Polarity.POSITIVE, Polarity.NEGATIVE}:
            raise ValueError("answer proposition must have explicit positive or negative polarity")

        active = core.active_evidence_for(proposition.id)
        supporting = tuple(
            item for item in active if item.stance is EvidenceStance.SUPPORTS
        )
        challenging = tuple(
            item for item in active if item.stance is EvidenceStance.CHALLENGES
        )
        if not supporting:
            raise ValueError("answer proposition has no active direct supporting evidence")
        if challenging:
            raise ValueError("answer proposition has active challenging evidence; resolve the evidence conflict first")
        if core.assessment_for(proposition.id) is not PropositionAssessment.SUPPORTED:
            raise ValueError("answer proposition is not currently assessed as supported")

        registry = self.interface.workspace.hypotheses
        hypothesis = registry.get(question.hypothesis_id)
        if hypothesis.target_kind != "PROPERTY_ASSOCIATION":
            raise ValueError("question does not reference a property-association hypothesis")
        if hypothesis.status in {HypothesisStatus.REJECTED, HypothesisStatus.SUPERSEDED}:
            raise ValueError("terminal hypotheses cannot receive a learning answer")

        matches = proposition.polarity is question.expected_polarity
        before = hypothesis.status
        evidence_ids = tuple(sorted(str(item.id) for item in supporting))
        for evidence_id in evidence_ids:
            registry.attach_evidence(
                question.hypothesis_id, evidence_id, supports=matches
            )
        after = registry.get(question.hypothesis_id).status
        disposition = (
            LearningAnswerDisposition.MATCH
            if matches else LearningAnswerDisposition.COUNTEREXAMPLE
        )
        return LearningAnswerResolution(
            self._question_id(question),
            question.hypothesis_id,
            str(proposition.id),
            evidence_ids,
            question.expected_polarity,
            proposition.polarity,
            disposition,
            before,
            after,
            (
                "Direct evidence matched the provisional association; the evidence "
                "was linked to its hypothesis without confirming it."
                if matches else
                "Direct evidence supplied an explicit counterexample; the evidence "
                "was linked as a challenge without automatically rejecting the hypothesis."
            ),
        )

    def _questions_for_pattern(
        self,
        pattern: RelationshipPattern,
        validation: RelationshipPatternValidation,
    ) -> tuple[LearningQuestion, ...]:
        core = self.interface.workspace.reasoner.core
        questions: list[LearningQuestion] = []
        # Search all known concepts. A concept is eligible only when the
        # antecedent is directly supported and the consequent is genuinely
        # absent; explicit negative/challenging/conflicting information is not
        # converted into a question that pretends nothing is known.
        for concept in core.concepts():
            antecedent_records = [
                proposition for proposition in core.propositions()
                if proposition.arguments == (Argument("SUBJECT", concept.id),)
                and proposition.predicate.casefold() == pattern.antecedent.predicate
                and proposition.scope is pattern.antecedent.scope
                and proposition.quantification is pattern.antecedent.quantification
                and proposition.context == pattern.antecedent.context
                and proposition.polarity is Polarity.POSITIVE
                and core.assessment_for(proposition.id) is PropositionAssessment.SUPPORTED
                and any(
                    evidence.stance is EvidenceStance.SUPPORTS
                    for evidence in core.active_evidence_for(proposition.id)
                )
            ]
            if not antecedent_records:
                continue

            consequent_records = [
                proposition for proposition in core.propositions()
                if proposition.arguments == (Argument("SUBJECT", concept.id),)
                and proposition.predicate.casefold() == pattern.consequent.predicate
                and proposition.scope is pattern.consequent.scope
                and proposition.quantification is pattern.consequent.quantification
                and proposition.context == pattern.consequent.context
            ]
            consequent_evidence = tuple(
                evidence
                for proposition in consequent_records
                for evidence in core.active_evidence_for(proposition.id)
            )
            if consequent_evidence:
                # Explicit supporting/challenging evidence needs assessment,
                # not a question that pretends the evidence is absent.
                continue

            evidence_ids = tuple(sorted({
                str(evidence.id)
                for proposition in antecedent_records
                for evidence in core.active_evidence_for(proposition.id)
                if evidence.stance is EvidenceStance.SUPPORTS
            }))
            questions.append(LearningQuestion(
                concept.id,
                pattern.consequent.predicate,
                pattern.consequent.scope,
                pattern.consequent.quantification,
                pattern.consequent.context,
                pattern.expected_polarity,
                pattern.hypotheses[0].id,
                evidence_ids,
                (
                    "The antecedent is directly supported, but a consequent "
                    "proposition exists without evidence. Its truth remains unknown."
                    if consequent_records else
                    "The antecedent is directly supported, but no proposition "
                    "for the consequent is recorded. Its truth is unknown."
                ),
                tuple(sorted(str(item.id) for item in consequent_records)),
            ))
        return tuple(questions)

    @staticmethod
    def _question_id(question: LearningQuestion) -> str:
        # Stable review-local identifier; no mutable global question registry.
        return "|".join((
            str(question.subject_id),
            question.predicate,
            question.scope.value,
            question.quantification.value,
            question.context or "",
            question.expected_polarity.value,
            question.hypothesis_id,
        ))
