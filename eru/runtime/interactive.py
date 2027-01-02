"""
interactive.py
---------------
A small REPL so a person can teach and query the system with their own
sentences, instead of only reading the fixed demo.py script.

This is NOT a chatbot. It doesn't try to guess your intent from free-form
text -- you tell it explicitly what you want (teach a fact, teach an
equivalence, ask a question, check similarity, or inspect state), and it
shows you exactly what happened. That's on purpose: the whole point of
this architecture is that every step stays inspectable, and a natural-
language command interpreter would just be reintroducing the guessing
problem this project is trying to avoid.

Run it:
    python3 interactive.py

Then type `help` to see the commands.
"""

from __future__ import annotations
import argparse
import os
import sys
from pathlib import Path
from eru.knowledge.graph.graph import KnowledgeGraph
from eru.language.similarity import sentence_similarity
from eru.language.parser import parse, _PATTERN_TABLE
from eru.language.sal import SAL
from eru.language.structural_learner import StructuralGrammarLearner
from eru.language.structure import NeedsInput
from eru.language.categories import NOUN, VERB
from eru.language.morphology import MorphologyLearner, AffixLearner
from eru.language.lexicon import Lexicon, explain_confidence, CompositionLearner
from eru.knowledge.stores.memory import MemoryStore
from eru.contracts.context import InformationNeed
from eru.runtime.discourse import WorkingContext
from eru.runtime.information_extraction import PassageExtractor
from eru.knowledge.graph.inference import OneHopInference
from eru.knowledge.core.inference_rules import temporal_before_transitivity_rule
from eru.runtime.answer import AnswerLayer
from eru.runtime.cbit_abduction import abduce_for_cbit, parse_abduction_rule
from eru.runtime.cbit_conversation import (
    find_explicit_causal_links,
    find_matching_cbits,
    parse_cbit_tuple,
    parse_contextual_label,
)
from eru.runtime.cbit_planning import parse_action_schema, parse_goals
from eru.semantics.semantic_composer import SemanticComposer
from eru.semantics.semantic_consistency import SemanticConsistency
from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.reasoning_controller import ReasoningController, ReasoningTask
from eru.runtime.integrated_runtime import EruditeRuntime
from eru.runtime.message import format_message

_KNOWLEDGE_DIR = Path(__file__).resolve().parents[2] / "data" / "knowledge"
_NATIVE_DATASET = _KNOWLEDGE_DIR / "oewn_cbits.json.gz"
_LEGACY_NATIVE_DATASET = _KNOWLEDGE_DIR / "oewn_noun_cbits.json.gz"
if not _NATIVE_DATASET.is_file():
    _NATIVE_DATASET = _LEGACY_NATIVE_DATASET

