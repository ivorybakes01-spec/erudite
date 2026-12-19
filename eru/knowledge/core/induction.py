"""Conservative structural pattern discovery over directly supported CBits."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256

from eru.knowledge.core.hypotheses import HypothesisStatus, HypothesisRegistry, SemanticHypothesis
from eru.knowledge.core.semantic_core import (
    Polarity,
    PropositionAssessment,
    Quantification,
    Scope,
)
from eru.knowledge.core.triple_reasoner import TripleReasoner


@dataclass(frozen=True)
class InductiveCandidate:
    """A recurring structural pattern proposed for review, not an asserted rule."""

    hypothesis: SemanticHypothesis
    pattern: str
    varying_role: str
    example_ids: tuple[str, ...]
    example_count: int


def induce_supported_patterns(
    reasoner: TripleReasoner,
    hypotheses: HypothesisRegistry,
    *,
    predicate: str | None = None,
    min_examples: int = 2,
) -> tuple[InductiveCandidate, ...]:
    """Find one-role generalizations among supported individual CBits.

    Only directly supported positive INDIVIDUAL/NONE propositions are sampled.
    Context, predicate, scope, quantification, and complete argument-role shape
    must match. Generated patterns are stored only as CANDIDATE hypotheses.
    """
    if min_examples < 2:
        raise ValueError("min_examples must be at least 2")
    core = reasoner.core
    grouped: dict[tuple[object, ...], dict[tuple[tuple[str, str], ...], list[str]]] = {}
    labels: dict[str, str] = {}

    for cbit in core.cbits():
        proposition = cbit.proposition
        if predicate is not None and proposition.predicate.casefold() != predicate.casefold():
            continue
        if (
            proposition.polarity is not Polarity.POSITIVE
            or proposition.scope is not Scope.INDIVIDUAL
            or proposition.quantification is not Quantification.NONE
            or core.assessment_for(proposition.id) is not PropositionAssessment.SUPPORTED
        ):
            continue
        arguments = tuple(
            sorted((argument.role, str(argument.referent)) for argument in proposition.arguments)
        )
        for _, referent_id in arguments:
            referent = core.resolve_referent(referent_id)
            labels[referent_id] = getattr(referent, "label", None) or referent_id
        group_key = (
            proposition.predicate,
            proposition.context,
            tuple(role for role, _ in arguments),
        )
        grouped.setdefault(group_key, {}).setdefault(arguments, []).append(str(proposition.id))

    results: list[InductiveCandidate] = []
    for (name, context, roles), rows in grouped.items():
        for varying_role in roles:
            varying_index = roles.index(varying_role)
            signatures: dict[tuple[tuple[str, str], ...], dict[str, list[str]]] = {}
            for arguments, proposition_ids in rows.items():
                signature = tuple(
                    (role, value)
                    for index, (role, value) in enumerate(arguments)
                    if index != varying_index
                )
                by_value = signatures.setdefault(signature, {})
                by_value.setdefault(arguments[varying_index][1], []).extend(proposition_ids)

            for signature, values in signatures.items():
                example_ids = tuple(sorted({item for ids in values.values() for item in ids}))
                if len(values) < 2 or len(example_ids) < min_examples:
                    continue
                pattern = _render_pattern(
                    name,
                    roles,
                    varying_role,
                    signature,
                    labels,
                )
                fingerprint = sha256(
                    "\0".join(
                        (
                            name.casefold(),
                            context or "",
                            varying_role,
                            pattern,
                        )
                    ).encode("utf-8")
                ).hexdigest()[:20]
                target_id = f"{name}:{varying_role}:{fingerprint}"
                interpretation = (
                    f"Potential structural regularity: {pattern}"
                )
                existing = next(
                    (
                        item for item in hypotheses.all()
                        if item.target_kind == "INDUCTIVE_PATTERN"
                        and item.target_id == target_id
                    ),
                    None,
                )
                if existing is not None:
                    if existing.status in {
                        HypothesisStatus.REJECTED,
                        HypothesisStatus.SUPERSEDED,
                    }:
                        continue
                    hypothesis = existing
                else:
                    hypothesis = hypotheses.propose(
                        "INDUCTIVE_PATTERN",
                        target_id,
                        interpretation,
                        context=context,
                    )
                results.append(
                    InductiveCandidate(
                        hypothesis,
                        pattern,
                        varying_role,
                        example_ids,
                        len(example_ids),
                    )
                )
    return tuple(results)


def _render_pattern(
    predicate: str,
    roles: tuple[str, ...],
    varying_role: str,
    signature: tuple[tuple[str, str], ...],
    labels: dict[str, str],
) -> str:
    fixed = dict(signature)
    values = {
        role: f"?{role}"
        if role == varying_role
        else labels[fixed[role]]
        for role in roles
    }
    rendered = f"({values['SUBJECT']} {predicate} {values['OBJECT']}"
    for role in roles:
        if role in {"SUBJECT", "OBJECT"}:
            continue
        if role == "MODIFIER":
            rendered += f" MODIFIER={values[role]}"
        else:
            rendered += f" FOURTH={role}:{values[role]}"
    return rendered + ")"
