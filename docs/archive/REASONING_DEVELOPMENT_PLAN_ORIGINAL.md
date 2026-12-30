# Archived reasoning development plan

> Historical planning document. It records an earlier intended direction, not a statement that every listed capability is implemented. For current behavior, use the code, tests, [architecture](../ARCHITECTURE.md), and [developer interface](../DEVELOPER_INTERFACE.md).

---

# Erudite AI — General-Purpose Reasoning Development Plan

## 1. Project objective

Develop a general-purpose reasoning capability for Erudite AI (Eru).

Eru should be able to independently approach unfamiliar problems, determine what information it needs, select appropriate reasoning methods, use its existing knowledge and capabilities, evaluate its conclusions, and decide what to do next.

The goal is NOT to add more predefined reasoning tasks.

The goal is to give Eru the ability to use its existing reasoning capabilities without requiring a developer or user to specify the exact reasoning procedure.

**Core principle: Build reasoning as a capability, not a collection of tasks.**

## 2. Current architecture and constraints

Eru already has several reasoning capabilities, including:

- Deductive reasoning
- Abductive reasoning
- Inductive reasoning
- Hypothesis generation and evaluation
- Causal reasoning
- Temporal reasoning
- Counterfactual reasoning
- Imagination
- Planning
- Conflicting evidence management
- Knowledge storage and inspection
- Rule registration and inference
- Self-evaluation and error analysis

The existing DeveloperInterface exposes reasoning operations through an API.

These operations should be treated as tools available to Eru.

They should NOT dictate every possible reasoning process.

### Important architectural separation

- **Knowledge base:** Stores concepts, propositions, evidence, and relationships.
- **Reasoning system:** Works with knowledge and develops conclusions.
- **Reasoning controller:** Determines what Eru should investigate or do next.
- **Language translator:** Converts between English and Eru's internal representation.
- **DeveloperInterface:** Exposes existing capabilities to external users and developers.

Do not unnecessarily merge these systems.

The English translator is not the reasoning authority.

## 3. Phase One — Understand the existing system

Before changing code:

1. Inspect the repository architecture.
2. Identify all existing reasoning operations.
3. Identify how reasoning operations interact with the knowledge base.
4. Determine which operations can be composed.
5. Examine how Eru currently generates hypotheses independently.
6. Examine how Eru evaluates evidence and uncertainty.
7. Identify any existing mechanisms for selecting or chaining reasoning operations.
8. Identify missing functionality that prevents independent reasoning.

Produce an architecture report before implementation.

Do not duplicate existing functionality simply because it is exposed through a different interface.

## 4. Phase Two — Develop a general reasoning controller

Create a mechanism that allows Eru to approach problems without being given a predefined sequence of operations.

The controller should be able to:

1. Examine its current knowledge and available information.
2. Identify what is known and unknown.
3. Determine what needs to be established to make progress.
4. Generate possible approaches.
5. Evaluate which approaches are useful.
6. Select and execute appropriate reasoning operations.
7. Examine the results.
8. Identify errors, contradictions, and missing information.
9. Decide whether to continue, change approaches, or stop.

The controller must be capable of using multiple reasoning operations in sequence.

It must also be capable of deciding that a particular operation is unnecessary.

### Important requirement

Do not implement a hardcoded decision tree for individual problem categories.

For example, avoid:

- If the problem is causal, call causal reasoning.
- If the problem is inductive, call induction.
- If the problem is deductive, call deduction.

Instead, Eru should examine the actual problem and determine what reasoning would be useful.

Existing specialized operations are acceptable as tools, but their selection and combination should be driven by the problem.

## 5. Phase Three — Independent problem-solving tests

Create tests where Eru receives information and an objective but no instructions about which reasoning operations to use.

### Test A: Unfamiliar relationships

Information:

- Object A is metal.
- Object A is attracted to magnet M.
- Object B is metal.
- Object B is not attracted to magnet M.
- Object C is attracted to magnet M.
- Object C's material is unknown.

Objective:

Determine what can be concluded about the objects. Identify possible explanations and what additional information would be useful.

Expected capabilities:

- Compare objects.
- Recognize shared and differing properties.
- Avoid assuming all metals behave identically.
- Generate hypotheses about Object C.
- Distinguish hypotheses from established facts.

