"""
composition.py
---------------
Phase 3/4, Batch 4 (part 1): word composition analysis (spec sections
6, 7, 13) -- the SuperCompactor-3000 problem.

--------------------------------------------------------------------------
WHY THIS DOESN'T TOUCH concepts.tokenize()
--------------------------------------------------------------------------
concepts.tokenize() is load-bearing across the entire grammar/alignment
pipeline (sal.py, structure.py, grammar_engine.py, similarity.py), and
106 existing tests depend on its exact current behavior (letters and
apostrophes only -- no digits, no hyphens). Widening it to preserve
"-3000" would risk unpredictable breakage in components that have
nothing to do with word composition. Instead, this module works
directly from raw sentence text via its OWN narrower tokenizer
(raw_words), used ONLY here -- the same "parallel, non-invasive
addition" pattern morphology.py already established.

--------------------------------------------------------------------------
STRUCTURE VS MEANING -- THE LINE THIS FILE DOES NOT CROSS
--------------------------------------------------------------------------
Everything in this file answers "what pieces might this word be made
of," using pure orthographic shape: hyphens, digit runs, capital-letter
boundaries. Nothing here says what any piece MEANS, or that a trailing
digit run means "model number" or "device." Detecting a SHAPE FEATURE
(e.g. "this word ends in digits") is hardcoded, the same way detecting
that a token is punctuation is hardcoded -- it's an orthographic
observation, not a semantic claim. What a shape feature statistically
CORRELATES with is handled entirely by lexicon.py's CompositionLearner,
which requires actual repeated teaching evidence and produces nothing
for a shape it has never seen associated with anything.
"""

from __future__ import annotations
import re


def raw_words(sentence: str) -> list[str]:
    """Like concepts.tokenize(), but preserves digits and hyphens --
    used ONLY for composition analysis. E.g. "SuperCompactor-3000" stays
    intact as one raw word instead of being reduced to "supercompactor"."""
    return re.findall(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", sentence)


def split_components(word: str) -> list[str]:
    """Structural decomposition of ONE raw word into candidate sub-word
    pieces, using only shape: explicit hyphen/underscore separators,
    digit-vs-letter boundaries, and CamelCase capital boundaries.
    "SuperCompactor-3000" -> ["Super", "Compactor", "3000"]."""
    parts = re.split(r"[-_]+", word)
    pieces: list[str] = []
    for part in parts:
        pieces.extend(_split_letters_and_digits(part))
    return [p for p in pieces if p]


def _split_letters_and_digits(part: str) -> list[str]:
    chunks = re.findall(r"[A-Za-z]+|[0-9]+", part)
    out: list[str] = []
    for chunk in chunks:
        if chunk.isdigit():
            out.append(chunk)
        else:
            camel = re.findall(r"[A-Z][a-z]*|[a-z]+", chunk)
            out.extend(camel if camel else [chunk])
    return out


# --- Shape features -- structural predicates only, no semantics --------
TRAILING_DIGITS = "TRAILING_DIGITS"
MULTI_PART_COMPOUND = "MULTI_PART_COMPOUND"
HYPHENATED = "HYPHENATED"


def detect_shape_features(word: str) -> set:
    """Purely orthographic observations about a word's shape. This is
    the hardcoded part (justified above); NONE of these tags carry any
    meaning by themselves -- see lexicon.CompositionLearner for how (and
    whether) a shape feature ever gets connected to a semantic guess."""
    components = split_components(word)
    features = set()
    if components and components[-1].isdigit():
        features.add(TRAILING_DIGITS)
    if len(components) >= 2:
        features.add(MULTI_PART_COMPOUND)
    if "-" in word:
        features.add(HYPHENATED)
    return features


# ===========================================================================
# COMPOUND DETECTION (Phase 3 next iteration, layer 4)
# ===========================================================================
# A different decomposition mode from AffixLearner: BOTH pieces of a
# compound are full, independently known words ("tooth" + "brush"), not
# a known base plus a leftover bound morpheme. The one hardcoded
# structural assumption here (stated once, not scattered): English
# compounds are right-headed -- "toothbrush" IS A brush, "blackbird" IS
# A bird -- so the right-hand piece becomes the head/IS_A target and the
# left-hand piece becomes a modifier. This is the same "isolate the one
# hardcoded assumption and say so" pattern used throughout this project
# (see structure.py's SVO assumption).

def split_compound(word: str, known_words: set, min_piece_len: int = 2) -> tuple | None:
    """Try every split point; return (modifier, head) if BOTH pieces are
    known words, else None. When multiple valid splits exist, prefers
    the one with the LONGEST head (right-hand piece) -- a longer known-
    word match is less likely to be a coincidental short overlap."""
    w = word.lower()
    if w in known_words:
        return None
    candidates = []
    for i in range(min_piece_len, len(w) - min_piece_len + 1):
        left, right = w[:i], w[i:]
        if left in known_words and right in known_words:
            candidates.append((left, right))
    if not candidates:
        return None
    candidates.sort(key=lambda pair: -len(pair[1]))
    return candidates[0]
