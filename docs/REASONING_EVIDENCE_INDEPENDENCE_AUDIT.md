# Evidence Independence Audit — Characterization Baseline

**Branch:** `reasoning/inference-safety-audit`  
**Scope:** evidence aggregation only  
**Production changes:** none

## Purpose

These experiments show what the current implementation actually does when evidence is repeated, varied, independently sourced, contradicted, reordered, and persisted.

They are characterization tests: a passing test means the implementation behaves as recorded below. It does **not** mean that behavior is epistemically desirable.

## Proposition used in the experiments

Human reading: “Dax has the property wings.”

```text
(DAX HAS_PROPERTY WINGS)
Polarity: POSITIVE
Scope: KIND
Quantification: EVERY
```

The proposition begins with knowledge status `UNKNOWN`. Adding evidence does not itself promote it to `ESTABLISHED`.

## Current observed implementation

The `Evidence` record stores an ID, proposition ID, stance, source string, confidence, optional content, and origin. The current `evidence_balance_for()` method sums confidence for every supporting record and every challenging record. It does not group records by source identity, content similarity, or shared origin.

With confidence 1.0 per record, the expected current baseline is:

| Experiment | Records | Source labels | Current support weight | Current assessment |
|---|---:|---:|---:|---|
| A. Identical copies | 100 | 1 | 100 | SUPPORTED |
| B. Slightly modified copies | 100 | 1 | 100 | SUPPORTED |
| C. Distinct source labels | 100 | 100 | 100 | SUPPORTED |
| D. Balanced conflict | 50 + 50 | 100 total | 50 | CONFLICTING |
| E. Opposite insertion order | 1 + 1 per stance | 2 | 0.8 | CONFLICTING |
| F. Snapshot and restore | 5 | 1 | 5 | SUPPORTED |

For every experiment, knowledge status remains `UNKNOWN`; evidence assessment and knowledge status are separate.

## Human interpretation

- **A:** One report submitted 100 times currently looks like 100 units of support.
- **B:** Changing the wording does not prevent repeated submissions from accumulating.
- **C:** 100 differently named sources produce the same numeric support as A and B.
- **D:** Equal weighted support and challenge are visible as a conflict. This does not adjudicate which side is correct.
- **E:** The aggregate is independent of insertion order for this simple case.
- **F:** The system preserves the repeated records across serialization; it does not deduplicate them.

The key finding is that source labels are stored but do not currently establish independence. Different labels also do not prove genuinely independent origins.

## Technical interpretation

Current evidence aggregation is **record-weighted**:

```python
support_weight = sum(confidence for each SUPPORTS record)
challenge_weight = sum(confidence for each CHALLENGES record)
```

There is no independence key, duplicate-content fingerprint, source-family model, or evidence correction/retraction workflow in the aggregation path inspected for this audit.

The tests intentionally do not invent a retraction API or assert that one exists. Correction/retraction needs a separate design decision: preserve the original record and append a correction/retraction event, rather than silently erasing provenance.

## Running the tests

From the repository root:

```bash
python -m unittest -v tests.knowledge.test_evidence_independence_audit
```

The tests print the CBit, evidence scenario, actual weights, assessment, and knowledge status. The assertions verify the current baseline.

## What this audit does not claim

- Distinct source strings are not proof of independent sources.
- Confidence is not a calibrated probability.
- Evidence quantity alone does not establish truth.
- `SUPPORTED` is an evidence assessment, not user-approved established knowledge.
- These tests do not change production behavior.

## Next design question

A future evidence model should distinguish at least:
1. repeated submissions of the same evidence;
2. multiple reports derived from one underlying source;
3. genuinely independent observations;
4. source identity that is unknown or unverified;
5. corrected or retracted evidence with preserved history.

Do not implement a simplistic rule that every distinct source string counts as independent.
