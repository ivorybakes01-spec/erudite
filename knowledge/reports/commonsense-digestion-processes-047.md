# commonsense-digestion-processes-047

- **Branch:** `knowledge/living-world-beta-v1`
- **Date:** 2027-01-01
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Add source-backed biological process knowledge that complements the older digestive anatomy batch without reusing the OpenStax material held for rights review. This batch focuses on peristalsis, digestive juices, nutrient breakdown and absorption, and formation of digestive waste.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 32 |
| CandidateEnvelope v2 records | 32 |
| Sources | 3 |
| Provenance links | 32 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [NIDDK — Your Digestive System & How it Works](https://www.niddk.nih.gov/health-information/digestive-diseases/digestive-system-how-it-works)
2. [MedlinePlus — Digestive System](https://medlineplus.gov/ency/imagepages/1090.htm)
3. [NIDDK — About the Lower GI Tract](https://www.niddk.nih.gov/health-information/digestive-diseases/anatomic-problems-lower-gi-tract/about-lower-gi-tract)

## Encoding decisions

- Uses only registered `IS_A`, `CAN`, `CAUSES`, and `ENABLES`.
- Focuses on process capabilities and broad nutrient transformations, not diagnosis or treatment.
- Peristalsis is represented as movement and mixing, not a rigid timetable.
- Small-intestine nutrient absorption and large-intestine water absorption remain distinct.
- No clinical advice, diet recommendations, numerical digestion times, or detailed biochemical reaction networks are included.

## Unresolved

1. Digestive stages overlap; strict sequencing requires an event-stage model.
2. Enzyme-specific chemistry requires typed biochemical relations.
3. Nutrient absorption pathways differ and are not represented in the current graph.
4. Source-level rights review remains separate.

## Validation

Batch-local structural checks passed for JSONL parsing, unique IDs/CBits, candidate-envelope alignment, registered relations, three-field tuple shape, provenance/source resolution, DRAFT lifecycle, and manifest consistency.

**Production CandidateEnvelope loader and core CBit model:** NOT RUN.
**Local Python test suite:** NOT RUN.
**Corpus-wide duplicate scan:** NOT RUN.
**Factual adjudication and source-rights clearance:** NOT RUN.

**All 32 candidates remain DRAFT. No candidate was promoted. Approved knowledge was not modified.**
