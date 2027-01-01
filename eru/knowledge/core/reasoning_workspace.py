"""Composition root for independently testable semantic reasoning services."""

from __future__ import annotations

from dataclasses import dataclass

from eru.knowledge.core.adaptation import AdaptationLedger
from eru.knowledge.candidate_knowledge import CandidateKnowledgeIndex
from eru.adapters.semantic_to_core import (
    SemanticCorePromoter,
    SemanticPromotionResult,
)
from eru.knowledge.core.cbit_comparison import (
    CBitComparison,
    compare_cbits,
    propose_structural_analogies,
)
from eru.knowledge.core.creativity import CreativityLedger
from eru.knowledge.core.social_reasoning import SocialReasoningLedger
from eru.knowledge.core.self_reasoning import SelfReasoningLedger
from eru.knowledge.core.emotional_reasoning import EmotionalReasoningLedger
from eru.knowledge.core.communication import CommunicationLedger
from eru.knowledge.core.hypotheses import HypothesisRegistry, SemanticHypothesis
from eru.knowledge.core.partial_understanding import (
    PartialUnderstanding,
    assess_partial_understanding,
)
from eru.knowledge.core.semantic_core import (
    CBit,
    FrequencyQualifier,
    PrevalenceQualifier,
    Proposition,
    StructuredData,
)
from eru.knowledge.core.semantic_core import EvidenceStance, PropositionAssessment
from eru.knowledge.core.triple_reasoner import TripleReasoner
from eru.knowledge.core.triple_rules import InferenceRun, TripleRule, TripleRuleEngine
from eru.knowledge.lexical_base import OpenEnglishWordNet
from eru.knowledge.native_cbit_dataset import install_native_dataset


@dataclass(frozen=True)
class CBitObservation:
    """Stored semantic structure and its read-only understanding assessment."""

    cbit: CBit
    understanding: PartialUnderstanding


@dataclass(frozen=True)
class ContextualInferenceRecord:
    """A stored lexical inference with a derivation linked to its cue context."""

    premise: CBit
    conclusion: CBit
    rule: str
    confidence: float
    assessment: PropositionAssessment


