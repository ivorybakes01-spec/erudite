# Understanding the World v1: architecture and implementation plan

## Purpose

This workstream develops Eru's ability to maintain an inspectable model of
entities, relationships, events, situations, changes, and constraints.

This is a reasoning/knowledge project. It does not add an English translator,
language parser, or alternate CBit format. Inputs to this layer are already
structured observations, propositions, evidence, events, quantities, and spatial
records supplied through explicit interfaces.

The governing rule is:

> An observation is evidence about the world, not automatically a fact about
> the world.

Repeated observations do not silently become truth. An inferred relationship
or cause remains distinguishable from a directly recorded observation.

## Existing foundations found in the repository

This workstream must extend the canonical SemanticCore rather than create a
competing world database.

The current implementation already provides:

- Concept and ReferentId for persistent entity/referent identity.
- Proposition and role-bearing Argument records for relationships.
- Evidence, EvidenceOrigin, EvidenceSource, and provenance relations.
- Separate proposition assessment and knowledge-status/promotion operations.
- Event frames whose identity explicitly does not assert occurrence.
- QuantityMeasurement, QuantityState, quantity transitions, and derivation
  traces.
- SpatialPosition and SpatialRegion, each attached to supporting evidence.
- Episodic memory with ordered steps, timestamps, source, epistemic status,
  and action attribution.
- Bounded WorkingContextMemory for temporary environment snapshots.

These are substantial primitives. The missing capability is a coherent,
read-only world-understanding service that can inspect and connect them without
collapsing their epistemic distinctions.

## Architecture boundary

The canonical SemanticCore remains the authority for propositions, evidence,
derivations, and knowledge status. The new world-understanding layer is a
consumer/orchestrator over those APIs.

It must not:

- treat a created Concept as proof that a real entity exists;
- treat an Event frame as proof that the event occurred;
- promote a proposition because an observation was repeated;
- turn temporal order into causation;
- turn lexical or structural similarity into entity identity;
- overwrite earlier observations when a later observation differs;
- silently convert an unknown value into a default;
- conflate a missing observation with evidence that something is absent;
- infer spatial relations across incompatible coordinate frames or units;
- treat a predicted or simulated state as an observed state.

Any state change to canonical knowledge must continue through existing
evidence, derivation, review, and promotion APIs.

## Capability model

### 1. Entity and object understanding

A world entity is represented by a stable ConceptId. Properties and
relationships are represented as propositions with named roles and evidence.
Identity resolution is a separate adjudication problem: two labels or records
must not be merged merely because they look alike.

The service should provide inspectable entity views containing:

- the concept identity and known labels/descriptions;
- propositions in which it participates, preserving argument roles;
- evidence and epistemic assessments for those propositions;
- recorded quantities and spatial data;
- explicit gaps and unresolved identity questions.

### 2. Relationships

Relationships are propositions, not untyped graph edges. The service must
preserve predicate and role semantics, context, polarity, scope, quantification,
evidence, and status.

Spatial relations such as INSIDE, NEAR, ABOVE, or TOUCHING must not be
asserted solely from names. Where geometric derivation is supported, it must
require compatible coordinate frames, compatible dimensions, adequate
measurements, and a named derivation rule.

### 3. Events and situation change

An event frame describes an event identity and its participants. Evidence that
the event occurred is separate. A situation is a time-bounded view of relevant
entity states and relationships, not a replacement for the underlying
propositions.

A change assessment should compare two explicitly time-scoped situation views
and classify each difference as one of:

- NEWLY_SUPPORTED
- NO_LONGER_SUPPORTED
- CONTRADICTED
- VALUE_CHANGED
- RELATION_CHANGED
- UNRESOLVED
- NOT_COMPARABLE

The assessment must retain the evidence and timestamps behind both sides.
NO_LONGER_SUPPORTED is not equivalent to FALSE; lack of current evidence
does not prove that a former state ended.

### 4. Observation versus interpretation

The input boundary must retain at least:

- observation payload or proposition reference;
- observer/source and acquisition method;
- observed-at timestamp and, when known, valid-time interval;
- coordinate frame and units for spatial/numeric observations;
- epistemic status and evidence origin;
- whether a record is direct observation, testimony, tool output, or
  interpretation.

