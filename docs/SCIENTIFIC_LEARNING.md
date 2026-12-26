# Scientific Learning (initial reasoning capability)

## Purpose

Scientific Learning provides a reusable, non-neural workflow for investigating
an unfamiliar environment. It records hypotheses, explicit predictions,
experiment proposals, observations, and the evidence each result contributes.

It is environment-agnostic. The first demonstration environment can be
Minesweeper, but this module contains no Minesweeper rules or game-specific
assumptions.

## Current capabilities

- Store provisional environment-model hypotheses in the existing
  `HypothesisRegistry`.
- Propose an experiment with its starting observation, action, purpose, and
  explicit predicted outcome for each hypothesis being tested.
- Rank proposed experiments by how much their predicted outcomes disagree.
  This is an ordinal experiment-design heuristic, not a probability.
- Record an observed result and compare it with each explicit prediction.
- Attach supporting or challenging evidence to the relevant hypotheses.
- Preserve experiment and observation history through a versioned snapshot.
- Reject duplicate evaluation, mismatched starting states, cross-environment
  hypotheses, and malformed snapshot relationships.

A failed prediction is retained as challenging evidence. Missing predictions
are not treated as failures. Evidence does not automatically confirm or reject
a hypothesis.

## Deliberate boundaries of this first slice

This is the scientific experiment ledger and falsification/selection core. It
does **not yet** automatically invent hypotheses from arbitrary raw observations,
derive prediction functions, or execute environment actions. Those need
separate, inspectable components:

1. An observation adapter that exposes only what the environment legitimately
   reveals.
2. A symbolic hypothesis generator that proposes candidate explanations.
3. A prediction engine that applies a candidate model to a proposed experiment.
4. An experiment selector that uses disagreement to seek discriminating tests.
5. An environment adapter that executes the chosen action and returns the
   resulting observation.

Keeping those boundaries explicit prevents an experiment manager from
pretending it has discovered a rule when a developer supplied that rule.

## Evidence and status

Hypotheses remain provisional. Supporting observations can make a hypothesis
`SUPPORTED`; any challenging observation makes it `CHALLENGED`. Neither
status is established truth. Confirmation/rejection remains an explicit
adjudication outside the automatic evidence-counting process.

The system records the source label supplied with an observation, but a source
label alone does not establish source independence or reliability.

## First test environment

Use a small unfamiliar interactive environment (eventually Minesweeper) with
the game-specific rule solver disabled. Keep the environment's hidden state
inaccessible to the observation adapter. Compare Eru's predictions with the
actual observations and print the full evidence trail.
