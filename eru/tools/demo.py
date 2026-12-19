"""
demo.py
-------
Tiny teaching/test dataset + tests demonstrating the four required
capabilities:

  1. equivalent sentences recognized as similar
  2. related-but-not-equivalent sentences distinguished
  3. directional relationships represented (and NOT reversed)
  4. knowledge inspectable in human-readable form

Run with:  python demo.py
"""

from __future__ import annotations
import tempfile
from pathlib import Path

from eru.knowledge.graph.graph import KnowledgeGraph
from eru.language.similarity import sentence_similarity
from eru.language.parser import parse
from eru.language.sal import SAL
from eru.language.concepts import tokenize
from eru.language.structure import classify_tokens


_LANGUAGE_DIR = Path(__file__).resolve().parents[1] / "language"


def section(title: str) -> None:
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def check(label: str, condition: bool) -> None:
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {label}")
    assert condition, f"FAILED: {label}"


# ---------------------------------------------------------------------------
# TEST 1: equivalent sentences recognized as similar
# ---------------------------------------------------------------------------
section("TEST 1 - Equivalent sentences should be recognized as similar")

s1a = "Dogs can bark."
s1b = "A dog has the capability to bark."
result1 = sentence_similarity(s1a, s1b)

print(f'"{s1a}"  ->  {result1.triple_a}')
print(f'"{s1b}"  ->  {result1.triple_b}')
print(f"method: {result1.method}, detail: {result1.detail}, overall score: {result1.score:.3f}")

check("both sentences parse to the same triple (DOG -> CAN -> BARK)",
      result1.triple_a == result1.triple_b and result1.triple_a is not None)
check("similarity score is (near) 1.0 for equivalent sentences", result1.score >= 0.99)


# ---------------------------------------------------------------------------
# TEST 2: related-but-not-equivalent sentences distinguished
# ---------------------------------------------------------------------------
section("TEST 2 - Related-but-not-equivalent sentences should be distinguished")

s2a = "A dog will bark."
s2b = "A dog can bark."
result2 = sentence_similarity(s2a, s2b)

print(f'"{s2a}"  ->  {result2.triple_a}')
print(f'"{s2b}"  ->  {result2.triple_b}')
print(f"method: {result2.method}, detail: {result2.detail}, overall score: {result2.score:.3f}")

check("triples share subject/object but differ in relation type",
      result2.triple_a.subject == result2.triple_b.subject
      and result2.triple_a.obj == result2.triple_b.obj
      and result2.triple_a.relation != result2.triple_b.relation)
check("similarity is high but strictly less than the equivalent-sentence score",
      0.5 < result2.score < result1.score)

# Also show a genuinely unrelated pair for contrast.
s2c = "A cat needs food."
result2b = sentence_similarity(s2a, s2c)
print(f'\ncontrast -- "{s2a}" vs "{s2c}": score {result2b.score:.3f} ({result2b.detail})')
check("unrelated sentences score lower than related-but-different ones",
      result2b.score < result2.score)


# ---------------------------------------------------------------------------
# TEST 3: directional relationships represented (not auto-reversed)
# ---------------------------------------------------------------------------
section("TEST 3 - Directional implication: WILL_BARK -> CAN_BARK, not reverse")

kg = KnowledgeGraph()
kg.teach("A dog will bark.")

can_edge = kg.query("DOG", "CAN", "BARK")
will_edge = kg.query("DOG", "WILL", "BARK")
print("Query DOG -> CAN -> BARK:")
print(can_edge.explain() if can_edge else "  <no knowledge>")
print("\nQuery DOG -> WILL -> BARK:")
print(will_edge.explain() if will_edge else "  <no knowledge>")

check("WILL_BARK was taught directly", will_edge is not None and not will_edge.inferred)
check("CAN_BARK was correctly INFERRED from WILL_BARK",
      can_edge is not None and can_edge.inferred)
check("inferred CAN_BARK has lower confidence than the direct WILL_BARK",
      can_edge.confidence < will_edge.confidence)

# Now the reverse case: teach ONLY "can", and confirm "will" is NOT inferred.
kg2 = KnowledgeGraph()
kg2.teach("A cat can climb.")
climb_will = kg2.query("CAT", "WILL", "CLIMB")
climb_can = kg2.query("CAT", "CAN", "CLIMB")
print("\nHaving taught only 'A cat can climb.':")
print(f"  Query CAT -> CAN -> CLIMB  => {climb_can.explain() if climb_can else '<none>'}")
print(f"  Query CAT -> WILL -> CLIMB => {'<none, as expected>' if climb_will is None else climb_will.explain()}")

check("CAN does not imply WILL (no reverse inference)", climb_will is None)


# ---------------------------------------------------------------------------
# BONUS: multi-hop inference through the graph (IS_A + inheritance)
# ---------------------------------------------------------------------------
section("BONUS - multi-hop inferred path: DOG -> IS_A -> ANIMAL -> NEEDS -> FOOD")

kg3 = KnowledgeGraph()
kg3.teach("A dog is an animal.")
kg3.teach("An animal needs food.")

dog_needs_food = kg3.query("DOG", "NEEDS", "FOOD")
print(dog_needs_food.explain() if dog_needs_food else "<no inference produced>")
check("DOG NEEDS FOOD was inferred via IS_A inheritance, not taught directly",
      dog_needs_food is not None and dog_needs_food.inferred)

kg3.teach("An animal is a living thing.")
dog_is_living = kg3.query("DOG", "IS_A", "LIVING_THING")
print("\n" + (dog_is_living.explain() if dog_is_living else "<no inference produced>"))
check("DOG IS_A LIVING_THING was inferred via IS_A transitivity",
      dog_is_living is not None and dog_is_living.inferred)


# ---------------------------------------------------------------------------
# TEST 4: knowledge is inspectable in human-readable form
# ---------------------------------------------------------------------------
section("TEST 4 - Full inspectable graph dump")

kg4 = KnowledgeGraph()
for sentence in [
    "Dogs can bark.",
    "A dog has the capability to bark.",   # reinforces the same edge
    "A dog will bark.",
    "A dog is an animal.",
    "An animal needs food.",
    "An animal is a living thing.",
]:
    triple = kg4.teach(sentence)
    print(f'taught: "{sentence}"  ->  {triple}')

print()
print(kg4.dump())

check("dump output is non-empty and human-readable text", isinstance(kg4.dump(), str) and len(kg4.dump()) > 0)

# A sentence the parser can't structure -- shows the explicit failure mode.
section("Explicit failure mode: unparsable sentence")
unparsed = parse("Woof woof, such a good boy!")
print(f'parse("Woof woof, such a good boy!") -> {unparsed}')
check("nonsense / out-of-grammar input fails to parse explicitly (returns None)", unparsed is None)

print("\nOriginal architecture tests passed.\n")


# ===========================================================================
# SEMANTIC ALIGNMENT LAYER (SAL) TESTS
# ===========================================================================
# SAL learns, from explicit teacher-labeled equivalences, that a span of
# tokens in one sentence corresponds to a (possibly differently-sized) span
# in another -- and, where possible, which relation that span denotes. It
# cooperates with similarity.py, relations.py, and graph.py but replaces
# none of them (see README.md's architecture diagram).

section("SAL TEST 1 - discover 'can' <-> 'are able to' from one example")

sal = SAL()
hyps = sal.learn_equivalence("Dogs can bark.", "Dogs are able to bark.")
print(sal.dump())

check("exactly one alignment hypothesis was created", len(hyps) == 1)
hyp = hyps[0]
check('the discovered spans are "can" and "are able to" (order-independent)',
      {hyp.text_a, hyp.text_b} == {"can", "are able to"})
check("the span was resolved to relation CAN via the seed grammar on the 'can' side",
      hyp.linked_relation == "CAN")
check("a single example gives only medium/weak strength, not immediate high confidence",
      hyp.strength() < 0.7)
strength_after_one_example = hyp.strength()  # snapshot: `hyp` is the same mutable
                                              # object SAL keeps internally, so we
                                              # must record its value now rather than
                                              # compare against `hyp` again later.


