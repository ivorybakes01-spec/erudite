# Rule-Application and Learning Lab

This lab follows EPBAP-01. It uses manually authored CBit facts and explicit
TripleRule definitions. It exercises the existing triple-rule engine rather
than introducing a second inference engine.

## Run

From the repository root:

    python -m eru.assessment.inference_lab

The default run is interactive. Press Enter to administer each experiment.

    python -m eru.assessment.inference_lab --non-interactive
    python -m eru.assessment.inference_lab --case R2
    python -m eru.assessment.inference_lab --list

## Experiments

- **R1 — Multi-premise deduction:** derive a restored state from damage,
  repair-target, and completed-repair premises.
- **R2 — Chained inference:** derive a class property, then use that derived
  proposition as a premise for a second rule.
- **R3 — Missing premise:** do not derive a conclusion when one required
  premise is absent.
- **R4 — Exception handling:** block an otherwise applicable defeasible rule
  when its declared exception is supported.
- **R5 — Context isolation:** do not combine premises from different contexts.
- **C1 — Candidate-rule gate:** show that a proposed rule is not active until
  the explicit approval API is called.

## What counts as reasoning here?

A successful inference has a conclusion proposition with INFERRED assessment
and a derivation record naming the rule and exact premise proposition IDs.
The engine matches only supported premise propositions. It can chain rules to
a fixed point within its configured round and inference budgets.

A missing premise, exception, or context mismatch must prevent the conclusion.
These are as important as positive deductions: a reasoner that only derives
and never abstains is unsafe.

## Rule-learning boundary

The lab's rules are manually authored teaching material. Eru is being tested
on applying them, not independently inventing their semantics. The candidate
gate demonstrates the existing governance boundary:

1. A proposed inductive rule is stored as a hypothesis.
2. It is not included in the active rule set and cannot drive inference.
3. An explicit approval action promotes it into the active rule set.
4. Promotion is an adjudication decision, not proof that the rule is universally
   true. The evidence and scope still need human review.

The demonstration performs approval inside an isolated test workspace so the
terminal run can exercise both states. It does not modify persistent knowledge.

## Limitations

This is a deterministic rule-engine assessment. It measures whether the
existing engine applies explicit symbolic rules correctly and preserves
premise provenance. It does not establish consciousness, subjective
understanding, independent rule discovery, general intelligence, or reliable
performance outside the tested rule language and cases.
