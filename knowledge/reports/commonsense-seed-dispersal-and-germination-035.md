# commonsense-seed-dispersal-and-germination-035

- **Branch:** `knowledge/living-world-beta-v1`
- **Date:** 2027-01-01
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Complete another portion of the plant life-cycle model by connecting seed dispersal, dormancy, germination, and seedling emergence. The batch emphasizes species variation and explicitly preserves vivipary as an exception to the usual dispersal-before-establishment pathway.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 25 |
| CandidateEnvelope v2 records | 25 |
| Sources | 3 |
| Provenance links | 25 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [NPS — Plant Adaptations](https://www.nps.gov/teachers/classrooms/plant-adaptations.htm) — wind, water, external animal attachment, and internal animal-assisted seed dispersal.
2. [USDA Forest Service — Seed Germination and Sowing Options](https://www.fs.usda.gov/rm/pubs_series/wo/wo_ah732/wo_ah732_163_183.pdf) — dormancy, species-specific environmental factors, and germination.
3. [USDA Forest Service — Seed Biology](https://www.fs.usda.gov/nsl/Wpsm/Chapter1.pdf) — seed dormancy and vivipary.

## Encoding decisions

- Uses only registered `IS_A`, `CAN`, `REQUIRES`, `CAUSES`, and `BEFORE`.
- Dispersal mechanisms use separate classes and capabilities; not all plants use every mechanism.
- Germination requirements are species-dependent. Light and temperature are represented as influences, not universal fixed requirements.
- Vivipary is preserved as an exception in which germination can precede dispersal.
- No seed-treatment, chemical, heat, mechanical, equipment, or sowing instructions are transcribed.
- No candidate promotions or approved knowledge writes.

## Unresolved

1. Dispersal mechanisms vary and may overlap.
2. Germination requirements vary by species and habitat.
3. Vivipary is an exception to the common life-cycle sequence.
4. Source-level rights review remains separate; practical procedures in the USDA manual are excluded.

## Validation

- Batch-local structural validation checked JSONL parseability, unique IDs/CBits, candidate-envelope alignment, registered relations, tuple arity, provenance/source resolution, DRAFT lifecycle, and manifest consistency.
- **Canonical CBit parser acceptance:** NOT RUN.
- **Local Python test suite:** NOT RUN.
- **Corpus-wide duplicate scan:** NOT RUN.
- **Factual adjudication and source-rights clearance:** NOT RUN.

**All 25 candidates remain DRAFT. No candidate was promoted. Approved knowledge was not modified.**
