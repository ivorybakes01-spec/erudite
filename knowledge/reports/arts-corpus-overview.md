# Arts Corpus Overview

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Protocol:** Transcriber Protocol v1
- **Date:** 2026-12-30
- **Status:** Candidate knowledge only; nothing approved or promoted.

## Corpus totals

| Measure | Total |
|---|---:|
| Unique candidate CBits | **313** |
| Registered source records | **110** |
| Proposition-level provenance links | **322** |
| Unresolved scope/ambiguity items | **15** |
| Conflict sets | **0** |
| CANDIDATE lifecycle records | **310** |
| NEEDS_REVIEW lifecycle records | **3** |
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
| `arts-relations-001` | Initial artwork-to-creator attribution relations (`PAINT`) | 10 | 10 | 10 | 1 |
| `arts-relations-002` | Expanded museum-catalogued painting attributions (`PAINT`) | 28 | 28 | 28 | 0 |
| `arts-relations-003` | Drawing creation (`DRAW`) and explicit depicted subjects (`DEPICTS`) | 17 | 14 | 17 | 0 |
| `film-photo-anime-001` | Photography processes, film language, Japanese animation, and Studio Ghibli catalogue works | 58 | 8 | 58 | 1 |
| **Total** |  | **313** | **110** | **322** | **15** |

## Encoding decisions

1. The six foundations batches use the existing three-component CBit pattern with the established `IS_A` predicate for source-backed category membership.
2. Arts Relations 001–002 use the documented `PAINT` predicate for museum-catalogued creator-to-work attributions; catalogue attribution is not treated as independent proof of authorship.
3. Arts Relations 003 adds 13 documented `DRAW` creator-to-drawing candidates and 4 `DEPICTS` subject relations grounded in a Met-authored description. No AI-generated visual descriptions or title-only subject guesses were used.
4. Getty AAT hierarchies remain source-scoped controlled-vocabulary classifications; they are not promoted into a universal ontology.
5. UNESCO performing-arts classifications, Getty visual-arts classifications, literary genres, and building/instrument cataloguing categories remain distinct frameworks.
6. Repeated propositions across batches were consolidated onto canonical candidate IDs. Additional independent source links were retained as provenance, not duplicated as extra propositions.
7. Entity labels distinguish buildings from institutions and work objects from processes where the source requires that distinction.
8. Film, photography, Japanese animation, and Studio Ghibli batch 001 adds 19 photography classifications, 9 film-language classifications, 6 anime/studio classifications, and 24 titles listed in Studio Ghibli's official works catalogue. The Nausicaä entry is explicitly noted as a Topcraft production; catalogue listing is not equated with Studio Ghibli production. The Ghibli candidates mean catalogue listing only; they do not assert sole production or authorship. A missing creator/work predicate vocabulary is explicitly recorded as unresolved.

## Validation performed

- The six foundations batches were structurally checked remotely: **200 candidate records**, **50 sources**, and **209 provenance links**.
- Arts Relations 001 was structurally checked remotely: **10 candidates**, **10 sources**, and **10 provenance links**.
- Arts Relations 002 was structurally checked remotely: **28 candidates**, **28 sources**, and **28 provenance links**; all source URLs, candidate/provenance references, and documented `PAINT` tuple patterns passed checks.
- Arts Relations 003 was structurally checked remotely: **17 candidates**, **14 sources**, and **17 provenance links**; all candidate/source/provenance references resolve, and all predicates (`DRAW`, `DEPICTS`) are documented.
- Film, Photography, Anime & Studio Ghibli 001 was structurally checked remotely: **58 candidates**, **8 sources**, **58 provenance links**, and **1 unresolved encoding gap**. All candidates use documented `IS_A`; all references resolve.
- Across all ten batches: **313 candidate records**, **110 source IDs**, and **322 provenance links**.
- Confirmed **313 unique CBit strings** across all ten candidate batches; no cross-batch duplicates.
- Checked all ten manifests against their candidate and unresolved record counts.
- Checked all ten conflict files: **0 conflict records**.
- Confirmed all manifests state `promotion_performed: false`.

### Validation not performed

- No local Python test suite was executed.
- No runtime ingestion/parser validation was executed from this remote repository session.
- The structural checks establish record shape and referential integrity, not factual truth or final runtime acceptance.

**No candidate has been written to the approved knowledge store.** Human adjudication remains separate from transcription.
