# Erudite Knowledge Workspace

This workspace is for source-backed candidate knowledge produced under [the Transcriber Protocol](../docs/knowledge/TRANSCRIBER_PROTOCOL.md).

## Current expansion tracks\n\n- [Common-sense knowledge expansion plan](../docs/knowledge/COMMONSENSE_EXPANSION_PLAN.md): a separate, source-audited programme for practical everyday knowledge, with explicit safeguards for genericity, modality, provenance, and relation mapping.
- [ConceptNet relation review policy](../docs/knowledge/CONCEPTNET_RELATION_POLICY.md): explicit allowlist and hold decisions; unknown relations are never automatically mapped.\n\n## Separation

- `candidates/`: unapproved CBit propositions and their evidence records.
- `approved/`: governed knowledge accepted through a separate approval process. The Transcriber must never write here.
- `sources/`: source registry records.
- `reports/`: human-readable batch reports.
- `manifests/`: machine-readable batch manifests.

No candidate is approved merely because it is syntactically valid, well sourced, repeated by multiple sources, or committed to Git.

## Current status

The directory layout and record contracts are being established. Do not treat this README as evidence that a runtime database, validator, or ingestion tool already exists. Those require implementation and tests against the repository's actual CBit parser and storage architecture.

## Batch naming

Use stable, descriptive batch IDs, for example `biology-cell-structure-001`. Keep each batch's candidate, source, unresolved, conflict, manifest, and report records traceable to that ID.
