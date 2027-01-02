# Agency v3: Integrated Independent Agency

Status: implementation in progress. This document is the acceptance contract and persistent backlog for the milestone. It does not claim that the capabilities below are implemented.

## Architectural invariants

1. CBit remains the only Eru-facing communication protocol. No English command parser is introduced here.
2. Evidence is not truth. Every evidence-dependent operation revalidates proposition binding, active lifecycle state, stance, scope/context, and current assessment.
3. A derived conclusion remains provisional/inferred until the existing explicit adjudication process changes its status.
4. Agency may recommend or refuse an action; it does not itself execute external actions.
5. Creator authority over instructions is distinct from authority over factual claims. Disagreement is recorded and explained, never silently converted into an override.
6. Missing, stale, conflicting, forged, or insufficient evidence must produce a bounded refusal/review state, not a guessed answer.
7. Existing SemanticCore, planning, learning, reasoning-controller, action-guard, and runtime services should be composed rather than duplicated.

## Acceptance criteria

### A3-01 — Mandatory action authorization
- Identify every external action execution entry point in runtime and environment adapters.
- Route every entry point through one central authorization contract before side effects.
- Bind authorization to the exact action identity, current state/version, context, consequence, reversibility, authority, and evidence basis.
- Revalidate evidence immediately before execution; reject stale or mismatched preflights.
- Fail closed on missing policy, missing consequence classification, provider exceptions, persistence failures, or unknown action identity.
- Preserve explicit human authorization requirements for high-consequence and irreversible actions.
- Record authorization, refusal, and execution outcome separately. Authorization is not proof of execution.

### A3-02 — Evidence-grounded mistake lifecycle
- Detect candidate errors from prediction/outcome mismatch, contradiction, invalidated premises, failed replay, and explicit feedback.
- Keep candidate error distinct from confirmed mistake and from root-cause attribution.
- Link each candidate to the exact decision, expected outcome, observed outcome, CBit premises, evidence, and reasoning trace.
- Propose a correction without rewriting established knowledge.
- Validate a correction against independent/current evidence and held-out checks where applicable.
- Preserve prior versions and allow explicit adjudication or rejection.
- Reopen review when supporting evidence is withdrawn or contradicted.

### A3-03 — Curiosity and information-seeking lifecycle
- Discover information gaps from unresolved questions, uncertain decisions, failed predictions, and objective planning.
- Persist proposals with rationale, priority, context, evidence basis, and lifecycle state.
- Turn an approved proposal into a bounded information request with a declared source/tool, scope, budget, and expected evidence shape.
- Require permission/authorization before external retrieval or other side effects.
- Record source, retrieval time, raw result reference, and provenance without treating retrieved content as truth.
- Evaluate relevance, source reliability, contradiction, and whether the gap was actually resolved.
- Close, defer, or reopen the proposal with an auditable reason.

### A3-04 — Creator instruction and factual-claim evaluation
- Represent instructions separately from propositions asserting facts.
- Evaluate factual claims against evidence using the ordinary SemanticCore path.
- Evaluate instructions for authority, scope, applicability, conflict, safety, feasibility, and consequences.
- Preserve creator authority where it is legitimate without treating creator factual assertions as automatically true.
- Produce a traceable disagreement with the exact disputed CBit, supporting/counter evidence, uncertainty, and requested adjudication.
- Never silently override an instruction or silently accept an unsupported factual premise.

### A3-05 — CBit-native agency interface
- Add only syntax that is compatible with the canonical CBit contract and parser.
- Provide inspectable operations for objective, curiosity, assumption challenge, self-review, disagreement, and action-deliberation status.
- Keep command identity, context, evidence references, and result status explicit.
- Reject malformed, ambiguous, unauthorized, replayed, or context-mismatched commands.
- Integrate dispatch into EruditeRuntime without bypassing existing conversation or learning flows.

### A3-06 — Cross-system adversarial validation
Tests must cover integrated sequences, not only isolated methods:
- stale/withdrawn evidence between deliberation and execution;
- action ID/state/context substitution and replayed authorization;
- missing/forged/foreign evidence and conflicting support;
- provider exception and persistence failure;
- prediction mismatch with multiple possible causes;
- correction that conflicts with independent evidence;
- curiosity request without authorization, untrusted source results, and unresolved contradictions;
- creator instruction versus creator factual assertion;
- authority/scope mismatch and conflicting instructions;
- CBit malformed input, duplicate commands, replay, and session/context leakage;
- crash/restart recovery of every durable lifecycle.