### Test B: Incomplete information

Provide Eru with a problem that cannot be conclusively solved using its current knowledge.

Objective:

Determine what information is missing and what could be investigated to make progress.

Expected capabilities:

- Recognize insufficient evidence.
- Identify specific unknowns.
- Generate useful questions.
- Avoid inventing missing information.

### Test C: Conflicting evidence

Provide two sources that make incompatible claims about the same subject.

Objective:

Determine what can reasonably be believed and what additional evidence would help resolve the disagreement.

Expected capabilities:

- Preserve both claims.
- Identify the conflict.
- Examine source reliability and evidence.
- Avoid arbitrarily selecting a winner.

### Test D: Multi-step problem

Provide a problem requiring several different reasoning capabilities.

Do not tell Eru which capabilities to use.

Expected capabilities:

- Independently select appropriate reasoning methods.
- Combine their results.
- Keep track of intermediate conclusions.
- Evaluate the final result.

## 6. Phase Four — Learning from reasoning errors

Eru should not simply receive corrections and replace its previous answer.

It should investigate why its original reasoning failed.

Develop a correction process:

1. Preserve the original reasoning and conclusion.
2. Receive new evidence or a correction.
3. Compare the original conclusion with the new information.
4. Identify the likely source of the error.
5. Determine whether a premise, concept, rule, or reasoning step was incorrect.
6. Propose an appropriate revision.
7. Test the revision against related examples.
8. Retain the resulting experience.

Eru should not automatically accept every correction. Corrections should be evaluated against available evidence.

**Progress:** correction review now preserves the pre-feedback reasoning trace
and registered rule definitions, emits candidate causes without treating them
as proven, and replays unchanged, context-scoped implicated rules in a
disposable reasoner copy. Directly supported opposite claims are reported as
counterexample leads; missing evidence is not treated as falsity. The review
does not provide exhaustive error-cause diagnosis. Reviewers can explicitly
rate a diagnostic lead; the rating is retained with the feedback, saved trace,
and evidence references, then shown as a precedent in later reviews with the
same diagnosis kind and rule name. A precedent is not an accepted cause and
does not change rules, evidence, or conclusions.

The controller now also accepts a caller-proposed revision to an implicated
rule and tests it in a disposable copy against existing same-context
supported/inferred premises. Results distinguish directly supported predictions
and counterexamples from inconclusive predictions. Each attempt/result is now
retained in the adaptation ledger and snapshots as a review record; it is not
treated as rule approval or automatic learning.

A completed test can now be explicitly retained as an inactive `RULE_REVISION`
hypothesis through `DeveloperInterface.propose_rule_revision()`. Its result
does not become truth evidence. A separate explicit approval replaces the
unchanged active rule and removes its old managed derivations only in that
context; stale candidates cannot overwrite a subsequently changed rule.

Revision tests now also run ten deterministic synthetic cases by default in
isolated copies, instantiating fresh referents and checking positive matches,
declared exception blocking, omitted premises, wrong-context evidence, broken
shared-variable bindings, variable aliasing, and unrelated-fact noise where
applicable. These cases test formal pattern behavior only, not real-world
validity or exceptions not encoded in the rule. Nested patterns are not
supported by this generator. A bounded
isolated replay now compares up to 20 transitive predicate-connected rules
under the original and revised definitions and retains changed downstream
predictions, subject to a conclusion budget. It also runs leave-one-conclusion-
evidence-out checks for up to 20 directly supported predictions by removing
the target's evidence and derivations in a copy, then testing whether the
revision predicts it from remaining premises. These examples come from the
same workspace, so they are not an independent held-out corpus. External
held-out evaluation, testing the untruncated behavior of networks beyond 20
rules, more complex cyclic networks, and retaining correction-review findings
as reusable rule or strategy knowledge remain future work. Tests cover a
two-rule cycle and verify that a 21-rule component reports truncation at the
20-rule cap.

**Evaluation scope boundary:** an independent held-out reasoning corpus and
calibrated source-reliability benchmark are out of scope until separately
reviewed adjudication data is available. The repository's reviewed benchmark
packet evaluates English-to-CBit translation, while the 20,000-row semantic
dataset documents that it did not receive independent human review of every
example. Reusing those as truth labels for rule corrections or source
reliability would not test the intended capability. Reopen this evaluation
when an independently curated, licensed corpus supplies reviewed claims,
source identities, and adjudicated outcomes.