class ReasoningWorkspace:
    """Coordinate semantic services while keeping their data and APIs modular."""

    FORMAT = "eru.reasoning-workspace"
    VERSION = 7

    def __init__(
        self,
        reasoner: TripleReasoner | None = None,
        hypotheses: HypothesisRegistry | None = None,
        lexical_base: OpenEnglishWordNet | None = None,
        adaptation: AdaptationLedger | None = None,
        creativity: CreativityLedger | None = None,
        social: SocialReasoningLedger | None = None,
        self_reasoning: SelfReasoningLedger | None = None,
        emotional: EmotionalReasoningLedger | None = None,
        communication: CommunicationLedger | None = None,
        candidate_knowledge: CandidateKnowledgeIndex | None = None,
    ) -> None:
        self.reasoner = reasoner or TripleReasoner()
        self.hypotheses = hypotheses or HypothesisRegistry()
        self.adaptation = adaptation or AdaptationLedger()
        self.creativity = creativity or CreativityLedger()
        self.social = social or SocialReasoningLedger()
        self.self_reasoning = self_reasoning or SelfReasoningLedger()
        self.emotional = emotional or EmotionalReasoningLedger()
        self.communication = communication or CommunicationLedger()
        # Read-only candidate knowledge stays separate from established core facts.
        self.candidate_knowledge = candidate_knowledge
        self.rules = TripleRuleEngine(self.reasoner)
        self.promoter = SemanticCorePromoter(self.reasoner.core)
        self.lexical_base = lexical_base

    def load_candidate_knowledge(self, candidate_root: str) -> CandidateKnowledgeIndex:
        """Attach a validated read-only candidate index; never promote its records."""
        index = CandidateKnowledgeIndex.from_directory(candidate_root)
        self.candidate_knowledge = index
        return index

    def infer_candidate_knowledge(
        self,
        *,
        subject: str,
        predicate: str,
        object: str,
        include_needs_review: bool = False,
    ):
        """Return inspectable candidate-only inferences; never write them to core."""
        if self.candidate_knowledge is None:
            return ()
        inferences = (
            *self.candidate_knowledge.infer_inheritable(
                subject=subject,
                predicate=predicate,
                object=object,
                include_needs_review=include_needs_review,
            ),
            *self.candidate_knowledge.infer_transitive(
                subject=subject,
                predicate=predicate,
                object=object,
                include_needs_review=include_needs_review,
            ),
            *self.candidate_knowledge.infer_registered_implications(
                subject=subject,
                predicate=predicate,
                object=object,
                include_needs_review=include_needs_review,
            ),
        )
        unique = {}
        for inference in inferences:
            key = (inference.rule, inference.premise_candidate_ids)
            unique[key] = inference
        return tuple(unique.values())

    def promote_text(
        self, text: str, *, source: str = "user_input"
    ) -> SemanticPromotionResult:
        """Parse and store an explicit supported assertion with source evidence."""
        return self.promoter.promote_text(text, source=source)

    def understand(
        self,
        value: Proposition | CBit,
        *,
        context: str | None = None,
        markers: tuple[str, ...] = (),
    ) -> PartialUnderstanding:
        return assess_partial_understanding(
            self.reasoner,
            value,
            context=context,
            temporal_or_contextual_markers=markers,
            lexical_base=self.lexical_base,
        )

    def observe_cbit(
        self,
        subject: str,
        predicate: str,
        obj: str,
        *,
        fourth_component: str | None = None,
        fourth_role: str | None = None,
        modifier: str | None = None,
        frequency: FrequencyQualifier | None = None,
        prevalence: PrevalenceQualifier | None = None,
        context: str | None = None,
        markers: tuple[str, ...] = (),
        data: StructuredData | None = None,
    ) -> CBitObservation:
        """Preserve a possibly unfamiliar CBit without asserting it as fact."""
        subject_ref = self.reasoner.entity(subject)
        object_ref = self.reasoner.entity(obj)
        fourth_ref = None if fourth_component is None else self.reasoner.entity(fourth_component)
        modifier_ref = None if modifier is None else self.reasoner.entity(modifier)
        frequency_ref = (
            None if frequency is None else self.reasoner.entity(frequency.value)
        )
        prevalence_ref = (
            None if prevalence is None else self.reasoner.entity(prevalence.value)
        )
        cbit = self.reasoner.create_cbit(
            subject_ref,
            predicate,
            object_ref,
            fourth_component=fourth_ref,
            fourth_role=fourth_role,
            modifier=modifier_ref,
            frequency=frequency_ref,
            prevalence=prevalence_ref,
            context=context,
            data=data,
        )
        return CBitObservation(
            cbit,
            self.understand(cbit, context=context, markers=markers),
        )

    def record_contextual_inference(self, inference) -> ContextualInferenceRecord:
        """Store a contextual type candidate as INFERRED, never as direct evidence.

        ``inference`` is a ContextualLexicalInference from the deterministic
        context-rule layer. Its observed cue is retained as a premise, and the
        derived type proposition receives a SemanticCore derivation rather
        than direct supporting evidence.
        """
        if getattr(inference, "status", None) != "INFERRED":
            raise ValueError("contextual inference must have INFERRED status")
        term = str(inference.term).strip()
        inferred_type = str(inference.inferred_type).strip()
        source_text = str(inference.source_text).strip()
        rule = str(inference.rule).strip()
        confidence = float(inference.confidence)
        if not term or not inferred_type or not source_text or not rule:
            raise ValueError("contextual inference is missing provenance fields")
        subject = self.reasoner.entity(term)
        cue = self.reasoner.entity(str(inference.cue).upper().replace(" ", "_"))
        premise = self.reasoner.create_cbit(
            subject, "CONTEXT_CUE", cue, context=source_text
        )
        self.reasoner.add_evidence(
            premise.id,
            EvidenceStance.SUPPORTS,
            "input_text",
            1.0,
            content=source_text,
        )
        conclusion = self.reasoner.create_cbit(
            subject,
            "IS_A",
            self.reasoner.entity(inferred_type),
            context=source_text,
        )
        self.reasoner.core.create_derivation(
            conclusion.id,
            rule,
            (premise.id,),
            confidence=confidence,
        )
        return ContextualInferenceRecord(
            premise,
            conclusion,
            rule,
            confidence,
            self.reasoner.core.assessment_for(conclusion.id),
        )

    def infer(
        self,
        rules: tuple[TripleRule, ...],
        *,
        max_rounds: int | None = None,
        max_inferences: int = 10_000,
        context_scope: tuple[str | None, ...] | None = None,
    ) -> InferenceRun:
        return self.rules.run(
            rules,
            max_rounds=max_rounds,
            max_inferences=max_inferences,
            context_scope=context_scope,
        )

    def compare(self, left: CBit | Proposition, right: CBit | Proposition) -> CBitComparison:
        return compare_cbits(left, right)

    def install_native_knowledge(self, payload: dict[str, object]) -> dict[str, int]:
        """Load already-compiled Eru CBits without accessing their source dataset."""
        return install_native_dataset(self.reasoner, payload)

    def hypothesize_analogies(
        self,
        value: CBit | Proposition,
        *,
        context: str | None = None,
    ) -> tuple[SemanticHypothesis, ...]:
        return propose_structural_analogies(
            self.reasoner, value, self.hypotheses, context=context
        )

    def attach_hypothesis_evidence(
        self,
        hypothesis_id: str,
        evidence_id: str,
        *,
        supports: bool,
    ) -> SemanticHypothesis:
        """Link a stored core evidence record to a hypothesis revision."""
        exists = any(
            str(evidence.id) == evidence_id
            for proposition in self.reasoner.core.propositions()
            for evidence in self.reasoner.core.evidence_for(proposition.id)
        )
        if not exists:
            raise ValueError(f"unknown semantic evidence ID: {evidence_id}")
        return self.hypotheses.attach_evidence(
            hypothesis_id, evidence_id, supports=supports
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "format": self.FORMAT,
            "version": self.VERSION,
            "reasoner": self.reasoner.to_dict(),
            "hypotheses": self.hypotheses.to_dict(),
            "adaptation": self.adaptation.to_dict(),
            "creativity": self.creativity.to_dict(),
            "social": self.social.to_dict(),
            "self_reasoning": self.self_reasoning.to_dict(),
            "emotional": self.emotional.to_dict(),
            "communication": self.communication.to_dict(),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "ReasoningWorkspace":
        version = payload.get("version")
        if payload.get("format") != cls.FORMAT or version not in (1, 2, 3, 4, 5, 6, 7):
            raise ValueError("unsupported reasoning-workspace snapshot")
        reasoner_payload = payload.get("reasoner")
        hypothesis_payload = payload.get("hypotheses")
        if not isinstance(reasoner_payload, dict) or not isinstance(hypothesis_payload, dict):
            raise TypeError("reasoner and hypotheses snapshots must be objects")
        adaptation_payload = payload.get("adaptation")
        creativity_payload = payload.get("creativity")
        social_payload = payload.get("social")
        self_reasoning_payload = payload.get("self_reasoning")
        emotional_payload = payload.get("emotional")
        communication_payload = payload.get("communication")
        if version == 1:
            adaptation = AdaptationLedger()
        else:
            if not isinstance(adaptation_payload, dict):
                raise TypeError("adaptation snapshot must be an object")
            adaptation = AdaptationLedger.from_dict(adaptation_payload)
        if version < 3:
            creativity = CreativityLedger()
        else:
            if not isinstance(creativity_payload, dict):
                raise TypeError("creativity snapshot must be an object")
            creativity = CreativityLedger.from_dict(creativity_payload)
        if version < 4:
            social = SocialReasoningLedger()
        else:
            if not isinstance(social_payload, dict):
                raise TypeError("social-reasoning snapshot must be an object")
            social = SocialReasoningLedger.from_dict(social_payload)
        if version < 5:
            self_reasoning = SelfReasoningLedger()
        else:
            if not isinstance(self_reasoning_payload, dict):
                raise TypeError("self-reasoning snapshot must be an object")
            self_reasoning = SelfReasoningLedger.from_dict(self_reasoning_payload)
        if version < 6:
            emotional = EmotionalReasoningLedger()
        else:
            if not isinstance(emotional_payload, dict):
                raise TypeError("emotional-reasoning snapshot must be an object")
            emotional = EmotionalReasoningLedger.from_dict(emotional_payload)
        if version < 7:
            communication = CommunicationLedger()
        else:
            if not isinstance(communication_payload, dict):
                raise TypeError("communication snapshot must be an object")
            communication = CommunicationLedger.from_dict(communication_payload)
        reasoner = TripleReasoner.from_dict(reasoner_payload)
        adaptation.validate_references(reasoner)
        hypotheses = HypothesisRegistry.from_dict(hypothesis_payload)
        social.validate_references(reasoner, hypotheses)
        self_reasoning.validate_references(reasoner, hypotheses)
        emotional.validate_references(reasoner)
        communication.validate_references(reasoner)
        return cls(
            reasoner,
            hypotheses,
            adaptation=adaptation,
            creativity=creativity,
            social=social,
            self_reasoning=self_reasoning,
            emotional=emotional,
            communication=communication,
        )
