# commonsense-plant-processes-and-reproduction-034

- **Branch:** `knowledge/living-world-beta-v1`
- **Date:** 2027-01-01
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Add living-world process knowledge that connects plant inputs, photosynthesis outputs, flower structures, pollination mechanisms, and flowering-plant reproductive outcomes. This is not a broad plant taxonomy batch; it captures processes and relationships needed to reason about biological events.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 35 |
| CandidateEnvelope v2 records | 35 |
| Sources | 3 |
| Provenance links | 35 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [NASA — Photosynthesis STEMonstration Classroom Connection](https://www.nasa.gov/wp-content/uploads/2023/08/photosynthesis-cc-ngs-082823.pdf) — simplified photosynthesis inputs and outputs.
2. [NPS — Flowering Plant Reproduction in the Tallgrass Prairie](https://www.nps.gov/teachers/classrooms/flowering-plant-reproduction.htm) — flower structures, pollen movement, fertilization, and seed/fruit development.
3. [NPS — About Pollinators](https://www.nps.gov/subjects/pollinators/what-is-a-pollinator.htm) — animal, wind, water, and self-pollination mechanisms.

## Encoding decisions

- Uses only registered `IS_A`, `REQUIRES`, `CAUSES`, `CAN`, `HAS_PART`, `DOES`, and `BEFORE`.
- Photosynthesis is represented with source-level inputs and outputs, not detailed biochemical pathways.
- Pollination agents use CAN capabilities and do not imply all plants use animal pollinators.
- Flower structures use SOME quantification and flowering-plant context; no projection to gymnosperms or non-flowering plants.
- Pollination, fertilization, and seed/fruit development are represented as source-scoped sequence relationships.
- No practical plant-growing, laboratory, or pollinator-handling procedures are included.

## Unresolved

1. Photosynthesis is simplified in the source; organism-specific pathways are not encoded.
2. Pollination mechanisms vary by plant.
3. Flower structures vary and do not apply to non-flowering plants.
4. Source-level rights review remains separate.

## Validation

- Batch-local structural validation checked JSONL parseability, unique IDs/CBits, candidate-envelope alignment, registered relations, tuple arity, provenance/source resolution, DRAFT lifecycle, and manifest consistency.
- **Canonical CBit parser acceptance:** NOT RUN.
- **Local Python test suite:** NOT RUN.
- **Corpus-wide duplicate scan:** NOT RUN.
- **Factual adjudication and source-rights clearance:** NOT RUN.

**All 35 candidates remain DRAFT. No candidate was promoted. Approved knowledge was not modified.**
