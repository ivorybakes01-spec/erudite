# commonsense-bicycle-door-components-021

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Expand everyday object knowledge using documented bicycle and door components. This batch captures structural composition with `HAS_PART` and only those direct capabilities that can be represented without claiming intended or exclusive purpose.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 26 |
| CandidateEnvelope v2 records | 26 |
| Sources | 3 |
| Provenance links | 26 |
| Unresolved items | 3 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [Wisconsin Department of Transportation — Bike parts](https://www.wisconsindot.gov/Pages/safety/education/bike/bikeparts.aspx)
2. [Allegion — Door Hardware 101](https://us.allegion.com/en/resources/education/leading-the-industry/101-articles/door-hardware-101.html)
3. [Pella — Parts of a Door](https://www.pella.com/ideas/doors/entry-doors/parts-of-a-door/)

## Encoding decisions

- Used only registered `HAS_PART` and `CAN` relations.
- `HAS_PART` records only components explicitly described by the sources.
- `CAN` records described capabilities, not intended purpose, exclusive use, or a guarantee of performance in every context.
- Bicycle accessories and door hardware vary by model and configuration; source-specific scope is retained.
- `USED_FOR` remains an ontology gap and was not invented or substituted with a misleading relation.

## Unresolved

1. Bicycle configurations vary; headlights and reflectors are not universal structural components.
2. Door hardware arrangements vary by design and security requirements.
3. The ontology does not yet distinguish capability from intended function or designed affordance.

## Validation

- Generated 26 candidate records, 26 envelopes, 3 source records, 26 provenance links and 3 unresolved records.
- Internal checks: unique IDs and CBits, envelope alignment, registered relations, tuple arity, source/provenance references and DRAFT-only lifecycle.
- **Not run:** canonical parser acceptance, local Python tests, corpus-wide duplicate scan, factual adjudication or source-rights clearance.

**No candidate was promoted. Approved knowledge was not modified.**
