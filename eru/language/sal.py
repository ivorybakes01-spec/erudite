"""
sal.py
------
SEMANTIC ALIGNMENT LAYER (SAL)

Answers question #1 from the architectural split in README.md:
"which pieces of two equivalent sentences correspond to each other?"

It does NOT decide similarity (similarity.py), does NOT decide implication
(relations.py), and does NOT store beliefs about the world (graph.py). It
only learns, from explicit teacher-labeled equivalence pairs, that some
span of tokens in one sentence plays the same role as some (possibly
different-length) span in another -- and, when possible, which relation
that span denotes.

--------------------------------------------------------------------------
ALGORITHM
--------------------------------------------------------------------------
1. Tokenize both sentences (cheap, punctuation-stripped -- see
   concepts.tokenize). Anchor-matching (step 2) additionally uses a light
   lemma form so "bark" and "barking" count as the same anchor; the raw
   tokens are what actually get stored in spans/patterns.
2. Run difflib.SequenceMatcher (an LCS-based alignment) over the lemma
   forms of the two token lists. "equal" blocks are anchors
   (dogs<->dogs, bark<->barking). "replace" blocks are candidate span
   correspondences (can <-> are,capable,of). This is real alignment
   discovery: nothing tells the algorithm in advance which tokens
   correspond, it falls out of where the sequences agree and disagree.
3. Each candidate span pair becomes (or reinforces) an AlignmentHypothesis
   -- a pairwise, evidence-tracked correspondence between exactly the two
   spans seen in this pair -- with a structural-context label.
4. Try to resolve what relation the span pair denotes, by checking
   whether EITHER original sentence already parses via the seed grammar
   (parser.py), and with what SPECIFICITY (see parser.py's docstring).
       - If only one side parses at all: that relation wins, no contest.
       - If both parse and agree: consistent, no contest.
       - If both parse and DISAGREE, but one is SPECIFIC and the other
         only GENERIC: the SPECIFIC relation wins (the generic catch-all
         is treated as low-trust evidence, not a real disagreement).
       - If both parse, disagree, and are equally specific: genuine
         contradiction. Nothing is merged.
   Whenever a relation is resolved and there's a "new" (non-seed-trusted)
   side to the pair, that side's span is ALSO registered as a candidate
   GrammarRule in a persistent LearnedGrammar (see learned_grammar.py) --
   not just a one-off pairwise lookup entry, so it can be reused on
   sentences with entirely new subjects and objects later.
5. interpret() delegates to grammar_engine.GrammarEngine, which consults
   the seed grammar AND every persisted learned rule and returns its
   single best-guess Candidate (backward-compatible convenience). For the
   full picture -- including any *competing* interpretations the engine
   found, which this method collapses to one answer -- call
   self.engine.interpret(sentence) directly instead.

This deliberately reuses parser.py as a small trusted "seed vocabulary"
rather than trying to bootstrap meaning from nothing. SAL's job is to
extend coverage past the seed grammar's fixed patterns, evidence permitting.

Responsibility split introduced in this iteration (see README.md):
    sal.py (this file)  -- DISCOVERS candidate alignments/rules
    learned_grammar.py  -- STORES/EVALUATES/RETRIEVES learned rules
    grammar_engine.py   -- APPLIES seed + learned grammar, surfaces conflicts
"""

from __future__ import annotations
from dataclasses import dataclass, field
import difflib

from eru.language.parser import parse_detailed, SPECIFIC, GENERIC
from eru.language.concepts import tokenize, normalize_verb
from eru.language.interpretation import Candidate
from eru.language.learned_grammar import LearnedGrammar
from eru.language.grammar_engine import GrammarEngine


def _lemma(token: str) -> str:
    """Very light, generic normalization used ONLY to decide whether two
    tokens should count as the same ANCHOR during alignment (e.g. "bark"
    and "barking"). Reuses concepts.normalize_verb's existing -ing/-ed
    stripping. Does not affect the tokens actually stored in spans or
    grammar-rule connectors -- only which positions are treated as
    matching for the diff step. This is a documented, partial fix for the
    morphology gap flagged in README.md: it only strips -ing/-ed, so
    irregular forms (e.g. "ran" for "run") still won't align."""
    return normalize_verb(token)


def _structural_context(lemma_a: list[str], lemma_b: list[str],
                         i1: int, i2: int, j1: int, j2: int) -> str:
    """Very coarse structural-position label for a gap, computed on the
    LEMMA sequences so morphological variants at the boundary (e.g.
    bark/barking) don't spuriously break the SUBJECT/ACTION labeling."""
    left = "SUBJECT" if lemma_a[:i1] == lemma_b[:j1] and i1 > 0 else "MID"
    right = "ACTION" if lemma_a[i2:] == lemma_b[j2:] and i2 < len(lemma_a) else "MID"
    return f"{left} ___ {right}"


