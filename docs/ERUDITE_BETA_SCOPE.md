# Erudite Beta Scope and Acceptance Backlog

## Scope decision

The beta includes the first seven capability areas below. **Practical
capabilities are explicitly deferred until after beta** and must not expand the
beta acceptance target.

This document is a scope and backlog record. It does not claim that every
listed capability is complete. Implementation, automated test coverage, and
integrated demonstration are tracked separately.

## Beta capability areas

### 1. Memory and experience

- Meaningful memory formation from explicit, inspectable retention signals.
- Associative links among people, events, ideas, projects, goals, and experiences.
- Ordered experience history, including Eru's own actions and recorded outcomes.
- Relevant retrieval across working, long-term, and episodic stores.
- Non-destructive revision and contradiction review.
- Bounded short-term awareness and durable long-term continuity.

**Current foundation:** Memory Core, episodic memory, conversation-act and
typed-kind salience review, repeated-message rehearsal, typed memory
relationships, waypoints, memory intelligence, Memory Runtime v1, and CBit
read-only retrieval/review. Remaining work includes stronger semantic salience,
deeper associative retrieval, robust cross-session integration, and failure
recovery across store and adjudication-journal boundaries.

### 2. Understanding the world

- Entities, objects, concepts, and typed relationships.
- Events and situation changes.
- Observation/interpretation separation.
- Conservative causal reasoning.
- Time, space, quantities, dimensions, and constraints.
- Explicit unknowns and incomplete environment models.

**Current foundation:** World Understanding v4, situation models, world
constraints, causal candidate assessment, action-transition review, and
experience-linked learning. Remaining work includes broader event semantics
and stronger integration with memory and the self-model.

### 3. Learning

- Evidence-backed relationship learning.
- Provisional hypotheses and explicit review.
- Testing against existing knowledge and held-out cases.
- Cautious generalisation and transfer.
- Pattern and exception recognition.
- Missing-information questions.
- Inspectable learning history and provenance.

**Current foundation:** Learning v1-v6 integration and Continuous Learning
Evolution. Remaining work includes stronger integration of learning with
semantic memory, active information acquisition, and real integrated
demonstrations across changing environments.

### 4. Agency and independent thought

- Persistent objectives and prioritisation.
- Self-evaluation and curiosity.
- Mistake recognition and correction review.
- Assumption challenges and evidence-backed disagreement.
- Consequence evaluation and restraint.

**Current foundation:** Agency v1-v3, the shared agency/action guard, and
Self-Model v1's additional action gate. Remaining work includes broader
persistent goal continuity and end-to-end validation of disagreements and
action preflight in real adapters.

### 5. Decision-making and planning

- Objective decomposition.
- Alternative comparison and outcome assessment.
- Risk and uncertainty evaluation.
- Resource-aware plans.
- Progress monitoring and failure recognition.
- Plan revision and outcome-based learning.

**Current foundation:** Advanced Reasoning, ReasoningCycle, ScenarioReasoner,
planning services, action evaluation, agency preflight, and Plan Lifecycle v1
with persistent proposals, explicit activation, sequential progress tracking,
stored alternative paths and separate alternative proposals, evidence-backed
outcomes, blockers, versioned replanning, and forwarding of verified outcomes
into ContinuousLearning. Remaining work includes parallel
dependency graphs, resource inventory integration, calibrated risk estimates,
and automatic pending-outcome replay after runtime restart.

### 6. Communication

CBit remains the underlying communication protocol.

- Question interpretation and answer construction.
- Dialogue continuity.
- Clarification and misunderstanding detection.
- Reasoning-trace explanations.
- Consistent uncertainty communication.
- Appropriate response detail.

**Current foundation:** CBit message envelopes, ConversationLoop, learning
dialogue, CognitiveRuntime, shared pre-output review, output intelligence,
and CBit-native memory/self-model read requests plus plan proposal/progress/
history/alternative-proposal requests. Remaining work includes explicit
adjudication envelopes for
memory and plan mutations, broader capability request coverage, and dialogue
acceptance testing. Do not invent a CBit form where the existing parser/schema
does not support it.

### 7. Self-model and internal state

- Capability and limitation tracking.
- Current goals and commitments.
- Self-action versus external-event attribution.
- Internal computational state.
- Computational emotion-like signals with explicit definitions.
- Understanding how internal state affects decisions.
- Recognising when additional information or assistance is needed.

**Current foundation:** Agency self-evaluation, objective history, and
Self-Model v1 capability ledger, computational-state snapshots, action
attribution, deliberation guidance, and a persistent self-model action gate.
Remaining work includes broader automatic state measurement, calibration, and
applying self-model review consistently across reasoning and planning paths.
Emotion-like signals are operational indicators, not human feelings or evidence
of consciousness.

## Explicitly deferred: practical capabilities

These are **post-beta**, not beta blockers:

