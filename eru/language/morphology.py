"""
morphology.py
-------------
Phase 3/4, Batch 2 of 5: learning morphological transformations from
evidence (spec section 5), instead of the hardcoded stemmer rules that
have quietly been doing this job since iteration 1 (concepts.py's
_singularize and normalize_verb's tense-stripping).

--------------------------------------------------------------------------
WHY THIS DOESN'T REPLACE concepts.py's STEMMER
--------------------------------------------------------------------------
concepts.py's hardcoded stripping rules stay exactly as they are --
ripping them out would break normalize_phrase/normalize_verb, which
every other module depends on for turning surface text into a stable
concept symbol. This module is DELIBERATELY a parallel, independent
system: it learns and records suffix patterns as EVIDENCE, inspectable
on their own terms, without being wired into the critical path that
concept-symbol generation depends on. Section 18's philosophy applies
here directly: "seed machinery provides enough structure to bootstrap
learning; learned machinery expands what the system can recognize" --
concepts.py IS the seed machinery (it has to be, or nothing else could
even start), and morphology.py is the learned layer sitting alongside
it, not replacing it.

--------------------------------------------------------------------------
WHERE THE (base, variant) PAIRS COME FROM
--------------------------------------------------------------------------
lexicon.py already tracks, per concept, every raw surface word that was
ever used for it (Concept.surface_forms) -- e.g. teaching "A dog is an
animal." and "Dogs run." independently produces surface_forms =
{"dog", "dogs"} for the same DOG concept, because concepts.normalize_phrase
already collapses both to the same symbol (that's the pre-existing
hardcoded stemmer at work). This module doesn't do that collapsing --
it OBSERVES it after the fact: whenever a concept gains a second surface
form, that pair is exactly the kind of evidence a real learner would
want ("these two strings apparently mean the same thing -- what's the
relationship between them?"). Lexicon.teach() calls observe_pair() for
every new surface form against every existing one for that concept.
"""

from __future__ import annotations
from dataclasses import dataclass, field

STATUS_UNKNOWN = "UNKNOWN"
STATUS_PROVISIONAL = "PROVISIONAL"
STATUS_LIKELY = "LIKELY"
STATUS_CONFIRMED = "CONFIRMED"
CONFIRMED_MIN = 4


@dataclass
class MorphPattern:
    suffix: str                          # e.g. "s", "ed", "ing", "ning" -- DISCOVERED, not hardcoded
    supporting: int = 0
    examples: list = field(default_factory=list)   # list[(base, variant)]
    label: str | None = None              # human-readable guess, display-only (see _guess_label)

    def status(self) -> str:
        if self.supporting == 0:
            return STATUS_UNKNOWN
        if self.supporting == 1:
            return STATUS_PROVISIONAL
        if self.supporting < CONFIRMED_MIN:
            return STATUS_LIKELY
        return STATUS_CONFIRMED

    def strength(self) -> float:
        return round(self.supporting / (self.supporting + 1), 3)

    def explain(self) -> str:
        lines = [
            f'Suffix pattern: base + "{self.suffix}"' + (f"  (looks {self.label})" if self.label else ""),
            f"    supporting examples: {self.supporting}",
            f"    status: {self.status()}  (strength {self.strength():.2f})",
        ]
        if self.examples:
            lines.append("    observed pairs:")
            for base, variant in self.examples[:6]:
                lines.append(f'        {base} -> {variant}')
            if len(self.examples) > 6:
                lines.append(f"        ... and {len(self.examples) - 6} more")
        return "\n".join(lines)


def _guess_label(suffix: str) -> str | None:
    """Display-only heuristic naming a discovered suffix pattern in
    human terms. This does NOT affect whether the pattern is usable --
    apply() below works purely from suffix-string evidence, with or
    without a label. Purely for making dump() output readable, per
    section 16's inspectability requirement."""
    if suffix.endswith("ing"):
        return "PROGRESSIVE-like"
    if suffix.endswith("ed"):
        return "PAST-like"
    if suffix in ("s", "es"):
        return "PLURAL-like"
    return None


class MorphologyLearner:
    def __init__(self) -> None:
        self._patterns: dict[str, MorphPattern] = {}
        self._seen_pairs: set = set()   # avoid double-counting the same (base,variant) pair

    def observe_pair(self, word_a: str, word_b: str) -> MorphPattern | None:
        """Given two surface forms believed to refer to the same
        concept, hypothesize a suffix transformation between them. Only
        handles simple prefix+suffix relationships (dog/dogs, walk/
        walked) -- genuinely irregular pairs (go/went, mouse/mice) are
        NOT discoverable this way and are explicitly out of scope; see
        README. Returns None for anything that isn't a clean prefix
        relationship, rather than forcing a guess."""
        a, b = word_a.lower(), word_b.lower()
        if a == b:
            return None
        if len(a) > len(b):
            a, b = b, a
        if not b.startswith(a):
            return None
        pair_key = (a, b)
        if pair_key in self._seen_pairs:
            return self._patterns.get(b[len(a):])
        self._seen_pairs.add(pair_key)

        suffix = b[len(a):]
        if not suffix:
            return None
        pattern = self._patterns.setdefault(suffix, MorphPattern(suffix=suffix))
        pattern.supporting += 1
        pattern.examples.append((a, b))
        pattern.label = _guess_label(suffix)
        return pattern

    def find(self, suffix: str) -> MorphPattern | None:
        return self._patterns.get(suffix)

    def all_patterns(self) -> list:
        return list(self._patterns.values())

    def strip_candidates(self, word: str, min_status: str = STATUS_LIKELY) -> list[tuple[str, MorphPattern]]:
        """Given a novel word, propose candidate base forms by stripping
        any sufficiently-evidenced learned suffix. Does NOT check
        whether the resulting base is an actual known word -- that's
        the caller's job (lexicon.py cross-references against known
        concepts). This function only knows about morphological shape,
        nothing about meaning -- keeping the separation of concerns
        consistent with the rest of this project."""
        order = {STATUS_UNKNOWN: 0, STATUS_PROVISIONAL: 1, STATUS_LIKELY: 2, STATUS_CONFIRMED: 3}
        threshold = order[min_status]
        w = word.lower()
        out = []
        for suffix, pattern in self._patterns.items():
            if order[pattern.status()] < threshold:
                continue
            if w.endswith(suffix) and len(w) > len(suffix):
                out.append((w[: -len(suffix)], pattern))
        out.sort(key=lambda pair: -pair[1].strength())
        return out

    def dump(self) -> str:
        if not self._patterns:
            return "(no morphological patterns learned yet)"
        return "\n\n".join(p.explain() for p in self._patterns.values())


