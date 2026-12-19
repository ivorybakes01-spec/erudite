# General Reasoning Controller: Architecture Audit and First Design

**Status:** Phase One audit complete; a bounded first controller slice is
implemented in `eru/knowledge/core/reasoning_controller.py`. The Test A
walkthrough below describes expected behavior; automated tests now execute that
case through the controller.

## Executive summary

Erudite already has a substantial set of independently callable reasoning
services. The canonical semantic core preserves propositions, evidence,
derivations, scope, context, and CBit roles. A workspace composes those
services, and `DeveloperInterface` exposes them through typed methods. Other
modules provide explicit rule inference, hypothesis tracking, bounded
induction and abduction, planning, comparison, and error analysis.

The missing capability is the **reasoning controller**: no current component
takes an objective and available evidence, identifies the next useful
operation, invokes it, evaluates its result, and repeats or stops. The
DeveloperInterface is an API rather than a controller. The browser workbench
lists operations and asks the user to select one; the interactive runtime
accepts explicit commands. An operation catalog is not an autonomous
selection policy.

The first implementation should therefore add a small, auditable controller
around existing services, not another inference engine and not a
problem-category decision tree. It should record each choice and its basis,
preserve uncertainty, enforce resource budgets, and return an explicit
unresolved result when it cannot make justified progress.

## 1. Scope and evidence examined

This audit follows the current Python package and its tests, particularly:

- [`docs/ARCHITECTURE.md`](./ARCHITECTURE.md) for package and runtime boundaries.
- [`docs/REASONING_ARCHITECTURE_PROPOSAL.md`](./REASONING_ARCHITECTURE_PROPOSAL.md)
  for prior semantic-core decisions and implementation history.
- [`eru/knowledge/core/reasoning_workspace.py`](../eru/knowledge/core/reasoning_workspace.py)
  for service composition.
- [`eru/dev/interface.py`](../eru/dev/interface.py) for the application-facing API.
- [`eru/dev/ui.py`](../eru/dev/ui.py) and
  [`docs/DEVELOPER_INTERFACE.md`](./DEVELOPER_INTERFACE.md) for the browser/API
  operation surface.
- [`eru/knowledge/core/triple_rules.py`](../eru/knowledge/core/triple_rules.py),
  [`eru/knowledge/core/hypotheses.py`](../eru/knowledge/core/hypotheses.py),
  [`eru/knowledge/core/abduction.py`](../eru/knowledge/core/abduction.py),
  [`eru/knowledge/core/induction.py`](../eru/knowledge/core/induction.py),
  [`eru/knowledge/core/planning.py`](../eru/knowledge/core/planning.py), and
  [`eru/knowledge/core/adaptation.py`](../eru/knowledge/core/adaptation.py).
- [`tests/knowledge/test_general_reasoning_architecture.py`](../tests/knowledge/test_general_reasoning_architecture.py),
  [`tests/knowledge/test_planning.py`](../tests/knowledge/test_planning.py), and
  [`tests/knowledge/test_adaptation.py`](../tests/knowledge/test_adaptation.py).

The findings below describe the current implementation rather than assuming
that a package or API name implies autonomous behavior.

## 2. Existing architecture

### Knowledge and evidence

`SemanticCore` is the canonical identity-bearing store for propositions,
concepts, CBits, evidence, and derivations. The reasoner calculates evidence
assessments and can inspect and explain propositions. Evidence stance,
proposition status, derivation, and confidence are distinct; absence of
support is not automatically negative evidence.

`ReasoningWorkspace` composes the core reasoner, explicit rule engine,
hypothesis registry, adaptation ledger, creativity, social, self, emotional,
and communication services. It supports canonical observations that preserve
structure without asserting truth, as well as an explicit text-promotion path.
This is a useful composition root, but it does not own a task loop or decide
what operation to call next.

There are also older graph/runtime and SQLite-backed paths. The package
architecture documentation explicitly describes these as related but distinct
from the in-memory SemanticCore path; interactive runtime and workbench
capabilities should not be presumed to share one persistence path.

### Reasoning services already available

