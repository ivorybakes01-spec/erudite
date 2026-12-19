"""Read-only assessment of which parts of a canonical proposition are understood."""

from __future__ import annotations

from dataclasses import dataclass

from eru.knowledge.lexical_base import OpenEnglishWordNet
from eru.knowledge.core.semantic_core import CBit, Proposition, ReferentId
from eru.knowledge.core.triple_reasoner import TripleReasoner


@dataclass(frozen=True)
class UnderstoodComponent:
    role: str
    referent: ReferentId | None
    label: str
    recognized: bool


@dataclass(frozen=True)
class LexicalInterpretationCandidate:
    """Dictionary sense candidate; it does not resolve meaning or assert truth."""

    component_role: str
    term: str
    sense_id: str
    synset_id: str
    part_of_speech: str
    definition: str
    members: tuple[str, ...]


@dataclass(frozen=True)
class PartialUnderstanding:
    """Structural comprehension without asserting truth or predicate meaning."""

    proposition_id: str
    predicate: str
    predicate_recognized: bool
    predicate_definition_status: str
    components: tuple[UnderstoodComponent, ...]
    temporal_or_contextual_markers: tuple[str, ...]
    unknown_parts: tuple[str, ...]
    structure_understood: bool
    context: str | None = None
    lexical_candidates: tuple[LexicalInterpretationCandidate, ...] = ()

    @property
    def fully_understood(self) -> bool:
        return not self.unknown_parts

    def explain(self) -> str:
        understood = [f"{item.role}={item.label}" for item in self.components if item.recognized]
        unknown = list(self.unknown_parts)
        status = ", ".join(understood) if understood else "no recognized referents"
        message = f"Structure understood: {status}."
        if unknown:
            message += " Unresolved: " + ", ".join(unknown) + "."
        if self.context:
            message += f" Context: {self.context}."
        return message


def assess_partial_understanding(
    reasoner: TripleReasoner,
    value: Proposition | CBit,
    *,
    temporal_or_contextual_markers: tuple[str, ...] = (),
    context: str | None = None,
    lexical_base: OpenEnglishWordNet | None = None,
) -> PartialUnderstanding:
    """Assess known symbols and structure while preserving unfamiliar symbols.

    The function is pure with respect to the knowledge base: it creates no
    facts, evidence, hypotheses, or predicate definitions.
    """
    proposition = value.proposition if isinstance(value, CBit) else value
    if not isinstance(proposition, Proposition):
        raise TypeError("value must be a Proposition or CBit")

    components: list[UnderstoodComponent] = []
    unknown: list[str] = []
    for argument in proposition.arguments:
        referent = reasoner.core.resolve_referent(argument.referent)
        label = getattr(referent, "label", None) or str(argument.referent)
        components.append(
            UnderstoodComponent(argument.role, argument.referent, label, True)
        )

    definition = reasoner.predicate_definition(proposition.predicate)
    recognized = definition is not None and bool(
        definition.description or definition.examples or definition.fourth_component_role
    )
    definition_status = "UNKNOWN" if definition is None else definition.status
    if not recognized:
        unknown.append(f"PREDICATE:{proposition.predicate}")
    for role in ("PREDICATE_DEPENDENT",):
        if any(item.role == role for item in components):
            unknown.append(f"ROLE:{role}")

    is_cbit = reasoner.core.get_cbit(proposition.id) is not None
    if not is_cbit:
        unknown.append("STRUCTURE:NOT_A_VALID_CBIT")

    lexical_candidates: list[LexicalInterpretationCandidate] = []
    if lexical_base is not None:
        terms = [(item.role, item.label) for item in components]
        terms.append(("PREDICATE", proposition.predicate))
        for role, term in terms:
            if role == "PREDICATE":
                parts_of_speech = ("v",)
            elif role == "MODIFIER":
                parts_of_speech = ("a", "s", "r")
            else:
                parts_of_speech = ("n",)
            for part_of_speech in parts_of_speech:
                for sense in lexical_base.lookup(term, part_of_speech=part_of_speech):
                    lexical_candidates.append(LexicalInterpretationCandidate(
                        role, term, sense.sense_id, sense.synset_id,
                        sense.part_of_speech, sense.definition, sense.members,
                    ))

    return PartialUnderstanding(
        proposition_id=str(proposition.id),
        predicate=proposition.predicate,
        predicate_recognized=recognized,
        predicate_definition_status=definition_status,
        components=tuple(components),
        temporal_or_contextual_markers=tuple(temporal_or_contextual_markers),
        unknown_parts=tuple(unknown),
        structure_understood=is_cbit,
        context=context,
        lexical_candidates=tuple(lexical_candidates),
    )
