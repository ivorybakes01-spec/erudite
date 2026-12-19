"""Small deterministic response layer over semantic questions and proofs."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Callable

from eru.retrieval.cold_hot_query import (
    CONTRADICTED,
    ColdHotAnswer,
    ColdHotProofQuery,
    SUPPORTED,
)
from eru.language.parser import Triple
from eru.retrieval.proof_evaluator import ValidProof
from eru.runtime.query_extraction import extract_information_need
from eru.semantics.semantic import Negation, Proposition, SemanticStatus, parse_semantic
from eru.semantics.semantic_extraction import SemanticExtractor


class ResponseKind(str, Enum):
    ANSWER = "ANSWER"
    CONTRADICTED = "CONTRADICTED"
    UNKNOWN = "UNKNOWN"
    DONT_UNDERSTAND = "DONT_UNDERSTAND"
    ACKNOWLEDGE = "ACKNOWLEDGE"


@dataclass(frozen=True)
class ResponseDecision:
    kind: ResponseKind
    conclusion: Triple | None = None
    proofs: tuple[ValidProof, ...] = ()
    explanation: tuple[Triple, ...] = ()
    proof_pattern: str | None = None
    negative: bool = False


class ResponseRealizer:
    """Turn response decisions into a small set of inspectable templates."""

    def realize(self, decision: ResponseDecision) -> str:
        if decision.kind == ResponseKind.UNKNOWN:
            return "I don't know."
        if decision.kind == ResponseKind.CONTRADICTED:
            if decision.conclusion is None:
                return "No."
            return f"No. {self._negative_sentence(decision.conclusion)}"
        if decision.kind == ResponseKind.DONT_UNDERSTAND:
            return "I don't understand the question yet."
        if decision.kind == ResponseKind.ACKNOWLEDGE:
            if decision.conclusion is None:
                return "Okay."
            if decision.negative:
                return f"Okay. {self._negative_sentence(decision.conclusion)}"
            return f"Okay. {self._sentence(decision.conclusion)}"
        if decision.conclusion is None:
            return "I don't know."
        answer = f"Yes. {self._sentence(decision.conclusion)}"
        if decision.explanation:
            premises = ", and ".join(
                self._sentence(premise, capitalize=False).rstrip(".")
                for premise in decision.explanation
            )
            answer = (
                f"Yes. {self._sentence(decision.conclusion).rstrip('.')} "
                f"because {premises}."
            )
        return answer

    def _negative_sentence(self, triple: Triple) -> str:
        subject = self._noun(triple.subject)
        obj = self._noun(triple.obj)
        if triple.relation == "CAN":
            text = f"{self._indefinite(subject)} cannot {obj}"
        elif triple.relation == "WILL":
            text = f"{self._indefinite(subject)} will not {obj}"
        else:
            text = f"{self._indefinite(subject)} does not {triple.relation.lower()} {obj}"
        return text[:1].upper() + text[1:] + "."

    def _sentence(self, triple: Triple, *, capitalize: bool = True) -> str:
        subject = self._noun(triple.subject)
        obj = self._noun(triple.obj)
        if triple.relation == "IS_A":
            text = f"{self._indefinite(subject)} is {self._indefinite(obj)}"
        elif triple.relation == "CAN":
            text = f"{self._indefinite(subject)} can {obj}"
        elif triple.relation == "WILL":
            text = f"{self._indefinite(subject)} will {obj}"
        elif triple.relation == "NEEDS":
            text = f"{self._indefinite(subject)} needs {obj}"
        else:
            text = f"{self._indefinite(subject)} {triple.relation.lower()} {obj}"
        text = text.rstrip(".") + "."
        return text[:1].upper() + text[1:] if capitalize else text

    @staticmethod
    def _noun(value: str) -> str:
        return value.lower().replace("_", " ")

    @staticmethod
    def _indefinite(noun: str) -> str:
        return ("an " if noun[:1] in "aeiou" else "a ") + noun


class ResponseLayer:
    """Orchestrate semantic parsing, proof querying, and response realization."""

    def __init__(
        self,
        proof_query: ColdHotProofQuery,
        realizer: ResponseRealizer | None = None,
        *,
        add_fact: Callable[[Triple], None] | None = None,
    ) -> None:
        self.proof_query = proof_query
        self.realizer = realizer or ResponseRealizer()
        self.extractor = SemanticExtractor()
        self._add_fact = add_fact or proof_query.store.add

    def decide(self, text: str) -> ResponseDecision:
        result = parse_semantic(text)
        need = extract_information_need(result)
        if need is None:
            return ResponseDecision(ResponseKind.DONT_UNDERSTAND)
        answer: ColdHotAnswer = self.proof_query.answer(need)
        if answer.state == CONTRADICTED:
            return ResponseDecision(
                ResponseKind.CONTRADICTED,
                conclusion=answer.negative_facts[0],
            )
        if answer.state != SUPPORTED:
            return ResponseDecision(ResponseKind.UNKNOWN)
        proof = answer.proofs[0]
        explanation = proof.premises if len(proof.premises) > 1 else ()
        return ResponseDecision(
            ResponseKind.ANSWER,
            conclusion=proof.conclusion,
            proofs=answer.proofs,
            explanation=explanation,
            proof_pattern=proof.requirement.pattern,
        )

    def respond(self, text: str) -> str:
        return self.realizer.realize(self.decide(text))

    def teach(self, text: str) -> ResponseDecision:
        result = parse_semantic(text)
        meaning = result.meaning
        if (
            result.status != SemanticStatus.UNDERSTOOD
            or not isinstance(meaning, (Proposition, Negation))
        ):
            return ResponseDecision(ResponseKind.DONT_UNDERSTAND)
        extracted = self.extractor.extract(result)
        if not extracted:
            return ResponseDecision(ResponseKind.DONT_UNDERSTAND)
        extraction = extracted[0]
        if extraction.negative:
            self.proof_query.store.add_negative(extraction.triple)
        else:
            self._add_fact(extraction.triple)
        return ResponseDecision(
            ResponseKind.ACKNOWLEDGE,
            conclusion=extraction.triple,
            negative=extraction.negative,
        )

    def acknowledge(self, text: str) -> str:
        return self.realizer.realize(self.teach(text))