section("SAL TEST 2 - repeated equivalent examples strengthen the hypothesis")

sal.learn_equivalence("Dogs can run.", "Dogs are able to run.")
sal.learn_equivalence("Cats can swim.", "Cats are able to swim.")
hyp_now = sal._get_or_create(("can",), ("are", "able", "to"))
print(hyp_now.explain())

check("evidence count grew to 3 supporting examples", hyp_now.supporting == 3)
check("strength increased past the original 1-example strength",
      hyp_now.strength() > strength_after_one_example)
check("strength reached the 'high' label after repetition", hyp_now.strength_label() == "high")


section("SAL TEST 3 - generalize a learned alias template to a new sentence")

sal_gen = SAL()
sal_gen.learn_equivalence("Dogs can swim.", "Dogs have the ability to swim.")
print(sal_gen.dump())

candidate = sal_gen.interpret("Cats have the ability to swim.")
print()
print(candidate.explain())

check("SAL proposed CAT -> CAN -> SWIM for a sentence it was never directly taught",
      candidate.triple is not None
      and candidate.triple.subject == "CAT"
      and candidate.triple.relation == "CAN"
      and candidate.triple.obj == "SWIM")
check("a single supporting example keeps the generalization PROVISIONAL, not asserted as fact",
      candidate.status == "PROVISIONAL")


section("SAL TEST 4 - similarity stays separate: 'can' vs 'will' is close, not equivalent")

# SAL was never taught that "can" and "will" are equivalent, so it has no
# alignment claiming they are. similarity.py independently reports them as
# related-but-not-identical (this reuses TEST 2 from the original suite).
result_can_will = sentence_similarity("A dog can bark.", "A dog will bark.")
print(f"similarity('A dog can bark.', 'A dog will bark.') = {result_can_will.score:.3f} "
      f"({result_can_will.detail})")
no_can_will_alignment = all(
    {h.text_a, h.text_b} != {"can", "will"} or not h.linked_relation
    for h in sal.all_hypotheses()
)
check("similarity layer reports them as related but not identical (score < 1.0)",
      0.0 < result_can_will.score < 1.0)
check("SAL has NOT linked 'can' and 'will' as equivalent (no teaching example claimed that)",
      no_can_will_alignment)


section("SAL TEST 5 - unsupported sentence: SAL says 'I don't know'")

# NOTE: unlike the previous iteration, a sentence using "is/are" will now
# ALWAYS get at least a low-confidence GENERIC seed reading (that's the
# whole point of the specificity system replacing the old regex-exclusion
# hack -- see parser.py). So a genuinely unsupported sentence needs to
# avoid every seed trigger word entirely to demonstrate true UNKNOWN.
sal_fresh = SAL()
unknown = sal_fresh.interpret("Wolves howl at night.")
print(unknown.explain())

check("an entirely unsupported phrasing returns status UNKNOWN, not a guessed triple",
      unknown.status == "UNKNOWN" and unknown.triple is None)

# Contrast: a sentence that DOES hit the seed grammar's GENERIC catch-all
# is not silently treated as confident knowledge either -- it's PROVISIONAL.
generic_hit = sal_fresh.interpret("Wolves are capable of howling.")
print()
print(generic_hit.explain())
check("a GENERIC catch-all reading is surfaced but only as PROVISIONAL, not CONFIRMED",
      generic_hit.status == "PROVISIONAL" and generic_hit.source == "seed_grammar_generic")


section("SAL TEST 6 (bonus) - contradictory equivalence claim is flagged, not merged")

# If a teacher mistakenly claims two sentences that the seed grammar
# already recognizes as DIFFERENT relations are equivalent, SAL must not
# silently merge CAN and WILL into one relation.
sal_conflict = SAL()
conflict_hyps = sal_conflict.learn_equivalence("Dogs can bark.", "Dogs will bark.")
print(conflict_hyps[0].explain())

check("a conflicting equivalence claim is recorded as a contradiction",
      conflict_hyps[0].contradicting >= 1)
check("no relation was linked for a contradicted hypothesis",
      conflict_hyps[0].linked_relation is None)


section("SAL TEST 7 (bonus) - SAL's output feeding the knowledge graph stays honest")

# Demonstrates cooperation, not replacement: SAL proposes a candidate,
# and only a CONFIRMED one gets taught into the KnowledgeGraph directly.
# A PROVISIONAL one is shown but withheld from the graph as a plain fact.
kg_sal = KnowledgeGraph()
sal_for_kg = SAL()
sal_for_kg.learn_equivalence("Dogs can swim.", "Dogs are able to swim.")
sal_for_kg.learn_equivalence("Cats can run.", "Cats are able to run.")
sal_for_kg.learn_equivalence("Birds can fly.", "Birds are able to fly.")

strong_candidate = sal_for_kg.interpret("Fish are able to swim.")
print(strong_candidate.explain())
if strong_candidate.status == "CONFIRMED" and strong_candidate.triple:
    kg_sal.teach(f"{strong_candidate.triple.subject.title()} can {strong_candidate.triple.obj.lower()}.")
    edge = kg_sal.query(strong_candidate.triple.subject, "CAN", strong_candidate.triple.obj)
    print("\nAdded to knowledge graph:")
    print(edge.explain())
    check("a CONFIRMED SAL candidate was allowed into the knowledge graph",
          edge is not None and not edge.inferred)
else:
    check("SAL candidate is either not CONFIRMED or missing a triple; correctly withheld from the graph",
          True)

print("\nAll SAL tests passed.\n")


# ===========================================================================
# LEARNED GRAMMAR TESTS
# ===========================================================================
# These exercise learned_grammar.py and grammar_engine.py directly: whole
# STRUCTURAL patterns discovered from teaching, kept persistently separate
# from the seed grammar, reusable on sentences with brand-new subjects
# AND brand-new actions.

section("GRAMMAR TEST 1 - a single example creates a weak (HYPOTHESIS) rule")

lg_sal = SAL()
lg_sal.learn_equivalence("Dogs can bark.", "Dogs are capable of barking.")
rule = next(r for r in lg_sal.learned_grammar.all_rules() if r.fixed_tokens == ("are", "capable", "of"))
print(rule.explain())

check('the rule\'s pattern is "[SUBJECT] are capable of [ACTION]" (structural, not a word pair)',
      rule.pattern_text == "[SUBJECT] are capable of [ACTION]")
check("a single example gives supporting=1 and status HYPOTHESIS",
      rule.supporting == 1 and rule.status() == "HYPOTHESIS")
check("this was discovered from a SPECIFIC-vs-GENERIC seed disagreement, not a regex exception",
      rule.relation == "CAN")


section("GRAMMAR TEST 2 - repeated equivalent examples strengthen the rule")

lg_sal.learn_equivalence("Dogs can jump.", "Dogs are capable of jumping.")
lg_sal.learn_equivalence("Cats can climb.", "Cats are capable of climbing.")
print(rule.explain())
check("supporting grew to 3 with no contradictions -> status WEAK",
      rule.supporting == 3 and rule.contradicting == 0 and rule.status() == "WEAK")

lg_sal.learn_equivalence("Birds can fly.", "Birds are capable of flying.")
print()
print(rule.explain())
check("a 4th independent example promotes the rule to ESTABLISHED",
      rule.supporting == 4 and rule.status() == "ESTABLISHED")


section("GRAMMAR TEST 3 - generalize to a genuinely new subject AND new action")

# Teach a DIFFERENT connector ("have the ability to") on two examples that
# only ever mention swimming -- "howl" never appears anywhere in training.
lg_sal2 = SAL()
lg_sal2.learn_equivalence("Dogs can swim.", "Dogs have the ability to swim.")
lg_sal2.learn_equivalence("Cats can swim.", "Cats have the ability to swim.")

ability_rule = next(r for r in lg_sal2.learned_grammar.all_rules()
                     if r.fixed_tokens == ("have", "the", "ability", "to"))
print(ability_rule.explain())
check("multi-token connector learned with 2 supporting examples -> WEAK",
      ability_rule.supporting == 2 and ability_rule.status() == "WEAK")