## Release evidence required

For each acceptance criterion report separately:
- implemented code and integration points;
- focused test results;
- full-suite test results;
- manually inspected boundary/failure cases;
- independently verified behavior (only when actually observed);
- known limitations and remaining backlog.

No overall "independent agency complete" claim until all six criteria are implemented and cross-system tests pass. A passing unit suite alone is not evidence of general autonomy, consciousness, or reliable real-world behavior.

## Validation record — reasoning and action-safety slice

- GitHub Actions workflow `Reasoning regression`, commit `9ea297dc4488d7f3bad21d9f53c02ac4b354e0ae`: **68 tests passed**.
- GitHub Actions workflow `Reasoning regression`, commit `7d1461e58c7eddf9c7fe39c8493071ae47b1ecc1`: **75 tests passed** after adding evidence-backed mismatch review and shared agency-guard integration.
- Historical verification note: commit `c965b74cf682511b946cd25f53d893177a40ffd7` passed 75 focused tests. Its general workflow was blocked by a knowledge-catalog claim-kind mismatch; that mismatch has since been corrected in commit `328873dd62386e83a6bdaee7926e16a8857042de`, with a regression test added in `42e3c408499419cbff57e50778ddb4c79dff4f87`. The fix is committed but awaits a local full-suite rerun.
- Latest reasoning verification: commit `badd310b6e94c9dab9beee0f0aa21a7655a08b15` passed **77 focused tests**, including the complete mismatch-to-provisional-correction path and stale-evidence refusal.
- This focused run includes semantic action-transition review, cognitive-runtime integration, scientific experiment authorization, bootstrap authorization, grid-world training/evaluation, interactive exploration, and reasoning-cycle regression tests.
- The general `Python tests` workflow on the earlier commit failed during its focused import step before the full suite could run. The catalogue validator and scientific-runner tests have since been updated; see the verification note above. Full-suite validation remains pending.
- The knowledge catalog was not modified in this reasoning batch. The full project suite therefore remains unverified; do not interpret the focused 68-test pass as a full-suite pass.

## Implementation log

### Batch 6 — semantic action-transition review

Implemented:

- Added `eru/knowledge/world_transition.py`, composing existing situation comparison and causal assessment rather than creating a second truth store.
- A review requires an exact action proposition that is currently SUPPORTED with active supporting evidence, an explicit action timestamp, and two comparable snapshots.
- Candidate effects must be currently supported, evidence-backed, and in the same context as the action. Only explicit event timestamps are used.
- Event timestamps outside the snapshot interval are not used for temporal assessment. Caller-supplied timestamps are explicitly marked unauthenticated.
- Temporal precedence remains a non-causal classification. Confounders and alternative explanations remain open.
- Missing observations and withdrawn support are not converted into delete effects. The review does not mutate SemanticCore or register a planning action.
- Added `CognitiveRuntime.review_action_transition()` and a CBit ANSWER envelope, with the same pre-output review path.
- Added focused knowledge and runtime regression cases for temporal order, reverse order, missing timestamps, timestamp bounds, context mismatch, unsupported action, unknown action, no mutation, and runtime response.

Limitations:

- This is one observed sequence, not a validated reusable transition model.
- Existing `WorldContextEngine`, `ActionOutcomeHypothesisGenerator`, `SymbolicActionOutcomeModeler`, and `ActionEvaluator` remain separate systems. Their records are not silently copied into SemanticCore.
- The semantic review is not yet connected to multi-trial experiment learning, no-action controls, or an authenticated timestamp provider.
- No local or CI test execution is claimed for these remote repository writes.

### Batch 7 — fail-closed scientific execution entry points

Implemented:

