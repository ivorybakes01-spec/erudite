# commonsense-human-respiratory-anatomy-012

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; all OpenStax-derived records are NEEDS_REVIEW pending source-rights review; no promotion or approved-store write.

## Scope and counts

This batch transcribes 31 source-explicit structural relationships from OpenStax Anatomy and Physiology 2e sections 22.1 and 22.2.

| Record | Count |
|---|---:|
| Candidate propositions | 31 |
| CandidateEnvelope v2 records | 31 |
| Sources | 2 |
| Provenance links | 31 |
| Unresolved items | 2 |
| Conflict sets | 0 |
| NEEDS_REVIEW lifecycle records | 31 |
| Promotions | 0 |

## Sources

1. OpenStax, [22.1 Organs and Structures of the Respiratory System](https://openstax.org/books/anatomy-and-physiology-2e/pages/22-1-organs-and-structures-of-the-respiratory-system).
2. OpenStax, [22.2 The Lungs](https://openstax.org/books/anatomy-and-physiology-2e/pages/22-2-the-lungs).

## Encoding decisions

- All CBits use registered `HAS_PART` in whole-to-component direction.
- Includes nasal cavity structures, the three named pharyngeal divisions, tracheal structures, side-specific lung lobes, generic bronchopulmonary segments and pulmonary lobules, pleural layers, and alveolar structures.
- Generic source-level classes are retained where the textbook describes a class or cluster rather than enumerating individual members.
- Quantification is `UNRESOLVED`; no universal invariance across individual anatomy is asserted.
- No airflow sequence, physiological function, gas-exchange mechanism, blood supply, innervation, disease, or medical claim is encoded.
- The sources are not exhaustive anatomical inventories.

## Validation

- Generated 31 unique candidate IDs and CBit strings, 31 matching CandidateEnvelope v2 records, 2 sources, and 31 provenance links.
- Every candidate has one provenance link; every provenance link resolves to a candidate and source.
- Every CBit is a three-field `HAS_PART` tuple.
- Every envelope preserves `NOT_ADJUDICATED` and `UNRESOLVED` quantification.
- Two unresolved records preserve non-exhaustive scope and generic anatomical terminology.
- **Not run:** cross-batch duplicate scan, local Python tests, canonical CBit parser/runtime ingestion tests, or factual adjudication.

**Approved knowledge was not modified.**


## Source-rights hold

OpenStax's page notice states that its material may not be used to train language models or ingested into LLM offerings without prior written permission. All 31 candidates in this batch were derived from OpenStax and have been moved to `NEEDS_REVIEW`. This is a precautionary source-rights hold, not a factual rejection. These candidates must not be promoted or ingested until written permission is confirmed or their provenance is replaced with sources whose terms permit Erudite's intended use. See unresolved item `commonsense-human-respiratory-anatomy-012-u003`.