HELP_TEXT = """
Commands:

  teach <sentence>
      Add a fact to the knowledge graph.
      e.g. teach A dog can bark.

  equiv <sentence A> || <sentence B>
      Tell SAL two sentences mean the same thing (separate them with ||).
      e.g. equiv Dogs can bark. || Dogs are able to bark.

  ask <sentence>
      Ask what the system believes. Tries the seed grammar first, then
      falls back to anything SAL has learned. Shows confidence and
      whether it's a taught fact or an inference.
      e.g. ask Can a dog bark?          (phrase it as a statement, see note below)
      e.g. ask A dog can bark.

  similar <sentence A> || <sentence B>
      Compare two sentences with the similarity layer (not SAL, not the
      knowledge graph -- purely "how alike are these").
      e.g. similar A dog can bark. || A dog will bark.

  consistent <sentence A> || <sentence B>
      Check whether two explicit semantic readings are compatible. This
      is read-only; the result is not added to memory or the graph.
      e.g. consistent The car is red. || The car is not red.

  dump
      Print everything currently taught/inferred/aligned/learned.

  grammar
      Print just the LEARNED grammar rules (structural patterns SAL has
      discovered, separate from the hand-written seed grammar in
      parser.py), plus a one-line reminder of how many seed patterns
      exist for comparison.

  teachg <sentence>
      Teach the STRUCTURAL grammar learner (word categories + hierarchical
      structure + coordination), separate from `teach`/`equiv` above.
      Handles bare verbs with no modal ("The dog chased the cat.") and
      coordination ("The dog runs and can sit."), which the older system
      can't represent at all. If a word is genuinely ambiguous, this will
      ASK you and use your answer as evidence for next time.
      e.g. teachg The dog chased the cat.

  askg <sentence>
      Ask the structural grammar learner to interpret a sentence -- shows
      the full trace (tokenization, category evidence, discovered tree,
      pattern match). Also asks if something is ambiguous.
      e.g. askg The bird can swim.

  categories
      Print all learned word-category evidence (NOUN/VERB/etc, with
      status and confidence) and all learned category-sequence patterns.

  learn <sentence>
      Teach EVERYTHING at once: the knowledge graph, the structural
      grammar learner, and the concept/lexicon model (word meaning as
      accumulated relationships, not a definition). This is the command
      to use for ordinary teaching like "A dog is an animal."
      e.g. learn A dog is an animal.

  concept <word>
      Show everything currently known about a concept: surface forms,
      category evidence, and semantic relations (LEARNED and INFERRED,
      clearly distinguished) with provenance for each.
      e.g. concept dog

  base <word>
      Search the automatically loaded CBit noun knowledge base for concepts
      and their directly linked CBits. Word senses remain separate.
      e.g. base dog

  observecbit <tuple>
      Store a native CBIT tuple as structure only; its assessment stays UNKNOWN.
      e.g. observecbit (ALICE GLORP BOOK)

  assertcbit <tuple>
      Record explicit user-reported support for a native CBIT tuple.
      e.g. assertcbit (ALICE READ BOOK)

  askcbit <tuple>
      Check the canonical workspace for an exact matching CBIT. No match means
      UNKNOWN, not false; a match shows its assessment and evidence.
      e.g. askcbit (ALICE READ BOOK)

  infercbit before
      Explicitly enable and run positive BEFORE transitivity, only within a
      shared context. BEFORE does not imply CAUSE.

  causes <effect> [context=<context>]
      List explicitly supported CAUSES links that point to an effect.

  effects <cause> [context=<context>]
      List explicitly supported CAUSES links that start at a cause.

  causalrule <name> (<condition tuple>) => (<effect tuple>)
      Register one explicit defeasible explanation schema. Use ?VARIABLE terms.
      Example: causalrule rain-flood (?RAIN HAS_PROPERTY HEAVY) =>
               (?RAIN CAUSES FLOOD)

  abducecbit <tuple>
      Propose missing conditions from registered rules for a directly supported
      tuple. Every proposal stays a CANDIDATE hypothesis, never an asserted fact.

  induce [predicate]
      Find one-role patterns repeated across at least two directly supported
      individual CBits. Results are CANDIDATE hypotheses, not rules or facts.

  action <name> [COST=<number>] (<precondition>) => (<effect>)
      Register an explicit hypothetical action schema. Multiple conditions or
      effects may be joined with AND; append DELETE (<fact>) to remove facts.
      Costs default to 1; planning prefers the least-cost proposal.

  plan <goal tuple>
      Search a bounded, hypothetical plan using only supported starting facts
      and registered actions. Planning never executes actions or asserts effects.
      Join multiple required goals with AND. Prefix with max-cost=<number> to
      enforce a total action-cost budget, max-plans=<number> for alternatives,
      and max-depth=<number> / max-states=<number> for search limits.

  cbitwhy <proposition-id>
      Show the evidence and derivation explanation for a stored CBIT.

  message <CBit message envelope>
      Send an explicit CBit ASSERTION, QUESTION, or REQUEST through the
      integrated cognitive runtime. Include the act prefix.
      e.g. message QUESTION: ASK (DOG CAN FLY)
      e.g. message ASSERTION: (ALICE READ BOOK)

  request <CBit request>
      Convenience form for one explicit CBit REQUEST through the integrated runtime.
      e.g. request (ERU REQUEST_AGENCY_OBJECTIVES ACTIVE)
      e.g. request (ERU REQUEST_REASONING_TASK GOAL_<uppercase-hex-id>)

  goalref <proposition-id>
      Encode an existing canonical CBit proposition ID for REQUEST_REASONING_TASK.
      Use the returned GOAL_ label as the request's object.

  taskref <task-id>
      Encode a saved reasoning task ID for REQUEST_REASONING_TASK.
      Use the returned TASK_ label to resume that exact task.

  reason <proposition-id> [|| objective]
      Ask the general controller to work on an existing proposition goal.
      The goal ID is explicit; the optional objective is context only and is
      not parsed into facts. The run is stored with a task ID.

  reasonq <question>
      Supports "Is X a Y?", "Can X do Y?", and bounded lookups such as
      "What is X?", "What does X VERB?", and "Where does X VERB?". Lookups
      report matching stored claims and evidence status; other forms are
      rejected, not guessed.

  tasklist
      List saved controller task IDs and run counts.

  taskhistory <task-id>
      Show the objective and saved run summaries for a controller task.

  resume <task-id>
      Reassess a saved task against current knowledge and continue it.
      The canonical workspace autosaves to cbit_workspace.json, or to the
      path named by ERU_CBIT_WORKSPACE. cbitsave/cbitload choose a path too.

  resumeq <saved objective>
      Reopen a saved task by its exact objective text (case and whitespace
      are ignored). If multiple tasks match, use tasklist and resume by ID.

  cbitsave [path]
      Save the canonical CBIT workspace snapshot (default: cbit_workspace.json).

  cbitload [path]
      Replace the canonical CBIT workspace from a saved snapshot.

  morphology
      Show the morphological suffix patterns discovered from evidence
      (e.g. "+s" looks PLURAL-like), separate from the hardcoded
      stemmer concepts.py has always used.

  confidence <sentence>
      Show the full four-layer confidence breakdown for a sentence:
      grammar, subject category, subject semantic type, and fact
      confidence -- kept SEPARATE on purpose. A grammatically valid
      sentence about nonsense words should be HIGH at the grammar layer
      and UNKNOWN at every other layer.
      e.g. confidence Flowery can jarona.

  hypothesize <word>
      Propose a HYPOTHESIZED (never asserted) semantic guess for an
      unfamiliar word -- shape (hyphens, digit suffixes), affix
      decomposition ("compactor" = "compact" + "-or"), and compound
      splitting ("toothbrush" = "tooth" + "brush") all combined, using
      only correlations actually earned through teaching. Empty if
      there's no relevant evidence, on purpose.
      e.g. hypothesize SuperCompactor-3000

  affixes
      Show the affix patterns discovered from decomposition evidence
      (e.g. suffix "-or"), separate from morphology's inflectional
      patterns (dog/dogs). No affix list is hardcoded anywhere.

  correct <word> is not <RELATION> <TARGET>
      Reject a standing hypothesis directly, without necessarily
      teaching what the word actually IS. Feeds CONTRADICTING evidence
      back into exactly the correlation(s) that produced the wrong
      guess.
      e.g. correct Toy-9000 is not IS_A DEVICE

  memory [word]
      Show what memory currently believes -- Known (DIRECT), Inferred
      (with its derivation), and Uncertain (HYPOTHESIS/PROVISIONAL),
      kept visibly separate. No argument dumps everything.
      e.g. memory dog

  why <SUBJECT> <RELATION> <OBJECT>
      Trace exactly why memory believes a claim -- its status,
      confidence, and full provenance (structured premises for an
      inferred fact, or the taught sentence for a direct one).
      e.g. why DOG CAN BREATHE

  history <word>
      Show every status change a concept's memories have gone through
      (e.g. HYPOTHESIS -> CONTRADICTED) -- nothing is ever silently
      overwritten.
      e.g. history SuperCompactor

  conflicts [word]
      Show competing claims that coexist without either having been
      deleted (e.g. DOG IS_A ANIMAL and DOG IS_A ROBOT taught
      separately). No argument checks the whole memory.

  retract <SUBJECT> <RELATION> <OBJECT>
      Explicitly withdraw a previously accepted claim. History is kept
      -- this is a status change, not a deletion.
      e.g. retract DOG CAN BARK

  save [path]
      Save memory to a JSON file (default memory.json) -- actually the
      full log of everything taught/corrected/retracted, in order, not
      a snapshot of internal state. See `help` in memory.py for why.

  load [path]
      Load memory from a JSON file, replacing the current session's
      state entirely by REPLAYING the saved log through fresh
      components -- deterministic, so the result is identical to the
      original session.

  help
      Show this message.

  discourse <passage>
      Interpret a short multi-sentence passage using temporary working
      context. This does not add anything to permanent memory.
      Use `discourse reset` to start a fresh context.

  extract <passage>
      Interpret and filter a passage into extractable knowledge,
      unresolved items, and discourse-only structure. Does not save facts.

  retrieve <ENTITY>
      Show retained contextual facts relevant to an entity, with the
      scoring evidence used to select active candidates.

  infer <SUBJECT> <RELATION> <OBJECT>
      Evaluate a fully specified contextual query using direct facts and
      the single controlled relation-implication rule. Does not persist
      inferred conclusions.
      e.g. infer DOG CAN BARK

  answer <SUBJECT> <RELATION> <OBJECT>
      Aggregate direct and inferred evidence into SUPPORTED or UNKNOWN.
      Does not add confidence or persist inferred conclusions.
      e.g. answer DOG CAN BARK

  quit / exit
      Leave.

Note on "ask": there's no question-parsing here (that would need real
grammar for questions, which is out of scope for this prototype). Phrase
what you want to check as a plain statement, e.g. "A dog can bark." --
the system will tell you whether it believes it, and how confident it is.
"""

CBIT_HELP_TEXT = """
CBit-only interactive commands:

  message <ACT: CBit message>
      Send an explicit CBit ASSERTION, QUESTION, REQUEST, GREETING, THANKS, or GOODBYE envelope.
      e.g. message QUESTION: ASK (DOG CAN FLY)
      e.g. message ASSERTION: (ALICE READ BOOK)
      e.g. message REQUEST: (ERU REQUEST_AGENCY_OBJECTIVES ACTIVE)

  request <CBit request>
      Convenience form for an explicit REQUEST tuple.
      e.g. request (ERU REQUEST_AGENCY_OBJECTIVES ACTIVE)
      e.g. request (ERU REQUEST_MATHEMATICAL_DERIVATION PROBLEM_A)

  goalref <proposition-id> / taskref <task-id>
      Encode an exact existing proposition or saved task ID for a CBit request.

  observecbit <tuple>
      Store CBit structure only; do not assert truth.

  assertcbit <tuple>
      Record explicit user-reported support for a CBit.

  askcbit <tuple>
      Query the exact CBit and inspect its evidence assessment.

  infercbit before
      Run the explicit positive BEFORE-transitivity rule.

  causes <effect> / effects <cause>
      Inspect explicit causal links.

  causalrule <name> (<condition>) => (<effect>)
      Register an explicit defeasible CBit explanation pattern.

  abducecbit <tuple> / induce [predicate]
      Propose evidence-grounded hypotheses; neither operation promotes them.

  action <name> (<precondition>) => (<effect>)
      Register a hypothetical CBit action schema.

  plan <goal tuple>
      Produce a bounded hypothetical plan; do not execute it.

  cbitwhy <proposition-id>
      Inspect evidence and derivation.

  reason <proposition-id>
      Run bounded reasoning on an existing proposition goal.

  tasklist / taskhistory <task-id> / resume <task-id>
      Inspect or resume saved reasoning tasks.

  cbitsave [path] / cbitload [path]
      Save or replace the canonical CBit workspace.

  help
      Show this CBit-only command reference.

  quit / exit
      Leave the shell.

Older English-oriented commands are disabled in this mode. Start with
--legacy-language only when intentionally using the separate legacy tools.
"""


