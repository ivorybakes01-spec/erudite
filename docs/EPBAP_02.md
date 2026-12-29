# EPBAP-02 — Rule Discovery, Evaluation, Revision, and Scale

EPBAP-02 follows the first inference lab. It tests how Eru handles learned
rule hypotheses and whether the executable triple-rule engine avoids
exhaustively evaluating irrelevant rules.

## Run

From the repository root:

    python -m eru.assessment.epbap02
    python -m eru.assessment.epbap02 --non-interactive
    python -m eru.assessment.epbap02 --case L2
    python -m eru.assessment.epbap02 --case P1
    python -m eru.assessment.epbap02 --list

The default run pauses between experiments. `--non-interactive` runs the
whole program without prompts.

## Experiments

- **L1 — Repeated examples:** structurally repeated examples produce a
  provisional pattern hypothesis, not an active executable rule.
- **L2 — Counterexample challenge:** challenging evidence changes a
  hypothesis to CHALLENGED; it does not silently rewrite or delete it.
- **L3 — Scope separation:** hypotheses about the same target in different
  contexts remain distinct candidates.
- **L4 — Evidence accounting:** support and challenge records are counted
  separately. Counts are not converted into invented probabilities.
- **L5 — Supersession:** a refined candidate supersedes the earlier candidate
  while preserving the earlier hypothesis and its revision history.
- **L6 — Rejection:** rejected hypotheses are terminal and cannot silently
  receive more evidence.
- **L7 — Candidate gate:** a challenged executable rule remains inactive
  until an explicit approval action.
- **P1 — 500-rule scale test:** one matching rule is selected from 500
  registered rules. The test reports actual candidate selection, rule
  evaluations, fact candidates scanned, and pattern match attempts.

## Rule-engine optimization

The triple-rule engine now uses two predicate indexes:

1. A **rule index** maps each premise predicate to rules that require it.
   A rule is selected for a round only when every premise predicate is
   represented among the currently supported facts.
2. A **fact index** maps predicates to supported propositions. Premise
   matching and exception checks inspect only the matching predicate bucket.

For multi-premise rules, premise patterns are joined in ascending candidate
bucket size (the most selective premise first). The resulting derivation
still records premise IDs in the rule's original declared order.

The fixed-point engine rebuilds its supported-fact index each round. During
an ordered pass, newly derived propositions are added to the round-local
index and can enable later rules in that same pass, preserving the engine's
existing forward-chaining order. A rule earlier in the pass is reconsidered
in the next round. This deliberately favors transparent fixed-point
correctness over fragile cross-run caches. Rule and fact additions cannot
leave a stale cross-run index behind.

## Performance report fields

Every `InferenceRun` includes deterministic operation counts:

- `registered_rules`: rules supplied to the run.
- `candidate_rules`: total rule candidates selected across all rounds.
- `evaluated_rules`: rule applications actually performed.
- `fact_candidates_scanned`: propositions examined from premise predicate
  buckets.
- `pattern_match_attempts`: structural match attempts.
- `exception_candidates_scanned`: propositions examined in exception
  predicate buckets.

These are operation counts, not elapsed-time promises. They make scaling
behavior reproducible across machines. Candidate/evaluation counts are
aggregated across fixed-point rounds, so one rule can be counted more than
once when it is reconsidered in a later round.

## Correctness boundaries

- Predicate indexes are filters, not truth shortcuts. Every selected
  proposition still passes the full structural matcher, evidence-status
  filter, context check, and exception check.
- A rule is not considered if one of its premise predicates is absent from
  the supported-fact index. This is sound because no proposition can match
  that premise in the current round.
- Newly derived predicates can enable later rules in the same ordered pass;
  rules already passed are reconsidered in the next round.
- Join reordering changes evaluation order only. The proof record preserves
  the rule's declared premise order.
- The engine still uses bounded inference budgets when callers provide them.
  Exhausting a budget is not a claim that reasoning is complete.
- The 500-rule experiment is a deterministic synthetic benchmark, not a
  claim that every possible workload scales linearly.
- Rule hypotheses remain provisional until explicit adjudication. A
  counterexample is evidence to inspect, not an automatic universal
  retraction or proof that every instance of the rule is false.
