"""
lexicon.py
----------
Phase 3/4, Batch 1 of 5: multi-layer confidence separation (spec section
1) and a first concept model (sections 2, 3, 4 partial, 9).

--------------------------------------------------------------------------
WHY A CONCEPT IS NOT A DEFINITION
--------------------------------------------------------------------------
There is no `definition: str` field anywhere in this file. A Concept is
a bundle of accumulated evidence: which surface words point to it, and
which (relation, target) pairs have been observed for it, each with its
own supporting/contradicting counts. "What DOG means" is never stored as
a sentence -- it's whatever you get by walking `DOG.relations`. This
mirrors graph.py's Edge model on purpose: the two are conceptually the
same idea (accumulated, evidenced, directional facts) applied at two
different layers -- graph.py answers "what do I believe is true of the
world," lexicon.py answers "what do I know about this word/concept."
They are kept as separate stores rather than merged (wiring them
together for inheritance-style reasoning is Batch 3's job, not this
one's -- see README).

--------------------------------------------------------------------------
NO DUPLICATED EVIDENCE
--------------------------------------------------------------------------
Category (NOUN/VERB/etc.) evidence is NOT re-stored here. `Concept`
tracks which surface words belong to it; when asked to explain itself,
it looks up each surface word's category status directly from the
`CategoryLearner` it's given (categories.py), rather than keeping a
second copy that could drift out of sync. Same principle the project
has used throughout (SAL reuses parser.py's seed grammar rather than
re-deriving relation meanings; structure.py reuses sal.learned_grammar
rather than re-deriving connector phrases).

--------------------------------------------------------------------------
WHERE RELATION EVIDENCE ACTUALLY COMES FROM
--------------------------------------------------------------------------
Lexicon.teach() does NOT re-implement sentence parsing. It calls the
TWO existing extraction pipelines and merges what they find:

  1. structural_learner.teach() -- structure.py's bootstrap chunker,
     which currently handles CAN/WILL/MUST/MIGHT/DOES-shaped sentences
     (see structural_learner.py).
  2. parser.parse() -- the original seed grammar, which already
     correctly handles "X is a Y." (IS_A) and "X needs Y." (NEEDS) --
     shapes structure.py's chunker does not yet support (a real,
     documented gap; see README "what's still missing").

This is a deliberate reuse, not a duplication: rather than teaching
structure.py to understand copula sentences too (which would be
solving the same problem twice), Lexicon simply asks both existing
components what they know and folds the results together.
"""

from __future__ import annotations
from dataclasses import dataclass, field

from eru.language.parser import parse as seed_parse
from eru.language.concepts import normalize_phrase

STATUS_UNKNOWN = "UNKNOWN"
STATUS_PROVISIONAL = "PROVISIONAL"
STATUS_LIKELY = "LIKELY"
STATUS_CONFIRMED = "CONFIRMED"
STATUS_CONTRADICTED = "CONTRADICTED"
CONFIRMED_MIN = 4

# Provenance tags (spec section 20) -- deliberately separate from the
# confidence STATUS ladder above. Status answers "how much evidence do
# I have"; origin answers "where did this fact come from in the first
# place." A single relation has exactly one origin but its status can
# still change over time as more evidence arrives.
ORIGIN_SEEDED = "SEEDED"             # from hardcoded bootstrap machinery
ORIGIN_LEARNED = "LEARNED"           # from an explicit teach() call
ORIGIN_INFERRED = "INFERRED"         # derived via graph.py-style inference (Batch 3)
ORIGIN_HYPOTHESIZED = "HYPOTHESIZED"  # a provisional guess, not asserted as fact (Batch 4)


@dataclass
class SemanticRelation:
    """One (relation, target) edge for a concept, evidenced the same way
    everything else in this project is: counts, not a boolean."""
    relation: str
    target: str
    supporting: int = 0
    contradicting: int = 0
    evidence: list = field(default_factory=list)   # raw taught sentences -- provenance
    origin: str = ORIGIN_LEARNED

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

    def strength(self) -> float:
        total = self.supporting + self.contradicting
        if total == 0:
            return 0.0
        return round(self.supporting / (self.supporting + self.contradicting + 1), 3)

    def explain(self) -> str:
        lines = [
            f"{self.relation} -> {self.target}",
            f"    origin: {self.origin}",
            f"    supporting: {self.supporting}, contradicting: {self.contradicting}",
            f"    status: {self.status()}  (strength {self.strength():.2f})",
        ]
        if self.evidence:
            lines.append("    evidence:")
            for e in self.evidence[:5]:
                lines.append(f'        "{e}"')
            if len(self.evidence) > 5:
                lines.append(f"        ... and {len(self.evidence) - 5} more")
        return "\n".join(lines)