LEGACY_LANGUAGE_COMMANDS = frozenset({
    "teach", "equiv", "ask", "similar", "consistent", "dump", "grammar",
    "teachg", "askg", "categories", "learn", "concept", "base", "reasonq",
    "resumeq", "morphology", "confidence", "hypothesize", "affixes",
    "correct", "memory", "why", "history", "conflicts", "retract", "save",
    "load", "discourse", "extract", "retrieve", "infer", "answer",
})


def handle_teach(kg: KnowledgeGraph, sentence: str) -> None:
    triple = kg.teach(sentence)
    if triple is None:
        print(f'  Could not parse this with the seed grammar: "{sentence}"')
        print("  (Try `equiv` to teach SAL a new phrasing instead, or check `help`.)")
        return
    edge = kg.query(triple.subject, triple.relation, triple.obj)
    print(f"  Learned: {triple}")
    print(f"  Confidence: {edge.confidence:.2f}")


def handle_equiv(sal: SAL, rest: str) -> None:
    if "||" not in rest:
        print('  Usage: equiv <sentence A> || <sentence B>')
        return
    a, b = [s.strip() for s in rest.split("||", 1)]
    hyps = sal.learn_equivalence(a, b)
    if not hyps:
        print("  No new span correspondence found (sentences may already match exactly,")
        print("  or share no common anchor words for the aligner to work from).")
        return
    for h in hyps:
        print()
        print(h.explain())


def handle_ask(kg: KnowledgeGraph, sal: SAL, sentence: str) -> None:
    result = sal.engine.interpret(sentence)
    print()
    print(result.explain())
    candidate = result.best()
    if candidate is None or candidate.triple is None:
        return

    # A structural parse only means "this sentence fits a known grammar
    # pattern" -- it says nothing about whether the concepts involved
    # mean anything to the system. Flag that distinction explicitly
    # rather than let a high structural-confidence number imply the
    # system actually knows or believes the claim.
    known = kg.known_concepts()
    unfamiliar = [c for c in (candidate.triple.subject, candidate.triple.obj) if c not in known]
    if unfamiliar and candidate.source in ("seed_grammar", "seed_grammar_generic"):
        print()
        print(f"  Note: this only matched the sentence's SHAPE (subject can/will/etc. object).")
        print(f"  {', '.join(unfamiliar)} {'is' if len(unfamiliar) == 1 else 'are'} not "
              f"{'a concept' if len(unfamiliar) == 1 else 'concepts'} you've taught me anything else "
              f"about, so the {candidate.confidence:.2f} confidence")
        print(f"  reflects grammatical parsing certainty only -- not that I recognize or believe this claim.")

    # Cross-check against the knowledge graph too, since SAL and the
    # graph are separate components -- SAL might propose a triple the
    # graph has no independent evidence for at all, or vice versa.
    edge = kg.query(candidate.triple.subject, candidate.triple.relation, candidate.triple.obj)
    print()
    if edge is None:
        print("  (Knowledge graph has no separate evidence for this claim.)")
    else:
        print("  Knowledge graph independently says:")
        print("  " + edge.explain().replace("\n", "\n  "))


def handle_similar(rest: str) -> None:
    if "||" not in rest:
        print('  Usage: similar <sentence A> || <sentence B>')
        return
    a, b = [s.strip() for s in rest.split("||", 1)]
    result = sentence_similarity(a, b)
    print(f"  Method: {result.method}")
    print(f"  Detail: {result.detail}")
    print(f"  Overall similarity: {result.score:.3f}")


def handle_consistent(mem: MemoryStore, rest: str) -> None:
    if "||" not in rest:
        print("  Usage: consistent <sentence A> || <sentence B>")
        return
    left, right = [sentence.strip() for sentence in rest.split("||", 1)]
    composer = SemanticComposer()
    result = SemanticConsistency().check(
        composer.compose_text(left),
        composer.compose_text(right),
        graph=mem.graph,
        memory=mem,
    )
    print()
    print(result.explain())


def handle_dump(kg: KnowledgeGraph, sal: SAL) -> None:
    print("\n########## KNOWLEDGE GRAPH ##########")
    print(kg.dump())
    print("\n########## SAL PAIRWISE ALIGNMENTS ##########")
    print(sal.dump())
    print("\n########## LEARNED GRAMMAR ##########")
    print(sal.learned_grammar.dump())


def handle_grammar(sal: SAL) -> None:
    print(f"\nSeed grammar: {len(_PATTERN_TABLE)} hand-written patterns in parser.py "
          f"(fixed, never modified by teaching).")
    print("\nLearned grammar (discovered from your `equiv` examples):")
    print(sal.learned_grammar.dump())


def _ask_clarification(sg: StructuralGrammarLearner, needs_input: NeedsInput) -> bool:
    """The real 'ask when unsure' loop. Prints the trace so far and the
    question, reads an answer, and records it as real evidence -- exactly
    like a teach() call would, since the person is now vouching for it.
    Returns True if a retry is worth attempting."""
    print("\n  ".join([""] + needs_input.trace))
    print(f"\n  I'm not sure: {needs_input.question}")
    print("  Answer NOUN, VERB, or press enter to skip: ", end="")
    try:
        answer = input().strip().upper()
    except (EOFError, KeyboardInterrupt):
        print()
        return False
    if answer not in ("NOUN", "VERB"):
        print("  (skipped)")
        return False
    # Pull the specific word out of the reason string set by structure.py.
    import re
    m = re.search(r'"([^"]+)"', needs_input.reason)
    word = m.group(1) if m else None
    if not word:
        print("  (couldn't tell which word this was about -- skipped)")
        return False
    category = NOUN if answer == "NOUN" else VERB
    sg.categories.observe(word, category, f"(clarified by user: {word} is {category})")
    print(f'  Got it -- recorded "{word}" as {category}.')
    return True


def handle_teachg(sg: StructuralGrammarLearner, sentence: str) -> None:
    result = sg.teach(sentence)
    if result.needs_input:
        if _ask_clarification(sg, result.needs_input):
            result = sg.teach(sentence)
            if result.needs_input:
                print("  Still couldn't resolve it -- try rephrasing.")
                return
        else:
            return
    print("\n  ".join([""] + result.trace))


def handle_askg(sg: StructuralGrammarLearner, sentence: str) -> None:
    result = sg.interpret(sentence)
    if result.needs_input:
        if _ask_clarification(sg, result.needs_input):
            result = sg.interpret(sentence)
            if result.needs_input:
                print("  Still couldn't resolve it -- try rephrasing.")
                return
        else:
            return
    print("\n  ".join([""] + result.trace))
    print()
    if not result.triples:
        print("  No structural reading produced.")
        return
    for t in result.triples:
        print(f"  TRIPLE: {t.subject} -> {t.relation} -> {t.verb}" + (f" -> {t.obj}" if t.obj else ""))
    print(f"  Pattern status: {result.pattern_status or '(no matching pattern seen before -- category evidence only)'}")


def handle_categories(sg: StructuralGrammarLearner) -> None:
    print("\n########## WORD CATEGORY EVIDENCE ##########")
    print(sg.categories.dump())
    print("\n########## GRAMMAR PATTERNS ##########")
    print(sg.patterns.dump())


def handle_learn(mem: MemoryStore, lex: Lexicon, kg: KnowledgeGraph, sg: StructuralGrammarLearner, sentence: str) -> None:
    mem.teach(sentence)   # orchestrates kg.teach() + lex.teach() internally -- do not call them again here
    lex.sync_inferred(kg)
    print(f'  Taught: "{sentence}"')
    triple = parse(sentence)
    if triple:
        print(f"  (seed grammar): {triple}")
    # Read-only re-interpretation just for display -- interpret() never
    # writes evidence, so this can't double-count what mem.teach() above
    # already recorded via its own internal sg.teach() call.
    struct_result = sg.interpret(sentence)
    if struct_result.needs_input:
        print(f"  (structural grammar could not parse this on its own: {struct_result.needs_input.question})")
    elif struct_result.triples:
        for t in struct_result.triples:
            print(f"  (structural grammar): {t.subject} -> {t.relation} -> {t.verb}"
                  + (f" -> {t.obj}" if t.obj else ""))
    print("  Use `concept <word>` or `memory <word>` to see what this contributed.")


