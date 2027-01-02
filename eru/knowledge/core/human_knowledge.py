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
    "HISTORICAL_THEORY",
    "MEASUREMENT_DESCRIPTION",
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
        reuse_note = self.license_note.casefold()
        if not any(
            marker in reuse_note
            for marker in ("public domain", "cc by 4.0", "copyright as")
        ):
            raise ValueError(
                "source must document an explicit public-domain or permissive reuse basis"
            )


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


_PUBLIC_DOMAIN_US = (
    "Original work is public domain in the United States. The Project Gutenberg "
    "digital edition has its own distribution terms; the CBit entry is an "
    "original factual/theoretical summary, not copied source prose. Verify "
    "copyright status in other jurisdictions."
)
_IPIP_PUBLIC_DOMAIN = (
    "The International Personality Item Pool states that its items and scales "
    "are public domain and may be used for any purpose. This catalog does not "
    "copy questionnaire items."
)
_GOVERNMENT_REFERENCE = (
    "NIH Common Data Elements page identifies this instrument's copyright as "
    "No. Source metadata is recorded; no questionnaire items are copied."
)
_CMU_PUBLIC_DOMAIN = (
    "The Carnegie Mellon Common Cold Project page identifies the IPIP Big-Five "
    "Factor Markers as public domain. No questionnaire items are copied."
)
_H5P_CC_BY = (
    "Psychology - H5P Edition is licensed CC BY 4.0 except where otherwise "
    "noted. Attribute Rose M. Spielman, Kathryn Dumper, William Jenkins, "
    "Arlene Lacombe, Marilyn Lovett, and Marion Perlmutter. The CBit entries "
    "are original concise paraphrases of text sections; no images, activities, "
    "or third-party materials are copied."
)

_SOURCES = (
    _source(
        "ipip-home",
        "International Personality Item Pool / Oregon Research Institute",
        "International Personality Item Pool",
        "IPIP Site Overview",
        "https://ipip.ori.org/",
        "Site Overview: item pool, scales, and public-domain statement",
        _IPIP_PUBLIC_DOMAIN,
    ),
    _source(
        "nih-ipip-neo",
        "National Institutes of Health",
        "NIH Common Data Elements",
        "International Personality Item Pool NEO",
        "https://www.nih.gov/node/21486",
        "Instrument description: 120-item self-report questionnaire and Big Five dimensions",
        _GOVERNMENT_REFERENCE,
    ),
    _source(
        "cmu-ipip-big-five",
        "Carnegie Mellon University",
        "Common Cold Project",
        "IPIP Big-Five Factor Markers",
        "https://www.cmu.edu/common-cold-project/measures-by-study/psychological-and-social-constructs/personality-measures/big-five-personality-factors.html",
        "Purpose and copyright information for the Big-Five Factor Markers",
        _CMU_PUBLIC_DOMAIN,
    ),
    _source(
        "james-principles-v1",
        "William James / Project Gutenberg",
        "The Principles of Psychology, Volume 1",
        "The Principles of Psychology, Volume 1 (1890)",
        "https://www.gutenberg.org/ebooks/57628",
        "Chapter IV, Habit; Chapter X, The Consciousness of Self",
        _PUBLIC_DOMAIN_US,
    ),
    _source(
        "james-principles-v2",
        "William James / Project Gutenberg",
        "The Principles of Psychology, Volume 2",
        "The Principles of Psychology, Volume 2 (1890)",
        "https://www.gutenberg.org/ebooks/57634",
        "Chapters on emotion, instinct, and will",
        _PUBLIC_DOMAIN_US,
    ),
    _source(
        "darwin-emotion",
        "Charles Darwin / Project Gutenberg",
        "The Expression of the Emotions in Man and Animals",
        "The Expression of the Emotions in Man and Animals (1872)",
        "https://www.gutenberg.org/ebooks/1227",
        "Chapters on general principles and particular emotional expressions",
        _PUBLIC_DOMAIN_US,
    ),
    _source(
        "mill-utilitarianism",
        "John Stuart Mill / Project Gutenberg",
        "Utilitarianism",
        "Utilitarianism (1861)",
        "https://www.gutenberg.org/ebooks/11224",
        "Chapter II, What Utilitarianism Is",
        _PUBLIC_DOMAIN_US,
    ),
    _source(
        "kant-groundwork",
        "Immanuel Kant / Project Gutenberg",
        "Fundamental Principles of the Metaphysic of Morals",
        "Fundamental Principles of the Metaphysic of Morals (1785)",
        "https://www.gutenberg.org/ebooks/5682",
        "Sections I and II: duty, moral worth, and the categorical imperative",
        _PUBLIC_DOMAIN_US,
    ),
    _source(
        "aristotle-ethics",
        "Aristotle / Project Gutenberg",
        "The Nicomachean Ethics",
        "The Nicomachean Ethics",
        "https://www.gutenberg.org/ebooks/8438",
        "Books I, II, VI, and VIII–IX: happiness, virtue, practical wisdom, friendship",
        _PUBLIC_DOMAIN_US,
    ),
    _source(
        "h5p-psychology-license",
        "BCcampus Open Education",
        "Psychology - H5P Edition",
        "Psychology - H5P Edition: license and source information",
        "https://opentextbc.ca/h5ppsychology/",
        "Book information: CC BY 4.0 license, authors, and source edition",
        _H5P_CC_BY,
    ),
    _source(
        "h5p-personality",
        "BCcampus Open Education",
        "Psychology - H5P Edition",
        "58 What Is Personality?",
        "https://opentextbc.ca/h5ppsychology/chapter/what-is-personality/",
        "Section 58, definition and theoretical perspectives on personality",
        _H5P_CC_BY,
    ),
    _source(
        "h5p-traits",
        "BCcampus Open Education",
        "Psychology - H5P Edition",
        "64 Trait Theorists",
        "https://opentextbc.ca/h5ppsychology/chapter/trait-theorists/",
        "Section 64, Big Five dimensions and trait continua",
        _H5P_CC_BY,
    ),
    _source(
        "h5p-motivation",
        "BCcampus Open Education",
        "Psychology - H5P Edition",
        "53 Motivation",
        "https://opentextbc.ca/h5ppsychology/chapter/motivation/",
        "Section 53, motivation, intrinsic and extrinsic motivation, self-efficacy",
        _H5P_CC_BY,
    ),
    _source(
        "h5p-emotion",
        "BCcampus Open Education",
        "Psychology - H5P Edition",
        "56 Emotion",
        "https://opentextbc.ca/h5ppsychology/chapter/emotion/",
        "Section 56, emotion and mood, components and theories of emotion",
        _H5P_CC_BY,
    ),
    _source(
        "h5p-social",
        "BCcampus Open Education",
        "Psychology - H5P Edition",
        "68 What Is Social Psychology?",
        "https://opentextbc.ca/h5ppsychology/chapter/what-is-social-psychology/",
        "Section 68, situational and dispositional influences, attribution biases",
        _H5P_CC_BY,
    ),
    _source(
        "h5p-conformity",
        "BCcampus Open Education",
        "Psychology - H5P Edition",
        "71 Conformity, Compliance, and Obedience",
        "https://opentextbc.ca/h5ppsychology/chapter/conformity-compliance-and-obedience/",
        "Section 71, conformity, normative and informational influence, groupthink",
        _H5P_CC_BY,
    ),
    _source(
        "h5p-prosocial",
        "BCcampus Open Education",
        "Psychology - H5P Edition",
        "74 Prosocial Behavior",
        "https://opentextbc.ca/h5ppsychology/chapter/prosocial-behavior/",
        "Section 74, helping, altruism, relationships, attraction, triangular theory of love",
        _H5P_CC_BY,
    ),
    _source(
        "h5p-development",
        "BCcampus Open Education",
        "Psychology - H5P Edition",
        "48 What Is Lifespan Development?",
        "https://opentextbc.ca/h5ppsychology/chapter/what-is-lifespan-development/",
        "Section 48, lifespan process and physical, cognitive, psychosocial domains",
        _H5P_CC_BY,
    ),
)