@dataclass
class Concept:
    name: str                                          # canonical symbol, e.g. "DOG"
    surface_forms: set = field(default_factory=set)     # raw words seen, e.g. {"dog","dogs"}
    relations: dict = field(default_factory=dict)        # (relation, target) -> SemanticRelation

    def observe_relation(self, relation: str, target: str, sentence: str,
                          origin: str = ORIGIN_LEARNED, agree: bool = True) -> SemanticRelation:
        key = (relation, target)
        rel = self.relations.get(key)
        if rel is None:
            rel = SemanticRelation(relation=relation, target=target, origin=origin)
            self.relations[key] = rel
        if agree:
            rel.supporting += 1
            if sentence and sentence not in rel.evidence:
                rel.evidence.append(sentence)
        else:
            rel.contradicting += 1
        return rel

    def relations_of_type(self, relation: str) -> list:
        return [r for (rel, _), r in self.relations.items() if rel == relation]

    def explain(self, category_learner=None) -> str:
        lines = [f"CONCEPT: {self.name}"]
        lines.append(f"  Surface forms seen: {sorted(self.surface_forms) or '(none directly taught yet)'}")
        if category_learner is not None and self.surface_forms:
            lines.append("  Category evidence (delegated to CategoryLearner, not duplicated):")
            for w in sorted(self.surface_forms):
                cat, conf, status, source = category_learner.seed_or_learned(w)
                lines.append(f"    {w} -> {cat}  (status={status}, confidence={conf:.2f}, source={source})")
        if self.relations:
            lines.append("  Semantic relations:")
            for r in self.relations.values():
                lines.append("    " + r.explain().replace("\n", "\n    "))
        else:
            lines.append("  Semantic relations: (none yet)")
        return "\n".join(lines)


