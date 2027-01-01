# commonsense-rodent-kidney-anatomy-015

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Scope and counts

This batch transcribes 25 selected rodent kidney structural relationships from the U.S. National Toxicology Program's Nonneoplastic Lesion Atlas and Rodent Ultrastructure Atlas.

| Record | Count |
|---|---:|
| Candidate propositions | 25 |
| CandidateEnvelope v2 records | 25 |
| Sources | 2 |
| Provenance links | 25 |
| Unresolved items | 3 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [Kidney — Nonneoplastic Lesion Atlas](https://ntp.niehs.nih.gov/atlas/nnl/urinary-system/kidney), National Toxicology Program / NIEHS / NIH.
2. [Kidney — Rodent Ultrastructure Atlas](https://ntp.niehs.nih.gov/atlas/us/urinary-system/kidney), National Toxicology Program / NIEHS / NIH.

## Encoding decisions

- All CBits use registered `HAS_PART` in whole-to-component direction.
- Coverage includes rodent kidney gross landmarks, medullary regions, nephron segments, glomerular microstructures, proximal-tubule microvilli, renal-pelvis fornices and urothelium, and selected papillary structures.
- Envelope scope is `KIND`; quantification is `UNRESOLVED`; truth status remains `NOT_ADJUDICATED`.
- The source's rodent scope is explicit in candidate notes and envelope context. No human-specific or all-mammal generalization is made.
- Collecting ducts are kept distinct from the nephron; no nephron-to-collecting-duct edge is emitted.
- No toxicology, lesion, disease, diagnosis, treatment, medical-risk, physiological-process, or causal claims are encoded.

## Validation

- Generated 25 unique batch-local candidate IDs and CBit strings, 25 matching CandidateEnvelope v2 records, 2 sources, and 25 provenance links.
- Every candidate has one proposition-level provenance link; each link resolves to a candidate and source.
- Every CBit is a three-field `HAS_PART` tuple.
- Every envelope preserves `NOT_ADJUDICATED` and `UNRESOLVED` quantification.
- Three unresolved records preserve rodent-only scope, the collecting-duct/nephron boundary, and indistinct medullary-region boundaries.
- **Not run:** cross-batch duplicate scan, local Python tests, canonical CBit parser/runtime ingestion tests, or factual adjudication.

**Approved knowledge was not modified.**
