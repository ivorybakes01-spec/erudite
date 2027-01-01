# commonsense-human-organ-systems-010

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; all OpenStax-derived records are NEEDS_REVIEW pending source-rights review; no promotion or approved-store write.

## Scope and counts

This batch transcribes the component lists in OpenStax Anatomy and Physiology Figures 1.4 and 1.5. It records 38 whole-to-component relations across eleven human organ systems.

| Record | Count |
|---|---:|
| Candidate propositions | 38 |
| CandidateEnvelope v2 records | 38 |
| Sources | 2 |
| Provenance links | 38 |
| Unresolved scope notes | 2 |
| Conflict sets | 0 |
| NEEDS_REVIEW lifecycle records | 38 |
| Promotions | 0 |

## Sources

1. OpenStax, [1.2 Structural Organization of the Human Body](https://openstax.org/books/anatomy-and-physiology/pages/1-2-structural-organization-of-the-human-body), Figures 1.4 and 1.5.
2. Khan Academy, [Tissues, organs, & organ systems](https://www.khanacademy.org/science/biology/principles-of-physiology/modal/a/tissues-organs-organ-systems), used as corroborating educational context.

## Encoding decisions

- The relation registry defines `HAS_PART` as whole-to-component, inverse to `PART_OF`. Each tuple follows that direction: organ system first, listed component second.
- OpenStax explicitly warns that assignment of organs to systems can be imprecise and that many organs contribute to more than one system. Accordingly, memberships are not treated as exclusive.
- Only components explicitly listed in the cited figures are represented. No exhaustive inventory, deeper anatomical hierarchy, tissue/cell composition, physiology, or medical conclusion is inferred.
- All candidates remain `NOT_ADJUDICATED` and isolated.

## Validation

- Generated 38 unique candidate IDs and CBit strings, 38 matching envelopes, 2 source IDs, and 38 provenance IDs.
- Every candidate references one provenance link; every provenance link resolves to a candidate and source.
- All tuples have three components and use registered `HAS_PART` with the documented whole-to-component direction.
- All envelopes preserve the candidate CBit and fixed truth status `NOT_ADJUDICATED`.
- **Not run:** cross-batch exact duplicate scan, local Python tests, canonical CBit parser/runtime ingestion tests, or factual adjudication.

**Approved knowledge was not modified.**


## Source-rights hold

OpenStax's page notice states that its material may not be used to train language models or ingested into LLM offerings without prior written permission. All 38 candidates in this batch were derived from an OpenStax source and have been moved to `NEEDS_REVIEW`. This is a precautionary source-rights hold, not a factual rejection. The affected candidates must not be promoted or ingested until written permission is confirmed or their provenance is replaced with sources whose terms permit Erudite's intended use. See unresolved item `commonsense-human-organ-systems-010-u003`.
