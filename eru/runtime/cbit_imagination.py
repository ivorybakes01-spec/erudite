"""Symbolic, isolated imagination over explicit CBIT assumptions and rules."""

from __future__ import annotations

from dataclasses import dataclass

from eru.contracts.cbit_runtime import CBitImaginationView
from eru.knowledge.core.creativity import HypotheticalScenario
from eru.knowledge.core.semantic_core import (
    EvidenceStance,
    PropositionId,
    SemanticCore,
)
from eru.knowledge.core.triple_rules import InferenceRun
from eru.runtime.cbit_conversation import format_cbit, parse_cbit_tuple


@dataclass(frozen=True)
class ImaginedConclusion:
    cbit: str
    rule: str
    premise_ids: tuple[str, ...]


@dataclass(frozen=True)
class ImaginationResult:
    scenario: HypotheticalScenario
    assumption: str
    conclusions: tuple[ImaginedConclusion, ...]
    inference_run: InferenceRun


def imagine_from_cbit(
    interface: CBitImaginationView,
    assumption_text: str,
    *,
    max_inferences: int = 1_000,
) -> ImaginationResult:
    """Run registered rules from a hypothetical CBIT without changing facts."""
    if max_inferences < 1:
        raise ValueError("max_inferences must be at least 1")
    observation = interface.observe(parse_cbit_tuple(assumption_text))
    assumption_id = observation.cbit.id
    assumption = format_cbit(
        interface.workspace.reasoner.core,
        observation.cbit.proposition,
    )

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
    raw_evidence = core.get("evidence")
    if not isinstance(raw_evidence, list) or not all(
        isinstance(item, dict) for item in raw_evidence
    ):
        raise TypeError("core snapshot evidence must be a list of objects")
    removed_evidence_ids = {
        str(item["id"])
        for item in raw_evidence
        if item.get("proposition_id") == str(assumption_id)
        and isinstance(item.get("id"), str)
    }
    core["evidence"] = [
        item
        for item in raw_evidence
        if item.get("proposition_id") != str(assumption_id)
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

    hypothetical = CBitImaginationView.restore(snapshot)
    hypothetical.add_evidence(
        assumption_id,
        EvidenceStance.SUPPORTS,
        "imagination:assumption",
        1.0,
        content="Temporary assumption for this isolated imagination run.",
    )
    inference_run = hypothetical.infer(max_inferences=max_inferences)
    core = hypothetical.workspace.reasoner.core
    conclusions = tuple(
        ImaginedConclusion(
            format_cbit(core, result.conclusion),
            result.derivation.rule,
            tuple(str(item) for item in result.derivation.premises),
        )
        for result in inference_run.inferences
        if result.conclusion.id != assumption_id
        and _depends_on_assumption(
            core,
            result.conclusion.id,
            assumption_id,
        )
    )
    all_possibilities = tuple(dict.fromkeys(item.cbit for item in conclusions))
    omitted_possibilities = len(all_possibilities) > 18 or not inference_run.converged
    possibilities = all_possibilities[:18 if omitted_possibilities else 19]
    if omitted_possibilities:
        possibilities = (
            *possibilities,
            "Additional rule-derived possibilities may remain or were omitted.",
        )
    if not possibilities:
        possibilities = (
            "No additional CBITs followed from this assumption and the registered rules.",
        )
    scenario = interface.imagine(
        (assumption_id,),
        assumptions=(f"For this scenario only, assume {assumption}.",),
        possibilities=possibilities,
        context=observation.cbit.proposition.context,
    )
    return ImaginationResult(
        scenario,
        assumption,
        conclusions,
        inference_run,
    )


def _depends_on_assumption(
    core: SemanticCore,
    proposition_id: PropositionId,
    assumption_id: PropositionId,
) -> bool:
    pending = [proposition_id]
    visited: set[PropositionId] = set()
    while pending:
        current = pending.pop()
        if current == assumption_id:
            return True
        if current in visited:
            continue
        visited.add(current)
        pending.extend(
            premise_id
            for derivation in core.derivations_for(current)
            for premise_id in derivation.premises
        )
    return False
