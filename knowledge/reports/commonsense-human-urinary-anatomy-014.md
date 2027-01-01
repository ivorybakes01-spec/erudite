# commonsense-human-urinary-anatomy-014

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Scope and counts

This batch transcribes 11 selected source-explicit structural relationships from U.S. National Institutes of Health and National Library of Medicine sources.

| Record | Count |
|---|---:|
| Candidate propositions | 11 |
| CandidateEnvelope v2 records | 11 |
| Sources | 4 |
| Provenance links | 11 |
| Unresolved items | 3 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [Your Kidneys & How They Work](https://www.niddk.nih.gov/health-information/kidney-disease/kidneys-how-they-work) — National Institute of Diabetes and Digestive and Kidney Diseases (NIDDK), National Institutes of Health.
2. [Urinary Tract Imaging](https://www.niddk.nih.gov/health-information/diagnostic-tests/urinary-tract-imaging) — National Institute of Diabetes and Digestive and Kidney Diseases (NIDDK), National Institutes of Health.
3. [Glomerulus and nephron](https://www.medlineplus.gov/ency/imagepages/19932.htm) — MedlinePlus, U.S. National Library of Medicine.
4. [Kidney Tubules — Medical Subject Headings (MeSH)](https://www.ncbi.nlm.nih.gov/mesh/D007684) — U.S. National Library of Medicine.

## Encoding decisions

- All CBits use registered `HAS_PART` in whole-to-component direction.
- The batch adds urinary-tract organ membership, kidney/nephron structure, and source-defined proximal/loop/distal kidney-tubule components.
- Envelope scope is `KIND`; quantification is `UNRESOLVED`; truth status remains `NOT_ADJUDICATED`.
- The NLM MeSH tubule list is retained as controlled-vocabulary-scoped terminology, not a universal anatomical ontology.
- Collecting-duct inclusion is held unresolved because anatomical references differ on whether collecting ducts belong to the nephron proper.
- Gross kidney subdivisions and coverings are held for a better-sourced dedicated batch.
- No urine-formation process, blood-flow, hormone, pathology, diagnosis, treatment, or medical-risk claims are encoded.

## Validation

- Generated 11 unique batch-local candidate IDs and CBit strings, 11 matching CandidateEnvelope v2 records, 4 sources, and 11 provenance links.
- Every candidate has one proposition-level provenance link; each link resolves to a candidate and source.
- Every CBit is a three-field `HAS_PART` tuple.
- Every envelope preserves `NOT_ADJUDICATED` and `UNRESOLVED` quantification.
- Three unresolved records preserve the collecting-duct terminology boundary, incomplete gross-anatomy coverage, and sex-specific subdivision scope.
- **Not run:** cross-batch duplicate scan, local Python tests, canonical CBit parser/runtime ingestion tests, or factual adjudication.

**Approved knowledge was not modified.**
