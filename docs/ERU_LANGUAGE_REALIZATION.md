# Eru Language Realization v1

## Purpose

This release adds a deterministic, inspectable English realization layer for
structured CBit relations. It is intentionally not a neural language model and
does not claim broad natural-language understanding or open-ended composition.

The first language layer is allowed to feel somewhat translated. Its priorities
are semantic fidelity, traceability, and a consistent grammar before stylistic
fluency.

## Architecture

The current path is:

1. CBit reasoning and evidence assessment determine the proposition and status.
2. The response layer resolves entity labels and the predicate.
3. `EruLanguageRealizer` applies an explicit predicate lexicon.
4. The renderer emits a sentence without changing the proposition.

The lexicon maps predicate names to singular and plural English verb phrases.
It is a presentation mapping, not a rule mapping: it does not merge predicates,
create equivalences, add facts, or change inference behavior.

## Unknown predicates

Unknown predicates are rendered explicitly as named relations, for example:
`Entity A has the relation “has unmapped relation” to Entity B.`

This is intentionally less fluent than guessing a synonym. An unfamiliar
predicate must remain visibly unfamiliar until its wording is deliberately
specified.

## Current limits

- This is a deterministic relation-to-English renderer, not an English parser.
- It does not yet realize every predicate in the knowledge catalog.
- Entity labels are currently humanized mechanically; proper-name capitalization
  and articles need a curated entity lexicon.
- Complex role-bearing QUAD/PENTA propositions, modality, tense, and discourse
  context need dedicated realization rules.
- It does not generate free-form stories or songs.
- It does not change evidence, truth status, or the knowledge base.

## Test

```bash
python -m pytest -q tests/runtime/test_language_realization.py
```

The existing CBit response suite should also be run because this layer is used
as a fallback for relations that do not have a specialized sentence template.
