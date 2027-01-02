# Quick User Manual

> For the practical CBit-first walkthrough, start with [How to have a conversation with Eru](HOW_TO_TALK_TO_ERU.md). This page remains the broader reference for the interactive shell, including older command paths and developer-oriented examples.

This project is a small, inspectable language and knowledge prototype. It
does not use an LLM. It turns simple language into structured facts, stores
those facts, checks bounded proof patterns, and produces cautious responses.

## 1. Run the project

From the repository root, run the original demonstration:

```bash
python demo.py
```

Run the interactive shell in CBit-only mode (the default):

```bash
python interactive.py
```

Older English-oriented prototype commands are disabled by default. Enable
them only as a separate legacy toolset with:

```bash
python interactive.py --legacy-language
```

Run the small proof-driven conversation demo:

```bash
python conversation_demo.py
```

It accepts statements and questions in one loop:

```text
> A dog is an animal.
Okay. A dog is an animal.
> Animals can breathe.
Okay. Animals can breathe.
> Can a dog breathe?
Yes. A dog can breathe because a dog is an animal, and an animal can breathe.
> Can a dog fly?
I don't know.
```

Use `quit` to exit. The demo stores its facts in `conversation.sqlite`; use
`--database path/to/file.sqlite` to choose another file.

Run the read-only capability probe:

```bash
python -m eru.tools.capability_probe
```

The probe uses a fixed isolated fixture and reports where each input stops:

```text
LANGUAGE -> SEMANTIC -> EXTRACTION -> QUERY -> KNOWLEDGE
```

It does not teach facts, write to persistent storage, or use the conversation
cache. Its categories are deliberately small: `WORKS`, `AMBIGUOUS`,
`INCOMPLETE`, `LANGUAGE_UNSUPPORTED`, `SEMANTIC_EXTRACTION_BLOCKED`, and
`KNOWLEDGE_UNKNOWN`.

At the interactive prompt, type `help` to see the available commands. The
most useful commands are described below.

## 2. Teach facts

Use `teach` to add simple knowledge:

```text
teach A dog is an animal.
teach An animal can breathe.
teach A dog will bark.
```

The system normalizes these into triples:

```text
DOG IS_A ANIMAL
ANIMAL CAN BREATHE
DOG WILL BARK
```

The system also knows the bounded implication:

```text
WILL -> CAN
```

Therefore `DOG WILL BARK` can support `DOG CAN BARK`.

Negative statements are represented separately from positive triples:

```text
teach A dog cannot fly.
```

This stores the semantic meaning:

```text
NOT (DOG CAN FLY)
```

It does not create a fake relation such as `CANNOT`, and it does not create
the positive fact `DOG CAN FLY`.

## 3. Inspect what is known

Use:

```text
dump
```

This prints the current taught facts, inferred facts, learned alignments, and
other stored information.

For the older graph-based path, use:

```text
ask DOG CAN BARK
```

or:

```text
answer DOG CAN BREATHE
```

`answer` reports whether the query is supported and shows the evidence.

To inspect why a graph answer was produced:

```text
why DOG CAN BREATHE
```

## 3a. Speak CBIT directly

The interactive shell also accepts native parenthesized CBIT tuples. This path
does not translate English and does not guess whether a tuple is an assertion
or a question: choose the operation explicitly.

```text
observecbit (ALICE GLORP BOOK)
assertcbit (ALICE READ BOOK)
askcbit (ALICE READ BOOK)
```

`observecbit` stores the structure without evidence, then reports what Eru
recognized and what remains unresolved. `assertcbit` records the speaker's
explicitly supplied tuple as user-reported supporting evidence; that is
provenance, not independent verification. `askcbit` checks for an exact tuple
in the canonical reasoning workspace and shows its assessment and evidence.
No match is `UNKNOWN`, not a negative answer. Optional tuple components use
the rulebook syntax, for example:

```text
assertcbit (IMANI GIVE SCARF FOURTH=RECIPIENT:OREN MODIFIER=PAST)
assertcbit context=story-17 (EVENT_A BEFORE EVENT_B)
```

The optional `context=...` prefix is workspace metadata, not a CBit component.
Quote a context containing spaces. Exact queries stay within the same context;
an unqualified query only matches propositions with no context.

Temporal ordering is an explicit, opt-in rule:

