# Unified Cognitive Runtime v1

## Purpose

`CognitiveRuntime` is the CBit-native application entry point that composes
Eru's existing conversation, evidence reasoning, mathematics, learning, and
agency services. It is an orchestration boundary, not a replacement inference
engine and not a natural-language translator.

Communication remains through explicit CBit message envelopes. English readbacks are presentation output only; they do not become a second
input protocol or change the meaning of a CBit. Direct request responses use
the existing ANSWER message act and expose a CBit result when one exists.

## Dispatch

The primary `EruditeRuntime.handle()` routes CBit `REQUEST` messages through
its owned `CognitiveRuntime`. The runtime accepts a `ConversationMessage` or
an explicit message envelope. It does not infer a task from arbitrary prose.

| Message/request | Route |
| --- | --- |
| ASSERTION, QUESTION, GREETING, THANKS, GOODBYE | Existing `EruditeRuntime` and `ConversationLoop` |
| ANSWER | Durable learning dialogue, requiring trusted proposition binding |
| `(ERU REQUEST_AGENCY_OBJECTIVES ACTIVE)` | Evidence-aware agency objective query |
| `(ERU REQUEST_AGENCY_RECORDS KIND)` | Agency record query |
| `(ERU REQUEST_MISTAKE_SIGNALS ALL)` | Current mistake-signal review |
| `(ID REQUEST_CURIOSITY_HISTORY HISTORY)` | Curiosity lifecycle query |
| `(ERU REQUEST_MATHEMATICAL_DERIVATION PROBLEM)` | Supported CBit mathematical derivation |
| `(ERU REQUEST_REASONING_TASK GOAL_REFERENCE)` | Run bounded reasoning on one existing canonical CBit goal |
| `(ERU REQUEST_REASONING_TASK TASK_REFERENCE)` | Resume an existing saved reasoning task using its CBit-safe reference |
| `(ERU REQUEST_LEARNING_REVIEW ACTIVE)` | Run bounded learning review and issue selected CBit questions |
| `(ERU REQUEST_MEMORY_SEARCH QUERY_<UTF8HEX>)` | Search working, long-term, and episodic memory |
| `(ERU REQUEST_MEMORY_REVIEW MEMORY_<UTF8HEX>)` | Read-only retention, association, and revision review |
| `(ERU REQUEST_MEMORY_DECISIONS MEMORY_<UTF8HEX>)` | Read memory adjudication history |
| `(ERU REQUEST_SELF_MODEL_SNAPSHOT LATEST)` | Read capabilities, internal state, commitments, and action attribution |
| `(ERU REQUEST_SELF_MODEL_GUIDANCE LATEST)` | Read current self-model deliberation guidance |
| `(ERU REQUEST_SELF_MODEL_GUIDANCE CONTEXT_<UTF8HEX>)` | Read guidance for one explicit context |
| `(ERU REQUEST_PLAN_PROPOSAL OBJECTIVE_<UTF8HEX>)` | Create a persistent, unactivated plan proposal using the existing planner |
| `(ERU REQUEST_PLAN_PROGRESS PLAN_<UTF8HEX>)` | Read plan and step progress |
| `(ERU REQUEST_PLAN_HISTORY PLAN_<UTF8HEX>)` | Read append-only plan lifecycle events |
| `(ERU REQUEST_PLAN_ALTERNATIVE ALTERNATIVE_<UTF8HEX>)` | Create a separate proposal from a stored planner alternative |

Unknown operations, malformed requests, and unsupported CBit components are
refused. The runtime never silently drops a role, modifier, typed payload, or
other component to make a request fit.