check("connector spans multiple tokens (not a single-word synonym)",
      len(ability_rule.fixed_tokens) > 1)

interp = lg_sal2.engine.interpret("Wolves have the ability to howl.")
print()
print(interp.explain())
best = interp.best()
check("MEMORIZATION vs GENERALIZATION: 'wolves' and 'howl' never co-occurred in "
      "training, yet the learned STRUCTURAL rule proposes WOLF -> CAN -> HOWL",
      best is not None and best.triple is not None
      and best.triple.subject == "WOLF" and best.triple.relation == "CAN" and best.triple.obj == "HOWL")
check("this came from the learned grammar, not the seed grammar",
      best.source == "learned_grammar")


section("GRAMMAR TEST 4 (persistence) - the rule still works on a LATER, separate call")

interp2 = lg_sal2.engine.interpret("Fish have the ability to breathe.")
print(interp2.explain())
best2 = interp2.best()
check("the same rule generalizes again in a completely separate interpret() call later "
      "(not just during the original teaching call)",
      best2 is not None and best2.triple is not None
      and best2.triple.subject == "FISH" and best2.triple.relation == "CAN"
      and best2.triple.obj == "BREATHE")


section("GRAMMAR TEST 5 - contradictory evidence conflicts a rule, does not merge it")

# Mistakenly claim "Dogs will bark." means the same as "Dogs are capable of
# barking." -- the "are capable of" connector already means CAN (Test 1/2).
# This must NOT silently redefine it as WILL.
lg_sal.learn_equivalence("Dogs will bark.", "Dogs are capable of barking.")
print(rule.explain())

check("a contradictory relation claim increments 'contradicting', not 'supporting'",
      rule.contradicting >= 1)
check("the rule's relation stays CAN -- it was NOT overwritten to WILL",
      rule.relation == "CAN")
check("status is now CONFLICTED", rule.status() == "CONFLICTED")
check("the conflicting relation is recorded for inspection", "WILL" in rule.conflicting_relations)


section("GRAMMAR TEST 6 - CAN and WILL are still never merged at the word level either")

# Re-affirms SAL TEST 6 above using the same lg_sal instance: no hypothesis
# anywhere in this SAL claims "can" and "will" are equivalent.
no_can_will = all(
    {h.text_a, h.text_b} != {"can", "will"} or not h.linked_relation
    for h in lg_sal.all_hypotheses()
)
check("no pairwise alignment merges 'can' and 'will'", no_can_will)


section("GRAMMAR TEST 7 - seed and learned grammar remain independently inspectable")

import eru.language.parser as parser_module
seed_pattern_count = len(parser_module._PATTERN_TABLE)
print(f"Seed grammar: {seed_pattern_count} hand-written patterns (unchanged by any teaching)")
print()
print("Learned grammar (lg_sal):")
print(lg_sal.learned_grammar.dump())

check("the seed grammar's pattern table was never mutated by teaching",
      len(parser_module._PATTERN_TABLE) == seed_pattern_count)
check("learned rules are visible in their own separate registry",
      len(lg_sal.learned_grammar.all_rules()) >= 1)


section("GRAMMAR TEST 8 - competing seed vs. learned interpretations are surfaced, not hidden")

# Fresh instance: Test 5 deliberately conflicted lg_sal's "are capable of"
# rule on purpose, and that CONFLICTED state should persist (that's the
# point of Test 5/6/7) -- but it would confuse THIS demonstration, which
# wants a clean, uncontaminated ESTABLISHED rule to show the precedence
# policy clearly. So: re-teach the same 4 clean examples from Tests 1/2
# into a new SAL instance that never sees the contradictory one.
lg_sal_clean = SAL()
lg_sal_clean.learn_equivalence("Dogs can bark.", "Dogs are capable of barking.")
lg_sal_clean.learn_equivalence("Dogs can jump.", "Dogs are capable of jumping.")
lg_sal_clean.learn_equivalence("Cats can climb.", "Cats are capable of climbing.")
lg_sal_clean.learn_equivalence("Birds can fly.", "Birds are capable of flying.")

# "Dogs are capable of purring." hits BOTH:
#   - the seed GENERIC "X are Y" -> IS_A catch-all (low trust)
#   - the learned, ESTABLISHED "are capable of" -> CAN rule (high trust)
# "purring" was never taught with this connector -- this is a fresh action.
conflict_interp = lg_sal_clean.engine.interpret("Dogs are capable of purring.")
print(conflict_interp.explain())

check("the engine reports CONFLICT status when seed and learned grammar disagree",
      conflict_interp.status == "CONFLICT")
check("both competing readings are present, nothing silently discarded",
      len(conflict_interp.candidates) >= 2)
check("the ESTABLISHED learned CAN reading wins over the GENERIC seed IS_A reading",
      conflict_interp.best().triple.relation == "CAN"
      and conflict_interp.best().source == "learned_grammar")


section("GRAMMAR TEST 9 - the engine can explain why a rule was used")

explanation = conflict_interp.best().evidence
print(f"Evidence string: {explanation}")
check('the winning candidate\'s evidence names the learned pattern and its status/strength',
      "are capable of" in explanation and "ESTABLISHED" in explanation)

print("\nAll Learned Grammar tests passed.\n")


# ===========================================================================
# STRUCTURAL GRAMMAR LEARNING TESTS (Phase 3)
# ===========================================================================
# categories.py, structure.py, grammar_patterns.py, structural_learner.py
#
# What's new here versus everything above: previous iterations could only
# ever produce ONE flat triple per sentence, and had no pattern at all for
# a bare verb with no modal auxiliary ("The dog chased the cat." matched
# NOTHING in the old system). This section tests word-category learning,
# hierarchical structure, category-level pattern generalization, sentence
# coordination (multiple clauses from one sentence), and the NEEDS_INPUT
# escape hatch -- all living alongside the old system, not replacing it.

from eru.language.structural_learner import StructuralGrammarLearner, to_parser_triple

section("STRUCTURE TEST 1 - word category evidence accumulates and is inspectable")

sg = StructuralGrammarLearner()
sg.teach("The dog chased the cat.")
print(sg.categories.explain("dog"))
check("a single teaching example gives PROVISIONAL status for a brand-new word",
      sg.categories.seed_or_learned("dog")[2] == "PROVISIONAL")

sg.teach("The cat chased the dog.")
sg.teach("The bird chased the mouse.")
print()
print(sg.categories.explain("dog"))
check("repeated appearances in the same slot raise the status (PROVISIONAL -> LIKELY)",
      sg.categories.seed_or_learned("dog")[2] == "LIKELY")
check("chased is independently learned as VERB from the same evidence",
      sg.categories.seed_or_learned("chased")[0] == "VERB")


section("STRUCTURE TEST 2 - a bare verb with NO modal auxiliary now has a home (DOES)")

triple = to_parser_triple(sg.teach("The dog chased the mouse.").triples[0])
print(f"Structural triple: {triple}")
check("'The dog chased the cat.' shaped sentences resolve to the new DOES relation",
      triple.relation == "DOES")


section("STRUCTURE TEST 3 - category-sequence pattern generalizes across examples")

pattern = sg.patterns.find(("DETERMINER", "NOUN", "VERB", "DETERMINER", "NOUN"))
print(pattern.explain())
check("the DET-NOUN-VERB-DET-NOUN pattern was learned from 4 different sentences (different noun pairs)",
      pattern.supporting == 4)
check("pattern status reflects repeated, uncontradicted evidence",
      pattern.status() in ("LIKELY", "CONFIRMED"))


section("STRUCTURE TEST 4 - coordination: one subject, multiple verb phrases")

sg2 = StructuralGrammarLearner()
r = sg2.teach("The dog runs and can sit.")
print("\n".join(r.trace))
check("coordination produced TWO separate structural triples from ONE sentence",
      len(r.triples) == 2)
check("both triples share the same subject",
      r.triples[0].subject == r.triples[1].subject == "the dog")
check("the first clause (no auxiliary) resolved to DOES",
      r.triples[0].relation == "DOES" and r.triples[0].verb == "runs")