## 7. Phase Five — Persistent reasoning

Investigate whether Eru can retain an unfinished objective and continue working toward it later.

It should be able to:

- Remember the original objective.
- Preserve relevant findings.
- Remember unsuccessful approaches.
- Recognize what remains unresolved.
- Reevaluate its approach when new information appears.
- Continue without requiring the user to repeat every previous instruction.

This should eventually support independent investigation and ongoing projects.

## 8. Evaluation criteria

Evaluate Eru based on more than whether it produces the correct final answer.

Measure:

| Capability | Evaluation |
|---|---|
| Initiative | Does Eru decide to investigate? |
| Reasoning selection | Does it choose useful methods independently? |
| Composition | Can it combine multiple methods? |
| Knowledge use | Does it use relevant existing information? |
| Uncertainty | Does it distinguish unknown from false? |
| Evidence | Can it justify its conclusions? |
| Error detection | Can it identify weaknesses in its reasoning? |
| Adaptability | Can it change approaches when necessary? |
| Learning | Can it improve from evaluated feedback? |

A correct answer reached through invalid reasoning should not automatically count as a successful test.

Likewise, a reasonable hypothesis that remains unconfirmed should not be treated as a failure.

## 9. Development rules

- Inspect existing implementations before creating new ones.
- Prefer extending existing capabilities over duplicating them.
- Do not hardcode the answers to test problems.
- Do not create a separate reasoning procedure for every possible problem type.
- Preserve evidence provenance and epistemic distinctions.
- Never silently convert hypotheses into established facts.
- Preserve uncertainty when information is insufficient.
- Keep the system modular.
- Keep the reasoning system independent of the language translator.
- Do not introduce an LLM as the authority responsible for Eru's reasoning.
- Do not sacrifice correctness just to make the system appear more intelligent.

## 10. First deliverable

Do not attempt to implement the entire vision immediately.

The first deliverable should be:

1. A report describing the existing architecture.
2. An identification of the missing components needed for general-purpose reasoning.
3. A proposed design for the reasoning controller.
4. A demonstration of how it would solve Test A without being told which operations to use.
5. A list of implementation changes required.

Wait for review before making major architectural changes.

The long-term objective is for Eru to be able to take information, think about it, decide what to do with it, and work toward conclusions independently.

**We are not trying to teach Eru every possible way to think. We are trying to give Eru the ability to think with what it has.**

## Current progress

Updated 2026-12-09:

- The review gate for the initial report was accepted when implementation was
  authorized; proceed incrementally and preserve the design boundaries above.
- The initial architecture audit and controller design are documented in
  [`docs/GENERAL_REASONING_CONTROLLER_AUDIT.md`](docs/GENERAL_REASONING_CONTROLLER_AUDIT.md).
- A first bounded Python controller now assesses explicit goals, compares
  directly supported evidence for focused referents, and applies only
  explicitly context-scoped registered rules. It records operation choices,
  preserves unknown goals, and reports step/inference budget exhaustion.
- Test A is exercised through the controller in
  [`tests/knowledge/test_reasoning_controller.py`](tests/knowledge/test_reasoning_controller.py).
- The controller now reports structured information gaps for unknown,
  challenged, and conflicting goals, including evidence references and a
  focused follow-up question. Tests B, C, and D now cover missing evidence,
  unresolved source conflict, and composed multi-step inference.
- Source review can now be recorded as explicit evaluator feedback linked to
  evidence IDs and an optional exact context. Conflict/query reports expose the
  matching review count, mean score, scope, and review IDs; tests verify
  snapshot persistence and that source ratings never resolve or rewrite a
  conflicting claim. This supplies review history for Test C, not a calibrated
  or independently validated source-reliability model.
- For unresolved goals with repeated direct examples, it can reuse bounded
  deliberation to surface candidate rules, predictions, examples, and
  counterexamples without approving rules or asserting predictions. Test
  coverage also checks that weak/single-example patterns do not become facts.