class Lexicon:
    def __init__(self, morphology=None, composition=None, affixes=None) -> None:
        self._concepts: dict[str, Concept] = {}
        # Optional: a morphology.MorphologyLearner, fed every time a
        # concept gains a NEW surface form (see teach() below). Kept
        # optional/injectable rather than always-on internal state, same
        # pattern as StructuralGrammarLearner(learned_grammar=...).
        self.morphology = morphology
        # Optional: a CompositionLearner (below), fed a brand-new
        # concept's shape features when first seen, and correlated
        # against whatever semantic relation it eventually receives.
        self.composition = composition
        # Optional: a morphology.AffixLearner. When a genuinely new
        # concept's first surface form can be decomposed into a known
        # base + affix ("compactor" = "compact" + "-or"), this records
        # a DERIVED_FROM relation AND feeds the affix itself into
        # `composition` as a shape feature -- see _add_surface_form.
        self.affixes = affixes
        self._pending_shape_words: dict[str, str] = {}   # concept symbol -> raw word (for composition)

    def _get_or_create(self, name: str) -> Concept:
        name = name.upper()
        is_new = name not in self._concepts
        if is_new:
            self._concepts[name] = Concept(name=name)
        return self._concepts[name]

    def _observe_concept_relation(self, concept: Concept, relation: str, target: str,
                                   sentence: str, origin: str) -> "SemanticRelation":
        rel = concept.observe_relation(relation, target, sentence, origin=origin)
        if self.composition is not None:
            self.composition.observe_outcome(concept.name, relation, target, sentence)
        return rel

    def get(self, name: str) -> Concept | None:
        return self._concepts.get(name.upper())

    def all_concepts(self) -> list:
        return list(self._concepts.values())

    def _known_words(self) -> set:
        words = set()
        for c in self._concepts.values():
            words.update(c.surface_forms)
        return words

    def _find_concept_by_surface_form(self, word: str) -> str | None:
        word = word.lower()
        for c in self._concepts.values():
            if word in c.surface_forms:
                return c.name
        return None

    def _add_surface_form(self, concept: Concept, word: str, sentence: str = "", shape_word: str = None) -> None:
        word = word.lower()
        is_new_word = word not in concept.surface_forms

        # Only attempt decomposition on a concept's FIRST surface form --
        # i.e. only for genuinely brand-new concepts, not reinforcement
        # of ones we already have real evidence about. Trying to
        # "explain" an already-known word would be pointless (and could
        # produce spurious decompositions of common short words).
        if is_new_word and not concept.surface_forms and self.affixes is not None:
            known = self._known_words()
            decomposition = self.affixes.decompose(word, known)
            if decomposition:
                position, affix, base = decomposition
                base_symbol = self._find_concept_by_surface_form(base)
                if base_symbol:
                    self.affixes.observe_decomposition(position, affix, base, word)
                    # DERIVED_FROM is a structural/morphological fact about
                    # the STRING (this word's surface form is built from
                    # that other word), not a semantic claim about the
                    # world -- so it's fine to store directly, unlike a
                    # semantic hypothesis (see hypothesize_composition,
                    # which never writes anything).
                    concept.observe_relation("DERIVED_FROM", base_symbol, sentence, origin=ORIGIN_LEARNED)
                    if self.composition is not None:
                        self.composition.observe_feature(
                            concept.name, f"AFFIX_{position.upper()}_{affix.upper()}")

        if self.morphology is not None and is_new_word:
            for existing in concept.surface_forms:
                self.morphology.observe_pair(existing, word)
        if self.composition is not None:
            self.composition.observe_word_shape(concept.name, shape_word or word)
        concept.surface_forms.add(word)

    # ------------------------------------------------------------- teach
    def teach(self, sentence: str, structural_learner) -> list:
        """The ONLY way relation evidence enters the lexicon -- there is
        no other write path. Returns the SemanticRelation objects that
        were touched, for callers that want to show what was learned."""
        touched: list = []

        struct_result = structural_learner.teach(sentence)
        if not struct_result.needs_input and struct_result.spans:
            from eru.language.structural_learner import to_parser_triple
            for structural_triple, span in zip(struct_result.triples, struct_result.spans):
                t = to_parser_triple(structural_triple)
                concept = self._get_or_create(t.subject)
                self._add_surface_form(concept, span.subject.head.text, sentence)
                touched.append(self._observe_concept_relation(concept, t.relation, t.obj, sentence, ORIGIN_LEARNED))
                obj_concept = self._get_or_create(t.obj)  # stub node so relation targets are always inspectable
                if span.obj:
                    self._add_surface_form(obj_concept, span.obj.head.text, sentence)
                elif structural_triple.obj is None:
                    # A pure verb relation with no trailing object (e.g.
                    # "A dog can bark." -> CAN -> BARK) -- register the
                    # raw verb word as a surface form of ITS OWN concept
                    # too. Without this, "compact" (from "can compact")
                    # would never become a known word, and AffixLearner
                    # could never find it as the base of "compactor" --
                    # a real gap found while building this feature.
                    self._add_surface_form(obj_concept, structural_triple.verb, sentence)

        seed_triple = seed_parse(sentence)
        if seed_triple is not None:
            concept = self._get_or_create(seed_triple.subject)
            raw_subject_word = _raw_subject_word(sentence, seed_triple.subject)
            raw_subject_phrase = _raw_subject_phrase(sentence)

            if seed_triple.relation == "IS_A" and not concept.relations and raw_subject_word:
                # Teacher-correction feedback (layer 6): if this word had
                # a HYPOTHESIZED guess before it had any real evidence,
                # and the REAL fact being taught now disagrees, that
                # mismatch is fed back as CONTRADICTING evidence against
                # exactly the correlation(s) that produced the wrong
                # guess -- not left to silently coexist with a competing
                # one. Must run BEFORE _add_surface_form below, which
                # would otherwise make this concept look "already known"
                # to the very hypothesis query we're checking against.
                predicted = self.hypothesize_composition(raw_subject_phrase or raw_subject_word)
                for corr in predicted:
                    if corr.target != seed_triple.obj and self.composition is not None:
                        self.composition.observe_contradiction(corr.shape_feature, corr.relation,
                                                                 corr.target, sentence)

            if raw_subject_word:
                self._add_surface_form(concept, raw_subject_word, sentence, shape_word=raw_subject_phrase)

            if seed_triple.relation == "IS_A":
                conflicting_target = detect_possible_sense_split(concept, seed_triple.obj)
                if conflicting_target is not None:
                    concept = self._split_sense(concept, sentence)
                    if raw_subject_word:
                        self._add_surface_form(concept, raw_subject_word, sentence)

            touched.append(self._observe_concept_relation(concept, seed_triple.relation, seed_triple.obj,
                                                            sentence, ORIGIN_LEARNED))
            self._get_or_create(seed_triple.obj)

        return touched

    def _split_sense(self, base_concept: Concept, triggering_sentence: str) -> Concept:
        """Create a new sense-qualified concept sharing the base
        concept's surface forms but starting with NO relations of its
        own -- the new evidence goes onto this fresh sense, the old
        evidence stays exactly where it was. Deliberately does NOT try
        to decide which future sentences belong to which sense (real
        word-sense disambiguation) -- see module docstring."""
        existing_senses = [c for c in self._concepts.values()
                            if c.name == base_concept.name or c.name.startswith(base_concept.name + " (sense")]
        sense_number = len(existing_senses) + 1
        new_name = f"{base_concept.name} (sense {sense_number})"
        new_concept = Concept(name=new_name, surface_forms=set(base_concept.surface_forms))
        self._concepts[new_name] = new_concept
        return new_concept

    def senses_of(self, word: str) -> list:
        """All known senses (base + any splits) for a surface word or
        concept name."""
        base = word.upper()
        return [c for name, c in self._concepts.items()
                if name == base or name.startswith(base + " (sense")]

    def hypothesize_composition(self, raw_word: str) -> list:
        """Read-only: propose HYPOTHESIZED (never asserted) semantic
        guesses for a word with no real evidence of its own, based on
        accumulated shape-correlation evidence (raw shape AND, if this
        word decomposes via a known affix, that affix's own correlation
        evidence too). Returns [] if self.composition is None or
        nothing has ever correlated with this word's features."""
        if self.composition is None:
            return []
        from eru.language.composition import detect_shape_features, split_components
        features = detect_shape_features(raw_word)
        if self.affixes is not None:
            known = self._known_words()
            candidates = [raw_word] + [c for c in split_components(raw_word) if not c.isdigit()]
            for candidate in candidates:
                decomposition = self.affixes.decompose(candidate.lower(), known)
                if decomposition:
                    position, affix, _base = decomposition
                    features = features | {f"AFFIX_{position.upper()}_{affix.upper()}"}
                    break
        return self.composition.hypothesize_by_features(features)

    def hypothesize_full(self, raw_word: str) -> dict:
        """The richer, combined view: shape+affix correlations AND a
        compound-word split, if applicable, kept as SEPARATE pieces of
        evidence rather than merged into one number -- a compound
        hypothesis (both halves independently known) is a fundamentally
        different kind of evidence than a shape correlation, and
        collapsing them would hide exactly the kind of distinction this
        project exists to preserve. Nothing here writes any evidence
        anywhere -- purely read-only, like interpret()."""
        result = {"correlations": self.hypothesize_composition(raw_word), "compound": None, "affix": None}
        known = self._known_words()
        if self.affixes is not None:
            from eru.language.composition import split_components
            # Try affix decomposition on the whole word first, then on
            # each individual orthographic COMPONENT ("SuperCompactor-3000"
            # itself never matches any suffix strip, but its component
            # "Compactor" does) -- a real fix found while testing this:
            # decompose() operating on the raw multi-part string directly
            # never finds anything, since "supercompactor-3000" minus any
            # suffix is nothing like a known word.
            candidates = [raw_word] + [c for c in split_components(raw_word) if not c.isdigit()]
            for candidate in candidates:
                decomposition = self.affixes.decompose(candidate.lower(), known)
                if decomposition:
                    result["affix"] = decomposition
                    break
        if known:
            from eru.language.composition import split_compound
            compound = split_compound(raw_word, known)
            if compound:
                modifier, head = compound
                head_symbol = self._find_concept_by_surface_form(head)
                if head_symbol:
                    result["compound"] = (modifier, head, head_symbol)
        return result

    def correct_hypothesis(self, raw_word: str, wrong_relation: str, wrong_target: str) -> list:
        """Explicit teacher correction (layer 6), for use OUTSIDE normal
        sentence teaching -- e.g. a REPL command where the teacher wants
        to reject a standing hypothesis without necessarily supplying
        the right answer yet ("no, a compactor is not a person"). Feeds
        CONTRADICTING evidence to exactly the correlation(s) that
        produced this specific wrong guess for this word's features."""
        if self.composition is None:
            return []
        from eru.language.composition import detect_shape_features, split_components
        features = detect_shape_features(raw_word)
        if self.affixes is not None:
            known = self._known_words()
            for candidate in [raw_word] + [c for c in split_components(raw_word) if not c.isdigit()]:
                decomposition = self.affixes.decompose(candidate.lower(), known)
                if decomposition:
                    position, affix, _base = decomposition
                    features = features | {f"AFFIX_{position.upper()}_{affix.upper()}"}
                    break
        touched = []
        note = f"(teacher correction: {raw_word} is NOT {wrong_relation} {wrong_target})"
        for feat in features:
            corr = self.composition.observe_contradiction(feat, wrong_relation, wrong_target, note)
            if corr:
                touched.append(corr)
        return touched

    def dump(self, category_learner=None) -> str:
        if not self._concepts:
            return "(no concepts learned yet)"
        return "\n\n".join(c.explain(category_learner) for c in self._concepts.values())

    # ------------------------------------------------------------ sync
    def sync_inferred(self, kg) -> list:
        """Pull INFERRED edges from an existing graph.KnowledgeGraph into
        matching Concepts, tagged with origin=ORIGIN_INFERRED and the
        graph's own derivation string as provenance (not a raw taught
        sentence -- there isn't one; the whole point is this was never
        directly taught). This does NOT reimplement inheritance --
        graph.py's infer() (IS_A transitivity + property inheritance,
        built in Phase 1) already does that correctly; this only makes
        its output visible from the concept side, satisfying section 8's
        "the semantic graph and lexical model should cooperate" without
        duplicating the actual reasoning (section 14's warning against
        duplicated facts).

        Deliberately read-only w.r.t. the graph -- this never calls
        kg.teach(), only kg.all_edges(). Call it after teaching the graph
        directly, or via the `learn` command in interactive.py which does
        both in one step."""
        touched = []
        for edge in kg.all_edges():
            if not edge.inferred:
                continue
            concept = self._get_or_create(edge.subject)
            key = (edge.relation, edge.obj)
            existing = concept.relations.get(key)
            if existing is not None and existing.origin != ORIGIN_INFERRED:
                continue  # a directly-taught/learned fact takes precedence; don't overwrite it
            rel = concept.relations.get(key)
            if rel is None:
                rel = SemanticRelation(relation=edge.relation, target=edge.obj, origin=ORIGIN_INFERRED)
                concept.relations[key] = rel
            rel.supporting = 1  # inferred facts aren't "counted" the same way -- one derivation, not N sightings
            rel.evidence = [f"(inferred) {edge.derivation}"]
            touched.append(rel)
        return touched


