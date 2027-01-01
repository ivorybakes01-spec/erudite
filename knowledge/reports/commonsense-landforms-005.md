# commonsense-landforms-005

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Scope and counts

This batch records 20 natural landform and geographic-feature classifications from official NPS, BGS, and USGS references.

| Record | Count |
|---|---:|
| Candidate propositions | 20 |
| CandidateEnvelope v2 records | 20 |
| Sources | 5 |
| Provenance links | 20 |
| Unresolved items | 2 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. NPS, [Geologic Landforms](https://home.nps.gov/scbl/learn/nature/geologic-landforms.htm).
2. NPS, [Moving Rocks - Teachers](https://home.nps.gov/teachers/classrooms/moving-rocks.htm).
3. NPS, [Lesson 1 Landforms and New River Gorge](https://home.nps.gov/neri/learn/education/lesson-1-landforms-and-new-river-gorge.htm).
4. British Geological Survey, [Landforms](https://www.bgs.ac.uk/discovering-geology/geological-processes/landforms/).
5. USGS, [Alexandria Digital Library Feature Type Thesaurus](https://apps.usgs.gov/thesaurus/thesaurus-full.php?thcode=3).

## Encoding decisions

- All 20 candidates use documented `IS_A` with exactly three tuple components.
- All envelopes use POSITIVE, ASSERTED, KIND, EVERY, source-scoped context, and `NOT_ADJUDICATED` truth status.
- No size hierarchy, causal process, spatial relation, or part-whole relation was inferred.
- Mountain/hill/butte distinctions and the multiple senses of VOLCANO remain explicitly unresolved.

## Validation

- The previous 16 batches contained 495 unique CBits; candidate labels were reviewed against that corpus and no exact landform duplicate was identified.
- Candidate and envelope IDs, source IDs, provenance IDs, and all references were checked for consistency.
- All candidate tuples are documented `IS_A` triples.
- **Not run:** local Python tests, canonical CBit parser/runtime ingestion tests, or semantic adjudication.

**Approved knowledge was not modified.**
