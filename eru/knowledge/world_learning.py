"""Auditable review packets for learning from new world observations.

Review is read-only. It identifies candidate revisions and provenance gaps;
only a separate explicit adjudication may change canonical knowledge status.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from eru.knowledge.core.semantic_core import KnowledgeStatus, SemanticCore
from eru.knowledge.core.semantic_core_models import (
    EvidenceId, PropositionId, ProvenanceEntityType,
)
from eru.knowledge.situation_model import (
    ChangeKind,
    SituationComparison,
    SituationSnapshot,
    compare_situations,
)


class ExperienceRevisionKind(str, Enum):
    NEW_SUPPORT = "NEW_SUPPORT"
    SUPPORT_WITHDRAWN = "SUPPORT_WITHDRAWN"
    EXPLICIT_CONTRADICTION = "EXPLICIT_CONTRADICTION"
    VALUE_OR_RELATION_CHANGE = "VALUE_OR_RELATION_CHANGE"
    UNRESOLVED_CHANGE = "UNRESOLVED_CHANGE"
    NEW_EVIDENCE_NO_STATE_CHANGE = "NEW_EVIDENCE_NO_STATE_CHANGE"


class ProvenanceIndependence(str, Enum):
    EXPLICITLY_SUPPORTED = "EXPLICITLY_SUPPORTED"
    POSSIBLY_DEPENDENT = "POSSIBLY_DEPENDENT"
    UNKNOWN = "UNKNOWN"
    NOT_APPLICABLE = "NOT_APPLICABLE"


@dataclass(frozen=True)
class ExperienceRevisionCandidate:
    proposition_id: PropositionId
    kind: ExperienceRevisionKind
    previous_evidence_ids: tuple[EvidenceId, ...]
    new_evidence_ids: tuple[EvidenceId, ...]
    provenance_independence: ProvenanceIndependence
    warnings: tuple[str, ...]
    requires_adjudication: bool = True


@dataclass(frozen=True)
class ExperienceReviewPacket:
    comparison: SituationComparison
    candidates: tuple[ExperienceRevisionCandidate, ...]
    global_warnings: tuple[str, ...]
    canonical_state_changed: bool = False


class WorldExperienceLearner:
    """Build evidence-preserving review packets without automatic learning writes."""

    def review(
        self,
        core: SemanticCore,
        earlier: SituationSnapshot,
        later: SituationSnapshot,
    ) -> ExperienceReviewPacket:
        comparison = compare_situations(earlier, later)
        old = {item.proposition.id: item for item in earlier.observations}
        new = {item.proposition.id: item for item in later.observations}
        candidates: list[ExperienceRevisionCandidate] = []
        seen: set[PropositionId] = set()

        for change in comparison.changes:
            old_item, new_item = change.earlier, change.later
            item = new_item or old_item
            if item is None:
                continue
            proposition_id = item.proposition.id
            if proposition_id in seen:
                continue
            seen.add(proposition_id)
            old_ids = () if old_item is None else old_item.active_evidence_ids
            new_ids = () if new_item is None else new_item.active_evidence_ids
            old_set, new_set = set(old_ids), set(new_ids)
            added = tuple(eid for eid in new_ids if eid not in old_set)
            if change.kind is ChangeKind.NEWLY_SUPPORTED:
                kind = ExperienceRevisionKind.NEW_SUPPORT
            elif change.kind is ChangeKind.NO_LONGER_SUPPORTED:
                kind = ExperienceRevisionKind.SUPPORT_WITHDRAWN
            elif change.kind is ChangeKind.CONTRADICTED:
                kind = ExperienceRevisionKind.EXPLICIT_CONTRADICTION
            elif change.kind in {ChangeKind.VALUE_CHANGED, ChangeKind.RELATION_CHANGED}:
                kind = ExperienceRevisionKind.VALUE_OR_RELATION_CHANGE
            elif change.kind is ChangeKind.UNRESOLVED:
                kind = ExperienceRevisionKind.UNRESOLVED_CHANGE
            elif added:
                kind = ExperienceRevisionKind.NEW_EVIDENCE_NO_STATE_CHANGE
            else:
                continue
            independence, warnings = _independence_review(core, tuple(dict.fromkeys((*old_ids, *added))))
            candidates.append(ExperienceRevisionCandidate(
                proposition_id, kind, tuple(old_ids), added, independence, warnings,
            ))

        global_warnings: list[str] = []
        if comparison.unobserved_earlier_ids or comparison.unobserved_later_ids:
            global_warnings.append("UNOBSERVED_PROPOSITIONS_ARE_NOT_NEGATIVE_EVIDENCE")
        if earlier.scope != later.scope:
            global_warnings.append("SNAPSHOT_SCOPES_DIFFER")
        global_warnings.append("REVIEW_PACKET_DID_NOT_MUTATE_CANONICAL_KNOWLEDGE")
        return ExperienceReviewPacket(
            comparison, tuple(candidates), tuple(global_warnings), False,
        )

    @staticmethod
    def adjudicate_status(
        core: SemanticCore,
        candidate: ExperienceRevisionCandidate,
        status: KnowledgeStatus,
        *,
        actor: str,
        reason: str,
    ):
        """Apply an explicit user adjudication through SemanticCore's audit API."""
        if actor.strip().casefold() != "user":
            raise PermissionError("world-experience candidates require explicit user adjudication")
        if not reason.strip():
            raise ValueError("adjudication reason must not be empty")
        if core.get_proposition(candidate.proposition_id) is None:
            raise KeyError(f"unknown candidate proposition: {candidate.proposition_id}")
        return core.set_status(
            candidate.proposition_id, status, actor="user", authority="user",
            reason=reason,
        )