| Service | Existing behavior and limits |
|---|---|
| Explicit rule inference | `TripleRuleEngine` matches declared patterns, tracks premises and derivations, and can iterate to a fixed point. Rules are explicitly registered; a bounded run can report that it did not converge. It does not choose which rules are useful for a new objective. |
| Hypotheses | `HypothesisRegistry` stores candidate interpretations with supporting/challenging evidence and revision history. Adjudication is explicit; a candidate is not a world fact. |
| Induction | `induce_supported_patterns()` finds repeated structural patterns among directly supported observations. `deliberate_on_query()` can search for bounded candidate rules and counterexamples in a query context. Discovery is limited by its input shape and limits; neither is a general controller. |
| Abduction | `abduce_supported_proposition()` proposes missing antecedents for a directly supported effect using already registered rules. It does not establish those missing conditions and cannot invent a relevant rule from no rule base. |
| Planning | Planning searches explicit action schemas toward an explicit, grounded goal. It does not execute actions or autonomously decide the user's goal. |
| Comparison and explanation | CBit comparison separates structure, semantic similarity, and equivalence. The reasoner can produce a provenance explanation and conservative support audit for a proposition. |
| Adaptation | Feedback, decision outcomes, error analysis, and learning-gap reports are recorded and inspected. The documented API does not train a model or automatically revise a rule from feedback. |

Tests already cover important safeguards: category transitivity is
symbol-general and multi-step; scope, quantification, and context constrain
matching; role-aware rules can preserve additional CBit roles; structural
similarity creates a candidate rather than equivalence; reasoning budgets can
return an explicit incomplete result; planning uses explicit goals and
schemas; and snapshots preserve relevant interface state.

### Current control surfaces

`DeveloperInterface` exposes focused methods, while the workbench derives a
catalog from a fixed allowlist of those methods. The browser asks the operator
to select an operation and provide its arguments. The command-line runtime also
routes explicit commands to operations. These are valuable developer and user
interfaces, but neither surface currently performs the general
objective-to-operation loop in `What_To_Do.md`.

The developer snapshot persists workspace state, declarative rules, candidate
rules, action schemas, explicit goals, and (since interface format 9) structured
reasoning task definitions with append-only run summaries. Summaries reference
existing goal and evidence IDs rather than duplicating facts. The Python
controller can resume a saved task by reassessing its goals against current
workspace state and selecting operations again. The browser workbench and
interactive shell expose task listing and resume controls. The shell and Python
API also reopen a task by exact objective text, requiring an ID if that exact
text matches multiple tasks. The shell persists its canonical workspace
automatically at a configurable path.

## 3. Missing components

The gap is orchestration rather than a missing collection of specialized
reasoning algorithms:

1. **Task representation:** a normalized objective, its context, constraints,
   requested output, and a stable task ID.
2. **State assessment:** a controller-readable separation of supported,
   inferred, challenged, conflicting, unknown, and hypothetical information
   relevant to the objective.
3. **Operation contracts:** machine-readable descriptions of each operation's
   purpose, prerequisites, inputs, outputs, side effects, epistemic effect,
   and resource cost. The current API catalog mostly describes method
   signatures and docstrings.
4. **Subgoal and gap generation:** a general way to express what must be
   established or clarified before the objective can be answered. This must
   not encode a separate workflow for “causal”, “inductive”, or other
   problem labels.
5. **Candidate selection:** a policy that considers the actual gap, available
   evidence, operation prerequisites, expected information gain/progress,
   risk, cost, and prior results.
6. **Execution and review loop:** invoke one operation, validate its result,
   update task state, and decide whether to continue, change approach, ask a
   question, or stop.
7. **Trace and stopping contract:** record why each operation was selected;
   distinguish solved, unresolved, blocked-on-user, and budget-exhausted
   outcomes; never imply completeness after a bounded or failed run.
8. **Resumable task state:** persist objective, evidence references, findings,
   failed approaches, outstanding gaps, and budgets without duplicating
   SemanticCore facts.

## 4. Proposed controller design

Add a controller as an orchestration layer over existing services. Keep
language parsing/translation responsible for producing a structured objective
and keep response realization responsible for expressing the controller's
result. Neither should be the authority that decides what is true or which
reasoning conclusion to accept.

### Controller cycle

For each objective:

