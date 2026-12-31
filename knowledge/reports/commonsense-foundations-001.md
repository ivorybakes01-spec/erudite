# Common Sense Foundations 001 — Manual Transcription Report

- **Batch:** `commonsense-foundations-001`
- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Protocol:** Transcriber Protocol v1
- **Status:** Candidate knowledge only; no promotion.

## Purpose

Start a manually curated common-sense foundation corpus. This is deliberately not an automatically generated knowledge dump. Each proposition was individually selected and written from a specific source passage, then normalized only to the repository's documented `IS_A` relation.

## Scope and counts

| Area | Candidates |
|---|---:|
| Biological domain classifications | 5 |
| Water-cycle process classifications | 12 |
| Precipitation types | 3 |
| Solar-system object classifications | 13 |
| USDA MyPlate food-group classifications | 7 |
| **Total** | **40** |

- Sources: **6**
- Provenance links: **40**
- Version-2 semantic envelopes: **40**
- Unresolved encoding gaps: **4**
- Conflict sets: **0**
- Candidate lifecycle records: **40 CANDIDATE**
- Promotions: **0**

## Source basis

1. OpenStax, *4.1 Studying Cells*: animals, plants, and fungi classified as eukaryotes.
2. OpenStax, *Concepts of Biology*, Chapter 13 introduction: Bacteria and Archaea classified as prokaryotic domains.
3. U.S. Geological Survey, *Water Cycle*: water-cycle process vocabulary and precipitation forms.
4. NOAA, *The Water Cycle*: deposition as direct transition from water vapor to ice.
5. NASA, *Solar System: Facts*: star, planets, dwarf planets, natural satellites, comets, and asteroids.
6. USDA Food and Nutrition Service, *Meet MyPlate*: the five MyPlate food groups and the explicitly overlapping classification of beans.

## Manual transcription decisions

- Every CBit was authored as an individual candidate; no source corpus was imported or auto-converted.
- Each candidate has a separate version-2 semantic envelope: ASSERTED, POSITIVE, KIND, EVERY, and NOT_ADJUDICATED. These fields preserve the intended universal category-membership reading without declaring truth.
- The five MyPlate groups are explicitly scoped to the USDA framework. They are not treated as universal scientific taxonomy.
- Beans are represented in both relevant MyPlate groupings because the USDA source explicitly says so.
- Pluto is classified as a dwarf planet, not as one of the eight planets.
- The water-cycle entries classify processes; they do not encode causal or state-change claims.
- Biological classifications are intentionally high-level and are not a complete taxonomy.

## Unresolved rather than guessed

Four source statements were deliberately not forced into `IS_A`:
- solar energy causing evaporation;
- condensation producing droplets/clouds;
- planets and moons orbiting other bodies;
- organisms being composed of cells.

These require reviewed causal, state-change, orbit, or part-whole semantics. The Transcriber has not invented those predicates.

## Validation performed

- 40 candidate IDs are unique within this batch.
- 40 CBit strings are unique within this batch.
- Every candidate has exactly one provenance link.
- Every provenance link resolves to one of the six registered sources and one candidate.
- All 40 propositions use the documented three-component `IS_A` structure.
- All 40 semantic envelopes have matching candidate IDs and preserve KIND + EVERY, POSITIVE polarity, and NOT_ADJUDICATED truth status.
- All lifecycle states are `CANDIDATE`.
- No conflict records or approved-store writes were created.

## Validation not performed

- No local Python test suite was executed.
- No runtime `CandidateEnvelope.from_dict()`, CBit parser, or ingestion validation was executed.
- These checks establish manually reviewed record structure and referential integrity only; they do not establish factual truth or runtime acceptance.

**No candidate was promoted.**
