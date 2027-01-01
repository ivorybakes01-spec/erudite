# commonsense-repair-and-grounding-027

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Extend the conversation corpus into misunderstanding, repair, correction, and grounding while preserving the difference between observable interactional conduct and unobservable private understanding.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 18 |
| CandidateEnvelope v2 records | 18 |
| Sources | 4 |
| Provenance links | 18 |
| Unresolved items | 6 |
| Conflict sets | 0 |
| Promotions | 0 |

## Coverage

- Repair as a family of practices addressing trouble in speaking, hearing, and understanding.
- Trouble source, repair initiation, and repair solution as distinct components.
- Self-initiated and other-initiated repair.
- Self-repair and other-repair.
- Third-position repair.
- Self-correction and other-correction as source-scoped repair practices.
- The four combinations of repair initiator and resolver.
- Grounding, presentation phase, and acceptance phase.

## Sources

1. Saul Albert & J. P. de Ruiter (2018), [Repair: The Interface Between Interaction and Cognition](https://onlinelibrary.wiley.com/doi/full/10.1111/tops.12339). Open-access review of conversational repair typologies and observable interactional evidence.
2. Herbert H. Clark & Susan E. Brennan (1991), [Grounding in Communication](https://web.stanford.edu/~clark/1990s/Clark%2C%20H.H.%20_%20Brennan%2C%20S.E.%20_Grounding%20in%20communication_%201991.pdf). Scholarly chapter describing grounding, common ground, presentation, and acceptance phases.
3. Kobin H. Kendrick (2015), [Other-initiated repair in English](https://www.degruyterbrill.com/document/doi/10.2478/opli-2014-0009/html). Open-access research article documenting other-initiated repair practices and their polyfunctionality.
4. Galina B. Bolden (2024), [Correcting Others in Other-Initiated Other-Repair Sequences](https://www.tandfonline.com/doi/10.1080/08351813.2024.2340409). Peer-reviewed study of other-correction in English and Russian interaction.

## Encoding decisions

- Used only the registered three-component `IS_A` relation.
- Repair initiation and repair resolution are separate dimensions. The four self/other combinations are retained as distinct source-defined sequence types.
- Correction is not equated with all repair; repair also addresses hearing and understanding trouble.
- Third-position repair is treated as an interactional practice that responds to a later turn displaying a possible problem with prior talk.
- Grounding is a collective, purpose- and medium-sensitive process. Presentation and acceptance phases are model categories, not direct access to private mental states.
- No event-level speaker/recipient/turn roles, correction payload, or success state are encoded because the current canonical relation schema cannot represent them faithfully.
- Existing `SocialReasoningLedger` concepts were inspected. This batch adds source-backed taxonomy only; it does not duplicate or claim to implement ledger behavior.
- All candidates remain DRAFT. Canonical parser acceptance has not been run.

## Unresolved

1. Initiator and resolver are independent roles; self/other is relative to the trouble-source speaker and changes with sequence position.
2. Correction is narrower than repair, and repair-like forms can perform other actions such as surprise, disbelief, joking, or teasing.
3. Third-position repair and grounding displays are sequential evidence, not proof of identical private mental representations; later turns can reveal divergent understandings.
4. Grounding criteria vary with purpose and communication medium.
5. Current canonical relation schema cannot represent repair events with trouble source, initiator, resolver, sequence position, candidate hearing, solution, evidence, and outcome as distinct roles.
6. Source reuse and intended model-ingestion rights have not been established for all materials; this is a precautionary hold, not factual rejection.

## Validation

- **PASS:** unique candidate IDs and CBits.
- **PASS:** 18 candidates and 18 matching envelopes.
- **PASS:** all tuples registered three-part IS_A.
- **PASS:** 18 provenance links resolve to candidate/source.
- **PASS:** 4 source records resolve.
- **PASS:** all candidates DRAFT and envelopes NOT_ADJUDICATED.
- **PASS:** 6 unresolved records uniquely identified.
- **PASS:** zero conflict sets and promotions.
- **NOT RUN:** canonical CBit parser acceptance, local Python tests, cross-batch duplicate scan, factual adjudication, and source-rights clearance.

**No candidate was promoted. Approved knowledge was not modified.**