A derived interpretation must reference its premises and rule. It must never
be written back as if it were the original observation.

### 5. Cause and effect

The system must distinguish:

- temporal precedence;
- correlation/co-occurrence;
- reported causal attribution;
- mechanism or rule-backed causal inference;
- adjudicated causal conclusion.

A causal candidate must identify the proposed cause, effect, temporal evidence,
supporting premises, alternative explanations or missing conditions, and
confidence/uncertainty. Temporal order alone cannot create a causal link.
Existing CAUSED_BY memory links are recorded attributions, not proof.

### 6. Time, space, quantities, and constraints

Use the existing typed quantity and spatial APIs. Do not create a second unit
registry or coordinate representation.

Comparisons must reject incompatible dimensions, units, coordinate frames,
and coordinate dimensionality. Time comparisons must use timezone-aware
timestamps and preserve the distinction between observation time, event time,
and validity interval.

Constraints should be explicit and typed. A constraint can rule out a
candidate state only when its premises are supported and its scope applies.
Unknown constraints must not be treated as satisfied constraints.

### 7. Incompleteness and learning

A world view must report what it cannot determine. At minimum, it should expose:

- missing required participant or role;
- unknown entity identity;
- missing or stale observation;
- incompatible or absent coordinate frame;
- absent measurement or unit;
- conflicting active evidence;
- unsupported causal mechanism;
- unobserved transition between snapshots;
- insufficient evidence to compare two states.

New experiences may create candidate revisions or hypotheses, but they must
not silently rewrite the existing world model. Corrections and changed
circumstances must remain distinguishable.

## Proposed implementation sequence

### WU-01 — World model inspection layer

Create a read-only service over SemanticCore that provides entity-centric and
situation-centric inspection reports. Reports preserve all source references,
roles, evidence, status, and uncertainty. No new inference rules and no
automatic writes.

Acceptance:
- inspect an entity with no propositions and report incompleteness;
- inspect an entity with supported, challenged, and unresolved propositions;
- preserve predicate argument roles and evidence provenance;
- report event frames separately from event-occurrence evidence;
- report quantities and spatial records with units/frames;
- prove all inspection methods are read-only.

### WU-02 — Observation and temporal situation model

**Implemented in `eru/knowledge/situation_model.py`.** The public API provides:

- `SituationObservation`: immutable proposition snapshot with separate
  `observed_at`, optional `event_at`, optional valid-time interval, captured
  knowledge status/assessment, and active evidence IDs.
- `SituationSnapshot.capture(...)`: caller-scoped capture of selected canonical
  propositions. It does not modify SemanticCore. Omitted propositions are
  explicitly unobserved, not false.
- `compare_situations(earlier, later)`: conservative comparison producing
  `SituationChange` records and retaining both observation records.
- `ChangeKind`: NEWLY_SUPPORTED, NO_LONGER_SUPPORTED, CONTRADICTED,
  VALUE_CHANGED, RELATION_CHANGED, UNRESOLVED, NOT_COMPARABLE, UNCHANGED.

Snapshots require timezone-aware timestamps and preserve observation time,
event time, and validity intervals separately. Different declared snapshot
scopes are rejected as NOT_COMPARABLE. The caller must use the scope field to
identify the relevant comparison domain (for example, a room and coordinate
frame); this batch does not perform geometric coordinate-frame conversion. A proposition missing from a later
snapshot is NOT_COMPARABLE, never treated as false or as proof of disappearance.
NO_LONGER_SUPPORTED means only that the later evidence assessment is no longer
SUPPORTED; it is not a negation or a claim that the world changed. CONTRADICTED
is reserved for an explicit canonical CONTRADICTED status. New support does not
promote a proposition or change its knowledge status.

A snapshot rejects duplicate proposition identities and competing values for
the same proposition signature rather than silently overwriting one. The
service is read-only and keeps evidence IDs linked to the canonical core.

Focused tests: `tests/knowledge/test_situation_model.py` contains 12 cases
covering timestamp separation, timezone validation, unknown IDs, omission
semantics, newly supported evidence, withdrawn support, structured value
changes, argument-role changes, ordering, incompatible scopes, read-only
behavior, and explicit contradiction. The user confirmed the focused, knowledge-subsystem, and full-project test
runs passed. WU-02 is marked validated.

