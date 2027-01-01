# commonsense-plant-groups-007

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Scope and counts

This batch adds 46 source-backed land-plant classifications, from major land-plant divisions through selected seedless plants, gymnosperms, and flowering-plant groups.

| Record | Count |
|---|---:|
| Candidate propositions | 46 |
| CandidateEnvelope v2 records | 46 |
| Sources | 7 |
| Provenance links | 46 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. OpenStax, [25.1 Early Plant Life](https://openstax.org/books/biology-2e/pages/25-1-early-plant-life).
2. OpenStax, [25.3 Bryophytes](https://openstax.org/books/biology-2e/pages/25-3-bryophytes).
3. OpenStax, [25.4 Seedless Vascular Plants](https://openstax.org/books/biology-2e/pages/25-4-seedless-vascular-plants).
4. OpenStax, [26.1 Evolution of Seed Plants](https://openstax.org/books/biology-2e/pages/26-1-evolution-of-seed-plants).
5. OpenStax, [26.2 Gymnosperms](https://openstax.org/books/biology-2e/pages/26-2-gymnosperms).
6. OpenStax, [26.3 Angiosperms](https://openstax.org/books/biology-2e/pages/26-3-angiosperms).
7. OpenStax, [30. Introduction](https://openstax.org/books/biology-2e/pages/30-introduction).

## Encoding decisions

- All candidates use documented `IS_A` with exactly three tuple components.
- CandidateEnvelope v2 records use ASSERTED, POSITIVE, KIND, EVERY, source-defined classification context, and `NOT_ADJUDICATED` truth status.
- Every candidate is tied to a direct source locator; no transitive parentage is inferred.
- The source's distinction between club mosses (lycophytes) and true mosses (bryophytes) is preserved.
- Gymnosperm and eudicot classifications remain source-scoped; no unsupported monophyly claim is made.

## Unresolved items

1. Gymnosperm monophyly and phylogenetic relationships are presented as unsettled in the cited textbook.
2. Eudicots are described as polyphyletic; the grouping is not asserted as a monophyletic clade.
3. The common name club moss is lexically misleading and must not be confused with bryophyte mosses.
4. Monocot/eudicot trait-based identification has exceptions; only explicit textbook examples are classified.

## Validation

- Existing corpus review found only the broad plant classifications already present; none of the 46 exact CBit strings duplicated an existing proposition.
- Candidate/envelope correspondence, unique IDs, source/provenance references, tuple shape, and documented predicate use were checked.
- All candidates remain CANDIDATE; no promotions or approved-store writes occurred.
- **Not run:** local Python tests, canonical CBit parser/runtime ingestion tests, or semantic adjudication.

**Approved knowledge was not modified.**