_ENTRIES = (
    # Modern personality measurement: public-domain IPIP references.
    _entry("personality-001", "psychology", "personality-measurement", "MEASUREMENT_DESCRIPTION",
        "IPIP_NEO", "IS_A", "SELF_REPORT_PERSONALITY_INSTRUMENT",
        "The IPIP NEO is described as a self-report personality questionnaire.",
        "Describes one named measurement instrument, not all personality assessment.",
        ("nih-ipip-neo",), context="PSYCHOLOGY:PERSONALITY_MEASUREMENT"),
    _entry("personality-002", "psychology", "personality-measurement", "MEASUREMENT_DESCRIPTION",
        "IPIP_NEO", "ASSESSES", "FIVE_FACTOR_PERSONALITY_DIMENSIONS",
        "The IPIP NEO is designed to assess personality using the Five Factor Model.",
        "Instrument description; a measurement model, not a complete theory of personality.",
        ("nih-ipip-neo",), context="PSYCHOLOGY:PERSONALITY_MEASUREMENT"),
    _entry("personality-003", "psychology", "personality-measurement", "THEORETICAL_MODEL",
        "FIVE_FACTOR_MODEL", "CONTAINS_DIMENSION", "OPENNESS_TO_EXPERIENCE",
        "Openness to experience is one of the five dimensions measured by IPIP Big-Five markers.",
        "A trait dimension in a prominent model; not a fixed personality type.",
        ("cmu-ipip-big-five",), context="PSYCHOLOGY:PERSONALITY"),
    _entry("personality-004", "psychology", "personality-measurement", "THEORETICAL_MODEL",
        "FIVE_FACTOR_MODEL", "CONTAINS_DIMENSION", "AGREEABLENESS",
        "Agreeableness is one of the five dimensions measured by IPIP Big-Five markers.",
        "A trait dimension in a prominent model; not a fixed personality type.",
        ("cmu-ipip-big-five",), context="PSYCHOLOGY:PERSONALITY"),
    _entry("personality-005", "psychology", "personality-measurement", "THEORETICAL_MODEL",
        "FIVE_FACTOR_MODEL", "CONTAINS_DIMENSION", "CONSCIENTIOUSNESS",
        "Conscientiousness is one of the five dimensions measured by IPIP Big-Five markers.",
        "A trait dimension in a prominent model; not a fixed personality type.",
        ("cmu-ipip-big-five",), context="PSYCHOLOGY:PERSONALITY"),
    _entry("personality-006", "psychology", "personality-measurement", "THEORETICAL_MODEL",
        "FIVE_FACTOR_MODEL", "CONTAINS_DIMENSION", "NEUROTICISM",
        "Neuroticism is one of the five dimensions measured by IPIP Big-Five markers.",
        "A trait dimension in a prominent model; not a diagnosis or fixed personality type.",
        ("cmu-ipip-big-five", "nih-ipip-neo"), context="PSYCHOLOGY:PERSONALITY"),
    _entry("personality-007", "psychology", "personality-measurement", "THEORETICAL_MODEL",
        "FIVE_FACTOR_MODEL", "CONTAINS_DIMENSION", "EXTRAVERSION",
        "Extraversion is one of the five dimensions measured by IPIP Big-Five markers.",
        "A trait dimension in a prominent model; not a fixed personality type.",
        ("cmu-ipip-big-five",), context="PSYCHOLOGY:PERSONALITY"),
    _entry("personality-008", "psychology", "personality-measurement", "MEASUREMENT_DESCRIPTION",
        "IPIP_BIG_FIVE_MARKERS", "MEASURE", "STANDING_ALONG_FIVE_PERSONALITY_DIMENSIONS",
        "The IPIP Big-Five Factor Markers measure standing along five broad personality dimensions.",
        "Describes the purpose of this instrument; scores are measurements, not identities.",
        ("cmu-ipip-big-five",), context="PSYCHOLOGY:PERSONALITY_MEASUREMENT"),
    _entry("personality-009", "psychology", "personality-measurement", "MEASUREMENT_DESCRIPTION",
        "IPIP_ITEMS_AND_SCALES", "ARE", "PUBLIC_DOMAIN",
        "The IPIP site states that its items and scales are in the public domain.",
        "Licensing fact about the IPIP resource, not a psychological claim.",
        ("ipip-home",), context="KNOWLEDGE_PROVENANCE:LICENSING"),

    # Historical psychology: clearly attributed as theories, not current consensus.
    _entry("habit-001", "psychology", "habit", "HISTORICAL_THEORY",
        "WILLIAM_JAMES", "DESCRIBES_HABIT_AS", "A_MAJOR_PART_OF_CONDUCT",
        "William James argued that habits account for a substantial part of ordinary conduct.",
        "Historical psychological theory from 1890; not a modern quantitative estimate.",
        ("james-principles-v1",), context="PSYCHOLOGY:HISTORICAL_THEORY"),
    _entry("habit-002", "psychology", "habit", "HISTORICAL_THEORY",
        "HABIT", "CAN_MAKE", "BEHAVIOUR_MORE_AUTOMATIC",
        "James described repeated habits as becoming increasingly automatic.",
        "Historical account; modern habit research uses more precise operational definitions.",
        ("james-principles-v1",), context="PSYCHOLOGY:HABIT"),
    _entry("habit-003", "psychology", "habit", "HISTORICAL_THEORY",
        "WILLIAM_JAMES", "DISTINGUISHES", "INSTINCT_AND_ACQUIRED_HABIT",
        "James distinguishes innate tendencies from habits shaped through experience.",
        "Historical conceptual distinction; modern behavioural science uses more nuanced models.",
        ("james-principles-v1", "james-principles-v2"), context="PSYCHOLOGY:HISTORICAL_THEORY"),
    _entry("habit-004", "psychology", "habit", "HISTORICAL_THEORY",
        "WILLIAM_JAMES", "TREATS_HABIT_AS", "A_MECHANISM_OF_BEHAVIOURAL_STABILITY",
        "James treats habit as one mechanism through which behaviour becomes stable.",
        "Historical theory, not a claim that all stable behaviour is habitual.",
        ("james-principles-v1",), context="PSYCHOLOGY:HABIT"),
    _entry("will-001", "psychology", "will", "HISTORICAL_THEORY",
        "WILLIAM_JAMES", "DESCRIBES_WILL_AS", "CAPACITY_FOR_ACTIVE_CONDUCT",
        "James describes will broadly as a capacity involved in impulsive and active conduct.",
        "Historical terminology; contemporary psychology divides this topic into more specific constructs.",
        ("james-principles-v2",), context="PSYCHOLOGY:HISTORICAL_THEORY"),
    _entry("will-002", "psychology", "will", "HISTORICAL_THEORY",
        "DELIBERATE_WILL", "INVOLVES", "IDEA_AND_DECISION",
        "James describes deliberate acts of will as involving an idea of the action and a deliberate decision.",
        "Historical theory of volition, not a complete modern account of decision-making.",
        ("james-principles-v2",), context="PSYCHOLOGY:WILL"),
    _entry("will-003", "psychology", "will", "HISTORICAL_THEORY",
        "WILL_ACT", "MAY_BE_ACCOMPANIED_BY", "FEELING_OF_EFFORT",
        "James notes that deliberate acts of will may be accompanied by a feeling of effort.",
        "Historical phenomenological description; experiences differ between people and situations.",
        ("james-principles-v2",), context="PSYCHOLOGY:WILL"),

    # Emotion and expression: historical hypotheses explicitly attributed.
    _entry("emotion-001", "psychology", "emotion", "HISTORICAL_THEORY",
        "JAMES_LANGE_THEORY", "LINKS_EMOTION_TO", "BODILY_CHANGES",
        "The James-Lange theory links emotional experience to the perception of bodily changes.",
        "Historical theory; not presented as the settled or sole explanation of emotion.",
        ("james-principles-v2",), context="PSYCHOLOGY:HISTORICAL_THEORY"),
    _entry("emotion-002", "psychology", "emotion", "HISTORICAL_THEORY",
        "WILLIAM_JAMES", "DISTINGUISHES_EMOTION_FROM", "INSTINCTIVE_ACTION_TENDENCY",
        "James distinguishes emotion as a tendency to feel from instinct as a tendency to act.",
        "Historical conceptual distinction; modern theories use different taxonomies.",
        ("james-principles-v2",), context="PSYCHOLOGY:HISTORICAL_THEORY"),
    _entry("emotion-003", "psychology", "emotion", "HISTORICAL_THEORY",
        "CHARLES_DARWIN", "STUDIED", "EMOTIONAL_EXPRESSIONS_IN_HUMANS_AND_ANIMALS",
        "Darwin compared emotional expressions in humans and other animals.",
        "Historical comparative study from 1872; its methods and interpretations require modern reassessment.",
        ("darwin-emotion",), context="PSYCHOLOGY:HISTORICAL_THEORY"),
    _entry("emotion-004", "psychology", "emotion", "HISTORICAL_THEORY",
        "CHARLES_DARWIN", "PROPOSED", "EVOLUTIONARY_CONTINUITY_IN_EMOTIONAL_EXPRESSION",
        "Darwin proposed evolutionary continuity between some emotional expressions in humans and other animals.",
        "Historical evolutionary hypothesis, not a claim that every expression is universal.",
        ("darwin-emotion",), context="PSYCHOLOGY:HISTORICAL_THEORY"),
    _entry("emotion-005", "psychology", "emotion", "HISTORICAL_THEORY",
        "CHARLES_DARWIN", "ARGUED_THAT", "SOME_EMOTIONAL_EXPRESSIONS_HAVE_COMMON_PATTERNS",
        "Darwin argued that some emotional expressions show common patterns across human groups.",
        "Historical claim; cross-cultural universality requires evaluation against later research.",
        ("darwin-emotion",), context="PSYCHOLOGY:HISTORICAL_THEORY"),

    # Modern introductory psychology from a CC BY 4.0 open textbook.
    _entry("personality-010", "psychology", "personality", "DEFINITION",
        "PERSONALITY", "INCLUDES", "LONG_STANDING_TRAITS_AND_PATTERNS_OF_THOUGHT_FEELING_AND_BEHAVIOUR",
        "Personality includes enduring patterns that influence how individuals think, feel, and behave.",
        "Introductory definition; individual patterns vary and do not make behaviour perfectly predictable.",
        ("h5p-personality",), context="PSYCHOLOGY:PERSONALITY"),
    _entry("personality-011", "psychology", "personality", "THEORETICAL_MODEL",
        "PERSONALITY_TRAITS", "ARE_MEASURED_ON", "CONTINUA",
        "Trait approaches represent personality dimensions as degrees along continua rather than simple present-or-absent categories.",
        "Trait-model description; instruments and theories differ in their dimensions.",
        ("h5p-traits",), context="PSYCHOLOGY:PERSONALITY"),
    _entry("personality-012", "psychology", "personality", "THEORETICAL_MODEL",
        "PERSONALITY_PSYCHOLOGY", "INCLUDES_MULTIPLE_THEORETICAL_PERSPECTIVES",
        "TRAIT_LEARNING_HUMANISTIC_BIOLOGICAL_AND_CULTURAL",
        "Personality psychology includes several theoretical perspectives rather than one universally accepted explanatory model.",
        "Introductory map of theories; the list is not exhaustive.",
        ("h5p-personality",), context="PSYCHOLOGY:PERSONALITY"),
    _entry("personality-013", "psychology", "personality", "EMPIRICAL_SUMMARY",
        "BIG_FIVE_TRAITS", "ARE_RELATIVELY_STABLE_ACROSS", "THE_LIFESPAN",
        "The Big Five traits are described as relatively stable over the lifespan while still allowing gradual change.",
        "Relative stability does not mean immutability; average developmental patterns do not predict an individual.",
        ("h5p-traits",), context="PSYCHOLOGY:PERSONALITY"),
    _entry("motivation-001", "psychology", "motivation", "DEFINITION",
        "MOTIVATION", "DIRECTS_BEHAVIOUR_TOWARD", "A_GOAL",
        "Motivation describes wants or needs that direct behaviour toward a goal.",
        "Introductory definition; multiple theories explain why goals become motivating.",
        ("h5p-motivation",), context="PSYCHOLOGY:MOTIVATION"),
    _entry("motivation-002", "psychology", "motivation", "THEORETICAL_MODEL",
        "INTRINSIC_MOTIVATION", "ARISES_FROM", "INTERNAL_SATISFACTION",
        "Intrinsic motivation involves doing an activity for the satisfaction it provides.",
        "A general distinction; actual behaviour can involve several motives at once.",
        ("h5p-motivation",), context="PSYCHOLOGY:MOTIVATION"),
    _entry("motivation-003", "psychology", "motivation", "THEORETICAL_MODEL",
        "EXTRINSIC_MOTIVATION", "AIMS_AT", "EXTERNAL_REWARD_OR_OUTCOME",
        "Extrinsic motivation involves doing an activity to obtain an external outcome.",
        "A general distinction; actual behaviour can involve several motives at once.",
        ("h5p-motivation",), context="PSYCHOLOGY:MOTIVATION"),
    _entry("motivation-004", "psychology", "motivation", "THEORETICAL_MODEL",
        "SELF_EFFICACY", "CAN_INFLUENCE", "MOTIVATION_AND_GOAL_PURSUIT",
        "Beliefs about one's capabilities can influence motivation and approaches to challenges.",
        "Social-cognitive concept; self-efficacy is task- and situation-specific.",
        ("h5p-motivation",), context="PSYCHOLOGY:MOTIVATION"),
    _entry("emotion-006", "psychology", "emotion", "DEFINITION",
        "EMOTION", "IS_A", "SUBJECTIVE_AFFECTIVE_STATE",
        "Psychology describes an emotion as a subjective affective state, often occurring in response to an experience.",
        "Introductory definition; emotion and mood are distinguished in this source.",
        ("h5p-emotion",), context="PSYCHOLOGY:EMOTION"),
    _entry("emotion-007", "psychology", "emotion", "DEFINITION",
        "MOOD", "IS_A", "PROLONGED_LESS_INTENSE_AFFECTIVE_STATE",
        "A mood is described as a more prolonged and generally less intense affective state than an emotion.",
        "Introductory distinction; terminology varies across theories and research contexts.",
        ("h5p-emotion",), context="PSYCHOLOGY:EMOTION"),
    _entry("emotion-008", "psychology", "emotion", "THEORETICAL_MODEL",
        "EMOTIONAL_STATE", "INCLUDES_COMPONENT", "PHYSIOLOGICAL_AROUSAL",
        "Physiological arousal is one component in a common introductory model of emotion.",
        "Model summary; theories differ on how arousal relates to emotional experience.",
        ("h5p-emotion",), context="PSYCHOLOGY:EMOTION"),
    _entry("emotion-009", "psychology", "emotion", "THEORETICAL_MODEL",
        "EMOTIONAL_STATE", "INCLUDES_COMPONENT", "PSYCHOLOGICAL_APPRAISAL",
        "Psychological appraisal is one component in a common introductory model of emotion.",
        "Model summary; theories differ on how appraisal relates to emotional experience.",
        ("h5p-emotion",), context="PSYCHOLOGY:EMOTION"),
    _entry("emotion-010", "psychology", "emotion", "THEORETICAL_MODEL",
        "EMOTIONAL_STATE", "INCLUDES_COMPONENT", "SUBJECTIVE_EXPERIENCE",
        "Subjective experience is one component in a common introductory model of emotion.",
        "Model summary; theories differ on how subjective experience relates to other components.",
        ("h5p-emotion",), context="PSYCHOLOGY:EMOTION"),
    _entry("emotion-011", "psychology", "emotion", "EMPIRICAL_SUMMARY",
        "EMOTIONAL_APPRAISAL", "CAN_BE_INFLUENCED_BY", "EXPERIENCES_BACKGROUND_AND_CULTURE",
        "Experiences, background, and culture can influence how people appraise emotional situations.",
        "Does not imply that all members of a culture experience emotions identically.",
        ("h5p-emotion",), context="PSYCHOLOGY:EMOTION"),
    _entry("emotion-012", "psychology", "emotion", "THEORETICAL_MODEL",
        "CANNON_BARD_THEORY", "PROPOSES_EMOTION_AND_PHYSIOLOGICAL_AROUSAL_OCCUR", "SIMULTANEOUSLY",
        "The Cannon-Bard theory proposes that emotional experience and physiological arousal occur simultaneously.",
        "Historical theory presented alongside competing theories; not settled consensus.",
        ("h5p-emotion",), context="PSYCHOLOGY:EMOTION_THEORIES"),
    _entry("emotion-013", "psychology", "emotion", "THEORETICAL_MODEL",
        "SCHACHTER_SINGER_TWO_FACTOR_THEORY", "LINKS_EMOTION_TO", "PHYSIOLOGICAL_AROUSAL_AND_COGNITIVE_LABEL",
        "The Schachter-Singer theory explains emotion through physiological arousal interpreted using contextual information.",
        "Historical theory presented alongside competing theories; not settled consensus.",
        ("h5p-emotion",), context="PSYCHOLOGY:EMOTION_THEORIES"),
    _entry("social-001", "psychology", "social-psychology", "DEFINITION",
        "SOCIAL_PSYCHOLOGY", "STUDIES", "HOW_PEOPLE_AFFECT_ONE_ANOTHER",
        "Social psychology studies how people influence one another and how situations affect behaviour.",
        "Introductory definition of a broad research field.",
        ("h5p-social",), context="PSYCHOLOGY:SOCIAL"),
    _entry("social-002", "psychology", "social-psychology", "EMPIRICAL_SUMMARY",
        "SOCIAL_SITUATIONS", "CAN_INFLUENCE", "THOUGHTS_FEELINGS_AND_BEHAVIOUR",
        "Social situations can influence people's thoughts, feelings, and behaviour.",
        "A general finding; situations do not determine every individual action.",
        ("h5p-social",), context="PSYCHOLOGY:SOCIAL"),
    _entry("social-003", "psychology", "social-psychology", "THEORETICAL_MODEL",
        "HUMAN_BEHAVIOUR", "CAN_REFLECT_INTERACTION_BETWEEN", "PERSONAL_AND_SITUATIONAL_FACTORS",
        "Human behaviour can reflect interactions between personal characteristics and situational factors.",
        "An integrative perspective; the relative contribution varies by case.",
        ("h5p-social",), context="PSYCHOLOGY:SOCIAL"),
    _entry("social-004", "psychology", "social-cognition", "EMPIRICAL_SUMMARY",
        "FUNDAMENTAL_ATTRIBUTION_ERROR", "OVEREMPHASIZES", "DISPOSITIONAL_EXPLANATIONS_FOR_OTHERS_BEHAVIOUR",
        "The fundamental attribution error describes a tendency to overemphasize dispositional explanations for other people's behaviour.",
        "The strength of this tendency varies across contexts and cultures.",
        ("h5p-social",), context="PSYCHOLOGY:SOCIAL"),
    _entry("social-005", "psychology", "social-cognition", "EMPIRICAL_SUMMARY",
        "ACTOR_OBSERVER_BIAS", "DISTINGUISHES_ATTRIBUTIONS_FOR", "OWN_AND_OTHERS_BEHAVIOUR",
        "Actor-observer bias describes differences in how people explain their own behaviour and the behaviour of others.",
        "A documented attribution pattern; it is not universal in every situation.",
        ("h5p-social",), context="PSYCHOLOGY:SOCIAL"),
    _entry("social-006", "psychology", "social-cognition", "EMPIRICAL_SUMMARY",
        "SELF_SERVING_BIAS", "FAVOURS", "INTERNAL_ATTRIBUTIONS_FOR_SUCCESS",
        "Self-serving bias can favour internal explanations for success and external explanations for failure.",
        "A tendency described in attribution research, not a rule for every person or outcome.",
        ("h5p-social",), context="PSYCHOLOGY:SOCIAL"),
    _entry("social-007", "psychology", "conformity", "DEFINITION",
        "CONFORMITY", "IS_A_CHANGE_IN_BEHAVIOUR_TO_ALIGN_WITH", "A_GROUP",
        "Conformity is a change in behaviour toward alignment with a group's position or behaviour.",
        "Introductory definition; conformity can occur for different reasons.",
        ("h5p-conformity",), context="PSYCHOLOGY:SOCIAL"),
    _entry("social-008", "psychology", "conformity", "THEORETICAL_MODEL",
        "NORMATIVE_SOCIAL_INFLUENCE", "MOTIVATES_CONFORMITY_FOR", "ACCEPTANCE",
        "Normative social influence can motivate conformity through a desire for acceptance.",
        "One commonly distinguished mechanism of social influence.",
        ("h5p-conformity",), context="PSYCHOLOGY:SOCIAL"),
    _entry("social-009", "psychology", "conformity", "THEORETICAL_MODEL",
        "INFORMATIONAL_SOCIAL_INFLUENCE", "MOTIVATES_CONFORMITY_FOR", "ACCURACY",
        "Informational social influence can motivate conformity through a belief that the group has useful or correct information.",
        "One commonly distinguished mechanism; especially relevant in ambiguous situations.",
        ("h5p-conformity",), context="PSYCHOLOGY:SOCIAL"),
    _entry("social-010", "psychology", "group-behaviour", "THEORETICAL_MODEL",
        "GROUPTHINK", "INVOLVES", "ALIGNING_OPINIONS_WITH_PERCEIVED_GROUP_CONSENSUS",
        "Groupthink involves group members aligning opinions with a perceived group consensus, potentially suppressing dissent.",
        "A group-process concept; not every cohesive group exhibits groupthink.",
        ("h5p-conformity",), context="PSYCHOLOGY:SOCIAL"),
    _entry("social-011", "psychology", "conformity", "DEFINITION",
        "OBEDIENCE", "IS_A_CHANGE_IN_BEHAVIOUR_TO_COMPLY_WITH", "AN_AUTHORITY_DEMAND",
        "Obedience is a change in behaviour to comply with a demand from an authority figure.",
        "Introductory definition; it does not imply that all authority requests are obeyed.",
        ("h5p-conformity",), context="PSYCHOLOGY:SOCIAL"),
    _entry("social-012", "psychology", "prosocial-behaviour", "DEFINITION",
        "PROSOCIAL_BEHAVIOUR", "IS_INTENDED_TO", "HELP_OTHER_PEOPLE",
        "Prosocial behaviour is voluntary behaviour intended to help other people.",
        "Introductory definition; motives and consequences can differ between cases.",
        ("h5p-prosocial",), context="PSYCHOLOGY:SOCIAL"),
    _entry("social-013", "psychology", "prosocial-behaviour", "DEFINITION",
        "ALTRUISM", "INVOLVES", "HELPING_OTHERS_DESPITE_PERSONAL_COSTS",
        "Altruism is described as helping others even when the costs to the helper may outweigh personal benefits.",
        "Definition used in introductory social psychology; debates remain about motives and measurement.",
        ("h5p-prosocial",), context="PSYCHOLOGY:SOCIAL"),
    _entry("relationship-006", "psychology", "relationships", "THEORETICAL_MODEL",
        "TRIANGULAR_THEORY_OF_LOVE", "CONTAINS_COMPONENT", "INTIMACY",
        "The triangular theory of love identifies intimacy as one of its three components.",
        "A theoretical model, not a universal definition of love.",
        ("h5p-prosocial",), context="PSYCHOLOGY:RELATIONSHIPS"),
    _entry("relationship-007", "psychology", "relationships", "THEORETICAL_MODEL",
        "TRIANGULAR_THEORY_OF_LOVE", "CONTAINS_COMPONENT", "PASSION",
        "The triangular theory of love identifies passion as one of its three components.",
        "A theoretical model, not a universal definition of love.",
        ("h5p-prosocial",), context="PSYCHOLOGY:RELATIONSHIPS"),
    _entry("relationship-008", "psychology", "relationships", "THEORETICAL_MODEL",
        "TRIANGULAR_THEORY_OF_LOVE", "CONTAINS_COMPONENT", "COMMITMENT",
        "The triangular theory of love identifies commitment as one of its three components.",
        "A theoretical model, not a universal definition of love.",
        ("h5p-prosocial",), context="PSYCHOLOGY:RELATIONSHIPS"),
    _entry("relationship-009", "psychology", "relationships", "THEORETICAL_MODEL",
        "SOCIAL_EXCHANGE_THEORY", "ANALYSES_RELATIONSHIPS_THROUGH", "COSTS_AND_REWARDS",
        "Social exchange theory analyses relationships in terms of perceived costs and rewards.",
        "A theoretical perspective; it does not describe every relationship or motive.",
        ("h5p-prosocial",), context="PSYCHOLOGY:RELATIONSHIPS"),
    _entry("development-001", "psychology", "development", "DEFINITION",
        "LIFESPAN_DEVELOPMENT", "IS_A", "LIFELONG_PROCESS",
        "Lifespan development is studied as a process extending across the human life.",
        "Introductory developmental psychology; individual pathways and rates vary.",
        ("h5p-development",), context="PSYCHOLOGY:DEVELOPMENT"),
    _entry("development-002", "psychology", "development", "THEORETICAL_MODEL",
        "HUMAN_DEVELOPMENT", "INCLUDES_DOMAINS", "PHYSICAL_COGNITIVE_AND_PSYCHOSOCIAL",
        "Introductory developmental psychology distinguishes physical, cognitive, and psychosocial domains.",
        "A common organizing framework; the domains interact and are not independent.",
        ("h5p-development",), context="PSYCHOLOGY:DEVELOPMENT"),
    _entry("development-003", "psychology", "development", "THEORETICAL_MODEL",
        "HUMAN_DEVELOPMENT", "IS_INFLUENCED_BY_INTERACTION_BETWEEN", "BIOLOGY_AND_ENVIRONMENT",
        "Developmental psychology examines interactions between biological factors and environment.",
        "Nature and nurture are interacting influences, not mutually exclusive explanations.",
        ("h5p-development",), context="PSYCHOLOGY:DEVELOPMENT"),
    _entry("development-004", "psychology", "development", "CULTURAL_OBSERVATION",
        "SOCIAL_DEVELOPMENTAL_MILESTONES", "CAN_VARY_BY", "CULTURAL_CONTEXT",
        "Social milestones such as the timing of formal schooling can vary across cultures.",
        "A scope-specific cultural observation; do not generalize to biological milestones.",
        ("h5p-development",), context="PSYCHOLOGY:DEVELOPMENT"),

    # Aristotle on friendship and character.
    _entry("relationship-001", "philosophy", "friendship", "NORMATIVE_FRAMEWORK",
        "ARISTOTLE", "DISTINGUISHES_FRIENDSHIP_BASED_ON", "UTILITY",
        "Aristotle distinguishes friendships based on mutual usefulness.",
        "A classification in the Nicomachean Ethics, not a modern empirical taxonomy.",
        ("aristotle-ethics",), context="PHILOSOPHY:ARISTOTLE"),
    _entry("relationship-002", "philosophy", "friendship", "NORMATIVE_FRAMEWORK",
        "ARISTOTLE", "DISTINGUISHES_FRIENDSHIP_BASED_ON", "PLEASURE",
        "Aristotle distinguishes friendships based on pleasure.",
        "A classification in the Nicomachean Ethics, not a modern empirical taxonomy.",
        ("aristotle-ethics",), context="PHILOSOPHY:ARISTOTLE"),
    _entry("relationship-003", "philosophy", "friendship", "NORMATIVE_FRAMEWORK",
        "ARISTOTLE", "DISTINGUISHES_FRIENDSHIP_BASED_ON", "VIRTUE",
        "Aristotle distinguishes friendships based on mutual appreciation of virtue.",
        "A classification in the Nicomachean Ethics, not a modern empirical taxonomy.",
        ("aristotle-ethics",), context="PHILOSOPHY:ARISTOTLE"),
    _entry("relationship-004", "philosophy", "friendship", "NORMATIVE_FRAMEWORK",
        "FRIENDSHIP", "REQUIRES", "MUTUAL_GOODWILL",
        "Aristotle describes friendship as involving mutual goodwill between people.",
        "Aristotle's philosophical account; other theories define friendship differently.",
        ("aristotle-ethics",), context="PHILOSOPHY:ARISTOTLE"),
    _entry("relationship-005", "philosophy", "friendship", "NORMATIVE_FRAMEWORK",
        "VIRTUOUS_FRIENDSHIP", "INVOLVES", "WISHING_GOOD_FOR_THE_OTHER_FOR_THEIR_OWN_SAKE",
        "Aristotle describes virtuous friends as wishing good for one another for the other's own sake.",
        "Aristotle's normative account of the highest form of friendship.",
        ("aristotle-ethics",), context="PHILOSOPHY:ARISTOTLE"),

    # Moral frameworks: statements about what the philosophers argued, not universal truth.
    _entry("ethics-001", "ethics", "utilitarianism", "NORMATIVE_FRAMEWORK",
        "MILL_UTILITARIANISM", "EVALUATES_ACTIONS_BY", "THEIR_CONSEQUENCES_FOR_HAPPINESS",
        "Mill's utilitarianism evaluates actions by their tendency to promote happiness and reduce suffering.",
        "A statement of Mill's normative theory, not an endorsement that consequences are the only moral criterion.",
        ("mill-utilitarianism",), context="ETHICS:MILL_UTILITARIANISM"),
    _entry("ethics-002", "ethics", "utilitarianism", "NORMATIVE_FRAMEWORK",
        "MILL", "IDENTIFIES_HAPPINESS_WITH", "PLEASURE_AND_ABSENCE_OF_PAIN",
        "Mill identifies happiness with pleasure and the absence of pain.",
        "A central claim in Mill's formulation; other theories define well-being differently.",
        ("mill-utilitarianism",), context="ETHICS:MILL_UTILITARIANISM"),
    _entry("ethics-003", "ethics", "utilitarianism", "NORMATIVE_FRAMEWORK",
        "MILL", "DISTINGUISHES", "HIGHER_AND_LOWER_PLEASURES",
        "Mill distinguishes higher and lower forms of pleasure.",
        "Mill's account of quality of pleasure; not a neutral ranking of all human preferences.",
        ("mill-utilitarianism",), context="ETHICS:MILL_UTILITARIANISM"),
    _entry("ethics-004", "ethics", "deontology", "NORMATIVE_FRAMEWORK",
        "KANT", "LOCATES_MORAL_WORTH_IN", "ACTION_FROM_DUTY",
        "Kant locates moral worth in acting from duty rather than merely acting in accordance with inclination.",
        "A statement of Kant's moral philosophy, not an established universal moral law.",
        ("kant-groundwork",), context="ETHICS:KANTIAN_ETHICS"),
    _entry("ethics-005", "ethics", "deontology", "NORMATIVE_FRAMEWORK",
        "KANT", "FORMULATES", "CATEGORICAL_IMPERATIVE",
        "Kant formulates the categorical imperative as a central principle of moral reasoning.",
        "Kant's normative framework; interpretations and formulations differ across scholarship.",
        ("kant-groundwork",), context="ETHICS:KANTIAN_ETHICS"),
    _entry("ethics-006", "ethics", "deontology", "NORMATIVE_FRAMEWORK",
        "KANT_FORMULA_OF_HUMANITY", "REQUIRES_TREATING_HUMANITY_AS", "AN_END_IN_ITSELF",
        "Kant's humanity formulation requires treating humanity, in oneself and others, as an end and never merely as a means.",
        "A statement of Kant's normative principle, not an automatic answer to every moral dilemma.",
        ("kant-groundwork",), context="ETHICS:KANTIAN_ETHICS"),
    _entry("ethics-007", "ethics", "virtue-ethics", "NORMATIVE_FRAMEWORK",
        "ARISTOTLE", "IDENTIFIES_HUMAN_GOOD_WITH", "ACTIVITY_IN_ACCORDANCE_WITH_VIRTUE",
        "Aristotle identifies the human good with activity of the soul in accordance with virtue.",
        "Aristotle's account of eudaimonia; not a universally accepted definition of the good life.",
        ("aristotle-ethics",), context="ETHICS:ARISTOTELIAN_VIRTUE_ETHICS"),
    _entry("ethics-008", "ethics", "virtue-ethics", "NORMATIVE_FRAMEWORK",
        "ARISTOTLE", "DESCRIBES_MORAL_VIRTUE_AS_ACQUIRED_THROUGH", "HABITUATION",
        "Aristotle argues that moral virtues are developed through habituation.",
        "Aristotle's account of character formation; not a complete modern learning theory.",
        ("aristotle-ethics",), context="ETHICS:ARISTOTELIAN_VIRTUE_ETHICS"),
    _entry("ethics-009", "ethics", "virtue-ethics", "NORMATIVE_FRAMEWORK",
        "ARISTOTLE", "DESCRIBES_VIRTUE_AS", "A_MEAN_RELATIVE_TO_US",
        "Aristotle describes moral virtue as a mean relative to the person, determined by reason.",
        "Aristotle's doctrine of the mean; it is not a simple arithmetic midpoint.",
        ("aristotle-ethics",), context="ETHICS:ARISTOTELIAN_VIRTUE_ETHICS"),
    _entry("ethics-010", "ethics", "virtue-ethics", "NORMATIVE_FRAMEWORK",
        "ARISTOTLE", "CONNECTS_PRACTICAL_WISDOM_TO", "VIRTUOUS_ACTION",
        "Aristotle treats practical wisdom as important to acting virtuously.",
        "Aristotle's account in Book VI; other ethical theories use different accounts of practical reasoning.",
        ("aristotle-ethics",), context="ETHICS:ARISTOTELIAN_VIRTUE_ETHICS"),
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
    description = (
        f"{source.title} | {source.locator} | {source.url} | "
        f"reuse-and-attribution: {source.license_note}"
    )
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