### WU-03 — Spatial and quantitative constraints

Add only justified calculations over existing typed spatial and quantity data.
Every result carries rule, premises, units, coordinate frame, and derivation.

Acceptance:
- compatible-unit conversion and comparisons;
- reject incompatible units and frames;
- boundary/overlap tests for supported region geometry;
- no unsupported spatial conclusion from absent coordinates.

### WU-03 — Spatial and quantitative constraint reasoning

**Implemented in `eru/knowledge/world_constraints.py`.** This layer consumes
existing evidence-linked `QuantityMeasurement`, `SpatialPosition`, and
`SpatialRegion` records. It never creates canonical propositions or evidence.

Public operations:

- `compare_quantities(left, right)`: verifies matching physical dimensions,
  converts the right value into the left unit, and returns LESS_THAN, EQUAL,
  or GREATER_THAN.
- `distance_between(first, second)`: computes Euclidean distance for points
  with matching dimensionality and the exact same named coordinate frame.
  Compatible length units are converted into the first point's unit.
- `point_in_region(point, region)`: classifies a point as INSIDE, OUTSIDE,
  or BOUNDARY against an axis-aligned 2D/3D region.
- `compare_regions(first, second)`: classifies axis-aligned regions as
  OVERLAPS or DISJOINT. Touching faces/edges count as OVERLAPS.

Every result retains the source proposition/evidence IDs, calculation rule,
and relevant unit/frame. Unsupported units, incompatible dimensions,
different coordinate frames, and different spatial dimensionalities raise
explicit errors. No coordinate-frame transformation is guessed. These are
geometric calculations over the supplied records, not independent proof that
the measurements describe the real world. Their output is an assessment only,
not a proposition or promotion.

Focused tests: `tests/knowledge/test_world_constraints.py` contains 15 cases
covering compatible and incompatible quantity units, unit conversion, spatial
distance, frame and dimensionality rejection, inside/outside/boundary,
region overlap/disjoint, and provenance retention. Local execution remains
required before WU-03 can be marked validated.

### WU-04 — Causal reasoning boundary

Add a causal assessment service that can classify evidence and produce
provisional candidates. It must not promote causal propositions.

Acceptance:
- temporal precedence alone is not causal proof;
- correlation is not causation;
- reported attribution remains reported;
- a causal inference requires an explicit supported rule/mechanism and premises;
- alternatives and missing conditions remain visible.

### WU-05 — Learning and model revision

Add explicit review packets for new observations that match, extend, or
challenge existing world representations.

Acceptance:
- repeated observations preserve independence/provenance checks;
- conflicting evidence remains visible;
- a changed state does not rewrite historical state;
- candidate updates require explicit adjudication;
- all accepted changes are auditable.

## Non-goals for this workstream

- English translation or natural-language parsing.
- Replacing CBit or changing its component semantics.
- Building an unrestricted physics engine.
- Claiming human-like common sense from a small rule set.
- Treating every pattern as a law or causal mechanism.
- Automatically acting in an external environment.

## Verification policy

Each implementation batch must include focused tests, integration tests for the
existing SemanticCore and memory interfaces, and documentation of what is and
is not established. Test counts must be reported from actual execution; code
review alone is not a passing test result.


## Implementation status

### WU-01 — Read-only inspection layer (implemented; user-confirmed tests pass)

Added `eru.knowledge.world_understanding.WorldUnderstanding` with:

- `inspect_entity(concept_id)`: role-preserving relationships, proposition
  assessment/status, active evidence, derivations, typed quantity/spatial data,
  participating event frames, and explicit gaps.
- `inspect_proposition(proposition_id)`: evidence-preserving proposition view.
- `inventory()`: counts and lists for disconnected entities, propositions
  without active evidence, and unresolved propositions.

The service reads through SemanticCore APIs and does not write to the core,
promote claims, infer event occurrence, merge entities, or turn missing evidence
into negative evidence. Retracted evidence remains in the canonical history but
is omitted from active evidence views.

A focused test module was added at
`tests/knowledge/test_world_understanding.py`. It covers empty entities,
role preservation, event-frame caution, inventory gaps, active/retracted
evidence, read-only behavior, and unknown identities.

