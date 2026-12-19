"""Isolated rule-based counterfactual comparisons."""

from __future__ import annotations

from dataclasses import dataclass

from eru.dev.interface import CBitInput, DeveloperInterface
from eru.knowledge.core.semantic_core import (
    EvidenceOrigin,
    EvidenceStance,
    Polarity,
    Proposition,
    PropositionAssessment,
    PropositionId,
)
from eru.knowledge.core.triple_rules import InferenceRun
from eru.runtime.cbit_conversation import format_cbit


@dataclass(frozen=True)
class CounterfactualConclusion:
    proposition: Proposition
    assessment: PropositionAssessment
    cbit: str


@dataclass(frozen=True)
class CounterfactualAssessmentChange:
    proposition: Proposition
    baseline: PropositionAssessment
    hypothetical: PropositionAssessment
    cbit: str


@dataclass(frozen=True)
class CounterfactualComparison:
    lost: tuple[CounterfactualConclusion, ...]
    gained: tuple[CounterfactualConclusion, ...]
    reassessed: tuple[CounterfactualAssessmentChange, ...]
    retained_count: int
    baseline_converged: bool
    hypothetical_converged: bool
    baseline_stop_reason: str | None
    hypothetical_stop_reason: str | None


def compare_assuming_absent(
    interface: DeveloperInterface,
    proposition_ids: tuple[PropositionId | str, ...],
    *,
    max_inferences: int = 1_000,
) -> CounterfactualComparison:
    """Compare active-rule conclusions with selected facts withheld in a clone."""
    identifiers = tuple(PropositionId(str(item)) for item in proposition_ids)
    if not identifiers:
        raise ValueError("at least one supported proposition is required")
    if max_inferences < 1:
        raise ValueError("max_inferences must be at least 1")

    baseline = _restore_clean_branch(interface)
    hypothetical = _restore_clean_branch(interface, identifiers)
    hypothetical_core = hypothetical.workspace.reasoner.core
    for proposition_id in identifiers:
        if hypothetical_core.get_proposition(proposition_id) is None:
            raise KeyError(f"unknown counterfactual proposition: {proposition_id}")
        hypothetical.add_evidence(
            proposition_id,
            EvidenceStance.CHALLENGES,
            "counterfactual:assumption",
            1.0,
            origin=EvidenceOrigin.TESTIMONY,
            content="This proposition is withheld in the hypothetical branch.",
        )

    baseline_run = baseline.infer(max_inferences=max_inferences)
    hypothetical_run = hypothetical.infer(max_inferences=max_inferences)
    return _compare_branches(baseline, hypothetical, baseline_run, hypothetical_run)


def compare_assuming_replacement(
    interface: DeveloperInterface,
    proposition_ids: tuple[PropositionId | str, ...],
    replacement: CBitInput,
    *,
    max_inferences: int = 1_000,
) -> CounterfactualComparison:
    """Compare conclusions after replacing supported facts in an isolated branch."""
    identifiers = tuple(PropositionId(str(item)) for item in proposition_ids)
    if not identifiers:
        raise ValueError("at least one supported proposition is required")
    if max_inferences < 1:
        raise ValueError("max_inferences must be at least 1")

    baseline = _restore_clean_branch(interface)
    hypothetical = _restore_clean_branch(interface, identifiers)
    for proposition_id in identifiers:
        if hypothetical.workspace.reasoner.core.get_proposition(proposition_id) is None:
            raise KeyError(f"unknown counterfactual proposition: {proposition_id}")
        hypothetical.add_evidence(
            proposition_id,
            EvidenceStance.CHALLENGES,
            "counterfactual:assumption",
            1.0,
            origin=EvidenceOrigin.TESTIMONY,
            content="This proposition is replaced in the hypothetical branch.",
        )

    replacement_observation = hypothetical.observe(replacement)
    replacement_id = replacement_observation.cbit.id
    if replacement_id in identifiers:
        raise ValueError("the replacement CBIT must differ from the original CBIT")
    hypothetical = _restore_clean_branch(
        hypothetical,
        clear_evidence_ids=(replacement_id,),
    )
    hypothetical.add_evidence(
        replacement_id,
        EvidenceStance.SUPPORTS,
        "counterfactual:assumption",
        1.0,
        origin=EvidenceOrigin.TESTIMONY,
        content="This proposition is assumed in the hypothetical branch.",
    )

    baseline_run = baseline.infer(max_inferences=max_inferences)
    hypothetical_run = hypothetical.infer(max_inferences=max_inferences)
    return _compare_branches(baseline, hypothetical, baseline_run, hypothetical_run)


