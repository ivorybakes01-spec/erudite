"""
learned_grammar.py
-------------------
Storage, evaluation, and retrieval of LEARNED grammar rules: patterns
DISCOVERED from teaching examples, kept explicitly separate from the
hand-written SEED grammar in parser.py.

Responsibility split (see README.md for the full picture):
    sal.py             -- DISCOVERS candidate rules (via alignment)
    learned_grammar.py -- STORES, EVALUATES, RETRIEVES rules (this file)
    grammar_engine.py  -- APPLIES both seed and learned grammar to text

--------------------------------------------------------------------------
WHAT A LEARNED RULE LOOKS LIKE
--------------------------------------------------------------------------
A rule is a two-slot template:

    [SUBJECT] <fixed tokens...> [ACTION]

e.g.

    [SUBJECT] are capable of [ACTION-ing]   ->  SUBJECT -> CAN -> ACTION

`fixed_tokens` is the literal, invariant part (e.g. ("are","capable","of")).
Only the two-slot subject-before / action-after shape is supported in
this rough draft, because every taught example in this project is a
simple SUBJECT <phrase> ACTION sentence -- see README's "what to
redesign" for why richer slot placement is future work, not this
iteration's problem.
"""

from __future__ import annotations
from dataclasses import dataclass, field

# --- Promotion thresholds, centralized so they're easy to find/tune ---
# (the prompt asked for this to be configurable rather than scattered).
ESTABLISHED_MIN_SUPPORT = 4   # >= this many supporting examples, 0 contradictions -> ESTABLISHED
WEAK_MIN_SUPPORT = 2           # >= this (but below ESTABLISHED_MIN_SUPPORT) -> WEAK
# exactly 1 supporting example, 0 contradictions -> HYPOTHESIS
# any contradiction at all -> CONFLICTED (overrides everything else)

STATUS_HYPOTHESIS = "HYPOTHESIS"
STATUS_WEAK = "WEAK"
STATUS_ESTABLISHED = "ESTABLISHED"
STATUS_CONFLICTED = "CONFLICTED"


@dataclass
class LearnedRule:
    fixed_tokens: tuple  # tuple[str, ...]
    relation: str
    supporting: int = 0
    contradicting: int = 0
    examples: list = field(default_factory=list)             # (sentence_a, sentence_b)
    conflicting_relations: set = field(default_factory=set)   # other relations this pattern was also linked to

    @property
    def pattern_text(self) -> str:
        return f"[SUBJECT] {' '.join(self.fixed_tokens)} [ACTION]"

    def strength(self) -> float:
        """Same Laplace-smoothed evidence ratio as SAL's alignment
        hypotheses (see sal.py) -- one observation stays weak, repeated
        uncontradicted evidence climbs, any contradiction pulls it down.
        Explicitly NOT a calibrated probability."""
        total = self.supporting + self.contradicting
        if total == 0:
            return 0.0
        return round(self.supporting / (self.supporting + self.contradicting + 1), 3)

    def status(self) -> str:
        if self.contradicting > 0:
            return STATUS_CONFLICTED
        if self.supporting == 1:
            return STATUS_HYPOTHESIS
        if self.supporting < ESTABLISHED_MIN_SUPPORT:
            return STATUS_WEAK
        return STATUS_ESTABLISHED

    def explain(self) -> str:
        lines = [
            f"Pattern: {self.pattern_text}",
            f"Meaning: SUBJECT -> {self.relation} -> ACTION",
            "Evidence:",
            f"    supporting    = {self.supporting}",
            f"    contradicting = {self.contradicting}",
            f"Status: {self.status()}",
            f"Strength: {self.strength():.2f}",
        ]
        if self.conflicting_relations:
            lines.append(f"Conflicting relations also proposed for this pattern: "
                          f"{sorted(self.conflicting_relations)}")
        if self.examples:
            lines.append("Examples:")
            for a, b in self.examples[:5]:
                lines.append(f'    "{a}"  <->  "{b}"')
            if len(self.examples) > 5:
                lines.append(f"    ... and {len(self.examples) - 5} more")
        return "\n".join(lines)


class LearnedGrammar:
    """Owns the set of learned rules. Pure storage/evaluation/retrieval --
    it does not discover rules itself (that's sal.py's job) and does not
    decide how to combine them with the seed grammar (that's
    grammar_engine.py's job)."""

    def __init__(self) -> None:
        self._rules: dict[tuple, LearnedRule] = {}

    def propose_or_reinforce(self, fixed_tokens: tuple, relation: str,
                              sentence_a: str, sentence_b: str) -> LearnedRule:
        """Create a new rule for this exact fixed-token pattern, or
        reinforce/contradict an existing one if the pattern was already
        seen with a (possibly different) relation."""
        rule = self._rules.get(fixed_tokens)
        if rule is None:
            rule = LearnedRule(fixed_tokens=fixed_tokens, relation=relation)
            self._rules[fixed_tokens] = rule
        if rule.relation == relation:
            rule.supporting += 1
        else:
            rule.contradicting += 1
            rule.conflicting_relations.add(relation)
        rule.examples.append((sentence_a, sentence_b))
        return rule

    def all_rules(self) -> list[LearnedRule]:
        return list(self._rules.values())

    def match(self, tokens: list) -> list[tuple]:
        """
        Find every learned rule whose fixed_tokens occur contiguously
        inside `tokens`. Returns a list of (rule, subject_text,
        action_text) -- raw extracted text, not yet concept-normalized,
        so callers (grammar_engine.py) decide how to finalize it.

        This is intentionally the same "exact contiguous substring"
        matching sal.py used before -- formalizing it here doesn't make
        it smarter, just properly separated and persistent. See
        README.md's "what should be redesigned" for why this breaks on
        anything but simple SUBJECT <phrase> ACTION sentences.
        """
        results = []
        n = len(tokens)
        for rule in self._rules.values():
            m = len(rule.fixed_tokens)
            if m == 0 or m > n:
                continue
            for i in range(n - m + 1):
                if tuple(tokens[i:i + m]) == rule.fixed_tokens:
                    left, right = tokens[:i], tokens[i + m:]
                    if not left or not right:
                        continue
                    results.append((rule, " ".join(left), " ".join(right)))
        return results

    def dump(self) -> str:
        if not self._rules:
            return "(no learned grammar rules yet)"
        return "\n\n".join(
            f"Rule #{i + 1}\n{r.explain()}" for i, r in enumerate(self._rules.values())
        )
