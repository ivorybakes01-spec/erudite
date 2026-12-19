# Eru dataset v1.1 — 20,000 examples

Generated under Eru spec v1.1 (the five approved patches). Every example is produced programmatically from one abstract structure, so the English and the representation cannot drift apart.

## Layout
12 chunks, one per category. Each chunk comes as `.jsonl` (training and grading) and `.txt` (same examples in the spec's ENGLISH / ACT / GRAPH / REIFIED text format, with global example numbers).

| # | Category | Examples |
|---|---|---|
| 01 | basic assertions | 3,000 |
| 02 | questions | 2,500 |
| 03 | commands | 2,000 |
| 04 | negation | 2,000 |
| 05 | tense / aspect / time | 2,000 |
| 06 | modality | 1,000 |
| 07 | attribution | 2,000 |
| 08 | context | 1,000 |
| 09 | multi-statement | 1,500 |
| 10 | rules | 1,000 |
| 11 | adversarial / minimal pairs | 1,000 |
| 12 | OTHER | 1,000 |

Chunks are in category order, not shuffled. Shuffle before training.

## JSONL fields
`id`, `category`, `group_id` (set for minimal-pair and context-contrast groups), `split` (train 17,990 / val 1,001 / test 1,009, assigned per group so minimal pairs never straddle splits), `english`, `act`, `reified` (structured claim object), `target` (ACT + GRAPH + REIFIED as text, ready as a seq2seq target).

`eru_lexicon.json` holds the frozen predicate lexicon, unary-value lexicon (lemma to value), adjectives, entities, contexts, time tokens and sources.

## Validation (independent script, 0 errors on all 20,000)
- ACT and QUESTION/COMMAND flags agree; commands have SUBJECT=ADDRESSEE.
- SAYS requires SOURCE; BELIEVES requires HOLDER; STATUS only PROVISIONAL or SUPPORTED; ASPECT only with TEMPORALITY.
- No TRUE/FALSE objects, no TARGETS; every predicate and object comes from the lexicons, so no inflected predicates.
- Wrapper canonicality (no single non-negated attitude wrapped around a flat claim).
- CONTRADICTS appears only where the English has "but" or "however".
- English versus representation checks: negation words, will, must/may, time expressions, now/currently, context phrases, say/believe verbs.
- All 20,000 English strings are unique; 19,142 distinct claim keys (paraphrases such as contractions and "please" intentionally share keys); members of every minimal-pair group have distinct claim keys.

## Interpretive choices made while generating (please confirm)
1. `now`, `right now`, `currently` give TEMPORALITY=PRESENT and no TIME. Simple present plus a scheduled time ("The test starts at nine") gives TIME only.
2. `must not` is MODALITY=MUST with NEGATED=TRUE (same scoping as prohibitions). `may not` is excluded as scope-ambiguous.
3. MAY is used only with agentive verbs (permission reading). MUST with adjectives or locations appears only with a time anchor ("must be closed before sunset") to avoid epistemic readings.
4. Attitude-verb tense is not recorded. Complements of say/believe/know are simple-present statives, which avoids backshift ambiguity.
5. Perception factives ("I saw the drone land") carry TEMPORALITY=PAST on the content, per the v1.1 minimal pair.
6. Wh-questions use `?PERSON ?THING ?LOCATION ?TIME ?ACTION ?CATEGORY`; "when" questions put `?TIME` in TIME.
7. Ditransitive negation and questions put NEGATED or the question flag on both statements.
8. Cognitive factives (know, realize, discover, learn) emit the bare claim; the knower is not recorded.

## Known limits
- Truth and plausibility are not enforced ("The alarm is wet" is fine). The dataset teaches structure, not facts.
- About 290 entities and 57 predicates, one sentence per example, only I and you as pronouns. Everything in spec R12 is excluded.
- Template-driven English, so a model trained only on this will be strongest on this phrasing. Consider mixing in more natural text later.

## Neural English-to-Eru translator

Train the corpus translator from the repository root:

```sh
python -m eru.neural.corpus_seq2seq
```

The trainer uses only `train` records for optimization, uses `val` for best-checkpoint
selection, and reports final metrics on the held-out `test` records. The checkpoint
is written to `eru/neural/checkpoints/english_to_eru_corpus.pt`.

Start an interactive prompt to translate as many sentences as you like (type
`quit` or press Ctrl+D to exit):

```sh
python -m eru.neural.translate
```

The Python API is `EnglishToEruCorpusTranslator().translate(sentence)` from
`eru.neural.corpus_seq2seq`. The model generates the serialized ACT/GRAPH/REIFIED
target format used in this corpus; it does not yet cover English constructions or
vocabulary outside the dataset's training distribution.