def _raw_subject_word(sentence: str, subject_symbol: str) -> str | None:
    """Best-effort recovery of the raw surface word behind a seed-grammar
    Triple's already-normalized subject symbol (parser.Triple only keeps
    the normalized form, not the original text). Tries each token; picks
    whichever one normalizes to the same symbol. Falls back to the
    second raw token (index 1, right after a determiner) if no exact
    match is found -- good enough for this project's simple sentence
    shapes, not a general solution."""
    from eru.language.concepts import tokenize, normalize_phrase
    tokens = tokenize(sentence)
    for w in tokens:
        if normalize_phrase(w) == subject_symbol:
            return w
    return tokens[1] if len(tokens) > 1 else (tokens[0] if tokens else None)


def _raw_subject_phrase(sentence: str) -> str:
    """Like _raw_subject_word, but preserves digits/hyphens and returns
    the FULL subject phrase, not one token -- needed specifically for
    composition analysis. "Printer 3000 is a device." normalizes to just
    PRINTER via normalize_phrase (which strips digits), silently losing
    the "3000" before composition.py ever sees it; this recovers the
    original text directly instead of going through that lossy step."""
    from eru.language.composition import raw_words
    from eru.language.categories import SEED_CLOSED_CLASS
    words = raw_words(sentence)
    if not words:
        return ""
    start = 1 if words[0].lower() in ("a", "an", "the") else 0
    end = start
    while end < len(words) and words[end].lower() not in SEED_CLOSED_CLASS:
        end += 1
    if end <= start:
        return words[start] if start < len(words) else ""
    return " ".join(words[start:end])