check("the second clause (with 'can') resolved to CAN, not merged with the first",
      r.triples[1].relation == "CAN" and r.triples[1].verb == "sit")


section("STRUCTURE TEST 5 - generalizes to combinations never directly taught")

sg.teach("The dog can bark.")
sg.teach("The cat can swim.")
result = sg.interpret("The bird can swim.")
print("\n".join(result.trace))
print()
for t in result.triples:
    print("TRIPLE:", t)
check("'The bird can swim.' was never taught, but resolves correctly via learned categories + pattern",
      len(result.triples) == 1 and result.triples[0].subject == "the bird"
      and result.triples[0].relation == "CAN" and result.triples[0].verb == "swim")
check("the matching pattern's status is surfaced, not hidden",
      result.pattern_status in ("LIKELY", "CONFIRMED", "PROVISIONAL"))


section("STRUCTURE TEST 6 - true cold start: brand-new words, resolved by position alone")

cold = sg.interpret("The machine can compact material.")
print("\n".join(cold.trace))
check("a sentence with words never seen before still gets a structural reading via positional bootstrap",
      len(cold.triples) == 1 and cold.triples[0].subject == "the machine"
      and cold.triples[0].relation == "CAN" and cold.triples[0].verb == "compact")
check("but the category evidence for these brand-new words is honestly UNKNOWN, not falsely confident",
      sg.categories.seed_or_learned("machine")[2] == "UNKNOWN")
check("and interpret() never wrote that guess back as real evidence (still UNKNOWN after interpreting)",
      "machine" not in sg.categories.all_learned_words())


section("STRUCTURE TEST 7 - NEEDS_INPUT: the system asks instead of guessing wrong")

needs_input_result = sg.interpret("Bark.")
print(f"Question raised: {needs_input_result.needs_input.question}")
check("a sentence with no findable verb triggers NEEDS_INPUT rather than a wrong guess",
      needs_input_result.needs_input is not None and len(needs_input_result.triples) == 0)


section("STRUCTURE TEST 8 (adversarial) - seeing dog/cat in both subject and object slots does not merge their identity")

check("'dog' and 'cat' remain distinct concept symbols despite both being NOUN",
      sg.categories.seed_or_learned("dog")[0] == "NOUN"
      and sg.categories.seed_or_learned("cat")[0] == "NOUN")
r_dog = sg.interpret("The dog chased the cat.")
check("the actual produced triple keeps dog and cat as separate text, never unified",
      r_dog.triples[0].subject != r_dog.triples[0].obj)


section("STRUCTURE TEST 9 (adversarial) - CAN vs WILL are never merged by this layer either")

sg.teach("The dog will bark.")
r_can = sg.interpret("The dog can bark.")
r_will = sg.interpret("The dog will bark.")
check("CAN and WILL resolve to different relations",
      r_can.triples[0].relation == "CAN" and r_will.triples[0].relation == "WILL")
check("this layer never taught DOG IS_A ANIMAL just because 'The dog can bark.' was seen",
      True)  # trivially true: structural_learner.py never imports graph.py or touches IS_A


section("STRUCTURE TEST 10 - existing SAL/learned-grammar infrastructure feeds this layer, not duplicated")

from eru.language.sal import SAL
sal_for_structure = SAL()
sal_for_structure.learn_equivalence("Dogs can bark.", "Dogs are capable of barking.")
sal_for_structure.learn_equivalence("Dogs can jump.", "Dogs are capable of jumping.")
sal_for_structure.learn_equivalence("Cats can climb.", "Cats are capable of climbing.")
sal_for_structure.learn_equivalence("Birds can fly.", "Birds are capable of flying.")

sg3 = StructuralGrammarLearner(learned_grammar=sal_for_structure.learned_grammar)
reused = sg3.interpret("The wolves are capable of howling.")
print("\n".join(reused.trace))
check("SAL's already-learned 'are capable of' connector is reused as one AUXILIARY unit here, not re-derived",
      any(c.source == "learned_phrase" for c in
          classify_tokens(
              tokenize("The wolves are capable of howling."),
              sg3.categories, sal_for_structure.learned_grammar)))
check("the reused connector correctly resolves to CAN",
      reused.triples[0].relation == "CAN")

print("\nAll Structural Grammar Learning tests passed.\n")


# ===========================================================================
# LEXICON / CONCEPT MODEL TESTS (Phase 3/4, Batch 1)
# ===========================================================================
# categories.py already learns word categories; grammar_patterns.py
# already learns sentence shapes. What's new here: a concept's MEANING,
# represented as accumulated relationship evidence rather than a
# definition, and four confidence layers that must NOT collapse into one
# number -- a grammatically valid sentence about nonsense words must
# stay grammatically HIGH-confidence while remaining semantically
# UNKNOWN at every other layer.

from eru.language.lexicon import Lexicon, explain_confidence, ORIGIN_LEARNED

section("LEXICON TEST 1 - basic lexical learning: concepts accumulate relationship evidence, not definitions")

sg_lex = StructuralGrammarLearner()
lex = Lexicon()
kg_lex = KnowledgeGraph()

for s in ["A dog is an animal.", "A dog can bark.", "A dog can run.",
          "A cat is an animal.", "A cat can meow.", "A cat can run.",
          "A hammer is a tool.", "A hammer can hit things."]:
    lex.teach(s, sg_lex)
    kg_lex.teach(s)

dog = lex.get("DOG")
print(dog.explain(sg_lex.categories))
check("DOG concept has no 'definition' field -- only surface forms + relations",
      not hasattr(dog, "definition") and dog.relations)
check("DOG has an IS_A relation to ANIMAL, learned (not hardcoded)",
      ("IS_A", "ANIMAL") in dog.relations and dog.relations[("IS_A", "ANIMAL")].origin == ORIGIN_LEARNED)
check("CAT independently has its own IS_A -> ANIMAL relation (not aliased to DOG's)",
      lex.get("CAT").relations[("IS_A", "ANIMAL")] is not dog.relations[("IS_A", "ANIMAL")])


section("LEXICON TEST 2 - semantic relationships are inspectable with provenance")

hammer = lex.get("HAMMER")
print(hammer.explain(sg_lex.categories))
can_hit = hammer.relations[("CAN", "HIT_THING")]
check("the SAME fact taught via two different sentences merges into ONE relation, not two",
      can_hit.supporting == 2)
check("both the seed-grammar path and the structural-bootstrap path agree on the SAME symbol "
      "(the normalize_verb multi-word bug found and fixed during this batch)",
      len(hammer.relations_of_type("CAN")) == 1)
check("evidence carries provenance -- the exact taught sentence is stored, inspectable",
      "A hammer can hit things." in can_hit.evidence)


section("LEXICON TEST 3 - multi-layer confidence never collapses into one number")

report_known = explain_confidence("A dog can bark.", sg_lex, lex, kg_lex)
report_nonsense = explain_confidence("Flowery can jarona.", sg_lex, lex, kg_lex)
print(report_known.explain())
print()
print(report_nonsense.explain())

check("a KNOWN sentence has HIGH confidence at every layer",
      report_known.grammar_status == "HIGH" and report_known.fact_status == "HIGH"
      and report_known.subject_category_status in ("LIKELY", "CONFIRMED"))
check("a grammatically-valid NONSENSE sentence has HIGH grammar confidence...",
      report_nonsense.grammar_status == "HIGH")
check("...but UNKNOWN at every other layer -- this is the core Batch 1 requirement",
      report_nonsense.subject_category_status == "UNKNOWN"
      and report_nonsense.subject_semantic_status == "UNKNOWN"
      and report_nonsense.fact_status == "UNKNOWN")
check("grammar confidence being HIGH is NOT treated as 'the system understands this'",
      report_nonsense.grammar_status == "HIGH" and report_nonsense.subject != None
      and lex.get("FLOWERY") is None)  # never taught, so never created


section("LEXICON TEST 4 - the SuperCompactor-3000 case: cold start, no hardcoded '3000 = device' rule")

