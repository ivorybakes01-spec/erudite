# commonsense-social-speech-acts-024

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Purpose

Add source-backed candidate knowledge for common conversational acts. The batch records Searle's five-category illocutionary taxonomy as presented in a 2025 Cambridge University Press reference, with selected examples. It is deliberately framework-scoped: it does not assert that every sentence form determines a speaker's intent, nor that this taxonomy exhausts dialogue behavior.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 24 |
| CandidateEnvelope v2 records | 24 |
| Sources | 3 |
| Provenance links | 29 |
| Unresolved items | 5 |
| Conflict sets | 0 |
| Promotions | 0 |

## Coverage

- Five taxonomy categories: assertive, directive, commissive, expressive, and declaration speech acts.
- Selected examples: statements, descriptions, explanations, assertions; requests, commands, questions, invitations; promises, pledges, threats, guarantees; apologies, congratulations, greetings, praise; hiring, dismissal, and wedding pronouncements.
- Each example is encoded as `IS_A` membership in the relevant source-defined category.
- Indiana University provides independent corroboration for the five category labels.

## Sources

1. [Cambridge University Press — Speech Act Theory: Between Narrow and Broad Pragmatics](https://www.cambridge.org/core/elements/speech-act-theory/E29E0869CBABCD7B61536B4AF6A0653B), Section 5.2, Table 1.
2. [Indiana University Bloomington — Speech Acts](https://pragmatics.indiana.edu/speechacts/).
3. [Yeomans et al. — A Practical Guide to Conversation Research](https://www.hbs.edu/ris/Publication%20Files/Brooks_Alison_J3_Practical%20Guide%20to%20Convo%20Research_6d119cd6-2109-4531-b739-99fa39ed8db4.pdf), interactive features / dialogue acts. The article notes context-dependent inventories and multi-turn interpretation.

## Encoding decisions

- Used only registered `IS_A`; no new predicate was introduced.
- `KIND` + `GENERIC` preserves category-level classification without claiming every token utterance instantiates the category.
- The envelope records the taxonomy name and the source locator.
- Declarations are classified as a speech-act family, but the records do not imply that any speaker has authority to perform a successful declaration.
- All candidates remain DRAFT because canonical parser/ingestion validation has not been executed in this session.

## Unresolved

1. Agreement, disagreement, answers, acceptances, acknowledgments, and refusals lack a single framework-independent parent category; they are held for role- and context-aware representation.
2. Indirect speech acts mean surface sentence form cannot determine illocutionary force.
3. Declarations require relevant authority and conventional circumstances not represented by the current simple triple.
4. Speech-act taxonomies and dialogue-act inventories vary; this is one source-scoped taxonomy, not a universal exhaustive ontology.
5. Source-rights and model-ingestion review remains outstanding.

## Validation

- Batch-local structural checks: unique IDs/CBits; candidate/envelope correspondence; registered relation names; three-field tuples; provenance/source resolution; DRAFT-only lifecycle; manifest alignment.
- **Not run:** canonical CBit parser acceptance, local Python tests, cross-batch duplicate scan, factual adjudication, or source-rights clearance.

**No candidate was promoted. Approved knowledge was not modified.**