# ===========================================================================
# AFFIX DECOMPOSITION (Phase 3 next iteration, layers 1-3)
# ===========================================================================
# MorphologyLearner above handles INFLECTIONAL pairs -- two surface forms
# of the SAME concept (dog/dogs). AffixLearner handles DERIVATIONAL
# decomposition -- splitting ONE unfamiliar word into a known base plus
# a leftover piece, where the result is typically a DIFFERENT concept
# related to the base ("compactor" is not a form of "compact", it's a
# new concept -- a thing that compacts).
#
# NO AFFIX LIST IS HARDCODED ANYWHERE. Candidate affixes are discovered
# the same way every other pattern in this project is: decompose() tries
# every possible split point against whatever known-words set the caller
# supplies, and accepts a split only if the remainder is an EXACT match
# for an existing known word. A single successful decomposition is weak
# evidence (could be coincidental -- "cat" is technically "c" + "at" if
# "c" happened to be a known word, which is exactly why min_base_len and
# repeated-evidence status exist); the same stripped piece recurring
# across several DIFFERENT words is what actually earns an affix real
# standing (see AffixPattern.status()).

@dataclass
class AffixPattern:
    affix: str
    position: str                          # "prefix" | "suffix"
    supporting: int = 0
    examples: list = field(default_factory=list)   # list[(base, derived_word)]

    def status(self) -> str:
        if self.supporting == 0:
            return STATUS_UNKNOWN
        if self.supporting == 1:
            return STATUS_PROVISIONAL
        if self.supporting < CONFIRMED_MIN:
            return STATUS_LIKELY
        return STATUS_CONFIRMED

    def strength(self) -> float:
        return round(self.supporting / (self.supporting + 1), 3)

    def explain(self) -> str:
        lines = [
            f'Affix pattern: {self.position} "{self.affix}"',
            f"    supporting examples: {self.supporting}",
            f"    status: {self.status()}  (strength {self.strength():.2f})",
        ]
        if self.examples:
            lines.append("    observed decompositions:")
            for base, derived in self.examples[:6]:
                if self.position == "suffix":
                    lines.append(f'        {derived} = {base} + "{self.affix}"')
                else:
                    lines.append(f'        {derived} = "{self.affix}" + {base}')
        return "\n".join(lines)


class AffixLearner:
    def __init__(self) -> None:
        self._patterns: dict[tuple, AffixPattern] = {}   # (position, affix) -> pattern
        self._seen: set = set()

    def decompose(self, word: str, known_words: set, min_base_len: int = 2) -> tuple | None:
        """Try to split `word` into (known base) + (leftover affix), or
        (leftover affix) + (known base). Prefers the SHORTEST valid
        affix found (a shorter recurring piece is more likely to be a
        genuine, reusable morpheme than a long one that happens to
        overlap). Returns (position, affix, base) or None. Read-only --
        does not touch _patterns; call observe_decomposition() to record
        evidence once the caller decides this decomposition is worth
        keeping (see lexicon.py -- only TEACHING writes evidence)."""
        w = word.lower()
        if w in known_words or len(w) <= min_base_len:
            return None
        best = None
        for k in range(1, len(w) - min_base_len + 1):
            base, affix = w[:-k], w[-k:]
            if base in known_words and (best is None or len(affix) < len(best[1])):
                best = ("suffix", affix, base)
        for k in range(1, len(w) - min_base_len + 1):
            affix, base = w[:k], w[k:]
            if base in known_words and (best is None or len(affix) < len(best[1])):
                best = ("prefix", affix, base)
        return best

    def observe_decomposition(self, position: str, affix: str, base: str, derived_word: str) -> AffixPattern:
        key = (position, affix)
        seen_key = (position, affix, base, derived_word)
        pattern = self._patterns.setdefault(key, AffixPattern(affix=affix, position=position))
        if seen_key not in self._seen:
            self._seen.add(seen_key)
            pattern.supporting += 1
            pattern.examples.append((base, derived_word))
        return pattern

    def find(self, position: str, affix: str) -> AffixPattern | None:
        return self._patterns.get((position, affix))

    def all_patterns(self) -> list:
        return list(self._patterns.values())

    def dump(self) -> str:
        if not self._patterns:
            return "(no affix patterns learned yet)"
        return "\n\n".join(p.explain() for p in self._patterns.values())
