"""
grammar_patterns.py
--------------------
Learns recurring CATEGORY-SEQUENCE patterns (section 4 of the spec),
distinct from learned_grammar.py's GrammarRule in one crucial way:

    learned_grammar.GrammarRule   fixed LITERAL tokens    ("are","capable","of")
    grammar_patterns.GrammarPattern  fixed CATEGORY labels  (DET, NOUN, VERB, DET, NOUN)

A GrammarRule can only fire if those exact words reappear. A
GrammarPattern fires on ANY sentence whose words classify into the same
category sequence -- "The dog chased the cat." and "The bird chased the
mouse." both produce the signature (DET, NOUN, VERB, DET, NOUN), so three
examples with six *different* nouns are what it takes to notice the
pattern, not one memorized sentence.

This is intentionally a much cruder generalization than real syntax: it
is blind to anything beyond the flat category sequence (no recursion, no
recognition that "the big dog" and "the dog" share a head noun in
different-length NPs -- those would be different-length signatures and
hence different, unrelated patterns to this module). See README.md for
why that's an acknowledged limitation, not an oversight.
"""

from __future__ import annotations
from dataclasses import dataclass, field

STATUS_UNKNOWN = "UNKNOWN"
STATUS_PROVISIONAL = "PROVISIONAL"
STATUS_LIKELY = "LIKELY"
STATUS_CONFIRMED = "CONFIRMED"
STATUS_CONTRADICTED = "CONTRADICTED"

LIKELY_MIN = 2
CONFIRMED_MIN = 4


@dataclass
class GrammarPattern:
    signature: tuple            # tuple[str, ...] of category labels
    role_map: tuple              # tuple[tuple[int, str], ...] -- (token index, ROLE)
    relation_role: str | None = None   # which ROLE label denotes the relation-triggering
                                          # word (e.g. AUX position), if any
    supporting: int = 0
    contradicting: int = 0
    examples: list = field(default_factory=list)     # raw taught sentences
    contradicting_examples: list = field(default_factory=list)

    def strength(self) -> float:
        total = self.supporting + self.contradicting
        if total == 0:
            return 0.0
        return round(self.supporting / (self.supporting + self.contradicting + 1), 3)

    def status(self) -> str:
        if self.contradicting > 0:
            return STATUS_CONTRADICTED
        if self.supporting == 0:
            return STATUS_UNKNOWN
        if self.supporting == 1:
            return STATUS_PROVISIONAL
        if self.supporting < CONFIRMED_MIN:
            return STATUS_LIKELY
        return STATUS_CONFIRMED

    def explain(self) -> str:
        lines = [
            f"Signature: {' '.join(self.signature)}",
            f"Roles: " + ", ".join(f"{i}:{role}" for i, role in self.role_map),
            "Evidence:",
            f"    supporting    = {self.supporting}",
            f"    contradicting = {self.contradicting}",
            f"Status: {self.status()}",
            f"Strength: {self.strength():.2f}",
        ]
        if self.examples:
            lines.append("Examples:")
            for ex in self.examples[:5]:
                lines.append(f'    "{ex}"')
            if len(self.examples) > 5:
                lines.append(f"    ... and {len(self.examples) - 5} more")
        return "\n".join(lines)


class GrammarPatternLearner:
    """Pure storage/evaluation/retrieval, mirroring learned_grammar.py's
    separation of concerns. Does not decide how a sentence gets turned
    into a category signature in the first place -- that's
    structure.py's job."""

    def __init__(self) -> None:
        self._patterns: dict[tuple, GrammarPattern] = {}

    def observe(self, signature: tuple, role_map: tuple, sentence: str,
                relation_role: str | None = None, agree: bool = True) -> GrammarPattern:
        pattern = self._patterns.get(signature)
        if pattern is None:
            pattern = GrammarPattern(signature=signature, role_map=role_map, relation_role=relation_role)
            self._patterns[signature] = pattern
        if agree:
            pattern.supporting += 1
            pattern.examples.append(sentence)
        else:
            pattern.contradicting += 1
            pattern.contradicting_examples.append(sentence)
        return pattern

    def find(self, signature: tuple) -> GrammarPattern | None:
        return self._patterns.get(signature)

    def all_patterns(self) -> list[GrammarPattern]:
        return list(self._patterns.values())

    def dump(self) -> str:
        if not self._patterns:
            return "(no grammar patterns learned yet)"
        return "\n\n".join(
            f"Pattern #{i + 1}\n{p.explain()}" for i, p in enumerate(self._patterns.values())
        )