# ===========================================================================
# WORD COMPOSITION (spec sections 6, 7, 13) -- Batch 4
# ===========================================================================
# The critical constraint from the spec: "Do NOT hardcode '3000 means
# device'." What's hardcoded here is only the ABILITY to notice a shape
# feature (composition.detect_shape_features -- purely orthographic).
# Whether that shape feature means anything is 100% evidence: it takes
# actual repeated teaching examples (Printer 3000 IS_A DEVICE, Model
# 3000 IS_A DEVICE) before TRAILING_DIGITS correlates with DEVICE at
# all, and a shape never seen correlated with anything produces no
# hypothesis -- not a guess, an honest empty list.

@dataclass
class ShapeCorrelation:
    shape_feature: str
    relation: str
    target: str
    supporting: int = 0
    contradicting: int = 0
    examples: list = field(default_factory=list)
    contradicting_examples: list = field(default_factory=list)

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

    def strength(self) -> float:
        total = self.supporting + self.contradicting
        if total == 0:
            return 0.0
        return round(self.supporting / (self.supporting + self.contradicting + 1), 3)

    def explain(self) -> str:
        return (f"{self.shape_feature} correlates with {self.relation} -> {self.target}\n"
                f"    supporting: {self.supporting}, contradicting: {self.contradicting}, "
                f"status: {self.status()}, strength: {self.strength():.2f}")


