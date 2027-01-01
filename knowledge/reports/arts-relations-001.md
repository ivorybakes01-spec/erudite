# Arts Relations 001 — Artwork-to-Creator Attribution

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Protocol:** Transcriber Protocol v1
- **Date:** 2026-12-30
- **Status:** Candidate knowledge only; nothing approved or promoted.

## Scope

This batch adds direct artwork-to-creator attribution records from The Metropolitan Museum of Art collection catalogue. It uses only the documented `PAINT` predicate from the CBit rulebook. Each proposition is a normalized transcription of the catalogue's Artist and Title fields, not an independent authorship judgment.

## Records

| Measure | Count |
|---|---:|
| Candidate propositions | 10 |
| Source records | 10 |
| Provenance links | 10 |
| CANDIDATE | 9 |
| NEEDS_REVIEW | 1 |
| Unresolved items | 1 |
| Conflict sets | 0 |
| Promotions | 0 |

## Encoding pattern

`(ARTIST PAINT ARTWORK)`

Examples:
- `(PABLO_PICASSO PAINT THE_DREAMER)`
- `(CLAUDE_MONET PAINT THE_PATH_THROUGH_THE_IRISES)`
- `(GEORGES_DE_LA_TOUR PAINT THE_PENITENT_MAGDALEN)`

## Review note

The Salvator Mundi record is attributed by the museum to the **Workshop of Hans Memling**. The CBit preserves that exact workshop-level attribution rather than silently converting it to Hans Memling as an individual. It is marked `NEEDS_REVIEW` and has a linked unresolved scope item.

## Sources

All ten sources are The Metropolitan Museum of Art collection records. The source JSONL files preserve each record URL and the exact Title/Artist locator. Catalogue attribution is recorded as attribution, not proof of authorship.

## Validation

- Remote structural review prepared for 10 candidate records, 10 source records, and 10 provenance links.
- All candidate records use the established `PAINT` predicate and three-component CBit form.
- One attribution-granularity issue is explicitly unresolved.
- No local Python tests or runtime parser tests were run.
- No candidate was promoted; approved knowledge was not modified.

Structural validity does not establish factual truth or authorship. Human adjudication remains separate.