```text
assertcbit context=story-17 (EVENT_B BEFORE EVENT_C)
infercbit before
askcbit context=story-17 (EVENT_A BEFORE EVENT_C)
```

`infercbit before` applies positive `BEFORE` transitivity only to supported
individual event-order CBits in the same context, preserving the proof rule.
It does not infer a temporal edge from event descriptions, and `BEFORE` does
not imply `CAUSES`. No causal rule is installed by this command.

For causal links, explicitly assert a direct relation and inspect it in either
direction:

```text
assertcbit context=story-17 (RAIN CAUSES FLOOD)
causes context=story-17 FLOOD
effects context=story-17 RAIN
```

`causes <effect>` lists explicit positive `CAUSES` links ending at that effect;
`effects <cause>` lists links starting at that cause. The lookup only displays
links with supporting evidence and includes their assessment, source, and
context. It does not chain links, derive causality from `BEFORE`, or decide
that a missing link means no cause exists.

For an explicitly authored explanation schema, register a defeasible rule and
ask Eru to abduce a supported effect:

```text
assertcbit context=storm-7 (RAIN CAUSES FLOOD)
causalrule rain-flood (?RAIN HAS_PROPERTY HEAVY) => (?RAIN CAUSES FLOOD)
abducecbit context=storm-7 (RAIN CAUSES FLOOD)
```

In rule patterns, `?NAME` is a variable shared between the condition and
effect; uppercase terms without `?` are fixed concepts. The first version
accepts one condition tuple and one effect tuple per rule. Abduction requires
an exact, directly `SUPPORTED` target and only uses explicitly registered
rules. It proposes a `CANDIDATE` hypothesis when the grounded condition is not
already supported, records the rule and target, and does not add that condition
to the knowledge base. A hypothesis is not evidence that the condition is
true, and this process does not automatically confirm, reject, or rank
candidates. Registered rules and hypotheses are included in CBIT workspace
snapshots.

For structural induction, enter repeated examples and run:

```text
assertcbit (MIRA HAS_PROPERTY BRIGHT)
assertcbit (NOOR HAS_PROPERTY BRIGHT)
induce HAS_PROPERTY
```

`induce [predicate]` looks for the same positive individual CBit structure
across at least two directly supported examples, with exactly one argument
role varying and all other roles, predicate, and context held fixed. It reports
the generalized pattern and example proposition IDs as an `INDUCTIVE_PATTERN`
`CANDIDATE` hypothesis. It does not assert that the pattern is universal,
install a rule, combine different contexts, or use observations/inferences as
examples. The minimum sample count is a discovery threshold, not a confidence
score.

For planning, explicitly register action schemas and request a grounded goal:

```text
assertcbit context=quest-1 (MIRA HAS_KEY IRON_KEY)
action unlock (?PERSON HAS_KEY IRON_KEY) => (?PERSON DOOR_OPEN GATE) DELETE (?PERSON HAS_KEY IRON_KEY)
action enter COST=0.5 (?PERSON DOOR_OPEN GATE) => (?PERSON IN ROOM)
plan max-cost=2 context=quest-1 (MIRA IN ROOM)
plan max-plans=3 context=quest-1 (MIRA IN ROOM)
plan context=quest-1 (MIRA DOOR_OPEN GATE) AND (MIRA HAS LANTERN)
```

`action` declares positive preconditions, hypothetical add effects, an optional
`DELETE` list of facts to remove from the local hypothetical state, and an
optional non-negative finite `COST` (default `1`). Join multiple preconditions,
add effects, or delete effects with `AND`; every effect variable must be bound
by a precondition. `plan` searches only directly supported, positive individual
facts in the selected context, using registered actions. It uses bounded
uniform-cost search (default maximum depth 8 and 2,000 explored states) and
returns the lowest-cost proposal found within those bounds. A goal already
supported returns an empty plan with cost `0`; a missing or over-budget plan is
reported without changing facts. Prefix a goal with `max-cost=<number>` to set
an optional total-cost budget, for example
`plan max-cost=2 context=quest-1 (MIRA IN ROOM)`. The budget must be finite and
non-negative; a plan exactly at the budget is allowed. The displayed sequence
is a proposal only: no action runs, delete effects do not assert negative facts,
no effects are inserted into SemanticCore, and no external system is contacted.
Join grounded goals with `AND` to require all of them to hold in the same final
hypothetical state. Every goal uses the same context; a context prefix on one
goal applies to the whole request. A plan that achieves one goal but not all
goals is not considered successful.
Planning still does not model uncertain actions or execute actions. Action
costs are declared inputs, not learned estimates of real-world effort. Action
schemas, including costs and delete effects, are included in workspace
snapshots; older snapshots restore with cost `1` and no delete effects.
Prefix a request with `max-plans=<number>` to ask for up to that many distinct
action sequences (default `1`). Returned plans are ordered by declared total
cost. Alternatives obey the same depth, state, and cost bounds, so fewer than
requested may be returned. The search defaults to depth `8` and `2,000`
states; override these with `max-depth=<integer>` (zero or greater) and
`max-states=<integer>` (one or greater). For example,
`plan max-depth=4 max-states=500 context=quest-1 (MIRA IN ROOM)`. These are
search limits, not guarantees that a plan exists within those limits.

