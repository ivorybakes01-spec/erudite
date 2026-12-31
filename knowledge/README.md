# Erudite Knowledge Workspace

This workspace is for source-backed candidate knowledge produced under [the Transcriber Protocol](../docs/knowledge/TRANSCRIBER_PROTOCOL.md).

## Current expansion tracks\n\n- [Common-sense knowledge expansion plan](../docs/knowledge/COMMONSENSE_EXPANSION_PLAN.md): a separate, source-audited programme for practical everyday knowledge, with explicit safeguards for genericity, modality, provenance, and relation mapping.
- [ConceptNet relation review policy](../docs/knowledge/CONCEPTNET_RELATION_POLICY.md): explicit allowlist and hold decisions; unknown relations are never automatically mapped.
- `eru.knowledge.conceptnet_base`: source-attributed ConceptNet index (schema v2 retains exact relation URIs).
- `eru.knowledge.candidate_envelope`: versioned semantic envelope preserving polarity, scope, quantification, context, modality, qualifiers, and source identity.
- `eru.knowledge.conceptnet_review_export`: bounded JSONL audit export; creates no candidate or approved records.\n\n## Separation

- `candidates/`: unapproved CBit propositions and their evidence records.
- `approved/`: governed knowledge accepted through a separate approval process. The Transcriber must never write here.
- `sources/`: source registry records.
- `reports/`: human-readable batch reports.
- `manifests/`: machine-readable batch manifests.

No candidate is approved merely because it is syntactically valid, well sourced, repeated by multiple sources, or committed to Git.

## Current status

The directory layout, source review gate, versioned semantic envelope, and bounded audit exporter now exist. The exporter requires a locally imported ConceptNet dump/index. A complete candidate-ingestion validator that checks envelope/CBit correspondence against the actual parser and storage architecture is still outstanding. No claim is made that a ConceptNet corpus has been imported or that candidate records have been generated.

## Batch naming

Use stable, descriptive batch IDs, for example `biology-cell-structure-001`. Keep each batch's candidate, source, unresolved, conflict, manifest, and report records traceable to that ID.
