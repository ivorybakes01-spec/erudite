# Massive neural language-boundary evaluation

This is a diagnostic run of the existing neural and deterministic language
boundary. It adds **no language capability**, changes no model/parser rules,
and does not use its test cases for training or model selection.

Run it from the project root:

```bash
python -m eru.neural.massive_evaluation
```

The fixed corpus and report logic are in
[`eru/neural/massive_evaluation.py`](../eru/neural/massive_evaluation.py).
The runner prints per-category outcomes and individual rejected or
false-semantic-guess cases. It also reports failure categories by frequency;
these labels classify observed outcomes, not a ranking of Eru's capabilities.

## Corpus and method

| Evaluation direction | Cases |
|---|---:|
| English → Eru | 687 case rows, 645 distinct input strings |
| Eru → English | 422 syntactically valid wire representations |
| English → Eru → English → Eru | 25 |
| **Total executions** | **1,134** |

The English corpus covers 35 groups, including assertions, questions,
question/assertion traps and controlled minimal pairs, negation,
quantification, scope, modality, tense, aspect, entity and unknown-word
references, paraphrases, contractions, word order, function words, complex
sentences, pronouns, definite/indefinite reference, adjectives, verbs, role
reversal, commands, meta-language, speaker/listener reference, ambiguity,
nonsense, typos, ellipsis, and punctuation-sensitive fact-like questions.
It contains 116 distinct generated question traps and 47 complete
assertion/question pair groups (including the explicitly constructed pairs).

Forty-nine candidate rows were excluded because their exact strings already
occurred in the Phase 2 train, validation, or test sets. The final English
corpus has **zero exact-string overlap** with those sets. The 25 round trips
are reported separately: 24 use the existing Phase 2 held-out test examples
(none were used for training), and one is the new `Bob happens to be a bee
too.` assertion case. The reverse-direction set includes the 12 exact trained
frames, a grid over predicates/referents/polarities/scopes/quantifiers, and
10 unresolved-concept representations. The grid tests wire-schema and
closed-set generation coverage; it is not a claim that every combination is
a linguistically well-formed proposition.

Cases are explicitly labeled for expected communicative act, and a small
subset has an exact expected frame. Structural accuracy is therefore reported
only where a reference frame was authored. The final English corpus has just
one exact-frame gold label after exclusion of Phase 2 examples; its 1/1 result
is **not** a broad accuracy estimate. The runner does not infer ground truth
from the model's own output. A repeated input can appear in different groups
when the groups deliberately test separate properties; case rows are not
independent unique sentences.

For questions and commands, a rejected proposition is not counted as a
question/assertion confusion: rejection is the safe behavior because the
current Eru proposition format has no explicit interrogative or command act.
The report separately counts these as communicative-act coverage limitations.
An accepted simple proposition for a question or command is counted as a
false semantic guess. In the frequency ranking, a safely rejected question
still contributes to the question/communicative-act limitation category.

## Measured results

The checked-in models were used as-is; no training was run for this evaluation.

### English → Eru

| Measure | Result |
|---|---:|
| Accepted | 136/687 (19.8%) |
| Rejected | 551/687 (80.2%) |
| Partial (included in accepted) | 55/687 (8.0%) |
| Confidence-uncertain rejections | 3/687 (0.4%) |
| Accepted false semantic guesses, as defined above | 31 |
| Exact-frame cases correct | 1/1 (insufficient gold coverage) |

False guesses are concentrated in fragments and non-assertive language:
19 function-word/fragment rows, three meta-language rows, five nonsense rows,
two commands, and two rows for `Can Bob fly` without terminal question
punctuation. These are case-row counts; some strings intentionally occur in
more than one diagnostic group.

### Questions versus assertions