class CompositionLearner:
    """Owns exactly two things: (1) which shape features a not-yet-
    resolved concept exhibited when first seen ("pending"), and (2) the
    accumulated correlation evidence between shape features and semantic
    outcomes, once outcomes become known via teaching."""

    def __init__(self) -> None:
        self._pending: dict[str, set] = {}          # concept symbol -> shape features
        self._correlations: dict[tuple, ShapeCorrelation] = {}

    def observe_word_shape(self, concept_symbol: str, raw_word: str) -> set:
        from eru.language.composition import detect_shape_features
        features = detect_shape_features(raw_word)
        if features:
            self._pending.setdefault(concept_symbol, set()).update(features)
        return features

    def observe_feature(self, concept_symbol: str, feature_tag: str) -> None:
        """Add an already-computed, OPAQUE feature tag directly (e.g.
        "AFFIX_SUFFIX_OR" from morphology.AffixLearner) without running
        it back through detect_shape_features(), which expects a raw
        WORD, not a synthetic tag string. Piping a tag like
        "AFFIX_SUFFIX_OR" through observe_word_shape() was a real bug
        found while building this: the underscores and all-caps letters
        got mangled by shape detection meant for real words (spuriously
        "discovering" MULTI_PART_COMPOUND from the tag's own formatting,
        not from anything about the actual word)."""
        self._pending.setdefault(concept_symbol, set()).add(feature_tag)

    def observe_outcome(self, concept_symbol: str, relation: str, target: str, sentence: str) -> list:
        features = self._pending.get(concept_symbol)
        if not features:
            return []
        touched = []
        for feat in features:
            key = (feat, relation, target)
            corr = self._correlations.setdefault(key, ShapeCorrelation(shape_feature=feat, relation=relation, target=target))
            corr.supporting += 1
            corr.examples.append(sentence)
            touched.append(corr)
        return touched

    def observe_contradiction(self, feature: str, relation: str, wrong_target: str, sentence: str = "") -> "ShapeCorrelation | None":
        """Teacher-correction feedback (layer 6): a hypothesis existed
        for this (feature, relation, wrong_target) triple, and the
        REAL taught fact disagreed with it. Weakens exactly this
        correlation -- not a competing one -- so a WRONG guess doesn't
        keep quietly ranking as if it were reliable. Only affects a
        correlation that already exists (nothing to contradict if this
        specific guess was never actually made)."""
        key = (feature, relation, wrong_target)
        corr = self._correlations.get(key)
        if corr is None:
            return None
        corr.contradicting += 1
        corr.contradicting_examples.append(sentence)
        return corr

    def hypothesize(self, raw_word: str, min_status: str = STATUS_LIKELY) -> list:
        """For a word with NO real evidence of its own, propose
        HYPOTHESIZED correlations purely from shape, using whatever
        correlation evidence already exists. Returns [] if the shape has
        never been associated with anything -- never invents a guess
        from nothing."""
        from eru.language.composition import detect_shape_features
        return self.hypothesize_by_features(detect_shape_features(raw_word), min_status)

    def hypothesize_by_features(self, features: set, min_status: str = STATUS_LIKELY) -> list:
        """Like hypothesize(), but takes an already-computed feature set
        directly -- lets callers (lexicon.py) merge in affix-derived
        tags alongside raw shape features before querying."""
        order = {STATUS_CONTRADICTED: -1, STATUS_UNKNOWN: 0, STATUS_PROVISIONAL: 1,
                 STATUS_LIKELY: 2, STATUS_CONFIRMED: 3}
        threshold = order[min_status]
        candidates = [c for c in self._correlations.values()
                      if c.shape_feature in features and order[c.status()] >= threshold]
        candidates.sort(key=lambda c: -c.strength())
        return candidates

    def dump(self) -> str:
        if not self._correlations:
            return "(no shape correlations learned yet)"
        return "\n\n".join(c.explain() for c in self._correlations.values())


