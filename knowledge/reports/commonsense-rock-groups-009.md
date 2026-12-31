# commonsense-rock-groups-009

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Scope and counts

This batch records 34 geological rock classifications from NPS, USGS, USDA NRCS, and Arkansas Geological Survey educational/government references.

| Record | Count |
|---|---:|
| Candidate propositions | 34 |
| CandidateEnvelope v2 records | 34 |
| Sources | 5 |
| Provenance links | 34 |
| Unresolved items | 3 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. NPS, [How Rocks are Classified](https://www.nps.gov/subjects/geology/how-rocks-are-classified.htm).
2. NPS, [Igneous Rocks](https://www.nps.gov/subjects/geology/igneous.htm).
3. USGS, [Collecting Rocks](https://pubs.usgs.gov/gip/collect1/collectgip.html).
4. USDA NRCS, [Engineering Classification of Rock Materials](https://directives.nrcs.usda.gov/sites/default/files2/1720462105/Chapter%204%20-%20Engineering%20Classification%20of%20Rock%20Materials.pdf).
5. Arkansas Geological Survey, [Mineral and Rock Properties](https://geology.arkansas.gov/docs/pdf/education/RockandMineral_Info.pdf).

## Encoding decisions

- All candidates use documented `IS_A` triples only.
- All envelopes preserve POSITIVE, ASSERTED, KIND, EVERY, source-scoped context, and `NOT_ADJUDICATED` truth status.
- Taxonomic labels are retained as source-defined geological classifications; no material composition, part-whole, causal, or property relations are inferred.
- Three unresolved items explicitly track the need to audit `HAS_PART`, `HAS_SUBSTANCE`, and `HAS_ATTRIBUTE` before those relation families can be used.
- Rock taxonomy may vary in specialist contexts; these candidates are not asserted to be an exhaustive universal ontology.

## Validation

- Generated 34 unique candidate IDs, 34 unique CBit strings, 34 matching envelope IDs, 5 source IDs, and 34 provenance IDs.
- Each candidate references one provenance link; each provenance link resolves to one source and candidate.
- All tuples have the documented three-component `IS_A` form.
- All envelopes have the same CBit as their candidate record and truth status `NOT_ADJUDICATED`.
- **Not run:** cross-batch exact duplicate scan, local Python tests, canonical CBit parser/runtime ingestion tests, or factual adjudication.

**Approved knowledge was not modified.**
