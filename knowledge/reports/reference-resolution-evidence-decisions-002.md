# Reference Resolution Evidence — Architecture Decisions 002

**Status:** Design decisions resolved; implementation not yet started  
**Branch:** `knowledge/transcriber-protocol-v1`  
**Date:** 2026-12-31

## Decisions

The five open decisions in proposal 001 are resolved using existing repository conventions. These decisions establish an isolated v1 implementation contract; they do not change CBit, approved knowledge, or translator responsibilities.

1. **Package:** `eru/knowledge/core/reference_resolution.py`. The feature is a core reasoning ledger adjacent to `SocialReasoningLedger` and `semantic_core`. A dedicated package can be extracted later without changing the record contract.
2. **Identity:** opaque UUID strings for event, mention, candidate, evidence, perspective, assessment, and revision records. Candidate IDs are not `ConceptId`: the latter represents persistent referent identity, while candidate identity must remain local and unresolved. Conversation/context IDs scope the ledger.
3. **Confidence:** no numeric confidence or interval in v1. There is no calibrated reference-resolution scoring method. Candidate-specific evidence, direction, epistemic status, provenance, and explicit unresolved states are retained instead.
4. **Evidence integration:** reference evidence is an adjunct event ledger. Optional explicit links to existing `EvidenceId` and `PropositionId` may be carried, but the existing proposition-bound `Evidence` type is not reused as candidate evidence. Its SUPPORTS/CHALLENGES stance cannot represent candidate-level NONDISCRIMINATING evidence without semantic distortion.
5. **Assessment states:** all six assessment statuses are runtime interpretation states. Human approval/governance remains a separate process and must not be folded into a reference assessment.

## Implementation contract

- JSON-compatible snapshot with explicit format/version.
- Strict validation for duplicate IDs, missing parent records, invalid cross-event links, unsupported enum values, and invalid revision chains.
- Append-only records; revisions point to prior and new assessments. Existing assessments are never edited or deleted.
- A selected candidate must belong to the same event and have at least one SUPPORTS evidence record. Weakening evidence is retained.
- No candidate ID aliases a persistent ConceptId. Entity linking is a later explicit operation.
- Initial scope is a standalone ledger exposing record, query, validation, serialization, and restoration APIs.
- Workspace integration follows only after isolated tests pass.
- No CBit parser, relation registry, CandidateEnvelope, approved knowledge, or translator changes.

## Rationale from repository inspection

- `semantic_core.py` defines `ConceptId` as persistent identity and `EventId` separately; it also uses immutable dataclasses and explicit evidence origins.
- `SocialReasoningLedger` uses UUID strings for its own record identities and strict JSON snapshot versioning, providing the closest persistence convention.
- Existing `Evidence` is bound to a `PropositionId`, has SUPPORTS/CHALLENGES stance, and a confidence value. It is therefore not a safe direct container for reference-candidate evidence.
- `WorkingContext` keeps discourse relations temporary and context-local; the reference ledger follows that boundary.
- The current workspace composes independent ledgers, so a standalone module is consistent with the architecture.

## Validation

- Re-fetched and inspected the current branch's semantic IDs, evidence types, social ledger, workspace composition, and discourse relation tests.
- All five prior open decisions now have explicit resolutions.
- No executable code was changed; no runtime or test result is claimed.
- Next implementation batch can proceed without further architecture choices, while retaining the isolation and append-only constraints above.
