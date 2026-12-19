# Erudite developer interface

## Browser workbench

For a visual development and testing environment, start the local workbench
from the repository root on Linux Mint (or another system with Python 3):

```sh
.venv/bin/python -m eru.dev.ui
```

Then open <http://127.0.0.1:8765> in a browser. Select **Complete user guide**
in the page header for the browser manual, or read
[the full Markdown manual](./WORKBENCH_USER_GUIDE.md). To use another local port or
snapshot path, pass `--port` and `--workspace`, for example:

```sh
.venv/bin/python -m eru.dev.ui --port 9000 --workspace data/my_workspace.json
```

Stop it with Ctrl+C in the terminal. The server binds only to loopback and
uses Python's standard library. The shared workspace autosaves after successful
changes to `data/eru_workbench_workspace.json` by default, then restores that
snapshot at startup. The browser includes forms for observing/asserting CBits,
parsing text, registering rules, running inference, inspecting proofs,
comparing propositions, creating hypotheses, and a typed API explorer for the
rest of `DeveloperInterface`—including planning, learning, quantitative and
spatial reasoning, creativity, social reasoning, self-reasoning, emotions, and
communication planning. The API explorer uses the same typed operations as
Python callers; operations that load arbitrary files are not exposed there.
Download or restore a portable JSON snapshot at any time. Reset replaces the
autosaved workspace with a new empty one.

The browser workbench is a client for the same `DeveloperInterface` API below;
it does not add a second reasoning implementation. Neural translation and
training remain separate and are not exposed by this workbench.

### Bounded reasoning controller

The Python API also provides an initial, inspectable controller for structured
objectives. It assesses existing goal propositions, compares directly supported
positive and negative observations among explicitly focused referents, and may
apply registered rules only when every pattern is explicitly restricted to the
task's exact context. It selects among applicable operations using their
declared relevance, expected progress, risk, and cost, and records the
selection rationale.

```python
from eru.dev import DeveloperInterface, ReasoningController, ReasoningTask

dev = DeveloperInterface()
reasoner = dev.workspace.reasoner
goal = reasoner.create_triple(
    reasoner.entity("C"),
    "IS_A",
    reasoner.entity("METAL"),
    context="test-a",
)
task = ReasoningTask(
    objective="Determine what follows and what remains unknown.",
    goal_ids=(str(goal.id),),
    context="test-a",
    focus_referents=tuple(
        str(reasoner.entity(label).id) for label in ("A", "B", "C")
    ),
)
report = ReasoningController(dev).run(task)
```

Goals are query structures, not evidence. An unknown goal remains unknown
unless existing evidence or a selected registered rule supports it. The
controller does not invent rule schemas, accept hypotheses as facts, translate
free-form English into goals, or generate the final English response. If no
applicable operation can resolve a goal, the report
returns it in `unresolved_goal_ids` and supplies structured `information_gaps`
with evidence IDs/stances and a focused follow-up question. A bounded or
incomplete run is not presented as success. The controller is available
through the Python API, the browser workbench's structured tools, and the
interactive shell's explicit `reason`, `tasklist`, `taskhistory`, and `resume`
commands. When at least two distinct subjects have directly supported outcomes
matching an unresolved goal, the controller can also reuse the bounded
deliberation service to report candidate rules, predictions, examples, and
counterexamples. It never approves those candidates or asserts their
predictions.

Each call to `run` stores a task record and run summary in the
`DeveloperInterface` snapshot. The returned `report.task_id` identifies that
record. The record contains the structured objective, goal IDs, context,
focused referents, operation choices and outcomes, current goal assessments,
and unresolved information gaps. It references the knowledge already in the
workspace; it does not copy propositions into a second store. To inspect or
resume it:

```python
task_history = dev.reasoning_task(report.task_id)
dev.save("eru-workspace.json")

restored = DeveloperInterface.load("eru-workspace.json")
continued = ReasoningController(restored).resume(report.task_id)
```

When an ID is unavailable, the interface can find and resume a task by the
exact saved objective text. Matching is case-insensitive and collapses
whitespace; it does not use semantic or approximate matching. If multiple
tasks share the objective, the API asks the caller to choose a task ID:

```python
matches = dev.reasoning_tasks_matching_objective(
    "Determine whether the device is an appliance."
)
continued = dev.resume_reasoning_task_by_objective(
    "  DETERMINE WHETHER THE DEVICE IS AN APPLIANCE. "
)
```

For per-operation checkpointing in a programmatic client, configure a
checkpoint callback before starting the controller:

```python
dev.set_checkpoint_callback(lambda: dev.save("eru-workspace.json"))
```

The controller saves a run as `RUNNING` before each operation and updates its
record with the result afterward. The browser workbench configures this callback
when a workspace path is available, so an interrupted request leaves inspectable
progress on disk. On resume, stale `RUNNING` entries become `INTERRUPTED` and
the controller reassesses the task in a new run. It does not restart midway
through an operation. Without a configured callback, checkpoints remain in
memory until the caller saves the workspace. The interactive shell
automatically restores and saves its canonical workspace at
`cbit_workspace.json` in the current directory. Set `ERU_CBIT_WORKSPACE` to
choose another path; the shell checkpoints the same workspace during reasoning.

An evaluator can retain feedback about a selected operation:

```python
dev.record_reasoning_operation_outcome(
    report.task_id,
    run_number=1,
    operation=report.steps[0].operation,
    reward=1.0,  # evaluator score in [-1, 1]
    source="review:case-17",
    notes="This operation resolved the key uncertainty.",
)
```

Ratings are stored in the adaptation ledger and workspace snapshots. Later
selection in the same task context uses exact operation ratings when present;
after three distinct operations have ratings, it can fall back to their
controller-strategy mean. The selected operation's utility changes by at most
`0.1 * mean_reward`. The run records the rating count, mean, and scope. This
bounded evaluator feedback does not change evidence, rules, or conclusions;
it is not automatic learning from an unreviewed outcome.