@dataclass
class AlignmentHypothesis:
    span_a: tuple[str, ...]
    span_b: tuple[str, ...]
    supporting: int = 0
    contradicting: int = 0
    contexts: set = field(default_factory=set)
    examples: list = field(default_factory=list)         # (sentence_a, sentence_b)
    linked_relation: str | None = None
    relation_evidence: str | None = None

    @property
    def text_a(self) -> str:
        return " ".join(self.span_a)

    @property
    def text_b(self) -> str:
        return " ".join(self.span_b)

    def strength(self) -> float:
        """Laplace-smoothed supporting ratio. A single observation stays
        near 0.5 (weak); repeated, uncontradicted evidence climbs toward
        1.0; any contradiction pulls it down hard. This is a deliberately
        simple, fully-inspectable stand-in for a real confidence model
        (see README's 'what to redesign')."""
        total = self.supporting + self.contradicting
        if total == 0:
            return 0.0
        return round(self.supporting / (self.supporting + self.contradicting + 1), 3)

    def strength_label(self) -> str:
        s = self.strength()
        if s >= 0.7:
            return "high"
        if s >= 0.4:
            return "medium"
        return "low"

    def explain(self) -> str:
        lines = [
            "Learned alignment:",
            f'    "{self.text_a}"',
            f'        <-> "{self.text_b}"',
            "  Evidence:",
            f"    examples      = {len(self.examples)}",
            f"    supporting    = {self.supporting}",
            f"    contradicting = {self.contradicting}",
            "  Structural context:",
            f"    {', '.join(sorted(self.contexts)) or '(none recorded)'}",
        ]
        if self.linked_relation:
            lines.append(f"  Linked relation: {self.linked_relation}")
            lines.append(f"    ({self.relation_evidence})")
        elif self.relation_evidence:
            lines.append("  Relation status: unresolved")
            lines.append(f"    ({self.relation_evidence})")
        else:
            lines.append("  Linked relation: (none yet -- no seed-grammar anchor on either side)")
        lines.append(f"  Strength: {self.strength():.2f} ({self.strength_label()})")
        return "\n".join(lines)