- `ScientificExperimentRunner.execute()` now refuses to execute when no action guard is supplied, and rejects non-boolean or refused authorization.
- `ScientificExplorationSession` applies the same guard to bootstrap trials and routes selected experiments through the guarded runner. Missing or refused authorization stops the session before the environment call.
- `GridWorldBenchmark.train()` and `evaluate()` now require explicit action guards. Evaluation rechecks visible state and action legality after approval and immediately before execution.
- `CognitiveRuntime.create_action_guard()` now exposes the existing `AgencyActionGuard` bound to the runtime's shared persistent `AgencyCoordinator`, so the same preflight contract can be supplied to the guarded scientific entry points.
- Added regression coverage for missing/refused/non-boolean guards and state-change-after-authorization behavior.
- Added a typed `ActionAuthorizationError` so sessions distinguish explicit guard refusal from unrelated adapter/provider exceptions. Provider failures still propagate and no environment call is made.

Limitations:

- This closes the audited scientific runner, bootstrap session, and grid-world benchmark pathways. It does not prove every environment adapter or every direct caller is protected by a universal action gate.
- The guard is still supplied by the environment/application caller; a trusted consequence classifier and common authorization provider remain unfinished.
- Adapter-level atomic state-token execution is still needed to close races between the final state check and a side effect.

### Batch 8 — evidence-backed action outcome mismatch review

Implemented:

- Added `CognitiveRuntime.review_action_outcome()` to compose the existing `ActionEvaluator` with `AgencyCoordinator.evaluate_self()`.
- Prediction/observation comparison remains dimension-wise; no aggregate utility score is invented.
- Only concrete `DIFFERENT` dimensions create a candidate mismatch signal. Unknown or unpaired dimensions remain inconclusive.
- Every mismatched observed dimension must have an exact evidence-ID-to-proposition binding. The agency coordinator revalidates the current proposition/evidence support before persisting the self-evaluation.
- Missing, extra, stale, foreign, or incorrectly bound evidence cannot create a mistake signal.
- Successful mismatch review records `SELF_EVALUATION` only. It does not diagnose root cause, rewrite a proposition, or automatically create/promote a correction.
- Results pass through the shared pre-output review and return a CBit ANSWER envelope.
- Integrated tests now carry a recorded mismatch through the existing correction-proposal path, verify that a supported candidate remains `REVIEW_REQUIRED`, and verify that withdrawing the original mismatch evidence blocks correction proposal.

Limitations:

- The decision reference and evidence-to-dimension mapping are caller-supplied; they are not authenticated by this method.
- Semantic relevance of a cited proposition to a particular evaluation dimension remains an explicit caller responsibility.
- Root-cause diagnosis and held-out correction validation remain separate unfinished work.

### Batch 1 — action-gate hardening and runtime composition

Implemented on the Agency v3 branch:

- Interactive scientific exploration now fails closed when no action guard is supplied. A missing guard no longer implicitly authorizes an action.
- The environment's visible state and currently legal action are rechecked after guard approval and immediately before calling the adapter's execution method.
- Regression tests cover absent-guard refusal and a state change between authorization and execution.
- `EruditeRuntime` now exposes an `AgencyCoordinator` bound to the same `DeveloperInterface` and persistent `AgencyLedger`; an integration test checks those shared references.

Not yet established:

- This is one known action pathway, not proof that every external action entry point in every adapter is centrally gated.
- The post-authorization observation check narrows the race but cannot provide atomicity against a concurrent environment change between the final observation and adapter side effect. Adapters need a state-version/token or atomic conditional-execution contract for that guarantee.
- The current guard callback remains environment-supplied; this batch does not yet provide a universal trusted consequence classifier or authorization provider.
- Curiosity lifecycle, autonomous error diagnosis/correction, creator instruction-vs-fact separation, and CBit-native agency command dispatch remain unimplemented.
- No test execution is claimed from remote repository writes. Local focused and full-suite validation is pending.

### Batch 2 — bounded curiosity lifecycle

Implemented on the Agency v3 branch:

- Curiosity proposals can now be converted into durable, explicitly authorized information-request records.
- Each request records source/tool identity, scope, bounded budget, expected evidence shape, and authorization reference.
- Authorization revalidates the proposal's original evidence against current SemanticCore state; withdrawn, missing, mismatched, or unsupported evidence blocks the request.
- Results must match the authorized source. A result marked resolved must include currently supported evidence bound to the exact propositions.
- Proposal, request, and result records are append-only and can be retrieved as one lifecycle history.
- The coordinator does not perform external retrieval. A trusted connector must execute the authorized request, preserve source provenance, and ingest claims/evidence before result review.

