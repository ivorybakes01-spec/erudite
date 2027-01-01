# Arts Relations 002 — Expanded Artwork-to-Creator Attributions

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-30
- **Status:** Candidate knowledge only. No promotions.

## Scope

This batch adds 28 distinct painting-to-artist attributions from The Metropolitan Museum of Art collection records. It expands the initial 10-record attribution batch by adding four artist cohorts. Each record is based on the catalogue's Title, Artist, Medium, and Classification fields.

## Artist cohorts

| Artist | Records |
|---|---:|
| Claude Monet | 8 |
| Vincent van Gogh | 9 |
| Rembrandt van Rijn | 6 |
| Edgar Degas | 5 |
| **Total** | **28** |

## Encoding

All records use the existing documented predicate:

`(ARTIST PAINT ARTWORK)`

No new predicate was invented. The CBit preserves the catalogue's named artist attribution and does not independently adjudicate authorship.

## Record totals

| Measure | Count |
|---|---:|
| Candidate propositions | 28 |
| Sources | 28 |
| Provenance links | 28 |
| CANDIDATE | 28 |
| NEEDS_REVIEW | 0 |
| Unresolved items | 0 |
| Conflict sets | 0 |
| Promotions | 0 |

## Validation

- Remote JSONL parsing and referential-integrity checks performed.
- Each candidate has one provenance link; each provenance link resolves to a candidate and source.
- All CBits use the documented three-component `PAINT` pattern.
- No duplicate proposition strings within the batch; cross-batch comparison against Arts Relations 001 performed.
- No local Python tests or runtime parser/ingestion tests were run.
- No approved knowledge was modified.

Structural validity does not establish factual truth. These remain candidate records for later adjudication.
