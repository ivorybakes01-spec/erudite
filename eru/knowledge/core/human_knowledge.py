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
    "METHODOLOGICAL_LIMIT",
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
            for marker in (
                "public domain", "cc by 4.0", "copyright as",
                "creative commons attribution (cc by)", "cc by 3.0",
            )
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
    _source(
        "h5p-learning-intro",
        "BCcampus Open Education",
        "Psychology - H5P Edition",
        "31 What Is Learning?",
        "https://opentextbc.ca/h5ppsychology/chapter/what-is-learning/",
        "Section 31, definition of learning and overview of learning forms",
        _H5P_CC_BY,
    ),
    _source(
        "h5p-classical-conditioning",
        "BCcampus Open Education",
        "Psychology - H5P Edition",
        "32 Classical Conditioning",
        "https://opentextbc.ca/h5ppsychology/chapter/classical-conditioning/",
        "Section 32, associations, acquisition, extinction, generalization, discrimination",
        _H5P_CC_BY,
    ),
    _source(
        "h5p-operant-conditioning",
        "BCcampus Open Education",
        "Psychology - H5P Edition",
        "33 Operant Conditioning",
        "https://opentextbc.ca/h5ppsychology/chapter/operant-conditioning/",
        "Section 33, reinforcement, punishment, and consequences",
        _H5P_CC_BY,
    ),
    _source(
        "h5p-observational-learning",
        "BCcampus Open Education",
        "Psychology - H5P Edition",
        "34 Observational Learning (Modeling)",
        "https://opentextbc.ca/h5ppsychology/chapter/observational-learning-modeling/",
        "Section 34, modeling and the observational learning process",
        _H5P_CC_BY,
    ),
    _source(
        "h5p-memory-functions",
        "BCcampus Open Education",
        "Psychology - H5P Edition",
        "43 How Memory Functions",
        "https://opentextbc.ca/h5ppsychology/chapter/how-memory-functions/",
        "Section 43, encoding, storage, retrieval, and memory systems",
        _H5P_CC_BY,
    ),
    _source(
        "h5p-memory-problems",
        "BCcampus Open Education",
        "Psychology - H5P Edition",
        "45 Problems with Memory",
        "https://opentextbc.ca/h5ppsychology/chapter/problems-with-memory/",
        "Section 45, memory reconstruction, suggestibility, and interference",
        _H5P_CC_BY,
    ),
    _source(
        "h5p-problem-solving",
        "BCcampus Open Education",
        "Psychology - H5P Edition",
        "38 Problem Solving",
        "https://opentextbc.ca/h5ppsychology/chapter/problem-solving/",
        "Section 38, algorithms, heuristics, problem-solving barriers, and biases",
        _H5P_CC_BY,
    ),
    _source(
        "h5p-intelligence",
        "BCcampus Open Education",
        "Psychology - H5P Edition",
        "39 What Are Intelligence and Creativity?",
        "https://opentextbc.ca/h5ppsychology/chapter/what-are-intelligence-and-creativity/",
        "Section 39, intelligence definitions and major theoretical perspectives",
        _H5P_CC_BY,
    ),
    _source(
        "h5p-stress",
        "BCcampus Open Education",
        "Psychology - H5P Edition",
        "81 What Is Stress?",
        "https://opentextbc.ca/h5ppsychology/chapter/what-is-stress/",
        "Section 81, stress as appraisal and response process",
        _H5P_CC_BY,
    ),
    _source(
        "h5p-stress-regulation",
        "BCcampus Open Education",
        "Psychology - H5P Edition",
        "84 Regulation of Stress",
        "https://opentextbc.ca/h5ppsychology/chapter/regulation-of-stress/",
        "Section 84, coping, perceived control, and social support",
        _H5P_CC_BY,
    ),
    _source(
        "sociology-book-license",
        "BCcampus Open Education",
        "Introduction to Sociology – 3rd Canadian Edition",
        "About the Book",
        "https://opentextbc.ca/introductiontosociology3rdedition/front-matter/about-the-book/",
        "About the Book: adaptation history, author/editor, and CC BY license",
        "The textbook is licensed under Creative Commons Attribution (CC BY); "
        "the About page does not state a license version. The catalog uses "
        "original concise paraphrases of text sections only; "
        "third-party images and separately credited material are excluded. "
        "Attribute William Little and BCcampus Open Education.",
    ),
    _source(
        "sociology-culture",
        "BCcampus Open Education",
        "Introduction to Sociology – 3rd Canadian Edition",
        "3.1 What Is Culture?",
        "https://opentextbc.ca/introductiontosociology3rdedition/chapter/3-1-what-is-culture/",
        "Section 3.1: culture, shared meanings, learning, innovation, and variation",
        "Creative Commons Attribution (CC BY); original concise paraphrases of "
        "text-section content only. Attribute William Little and BCcampus Open "
        "Education; third-party images/material excluded.",
    ),
    _source(
        "sociology-culture-elements",
        "BCcampus Open Education",
        "Introduction to Sociology – 3rd Canadian Edition",
        "3.2 Elements of Culture",
        "https://opentextbc.ca/introductiontosociology3rdedition/chapter/3-2-elements-of-culture/",
        "Section 3.2: cultural values, beliefs, norms, symbols, and language",
        "Creative Commons Attribution (CC BY); original concise paraphrases of "
        "text-section content only. Attribute William Little and BCcampus Open "
        "Education; third-party images/material excluded.",
    ),
    _source(
        "sociology-self-development",
        "BCcampus Open Education",
        "Introduction to Sociology – 3rd Canadian Edition",
        "5.1 Theories of Self Development",
        "https://opentextbc.ca/introductiontosociology3rdedition/chapter/5-1-theories-of-self-development/",
        "Section 5.1: self, identity, social interaction, and socialization",
        "Creative Commons Attribution (CC BY); original concise paraphrases of "
        "text-section content only. Attribute William Little and BCcampus Open "
        "Education; third-party images/material excluded.",
    ),
    _source(
        "sociology-groups",
        "BCcampus Open Education",
        "Introduction to Sociology – 3rd Canadian Edition",
        "7.2 Groups",
        "https://opentextbc.ca/introductiontosociology3rdedition/chapter/7-2-groups/",
        "Section 7.2: social groups, interaction, aggregates, categories, and group effects",
        "Creative Commons Attribution (CC BY); original concise paraphrases of "
        "text-section content only. Attribute William Little and BCcampus Open "
        "Education; third-party images/material excluded.",
    ),
    _source(
        "sociology-family",
        "BCcampus Open Education",
        "Introduction to Sociology – 3rd Canadian Edition",
        "14.1 What Is Marriage? What Is a Family?",
        "https://opentextbc.ca/introductiontosociology3rdedition/chapter/14-1-what-is-marriage-what-is-a-family/",
        "Section 14.1: definitions and variation in marriage and family forms",
        "Creative Commons Attribution (CC BY); original concise paraphrases of "
        "text-section content only. Attribute William Little and BCcampus Open "
        "Education; third-party images/material excluded.",
    ),
    _source(
        "sociology-power",
        "BCcampus Open Education",
        "Introduction to Sociology – 3rd Canadian Edition",
        "17.1 Power and Authority",
        "https://opentextbc.ca/introductiontosociology3rdedition/chapter/17-1-power-and-authority/",
        "Section 17.1: power, governing relations, self-government, and resistance",
        "Creative Commons Attribution (CC BY); original concise paraphrases of "
        "text-section content only. Attribute William Little and BCcampus Open "
        "Education; third-party images/material excluded.",
    ),
    _source(
        "ethics-book-license",
        "Rebus Community",
        "Introduction to Philosophy: Ethics",
        "Book Information and Licensing",
        "https://press.rebus.community/intro-to-phil-ethics/",
        "Book information: contributors, editors, publication date, and CC BY 4.0 license",
        "Creative Commons Attribution 4.0 International (CC BY 4.0), except "
        "where otherwise noted. Entries are original concise paraphrases; "
        "third-party materials are excluded. Attribute the named chapter "
        "authors and editors.",
    ),
    _source(
        "ethics-virtue",
        "Rebus Community",
        "Introduction to Philosophy: Ethics",
        "3 How Can I Be a Better Person? On Virtue Ethics",
        "https://press.rebus.community/intro-to-phil-ethics/chapter/how-can-i-be-a-better-person-on-virtue-ethics/",
        "Chapter 3: virtue ethics, character cultivation, practical wisdom, and traditions",
        "Creative Commons Attribution 4.0 International (CC BY 4.0), except "
        "where otherwise noted. Original concise paraphrases; attribute "
        "Douglas Giles and the book editors.",
    ),
    _source(
        "ethics-egoism-contract",
        "Rebus Community",
        "Introduction to Philosophy: Ethics",
        "4 What's in it for Me? On Egoism and Social Contract Theory",
        "https://press.rebus.community/intro-to-phil-ethics/chapter/whats-in-it-for-me-on-egoism-and-social-contract-theory/",
        "Chapter 4: psychological egoism, ethical egoism, and social contract theory",
        "Creative Commons Attribution 4.0 International (CC BY 4.0), except "
        "where otherwise noted. Original concise paraphrases; attribute "
        "Ya-Yun (Sherry) Kao and the book editors.",
    ),
    _source(
        "ethics-utilitarianism",
        "Rebus Community",
        "Introduction to Philosophy: Ethics",
        "5 Utilitarianism",
        "https://press.rebus.community/intro-to-phil-ethics/chapter/utilitarianism/",
        "Chapter 5: consequentialism, utility, act and rule utilitarianism",
        "Creative Commons Attribution 4.0 International (CC BY 4.0), except "
        "where otherwise noted. Original concise paraphrases; attribute "
        "Frank Aragbonfoh Abumere and the book editors.",
    ),
    _source(
        "ethics-kantian",
        "Rebus Community",
        "Introduction to Philosophy: Ethics",
        "6 Kantian Deontology",
        "https://press.rebus.community/intro-to-phil-ethics/chapter/kantian-deontology/",
        "Chapter 6: duties, imperatives, maxims, and universalization",
        "Creative Commons Attribution 4.0 International (CC BY 4.0), except "
        "where otherwise noted. Original concise paraphrases; attribute "
        "Joseph Kranak and the book editors.",
    ),
    _source(
        "coms246-book-license",
        "College of the Canyons / LibreTexts",
        "COMS 246: Interpersonal Communication (Leonard)",
        "Book catalog and licensing",
        "https://canyons.commons.libretexts.org/book/socialsci-53258",
        "Catalog metadata identifies the textbook and its book-level CC BY license",
        "Book-level catalog metadata lists CC BY 4.0. The individual chapter "
        "pages used below explicitly carry CC BY 3.0 metadata; the page-level "
        "license is recorded on each source. Original concise paraphrases only; "
        "third-party images and separately licensed material are excluded.",
    ),
    _source(
        "coms246-self-concept",
        "College of the Canyons / LibreTexts",
        "COMS 246: Interpersonal Communication (Leonard)",
        "2.1 Self-Concept, Self-Esteem and Self-Efficacy",
        "https://socialsci.libretexts.org/Courses/College_of_the_Canyons/COMS_246%3A_Interpersonal_Communication_%28Leonard%29/2%3A_Communication_and_the_Self/2.1%3A_Self-Concept_Self-Esteem_and_Self-Efficacy",
        "Section 2.1: self-concept, self-esteem, self-efficacy, social feedback, and context",
        "Chapter page metadata explicitly identifies Creative Commons Attribution "
        "(CC BY 3.0). Original concise paraphrases only; attribute Victoria "
        "Leonard and College of the Canyons / LibreTexts; exclude third-party images.",
    ),
    _source(
        "coms246-self-disclosure",
        "College of the Canyons / LibreTexts",
        "COMS 246: Interpersonal Communication (Leonard)",
        "2.5 Self-Disclosure and Interpersonal Communication",
        "https://socialsci.libretexts.org/Courses/College_of_the_Canyons/COMS_246%3A_Interpersonal_Communication_%28Leonard%29/2%3A_Communication_and_the_Self/2.5%3A_Self-Disclosure_and_Interpersonal_Communication",
        "Section 2.5: purposeful disclosure, information categories, and relationship effects",
        "Chapter page metadata explicitly identifies Creative Commons Attribution "
        "(CC BY 3.0). Original concise paraphrases only; attribute Victoria "
        "Leonard and College of the Canyons / LibreTexts; exclude third-party images.",
    ),
    _source(
        "coms246-emotions",
        "College of the Canyons / LibreTexts",
        "COMS 246: Interpersonal Communication (Leonard)",
        "3.1 Understanding Emotions",
        "https://socialsci.libretexts.org/Courses/College_of_the_Canyons/COMS_246%3A_Interpersonal_Communication_%28Leonard%29/3%3A_Emotions_and_Interpersonal_Communication/3.1%3A_Understanding_Emotions",
        "Section 3.1: emotion dimensions, social display rules, culture, and empathy",
        "Chapter page metadata explicitly identifies Creative Commons Attribution "
        "(CC BY 3.0). Original concise paraphrases only; attribute Victoria "
        "Leonard and College of the Canyons / LibreTexts; exclude third-party images.",
    ),
    _source(
        "coms246-listening-process",
        "College of the Canyons / LibreTexts",
        "COMS 246: Interpersonal Communication (Leonard)",
        "4.1 Understanding How and Why We Listen",
        "https://socialsci.libretexts.org/Courses/College_of_the_Canyons/COMS_246%3A_Interpersonal_Communication_%28Leonard%29/4%3A_Interpersonal_Communication_and_Listening/4.1%3A_Understanding_How_and_Why_We_Listen",
        "Section 4.1: listening stages, hearing/listening distinction, and evaluation",
        "Chapter page metadata explicitly identifies Creative Commons Attribution "
        "(CC BY 3.0). Original concise paraphrases only; attribute Victoria "
        "Leonard and College of the Canyons / LibreTexts; exclude third-party images.",
    ),
    _source(
        "coms246-listening-competence",
        "College of the Canyons / LibreTexts",
        "COMS 246: Interpersonal Communication (Leonard)",
        "4.5 Improving Listening Competence",
        "https://socialsci.libretexts.org/Courses/College_of_the_Canyons/COMS_246%3A_Interpersonal_Communication_%28Leonard%29/4%3A_Interpersonal_Communication_and_Listening/4.5%3A_Improving_Listening_Competence",
        "Section 4.5: active listening, paraphrasing, clarifying questions, and empathetic listening",
        "Chapter page metadata explicitly identifies Creative Commons Attribution "
        "(CC BY 3.0). Original concise paraphrases only; attribute Victoria "
        "Leonard and College of the Canyons / LibreTexts; exclude third-party images.",
    ),
    _source(
        "coms246-conflict-styles",
        "College of the Canyons / LibreTexts",
        "COMS 246: Interpersonal Communication (Leonard)",
        "5.2 Conflict Management Styles",
        "https://socialsci.libretexts.org/Courses/College_of_the_Canyons/COMS_246%3A_Interpersonal_Communication_%28Leonard%29/5%3A_Conflict_and_Interpersonal_Communication/5.2%3A_Conflict_Management_Styles",
        "Section 5.2: competing, avoiding, accommodating, compromising, and collaborating",
        "Chapter page metadata explicitly identifies Creative Commons Attribution "
        "(CC BY 3.0). Original concise paraphrases only; attribute Victoria "
        "Leonard and College of the Canyons / LibreTexts; exclude third-party images.",
    ),
    _source(
        "coms246-conflict-deescalation",
        "College of the Canyons / LibreTexts",
        "COMS 246: Interpersonal Communication (Leonard)",
        "5.4 Dealing with Conflict",
        "https://socialsci.libretexts.org/Courses/College_of_the_Canyons/COMS_246%3A_Interpersonal_Communication_%28Leonard%29/5%3A_Conflict_and_Interpersonal_Communication/5.4%3A_Dealing_with_Conflict",
        "Section 5.4: conflict patterns, validation, information exchange, and de-escalation",
        "Chapter page metadata explicitly identifies Creative Commons Attribution "
        "(CC BY 3.0). Original concise paraphrases only; attribute Victoria "
        "Leonard and College of the Canyons / LibreTexts; exclude third-party images.",
    ),
    _source(
        "coms246-relationship-foundations",
        "College of the Canyons / LibreTexts",
        "COMS 246: Interpersonal Communication (Leonard)",
        "6.1 Foundations of Relationships",
        "https://socialsci.libretexts.org/Courses/College_of_the_Canyons/COMS_246%3A_Interpersonal_Communication_%28Leonard%29/6%3A_Communication_in_Relationships/6.1%3A_Foundations_of_Relationships",
        "Section 6.1: personal/social relationships, relationship stages, and social exchange theory",
        "Chapter page metadata explicitly identifies Creative Commons Attribution "
        "(CC BY 3.0). Original concise paraphrases only; attribute Victoria "
        "Leonard and College of the Canyons / LibreTexts; exclude third-party images.",
    ),
    _source(
        "coms246-friendship",
        "College of the Canyons / LibreTexts",
        "COMS 246: Interpersonal Communication (Leonard)",
        "6.2 Communication and Friends",
        "https://socialsci.libretexts.org/Courses/College_of_the_Canyons/COMS_246%3A_Interpersonal_Communication_%28Leonard%29/6%3A_Communication_in_Relationships/6.2%3A_Communication_and_Friends",
        "Section 6.2: voluntary friendship, mutual influence, and friendship life cycle",
        "Chapter page metadata explicitly identifies Creative Commons Attribution "
        "(CC BY 3.0). Original concise paraphrases only; attribute Victoria "
        "Leonard and College of the Canyons / LibreTexts; exclude third-party images.",
    ),
    _source(
        "coms246-family-communication",
        "College of the Canyons / LibreTexts",
        "COMS 246: Interpersonal Communication (Leonard)",
        "6.3 Communication and Families",
        "https://socialsci.libretexts.org/Courses/College_of_the_Canyons/COMS_246%3A_Interpersonal_Communication_%28Leonard%29/6%3A_Communication_in_Relationships/6.3%3A_Communication_and_Families",
        "Section 6.3: family definitions, rituals, and conversation/conformity orientations",
        "Chapter page metadata explicitly identifies Creative Commons Attribution "
        "(CC BY 3.0). Original concise paraphrases only; attribute Victoria "
        "Leonard and College of the Canyons / LibreTexts; exclude third-party images.",
    ),
    _source(
        "cfc-book-license",
        "College of the Canyons / LibreTexts",
        "Child, Family, and Community (Laff and Ruiz)",
        "Book information and licensing",
        "https://socialsci.libretexts.org/Bookshelves/Early_Childhood_Education/General_Child_Development/Child_Family_and_Community_%28Laff_and_Ruiz%29",
        "Book-level metadata identifies the publication and CC BY 4.0 license",
        "Creative Commons Attribution 4.0 International (CC BY 4.0). Original "
        "concise paraphrases of the authors' text only; exclude third-party "
        "images and separately licensed excerpts.",
    ),
    _source(
        "cfc-family-theories",
        "College of the Canyons / LibreTexts",
        "Child, Family, and Community (Laff and Ruiz)",
        "1.1 Theories Developed for Understanding the Family",
        "https://socialsci.libretexts.org/Bookshelves/Early_Childhood_Education/General_Child_Development/Child_Family_and_Community_%28Laff_and_Ruiz%29/01%3A_Theories_That_Help_Us_Understand_Families/1.01%3A_Theories_Developed_for_Understanding_the_Family",
        "Section 1.1, only Bioecological Systems Theory and Family Systems Theory subsections",
        "Creative Commons Attribution 4.0 International (CC BY 4.0). Only the "
        "authors' Bioecological Systems Theory and Family Systems Theory "
        "summaries are used; OpenStax-derived and other third-party excerpts "
        "in this chapter are excluded.",
    ),
    _source(
        "cfc-agents-socialization",
        "College of the Canyons / LibreTexts",
        "Child, Family, and Community (Laff and Ruiz)",
        "2.1 Agents of Socialization",
        "https://socialsci.libretexts.org/Bookshelves/Early_Childhood_Education/General_Child_Development/Child_Family_and_Community_%28Laff_and_Ruiz%29/02%3A_How_Children_Learn_and_Understand_Their_World/2.01%3A_Agents_of_Socialization",
        "Section 2.1: family, peers, schools, workplace, government, and mass media as socialization agents",
        "Creative Commons Attribution 4.0 International (CC BY 4.0). Original "
        "concise paraphrases of the authors' text only; exclude third-party images.",
    ),
    _source(
        "cfc-family-diversity",
        "College of the Canyons / LibreTexts",
        "Child, Family, and Community (Laff and Ruiz)",
        "5.1 Diversity of Families",
        "https://socialsci.libretexts.org/Bookshelves/Early_Childhood_Education/General_Child_Development/Child_Family_and_Community_%28Laff_and_Ruiz%29/05%3A__What_is_a_Family/5.01%3A_Diversity_of_Families",
        "Section 5.1: family forms, family roles, and family systems theory",
        "Creative Commons Attribution 4.0 International (CC BY 4.0). Original "
        "concise paraphrases of the authors' text only; exclude third-party images.",
    ),
    _source(
        "cfc-parenting-styles",
        "College of the Canyons / LibreTexts",
        "Child, Family, and Community (Laff and Ruiz)",
        "6.1 Parenting Styles",
        "https://socialsci.libretexts.org/Bookshelves/Early_Childhood_Education/General_Child_Development/Child_Family_and_Community_%28Laff_and_Ruiz%29/06%3A__A_Closer_Look_at_Parenting/6.01%3A_Parenting_styles",
        "Section 6.1: responsiveness, demandingness, parenting style categories, and contextual limits",
        "Page metadata explicitly identifies Creative Commons Attribution 4.0 "
        "(CC BY 4.0). Original concise paraphrases only; attribute Rebecca Laff "
        "and Wendy Ruiz; exclude third-party images.",
    ),
    _source(
        "cfc-family-partnerships",
        "College of the Canyons / LibreTexts",
        "Child, Family, and Community (Laff and Ruiz)",
        "7 Building Trusting Collaborative Relationships with Families",
        "https://socialsci.libretexts.org/Bookshelves/Early_Childhood_Education/General_Child_Development/Child_Family_and_Community_%28Laff_and_Ruiz%29/07%3A_Building_Trusting_Collaborative_Relationships_with_Families",
        "Chapter 7: trust, shared values, two-way communication, mutual respect, and family engagement",
        "Creative Commons Attribution 4.0 International (CC BY 4.0). Original "
        "concise paraphrases of the authors' synthesis only; exclude third-party images.",
    ),
    _source(
        "cfc-strengths-based",
        "College of the Canyons / LibreTexts",
        "Child, Family, and Community (Laff and Ruiz)",
        "9.2 Strengths-based Attitudes and Relationship-based Practices",
        "https://socialsci.libretexts.org/Bookshelves/Early_Childhood_Education/General_Child_Development/Child_Family_and_Community_%28Laff_and_Ruiz%29/09%3A_Creating_Positive_Goal-Oriented_Relationships_with_Strengths-Based_Attitudes_and_Relationship-Based_Practices/9.02%3A_Strengths-based_Attitudes_and_Relationship-based_Practices",
        "Section 9.2: strengths-based attitudes and relationship-based practices",
        "Page metadata explicitly identifies Creative Commons Attribution 4.0 "
        "(CC BY 4.0). Original concise paraphrases only; attribute Rebecca Laff "
        "and Wendy Ruiz; exclude third-party images.",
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

    # Learning, memory, cognition, and stress.
    _entry("learning-001", "psychology", "learning", "DEFINITION",
        "LEARNING", "IS_A", "RELATIVELY_PERMANENT_CHANGE_FROM_EXPERIENCE",
        "Learning is commonly defined as a relatively lasting change in behaviour or knowledge resulting from experience.",
        "Introductory definition; temporary states and innate reflexes are distinguished from learning.",
        ("h5p-learning-intro",), context="PSYCHOLOGY:LEARNING"),
    _entry("learning-002", "psychology", "learning", "THEORETICAL_MODEL",
        "CLASSICAL_CONDITIONING", "LEARNS_ASSOCIATIONS_BETWEEN", "STIMULI",
        "Classical conditioning involves learning associations between stimuli that occur together.",
        "Associative-learning model; it is especially associated with reflexive responses.",
        ("h5p-classical-conditioning",), context="PSYCHOLOGY:LEARNING"),
    _entry("learning-003", "psychology", "learning", "THEORETICAL_MODEL",
        "OPERANT_CONDITIONING", "LEARNS_ASSOCIATIONS_BETWEEN", "BEHAVIOUR_AND_CONSEQUENCES",
        "Operant conditioning involves learning associations between behaviour and its consequences.",
        "Associative-learning model; consequences can affect the future likelihood of behaviour.",
        ("h5p-operant-conditioning",), context="PSYCHOLOGY:LEARNING"),
    _entry("learning-004", "psychology", "learning", "THEORETICAL_MODEL",
        "REINFORCEMENT", "INCREASES_LIKELIHOOD_OF", "A_BEHAVIOUR",
        "Reinforcement is a consequence that increases the likelihood of a behaviour occurring again.",
        "Behaviourist definition; reinforcement is defined by its effect, not by whether it seems pleasant.",
        ("h5p-operant-conditioning",), context="PSYCHOLOGY:LEARNING"),
    _entry("learning-005", "psychology", "learning", "THEORETICAL_MODEL",
        "PUNISHMENT", "DECREASES_LIKELIHOOD_OF", "A_BEHAVIOUR",
        "Punishment is a consequence that decreases the likelihood of a behaviour occurring again.",
        "Behaviourist definition; punishment is defined by its effect, not by whether it seems unpleasant.",
        ("h5p-operant-conditioning",), context="PSYCHOLOGY:LEARNING"),
    _entry("learning-006", "psychology", "learning", "THEORETICAL_MODEL",
        "POSITIVE_REINFORCEMENT", "ADDS_A_STIMULUS_TO_INCREASE", "A_BEHAVIOUR",
        "Positive reinforcement adds a stimulus after a behaviour to increase the likelihood of that behaviour.",
        "Technical use of positive means adding a stimulus, not necessarily morally good.",
        ("h5p-operant-conditioning",), context="PSYCHOLOGY:LEARNING"),
    _entry("learning-007", "psychology", "learning", "THEORETICAL_MODEL",
        "NEGATIVE_REINFORCEMENT", "REMOVES_A_STIMULUS_TO_INCREASE", "A_BEHAVIOUR",
        "Negative reinforcement removes a stimulus after a behaviour to increase the likelihood of that behaviour.",
        "Technical use of negative means removing a stimulus; reinforcement still increases behaviour.",
        ("h5p-operant-conditioning",), context="PSYCHOLOGY:LEARNING"),
    _entry("learning-008", "psychology", "learning", "THEORETICAL_MODEL",
        "POSITIVE_PUNISHMENT", "ADDS_A_STIMULUS_TO_DECREASE", "A_BEHAVIOUR",
        "Positive punishment adds a stimulus after a behaviour to decrease the likelihood of that behaviour.",
        "Technical use of positive means adding a stimulus; punishment decreases behaviour.",
        ("h5p-operant-conditioning",), context="PSYCHOLOGY:LEARNING"),
    _entry("learning-009", "psychology", "learning", "THEORETICAL_MODEL",
        "NEGATIVE_PUNISHMENT", "REMOVES_A_STIMULUS_TO_DECREASE", "A_BEHAVIOUR",
        "Negative punishment removes a stimulus after a behaviour to decrease the likelihood of that behaviour.",
        "Technical use of negative means removing a stimulus; punishment decreases behaviour.",
        ("h5p-operant-conditioning",), context="PSYCHOLOGY:LEARNING"),
    _entry("learning-010", "psychology", "learning", "THEORETICAL_MODEL",
        "OBSERVATIONAL_LEARNING", "OCCURS_BY", "WATCHING_AND_MODELING_OTHERS",
        "Observational learning occurs when an individual learns by watching and modeling another person's behaviour.",
        "Social-learning model; observation does not guarantee imitation.",
        ("h5p-observational-learning",), context="PSYCHOLOGY:LEARNING"),
    _entry("learning-011", "psychology", "learning", "THEORETICAL_MODEL",
        "OBSERVATIONAL_MODELING", "INVOLVES_STEPS", "ATTENTION_RETENTION_REPRODUCTION_AND_MOTIVATION",
        "A common account of observational modeling identifies attention, retention, reproduction, and motivation as key processes.",
        "Modeling framework; the processes are not necessarily strictly sequential in every case.",
        ("h5p-observational-learning",), context="PSYCHOLOGY:LEARNING"),
    _entry("learning-012", "psychology", "learning", "THEORETICAL_MODEL",
        "OBSERVED_CONSEQUENCES", "CAN_INFLUENCE", "WHETHER_A_MODEL_IS_IMITATED",
        "The consequences observed for a model's behaviour can influence whether an observer imitates it.",
        "Social-learning account; individual goals and context also matter.",
        ("h5p-observational-learning",), context="PSYCHOLOGY:LEARNING"),
    _entry("learning-013", "psychology", "learning", "THEORETICAL_MODEL",
        "EXTINCTION_IN_CLASSICAL_CONDITIONING", "WEAKENS", "A_CONDITIONED_RESPONSE",
        "In classical conditioning, a conditioned response can weaken when the conditioned stimulus is repeatedly presented without the unconditioned stimulus.",
        "Learning-theory description; extinction does not necessarily erase the original association.",
        ("h5p-classical-conditioning",), context="PSYCHOLOGY:LEARNING"),
    _entry("learning-014", "psychology", "learning", "THEORETICAL_MODEL",
        "STIMULUS_GENERALIZATION", "RESPONDS_TO", "STIMULI_SIMILAR_TO_A_CONDITIONED_STIMULUS",
        "Stimulus generalization occurs when a learned response is elicited by stimuli similar to the original conditioned stimulus.",
        "Classical-conditioning concept; generalization varies with stimulus similarity.",
        ("h5p-classical-conditioning",), context="PSYCHOLOGY:LEARNING"),
    _entry("learning-015", "psychology", "learning", "THEORETICAL_MODEL",
        "STIMULUS_DISCRIMINATION", "DISTINGUISHES", "SIMILAR_STIMULI",
        "Stimulus discrimination is learning to respond differently to distinct stimuli.",
        "Classical-conditioning concept; discrimination depends on learned differences between stimuli.",
        ("h5p-classical-conditioning",), context="PSYCHOLOGY:LEARNING"),
    _entry("memory-001", "psychology", "memory", "THEORETICAL_MODEL",
        "MEMORY", "INCLUDES_PROCESSES", "ENCODING_STORAGE_AND_RETRIEVAL",
        "A common information-processing model describes memory through encoding, storage, and retrieval.",
        "A useful model of memory functions; it does not imply that all memory processes are strictly linear.",
        ("h5p-memory-functions",), context="PSYCHOLOGY:MEMORY"),
    _entry("memory-002", "psychology", "memory", "DEFINITION",
        "ENCODING", "IS_THE_INPUT_OF_INFORMATION_INTO", "THE_MEMORY_SYSTEM",
        "Encoding is the process of getting information into the memory system.",
        "Introductory memory definition; encoding can involve automatic or effortful processing.",
        ("h5p-memory-functions",), context="PSYCHOLOGY:MEMORY"),
    _entry("memory-003", "psychology", "memory", "DEFINITION",
        "STORAGE", "IS_THE_RETENTION_OF", "ENCODED_INFORMATION",
        "Storage is the retention of information after it has been encoded.",
        "Introductory memory definition; models differ in how storage is organized.",
        ("h5p-memory-functions",), context="PSYCHOLOGY:MEMORY"),
    _entry("memory-004", "psychology", "memory", "DEFINITION",
        "RETRIEVAL", "BRINGS_STORED_INFORMATION_BACK_INTO", "AWARENESS",
        "Retrieval is the process of accessing stored information and bringing it back into awareness.",
        "Introductory memory definition; retrieval may involve recall, recognition, or relearning.",
        ("h5p-memory-functions",), context="PSYCHOLOGY:MEMORY"),
    _entry("memory-005", "psychology", "memory", "THEORETICAL_MODEL",
        "EPISODIC_MEMORY", "STORES", "PERSONALLY_EXPERIENCED_EVENTS_IN_CONTEXT",
        "Episodic memory concerns personally experienced events and their contextual details.",
        "Memory taxonomy; episodic memory is commonly distinguished from semantic memory.",
        ("h5p-memory-functions",), context="PSYCHOLOGY:MEMORY"),
    _entry("memory-006", "psychology", "memory", "THEORETICAL_MODEL",
        "SEMANTIC_MEMORY", "STORES", "FACTS_CONCEPTS_AND_GENERAL_KNOWLEDGE",
        "Semantic memory concerns facts, concepts, and general knowledge.",
        "Memory taxonomy; semantic memory is commonly distinguished from episodic memory.",
        ("h5p-memory-functions",), context="PSYCHOLOGY:MEMORY"),
    _entry("memory-007", "psychology", "memory", "THEORETICAL_MODEL",
        "PROCEDURAL_MEMORY", "STORES", "SKILLS_AND_ACTIONS",
        "Procedural memory concerns learned skills and actions.",
        "Memory taxonomy; procedural memory is commonly treated as a form of implicit memory.",
        ("h5p-memory-functions",), context="PSYCHOLOGY:MEMORY"),
    _entry("memory-008", "psychology", "memory", "THEORETICAL_MODEL",
        "EXPLICIT_MEMORY", "INCLUDES", "EPISODIC_AND_SEMANTIC_MEMORY",
        "Explicit memory includes episodic and semantic memory.",
        "A common memory taxonomy; terminology may distinguish explicit from declarative memory.",
        ("h5p-memory-functions",), context="PSYCHOLOGY:MEMORY"),
    _entry("memory-009", "psychology", "memory", "THEORETICAL_MODEL",
        "IMPLICIT_MEMORY", "INCLUDES", "PROCEDURAL_MEMORY_AND_CONDITIONING",
        "Implicit memory includes procedural skills and learned associations that do not require conscious recollection.",
        "A common memory taxonomy; boundaries between memory systems are studied and debated.",
        ("h5p-memory-functions",), context="PSYCHOLOGY:MEMORY"),
    _entry("memory-010", "psychology", "memory", "EMPIRICAL_SUMMARY",
        "MEMORY_RETRIEVAL", "CAN_RECONSTRUCT_AND_MODIFY", "REMEMBERED_INFORMATION",
        "Remembering can involve reconstructing information rather than replaying an unchanged recording.",
        "General finding; memory can be accurate, but reconstruction can introduce errors.",
        ("h5p-memory-problems",), context="PSYCHOLOGY:MEMORY"),
    _entry("memory-011", "psychology", "memory", "EMPIRICAL_SUMMARY",
        "SUGGESTIBILITY", "CAN_ALTER", "LATER_RECALL",
        "Information or suggestions received after an event can influence later recall of that event.",
        "Memory research finding; effects vary with timing, source, and circumstances.",
        ("h5p-memory-problems",), context="PSYCHOLOGY:MEMORY"),
    _entry("memory-012", "psychology", "memory", "THEORETICAL_MODEL",
        "MEMORY_INTERFERENCE", "CAN_CONTRIBUTE_TO", "FORGETTING",
        "Interference between memories can contribute to forgetting.",
        "One family of explanations for forgetting; it is not the only cause.",
        ("h5p-memory-problems",), context="PSYCHOLOGY:MEMORY"),
    _entry("cognition-001", "psychology", "problem-solving", "DEFINITION",
        "PROBLEM_SOLVING", "INVOLVES", "IDENTIFYING_A_PROBLEM_AND_SELECTING_A_STRATEGY",
        "Problem solving involves identifying a problem and selecting a strategy to address it.",
        "Introductory definition; different problems require different strategies.",
        ("h5p-problem-solving",), context="PSYCHOLOGY:COGNITION"),
    _entry("cognition-002", "psychology", "problem-solving", "DEFINITION",
        "ALGORITHM", "IS_A", "STEP_BY_STEP_PROBLEM_SOLVING_PROCEDURE",
        "An algorithm is a step-by-step procedure used to reach a desired result.",
        "General problem-solving definition; an algorithm is only useful when its steps fit the problem.",
        ("h5p-problem-solving",), context="PSYCHOLOGY:COGNITION"),
    _entry("cognition-003", "psychology", "problem-solving", "DEFINITION",
        "HEURISTIC", "IS_A", "GENERAL_MENTAL_SHORTCUT",
        "A heuristic is a general mental shortcut or rule of thumb used to simplify problem solving.",
        "Heuristics can save time but do not guarantee a correct answer.",
        ("h5p-problem-solving",), context="PSYCHOLOGY:COGNITION"),
    _entry("cognition-004", "psychology", "problem-solving", "EMPIRICAL_SUMMARY",
        "MENTAL_SET", "PERSISTS_WITH", "A_FAMILIAR_PROBLEM_SOLVING_APPROACH",
        "A mental set is a tendency to persist with a familiar approach even when it is no longer effective.",
        "Problem-solving concept; prior experience can help or hinder depending on the situation.",
        ("h5p-problem-solving",), context="PSYCHOLOGY:COGNITION"),
    _entry("cognition-005", "psychology", "problem-solving", "EMPIRICAL_SUMMARY",
        "FUNCTIONAL_FIXEDNESS", "LIMITS_PERCEPTION_OF", "ALTERNATIVE_USES_FOR_OBJECTS",
        "Functional fixedness can make it difficult to see uses for an object beyond its familiar purpose.",
        "Problem-solving concept; it is a tendency, not an inability in every situation.",
        ("h5p-problem-solving",), context="PSYCHOLOGY:COGNITION"),
    _entry("cognition-006", "psychology", "cognitive-bias", "EMPIRICAL_SUMMARY",
        "ANCHORING_BIAS", "OVERWEIGHS", "AN_INITIAL_REFERENCE_POINT",
        "Anchoring bias involves giving disproportionate weight to an initial reference point when making a judgement.",
        "Decision-making bias; its strength depends on task and context.",
        ("h5p-problem-solving",), context="PSYCHOLOGY:COGNITION"),
    _entry("cognition-007", "psychology", "cognitive-bias", "EMPIRICAL_SUMMARY",
        "CONFIRMATION_BIAS", "FAVOURS", "INFORMATION_CONSISTENT_WITH_EXISTING_BELIEFS",
        "Confirmation bias involves favouring or seeking information that supports existing beliefs.",
        "Decision-making bias; people can also seek and use disconfirming evidence.",
        ("h5p-problem-solving",), context="PSYCHOLOGY:COGNITION"),
    _entry("cognition-008", "psychology", "cognitive-bias", "EMPIRICAL_SUMMARY",
        "HINDSIGHT_BIAS", "INCREASES_BELIEF_THAT", "A_PAST_OUTCOME_WAS_PREDICTABLE",
        "Hindsight bias involves seeing an outcome as more predictable after it has occurred.",
        "Decision-making bias; it can distort retrospective evaluation.",
        ("h5p-problem-solving",), context="PSYCHOLOGY:COGNITION"),
    _entry("cognition-009", "psychology", "cognitive-bias", "EMPIRICAL_SUMMARY",
        "AVAILABILITY_HEURISTIC", "USES", "EASILY_RECALLED_EXAMPLES",
        "The availability heuristic uses easily recalled examples when estimating or judging something.",
        "Mental shortcut; easily recalled examples may not be representative.",
        ("h5p-problem-solving",), context="PSYCHOLOGY:COGNITION"),
    _entry("cognition-010", "psychology", "cognitive-bias", "EMPIRICAL_SUMMARY",
        "REPRESENTATIVENESS_HEURISTIC", "JUDGES_BY", "SIMILARITY_TO_A_PROTOTYPE",
        "The representativeness heuristic involves judging by similarity to a familiar prototype or stereotype.",
        "Mental shortcut; resemblance does not establish actual group membership or probability.",
        ("h5p-problem-solving",), context="PSYCHOLOGY:COGNITION"),
    _entry("intelligence-001", "psychology", "intelligence", "DEFINITION",
        "INTELLIGENCE", "IS_A_CONSTRUCT_WITH", "MULTIPLE_DEFINITIONS_AND_THEORIES",
        "Psychologists have proposed multiple definitions and theories of intelligence.",
        "The construct is debated; no single definition captures every ability or context.",
        ("h5p-intelligence",), context="PSYCHOLOGY:INTELLIGENCE"),
    _entry("intelligence-002", "psychology", "intelligence", "THEORETICAL_MODEL",
        "SPEARMAN", "PROPOSED", "A_GENERAL_INTELLIGENCE_FACTOR_G",
        "Charles Spearman proposed a general intelligence factor commonly called g.",
        "Historical psychometric theory; other models emphasize multiple abilities.",
        ("h5p-intelligence",), context="PSYCHOLOGY:INTELLIGENCE"),
    _entry("intelligence-003", "psychology", "intelligence", "THEORETICAL_MODEL",
        "STERNBERG_TRIARCHIC_THEORY", "DISTINGUISHES", "ANALYTICAL_CREATIVE_AND_PRACTICAL_INTELLIGENCE",
        "Sternberg's triarchic theory distinguishes analytical, creative, and practical aspects of intelligence.",
        "One theoretical model; not a universally accepted exhaustive taxonomy.",
        ("h5p-intelligence",), context="PSYCHOLOGY:INTELLIGENCE"),
    _entry("intelligence-004", "psychology", "intelligence", "THEORETICAL_MODEL",
        "EMOTIONAL_INTELLIGENCE", "CONCERNS", "PERCEIVING_AND_UNDERSTANDING_EMOTIONS",
        "Emotional intelligence theories concern abilities related to perceiving, understanding, and managing emotions.",
        "Different models define and measure emotional intelligence differently.",
        ("h5p-intelligence",), context="PSYCHOLOGY:INTELLIGENCE"),
    _entry("intelligence-005", "psychology", "intelligence", "EMPIRICAL_SUMMARY",
        "INTELLIGENCE_TESTS", "MEASURE", "PERFORMANCE_ON_SELECTED_TASKS",
        "Intelligence tests measure performance on selected tasks under specified conditions.",
        "Test scores do not measure a person's overall worth or every form of ability.",
        ("h5p-intelligence",), context="PSYCHOLOGY:INTELLIGENCE"),
    _entry("stress-001", "psychology", "stress", "DEFINITION",
        "STRESS", "INVOLVES", "APPRAISING_AND_RESPONDING_TO_DEMANDS",
        "Stress is commonly described as a process of appraising and responding to demands perceived as challenging or threatening.",
        "Introductory definition; stress responses differ between people and situations.",
        ("h5p-stress",), context="PSYCHOLOGY:STRESS"),
    _entry("stress-002", "psychology", "stress", "THEORETICAL_MODEL",
        "EUSTRESS", "IS_A", "POTENTIALLY_MOTIVATING_FORM_OF_STRESS",
        "Eustress is a term used for stress that can be experienced as positive or motivating.",
        "Historical stress terminology; effects depend on intensity, duration, and context.",
        ("h5p-stress",), context="PSYCHOLOGY:STRESS"),
    _entry("stress-003", "psychology", "stress", "THEORETICAL_MODEL",
        "GENERAL_ADAPTATION_SYNDROME", "HAS_STAGES", "ALARM_RESISTANCE_AND_EXHAUSTION",
        "Selye's general adaptation syndrome describes alarm, resistance, and exhaustion stages.",
        "Historical physiological model; not every stress experience follows this sequence.",
        ("h5p-stress",), context="PSYCHOLOGY:STRESS"),
    _entry("coping-001", "psychology", "coping", "DEFINITION",
        "COPING", "INVOLVES", "MENTAL_AND_BEHAVIOURAL_EFFORTS_TO_MANAGE_STRESS",
        "Coping involves mental and behavioural efforts to deal with stressors and their effects.",
        "Introductory definition; no single coping strategy works for every stressor.",
        ("h5p-stress-regulation",), context="PSYCHOLOGY:COPING"),
    _entry("coping-002", "psychology", "coping", "THEORETICAL_MODEL",
        "PROBLEM_FOCUSED_COPING", "AIMS_TO_CHANGE", "THE_STRESSOR_OR_ITS_CAUSE",
        "Problem-focused coping attempts to manage or change the problem causing stress.",
        "A coping category; suitability depends partly on whether the stressor is controllable.",
        ("h5p-stress-regulation",), context="PSYCHOLOGY:COPING"),
    _entry("coping-003", "psychology", "coping", "THEORETICAL_MODEL",
        "EMOTION_FOCUSED_COPING", "AIMS_TO_MANAGE", "EMOTIONAL_RESPONSES_TO_STRESS",
        "Emotion-focused coping attempts to manage the emotional responses associated with stress.",
        "A coping category; it may be useful when a stressor cannot be changed.",
        ("h5p-stress-regulation",), context="PSYCHOLOGY:COPING"),
    _entry("coping-004", "psychology", "coping", "EMPIRICAL_SUMMARY",
        "SOCIAL_SUPPORT", "CAN_BUFFER", "ADVERSE_EFFECTS_OF_STRESS",
        "Social support can buffer some adverse effects associated with stress.",
        "General research finding; this is not a guarantee of a particular health outcome.",
        ("h5p-stress-regulation",), context="PSYCHOLOGY:COPING"),

    # Culture, socialization, groups, family, and power.
    _entry("culture-001", "humanities", "culture", "CULTURAL_OBSERVATION",
        "CULTURE", "INCLUDES", "SHARED_PRACTICES_AND_MEANINGS",
        "Culture includes shared practices and meanings through which a social group understands the world.",
        "Introductory sociological framing; cultures are internally diverse and change over time.",
        ("sociology-culture",), context="HUMAN:CULTURE"),
    _entry("culture-002", "humanities", "culture", "THEORETICAL_MODEL",
        "CULTURE", "TRANSMITS", "KNOWLEDGE_ACROSS_GENERATIONS",
        "Cultural practices can transmit knowledge and ways of living across generations.",
        "General sociological account; transmission does not imply that every member accepts every practice.",
        ("sociology-culture",), context="HUMAN:CULTURE"),
    _entry("culture-003", "humanities", "culture", "DEFINITION",
        "CULTURAL_VALUES", "IDENTIFY", "DESIRABLE_STATES_IN_A_SOCIETY",
        "Values are shared standards used to identify states or goals regarded as desirable within a society.",
        "Values vary across groups and historical contexts; this is not a universal list of desirable states.",
        ("sociology-culture-elements",), context="HUMAN:CULTURE"),
    _entry("culture-004", "humanities", "culture", "DEFINITION",
        "CULTURAL_BELIEFS", "ARE", "CONVICTIONS_HELD_TO_BE_TRUE",
        "Beliefs are convictions that individuals or groups hold to be true.",
        "Beliefs need not be accurate or universally shared within a society.",
        ("sociology-culture-elements",), context="HUMAN:CULTURE"),
    _entry("culture-005", "humanities", "culture", "CULTURAL_OBSERVATION",
        "CULTURAL_PRACTICES", "VARY_ACROSS", "SOCIETIES_AND_HISTORICAL_CONTEXTS",
        "Cultural practices vary across societies and historical contexts.",
        "Comparative sociological observation; avoid treating any one society as representative of all humanity.",
        ("sociology-culture", "sociology-family"), context="HUMAN:CULTURE"),
    _entry("culture-006", "humanities", "culture", "THEORETICAL_MODEL",
        "CULTURE", "CHANGES_THROUGH", "INNOVATION_AND_CONTACT",
        "Cultural practices and meanings can change through innovation and contact between groups.",
        "A general model of cultural change; the direction and pace of change vary.",
        ("sociology-culture",), context="HUMAN:CULTURE"),
    _entry("socialization-001", "humanities", "socialization", "DEFINITION",
        "SELF", "IS", "A_PERSONS_DISTINCT_SENSE_OF_IDENTITY",
        "The self includes a person's distinct sense of identity and continuity.",
        "Sociological description; theories differ about how identity develops and changes.",
        ("sociology-self-development",), context="HUMAN:SOCIALIZATION"),
    _entry("socialization-002", "humanities", "socialization", "THEORETICAL_MODEL",
        "SELF_DEVELOPMENT", "IS_INFLUENCED_BY", "SOCIAL_INTERACTION",
        "Sociological theories describe self-development as influenced by social interaction.",
        "A sociological theoretical account, not a claim that biology has no influence.",
        ("sociology-self-development",), context="HUMAN:SOCIALIZATION"),
    _entry("socialization-003", "humanities", "socialization", "THEORETICAL_MODEL",
        "SELF", "CAN_CHANGE_DURING", "THE_LIFE_COURSE",
        "A person's sense of self can change across different stages of life.",
        "General developmental observation; individual trajectories vary.",
        ("sociology-self-development",), context="HUMAN:SOCIALIZATION"),
    _entry("groups-001", "humanities", "groups", "DEFINITION",
        "SOCIAL_GROUP", "REQUIRES", "RECURRING_INTERACTION_AND_SHARED_IDENTITY",
        "A sociological social group involves recurring interaction and some shared sense of group identity.",
        "Introductory definition; the exact boundaries of a group can be context-dependent.",
        ("sociology-groups",), context="HUMAN:SOCIAL_GROUPS"),
    _entry("groups-002", "humanities", "groups", "DEFINITION",
        "AGGREGATE", "IS", "A_COLLECTION_WITHOUT_RECURRING_GROUP_INTERACTION",
        "An aggregate is a collection of people who are together without necessarily interacting or sharing a group identity.",
        "Sociological distinction; a gathering can become a group if interaction and shared identity develop.",
        ("sociology-groups",), context="HUMAN:SOCIAL_GROUPS"),
    _entry("groups-003", "humanities", "groups", "DEFINITION",
        "SOCIAL_CATEGORY", "CLASSIFIES_PEOPLE_BY", "A_SHARED_CHARACTERISTIC",
        "A social category groups people by a shared characteristic without requiring them to interact.",
        "A category is not automatically a functioning social group.",
        ("sociology-groups",), context="HUMAN:SOCIAL_GROUPS"),
    _entry("groups-004", "humanities", "groups", "THEORETICAL_MODEL",
        "GROUP_MEMBERSHIP", "CAN_INFLUENCE", "INDIVIDUAL_BEHAVIOUR",
        "Participation in a group can influence how individuals behave.",
        "A general sociological observation; group effects differ by person and situation.",
        ("sociology-groups",), context="HUMAN:SOCIAL_GROUPS"),
    _entry("groups-005", "humanities", "groups", "THEORETICAL_MODEL",
        "SOCIAL_GROUPS", "CAN_HAVE", "PROPERTIES_EMERGENT_FROM_INTERACTION",
        "Social groups can develop patterns and properties that are not reducible to the characteristics of one member.",
        "A sociological theoretical claim about group-level patterns, not a claim that individuals lose agency.",
        ("sociology-groups",), context="HUMAN:SOCIAL_GROUPS"),
    _entry("groups-006", "humanities", "groups", "CULTURAL_OBSERVATION",
        "GROUP_INTERACTION", "CAN_INCLUDE", "COOPERATION_AND_CONFLICT",
        "Interactions within groups can include cooperation, disagreement, alliance, and conflict.",
        "Describes possible group processes; it does not imply that all groups exhibit every process.",
        ("sociology-groups",), context="HUMAN:SOCIAL_GROUPS"),
    _entry("family-001", "humanities", "family", "CULTURAL_OBSERVATION",
        "FAMILY_FORMS", "VARY_ACROSS", "CULTURAL_AND_HISTORICAL_CONTEXTS",
        "Family forms vary across cultural and historical contexts.",
        "Comparative sociological observation; no single family structure is treated as universal.",
        ("sociology-family",), context="HUMAN:FAMILY"),
    _entry("family-002", "humanities", "family", "CULTURAL_OBSERVATION",
        "MARRIAGE_AND_FAMILY", "ARE", "RELATED_BUT_DISTINCT_SOCIAL_INSTITUTIONS",
        "Marriage and family are related social institutions, but their relationship is not identical in every society.",
        "Comparative sociology; legal and cultural definitions vary by jurisdiction and community.",
        ("sociology-family",), context="HUMAN:FAMILY"),
    _entry("family-003", "humanities", "family", "DEFINITION",
        "MARRIAGE", "HAS", "MULTIPLE_SOCIAL_AND_LEGAL_DEFINITIONS",
        "Marriage has multiple social and legal definitions across contexts.",
        "No single definition is asserted as universally accepted; legal status depends on jurisdiction.",
        ("sociology-family",), context="HUMAN:FAMILY"),
    _entry("family-004", "humanities", "family", "CULTURAL_OBSERVATION",
        "FAMILY_MEMBERSHIP", "DOES_NOT_ALWAYS_REQUIRE", "A_LEGALLY_RECOGNIZED_MARRIAGE",
        "Family relationships are not always based on a legally recognized marriage.",
        "Descriptive sociological point; legal recognition and social recognition are distinct.",
        ("sociology-family",), context="HUMAN:FAMILY"),
    _entry("power-001", "humanities", "power", "DEFINITION",
        "SOCIAL_POWER", "CAN_SHAPE", "THE_BEHAVIOUR_OF_OTHERS",
        "Sociological analyses examine how power can direct or shape the behaviour of others.",
        "A broad analytical description; power can operate through many different mechanisms.",
        ("sociology-power",), context="HUMAN:POWER"),
    _entry("power-002", "humanities", "power", "THEORETICAL_MODEL",
        "GOVERNING_RELATIONS", "OPERATE_BEYOND", "FORMAL_STATE_INSTITUTIONS",
        "Sociological accounts of governing relations include settings beyond formal state institutions.",
        "A theoretical framing associated with analyses of power; not a claim that every interaction is governmental.",
        ("sociology-power",), context="HUMAN:POWER"),
    _entry("power-003", "humanities", "power", "THEORETICAL_MODEL",
        "POWER_RELATIONS", "CAN_INCLUDE", "RESISTANCE_AND_INDEPENDENT_ACTION",
        "Some sociological theories treat the possibility of resistance as part of a power relationship.",
        "A theoretical position associated with Foucault; it is not the only account of power.",
        ("sociology-power",), context="HUMAN:POWER"),
    _entry("virtue-001", "philosophy", "virtue-ethics", "NORMATIVE_FRAMEWORK",
        "VIRTUE_ETHICS", "EMPHASIZES", "DEVELOPMENT_OF_MORAL_CHARACTER",
        "Virtue ethics emphasizes developing good character rather than evaluating conduct only through rules or outcomes.",
        "A family of normative theories; it is not presented as the uniquely correct ethical framework.",
        ("ethics-virtue",), context="PHILOSOPHY:ETHICS"),
    _entry("virtue-002", "philosophy", "virtue-ethics", "NORMATIVE_FRAMEWORK",
        "VIRTUE_ETHICS", "VALUES", "MORAL_EDUCATION_AND_PRACTICE",
        "Many virtue-ethical approaches emphasize moral education and the cultivation of practical wisdom.",
        "A shared theme across some approaches; traditions differ in their accounts of virtue and flourishing.",
        ("ethics-virtue",), context="PHILOSOPHY:ETHICS"),
    _entry("virtue-003", "philosophy", "virtue-ethics", "HISTORICAL_THEORY",
        "ARISTOTELIAN_VIRTUE", "USES", "PRACTICAL_WISDOM_IN_ETHICAL_JUDGEMENT",
        "Aristotle's account of virtue connects ethical judgement with practical wisdom and attention to circumstances.",
        "Historical account of Aristotle's theory; not a universally accepted decision procedure.",
        ("ethics-virtue", "aristotle-ethics"), context="PHILOSOPHY:ETHICS"),
    _entry("egoism-001", "philosophy", "egoism", "METAETHICAL_POSITION",
        "PSYCHOLOGICAL_EGOISM", "CLAIMS", "HUMAN_ACTIONS_ARE_ULTIMATELY_SELF_INTERESTED",
        "Psychological egoism is the thesis that human actions are ultimately motivated by self-interest.",
        "A philosophical thesis, not an established empirical fact; the chapter discusses difficulties in testing it.",
        ("ethics-egoism-contract",), context="PHILOSOPHY:ETHICS"),
    _entry("egoism-002", "philosophy", "egoism", "NORMATIVE_FRAMEWORK",
        "ETHICAL_EGOISM", "CLAIMS", "PEOPLE_SHOULD_PROMOTE_THEIR_OWN_BEST_INTEREST",
        "Ethical egoism holds that people should promote their own best interests.",
        "A normative position; it is distinct from the descriptive thesis of psychological egoism.",
        ("ethics-egoism-contract",), context="PHILOSOPHY:ETHICS"),
    _entry("contract-001", "philosophy", "social-contract", "NORMATIVE_FRAMEWORK",
        "SOCIAL_CONTRACT_THEORY", "CONNECTS", "MORAL_RULES_WITH_MUTUAL_INTEREST",
        "Social contract theories explain moral or political rules through agreements or principles of mutual interest.",
        "A family of theories with different accounts of agreement, legitimacy, and obligation.",
        ("ethics-egoism-contract",), context="PHILOSOPHY:ETHICS"),
    _entry("utilitarianism-001", "philosophy", "utilitarianism", "NORMATIVE_FRAMEWORK",
        "UTILITARIANISM", "IS_A_FORM_OF", "CONSEQUENTIALISM",
        "Utilitarianism is a form of consequentialism in which consequences are central to moral evaluation.",
        "A normative theory; this entry describes its structure rather than endorsing it.",
        ("ethics-utilitarianism",), context="PHILOSOPHY:ETHICS"),
    _entry("utilitarianism-002", "philosophy", "utilitarianism", "NORMATIVE_FRAMEWORK",
        "UTILITARIAN_EVALUATION", "CONSIDERS", "OVERALL_BENEFITS_AND_HARMS",
        "Utilitarian approaches evaluate actions by considering their overall benefits and harms.",
        "Different versions define utility and aggregation differently; no simple headcount rule is implied.",
        ("ethics-utilitarianism",), context="PHILOSOPHY:ETHICS"),
    _entry("deontology-001", "philosophy", "deontology", "NORMATIVE_FRAMEWORK",
        "DEONTOLOGY", "EMPHASIZES", "DUTIES_AND_OBLIGATIONS",
        "Deontological ethics emphasizes duties or obligations in moral evaluation.",
        "A family of normative theories; duties may be grounded in different principles.",
        ("ethics-kantian",), context="PHILOSOPHY:ETHICS"),
    _entry("deontology-002", "philosophy", "deontology", "HISTORICAL_THEORY",
        "KANTIAN_CATEGORICAL_IMPERATIVE", "IS", "AN_UNCONDITIONAL_MORAL_IMPERATIVE",
        "Kant distinguishes categorical imperatives from commands that depend on a person's particular goals.",
        "Historical account of Kant's terminology; the entry does not settle debates about Kant's theory.",
        ("ethics-kantian",), context="PHILOSOPHY:ETHICS"),
    _entry("deontology-003", "philosophy", "deontology", "HISTORICAL_THEORY",
        "KANTIAN_UNIVERSALIZATION_TEST", "EVALUATES", "WHETHER_A_MAXIM_CAN_BE_WILLED_AS_UNIVERSAL_LAW",
        "Kant's universalization formulation tests whether the maxim of an action can be willed as a universal law.",
        "A description of one formulation of the categorical imperative; interpretation and application are debated.",
        ("ethics-kantian",), context="PHILOSOPHY:ETHICS"),

    # Interpersonal communication, self-perception, listening, and relationships.
    _entry("selfconcept-001", "psychology", "self-perception", "DEFINITION",
        "SELF_CONCEPT", "IS", "THE_OVERALL_IDEA_OF_WHO_A_PERSON_THINKS_THEY_ARE",
        "Self-concept is the overall idea a person has of who they are.",
        "Communication studies definition; self-concept is not a complete or unchanging description of a person.",
        ("coms246-self-concept",), context="PSYCHOLOGY:SELF_PERCEPTION"),
    _entry("selfconcept-002", "psychology", "self-perception", "THEORETICAL_MODEL",
        "SELF_CONCEPT", "IS_INFLUENCED_BY", "CONTEXT",
        "A person's self-concept can vary with the social situation and context.",
        "Contextual influence does not mean that identity changes completely in every situation.",
        ("coms246-self-concept",), context="PSYCHOLOGY:SELF_PERCEPTION"),
    _entry("selfconcept-003", "psychology", "self-perception", "THEORETICAL_MODEL",
        "SELF_CONCEPT", "IS_INFLUENCED_BY", "INTERACTIONS_AND_OTHERS_REACTIONS",
        "Interactions with other people and their reactions can contribute to self-concept.",
        "One influence among several; other people do not determine a person's identity by themselves.",
        ("coms246-self-concept",), context="PSYCHOLOGY:SELF_PERCEPTION"),
    _entry("selfconcept-004", "psychology", "self-perception", "DEFINITION",
        "SELF_ESTEEM", "EVALUATES", "SELF_CONCEPT",
        "Self-esteem concerns the judgments and evaluations a person makes about their self-concept.",
        "A definition from interpersonal communication; it is not a measure of personal worth.",
        ("coms246-self-concept",), context="PSYCHOLOGY:SELF_PERCEPTION"),
    _entry("selfconcept-005", "psychology", "self-perception", "DEFINITION",
        "SELF_EFFICACY", "IS_JUDGMENT_ABOUT", "ABILITY_TO_PERFORM_A_TASK_IN_A_CONTEXT",
        "Self-efficacy concerns judgments about one's ability to perform a task in a particular context.",
        "Task- and context-specific belief; it is not a general measure of a person's value.",
        ("coms246-self-concept",), context="PSYCHOLOGY:SELF_PERCEPTION"),
    _entry("disclosure-001", "psychology", "self-disclosure", "DEFINITION",
        "SELF_DISCLOSURE", "IS", "PURPOSEFUL_DISCLOSURE_OF_PERSONAL_INFORMATION_TO_ANOTHER_PERSON",
        "Self-disclosure is the purposeful communication of personal information to another person.",
        "Not every message reveals personal information intentionally; the purpose of disclosure matters.",
        ("coms246-self-disclosure",), context="PSYCHOLOGY:INTERPERSONAL_COMMUNICATION"),
    _entry("disclosure-002", "psychology", "self-disclosure", "THEORETICAL_MODEL",
        "SELF_DISCLOSURE", "CAN_INCLUDE", "OBSERVATIONS_THOUGHTS_FEELINGS_AND_NEEDS",
        "Self-disclosure can include sharing observations, thoughts, feelings, and needs.",
        "These are broad categories described in the source; they are not an exhaustive taxonomy of all possible disclosures.",
        ("coms246-self-disclosure",), context="PSYCHOLOGY:INTERPERSONAL_COMMUNICATION"),
    _entry("disclosure-003", "psychology", "self-disclosure", "THEORETICAL_MODEL",
        "SELF_DISCLOSURE_PROCESS", "INVOLVES", "DISCLOSURE_RECEIVER_RESPONSE_AND_FURTHER_INTERPRETATION",
        "Self-disclosure is a reciprocal process in which a receiver's response can affect how the original speaker interprets the interaction.",
        "The process can influence later communication; a response does not guarantee a particular relationship outcome.",
        ("coms246-self-disclosure",), context="PSYCHOLOGY:INTERPERSONAL_COMMUNICATION"),
    _entry("emotion-communication-001", "psychology", "emotion-communication", "DEFINITION",
        "EMOTIONS", "INCLUDE", "PHYSIOLOGICAL_BEHAVIOURAL_AND_COMMUNICATIVE_REACTIONS",
        "Emotions can involve physiological, behavioural, and communicative reactions to stimuli that are cognitively processed.",
        "A multidimensional communication-studies definition; different theories emphasize different components.",
        ("coms246-emotions",), context="PSYCHOLOGY:EMOTION_COMMUNICATION"),
    _entry("emotion-communication-002", "psychology", "emotion-communication", "THEORETICAL_MODEL",
        "EMOTIONAL_EXPRESSIONS", "CAN_TRIGGER", "INTERPERSONAL_RESPONSES",
        "Another person's emotional expression can prompt an interpersonal response from an observer.",
        "Responses vary with relationship, context, culture, and individual differences.",
        ("coms246-emotions",), context="PSYCHOLOGY:EMOTION_COMMUNICATION"),
    _entry("emotion-communication-003", "psychology", "emotion-communication", "CULTURAL_OBSERVATION",
        "EMOTION_DISPLAY_RULES", "VARY_ACROSS", "CULTURAL_AND_HISTORICAL_CONTEXTS",
        "Norms about when and how emotions are displayed vary across cultural and historical contexts.",
        "Avoid assuming that one culture's emotional display rules apply universally.",
        ("coms246-emotions",), context="PSYCHOLOGY:EMOTION_COMMUNICATION"),
    _entry("emotion-communication-004", "psychology", "emotion-communication", "THEORETICAL_MODEL",
        "EMPATHY", "CAN_STRENGTHEN", "INTERPERSONAL_BONDS",
        "Empathy can support interpersonal bonds by helping a person share or understand another person's emotional state.",
        "Empathy is one possible contributor to connection; it does not guarantee agreement or identical feelings.",
        ("coms246-emotions",), context="PSYCHOLOGY:EMOTION_COMMUNICATION"),
    _entry("listening-001", "psychology", "listening", "DEFINITION",
        "LISTENING", "IS_LEARNED_PROCESS_OF", "RECEIVING_INTERPRETING_RECALLING_EVALUATING_AND_RESPONDING",
        "Listening is a learned process involving receiving, interpreting, recalling, evaluating, and responding to messages.",
        "The stages can overlap and recur; this is a model rather than a rigid sequence.",
        ("coms246-listening-process",), context="PSYCHOLOGY:LISTENING"),
    _entry("listening-002", "psychology", "listening", "DEFINITION",
        "HEARING", "IS_NOT_IDENTICAL_TO", "LISTENING",
        "Hearing is the physical reception of sensory stimuli, whereas listening involves processing and interpreting messages.",
        "A distinction in communication studies; the processes are related but not interchangeable.",
        ("coms246-listening-process",), context="PSYCHOLOGY:LISTENING"),
    _entry("listening-003", "psychology", "listening", "THEORETICAL_MODEL",
        "LISTENING", "HAS", "COGNITIVE_BEHAVIOURAL_AND_RELATIONAL_ELEMENTS",
        "Listening includes cognitive, behavioural, and relational elements.",
        "The elements interact and do not necessarily unfold in a linear sequence.",
        ("coms246-listening-process",), context="PSYCHOLOGY:LISTENING"),
    _entry("listening-004", "psychology", "listening", "THEORETICAL_MODEL",
        "ACTIVE_LISTENING", "CAN_INCLUDE", "PARAPHRASING_AND_CLARIFYING_QUESTIONS",
        "Active listening can include paraphrasing a message and asking clarifying questions.",
        "These are techniques for checking understanding, not proof that the listener has interpreted the message correctly.",
        ("coms246-listening-competence",), context="PSYCHOLOGY:LISTENING"),
    _entry("listening-005", "psychology", "listening", "THEORETICAL_MODEL",
        "EMPATHETIC_LISTENING", "CAN_SUPPORT", "OTHERS_AND_EXPAND_PERSPECTIVE",
        "Empathetic listening can provide emotional support and expose a listener to another person's perspective.",
        "Listening empathetically does not require agreeing with the speaker or accepting every claim as true.",
        ("coms246-listening-competence",), context="PSYCHOLOGY:LISTENING"),
    _entry("conflict-communication-001", "psychology", "conflict", "THEORETICAL_MODEL",
        "INTERPERSONAL_CONFLICT", "IS_NOT_INHERENTLY", "NEGATIVE",
        "Interpersonal conflict is not inherently negative; its effects depend partly on how it is managed.",
        "A general communication-studies position; some conflicts can still be harmful or unsafe.",
        ("coms246-conflict-deescalation",), context="PSYCHOLOGY:CONFLICT"),
    _entry("conflict-communication-002", "psychology", "conflict", "THEORETICAL_MODEL",
        "CONFLICT_MANAGEMENT_STYLES", "INCLUDE", "COMPETING_AVOIDING_ACCOMMODATING_COMPROMISING_AND_COLLABORATING",
        "A common framework distinguishes competing, avoiding, accommodating, compromising, and collaborating styles of conflict management.",
        "A descriptive framework, not a rule that one style is best in every situation.",
        ("coms246-conflict-styles",), context="PSYCHOLOGY:CONFLICT"),
    _entry("conflict-communication-003", "psychology", "conflict", "THEORETICAL_MODEL",
        "CONFLICT_MANAGEMENT_STYLE", "IS_INFLUENCED_BY", "CONTEXT_AND_LEARNING",
        "Conflict-management styles can be learned and are influenced by context.",
        "People may use different approaches in different relationships and situations.",
        ("coms246-conflict-styles",), context="PSYCHOLOGY:CONFLICT"),
    _entry("conflict-communication-004", "psychology", "conflict", "THEORETICAL_MODEL",
        "VALIDATION", "CAN_DEESCALATE", "CONFLICT_WITHOUT_REQUIRING_AGREEMENT",
        "Acknowledging another person's perspective can help de-escalate conflict without requiring agreement.",
        "Validation means showing that the other person's perspective has been heard; it does not mean conceding the dispute.",
        ("coms246-conflict-deescalation",), context="PSYCHOLOGY:CONFLICT"),
    _entry("conflict-communication-005", "psychology", "conflict", "THEORETICAL_MODEL",
        "CRITICISM", "CAN_TRIGGER", "INTERPERSONAL_CONFLICT",
        "Criticism can trigger or intensify interpersonal conflict.",
        "A possible trigger, not an inevitable cause of every disagreement.",
        ("coms246-conflict-deescalation",), context="PSYCHOLOGY:CONFLICT"),
    _entry("conflict-communication-006", "psychology", "conflict", "DEFINITION",
        "CUMULATIVE_ANNOYANCE", "IS", "FRUSTRATION_BUILDING_OVER_TIME",
        "Cumulative annoyance is frustration that builds over time and can contribute to a later conflict.",
        "A conflict pattern described in interpersonal communication; not every delayed response indicates cumulative annoyance.",
        ("coms246-conflict-deescalation",), context="PSYCHOLOGY:CONFLICT"),
    _entry("conflict-communication-007", "psychology", "conflict", "THEORETICAL_MODEL",
        "INFORMATION_EXCHANGE", "CAN_SUPPORT", "CONFLICT_MANAGEMENT",
        "Exchanging information and clarifying perspectives can support more effective conflict management.",
        "Information exchange can improve understanding but does not guarantee agreement or resolution.",
        ("coms246-conflict-deescalation",), context="PSYCHOLOGY:CONFLICT"),
    _entry("relationship-communication-001", "psychology", "relationships", "DEFINITION",
        "PERSONAL_RELATIONSHIPS", "MEET", "EMOTIONAL_RELATIONAL_AND_INSTRUMENTAL_NEEDS",
        "Personal relationships are close and interdependent and can meet emotional, relational, and practical needs.",
        "A communication-studies category; it is not a judgment about the value of other relationship types.",
        ("coms246-relationship-foundations",), context="PSYCHOLOGY:RELATIONSHIPS"),
    _entry("relationship-communication-002", "psychology", "relationships", "DEFINITION",
        "SOCIAL_RELATIONSHIPS", "TEND_TO_HAVE", "LESS_CLOSENESS_AND_INTERDEPENDENCE",
        "Social relationships generally involve less closeness and interdependence than personal relationships.",
        "A broad classification; the boundaries between relationship types can vary.",
        ("coms246-relationship-foundations",), context="PSYCHOLOGY:RELATIONSHIPS"),
    _entry("relationship-communication-003", "psychology", "relationships", "THEORETICAL_MODEL",
        "RELATIONSHIP_DEVELOPMENT", "CAN_INCLUDE", "COMING_TOGETHER_AND_COMING_APART_STAGES",
        "One communication model describes relationships through stages of coming together and coming apart.",
        "A model for understanding relationship change; not every relationship follows all stages.",
        ("coms246-relationship-foundations",), context="PSYCHOLOGY:RELATIONSHIPS"),
    _entry("relationship-communication-004", "psychology", "relationships", "THEORETICAL_MODEL",
        "RELATIONSHIP_STAGES", "DO_NOT_ALWAYS_OCCUR_IN", "A_FIXED_SEQUENCE",
        "Relationship stages do not always occur in a fixed or linear sequence.",
        "The source explicitly cautions that relationships vary and can move between stages.",
        ("coms246-relationship-foundations",), context="PSYCHOLOGY:RELATIONSHIPS"),
    _entry("friendship-communication-001", "psychology", "friendship", "DEFINITION",
        "FRIENDSHIP", "IS", "VOLUNTARY_INTERPERSONAL_RELATIONSHIP_WITH_MUTUAL_INFLUENCE",
        "Friendship is commonly described as a voluntary interpersonal relationship in which two people mutually influence one another.",
        "A broad communication-studies definition; friendship forms and expectations vary.",
        ("coms246-friendship",), context="PSYCHOLOGY:FRIENDSHIP"),
    _entry("friendship-communication-002", "psychology", "friendship", "THEORETICAL_MODEL",
        "FRIENDSHIPS", "CAN_MOVE_THROUGH", "FORMATION_MAINTENANCE_AND_DISSOLUTION",
        "Friendships can change through formation, maintenance, and deterioration or dissolution.",
        "These processes are not necessarily linear, and friendships vary in closeness over time.",
        ("coms246-friendship",), context="PSYCHOLOGY:FRIENDSHIP"),
    _entry("family-communication-001", "psychology", "family-communication", "THEORETICAL_MODEL",
        "FAMILY_DEFINITIONS", "CAN_BE", "STRUCTURAL_TASK_ORIENTED_OR_TRANSACTIONAL",
        "Communication studies describes structural, task-oriented, and transactional approaches to defining family.",
        "These are analytical categories, not mutually exclusive definitions accepted by every person or institution.",
        ("coms246-family-communication",), context="PSYCHOLOGY:FAMILY_COMMUNICATION"),
    _entry("family-communication-002", "psychology", "family-communication", "THEORETICAL_MODEL",
        "FAMILY_RITUALS", "INCLUDE", "PATTERNED_INTERACTIONS_TRADITIONS_AND_CELEBRATIONS",
        "Family rituals can include patterned interactions, traditions, and celebrations.",
        "Examples and meanings vary among families and cultural contexts.",
        ("coms246-family-communication",), context="PSYCHOLOGY:FAMILY_COMMUNICATION"),
    _entry("family-communication-003", "psychology", "family-communication", "DEFINITION",
        "FAMILY_CONVERSATION_ORIENTATION", "IS", "DEGREE_OF_OPEN_AND_FREQUENT_FAMILY_COMMUNICATION",
        "Family conversation orientation describes the degree to which family members are encouraged to communicate openly and frequently.",
        "One dimension of family communication climate; it does not by itself determine whether a family is healthy or unhealthy.",
        ("coms246-family-communication",), context="PSYCHOLOGY:FAMILY_COMMUNICATION"),

    # Family systems, socialization, parenting, and family engagement.
    _entry("development-systems-001", "humanities", "development-systems", "THEORETICAL_MODEL",
        "BIOECOLOGICAL_SYSTEMS_THEORY", "EXPLAINS_DEVELOPMENT_THROUGH", "INTERACTING_ENVIRONMENTAL_CONTEXTS",
        "Bioecological systems theory explains development through interactions between a person and multiple environmental contexts.",
        "A developmental model; it does not reduce development to environment alone.",
        ("cfc-family-theories",), context="HUMAN:DEVELOPMENT_SYSTEMS"),
    _entry("development-systems-002", "humanities", "development-systems", "DEFINITION",
        "MICROSYSTEM", "INCLUDES", "DIRECT_SETTINGS_AND_RELATIONSHIPS_SUCH_AS_FAMILY_PEERS_AND_SCHOOL",
        "A microsystem includes settings and relationships with which a developing person interacts directly, such as family, peers, and school.",
        "Bioecological model; the specific settings differ between individuals.",
        ("cfc-family-theories",), context="HUMAN:DEVELOPMENT_SYSTEMS"),
    _entry("development-systems-003", "humanities", "development-systems", "DEFINITION",
        "MESOSYSTEM", "DESCRIBES", "INTERACTIONS_BETWEEN_A_PERSONS_MICROSYSTEM_SETTINGS",
        "The mesosystem concerns relationships between settings in a person's microsystem, such as connections between home and school.",
        "Bioecological model; examples are illustrative rather than exhaustive.",
        ("cfc-family-theories",), context="HUMAN:DEVELOPMENT_SYSTEMS"),
    _entry("development-systems-004", "humanities", "development-systems", "DEFINITION",
        "EXOSYSTEM", "INCLUDES", "INSTITUTIONS_THAT_INDIRECTLY_AFFECT_A_PERSONS_SETTINGS",
        "The exosystem includes institutions and settings that can affect a developing person indirectly.",
        "Bioecological model; the person may not participate directly in the settings described.",
        ("cfc-family-theories",), context="HUMAN:DEVELOPMENT_SYSTEMS"),
    _entry("development-systems-005", "humanities", "development-systems", "DEFINITION",
        "MACROSYSTEM", "INCLUDES", "CULTURAL_VALUES_AND_BELIEFS_SHAPING_INSTITUTIONS",
        "The macrosystem includes broader cultural values and beliefs that shape institutions and social settings.",
        "Bioecological model; cultural patterns vary and change.",
        ("cfc-family-theories",), context="HUMAN:DEVELOPMENT_SYSTEMS"),
    _entry("development-systems-006", "humanities", "development-systems", "DEFINITION",
        "CHRONOSYSTEM", "LOCATES_DEVELOPMENT_WITHIN", "HISTORICAL_AND_TEMPORAL_CONTEXT",
        "The chronosystem places development within a historical and temporal context.",
        "Bioecological model; historical conditions and social policies can change over time.",
        ("cfc-family-theories",), context="HUMAN:DEVELOPMENT_SYSTEMS"),
    _entry("family-systems-001", "humanities", "family-systems", "THEORETICAL_MODEL",
        "FAMILY_SYSTEMS_THEORY", "MODELS_FAMILY_AS", "A_COMPLEX_DYNAMIC_INTERDEPENDENT_SYSTEM",
        "Family systems theory models a family as a complex, dynamic system of interdependent members and subsystems.",
        "A theoretical framework; it does not imply that all families have the same structure.",
        ("cfc-family-theories", "cfc-family-diversity"), context="HUMAN:FAMILY_SYSTEMS"),
    _entry("family-systems-002", "humanities", "family-systems", "THEORETICAL_MODEL",
        "CHANGE_IN_ONE_FAMILY_MEMBERS_ROLE", "CAN_AFFECT", "OTHER_MEMBERS_ROLES_AND_EXPECTATIONS",
        "A change in one family member's role can lead other members to adjust their own roles and expectations.",
        "Family systems model; the direction and magnitude of change vary by family.",
        ("cfc-family-theories", "cfc-family-diversity"), context="HUMAN:FAMILY_SYSTEMS"),
    _entry("family-systems-003", "humanities", "family-systems", "DEFINITION",
        "FAMILY_BOUNDARIES", "DISTINGUISH", "EMOTIONAL_PSYCHOLOGICAL_OR_PHYSICAL_SEPARATENESS",
        "Family systems theory uses boundaries to describe emotional, psychological, or physical separateness between individuals, roles, and subsystems.",
        "The concept is theoretical and should not be used to diagnose a family from isolated observations.",
        ("cfc-family-theories",), context="HUMAN:FAMILY_SYSTEMS"),
    _entry("socialization-006", "humanities", "socialization", "DEFINITION",
        "SOCIALIZATION", "INVOLVES", "INTERNALIZING_SOCIETAL_NORMS_AND_IDEAS",
        "Socialization involves learning and internalizing the norms and ideas of a society.",
        "Socialization is ongoing and involves multiple people, institutions, and contexts.",
        ("cfc-agents-socialization",), context="HUMAN:SOCIALIZATION"),
    _entry("socialization-007", "humanities", "socialization", "THEORETICAL_MODEL",
        "SOCIALIZATION", "CAN_BE_INFLUENCED_BY", "FAMILY_PEERS_SCHOOLS_WORKPLACES_GOVERNMENT_AND_MASS_MEDIA",
        "Family, peers, schools, workplaces, government, and mass media can all act as agents of socialization.",
        "The relative influence of each agent varies across people, places, and stages of life.",
        ("cfc-agents-socialization",), context="HUMAN:SOCIALIZATION"),
    _entry("family-005", "humanities", "family", "CULTURAL_OBSERVATION",
        "FAMILY_FORMS", "VARY_ACROSS", "TIME_AND_PLACE",
        "Family forms vary across historical periods and cultural settings.",
        "Comparative observation; no single family structure is treated as universal.",
        ("cfc-family-diversity",), context="HUMAN:FAMILY"),
    _entry("parenting-001", "humanities", "parenting", "DEFINITION",
        "PARENTING_STYLE", "DESCRIBES", "A_BROAD_PATTERN_OF_PARENTING_BEHAVIOURS",
        "Parenting style describes a broad pattern of parenting behaviours rather than one isolated action.",
        "A research construct for describing patterns; it is not a diagnosis of a parent or child.",
        ("cfc-parenting-styles",), context="HUMAN:PARENTING"),
    _entry("parenting-002", "humanities", "parenting", "THEORETICAL_MODEL",
        "PARENTING_STYLE", "IS_DESCRIBED_USING", "RESPONSIVENESS_AND_DEMANDINGNESS",
        "A common parenting-style framework describes patterns through responsiveness and demandingness.",
        "A typology used in developmental research; other dimensions and cultural contexts may also matter.",
        ("cfc-parenting-styles",), context="HUMAN:PARENTING"),
    _entry("parenting-003", "humanities", "parenting", "THEORETICAL_MODEL",
        "AUTHORITATIVE_PARENTING", "COMBINES", "HIGH_RESPONSIVENESS_AND_HIGH_DEMANDINGNESS",
        "In the Baumrind typology, authoritative parenting combines relatively high responsiveness with relatively high demandingness.",
        "A descriptive research category; it is not a universal prescription for every family or culture.",
        ("cfc-parenting-styles",), context="HUMAN:PARENTING"),
    _entry("parenting-004", "humanities", "parenting", "THEORETICAL_MODEL",
        "AUTHORITARIAN_PARENTING", "COMBINES", "HIGH_DEMANDINGNESS_AND_LOWER_RESPONSIVENESS",
        "In the Baumrind typology, authoritarian parenting combines relatively high demandingness with lower responsiveness.",
        "A descriptive research category; avoid inferring a parent's overall character from one behaviour.",
        ("cfc-parenting-styles",), context="HUMAN:PARENTING"),
    _entry("parenting-005", "humanities", "parenting", "THEORETICAL_MODEL",
        "PERMISSIVE_OR_INDULGENT_PARENTING", "COMBINES", "HIGH_RESPONSIVENESS_AND_LOWER_DEMANDINGNESS",
        "In the common parenting-style typology, permissive or indulgent parenting combines higher responsiveness with lower demandingness.",
        "A descriptive research category; family practices and meanings vary across contexts.",
        ("cfc-parenting-styles",), context="HUMAN:PARENTING"),
    _entry("parenting-006", "humanities", "parenting", "THEORETICAL_MODEL",
        "UNINVOLVED_PARENTING", "COMBINES", "LOWER_RESPONSIVENESS_AND_LOWER_DEMANDINGNESS",
        "In the common parenting-style typology, uninvolved parenting is characterized by relatively low responsiveness and demandingness.",
        "A research category; it should not be used to label a family from limited observations.",
        ("cfc-parenting-styles",), context="HUMAN:PARENTING"),
    _entry("parenting-007", "humanities", "parenting", "METHODOLOGICAL_LIMIT",
        "PARENTING_STYLE_TYPOLOGY", "DESCRIBES", "NORMAL_VARIATION_IN_PARENTING_PATTERNS",
        "The parenting-style typology was designed to describe patterns of ordinary variation, not to classify abuse or neglect.",
        "The source explicitly distinguishes the research typology from abusive or neglectful parenting.",
        ("cfc-parenting-styles",), context="HUMAN:PARENTING"),
    _entry("parenting-008", "humanities", "parenting", "EMPIRICAL_SUMMARY",
        "PARENTING_STYLE", "IS_ASSOCIATED_WITH", "CHILD_SOCIAL_ACADEMIC_AND_PSYCHOSOCIAL_OUTCOMES",
        "Research has examined associations between parenting styles and children's social competence, academic performance, psychosocial development, and behaviour.",
        "Associations vary across samples and contexts; this does not establish that one style causes every outcome.",
        ("cfc-parenting-styles",), context="HUMAN:PARENTING"),
    _entry("parenting-009", "humanities", "parenting", "THEORETICAL_MODEL",
        "PARENTING", "IS_INFLUENCED_BY", "PARENT_CHILD_AND_SOCIOCULTURAL_CHARACTERISTICS",
        "Parenting is influenced by characteristics of parents, children, and their wider social and cultural context.",
        "A multi-factor model; no single characteristic determines how a parent behaves.",
        ("cfc-parenting-styles",), context="HUMAN:PARENTING"),
    _entry("parenting-010", "humanities", "parenting", "THEORETICAL_MODEL",
        "PARENT_CHILD_RELATIONSHIP", "IS_BIDIRECTIONAL_IN_THAT", "CHILDREN_AND_PARENTS_INFLUENCE_EACH_OTHER",
        "Parent-child relationships are bidirectional: children can influence parents as well as parents influencing children.",
        "A developmental model; influence is reciprocal and does not imply equal power or responsibility.",
        ("cfc-parenting-styles",), context="HUMAN:PARENTING"),
    _entry("family-engagement-001", "humanities", "family-engagement", "THEORETICAL_MODEL",
        "FAMILY_PROGRAM_PARTNERSHIPS", "ARE_CHARACTERIZED_BY", "TRUST_SHARED_VALUES_TWO_WAY_COMMUNICATION_AND_MUTUAL_RESPECT",
        "Strong family-program partnerships are characterized by trust, shared values, ongoing two-way communication, mutual respect, and attention to each party's needs.",
        "A model for early-learning and family-support settings; it should not be generalized into a claim that all families have identical needs.",
        ("cfc-family-partnerships",), context="HUMAN:FAMILY_ENGAGEMENT"),
    _entry("family-engagement-002", "humanities", "family-engagement", "DEFINITION",
        "FAMILY_ENGAGEMENT", "INVOLVES", "ACTIVE_COLLABORATION_BETWEEN_FAMILIES_AND_PROGRAMS",
        "Family engagement involves active collaboration between families and programs rather than only one-way attendance or participation.",
        "The distinction is used in early-childhood education and family-support practice.",
        ("cfc-family-partnerships",), context="HUMAN:FAMILY_ENGAGEMENT"),
    _entry("family-engagement-003", "humanities", "family-engagement", "THEORETICAL_MODEL",
        "FAMILY_MEMBERS", "HAVE", "AN_IMPORTANT_ROLE_IN_CHILDREN_LIVES_AND_DEVELOPMENT",
        "Family members and primary caregivers have an important role in children's lives, learning, and development.",
        "A general family-engagement principle; family structures and caregiving arrangements vary.",
        ("cfc-family-partnerships",), context="HUMAN:FAMILY_ENGAGEMENT"),
    _entry("family-engagement-004", "humanities", "family-engagement", "THEORETICAL_MODEL",
        "FAMILY_INPUT", "CAN_INFORM", "PROGRAM_PLANNING_AND_DECISIONS",
        "Inviting family input can help inform decisions and planning in programs that support children and families.",
        "A collaborative practice; the relevant program remains responsible for its professional and legal duties.",
        ("cfc-family-partnerships",), context="HUMAN:FAMILY_ENGAGEMENT"),
    _entry("family-engagement-005", "humanities", "family-engagement", "THEORETICAL_MODEL",
        "FAMILY_ENGAGEMENT", "SHOULD_CONSIDER", "HOME_LANGUAGE_AND_CULTURAL_CONTEXT",
        "Family-engagement practices should be responsive to families' home languages and cultural contexts.",
        "A practice principle; it does not assume that all members of a cultural group share the same preferences.",
        ("cfc-family-partnerships",), context="HUMAN:FAMILY_ENGAGEMENT"),
    _entry("family-engagement-006", "humanities", "family-engagement", "THEORETICAL_MODEL",
        "FAMILIES", "HAVE", "KNOWLEDGE_AND_EXPERTISE_ABOUT_THEIR_CHILD_AND_FAMILY",
        "Families have knowledge and expertise about their own children and family circumstances.",
        "A strengths-based partnership principle; professional expertise and family knowledge can complement one another.",
        ("cfc-strengths-based",), context="HUMAN:FAMILY_ENGAGEMENT"),
    _entry("family-engagement-007", "humanities", "family-engagement", "THEORETICAL_MODEL",
        "STRENGTHS_BASED_ATTITUDE", "BEGINS_WITH", "FAMILY_STRENGTHS_AND_CAPACITIES",
        "A strengths-based approach begins by recognizing family strengths, capacities, and resources rather than focusing only on deficits.",
        "A practice orientation; recognizing strengths does not require ignoring real difficulties or support needs.",
        ("cfc-strengths-based",), context="HUMAN:FAMILY_ENGAGEMENT"),
    _entry("family-engagement-008", "humanities", "family-engagement", "THEORETICAL_MODEL",
        "RELATIONSHIP_BASED_PRACTICE", "INCLUDES", "REFLECTING_ON_THE_FAMILY_PERSPECTIVE",
        "Relationship-based practice includes making space for and reflecting on the family's perspective.",
        "A practice framework; it does not require accepting every interpretation as fact.",
        ("cfc-strengths-based",), context="HUMAN:FAMILY_ENGAGEMENT"),
    _entry("family-engagement-009", "humanities", "family-engagement", "THEORETICAL_MODEL",
        "RELATIONSHIP_BASED_PRACTICE", "FOCUSES_ON", "THE_FAMILY_CHILD_RELATIONSHIP",
        "Relationship-based practice emphasizes the importance of the relationship between a child and their family.",
        "A practice framework for family-support settings; individual family needs differ.",
        ("cfc-strengths-based",), context="HUMAN:FAMILY_ENGAGEMENT"),
    _entry("family-engagement-010", "humanities", "family-engagement", "THEORETICAL_MODEL",
        "STRENGTHS_BASED_COMMUNICATION", "SHARES", "GENUINE_SPECIFIC_OBSERVATIONS_OF_STRENGTHS",
        "Strengths-based communication includes sharing genuine, specific observations about a child's abilities and positive interactions.",
        "An example practice; observations should remain accurate, respectful, and context-aware.",
        ("cfc-strengths-based",), context="HUMAN:FAMILY_ENGAGEMENT"),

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
