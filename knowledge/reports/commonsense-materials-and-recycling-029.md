# commonsense-materials-and-recycling-029

- **Branch:** `knowledge/everyday-world-beta-v1`
- **Date:** 2027-01-01
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Add connected everyday-world knowledge about Earth materials, mineral properties, municipal recycling material categories, and the high-level sequence of recycling operations. This batch deliberately combines object/material classifications with process-stage relationships rather than adding a disconnected vocabulary list.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 37 |
| CandidateEnvelope v2 records | 37 |
| Sources | 4 |
| Provenance links | 37 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [USGS — Earth Materials Scavenger Hunt Activity](https://www.usgs.gov/educational-resources/earth-materials-scavenger-hunt-activity) — Earth-material categories, sediment examples, and selected uses.
2. [USGS — Minerals 101](https://www.usgs.gov/science/science-explorer/minerals/minerals-101) — mineral definition, examples, internal structure, composition, and identifying properties.
3. [EPA — Standardized Terms for Materials Accepted by Municipal Recycling Programs](https://www.epa.gov/circulareconomy/standardized-terms-materials-accepted-municipal-recycling-programs) — municipal recycling material categories.
4. [EPA — The U.S. Recycling System](https://www.epa.gov/circulareconomy/us-recycling-system) — collection, processing, and remanufacturing sequence.

## Encoding decisions

- Uses only registered `IS_A`, `HAS_PART`, `HAS_PROPERTY`, and `BEFORE`.
- `ROCK HAS_PART MINERAL` is marked SOME, reflecting “one or more minerals”; it does not imply that every rock contains every mineral.
- Mineral property records name property categories, not universal property values.
- Municipal recycling categories are scoped to EPA terminology. They do not assert that every local programme accepts each material.
- The recycling sequence is the EPA's high-level process model; commodity and locality variation is retained.
- No `MADE_OF`, `USED_FOR`, `RECYCLED_INTO`, or other unregistered predicates were invented.

## Unresolved items

1. Broad Earth-material grouping may require more precise subdomains.
2. “Clay” has sediment and mineral-related senses.
3. Local recycling acceptance varies; category membership is not a local service guarantee.
4. Government-source reuse is likely but third-party embedded media/rights have not been independently cleared.

## Validation

- Batch-local structural validation performed against the re-fetched source files and the relation registry.
- Checked JSONL parseability, unique candidate/provenance IDs, unique CBits, envelope/candidate alignment, three-field tuple shape, registered relation names, source/provenance resolution, DRAFT-only lifecycle, and manifest count consistency.
- **Canonical CBit parser acceptance:** NOT RUN.
- **Local Python test suite:** NOT RUN.
- **Corpus-wide duplicate scan:** NOT RUN.
- **Factual adjudication and source-rights clearance:** NOT RUN.

**All 37 candidates remain DRAFT. No candidate was promoted. Approved knowledge was not modified.**
