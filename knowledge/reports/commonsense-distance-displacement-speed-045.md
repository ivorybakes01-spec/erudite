# commonsense-distance-displacement-speed-045

- **Branch:** `knowledge/space-time-beta-v1`
- **Date:** 2027-01-01
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Complete a useful part of the motion model by distinguishing distance, displacement, path length, speed, and velocity. The batch captures why an object can travel a positive distance while ending with zero displacement, and why average speed can differ from the magnitude of average velocity.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 22 |
| CandidateEnvelope v2 records | 22 |
| Sources | 3 |
| Provenance links | 22 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [NASA — Scalars and Vectors](https://www.nasa.gov/aeronautics/aeronautics-stem/bga/scalars-and-vectors/) — scalar/vector distinctions, speed, velocity, and displacement.
2. [NIST — New Concepts of Precision Dimensional Measurement](https://nvlpubs.nist.gov/nistpubs/Legacy/IR/nistir4644.pdf) — position, displacement, distance, and path length distinctions.
3. [NASA — Aircraft Translations](https://www.nasa.gov/aeronautics/aeronautics-stem/bga/aircraft-translations/) — displacement and average velocity definitions; aircraft-specific operating content is not transcribed.

## Encoding decisions

- Uses only registered `IS_A`, `HAS_PROPERTY`, and `CAN`.
- Distance between points and distance traveled are separate concepts.
- Speed is scalar; displacement is vector.
- Average speed and average velocity use distinct distance/displacement concepts.
- Frame dependence is preserved in notes; no numerical calculations or operational guidance are included.

## Unresolved

1. Geometric distance and path length require separate concepts.
2. Average motion measures need typed rate equations.
3. Displacement and velocity require explicit reference-frame semantics.
4. Source-level rights review remains separate.

## Validation

- Batch-local structural validation checked JSONL parseability, unique IDs/CBits, candidate-envelope alignment, registered relations, tuple arity, provenance/source resolution, DRAFT lifecycle, and manifest consistency.
- **Canonical CBit parser acceptance:** NOT RUN.
- **Local Python test suite:** NOT RUN.
- **Corpus-wide duplicate scan:** NOT RUN.
- **Factual adjudication and source-rights clearance:** NOT RUN.

**All 22 candidates remain DRAFT. No candidate was promoted. Approved knowledge was not modified.**