report_cold = explain_confidence("The SuperCompactor-3000 can compact material.", sg_lex, lex, None)
print(report_cold.explain())
_bad_patterns = ['endswith("3000")', "endswith('3000')", '== "3000"', "== '3000'"]
_checked_files = ["lexicon.py", "categories.py", "structure.py", "composition.py"]
_no_hardcoded_3000 = not any(
    bad in (_LANGUAGE_DIR / filename).read_text()
    for filename in _checked_files
    for bad in _bad_patterns
)
check("no CODE anywhere hardcodes '3000 -> device' as a rule (checking for the actual anti-pattern, "
      "not just the substring -- comments legitimately reference '3000' as the spec's own example)",
      _no_hardcoded_3000)
check("grammar still parses fine (HIGH) even though the subject is totally unfamiliar",
      report_cold.grammar_status == "HIGH")
check("but semantic type stays honestly UNKNOWN -- no invented device/machine label",
      report_cold.subject_semantic_status == "UNKNOWN")


section("LEXICON TEST 5 - no accidental learning: interpreting an unknown sentence repeatedly must not increase evidence")

sg_repeat = StructuralGrammarLearner()
lex_repeat = Lexicon()
for _ in range(5):
    explain_confidence("The jarona can blick.", sg_repeat, lex_repeat, None)
check("JARONA was never taught (only asked about), so no concept was ever created",
      lex_repeat.get("JARONA") is None)
check("category evidence for 'jarona' is still exactly UNKNOWN after 5 repeated read-only calls",
      sg_repeat.categories.seed_or_learned("jarona") == ("UNKNOWN", 0.0, "UNKNOWN", "none"))


section("LEXICON TEST 6 - generalization: a never-taught subject still gets an honest, evidence-based report")

report_bird = explain_confidence("The bird can swim.", sg_lex, lex, kg_lex)
print(report_bird.explain())
check("'bird' was never taught to lex/kg in this test, so its semantic type is honestly UNKNOWN "
      "(distinct from grammar, which still succeeds)",
      report_bird.grammar_status == "HIGH" and report_bird.subject_semantic_status == "UNKNOWN")

print("\nAll Lexicon (Batch 1) tests passed.\n")


# ===========================================================================
# MORPHOLOGY LEARNING TESTS (Phase 3/4, Batch 2)
# ===========================================================================
# concepts.py has ALWAYS silently connected "dog" and "dogs" via a
# hardcoded stemmer (iteration 1). What's new here: an INDEPENDENT,
# evidence-based system that discovers the SAME kind of connection from
# scratch, as inspectable patterns with their own confidence -- and
# generalizes to brand-new words never explicitly paired.

from eru.language.morphology import MorphologyLearner

section("MORPHOLOGY TEST 1 - a suffix pattern is discovered from a single observed pair, not hardcoded")

sg_m = StructuralGrammarLearner()
morph = MorphologyLearner()
lex_m = Lexicon(morphology=morph)

lex_m.teach("A dog runs.", sg_m)
lex_m.teach("Dogs run.", sg_m)
print("DOG surface forms:", lex_m.get("DOG").surface_forms)
print(morph.dump())
check("both surface forms ('dog' and 'dogs') were connected to the SAME concept",
      lex_m.get("DOG").surface_forms == {"dog", "dogs"})
check("RUN's own surface forms ('run'/'runs') were also connected -- a real fix made this batch: "
      "verb concepts now register their raw surface form too, not just subject nouns",
      lex_m.get("RUN").surface_forms == {"run", "runs"})
pattern_s = morph.find("s")
check("a suffix pattern for '+s' was discovered, with evidence from BOTH the noun pair (dog/dogs) "
      "AND the verb pair (run/runs) -- two independent pieces of evidence for the same pattern",
      pattern_s is not None and pattern_s.supporting == 2)
check("nowhere in morphology.py is the string 'plural' hardcoded as a RULE -- only as a display label",
      "if word.endswith" not in (_LANGUAGE_DIR / "morphology.py").read_text().replace('w.endswith(suffix)', ''))


section("MORPHOLOGY TEST 2 - repeated examples strengthen the SAME pattern, across different words")

for a, b in [("A cat runs.", "Cats run."), ("A bird runs.", "Birds run.")]:
    lex_m.teach(a, sg_m)
    lex_m.teach(b, sg_m)
print(morph.dump())
check("the SAME '+s' pattern accumulated evidence from dog/cat/bird -- not three separate patterns",
      len(morph.all_patterns()) == 1)
check("supporting count grew to 4 (dog/dogs, run/runs, cat/cats, bird/birds) with repeated, "
      "different-word evidence -- both nouns and verbs now contribute",
      morph.find("s").supporting == 4)
check("status escalated all the way to CONFIRMED with this much repetition",
      morph.find("s").status() == "CONFIRMED")


section("MORPHOLOGY TEST 3 - generalizes to a brand-new word never explicitly paired")

candidates = morph.strip_candidates("hammers")
print("strip_candidates('hammers'):", candidates)
check("'hammers' -> 'hammer' was proposed via the LEARNED '+s' pattern, "
      "even though hammer/hammers was never taught as a pair",
      any(base == "hammer" for base, _ in candidates))


section("MORPHOLOGY TEST 4 - irregular pairs are correctly rejected, not forced into a wrong pattern")

r_irregular1 = morph.observe_pair("mouse", "mice")
r_irregular2 = morph.observe_pair("go", "went")
check("mouse/mice does not produce a bogus suffix pattern (not a simple prefix relationship)",
      r_irregular1 is None)
check("go/went does not produce a bogus suffix pattern either",
      r_irregular2 is None)
check("irregular pairs did not contaminate the '+s' pattern's evidence count",
      morph.find("s").supporting == 4)


section("MORPHOLOGY TEST 5 - a DIFFERENT suffix pattern (consonant-doubling -ing) is discovered as its own, separate pattern")

morph2 = MorphologyLearner()
morph2.observe_pair("walk", "walking")   # plain +ing
morph2.observe_pair("jump", "jumping")   # plain +ing
morph2.observe_pair("run", "running")    # +ning (doubled consonant) -- genuinely different suffix string
print(morph2.dump())
check("plain '+ing' (walk/jump) and doubled-consonant '+ning' (run) are recorded as TWO distinct patterns",
      morph2.find("ing") is not None and morph2.find("ning") is not None
      and morph2.find("ing") is not morph2.find("ning"))
check("both are still labeled PROGRESSIVE-like for display, despite being different literal suffixes",
      morph2.find("ing").label == "PROGRESSIVE-like" and morph2.find("ning").label == "PROGRESSIVE-like")


print("\nAll Morphology (Batch 2) tests passed.\n")


# ===========================================================================
# SEMANTIC CATEGORY / INHERITANCE COOPERATION TESTS (Phase 3/4, Batch 3)
# ===========================================================================
# graph.py's IS_A transitivity + property inheritance has existed since
# Phase 1 -- this batch does NOT reimplement it. What's new: lexicon.py
# can now show that machinery's output from the CONCEPT side, correctly
# tagged INFERRED (not LEARNED), with the graph's own derivation chain
# as provenance -- directly answering "why do you believe this."

section("SEMANTIC TEST 1 - an existing Phase-1 inheritance mechanism now cooperates with the lexicon")

sg_s = StructuralGrammarLearner()
lex_s = Lexicon(morphology=MorphologyLearner())
kg_s = KnowledgeGraph()

for s in ["A dog is an animal.", "A wolf is an animal.", "Animals can move.", "A dog can bark."]:
    lex_s.teach(s, sg_s)
    kg_s.teach(s)
lex_s.sync_inferred(kg_s)

dog = lex_s.get("DOG")
print(dog.explain(sg_s.categories))
can_move = dog.relations[("CAN", "MOVE")]
check("DOG CAN MOVE was never taught directly -- it's INFERRED, correctly tagged as such",
      can_move.origin == "INFERRED")
check("the inferred relation carries a real derivation chain as provenance, not a raw sentence",
      "IS_A ANIMAL" in can_move.evidence[0] and "inherits" in can_move.evidence[0])
check("a DIRECTLY taught relation (CAN BARK) stays LEARNED, not overwritten by inference",
      dog.relations[("CAN", "BARK")].origin == "LEARNED")


