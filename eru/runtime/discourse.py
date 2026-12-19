"""
discourse.py
------------
Temporary, inspectable working context for short multi-sentence passages.

This layer sits above the existing sentence parser.  It does not write to
KnowledgeGraph or MemoryStore: context is a scratch space for resolving
references while a passage is being interpreted.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re

from eru.contracts.context import ContextFact, InformationNeed, RelevanceEvidence
from eru.language.concepts import normalize_phrase, normalize_verb
from eru.language.parser import Triple, parse


PRONOUNS = {
    "it": ("singular", "neutral"),
    "he": ("singular", "masculine"),
    "she": ("singular", "feminine"),
    "they": ("plural", "neutral"),
    "them": ("plural", "neutral"),
    "this": ("singular", "neutral"),
    "that": ("singular", "neutral"),
}


@dataclass
class EntityMention:
    concept: str
    surface: str
    grammatical_role: str
    sentence_index: int
    explicit: bool = True


@dataclass
class DiscourseRelation:
    from_sentence: int
    to_sentence: int
    relation: str
    marker: str | None
    evidence: str

    def explain(self) -> str:
        marker = f' marker="{self.marker}"' if self.marker else ""
        return (
            f"Sentence {self.from_sentence} {self.relation} "
            f"sentence {self.to_sentence}{marker} ({self.evidence})"
        )


@dataclass
class ReferenceCandidate:
    concept: str
    score: float
    reasons: list[str] = field(default_factory=list)
    kind: str = "entity"  # entity | fact
    fact: ContextFact | None = None


@dataclass
class ReferenceResolution:
    surface: str
    status: str  # RESOLVED | AMBIGUOUS | UNKNOWN
    candidates: list[ReferenceCandidate]
    chosen: str | None = None
    kind: str = "entity"

    def explain(self) -> str:
        lines = [
            f"{self.surface} -> {self.chosen or '(unresolved)'} "
            f"[{self.status}, {self.kind}]"
        ]
        for candidate in self.candidates:
            target = candidate.concept
            if candidate.kind == "fact" and candidate.fact is not None:
                target = str(candidate.fact.triple)
            lines.append(
                f"  {target}: {candidate.score:.2f} "
                f"({'; '.join(candidate.reasons)})"
            )
        return "\n".join(lines)


@dataclass
class ContextualMeaning:
    sentence: str
    sentence_index: int
    triple: Triple | None
    raw_triple: Triple | None
    references: list[ReferenceResolution]
    relevant_facts: list[ContextFact]
    discourse_relation: DiscourseRelation | None
    trace: list[str]

    def explain(self) -> str:
        lines = [f"Sentence {self.sentence_index}: {self.sentence}"]
        lines.append(f"  Raw meaning: {self.raw_triple or '(none)'}")
        lines.append(f"  Contextual meaning: {self.triple or '(none)'}")
        if self.relevant_facts:
            lines.append("  Relevant context:")
            lines.extend(f"    {fact.triple} (sentence {fact.sentence_index})"
                         for fact in self.relevant_facts)
        if self.discourse_relation:
            lines.append(f"  Discourse: {self.discourse_relation.explain()}")
        lines.extend(f"  {line}" for line in self.trace)
        return "\n".join(lines)


def split_sentences(text: str) -> list[str]:
    """Split a short passage without changing any sentence content."""
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", text) if part.strip()]


class WorkingContext:
    """A passage-scoped entity and reference context.

    The context intentionally has no graph or fact store.  It retains
    mentions and contextual interpretations only, and can be reset at any
    time.
    """

    def __init__(self) -> None:
        self.entities: list[EntityMention] = []
        self.facts: list[ContextFact] = []
        self.discourse_relations: list[DiscourseRelation] = []
        self.history: list[ContextualMeaning] = []
        self._sentence_index = 0

    def reset(self) -> None:
        self.entities.clear()
        self.facts.clear()
        self.discourse_relations.clear()
        self.history.clear()
        self._sentence_index = 0

    def process(self, passage: str) -> list[ContextualMeaning]:
        return [self.process_sentence(sentence) for sentence in split_sentences(passage)]

    def process_sentence(self, sentence: str) -> ContextualMeaning:
        self._sentence_index += 1
        relation, parse_sentence = self._relation_for(sentence)
        raw_triple = parse(parse_sentence)
        used_fallback = False
        if raw_triple is None:
            raw_triple = _fallback_svo(parse_sentence)
            used_fallback = raw_triple is not None
        references: list[ReferenceResolution] = []
        parse_label = "fallback SVO structure" if used_fallback else "seed grammar"
        trace = [f"INPUT: {sentence}", f"RAW PARSE ({parse_label}): {raw_triple or '(none)'}"]
        if relation:
            self.discourse_relations.append(relation)
            trace.append(f"DISCOURSE: {relation.explain()}")

        contextual_triple = raw_triple
        relevant_facts: list[ContextFact] = []
        if raw_triple is not None:
            subject_surface = _subject_surface(parse_sentence, raw_triple)
            pronoun = subject_surface.lower()
            if pronoun in PRONOUNS:
                if pronoun == "this":
                    resolution = self.resolve_fact(sentence)
                    relevant_facts = [
                        candidate.fact for candidate in resolution.candidates
                        if candidate.fact is not None
                    ]
                else:
                    relevant_facts = self.retrieve()
                    resolution = self.resolve(pronoun)
                references.append(resolution)
                if resolution.status == "RESOLVED":
                    if resolution.kind == "entity":
                        contextual_triple = Triple(
                            subject=resolution.chosen,
                            relation=raw_triple.relation,
                            obj=raw_triple.obj,
                            fourth_component=raw_triple.fourth_component,
                            fourth_role=raw_triple.fourth_role,
                            modifier=raw_triple.modifier,
                        )
                        trace.append(f"CONTEXT: {resolution.chosen} selected for {pronoun}")
                    else:
                        contextual_triple = None
                        trace.append(
                            f"CONTEXT: prior fact selected for {pronoun}; "
                            "sentence meaning remains unresolved"
                        )
                else:
                    contextual_triple = None
                    trace.append(f"CONTEXT: {resolution.status.lower()} reference; meaning withheld")

            if contextual_triple is not None:
                relevant_facts = relevant_facts or self.retrieve(contextual_triple.subject)
                self._record_triple_mentions(parse_sentence, contextual_triple)
                self.facts.append(ContextFact(contextual_triple, sentence, self._sentence_index))
            else:
                # Do not let an unresolved pronoun create a new entity or
                # fact candidate from its raw, unresolved surface form.
                if pronoun not in PRONOUNS:
                    self._record_triple_mentions(parse_sentence, raw_triple)

        result = ContextualMeaning(
            sentence=sentence,
            sentence_index=self._sentence_index,
            triple=contextual_triple,
            raw_triple=raw_triple,
            references=references,
            relevant_facts=relevant_facts,
            discourse_relation=relation,
            trace=trace,
        )
        self.history.append(result)
        return result

    def resolve(self, pronoun: str) -> ReferenceResolution:
        number, _ = PRONOUNS[pronoun.lower()]
        candidates: list[ReferenceCandidate] = []
        seen: set[str] = set()
        topic = self._topic_concept()
        for age, mention in enumerate(reversed(self.entities)):
            if mention.concept in seen:
                continue
            seen.add(mention.concept)
            mention_number = _surface_number(mention.surface)
            if mention_number != number:
                continue
            score = max(0.1, 1.0 - age * 0.1)
            reasons = [f"recent mention (age {age})"]
            if mention.grammatical_role == "subject":
                score += 0.2
                reasons.append("previous subject")
            else:
                score -= 0.15
                reasons.append("previous object")
            if sum(existing.concept == mention.concept for existing in self.entities) > 1:
                score += 0.1
                reasons.append("reintroduced topic")
            if mention.concept == topic:
                score += 0.45
                reasons.append("current discourse topic")
            related_fact_count = sum(
                fact.triple.subject == mention.concept
                or fact.triple.obj == mention.concept
                for fact in self.facts
            )
            if related_fact_count:
                score += min(0.15, related_fact_count * 0.05)
                reasons.append(f"{related_fact_count} related contextual fact(s)")
            candidates.append(ReferenceCandidate(mention.concept, round(score, 2), reasons))

        candidates.sort(key=lambda item: item.score, reverse=True)
        if not candidates:
            return ReferenceResolution(pronoun, "UNKNOWN", [])
        if len(candidates) == 1 or candidates[0].score - candidates[1].score > 0.4:
            return ReferenceResolution(
                pronoun, "RESOLVED", candidates, candidates[0].concept, "entity"
            )
        return ReferenceResolution(pronoun, "AMBIGUOUS", candidates, kind="entity")

    def resolve_fact(self, sentence: str) -> ReferenceResolution:
        """Resolve ``this`` against recent established meanings, not nouns."""
        candidates = []
        causal_continuation = bool(re.search(r"\bmake(?:s|d)?\b", sentence.lower()))
        for age, fact in enumerate(reversed(self.facts[-5:])):
            score = max(0.1, 1.0 - age * 0.1)
            reasons = [f"recent fact (age {age})", "semantic continuity"]
            if fact.triple.relation == "HAS_PROPERTY":
                if causal_continuation:
                    score += 0.35
                    reasons.append("property-bearing idea supports causal continuation")
            candidates.append(ReferenceCandidate(
                concept=f"FACT_{fact.sentence_index}",
                score=round(score, 2),
                reasons=reasons,
                kind="fact",
                fact=fact,
            ))
        candidates.sort(key=lambda item: item.score, reverse=True)
        if not candidates:
            return ReferenceResolution("this", "UNKNOWN", [], kind="fact")
        if len(candidates) == 1 or candidates[0].score - candidates[1].score > 0.4:
            return ReferenceResolution(
                "this", "RESOLVED", candidates, candidates[0].concept, "fact"
            )
        return ReferenceResolution("this", "AMBIGUOUS", candidates, kind="fact")

    def _topic_concept(self) -> str | None:
        """Return a repeated explicit subject, if one clearly exists."""
        counts: dict[str, int] = {}
        for mention in self.entities:
            if mention.explicit and mention.grammatical_role == "subject":
                counts[mention.concept] = counts.get(mention.concept, 0) + 1
        if not counts:
            return None
        ranked = sorted(counts.items(), key=lambda item: item[1], reverse=True)
        if len(ranked) == 1 and ranked[0][1] >= 2:
            return ranked[0][0]
        if len(ranked) > 1 and ranked[0][1] >= 2 and ranked[0][1] > ranked[1][1]:
            return ranked[0][0]
        return None

    def retrieve(self, concept: str | None = None, limit: int = 5) -> list[ContextFact]:
        """Return recent facts relevant to a concept, newest first.

        This is intentionally a transparent linear retrieval baseline. The
        relevance reasons remain inspectable before an index/cache is needed.
        """
        facts = self.facts
        if concept:
            facts = [fact for fact in facts
                     if concept in {
                         fact.triple.subject,
                         fact.triple.obj,
                         fact.triple.fourth_component,
                         fact.triple.modifier,
                     }]
        return list(reversed(facts[-limit:]))

    def retrieve_relevant(
        self,
        entity: str | None = None,
        relation: str | None = None,
        current: Triple | None = None,
        limit: int | None = None,
    ) -> list[RelevanceEvidence]:
        """Rank retained facts without removing any from working context.

        Relevance is deliberately additive and inspectable: direct entity
        matches dominate, shared entities and relation continuity contribute
        smaller signals, and recency only breaks otherwise similar cases.
        """
        query_entities = {value for value in (
            entity,
            current.subject if current else None,
            current.obj if current else None,
            current.fourth_component if current else None,
            current.modifier if current else None,
        ) if value}
        query_relation = relation or (current.relation if current else None)
        ranked: list[RelevanceEvidence] = []
        for age, fact in enumerate(reversed(self.facts)):
            fact_entities = {
                value
                for value in (
                    fact.triple.subject,
                    fact.triple.obj,
                    fact.triple.fourth_component,
                    fact.triple.modifier,
                )
                if value is not None
            }
            reasons: list[str] = []
            score = 0.0
            matched = query_entities & fact_entities
            if entity and entity in fact_entities:
                score += 1.0
                reasons.append(f"subject/object matches {entity}")
            elif entity:
                reasons.append(f"subject/object matches {entity}: no")
            if matched and not (entity and entity in fact_entities):
                score += 0.45
                reasons.append(f"shares entity {sorted(matched)[0]}")
            elif query_entities and not matched:
                reasons.append("shared entity: no")
            if query_relation and fact.triple.relation == query_relation:
                score += 0.3
                reasons.append(f"relation matches {query_relation}")
            elif query_relation:
                reasons.append(f"relation matches {query_relation}: no")
            if score == 0:
                continue
            recency = round(max(0.0, 0.2 - age * 0.02), 2)
            if recency:
                score += recency
                reasons.append(f"recency +{recency:.2f}")
            if score > 0:
                ranked.append(RelevanceEvidence(fact, round(score, 2), reasons))
        ranked.sort(key=lambda item: (-item.score, -item.fact.sentence_index))
        return ranked if limit is None else ranked[:limit]

    def explain_relevance(
        self, entity: str | None = None, relation: str | None = None,
        current: Triple | None = None, limit: int | None = None,
    ) -> str:
        evidence = self.retrieve_relevant(entity, relation, current, limit)
        if not evidence:
            return "(no relevant contextual facts found)"
        return "\n".join(item.explain() for item in evidence)

    def retrieve_for_query(
        self, query: InformationNeed, limit: int | None = None
    ) -> list[RelevanceEvidence]:
        """Measure retrieval for an information need using existing signals."""
        return self.retrieve_relevant(
            entity=query.subject,
            relation=query.relation,
            current=query.as_triple(),
            limit=limit,
        )

    def _relation_for(self, sentence: str) -> tuple[DiscourseRelation | None, str]:
        """Detect only explicit sentence connectives; never infer a link."""
        stripped = sentence.strip()
        lower = stripped.lower()
        markers = (
            ("in other words", "RESTATEMENT", "explicit restatement marker"),
            ("therefore", "CONSEQUENCE", "explicit consequence marker"),
            ("consequently", "CONSEQUENCE", "explicit consequence marker"),
            ("however", "CONTRAST", "explicit contrast marker"),
            ("but", "CONTRAST", "explicit contrast marker"),
            ("then", "SEQUENCE", "explicit sequence marker"),
        )
        for marker, relation, evidence in markers:
            if lower.startswith(marker):
                remainder = stripped[len(marker):].lstrip(" ,;:")
                if self._sentence_index > 1:
                    return (
                        DiscourseRelation(
                            self._sentence_index - 1, self._sentence_index,
                            relation, marker, evidence,
                        ),
                        remainder,
                    )
                return None, remainder

        because = re.search(r"\bbecause\b", lower)
        if because and self._sentence_index > 1:
            # The clause after "because" is the stated cause of the
            # preceding/current main clause.
            return (
                DiscourseRelation(
                    self._sentence_index, self._sentence_index - 1,
                    "CAUSE", "because", "explicit causal marker",
                ),
                stripped,
            )
        return None, stripped

    def _record_triple_mentions(
        self, sentence: str, triple: Triple, record_pronoun: bool = True
    ) -> None:
        subject_surface = _subject_surface(sentence, triple)
        if record_pronoun or subject_surface.lower() not in PRONOUNS:
            self.entities.append(EntityMention(
                triple.subject, subject_surface, "subject", self._sentence_index,
                explicit=subject_surface.lower() not in PRONOUNS,
            ))
        if len(re.findall(r"[A-Za-z']+", sentence)) < 3:
            return
        if triple.relation not in {"IS_A", "HAS_PROPERTY", "CAN", "WILL", "MUST", "MIGHT"}:
            self.entities.append(EntityMention(
                triple.obj, triple.obj, "object", self._sentence_index, explicit=True,
            ))


def _subject_surface(sentence: str, triple: Triple) -> str:
    """Extract the surface subject only for provenance and agreement."""
    tokens = re.findall(r"[A-Za-z']+", sentence)
    if not tokens:
        return triple.subject
    if tokens[0].lower() in PRONOUNS:
        return tokens[0]
    relation_words = {
        "can", "will", "must", "might", "is", "are", "was", "were",
        "has", "have", "had", "needs", "need", "requires", "require",
    }
    end = next((i for i, token in enumerate(tokens) if token.lower() in relation_words), len(tokens))
    return " ".join(tokens[:end]) or tokens[0]


def _surface_number(surface: str) -> str:
    words = re.findall(r"[A-Za-z']+", surface.lower())
    if not words:
        return "singular"
    head = words[-1]
    return "plural" if head.endswith("s") and head not in {"is", "was"} else "singular"


def _fallback_svo(sentence: str) -> Triple | None:
    """Small bridge for bare SVO clauses not covered by the seed regexes.

    This is deliberately not a replacement parser: it only supplies enough
    structure for context to track entities in examples such as
    ``A dog saw a cat``.  Its trace identifies it as a fallback, and it is
    never persisted to permanent memory by this module.
    """
    words = re.findall(r"[A-Za-z']+", sentence)
    if len(words) < 2:
        return None
    relation_words = {
        "can", "will", "must", "might", "is", "are", "was", "were",
        "has", "have", "had", "needs", "need", "requires", "require",
    }
    auxiliary_index = next(
        (i for i, word in enumerate(words[1:], 1)
         if word.lower() in relation_words),
        None,
    )
    if auxiliary_index is not None and auxiliary_index + 1 < len(words):
        subject_end = auxiliary_index
        verb_index = auxiliary_index + 1
    else:
        subject_end = 2 if words[0].lower() in {"a", "an", "the", "some"} and len(words) > 2 else 1
        verb_index = subject_end
    if verb_index is None:
        return None
    subject = normalize_phrase(" ".join(words[:subject_end]))
    verb = normalize_verb(words[verb_index])
    obj = normalize_phrase(" ".join(words[verb_index + 1:])) if verb_index < len(words) - 1 else ""
    if not subject or not verb:
        return None
    if auxiliary_index is not None and words[auxiliary_index].lower() in {
        "is", "are", "was", "were", "has", "have", "had"
    }:
        return Triple(subject=subject, relation="HAS_PROPERTY", obj=verb)
    return Triple(subject=subject, relation="DOES", obj=obj or verb)