def handle_concept(lex: Lexicon, sg: StructuralGrammarLearner, word: str) -> None:
    from eru.language.concepts import normalize_phrase
    symbol = normalize_phrase(word.strip()) or word.strip().upper()
    senses = lex.senses_of(symbol)
    if not senses:
        print(f'  No concept "{symbol}" has been taught yet.')
        return
    if len(senses) > 1:
        print(f"  NOTE: {len(senses)} distinct senses detected for this word "
              f"(conflicting evidence was never merged into one contradicted concept).")
    for concept in senses:
        print()
        print(concept.explain(sg.categories))


def handle_hypothesize(mem: MemoryStore, lex: Lexicon, word: str) -> None:
    word = word.strip()
    result = lex.hypothesize_full(word)
    mem.hypothesize(word)   # also record in memory, so `memory <word>` shows this afterward
    print()
    if result["affix"]:
        position, affix, base = result["affix"]
        print(f'  Decomposition: "{word}" looks like {base} + "{affix}" ({position})')
    if result["compound"]:
        modifier, head, head_symbol = result["compound"]
        print(f'  Compound: "{word}" looks like {modifier} + {head} -- possibly IS_A {head_symbol}')
    if not result["correlations"] and not result["compound"]:
        print(f'  No hypothesis for "{word}" -- either it has no notable shape/affix features, or '
              f"nothing has ever correlated with them. This is the correct, honest answer "
              f"when there's nothing to go on -- not a guess.")
        return
    if result["correlations"]:
        print(f'  HYPOTHESIZED (not asserted) semantic correlations for "{word}":')
        for h in result["correlations"]:
            print("    " + h.explain().replace("\n", "\n    "))


def handle_correct(lex: Lexicon, rest: str) -> None:
    # Syntax: correct <word> is not <relation> <target>
    parts = rest.split()
    try:
        not_idx = [i for i, p in enumerate(parts) if p.lower() == "not"][0]
    except IndexError:
        print('  Usage: correct <word> is not <RELATION> <TARGET>   e.g. correct Toy-9000 is not IS_A DEVICE')
        return
    word = " ".join(parts[:not_idx - 1]) if parts[not_idx - 1].lower() == "is" else " ".join(parts[:not_idx])
    remainder = parts[not_idx + 1:]
    if len(remainder) < 2:
        print('  Usage: correct <word> is not <RELATION> <TARGET>   e.g. correct Toy-9000 is not IS_A DEVICE')
        return
    relation, target = remainder[0].upper(), remainder[1].upper()
    touched = lex.correct_hypothesis(word, relation, target)
    if not touched:
        print(f"  Nothing to correct -- no standing hypothesis claimed {word} is {relation} {target}.")
        return
    print(f"  Corrected {len(touched)} correlation(s):")
    for c in touched:
        print("    " + c.explain().replace("\n", "\n    "))


def handle_affixes(affixes: AffixLearner) -> None:
    print("\n########## AFFIX PATTERNS (discovered from evidence, no hardcoded list) ##########")
    print(affixes.dump())


def handle_morphology(morph: MorphologyLearner) -> None:
    print("\n########## MORPHOLOGICAL PATTERNS (discovered from evidence) ##########")
    print(morph.dump())


def handle_confidence(sg: StructuralGrammarLearner, lex: Lexicon, kg: KnowledgeGraph, sentence: str) -> None:
    report = explain_confidence(sentence, sg, lex, kg)
    print()
    print(report.explain())


def handle_memory(mem: MemoryStore, word: str) -> None:
    word = word.strip()
    if not word:
        print(mem.dump_full())
        return
    from eru.language.concepts import normalize_phrase
    symbol = normalize_phrase(word) or word.upper()
    records = mem.get(symbol)
    if not records:
        print(f'  No memory of "{symbol}".')
        return
    direct = [r for r in records if r.status == "DIRECT"]
    inferred = [r for r in records if r.status == "INFERRED"]
    uncertain = [r for r in records if r.status in ("HYPOTHESIS", "PROVISIONAL")]
    other = [r for r in records if r not in direct + inferred + uncertain]
    print(f"\n{symbol}")
    if direct:
        print("Known (DIRECT):")
        for r in direct:
            print(f"  {r.relation} -> {r.obj}")
    if inferred:
        print("Inferred:")
        for r in inferred:
            print(f"  {r.relation} -> {r.obj}  (because: "
                  + "; ".join(f"{p[0]} {p[1]} {p[2]}" for p in r.provenance.premises) + ")")
    if uncertain:
        print("Uncertain:")
        for r in uncertain:
            print(f"  {r.relation} -> {r.obj}  [{r.status}, confidence {r.confidence:.2f}]")
    if other:
        print("Other:")
        for r in other:
            print(f"  {r.relation} -> {r.obj}  [{r.status}]")


def handle_why(mem: MemoryStore, rest: str) -> None:
    parts = rest.split()
    if len(parts) < 3:
        print("  Usage: why <SUBJECT> <RELATION> <OBJECT>   e.g. why DOG CAN BREATHE")
        return
    print()
    print(mem.explain(parts[0], parts[1], parts[2]))


def handle_history(mem: MemoryStore, word: str) -> None:
    from eru.language.concepts import normalize_phrase
    symbol = normalize_phrase(word.strip()) or word.strip().upper()
    records = mem.get(symbol)
    if not records:
        print(f'  No memory of "{symbol}".')
        return
    print()
    for r in records:
        print(f"{r.subject} -> {r.relation} -> {r.obj}  (currently {r.status})")
        if not r.history:
            print("    (no status changes -- has always been this)")
        for h in r.history:
            print(f"    [tick {h.tick}] was {h.status}" + (f" -- {h.note}" if h.note else ""))
        print()


def handle_conflicts(mem: MemoryStore, word: str) -> None:
    groups = mem.conflicts(word.strip() or None)
    if not groups:
        print("  No conflicting claims found.")
        return
    print()
    for group in groups:
        print(f"CONFLICT: {group[0].subject} -> {group[0].relation} -> ?")
        for r in group:
            print(f"    {r.obj}  [{r.status}, confidence {r.confidence:.2f}]")
        print()


def handle_retract(mem: MemoryStore, rest: str) -> None:
    parts = rest.split()
    if len(parts) < 3:
        print("  Usage: retract <SUBJECT> <RELATION> <OBJECT>   e.g. retract DOG CAN BARK")
        return
    rec = mem.retract(parts[0], parts[1], parts[2], note="retracted via REPL")
    if rec is None:
        print("  No such memory to retract.")
        return
    print(f"  Retracted: {rec.subject} -> {rec.relation} -> {rec.obj}")


def handle_save(mem: MemoryStore, path: str) -> None:
    path = path.strip() or "memory.json"
    mem.save(path)
    print(f"  Saved {len(mem._log)} log entries to {path}")