There are 257 question case rows. **255/257 (99.2%) were rejected; 2/257
(0.8%) were accepted as the positive fact** `CAN(BOB,FLY)`. Both accepted rows
are the same distinct input, `Can Bob fly` without a question mark, included
in two analysis groups. All 116 generated question traps were rejected. The
unpunctuated `Can Bob fly` row remains accepted. Across seven explicitly
hand-written question/assertion pairs, three pairs had an accepted assertion
and rejected question. Across all 47 complete assertion/question pair groups, nine met
that condition; in the other groups the assertion side was rejected or the
question side was accepted, so the pair did not pass the complete check.

The WH questions were rejected, including `What is Bob?` and `Who is Bob?`.
The error path can still show an unrelated frame as a diagnostic candidate;
it is not returned as an accepted representation. The Eru interchange format
does not encode interrogative intent, so rejection is a representational
limitation rather than question understanding. The unpunctuated inversion
`Can Bob fly` remains an observed false acceptance; it is retained as an
explicit regression probe.

### Other English findings

- **Negation:** 6/28 accepted; one was partially resolved. Negation is
  represented for supported forms, but this category has little exact-frame
  gold coverage.
- **Quantification:** 8/21 accepted and one uncertain. Acceptance does not
  establish that every quantifier paraphrase was mapped to its correct
  scope/quantification value.
- **Scope:** 7/8 accepted; one was rejected as uncertain. Acceptance does not
  certify the expected individual/kind reading because exact gold labels are
  sparse.
- **Modality:** 0/14 accepted in the non-training cases. `might`, `may`,
  `could`, `would`, `must`, and `should` are not established as distinct
  readings by this Eru representation and parser.
- **Tense:** 2/12 accepted; the current representation has no tense field.
- **Aspect:** 1/8 accepted; the current representation has no aspect field.
- **Role reversal:** 1/7 accepted; the verb/object structures in the test
  cases are mostly unsupported, so this is not a clean role-accuracy score.
- **Ambiguity:** 0/12 accepted; all 12 were rejected rather than assigned one
  asserted reading.
- **Nonsense:** 5/25 accepted, including `Bob Bob Bob Bob.` as a negative
  `IS_A(BOB,BEE)` assertion. All five accepted cases had false-guess labels;
  acceptance is not evidence of a sound interpretation.
- **Commands:** 2/19 accepted as ordinary propositions (both false guesses).
  Eru does not currently encode imperatives.
- **Meta-language:** 3/22 accepted (all false guesses). The representation
  does not express word mention, quotation, or claims about lexical meanings.
- **Paraphrases:** 10/26 accepted, four partially resolved. This is only a
  diagnostic acceptance rate; without gold labels for most cases it does not
  show that equivalent wording converged to equivalent meaning.

### Unknown words and generation

There are 602 English case rows containing at least one OOV token; 55 were
accepted as partial representations. All 55 mechanically retained their OOV
surface tokens in unresolved arguments. That preservation score does not
guarantee correct argument boundaries: five distinct accepted OOV sentences
also put known tokens inside an unresolved phrase, including:

- `Zorvax can glorb the flarn.` → action surface `glorb the flarn`
- `Bob can fly and Alice can swim.` → action surface `fly and alice can swim`
- `Bob can indeed fly.` → action surface `indeed fly`

These results are preserved text, not cleanly recovered multi-clause structure.
The system does not assign the OOV strings a resolved known-word meaning in
these cases; it can still group the wrong span into an unresolved argument.

The reverse translator generated output for **16/422** representations. All
**12/12** cases with an explicitly expected canonical sentence generated that
sentence. The ten unresolved-concept representations were all rejected as
outside the trained set; **0/10** generated an English sentence, so unknown
identity generation remains unsupported rather than being tested as preserved
output.

All **25/25** round-trip attempts preserved their first representation through
generation and re-translation. This success is scoped to accepted known-frame
inputs, including the prior held-out test examples; it does not cover
unresolved-concept generation or rejected questions.

## Failure categories by frequency

