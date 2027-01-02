# Having a conversation with Eru

This is the practical guide to the current terminal-based, CBit-first way of
working with Eru. It is written for someone who wants to communicate structured
meaning directly, inspect what Eru has stored, and ask it to reason without
quietly turning guesses into facts.

**Important:** the current terminal shell is a command-driven reasoning
workbench, not an unrestricted chatbot. You choose the operation explicitly.
Eru does not infer whether a CBit is a statement, a question, an observation,
or a hypothetical action from the tuple alone.

This guide covers the implemented commands in `eru.runtime.interactive`.
It does not describe a future conversational interface as if it already
exists. The shell also contains older English-oriented commands; this guide
deliberately focuses on the native CBit path.

## 1. Start Eru

Open a terminal in the repository directory:

```bash
cd ~/Desktop/erudite-test
.venv/bin/python interactive.py
```

If your virtual environment is elsewhere, use the Python executable from the
environment in which the project dependencies are installed.

At the prompt, type:

```text
help
```

This prints the complete command reference built into the running version.
Use `quit` or `exit` to close the shell.

The canonical CBit workspace is automatically saved to
`cbit_workspace.json` in the current directory. To choose another default
path, set `ERU_CBIT_WORKSPACE` before starting Eru:

```bash
ERU_CBIT_WORKSPACE=data/my_cbit_workspace.json .venv/bin/python interactive.py
```

Keep the same path when reopening the workspace. The workspace is local data;
do not commit it if it contains private or personal information.

## 2. Understand the three most important operations

The most important distinction is between observing a structure, asserting
support for a proposition, and asking whether a proposition is supported.

### Observe a CBit: structure only

```text
observecbit (ALICE READ BOOK)
```

This tells Eru that you want it to recognize and retain the CBit structure.
It does **not** provide evidence that Alice read the book. Its epistemic
assessment remains unknown unless other evidence already exists.

Use this when you want to inspect a proposition's structure without asserting
that it happened or is true.

### Assert a CBit: report support

```text
assertcbit (ALICE READ BOOK)
```

This records the tuple as explicitly user-reported supporting evidence.
It means that the speaker supplied support for the proposition. It does not
mean Eru independently verified the event, checked the speaker's reliability,
or established universal truth.

Use this when you intend to tell Eru that the proposition is supported by
your report.

### Ask about a CBit: query existing support

```text
askcbit (ALICE READ BOOK)
```

This checks the canonical workspace for an exact matching proposition.
The query itself is not evidence and does not teach Eru anything.

Possible outcomes include:

- **SUPPORTED** — the current evidence assessment supports the proposition.
- **CONFLICTING** — the available evidence does not resolve to one consistent
  polarity.
- **UNKNOWN** — Eru does not have sufficient supporting or opposing evidence.

**UNKNOWN does not mean false.** It means the current workspace and supported
reasoning operations have not established an answer.

A common mistake is to use `observecbit` when you meant to provide evidence,
or `assertcbit` when you only wanted to ask a question. Choose the operation
deliberately.

## 3. Write CBits correctly

A basic CBit has three required components:

```text
(SUBJECT PREDICATE OBJECT)
```

For example:

```text
(DOG CHASE CAT)
(ALICE READ BOOK)
(RAIN CAUSES FLOOD)
```

Use uppercase normalized labels. Separate components with spaces and wrap
the tuple in parentheses.

For an event with no object, the current CBit shape uses the explicit
no-object marker:

```text
(FOX RUN NOTAPPLICABLEPARTCBIT MODIFIER=PAST)
```

Do not invent a fourth component just because an event has several ordinary
details. The fourth component is predicate-dependent and must have a
meaningful role for that predicate.

For example, a recipient can be represented as:

```text
(IMANI GIVE SCARF FOURTH=RECIPIENT:OREN MODIFIER=PAST)
```

The fourth component is not a universal fourth slot with one fixed meaning.
Its role depends on the predicate. A PENTA adds a supported modifier after
the predicate-dependent fourth component:

```text
(IMANI GIVE SCARF FOURTH=RECIPIENT:OREN MODIFIER=PAST)
```

A modifier can also appear without a fourth component:

```text
(DOG BARK NOTAPPLICABLEPARTCBIT MODIFIER=PAST)
```

Only include optional components when they are actually part of the intended
proposition and supported by the current CBit rulebook. Do not pad a tuple
with invented values.

For the full structural specification, see
[the CBit rulebook](CBIT_RULEBOOK.md).

