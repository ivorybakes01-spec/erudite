# commonsense-conversation-structure-025

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Record conversation structure in three separable areas: turn-taking, adjacency-pair sequences, and conversational repair. The batch uses source-scoped analytic classifications, not rules that every conversation must follow.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 25 |
| CandidateEnvelope v2 records | 25 |
| Sources | 4 |
| Provenance links | 25 |
| Unresolved items | 5 |
| Conflict sets | 0 |
| Promotions | 0 |

## Coverage

- Turn-taking: turn-constructional units; sentential, clausal, phrasal, and lexical units; transition-relevance places; current-speaker selection and self-selection.
- Adjacency pairs: pair structure, first and second pair parts, question-answer, greeting-greeting, inform-acknowledge, invitation-acceptance, and invitation-declination.
- Repair: trouble source, repair initiation, repair resolution, and the four combinations of self/other initiation and resolution.

## Sources

1. [Sacks, Schegloff & Jefferson (1974) — A Simplest Systematics for the Organization of Turn-Taking for Conversation](https://www.conversationanalysis.org/wp-content/uploads/2019/06/04_Sacks_Schegloff_Jefferson_A_simplest_systematics_fir_the_organization_of_turn-taking_for_conversation_Language_.pdf).
2. [Princeton University Open Publishing — Conversation](https://openpublishing.princeton.edu/read/conversation/section/fc66690d-b4a2-4b33-b06a-4120c0d31b25).
3. [Dingemanse, Torreira & Enfield — Repair: The Interface Between Interaction and Cognition](https://pmc.ncbi.nlm.nih.gov/articles/PMC6849777/).
4. [University of York — Question and answer sequences in conversation](https://englishlanguagetoolkit.york.ac.uk/case-studies/q-a-sequences).

## Encoding decisions

- Used only registered `IS_A`; no new relation was introduced.
- `KIND` + `GENERIC` represents analytic category membership, not a universal behavioral rule.
- Adjacency-pair candidates classify sequence types but do not assert compulsory or immediate responses.
- Repair's initiator and resolver are separate analytic roles. “Self” and “other” are relative to the trouble-source speaker, not fixed person identities.
- All candidates remain DRAFT pending canonical parser/ingestion validation.

## Unresolved

1. Turn-taking organizations differ by interaction setting.
2. Adjacency pairs can be expanded, delayed, interrupted, or left without an expected response.
3. Repair requires event-level context to identify trouble source, initiator, resolver, and outcome.
4. Self/other are relative participation roles and can shift in multi-party conversation.
5. Source-specific rights and ingestion review remains outstanding.

## Validation

- Batch-local structural checks: unique IDs/CBits; candidate/envelope correspondence; registered relation names; three-field tuples; provenance/source resolution; DRAFT-only lifecycle; manifest alignment.
- **Not run:** canonical CBit parser acceptance, local Python tests, cross-batch duplicate scan, factual adjudication, or source-rights clearance.

**No candidate was promoted. Approved knowledge was not modified.**
