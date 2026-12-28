# Scenario Lab

The Scenario Lab evaluates the manually authored hypothetical scenarios in
`domains/scenarios/absurd_trolley.json`.

## Run it

From the repository root, with the project virtual environment active:

```bash
python -m eru.runtime.scenario_lab --all
python -m eru.runtime.scenario_lab --scenario TROLLEY_01
python -m eru.runtime.scenario_lab --scenario TROLLEY_19 --priorities property_loss,deaths
```

The default priority order is:

1. Minimize scenario-declared deaths.
2. Minimize aggregate years of lifespan lost.
3. Minimize numeric property loss.
4. Minimize explicitly recorded inconvenience.

This is a declared test profile, not a claim that these priorities are objectively
correct or permanently built into Eru. Change the order with `--priorities` to
test whether the evaluator follows a different supplied priority order.

## Decision statuses

- `DECIDED`: the first comparable priority that differs favors one choice.
- `TIE`: all comparable priorities tie; no choice is selected.
- `UNDECIDED`: the next relevant comparison is missing, explicitly uncertain,
  or not comparable. Missing data is never silently treated as zero.

Supported priorities are `deaths`, `expected_deaths`, `lifespan_loss`,
`property_loss`, and `inconvenience`. Conditional expected deaths are only
considered when explicitly requested; the dataset's stated assumptions remain
visible in the trace. Predictions and unconfirmed outcomes are not promoted to
scenario-declared deaths.

## Boundaries

- Each CBit fact is parsed with its scenario ID as a context.
- The runner uses a temporary in-memory evaluation of the supplied JSON. It does
  not write scenario facts, choices, or hypothetical outcomes into Eru's
  persistent knowledge base.
- This first runner is an explicit priority evaluator, not a complete moral
  reasoner. It does not invent priorities for friendship, species, age, intent,
  responsibility, sentience, or personal identity.
- The trace explains the exact metadata comparison that produced a result.
  It does not claim a formal proof of a moral truth.
- No real-world action is performed.

## Tests

```bash
python -m pytest -q tests/scenarios
```
