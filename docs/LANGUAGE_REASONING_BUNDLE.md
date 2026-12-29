# Eru Reasoning + Language Large-Scale Assessment v1

## Purpose

One terminal-runnable bundle lets you observe Eru's current symbolic reasoning
and its deterministic English realization together. It tests whether reasoning
outcomes are preserved in communication, not merely whether sentence templates
look grammatical.

All scenarios use fresh in-memory workspaces. The assessment does not import
facts into the persistent workbench and does not mutate the knowledge base.

## What it runs

1. Five reasoning/language cross-checks based on manually authored R1–R5
   inference-lab cases: three-premise deduction, chained inference,
   missing-premise abstention, explicit exception handling, and context
   isolation.
2. A predicate-language matrix over every predicate in the current default
   lexicon, checking singular and plural subject forms, custom lexicon support,
   and conservative handling of unknown predicates.
3. EPBAP-03 G7, a deterministic mixed workload with 5,000 registered rules and
   indexed candidate selection.

For R1/R2, the bundle checks that inferred conclusions can be expressed
declaratively. For R3–R5, it checks that unknown conclusions are not rendered
as established facts. Language must not upgrade epistemic status.

## Run

    python -m eru.assessment.language_reasoning_bundle

Summary only:

    python -m eru.assessment.language_reasoning_bundle --quiet

Regression tests:

    python -m pytest -q tests/assessment/test_language_reasoning_bundle.py

## Reading the result

Each reasoning case reports its assessment, derivation count, and realized
English. PASS means the observed result matched the authored expectation and
the language layer respected the evidence-status boundary.

The 5,000-rule benchmark is one deterministic synthetic workload, not a
universal throughput guarantee. Predicate coverage is lexicalization coverage,
not proof that sentences are semantically complete in every context.

## Current limitations

- This is a deterministic renderer, not open-ended language generation or
  general English understanding.
- Entity formatting does not yet handle proper-name casing, articles, irregular
  morphology, or curated aliases.
- The bundle tests relation sentences and epistemic status, not natural
  dialogue quality, multi-paragraph explanation, stories, or songs.
- Passing demonstrates these specific tested properties only.