Use `cbitwhy <proposition-id>` to inspect a stored statement's derivation and
uncertainty. Preserve this workspace separately from the older graph-based
`save`/`load` commands with:

```text
cbitsave [path]
cbitload [path]
```

The default snapshot path is `cbit_workspace.json`. Loading a snapshot replaces
the current canonical CBIT workspace.

### Resume a structured reasoning task

Use the explicit proposition ID as the task goal. The optional text after
`||` describes what you want considered; it is stored as the objective but is
not parsed into additional facts or goals.

```text
reason <proposition-id> || Determine what remains unknown.
tasklist
taskhistory <task-id>
resume <task-id>
resumeq <saved objective text>
```

Each run stores its operation summaries, goal assessments, and open
information gaps with the workspace snapshot. `resume` reassesses the current
workspace and chooses operations again. The shell loads and saves its canonical
workspace automatically at `cbit_workspace.json` in the current directory.
Set `ERU_CBIT_WORKSPACE` to choose another path. It saves after each command
and checkpoints controller progress before and after each reasoning operation.
`cbitsave` and `cbitload` remain available for choosing a workspace path
explicitly. These commands do not provide free-form question parsing. The
`resumeq` command finds a prior task by its exact saved objective text,
ignoring case and repeated whitespace. It does not match paraphrases. If
several tasks share that text, use `tasklist` and resume by ID. The `reasonq`
command separately accepts the
currently supported yes/no forms `Is X a Y?` and `Can X do Y?`, plus bounded
read-only lookups such as `What is X?`, `What does X VERB?`, `Where does X
VERB?`, and `Where is X?`. The language adapter creates
an unknown query structure for yes/no questions and never adds evidence. The
open-slot lookup reports matching claims, preserving unresolved status when
there is no match or conflicting support. Other question forms are rejected
and should use an explicit proposition ID instead.

### Use the integrated CBit message runtime

The shell's `message` command routes an explicit CBit message envelope
through `EruditeRuntime` and the shared `CognitiveRuntime`. It does not
interpret free-form English as a command:

```text
message QUESTION: ASK (DOG CAN FLY)
message QUESTION: ASK context="PSYCHOLOGY:PERSONALITY" (FIVE_FACTOR_MODEL CONTAINS_DIMENSION OPENNESS_TO_EXPERIENCE)
message ASSERTION: (ALICE READ BOOK)
message REQUEST: (ERU REQUEST_AGENCY_OBJECTIVES ACTIVE)
```

The `request` command is a convenience form for a CBit REQUEST:

```text
request (ERU REQUEST_AGENCY_OBJECTIVES ACTIVE)
request (ERU REQUEST_MATHEMATICAL_DERIVATION PROBLEM_A)
```

To run bounded reasoning against an existing canonical CBit, encode its exact
proposition ID and pass the resulting reference as the request object:

```text
goalref <proposition-id>
request (ERU REQUEST_REASONING_TASK GOAL_<uppercase-hex-id>)
```

The CBit ANSWER envelope includes the result status and, when a task was run,
a resumable `TASK_REFERENCE`. Resume it with:

```text
request (ERU REQUEST_REASONING_TASK TASK_<uppercase-hex-id>)
```

