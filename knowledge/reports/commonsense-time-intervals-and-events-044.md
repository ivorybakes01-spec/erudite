# commonsense-time-intervals-and-events-044

- **Branch:** `knowledge/space-time-beta-v1`
- **Date:** 2027-01-01
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Add temporal concepts complementary to the coordinate-frame batch: events, instants, intervals, duration, event sequences, clocks, frequency, and period. This batch distinguishes temporal positions from elapsed intervals and records the SI second as a unit of duration.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 25 |
| CandidateEnvelope v2 records | 25 |
| Sources | 4 |
| Provenance links | 25 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [NIST — Time Interval Glossary](https://csrc.nist.gov/glossary/term/time_interval) — elapsed time between two events.
2. [NIST — Second: Introduction](https://www.nist.gov/si-redefinition/second-introduction) — time intervals, duration, and clocks.
3. [BIPM — SI Unit: Second](https://www.bipm.org/en/si-base-units/second) — second as the SI base unit of time.
4. [NIST — Guide to the SI, Chapter 8](https://www.nist.gov/pml/special-publication-811/nist-guide-si-chapter-8) — time interval, frequency, and period.

## Encoding decisions

- Uses only registered `IS_A`, `HAS_PART`, `HAS_PROPERTY`, `DOES`, and `CAN`.
- Instants and intervals are distinct classes.
- Event sequences are ordered collections; the existing BEFORE relation is referenced without adding a new predicate.
- The second is recorded as a unit of duration/time interval, consistent with the SI.
- No atomic-clock construction, operating procedures, numeric conversions, or frequency calculations are included.

## Unresolved

1. Event models need explicit instant-versus-interval and boundary conventions.
2. Interval endpoint inclusion and precision are not represented.
3. Frequency/period reciprocal semantics and uncertainty need typed quantity relations.
4. Source-level rights review remains separate.

## Validation

- Batch-local structural validation checked JSONL parseability, unique IDs/CBits, candidate-envelope alignment, registered relations, tuple arity, provenance/source resolution, DRAFT lifecycle, and manifest consistency.
- **Canonical CBit parser acceptance:** NOT RUN.
- **Local Python test suite:** NOT RUN.
- **Corpus-wide duplicate scan:** NOT RUN.
- **Factual adjudication and source-rights clearance:** NOT RUN.

**All 25 candidates remain DRAFT. No candidate was promoted. Approved knowledge was not modified.**