## 4. Keep separate situations separate with context

A context label is workspace metadata, not a CBit component. It is useful
when the same entities and predicates occur in different stories, simulations,
tasks, or scenarios.

```text
assertcbit context=story-17 (RAIN CAUSES FLOOD)
assertcbit context=story-18 (RAIN CAUSES POWER_OUTAGE)
askcbit context=story-17 (RAIN CAUSES FLOOD)
```

A query with a context checks that context. An unqualified query checks the
unqualified workspace; it does not automatically search every named context.

Use short stable labels without spaces, such as `story-17`,
`experiment-2`, or `task-mapping`. If a context contains spaces, quote it
according to the shell's contextual-label syntax.

Do not use context as a substitute for a proper participant or event label.
It separates the scope in which a proposition is being discussed.

## 5. A complete beginner conversation

The following is a compact example of how to teach, inspect, and question
Eru. The labels are illustrative; the important part is the order of
operations.

```text
> assertcbit (DOG IS_A ANIMAL)
[ Eru records user-reported support for DOG IS_A ANIMAL. ]

> assertcbit (ANIMAL CAN BREATHE)
[ Eru records user-reported support for ANIMAL CAN BREATHE. ]

> askcbit (DOG CAN BREATHE)
[ Eru checks whether the exact proposition is supported. ]

> cbitwhy <proposition-id>
[ Eru shows the evidence and derivation for the selected stored proposition. ]
```

The third command does not automatically prove the conclusion just because
the two premises look related. A rule must exist, be registered, and be
applicable to the proposition structures. If no supported derivation exists,
the correct result is UNKNOWN.

The example's placeholder `<proposition-id>` must be replaced with the real
ID printed by Eru. Do not type the angle-bracket placeholder literally.

## 6. Inspect why Eru reached an answer

When Eru returns a proposition ID, inspect its evidence and derivation:

```text
cbitwhy proposition-id-here
```

The explanation helps distinguish:

- a directly supported proposition;
- a conclusion derived from other propositions;
- a proposition with insufficient support;
- a proposition whose evidence conflicts.

A conclusion is only as well-grounded as its recorded premises and evidence.
If the trace does not show the premises you expected, do not assume Eru used
them. Inspect the actual trace.

The key discipline is to ask **what evidence and rule produced this result**,
not merely whether the displayed answer sounds plausible.

## 7. Ask about time and causation carefully

Temporal order and causation are different relations. Eru does not treat
"before" as proof of "caused".

### Explicit temporal ordering

```text
assertcbit context=story-17 (EVENT_A BEFORE EVENT_B)
assertcbit context=story-17 (EVENT_B BEFORE EVENT_C)
infercbit before
askcbit context=story-17 (EVENT_A BEFORE EVENT_C)
```

The `infercbit before` command explicitly runs the implemented positive
BEFORE-transitivity rule. It is restricted to the shared context. It does not
infer temporal order from event descriptions, and it does not infer CAUSES.

### Inspect explicit causal links

```text
assertcbit context=storm-7 (RAIN CAUSES FLOOD)
causes context=storm-7 FLOOD
effects context=storm-7 RAIN
```

`causes` lists explicitly supported CAUSES links ending at the named effect.
`effects` lists explicitly supported CAUSES links starting at the named
cause. These are lookups; they do not chain causes or invent missing links.

### Register a defeasible explanation pattern

```text
causalrule rain-flood (?RAIN HAS_PROPERTY HEAVY) =>
           (?RAIN CAUSES FLOOD)
```

The `?RAIN` variable is shared between the condition and effect. This is an
explicitly registered schema, not a discovery that heavy rain always causes
flooding. Use `abducecbit` only for a directly supported target that matches
an explicitly registered rule:

```text
abducecbit (RAIN CAUSES FLOOD)
```

Abduction proposes missing conditions as CANDIDATE hypotheses. It does not
assert those conditions, confirm the rule, or prove that a proposed cause is
true. Review the returned candidate and its rule trace.

## 8. Explore repeated patterns without promoting them to facts

The `induce` command looks for a narrow repeated structural pattern across
at least two directly supported individual CBits:

```text
assertcbit (MIRA HAS_PROPERTY BRIGHT)
assertcbit (NOOR HAS_PROPERTY BRIGHT)
induce HAS_PROPERTY
```

A result is an `INDUCTIVE_PATTERN` CANDIDATE hypothesis. It is not a
universal statement, an approved rule, or a newly asserted fact. Two examples
are a discovery threshold, not a statistical confidence score.

