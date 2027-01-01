# Reference Resolution Evidence Ledger — Implementation 003

**Status:** Implemented in isolation; awaiting local test execution  
**Date:** 2026-12-31  
**Branch:** `knowledge/transcriber-protocol-v1`

## Delivered

- Added `eru/knowledge/core/reference_resolution.py` with seven immutable record types: event, mention, candidate, candidate evidence, participant perspective, assessment, and revision.
- Added controlled enums for candidate origin, evidence direction/kind, epistemic status, and assessment status.
- Added an append-only `ReferenceResolutionLedger` with record, assess, revise, validate, and JSON-compatible snapshot/restore APIs.
- Candidate identity is opaque and event-local. No ConceptId is created or modified.
- Evidence may explicitly link existing evidence/proposition IDs, but is not silently converted into proposition evidence.
- Supporting, weakening, and non-discriminating evidence are all retained. Participant perspectives remain attributed.
- A selected candidate must be in the event's candidate set and have candidate-specific SUPPORTS evidence.
- Revisions preserve prior assessments and link the new assessment to the revision and trigger evidence.

## Test coverage added

Eight focused tests cover ambiguity, support gating, cross-event isolation, participant attribution, append-only revision and round-trip serialization, invalid status shapes, duplicate/dangling records, and cross-event evidence rejection.

## Deliberate limits

- No numeric confidence or automatic ranking.
- No automatic entity linking, pronoun resolution, or world-fact promotion.
- No CBit parser, relation registry, CandidateEnvelope, translator, or approved-knowledge changes.
- No workspace persistence integration in this slice; that follows after isolated validation.

## Validation status

The implementation and tests are committed as an isolated slice. Structural review is not a substitute for running the local Python suite. Test execution is pending; no pass claim is made here.
