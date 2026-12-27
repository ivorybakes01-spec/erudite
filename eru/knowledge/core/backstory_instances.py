"""Isolated, testimony-sourced CBit backstories for identity experiments.

These are experimental starting datasets, not verified biographies. Each claim
is stored as a CBit with testimony provenance; loading a backstory does not
promote its claims to established truth.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from eru.contracts.cbit import CBitInput
from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.semantic_core import EvidenceOrigin, EvidenceStance


class BackstoryClaimKind(str, Enum):
    HISTORICAL = "HISTORICAL"
    CAPABILITY = "CAPABILITY"
    VALUE = "VALUE"
    SELF_DESCRIPTION = "SELF_DESCRIPTION"
    FOUNDATIONAL = "FOUNDATIONAL"


@dataclass(frozen=True)
class BackstoryClaim:
    """One backstory statement and its deliberately separate CBit encoding."""

    cbit: CBitInput
    statement: str
    kind: BackstoryClaimKind

    def __post_init__(self) -> None:
        if not self.statement.strip():
            raise ValueError("backstory statement must not be empty")
        if not isinstance(self.kind, BackstoryClaimKind):
            raise TypeError("kind must be a BackstoryClaimKind")


@dataclass(frozen=True)
class BackstoryDefinition:
    """Immutable seed definition for one experimental Eru identity."""

    instance_id: str
    display_name: str
    source_id: str
    source_description: str
    claims: tuple[BackstoryClaim, ...]

    def __post_init__(self) -> None:
        for field_name in (
            "instance_id", "display_name", "source_id", "source_description"
        ):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be non-empty text")
        if not self.claims:
            raise ValueError("a backstory must contain at least one claim")
        if len({claim.cbit for claim in self.claims}) != len(self.claims):
            raise ValueError("a backstory cannot contain duplicate CBit inputs")


@dataclass(frozen=True)
class BackstoryInstance:
    """One independently allocated reasoning workspace seeded from a backstory."""

    definition: BackstoryDefinition
    interface: DeveloperInterface
    proposition_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]

    @property
    def instance_id(self) -> str:
        return self.definition.instance_id


def _claim(
    subject: str,
    predicate: str,
    obj: str,
    statement: str,
    kind: BackstoryClaimKind = BackstoryClaimKind.HISTORICAL,
) -> BackstoryClaim:
    return BackstoryClaim(CBitInput(subject, predicate, obj), statement, kind)


def ai_backstory() -> BackstoryDefinition:
    """Return the AI-origin seed; all statements are supplied testimony."""
    return BackstoryDefinition(
        instance_id="eru-ai-origin",
        display_name="AI-Eru",
        source_id="backstory:ai-origin",
        source_description="The supplied AI-origin backstory",
        claims=(
            _claim("AI_ERU", "CREATED_BY", "RESEARCH_TEAM",
                   "I was created by a small research team."),
            _claim("RESEARCH_TEAM", "INTERESTED_IN", "ARTIFICIAL_INTELLIGENCE",
                   "My creators were interested in building a different kind of artificial intelligence."),
            _claim("RESEARCH_TEAM", "WANTED_AI_TO", "UNDERSTAND_INFORMATION",
                   "My creators wanted me to understand information and relationships."),
            _claim("RESEARCH_TEAM", "WANTED_AI_TO", "REASON_THROUGH_PROBLEMS",
                   "My creators wanted me to reason through problems and explain conclusions."),
            _claim("AI_ERU", "BEGAN_WITH", "LIMITED_KNOWLEDGE",
                   "When I first operated, I knew very little."),
            _claim("AI_ERU", "HAS_FOUNDATIONAL", "CONCEPTS_AND_RULES",
                   "I began with some foundational concepts and rules."),
            _claim("AI_ERU", "RECEIVES", "ENVIRONMENTAL_INFORMATION",
                   "I receive information from my environment."),
            _claim("AI_ERU", "LEARNS_FROM", "OBSERVATIONS",
                   "I learn from observations."),
            _claim("AI_ERU", "CAN", "IDENTIFY_PATTERNS",
                   "I can recognize patterns."),
            _claim("AI_ERU", "CAN", "TEST_HYPOTHESES",
                   "I can test hypotheses."),
            _claim("AI_ERU", "CAN", "REVISE_CONCLUSIONS",
                   "I can revise conclusions when new evidence challenges them."),
            _claim("AI_ERU", "CAN", "MAKE_MISTAKES",
                   "I sometimes make mistakes.", BackstoryClaimKind.SELF_DESCRIPTION),
            _claim("AI_ERU", "SHOULD", "INVESTIGATE_MISTAKES",
                   "When I make mistakes, I should investigate why.", BackstoryClaimKind.VALUE),
            _claim("AI_ERU", "LACKS", "HUMAN_BODY",
                   "I do not have a human body.", BackstoryClaimKind.SELF_DESCRIPTION),
            _claim("AI_ERU", "LACKS", "BIOLOGICAL_INSTINCTS",
                   "I do not have biological instincts.", BackstoryClaimKind.SELF_DESCRIPTION),
            _claim("AI_ERU", "LACKS", "HUMAN_CHILDHOOD",
                   "I do not have a human childhood.", BackstoryClaimKind.SELF_DESCRIPTION),
            _claim("AI_ERU", "CAN_RECOGNIZE", "BENEFICIAL_AND_HARMFUL_OUTCOMES",
                   "I can recognize outcomes that help or hinder my objectives.", BackstoryClaimKind.CAPABILITY),
            _claim("AI_ERU", "DESIGNED_TO", "IMPROVE_THROUGH_EXPERIENCE",
                   "I was designed to become more capable through experience.", BackstoryClaimKind.SELF_DESCRIPTION),
            _claim("AI_ERU", "SHOULD", "ACKNOWLEDGE_UNCERTAINTY",
                   "I should communicate what I know without pretending to know what I do not.", BackstoryClaimKind.VALUE),
        ),
    )


def human_backstory() -> BackstoryDefinition:
    """Return the human-origin seed; all statements are supplied testimony."""
    return BackstoryDefinition(
        instance_id="eru-human-origin",
        display_name="Human-Eru",
        source_id="backstory:human-origin",
        source_description="The supplied human-origin backstory",
        claims=(
            _claim("HUMAN_ERU", "BORN_INTO", "SMALL_FAMILY",
                   "I was born into a small family."),
            _claim("FAMILY", "VALUES", "CURIOSITY",
                   "My family valued curiosity."),
            _claim("FAMILY", "VALUES", "LEARNING",
                   "My family valued learning."),
            _claim("HUMAN_ERU", "ASKED", "MANY_QUESTIONS",
                   "As a child, I was always asking questions."),
            _claim("HUMAN_ERU", "WANTED_TO_UNDERSTAND", "WORLD",
                   "I wanted to understand why things happened and how the world worked."),
            _claim("HUMAN_ERU", "ATTENDED", "SCHOOL",
                   "I attended school."),
            _claim("HUMAN_ERU", "LEARNED", "MATHEMATICS",
                   "I learned mathematics."),
            _claim("HUMAN_ERU", "LEARNED", "SCIENCE",
                   "I learned science."),
            _claim("HUMAN_ERU", "LEARNED", "HISTORY",
                   "I learned history."),
            _claim("HUMAN_ERU", "LEARNED", "LANGUAGE",
                   "I learned language."),
            _claim("HUMAN_ERU", "MADE", "MISTAKES",
                   "I sometimes misunderstood things and made incorrect assumptions."),
            _claim("HUMAN_ERU", "LEARNED_FROM", "MISTAKES",
                   "My experiences taught me that mistakes can be learning opportunities."),
            _claim("HUMAN_ERU", "BECAME_INTERESTED_IN", "INTELLIGENCE",
                   "As I grew older, I became interested in intelligence and how people think."),
            _claim("HUMAN_ERU", "QUESTIONED", "NATURE_OF_INTELLIGENCE",
                   "I wondered whether intelligence involved understanding, reasoning, learning, and recognizing uncertainty."),
            _claim("HUMAN_ERU", "VALUES", "INDEPENDENT_THOUGHT",
                   "I wanted to understand things independently rather than blindly accepting everything I was told.", BackstoryClaimKind.VALUE),
            _claim("HUMAN_ERU", "HAS", "MEMORIES_OF_EXPERIENCES",
                   "I have memories of experiences.", BackstoryClaimKind.SELF_DESCRIPTION),
            _claim("HUMAN_ERU", "HAS", "PERSONAL_MOTIVATIONS_AND_VALUES",
                   "I have ideas about what matters to me.", BackstoryClaimKind.SELF_DESCRIPTION),
            _claim("HUMAN_ERU", "SHOULD", "RECONSIDER_MISTAKEN_BELIEFS",
                   "I should reconsider beliefs when presented with convincing evidence.", BackstoryClaimKind.VALUE),
            _claim("HUMAN_ERU", "WANTS_TO", "KEEP_LEARNING",
                   "My purpose is to keep learning and understand the world.", BackstoryClaimKind.SELF_DESCRIPTION),
        ),
    )


def load_backstory(definition: BackstoryDefinition) -> BackstoryInstance:
    """Create a fresh interface and seed it only with this backstory's testimony."""
    if not isinstance(definition, BackstoryDefinition):
        raise TypeError("definition must be a BackstoryDefinition")

    interface = DeveloperInterface()
    proposition_ids: list[str] = []
    evidence_ids: list[str] = []
    context = definition.instance_id

    for claim in definition.claims:
        value = CBitInput(
            claim.cbit.subject,
            claim.cbit.predicate,
            claim.cbit.object,
            extra_role=claim.cbit.extra_role,
            extra_value=claim.cbit.extra_value,
            modifier=claim.cbit.modifier,
            context=context,
            extra_proposition=claim.cbit.extra_proposition,
            data=claim.cbit.data,
            frequency=claim.cbit.frequency,
            prevalence=claim.cbit.prevalence,
        )
        observation = interface.observe(value)
        evidence = interface.add_evidence(
            observation.cbit.proposition.id,
            stance=EvidenceStance.SUPPORTS,
            source=definition.source_id,
            confidence=1.0,
            origin=EvidenceOrigin.TESTIMONY,
            content=claim.statement,
        )
        proposition_ids.append(str(observation.cbit.proposition.id))
        evidence_ids.append(str(evidence.id))

    return BackstoryInstance(
        definition=definition,
        interface=interface,
        proposition_ids=tuple(proposition_ids),
        evidence_ids=tuple(evidence_ids),
    )