Treat every induced pattern as something to investigate and adjudicate,
not something that has already become knowledge.

## 9. Ask Eru to plan hypothetically

Planning requires explicit action schemas. An action describes preconditions
and hypothetical effects. It does not perform the action in the real world.

```text
assertcbit context=quest-1 (MIRA HAS_KEY IRON_KEY)

action unlock (?PERSON HAS_KEY IRON_KEY) =>
       (?PERSON DOOR_OPEN GATE)
       DELETE (?PERSON HAS_KEY IRON_KEY)

action enter COST=0.5 (?PERSON DOOR_OPEN GATE) =>
       (?PERSON IN ROOM)

plan max-cost=2 context=quest-1 (MIRA IN ROOM)
```

The planner searches from supported starting facts and the action schemas
you registered. It returns a proposal only. It does not press keys, contact an
environment, assert hypothetical effects, or modify the real world.

You can ask for alternatives or change the search bounds:

```text
plan max-plans=3 context=quest-1 (MIRA IN ROOM)
plan max-depth=4 max-states=500 context=quest-1 (MIRA IN ROOM)
```

A missing plan can mean that no plan was found within the declared actions
and search limits. It is not proof that no real-world route exists.

## 10. Use the general reasoning controller

The `reason` command works from an existing proposition ID. It does not
translate a free-form sentence into a new CBit goal.

```text
reason proposition-id-here || Determine what remains unknown.
tasklist
taskhistory task-id-here
resume task-id-here
```

- `reason` starts a saved reasoning task with an explicit proposition goal.
- The optional text after `||` is an objective description. It is context,
  not another parsed fact or goal.
- `tasklist` lists saved task IDs and run counts.
- `taskhistory` shows the objective and saved run summaries.
- `resume` reassesses a saved task against the current workspace.

Use the actual proposition and task IDs printed by Eru. Do not guess IDs.

### Send messages through the integrated CBit runtime

The `message` command accepts an explicit CBit message envelope. It does not
parse English into a task:

```text
message QUESTION: ASK (DOG CAN FLY)
message QUESTION: ASK context="PSYCHOLOGY:PERSONALITY" (FIVE_FACTOR_MODEL CONTAINS_DIMENSION OPENNESS_TO_EXPERIENCE)
message ASSERTION: (ALICE READ BOOK)
message REQUEST: (ERU REQUEST_AGENCY_OBJECTIVES ACTIVE)
```

The `request` command is a convenience form for REQUEST messages:

```text
request (ERU REQUEST_AGENCY_OBJECTIVES ACTIVE)
request (ERU REQUEST_MATHEMATICAL_DERIVATION PROBLEM_A)
```

To start reasoning over an existing canonical CBit proposition, encode its
exact proposition ID first:

```text
goalref proposition-id-here
request (ERU REQUEST_REASONING_TASK GOAL_<uppercase-hex-id>)
```

Eru runs the bounded reasoning controller against that exact goal and returns
a `TASK_REFERENCE` in its CBit ANSWER envelope. Reuse it to resume the saved
task:

```text
request (ERU REQUEST_REASONING_TASK TASK_<uppercase-hex-id>)
```

The `taskref` command can encode a task ID printed by `reason` or
`tasklist`. These reference helpers only encode IDs; they do not create
propositions or assert knowledge.

Direct request replies contain a CBit ANSWER envelope with a status and a
canonical CBit result when one exists. English readback is additional
presentation, not a second input protocol. Unknown request predicates and
unsupported components are refused. CBit context is exact scope: include the
matching context prefix in ASK when querying a scoped human-knowledge claim.

The integrated runtime keeps its learning and agency journals in a companion
SQLite file beside the selected workspace (for the default workspace:
`cbit_workspace.runtime.sqlite`). Keep that file private and do not commit it.

## 11. Save, reopen, and move a workspace

The canonical workspace autosaves to `cbit_workspace.json` (or the path
selected by `ERU_CBIT_WORKSPACE`). You can also save or load explicitly:

```text
cbitsave
cbitsave data/experiment-4.json
cbitload data/experiment-4.json
```

Loading replaces the current canonical CBit workspace with the selected
snapshot. Before loading, save the current workspace if you need to preserve
it. Use separate files for unrelated projects or experiments.

The older `save` and `load` commands belong to a different legacy
interactive-memory path. They do not replace `cbitsave` and `cbitload`.