def handle_base(dev: DeveloperInterface, term: str) -> None:
    """Inspect native dataset concepts and their directly attached CBits."""
    needle = term.strip().casefold()
    if not needle:
        print("  Usage: base <word>")
        return
    core = dev.workspace.reasoner.core
    concepts = [
        concept for concept in core.concepts()
        if concept.label and needle in concept.label.casefold()
    ]
    if not concepts:
        print(f'  No base-dataset concepts matched "{term.strip()}".')
        return
    concepts.sort(key=lambda concept: (
        0 if concept.label.casefold().split(" [", 1)[0] == needle else 1,
        0 if concept.label.casefold().startswith(f"{needle} [") else 1,
        concept.label.casefold(),
    ))
    print(f'  {len(concepts)} matching concept(s); showing up to 12:')
    selected = concepts[:12]
    all_cbits = core.cbits()
    for concept in selected:
        print(f"\n  {concept.label}  [{concept.id}]")
        if concept.description:
            print(f"    {concept.description}")
        related = tuple(
            cbit for cbit in all_cbits
            if any(str(arg.referent) == str(concept.id)
                   for arg in cbit.proposition.arguments)
        )
        for cbit in related[:8]:
            parts = []
            for argument in cbit.proposition.arguments:
                referent = core.resolve_referent(argument.referent)
                label = getattr(referent, "label", None) or str(argument.referent)
                parts.append(f"{argument.role}={label}")
            p = cbit.proposition
            qualifiers = [p.scope.value, p.quantification.value]
            if p.context:
                qualifiers.append(f"context={p.context}")
            print(f"    {p.predicate} ({', '.join(parts)}) [{', '.join(qualifiers)}]")
        if len(related) > 8:
            print(f"    ... and {len(related) - 8} more related CBit(s)")


def handle_observe_cbit(dev: DeveloperInterface, text: str) -> None:
    value = parse_cbit_tuple(text)
    observation = dev.observe(value)
    print(f"  Observed {text.strip()} [assessment: UNKNOWN; evidence: 0]")
    print("  Eru's current structural understanding:")
    print(f"    {observation.understanding.explain()}")
    print(f"  Proposition ID: {observation.cbit.id}")


def handle_assert_cbit(dev: DeveloperInterface, text: str) -> None:
    value = parse_cbit_tuple(text)
    cbit, evidence = dev.assert_cbit(
        value,
        source="interactive:user-reported",
        confidence=1.0,
    )
    print(f"  Recorded user-reported support for {text.strip()}.")
    print("  This is evidence from the speaker, not independent verification.")
    print(f"  Evidence ID: {evidence.id}")
    print(f"  Proposition ID: {cbit.id}")


def handle_ask_cbit(dev: DeveloperInterface, text: str) -> None:
    value = parse_cbit_tuple(text)
    matches = find_matching_cbits(dev, value)
    if not matches:
        print("  UNKNOWN: no exact matching CBIT is stored; this is not evidence of falsehood.")
        return
    for record in matches:
        print(f"  {text.strip()} [{record.assessment.value}]")
        if not record.evidence:
            print("    No direct evidence is attached.")
        for evidence in record.evidence:
            print(
                f"    Evidence: {evidence.stance.value} from {evidence.source} "
                f"(confidence {evidence.confidence:.2f})"
            )
        if record.assessment.value == "INFERRED":
            explanation = dev.explain(record.proposition.id)
            for step in explanation.steps:
                print(f"    {step}")
            for uncertainty in explanation.uncertainty:
                print(f"    Uncertainty: {uncertainty}")
        print(f"    Proposition ID: {record.proposition.id}")


def handle_infer_cbit(dev: DeveloperInterface, relation: str) -> None:
    if relation.strip().casefold() != "before":
        print("  Usage: infercbit before")
        return
    rule = temporal_before_transitivity_rule()
    dev.register_rule(rule)
    result = dev.infer(rule_names=(rule.name,))
    print(
        f"  Temporal reasoning: {len(result.inferences)} new inference(s); "
        f"converged={result.converged}."
    )
    if result.stopped_reason:
        print(f"  Stopped because: {result.stopped_reason}")
    for inference in result.inferences:
        proposition = inference.conclusion
        core = dev.workspace.reasoner.core
        subject = core.resolve_referent(proposition.subject)
        obj = core.resolve_referent(proposition.object)
        subject_label = getattr(subject, "label", None) or str(proposition.subject)
        object_label = getattr(obj, "label", None) or str(proposition.object)
        suffix = "" if proposition.context is None else f" [context={proposition.context}]"
        print(
            f"    ({subject_label} BEFORE {object_label}){suffix} "
            f"[INFERRED; rule={inference.derivation.rule}]"
        )


def handle_causal_lookup(dev: DeveloperInterface, text: str, *, direction: str) -> None:
    context, concept = parse_contextual_label(text)
    records = find_explicit_causal_links(
        dev,
        concept,
        direction=direction,
        context=context,
    )
    if not records:
        print(
            "  UNKNOWN: no explicitly supported CAUSES link found for this "
            "concept and context; this does not show that no cause or effect exists."
        )
        return

    core = dev.workspace.reasoner.core
    title = "causes of" if direction == "causes" else "effects of"
    context_note = "" if context is None else f" [context={context}]"
    print(f"  Explicitly supported {title} {concept}{context_note}:")
    for record in records:
        proposition = record.proposition
        subject_ref = proposition.subject
        object_ref = proposition.object
        subject = core.resolve_referent(subject_ref)
        obj = core.resolve_referent(object_ref)
        subject_label = getattr(subject, "label", None) or str(subject_ref)
        object_label = getattr(obj, "label", None) or str(object_ref)
        qualifier = (
            "" if proposition.context is None
            else f" [context={proposition.context}]"
        )
        print(
            f"    ({subject_label} CAUSES {object_label}) "
            f"[{record.assessment.value}]{qualifier}"
        )
        for evidence in record.evidence:
            print(
                f"      Evidence: {evidence.stance.value} from {evidence.source} "
                f"(confidence {evidence.confidence:.2f})"
            )


def handle_register_abduction_rule(dev: DeveloperInterface, text: str) -> None:
    rule = parse_abduction_rule(dev, text)
    dev.register_rule(rule)
    print(f"  Registered defeasible explanation rule: {rule.describe()}")


def handle_abduce_cbit(dev: DeveloperInterface, text: str) -> None:
    candidates = abduce_for_cbit(dev, text)
    if not candidates:
        print(
            "  No candidate explanation generated: no registered rule matched "
            "with a missing condition."
        )
        return
    for proposition_id, candidate in candidates:
        status = candidate.hypothesis.status.value
        print(
            f"  Candidate explanation for {proposition_id} "
            f"[{status}; rule={candidate.rule_name}]:"
        )
        for condition in candidate.conditions:
            marker = "missing" if condition in candidate.missing_conditions else "already supported"
            print(f"    {condition} [{marker}]")
        print(
            "    This is a hypothesis only; no condition or new proposition "
            f"was asserted. Hypothesis ID: {candidate.hypothesis.id}"
        )


def handle_induce_cbits(dev: DeveloperInterface, predicate: str) -> None:
    requested_predicate = predicate.strip() or None
    candidates = dev.induce_patterns(predicate=requested_predicate)
    if not candidates:
        suffix = "" if requested_predicate is None else f" for predicate {requested_predicate}"
        print(f"  No recurring supported CBit patterns found{suffix}.")
        return
    print(
        f"  Found {len(candidates)} recurring pattern candidate(s). "
        "Each is a hypothesis, not a universal rule or fact."
    )
    for candidate in candidates:
        context = (
            "" if candidate.hypothesis.context is None
            else f" [context={candidate.hypothesis.context}]"
        )
        print(
            f"    {candidate.pattern}{context} "
            f"[{candidate.hypothesis.status.value}; {candidate.example_count} examples; "
            f"varying role={candidate.varying_role}]"
        )
        print(f"      Example proposition IDs: {', '.join(candidate.example_ids)}")
        print(f"      Hypothesis ID: {candidate.hypothesis.id}")


def handle_register_action(dev: DeveloperInterface, text: str) -> None:
    action = parse_action_schema(text)
    dev.register_action(action)
    print(
        f"  Registered hypothetical action {action.name!r} with "
        f"{len(action.preconditions)} precondition(s) and "
        f"{len(action.effects)} add effect(s) at cost {action.cost:g}."
    )