Memory queries and IDs may contain characters that are not legal CBit labels.
Obtain reversible uppercase-hex references with
`CognitiveRuntime.encode_reference("QUERY_", query)`,
`CognitiveRuntime.encode_reference("MEMORY_", memory_id)`, or
`CognitiveRuntime.encode_reference("CONTEXT_", context)`. Search results
return `RETURN_MEMORY_MATCH` or `RETURN_EPISODE_MATCH` references; the
corresponding records remain in their source stores. Memory review and
self-model requests are read-only. Their `RETURN_*` CBit tuples are typed
references to records or review directives, not new SemanticCore world
assertions. Promotion, revision, and relationship adjudication remain explicit
runtime API operations; CBit mutation commands are not enabled until their
adjudication envelope is specified.

Saved task IDs and proposition IDs may contain characters that are not legal
CBit labels. Obtain reversible CBit-safe references with
`CognitiveRuntime.reasoning_task_reference(task_id)` for a saved task or
`CognitiveRuntime.reasoning_goal_reference(proposition_id)` for an existing
canonical CBit goal. The resulting `TASK_<uppercase UTF-8 hex>` label resumes
a task; `GOAL_<uppercase UTF-8 hex>` runs the bounded controller against that
exact existing CBit proposition. Goal requests do not create or assert a goal,
and the objective wording is fixed metadata rather than an interpretation of
free text. Both references are validated and decoded before lookup.

The Python API also exposes `run_cycle(ReasoningCycleRequest)` for explicitly
structured reasoning, scenario exploration, planning, ethical deliberation,
and decision evaluation. It uses the same coordinator and returns every stage
in the trace. These richer operations still require their structured inputs;
the runtime does not synthesize a scenario or consequences from a short CBit.

## Shared deliberation

Every normal conversation turn already passes through `ReasoningCycle` and
`PreOutputDeliberator`. This integration now also routes direct mathematical,
agency, saved-reasoning, and learning operations through the same content,
communication, and context review before returning their result.

The returned `CognitiveRuntimeResult` preserves:

- selected operation and status;
- an outgoing `ANSWER` message envelope for direct CBit requests, including a
  resumable task reference when a reasoning task was run;
- canonical CBit output when an operation produces a replay-verified derivation
  result or a supported CBit goal;
- each issued learning question as its own CBit question entry in the answer;
- explicit `CBIT: NONE` for non-propositional service results rather than an
  invented predicate;
- ordered operation trace and rationale;
- service-specific result (when applicable);
- optional English readback;
- the shared `ReasoningCycleReport` for the final review.

Provisional mathematical results, unresolved reasoning tasks, exhausted
reasoning budgets, unknown task references, and integrity failures are
explicitly treated as requiring caveats or review by pre-output deliberation.
Review does not promote knowledge or rewrite the result.

## Shared action authorization adapter

`create_action_guard(spec_provider)` returns a `SelfModelActionGuard`
wrapping the existing `AgencyActionGuard`, the persistent
`AgencyCoordinator`, and this runtime's `SelfModelCoordinator`. The
environment/application supplies a fresh `ActionDeliberationSpec` for each
exact action and visible-state pair. The agency preflight runs first and is
persisted. A context-matching self-model snapshot can then add a conservative blocker
for high uncertainty, low confidence, objective conflict, cognitive load, or
risk. Global or unrelated-context state is never silently reused. The
self-model gate is persisted separately and the callable returns only
an authorization boolean; it never executes the action. Missing internal state
is recorded but does not override the existing agency policy in this version.

The returned callable can be supplied to the scientific runner, scientific
exploration session, and grid-world benchmark. This composes the existing
authorization service rather than creating a parallel policy. The
`spec_provider` remains responsible for constructing an accurate state-bound
action model, consequence classification, reversibility, authority, and
evidence basis. Its identity and supplied claims are not authenticated by this
adapter.

## Prediction/outcome mistake review

The cognitive runtime exposes `review_action_outcome(predicted, observed,
decision_id, evidence_basis, source)`. It composes the existing
`ActionEvaluator` comparison with `AgencyCoordinator.evaluate_self`.

Only a concrete predicted-versus-observed dimension difference is considered
a mismatch. Every mismatched observed dimension must have an explicit
proposition/evidence binding. The AgencyCoordinator revalidates that evidence
against the current SemanticCore before recording a `SELF_EVALUATION`
mismatch. Missing or unbound evidence leaves the mismatch unverified.

