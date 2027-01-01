# commonsense-rodent-adrenal-anatomy-017

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Protocol:** Transcriber Protocol v1
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Scope and counts

This batch stages 42 selected rodent adrenal structural propositions as DRAFT records. The source is the National Toxicology Program Rodent Ultrastructure Atlas. The page does not identify one species for every selected description, so scope is rodent-level and no rat-only or human/all-mammal generalization is made.

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 42 |
| CandidateEnvelope v2 records | 42 |
| Sources | 2 |
| Provenance links | 42 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [Adrenal Gland — Rodent Ultrastructure Atlas](https://ntp.niehs.nih.gov/atlas/us/endocrine-system/adrenal-gland), National Toxicology Program / NIEHS / NIH. Narrative and figure captions were used; no images are reproduced.
2. [NTP Web Policies — Copyright Information](https://ntp.niehs.nih.gov/support/policies). NTP states that website information is public domain unless a copyright is indicated; separately copyrighted images/media require permission.

## Encoding decisions

- All tuples use registered `HAS_PART` in whole-to-component direction.
- Coverage includes the adrenal capsule, cortex, medulla, the three cortical zones, selected cell classes, and selected organelles/surface structures.
- Envelopes use KIND scope, UNRESOLVED quantification, context `SOURCE_DEFINED_RODENT_ADRENAL_ANATOMY`, and `NOT_ADJUDICATED` truth status.
- The atlas is rodent-focused; the selected page does not support assigning a single species to all details.
- Comparative abundance, morphology, and variable-size descriptions remain in provenance rather than being strengthened into universal properties.
- Capillaries around cells and neural processes adjacent to cells are spatial observations and were not forced into HAS_PART.
- Hormone production/effects and physiological causation are excluded from this anatomy batch.

## Validation

- Batch-local structural validation: 42 candidate records, 42 envelopes, 2 sources, 42 provenance links, 4 unresolved records, 0 conflicts.
- Candidate/envelope IDs and CBit strings align; IDs/CBits unique within this batch; every CBit is a three-field HAS_PART tuple; all provenance references resolve.
- All 42 records remain DRAFT because the canonical CBit parser/runtime acceptance was not run. This follows the lifecycle gate; tuple shape alone is insufficient for CANDIDATE status.
- **Not run:** local Python tests, canonical parser/runtime ingestion, corpus-wide duplicate scan, factual adjudication.

**No candidate was promoted. Approved knowledge was not modified.**
