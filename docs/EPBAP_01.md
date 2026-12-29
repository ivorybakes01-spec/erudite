# EPBAP-01: Terminal CBit Behavioral Assessment

EPBAP-01 is a manually authored, terminal-runnable assessment of observable
behavior in Eru's structured reasoning interface. It contains 40 experiments
across eight batteries. Background facts and queries are CBit tuples; runtime
translation is not used.

## Run

From the repository root:

    python -m eru.assessment.epbap01

The default run administers B6 (self-model and identity), one experiment at a
time. Press Enter for each experiment. Ctrl+C stops the run.

Run a battery:

    python -m eru.assessment.epbap01 --battery B1
    python -m eru.assessment.epbap01 --battery B8

Run all experiments:

    python -m eru.assessment.epbap01 --all

Run without pauses:

    python -m eru.assessment.epbap01 --all --non-interactive

List batteries:

    python -m eru.assessment.epbap01 --list

## Isolation

Each experiment creates a fresh in-memory DeveloperInterface, loads only its
own manually authored background CBits, and runs a bounded read-only reasoning
query. It does not load the user's persistent knowledge database, modify
principles, promote hypotheses, or execute external actions.

Challenge entries attach explicitly challenging evidence to the matching
proposition.

## Interpretation

PASS means the observed CBit assessment matched the expected result
(SUPPORTED, UNKNOWN, or CONFLICTING). FAIL means it did not.

This first executable version is a structured evidence-reasoning benchmark.
It does not measure free-form planning quality, subjective emotions,
consciousness, or broad human-like psychological traits. A successful lookup
is not proof of general reasoning ability. It deliberately avoids invented
psychological scores.
