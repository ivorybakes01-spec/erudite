# Human Knowledge Quality Audit v1

## Purpose

The quality audit is a read-only data-quality layer for the manually authored
Human Knowledge CBit catalog. It does not rewrite propositions, remove
assertions, create evidence, promote knowledge, or adjudicate claims.

## Source reliability is separate from concept truth

A source reliability assessment is keyed by publication identity
(`publisher` + `publication`), not by concept, proposition, or individual
claim. Exact source-page IDs are retained in the assessment.

The default catalog currently contains 13 publication identities. All 13
start as `UNASSESSED` / `NOT_ASSESSED`. This is intentional: a permissive
license, a recognizable publisher, or an academic-textbook format is not
evidence that every claim in a publication is reliable. The system does not
invent numerical trust scores.

A reviewed assessment must record:

- A scoped reliability level.
- The scope to which the assessment applies.
- A written basis for the assessment.
- A reviewer identifier and ISO date.
- At least one exact source-page reference supporting the review.

Disputed assessments are recorded separately from ordinary reviewed
assessments. A new assessment is appended; earlier review history is retained.

## Persistence

`HumanKnowledgeSourceReliabilityLedger` stores assessments in the separate
SQLite table `human_knowledge_source_reliability`, alongside the runtime's
other persistence but independently of SemanticCore proposition records.

The ledger is append-only. It exposes the latest assessment per publication
and the complete review history. It does not modify source identity
verification, proposition confidence, evidence stance, or knowledge status.

If the catalog's exact page set changes for a publication, a prior assessment
no longer matches the current page set and the audit reports it for review.
This prevents an old review from silently applying to newly added material.

## Structural review rules

The audit reports findings with severity `REVIEW`; it never rejects or deletes
the underlying CBit.

- `SELF_REFERENCE`: subject and object labels are identical. This can be
  legitimate in some relations, so it is flagged rather than prohibited.
- `DIRECTED_RELATION_CYCLE`: a directed cycle exists within one exact context
  for the explicitly audited predicates `BEFORE`, `IS_A`, `PART_OF`,
  `IS_PART_OF`, or `CONTAINS`.

Predicate vocabulary remains open. The audit does not assume that every
predicate belongs to a universal ontology, and it does not apply cycle rules
to arbitrary relations such as `CAUSES`, where feedback loops can be
meaningful. Contexts are never merged for cycle detection.

## Runtime integration

When the CBit-only shell loads Human Knowledge, it also loads the separate
source-reliability ledger and runs the read-only audit. Startup reports the
number of reviewed and unassessed publications plus structural flags and
catalog errors.

Programmatic clients can append an explicit review through
`EruditeRuntime.record_human_knowledge_source_assessment(...)` and inspect
history through `human_knowledge_source_reliability_history(...)`.

## Current state and limitations

- 188 manually authored CBit claims.
- 51 exact source pages.
- 13 publication identities.
- 13 publication reliability records, initially unassessed.
- The current catalog audit has no self-reference or directed-cycle findings.
- The 76 focused and 2,060 full-suite tests passed on commit
  57176c82957221de771c6df44258442541871faf (14 optional skips).
- Structural audit is read-only and conservative.
- Review evidence currently references source-page IDs from the catalog.
- There is no automatic source ranking, reputation score, or truth promotion.
- Reviewer identifiers and review dates are caller-supplied; the runtime does
  not authenticate the reviewer.
- Review evidence references catalog page IDs; the audit does not independently
  verify the quality of the review argument.
- Reviews are currently recorded through a programmatic runtime API; there is
  not yet a CBit-native review/mutation envelope.
- A human reviewer must supply and justify every reliability assessment.
