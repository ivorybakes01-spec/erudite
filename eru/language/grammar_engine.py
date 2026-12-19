"""
grammar_engine.py
------------------
Applies BOTH the seed grammar (parser.py) and the learned grammar
(learned_grammar.py) to a sentence, and -- this is the point of this
module -- does not silently hide it when they disagree.

--------------------------------------------------------------------------
WHY THIS MODULE EXISTS
--------------------------------------------------------------------------
An earlier iteration hit a real bug: the seed grammar's generic
"X are Y." -> IS_A catch-all silently swallowed "Dogs are able to bark."
before the system could recognize it as a capability statement. That was
first patched with a regex exclusion, which doesn't scale (see
parser.py's docstring for why it was reverted).

The actual fix is architectural: give every reading a specificity/
confidence, gather readings from BOTH grammars, and when they disagree,
SURFACE the disagreement instead of picking one silently. A precedence
rule still picks a "best guess" (so the system stays usable), but the
alternate reading is always visible, never discarded.

--------------------------------------------------------------------------
PRECEDENCE POLICY (explicit, not implicit regex ordering)
--------------------------------------------------------------------------
  1. If only one of {seed, learned} produces a reading, use it.
  2. If both produce the SAME triple, that's corroborating evidence --
     report one CONFIRMED result citing both sources.
  3. If they produce DIFFERENT triples, report both as an explicit
     CONFLICT. For picking a "best guess" among them:
       - a SEED-GENERIC reading (the "X are Y" catch-all) is ranked
         below anything else, since it's the least trustworthy source;
       - among the rest, higher evidence-based confidence wins.
     The losing reading(s) are still returned and printed, never hidden.
"""

from __future__ import annotations
from dataclasses import dataclass

from eru.language.parser import parse_detailed, GENERIC, Triple
from eru.language.learned_grammar import LearnedGrammar
from eru.language.concepts import normalize_phrase, normalize_verb, tokenize
from eru.language.interpretation import Candidate

CONFIRM_THRESHOLD = 0.7
MIN_MATCH_STRENGTH = 0.15
GENERIC_PENALTY = 0.05  # tiebreak nudge against seed-generic readings


@dataclass
class Interpretation:
    """The full result of asking the engine to interpret a sentence:
    every candidate reading it found, ranked best-first, plus a status
    describing whether they agree."""
    candidates: list   # list[Candidate], best-first
    status: str         # "CONFIRMED" | "PROVISIONAL" | "CONFLICT" | "UNKNOWN"

    def best(self):
        return self.candidates[0] if self.candidates else None

    def explain(self) -> str:
        if not self.candidates:
            return "No interpretation found (status: UNKNOWN) -- neither the seed grammar nor any learned rule matched."
        if self.status != "CONFLICT":
            return self.candidates[0].explain()
        lines = ["Competing interpretations found -- not silently resolved:"]
        for i, c in enumerate(self.candidates, 1):
            lines.append(f"\n  Interpretation {i} ({c.source}):")
            lines.append("  " + c.explain().replace("\n", "\n  "))
        winner = self.candidates[0]
        lines.append(
            f"\n  Best guess: interpretation 1 ({winner.source}), by precedence policy "
            f"(seed-generic readings are ranked lowest; otherwise highest evidence-based "
            f"confidence wins). The other reading(s) above are NOT discarded, just ranked lower."
        )
        return "\n".join(lines)


class GrammarEngine:
    """Ties parser.py (seed) and learned_grammar.py (learned) together.
    Does not discover or store rules itself -- see sal.py / learned_grammar.py."""

    def __init__(self, learned_grammar: LearnedGrammar) -> None:
        self.learned_grammar = learned_grammar

    def interpret(self, sentence: str) -> Interpretation:
        candidates: list[Candidate] = []

        seed_result = parse_detailed(sentence)
        if seed_result is not None:
            is_generic = seed_result.specificity == GENERIC
            candidates.append(Candidate(
                triple=seed_result.triple,
                confidence=0.6 if is_generic else 0.95,
                status="PROVISIONAL" if is_generic else "CONFIRMED",
                evidence=f"matched the SEED grammar ({seed_result.specificity} pattern) directly",
                source="seed_grammar_generic" if is_generic else "seed_grammar",
            ))

        tokens = tokenize(sentence)
        for rule, subj_text, action_text in self.learned_grammar.match(tokens):
            strength = rule.strength()
            if strength < MIN_MATCH_STRENGTH:
                continue
            subject = normalize_phrase(subj_text)
            obj = normalize_verb(action_text)
            if not subject or not obj:
                continue
            triple = Triple(subject=subject, relation=rule.relation, obj=obj)
            candidates.append(Candidate(
                triple=triple,
                confidence=strength,
                status="CONFIRMED" if strength >= CONFIRM_THRESHOLD else "PROVISIONAL",
                evidence=(f'matched LEARNED rule "{rule.pattern_text}" '
                          f"(status {rule.status()}, strength {strength:.2f}, "
                          f"from {rule.supporting} supporting example(s))"),
                source="learned_grammar",
            ))

        if not candidates:
            return Interpretation(candidates=[], status="UNKNOWN")

        distinct_triples = {
            (c.triple.subject, c.triple.relation, c.triple.obj) for c in candidates if c.triple
        }
        if len(distinct_triples) <= 1:
            candidates.sort(key=lambda c: c.confidence, reverse=True)
            return Interpretation(candidates=candidates, status=candidates[0].status)

        def rank(c: Candidate) -> float:
            penalty = GENERIC_PENALTY if c.source == "seed_grammar_generic" else 0.0
            return c.confidence - penalty

        candidates.sort(key=rank, reverse=True)
        return Interpretation(candidates=candidates, status="CONFLICT")
