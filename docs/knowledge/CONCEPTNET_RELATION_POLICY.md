# ConceptNet relation review policy v1

**Status:** Conservative import gate; not an approval policy and not a truth classifier.

ConceptNet assertions are source-attributed statements. The upstream edge format provides an assertion URI, relation, endpoints, and metadata including sources, dataset, license, and weight. Weight is source metadata, not a calibrated probability or truth score. See the [ConceptNet edge format](https://github.com/commonsense/conceptnet5/wiki/Edges) and [relation definitions](https://github.com/commonsense/conceptnet5/wiki/Relations).

## Current policy

Only a narrow relation set is eligible for transcription. Unknown relations default to HOLD. A relation name is never converted to an Eru predicate merely by uppercasing it.

| ConceptNet relation | Decision | Eru predicate | Direction | Reason |
|---|---|---|---|---|
| IsA | Candidate eligible | IS_A | Preserve | Defined as subtype/instance membership: every A is a B. Semantic frame must carry KIND + EVERY. |
| PartOf | Hold | — | Review | Part-to-whole direction must be reconciled with Eru's HAS_PART convention before inversion. |
| HasA | Hold | — | Review | Mixes inherent parts and socially constructed possession. |
| UsedFor | Hold | — | Preserve | Needs a documented function/purpose predicate and scope. |
| CapableOf | Hold | — | Preserve | Means what A can typically do; not actual occurrence or universal capability. |
| AtLocation | Hold | — | Review | Mixes typical and inherent location and has interpretation-dependent direction. |
| Causes | Hold | — | Preserve | ConceptNet defines typical causation; cannot be strengthened to an exceptionless law. |
| HasProperty | Hold | — | Preserve | Often generic or context-dependent. |
| HasPrerequisite | Hold | — | Preserve | Needs explicit direction and necessity semantics. |
| HasSubevent / HasFirstSubevent / HasLastSubevent | Hold | — | Review | Event decomposition and ordering need explicit contracts. |
| CreatedBy | Hold | — | Review | Agent/process distinctions and inverse direction need modelling. |
| Any unlisted relation | Hold | — | Review | No reviewed mapping exists. |

## Candidate eligibility requirements

An assertion is only marked candidate-eligible when its relation has an explicit reviewed mapping, its assertion URI and both endpoint URIs are present, and source metadata identifies a source list or dataset. The v2 ConceptNet index now stores the exact relation URI alongside the normalized predicate. The audit output preserves the assertion URI, exact relation URI, endpoint URIs, source metadata, and source weight. It remains NOT_ADJUDICATED.

This gate does not itself create a candidate CBit. The candidate-record contract currently stores a CBit string but does not yet carry canonical SemanticCore fields (polarity, scope, quantification, context) as required structured data. Therefore IsA eligibility is only mapping eligibility, not permission to import until the candidate envelope preserves those fields and the actual parser/schema accepts the result.

## Genericity and defeasibility

ConceptNet describes several relations as typical: CapableOf, AtLocation, Causes, HasProperty, and others. The SemanticCore already has Scope.KIND, Quantification.GENERIC, and frequency/prevalence qualifiers. These are not interchangeable:

- GENERIC records a generalization with exceptions.
- EVERY records universal quantification.
- USUALLY is a qualitative frequency qualifier, not a probability.
- MOSTLY is a prevalence qualifier, not a truth score.
- ConceptNet edge weight is source metadata, not any of the above.

The current CBit text format does not serialize the complete canonical proposition envelope. Do not force a generic assertion into a bare triple and lose its qualification. Until a versioned candidate envelope is implemented, generic assertions remain on hold.

Defeasible reasoning is exception-permitting: a conclusion may be supported by typical premises without being deductively guaranteed. See the [Stanford Encyclopedia of Philosophy overview](https://plato.stanford.edu/entries/reasoning-defeasible/).

## Implementation

- `eru/knowledge/candidate_envelope.py` defines strict envelope version 2; it preserves semantic qualifiers and source identity without assigning truth.
- `eru/knowledge/conceptnet_base.py` uses index version 2 and stores the exact `/r/...` relation URI in addition to its normalized predicate.
- `eru/knowledge/conceptnet_review_export.py` exports bounded, deduplicated JSONL audit records. It creates zero candidate and approved records.

- eru/knowledge/conceptnet_policy.py contains the explicit relation gate.
- tests/knowledge/test_conceptnet_policy.py tests direction, unknown relations, genericity safeguards, and provenance retention.
- review_assertion() emits an audit record only. It does not write candidates, approved knowledge, or beliefs.

## Next required engineering work

1. Validate envelope/CBit correspondence through the actual parser and SemanticCore constructor.
2. Run the bounded exporter against a locally imported index and review its source/provenance output.
3. Acquire/index the source dump and run a small, audited pilot.
4. Implement parser/schema-backed candidate validation before writing any candidate batch.
5. Only then transcribe high-quality candidate batches, starting with physical objects and everyday activities.
