# Legacy CandidateEnvelope v2 Migration 001

- **Branch:** `knowledge/legacy-envelope-migration-v1`
- **Base:** `knowledge/transcriber-protocol-v1`
- **Status:** Draft migration; no candidate approval or truth adjudication.

## Scope

Added CandidateEnvelope v2 records to nine older taxonomy batches that previously had candidate propositions and provenance but no v2 envelope files.

| Batch | Candidates | Existing status |
|---|---:|---|
| arts-foundations-001 | 8 | 6 CANDIDATE, 2 NEEDS_REVIEW |
| arts-foundations-002 | 44 | 44 CANDIDATE |
| arts-foundations-003 | 36 | 36 CANDIDATE |
| arts-foundations-004 | 25 | 25 CANDIDATE |
| arts-foundations-005 | 23 | 23 CANDIDATE |
| arts-foundations-006 | 64 | 64 CANDIDATE |
| film-photo-anime-001 | 58 | 58 CANDIDATE |
| film-photo-anime-002 | 26 | 26 CANDIDATE |
| film-photo-anime-003 | 20 | 20 CANDIDATE |
| **Total** | **304** | **302 CANDIDATE, 2 NEEDS_REVIEW** |

## Migration policy

- Candidate records, CBit strings, IDs, statuses, provenance links, and source records were not changed.
- Each new envelope is version 2 and retains the fixed `NOT_ADJUDICATED` truth status.
- Source IDs are copied from the existing candidate-linked provenance records into source metadata.
- Source-specific taxonomy context is retained in the envelope context and qualifiers.
- The 302 existing CANDIDATE classifications receive KIND / GENERIC semantic framing, preserving the existing classification interpretation.
- The two existing NEEDS_REVIEW records retain UNRESOLVED scope and quantification. Their lifecycle status is unchanged.
- No candidate is promoted, rejected, or adjudicated.
- No approved knowledge is modified.

## Validation status

The files were generated from the existing candidate and provenance records. The production CandidateEnvelope loader and core CBit model have not been executed in this environment. Canonical parser acceptance, local tests, and the full corpus validator remain pending.

This migration addresses only the missing envelope files. It does not independently verify source rights or the underlying factual claims.
