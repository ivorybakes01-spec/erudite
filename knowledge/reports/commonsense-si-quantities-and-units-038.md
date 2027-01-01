# commonsense-si-quantities-and-units-038

- **Branch:** `knowledge/quantities-systems-beta-v1`
- **Date:** 2027-01-01
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Add the SI measurement ontology needed by a reasoner that works with typed quantities and dimensions. The batch distinguishes physical quantities, base units, derived quantities, and derived units. It deliberately stops short of encoding unit algebra because the current CBit schema does not yet provide a typed unit-composition relation.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 53 |
| CandidateEnvelope v2 records | 53 |
| Sources | 3 |
| Provenance links | 53 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [NIST — SI Units](https://www.nist.gov/pml/owm/metric-si/si-units) — seven base quantities and base units.
2. [NIST — Guide to the SI, Chapter 4](https://www.nist.gov/pml/special-publication-811/nist-guide-si-chapter-4-two-classes-si-units-and-si-prefixes) — base and derived units, including area, volume, velocity, acceleration, and named derived units.
3. [NIST — SI Base Units and SI Derived Units poster](https://www.nist.gov/system/files/documents/2017/03/29/si-base-units.pdf) — quantity/unit associations and symbols.

## Encoding decisions

- Uses only registered `IS_A`.
- Seven base quantities are classified as `PHYSICAL_QUANTITY`.
- Seven SI base units are classified as `SI_BASE_UNIT` and into source-defined quantity-associated classes.
- Derived quantities and nine selected derived units are represented similarly.
- Unit symbols are preserved in source metadata and notes; they are not substituted for CBit entities.
- No conversion equations, dimensional algebra, or unregistered `UNIT_OF` predicate is introduced.

## Unresolved

1. No dedicated unit-of-quantity relation exists; class-based association is a temporary encoding.
2. Derived-unit algebra needs typed dimensional-expression records.
3. Unit symbols, aliases, capitalization, and localized spelling need canonical metadata.
4. Source-level rights review remains separate.

## Validation

- Batch-local structural validation checked JSONL parseability, unique IDs/CBits, candidate-envelope alignment, registered relations, tuple arity, provenance/source resolution, DRAFT lifecycle, and manifest consistency.
- **Canonical CBit parser acceptance:** NOT RUN.
- **Local Python test suite:** NOT RUN.
- **Corpus-wide duplicate scan:** NOT RUN.
- **Factual adjudication and source-rights clearance:** NOT RUN.

**All 53 candidates remain DRAFT. No candidate was promoted. Approved knowledge was not modified.**
