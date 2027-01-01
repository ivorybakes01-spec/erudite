"""Versioned, loss-aware semantic envelope for isolated knowledge candidates.

The CBit string is the canonical display/parse representation. This envelope
retains semantic distinctions that a bare CBit string may not serialize.
It is a candidate record contract, never an approval or truth mechanism.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any, Mapping

from eru.semantics.semantic import (
    SemanticPolarity,
    SemanticQuantification,
    SemanticScope,
    SemanticStatus,
)


ENVELOPE_VERSION = 2
TRUTH_STATUS = "NOT_ADJUDICATED"


@dataclass(frozen=True)
class CandidateEnvelope:
    cbit: str
    polarity: SemanticPolarity
    scope: SemanticScope
    quantification: SemanticQuantification
    semantic_status: SemanticStatus = SemanticStatus.ASSERTED
    context: str | None = None
    modality: str | None = None
    qualifiers: Mapping[str, Any] | None = None
    source_assertion_uri: str | None = None
    source_relation_uri: str | None = None
    source_weight: float | None = None
    source_metadata: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.cbit, str) or not self.cbit.strip():
            raise ValueError("cbit must be a non-empty canonical CBit string")
        if not isinstance(self.semantic_status, SemanticStatus):
            raise TypeError("semantic_status must be a SemanticStatus")
        if not isinstance(self.polarity, SemanticPolarity):
            raise TypeError("polarity must be a SemanticPolarity")
        if not isinstance(self.scope, SemanticScope):
            raise TypeError("scope must be a SemanticScope")
        if not isinstance(self.quantification, SemanticQuantification):
            raise TypeError("quantification must be a SemanticQuantification")
        if self.source_weight is not None:
            if isinstance(self.source_weight, bool) or not isinstance(
                self.source_weight, (int, float)
            ) or not isfinite(float(self.source_weight)):
                raise ValueError("source_weight must be a finite number or None")
        if self.qualifiers is not None and not isinstance(self.qualifiers, Mapping):
            raise ValueError("qualifiers must be an object or None")
        if self.source_metadata is not None and not isinstance(
            self.source_metadata, Mapping
        ):
            raise ValueError("source_metadata must be an object or None")

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible record without discarding semantic fields."""
        return {
            "record_type": "candidate_envelope",
            "envelope_version": ENVELOPE_VERSION,
            "cbit": self.cbit,
            "semantic": {
                "status": self.semantic_status.value,
                "polarity": self.polarity.value,
                "scope": self.scope.value,
                "quantification": self.quantification.value,
                "context": self.context,
                "modality": self.modality,
                "qualifiers": dict(self.qualifiers or {}),
            },
            "source": {
                "assertion_uri": self.source_assertion_uri,
                "relation_uri": self.source_relation_uri,
                "weight": self.source_weight,
                "metadata": dict(self.source_metadata or {}),
            },
            "truth_status": TRUTH_STATUS,
        }

    @classmethod
    def from_dict(cls, record: Mapping[str, Any]) -> "CandidateEnvelope":
        """Load only this exact version; reject unknown/missing semantic frames."""
        if record.get("record_type") != "candidate_envelope":
            raise ValueError("record_type must be candidate_envelope")
        if record.get("envelope_version") != ENVELOPE_VERSION:
            raise ValueError(f"unsupported envelope_version: {record.get('envelope_version')!r}")
        if record.get("truth_status") != TRUTH_STATUS:
            raise ValueError("candidate envelope truth_status must remain NOT_ADJUDICATED")
        semantic = record.get("semantic")
        source = record.get("source")
        if not isinstance(semantic, Mapping) or not isinstance(source, Mapping):
            raise ValueError("semantic and source must be objects")
        required = {"status", "polarity", "scope", "quantification"}
        missing = required.difference(semantic)
        if missing:
            raise ValueError(f"semantic frame missing fields: {sorted(missing)}")
        return cls(
            cbit=record.get("cbit", ""),
            semantic_status=SemanticStatus(semantic["status"]),
            polarity=SemanticPolarity(semantic["polarity"]),
            scope=SemanticScope(semantic["scope"]),
            quantification=SemanticQuantification(semantic["quantification"]),
            context=semantic.get("context"),
            modality=semantic.get("modality"),
            qualifiers=semantic.get("qualifiers", {}),
            source_assertion_uri=source.get("assertion_uri"),
            source_relation_uri=source.get("relation_uri"),
            source_weight=source.get("weight"),
            source_metadata=source.get("metadata", {}),
        )
