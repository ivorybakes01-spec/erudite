# Temporal reasoning: outcome shift classification

The temporal outcome detector compares repeated observations made under the
same exact visible state and action. It groups each state/action sequence
independently and compares adjacent, internally consistent windows.

## Classifications

- PERSISTENT: a later full confirmation window matches the new outcome.
- TEMPORARY: a later full confirmation window returns to the previous outcome.
- UNCONFIRMED: there is no complete confirmation window, its observations are
  inconsistent, or it contains a third outcome.

The detector preserves IDs for the previous, recent, and available confirmation
windows. Inconsistent confirmation observations remain visible; they are not
silently discarded.

## Example

~~~python
report = TemporalOutcomeShiftDetector.analyze(
    learning.observations(),
    environment_id="lab",
    action="sample",
    window_size=2,
)

for shift in report.shifts:
    print(shift.previous_outcome, "->", shift.recent_outcome)
    print(shift.classification.value)
    print("previous:", shift.previous_observation_ids)
    print("recent:", shift.recent_observation_ids)
    print("confirmation:", shift.confirmation_observation_ids)
~~~

## Interpretation limits

A persistent classification means the new outcome was repeated in the
confirmation window. It does not prove that the environment permanently
changed, identify the cause, or establish the exact change point. A temporary
classification means the confirmation window returned to the earlier outcome;
it does not prove why the anomaly occurred.

The implementation uses append order from the observation ledger, exact state
matching, and fixed-size windows. It does not yet model elapsed time, tolerate
declared measurement noise, or distinguish an environment change from an
unrecorded change in the observation process.

## Tests

~~~bash
python -m unittest discover -s tests/knowledge -p 'test_temporal_outcome_shift_detector.py' -v
~~~
