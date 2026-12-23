"""Validated wire representation mirroring canonical SemanticCore propositions."""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Collection, Mapping

from eru.knowledge.core.semantic_core import (
    CBitComponent,
    CBitComponentKind,
    CBitSize,
    Concept,
    ConceptId,
    Polarity,
    Proposition,
    Quantification,
    Scope,
)


_SYMBOL = re.compile(r"^[A-Z][A-Z0-9_]*$")


class RepresentationError(ValueError):
    """Raised when a serialized neural prediction is not a valid Eru record."""


@dataclass(frozen=True)
class ArgumentValue:
    role: str
    referent: str
    lexical_status: str = "RESOLVED"
    surface_form: str | None = None

    def __post_init__(self) -> None:
        if not _SYMBOL.fullmatch(self.role):
            raise RepresentationError(f"invalid argument role: {self.role!r}")
        if not _SYMBOL.fullmatch(self.referent):
            raise RepresentationError(f"invalid referent label: {self.referent!r}")
        if self.lexical_status not in {"RESOLVED", "UNRESOLVED"}:
            raise RepresentationError(
                f"invalid lexical status: {self.lexical_status!r}"
            )
        if self.lexical_status == "UNRESOLVED" and not self.surface_form:
            raise RepresentationError(
                "an unresolved referent must preserve its surface form"
            )
        if self.lexical_status == "RESOLVED" and self.surface_form is not None:
            raise RepresentationError(
                "resolved referents must not carry an unresolved surface form"
            )
        if self.surface_form is not None and not self.surface_form.strip():
            raise RepresentationError("surface form must not be empty")


