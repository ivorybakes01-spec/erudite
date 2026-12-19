"""
structural_learner.py
----------------------
Ties categories.py + structure.py + grammar_patterns.py together into
one thing you can teach and query, and produces the full inspectable
trace requested by the spec (section 8): INPUT, TOKENIZATION, CATEGORY
EVIDENCE, STRUCTURE DISCOVERED, PATTERN MATCH, PATTERN UPDATE, NEW
KNOWLEDGE.

--------------------------------------------------------------------------
teach() vs interpret() -- why evidence only gets written in one of them
--------------------------------------------------------------------------
teach(sentence) is told, by the person calling it, that this sentence is
a valid example of English. Every category/pattern inference it makes
gets PERSISTED as real evidence.

interpret(sentence) is asked to make sense of something it was never
told was correct. It reads existing evidence and can use the same
positional bootstrap heuristic to make a best-effort guess about a
brand-new word (that's how "The machine can compact material." gets
handled the first time), but that guess is NEVER written back into
CategoryLearner or GrammarPatternLearner. Section 7 of the spec is
explicit that a single sighting shouldn't create certainty -- this is
the mechanism that enforces it structurally, not just numerically: an
unconfirmed guess literally cannot accumulate into "evidence" through
repeated interpret() calls, only through repeated teach() calls.
"""

from __future__ import annotations
from dataclasses import dataclass

from eru.language.categories import CategoryLearner, NOUN, VERB, ADJECTIVE
from eru.language.grammar_patterns import GrammarPatternLearner
from eru.language.structure import parse_structure, signature_of, NeedsInput


@dataclass
class StructuralTriple:
    subject: str      # raw text of subject NP (untouched -- caller normalizes)
    relation: str
    verb: str          # raw text of the verb
    obj: str | None    # raw text of object NP, or None


@dataclass
class TeachResult:
    triples: list          # list[StructuralTriple]
    trace: list              # list[str] -- the full inspectable trace
    needs_input: NeedsInput | None = None
    spans: list = None       # list[structure.RelationSpan], raw NP/verb info for
                               # downstream consumers (lexicon.py) that need the
                               # exact surface word, not just joined text


@dataclass
class InterpretResult:
    triples: list
    trace: list
    pattern_status: str | None   # status of the matching GrammarPattern, if any
    needs_input: NeedsInput | None = None


def _role_words(info) -> list[tuple[str, str]]:
    """(word, category) pairs for a parsed NP's determiner-less content:
    modifiers as ADJECTIVE, head as NOUN."""
    out = [(m.text, ADJECTIVE) for m in info.modifiers]
    out.append((info.head.text, NOUN))
    return out


