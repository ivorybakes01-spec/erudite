# commonsense-recycling-processes-030

- **Branch:** `knowledge/everyday-world-beta-v1`
- **Date:** 2027-01-01
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Represent connected, source-backed recycling process knowledge: materials recovery stages, a source-described paper recycling sequence, a high-level glass recycling sequence, and organic-waste recovery categories. The batch encodes process ordering and stage classifications, not practical industrial operating instructions.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 31 |
| CandidateEnvelope v2 records | 31 |
| Sources | 2 |
| Provenance links | 31 |
| Unresolved items | 5 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [EPA — Recycle City (readable/printable version)](https://www3.epa.gov/recyclecity/RecycleCity-website.pdf) — Materials Recovery Center; paper, glass, and organic-waste sections.
2. [EPA — The U.S. Recycling System](https://www.epa.gov/circulareconomy/us-recycling-system) — current high-level system context and variation by commodity/locality.

## Encoding decisions

- Uses only registered `IS_A` and `BEFORE`.
- Process sequences are source-scoped educational examples, not universal facility rules.
- Paper and glass processes are represented at a high level only.
- Organic waste and compost are represented as broad source-defined categories.
- No hazardous-waste procedures, machinery operation, chemical treatment, temperatures, or DIY instructions are transcribed.
- No new predicates or approved knowledge writes.

## Unresolved

1. Materials recovery facility configurations vary.
2. Paper recycling sequences vary by facility and product.
3. Glass recycling stages are high-level only.
4. Organic-waste collection and composting inputs vary by programme.
5. Embedded third-party content in the EPA PDF has not been independently rights-cleared; only factual text is used.

## Validation

- Batch-local structural validation checked JSONL parseability, unique IDs/CBits, candidate-envelope alignment, registered relations, tuple arity, source/provenance resolution, DRAFT lifecycle, and manifest consistency.
- **Canonical CBit parser acceptance:** NOT RUN.
- **Local Python test suite:** NOT RUN.
- **Corpus-wide duplicate scan:** NOT RUN.
- **Factual adjudication and source-rights clearance:** NOT RUN.

**All 31 candidates remain DRAFT. No candidate was promoted. Approved knowledge was not modified.**
