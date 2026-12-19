"""
similarity.py
-------------
Layer 1.5: "do these two expressions mean roughly the same thing?"

This is explicitly kept SEPARATE from relations.py's implication logic.
Similarity answers "how close are these two ideas", which is symmetric
and graded. Implication answers "does one follow from the other", which
is directional and (in this prototype) closer to boolean. Conflating them
was exactly what the prompt warned against: CAN and WILL can be "close"
in similarity space while still not implying each other.

Representation choice: rather than a large opaque embedding, each parsed
sentence is represented as a small, NAMED feature vector:

    [subject_match, relation_closeness, object_match]

Every dimension has an explicit meaning and can be printed. This directly
satisfies the prompt's "keep the representation as interpretable and
minimal as reasonably possible" instruction. A real embedding model would
be a reasonable upgrade later (see README.md "what to redesign"), but
isn't justified for a 3-relation, ~10-concept toy world.

For sentences that fail to parse into a Triple, we fall back to plain
token-overlap (Jaccard) similarity, which is cruder but still fully
inspectable -- no hidden model is invoked.
"""

from __future__ import annotations
from dataclasses import dataclass
import re

from eru.language.parser import Triple, parse
from eru.knowledge.graph.relations import relation_closeness


@dataclass(frozen=True)
class SemanticVector:
    subject_match: float
    relation_closeness: float
    object_match: float
    source: Triple | None  # what triple this vector was built from

    def as_dict(self) -> dict:
        return {
            "subject_match": round(self.subject_match, 3),
            "relation_closeness": round(self.relation_closeness, 3),
            "object_match": round(self.object_match, 3),
        }

    def overall(self) -> float:
        """Simple, explicit weighted average -- not learned, easy to
        change. Relation closeness counts less than subject/object
        identity because two triples about completely different things
        shouldn't be called "similar" just because both are modal."""
        weights = {"subject_match": 0.4, "relation_closeness": 0.2, "object_match": 0.4}
        return (
            weights["subject_match"] * self.subject_match
            + weights["relation_closeness"] * self.relation_closeness
            + weights["object_match"] * self.object_match
        )


def vector_between(t1: Triple, t2: Triple) -> SemanticVector:
    subj = 1.0 if t1.subject == t2.subject else 0.0
    obj = 1.0 if t1.obj == t2.obj else 0.0
    rel = relation_closeness(t1.relation, t2.relation)
    # source is left as None here since this vector describes a *pair*,
    # not a single sentence; callers keep the two source triples separately.
    return SemanticVector(subject_match=subj, relation_closeness=rel, object_match=obj, source=None)


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-zA-Z']+", text.lower()))


def _jaccard(a: str, b: str) -> float:
    ta, tb = _tokenize(a), _tokenize(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


@dataclass
class SimilarityResult:
    score: float
    method: str            # "structural" | "token_overlap"
    detail: dict
    triple_a: Triple | None
    triple_b: Triple | None


def sentence_similarity(sentence_a: str, sentence_b: str) -> SimilarityResult:
    """
    Top-level entry point: compare two raw sentences.

    Prefers the structural (triple-based) comparison when both sentences
    parse successfully, since that's the interpretable, principled path.
    Falls back to token overlap only when parsing fails -- and says so
    explicitly in the result, rather than silently mixing methods.
    """
    t1, t2 = parse(sentence_a), parse(sentence_b)
    if t1 is not None and t2 is not None:
        vec = vector_between(t1, t2)
        return SimilarityResult(
            score=vec.overall(),
            method="structural",
            detail=vec.as_dict(),
            triple_a=t1,
            triple_b=t2,
        )
    score = _jaccard(sentence_a, sentence_b)
    return SimilarityResult(
        score=score,
        method="token_overlap",
        detail={"jaccard": round(score, 3)},
        triple_a=t1,
        triple_b=t2,
    )