1. **Represent the task.** Store the objective and scope/context separately
   from world propositions. Do not treat the wording of a question as
   evidence.
2. **Build a relevant state view.** Retrieve exact matching propositions and
   their evidence, assessments, contexts, derivations, and unresolved
   components. Do not convert an unrecorded claim into a false one.
3. **State the current gap.** Describe what is needed to answer the objective
   and which parts are already supported, inferred, contested, or unknown.
4. **Generate applicable operation candidates.** Use capability contracts
   and prerequisites to find operations that could reduce this particular
   gap. Candidates may include “ask for clarification” or “stop”; the
   controller should be able to select no reasoning operation when none is
   useful.
5. **Select by expected progress and safety.** Rank candidates using explicit
   factors such as relevance to the unresolved gap, expected reduction in
   uncertainty, evidence quality, risk of mutating persistent state, and
   remaining budget. Do not map a named problem category directly to a tool.
6. **Execute one operation and inspect its output.** Record inputs, result,
   provenance, state changes, and whether the operation completed. Keep
   observations, inferences, assumptions, and hypotheses distinct.
7. **Reassess.** Recompute the gap and candidate operations from the updated
   state. Detect no-progress loops, repeated failures, new conflicts, and
   incomplete/budget-limited operations.
8. **Stop or continue.** Stop when the objective is adequately supported,
   when no safe/useful action remains, when user evidence is required, or
   when an explicit budget is reached. Report which condition caused the
   stop.

### Suggested component boundaries

- `ReasoningTask`: objective, context, constraints, status, and task-local
  unresolved questions.
- `ReasoningOperation` protocol: a stable name, preconditions, declared
  effects, side-effect class, cost/budget estimate, and typed execution
  result. Initially adapt existing APIs; do not copy their algorithms.
- `ReasoningController`: chooses and sequences operations, checks progress,
  applies budgets, and emits an append-only decision trace.
- `ReasoningTaskStore`: persists controller state and references to existing
  SemanticCore IDs. It must not become another facts database.
- Runtime/workbench adapters: expose “reason about this objective” as a
  distinct operation while preserving existing manual developer tools.

The controller should initially be deterministic and inspectable. It may
compare explicit candidate plans using declared operation contracts and
evidence state, but it should not use an LLM as the authority for truth,
inference, or operation selection. The translator can supply structured
interpretations; unresolved language must remain an explicit gap.

## 5. Test A walkthrough (proposed controller behavior)

### Input

Evidence supplied for this task:

- `(A IS_A METAL)` and `(A ATTRACTED_TO M)`.
- `(B IS_A METAL)` and a supported negative claim that B is not attracted to M.
- `(C ATTRACTED_TO M)`.
- C's material is not specified.

Objective: determine what follows, identify possible explanations, and say
what information would help. No reasoning operation is prescribed to the
controller.

### Controller's proposed reasoning trace

1. **Initial evidence review.** Preserve all five statements with their
   supplied provenance. Mark C's material as unknown; do not insert a
   negative or positive material claim for C.
2. **Identify a useful unresolved question.** The objective has two parts:
   summarize consequences of the observations, and determine whether C's
   attraction establishes anything about its material.
3. **Compare the relevant cases.** A and B share the supplied `IS_A METAL`
   claim but differ on attraction to M. Therefore the evidence does not
   support the universal rule “every metal object is attracted to M”; B is a
   counterexample within the stated test context. Do not generalize from A
   alone.
4. **Assess C's claim.** C is supported as attracted to M in the supplied
   information. No premise or registered rule connects that observation to
   one unique material, so C's material remains unknown. Attraction alone
   cannot establish that C is metal.
5. **Keep possible explanations provisional.** Differences in material
   composition, object construction, magnet properties, or test conditions
   are possibilities to investigate, not findings. The controller must not
   promote any of them to fact. Abduction is not applicable unless an
   appropriate rule/effect model exists; planning is not applicable without
   an action goal and schemas.
6. **Choose information-gathering next steps.** Ask for or propose: the
   material/composition of C; whether A, B, and C were tested with the same
   magnet and conditions; and repeatable observations across additional
   objects/materials. These distinguish a one-off observation from a
   generalizable relationship.