A recorded mismatch is a review signal, not an automatic diagnosis of root
cause and not an automatic correction. The existing agency correction workflow
can later accept a separately supported candidate, but it requires the mistake
signal's evidence to remain current and leaves the correction in
`REVIEW_REQUIRED` until adjudication. No proposition is changed by mismatch
review. The caller-supplied decision reference and evidence-to-dimension
mapping remain explicit trust boundaries.

## Observed action-transition review

The cognitive runtime also exposes
`review_action_transition(before, after, action_proposition_id,
action_observed_at)`. It composes the existing situation comparison and
conservative causal assessment services.

The action must be a currently supported proposition with active supporting
evidence. Candidate effects must be supported in the later snapshot and share
the action's context. Only explicit event timestamps are used for temporal
ordering; an observation timestamp is not substituted for an event timestamp.

The result is a review packet, not a causal conclusion or executable action
model. It preserves alternative-cause/confounder warnings, does not infer
deletions from missing observations, does not mutate SemanticCore, and does
not register a Planning ActionSchema. One observed sequence is insufficient
to validate a reusable transition model.

## Ownership and safety boundaries

- The wrapped `EruditeRuntime` owns the shared interface, conversation loop,
  learning journal, and agency ledger.
- `CognitiveRuntime.close()` closes only the dispatcher; it does not close the
  wrapped runtime or its stores.
- Assertions are handled by the existing conversation layer and remain
  evidence-bearing user reports, not automatically established truths.
- Learning answers still require a trusted ingress adapter to authenticate the
  speaker and bind the answer to a canonical proposition with direct evidence.
- Mathematical derivations use supported relationship/operand CBits, preserve
  provenance, and remain inferred/provisional.
- The CBit-only interactive shell opts into the source-backed Human Knowledge
  v1 catalog at startup. Other callers can opt in with
  load_human_knowledge_catalog=True; the default runtime constructor remains
  opt-in to avoid silently changing existing workspaces.
- Agency queries are read-only. This runtime does not execute external actions.
- CBit reasoning requests can reference an existing canonical CBit goal or a
  saved task. They cannot create a proposition from prose or silently turn a
  query into an assertion.
- `run_cycle(ReasoningCycleRequest)` exposes the existing structured scenario,
  planning, ethical-deliberation, and decision-evaluation stages through the
  same coordinator; it does not infer missing scenario or consequence inputs.

## Current limitations

This is the first unified orchestration slice, not a finished general assistant.

1. The operation catalogue is explicit and finite. A new CBit request predicate
   requires an intentional route; an unknown predicate is not guessed.
2. There is no general English-to-CBit understanding path. English readbacks
   are partial presentation only, consistent with CBit remaining the
   communication protocol.
3. There is no autonomous web research, external application control, or
   general multimodal perception in this runtime.
4. Memory recall depends on the configured `ConversationLoop` and supplied
   memory stores. The runtime does not silently create or assume a memory
   database.
5. Scenario simulation, planning, ethical deliberation, and decision evaluation
   are available through `run_cycle()`, but still require explicit structured
   inputs. The runtime does not invent missing scenarios, consequences, or
   action models.
6. A common dispatch entry point does not by itself guarantee every separate
   adapter or direct service call is forced through this entry point.

## Validation

Focused regression coverage is in
`tests/runtime/test_cognitive_runtime.py`. It covers CBit conversation
routing, agency queries, CBit answer envelopes, replay-verified mathematical
CBit output and provisional status, CBit goal execution, saved reasoning-task
resumption and CBit-safe task references, learning review,
structured-cycle orchestration, malformed and unknown requests, unsupported
components, request-context rejection, and dispatcher ownership.

Implementation and test additions are committed, but they have not yet been
executed in the target Linux environment. Run the focused and full suites before
calling this release independently verified.