- Abductive explanation is now opt-in via
  `ReasoningTask(explain_supported_goals=True)`. It only considers directly
  supported goals and explicitly context-scoped registered rules whose
  conclusions match those goals. Missing antecedents are returned as
  hypotheses, never asserted as facts or evidence.
- Hypothetical planning is now opt-in via
  `ReasoningTask(plan_unresolved_goals=True)`. It reuses registered action
  schemas for eligible unknown goals and returns plans without executing
  actions or treating a plan as evidence. Planning-format-incompatible goals
  and absent action schemas do not trigger this operation.
- Phase Three's bounded A-D scenarios are now exercised through the controller.
  Test A checks supported observations, a direct positive/negative contrast,
  C's still-unknown material, and absence of newly saved facts, rules, or
  hypotheses. Test D checks an unprompted operation sequence: scoped rule
  inference runs first, then the controller re-evaluates and selects direct
  evidence comparison for a remaining unknown goal. Tests B and C verify
  missing information and conflicting source stances remain unresolved.
- This is not yet a free-form independent problem solver: structured scenarios
  still provide goal IDs and context, and Test A supplies focused referents.
  A separate language adapter maps supported `Is X a Y?` and `Can X do Y?`
  yes/no forms into unknown query propositions, and maps bounded lookup forms
  (`What is X?`, `What does X VERB?`, `Where does X VERB?`, `Where is X?`) to
  read-only query patterns over existing propositions. These lookups create no
  goal or evidence and leave missing or conflicting results unresolved. Other
  wording is rejected rather than guessed. Broad objective interpretation,
  domain-specific hypothesis generation, independently validated
  source-reliability analysis, and English response generation remain
  unimplemented. A reviewer can record source-history ratings tied to evidence
  and context; reports display matching ratings as advisory history and keep
  conflicts unresolved. Independent source audits and calibration against
  labeled outcomes remain future evaluation work.
- The controller is still not a general English-question solver. Natural-
  language goal extraction beyond the supported yes/no and bounded open-slot
  patterns, broader operation adapters, domain-specific explanation
  generation, and independent validation/calibration of source reliability
  remain future work. Conflict reports show explicit evaluator ratings only
  for the exact source and context, with review IDs for traceability, and keep
  the claim unresolved. The browser
  workbench and interactive shell expose structured
  controller task start, listing, inspection, and resume, including open-slot
  query tasks. The shell automatically loads and saves task history at
  `cbit_workspace.json` in the current directory, configurable through
  `ERU_CBIT_WORKSPACE`; `cbitsave`/`cbitload` remain available for explicit
  path selection. Saved tasks can also be reopened by exact objective text;
  matching ignores case and repeated whitespace, but does not infer
  paraphrases, and duplicate objectives require choosing a task ID.

Phase Three's bounded controller evaluation is now covered by Tests A-D; this
does not establish free-form problem-solving ability. Phase Four has begun
with a first bounded slice: after feedback is explicitly recorded,
`ReasoningController.review_feedback()` validates its evidence, reuses the
existing error audit for the original and optional corrected claim, and reports
related claims for review. Feedback now preserves the original claim's
pre-feedback assessment, audit causes, and compact provenance graph in the
adaptation ledger, including across snapshots. Reviews compare evidence and
derivation changes after the feedback and preserve complete proposition
structure/labels, evidence details, premise IDs, and cycle markers without
mistaking the post-challenge state for the original reasoning. It does not
adjudicate or retract claims. Diagnostic learning requires a reviewer to
explicitly rate a current candidate; the rating is retained and later surfaced
as a precedent for the same diagnosis kind and rule name. Tests cover a supported
replacement, challenge without a replacement, derived-claim provenance,
foreign-workspace feedback, and historical comparison after restoration.
For derived claims, reviews now surface explicit, non-causal candidate causes
when a premise's support changes or when a challenged conclusion still needs
its rule reviewed. Feedback snapshots preserve the referenced registered rule
definitions, and the diagnostic survives snapshot restoration.

The evaluation table in this plan now has a bounded status review in
[`docs/GENERAL_REASONING_CONTROLLER_AUDIT.md`](docs/GENERAL_REASONING_CONTROLLER_AUDIT.md).
It maps initiative, selection, composition, knowledge use, uncertainty,
evidence, error detection, adaptability, and learning to current tests and
states what those tests do not establish.