7. **Return a bounded answer.** “A and C were reported attracted to M; B was
   reported not attracted despite also being metal. So these observations
   do not establish that all metal objects are attracted to M, and they do
   not determine C's material. The next useful evidence is C's composition
   and whether the tests used comparable conditions.”

This trace describes the intended decisions. The initial implementation now
runs the Test A evidence comparison and leaves the target material claim
unknown. It can generate a generic, claim-focused follow-up for an explicit
unknown goal, but it does not yet generate domain-specific explanations or
derive which extra variables/conditions would make that goal decidable. Those
remain explicit limitations rather than simulated capabilities.

## 6. Implementation changes required

Recommended order:

1. Add typed task/result/status records and a decision-trace format; avoid
   adding facts to the knowledge base merely to represent task state.
2. Define a small operation protocol and adapt a few existing read-only and
   bounded services first (evidence inspection, comparison, proof audit, and
   explicit rule inference). Declare preconditions and side effects.
3. Implement a bounded controller loop that emits one choice at a time,
   validates operation results, detects no progress, and returns explicit
   stop reasons. Keep candidate selection general and driven by gap and
   operation metadata rather than task categories.
4. Add an end-to-end Test A test that gives only the facts and objective,
   checks the controller's selected sequence, and asserts that C's material
   remains unknown and no unsupported rule/fact is saved.
5. Add Test B/C/D coverage for insufficient information, conflicting sources,
   and multi-step reasoning; evaluate the process trace as well as the final
   answer.
6. Add task-state snapshot/restore and a resume test after the core cycle is
   validated. Keep this separate from SemanticCore persistence.
7. Add a new workbench/runtime entry point only after the controller API and
   its safety/epistemic contracts are stable.

The existing tests for the underlying services should remain the lower-level
regression suite. Controller tests should assert selection, composition,
stopping, provenance, uncertainty, and absence of unauthorized state changes.

## 7. First implementation slice

[`eru/knowledge/core/reasoning_controller.py`](../eru/knowledge/core/reasoning_controller.py)
adds structured task, goal assessment, operation proposal, trace, and report
types. The initial controller:

- Assesses explicit goal proposition IDs without adding evidence.
- Compares directly supported positive/negative observations for focused
  referents and reports their shared directly supported propositions.
- Reuses bounded, query-driven deliberation when at least two distinct
  subjects have directly supported outcomes matching an unresolved goal.
  Discovered rules retain their examples, tested/open cases, and
  counterexamples, and are not activated by the controller.
- When `ReasoningTask.explain_supported_goals` is explicitly enabled, reuses
  abduction for directly supported goals only when an explicitly
  context-scoped registered rule's conclusion matches that exact goal.
  Returned missing conditions remain candidate hypotheses; they are not
  asserted as propositions or evidence, and abduction does not run by default.
- When `ReasoningTask.plan_unresolved_goals` is explicitly enabled, reuses the
  bounded planner and registered action schemas for unknown, positive,
  individual goals with grounded labels supported by the planning format.
  Returned plans are advisory and do not execute actions or change goal
  assessments.
- `ReasoningController.review_feedback()` validates a recorded feedback event,
  compares the original claim's preserved pre-feedback analysis with its
  current analysis and provenance graph, analyzes any supplied replacement,
  and returns same-context/same-subject/predicate claims for review. The
  snapshot retains proposition structure and labels, evidence details,
  derivation IDs/rules/confidence, premise IDs, assessments, and cycle markers,
  and persists with the adaptation ledger. It does not adjudicate the
  correction or mutate evidence; legacy feedback lacking a baseline remains
  explicitly incomparable.
- Correction reviews now return conservative root-cause candidates by
  correlating saved derivations with feedback-time rule definitions and
  premise assessment/evidence changes. These candidates identify what to
  inspect, not what caused an error.
- For unchanged feedback-time rules that remain registered and are explicitly
  scoped to the corrected claim's context, correction review replays the rule
  in an isolated reasoner copy. It lists generated conclusions and directly
  supported opposite claims as counterexample leads. This bounded replay does
  not mutate the workspace, treat missing evidence as falsity, revise the rule,
  or establish causality.
