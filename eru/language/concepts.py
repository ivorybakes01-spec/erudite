"""
concepts.py
-----------
Layer 0: turning raw surface words into canonical "concept symbols".

This is intentionally the dumbest possible component. Its only job is to
collapse superficial variation (case, simple plurals, articles) so that
"Dogs", "dog", and "a dog" all resolve to the same concept token: DOG.

This is NOT meant to be a real morphological analyzer. It's a stand-in
that should be replaced later by something that actually understands
morphology, multi-word concepts, word sense disambiguation, etc.
That limitation is called out explicitly in README.md.
"""

from __future__ import annotations
import re

# A tiny stoplist of leading articles/determiners we strip when normalizing
# a noun phrase into a single concept symbol.
_LEADING_DETERMINERS = {"a", "an", "the", "some", "any"}

# Hand-written irregular plural/singular exceptions. Deliberately tiny.
_IRREGULAR_SINGULAR = {
    "people": "person",
    "children": "child",
    "mice": "mouse",
    "geese": "goose",
    "wolves": "wolf",
}


def _singularize(word: str) -> str:
    """Very naive singularizer. Good enough for the toy dataset only."""
    if word in _IRREGULAR_SINGULAR:
        return _IRREGULAR_SINGULAR[word]
    if word.endswith("ies") and len(word) > 3:
        return word[:-3] + "y"
    if word.endswith("es") and len(word) > 3 and word[-3] in "sxzh":
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss") and len(word) > 1:
        return word[:-1]
    return word


def normalize_phrase(phrase: str) -> str:
    """
    Turn a noun phrase like "A dog" or "dogs" into a canonical concept
    symbol like "DOG".

    This treats the whole phrase as a single concept token (joined with
    underscores) rather than trying to do real compositional parsing of
    noun phrases. That's a known simplification -- see README.md.
    """
    words = re.findall(r"[a-zA-Z']+", phrase.lower())
    words = [w for w in words if w not in _LEADING_DETERMINERS]
    if not words:
        return ""
    words = [_singularize(w) for w in words]
    return "_".join(words).upper()


def normalize_verb(phrase: str) -> str:
    """
    Normalize a verb/predicate PHRASE to a canonical symbol.

    HISTORY: this was originally written assuming a single word, and
    silently mangled multi-word input by stripping spaces entirely
    (e.g. "hit things" -> "hitthings", losing the word boundary). That
    bug was latent and invisible until Phase 3/4's lexicon.py started
    combining output from TWO different pipelines (parser.py's seed
    grammar, which captures an entire multi-word predicate as one
    regex group, and structure.py's chunker, which correctly separates
    verb from object) -- the two disagreed on the symbol for the exact
    same fact ("A hammer can hit things." produced both HIT_THING and
    HITTHINGS as distinct, spurious concepts). Fixed here rather than
    left as two inconsistent pipelines, since correctness of THIS
    function is a precondition for lexicon.py's core assumption that
    the same fact always normalizes to the same symbol.

    Multi-word phrases now join with "_" the same way normalize_phrase
    already does for noun phrases, and only the LAST word gets the
    tense-stripping treatment (crude, but consistent -- "hit things"
    -> "HIT_THING", matching structure.py's independently-computed
    "hit" + "things" -> "HIT_THING" exactly).
    """
    words = re.findall(r"[a-zA-Z']+", phrase.lower())
    if not words:
        return ""
    words = [_singularize(w) if i == len(words) - 1 else w for i, w in enumerate(words)]
    out = []
    for i, w in enumerate(words):
        if i == len(words) - 1:
            if w.endswith("ing") and len(w) > 5:
                w = w[:-3]
            elif w.endswith("ed") and len(w) > 4:
                w = w[:-2]
        out.append(w)
    return "_".join(out).upper()


def tokenize(sentence: str) -> list[str]:
    """Ordered, lowercase, punctuation-stripped tokens. Deliberately no
    stemming/singularizing here -- that happens only once, downstream,
    when a final subject/object phrase is extracted (via normalize_phrase
    / normalize_verb above), so alignment/matching steps see exactly what
    was written. Lives here (rather than in sal.py) so both sal.py and
    grammar_engine.py can use it without creating an import cycle between
    those two modules."""
    return re.findall(r"[a-zA-Z']+", sentence.lower())
