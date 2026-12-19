"""
semantic_composer.py
---------------------
Compose existing parser/structure outputs into semantic-layer objects.

The composer does not replace grammar discovery. It consumes a known Triple
or ParseResult and adds only the semantic distinctions needed above it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from eru.language.categories import AUX_RELATION, CategoryLearner
from eru.language.parser import ParseResult, Triple, parse_detailed
from eru.semantics.semantic import (
    CompositionalAnalysis,
    CompositionalReading,
    Constituent,
    Entity,
    EntityComposition,
    Event,
    Fragment,
    Negation,
    Proposition,
    SemanticCoordination,
    SemanticLink,
    SemanticModifier,
    SemanticResult,
    SemanticPolarity,
    SemanticQuantification,
    SemanticScope,
    SemanticStatus,
    SemanticSequence,
    SubordinateMeaning,
    StructuralAnalysis,
    classify_input_form,
    parse_semantic,
    proposition_from_triple,
)
from eru.language.structure import analyze_constituents
from eru.language.concepts import normalize_phrase, normalize_verb


@dataclass(frozen=True)
class EventStructure:
    """Normalized clause roles supplied by structural analysis.

    `subject` and `object` are semantic roles, not necessarily the surface
    subject/object. A structural parser may normalize passive voice before
    handing the clause to this composer.
    """

    subject: str
    action: str
    object: str | None = None
    voice: str = "active"
    content: Any | None = None


class SemanticComposer:
    """Convert existing structural outputs into semantic representations."""

    def compose_triple(
        self,
        triple: Triple,
        status: SemanticStatus = SemanticStatus.ASSERTED,
    ) -> SemanticResult:
        if triple.relation == "DOES":
            return SemanticResult(
                SemanticStatus.UNDERSTOOD,
                Event(triple.obj, Entity(triple.subject)),
            )
        return SemanticResult(
            SemanticStatus.UNDERSTOOD,
            proposition_from_triple(triple, status),
        )

    def compose_parse_result(self, result: ParseResult) -> SemanticResult:
        return self.compose_triple(result.triple)

    def compose_structured_clause(
        self,
        text: str,
        category_learner: CategoryLearner | None = None,
    ) -> SemanticResult | None:
        """Compose clause structure when it carries distinctions absent from triples."""
        analysis = analyze_constituents(text, category_learner)
        if not analysis.readings:
            return None
        clause = analysis.readings[0].structure
        if clause.role != "CLAUSE":
            return None

        subject_node = next(
            (child for child in clause.children if child.role == "SUBJECT"),
            None,
        )
        if subject_node is None or not subject_node.children:
            return None
        subject_np = subject_node.children[0]
        subject_determiner = next(
            (
                child.text
                for child in subject_np.children
                if child.role == "DETERMINER"
            ),
            None,
        )
        has_negation = any(child.role == "NEGATION" for child in clause.children)
        has_modal = any(child.role == "AUXILIARY" for child in clause.children)
        has_quantifier = subject_determiner in {"every", "some", "no"}
        predicate_node = next(
            (child for child in clause.children if child.role == "PREDICATE"),
            None,
        )
        complement = (
            predicate_node.children[0]
            if predicate_node is not None and predicate_node.children
            else None
        )
        negative_class_assertion = (
            has_negation
            and complement is not None
            and any(
                child.text and child.text.lower() in {"a", "an"}
                for child in complement.children
            )
        )
        if (
            parse_detailed(text) is None
            and not negative_class_assertion
            and not has_modal
            and not has_quantifier
        ):
            return None

        meaning = self._compose_clause(
            clause,
            uncertain=analysis.status == SemanticStatus.AMBIGUOUS,
            canonical=True,
        )
        if not isinstance(meaning, Proposition):
            return None
        return SemanticResult(analysis.status, meaning, analysis.unresolved)

    def compose_event_structure(
        self,
        structure: EventStructure,
    ) -> SemanticResult:
        actor = structure.subject
        target = structure.object
        if structure.voice == "passive":
            actor, target = structure.object, structure.subject
        if actor is None:
            return SemanticResult(
                SemanticStatus.INCOMPLETE,
                Event(structure.action),
                ("missing_actor",),
            )
        arguments = ()
        if target is not None:
            arguments = (("target", Entity(target)),)
        return SemanticResult(
            SemanticStatus.UNDERSTOOD,
            Event(
                action=structure.action,
                actor=Entity(actor),
                arguments=arguments,
                content=structure.content,
            ),
        )

    def compose_text(
        self,
        text: str,
        category_learner: CategoryLearner | None = None,
    ) -> SemanticResult:
        """Compose known semantic forms, then retain shallow constituent structure."""
        parsed = parse_semantic(text)
        input_form = classify_input_form(text)
        is_unclassified_lexical_item = (
            isinstance(parsed.meaning, Fragment)
            and input_form.kind == "SINGLE_WORD"
        )
        if (
            parsed.status not in {SemanticStatus.INCOMPLETE, SemanticStatus.UNKNOWN}
            and not is_unclassified_lexical_item
        ):
            return parsed
        if input_form.kind == "REFERENCE":
            return parsed
        analysis = analyze_constituents(text, category_learner)
        if analysis.status == SemanticStatus.UNKNOWN and not is_unclassified_lexical_item:
            return parsed
        composition = self.compose_structure(analysis)
        return SemanticResult(
            analysis.status,
            composition,
            analysis.unresolved,
        )

    def compose_structure(
        self,
        analysis: StructuralAnalysis,
    ) -> CompositionalAnalysis:
        """Map each structural reading independently into semantic objects."""
        readings = tuple(
            CompositionalReading(
                structure=reading.structure,
                meaning=self._compose_constituent(
                    reading.structure,
                    uncertain=analysis.status == SemanticStatus.AMBIGUOUS,
                ),
                support=reading.confidence,
                evidence=reading.evidence,
            )
            for reading in analysis.readings
        )
        return CompositionalAnalysis(readings, analysis.unresolved)

    def _compose_constituent(
        self,
        node: Constituent,
        *,
        uncertain: bool,
    ) -> Any:
        role = node.role
        if role in {"NOUN_PHRASE", "INCOMPLETE_NOUN_PHRASE"}:
            return self._compose_noun_phrase(node, uncertain=uncertain)
        if role == "POSSESSIVE_NOUN_PHRASE":
            possessor_node, possessed_node = node.children
            possessor = self._entity(possessor_node.text or "")
            possessed = self._compose_constituent(possessed_node.children[0], uncertain=uncertain)
            if not isinstance(possessed, EntityComposition):
                return Fragment(possessed, ("possessed_entity_unresolved",))
            link = SemanticLink(
                "POSSESSOR",
                possessor,
                "STRUCTURALLY_SUPPORTED",
                ("possessive clitic identifies a possessor role without asserting ownership",),
            )
            return self._with_relation(possessed, link)
        if role == "NOUN_PHRASE_WITH_PREPOSITION":
            nominal_node, phrase_node = node.children
            nominal = self._compose_constituent(nominal_node, uncertain=uncertain)
            prep_node, complement_node = phrase_node.children
            complement = self._compose_constituent(complement_node, uncertain=uncertain)
            if not isinstance(nominal, EntityComposition):
                return Fragment(nominal, ("prepositional_head_unresolved",))
            prep = (prep_node.text or "").lower()
            relation = {"near": "NEAR"}.get(prep, f"PREPOSITION_{prep.upper()}")
            relation_status = (
                "STRUCTURALLY_SUPPORTED" if relation == "NEAR" else "UNRESOLVED"
            )
            return self._with_relation(
                nominal,
                SemanticLink(
                    relation,
                    complement,
                    relation_status,
                    (f"preposition {prep!r} connects the two constituents",),
                ),
            )
        if role == "CLAUSE":
            return self._compose_clause(node, uncertain=uncertain)
        if role == "COORDINATION":
            conjunction = node.children[0].text or ""
            conjuncts = tuple(
                self._compose_constituent(child, uncertain=uncertain)
                for child in node.children[1:]
            )
            return SemanticCoordination(
                conjunction,
                conjuncts,
                "AMBIGUOUS" if uncertain else "STRUCTURALLY_SUPPORTED",
            )
        if role == "SUBORDINATE_CLAUSE":
            marker = node.children[0].text or ""
            clause_node = node.children[1]
            clause = (
                self._compose_constituent(clause_node, uncertain=uncertain)
                if clause_node.role == "CLAUSE"
                else Fragment(clause_node.text or "", ("clause_structure_unresolved",))
            )
            return SubordinateMeaning(marker, clause, unresolved=("missing_main_clause",))
        if role == "RELATIVE_CLAUSE":
            marker, clause, gap = node.children
            return SemanticLink(
                "DESCRIBED_BY",
                Fragment(
                    SemanticSequence(
                        "RELATIVE_CLAUSE",
                        (
                            self._entity(marker.text or ""),
                            self._entity(clause.text or ""),
                        ),
                    ),
                    (gap.role.lower(),),
                ),
                "UNRESOLVED",
                ("relative clause is attached; its gap/argument is unresolved",),
            )
        if role in {"PARTICIPIAL_PHRASE", "VERB_PHRASE_FRAGMENT"}:
            return SemanticSequence(
                role,
                tuple(self._compose_constituent(child, uncertain=uncertain) for child in node.children),
            )
        if role in {
            "PRE_HEAD_MODIFIER_SEQUENCE_CANDIDATE",
            "PRE_HEAD_NOMINAL_SEQUENCE_CANDIDATE",
        }:
            return tuple(
                self._entity(child.text or "")
                for child in node.children
            )
        if role in {
            "MODIFIER",
            "MODIFIER_CANDIDATE",
            "ADVERB_CANDIDATE",
            "VERB_CANDIDATE",
            "PREDICATE_CANDIDATE",
            "HEAD_CANDIDATE",
            "TOKEN_CANDIDATE",
        }:
            return self._entity(node.text or "")
        if role in {"SUBJECT", "PREDICATE", "PREDICATE_COMPLEMENT"}:
            return SemanticSequence(
                role,
                tuple(self._compose_constituent(child, uncertain=uncertain) for child in node.children),
            )
        if role == "UNANALYZED_CLAUSE":
            return Fragment(node.text or "", ("clause_structure_unresolved",))
        return SemanticSequence(
            role,
            tuple(self._compose_constituent(child, uncertain=uncertain) for child in node.children),
        ) if node.children else self._entity(node.text or "")

    def _compose_noun_phrase(
        self,
        node: Constituent,
        *,
        uncertain: bool,
    ) -> EntityComposition:
        determiner: str | None = None
        head_node = next(
            (child for child in node.children if child.role == "HEAD_CANDIDATE"),
            None,
        )
        head = self._entity(head_node.text or "") if head_node else None
        modifiers: list[SemanticModifier] = []
        relations: list[SemanticLink] = []
        unresolved: list[str] = []

        for child in node.children:
            if child.role == "DETERMINER":
                determiner = child.text
            elif child.role == "HEAD_CANDIDATE":
                continue
            elif child.role in {
                "PRE_HEAD_MODIFIER_SEQUENCE_CANDIDATE",
                "PRE_HEAD_NOMINAL_SEQUENCE_CANDIDATE",
            }:
                sequence = tuple(self._entity(item.text or "") for item in child.children)
                if child.role == "PRE_HEAD_MODIFIER_SEQUENCE_CANDIDATE":
                    target: Any = head
                    for modifier in reversed(sequence):
                        target = SemanticModifier(
                            modifier,
                            target,
                            "AMBIGUOUS" if uncertain else "UNRESOLVED",
                            ("pre-head attachment is not lexically/category-confirmed",),
                        )
                    if isinstance(target, SemanticModifier):
                        modifiers.append(target)
                    unresolved.append("modifier_attachment")
                else:
                    for item in sequence:
                        relations.append(SemanticLink(
                            "NOMINAL_COMPONENT",
                            item,
                            "AMBIGUOUS" if uncertain else "UNRESOLVED",
                            ("compound versus modifier relation remains open",),
                        ))
                    unresolved.append("nominal_component_relation")
            elif child.role == "MODIFIER":
                modifiers.append(SemanticModifier(
                    self._entity(child.text or ""),
                    head,
                    "STRUCTURALLY_SUPPORTED",
                    ("category evidence identifies a modifier",),
                ))
            elif child.role == "NOMINAL_MODIFIER":
                relations.append(SemanticLink(
                    "NOMINAL_COMPONENT",
                    self._entity(child.text or ""),
                    "STRUCTURALLY_SUPPORTED",
                    ("category evidence identifies a nominal modifier",),
                ))
            elif child.role == "NOUN_PHRASE":
                nested = self._compose_noun_phrase(child, uncertain=uncertain)
                if head is None:
                    head = nested.head
                modifiers.extend(nested.modifiers)
                relations.extend(nested.relations)
                unresolved.extend(nested.unresolved)
            elif child.role == "RELATIVE_CLAUSE":
                relations.append(self._compose_constituent(child, uncertain=uncertain))
                unresolved.append("relative_clause_gap")
            elif child.role == "MISSING_HEAD":
                unresolved.append("missing_head")
            elif child.role == "HEAD_OR_MODIFIER_CANDIDATE":
                candidate = self._entity(child.text or "")
                modifiers.append(SemanticModifier(
                    candidate,
                    None,
                    "AMBIGUOUS",
                    ("the token may be a modifier or a nominal head",),
                ))
                unresolved.append("head_role_unresolved")

        if head is None:
            unresolved.append("missing_head")
        return EntityComposition(
            head=head,
            determiner=determiner,
            modifiers=tuple(modifiers),
            relations=tuple(relations),
            unresolved=tuple(dict.fromkeys(unresolved)),
        )

    def _compose_clause(
        self,
        node: Constituent,
        *,
        uncertain: bool,
        canonical: bool = False,
    ) -> Proposition | Negation | Fragment:
        if not canonical:
            return self._compose_legacy_clause(node, uncertain=uncertain)

        subject_node = next(child for child in node.children if child.role == "SUBJECT")
        predicate_node = next(child for child in node.children if child.role == "PREDICATE")
        negated = any(child.role == "NEGATION" for child in node.children)
        subject_composition = self._compose_constituent(
            subject_node.children[0],
            uncertain=uncertain,
        )
        if not isinstance(subject_composition, EntityComposition) or subject_composition.head is None:
            return Fragment(subject_composition, ("subject_referent_unresolved",))
        subject = subject_composition.head
        scope, quantification = self._scope_and_quantification(subject_composition)

        auxiliary = next(
            (child for child in node.children if child.role == "AUXILIARY"),
            None,
        )
        if auxiliary is not None:
            relation = AUX_RELATION.get((auxiliary.text or "").lower())
            predicate_complement = predicate_node.children[0]
            predicate_tokens = tuple(
                child.text or ""
                for child in predicate_complement.children
                if child.text
            )
            if relation is None or not predicate_tokens:
                return Fragment(
                    SemanticSequence("PREDICATE", (subject,)),
                    ("modal_predicate_unresolved",),
                )
            predicate = Entity(
                normalize_verb(" ".join(predicate_tokens)),
                SemanticStatus.UNKNOWN,
                " ".join(predicate_tokens),
            )
            return Proposition(
                subject,
                relation,
                predicate,
                SemanticStatus.ASSERTED,
                SemanticPolarity.NEGATIVE if negated else SemanticPolarity.POSITIVE,
                scope,
                quantification,
            )

        complement_node = predicate_node.children[0]
        if (
            complement_node.role == "PREDICATE_COMPLEMENT"
            and len(complement_node.children) == 1
            and complement_node.children[0].role == "PREPOSITIONAL_PHRASE"
        ):
            preposition, object_node = complement_node.children[0].children
            prep = (preposition.text or "").lower()
            if prep != "near":
                return Fragment(
                    SemanticSequence("PREDICATE", (subject,)),
                    (f"unsupported_copular_preposition:{prep}",),
                )
            predicate = self._compose_constituent(object_node, uncertain=uncertain)
            proposition = Proposition(
                subject,
                "NEAR",
                predicate,
                SemanticStatus.UNDERSTOOD,
                SemanticPolarity.NEGATIVE if negated else SemanticPolarity.POSITIVE,
                scope,
                quantification,
            )
            return proposition

        complement_tokens = tuple(
            child.text or ""
            for child in complement_node.children
            if child.text
        )
        is_class_complement = bool(
            complement_tokens and complement_tokens[0].lower() in {"a", "an"}
        )
        object_tokens = (
            complement_tokens[1:]
            if complement_tokens and complement_tokens[0].lower() in {"a", "an", "the"}
            else complement_tokens
        )
        if len(object_tokens) != 1:
            return Fragment(
                SemanticSequence(
                    "PREDICATE_COMPLEMENT",
                    tuple(self._entity(token) for token in object_tokens),
                ),
                ("predicate_role_unresolved",),
            )
        predicate_value = self._entity(object_tokens[0])
        proposition = Proposition(
            subject,
            "IS_A" if is_class_complement else "HAS_PROPERTY",
            predicate_value,
            SemanticStatus.ASSERTED,
            SemanticPolarity.NEGATIVE if negated else SemanticPolarity.POSITIVE,
            scope,
            quantification,
        )
        return proposition

    @staticmethod
    def _scope_and_quantification(
        subject: EntityComposition,
    ) -> tuple[SemanticScope, SemanticQuantification]:
        determiner = (subject.determiner or "").lower()
        quantified = {
            "every": SemanticQuantification.EVERY,
            "some": SemanticQuantification.SOME,
            "no": SemanticQuantification.NO,
        }
        if determiner in quantified:
            return SemanticScope.KIND, quantified[determiner]
        if determiner in {"a", "an"}:
            return SemanticScope.KIND, SemanticQuantification.UNRESOLVED
        if determiner == "the":
            surface = subject.head.surface_form or ""
            if normalize_phrase(surface) != surface.strip().upper():
                return SemanticScope.UNRESOLVED, SemanticQuantification.UNRESOLVED
            return SemanticScope.INDIVIDUAL, SemanticQuantification.NONE
        surface = subject.head.surface_form or ""
        if surface and normalize_phrase(surface) != surface.strip().upper():
            return SemanticScope.KIND, SemanticQuantification.GENERIC
        if subject.head.lexical_status is SemanticStatus.UNKNOWN and not surface:
            return SemanticScope.UNRESOLVED, SemanticQuantification.UNRESOLVED
        return SemanticScope.INDIVIDUAL, SemanticQuantification.NONE

    @staticmethod
    def _entity(surface: str) -> Entity:
        canonical = normalize_phrase(surface) or surface.strip().upper()
        return Entity(
            canonical,
            SemanticStatus.UNKNOWN,
            surface,
        )

    def _compose_legacy_clause(
        self,
        node: Constituent,
        *,
        uncertain: bool,
    ) -> Proposition | Negation | Fragment:
        subject_node = next(child for child in node.children if child.role == "SUBJECT")
        predicate_node = next(child for child in node.children if child.role == "PREDICATE")
        negated = any(child.role == "NEGATION" for child in node.children)
        subject = self._compose_constituent(subject_node.children[0], uncertain=uncertain)
        complement_node = predicate_node.children[0]
        if (
            complement_node.role == "PREDICATE_COMPLEMENT"
            and len(complement_node.children) == 1
            and complement_node.children[0].role == "PREPOSITIONAL_PHRASE"
        ):
            preposition, object_node = complement_node.children[0].children
            prep = (preposition.text or "").lower()
            if prep != "near":
                return Fragment(
                    SemanticSequence("PREDICATE", (subject,)),
                    (f"unsupported_copular_preposition:{prep}",),
                )
            predicate = self._compose_constituent(object_node, uncertain=uncertain)
            proposition = Proposition(
                subject,
                "NEAR",
                predicate,
                SemanticStatus.UNDERSTOOD,
            )
            return Negation(proposition) if negated else proposition

        predicate = self._compose_constituent(complement_node, uncertain=uncertain)
        if isinstance(predicate, SemanticSequence):
            items = predicate.items
            if len(items) == 1 and isinstance(items[0], Entity):
                predicate_value: Any = items[0]
            else:
                predicate_value = Fragment(predicate, ("predicate_role_unresolved",))
        else:
            predicate_value = predicate
        if not isinstance(predicate_value, Entity):
            return Fragment(
                SemanticSequence("CLAUSE", (subject, predicate_value)),
                ("predicate_role_unresolved",),
            )
        proposition = Proposition(
            subject,
            "HAS_PROPERTY",
            predicate_value,
            SemanticStatus.UNDERSTOOD,
        )
        return Negation(proposition) if negated else proposition

    @staticmethod
    def _with_relation(entity: EntityComposition, link: SemanticLink) -> EntityComposition:
        return EntityComposition(
            head=entity.head,
            determiner=entity.determiner,
            modifiers=entity.modifiers,
            relations=entity.relations + (link,),
            unresolved=entity.unresolved,
        )