Phase Four has a bounded correction workflow in place. It preserves the
original reasoning trace and feedback-time rule definitions, reports possible
error sources as review leads, replays unchanged scoped rules in an isolated
copy, and tests caller-proposed revisions against existing evidence plus a
small deterministic synthetic suite. Test results can be retained as inactive
rule-revision hypotheses; applying one requires separate explicit approval,
and approval checks that the original rule has not changed. These safeguards
do not identify a proven cause of an error or establish that a revision is
correct outside the evidence and generated pattern cases tested. A bounded
replay compares downstream predictions across the transitive predicate-
connected rule component, capped at 20 rules and a conclusion budget. One
two-rule cycle and a 21-rule component that must report truncation are now
covered. Networks above the cap are not fully evaluated, and more complex
cycles remain open. Evaluation on an independent held-out dataset also remains
future work; the included leave-one-out checks reuse workspace evidence.
Operation selection now also accepts explicit evaluator ratings through
`DeveloperInterface.record_reasoning_operation_outcome()`. Ratings persist in
the adaptation ledger. Selection uses exact operation ratings when present
and can fall back to the controller-strategy mean after three distinct
operations have ratings; the utility change is bounded to
`0.1 * mean_reward`. The selected operation's rating count, mean, and scope
appear in its run record. This learns only from explicitly supplied evaluator
feedback. Explicitly rated correction diagnoses are reusable as inspectable
precedents, but are not treated as proven causes or converted into rule
changes or automatic operation-selection changes.

Phase Five has a persistent-reasoning slice. Every controller run now
returns a task ID and appends a summary to the DeveloperInterface snapshot.
The record keeps the structured objective, existing goal IDs and context,
operation choices and outcomes, goal assessments, and unresolved information
gaps. `ReasoningController.resume(task_id)` reconstructs the task, checks its
goals against current workspace state, selects operations again, and appends
another summary. The task record references existing propositions/evidence;
it does not duplicate knowledge or treat prior hypotheses as evidence. The
browser workbench and shell now expose structured task start, listing,
inspection, and resume. Structured tasks can use proposition goal IDs or
bounded open-slot query patterns. An independent task store, task interruption
recovery from a single in-progress operation, and general natural-language
paraphrase matching remain future work. The Python API and shell can reopen
one task by exact saved objective text; matching ignores case and repeated
whitespace, and duplicate matches require an explicit task ID. The controller
checkpoints a pending operation before execution and its result afterward.
The browser workbench
autosaves those checkpoints when a
workspace path is configured (the local server provides one by default), and
programmatic clients can configure the same behavior with a callback. On
resume, stale in-progress runs are marked interrupted and the task is
reassessed in a new run; operations are not resumed mid-execution. The
interactive shell automatically loads and saves its canonical workspace at a
configurable path and checkpoints run progress. It resumes by task ID or by
exact saved objective text with case/whitespace normalization. Matching
paraphrases or inferring task identity from a new description is not
implemented. The narrow
`DeveloperInterface.run_reasoning_question()` language adapter handles
`Is X a Y?` and `Can X do Y?` forms using the existing semantic query
translator; it creates an unknown goal without evidence. It also maps bounded
`What`/`Where` open-slot lookups to read-only patterns over stored propositions.
These lookups report matches and their assessments/evidence references, leave
missing or conflicting results unresolved, and do not create a goal or add
evidence. Query matches include explanation steps and source-grouped evidence
provenance (source, stance, origin, confidence, and content); metadata is not
used to rank reliability. Other question forms remain unsupported. Focused controller,
workbench, and shell tests cover these bounded paths; they do not establish
free-form reasoning ability.

**Phase Five scope decisions:** a separate task database is out of scope for
this implementation because task records and their referenced proposition IDs
already persist in one workspace snapshot; splitting them would add a second
consistency and recovery path without a separate-store requirement. Resuming
inside an interrupted operation is also out of scope until operations declare
transaction or idempotency guarantees; the current controller checkpoints
before/after each operation, marks unfinished runs interrupted, and resumes by
reassessing the task in a new run. An autonomous investigation scheduler is
out of scope for this bounded controller because it has no external-source
connectors, job lifecycle, or cancellation policy. General reasoning over
paraphrased English objectives remains an in-scope long-term gap, not a
completed capability.