## 12. Correcting a mistaken assertion

The current CBit terminal shell has commands to observe, assert, and query
CBit propositions, but it does not expose a dedicated user-facing
`challengecbit`, `retractcbit`, or edit command for correcting a previously
asserted CBit. Do not assume that the legacy `retract` command changes the
canonical CBit workspace; it belongs to a separate older memory path.

If you asserted the wrong proposition:

1. Stop and keep the exact proposition ID and evidence ID printed by Eru.
2. Preserve a copy of the current workspace before attempting any repair.
3. If you have a known-good snapshot from before the mistaken assertion, use
   `cbitload path/to/known-good.json` to restore that snapshot. Loading
   replaces the current CBit workspace.
4. If no suitable snapshot exists, do not invent a correction command or
   silently overwrite the proposition. The current shell does not provide a
   safe direct correction workflow for this case; the evidence lifecycle
   needs to be handled through the supported developer interface.

This limitation is intentional to document rather than hide. A correction
should preserve what was asserted, who supplied it, and why it was challenged.
A new contradictory assertion is not automatically a clean correction and
may leave the proposition in a conflicting state.

## 13. What to do when Eru does not understand

Do not respond to an unknown or malformed result by adding increasingly
complicated guesses. Work through this checklist:

1. **Check the tuple shape.** Is it parenthesized? Are subject, predicate,
   and object present?
2. **Check labels.** Are labels normalized and separated by spaces?
3. **Check optional roles.** Is a fourth component actually predicate-specific?
   Is its role written explicitly where known?
4. **Check context.** Did you assert and ask in the same context?
5. **Check evidence.** Did you use `assertcbit` when you meant to supply
   support, or only `observecbit`?
6. **Check the exact query.** A closed query is shape-sensitive. A triple
   query does not silently match a proposition with extra argument roles.
7. **Inspect the trace.** Use the proposition ID with `cbitwhy` when one
   is available.
8. **Stop if the representation is unsupported.** Preserve the unknown
   rather than forcing a likely-looking predicate or component into the tuple.

Useful error-handling habits:

- Keep a copy of the exact command that produced an unexpected result.
- Keep the full output, including IDs and evidence summaries.
- Change one thing at a time when diagnosing a mismatch.
- Do not treat a syntactically accepted tuple as a true proposition.
- Do not treat an inferred candidate as approved knowledge.

## 14. Current limits and important distinctions

The current terminal shell is a structured workbench. It is not yet a
free-form conversational agent that can safely resolve every reference,
understand every question, remember every discussion, or decide what you
meant without explicit structure.

In particular:

- CBit commands are explicit operations. A tuple by itself does not tell Eru
  whether you are asserting, observing, or asking.
- `assertcbit` records user-reported support; it is not independent
  verification.
- `observecbit` records structure without supporting evidence.
- `askcbit` does not add evidence.
- `UNKNOWN` is not `FALSE`.
- Contexts are exact scopes, not automatic cross-context search.
- `BEFORE` does not imply `CAUSES`.
- Abduction and induction produce candidates, not facts or approved rules.
- Planning is hypothetical and does not execute actions.
- The Memory Core and Memory Architecture v2 provide storage structures, but
  this terminal shell does not automatically turn every conversation into
  autobiographical memory. The conversation-memory integration is optional
  and separately documented.
- The shell defaults to CBit-only communication. Older English-oriented
  prototype commands are disabled unless the operator explicitly starts
  `interactive.py --legacy-language`. That opt-in is a separate legacy path,
  not a general English-to-CBit translator.

When in doubt, preserve the exact structure, provenance, and uncertainty.
A careful UNKNOWN is better than an invented answer.

## 15. Related documentation

- [CBit rulebook](CBIT_RULEBOOK.md) — complete tuple structure and semantics.
- [Interactive runtime guide](INTERACTIVE_RUNTIME_GUIDE.md) — broader command
  reference, including the legacy shell commands.
- [Memory Core v1](MEMORY_CORE_V1.md) — working and long-term memory APIs.
- [Memory Architecture v2](MEMORY_ARCHITECTURE_V2.md) — typed memory links,
  waypoints, and working-context snapshots.
- [Conversation memory integration](CONVERSATION_MEMORY_INTEGRATION_V1.md) —
  optional capture and recall behavior.
- [Developer interface](DEVELOPER_INTERFACE.md) — Python API for CBit
  assertions, evidence, snapshots, and reasoning.