def handle_plan(dev: DeveloperInterface, text: str) -> None:
    max_cost = None
    max_plans = 1
    max_depth = 8
    max_states = 2_000
    parts = text.strip().split()
    goal_start = 0
    while goal_start < len(parts):
        option = parts[goal_start]
        if option.casefold().startswith("max-cost="):
            try:
                max_cost = float(option.split("=", 1)[1])
            except ValueError as error:
                raise ValueError(
                    "maximum plan cost must be finite and non-negative"
                ) from error
        elif option.casefold().startswith("max-plans="):
            try:
                max_plans = int(option.split("=", 1)[1])
            except ValueError as error:
                raise ValueError(
                    "maximum plan count must be a positive integer"
                ) from error
            if max_plans < 1:
                raise ValueError("maximum plan count must be at least one")
        elif option.casefold().startswith("max-depth="):
            try:
                max_depth = int(option.split("=", 1)[1])
            except ValueError as error:
                raise ValueError("maximum plan depth must be a non-negative integer") from error
            if max_depth < 0:
                raise ValueError("maximum plan depth must be non-negative")
        elif option.casefold().startswith("max-states="):
            try:
                max_states = int(option.split("=", 1)[1])
            except ValueError as error:
                raise ValueError("maximum searched states must be a positive integer") from error
            if max_states < 1:
                raise ValueError("maximum searched states must be at least one")
        else:
            break
        goal_start += 1
    text = " ".join(parts[goal_start:])
    if not text:
        raise ValueError("planning options must be followed by a grounded goal CBit")
    goals, context = parse_goals(text)
    result = (
        dev.plan(
            goals[0],
            context=context,
            max_depth=max_depth,
            max_states=max_states,
            max_cost=max_cost,
            max_plans=max_plans,
        )
        if len(goals) == 1
        else dev.plan_all(
            goals,
            context=context,
            max_depth=max_depth,
            max_states=max_states,
            max_cost=max_cost,
            max_plans=max_plans,
        )
    )
    context_text = "" if context is None else f" [context={context}]"
    budget_text = "" if max_cost is None else f" [max-cost={max_cost:g}]"
    limit_text = f" [max-depth={max_depth}; max-states={max_states}]"
    print(
        f"  Plan search for {result.goal}{context_text}{budget_text}{limit_text}: "
        f"{result.explored_states} state(s) explored."
    )
    if not result.found:
        print(
            f"  No plan found within the search bounds "
            f"(reason={result.stop_reason}). No facts were changed."
        )
        return
    if not result.steps:
        print("  Goal already matches supported starting knowledge.")
        return
    if result.total_cost is None:
        raise RuntimeError("successful plan is missing its total cost")
    print("  Proposal only; no action was executed and no effect asserted:")
    if result.stop_reason is not None:
        print(
            "  Search stopped at the configured bound "
            f"(reason={result.stop_reason}); showing plans found so far."
        )
    options = (
        (result.steps, result.total_cost),
        *((option.steps, option.total_cost) for option in result.alternatives),
    )
    for option_index, (steps, cost) in enumerate(options, 1):
        if option_index == 1:
            print(f"    Plan 1 (total cost {cost:g}):")
        else:
            print(f"    Alternative {option_index} (total cost {cost:g}):")
        for index, step in enumerate(steps, 1):
            bindings = ", ".join(f"?{name}={value}" for name, value in step.bindings)
            detail = f" [{bindings}]" if bindings else ""
            print(f"      {index}. {step.action}{detail} [cost={step.cost:g}]")
            for effect in step.effects:
                print(f"         would add {effect}")
            for effect in step.deleted_effects:
                print(f"         would remove {effect}")


def handle_cbit_message(runtime: EruditeRuntime, envelope: str):
    """Send one explicit CBit message envelope through the integrated runtime."""
    if not isinstance(envelope, str) or not envelope.strip():
        print("  Usage: message <ACT: CBit message>")
        return None
    try:
        result = runtime.handle(envelope.strip())
    except (KeyError, TypeError, ValueError, RuntimeError) as error:
        print(f"  CBit message refused: {error}")
        return None

    cognitive = result.cognitive_result
    if cognitive is not None:
        if cognitive.outgoing is not None:
            print("  " + format_message(cognitive.outgoing))
        if cognitive.english_readback:
            print("  English readback: " + cognitive.english_readback)
        if cognitive.reasoning_cycle is not None:
            print("  Pre-output review: " + cognitive.reasoning_cycle.final_status)
        for step in cognitive.trace:
            print(f"    {step.operation}: {step.status} — {step.basis}")
        return result

    turn = result.conversation_turn
    if turn is not None:
        if turn.outgoing is not None:
            print("  " + format_message(turn.outgoing))
        if turn.english:
            print("  English readback: " + turn.english)
        if turn.reasoning:
            print("  Deliberation trace: " + turn.reasoning)
        if turn.reasoning_cycle is not None:
            print("  Pre-output review: " + turn.reasoning_cycle.final_status)
        return result

    if result.learning_answer is not None:
        print(
            "  Learning answer: "
            + result.learning_answer.resolution.status.value
        )
        return result

    print("  The integrated runtime returned no response payload.")
    return result


def handle_cbit_request(runtime: EruditeRuntime, cbit_request: str):
    """Send one explicit CBit REQUEST tuple through the integrated runtime."""
    if not isinstance(cbit_request, str) or not cbit_request.strip():
        print("  Usage: request (SUBJECT PREDICATE OBJECT)")
        return None
    return handle_cbit_message(runtime, f"REQUEST: {cbit_request.strip()}")


def handle_cbit_reference(runtime: EruditeRuntime, kind: str, identifier: str) -> None:
    """Print the reversible CBit-safe reference for an existing object ID."""
    value = identifier.strip()
    if not value:
        print(f"  Usage: {kind.lower()}ref <id>")
        return
    if kind == "GOAL":
        reference = runtime.cognitive.reasoning_goal_reference(value)
    elif kind == "TASK":
        reference = runtime.cognitive.reasoning_task_reference(value)
    else:
        raise ValueError("unsupported CBit reference kind")
    print(f"  {reference}")


def handle_reasoning_task(dev: DeveloperInterface, text: str) -> None:
    raw_goal, separator, objective = text.partition("||")
    goal_id = raw_goal.strip()
    if not goal_id:
        raise ValueError("Usage: reason <proposition-id> [|| objective]")
    proposition = dev.inspect(goal_id).proposition
    objective = objective.strip() if separator else ""
    if not objective:
        objective = f"Assess goal proposition {goal_id}."
    report = dev.run_reasoning_task(
        objective,
        (goal_id,),
        proposition.context,
    )
    print(f"  Reasoning task: {report.task_id}")
    print(f"  Status: {report.status.value} (stop: {report.stop_reason.value})")
    for step in report.steps:
        marker = "progress" if step.made_progress else "no progress"
        print(f"  {step.operation}: {step.summary} [{marker}]")
    for goal in report.goals:
        print(f"  Goal {goal.proposition_id}: {goal.assessment.value}")
    for result in report.query_results:
        print(f"  Query {result.pattern} ({'resolved' if result.resolved else 'unresolved'}):")
        for match in result.matches:
            print(f"    {match.claim} [{match.assessment.value}]")
            for profile in match.source_profiles:
                print(
                    f"      source {profile.source}: "
                    f"{', '.join(profile.stances)}; "
                    f"confidence {', '.join(str(value) for value in profile.confidence_values)}"
                )
                if profile.reliability_review_count:
                    print(
                        f"      reviewed source history: mean reward "
                        f"{profile.reliability_mean_reward:.3f} over "
                        f"{profile.reliability_review_count} review(s) "
                        f"({profile.reliability_scope} scope; records: "
                        f"{', '.join(profile.reliability_review_ids)})"
                    )
            if match.source_profiles:
                print(f"      {match.source_reliability_note}")
            for step in match.explanation:
                print(f"      because {step}")
        if not result.matches and result.next_question:
            print(f"    Missing information: {result.next_question}")
    for gap in report.information_gaps:
        print(f"  Missing information: {gap.next_question}")
        for profile in gap.source_profiles:
            print(
                f"    Source {profile.source}: {', '.join(profile.stances)}; "
                f"origins: {', '.join(profile.origins) or 'unspecified'}"
            )
            if profile.reliability_review_count:
                print(
                    f"      reviewed source history: mean reward "
                    f"{profile.reliability_mean_reward:.3f} over "
                    f"{profile.reliability_review_count} review(s) "
                    f"({profile.reliability_scope} scope; records: "
                    f"{', '.join(profile.reliability_review_ids)})"
                )
        print(f"    {gap.source_reliability_note}")