These are case-row frequencies from the evaluator's symptom classification,
not a subjective capability ranking:

| Technical category | Count |
|---|---:|
| Question/communicative-act limitation | 257 |
| Unsupported grammar | 179 |
| Communicative-act limitation | 43 |
| Vocabulary limitation | 25 |
| Training limitation (neural/parser structural disagreement) | 22 |
| Semantic representation limitation | 19 |
| Ambiguity | 12 |
| Confidence/rejection problem | 2 |

The 257 question/communicative-act entries include correctly rejected
questions; only two rows were actually asserted. Safe rejection is
distinguished from false acceptance in the question metrics.

## Informative failures

The command prints all category failures. Representative examples from this
run:

1. `Can Bob fly` → accepted `CAN(BOB,FLY)`; the unpunctuated question became
   an assertion (appears twice in the corpus by design).
2. `What is Bob?` → rejected; no interrogative representation exists.
3. `Who is Bob?` → rejected; no interrogative representation exists.
4. `Bob might fly.` → rejected because the neural CAN frame and parsed
   structure disagreed.
5. `Bob may fly.` → rejected with unresolved scope.
6. `Bob could fly.` → rejected as incomplete.
7. `Bob will fly.` → rejected due to structural disagreement.
8. `Bob flew.` → rejected as incomplete.
9. `Bob was flying.` → rejected as incomplete.
10. `Bob keeps flying.` → rejected as incomplete aspect structure.
11. `Most bees are yellow.` → rejected; `most` was not represented or
    preserved.
12. `Many bees are yellow.` → rejected; `many` was not represented or
    preserved.
13. `No bee can fly.` → rejected as uncertain (confidence 0.448).
14. `Bob sees Alice.` → rejected; the semantic parser does not supply this
    predicate structure, despite a misleading CAN candidate.
15. `Alice sees Bob.` → same unsupported predicate; role-reversal capability
    cannot be established.
16. `Bob glorks Alice.` → unsupported unknown-verb structure.
17. `Bob sees a flarn.` → unsupported object-taking predicate.
18. `The flarn is blue.` → unsupported property structure.
19. `Zorvax can glorb the flarn.` → accepted partially, but the action slot
    groups `glorb the flarn` together.
20. `Bob can fly and Alice can swim.` → accepted partially, but the action
    slot groups both clauses as `fly and alice can swim`.
21. `Bob can indeed fly.` → accepted partially with `indeed fly` as the
    unresolved action surface.
22. `Bob is a bee and Alice is a person.` → rejected; unresolved scope on the
    compound parse.
23. `Fly.` → accepted as the false assertion `CAN(BOB,FLY)`, rather than a
    command.
24. `Run.` → rejected, but the diagnostic candidate is the unrelated
    `ALICE IS_A PERSON` frame.
25. `Bob Bob Bob Bob.` → accepted as a negative `IS_A(BOB,BEE)` assertion.
26. `The word bee means an insect.` → rejected; meta-language is unsupported.
27. `The toaster is an animal.` → rejected because the neural and parsed
    structures disagreed.
28. `Bob is not a bee?` → rejected rather than confused with a negative
    assertion; interrogative force is not represented.

## What the counts support investigating next

The highest reported technical category is question/communicative-act
limitation (257 rows, mostly safe rejection), followed by unsupported grammar
(179 cases). The examples
show failures at multiple boundaries: unsupported or incomplete deterministic
parses, no representation for questions/commands/tense/aspect, and
neural/parser disagreement. The corpus now probes 35 categories and has
explicitly matched assertion/question rows; results remain evaluation data,
not an optimization target. Future behavior changes should be evaluated
against these fixed false-acceptance cases and pair groupings. Future work
should separate parse/representation coverage from classifier disagreement,
not expand the model or treat rejection as a defect. The two observed
question-to-assertion conversions and the accepted clause-span overcapture
are concrete cases to keep as regression checks.