The user confirmed the focused, knowledge-subsystem, and full-project test
runs passed. WU-01 is marked validated.


### WU-02 implementation status

Implemented and committed on `reasoning/world-understanding-v2`. The API is
available from `eru.knowledge`. No automatic status transitions, proposition
promotion, event-occurrence inference, or writes to SemanticCore are performed.


### WU-03 implementation status

Implemented and committed on `reasoning/world-understanding-v3`. The user has
not yet confirmed local execution of the WU-03 tests. No causal inference,
coordinate-frame conversion, canonical proposition creation, or automatic
promotion is included.


### WU-04 — Causal assessment (implemented; local validation pending)

Implemented in `eru/knowledge/causal_reasoning.py`.

Public API:

- `CausalMechanism`: an explicitly reviewed mechanism proposal with exact
  cause/effect proposition IDs, named rule, description, required premise IDs,
  reviewer, reason, and optional context.
- `assess_causality(...)`: returns a `CausalAssessment` with a conservative
  classification, endpoint IDs, temporal ordering, evidence and premise IDs,
  alternative causes, gaps, and explanation.

Classifications:

- `INSUFFICIENT`
- `TEMPORAL_PRECEDENCE_ONLY`
- `CO_OCCURRENCE_ONLY`
- `REPORTED_ATTRIBUTION`
- `MECHANISM_BACKED_CANDIDATE`

Temporal precedence requires timezone-aware timestamps plus active evidence
records attached to both endpoint propositions. Evidence for only one endpoint
does not establish temporal ordering. Timestamps without those records remain
insufficient. A mechanism candidate is returned only when its endpoints and
context match and every declared premise has active evidence and a current
SUPPORTED assessment. This is still a candidate, never an established causal fact.
Reported claims remain reports. Co-observation and temporal precedence remain
non-causal evidence. Alternatives are retained. Naive timestamps, unknown
records, inactive evidence, invalid endpoints, and unsupported premises are
rejected or explicitly reported. No causal proposition, evidence, derivation,
or status is written to SemanticCore.

Temporal precedence is only classified when the caller supplies active evidence
for both endpoint observations; timestamps without endpoint evidence remain
insufficient. Mechanism endpoints cannot be reused as their own premises.

Focused tests: `tests/knowledge/test_causal_reasoning.py` contains 17 cases
covering temporal order, reversed/equal/naive times, co-occurrence, reported
attribution, endpoint validation, mechanism premise and context checks,
alternative causes, inactive evidence, and read-only behavior.

### WU-05 — Learning from new experiences (implemented; local validation pending)

Implemented in `eru/knowledge/world_learning.py`.

`WorldExperienceLearner.review(core, earlier, later)` builds an immutable
`ExperienceReviewPacket`. It uses the existing situation comparison and
canonical evidence records to identify candidate support changes, withdrawn
support, explicit contradictions, value/relationship changes, unresolved
changes, and new evidence without a detected state change.

Each `ExperienceRevisionCandidate` preserves previous and newly observed
evidence IDs, provenance-independence assessment, warnings, and the requirement
for adjudication. Independence is never inferred from different source labels
or separate evidence records: it remains UNKNOWN unless every evidence pair
has an explicit INDEPENDENCE_SUPPORTED provenance relation. Shared origins and explicit duplicate/derivation
relations are flagged as possibly dependent.

The review operation is read-only. It does not promote claims, create
propositions, rewrite historical observations, or mutate SemanticCore.
`adjudicate_status(...)` is a separate explicit operation that requires
actor="user" and a non-empty reason, then delegates to SemanticCore's audited
status-revision API. This preserves the existing authority boundary.

Focused tests: `tests/knowledge/test_world_learning.py` contains 10 cases
covering new support, shared-origin dependence, explicit independence,
unknown independence, challenge/withdrawal, omitted observations, incompatible
scopes, explicit user adjudication, reason validation, and evidence retention.

## World-understanding completion status

WU-01 through WU-05 are implemented on
`reasoning/world-understanding-v4`. WU-01, WU-02, and WU-03 were reported by
the user as passing in local focused/subsystem/full-suite runs. WU-04 and WU-05
have focused test modules committed, but their execution and the final full
suite remain pending local validation. Do not treat implementation or test
presence as a passing test result.
