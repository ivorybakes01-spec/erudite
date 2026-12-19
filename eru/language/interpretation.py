"""
interpretation.py
------------------
Just the `Candidate` result type: a proposed triple with its provenance,
confidence, and status -- never silently promoted to a fact.

This lives in its own tiny module (rather than in sal.py, where it
originated) purely so that both sal.py and grammar_engine.py can use it
without creating an import cycle: grammar_engine.py needs it too, and
sal.py needs to import GrammarEngine from grammar_engine.py, so Candidate
can't live in either of those two files.
"""

from __future__ import annotations
from dataclasses import dataclass

from eru.language.parser import Triple


@dataclass
class Candidate:
    triple: Triple | None
    confidence: float
    status: str    # "CONFIRMED" | "PROVISIONAL" | "UNKNOWN"
    evidence: str
    source: str     # e.g. "seed_grammar" | "seed_grammar_generic" | "learned_grammar" | "none"

    def explain(self) -> str:
        if self.triple is None:
            return (
                "Candidate: <none -- I don't know how to structure this sentence yet>\n"
                f"  Reason: {self.evidence}\n"
                f"  Status: {self.status}"
            )
        return (
            f"Candidate:\n"
            f"    {self.triple.subject} -> {self.triple.relation} -> {self.triple.obj}\n"
            f"  Evidence:\n"
            f"    {self.evidence}\n"
            f"  Confidence: {self.confidence:.2f}\n"
            f"  Status: {self.status}"
        )