class StructuralGrammarLearner:
    def __init__(self, learned_grammar=None) -> None:
        self.categories = CategoryLearner()
        self.patterns = GrammarPatternLearner()
        # Optional: share a sal.LearnedGrammar so multi-word connector
        # phrases already discovered by SAL ("are capable of") are
        # recognized as a single AUXILIARY unit here too, instead of
        # re-deriving that from scratch. See structure.py's docstring.
        self.learned_grammar = learned_grammar

    # ------------------------------------------------------------- teach
    def teach(self, sentence: str) -> TeachResult:
        result = parse_structure(sentence, self.categories, self.learned_grammar)
        if isinstance(result, NeedsInput):
            return TeachResult(triples=[], trace=result.trace, needs_input=result)

        trace = list(result.trace)

        # --- write back category evidence for every open-class word ----
        trace.append("CATEGORY UPDATE:")
        for span in result.spans:
            for word, cat in _role_words(span.subject):
                self.categories.observe(word, cat, sentence)
                trace.append(f"    {word} -> {cat} (+1 supporting)")
            self.categories.observe(span.verb_word, VERB, sentence)
            trace.append(f"    {span.verb_word} -> VERB (+1 supporting)")
            if span.obj:
                for word, cat in _role_words(span.obj):
                    self.categories.observe(word, cat, sentence)
                    trace.append(f"    {word} -> {cat} (+1 supporting)")

        # --- pattern match/update ---------------------------------------
        signature = signature_of(result.tree)
        existing = self.patterns.find(signature)
        trace.append(f"PATTERN MATCH: {'Pattern found, reinforcing' if existing else 'No existing pattern -- creating new hypothesis'}")
        role_map = tuple((i, lbl) for i, lbl in enumerate(signature))
        pattern = self.patterns.observe(signature, role_map, sentence)
        trace.append(f"PATTERN UPDATE: support={pattern.supporting}, "
                      f"contradicting={pattern.contradicting}, status={pattern.status()}")

        triples = [
            StructuralTriple(
                subject=_np_text(s.subject), relation=s.relation,
                verb=s.verb_word, obj=_np_text(s.obj) if s.obj else None,
            )
            for s in result.spans
        ]
        trace.append("NEW KNOWLEDGE:")
        for t in triples:
            trace.append(f"    {t.subject} -> {t.relation} -> {t.verb}"
                          + (f" -> {t.obj}" if t.obj else ""))

        return TeachResult(triples=triples, trace=trace, spans=result.spans)

    # ---------------------------------------------------------- interpret
    def interpret(self, sentence: str) -> InterpretResult:
        result = parse_structure(sentence, self.categories, self.learned_grammar)
        if isinstance(result, NeedsInput):
            return InterpretResult(triples=[], trace=result.trace, pattern_status=None, needs_input=result)

        trace = list(result.trace)
        signature = signature_of(result.tree)
        pattern = self.patterns.find(signature)
        if pattern:
            trace.append(f"PATTERN MATCH: {' '.join(signature)}  (status={pattern.status()}, "
                          f"strength={pattern.strength():.2f}, "
                          f"from {pattern.supporting} prior example(s))")
        else:
            trace.append(f"PATTERN MATCH: no prior pattern seen for signature {' '.join(signature)} "
                          f"-- interpreting from category evidence alone")

        triples = [
            StructuralTriple(
                subject=_np_text(s.subject), relation=s.relation,
                verb=s.verb_word, obj=_np_text(s.obj) if s.obj else None,
            )
            for s in result.spans
        ]
        return InterpretResult(
            triples=triples, trace=trace,
            pattern_status=pattern.status() if pattern else None,
        )


def _np_text(info) -> str:
    words = []
    if info.det:
        words.append(info.det.text)
    words.extend(m.text for m in info.modifiers)
    words.append(info.head.text)
    return " ".join(words)


def to_parser_triple(st: StructuralTriple):
    """Convert a StructuralTriple (raw text) into parser.Triple (concept
    symbols), reusing concepts.py's existing normalization rather than
    inventing a second one. Import kept local to avoid a module-level
    cycle (parser.py does not import structural_learner.py).

    HONEST LIMITATION: parser.Triple only has room for ONE trailing
    slot (subject, relation, obj) -- it has no separate place for both
    a verb AND a transitive object. For a DOES sentence with an object
    ("The dog chased the cat."), the verb and its object are folded
    together into one compound symbol (CHASE_CAT), the same way
    concepts.py already collapses multi-word noun phrases into one
    symbol. This is real information loss, not a cosmetic choice: the
    resulting KnowledgeGraph fact can't later be queried as "what did
    the dog chase" separately from "what did the dog do" -- both
    questions collapse into the same opaque object symbol. See
    README.md; fixing this properly means widening Triple to 4 slots,
    which was out of scope for this iteration (it would ripple through
    every module that already depends on the 3-slot shape)."""
    from eru.language.parser import Triple
    from eru.language.concepts import normalize_phrase, normalize_verb
    subject = normalize_phrase(st.subject)
    verb_symbol = normalize_verb(st.verb)
    if st.obj:
        obj_symbol = normalize_phrase(st.obj)
        combined = f"{verb_symbol}_{obj_symbol}" if obj_symbol else verb_symbol
    else:
        combined = verb_symbol
    return Triple(subject=subject, relation=st.relation, obj=combined)