Resuming rechecks the goal propositions against the restored, current
workspace, then selects operations again. It appends a new run summary to the
same task record, preserving earlier approaches and outcomes. The controller
API and shell can reopen a saved task by exact objective text, but do not infer
that objective from a paraphrase or parse it into proposition goals. A separate
`run_reasoning_question(question, context=None)` entry point accepts the
semantic query adapter's limited yes/no forms `Is X a Y?` and `Can X do Y?`.
It stores an unknown query proposition and does not add evidence. It also
accepts bounded read-only lookups such as `What is X?`, `What does X VERB?`,
`Where does X VERB?`, and `Where is X?`, returning matching stored claims
with assessments and evidence references. Each match groups its provenance by
source label and preserves stance, origin, confidence, and content; it also
includes the semantic core's explanation steps. Provenance fields do not rank
source reliability. Missing or conflicting matches remain
unresolved, and the lookup creates neither a goal proposition nor evidence.
Other wh-questions and broader free-form objectives
still need an explicit proposition ID or a future language-adapter extension.
For unknown, challenged, and conflicting goals, each information gap also
groups attached evidence by its recorded source label and preserves stance,
origin, confidence, and content. This helps a reviewer inspect what was
provided. An evaluator can add explicit, evidence-linked source review history:

```python
evidence = dev.inspect(proposition_id).evidence[0]
dev.record_source_reliability_review(
    "review:maintenance-log-1",
    evidence.source,
    -0.5,  # -1 means judged unreliable; +1 means judged reliable
    reviewer="reviewer:case-17",
    evidence_ids=(evidence.id,),
    context="case-17",
    notes="The cited log was contradicted by the equipment inspection.",
)
```

Reports show the mean reviewer score and count only when both the source label
and context match exactly. Ratings persist with the adaptation ledger and must
reference evidence recorded under that source. Profiles include review IDs so
the evaluator record and its cited evidence can be inspected. They are
advisory: they do not
change evidence, set claim status, or decide which side of a conflict is true.
Scores range from -1 (reviewed as unreliable) through 0 (neutral or
unassessed) to 1 (reviewed as reliable). The score records evaluator feedback;
it is not an independently calibrated probability or proof that a source is
generally reliable.

To request explanations of already supported goal outcomes, set
`explain_supported_goals=True` on `ReasoningTask`. The controller then checks
only registered rules whose premises, conclusion, and exceptions all explicitly
match the task context, and only when a rule conclusion matches the exact
supported goal. Any returned `report.abductive_candidates` are candidate
hypotheses with their missing conditions; abduction may record those
hypotheses in the workspace registry, but it does not add proposition evidence,
assert missing conditions, or change the goal assessment. Explanation
generation is opt-in and does not target unknown, challenged, conflicting, or
merely inferred goals.

To search for a hypothetical plan to an unknown goal, set
`plan_unresolved_goals=True` on `ReasoningTask`. The controller reuses the
registered action schemas and the existing bounded planner for positive,
individual, grounded goals representable by its uppercase label format.
Results are returned in `report.plans` as `ReasoningPlan` entries keyed by
proposition ID. Planning is advisory: it does not execute actions, change
knowledge, or make the goal supported. A found plan therefore does not change
the report's `UNRESOLVED` status.

### Reviewing corrections

The controller can review feedback that was already recorded through
`DeveloperInterface.record_feedback`:

```python
from eru.dev import DeveloperInterface, ReasoningController

dev = DeveloperInterface()
# `actual_id` and optional `corrected_id` refer to existing propositions.
feedback = dev.record_feedback(
    actual_id,
    corrected_id,
    source="reviewer",
    notes="The source supports the corrected claim.",
)
controller = ReasoningController(dev)
review = controller.review_feedback(feedback)
```

`record_feedback` stores the original claim's assessment, audit causes, and
provenance graph before adding challenge evidence. Each graph node retains the
proposition predicate, role-labeled referent IDs and labels, polarity, scope,
quantification, context, structured data, CBit components, evidence details,
derivation IDs/rules/confidence, premise IDs, and cycle markers. `review_feedback`
compares that preserved baseline with the current analysis and provenance,
checks the feedback evidence, analyzes any replacement claim, and returns
related claims with their current assessments. The baseline is included in
workspace snapshots; older feedback records without one are reported as having
no historical comparison. Review is read-only: it does not adjudicate the
correction, retract the original, or change evidence. Without a replacement
claim, it recommends further evidence rather than guessing a corrected value.
This is not an automated diagnosis of every underlying reasoning error.

For conclusions with derivations, `CorrectionReview.root_cause_candidates`
lists review leads when a premise's support changed after feedback or when a
derived claim was challenged without a detected premise/rule change. Feedback
snapshots include the then-registered definitions of rules used by the
derivation, allowing the review to detect a changed or no-longer-registered
rule. These are explicitly candidates, not causal findings: the review does
not decide that a rule or premise was wrong.

A reviewer can explicitly rate one current diagnostic lead:

```python
candidate = review.root_cause_candidates[0]
rating = controller.record_review_candidate_rating(
    review,
    candidate,
    1.0,  # reviewer judges this lead useful/correct
    rating_id="diagnosis-review-17",
    reviewer="reviewer:case-17",
    notes="The premise lost support after the inspection report.",
)
```

Ratings range from -1 (rejected) to 1 (supported), with 0 for uncertain. They
are retained with the feedback ID, saved trace, diagnosis kind, rule name,
evidence IDs, reviewer, and context. Later reviews with the same diagnosis
kind and rule name show these records as precedents, including their original
context. A precedent does not establish that a new candidate is correct or
change any proposition, evidence, rule, or operation choice.

For feedback-time rules that remain registered with an unchanged definition,
`CorrectionReview.rule_validations` applies the saved rule in a serialized,
disposable copy of the reasoner. It is limited to rules whose every pattern is
explicitly scoped to the corrected claim's context. The result lists generated
conclusions and any directly supported opposite claims in the original
workspace; the latter are counterexample leads, not proof that the rule is
invalid. Missing opposite evidence is not treated as confirmation. Changed,
unregistered, or insufficiently scoped rules are reported as skipped. This
check is bounded and does not alter live facts, evidence, derivations, or rules,
and does not revise or learn a rule.

