"""
categories.py
--------------
Minimal lexical category machinery for the grammar-learning iteration.

--------------------------------------------------------------------------
WHAT'S HARDCODED, AND THE ARGUMENT FOR WHY
--------------------------------------------------------------------------
Exactly one thing is hardcoded here: a small CLOSED-CLASS lexicon (about
20 words -- determiners, conjunctions, modal auxiliaries, a handful of
prepositions). The argument for why this is acceptable, not a cop-out:
closed classes are genuinely, finitely closed in English -- English will
not invent a new determiner next year the way it invents new nouns and
verbs constantly. And structurally, there is no way to bootstrap ANY
distributional category learning without at least one fixed anchor to
measure position against: "the word between a DETERMINER and a VERB is
probably a NOUN" is a useful, learnable-from-evidence heuristic, but only
if something already tells the system which word is the DETERMINER.
Closed-class words are that anchor.

Open-class words (nouns, verbs, adjectives, adverbs) are NOT hardcoded
anywhere. They start at status UNKNOWN and their category is inferred
purely from which structural slot they keep landing in across taught
sentences (see CategoryLearner below, and structure.py for how slots get
assigned in the first place).
"""

from __future__ import annotations
from dataclasses import dataclass, field

# --- The category set (fixed vocabulary of LABELS, not a word dictionary) --
NOUN = "NOUN"
VERB = "VERB"
ADJECTIVE = "ADJECTIVE"
ADVERB = "ADVERB"
DETERMINER = "DETERMINER"
PRONOUN = "PRONOUN"
PREPOSITION = "PREPOSITION"
CONJUNCTION = "CONJUNCTION"
AUXILIARY = "AUXILIARY"
PUNCTUATION = "PUNCTUATION"
UNKNOWN = "UNKNOWN"

OPEN_CLASSES = {NOUN, VERB, ADJECTIVE, ADVERB}
CLOSED_CLASSES = {DETERMINER, PRONOUN, PREPOSITION, CONJUNCTION, AUXILIARY, PUNCTUATION}

# --- Evidence/confidence status ladder (section 7 of the spec) -------------
STATUS_UNKNOWN = "UNKNOWN"           # no evidence at all
STATUS_PROVISIONAL = "PROVISIONAL"   # exactly one piece of evidence
STATUS_LIKELY = "LIKELY"             # 2-3 pieces, uncontradicted
STATUS_CONFIRMED = "CONFIRMED"       # 4+ pieces, uncontradicted
STATUS_CONTRADICTED = "CONTRADICTED"  # evidence points more than one way

LIKELY_MIN = 2
CONFIRMED_MIN = 4

# --- The ONE hardcoded word-level lexicon in this whole system -------------
# Deliberately tiny. Every word here is a genuine closed-class function
# word; nothing content-bearing (no nouns, verbs, adjectives) is listed.
SEED_CLOSED_CLASS: dict[str, str] = {
    "the": DETERMINER, "a": DETERMINER, "an": DETERMINER,
    "every": DETERMINER, "some": DETERMINER, "no": DETERMINER,
    "and": CONJUNCTION, "or": CONJUNCTION,
    "can": AUXILIARY, "will": AUXILIARY, "must": AUXILIARY, "might": AUXILIARY,
    "is": AUXILIARY, "are": AUXILIARY, "was": AUXILIARY, "were": AUXILIARY,
    "have": AUXILIARY, "has": AUXILIARY, "had": AUXILIARY,
    "do": AUXILIARY, "does": AUXILIARY, "did": AUXILIARY,
    "of": PREPOSITION, "to": PREPOSITION, "in": PREPOSITION,
    "on": PREPOSITION, "at": PREPOSITION, "with": PREPOSITION, "from": PREPOSITION,
    "it": PRONOUN, "they": PRONOUN, "he": PRONOUN, "she": PRONOUN,
}

# Auxiliary word -> relation it triggers when used as the sentence's main
# modal. This is the same mapping parser.py's seed grammar already
# encodes via regex; repeated here as data (not regex) because
# structure.py needs it to build a Triple, not just recognize a pattern.
AUX_RELATION: dict[str, str] = {
    "can": "CAN", "will": "WILL", "must": "MUST", "might": "MIGHT",
}


