# commonsense-pencil-components-031

- **Branch:** `knowledge/everyday-world-beta-v1`
- **Date:** 2027-01-01
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Add a concrete everyday-object model using a USGS pencil example. The batch links an ordinary object to its source-described components, identifies selected component materials, and captures two directly stated component roles. It deliberately does not pretend that a component relation is equivalent to a complete material-composition relation.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 16 |
| CandidateEnvelope v2 records | 16 |
| Sources | 1 |
| Provenance links | 16 |
| Unresolved items | 3 |
| Conflict sets | 0 |
| Promotions | 0 |

## Source

[USGS — Earth Materials Scavenger Hunt Activity](https://www.usgs.gov/educational-resources/earth-materials-scavenger-hunt-activity), “Earth Materials Under Your Roof,” pencil example (graphite, clay minerals, wood tube, aluminum ferrule). The page identifies the relevant USGS media as public domain.

## Encoding decisions

- Uses only registered `HAS_PART`, `IS_A`, and `DOES`.
- Pencil components use SOME quantification and source-example context because construction varies.
- `CLAY` as sediment is kept distinct from `CLAY_MINERAL`.
- Ferrule and clay-mineral roles are represented as source-described actions, not exclusive purpose relations.
- No `MADE_OF` or `USED_FOR` predicate was invented.
- No candidate promotions or approved knowledge writes.

## Unresolved

1. Pencil construction varies.
2. Clay/clay-mineral lexical and material distinctions require care.
3. The schema lacks a dedicated material-composition relation.

## Validation

- Batch-local structural validation checked JSONL parseability, unique IDs/CBits, candidate-envelope alignment, registered relations, tuple arity, provenance/source resolution, DRAFT lifecycle, and manifest consistency.
- **Canonical CBit parser acceptance:** NOT RUN.
- **Local Python test suite:** NOT RUN.
- **Corpus-wide duplicate scan:** NOT RUN.
- **Factual adjudication:** NOT RUN.

**All 16 candidates remain DRAFT. No candidate was promoted. Approved knowledge was not modified.**