class SAL:
    def __init__(self, learned_grammar: LearnedGrammar | None = None) -> None:
        # keyed by frozenset({text_a, text_b}) so the pair is order-independent
        self._hypotheses: dict[frozenset, AlignmentHypothesis] = {}
        # Every SAL instance owns (or is given) a LearnedGrammar and a
        # GrammarEngine wired to it, so SAL() with no arguments still
        # works standalone -- but a LearnedGrammar can also be shared
        # across multiple SAL instances if a caller wants that.
        self.learned_grammar = learned_grammar if learned_grammar is not None else LearnedGrammar()
        self.engine = GrammarEngine(self.learned_grammar)

    # ------------------------------------------------------------- teach
    def learn_equivalence(self, sentence_a: str, sentence_b: str) -> list[AlignmentHypothesis]:
        """Tell SAL that two sentences express the same meaning. Returns
        the (possibly several, if there were multiple gaps) alignment
        hypotheses that were created or reinforced. As a side effect,
        also proposes/reinforces persistent GrammarRule(s) in
        self.learned_grammar wherever a gap resolves to a relation."""
        tokens_a, tokens_b = tokenize(sentence_a), tokenize(sentence_b)
        lemma_a = [_lemma(t) for t in tokens_a]
        lemma_b = [_lemma(t) for t in tokens_b]
        matcher = difflib.SequenceMatcher(None, lemma_a, lemma_b, autojunk=False)
        opcodes = matcher.get_opcodes()

        result_a = parse_detailed(sentence_a)
        result_b = parse_detailed(sentence_b)
        rel_a = result_a.triple.relation if result_a else None
        rel_b = result_b.triple.relation if result_b else None
        spec_a = result_a.specificity if result_a else None
        spec_b = result_b.specificity if result_b else None

        touched: list[AlignmentHypothesis] = []
        for tag, i1, i2, j1, j2 in opcodes:
            if tag != "replace":
                # "insert"/"delete" (filler word with no counterpart) and
                # "equal" (anchors) aren't span-correspondence candidates
                # in this rough draft -- see README limitations.
                continue
            span_a = tuple(tokens_a[i1:i2])
            span_b = tuple(tokens_b[j1:j2])
            if not span_a or not span_b or span_a == span_b:
                continue
            context = _structural_context(lemma_a, lemma_b, i1, i2, j1, j2)
            hyp = self._get_or_create(span_a, span_b)
            hyp.supporting += 1
            hyp.contexts.add(context)
            hyp.examples.append((sentence_a, sentence_b))
            self._resolve_hypothesis(hyp, rel_a, rel_b, spec_a, spec_b, span_a, span_b,
                                      sentence_a, sentence_b)
            touched.append(hyp)
        return touched

    def _get_or_create(self, span_a: tuple[str, ...], span_b: tuple[str, ...]) -> AlignmentHypothesis:
        key = frozenset({" ".join(span_a), " ".join(span_b)})
        if key not in self._hypotheses:
            self._hypotheses[key] = AlignmentHypothesis(span_a=span_a, span_b=span_b)
        return self._hypotheses[key]

    def _resolve_hypothesis(self, hyp: AlignmentHypothesis,
                             rel_a: str | None, rel_b: str | None,
                             spec_a: str | None, spec_b: str | None,
                             span_a: tuple[str, ...], span_b: tuple[str, ...],
                             sentence_a: str, sentence_b: str) -> None:
        if rel_a and rel_b:
            if rel_a == rel_b:
                hyp.linked_relation = rel_a
                hyp.relation_evidence = (
                    f"both sides already parse via the seed grammar to {rel_a} -- consistent"
                )
                return
            # Disagreement. Defer to the more specific reading if the two
            # sides aren't equally trustworthy (see parser.py docstring);
            # only treat this as a genuine contradiction when both sides
            # are equally-trusted (both SPECIFIC, or both GENERIC).
            if spec_a == SPECIFIC and spec_b == GENERIC:
                hyp.linked_relation = rel_a
                hyp.relation_evidence = (
                    f"side A matched a SPECIFIC pattern ({rel_a}); side B only matched a "
                    f"GENERIC catch-all ({rel_b}) -- deferring to the specific reading, "
                    f'"{hyp.text_b}" registered as a new pattern for {rel_a}'
                )
                self.learned_grammar.propose_or_reinforce(span_b, rel_a, sentence_a, sentence_b)
                return
            if spec_b == SPECIFIC and spec_a == GENERIC:
                hyp.linked_relation = rel_b
                hyp.relation_evidence = (
                    f"side B matched a SPECIFIC pattern ({rel_b}); side A only matched a "
                    f"GENERIC catch-all ({rel_a}) -- deferring to the specific reading, "
                    f'"{hyp.text_a}" registered as a new pattern for {rel_b}'
                )
                self.learned_grammar.propose_or_reinforce(span_a, rel_b, sentence_a, sentence_b)
                return
            # Equally-trusted readings that disagree -- real contradiction.
            hyp.contradicting += 1
            hyp.linked_relation = None
            hyp.relation_evidence = (
                f"CONFLICT: seed grammar parses side A as {rel_a} ({spec_a}) but side B as "
                f"{rel_b} ({spec_b}); equally-trusted readings disagree, equivalence claim "
                f"not trusted for relation-linking"
            )
            return

        if rel_a and not rel_b:
            hyp.linked_relation = rel_a
            hyp.relation_evidence = (
                f'side A parses via seed grammar to {rel_a}; "{hyp.text_b}" learned as a new pattern'
            )
            self.learned_grammar.propose_or_reinforce(span_b, rel_a, sentence_a, sentence_b)
            return

        if rel_b and not rel_a:
            hyp.linked_relation = rel_b
            hyp.relation_evidence = (
                f'side B parses via seed grammar to {rel_b}; "{hyp.text_a}" learned as a new pattern'
            )
            self.learned_grammar.propose_or_reinforce(span_a, rel_b, sentence_a, sentence_b)
            return

        # Neither side resolves directly -- try one-hop propagation from
        # any other hypothesis that shares a span and already has a
        # linked relation. This is how chains of aliases can eventually
        # connect to the seed grammar indirectly. Note: this only updates
        # the pairwise hypothesis, not the LearnedGrammar -- a rule still
        # needs at least one seed-grounded resolution somewhere in its
        # history to be registered structurally.
        for other in self._hypotheses.values():
            if other is hyp or not other.linked_relation:
                continue
            if hyp.text_a in (other.text_a, other.text_b) or hyp.text_b in (other.text_a, other.text_b):
                hyp.linked_relation = other.linked_relation
                hyp.relation_evidence = (
                    f'propagated from alignment "{other.text_a}" <-> "{other.text_b}" '
                    f"(linked to {other.linked_relation}), which shares a span with this one"
                )
                return
        hyp.relation_evidence = hyp.relation_evidence or (
            "neither side resolves via the seed grammar yet -- span correspondence recorded, "
            "meaning still unresolved"
        )

    # ---------------------------------------------------------- interpret
    def interpret(self, sentence: str) -> Candidate:
        """
        Backward-compatible convenience: return the single best-guess
        Candidate for a sentence, using both seed and learned grammar
        (via self.engine). For the full set of competing interpretations
        (when seed and learned grammar disagree), call
        self.engine.interpret(sentence) directly.
        """
        result = self.engine.interpret(sentence)
        best = result.best()
        if best is not None:
            return best
        return Candidate(
            triple=None,
            confidence=0.0,
            status="UNKNOWN",
            evidence="neither the seed grammar nor any learned rule matched this sentence",
            source="none",
        )

    # --------------------------------------------------------- inspection
    def all_hypotheses(self) -> list[AlignmentHypothesis]:
        return list(self._hypotheses.values())

    def dump(self) -> str:
        if not self._hypotheses:
            return "(SAL has not learned any pairwise alignments yet)"
        blocks = [h.explain() for h in self._hypotheses.values()]
        return "\n\n".join(blocks)
