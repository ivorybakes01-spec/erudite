# commonsense-earthsystems-004

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Scope

This batch adds NOAA's ten basic cloud-type classifications and USGS educational classifications for watershed features, flowing surface water, surface water, groundwater, and aquifers. It deliberately avoids turning descriptive properties, predicted weather, synonymy, or formation explanations into unsupported predicates.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions | 20 |
| CandidateEnvelope v2 records | 20 |
| Sources | 5 |
| Provenance links | 20 |
| Unresolved items | 3 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. NOAA, [Ten Basic Clouds](https://www.noaa.gov/jetstream/clouds/ten-basic-clouds) — official cloud taxonomy reference grounded in the WMO International Cloud Atlas.
2. NOAA NESDIS, [Types of Clouds](https://www.nesdis.noaa.gov/about/k-12-education/atmosphere/types-of-clouds) — K–12 cloud descriptions.
3. USGS, [Watersheds and Drainage Basins](https://www.usgs.gov/water-science-school/science/watersheds-and-drainage-basins/) — watershed and drainage-divide definitions.
4. USGS, [Rivers, Streams, and Creeks](https://www.usgs.gov/water-science-school/science/rivers-streams-and-creeks) — flowing surface water, lakes, and reservoirs.
5. USGS, [Groundwater Basics](https://www.usgs.gov/mission-areas/water-resources/science/groundwater-basics) — groundwater and aquifer definitions.

## Encoding decisions

- All candidates use only documented `IS_A` and three-component tuples.
- CandidateEnvelope v2 records use POSITIVE, ASSERTED, KIND, EVERY, source-scoped context, and `NOT_ADJUDICATED` truth status.
- The labels are manually normalized; the propositions remain candidates, not approved facts.
- The watershed/drainage-basin synonym, stream-size hierarchy, and reservoir subtype/formation issues remain unresolved.

## Validation

- Cross-batch comparison was run against all 15 existing candidate proposition files (475 existing CBits); no exact duplicates were found in this batch.
- Candidate IDs, envelope IDs, provenance IDs, and source IDs were checked for uniqueness and referential integrity.
- All 20 candidate predicates are documented `IS_A`; all tuples have subject, predicate, and object.
- Structural validation does not establish factual truth or runtime parser acceptance.
- **Not run:** local Python tests, canonical CBit parser/runtime ingestion tests, or semantic adjudication.

**Approved knowledge was not modified.**
