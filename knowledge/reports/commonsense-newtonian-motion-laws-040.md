# commonsense-newtonian-motion-laws-040

- **Branch:** `knowledge/actions-events-beta-v1`
- **Date:** 2027-01-01
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Extend the earlier force taxonomy with the connected laws governing motion: inertia, balanced and unbalanced forces, acceleration, momentum, and interaction forces. The batch captures source-backed law statements and vector classifications, while retaining reference-frame and constant-mass limitations as unresolved constraints.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 24 |
| CandidateEnvelope v2 records | 24 |
| Sources | 2 |
| Provenance links | 24 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [NASA — Newton's Laws of Motion](https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/newtons-laws-of-motion/) — first, second, and third laws; inertia; vectors; force, acceleration, and momentum.
2. [NIST — What Is Force?](https://www.nist.gov/pml/quantum-measurement/mass-and-force/proving-ring/what-force) — force, balanced/unbalanced forces, motion, and deformation.

## Encoding decisions

- Uses only registered `IS_A`, `DOES`, `CAUSES`, and `CAN`.
- Newton's first law is source-scoped to inertial reference frames.
- Second-law relationships preserve constant-mass and vector-direction conditions in notes.
- Third-law forces are explicitly described as acting on different interacting objects.
- No equations, numeric calculations, practical engineering procedures, or aircraft/rocket operating guidance are added.

## Unresolved

1. Reference-frame constraints are not first-class CBit context.
2. Conditional quantitative laws and rates of change need typed physical-law representation.
3. Action-reaction pair identity needs a structured interaction record.
4. Source-level rights review remains separate.

## Validation

- Batch-local structural validation checked JSONL parseability, unique IDs/CBits, candidate-envelope alignment, registered relations, tuple arity, provenance/source resolution, DRAFT lifecycle, and manifest consistency.
- **Canonical CBit parser acceptance:** NOT RUN.
- **Local Python test suite:** NOT RUN.
- **Corpus-wide duplicate scan:** NOT RUN.
- **Factual adjudication and source-rights clearance:** NOT RUN.

**All 24 candidates remain DRAFT. No candidate was promoted. Approved knowledge was not modified.**