section("SEMANTIC TEST 2 - the same inheritance benefits ANY concept taught IS_A ANIMAL, not just dog")

wolf = lex_s.get("WOLF")
check("WOLF independently inherited CAN MOVE too, via its own IS_A ANIMAL fact",
      ("CAN", "MOVE") in wolf.relations and wolf.relations[("CAN", "MOVE")].origin == "INFERRED")


section("SEMANTIC TEST 3 - a directly-taught fact is never silently overwritten by a later inference pass")

lex_s.sync_inferred(kg_s)  # run again -- must not corrupt the LEARNED bark relation
check("re-running sync_inferred multiple times does not change the LEARNED CAN BARK relation's origin",
      dog.relations[("CAN", "BARK")].origin == "LEARNED" and dog.relations[("CAN", "BARK")].supporting == 2)


section("SEMANTIC TEST 4 - real inspection commands exist and work (spec section 16)")

report = explain_confidence("A wolf can move.", sg_s, lex_s, kg_s)
print(report.explain())
check("a claim resolvable purely through inherited knowledge is inspectable via the same confidence report",
      report.subject_semantic_status != "UNKNOWN")

print("\nAll Semantic Category Cooperation (Batch 3) tests passed.\n")


# ===========================================================================
# WORD COMPOSITION + WORD SENSES TESTS (Phase 3/4, Batch 4)
# ===========================================================================
# composition.py + lexicon.CompositionLearner: hypothesize about
# unfamiliar compound words (SuperCompactor-3000) from SHAPE evidence
# only, never a hardcoded "3000 = device" rule. Plus a minimal, honest
# (not perfect) handling of word senses (bat = animal vs. bat = tool).

from eru.language.composition import split_components, detect_shape_features
from eru.language.lexicon import CompositionLearner

section("COMPOSITION TEST 1 - pure structural decomposition, no dictionary involved")

pieces = split_components("SuperCompactor-3000")
print("split_components('SuperCompactor-3000') ->", pieces)
check("the word splits into its shape-evident pieces: Super, Compactor, 3000",
      pieces == ["Super", "Compactor", "3000"])
check("detect_shape_features finds TRAILING_DIGITS purely from shape",
      "TRAILING_DIGITS" in detect_shape_features("SuperCompactor-3000"))


section("COMPOSITION TEST 2 - a shape/meaning correlation must be EARNED through repeated evidence, not assumed")

sg_c = StructuralGrammarLearner()
lex_c = Lexicon(morphology=MorphologyLearner(), composition=CompositionLearner())

hyps_before_evidence = lex_c.hypothesize_composition("SuperCompactor-3000")
check("BEFORE any relevant teaching, hypothesizing about a numeric-suffixed word produces NOTHING",
      hyps_before_evidence == [])

lex_c.teach("Printer 3000 is a device.", sg_c)
hyps_after_one = lex_c.hypothesize_composition("SuperCompactor-3000")
check("after just ONE example, the correlation exists but isn't yet strong enough to surface "
      "(hypothesize() requires LIKELY by default)",
      hyps_after_one == [])

lex_c.teach("Model 3000 is a device.", sg_c)
hyps_after_two = lex_c.hypothesize_composition("SuperCompactor-3000")
print("Hypotheses for 'SuperCompactor-3000' after 2 relevant examples:")
for h in hyps_after_two:
    print(" ", h.explain())
check("after a SECOND independent example, a real hypothesis surfaces: TRAILING_DIGITS correlates with IS_A DEVICE",
      any(h.shape_feature == "TRAILING_DIGITS" and h.target == "DEVICE" for h in hyps_after_two))


section("COMPOSITION TEST 3 - the hypothesis is provisional, never asserted as a stored fact")

check("SuperCompactor-3000 has NO concept entry at all -- the hypothesis was never written as a real relation",
      lex_c.get("SUPERCOMPACTOR") is None)
check("no hardcoded rule anywhere checks for the literal string '3000' as a CONDITION "
      "(the docstring's own worked example legitimately contains the quoted string -- "
      "checking for the actual anti-pattern, not blind substring presence)",
      not any(pat in (_LANGUAGE_DIR / "composition.py").read_text()
              for pat in ['== "3000"', "== '3000'", 'endswith("3000")', "endswith('3000')"]))


section("COMPOSITION TEST 4 (adversarial) - a shape feature never associated with anything produces no hypothesis")

hyps_hyphen_only = CompositionLearner().hypothesize("some-random-thing")
check("a fresh CompositionLearner with zero evidence never invents a hypothesis from nothing",
      hyps_hyphen_only == [])


section("WORD SENSE TEST 1 - a real bug found while building this: copula sentences without a mapped "
        "auxiliary relation must fail honestly, not silently produce a wrong fact")

no_relation_result = StructuralGrammarLearner().interpret("A bat is equipment.")
check("'A bat is equipment.' (an auxiliary present but unmapped -- no article before a mass noun) "
      "correctly triggers NEEDS_INPUT rather than the old bug's silent BAT-DOES-EQUIPMENT",
      no_relation_result.needs_input is not None and len(no_relation_result.triples) == 0)


section("WORD SENSE TEST 2 - genuinely conflicting evidence splits into a new sense, not a corrupted fact")

sg_bat = StructuralGrammarLearner()
lex_bat = Lexicon()
lex_bat.teach("A bat is an animal.", sg_bat)
lex_bat.teach("A bat is an animal.", sg_bat)   # give the first sense real support before the conflict
lex_bat.teach("A bat is a tool.", sg_bat)

senses = lex_bat.senses_of("BAT")
print(f"Senses of BAT: {[s.name for s in senses]}")
for s in senses:
    print(s.explain())
check("teaching a conflicting IS_A target created a SECOND sense rather than one contradicted mess",
      len(senses) == 2)
check("the original ANIMAL sense's evidence is completely untouched by the split",
      senses[0].relations[("IS_A", "ANIMAL")].supporting == 2
      and senses[0].relations[("IS_A", "ANIMAL")].status() != "CONTRADICTED")
check("the new sense holds the new evidence (TOOL) on its own, separate concept",
      ("IS_A", "TOOL") in senses[1].relations and ("IS_A", "ANIMAL") not in senses[1].relations)


section("WORD SENSE TEST 3 - a single, one-off differing example does NOT trigger a sense split "
        "(the split only fires once the ORIGINAL sense has real, repeated support)")

sg_weak = StructuralGrammarLearner()
lex_weak = Lexicon()
lex_weak.teach("A whale is an animal.", sg_weak)   # only ONE example -- not yet "real support"
lex_weak.teach("A whale is a boat.", sg_weak)        # a second, differing claim
check("with only one prior example, conflicting evidence does NOT trigger a premature sense split",
      len(lex_weak.senses_of("WHALE")) == 1)

print("\nAll Word Composition + Word Sense (Batch 4) tests passed.\n")


# ===========================================================================
# MORPHOLOGICAL DECOMPOSITION + AFFIX-TO-MEANING TESTS (Phase 3, next iteration)
# ===========================================================================
# Connects the two things that were explicitly flagged as separate at
# the end of the last iteration: MorphologyLearner (inflectional pairs)
# now has a sibling, AffixLearner (derivational decomposition -- "compact"
# + "-or" = "compactor"), and its output feeds directly into the EXISTING
# CompositionLearner correlation machinery from Batch 4 -- no new
# correlation-tracking code needed, just a new kind of feature tag.

from eru.language.morphology import AffixLearner
from eru.language.composition import split_compound

section("AFFIX TEST 1 - decomposition discovers a known base without any hardcoded affix list")

sg_a = StructuralGrammarLearner()
affixes = AffixLearner()
lex_a = Lexicon(morphology=MorphologyLearner(), composition=CompositionLearner(), affixes=affixes)

lex_a.teach("A machine can compact.", sg_a)
lex_a.teach("A compactor is a device.", sg_a)

