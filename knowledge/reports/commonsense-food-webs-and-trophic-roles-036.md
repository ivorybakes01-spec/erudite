# commonsense-food-webs-and-trophic-roles-036

- **Branch:** `knowledge/living-world-beta-v1`
- **Date:** 2027-01-01
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Add ecosystem-level relationship knowledge beyond animal and plant taxonomies: food chains and food webs, trophic roles, feeding categories, decomposition, nutrient recycling, and conditional trophic cascades.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 27 |
| CandidateEnvelope v2 records | 27 |
| Sources | 3 |
| Provenance links | 27 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [NOAA — Aquatic Food Webs](https://www.noaa.gov/education/resource-collections/marine-life/aquatic-food-webs) — trophic levels, producers, consumers, consumer types, scavengers, detritivores, decomposition, and trophic cascades.
2. [NPS — Spinning a Food Web](https://www.nps.gov/teachers/classrooms/food-webs.htm) — ecological interdependence and species-removal effects.
3. [NPS — Food Chains](https://www.nps.gov/teachers/classrooms/food-chain.htm) — food-chain, producer, consumer, decomposer, predator, and prey definitions.

## Encoding decisions

- Uses only registered `IS_A`, `HAS_PART`, `DOES`, `CAUSES`, and `CAN`.
- Trophic roles and feeding categories are distinguished; omnivores may occupy multiple levels.
- Scavengers, detritivores, and decomposers are not treated as synonyms.
- Food webs are models of interconnected feeding relationships, not exhaustive representations of all ecological interactions.
- Predator-removal and trophic-cascade records use CAN because outcomes depend on ecosystem context.
- No species-specific predation, hunting, or animal-handling content is included.

## Unresolved

1. Trophic roles vary with diet and ecosystem context.
2. Scavengers, detritivores, and decomposers require careful distinctions.
3. Trophic cascades are conditional and ecosystem-specific.
4. Source-level rights review remains separate.

## Validation

- Batch-local structural validation checked JSONL parseability, unique IDs/CBits, candidate-envelope alignment, registered relations, tuple arity, provenance/source resolution, DRAFT lifecycle, and manifest consistency.
- **Canonical CBit parser acceptance:** NOT RUN.
- **Local Python test suite:** NOT RUN.
- **Corpus-wide duplicate scan:** NOT RUN.
- **Factual adjudication and source-rights clearance:** NOT RUN.

**All 27 candidates remain DRAFT. No candidate was promoted. Approved knowledge was not modified.**
