"""
proof_evaluator.py
------------------
Evaluate declarative ProofRequirement data against finite candidate facts.

This module does not retrieve, infer, or mutate knowledge. It only finds
complete variable bindings whose premises are present in the supplied facts.
"""

from __future__ import annotations

from dataclasses import dataclass

from eru.language.parser import Triple
from eru.retrieval.proof_matching import match_requirement, match_template
from eru.retrieval.proof_retrieval import ProofRequirement, ProofVariable


@dataclass(frozen=True)
class ProofBinding:
    values: tuple[tuple[str, str], ...]

    def get(self, name: str) -> str | None:
        return dict(self.values).get(name)

    def as_dict(self) -> dict[str, str]:
        return dict(self.values)


@dataclass(frozen=True)
class ValidProof:
    requirement: ProofRequirement
    binding: ProofBinding
    premises: tuple[Triple, ...]

    @property
    def conclusion(self) -> Triple:
        return Triple(*self.requirement.conclusion)

    @property
    def identity(
        self,
    ) -> tuple[
        str,
        tuple[tuple[str | ProofVariable, ...], ...],
        tuple[str, str, str],
        ProofBinding,
        tuple[Triple, ...],
    ]:
        """Return the structural identity of this proof path."""
        return (
            self.requirement.pattern,
            self.requirement.premises,
            self.requirement.conclusion,
            self.binding,
            self.premises,
        )

    def explain(self) -> str:
        bindings = ", ".join(f"{key}={value}" for key, value in self.binding.values)
        premise_text = "\n".join(f"  {premise}" for premise in self.premises)
        return (
            f"Proof: {self.conclusion}\n"
            f"  bindings: {bindings or '(none)'}\n"
            f"  premises:\n{premise_text}"
        )


class ProofEvaluator:
    """Find all complete proofs described by declarative requirements."""

    def evaluate(
        self,
        requirement: ProofRequirement,
        facts: list[Triple] | tuple[Triple, ...],
    ) -> list[ValidProof]:
        unique_facts = list(dict.fromkeys(facts))
        proofs: list[ValidProof] = []
        proof_identities: set[tuple] = set()
        self._append_matches(requirement, unique_facts, proofs, proof_identities)
        return proofs

    def evaluate_all(
        self,
        requirements: list[ProofRequirement] | tuple[ProofRequirement, ...],
        facts: list[Triple] | tuple[Triple, ...],
    ) -> list[ValidProof]:
        proofs: list[ValidProof] = []
        proof_identities: set[tuple] = set()
        unique_facts = list(dict.fromkeys(facts))
        for requirement in requirements:
            self._append_matches(
                requirement, unique_facts, proofs, proof_identities
            )
        return proofs

    @staticmethod
    def _append_matches(
        requirement: ProofRequirement,
        facts: list[Triple],
        proofs: list[ValidProof],
        proof_identities: set[tuple],
    ) -> None:
        for bindings, premises in match_requirement(requirement, facts):
            proof = ValidProof(
                requirement,
                ProofBinding(tuple(sorted(bindings.items()))),
                premises,
            )
            if proof.identity not in proof_identities:
                proofs.append(proof)
                proof_identities.add(proof.identity)

    @staticmethod
    def _matches(
        template: tuple[str | ProofVariable, ...],
        fact: Triple,
        bindings: dict[str, str],
    ) -> bool:
        return match_template(template, fact, bindings)