@dataclass(frozen=True)
class EruRepresentation:
    """Portable labels for the fields of a canonical SemanticCore proposition.

    Referents are readable labels rather than database IDs. A caller must
    resolve those labels to concepts before inserting any proposition into a
    SemanticCore.
    """

    predicate: str
    arguments: tuple[ArgumentValue, ...]
    polarity: str
    scope: str
    quantification: str

    def __post_init__(self) -> None:
        if not _SYMBOL.fullmatch(self.predicate):
            raise RepresentationError(f"invalid predicate: {self.predicate!r}")
        if not self.arguments:
            raise RepresentationError("a proposition must have at least one argument")
        object.__setattr__(
            self,
            "arguments",
            tuple(sorted(self.arguments, key=lambda argument: argument.role)),
        )
        roles = [argument.role for argument in self.arguments]
        if len(set(roles)) != len(roles):
            raise RepresentationError("argument roles must be unique")
        if self.polarity not in Polarity.__members__:
            raise RepresentationError(f"invalid polarity: {self.polarity!r}")
        if self.scope not in Scope.__members__:
            raise RepresentationError(f"invalid scope: {self.scope!r}")
        if self.quantification not in Quantification.__members__:
            raise RepresentationError(
                f"invalid quantification: {self.quantification!r}"
            )

    def cbit_components(self) -> tuple[CBitComponent, ...]:
        """Return ordered CBit components, rejecting non-CBit or malformed shapes."""
        by_role = {argument.role: argument for argument in self.arguments}
        subject = by_role.get("SUBJECT")
        obj = by_role.get("OBJECT")
        if subject is None or obj is None:
            raise RepresentationError("a CBit requires SUBJECT and OBJECT arguments")
        semantic = [
            argument
            for argument in self.arguments
            if argument.role not in {
                "SUBJECT", "OBJECT", "MODIFIER", "MODALITY",
                "FREQUENCY", "PREVALENCE",
            }
        ]
        if any(argument.role == "PREDICATE" for argument in semantic):
            raise RepresentationError("PREDICATE is a component, not an argument role")
        modifier = by_role.get("MODIFIER")
        modality = by_role.get("MODALITY")
        if len(semantic) > 1 or len(self.arguments) > 7:
            raise RepresentationError(
                "a CBit supports at most one predicate-dependent component and one each of its qualifiers"
            )
        components = [
            CBitComponent(CBitComponentKind.ENTITY, "SUBJECT", subject.referent),
            CBitComponent(
                CBitComponentKind.PREDICATE, "PREDICATE", self.predicate
            ),
            CBitComponent(CBitComponentKind.ENTITY, "OBJECT", obj.referent),
        ]
        if semantic:
            component = semantic[0]
            components.append(
                CBitComponent(
                    CBitComponentKind.PREDICATE_DEPENDENT,
                    component.role,
                    component.referent,
                )
            )
        if modifier is not None:
            components.append(
                CBitComponent(
                    CBitComponentKind.MODIFIER,
                    "MODIFIER",
                    modifier.referent,
                )
            )
        if modality is not None:
            components.append(
                CBitComponent(
                    CBitComponentKind.MODALITY,
                    "MODALITY",
                    modality.referent,
                )
            )
        return tuple(components)

    @property
    def cbit_size(self) -> CBitSize:
        components = self.cbit_components()
        return {
            3: CBitSize.TRIPLE,
            4: CBitSize.QUAD,
            5: CBitSize.PENTA,
            6: CBitSize.HEXA,
            7: CBitSize.HEPTA,
            8: CBitSize.OCTA,
        }[len(components)]

    @property
    def fourth_role_ambiguous(self) -> bool:
        component = next(
            (
                item
                for item in self.cbit_components()
                if item.kind is CBitComponentKind.PREDICATE_DEPENDENT
            ),
            None,
        )
        return component is not None and component.role == "PREDICATE_DEPENDENT"

    @classmethod
    def from_cbit_components(
        cls,
        subject: str,
        predicate: str,
        obj: str,
        *,
        fourth_component: str | None = None,
        fourth_role: str | None = None,
        modifier: str | None = None,
        modality: str | None = None,
        polarity: str = "POSITIVE",
        scope: str = "INDIVIDUAL",
        quantification: str = "NONE",
    ) -> EruRepresentation:
        if fourth_component is None and fourth_role is not None:
            raise RepresentationError("fourth_role requires a fourth_component")
        if fourth_role in {"SUBJECT", "OBJECT", "MODIFIER", "PREDICATE"}:
            raise RepresentationError("fourth_role must be a non-reserved semantic role")
        arguments = [
            ArgumentValue("SUBJECT", subject),
            ArgumentValue("OBJECT", obj),
        ]
        if fourth_component is not None:
            arguments.append(
                ArgumentValue(
                    fourth_role or "PREDICATE_DEPENDENT",
                    fourth_component,
                )
            )
        if modifier is not None:
            arguments.append(ArgumentValue("MODIFIER", modifier))
        if modality is not None:
            arguments.append(ArgumentValue("MODALITY", modality))
        representation = cls(
            predicate,
            tuple(arguments),
            polarity,
            scope,
            quantification,
        )
        representation.cbit_components()
        return representation

    def to_dict(self) -> dict[str, object]:
        return {
            "predicate": self.predicate,
            "arguments": [
                {
                    "role": argument.role,
                    "referent": argument.referent,
                    **(
                        {
                            "lexical_status": argument.lexical_status,
                            "surface_form": argument.surface_form,
                        }
                        if argument.lexical_status == "UNRESOLVED"
                        else {}
                    ),
                }
                for argument in self.arguments
            ],
            "polarity": self.polarity,
            "scope": self.scope,
            "quantification": self.quantification,
        }

    def serialize(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True)

    def format(self) -> str:
        arguments = "\n".join(
            f"  {argument.role}: {argument.referent}"
            + (
                f" (UNRESOLVED: {argument.surface_form!r})"
                if argument.lexical_status == "UNRESOLVED"
                else ""
            )
            for argument in self.arguments
        )
        return (
            f"predicate: {self.predicate}\n"
            f"arguments:\n{arguments}\n"
            f"polarity: {self.polarity}\n"
            f"scope: {self.scope}\n"
            f"quantification: {self.quantification}"
        )

    @classmethod
    def deserialize(cls, serialized: str) -> EruRepresentation:
        try:
            value = json.loads(serialized)
        except json.JSONDecodeError as error:
            raise RepresentationError(f"invalid Eru JSON: {error.msg}") from error
        if not isinstance(value, dict):
            raise RepresentationError("Eru JSON must contain an object")
        expected = {"predicate", "arguments", "polarity", "scope", "quantification"}
        if set(value) != expected:
            missing = sorted(expected - set(value))
            extra = sorted(set(value) - expected)
            raise RepresentationError(
                f"invalid Eru fields; missing={missing}, extra={extra}"
            )
        raw_arguments = value["arguments"]
        if not isinstance(raw_arguments, list):
            raise RepresentationError("arguments must be a list")
        arguments: list[ArgumentValue] = []
        for index, raw_argument in enumerate(raw_arguments):
            if not isinstance(raw_argument, dict) or set(raw_argument) not in (
                {"role", "referent"},
                {"role", "referent", "lexical_status", "surface_form"},
            ):
                raise RepresentationError(
                    f"argument {index} has invalid fields"
                )
            role, referent = raw_argument["role"], raw_argument["referent"]
            if not isinstance(role, str) or not isinstance(referent, str):
                raise RepresentationError(
                    f"argument {index} role and referent must be strings"
                )
            lexical_status = raw_argument.get("lexical_status", "RESOLVED")
            surface_form = raw_argument.get("surface_form")
            if not isinstance(lexical_status, str):
                raise RepresentationError(
                    f"argument {index} lexical_status must be a string"
                )
            if surface_form is not None and not isinstance(surface_form, str):
                raise RepresentationError(
                    f"argument {index} surface_form must be a string"
                )
            arguments.append(
                ArgumentValue(role, referent, lexical_status, surface_form)
            )
        for field in ("predicate", "polarity", "scope", "quantification"):
            if not isinstance(value[field], str):
                raise RepresentationError(f"{field} must be a string")
        return cls(
            predicate=value["predicate"],
            arguments=tuple(arguments),
            polarity=value["polarity"],
            scope=value["scope"],
            quantification=value["quantification"],
        )

    @classmethod
    def from_core(
        cls,
        proposition: Proposition,
        concepts: Mapping[ConceptId, Concept],
    ) -> EruRepresentation:
        arguments: list[ArgumentValue] = []
        for argument in proposition.arguments:
            concept = concepts.get(argument.referent)
            if concept is None:
                raise RepresentationError(
                    f"unresolved SemanticCore referent: {argument.referent}"
                )
            label = concept.label or str(concept.id)
            normalized_label = re.sub(r"[^A-Za-z0-9]+", "_", label).strip("_").upper()
            arguments.append(ArgumentValue(argument.role, normalized_label))
        return cls(
            proposition.predicate,
            tuple(arguments),
            proposition.polarity.value,
            proposition.scope.value,
            proposition.quantification.value,
        )

    @classmethod
    def from_semantic_text(
        cls,
        text: str,
        *,
        unresolved_tokens: Collection[str] = (),
    ) -> EruRepresentation:
        """Convert only a supported deterministic parse through the real adapter."""
        from eru.adapters.semantic_to_core import SemanticCorePromoter
        from eru.knowledge.core.semantic_core import SemanticCore
        from eru.semantics.semantic import (
            Entity,
            Proposition as InterpretedProposition,
            SemanticResult,
            SemanticStatus,
            parse_semantic,
        )
        from eru.neural.vocabulary import tokenize

        interpretation: SemanticResult = parse_semantic(text)
        if (
            interpretation.status is not SemanticStatus.UNDERSTOOD
            or not isinstance(interpretation.meaning, InterpretedProposition)
        ):
            raise RepresentationError(
                f"existing semantic parser did not produce an understood "
                f"proposition ({interpretation.status.value})"
            )
        core = SemanticCore()
        promoted = SemanticCorePromoter(core).promote(
            interpretation,
            source_text=text,
        )
        if not promoted.promoted or promoted.proposition is None:
            raise RepresentationError(
                f"SemanticCore promotion failed: {promoted.failure or 'unknown reason'}"
            )
        concepts = {
            concept.concept.id: concept.concept
            for concept in promoted.concepts
        }
        representation = cls.from_core(promoted.proposition, concepts)
        entities = (
            interpretation.meaning.subject,
            interpretation.meaning.object,
            *(
                value
                for _, value in interpretation.meaning.additional_arguments
            ),
        )
        entity_by_referent = {
            re.sub(r"[^A-Za-z0-9]+", "_", entity.name).strip("_").upper(): entity
            for entity in entities
            if isinstance(entity, Entity)
        }
        unresolved = set(unresolved_tokens)
        arguments: list[ArgumentValue] = []
        for argument in representation.arguments:
            entity = entity_by_referent.get(argument.referent)
            surface_form = (
                entity.surface_form or entity.name
                if entity is not None
                else argument.referent
            )
            is_unresolved = bool(unresolved.intersection(tokenize(surface_form)))
            arguments.append(
                ArgumentValue(
                    argument.role,
                    argument.referent,
                    "UNRESOLVED" if is_unresolved else "RESOLVED",
                    surface_form if is_unresolved else None,
                )
            )
        return cls(
            representation.predicate,
            tuple(arguments),
            representation.polarity,
            representation.scope,
            representation.quantification,
        )