def handle_task_list(dev: DeveloperInterface) -> None:
    tasks = dev.reasoning_tasks()
    if not tasks:
        print("  No saved reasoning tasks.")
        return
    for task_id, summary in tasks:
        print(f"  {task_id}: {summary['run_count']} run(s)")


def handle_task_history(dev: DeveloperInterface, task_id: str) -> None:
    task_id = task_id.strip()
    record = dev.reasoning_task(task_id)
    task = record["task"]
    print(f"  Task: {task_id}")
    print(f"  Objective: {task['objective']}")
    print(f"  Goals: {', '.join(task['goal_ids'])}")
    for index, run in enumerate(record["runs"], start=1):
        unresolved = ", ".join(run["unresolved_goal_ids"]) or "none"
        print(
            f"  Run {index}: {run['status']} "
            f"(stop: {run['stop_reason']}; unresolved: {unresolved})"
        )
        for step in run["steps"]:
            marker = "progress" if step["made_progress"] else "no progress"
            print(f"    {step['operation']}: {step['summary']} [{marker}]")


def handle_resume_task(dev: DeveloperInterface, task_id: str) -> None:
    report = dev.resume_reasoning_task(task_id.strip())
    print(f"  Resumed reasoning task: {report.task_id}")
    print(f"  Status: {report.status.value} (stop: {report.stop_reason.value})")
    for step in report.steps:
        marker = "progress" if step.made_progress else "no progress"
        print(f"  {step.operation}: {step.summary} [{marker}]")


def handle_resume_task_by_objective(
    dev: DeveloperInterface,
    objective: str,
) -> None:
    report = dev.resume_reasoning_task_by_objective(objective)
    print(f"  Resumed reasoning task: {report.task_id}")
    print(f"  Status: {report.status.value} (stop: {report.stop_reason.value})")
    for step in report.steps:
        marker = "progress" if step.made_progress else "no progress"
        print(f"  {step.operation}: {step.summary} [{marker}]")
    for gap in report.information_gaps:
        print(f"  Missing information: {gap.next_question}")