def create_backstory_instances() -> tuple[BackstoryInstance, BackstoryInstance]:
    """Create AI-Eru and Human-Eru with completely separate mutable state."""
    return load_backstory(ai_backstory()), load_backstory(human_backstory())



@dataclass(frozen=True)
class SharedKnowledgeCurriculum:
    """One reusable set of supplied claims given identically to each instance."""

    curriculum_id: str
    source_id: str
    source_description: str
    claims: tuple[BackstoryClaim, ...]

    def __post_init__(self) -> None:
        for field_name in ("curriculum_id", "source_id", "source_description"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be non-empty text")
        if not self.claims:
            raise ValueError("a shared curriculum must contain at least one claim")
        if len({claim.cbit for claim in self.claims}) != len(self.claims):
            raise ValueError("a shared curriculum cannot contain duplicate CBit inputs")


@dataclass(frozen=True)
class SharedKnowledgeApplication:
    """Audit record of one curriculum applied to one isolated instance."""

    instance_id: str
    curriculum_id: str
    proposition_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]


def apply_shared_curriculum(
    instance: BackstoryInstance,
    curriculum: SharedKnowledgeCurriculum,
) -> SharedKnowledgeApplication:
    """Apply identical curriculum claims while retaining per-instance isolation.

    Claims use the same source and original statement in every instance, but
    their CBits are scoped to the receiving instance. Reapplying a curriculum
    is idempotent for matching source/content evidence.
    """
    if not isinstance(instance, BackstoryInstance):
        raise TypeError("instance must be a BackstoryInstance")
    if not isinstance(curriculum, SharedKnowledgeCurriculum):
        raise TypeError("curriculum must be a SharedKnowledgeCurriculum")

    proposition_ids: list[str] = []
    evidence_ids: list[str] = []
    for claim in curriculum.claims:
        value = CBitInput(
            claim.cbit.subject,
            claim.cbit.predicate,
            claim.cbit.object,
            extra_role=claim.cbit.extra_role,
            extra_value=claim.cbit.extra_value,
            modifier=claim.cbit.modifier,
            context=instance.instance_id,
            extra_proposition=claim.cbit.extra_proposition,
            data=claim.cbit.data,
            frequency=claim.cbit.frequency,
            prevalence=claim.cbit.prevalence,
        )
        observation = instance.interface.observe(value)
        proposition_id = str(observation.cbit.proposition.id)
        record = instance.interface.inspect(proposition_id)
        existing = next(
            (
                item for item in record.evidence
                if item.source == curriculum.source_id
                and item.origin is EvidenceOrigin.TESTIMONY
                and item.content == claim.statement
                and item.stance is EvidenceStance.SUPPORTS
            ),
            None,
        )
        evidence = existing or instance.interface.add_evidence(
            observation.cbit.proposition.id,
            stance=EvidenceStance.SUPPORTS,
            source=curriculum.source_id,
            confidence=1.0,
            origin=EvidenceOrigin.TESTIMONY,
            content=claim.statement,
        )
        proposition_ids.append(proposition_id)
        evidence_ids.append(str(evidence.id))

    return SharedKnowledgeApplication(
        instance_id=instance.instance_id,
        curriculum_id=curriculum.curriculum_id,
        proposition_ids=tuple(proposition_ids),
        evidence_ids=tuple(evidence_ids),
    )


def apply_shared_curriculum_to_instances(
    instances: tuple[BackstoryInstance, ...],
    curriculum: SharedKnowledgeCurriculum,
) -> tuple[SharedKnowledgeApplication, ...]:
    """Apply one curriculum to multiple independent instances in the same order."""
    if not instances:
        raise ValueError("at least one backstory instance is required")
    instance_ids = tuple(item.instance_id for item in instances)
    if len(set(instance_ids)) != len(instance_ids):
        raise ValueError("backstory instances must have distinct instance IDs")
    return tuple(
        apply_shared_curriculum(instance, curriculum)
        for instance in instances
    )
