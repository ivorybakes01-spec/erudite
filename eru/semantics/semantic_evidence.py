"""Small experiment for aggregating semantic extraction occurrences."""

from __future__ import annotations

from dataclasses import dataclass

from eru.language.parser import Triple
from eru.semantics.semantic_extraction import SemanticExtraction


@dataclass(frozen=True)
class PropositionEvidence:
    """One proposition with all observed extraction occurrences."""

    triple: Triple
    occurrences: tuple[SemanticExtraction, ...]


def aggregate_extractions(
    extractions: tuple[SemanticExtraction, ...],
) -> tuple[PropositionEvidence, ...]:
    """Group identical triples without discarding occurrence provenance."""
    grouped: dict[Triple, list[SemanticExtraction]] = {}
    order: list[Triple] = []
    for extraction in extractions:
        if extraction.triple is None:
            continue
        if extraction.triple not in grouped:
            grouped[extraction.triple] = []
            order.append(extraction.triple)
        grouped[extraction.triple].append(extraction)
    return tuple(
        PropositionEvidence(triple, tuple(grouped[triple]))
        for triple in order
    )