# ===========================================================================
# WORD SENSES (spec section 12) -- Batch 4
# ===========================================================================
# Minimal, deliberately non-perfect version, per the spec's own explicit
# permission ("This does NOT need to be perfect... simply avoid making
# it impossible"). This does NOT attempt automatic word-sense
# disambiguation (deciding which sense a new sentence refers to) --
# that's a genuinely hard, separate problem. What it DOES do: detect
# when new evidence for a concept looks incompatible with everything
# taught so far, and represent that as two inspectable senses rather
# than silently forcing them into one contradicted mess or one
# overwritten "truth."

# Relation-target categories treated as mutually exclusive enough to
# suggest a sense split, if BOTH accumulate real (not one-off) support.
# This is a small hardcoded heuristic list, not a general ontology.
_SENSE_SPLIT_INCOMPATIBLE_IS_A: set = {
    frozenset({"ANIMAL", "TOOL"}), frozenset({"ANIMAL", "EQUIPMENT"}),
    frozenset({"ANIMAL", "DEVICE"}), frozenset({"ANIMAL", "MACHINE"}),
}


def detect_possible_sense_split(concept: "Concept", new_target: str) -> str | None:
    """Returns the CONFLICTING existing IS_A target if this concept's
    evidence looks like it may actually be two different senses, else
    None. Deliberately conservative: only fires when the EXISTING
    relation already has real support (not a single fluke sentence)."""
    for rel in concept.relations_of_type("IS_A"):
        if rel.target == new_target or rel.supporting < 2:
            continue
        if frozenset({rel.target, new_target}) in _SENSE_SPLIT_INCOMPATIBLE_IS_A:
            return rel.target
    return None


# ===========================================================================
# MULTI-LAYER CONFIDENCE REPORT (spec section 1)
# ===========================================================================
# The core requirement: a grammatically valid sentence must NOT collapse
# into one confidence number. "Flowery can jarona." and "A dog can bark."
# should look IDENTICAL at the grammar layer (both are valid CAN
# sentences) and COMPLETELY DIFFERENT at every other layer.

@dataclass
class ConfidenceReport:
    sentence: str
    grammar_status: str
    grammar_detail: str
    subject: str | None
    subject_category_status: str
    subject_category_detail: str
    subject_semantic_status: str
    subject_semantic_detail: str
    relation: str | None
    relation_confidence: str
    fact_status: str
    fact_detail: str

    def explain(self) -> str:
        lines = [f'"{self.sentence}"', ""]
        lines.append(f"Grammar confidence:      {self.grammar_status}")
        lines.append(f"    {self.grammar_detail}")
        lines.append(f"Subject category:        {self.subject_category_status}")
        lines.append(f"    {self.subject_category_detail}")
        lines.append(f"Subject semantic type:   {self.subject_semantic_status}")
        lines.append(f"    {self.subject_semantic_detail}")
        lines.append(f"Relation:                {self.relation_confidence}  ({self.relation})")
        lines.append(f"Fact confidence:         {self.fact_status}")
        lines.append(f"    {self.fact_detail}")
        return "\n".join(lines)


