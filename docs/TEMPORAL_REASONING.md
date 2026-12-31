# Temporal reasoning: outcome shifts

## Purpose

The temporal outcome-shift detector compares repeated observations of the same
exact visible state and action. It preserves the evidence windows around a
suspected change and then checks one further window to distinguish a sustained
new outcome from a temporary anomaly.

## Classification

For a configured window size N (minimum two), the detector compares:

1. A previous stable window of N observations.
2. An immediately following recent stable window of N observations.
3. A confirmation window of N later observations, when available.

The result is classified as:

- `PERSISTENT`: the confirmation window consistently matches the recent
  outcome.
- `TEMPORARY`: the confirmation window consistently returns to the previous
  outcome.
- `UNCONFIRMED`: there is not yet a complete stable confirmation window, the
  confirmation window is internally inconsistent, or it contains a third
  outcome.

A classification describes the observed sequence only. It does not establish
why the outcome changed, identify an exact change time, or prove that the
environment itself changed.

## Evidence discipline

- Observations are kept in append order within each exact state/action group.
- Different visible states and different actions are analyzed independently.
- Previous, recent, and confirmation observation IDs are retained.
- An omitted state property is not treated as a negative observation or as a
  deletion; exact state matching means partial observations form a different
  group.
- A third outcome does not get forced into either the old or new regime.
- The detector never promotes a hypothesis or creates a causal attribution.

## Validation

Run the focused tests:

```bash
python -m unittest discover -s tests/knowledge -p 'test_temporal_outcome_shift_detector.py'
```

Then run the complete knowledge tests and repository suite before integrating
this branch. The focused tests cover persistent change, temporary anomaly,
unconfirmed third outcomes, unstable windows, and state/action isolation.
