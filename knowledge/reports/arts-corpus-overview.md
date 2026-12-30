# Arts Corpus Overview

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Protocol:** Transcriber Protocol v1
- **Date:** 2026-12-30
- **Status:** Candidate knowledge only; nothing approved or promoted.

## Corpus totals

| Measure | Total |
|---|---:|
| Unique candidate CBits | **200** |
| Registered source records | **50** |
| Proposition-level provenance links | **209** |
| Unresolved scope/ambiguity items | **13** |
| Conflict sets | **0** |
| CANDIDATE lifecycle records | **198** |
| NEEDS_REVIEW lifecycle records | **2** |
| Promotions | **0** |

## Batch breakdown

| Batch | Focus | Candidate CBits | Sources | Provenance | Unresolved |
|---|---|---:|---:|---:|---:|
| `arts-foundations-001` | Initial performing-arts and heritage framework | 8 | 5 | 8 | 2 |
| `arts-foundations-002` | Visual works, performing arts, literary genres, subtypes | 44 | 9 | 47 | 3 |
| `arts-foundations-003` | Visual-work vocabulary, built works, instrument classes, live performance | 36 | 9 | 36 | 2 |
| `arts-foundations-004` | Painting subtypes, print processes, instruments, built works | 25 | 7 | 31 | 2 |
| `arts-foundations-005` | Mosaics, enamelware, architectural/building classifications | 23 | 10 | 23 | 2 |
| `arts-foundations-006` | Building functions, instrument/photo/print/sculpture subtypes | 64 | 10 | 64 | 2 |
| **Total** |  | **200** | **50** | **209** | **13** |

## Encoding decisions

1. The corpus uses the existing three-component CBit pattern with the established `IS_A` predicate for source-backed category membership.
2. Getty AAT hierarchies remain source-scoped controlled-vocabulary classifications; they are not promoted into a universal ontology.
3. UNESCO performing-arts classifications, Getty visual-arts classifications, literary genres, and building/instrument cataloguing categories remain distinct frameworks.
4. Repeated propositions across batches were consolidated onto canonical candidate IDs. Additional independent source links were retained as provenance, not duplicated as extra propositions.
5. Entity labels distinguish buildings from institutions and work objects from processes where the source requires that distinction.

## Validation performed

- Parsed all six candidate JSONL files and checked **200 candidate records**.
- Confirmed **200 unique CBit proposition strings**; no duplicate propositions remain across the six batches.
- Confirmed **50 unique source IDs** and **209 unique provenance IDs**.
- Checked that every candidate has a provenance link and every provenance link resolves to an existing candidate and source.
- Checked all six manifests against their candidate and unresolved record counts.
- Checked all six conflict files: **0 conflict records**.
- Confirmed all manifests state `promotion_performed: false`.

### Validation not performed

- No local Python test suite was executed.
- No runtime ingestion/parser validation was executed from this remote repository session.
- The structural checks establish record shape and referential integrity, not factual truth or final runtime acceptance.

**No candidate has been written to the approved knowledge store.** Human adjudication remains separate from transcription.
