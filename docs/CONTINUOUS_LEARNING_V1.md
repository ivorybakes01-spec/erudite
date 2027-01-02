# Continuous Learning and Adaptation

## Purpose

The expanded experience extraction, concept/generalization candidates,
environment recurrence, mistake diagnosis, meta-learning, information
acquisition, retention, and dependency review capabilities are documented in
[Continuous Learning Evolution](CONTINUOUS_LEARNING_EVOLUTION.md). They are
available at `eru.continuous_learning.evolution`.

The `ContinuousLearningCoordinator` composes the existing Learning v1-v6,
AdaptationLedger, SemanticCore evidence lifecycle, and world-experience
review. It adds a durable event journal and explicit freshness windows; it
does not create a second proposition store.

The integrated entry point is:

```python
from eru.dev import DeveloperInterface
from eru.runtime import EruditeRuntime

interface = DeveloperInterface()
with EruditeRuntime(interface, "data/erudite.sqlite", session_id="main") as eru:
    learning = eru.continuous_learning
    review = learning.review()
```

## Capabilities

### 1. Learn newly acquired information

`record_observation()` accepts a proposition ID and exact evidence IDs
that already exist in the shared SemanticCore. It verifies that every
evidence record belongs to that proposition, is active, and has the same
source supplied by the caller. It then appends a durable observation event.

It does not parse arbitrary text, create propositions, create evidence, or
treat a syntactically valid CBit as true. Trusted ingress remains responsible
for authentication and canonical evidence creation.

### 2. Learn from feedback and recognize mistakes

`record_feedback()` composes AdaptationLedger's existing feedback path.
It captures the previous reasoning assessment and provenance trace, then
adds explicit challenging evidence to the original proposition and supporting
evidence to the supplied correction. The old analysis is preserved.

`analyze_proposition()` exposes the existing evidence-based error
analysis without changing the proposition. The broader agency runtime still
owns action-mismatch detection and provisional correction review.

### 3. Adapt from observed outcomes

`record_outcome()` records context, action, reward, source, evidence
references, and optional strategy. The append-only SQLite journal survives a
runtime restart. `outcome_summary()` computes context-local means from the
durable events. `recommend_action()` returns a recommendation only after
the configured minimum number of observations; it never executes an action.

Outcomes in one environment/context are not pooled with another context.
The recommendation is descriptive rather than a proof that the action caused
the observed reward.

### 4. Adapt to changing environments

`review_environment_change()` composes WorldExperienceLearner over two
caller-supplied SituationSnapshots. It records candidate new support,
withdrawn support, contradictions, value/relation changes, and provenance
independence warnings. The review is read-only. It does not treat unobserved
facts as false and does not automatically rewrite world knowledge.

### 5. Identify outdated knowledge

A caller may provide an explicit `valid_for` window when recording an
observation. The journal stores the observation time, expiry, and reason.
`stale_candidates()` flags expired evidence that is still active.
No default time-to-live is imposed: stable facts do not become stale merely
because time passed unless a domain policy explicitly gave them a validity
window. Use `register_freshness_policy()` to append a user-adjudicated
predicate/context policy. New policies version rather than overwrite prior
policies; a policy with `valid_for=None` explicitly disables expiry for
future observations in that scope. An observation can also supply an explicit
`valid_for` override. Policy changes do not retroactively rewrite existing
freshness assessments.

A later freshness assessment is appended rather than overwriting the earlier
one. The latest assessment for an evidence ID determines whether it is
currently stale, while the full history remains available.

`adjudicate_stale_evidence()` requires `actor="user"` and a reason. It
uses SemanticCore's `correct_evidence()` operation, which creates replacement
evidence and marks the old evidence superseded in one lifecycle operation.
The original evidence and its provenance are retained. The replacement is not
automatically assigned a freshness window.

### 6. Integrated review

`review()` runs the existing LearningCoordinator discovery/validation
review and the freshness review together. Hypotheses remain provisional;
matching evidence does not confirm them, counterexamples do not automatically
reject them, and stale evidence is flagged rather than retracted.

## Persistence and recovery boundaries

- The SQLite journal persists observation, feedback, outcome, environment
  review, and freshness audit events.
- Canonical propositions, evidence, evidence lifecycle, hypotheses, and
  derivations remain owned by the existing SemanticCore/workspace. The caller
  must restore the same canonical workspace before relying on journal
  references after restart.
- The journal is not a distributed transaction with SemanticCore or
  AdaptationLedger. If a process fails after canonical feedback evidence is
  added but before the feedback event is committed, inspect the SemanticCore
  evidence before retrying. The operation reports this partial-failure risk.
- Feedback and outcome APIs are typed Python interfaces integrated into
  EruditeRuntime. They are not yet separate CBit request predicates.
- The environment adapter supplies actual observations and snapshots; this
  coordinator does not perceive the physical world by itself. The service is
  event-driven and does not run a background sensor or autonomous daemon.
- A stale record is a review candidate, not an automatic deletion or proof
  that the proposition is false.
- Action recommendations do not authorize or execute external actions.

## Tests

```bash
python -m unittest tests.runtime.test_continuous_learning tests.knowledge.test_learning_coordinator tests.runtime.test_learning_dialogue tests.runtime.test_learning_recovery -v
python -m unittest discover -s tests -v
```