- `ReasoningController.test_rule_revision()` accepts a caller-proposed
  replacement for an implicated rule and evaluates it in an isolated copy
  against existing same-context supported/inferred premises. It reports direct
  support, directly supported opposite claims, and inconclusive predictions.
  The candidate is never registered and a clean result is not approval; the
  attempt and result are persisted as an auditable adaptation-ledger record,
  not interpreted as approval or automatic rule learning.
- A caller can explicitly turn a completed revision test into an inactive
  `RULE_REVISION` hypothesis via `propose_rule_revision()`. This records a
  candidate rule without attaching the test result as truth evidence. Explicit
  approval replaces the still-unchanged original rule and removes its managed
  derivations only in the candidate context; stale approvals are rejected.
- Revision tests also generate ten deterministic synthetic cases by default in
  separate reasoner copies. The suite includes positive controls, exception
  blocking, missing-premise and wrong-context cases for each premise, and
  mismatched bindings for shared variables. Additional cases collapse variable
  referents in controlled ways and add irrelevant supported facts. This checks
  formal pattern behavior and noise handling, not external truth or unmodeled
  exceptions, and currently skips nested patterns with a clear error.
- Emits structured information gaps for unknown, challenged, and conflicting
  goal claims, preserving evidence IDs and stances and providing a focused
  deterministic follow-up question.
- Selects among applicable operations using a documented, deterministic
  utility score combining expected progress, relevance, risk, and cost.
- Runs only explicitly registered rules whose premises, conclusion, and
  exceptions are all explicitly scoped to the task's exact context. This
  avoids silently applying an unscoped rule across unrelated workspace data;
  inference recomputation is also restricted so other contexts and
  unselected rule derivations are preserved.
- Enforces step and inference budgets, preserves derivation provenance, and
  reports unresolved goals rather than treating missing evidence as false.

The public Python entry point is `ReasoningController(interface).run(task)`,
exported from `eru.dev`. Each run returns a persistent `task_id`; callers can
inspect the record through `DeveloperInterface.reasoning_task()` and continue
it with `ReasoningController(interface).resume(task_id)`. Each continuation
reassesses current knowledge and appends another run summary. Run history keeps
operation summaries, progress signals, goal assessments, and unresolved gaps;
it does not preserve executable controller memory or duplicate proposition
records. The browser workbench exposes structured task start, listing,
inspection, and resume through its typed tool catalog, and saves successful
tool requests when a workspace path is configured. The interactive shell also
provides explicit task start/list/history/resume commands, exact-objective
task reopening, and automatically
loads/saves its canonical workspace at a configurable path; `cbitsave` and
`cbitload` still support explicit path changes. A bounded language
adapter maps supported `Is X a Y?` and `Can X do Y?` questions to unknown query
propositions without adding evidence. It also maps bounded `What is X?`,
`What does X VERB?`, `Where does X VERB?`, and `Where is X?` forms to read-only
query patterns that return matching stored claims and leave missing or
conflicting results unresolved. Other unsupported forms are rejected. Broader
natural-language objective parsing, adapters for additional reasoning
services, domain-specific explanation generation, and question decomposition
beyond the explicit goal remain future work. The opt-in abductive operation
returns structured candidates, not a natural-language explanation.
Correction review is also bounded: its provenance snapshot stores registered
rule definitions as serialized data, not executable rule objects. The
rule-validation step skips changed, unregistered, or insufficiently scoped
rules, and checks only existing evidence in the feedback context. Proposed
revisions can be tested against existing examples and a small generated suite
of synthetic pattern cases, and those test attempts can be retained as
inactive candidate hypotheses. They are not automatically promoted. Only an
explicit approval replaces a rule, after checking the original definition has
not changed.
Rule/premise candidates are diagnostics only; they do not revise rules or
facts unless that separate approval API is called.