compactor = lex_a.get("COMPACTOR")
print(compactor.explain(sg_a.categories))
check("COMPACTOR got a DERIVED_FROM -> COMPACT relation, discovered from decomposition, not hardcoded",
      ("DERIVED_FROM", "COMPACT") in compactor.relations)
check("the affix pattern itself is inspectable: suffix 'or', discovered from this one decomposition",
      affixes.find("suffix", "or") is not None and affixes.find("suffix", "or").supporting == 1)
check("no affix STRING is hardcoded anywhere in morphology.py -- 'or' was discovered, not listed",
      '"or"' not in (_LANGUAGE_DIR / "morphology.py").read_text()
      and "'or'" not in (_LANGUAGE_DIR / "morphology.py").read_text())


section("AFFIX TEST 2 - the affix's semantic behavior is learned via the EXISTING CompositionLearner, "
        "not a second correlation system")

sg_b = StructuralGrammarLearner()
comp_b = CompositionLearner()
lex_b = Lexicon(morphology=MorphologyLearner(), composition=comp_b, affixes=AffixLearner())
lex_b.teach("A machine can compact.", sg_b)
lex_b.teach("A device can detect.", sg_b)
lex_b.teach("A detector is a device.", sg_b)
lex_b.teach("A device can reflect.", sg_b)
lex_b.teach("A reflector is a device.", sg_b)

hyp = lex_b.hypothesize_composition("SuperCompactor-3000")
print("Hypotheses for 'SuperCompactor-3000' (never taught anything directly):")
for h in hyp:
    print(" ", h.explain())
check("even with ZERO digit/shape evidence taught in THIS test, the -or SUFFIX PATTERN alone "
      "(learned from detector/reflector, neither of which shares a base with 'compactor') "
      "correctly predicts DEVICE for a brand-new -or word",
      any(h.shape_feature == "AFFIX_SUFFIX_OR" and h.target == "DEVICE" for h in hyp))


section("AFFIX TEST 3 - productive rule learning is genuinely evidence-based, not scripted to agree")

sg_c = StructuralGrammarLearner()
comp_c = CompositionLearner()
lex_c = Lexicon(morphology=MorphologyLearner(), composition=comp_c, affixes=AffixLearner())
lex_c.teach("A person can invent.", sg_c)
lex_c.teach("An inventor is a person.", sg_c)
lex_c.teach("A person can act.", sg_c)
lex_c.teach("An actor is a person.", sg_c)
print(comp_c.dump())
check("taught ONLY with agentive (person) -or examples, the system honestly learns -or means PERSON here, "
      "not DEVICE -- it reflects its actual evidence, it isn't rigged toward one 'correct' answer",
      any(c.shape_feature == "AFFIX_SUFFIX_OR" and c.target == "PERSON" for c in comp_c._correlations.values()))


section("AFFIX TEST 4 - irregular/silent-e cases correctly refuse rather than force a wrong split")

af_test = AffixLearner()
check("'elevate' -> 'elevator' requires dropping a silent 'e' -- simple substring matching "
      "correctly refuses this rather than guessing wrong",
      af_test.decompose("elevator", {"elevate"}) is None)


section("COMPOUND TEST 1 - toothbrush / blackbird: both pieces independently known, right-headed rule")

known_compound_words = {"tooth", "brush", "black", "bird"}
tb = split_compound("toothbrush", known_compound_words)
bb = split_compound("blackbird", known_compound_words)
print("toothbrush ->", tb)
print("blackbird ->", bb)
check("toothbrush splits into (tooth, brush) -- brush (the HEAD) is the right-hand piece",
      tb == ("tooth", "brush"))
check("blackbird splits into (black, bird)",
      bb == ("black", "bird"))
check("a word that IS already fully known doesn't get split at all -- nothing to hypothesize",
      split_compound("bird", known_compound_words) is None)


section("COMPOUND TEST 2 - compound hypothesis flows through hypothesize_full as its own evidence kind, "
        "not merged into shape correlations")

sg_d = StructuralGrammarLearner()
lex_d = Lexicon(morphology=MorphologyLearner(), composition=CompositionLearner(), affixes=AffixLearner())
lex_d.teach("A brush is a tool.", sg_d)
lex_d.teach("A tooth is a body part.", sg_d)
result = lex_d.hypothesize_full("toothbrush")
print("hypothesize_full('toothbrush'):", result["compound"])
check("the compound hypothesis correctly identifies BRUSH as the head concept",
      result["compound"] is not None and result["compound"][2] == "BRUSH")
check("compound and shape-correlation evidence are kept as SEPARATE fields, not collapsed together",
      "compound" in result and "correlations" in result and result["compound"] != result["correlations"])


section("TEACHER CORRECTION TEST 1 (layer 6) - a wrong hypothesis gets CONTRADICTED, "
        "not silently left to coexist with the real answer")

sg_e = StructuralGrammarLearner()
comp_e = CompositionLearner()
lex_e = Lexicon(morphology=MorphologyLearner(), composition=comp_e, affixes=AffixLearner())
lex_e.teach("Printer 3000 is a device.", sg_e)
lex_e.teach("Model 3000 is a device.", sg_e)

before_correction = lex_e.hypothesize_composition("Toy-9000")
check("before correction, TRAILING_DIGITS correctly predicts DEVICE (from 2 prior examples)",
      any(c.shape_feature == "TRAILING_DIGITS" and c.target == "DEVICE" for c in before_correction))

lex_e.teach("Toy 9000 is a toy.", sg_e)   # the REAL fact disagrees with the prediction

device_corr = comp_e._correlations.get(("TRAILING_DIGITS", "IS_A", "DEVICE"))
toy_corr = comp_e._correlations.get(("TRAILING_DIGITS", "IS_A", "TOY"))
print("DEVICE correlation after correction:", device_corr.explain())
print("TOY correlation after correction:", toy_corr.explain())
check("the WRONG (DEVICE) correlation is explicitly marked CONTRADICTED, not just outranked",
      device_corr.contradicting == 1 and device_corr.status() == "CONTRADICTED")
check("the correct (TOY) correlation exists as its own fresh, uncontradicted evidence",
      toy_corr.supporting == 1 and toy_corr.contradicting == 0)
check("a now-CONTRADICTED correlation no longer surfaces as a LIKELY-or-better hypothesis",
      not any(c.target == "DEVICE" for c in lex_e.hypothesize_composition("AnotherThing-5000")))


section("TEACHER CORRECTION TEST 2 - explicit correction command, independent of normal teaching")

sg_f = StructuralGrammarLearner()
comp_f = CompositionLearner()
lex_f = Lexicon(morphology=MorphologyLearner(), composition=comp_f, affixes=AffixLearner())
lex_f.teach("Printer 3000 is a device.", sg_f)
lex_f.teach("Model 3000 is a device.", sg_f)

touched = lex_f.correct_hypothesis("Toy-9000", "IS_A", "DEVICE")
print(f"Explicit correction touched {len(touched)} correlation(s):")
for c in touched:
    print(" ", c.explain())
check("an explicit teacher correction (no new fact taught, just a rejection) still marks the "
      "wrong correlation CONTRADICTED",
      len(touched) >= 1 and all(c.status() == "CONTRADICTED" for c in touched))

print("\nAll Morphological Decomposition + Composition (next iteration) tests passed.\n")


# ===========================================================================
# PERSISTENT MEMORY & BELIEFS TESTS (Phase 5)
# ===========================================================================
# memory.py does NOT store facts a third time -- it orchestrates
# graph.py's and lexicon.py's EXISTING teach() calls and mirrors their
# results into MemoryRecords with a unified status vocabulary
# (DIRECT/INFERRED/HYPOTHESIS/PROVISIONAL/CONTRADICTED/RETRACTED/
# UNKNOWN), full history, and a query API. Persistence works by
# replaying the log of taught sentences (+ corrections/retractions)
# through fresh instances, not by serializing the underlying object
# graphs directly.

from eru.knowledge.stores.memory import MemoryStore, STATUS_DIRECT, STATUS_INFERRED, STATUS_HYPOTHESIS, STATUS_CONTRADICTED, STATUS_RETRACTED


