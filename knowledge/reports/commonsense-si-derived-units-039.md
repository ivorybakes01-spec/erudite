# commonsense-si-derived-units-039

- **Branch:** `knowledge/quantities-systems-beta-v1`
- **Date:** 2027-01-01
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Extend the SI unit ontology with additional derived quantities and their named units. This batch covers electrical, magnetic, chemical, radiation, optical, angular, and Celsius-temperature quantities. It records classifications and associations only, leaving algebraic unit composition and conversion semantics to a typed measurement model.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 51 |
| CandidateEnvelope v2 records | 51 |
| Sources | 1 |
| Provenance links | 51 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Source

[NIST — SI Base Units and SI Derived Units with Special Names and Symbols](https://www.nist.gov/system/files/documents/2017/03/29/si-base-units.pdf), derived-unit tables.

## Encoding decisions

- Uses only registered `IS_A`.
- Each quantity is classified as a derived physical quantity; each named unit is classified as an SI derived unit and as a unit associated with that quantity.
- Unit symbols are retained in envelope metadata.
- Algebraic expressions, conversion factors, and equations are not represented as CBit relations.
- Celsius temperature is included only as a quantity/unit association; its affine conversion offset is not encoded.
- No practical electrical, radiation, or laboratory instructions are included.

## Unresolved

1. Typed dimensional composition is not supported by the current CBit relation model.
2. Celsius requires affine conversion semantics.
3. Quantity synonyms and grouped meanings need canonical alias adjudication.
4. Source-level rights review remains separate.

## Validation

- Batch-local structural validation checked JSONL parseability, unique IDs/CBits, candidate-envelope alignment, registered relations, tuple arity, provenance/source resolution, DRAFT lifecycle, and manifest consistency.
- **Canonical CBit parser acceptance:** NOT RUN.
- **Local Python test suite:** NOT RUN.
- **Corpus-wide duplicate scan:** NOT RUN.
- **Factual adjudication and source-rights clearance:** NOT RUN.

**All 51 candidates remain DRAFT. No candidate was promoted. Approved knowledge was not modified.**
