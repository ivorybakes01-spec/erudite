# commonsense-cloud-formation-032

- **Branch:** `knowledge/actions-events-beta-v1`
- **Date:** 2027-01-01
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Expand the physical-process knowledge behind cloud formation and precipitation. This batch does not repeat the basic water-cycle taxonomy; it adds a source-backed mechanism linking rising air, expansion, cooling, saturation, condensation nuclei, droplet formation, cloud growth/dissipation, droplet coalescence, and precipitation.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 31 |
| CandidateEnvelope v2 records | 31 |
| Sources | 4 |
| Provenance links | 31 |
| Unresolved items | 5 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [NOAA — How Clouds Form](https://www.noaa.gov/jetstream/clouds/how-clouds-form) — condensation nuclei, rising-air expansion and cooling, saturation, droplet formation, cloud growth and dissipation.
2. [NOAA NESDIS / NASA JPL — What Is Humidity?](https://www.nesdis.noaa.gov/about/k-12-education/atmosphere/what-humidity) — humidity, dew point, droplet coalescence, and precipitation.
3. [NOAA — The Water Cycle](https://www.noaa.gov/education/resource-collections/freshwater/water-cycle) — phase changes and precipitation context.
4. [National Weather Service — Weather Education](https://www.weather.gov/jkl/education) — cloud droplets, ice crystals, and fog definition.

## Encoding decisions

- Uses only registered `IS_A`, `HAS_PART`, `CAUSES`, `BEFORE`, and `CAN`.
- Cloud composition uses SOME quantification because clouds vary between liquid droplets, ice crystals, or both.
- Condensation-nucleus examples use CAN rather than universal membership.
- Causal candidates preserve conditional boundaries in source notes and unresolved records.
- No unregistered predicates or numeric constants were introduced.
- No practical experiments, forecasting instructions, or industrial procedures are included.

## Unresolved

1. Bare causal triples cannot fully represent the conditional balance of condensation and evaporation.
2. Cloud composition varies by temperature and cloud type.
3. Condensation-nucleus examples are capabilities, not universal particle behavior.
4. Dew point and fog definitions need richer measurement/contact semantics for complete representation.
5. Source-level rights review remains separate from factual validation.

## Validation

- Batch-local structural validation checked JSONL parseability, unique IDs/CBits, candidate-envelope alignment, registered relations, tuple arity, provenance/source resolution, DRAFT lifecycle, and manifest consistency.
- **Canonical CBit parser acceptance:** NOT RUN.
- **Local Python test suite:** NOT RUN.
- **Corpus-wide duplicate scan:** NOT RUN.
- **Factual adjudication and source-rights clearance:** NOT RUN.

**All 31 candidates remain DRAFT. No candidate was promoted. Approved knowledge was not modified.**