def _independence_review(
    core: SemanticCore,
    evidence_ids: tuple[EvidenceId, ...],
) -> tuple[ProvenanceIndependence, tuple[str, ...]]:
    if len(evidence_ids) < 2:
        return ProvenanceIndependence.NOT_APPLICABLE, ()
    records = []
    for evidence_id in evidence_ids:
        evidence = core.get_evidence(evidence_id)
        if evidence is None:
            raise KeyError(f"unknown evidence ID: {evidence_id}")
        records.append(evidence)
    warnings: list[str] = []
    origins = [item.underlying_origin_id for item in records]
    sources = [item.source_id for item in records]
    if len(records) > 1 and any(value is None for value in origins):
        warnings.append("UNDERLYING_ORIGIN_MISSING")
    known_origins = [value for value in origins if value is not None]
    if len(known_origins) != len(set(known_origins)):
        warnings.append("MULTIPLE_RECORDS_SHARE_AN_UNDERLYING_ORIGIN")
        return ProvenanceIndependence.POSSIBLY_DEPENDENT, tuple(warnings)
    if len(records) > 1 and any(value is None for value in sources):
        warnings.append("STABLE_SOURCE_ID_MISSING")
    known_sources = [value for value in sources if value is not None]
    if len(known_sources) != len(set(known_sources)):
        warnings.append("MULTIPLE_RECORDS_SHARE_A_SOURCE")
    evidence_id_set = {str(item.id) for item in records}
    pair_relations = {}
    for relation in core.provenance_relations():
        if (
            relation.subject_type is not ProvenanceEntityType.EVIDENCE
            or relation.object_type is not ProvenanceEntityType.EVIDENCE
            or relation.subject_id not in evidence_id_set
            or relation.object_id not in evidence_id_set
            or relation.subject_id == relation.object_id
        ):
            continue
        pair = frozenset((relation.subject_id, relation.object_id))
        pair_relations.setdefault(pair, set()).add(relation.relation.value)
    dependent_kinds = {"SAME_ORIGIN", "DERIVED_FROM", "POSSIBLE_DUPLICATE"}
    if any(kinds.intersection(dependent_kinds) for kinds in pair_relations.values()):
        warnings.append("PROVENANCE_RECORDS_INDICATE_DEPENDENCE_OR_DUPLICATION")
        return ProvenanceIndependence.POSSIBLY_DEPENDENT, tuple(warnings)
    expected_pairs = {
        frozenset((str(records[i].id), str(records[j].id)))
        for i in range(len(records))
        for j in range(i + 1, len(records))
    }
    if expected_pairs and all(
        "INDEPENDENCE_SUPPORTED" in pair_relations.get(pair, set())
        for pair in expected_pairs
    ):
        return ProvenanceIndependence.EXPLICITLY_SUPPORTED, tuple(warnings)
    warnings.append("INDEPENDENCE_HAS_NOT_BEEN_ESTABLISHED")
    return ProvenanceIndependence.UNKNOWN, tuple(warnings)
