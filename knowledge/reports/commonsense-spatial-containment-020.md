# commonsense-spatial-containment-020

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Continue the shift into practical common sense by adding concrete examples of objects and contents being inside a bounded place or container. This batch deliberately uses only the existing `LOCATED_IN` relation.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 9 |
| CandidateEnvelope v2 records | 9 |
| Sources | 4 |
| Provenance links | 9 |
| Unresolved items | 1 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [University of Nevada Cooperative Extension — Spatial Relations](https://extension.unr.edu/small-business-education/pub.aspx?PubID=2451)
2. [National Geographic Education — Mapping the Classroom](https://education.nationalgeographic.org/resource/mapping-the-classroom/)
3. [Government of India, Ministry of Women and Child Development — Activity Book for Children (3–4 Years)](https://www.spniwcd.wcd.gov.in/archive/download/1zP4zh)
4. [PEEP and the Big Wide World — From Here to There](https://www.peepandthebigwideworld.com/en/educators/curriculum/center-based-educators/water/activity/stand-alone/555/from-here-to-there/)

## Encoding decisions

- All nine propositions use registered `LOCATED_IN` and a three-component tuple.
- Envelopes use KIND scope + SOME quantification because each is an example, not a universal claim.
- No inverse `CONTAINS` propositions were mechanically duplicated.
- No unsupported spatial predicates were invented. Above/below, behind, between, next-to, and on-top-of remain schema gaps.
- No object-purpose or affordance claims were encoded.

## Validation

- Batch-local re-fetch inspection: 9 candidates, 9 envelopes, 4 sources, 9 provenance links, 1 unresolved item.
- Unique batch-local IDs/CBits, envelope alignment, registered relation name, three-field shape, provenance/source resolution, manifest alignment, and DRAFT status checked.
- **Not run:** canonical CBit parser acceptance, local Python tests, corpus-wide duplicate scan, factual adjudication, source-rights clearance.
- The PEEP page has explicit copyright notices; source reuse/ingestion clearance is not inferred. All candidates remain DRAFT.

**No candidate was promoted. Approved knowledge was not modified.**