def handle_reasoning_question(dev: DeveloperInterface, question: str) -> None:
    report = dev.run_reasoning_question(question.strip())
    print(f"  Reasoning task: {report.task_id}")
    print(f"  Status: {report.status.value} (stop: {report.stop_reason.value})")
    for goal in report.goals:
        print(f"  Goal {goal.proposition_id}: {goal.assessment.value}")
    for step in report.steps:
        marker = "progress" if step.made_progress else "no progress"
        print(f"  {step.operation}: {step.summary} [{marker}]")
    for gap in report.information_gaps:
        print(f"  Missing information: {gap.next_question}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run Eru's CBit-first interactive shell.")
    parser.add_argument(
        "--legacy-language",
        action="store_true",
        help="enable the separate legacy English-oriented prototype commands",
    )
    args = parser.parse_args([] if argv is None else argv)
    legacy_language = args.legacy_language

    if legacy_language:
        kg = KnowledgeGraph()
        sal = SAL()
        sg = StructuralGrammarLearner(learned_grammar=sal.learned_grammar)
        morph = MorphologyLearner()
        comp = CompositionLearner()
        affixes = AffixLearner()
        lex = Lexicon(morphology=morph, composition=comp, affixes=affixes)
        mem = MemoryStore(kg, lex, sg)
        context = WorkingContext()
        extractor = PassageExtractor()
        inference = OneHopInference()
        answers = AnswerLayer(inference)
    else:
        kg = sal = sg = morph = comp = affixes = lex = mem = None
        context = extractor = inference = answers = None
    dev = DeveloperInterface()
    workspace_path = Path(
        os.environ.get("ERU_CBIT_WORKSPACE", "cbit_workspace.json")
    ).expanduser()
    restored_workspace = False
    if workspace_path.is_file():
        try:
            dev = DeveloperInterface.load(str(workspace_path))
            restored_workspace = True
            print(f"Restored canonical CBIT workspace from {workspace_path}.")
        except (OSError, TypeError, ValueError) as error:
            print(f"Could not restore CBIT workspace: {error}")
    if not restored_workspace and _NATIVE_DATASET.is_file():
        print(f"Loading native CBit knowledge base from {_NATIVE_DATASET} ...")
        try:
            counts = dev.load_native_knowledge(str(_NATIVE_DATASET))
            print(
                "Loaded base dataset: "
                f"{counts.get('concepts', 0):,} concepts, "
                f"{counts.get('cbits', 0):,} CBits."
            )
        except (OSError, TypeError, ValueError) as error:
            print(f"Could not load native CBit knowledge base: {error}")
    elif not restored_workspace:
        print(f"Native CBit dataset not found at {_NATIVE_DATASET}.")

    def save_workspace() -> None:
        workspace_path.parent.mkdir(parents=True, exist_ok=True)
        dev.save(str(workspace_path))

    dev.set_checkpoint_callback(save_workspace)
    runtime = EruditeRuntime(
        dev,
        workspace_path.with_suffix(".runtime.sqlite"),
        session_id="interactive-shell",
        load_human_knowledge_catalog=True,
    )
    print(
        "CBit-only interactive runtime."
        if not legacy_language
        else "CBit runtime with legacy English tools explicitly enabled."
    )
    if runtime.human_knowledge_report is not None:
        report = runtime.human_knowledge_report
        print(
            f"  Human knowledge: {report.total_entries} CBit claims; "
            f"{report.new_evidence} new evidence records; "
            f"{report.reused_evidence} reused."
        )
        print(
            "  Domains: "
            + ", ".join(f"{domain}={count}" for domain, count in report.domain_counts)
        )
    if runtime.human_knowledge_audit is not None:
        audit = runtime.human_knowledge_audit
        print(
            f"  Source reliability: {audit.assessed_publication_count}/"
            f"{audit.publication_count} publications reviewed; "
            f"{len(audit.unassessed_publications)} unassessed."
        )
        print(
            f"  Structural review: {len(audit.findings)} flags; "
            f"{len(audit.catalog_errors)} catalog errors."
        )
    print("Type `help` for commands, `quit` to leave.\n")

    while True:
        try:
            line = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue

        if " " in line:
            cmd, rest = line.split(" ", 1)
        else:
            cmd, rest = line, ""
        cmd = cmd.lower()

        if not legacy_language and cmd in LEGACY_LANGUAGE_COMMANDS:
            print(
                f"  `{cmd}` belongs to the separate legacy English interface. "
                "It is disabled in CBit-only mode; restart with --legacy-language "
                "to enable it."
            )
            continue

        if cmd in ("quit", "exit"):
            try:
                save_workspace()
                print(f"  Saved canonical CBIT workspace to {workspace_path}.")
            except OSError as error:
                print(f"  Could not save CBIT workspace: {error}")
            break
        elif cmd == "message":
            handle_cbit_message(runtime, rest)
        elif cmd == "request":
            handle_cbit_request(runtime, rest)
        elif cmd == "goalref":
            try:
                handle_cbit_reference(runtime, "GOAL", rest)
            except (TypeError, ValueError) as error:
                print(f"  {error}")
        elif cmd == "taskref":
            try:
                handle_cbit_reference(runtime, "TASK", rest)
            except (TypeError, ValueError) as error:
                print(f"  {error}")
        elif cmd == "help":
            print(HELP_TEXT if legacy_language else CBIT_HELP_TEXT)
        elif cmd == "teach":
            handle_teach(kg, rest)
        elif cmd == "equiv":
            handle_equiv(sal, rest)
        elif cmd == "ask":
            handle_ask(kg, sal, rest)
        elif cmd == "similar":
            handle_similar(rest)
        elif cmd == "consistent":
            handle_consistent(mem, rest)
        elif cmd == "dump":
            handle_dump(kg, sal)
        elif cmd == "grammar":
            handle_grammar(sal)
        elif cmd == "teachg":
            handle_teachg(sg, rest)
        elif cmd == "askg":
            handle_askg(sg, rest)
        elif cmd == "categories":
            handle_categories(sg)
        elif cmd == "learn":
            handle_learn(mem, lex, kg, sg, rest)
        elif cmd == "concept":
            handle_concept(lex, sg, rest)
        elif cmd == "base":
            handle_base(dev, rest)
        elif cmd == "observecbit":
            try:
                handle_observe_cbit(dev, rest)
            except ValueError as error:
                print(f"  {error}")
        elif cmd == "assertcbit":
            try:
                handle_assert_cbit(dev, rest)
            except ValueError as error:
                print(f"  {error}")
        elif cmd == "askcbit":
            try:
                handle_ask_cbit(dev, rest)
            except ValueError as error:
                print(f"  {error}")
        elif cmd == "infercbit":
            handle_infer_cbit(dev, rest)
        elif cmd == "causes":
            try:
                handle_causal_lookup(dev, rest, direction="causes")
            except ValueError as error:
                print(f"  {error}")
        elif cmd == "effects":
            try:
                handle_causal_lookup(dev, rest, direction="effects")
            except ValueError as error:
                print(f"  {error}")
        elif cmd == "causalrule":
            try:
                handle_register_abduction_rule(dev, rest)
            except (KeyError, ValueError) as error:
                print(f"  {error}")
        elif cmd == "abducecbit":
            try:
                handle_abduce_cbit(dev, rest)
            except (KeyError, ValueError) as error:
                print(f"  {error}")
        elif cmd == "induce":
            try:
                handle_induce_cbits(dev, rest)
            except ValueError as error:
                print(f"  {error}")
        elif cmd == "action":
            try:
                handle_register_action(dev, rest)
            except ValueError as error:
                print(f"  {error}")
        elif cmd == "plan":
            try:
                handle_plan(dev, rest)
            except ValueError as error:
                print(f"  {error}")
        elif cmd == "cbitwhy":
            try:
                explanation = dev.explain(rest.strip())
                print(explanation.explanation)
            except (KeyError, ValueError) as error:
                print(f"  {error}")
        elif cmd == "reason":
            if not legacy_language and "||" in rest:
                print(
                    "  English objective text is disabled in CBit-only mode. "
                    "Use goalref and REQUEST_REASONING_TASK instead."
                )
                continue
            try:
                handle_reasoning_task(dev, rest)
            except (KeyError, TypeError, ValueError) as error:
                print(f"  {error}")
        elif cmd == "reasonq":
            try:
                handle_reasoning_question(dev, rest)
            except (KeyError, TypeError, ValueError) as error:
                print(f"  {error}")
        elif cmd == "tasklist":
            handle_task_list(dev)
        elif cmd == "taskhistory":
            try:
                handle_task_history(dev, rest)
            except (KeyError, TypeError, ValueError) as error:
                print(f"  {error}")
        elif cmd == "resume":
            try:
                handle_resume_task(dev, rest)
            except (KeyError, TypeError, ValueError) as error:
                print(f"  {error}")
        elif cmd == "resumeq":
            try:
                handle_resume_task_by_objective(dev, rest)
            except (KeyError, TypeError, ValueError) as error:
                print(f"  {error}")
        elif cmd == "cbitsave":
            path = rest.strip() or "cbit_workspace.json"
            try:
                dev.save(path)
                print(f"  Saved canonical CBIT workspace to {path}.")
            except OSError as error:
                print(f"  Could not save CBIT workspace: {error}")
        elif cmd == "cbitload":
            path = rest.strip() or "cbit_workspace.json"
            try:
                loaded = DeveloperInterface.load(path)
                new_workspace_path = Path(path).expanduser()
                replacement_runtime = EruditeRuntime(
                    loaded,
                    new_workspace_path.with_suffix(".runtime.sqlite"),
                    session_id="interactive-shell",
                    load_human_knowledge_catalog=True,
                )
                runtime.close()
                runtime = replacement_runtime
                dev = loaded
                workspace_path = new_workspace_path
                dev.set_checkpoint_callback(save_workspace)
                print(f"  Replaced canonical CBIT workspace from {path}.")
            except (OSError, TypeError, ValueError) as error:
                print(f"  Could not load CBIT workspace: {error}")
        elif cmd == "morphology":
            handle_morphology(morph)
        elif cmd == "confidence":
            handle_confidence(sg, lex, kg, rest)
        elif cmd == "hypothesize":
            handle_hypothesize(mem, lex, rest)
        elif cmd == "affixes":
            handle_affixes(affixes)
        elif cmd == "correct":
            handle_correct(lex, rest)
        elif cmd == "memory":
            handle_memory(mem, rest)
        elif cmd == "why":
            handle_why(mem, rest)
        elif cmd == "history":
            handle_history(mem, rest)
        elif cmd == "conflicts":
            handle_conflicts(mem, rest)
        elif cmd == "retract":
            handle_retract(mem, rest)
        elif cmd == "save":
            handle_save(mem, rest)
        elif cmd == "load":
            path = rest.strip() or "memory.json"
            try:
                kg = KnowledgeGraph()
                sal = SAL()
                sg = StructuralGrammarLearner(learned_grammar=sal.learned_grammar)
                morph = MorphologyLearner()
                comp = CompositionLearner()
                affixes = AffixLearner()
                lex = Lexicon(morphology=morph, composition=comp, affixes=affixes)
                mem = MemoryStore.load(path, kg, lex, sg)
                print(f"  Loaded {len(mem._log)} log entries from {path} -- replayed to reconstruct state.")
            except FileNotFoundError:
                print(f"  No file found at {path}.")
            except ValueError as e:
                print(f"  {e}")
        elif cmd == "discourse":
            if rest.strip().lower() == "reset":
                context.reset()
                print("  Working discourse context reset.")
            elif rest.strip():
                for meaning in context.process(rest):
                    print(meaning.explain())
            else:
                print("  Usage: discourse <sentence 1. sentence 2.>")
        elif cmd == "extract":
            if rest.strip():
                print(extractor.extract(rest).explain())
            else:
                print("  Usage: extract <sentence 1. sentence 2.>")
        elif cmd == "retrieve":
            if rest.strip():
                print(context.explain_relevance(entity=rest.strip().upper()))
            else:
                print("  Usage: retrieve <ENTITY>")
        elif cmd == "infer":
            parts = rest.upper().split()
            if len(parts) == 3:
                query = InformationNeed(parts[0], parts[1], parts[2])
                print(inference.evaluate(context, query).explain())
            else:
                print("  Usage: infer <SUBJECT> <RELATION> <OBJECT>")
        elif cmd == "answer":
            parts = rest.upper().split()
            if len(parts) == 3:
                query = InformationNeed(parts[0], parts[1], parts[2])
                print(answers.evaluate(context, query).explain())
            else:
                print("  Usage: answer <SUBJECT> <RELATION> <OBJECT>")
        else:
            print(f'  Unknown command "{cmd}". Type `help` for the list of commands.')

        try:
            save_workspace()
        except OSError as error:
            print(f"  Could not save CBIT workspace: {error}")

    runtime.close()


if __name__ == "__main__":
    main(sys.argv[1:])
