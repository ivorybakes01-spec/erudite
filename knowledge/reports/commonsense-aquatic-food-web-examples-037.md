# commonsense-aquatic-food-web-examples-037

- **Branch:** `knowledge/living-world-beta-v1`
- **Date:** 2027-01-01
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Add concrete, source-scoped feeding relationships from NOAA's Gulf of Maine food-web diagram and a Pacific kelp-forest trophic-cascade example. These are instance/example facts, not universal claims about every organism of the named kind.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 18 |
| CandidateEnvelope v2 records | 18 |
| Sources | 1 |
| Provenance links | 18 |
| Unresolved items | 3 |
| Conflict sets | 0 |
| Promotions | 0 |

## Source

[NOAA — Aquatic Food Webs](https://www.noaa.gov/education/resource-collections/marine-life/aquatic-food-webs), Gulf of Maine food-web diagram and Pacific kelp-forest trophic-cascade example.

## Encoding decisions

- Uses only registered `DOES` and `CAUSES`.
- Feeding relationships use INSTANCE scope and SOME quantification, tied to the named source example.
- Gulf of Maine relationships are not generalized to all populations or life stages.
- Sea otter removal and kelp decline are encoded as a named historical ecological example, not a universal causal rule.
- No animal-handling, hunting, or population-control guidance is included.

## Unresolved

1. Diet relationships vary by region, season, population, and life stage.
2. The sea-otter trophic cascade is a specific ecosystem example.
3. Source-level rights review remains separate; no third-party media is reused.

## Validation

- Batch-local structural validation checked JSONL parseability, unique IDs/CBits, candidate-envelope alignment, registered relations, tuple arity, provenance/source resolution, DRAFT lifecycle, and manifest consistency.
- **Canonical CBit parser acceptance:** NOT RUN.
- **Local Python test suite:** NOT RUN.
- **Corpus-wide duplicate scan:** NOT RUN.
- **Factual adjudication and source-rights clearance:** NOT RUN.

**All 18 candidates remain DRAFT. No candidate was promoted. Approved knowledge was not modified.**


## Envelope scope correction

The 18 species-level feeding and ecological interaction propositions use `KIND` scope with `SOME` quantification. The earlier `INSTANCE` scope value was not part of the canonical semantic enum and did not describe individual organism records. Candidate CBits, source excerpts, quantification, IDs, statuses, and provenance remain unchanged.