`taskref <task-id>` encodes an existing saved task ID. These helpers only
encode identifiers; they do not create knowledge. Direct requests use the
existing ANSWER message act, include a canonical CBit result when one exists,
and may additionally provide an English readback. Unknown operations and
unsupported CBit components are refused. Context is exact scope, not a
wildcard: use the stored context prefix when querying a scoped proposition.

The shell stores integrated learning and agency journals in
`cbit_workspace.runtime.sqlite` beside the default workspace. This is local
application data; keep it private and do not commit it.

## 4. Ask questions through the response layer

The newer response layer is available programmatically through
[response.py](../eru/runtime/response.py). It provides the
small end-to-end path:

```text
question text
    -> semantic question
    -> InformationNeed
    -> proof query
    -> response decision
    -> English response
```

Example:

```python
from pathlib import Path

from eru.retrieval.cold_hot_query import ColdHotProofQuery
from eru.knowledge.stores.knowledge_store import PersistentKnowledgeStore
from eru.language.parser import Triple
from eru.runtime.response import ResponseLayer

with PersistentKnowledgeStore(Path("knowledge.sqlite")) as store:
    store.add_all((
        Triple("DOG", "IS_A", "ANIMAL"),
        Triple("ANIMAL", "CAN", "BREATHE"),
    ))

    responder = ResponseLayer(ColdHotProofQuery(store))
    print(responder.respond("Can a dog breathe?"))
```

The result is:

```text
Yes. A dog can breathe. Because a dog is an animal, and an animal can breathe.
```

The response explanation comes from the actual proof premises. The response
layer does not perform its own inference.

## 5. Response outcomes

### Supported answer

```python
responder.respond("Can a dog breathe?")
```

Produces an answer when a direct fact or supported proof exists.

### Unknown

```python
responder.respond("Can a dog fly?")
```

Produces:

```text
I don't know.
```

Unknown does not mean false. It means the current knowledge and bounded proof
patterns did not establish the requested conclusion.

If the system has explicit negative evidence instead:

```python
responder.teach("A dog cannot fly.")
responder.respond("Can a dog fly?")
```

the response is:

```text
No. A dog cannot fly.
```

The three states remain distinct:

```text
supported    = evidence for DOG CAN FLY
contradicted = evidence for NOT (DOG CAN FLY)
unknown      = neither kind of evidence
```

### Not understood

```python
responder.respond("Why does the dog fly?")
```

Produces:

```text
I don't understand the question yet.
```

The current question bridge intentionally supports only a small set of forms,
including:

```text
Can a dog breathe?
Is a dog an animal?
```

It is not a general English parser.

## 6. Teach and acknowledge a statement

The response layer also has a minimal statement path:

```python
decision = responder.teach("A dog is an animal.")
print(responder.realizer.realize(decision))
```

This produces:

```text
Okay. A dog is an animal.
```

The statement is parsed, extracted as an asserted proposition, and stored
through the existing knowledge store.

Answering a question does not add facts or mutate knowledge.

## 7. Use the semantic layer directly

For inspecting meaning without querying knowledge:

```python
from eru.semantics.semantic import parse_semantic, semantic_to_dict

result = parse_semantic("A dog is an animal.")
print(semantic_to_dict(result))
```

The semantic layer can represent more than facts, including:

- propositions
- events
- commands
- questions
- references
- fragments
- ambiguity

Only suitable asserted or explicitly permitted inferred propositions are
promoted into triples. Embedded content such as a reported claim is not
automatically added to knowledge.

## 8. Understand the main architecture

```text
language
   |
   v
parser / semantic representation
   |
   v
optional triple extraction
   |
   v
persistent knowledge store
   |
   v
proof-oriented retrieval and evaluation
   |
   v
response decision
   |
   v
deterministic English
```

The important safety rule is:

```text
unknown is not no
contained meaning is not automatically knowledge
inference is not the same as a direct assertion
```

## 9. Run the tests

Run the full test suite:

```bash
python -m pytest -q
```

Run only the response tests:

```bash
python -m pytest tests/runtime/test_response.py -q
```

## 10. What this prototype does not do yet

The current system is intentionally narrow. It does not yet provide:

- general English conversation
- broad grammar coverage
- probabilistic truth or source credibility
- unrestricted inference
- neural generation
- personality or conversational memory

The purpose of the current response layer is to prove that the existing
semantic, knowledge, and proof machinery can drive a cautious human-readable
answer.