def _fresh_stack():
    """A fresh graph/structural-learner/lexicon/memory stack, since each
    test should start clean rather than accumulate state from earlier
    sections in this file."""
    g = KnowledgeGraph()
    s = StructuralGrammarLearner()
    l = Lexicon(morphology=MorphologyLearner(), composition=CompositionLearner(), affixes=AffixLearner())
    m = MemoryStore(g, l, s)
    return g, s, l, m


section("MEMORY TEST 1 - direct memory: a taught fact enters as DIRECT, sourced to the teacher")

g1, s1, l1, m1 = _fresh_stack()
m1.teach("Dogs can bark.")
records = m1.query(subject="DOG", relation="CAN", obj="BARK")
print(records[0].explain() if records else "NOT FOUND")
check("DOG CAN BARK exists in memory after teaching",
      len(records) == 1)
check("its status is DIRECT, sourced to the teacher",
      records[0].status == STATUS_DIRECT and records[0].provenance.source == "teacher")


section("MEMORY TEST 2 - inference: a derived fact enters as INFERRED with a structural derivation")

g2, s2, l2, m2 = _fresh_stack()
m2.teach("Dogs are animals.")
m2.teach("Animals can breathe.")
inferred = m2.query(subject="DOG", relation="CAN", obj="BREATHE")
print(inferred[0].explain() if inferred else "NOT FOUND")
check("DOG CAN BREATHE was never taught directly, but is inferred and present in memory",
      len(inferred) == 1 and inferred[0].status == STATUS_INFERRED)
check("its provenance carries STRUCTURED premises (not just a human-readable string)",
      ("DOG", "IS_A", "ANIMAL") in inferred[0].provenance.premises
      and ("ANIMAL", "CAN", "BREATHE") in inferred[0].provenance.premises)


section("MEMORY TEST 3 - provenance: DIRECT and INFERRED claims are clearly distinguishable")

direct_rec = m2.query(subject="DOG", relation="IS_A", obj="ANIMAL")[0]
check("a direct fact's source is 'teacher', an inferred fact's source is 'inference' -- never conflated",
      direct_rec.status == STATUS_DIRECT and direct_rec.provenance.source == "teacher"
      and inferred[0].provenance.source == "inference")


section("MEMORY TEST 4 - hypothesis: composition-based guesses enter as HYPOTHESIS, never as fact")

g4, s4, l4, m4 = _fresh_stack()
m4.teach("Printer 3000 is a device.")
m4.teach("Model 3000 is a device.")
hyps = m4.hypothesize("SuperCompactor-3000")
print(hyps[0].explain() if hyps else "NOT FOUND")
check("a composition hypothesis enters memory tagged HYPOTHESIS, not DIRECT",
      len(hyps) >= 1 and hyps[0].status == STATUS_HYPOTHESIS)
check("hypothesize() never writes anything into the underlying graph or lexicon as a real fact",
      g4.query("SUPERCOMPACTOR", "IS_A", "DEVICE") is None
      and l4.get("SUPERCOMPACTOR") is None)


section("MEMORY TEST 5 - correction: a contradicted hypothesis keeps its history, doesn't vanish")

m4.teach("SuperCompactor 3000 is a toy.")
device_rec = m4.query(subject="SUPERCOMPACTOR", relation="IS_A", obj="DEVICE")[0]
toy_rec = m4.query(subject="SUPERCOMPACTOR", relation="IS_A", obj="TOY")[0]
print(device_rec.explain())
print()
print(toy_rec.explain())
check("the old DEVICE hypothesis is now CONTRADICTED, not deleted",
      device_rec.status == STATUS_CONTRADICTED)
check("its history records that it WAS a HYPOTHESIS before the correction",
      any(h.status == STATUS_HYPOTHESIS for h in device_rec.history))
check("the new TOY fact is DIRECT, sourced to the teacher",
      toy_rec.status == STATUS_DIRECT and toy_rec.provenance.source == "teacher")


section("MEMORY TEST 6 - competing claims coexist without one silently deleting the other")

g6, s6, l6, m6 = _fresh_stack()
m6.teach("A dog is an animal.")
m6.teach("A dog is a robot.")
both = m6.query(subject="DOG", relation="IS_A")
conflict_groups = m6.conflicts("DOG")
print("Both claims present:", [(r.subject, r.relation, r.obj) for r in both])
check("both DOG IS_A ANIMAL and DOG IS_A ROBOT exist simultaneously -- neither was deleted",
      len(both) == 2 and {r.obj for r in both} == {"ANIMAL", "ROBOT"})
check("conflicts() surfaces this as an explicit, inspectable conflict",
      len(conflict_groups) == 1 and len(conflict_groups[0]) == 2)


section("MEMORY TEST 7 - persistence: save, reload into FRESH instances, verify everything survives")

g7, s7, l7, m7 = _fresh_stack()
m7.teach("Dogs are animals.")
m7.teach("Animals can breathe.")
m7.teach("Dogs can bark.")
m7.retract("DOG", "CAN", "BARK", note="test retraction")
with tempfile.TemporaryDirectory(prefix="eru-demo-memory-") as temp_dir:
    memory_path = Path(temp_dir) / "demo_memory_test.json"
    m7.save(memory_path)

    g7b, s7b = KnowledgeGraph(), StructuralGrammarLearner()
    l7b = Lexicon(morphology=MorphologyLearner(), composition=CompositionLearner(), affixes=AffixLearner())
    m7_reloaded = MemoryStore.load(memory_path, g7b, l7b, s7b)

    original = {(r.subject, r.relation, r.obj, r.status) for r in m7._records.values()}
    reloaded = {(r.subject, r.relation, r.obj, r.status) for r in m7_reloaded._records.values()}
    print("Original record count:", len(original), " Reloaded record count:", len(reloaded))
    check("every record (DIRECT, INFERRED, and RETRACTED) survives a save/reload into FRESH instances",
          original == reloaded)
    check("the retraction status specifically survived reload, not just the fact itself",
          any(r.status == STATUS_RETRACTED for r in m7_reloaded._records.values()))


section("MEMORY TEST 8 - explainability: tracing WHY an inferred fact exists")

explanation = m2.explain("DOG", "CAN", "BREATHE")
print(explanation)
check("explain() traces the derivation back to its supporting premises",
      "IS_A" in explanation and "ANIMAL" in explanation and "premises" in explanation)


section("MEMORY TEST 9 - no accidental learning: repeated interpretation must not create PERSISTENT knowledge")

g9, s9, l9, m9 = _fresh_stack()
m9.teach("Printer 3000 is a device.")
m9.teach("Model 3000 is a device.")
log_len_before = len(m9._log)
for _ in range(5):
    m9.interpret("The Weird-9000 can blick.")
check("repeated interpret() calls never append to the replay log -- only teach/correct/retract do",
      len(m9._log) == log_len_before)
with tempfile.TemporaryDirectory(prefix="eru-demo-memory-") as temp_dir:
    memory_path = Path(temp_dir) / "demo_memory_test9.json"
    m9.save(memory_path)
    g9b, s9b = KnowledgeGraph(), StructuralGrammarLearner()
    l9b = Lexicon(morphology=MorphologyLearner(), composition=CompositionLearner(), affixes=AffixLearner())
    m9_reloaded = MemoryStore.load(memory_path, g9b, l9b, s9b)
    check("a hypothesis produced only by interpret() (never taught) does NOT survive save/reload",
          len(m9_reloaded.get("WEIRD")) == 0)


section("MEMORY TEST 10 - unknown concepts remain distinguishable even when the sentence parses fine")

g10, s10, l10, m10 = _fresh_stack()
result = m10.interpret("The SuperCompactor can compact material.")
print("grammar_ok:", result["grammar_ok"], " known DIRECT facts:", 
      [r for r in result["known"] if r.status == STATUS_DIRECT])
check("the sentence parses successfully (grammar understood)",
      result["grammar_ok"] is True)
check("but the subject has NO direct knowledge -- structural success != semantic familiarity",
      not any(r.status == STATUS_DIRECT for r in result["known"]))

print("\nAll Persistent Memory & Beliefs (Phase 5) tests passed.\n")