def explain_confidence(sentence: str, structural_learner, lexicon: Lexicon, kg=None) -> ConfidenceReport:
    """Read-only -- exactly like interpret(), this never writes evidence
    anywhere. Reuses interpret()/parse() rather than re-parsing."""
    seed_triple = seed_parse(sentence)
    subject_word = None
    subject_symbol = None
    relation = None
    obj_symbol = None

    if seed_triple is not None:
        grammar_status, grammar_detail = "HIGH", "matched the seed grammar (parser.py) directly"
        subject_symbol, relation, obj_symbol = seed_triple.subject, seed_triple.relation, seed_triple.obj
    else:
        result = structural_learner.interpret(sentence)
        if result.needs_input:
            grammar_status = "LOW / UNKNOWN"
            grammar_detail = f"could not structurally parse this sentence: {result.needs_input.question}"
        elif result.triples:
            grammar_status = "HIGH"
            grammar_detail = "matched via the structural bootstrap chunker (structure.py)"
            from eru.language.structural_learner import to_parser_triple
            t = to_parser_triple(result.triples[0])
            subject_symbol, relation, obj_symbol = t.subject, t.relation, t.obj
            if result.pattern_status:
                grammar_detail += f"; category-sequence pattern status: {result.pattern_status}"
        else:
            grammar_status, grammar_detail = "LOW / UNKNOWN", "no structural reading produced"

    subject_word = None
    if subject_symbol:
        from eru.language.concepts import tokenize
        for w in tokenize(sentence):
            if normalize_phrase(w) == subject_symbol:
                subject_word = w
        if subject_word is None:
            # subject_symbol may be multi-word (e.g. "the big dog" -> "BIG_DOG");
            # fall back to the last content token in the sentence before the relation word.
            toks = tokenize(sentence)
            subject_word = toks[1] if len(toks) > 1 else (toks[0] if toks else "")

    if subject_symbol is None:
        subj_cat_status, subj_cat_detail = "UNKNOWN", "no subject identified"
    else:
        cat, conf, status, source = structural_learner.categories.seed_or_learned(subject_word or "")
        subj_cat_status = status
        subj_cat_detail = f'"{subject_word}" -> {cat} (confidence {conf:.2f}, source={source})'

    if subject_symbol is None:
        sem_status, sem_detail = "UNKNOWN", "no subject identified"
    else:
        concept = lexicon.get(subject_symbol)
        is_a_rels = concept.relations_of_type("IS_A") if concept else []
        if not is_a_rels:
            sem_status, sem_detail = "UNKNOWN", f"no IS_A evidence taught for {subject_symbol} yet"
        else:
            best = max(is_a_rels, key=lambda r: r.strength())
            sem_status = best.target if best.status() == STATUS_CONFIRMED else f"PROVISIONAL ({best.target})"
            sem_detail = f"{subject_symbol} IS_A {best.target}  (status={best.status()}, strength={best.strength():.2f})"

    relation_confidence = "HIGH" if relation else "UNKNOWN"

    if kg is None or subject_symbol is None or relation is None:
        fact_status, fact_detail = "UNKNOWN", "no knowledge graph checked, or no structured claim to check"
    else:
        edge = kg.query(subject_symbol, relation, obj_symbol)
        if edge is None:
            fact_status, fact_detail = "UNKNOWN", "the knowledge graph has no evidence for or against this specific claim"
        else:
            fact_status = "HIGH" if not edge.inferred and edge.confidence >= 0.7 else "LOW / PROVISIONAL"
            fact_detail = edge.explain().replace("\n", "; ")

    return ConfidenceReport(
        sentence=sentence,
        grammar_status=grammar_status, grammar_detail=grammar_detail,
        subject=subject_symbol,
        subject_category_status=subj_cat_status, subject_category_detail=subj_cat_detail,
        subject_semantic_status=sem_status, subject_semantic_detail=sem_detail,
        relation=relation, relation_confidence=relation_confidence,
        fact_status=fact_status, fact_detail=fact_detail,
    )