The focused regression suite is
[`tests/knowledge/test_reasoning_controller.py`](../tests/knowledge/test_reasoning_controller.py).
It exercises Test A, context-scoped inference, refusal to run unscoped rules,
budget reporting, context validation, and controller behavior for Tests B, C,
and D. Test A checks the observed positive and negative reports, a directly
evidenced contrast, the unknown target claim, and no new facts, rules, or
hypotheses. Test B remains explicitly unresolved with no fabricated evidence;
Test C retains both evidence stances and requests source review. Evaluator
ratings can now be attached to exact source evidence/context; tests verify
those ratings persist and appear in reports without resolving the conflict.
Test D selects
context-scoped rule inference, reassesses the remaining goal, then chooses
direct evidence comparison without a requested operation sequence; it still
reports the unrelated unknown goal as unresolved. An additional induction
case verifies that repeated direct examples can produce a
query-relevant candidate and prediction while the target remains unknown and
the candidate rule remains inactive. Test A also verifies the controller does
not invent a candidate when its evidence does not meet the deliberator's
minimum repeated-pattern requirements.

These are structured controller evaluations, not tests of free-form objective
understanding. Tasks still supply goal proposition IDs and context, Test A
supplies focused referents, and the controller does not yet generate
domain-specific possible explanations or the final English response. Test C
can now include explicit reviewer ratings attached to the evidence and context;
ratings stay advisory and do not resolve the conflict.

## 8. Evaluation criteria status

The controller's current evidence against the development plan's evaluation
criteria is intentionally bounded:

| Capability | Current evidence | Limit |
|---|---|---|
| Initiative | Test D selects applicable inference and then comparison without an operation sequence from the caller. | It does not independently choose a new objective or seek external information. |
| Reasoning selection | A deterministic utility score chooses among applicable operations; explicit evaluator ratings can adjust that utility by at most 0.1 in the same context. | The default catalog has a small set of adapters; this is not selection across every workspace capability. |
| Composition | Test D composes scoped rule inference and a later evidence comparison. | Cross-domain chains beyond the registered adapters are not covered. |
| Knowledge use | Goal assessment, derivation provenance, focused evidence comparison, and exact-context inference are exercised in A-D. | Current task structure limits retrieval to goal IDs/context and optional focus referents. |
| Uncertainty | Tests B and C keep unsupported and conflicting goals unresolved; hypotheses and plans stay provisional. | No calibrated probability model is provided. |
| Evidence | Reports retain evidence IDs, explanation steps, source labels, stance, origin, confidence, and content; Test C checks that both conflict sides remain visible. Explicit evidence-linked source-review ratings can be recorded, persisted, and surfaced in the exact matching context with review IDs. | Ratings are evaluator inputs, not independently validated reliability estimates; they never decide a conflict or alter claim status. Independent source audits and calibration remain open. |
| Error detection | Correction review preserves the prior trace and surfaces premise/rule review candidates; revision tests replay connected rules, exercise a two-rule cycle, confirm a 21-rule component reports the 20-rule cap, and hold out each target conclusion's evidence in an isolated copy. | Candidate causes are not proven diagnoses; independent held-out datasets, evaluation beyond the 20-rule cap, and more complex cycles remain open. |
| Adaptability | Resumed tasks reassess current workspace state; configured checkpoints preserve run state before and after each operation and mark stale runs interrupted. | Recovery begins a new run instead of restarting inside an operation; there is no long-running scheduler or automatic external investigation loop. |
| Learning | Tested revisions can be retained as inactive hypotheses and explicitly approved under stale-rule checks. Explicit evaluator ratings can boundedly adjust operation selection. Reviewers can rate diagnostic leads, and matching prior ratings appear as precedents in later reviews. | Diagnostic precedents are not proven causes and do not automatically update rules or operation selection; no general model is trained. |

Independent source-reliability calibration and an external held-out corpus for
rule-revision review are out of scope until an independently curated,
licensed, adjudicated dataset is available. The existing translation review
packet does not label reasoning corrections or source accuracy; the generated
semantic corpus is not independently human-reviewed.

The direct regression coverage is in
[`tests/knowledge/test_reasoning_controller.py`](../tests/knowledge/test_reasoning_controller.py),
[`tests/runtime/test_interactive_controller.py`](../tests/runtime/test_interactive_controller.py),
and the structured task endpoint case in
[`tests/dev/test_workbench_ui.py`](../tests/dev/test_workbench_ui.py). Passing
these tests demonstrates the listed cases and safeguards, not general-purpose
reasoning across arbitrary English objectives.
