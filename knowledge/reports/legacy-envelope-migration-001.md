# Legacy CandidateEnvelope v2 Migration 001

- **Branch:** `knowledge/legacy-envelope-migration-v1`
- **Base:** `knowledge/transcriber-protocol-v1`
- **Status:** Draft migration; no candidate approval or truth adjudication.

## Scope

Added CandidateEnvelope v2 records to all twelve older arts/film candidate batches that previously lacked v2 envelopes.

| Batch group | Candidates | Envelope treatment |
|---|---:|---|
| arts-foundations-001 through 006 | 200 | Source-scoped KIND / GENERIC; two NEEDS_REVIEW records remain UNRESOLVED |
| film-photo-anime-001 through 003 | 104 | Source-scoped KIND / GENERIC |
| arts-relations-001 through 003 | 55 | Specific creator/work propositions framed INDIVIDUAL / NONE; predicate-registry review hold |
| **Total** | **359** | **359 v2 envelopes** |

Existing candidate status is preserved:
- **356 CANDIDATE**
- **3 NEEDS_REVIEW**

## Migration policy

- Candidate records, CBit strings, IDs, statuses, provenance links, and source records were not changed.
- Each new envelope is version 2 and retains the fixed `NOT_ADJUDICATED` truth status.
- Source IDs are copied from existing candidate-linked provenance records into source metadata.
- Source-specific taxonomy context is retained in envelope context and qualifiers.
- The 302 arts-foundation/film taxonomy candidates receive KIND / GENERIC semantic framing.
- The two arts-foundations-001 NEEDS_REVIEW records retain UNRESOLVED scope and quantification.
- The 54 arts-relations CANDIDATE records receive INDIVIDUAL / NONE framing because they concern specific named creator/work pairs.
- The one arts-relations-001 NEEDS_REVIEW record retains UNRESOLVED scope and quantification.
- The 55 arts-relations envelopes explicitly record that `PAINT`, `DRAW`, and `DEPICTS` are not registered predicates in the current relation registry. They carry `requires_predicate_review=true`; this migration does not register or validate those predicates.
- No candidate is promoted, rejected, or adjudicated.
- No approved knowledge is modified.

## Validation status

The envelope files were generated from existing candidate and provenance records. The production CandidateEnvelope loader and core CBit model have not been executed in this environment. Local tests and the full corpus validator remain pending.

The three arts-relations batches remain blocked from strict predicate-registry validation until the predicate semantics are reviewed and either mapped to existing relations without distortion or explicitly added through the separate predicate governance process.

This migration does not independently verify source rights or underlying factual claims.