def _compare_branches(
    baseline: DeveloperInterface,
    hypothetical: DeveloperInterface,
    baseline_run: InferenceRun,
    hypothetical_run: InferenceRun,
) -> CounterfactualComparison:
    baseline_conclusions = _supported_conclusions(baseline)
    hypothetical_conclusions = _supported_conclusions(hypothetical)

    baseline_ids = set(baseline_conclusions)
    hypothetical_ids = set(hypothetical_conclusions)
    lost = tuple(
        conclusion
        for identifier, conclusion in baseline_conclusions.items()
        if identifier not in hypothetical_ids
    )
    gained = tuple(
        conclusion
        for identifier, conclusion in hypothetical_conclusions.items()
        if identifier not in baseline_ids
    )
    shared_ids = baseline_ids & hypothetical_ids
    reassessed = tuple(
        CounterfactualAssessmentChange(
            baseline_conclusions[identifier].proposition,
            baseline_conclusions[identifier].assessment,
            hypothetical_conclusions[identifier].assessment,
            hypothetical_conclusions[identifier].cbit,
        )
        for identifier in baseline_conclusions
        if identifier in shared_ids
        if baseline_conclusions[identifier].assessment
        is not hypothetical_conclusions[identifier].assessment
    )
    return CounterfactualComparison(
        lost,
        gained,
        reassessed,
        len(shared_ids) - len(reassessed),
        baseline_run.converged,
        hypothetical_run.converged,
        baseline_run.stopped_reason,
        hypothetical_run.stopped_reason,
    )


def _restore_clean_branch(
    interface: DeveloperInterface,
    withheld_ids: tuple[PropositionId, ...] = (),
    *,
    clear_evidence_ids: tuple[PropositionId, ...] = (),
) -> DeveloperInterface:
    snapshot = interface.snapshot()
    workspace = snapshot.get("workspace")
    if not isinstance(workspace, dict):
        raise TypeError("interface snapshot workspace must be an object")
    reasoner = workspace.get("reasoner")
    if not isinstance(reasoner, dict):
        raise TypeError("workspace snapshot reasoner must be an object")
    core = reasoner.get("core")
    if not isinstance(core, dict):
        raise TypeError("reasoner snapshot core must be an object")
    core["derivations"] = []

    evidence_to_clear = {str(item) for item in clear_evidence_ids}
    if withheld_ids or clear_evidence_ids:
        raw_evidence = core.get("evidence")
        if not isinstance(raw_evidence, list) or not all(
            isinstance(item, dict) for item in raw_evidence
        ):
            raise TypeError("core snapshot evidence must be a list of objects")
        withheld_keys = {str(item) for item in withheld_ids}
        removed_evidence_ids = {
            str(item["id"])
            for item in raw_evidence
            if (
                item.get("proposition_id") in withheld_keys
                and item.get("stance") == EvidenceStance.SUPPORTS.value
                or item.get("proposition_id") in evidence_to_clear
            )
            and isinstance(item.get("id"), str)
        }
        core["evidence"] = [
            item
            for item in raw_evidence
            if not (
                (
                    item.get("proposition_id") in withheld_keys
                    and item.get("stance") == EvidenceStance.SUPPORTS.value
                )
                or item.get("proposition_id") in evidence_to_clear
            )
        ]
        for key in ("quantity_measurements", "spatial_positions", "spatial_regions"):
            records = core.get(key)
            if not isinstance(records, list) or not all(
                isinstance(item, dict) for item in records
            ):
                raise TypeError(f"core snapshot {key} must be a list of objects")
            core[key] = [
                item
                for item in records
                if item.get("evidence_id") not in removed_evidence_ids
            ]
    return DeveloperInterface.restore(snapshot)


def _supported_conclusions(
    interface: DeveloperInterface,
) -> dict[PropositionId, CounterfactualConclusion]:
    core = interface.workspace.reasoner.core
    supported = {
        PropositionAssessment.SUPPORTED,
        PropositionAssessment.INFERRED,
    }
    return {
        proposition.id: CounterfactualConclusion(
            proposition,
            assessment,
            format_cbit(core, proposition),
        )
        for proposition in core.propositions()
        if proposition.polarity is Polarity.POSITIVE
        and (assessment := core.assessment_for(proposition.id)) in supported
    }