Remaining gaps:
- Authorization references are identifiers supplied by trusted ingress; this subsystem does not authenticate the authorizer.
- There is not yet a connected-source executor, budget enforcement at the connector boundary, or a complete defer/reopen/retry state machine.
- The lifecycle is therefore a durable authorization and evidence-review foundation, not yet complete autonomous information-seeking.

### Batch 3 — mistake signals and provisional corrections

Implemented on the Agency v3 branch:

- The coordinator can discover recorded prediction/outcome mismatches and revalidate every referenced evidence item against current SemanticCore state.
- Withdrawn, missing, foreign, or otherwise unsupported evidence makes the signal non-current.
- A correction candidate can be recorded only against a current mistake signal, existing original/candidate propositions, and currently supporting evidence for the candidate.
- Correction records retain the originating mistake signal and are explicitly marked `REVIEW_REQUIRED` and `adjudicated: false`.
- Creating a correction candidate does not modify proposition status, retract evidence, or promote the candidate.
- Tests cover supported correction proposals and withdrawn-evidence rejection.

Remaining gaps:
- Mismatch discovery currently starts from recorded self-evaluations. It does not yet autonomously detect every failed inference, contradiction, or invalid proof replay across the reasoning engine.
- Root-cause diagnosis and correction validation against held-out evidence are not yet automated.
- Explicit user adjudication is still required before any correction changes established knowledge.

### Batch 4 — CBit-native runtime query surface

Implemented on the Agency v3 branch:

- `EruditeRuntime.query_agency_cbit()` accepts a canonical `CBitInput` or an existing CBit tuple string parsed by the established CBit parser.
- Read-only query predicates expose active objectives, typed agency record collections, current mistake-signal reviews, and curiosity lifecycle history.
- The dispatcher rejects extra components and typed data for this deliberately narrow query contract rather than silently ignoring them.
- The result type is exported from `eru.runtime`.
- Tests cover tuple parsing, objective retrieval, record retrieval, and malformed extra components.

Remaining gaps:
- This is a read-only query surface, not the full CBit command interface. Mutation requests, authorization envelopes, response serialization as CBit, replay protection, and session binding remain outstanding.
- The query vocabulary is an explicit runtime-level convention; it does not alter the canonical CBit grammar or proposition schema.

### Batch 5 — creator instruction/factual-claim separation

Implemented on the Agency v3 branch:

- Creator instructions are persisted as authority-bearing directives with requested action, scope, and authority reference. Their truth assessment is explicitly `NOT_APPLICABLE`.
- Creator factual assertions are reviewed as SemanticCore propositions. Without evidence they are recorded as `UNVERIFIED`; creator identity alone is explicitly not treated as evidence.
- Supported evidence is revalidated through the ordinary coordinator evidence-review path.
- A creator instruction can be challenged with evidence-backed claims without fabricating an opposite-polarity proposition for the instruction itself. The disagreement remains `REVIEW_REQUIRED`; no silent override occurs.
- Tests cover directive/fact separation, unsupported factual claims, and review-required instruction challenges.

Remaining gaps:
- The supplied authority reference is not authenticated by this subsystem.
- Instruction evaluation still needs a complete policy for authority scope, applicability, feasibility, conflicts, safety, and consequences.
- Evidence-backed claims supplied as reasons for a challenge are not by themselves a formal proof that the requested action is invalid; the recorded disagreement remains provisional.

### Batch 6 — explicit authorization for controlled environment integrations

Implemented on the Agency v3 branch:

- GridWorld training now supplies an explicit guard that checks the selected experiment is still a currently legal adapter action. The benchmark is a bounded local simulation; its sweep policy chooses the experiment, and the adapter owns the legal-action boundary.
- The Minesweeper web game now supplies an explicit guard for the configured game policy. Risk-taking remains controlled by the selected decision mode and its risk policy; the guard independently rejects actions that are no longer legal.
- Minesweeper environment tests and web-session fixtures now supply explicit guards rather than relying on the old implicit-execution behavior.
- The generic session still refuses to execute when no guard is supplied. The fail-closed regression test remains in place.

Important boundary:

- These environment-specific guards restore authorization for these controlled test/demo paths; they are not substitutes for the full AgencyActionGuard consequence-and-evidence preflight. They do not establish universal coverage of external action entry points.
- The focused test run that exposed the regression has not yet been repeated against these changes. Remote commits are implemented, not tested or independently verified.
