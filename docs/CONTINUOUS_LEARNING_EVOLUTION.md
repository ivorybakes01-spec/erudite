# Continuous Learning Evolution — Experience, Adaptation, and Knowledge Integrity

## Integrated entry point

The full evolution engine is available through the existing continuous-learning
runtime. It shares the same `SemanticCore`, `LearningCoordinator`, and
SQLite workspace path:

```python
from eru.dev import DeveloperInterface
from eru.runtime import EruditeRuntime

interface = DeveloperInterface()
with EruditeRuntime(interface, "data/erudite.sqlite", session_id="main") as eru:
    evolution = eru.continuous_learning.evolution
    report = evolution.review()
```

This is an event-driven review system, not a background daemon. An environment
adapter, trusted ingress, or operator supplies observations and evidence.
The engine does not translate arbitrary prose into propositions and never
manufactures evidence.

## 2A — Experience-based learning

`record_experience()` stores an episode with:
- exact canonical proposition IDs and active supporting evidence IDs;
- the context, source, outcome label, and optional notes;
- a durable event ID and timestamp.

Every evidence reference must exist, be active, support a listed proposition,
and match the declared source. Duplicate event IDs are idempotent only when
the complete event payload is identical.

`discover_concepts()` identifies recurring referent/role profiles across
multiple supported predicates. These are **concept-discovery candidates**. Extraction is restricted to
propositions explicitly included in recorded experience episodes; the engine
does not treat every stored fact as an experience. It does not create a new
SemanticCore concept or assert that two referents belong to one class.

`discover_generalizations()` groups repeated supported propositions by
predicate, context, and exact argument-role signature. Explicitly challenged
instances are retained as exceptions. `review_transfer()` checks a separately
named target context and reports supported, challenged, or untested transfer.
No transfer is assumed merely because a pattern appears in another context.

## 2B — Environmental change

`assess_environment_change()` compares two immutable
`SituationSnapshot` records. A single occurrence remains
`SINGLE_OBSERVATION_UNCONFIRMED`. A second matching comparison is a
`REPEATED_CHANGE_CANDIDATE`; three or more are a
`RECURRING_PERSISTENT_CANDIDATE`. These labels describe recurrence,
not a proven cause, mechanism, or permanent change. Different snapshot scopes
remain non-comparable under the existing situation model.

The engine never treats an omitted observation as false and never retracts
evidence because a change was detected.

## 2C — Mistake diagnosis and correction validation

`diagnose_mistake()` compares an expected proposition with an observed
proposition and checks current evidence assessments, predicate, context, and
argument-role shape. It distinguishes unsupported expectations, unestablished
observations, scope/model mismatches, and supported conflicts requiring
derivation/rule review. It records a provisional diagnosis and next steps;
it does not rewrite either proposition.

`validate_correction()` evaluates a proposed correction against explicit
held-out expected/observed proposition pairs. It separates matches,
counterexamples, and inconclusive cases. Even `VALIDATED_CANDIDATE` is
not an automatic correction: explicit adjudication remains necessary.
Validation is bounded by the cases supplied and is not a universal proof.

## 2D — Meta-learning and active acquisition

`record_strategy_trial()` records task family, strategy, context, reward,
source, and evidence references. `assess_strategy()` and
`compare_strategies()` calculate context-local mean reward and variance.
Three trials are required before the descriptive `EVALUATED` label.
This measures recorded outcomes, not causal effectiveness; repeated or
dependent observations can still bias a score.

`assess_source()` records a reviewer-supplied reliability assessment
separately from concept identity and evidence truth. Reliability scores are
not silently applied as multipliers to canonical evidence confidence.

`acquire_information()` converts existing learning gaps into ranked,
bounded information requests with provenance/source requirements and stop
conditions. It does not autonomously browse, run experiments, contact people,
or spend an unbounded acquisition budget.

## 2E — Long-term knowledge evolution

- The evolution journal is append-only; it does not overwrite canonical
  propositions, evidence, derivations, or prior assessments.
- `review_retention()` audits the canonical proposition set and flags
  multiple evidence records sharing an underlying origin.
- `dependent_conclusions()` reads SemanticCore derivation provenance and
  lists direct and transitive conclusions that depend on a selected premise.
  `replay_dependent_conclusions()` rebuilds current proof traces through
  the existing reasoner and flags unresolved/challenged premises. If a
  rule-specific trace is unavailable, it falls back to an explicitly labelled
  read-only SemanticCore provenance replay; it never presents that fallback
  as a rule-execution trace. The full `review()` report includes these replay
  results and explicit trace-unavailable failures. It does not automatically
  delete or rewrite conclusions.
- Existing evidence lifecycle, revision history, and provenance remain owned
  by SemanticCore. Freshness remains governed by the existing adjudicated
  policies and stale-evidence workflow.

## Safety and epistemic boundaries

The cycle is:

`EXPERIENCE → DISCOVERY → CANDIDATE → VALIDATION → REVIEW → USER ADJUDICATION`

The engine intentionally does not:
- infer universal laws from repeated examples;
- merge concepts or invent ontological classes;
- transfer a rule to another context without target-context observations;
- infer causation from temporal correlation or reward;
- auto-correct a proposition or install a rule;
- treat source reputation as proof;
- treat missing observations as negative evidence;
- erase older knowledge to make room for new knowledge;
- execute actions or launch unbounded information searches.

## Known limitations / backlog

1. Concept discovery currently produces role/profile candidates from recurring
   referents; richer multi-member clustering, concept hierarchy induction,
   synonym/identity adjudication, and contradiction-aware ontology revision
   remain future work.
2. Generalization is structural (predicate/context/role shape), not semantic
   predicate equivalence. Transfer requires explicit target-context instances.
3. Environment recurrence uses repeated snapshot comparisons; it does not run
   a sensor daemon or estimate statistical drift distributions.
4. Mistake diagnosis classifies evidence/scope/shape signals, but a complete
   causal fault-localization graph across perception, ingress, reasoning,
   and environment adapters still needs adapter-provided trace metadata.
5. Correction validation uses caller-supplied held-out proposition pairs; it
   does not generate a representative holdout population itself.
6. Meta-learning evaluates recorded strategy outcomes but does not yet
   automatically choose or alter the reasoner's inference algorithm.
7. Active acquisition ranks known gaps but does not select external sources
   or execute experiments. Source reliability is reviewer-supplied.
8. Dependent-conclusion review and current proof-trace replay are implemented.
   A universal transactional invalidation/rebuild service across every
   derivation engine remains incomplete.
9. The canonical SemanticCore remains in-memory in this runtime composition;
   the evolution journal persists references and cannot restore missing
   SemanticCore state on its own.
10. No background scheduler, distributed transaction, or independent
    real-world verification is claimed.

## Tests

```bash
python -m unittest tests.runtime.test_learning_evolution tests.runtime.test_continuous_learning -v
python -m unittest discover -s tests -v
```