- Coding and code comprehension.
- General file and project management.
- Broad tool selection and execution.
- General environment observation and interaction.
- General action verification and error recovery.
- Physical robotics.

Existing infrastructure and experiments may remain in the repository, but
they are not required for beta acceptance. New work on these capabilities
should be placed in a post-beta backlog unless needed to validate a beta
capability through a narrowly scoped test fixture.

## Cross-cutting acceptance requirements

Every beta capability must satisfy all of the following:

1. **Provenance:** preserve where each record, observation, hypothesis, and
   conclusion came from.
2. **Epistemic separation:** evidence, reported memory, observation, inference,
   and adjudicated knowledge remain distinct.
3. **Provisionality:** candidate conclusions do not become established facts
   without the required review and adjudication.
4. **History:** corrections and revisions preserve earlier states and events.
5. **Failure closure:** malformed, stale, ambiguous, contradictory, or
   unauthorised inputs fail closed with inspectable reasons.
6. **Integration:** capabilities use existing canonical stores and services
   rather than creating competing representations.
7. **Traceability:** outputs expose the actual evidence and reasoning basis
   available to the system, not fabricated explanations.
8. **Validation honesty:** report implementation, automated test results, and
   independent integrated demonstrations separately.

## Persistent incomplete-work backlog

The following work remains open even when focused unit tests pass:

- [ ] Memory salience: move beyond typed-kind, epistemic-status, and
      conversation-act heuristics toward semantic relevance while preserving
      inspectable reasons and explicit adjudication.
- [ ] Memory associations: improve beyond lexical/tag overlap; distinguish
      candidate identity, relation, contradiction, and causation without
      collapsing them.
- [ ] Memory durability: close the failure window between memory-store
      mutation and adjudication-journal write; add recovery tests.
- [ ] Memory continuity: integrate working context, episodic recall, long-term
      memory, project memory, and objective history in one reviewed retrieval
      path.
- [ ] World model: richer event/situation semantics and unknown-state tracking.
- [ ] Learning: stronger transfer, active information acquisition, and
      experience-to-memory integration.
- [ ] Agency: unified self-model, persistent goal lifecycle, and integrated
      disagreement review.
- [ ] Planning: parallel dependency graphs, resource inventory integration,
      calibrated risk estimates, and automatic pending-outcome replay after runtime restart.
- [ ] Communication: add CBit-native, adjudication-safe mutation envelopes for
      memory promotion/revision/associations and plan activation/replanning,
      and complete remaining capability request surfaces without free-text
      command guessing.
- [ ] Self-model: broader automatic state measurement, signal calibration, and
      consistent influence across reasoning/planning paths.
- [ ] Beta integration: cross-system failure injection, persistence/restart
      tests, stale-state tests, and end-to-end acceptance scenarios.

Post-beta backlog:

- [ ] Coding and code comprehension.
- [ ] General file/project management.
- [ ] General tool orchestration and execution.
- [ ] General environment interaction, action verification, and recovery.
- [ ] Physical robotics.

## Validation ledger

Update this section only with evidence from actual test runs or demonstrations.

| Capability | Implementation status | Automated tests | Integrated demonstration |
|---|---|---|---|
| Memory stores and structure | Implemented | Existing suite and memory tests | Partial |
| Memory Runtime v1 + ConversationLoop integration | Implemented on this beta branch | Focused integration tests and full Python suite passed: 2,230 tests, 14 skipped, on code commit cf53692 | In-process integration tests; no independent environment demonstration |
| World Understanding v4 | Implemented | User-confirmed passing tests | Partial |
| Learning v1-v6 | Implemented | User-confirmed passing tests | Partial |
| Continuous Learning Evolution | Implemented | User-confirmed full suite passing after provenance fallback | Partial |
| Agency v1-v3 | Implemented | Agency v2 user-confirmed; v3 branch requires its own validation | Partial |
| Advanced Reasoning | Implemented | CI previously passed its reasoning regression and full suite | Partial |
| Communication and CognitiveRuntime | Implemented for memory, self-model, plan proposal/progress/history, and alternative proposals | Included in the 2,230-test full suite; 111 reasoning/action-safety regression tests passed on code commit cf53692 | In-process CBit/runtime integration tests; no independent environment demonstration |
| Plan Lifecycle v1 | Implemented | Focused lifecycle tests and full Python suite passed: 2,230 tests, 14 skipped; 111 reasoning/action-safety regression tests passed on code commit cf53692 | In-process integration tests; no external action execution |
| Self-Model v1 | Implemented with context-specific action gating | Included in the 2,230-test full suite and 111 reasoning/action-safety regression tests on code commit cf53692 | In-process action-gate tests; no independent environment demonstration |
| Practical capabilities | Deferred | Not a beta requirement | Post-beta |

A passing test suite validates only the behavior exercised by that suite. It
does not establish general intelligence, consciousness, or unrestricted
real-world competence.
