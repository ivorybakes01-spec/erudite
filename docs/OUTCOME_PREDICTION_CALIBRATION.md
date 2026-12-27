# Review-Gated Outcome Prediction Calibration

`eru.knowledge.core.outcome_prediction_calibration` adds a calibration layer after goal-relative outcome valuation and prediction-error comparison.

## The separation that matters

Eru has two different kinds of information:

1. **Declared value policy:** which goal-relative directions matter, with what relative weights. This is explicit and is not learned from prediction errors.
2. **Predictive calibration:** how far a criterion's predicted value contribution tends to differ from its later observed contribution.

Repeatedly underestimating progress does not mean progress matters more. Repeatedly overestimating risk reduction does not mean risk matters less. Calibration adjusts an estimate, not a preference, goal, or policy.

## Recording and analysis

`OutcomePredictionCalibration.record_prediction_error()` accepts an `OutcomePredictionError` plus evidence IDs and a source description. It stores usable criterion-level numeric errors with both evaluation IDs, action, exact environment/goal/policy/criterion scope, and provenance.

Mixed and unknown comparisons are skipped. They are not converted to zero. Experiences from different goals, environments, policies, or criteria are never combined.

`analyze(scope)` reports sample IDs and count, median signed error, median absolute deviation, consistency ratio and direction, and whether the configured minimum-sample and consistency gates are met.

The median limits the influence of a single unusually large trial. The consistency gate blocks proposals when repeated results disagree. These are transparent deterministic heuristics, not statistical confidence intervals or probabilities.

## Review gate

`propose_adjustment(scope, rationale=...)` creates a **PENDING** proposal containing the median error, exact sample IDs, evidence IDs, and scope revision. It does not change active calibration.

A reviewer must explicitly call `approve(proposal_id, reviewer=..., rationale=...)` or `reject(...)`. Approval rechecks that the evidence has not changed since proposal creation. A proposal becomes stale when new samples arrive and must be analyzed again. Each approved adjustment has a version and an audit event. Rejected proposals do not affect active calibration.

`calibrate_prediction(scope, raw_prediction)` applies only an already approved estimate offset. It does not rewrite the original prediction, observation, valuation policy, or evidence record.

## Persistence and boundaries

`to_dict()` and `from_dict()` provide versioned JSON-compatible persistence for samples, proposals, active adjustments, scope revisions, and audit history.

This subsystem does not change `OutcomeValuationPolicy` or its criteria; infer or change goals or preferences; promote hypotheses or evidence to truth; infer causation from prediction error; select or execute actions; or autonomously approve a proposal.

Calibration is a narrow correction to predictive estimates. Any future mechanism that changes declared priorities must be a separate explicit review process.
