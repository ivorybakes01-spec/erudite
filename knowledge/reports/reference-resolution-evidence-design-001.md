# Reference Resolution Evidence Structure — Design Proposal 001

**Status:** PROPOSAL ONLY — NOT IMPLEMENTED  
**Date:** 2026-12-31  
**Branch:** `knowledge/transcriber-protocol-v1`

## Why this proposal exists

The CBit corpus can classify reference phenomena, but it cannot faithfully represent a live reference-resolution problem. The existing CandidateEnvelope v2 records preserve proposition semantics and source metadata; they are not a reference-event ledger. The existing SocialReasoningLedger has intent candidates, participant perspectives, evidence IDs, hypotheses, and interaction memories, but it does not define the full chain from a referring expression to multiple candidate referents, candidate-specific evidence, provisional assessment, and immutable revision.

This proposal defines that missing conceptual structure without changing runtime code, CBit grammar, the relation registry, or approved knowledge.

## Core separation

A referring expression is not its referent. A mention is not the entity it mentions. A candidate is not a selected answer. Evidence is not truth. A participant's perspective is not automatically shared knowledge. A provisional assessment is not a permanent world fact.

The translator may preserve the expression, language, utterance/turn anchor, and structural boundaries. It must not resolve pronouns, demonstratives, or other referring expressions. Resolution is performed by the reasoning system using evidence and context.

## Proposed record family

The accompanying `reference_resolution_evidence_v1.proposal.json` is the machine-readable draft. It proposes seven record types:

1. **ReferenceEvent** — a particular observed referring expression, with source anchor and conversation context.
2. **Mention** — a discourse mention or perceptual scene item that might be relevant. It remains distinct from entity identity.
3. **Candidate** — one possible referent for one event. Candidate sets may be empty, singular, or ambiguous.
4. **Evidence** — candidate-specific support, weakening, or non-discriminating information, with source anchor and epistemic status.
5. **Perspective** — a participant-attributed view of a candidate, not a claim of objective truth or mutual knowledge.
6. **Assessment** — a versioned provisional interpretation, including unresolved and ambiguous outcomes.
7. **Revision** — an append-only link from a superseded assessment to a new assessment and the evidence that triggered the change.

## Required safeguards

- Preserve both supporting and weakening evidence.
- Keep observed, reported, inferred, and assumed evidence distinct.
- Do not assume the most recent mention is the referent.
- Do not assume a participant knows something because it appears in the conversation log.
- Do not require a single answer. Ambiguous and unresolved are valid states.
- Do not let a selected referent become an approved world fact.
- Preserve prior interpretations when later clarification changes the current assessment.
- Do not merge conversation-local candidates into persistent real-world entities without independent identity evidence.
- Do not introduce new CBit predicates to imitate event/evidence links. The proposed structure is a typed adjunct ledger until a deliberate architecture decision is made.

## Existing architecture fit

### CandidateEnvelope v2

The current envelope carries proposition polarity, scope, quantification, context, modality, qualifiers, and source metadata, and fixes truth status to NOT_ADJUDICATED. It is appropriate for isolated proposition candidates, not for a changing multi-candidate reference event. Expanding its qualifiers into an event graph would overload its purpose.

### SocialReasoningLedger

The current ledger already contains useful adjacent patterns:
- `IntentReading` retains multiple candidate intents and evidence IDs.
- `PerspectiveRecord` attributes a proposition to an agent and context.
- `SocialInferenceCandidate` retains premise IDs and a hypothesis ID.
- `SocialMemory` retains participants, source, evidence IDs, and context.

The reference proposal should reuse compatible validation and provenance conventions where possible, but should not silently repurpose intent or social-memory records as referent records.

### WorkingContext

The discourse runtime stores explicit sentence-to-sentence relations as temporary context and does not promote unmarked adjacency into a relation. That is a useful precedent: discourse links remain context-local and do not become permanent facts. Reference candidates should likewise remain local to the reference event.

## Example lifecycle

A sentence contains the expression `it`. The translator emits its span and utterance anchor, without deciding what it means. Reasoning identifies possible candidates from prior mentions and the available scene. For each candidate, it records separate evidence: grammatical and semantic compatibility, discourse structure, event roles, physical scene, gesture, interaction history, and participant reports where available. Evidence may support one candidate, weaken another, or fail to discriminate.

If two candidates remain viable, the assessment is AMBIGUOUS or UNRESOLVED. Eru may ask for clarification rather than guess. If a later turn clarifies the intended referent, the system records the new evidence and a new assessment, with a revision link to the prior one. The original inference remains inspectable.

## Decisions deliberately not made

This is a design proposal, not an implementation authorization. The package location, identifier strategy, calibrated confidence representation, EvidenceRecord integration, and boundary between runtime assessment states and human-governance states remain open. No runtime code or schema version was changed. No tests are claimed.

## Validation status

- Proposal JSON parsed and structural field consistency inspected.
- Seven record types and controlled-value sets documented.
- Required invariants checked for internal consistency.
- **Not run:** Python tests, parser tests, runtime tests, persistence tests, or integration tests, because no executable code was changed.
- No candidate propositions added; no candidate lifecycle status changed; no approved knowledge writes.