To evaluate a proposed revision without registering it, call
`ReasoningController(interface).test_rule_revision(feedback, revised_rule)`.
By default, this also runs ten deterministic synthetic examples in separate
disposable reasoner copies. The suite includes an applicable positive case,
an explicit exception case (when declared), missing-premise and wrong-context
cases for each premise, and broken shared-variable bindings where applicable.
It generates fresh variable referents and supported premises from the rule
pattern. These generated cases test declared pattern mechanics only; they are
not real-world evidence or coverage of unstated exceptions. Generated examples
currently require flat (non-nested) patterns and concept-valued literal terms.
`generated_examples` can request 1-20 cases; after structural checks, additional
cases vary variable aliasing and add unrelated supported facts to check that
the rule still matches and ignores irrelevant data. These remain synthetic
pattern checks, not held-out real-world examples.
The proposal must use the name of a rule in the preserved derivation, and the
feedback-time rule must still be registered unchanged. The test applies the
proposal in a disposable copy using existing supported/inferred premises in
the feedback context. Results distinguish predictions with direct support,
directly supported opposite claims, and predictions without either kind of
direct support. It also replays the transitive predicate-connected component
of context-scoped registered rules (up to 20 rules) in isolated copies of the
original and revised rule and records changed downstream predictions in
`related_rule_results`. The replay has a conclusion budget and is a bounded
comparison, not complete analysis of every possible rule interaction. A clean or
inconclusive result does not approve the revision;
the rule is not installed. Each attempt and its structured result are retained
in the adaptation ledger and workspace snapshots for later review, but are not
treated as rule approval or automatic learning. The result also includes
leave-one-conclusion-evidence-out checks for up to 20 directly supported
predictions: each check removes that target's evidence and derivations in a
copy, then checks whether the proposed rule predicts it from the remaining
premises. These checks reuse examples from the same workspace, so they are not
an independent held-out corpus or proof of generalization to new domains.

After reviewing a completed test, a caller may use
`DeveloperInterface.propose_rule_revision(feedback, rule, rationale=...)` to
store the tested definition as a `RULE_REVISION` hypothesis and candidate rule.
This operation does not attach the test's outcomes as truth evidence or change
the active rule. Promotion still requires the separate explicit
`approve_candidate_rule(hypothesis_id)` action. For a revision, approval checks
that the active rule still equals the feedback-time definition, replaces that
rule, and removes its managed derivations only in the candidate's context; the
claim evidence remains intact. If the active rule changed meanwhile, approval
fails and the revision must be reviewed again.

### Build and query the base lexicon

The repository includes Open English WordNet 2025. Build its local indexed
copy once from the project root:

```sh
.venv/bin/python -m eru.knowledge.lexical_base import-json
```

The import reads the bundled JSON and creates
`data/knowledge/open_english_wordnet.sqlite3` (about 107,519 synsets and
185,129 senses in the current bundle). That generated database is local and
ignored by version control. Then use **Base lexicon lookup** in the browser
workbench, or query from the command line:

```sh
.venv/bin/python -m eru.knowledge.lexical_base lookup dog --pos n
.venv/bin/python -m eru.knowledge.lexical_base lookup run
```