@dataclass
class CategoryEvidence:
    """Evidence accumulated for ONE word's category. A word can have
    evidence for more than one category at once (e.g. "runs" observed
    once as a NOUN by mistake, many times as a VERB) -- that's exactly
    how CONTRADICTED gets detected instead of silently averaged away."""
    counts: dict = field(default_factory=dict)  # category -> supporting count
    examples: dict = field(default_factory=dict)  # category -> list[sentence]

    def observe(self, category: str, sentence: str) -> None:
        self.counts[category] = self.counts.get(category, 0) + 1
        self.examples.setdefault(category, []).append(sentence)

    def total(self) -> int:
        return sum(self.counts.values())

    def best(self) -> tuple[str, int] | None:
        if not self.counts:
            return None
        cat = max(self.counts, key=lambda c: self.counts[c])
        return cat, self.counts[cat]

    def status(self) -> str:
        if not self.counts:
            return STATUS_UNKNOWN
        distinct = [c for c, n in self.counts.items() if n > 0]
        if len(distinct) > 1:
            return STATUS_CONTRADICTED
        _, n = self.best()
        if n == 1:
            return STATUS_PROVISIONAL
        if n < CONFIRMED_MIN:
            return STATUS_LIKELY
        return STATUS_CONFIRMED

    def confidence(self) -> float:
        """Same Laplace-smoothed style used everywhere else in this
        project: total_for_best / (total_all + 1). One observation stays
        weak; repeated, uncontradicted observations climb toward 1.0."""
        best = self.best()
        if best is None:
            return 0.0
        _, n_best = best
        return round(n_best / (self.total() + 1), 3)

    def explain(self, word: str) -> str:
        lines = [f'Word: "{word}"']
        if not self.counts:
            lines.append("  No evidence yet (UNKNOWN).")
            return "\n".join(lines)
        for cat, n in sorted(self.counts.items(), key=lambda kv: -kv[1]):
            lines.append(f"  {cat}: {n} supporting example(s)")
        lines.append(f"  Status: {self.status()}")
        lines.append(f"  Confidence (in best category): {self.confidence():.2f}")
        return "\n".join(lines)


class CategoryLearner:
    """Owns per-word category evidence for OPEN-CLASS words only. Closed-
    class words are resolved directly from SEED_CLOSED_CLASS and never
    touch this learner -- there is nothing to learn about "the"."""

    def __init__(self) -> None:
        self._evidence: dict[str, CategoryEvidence] = {}

    def seed_or_learned(self, word: str) -> tuple[str, float, str, str]:
        """Look up a word's category from EITHER source and say which.
        Returns (category, confidence, status, source) where source is
        "seed" or "learned". Never guesses -- returns (UNKNOWN, 0.0,
        STATUS_UNKNOWN, "none") if nothing is known."""
        w = word.lower()
        if w in SEED_CLOSED_CLASS:
            return SEED_CLOSED_CLASS[w], 1.0, STATUS_CONFIRMED, "seed"
        ev = self._evidence.get(w)
        if ev is None or ev.total() == 0:
            return UNKNOWN, 0.0, STATUS_UNKNOWN, "none"
        best = ev.best()
        return best[0], ev.confidence(), ev.status(), "learned"

    def observe(self, word: str, category: str, sentence: str) -> None:
        """Record real evidence (from a successfully-chunked TAUGHT
        sentence, see structure.py/structural_learner.py). Never called
        for closed-class words, and never called for a one-off positional
        guess made while merely INTERPRETING a new sentence -- only
        confirmed teaching evidence is persisted here (see
        structural_learner.py's interpret() vs teach() distinction)."""
        w = word.lower()
        if w in SEED_CLOSED_CLASS:
            return  # nothing to learn, already fixed
        self._evidence.setdefault(w, CategoryEvidence()).observe(category, sentence)

    def explain(self, word: str) -> str:
        w = word.lower()
        if w in SEED_CLOSED_CLASS:
            return f'Word: "{word}"\n  {SEED_CLOSED_CLASS[w]} (seed closed-class, fixed, not learned)'
        ev = self._evidence.get(w)
        if ev is None:
            return f'Word: "{word}"\n  No evidence yet (UNKNOWN).'
        return ev.explain(word)

    def all_learned_words(self) -> list[str]:
        return list(self._evidence.keys())

    def dump(self) -> str:
        if not self._evidence:
            return "(no open-class category evidence learned yet)"
        return "\n\n".join(self.explain(w) for w in self._evidence)
