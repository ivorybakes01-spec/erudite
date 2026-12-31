# commonsense-information-exchange-026

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Extend the conversation-analysis corpus from turn-taking and repair into information exchange: question actions, clarification requests, confirmation requests, question forms, and practices for displaying receipt of information.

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

- **Question actions:** information-seeking questions, requests for information, requests for confirmation, and repair initiation.
- **Clarification:** clarification requests, open clarification requests, and closed clarification questions.
- **Question forms:** polar, Q-word, alternative, and declarative question forms.
- **Information receipt:** general receipt practices, vocal and embodied practices, token and phrasal practices, newsmarks, and continuers.

## Sources

1. Tanya Stivers (2010), [An overview of the question–response system in American English conversation](https://www.sciencedirect.com/science/article/pii/S0378216610001074). Peer-reviewed *Journal of Pragmatics* study distinguishing question forms, interactional actions, and response types.
2. Tom Koole & Myrte N. Gosen (2024), [Scopes of recipiency: An organization of responses to informings](https://research.rug.nl/en/publications/scopes-of-recipiency-an-organization-of-responses-to-informings/). Peer-reviewed *Journal of Pragmatics* article on vocal/embodied receipt practices and scope.
3. M. A. Dingemanse, N. Torreira & N. J. Enfield (2015), [Repair: The Interface Between Interaction and Cognition](https://pmc.ncbi.nlm.nih.gov/articles/PMC6849777/). Peer-reviewed open-access review used to distinguish repair initiation from information seeking generally.
4. [University of Maryland dissertation repository chapter on clarification questions](https://api.drum.lib.umd.edu/server/api/core/bitstreams/eb26bea6-94aa-4031-b2ef-16d62b3a3a0b/content). Used for the distinction between open and closed clarification questions.

## Encoding decisions

- Used only the registered three-component `IS_A` relation.
- Grammatical question form is kept separate from interactional action. No question form is treated as proof of a fixed intent.
- Clarification requests are classified under repair initiation only as a source-scoped analytic category; not every question is a repair.
- Receipt, agreement, acceptance, comprehension, and truth-belief are not conflated. A receipt display does not prove that the recipient agrees or believes the information.
- Vocal/embodied and token/phrasal distinctions follow the cited Koole & Gosen framework; the source's Dutch interactional setting is retained in provenance.
- No event-level speaker/recipient roles, corrections, or response outcomes are encoded because the current relation schema cannot represent them faithfully.
- All candidates remain DRAFT. Canonical parser/ingestion validation has not been run.

## Unresolved

1. Question form does not uniquely determine action; contextual, sequential, and prosodic evidence is required.
2. Clarification requests overlap with repair initiation but are not identical to all repair or all information requests.
3. Receipt practices differ in modality and scope; receipt does not establish agreement, acceptance, comprehension, or belief.
4. Short response tokens are polyfunctional; token identity alone cannot determine whether a response is a continuer, newsmark, acknowledgment, agreement, or repair initiation.
5. Source-rights and intended model-ingestion clearance remain outstanding for all cited material.
6. The current relation registry cannot represent event-level question/response roles, receipt scope, stance, correction content, and outcome without semantic distortion.

## Validation

- **PASS:** unique candidate IDs.
- **PASS:** unique provenance IDs.
- **PASS:** all candidates use registered IS_A with 3 fields.
- **PASS:** candidate-envelope one-to-one alignment.
- **PASS:** all provenance resolves to candidate/source.
- **PASS:** all candidates DRAFT and envelopes NOT_ADJUDICATED.
- **PASS:** all unresolved IDs unique and manifest aligned.
- **PASS:** no conflicts or promotions.
- **NOT RUN:** canonical CBit parser acceptance, local Python tests, cross-batch duplicate scan, factual adjudication, and source-rights clearance.

**No candidate was promoted. Approved knowledge was not modified.**
