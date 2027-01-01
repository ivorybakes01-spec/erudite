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
| arts-relations-001 through 003 | 55 | Specific creator/work propositions framed INDIVIDUAL / NONE; predicate-definition review note |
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
- The 55 arts-relations envelopes explicitly record that `PAINT`, `DRAW`, and `DEPICTS` do not currently have optional metadata entries in the relation registry. They carry `requires_predicate_review=true` as a semantic-definition review note, not as a CBit validity gate. CBit predicates are open vocabulary; these predicates are structurally valid and can be stored without registry entries. Their precise meanings and any predicate-specific inference behavior still need documented definitions.
- No candidate is promoted, rejected, or adjudicated.
- No approved knowledge is modified.

## Validation status

The envelope files were generated from existing candidate and provenance records. The production CandidateEnvelope loader and core CBit model have not been executed in this environment. Local tests and the full corpus validator remain pending.

The three arts-relations batches are not blocked from structural CBit validation by their predicate names. Semantic review remains useful to document the meanings of `PAINT`, `DRAW`, and `DEPICTS` and decide whether any optional inference metadata is warranted. Do not map them to existing predicates if that would distort their meanings.

This migration does not independently verify source rights or underlying factual claims.


## Cross-corpus validator follow-up

The first full-corpus CI run identified three pre-existing v2 envelope files whose records omitted `candidate_id` (animal groups 006: 51; fungi groups 008: 32; plant groups 007: 46). The envelope records were repaired by matching each envelope's exact CBit to the corresponding candidate record and inserting its candidate ID. Counts and CBit values were unchanged. The repair is mechanical and one-to-one: each batch was checked for complete CBit matching and unique candidate IDs. A subsequent full-corpus run is required to confirm the repair and the 12-batch legacy migration together.
