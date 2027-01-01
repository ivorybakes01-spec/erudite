# commonsense-energy-forms-and-transfers-041

- **Branch:** `knowledge/actions-events-beta-v1`
- **Date:** 2027-01-01
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Add energy concepts that connect motion, stored energy, waves, thermal transfer, and familiar energy-conversion examples. This batch deliberately captures broad physical relationships without introducing quantitative energy equations, efficiency claims, or practical device instructions.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 29 |
| CandidateEnvelope v2 records | 29 |
| Sources | 5 |
| Provenance links | 29 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [NASA — Conservation of Energy](https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/conservation-of-energy/) — energy conservation and conversion between potential and kinetic energy.
2. [NASA — Anatomy of an Electromagnetic Wave](https://science.nasa.gov/ems/02_anatomy/) — potential/kinetic energy, mechanical and electromagnetic waves, and propagation.
3. [NASA — STEMonstrations: Thermal Energy](https://www.nasa.gov/stem-content/stemonstrations-thermal-energy/) — conduction, convection, and radiation.
4. [DOE — What Is Wind Energy?](https://www.energy.gov/cmei/systems/windexchange/what-wind-energy) — high-level conversion of wind motion into electricity.
5. [NASA — Energy](https://pwg.gsfc.nasa.gov/Education/Fwenergy.html) — examples of energy transformation in solar cells, batteries, motors, and friction.

## Encoding decisions

- Uses only registered `IS_A`, `CAN`, `REQUIRES`, and `DOES`.
- Conservation is scoped to a defined system/domain; boundary semantics remain unresolved.
- Mechanical waves require a medium; electromagnetic waves can propagate through vacuum.
- Energy transformations are source-described high-level examples, not complete quantitative balances.
- No practical energy-generation, battery, wiring, or electrical handling instructions are included.

## Unresolved

1. System boundaries and energy flows need typed representation.
2. Wave propagation needs typed medium and field structures.
3. Energy conversions need system-specific quantitative models before efficiency or loss claims.
4. Source-level rights review remains separate.

## Validation

- Batch-local structural validation checked JSONL parseability, unique IDs/CBits, candidate-envelope alignment, registered relations, tuple arity, provenance/source resolution, DRAFT lifecycle, and manifest consistency.
- **Canonical CBit parser acceptance:** NOT RUN.
- **Local Python test suite:** NOT RUN.
- **Corpus-wide duplicate scan:** NOT RUN.
- **Factual adjudication and source-rights clearance:** NOT RUN.

**All 29 candidates remain DRAFT. No candidate was promoted. Approved knowledge was not modified.**
