# Action Evaluation: Multi-Dimensional Foundation

## Purpose

Eru needs to assess whether an action is useful or harmful without assuming
that every action has one universal value. A move can advance a task, reveal
information, reduce uncertainty, increase risk, consume resources, or change
how easily it can be reversed. These dimensions can conflict.

## Current contract

`eru.knowledge.core.action_evaluation` defines an evidence-linked evaluation
vector for one candidate action.

Each supplied dimension assessment records:

- the dimension being assessed;
- whether that dimension increases, decreases, remains unchanged, is mixed,
  or is unknown;
- a qualitative magnitude;
- whether the assessment is predicted or observed;
- an explicit qualitative confidence label;
- identifiers for the evidence supporting the assessment; and
- a human-inspectable rationale.

The initial dimensions are goal progress, information gain, uncertainty
reduction, risk, cost, and reversibility. An evaluator may assess only the
dimensions for which it has a basis. An omitted dimension is not silently
treated as zero or safe. An explicitly unknown assessment is distinct from
no change.

## Deliberate limits

This first layer does **not**:

- assign one universal reward or goodness score;
- infer evidence, probabilities, confidence, or outcomes by itself;
- treat a prediction as an observed result;
- claim an action caused a later world change merely because it came first;
- rank or select actions; or
- promote a hypothesis into fact.

Evidence identifiers are references to inspectable records, not proof that
the referenced hypothesis is true. Confidence labels are ordinal descriptions,
not probabilities.

## Why selection is separate

A goal-specific decision policy must state which dimensions matter, which
constraints are hard limits, and how it resolves trade-offs. For example, a
task-completion goal may prioritize progress and constrain risk, while an
exploration goal may place greater value on information gain. The same action
can therefore receive the same factual dimension assessments but be selected
or rejected under different declared goals.

The existing `uncertain_decisions` utility model remains a separate,
explicit scalar-utility mechanism. This vector contract does not silently
replace it or change its callers. A future integration should make any
conversion into utility explicit and inspectable.

## Next stage

Connect domain-specific predictors and observed outcomes to these assessment
records, then introduce a separate goal-aware comparison policy. Keep the
assessment vector intact even if a later policy derives a ranking.
