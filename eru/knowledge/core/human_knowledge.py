"""Source-backed, CBit-native introductory human-knowledge catalog.

Entries are authored directly as CBits. English statements are audit notes only;
they are never parsed or translated into propositions. Import creates documentary
evidence and explicit provenance links, but never promotes knowledge.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from math import isfinite
from typing import Iterable

from eru.contracts.cbit import CBitInput
from eru.knowledge.core.semantic_core import EvidenceOrigin, EvidenceStance
from eru.knowledge.core.semantic_core_models import (
    EvidenceOriginKind,
    EvidenceSourceKind,
    IdentityVerification,
    ProvenanceEntityType,
    ProvenanceRelationKind,
)
from eru.runtime.cbit_conversation import parse_cbit_tuple


HUMAN_KNOWLEDGE_ID = "human-understanding-v1"
HUMAN_KNOWLEDGE_RECORDED_BY = "human-understanding-import-v1"
HUMAN_KNOWLEDGE_CONFIDENCE = 0.8
CLAIM_KINDS = frozenset({
    "DEFINITION",
    "EMPIRICAL_SUMMARY",
    "THEORETICAL_MODEL",
    "NORMATIVE_FRAMEWORK",
    "METAETHICAL_POSITION",
    "CULTURAL_OBSERVATION",
})


@dataclass(frozen=True)
class HumanKnowledgeSource:
    """One exact source page; publisher identity and document origin stay separate."""

    id: str
    publisher: str
    publication: str
    title: str
    url: str
    locator: str
    license_note: str

    def __post_init__(self) -> None:
        for name in (
            "id", "publisher", "publication", "title", "url", "locator",
            "license_note",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"source {name} must be non-empty text")
        if not self.url.startswith("https://"):
            raise ValueError("source URL must use HTTPS")


@dataclass(frozen=True)
class HumanKnowledgeEntry:
    """One atomic proposition with epistemic kind, scope, and claim-level sources."""

    id: str
    domain: str
    topic: str
    claim_kind: str
    cbit: CBitInput
    statement: str
    scope_note: str
    source_ids: tuple[str, ...]
    confidence: float = HUMAN_KNOWLEDGE_CONFIDENCE

    def __post_init__(self) -> None:
        for name in ("id", "domain", "topic", "claim_kind", "statement", "scope_note"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"entry {name} must be non-empty text")
        if self.claim_kind not in CLAIM_KINDS:
            raise ValueError(f"unsupported human-knowledge claim kind: {self.claim_kind}")
        if not isinstance(self.cbit, CBitInput):
            raise TypeError("cbit must be a CBitInput")
        if self.cbit.context is None or not self.cbit.context.strip():
            raise ValueError("human-knowledge CBits require an explicit scope context")
        if any((
            self.cbit.extra_role is not None,
            self.cbit.extra_value is not None,
            self.cbit.modifier is not None,
            self.cbit.extra_proposition is not None,
            self.cbit.data is not None,
            self.cbit.frequency is not None,
            self.cbit.prevalence is not None,
        )):
            raise ValueError("v1 human-knowledge entries must be simple CBit triples")
        if not isinstance(self.source_ids, tuple) or not self.source_ids:
            raise ValueError("every human-knowledge entry needs source IDs")
        if any(not isinstance(item, str) or not item.strip() for item in self.source_ids):
            raise ValueError("source IDs must be non-empty text")
        if len(set(self.source_ids)) != len(self.source_ids):
            raise ValueError("source IDs must be unique within an entry")
        if (
            isinstance(self.confidence, bool)
            or not isinstance(self.confidence, (int, float))
            or not isfinite(float(self.confidence))
            or not 0.0 <= float(self.confidence) <= 1.0
        ):
            raise ValueError("confidence must be a finite number between 0 and 1")


@dataclass(frozen=True)
class HumanKnowledgeLoadReport:
    knowledge_id: str
    total_entries: int
    new_evidence: int
    reused_evidence: int
    new_sources: int
    reused_sources: int
    new_origins: int
    reused_origins: int
    new_provenance_relations: int
    proposition_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    source_record_ids: tuple[str, ...]
    origin_record_ids: tuple[str, ...]
    domain_counts: tuple[tuple[str, int], ...]


def _source(
    identifier: str,
    publisher: str,
    publication: str,
    title: str,
    url: str,
    locator: str,
    license_note: str,
) -> HumanKnowledgeSource:
    return HumanKnowledgeSource(
        identifier, publisher, publication, title, url, locator, license_note
    )


def _entry(
    identifier: str,
    domain: str,
    topic: str,
    claim_kind: str,
    subject: str,
    predicate: str,
    obj: str,
    statement: str,
    scope_note: str,
    source_ids: tuple[str, ...],
    *,
    context: str,
) -> HumanKnowledgeEntry:
    return HumanKnowledgeEntry(
        identifier,
        domain,
        topic,
        claim_kind,
        CBitInput(subject, predicate, obj, context=context),
        statement,
        scope_note,
        source_ids,
    )


_OPENSTAX_LICENSE = (
    "OpenStax Psychology 2e: CC BY-NC-SA 4.0. These are original concise "
    "factual CBit summaries, not copied textbook passages; retain attribution "
    "and comply with the license for any adapted material."
)
_REFERENCE_ONLY = (
    "Citation/reference only. The CBit statement is an original concise "
    "paraphrase; no source prose is copied into the corpus."
)

_SOURCES = (
    _source(
        "openstax-personality",
        "OpenStax / Rice University",
        "Psychology 2e",
        "11.1 What Is Personality?",
        "https://openstax.org/books/psychology-2e/pages/11-1-what-is-personality",
        "Section 11.1, definition and introductory account of personality",
        _OPENSTAX_LICENSE,
    ),
    _source(
        "openstax-traits",
        "OpenStax / Rice University",
        "Psychology 2e",
        "11.7 Trait Theorists",
        "https://openstax.org/books/psychology-2e/pages/11-7-trait-theorists",
        "Section 11.7, Five Factor Model and trait continua",
        _OPENSTAX_LICENSE,
    ),
    _source(
        "openstax-learning-personality",
        "OpenStax / Rice University",
        "Psychology 2e",
        "11.4 Learning Approaches",
        "https://openstax.org/books/psychology-2e/pages/11-4-learning-approaches",
        "Section 11.4, social-cognitive personality approach and self-efficacy",
        _OPENSTAX_LICENSE,
    ),
    _source(
        "openstax-motivation",
        "OpenStax / Rice University",
        "Psychology 2e",
        "10.1 Motivation",
        "https://openstax.org/books/psychology-2e/pages/10-1-motivation",
        "Section 10.1, motivation and intrinsic/extrinsic motivation",
        _OPENSTAX_LICENSE,
    ),
    _source(
        "openstax-emotion",
        "OpenStax / Rice University",
        "Psychology 2e",
        "10.4 Emotion",
        "https://openstax.org/books/psychology-2e/pages/10-4-emotion",
        "Section 10.4, components and theories of emotion",
        _OPENSTAX_LICENSE,
    ),
    _source(
        "openstax-social",
        "OpenStax / Rice University",
        "Psychology 2e",
        "12.1 What Is Social Psychology?",
        "https://openstax.org/books/psychology-2e/pages/12-1-what-is-social-psychology",
        "Section 12.1, social situations and behaviour",
        _OPENSTAX_LICENSE,
    ),
    _source(
        "openstax-conformity",
        "OpenStax / Rice University",
        "Psychology 2e",
        "12.4 Conformity, Compliance, and Obedience",
        "https://openstax.org/books/psychology-2e/pages/12-4-conformity-compliance-and-obedience",
        "Section 12.4, normative and informational social influence, groupthink",
        _OPENSTAX_LICENSE,
    ),
    _source(
        "openstax-prosocial",
        "OpenStax / Rice University",
        "Psychology 2e",
        "12.7 Prosocial Behavior",
        "https://openstax.org/books/psychology-2e/pages/12-7-prosocial-behavior",
        "Section 12.7, altruism, relationships, reciprocity, triangular theory of love",
        _OPENSTAX_LICENSE,
    ),
    _source(
        "openstax-development",
        "OpenStax / Rice University",
        "Psychology 2e",
        "9.1 What Is Lifespan Development?",
        "https://openstax.org/books/psychology-2e/pages/9-1-what-is-lifespan-development",
        "Section 9.1, lifespan development",
        _OPENSTAX_LICENSE,
    ),
    _source(
        "apa-personality",
        "American Psychological Association",
        "APA Psychology Topics",
        "Personality",
        "https://www.apa.org/topics/personality",
        "Overview definition and factors shaping personality",
        _REFERENCE_ONLY,
    ),
    _source(
        "sep-virtue",
        "Stanford Encyclopedia of Philosophy",
        "Stanford Encyclopedia of Philosophy",
        "Virtue Ethics",
        "https://plato.stanford.edu/entries/ethics-virtue/",
        "Sections 1.1 and 1.2, virtue and practical wisdom; section 3, objections",
        _REFERENCE_ONLY,
    ),
    _source(
        "sep-deontology",
        "Stanford Encyclopedia of Philosophy",
        "Stanford Encyclopedia of Philosophy",
        "Deontological Ethics",
        "https://plato.stanford.edu/entries/ethics-deontological/",
        "Sections 1 and 2, consequentialism and deontological theories",
        _REFERENCE_ONLY,
    ),
    _source(
        "sep-moral-theory",
        "Stanford Encyclopedia of Philosophy",
        "Stanford Encyclopedia of Philosophy",
        "Moral Theory",
        "https://plato.stanford.edu/entries/moral-theory/",
        "Overview of consequentialism, Kantian deontology, contractualism, virtue ethics",
        _REFERENCE_ONLY,
    ),
    _source(
        "sep-relativism",
        "Stanford Encyclopedia of Philosophy",
        "Stanford Encyclopedia of Philosophy",
        "Moral Relativism",
        "https://plato.stanford.edu/entries/moral-relativism/",
        "Sections 1, 4, and 8, forms of relativism, descriptive diversity, tolerance",
        _REFERENCE_ONLY,
    ),
    _source(
        "sep-moral-phenomenology",
        "Stanford Encyclopedia of Philosophy",
        "Stanford Encyclopedia of Philosophy",
        "Moral Phenomenology",
        "https://plato.stanford.edu/entries/moral-phenomenology/",
        "Section 3, moral emotions and moral judgement",
        _REFERENCE_ONLY,
    ),
)


_ENTRIES = (
    # Personality and individual differences.
    _entry("personality-001", "psychology", "personality", "DEFINITION",
        "PERSONALITY", "INCLUDES", "LONG_TERM_PATTERNS_OF_THOUGHT_FEELING_AND_BEHAVIOUR",
        "Personality includes relatively enduring patterns of thought, feeling, and behaviour.",
        "Introductory personality psychology; a broad construct, not a diagnosis.",
        ("openstax-personality", "apa-personality"), context="PSYCHOLOGY:PERSONALITY"),
    _entry("personality-002", "psychology", "personality", "EMPIRICAL_SUMMARY",
        "PERSONALITY", "INFLUENCED_BY", "HEREDITARY_AND_CONSTITUTIONAL_TENDENCIES",
        "Personality is influenced by hereditary and constitutional tendencies.",
        "General account of factors shaping personality; not a claim of genetic determinism.",
        ("apa-personality",), context="PSYCHOLOGY:PERSONALITY"),
    _entry("personality-003", "psychology", "personality", "EMPIRICAL_SUMMARY",
        "PERSONALITY", "INFLUENCED_BY", "CULTURALLY_CONDITIONED_VALUES_AND_ROLES",
        "Culturally conditioned values and roles are among the influences on personality.",
        "General account; cultural effects vary across people and contexts.",
        ("apa-personality",), context="PSYCHOLOGY:PERSONALITY"),
    _entry("personality-004", "psychology", "personality", "EMPIRICAL_SUMMARY",
        "PERSONALITY", "INFLUENCED_BY", "CRITICAL_EXPERIENCES_AND_RELATIONSHIPS",
        "Critical experiences and relationships are among the influences on personality.",
        "General account; does not imply that one experience determines a person.",
        ("apa-personality",), context="PSYCHOLOGY:PERSONALITY"),
    _entry("personality-005", "psychology", "personality", "THEORETICAL_MODEL",
        "FIVE_FACTOR_MODEL", "CONTAINS_DIMENSION", "OPENNESS_TO_EXPERIENCE",
        "The Five Factor Model includes openness to experience as one dimension.",
        "A prominent trait model; dimensions describe continua rather than fixed types.",
        ("openstax-traits",), context="PSYCHOLOGY:PERSONALITY"),
    _entry("personality-006", "psychology", "personality", "THEORETICAL_MODEL",
        "FIVE_FACTOR_MODEL", "CONTAINS_DIMENSION", "CONSCIENTIOUSNESS",
        "The Five Factor Model includes conscientiousness as one dimension.",
        "A prominent trait model; dimensions describe continua rather than fixed types.",
        ("openstax-traits",), context="PSYCHOLOGY:PERSONALITY"),
    _entry("personality-007", "psychology", "personality", "THEORETICAL_MODEL",
        "FIVE_FACTOR_MODEL", "CONTAINS_DIMENSION", "EXTRAVERSION",
        "The Five Factor Model includes extraversion as one dimension.",
        "A prominent trait model; dimensions describe continua rather than fixed types.",
        ("openstax-traits",), context="PSYCHOLOGY:PERSONALITY"),
    _entry("personality-008", "psychology", "personality", "THEORETICAL_MODEL",
        "FIVE_FACTOR_MODEL", "CONTAINS_DIMENSION", "AGREEABLENESS",
        "The Five Factor Model includes agreeableness as one dimension.",
        "A prominent trait model; dimensions describe continua rather than fixed types.",
        ("openstax-traits",), context="PSYCHOLOGY:PERSONALITY"),
    _entry("personality-009", "psychology", "personality", "THEORETICAL_MODEL",
        "FIVE_FACTOR_MODEL", "CONTAINS_DIMENSION", "NEUROTICISM",
        "The Five Factor Model includes neuroticism as one dimension.",
        "A prominent trait model; dimensions describe continua rather than fixed types.",
        ("openstax-traits",), context="PSYCHOLOGY:PERSONALITY"),
    _entry("personality-010", "psychology", "personality", "THEORETICAL_MODEL",
        "FIVE_FACTOR_TRAITS", "ARE_MEASURED_ON", "CONTINUA",
        "Five Factor personality dimensions are represented as continua rather than binary categories.",
        "Trait scores vary by degree; they do not sort all people into rigid types.",
        ("openstax-traits",), context="PSYCHOLOGY:PERSONALITY"),
    _entry("personality-011", "psychology", "personality", "THEORETICAL_MODEL",
        "SOCIAL_COGNITIVE_APPROACH", "TREATS_PERSONALITY_AS_INFLUENCED_BY",
        "COGNITION_BEHAVIOUR_AND_CONTEXT",
        "The social-cognitive approach treats cognition, behaviour, and context as interacting influences on personality.",
        "One theoretical approach; not presented as the only personality theory.",
        ("openstax-learning-personality",), context="PSYCHOLOGY:PERSONALITY"),

    # Motivation and emotion.
    _entry("motivation-001", "psychology", "motivation", "DEFINITION",
        "MOTIVATION", "DIRECTS_BEHAVIOUR_TOWARD", "GOALS",
        "Motivation describes wants or needs that direct behaviour toward goals.",
        "Introductory psychology definition; multiple theories explain motivation.",
        ("openstax-motivation",), context="PSYCHOLOGY:MOTIVATION"),
    _entry("motivation-002", "psychology", "motivation", "THEORETICAL_MODEL",
        "INTRINSIC_MOTIVATION", "ARISES_FROM", "INTERNAL_SATISFACTION",
        "Intrinsic motivation involves doing an activity for the satisfaction it provides.",
        "General distinction between intrinsic and extrinsic motivation.",
        ("openstax-motivation",), context="PSYCHOLOGY:MOTIVATION"),
    _entry("motivation-003", "psychology", "motivation", "THEORETICAL_MODEL",
        "EXTRINSIC_MOTIVATION", "AIMS_AT", "EXTERNAL_REWARD_OR_OUTCOME",
        "Extrinsic motivation involves doing an activity to obtain an external outcome.",
        "General distinction; real behaviour can involve mixed motives.",
        ("openstax-motivation",), context="PSYCHOLOGY:MOTIVATION"),
    _entry("motivation-004", "psychology", "motivation", "THEORETICAL_MODEL",
        "SELF_EFFICACY", "INFLUENCES", "GOAL_PURSUIT",
        "Beliefs about one's capabilities can influence how one approaches challenges and pursues goals.",
        "Social-cognitive concept; self-efficacy is situation- and task-specific.",
        ("openstax-learning-personality",), context="PSYCHOLOGY:MOTIVATION"),
    _entry("emotion-001", "psychology", "emotion", "THEORETICAL_MODEL",
        "EMOTIONAL_EXPERIENCE", "INCLUDES_COMPONENT", "PHYSIOLOGICAL_AROUSAL",
        "Many accounts describe physiological arousal as one component of emotional experience.",
        "Introductory model summary; emotion theories differ about component ordering and causation.",
        ("openstax-emotion",), context="PSYCHOLOGY:EMOTION"),
    _entry("emotion-002", "psychology", "emotion", "THEORETICAL_MODEL",
        "EMOTIONAL_EXPERIENCE", "INCLUDES_COMPONENT", "PSYCHOLOGICAL_APPRAISAL",
        "Many accounts describe psychological appraisal as one component of emotional experience.",
        "Introductory model summary; appraisal theories are not the only theories of emotion.",
        ("openstax-emotion",), context="PSYCHOLOGY:EMOTION"),
    _entry("emotion-003", "psychology", "emotion", "THEORETICAL_MODEL",
        "EMOTIONAL_EXPERIENCE", "INCLUDES_COMPONENT", "SUBJECTIVE_EXPERIENCE",
        "Subjective experience is one component in common accounts of emotion.",
        "Introductory model summary; emotion theories differ in how components interact.",
        ("openstax-emotion",), context="PSYCHOLOGY:EMOTION"),
    _entry("emotion-004", "psychology", "emotion", "EMPIRICAL_SUMMARY",
        "EMOTIONAL_EXPERIENCE", "CAN_BE_INFLUENCED_BY", "CULTURAL_BACKGROUND",
        "A person's experiences, background, and culture can influence emotional experience.",
        "Does not imply that all members of a culture experience an emotion identically.",
        ("openstax-emotion",), context="PSYCHOLOGY:EMOTION"),

    # Social psychology and relationships.
    _entry("social-001", "psychology", "social-behaviour", "DEFINITION",
        "SOCIAL_PSYCHOLOGY", "STUDIES", "HOW_PEOPLE_INFLUENCE_ONE_ANOTHER",
        "Social psychology studies how people affect one another's thoughts, feelings, and behaviour.",
        "Introductory definition of a broad research field.",
        ("openstax-social",), context="PSYCHOLOGY:SOCIAL"),
    _entry("social-002", "psychology", "social-behaviour", "EMPIRICAL_SUMMARY",
        "SOCIAL_SITUATIONS", "INFLUENCE", "THOUGHTS_FEELINGS_AND_BEHAVIOUR",
        "Social situations can influence people's thoughts, feelings, and behaviour.",
        "A general finding; it does not imply that situations determine every action.",
        ("openstax-social",), context="PSYCHOLOGY:SOCIAL"),
    _entry("social-003", "psychology", "social-behaviour", "THEORETICAL_MODEL",
        "HUMAN_BEHAVIOUR", "CAN_BE_INFLUENCED_BY", "INTERNAL_AND_EXTERNAL_FACTORS",
        "Human behaviour can be influenced by both personal factors and external situations.",
        "A broad explanatory principle; the relative contribution varies by case.",
        ("openstax-social",), context="PSYCHOLOGY:SOCIAL"),
    _entry("social-004", "psychology", "conformity", "THEORETICAL_MODEL",
        "NORMATIVE_SOCIAL_INFLUENCE", "MOTIVATES_CONFORMITY_FOR", "ACCEPTANCE",
        "Normative social influence can motivate conformity through a desire for acceptance.",
        "One commonly distinguished mechanism of social influence.",
        ("openstax-conformity",), context="PSYCHOLOGY:SOCIAL"),
    _entry("social-005", "psychology", "conformity", "THEORETICAL_MODEL",
        "INFORMATIONAL_SOCIAL_INFLUENCE", "MOTIVATES_CONFORMITY_FOR", "ACCURACY",
        "Informational social influence can motivate conformity through a desire for accurate information.",
        "One commonly distinguished mechanism of social influence.",
        ("openstax-conformity",), context="PSYCHOLOGY:SOCIAL"),
    _entry("social-006", "psychology", "group-behaviour", "THEORETICAL_MODEL",
        "GROUPTHINK", "PRIORITIZES", "GROUP_COHESION_OVER_CRITICAL_EVALUATION",
        "Groupthink describes a tendency to prioritize group cohesion over critical evaluation.",
        "A social-psychological concept; it is not a claim that every cohesive group reasons poorly.",
        ("openstax-conformity",), context="PSYCHOLOGY:SOCIAL"),
    _entry("social-007", "psychology", "prosocial-behaviour", "THEORETICAL_MODEL",
        "ALTRUISM", "INVOLVES", "HELPING_OTHER_PEOPLE",
        "Altruism is discussed as a form of helping behaviour directed toward others.",
        "Introductory account; theories differ about whether and when helping is genuinely selfless.",
        ("openstax-prosocial",), context="PSYCHOLOGY:SOCIAL"),
    _entry("relationship-001", "psychology", "relationships", "EMPIRICAL_SUMMARY",
        "INTERPERSONAL_RELATIONSHIPS", "CAN_INVOLVE", "RECIPROCITY",
        "Reciprocity is one feature discussed in research on forming and maintaining relationships.",
        "A general pattern, not a universal rule for every relationship.",
        ("openstax-prosocial",), context="PSYCHOLOGY:RELATIONSHIPS"),
    _entry("relationship-002", "psychology", "relationships", "THEORETICAL_MODEL",
        "TRIANGULAR_THEORY_OF_LOVE", "CONTAINS_COMPONENT", "INTIMACY",
        "The triangular theory of love identifies intimacy as one of its three components.",
        "A theoretical model, not a universal definition of love.",
        ("openstax-prosocial",), context="PSYCHOLOGY:RELATIONSHIPS"),
    _entry("relationship-003", "psychology", "relationships", "THEORETICAL_MODEL",
        "TRIANGULAR_THEORY_OF_LOVE", "CONTAINS_COMPONENT", "PASSION",
        "The triangular theory of love identifies passion as one of its three components.",
        "A theoretical model, not a universal definition of love.",
        ("openstax-prosocial",), context="PSYCHOLOGY:RELATIONSHIPS"),
    _entry("relationship-004", "psychology", "relationships", "THEORETICAL_MODEL",
        "TRIANGULAR_THEORY_OF_LOVE", "CONTAINS_COMPONENT", "COMMITMENT",
        "The triangular theory of love identifies commitment as one of its three components.",
        "A theoretical model, not a universal definition of love.",
        ("openstax-prosocial",), context="PSYCHOLOGY:RELATIONSHIPS"),
    _entry("development-001", "psychology", "development", "DEFINITION",
        "LIFESPAN_DEVELOPMENT", "COVERS", "CHANGE_AND_CONTINUITY_ACROSS_LIFE",
        "Lifespan development studies how people change and remain the same across life.",
        "Introductory developmental psychology; development includes continuity as well as change.",
        ("openstax-development",), context="PSYCHOLOGY:DEVELOPMENT"),

    # Moral frameworks are described, not asserted as universally correct.
    _entry("ethics-001", "ethics", "normative-theory", "NORMATIVE_FRAMEWORK",
        "CONSEQUENTIALISM", "EVALUATES_CHOICES_BY", "CONSEQUENCES",
        "Consequentialist theories assess choices by the states of affairs or consequences they produce.",
        "Description of a family of normative theories; not an endorsement that consequences are the only moral criterion.",
        ("sep-deontology", "sep-moral-theory"), context="ETHICS:CONSEQUENTIALISM"),
    _entry("ethics-002", "ethics", "normative-theory", "NORMATIVE_FRAMEWORK",
        "DEONTOLOGY", "EVALUATES_CHOICES_BY", "DUTIES_AND_MORAL_NORMS",
        "Deontological theories assess choices by duties or moral norms rather than consequences alone.",
        "Description of a family of normative theories; variants differ in their principles.",
        ("sep-deontology",), context="ETHICS:DEONTOLOGY"),
    _entry("ethics-003", "ethics", "normative-theory", "NORMATIVE_FRAMEWORK",
        "VIRTUE_ETHICS", "EMPHASIZES", "VIRTUE_AND_MORAL_CHARACTER",
        "Virtue ethics gives central importance to virtues and moral character.",
        "Description of a family of normative theories; variants differ in their accounts of virtue.",
        ("sep-virtue", "sep-moral-theory"), context="ETHICS:VIRTUE_ETHICS"),
    _entry("ethics-004", "ethics", "normative-theory", "NORMATIVE_FRAMEWORK",
        "VIRTUE_ETHICS", "TREATS", "PRACTICAL_WISDOM_AS_CENTRAL",
        "Practical wisdom is a central concept in many accounts of virtue ethics.",
        "A theoretical feature; specific accounts explain practical wisdom differently.",
        ("sep-virtue",), context="ETHICS:VIRTUE_ETHICS"),
    _entry("ethics-005", "ethics", "virtue", "DEFINITION",
        "VIRTUE", "IS_A", "DISPOSITION_OF_CHARACTER",
        "Virtue ethics commonly treats a virtue as a deeply rooted disposition of character.",
        "Philosophical account of virtue; not a personality diagnosis.",
        ("sep-virtue",), context="ETHICS:VIRTUE_ETHICS"),
    _entry("ethics-006", "ethics", "virtue", "EMPIRICAL_SUMMARY",
        "VIRTUE_ATTRIBUTION", "REQUIRES_MORE_THAN", "ONE_OBSERVED_ACTION",
        "A person's virtue should not be inferred from one observed action without understanding their reasons and broader disposition.",
        "Philosophical caution about character attribution; not a validated psychological test.",
        ("sep-virtue",), context="ETHICS:VIRTUE_ETHICS"),
    _entry("ethics-007", "ethics", "metaethics", "METAETHICAL_POSITION",
        "MORAL_RELATIVISM", "CLAIMS_MORAL_JUSTIFICATION_RELATIVE_TO",
        "PERSONAL_OR_GROUP_STANDARDS",
        "Moral relativism includes views on which moral truth or justification depends on a person's or group's standards.",
        "A contested metaethical position; this entry records the view rather than endorsing it.",
        ("sep-relativism",), context="ETHICS:METAETHICS"),
    _entry("ethics-008", "ethics", "metaethics", "METAETHICAL_POSITION",
        "DESCRIPTIVE_MORAL_DIVERSITY", "DOES_NOT_BY_ITSELF_ESTABLISH",
        "METAETHICAL_MORAL_RELATIVISM",
        "The existence of moral diversity does not by itself establish a metaethical form of moral relativism.",
        "A distinction in metaethics; philosophers disagree about the arguments connecting diversity and relativism.",
        ("sep-relativism",), context="ETHICS:METAETHICS"),
    _entry("ethics-009", "ethics", "metaethics", "METAETHICAL_POSITION",
        "MORAL_RELATIVISM", "DOES_NOT_BY_ITSELF_ENTAIL", "TOLERANCE",
        "Moral relativism by itself does not establish that tolerance is morally required.",
        "A philosophical distinction between a metaethical thesis and a normative conclusion.",
        ("sep-relativism",), context="ETHICS:METAETHICS"),
    _entry("ethics-010", "ethics", "moral-emotions", "DEFINITION",
        "MORAL_EMOTIONS", "INCLUDE", "GRATITUDE",
        "Gratitude is discussed as a positive moral emotion.",
        "Illustrative category from moral phenomenology, not an exhaustive taxonomy.",
        ("sep-moral-phenomenology",), context="ETHICS:MORAL_PSYCHOLOGY"),
    _entry("ethics-011", "ethics", "moral-emotions", "DEFINITION",
        "MORAL_EMOTIONS", "INCLUDE", "RESPECT",
        "Respect is discussed as a positive moral emotion.",
        "Illustrative category from moral phenomenology, not an exhaustive taxonomy.",
        ("sep-moral-phenomenology",), context="ETHICS:MORAL_PSYCHOLOGY"),
    _entry("ethics-012", "ethics", "moral-emotions", "DEFINITION",
        "MORAL_EMOTIONS", "INCLUDE", "ADMIRATION",
        "Admiration is discussed as a positive moral emotion.",
        "Illustrative category from moral phenomenology, not an exhaustive taxonomy.",
        ("sep-moral-phenomenology",), context="ETHICS:MORAL_PSYCHOLOGY"),
    _entry("ethics-013", "ethics", "moral-emotions", "DEFINITION",
        "MORAL_EMOTIONS", "INCLUDE", "SHAME",
        "Shame is discussed as a negative moral emotion.",
        "Illustrative category from moral phenomenology, not an exhaustive taxonomy.",
        ("sep-moral-phenomenology",), context="ETHICS:MORAL_PSYCHOLOGY"),
    _entry("ethics-014", "ethics", "moral-emotions", "DEFINITION",
        "MORAL_EMOTIONS", "INCLUDE", "GUILT",
        "Guilt is discussed as a negative moral emotion.",
        "Illustrative category from moral phenomenology, not an exhaustive taxonomy.",
        ("sep-moral-phenomenology",), context="ETHICS:MORAL_PSYCHOLOGY"),
    _entry("ethics-015", "ethics", "moral-emotions", "DEFINITION",
        "MORAL_EMOTIONS", "INCLUDE", "INDIGNATION",
        "Indignation is discussed as a negative moral emotion.",
        "Illustrative category from moral phenomenology, not an exhaustive taxonomy.",
        ("sep-moral-phenomenology",), context="ETHICS:MORAL_PSYCHOLOGY"),
)


def human_knowledge_sources() -> tuple[HumanKnowledgeSource, ...]:
    return _SOURCES


def human_knowledge_v1() -> tuple[HumanKnowledgeEntry, ...]:
    return _ENTRIES


def _validate_cbit_tuple(value: CBitInput) -> None:
    serialized = f"({value.subject} {value.predicate} {value.object})"
    parsed = parse_cbit_tuple(serialized)
    if (
        parsed.subject != value.subject
        or parsed.predicate != value.predicate
        or parsed.object != value.object
    ):
        raise ValueError(f"CBit parser round-trip mismatch for {serialized}")


def validate_human_knowledge(
    entries: Iterable[HumanKnowledgeEntry] | None = None,
    sources: Iterable[HumanKnowledgeSource] | None = None,
) -> tuple[str, ...]:
    selected_entries = tuple(human_knowledge_v1() if entries is None else entries)
    selected_sources = tuple(human_knowledge_sources() if sources is None else sources)
    errors: list[str] = []
    invalid_sources = tuple(
        item for item in selected_sources
        if not isinstance(item, HumanKnowledgeSource)
    )
    invalid_entries = tuple(
        item for item in selected_entries
        if not isinstance(item, HumanKnowledgeEntry)
    )
    if invalid_sources:
        errors.append("all sources must be HumanKnowledgeSource records")
    if invalid_entries:
        errors.append("all entries must be HumanKnowledgeEntry records")
    valid_sources = tuple(
        item for item in selected_sources
        if isinstance(item, HumanKnowledgeSource)
    )
    valid_entries = tuple(
        item for item in selected_entries
        if isinstance(item, HumanKnowledgeEntry)
    )
    source_ids = [item.id for item in valid_sources]
    if len(source_ids) != len(set(source_ids)):
        errors.append("duplicate source IDs")
    source_urls = [item.url for item in valid_sources]
    if len(source_urls) != len(set(source_urls)):
        errors.append("duplicate source URLs")
    entry_ids = [item.id for item in valid_entries]
    if len(entry_ids) != len(set(entry_ids)):
        errors.append("duplicate entry IDs")
    known_sources = set(source_ids)
    for item in valid_entries:
        missing = set(item.source_ids) - known_sources
        if missing:
            errors.append(f"{item.id}: unknown source IDs {sorted(missing)}")
        try:
            _validate_cbit_tuple(item.cbit)
        except (TypeError, ValueError) as error:
            errors.append(f"{item.id}: invalid CBit: {error}")
    return tuple(errors)


def _get_or_create_source(core, source: HumanKnowledgeSource):
    display_name = f"{source.publisher} — {source.publication}"
    existing = next(
        (
            item for item in core.evidence_sources()
            if item.display_name == display_name
            and item.kind is EvidenceSourceKind.PUBLICATION
        ),
        None,
    )
    if existing is not None:
        return existing, False
    created = core.create_evidence_source(
        display_name,
        kind=EvidenceSourceKind.PUBLICATION,
        verification=IdentityVerification.UNKNOWN,
    )
    return created, True


def _get_or_create_origin(core, source: HumanKnowledgeSource):
    description = f"{source.title} | {source.locator} | {source.url}"
    existing = next(
        (
            item for item in core.evidence_origins()
            if item.description == description
            and item.kind is EvidenceOriginKind.DOCUMENT
        ),
        None,
    )
    if existing is not None:
        return existing, False
    created = core.create_evidence_origin(
        description, kind=EvidenceOriginKind.DOCUMENT
    )
    return created, True


def _ensure_provenance_relation(
    core,
    evidence_id: str,
    object_type: ProvenanceEntityType,
    object_id: str,
    basis: str,
) -> bool:
    existing = next(
        (
            item for item in core.provenance_relations()
            if item.subject_type is ProvenanceEntityType.EVIDENCE
            and item.subject_id == str(evidence_id)
            and item.relation is ProvenanceRelationKind.DERIVED_FROM
            and item.object_type is object_type
            and item.object_id == str(object_id)
        ),
        None,
    )
    if existing is not None:
        return False
    core.create_provenance_relation(
        ProvenanceEntityType.EVIDENCE,
        str(evidence_id),
        ProvenanceRelationKind.DERIVED_FROM,
        object_type,
        str(object_id),
        basis=basis,
        recorded_by=HUMAN_KNOWLEDGE_RECORDED_BY,
    )
    return True


def load_human_knowledge(
    interface,
    *,
    entries: Iterable[HumanKnowledgeEntry] | None = None,
    sources: Iterable[HumanKnowledgeSource] | None = None,
) -> HumanKnowledgeLoadReport:
    """Import CBit claims as documentary evidence with claim-level provenance."""
    selected_entries = tuple(human_knowledge_v1() if entries is None else entries)
    selected_sources = tuple(human_knowledge_sources() if sources is None else sources)
    errors = validate_human_knowledge(selected_entries, selected_sources)
    if errors:
        raise ValueError("invalid human knowledge catalog: " + "; ".join(errors))

    source_by_id = {item.id: item for item in selected_sources}
    core = interface.workspace.reasoner.core
    source_records = {}
    origin_records = {}
    new_sources = reused_sources = new_origins = reused_origins = 0
    for source in selected_sources:
        source_record, is_new_source = _get_or_create_source(core, source)
        origin_record, is_new_origin = _get_or_create_origin(core, source)
        source_records[source.id] = source_record
        origin_records[source.id] = origin_record
        new_sources += int(is_new_source)
        reused_sources += int(not is_new_source)
        new_origins += int(is_new_origin)
        reused_origins += int(not is_new_origin)

    proposition_ids: list[str] = []
    evidence_ids: list[str] = []
    new_evidence = reused_evidence = new_relations = 0
    for item in selected_entries:
        observed = interface.observe(item.cbit)
        proposition_id = str(observed.cbit.proposition.id)
        proposition_ids.append(proposition_id)
        content = (
            f"[{item.domain}/{item.topic}; kind={item.claim_kind}; "
            f"scope={item.scope_note}] {item.statement}"
        )
        for source_id in item.source_ids:
            source = source_by_id[source_id]
            source_record = source_records[source_id]
            origin_record = origin_records[source_id]
            existing = next(
                (
                    evidence for evidence in core.evidence_for(
                        observed.cbit.proposition.id
                    )
                    if evidence.source_id == source_record.id
                    and evidence.underlying_origin_id == origin_record.id
                    and evidence.stance is EvidenceStance.SUPPORTS
                    and evidence.origin is EvidenceOrigin.DOCUMENT
                    and evidence.content == content
                ),
                None,
            )
            evidence = existing or core.create_evidence(
                observed.cbit.proposition.id,
                EvidenceStance.SUPPORTS,
                source.url,
                float(item.confidence),
                content=content,
                origin=EvidenceOrigin.DOCUMENT,
                source_id=source_record.id,
                underlying_origin_id=origin_record.id,
            )
            if existing is None:
                new_evidence += 1
            else:
                reused_evidence += 1
            evidence_ids.append(str(evidence.id))
            new_relations += int(_ensure_provenance_relation(
                core,
                evidence.id,
                ProvenanceEntityType.SOURCE,
                source_record.id,
                f"Published by {source.publisher}; publication {source.publication}.",
            ))
            new_relations += int(_ensure_provenance_relation(
                core,
                evidence.id,
                ProvenanceEntityType.ORIGIN,
                origin_record.id,
                f"{source.title}; {source.locator}; {source.url}",
            ))

    return HumanKnowledgeLoadReport(
        knowledge_id=HUMAN_KNOWLEDGE_ID,
        total_entries=len(selected_entries),
        new_evidence=new_evidence,
        reused_evidence=reused_evidence,
        new_sources=new_sources,
        reused_sources=reused_sources,
        new_origins=new_origins,
        reused_origins=reused_origins,
        new_provenance_relations=new_relations,
        proposition_ids=tuple(proposition_ids),
        evidence_ids=tuple(evidence_ids),
        source_record_ids=tuple(dict.fromkeys(
            str(item.id) for item in source_records.values()
        )),
        origin_record_ids=tuple(dict.fromkeys(
            str(item.id) for item in origin_records.values()
        )),
        domain_counts=tuple(sorted(Counter(item.domain for item in selected_entries).items())),
    )