The service returns all senses, definitions, examples, lexical relations, and
for nouns, a bounded hypernym hierarchy. It preserves ambiguity: for example,
`run` can resolve to several noun and verb senses. This gives Eru broad lexical
reference and category links. When the indexed resource is present, CBit
observations also include lexical sense candidates for noun arguments, verb
predicates, and adjective/adverb modifiers in their partial-understanding
report. These candidates are suggestions: the system does not select a sense,
turn a definition into a predicate rule, or assert a fact about an individual.
The bundled 2025 edition does not include proper names. Source and attribution details are in
[DATASETS.md](DATASETS.md) and [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

### Native CBit lexical knowledge

The repository includes `data/knowledge/oewn_cbits.json.gz`, a standalone
Eru-native lexical dataset. It contains distinct sense concepts across nouns,
verbs, adjectives, adjective satellites, and adverbs, plus QUAD `HAS_SENSE`
CBits and direct synset relations including `IS_A`, `SIMILAR_TO`, `ENTAILS`,
`CAUSES`, meronym, attribute, and domain links. Its runtime loader does not consult the WordNet index. In the browser,
enter a word in the **Native CBit database** card and click **Search CBit
database**. The first search automatically loads the packaged dataset into a
separate read-only lookup workspace; results show the matched concepts and
their CBit links. Its CBit form offers noun-sense dropdowns for the subject
and object. Choose the intended senses, set the predicate, and either ask the
native database or add the CBit to the current session as user-provided
evidence. For `IS_A`, a question such as “is this dog sense an animal sense?”
follows stored taxonomy CBits and shows the supporting path and evidence. For
other predicates, the database checks for an exact stored CBit. A missing path
or exact CBit is not proof that the claim is false. The existing **Base lexicon
lookup** card is a different feature that displays dictionary entries. Native
word lookup uses a normalized exact-term index and sorted-prefix suggestions;
category reasoning uses breadth-first traversal of the stored `IS_A` links.

For Python callers, load it into a developer workspace with:

```python
from eru.dev.interface import DeveloperInterface

dev = DeveloperInterface()
counts = dev.load_native_knowledge("data/knowledge/oewn_cbits.json.gz")
print(counts)
```

You can then inspect CBits or register an explicit category rule. Avoid running
unbounded transitive closure over the entire base taxonomy: use a rule budget
or a smaller imported dataset for broad closure experiments. The importer and
format are in `eru.knowledge.native_cbit_dataset`; WordNet is used only when
regenerating the compiled artifact. The broad artifact covers all indexed
synset senses and a bounded set of direct structural relations; prose glosses,
verb frames, external identifiers, and contextual modifier semantics are not
compiled as executable inference rules.

### Guided scenarios and runnable checks

After launching the browser workbench, open **Guided scenarios** and choose
**Run scenario**. The result pane shows the complete input payload, ordered
actions, actual output (including IDs and explanations), and a short takeaway.
Each example starts with a fresh interface, so it does not change the facts or
hypotheses in your current workbench session.

The included examples are:

- **Unknown predicate and known roles:** observes a `GLORP` CBit with a
  `PARTNER` role and `PAST` modifier; shows preserved structure, unresolved
  predicate meaning, and zero evidence.
- **No rule means no transitive inference:** asserts two universal category
  statements, runs with no rules, and shows zero inferences.
- **Universal category transitivity:** repeats the same assertions, registers
  the explicit `IS_A` category rule, and shows the inferred conclusion and its
  proof.
- **Apply a conjunctive definition:** represents the definition of `BACHELOR`
  from the sentence “A bachelor is a man that is unmarried.” The supported
  sentence is translated into QUAD CBits for `IS_A MAN` and
  `HAS_PROPERTY UNMARRIED`, then applied to two facts about `ARTHUR`. The result is a new
  `ARTHUR IS_A BACHELOR` CBit with both premises in its proof. This is a
  definition-application example, not a transitivity example.
- **Conditional rule with an exception:** requires both a pass and an open event,
  matching the `EVENT` role and `SCIENCE_FAIR_2026` context. It derives entry for
  Kiva but suppresses the same conclusion for Mira because a supported ban
  matches the rule's explicit exception.

To run the same checks from the project root:

```sh
PYTHONPATH=. .venv/bin/pytest -v tests/dev/test_scenarios.py tests/dev/test_workbench_ui.py
```

The UI is the better way to inspect every generated input and result. Pytest
checks the expected behavior and reports which scenario assertions pass.

`eru.dev` is the application-facing Python interface. It provides typed data
and operations without requiring a terminal, GUI, or network service. The
lower-level, independently usable services remain in
`eru.knowledge.core.reasoning_workspace`.

## Basic use

```python
from eru.dev import CBitInput, DeveloperInterface
from eru.knowledge.core.inference_rules import category_transitivity_rule

dev = DeveloperInterface()

# Preserve structure without claiming the observation is true.
observation = dev.observe(CBitInput(
    subject="ALICE",
    predicate="GLORP",
    object="BOOK_SPECIFIC",
    extra_role="PARTNER",
    extra_value="CAROL",
    modifier="PAST",
))
print(observation.understanding.explain())

# Explicitly asserted language is recorded with source evidence.
dev.assert_text("Every Vorp is a Naru.", source="dataset:sample-1")
dev.assert_text("Every Naru is a Keld.", source="dataset:sample-2")

# Inference only runs rules the caller explicitly registered.
dev.register_rule(category_transitivity_rule(predicate="IS_A"))
run = dev.infer()
assert run.converged
for result in run.inferences:
    print(dev.explain(result.conclusion.id).steps)
for proposition_id in run.retracted:
    print("No longer supported after evidence/rule reevaluation:", proposition_id)

from eru.dev import ActionSchema, PlanningPattern

dev.register_action(ActionSchema(
    "unlock",
    (PlanningPattern("HAS_KEY", (("SUBJECT", "?PERSON"), ("OBJECT", "IRON_KEY"))),),
    (PlanningPattern("DOOR_OPEN", (("SUBJECT", "?PERSON"), ("OBJECT", "GATE"))),),
))
plan = dev.plan(PlanningPattern(
    "DOOR_OPEN", (("SUBJECT", "MIRA"), ("OBJECT", "GATE"))
))
assert plan.found

snapshot = dev.snapshot()
restored = DeveloperInterface.restore(snapshot)
```

`observe()` stores the CBit and returns its partial-understanding assessment;
it adds no evidence. `assert_cbit()` is the corresponding operation when the
caller has a supporting assertion and source. Confidence belongs to the
evidence record and does not by itself establish truth. `assert_text()` uses
the existing parser and promotion adapter, so its coverage is bounded by the
language structures that parser recognizes.

Each `infer()` run rebuilds conclusions previously created by the explicit
rule engine from the current supported evidence and registered rules. This
retracts conclusions blocked by newly supported exceptions or premises whose
evidence assessment changed, including downstream conclusions that depended
on them. `InferenceRun.retracted` lists propositions that lost supported or
inferred status. Adding evidence does not run inference automatically; call
`infer()` to recompute. Derivations created outside the rule engine are
preserved.

`infer(context_scope=(...))` optionally limits rule-engine recomputation to the
listed contexts. With this option, every premise, conclusion, and exception
pattern in each selected rule must explicitly set its context to one of the
listed values. Other contexts' engine-managed derivations are preserved. The
scoped run only rebuilds derivations from the selected rules; unselected
engine-managed derivations are preserved as well. The reasoning controller uses
this mode and reports an incomplete run as budget exhaustion rather than
treating it as convergence.

### Knowledge provenance, belief, and invention

Evidence records preserve a free-text source and an explicit
`EvidenceOrigin`: `OBSERVATION`, `TESTIMONY`, `DOCUMENT`, `TOOL_OUTPUT`,
`HUMAN_REVIEW`, or `UNSPECIFIED`. The system never infers an origin from the
source label. Older SemanticCore snapshots without this field restore it as
`UNSPECIFIED`; the core snapshot format is version 4. Inference is represented
by derivations, not relabeled as direct evidence.

```python
from eru.dev import EvidenceOrigin

from eru.knowledge.core.semantic_core import EvidenceStance

observed, observation_evidence = dev.assert_cbit(
    CBitInput("MIRA", "SEES", "COMET"),
    source="camera-3",
    origin=EvidenceOrigin.OBSERVATION,
)
dev.add_evidence(
    observed.id,
    EvidenceStance.SUPPORTS,
    "NIKO",
    0.6,
    origin=EvidenceOrigin.TESTIMONY,
)
```

`record_belief(agent, proposition_id, source=..., confidence=...)` represents
the attributed attitude as a `BELIEVES` proposition whose object is the
target proposition ID. Evidence supports that belief-attitude claim only; it
does not support the embedded target. The target keeps its own evidence and
assessment. `record_invention(invention_id, description)` stores a candidate
in the hypothesis registry with target kind `INVENTION`; it creates no world
proposition or evidence. An idea must be explicitly confirmed through the
hypothesis adjudication API before its status changes, and confirmation still
does not assert a world fact.

`dev.evidence_summary()` returns raw confidence observations and distinct
source labels for supporting/challenging evidence, along with categorical
uncertainty reasons. It does not sum confidence into a probability or assume
that different source labels are independent. `inspect()` separately reports
the evidence-derived proposition assessment and the independent
`KnowledgeStatus`. `dev.uncertain_propositions()` lists evidence summaries
with unresolved reasons; hypotheses and approval statuses remain distinct.

### Learning and adaptation

The adaptation API is explicit and reviewable. Corrections add evidence while
retaining prior claims; they do not erase or rewrite an earlier record:

```python
wrong, _ = dev.assert_cbit(
    CBitInput("MIRA", "OWNS", "BOAT"),
    source="initial report",
)
corrected, _ = dev.assert_cbit(
    CBitInput("MIRA", "OWNS", "KAYAK"),
    source="reviewed report",
)
feedback = dev.record_feedback(
    wrong.id,
    corrected.id,
    source="reviewer-1",
    notes="The cited record identifies a kayak.",
)
```

The mistaken proposition receives challenging `HUMAN_REVIEW` evidence and
therefore remains visibly conflicting if earlier support exists. The corrected
proposition receives separate supporting review evidence. Passing `None` for
the corrected ID records a correction without inventing a replacement.

Decision outcomes provide a deliberately small, tabular reinforcement
mechanism; rewards must be finite values in `[-1, 1]`, decision IDs are
immutable, and estimates are isolated by exact context:

```python
dev.record_decision_outcome(
    "decision-17", "lab-A", "measure-first", 1.0,
    source="task outcome",
)
dev.record_decision_outcome(
    "decision-18", "lab-A", "guess", -0.5,
    source="task outcome",
)
recommendation = dev.recommend_action(context="lab-A")
```

`action_values(context=...)` reports counts and mean observed reward per
action. `recommend_action()` returns the highest empirical mean, with
deterministic name ordering for ties; no value is returned before an outcome
exists. This is not a trained neural policy, does not generalize to unseen
contexts, and does not infer which parts of an action caused the outcome.
The API records outcomes only—it does not start model training.

`analyze_error(proposition_id)` runs the existing proof audit and returns its
uncertainty causes and next-step suggestions without changing the proposition.
`learn_rule_candidate(premise_ids, conclusion_id)` collects repeated,
directly supported demonstrations with compatible structure and identical
context. It returns a generalized pattern only after at least two distinct
demonstrations; the resulting `LEARNED_RULE` is a candidate hypothesis, not a
registered executable `TripleRule`.

`propose_transfer(proposition_id, target_context=...)` creates a candidate
linking a supported source proposition to a different context. It does not
copy the proposition or authorize a rule to use it in the target context.
Existing `supersede_hypothesis()` and `adjudicate_hypothesis()` provide
reviewed conceptual revision. `learning_gaps(limit=...)` prioritizes missing
evidence, challenged/conflicting claims, and unreviewed candidate hypotheses.

The workspace snapshot contains the adaptation ledger and supports older
workspace snapshots without one. Feedback records refer to evidence stored in
the semantic core; outcome evidence IDs are checked when recorded. These
operations are explicit rather than autonomous, and do not train or modify a
model checkpoint.

`register_rule()` is an explicit opt-in. `TripleRule` is declarative, so its
patterns and conclusions are inspectable and serialized with the versioned
developer snapshot; restoring does not execute external code.

`register_action()` and `plan()` provide proposal-only planning over explicit
action schemas. The planner accepts positive individual preconditions, add
effects, optional hypothetical delete effects, and optional non-negative action
costs (default `1`). It performs bounded uniform-cost search over a local state
space seeded only by directly supported facts in the requested context, and
never writes hypothetical effects to SemanticCore. An optional `max_cost`
argument bounds the total declared action cost; plans equal to the budget are
allowed. It does not execute actions or model uncertainty. Registered action
schemas, including delete effects and costs, are serialized with interface
snapshots; older snapshots default these fields to no delete effects and cost
`1`. `plan_all()` accepts multiple grounded `PlanningPattern` goals and only
reports success if every goal holds simultaneously in the final state. The
`max_plans` option requests up to that many distinct, cost-ranked sequences;
other returned sequences are available through `PlanResult.alternatives`.
Both planning methods accept `max_depth` and `max_states` bounds (defaults `8`
and `2_000`); the interactive shell exposes them as `max-depth` and
`max-states`.

### Planning and decision-making

Goals are explicit and grounded. Add them to a persisted agenda with a
caller-selected priority from `0` to `1000`:

```python
goal = dev.create_goal(
    "reach-gate",
    PlanningPattern("AT", (("SUBJECT", "MIRA"), ("OBJECT", "GATE"))),
    context="quest-1",
    priority=80,
    description="Reach the gate before exploring the library.",
    source="player",
)
ranked_goals = dev.goals(prioritized=True)
reports = dev.plan_goal_agenda(max_depth=12, max_states=5_000)
```

Higher integer priorities are listed first; equal priorities use stable goal
ID order. Each agenda item is planned independently against the supported facts
in its own context. Priority does not authorize Eru to discard facts, commit
to a goal, or execute a plan. `plan()` and `plan_all()` remain available for
one goal or simultaneous conjunctive goals without using the agenda.

Every `PlannedStep` exposes its bindings, add effects, and delete effects.
Ordered step effects form the planner's intermediate hypothetical milestones.
Symbolic resources such as keys or tools can be represented as facts: action
preconditions require them, and delete effects model consumption in the local
search state. The original SemanticCore facts are never modified. The current
resource model is discrete and symbolic, not a numeric inventory or scheduler.

Risk and decision criteria are supplied explicitly when comparing the
bounded plans returned by the planner:

```python
goal_pattern = PlanningPattern(
    "AT", (("SUBJECT", "MIRA"), ("OBJECT", "GATE"))
)
plans = dev.plan(goal_pattern, context="quest-1", max_plans=4)
candidate_steps = plans.steps + tuple(
    step for alternative in plans.alternatives for step in alternative.steps
)
decision = dev.evaluate_decisions(
    plans,
    action_risks={step.action: 0.1 for step in candidate_steps},
    cost_weight=1.0,
    risk_weight=3.0,
)
selected = decision.selected
```

Every action used by a candidate must have an explicit risk value in `[0, 1]`;
missing values are errors rather than silently assumed safe. Per-action risks
are added over the plan as **risk points**, not combined as probabilities.
Decision scores are `cost_weight * total_cost + risk_weight * risk_points`;
weights are caller-defined, so their units and trade-off are policy choices.
The evaluation ranks only plans returned within the configured plan/state/
cost/depth bounds; it does not promise a global optimum when search was
truncated or plan count was capped.

When declared emotional preferences or motivations should influence a
recommendation, use the separate explainable evaluator:

```python
from eru.dev import MotivationKind

dev.form_preference(
    eru_concept_id,
    "fast-route",
    "AVOID",
    0.8,
    source="explicit preference",
    context="quest-1",
)
dev.record_motivation_state(
    eru_concept_id,
    MotivationKind.DESIRE,
    "careful-route",
    ("avoid an unreviewed shortcut",),
    source="explicit reflection",
    context="quest-1",
)
motivated = dev.evaluate_motivated_decisions(
    plans,
    eru_concept_id,
    context="quest-1",
    action_risks={step.action: 0.1 for step in candidate_steps},
)
```

Only exact action-name matches and exact contexts contribute. The returned
options expose matched records and score contributions; weights are explicit
and caller-adjustable. Relevant opposing preference or desire/aversion records
leave `selected` empty instead of being silently reconciled. This evaluator
only ranks hypothetical plans and never executes them.

Replanning reuses current workspace state after newly asserted observations;
recording a reward alone does not change planning facts:

```python
first = dev.plan(goal_pattern, context="quest-1")
# After observing the gate is open, assert that fact before replanning.
dev.assert_cbit(
    CBitInput("MIRA", "AT", "GATE"),
    source="verified observation",
)
revised = dev.replan(first, goal_pattern, context="quest-1")
print(revised.changed, revised.reason, revised.current.steps)
```

`replan()` does not run actions, monitor the world, or claim that a proposed
effect happened. A new directly supported fact may shorten or eliminate the
plan; a missing precondition may make it unavailable. Longer hypothetical
sequences can use a larger `max_depth`, but must remain inside explicit
`max_states` and optional cost bounds. There is no temporal scheduler,
automatic goal generator, or multi-session strategic executive.

### Creativity and imagination

The creativity workbench returns candidate artifacts, not asserted facts.
Associations are limited to directly supported propositions in the exact
requested context. Idea generation combines known concept IDs in pairs under
caller-provided prompts; it does not infer that the concepts are compatible:

```python
camera, _ = dev.assert_cbit(
    CBitInput("MIRA", "OWNS", "CAMERA", context="studio"),
    source="observation:camera",
)
tripod, _ = dev.assert_cbit(
    CBitInput("MIRA", "USES", "TRIPOD", context="studio"),
    source="observation:tripod",
)
associations = dev.associate_concepts(camera.subject, context="studio")
ideas = dev.generate_ideas(
    (camera.object, tripod.object),
    prompts=("explore a portable setup",),
    context="studio",
)
```

Each idea is linked to a `CREATIVE_IDEA` candidate hypothesis and its source
concept IDs. `imagine()` records caller-supplied assumptions/possibilities
against known premise proposition IDs; these strings are not added to the
knowledge base. Design candidates use existing concept IDs and can be
evaluated against explicit component constraints and an optional subjective
rubric:

```python
design = dev.create_design((camera.object, tripod.object), context="studio")
evaluation = dev.evaluate_design(
    design.id,
    required_components=(camera.object,),
    aesthetic_ratings=(("balance", 0.8), ("simplicity", 0.6)),
)
alternatives = dev.generate_design_alternatives(
    design.id, (camera.subject,)
)
novelty = dev.assess_innovation(design.id)
```

Aesthetic ratings are caller-supplied values from `0` to `1`; the returned
mean is not an objective aesthetic judgment. Alternatives replace one
component at a time and are bounded by `max_alternatives`. Innovation checks
only for an identical component set in this ledger, so it cannot establish
real-world originality or usefulness. Creativity artifacts and their
candidate hypotheses persist in workspace snapshots; older snapshots restore
with an empty creativity ledger.

### Social and communication reasoning

Social APIs are explicit record-and-report operations. They keep attributed
views, candidate interpretations, and observations separate from facts about
the world. For example, callers can retain several possible readings of an
utterance without choosing one:

```python
intent = dev.recognize_intent_candidates(
    speaker_id,
    "Could you open the window?",
    ("request fresh air", "ask whether the window is open"),
    evidence_ids=(evidence_id,),
    context="room-1",
)

# Attribute an already represented proposition to a person's perspective.
view = dev.record_perspective(
    speaker_id,
    proposition_id,
    source="conversation:turn-12",
    context="room-1",
)
```

Perspective attribution does not support or reject the proposition content.
`propose_social_inference()` requires directly supported premise propositions
in the exact supplied context and creates a candidate hypothesis only.
Relationship records are directed and context-scoped. Emotional readings store
caller-supplied candidate labels and confidence values; they do not diagnose or
select a person's emotion. Those values are caller annotations, not calibrated
probabilities. Social memories preserve participants, source, and
optional evidence IDs.

Conversation guidance sorts caller-provided strategies by their declared
priority and can explicitly allow no response; it does not author or send
messages. Negotiation compares caller-provided positions and returns exact
overlaps/conflicts without committing either party:

```python
guidance = dev.guide_conversation(
    recipient_id,
    "clarify a request",
    (
        ConversationOption("ask a question", 5, "intent is uncertain"),
        ConversationOption("answer directly", 1, "when intent is clear"),
    ),
    no_response_allowed=True,
)
report = dev.negotiate(
    first_party_id,
    second_party_id,
    (("meeting_time", "10:00"), ("location", "library")),
    (("meeting_time", "10:00"), ("location", "cafe")),
)
```

Reputation ratings remain attributed to a rater, dimension, source, and exact
context; summary means describe only those stored ratings and are not objective
or global reputation judgments. The social ledger is persisted with the
workspace; old snapshots restore without social records.

### Self-reasoning and introspection

`introspect_proposition()` reuses the proof explanation and conservative
provenance audit for a stored proposition. Self-description, capability,
motivation, and decision-review records are explicitly sourced inputs:

```python
explanation, audit = dev.introspect_proposition(proposition_id)

profile = dev.record_self_model_candidate(
    eru_concept_id,
    "reasoning_style",
    "I can explain supported claims using their stored evidence.",
    source="review:capability-check",
    evidence_ids=(evidence_id,),
    context="development",
)
capability = dev.assess_capability(
    "proof explanation",
    CapabilityStatus.PARTIAL,
    limitations=("requires a stored proposition and provenance",),
    source="review:capability-check",
    evidence_ids=(evidence_id,),
    context="development",
)
```

Self-model entries are candidate hypotheses. Capability statuses
(`AVAILABLE`, `PARTIAL`, `UNAVAILABLE`, `UNKNOWN`) and limitation lists are
declarations, not automatic certification. `record_motivation()` links
caller-declared reasons to an existing goal ID; `evaluate_own_decision()`
stores a sourced review and does not infer a success score.

Belief and self-model revision APIs preserve the prior proposition and create a
candidate interpretation with an explicit reason:

```python
revision = dev.revise_belief(
    proposition_id,
    "The earlier conclusion applies only in the stated context.",
    "New evidence narrows the claim.",
    source="review:follow-up",
    evidence_ids=(new_evidence_id,),
    context="development",
)
candidate = dev.workspace.hypotheses.get(revision.hypothesis_id)
```

The candidate can be separately evaluated or adjudicated through the existing
hypothesis APIs; creating it does not retract, overwrite, or alter the status
of the old proposition. Workspace and developer-interface format 7 persists
self-reasoning records; older snapshots restore without them. These APIs audit
and record inspectable state; they do not establish consciousness, subjective
experience, hidden motives, or unobserved preferences.

`self_reflection_report()` autonomously gathers these records for an exact
context, optionally focused on one decision or prior proposition:

```python
review = dev.self_reflection_report(
    context="development",
    decision_id="decision-17",
    previous_proposition_id=proposition_id,
)
for item in review.belief_revisions:
    print(item.candidate.reason, item.status, item.history)
```

The report includes the current assessment of the prior proposition, candidate
revision status/history, and any matching recorded motivations/reflections.
When `subject_id` is supplied, it also filters in that subject's explicit
emotional states, interpretations, motivations, and preferences. It explains
recorded reasons but does not make a candidate into a new belief or treat a
caller-reported affect as an independently observed fact.

### Emotional reasoning and motivation

The emotional ledger stores explicitly supplied affect and motivation records.
For example:

```python
state = dev.record_emotional_state(
    eru_concept_id,
    "curious",
    AffectValence.POSITIVE,
    0.7,
    source="self-report",
    evidence_ids=(evidence_id,),
    context="development",
)

preference = dev.form_preference(
    eru_concept_id,
    "learning",
    "PREFER",
    0.8,
    source="self-report",
    context="development",
)
interest = dev.develop_interest(
    eru_concept_id,
    "semantic systems",
    ("repeated exploration",),
    source="review",
    context="development",
)
```

`emotional_state_history()` returns append-only state records for an exact
context. `interpret_emotional_signal()` retains candidate labels rather than
choosing an emotion. `record_motivation_state()` supports explicit `DESIRE`,
`INTEREST`, `ATTACHMENT`, and `AVERSION` records. Values for intensity,
preference strength, and interpretation confidence are caller annotations, not
calibrated measurements.

`motivation_conflicts()` reports explicit same-subject/same-target
desire-versus-aversion and attachment-versus-aversion pairs within a context;
it does not resolve them. `evaluate_motivated_decisions()` is an explicit
opt-in ranking path for candidate plans. It matches preferences and
`DESIRE`/`AVERSION` records to exact action names in the same context and
returns each record, source, and score contribution. Relevant opposing records
block automatic selection rather than being resolved silently. Preferences
without a recognized direction are rejected when they match an action.
`suggest_emotional_regulation()` stores a sourced
suggestion for a known state record, but does not apply the strategy or mutate
the state. Ordinary planning does not silently consume emotional records, and
motivated ranking does not execute plans.
The emotional ledger is persisted in workspace/interface format 7; earlier
snapshots restore with an empty emotional ledger.

### Communication planning and expression

`draft_factual_response()` creates a reviewable, non-persisted structured draft
from explicitly selected propositions:

```python
draft = dev.draft_factual_response(
    (proposition_id,),
    context="rainy-day",
)
print(draft.text)
```

Only current `SUPPORTED` or `INFERRED` propositions in the exact requested
context are eligible. Inferred propositions require `disclose_uncertainty=True`
and are labeled as inferred in the rendered draft. The first renderer supports
resolved two-argument propositions whose subject and object are concepts. It
preserves the exact predicate, polarity, scope, and quantification in quoted
structured notation instead of guessing at natural-language wording.
Unsupported shapes raise an error. The draft is not stored or sent; a caller
may review it and pass its text and source IDs to `plan_communication()`.

`answer_factual_query()` can select matching records autonomously from an
explicit role-aware query pattern and context:

```python
from eru.knowledge.core.triple_rules import TriplePattern, Variable

response = dev.answer_factual_query(
    TriplePattern(Variable("subject"), "OWNS", Variable("object")),
    context="rainy-day",
    max_claims=10,
)
if response.draft is not None:
    print(response.draft.text)
    print(response.draft.basis)
else:
    print(response.reason)
```

It includes exact-context supported matches up to `max_claims`, reports omitted
and withheld inferred IDs, and provides a proof explanation for each selected
claim. Inferred matches are withheld unless `disclose_uncertainty=True`. A
no-match result is explicit rather than a fabricated answer. This prepares a
draft only; the user-facing delivery or any external action remains separate.

`plan_communication()` records the purpose and audience before the caller
supplies tone, voice profile, timing, selected source propositions, and draft
text. It does not send a message:

```python
plan = dev.plan_communication(
    recipient_id,
    "answer whether Mira has an umbrella",
    tone="direct",
    voice_profile="neutral",
    timing=CommunicationTiming.RESPOND_NOW,
    mode=CommunicationMode.FACTUAL,
    selected_proposition_ids=(proposition_id,),
    draft_text="Mira has an umbrella.",
    context="rainy-day",
)
```

In factual mode, each selected proposition must exist, match the plan's exact
context, and be directly supported or inferred. An inferred proposition
requires `disclose_uncertainty=True`. This checks source references, **not**
whether the caller-authored draft accurately expresses those propositions;
the draft is not parsed or rewritten.

`FICTION` and `HUMOR` plans require an explicit `framing_label`. A
`DECEPTIVE` request is retained only as a blocked plan, and its draft text is
not stored. `NO_RESPONSE` plans cannot include draft text or selected facts.
`DEFER` and `WAIT_FOR_INPUT` are descriptive choices, not actual scheduling or
waiting. Tone and voice profile are caller declarations, and no plan dispatches
to a transport.

Communication plans are stored in the workspace snapshot. Workspace and
developer-interface format 7 restores older snapshots (versions 1–6) with an
empty communication ledger.

Rules may have multiple required premises, constrain named CBit roles and
context, and declare explicit exception patterns. An exception blocks a match
only when a supported proposition matches the same variable bindings and
context; missing exception evidence is never treated as proof that no exception
exists. Exception rules are defeasible by default. See the **Conditional rule
with an exception** guided scenario for both an allowed and a blocked case.

### Typed quantitative and spatial records

The interface supports evidence-linked measurements and conservative geometry
operations over supported CBits. A measurement is recorded against the exact
supporting evidence ID:

```python
cbit, evidence = dev.assert_cbit(
    CBitInput("TABLE", "HAS_LENGTH", "LENGTH_VALUE"),
    source="measured:table-1",
)
length = dev.record_quantity(cbit.id, str(evidence.id), "125", "cm")

location_cbit, location_evidence = dev.assert_cbit(
    CBitInput("TABLE", "LOCATED_AT", "POSITION"),
    source="survey:table-1",
)
position = dev.record_position(
    location_cbit.id,
    str(location_evidence.id),
    frame="SITE_MAP",
    coordinates=("1.5", "2"),
    unit="m",
)
```

Use `quantity_measurements(proposition_id)` and
`spatial_positions(proposition_id)` to retrieve records. The API also exposes
`compare_quantities`, `add_quantities`, `subtract_quantities`,
`ratio_quantities`, `compare_positions`, `record_region`,
`point_within_region`, and `regions_overlap`. Values are not inferred from
predicate names or language, and typed metadata does not add CBit components
or make a proposition true. Records require evidence that supports the same
proposition, and reasoning methods reject records whose proposition is not
currently supported. All values and units are validated; unsupported units,
incompatible dimensions, and mismatched spatial frames are explicit errors.

The unit vocabulary and geometry model are intentionally limited. Coordinates
are 2D or 3D, frame-relative, and use length units; regions are axis-aligned
rectangles/boxes; proximity is only evaluated with a caller-supplied supported
threshold. The exact operations, supported units, examples, persistence, and
non-goals are documented in the
[CBIT Rulebook's typed quantity and spatial reasoning section](CBIT_RULEBOOK.md#typed-quantity-and-spatial-reasoning).

### Hypothesis evidence and persistence

The Python API keeps interpretation hypotheses separate from propositions
about the world. `hypothesize()` creates a candidate; use
`attach_hypothesis_evidence()` to link an existing core evidence ID as support
or challenge. These links do not automatically confirm or reject an
interpretation. `adjudicate_hypothesis()` requires an explicit status and
reason, and `supersede_hypothesis()` links a revised candidate for the same
target and context. Each change is recorded in the hypothesis history.

Save and restore the complete developer state, including evidence, rules, and
hypothesis history, with `DeveloperInterface.save(path)` and
`DeveloperInterface.load(path)`. Saving writes a versioned JSON snapshot via
an atomic file replacement. For example:

```python
dev.save("data/eru-state.json")
dev = DeveloperInterface.load("data/eru-state.json")
```

Adjudication remains an explicit caller decision; evidence counts or numeric
confidence do not decide a hypothesis automatically.

### Proof and contradiction inspection

`explain(proposition_id)` includes the derivation chain and direct evidence
details (ID, source, stance, confidence, and supplied content). Its `follows`
audit now becomes false if any required premise is unknown, challenged,
conflicting, cyclic, or rests on an unresolved provisional learning record.
`polarity_conflicts()` finds positive and negative propositions with the same
predicate frame, named arguments, scope, quantification, and context. It
returns review candidates with both evidence records; it does not change either
proposition's status or automatically declare a contradiction. Different
contexts or logical scopes remain separate.

For a structured definition that combines several conditions, use
`eru.knowledge.core.definition_rules.ConceptDefinition` and
`compile_concept_definition()`. It stores each condition as a QUAD CBit and
compiles an inspectable multi-premise `TripleRule`. The caller must explicitly
declare that the listed conditions are necessary and sufficient. The compiled
rule declares `DEDUCTIVE` safety; ordinary rules remain `DEFEASIBLE` unless
their author makes that declaration. See the **Apply a conjunctive definition**
guided scenario for a complete input and proof.

For a small natural-language subset, `eru.knowledge.core.definition_language`
provides `parse_definition_sentence()` and `compile_definition_sentence()`.
It currently accepts forms such as “A zorb is a narp that is glinting.” This
maps to `ZORB DEFINITION_REQUIRES NARP` with role `REQUIREMENT_RELATION=IS_A`,
and a second CBit for `HAS_PROPERTY GLINTING`. Unsupported or ambiguous forms
return `supported=False`; they do not create rules. This is a definition
compiler for an explicit grammar, not general English understanding.

## API surface

- `observe(CBitInput)` preserves possibly unfamiliar structure.
- `assert_cbit(CBitInput, source=..., confidence=...)` records direct evidence.
- `assert_text(text, source=...)` parses and records supported text input.
- `register_rule(rule)` and `infer(rule_names=..., budgets...)` manage explicit
  reasoning rules and bounded fixed-point runs.
- `inspect(proposition_id)` returns canonical content, evidence, evidence
  assessment, and epistemic `KnowledgeStatus`; `explain(proposition_id)`
  returns its derivation report.
- `add_evidence(...)`, `evidence_summary()`, and `uncertain_propositions()`
  preserve source origin and report evidence without treating confidence as a
  calibrated probability.
- `record_belief(...)` and `record_invention(...)` keep attributed beliefs and
  invented ideas separate from the truth status of world propositions.
- `compare(left_id, right_id)` reports CBit structure and conservative
  equivalence separately.
- `hypothesize(...)` and `attach_hypothesis_evidence(...)` update the separate
  hypothesis history; `compare_hypotheses(...)` reports same candidates and
  alternatives without adjudicating them.
- `snapshot()` / `restore()` round-trip the core, hypotheses, and registered
  rule patterns.
