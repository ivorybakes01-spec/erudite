# CBIT Translation Rulebook

This page is the project guide to reading, writing, reviewing, and validating
English-to-CBIT translation candidates. It explains the tuple, the
sentence-level frame wrapper, the conventions used for English, and the limits
of the current translators.

The rules here describe a **representation of what a sentence says**. They do
not decide whether the sentence is true, whether a named thing exists, or
whether a claim should be stored as knowledge. A translation is a candidate
until the surrounding application and its review process decide what to do
with it.

## On this page

- [Quick start](#quick-start)
- [What a CBit represents](#what-a-cbit-represents)
- [Canonical output format](#canonical-output-format)
- [Reading the components](#reading-the-components)
- [Translating English roles](#translating-english-roles)
- [Adding more than one CBit](#adding-more-than-one-cbit)
- [Connections between frames](#connections-between-frames)
- [Worked examples](#worked-examples)
- [Reviewing a translation](#reviewing-a-translation)
- [How the translator works](#how-the-translator-works)
- [What is not represented](#what-is-not-represented)
- [Glossary](#glossary)
- [Implementation references](#implementation-references)

## Quick start

A CBit is written as a parenthesized tuple with three required components and
up to five optional components:

```text
(SUBJECT PREDICATE OBJECT)
```

```text
(SUBJECT PREDICATE OBJECT FOURTH=ROLE:VALUE MODIFIER=VALUE MODALITY=VALUE)
```

Frequency and prevalence are separate typed components, so they can coexist
with tense:

```text
(SUBJECT PREDICATE OBJECT MODIFIER=PAST FREQUENCY=SOMETIMES)
(SUBJECT PREDICATE OBJECT PREVALENCE=MOSTLY)
```

For example:

```text
(ALICE READ BOOK)
(IMANI GIVE SCARF FOURTH=RECIPIENT:OREN MODIFIER=PAST)
(DOG BARK NOTAPPLICABLEPARTCBIT MODIFIER=PAST FREQUENCY=SOMETIMES)
(BIRD CAN_FLY FLY PREVALENCE=MOSTLY)
```

A complete sentence-level translator output adds an act and a numbered frame
for every CBit. Connections are sentence-level records after the frames; they
are **not** extra components inside the parentheses:

```text
ACT:
ASSERTION

FRAMES:
FRAME 1
(ALICE READ BOOK)

CONNECTIONS:
```

When checking a translation, start with the source sentence and ask:

1. What proposition or propositions does it express?
2. Which participant is the subject and which is the object of each
   predicate?
3. Is a fourth, predicate-specific value actually expressed?
4. Is there a supported modifier, property, time, or clause relation?
5. Does every frame and connection preserve the sentence without adding a
   guess?

If a choice is ambiguous or outside supported coverage, preserve that
uncertainty for review. Do not repair it by inventing a likely value.

## What a CBit represents

A CBit is the project's compact, readable view of a proposition:

| Position | Meaning | Example |
|---|---|---|
| 1 | Subject: the participant the proposition is about or the event's agent | `ALICE` |
| 2 | Predicate: the action or relation | `READ` |
| 3 | Object: the other participant, property value, or relation target | `BOOK` |
| 4 (optional) | One predicate-dependent participant or value | `FOURTH=RECIPIENT:OREN` |
| 5 (optional) | Tense/aspect or another supported modifier | `MODIFIER=PAST` |
| 6 (optional) | Qualitative event frequency | `FREQUENCY=SOMETIMES` |
| 7 (optional) | Qualitative prevalence in a relevant group | `PREVALENCE=MOSTLY` |
| 8 (optional) | Modal status of the proposition | `MODALITY=CAPABILITY` |

The first three positions form the familiar subject–predicate–object core.
This is a convenient view over the semantic model, not a claim that every
sentence in English is grammatically a transitive three-word clause.

The semantic core stores a proposition with named arguments. Its validated
CBit view requires one `SUBJECT` and one `OBJECT`, permits at most one
predicate-dependent argument and one each of `MODIFIER`, `FREQUENCY`,
`PREVALENCE`, and `MODALITY`, and exposes three- through eight-component
sizes. The
sentence-level `ACT` and frame `CONNECTIONS` are not CBit components.

### Three through eight components

Three components:

```text
(ALICE READ BOOK)
```

Four components, with a predicate-dependent value:

```text
(TARIN BORROW KEY FOURTH=SOURCE:IVO)
```

Four components, with a modifier instead:

```text
(FOX RUN NOTAPPLICABLEPARTCBIT MODIFIER=PAST)
```

Five components, with tense and event frequency:

```text
(DOG BARK NOTAPPLICABLEPARTCBIT MODIFIER=PAST FREQUENCY=SOMETIMES)
```

Six components, with tense, frequency, and prevalence:

```text
(BIRD CAN_FLY FLY MODIFIER=PAST FREQUENCY=OFTEN PREVALENCE=MOSTLY)
```

Seven components, with the existing optional semantic components:

```text
(BIRD FLY SOUTH FOURTH=SEASON:WINTER MODIFIER=PAST FREQUENCY=SOMETIMES PREVALENCE=MOSTLY)
```

Eight components, with modality added independently:

```text
(BIRD FLY SOUTH FOURTH=SEASON:WINTER MODIFIER=PAST FREQUENCY=SOMETIMES PREVALENCE=MOSTLY MODALITY=CAPABILITY)
```

The frequency vocabulary is `SOMETIMES`, `OCCASIONALLY`, `RARELY`, `OFTEN`,
`FREQUENTLY`, `USUALLY`, `ALWAYS`, and `NEVER`. It describes how often an event
occurs in the relevant context. The prevalence vocabulary is `MOSTLY`,
`MAINLY`, and `PREDOMINANTLY`; it describes a majority or predominant share
within the relevant comparison group. These are qualitative categories, not
calibrated percentages. They do not change evidence confidence, establish a
claim as true, or imply one another. In particular, `ALWAYS` is not silently
converted to universal quantification, and frequency/prevalence labels are not
ordered or compared by inference rules.

Use the context or surrounding propositions to make the relevant time span or
comparison group clear. If that reference class is unknown, the label records
the wording but does not supply the missing denominator or time interval.

Optional components are omitted when absent. Do not write placeholder fourth,
modifier, frequency, or prevalence values merely to make every tuple look the
same length. The object position is required by the current semantic CBit
shape. For an intransitive event, write
`NOTAPPLICABLEPARTCBIT` there to mean “no object”:

```text
(FOX RUN NOTAPPLICABLEPARTCBIT MODIFIER=PAST)
```

That marker is structural; it is not a participant, entity, or word asserted
to occur in the sentence.

### Propositions are not truth judgments

Translating “Sans is drinking ketchup” preserves `SANS`, `DRINK`, and
`KETCHUP`. The translator must not replace `KETCHUP` with a different value
because it expects a drinkable liquid. Conversely, producing
`(SANS DRINK KETCHUP)` does not prove that Sans drank ketchup.

Names and unfamiliar words can be copied as labels without claiming the
translator knows what they refer to. Preserve the expressed surface value,
normalize its spelling as required by the output format, and leave semantic
resolution to a separate process.

## Canonical output format

The current multi-CBit output uses three sections:

1. `ACT`: one utterance-level communicative act.
2. `FRAMES`: one or more numbered CBits, each enclosed in parentheses.
3. `CONNECTIONS`: zero or more typed links between those frames.

```text
ACT:
ASSERTION

FRAMES:
FRAME 1
(JOHN TELL MARY MODIFIER=PAST)

FRAME 2
(MARY LEAVE NOTAPPLICABLEPARTCBIT MODIFIER=PAST)

CONNECTIONS:
FROM=FRAME 1
ROLE=CONTENT
TO=FRAME 2
```

### Section and frame rules

- There is one act for the utterance.
- A frame is numbered from `FRAME 1`; frame numbers continue consecutively.
- Each frame contains exactly one complete parenthesized CBit.
- Connections follow the frames and refer to frame numbers in this same
  sentence-level output.
- An output with no connections still has an empty `CONNECTIONS:` section.
- Frame numbers are temporary positions, not persistent CBit IDs.
- The current pointer path supports at most four frames per sentence.

The `CBITS:` parser handles parenthesized CBit tuples. The `FRAMES:` wrapper
adds sentence-local frame numbers and links between frames. The tuple inside a
frame is still the same parenthesized CBit.

### Tuple spelling and ordering

The canonical tuple order is:

```text
(SUBJECT PREDICATE OBJECT [FOURTH=...] [MODIFIER=...])
```

Whitespace separates components. In a fourth component, `FOURTH=` introduces
the value; when the role is known, write it as `ROLE:VALUE`:

```text
FOURTH=RECIPIENT:OREN
FOURTH=SOURCE:IVO
FOURTH=RESULT_COLOR:EMERALD
```

An untyped fourth value can be represented as `FOURTH=VALUE`, but the
validator may classify its role as ambiguous. Prefer a reviewed, explicit role
when the predicate defines one. A modifier is written with its own prefix:

```text
MODIFIER=PAST
```

### Modality

`MODALITY` is an independent qualifier of the proposition. It does not replace
`PREDICATE`, `MODIFIER`, `FREQUENCY`, or `PREVALENCE`. For example:

```text
(ZOR MOVE NOTAPPLICABLEPARTCBIT MODALITY=CAPABILITY)
(ZOR MOVE NOTAPPLICABLEPARTCBIT MODALITY=POSSIBILITY)
(ZOR MOVE NOTAPPLICABLEPARTCBIT MODIFIER=PAST MODALITY=CAPABILITY)
```

The initial controlled vocabulary is `CAPABILITY`, `NO_CAPABILITY`,
`POSSIBILITY`, `PROBABILITY`, `RECOMMENDATION`, `NECESSITY`, `OBLIGATION`,
`PREDICTION`, and `INTENTION`. These labels are distinct; translation must not
collapse obligation into physical necessity or treat a prediction as a
capability. English forms such as `could`, `should`, and `will` are context-
dependent and must remain unresolved when the parse does not distinguish their
reading. Modality records the meaning expressed by the sentence; it does not
measure evidence confidence or establish truth.

Labels are normalized as uppercase symbols: they start with a letter and
contain only letters, digits, and underscores. Do not put an unnormalized
multiword phrase containing spaces in one tuple component. Keep the lexical
content while normalizing its form; do not silently replace it with a
different concept.

### Backward compatibility

Older datasets and checkpoints contain fixed named-slot targets such as
`SUBJECT=ALICE` on separate lines. Existing parsers continue to accept those
targets for migration and compatibility. New pointer, FLAN-T5, and hybrid
reward targets use parenthesized CBits inside the frame wrapper. When
reviewing data, distinguish the legacy wire shape from the canonical shape
rather than assuming they are different meanings.

## Reading the components

### Subject

The subject is the participant assigned to the predicate's subject role. In a
straightforward active clause, it is commonly the grammatical subject:

```text
English:  Avery reads a book.
CBIT:     (AVERY READ BOOK)
```

For events, it is often the doer or experiencer. For a relation, it is the
entity the relation is predicated of. Do not fill the subject with a likely
actor that the sentence does not express.

### Predicate

The predicate is a supported canonical action or relation label, normally a
lemma or a documented relation name. Normalize inflection rather than copying
it mechanically:

| English form | Predicate |
|---|---|
| `drinking`, `drank` | `DRINK` |
| `fed` | `FEED` |
| `is in` (in the documented location examples) | `AT` |
| `painted` | `PAINT` |

These are mappings, not a license to invent labels for unfamiliar verbs.
Choose a predicate only when the mapping is supported by the corpus or an
explicitly reviewed rule. If more than one predicate reading is plausible,
keep the candidate unresolved or send it for review.

### Object

The object is the participant, property value, or relation target selected by
the predicate:

```text
English:  Avery reads a book.
CBIT:     (AVERY READ BOOK)
```

For a supported intransitive event, use the not-applicable marker as the
required third component:

```text
English:  The fox ran.
CBIT:     (FOX RUN NOTAPPLICABLEPARTCBIT MODIFIER=PAST)
```

Do not treat that marker as a real participant. Do not invent an object for an
intransitive clause.

### Fourth component

The fourth component holds at most one predicate-dependent value. Include a
role when it is known, since a bare value can be ambiguous:

| Meaning in the clause | Fourth component |
|---|---|
| recipient of a transfer | `FOURTH=RECIPIENT:NAME` |
| source of an item or transfer | `FOURTH=SOURCE:NAME` |
| predicate-specific location in supported examples | `FOURTH=LOCATION:PLACE` |
| result color in supported paint examples | `FOURTH=RESULT_COLOR:COLOR` |

Examples:

```text
English:  Tarin borrowed a copper key from Ivo.
CBIT:     (TARIN BORROW KEY FOURTH=SOURCE:IVO)
```

```text
English:  Sana painted the mural emerald.
CBIT:     (SANA PAINT MURAL FOURTH=RESULT_COLOR:EMERALD MODIFIER=PAST)
```

The second example treats `EMERALD` as a result role of `PAINT`, not as a
separate descriptive property of the mural. Do not put multiple independent
values into the fourth component. Do not move an ordinary modifier or a second
proposition into it.

### Modifier

The modifier position currently carries one supported event label. Examples
used by the training and reviewed-target conventions include:

| Source cue | Modifier |
|---|---|
| explicitly past event (`read`, `yesterday`) | `PAST` |
| `will` / supported future reading | `FUTURE` |
| progressive verb (`is drinking`, `was being lifted`) | `PROGRESSIVE` |
| explicit negation in reviewed negation examples | `NEGATED` |

Example:

```text
English:  Omar is carrying a brass bowl now.
Event:    (OMAR CARRY BOWL MODIFIER=PROGRESSIVE)
```

Use the event predicate itself for the action (`CARRY`), and use a supported
modifier for tense/aspect/polarity. Do not represent tense alone as a second
`TIME` frame. Do not combine incompatible or unreviewed tense, aspect, and
polarity labels in one modifier slot. The current component format supports
only one modifier value.

Negation deserves particular care. The broader semantic core has a dedicated
polarity field, but the neural tuple shown here currently expresses reviewed
negation examples with `MODIFIER=NEGATED`. Do not assume that this convention
encodes every interaction of negation with tense, scope, or quantifiers.

### Act

`ACT` classifies the utterance's communicative type. It is not the event
predicate and is not another CBit component:

```text
English: Did Imani give the scarf to Oren?
ACT:     QUESTION
```

The validator recognizes `ASSERTION`, `QUESTION`, `CORRECTION`, and
`EXPLANATION`. The data most commonly uses `ASSERTION` and `QUESTION`; the
other labels should only be used when their intended meaning is established
for that example. A question remains a question even when it concerns the
same proposition that could be stated as an assertion.

## Translating English roles

### Active and passive clauses

For an active transitive clause, map the expressed subject and object:

```text
English:  Amira washed the glass cup.
CBIT:     (AMIRA WASH CUP MODIFIER=PAST)
```

For a passive clause, preserve the semantic roles instead of blindly using
grammatical position. When a `by` phrase supplies the agent, it maps to the
CBIT subject; the passive subject maps to the object:

```text
English:  The horse was fed by Frankie.
CBIT:     (FRANKIE FEED HORSE MODIFIER=PAST)
```

If the passive omits its agent, do not invent one. Whether an omitted subject
can be represented in a particular corpus is a coverage question; leave it
unresolved rather than inserting a likely person or generic actor.

### Questions

Questions use `ACT: QUESTION`. Their frame components describe the proposition
being asked about:

```text
English: Did Kian send three yellow flags to Elia?

ACT:
QUESTION

FRAMES:
FRAME 1
(KIAN SEND FLAG FOURTH=RECIPIENT:ELIA MODIFIER=PAST)
```

The question mark does not create another CBit. The number and color examples
below show how additional supported content can be represented in linked
frames.

### Properties of a participant

Do not turn an adjective into part of an entity's identity or append it to the
event's object label. Preserve the head entity in the event frame and use
separate property frames for supported attributes. Link each property frame
to the exact participant endpoint it describes.

```text
English: Mara cleaned a small brass compass yesterday.

ACT:
ASSERTION

FRAMES:
FRAME 1
(MARA CLEAN COMPASS MODIFIER=PAST)

FRAME 2
(COMPASS SIZE SMALL)

FRAME 3
(COMPASS MATERIAL BRASS)

CONNECTIONS:
FROM=FRAME 2
ROLE=PROPERTY_OF
TO=FRAME 1.OBJECT
FROM=FRAME 3
ROLE=PROPERTY_OF
TO=FRAME 1.OBJECT
```

The property frame repeats `COMPASS` as its subject and links that frame to
the event's object endpoint. Repetition by itself is not enough to determine
the attachment; the explicit connection records which participant is being
described.

Attribute predicates represented in reviewed examples include `SIZE`,
`MATERIAL`, `COLOR`, `AGE`, `TYPE`, `STATE`, and `CONSTRUCTION`. Their
availability in an example does not mean every adjective can be mapped to one
of them. Do not create a new property predicate merely to force a translation.

### Number and plural participants

When a reviewed target represents count, keep the participant as its
normalized singular head and use an `AMOUNTNUM` property frame:

```text
English: Nia found two red shells.

ACT:
ASSERTION

FRAMES:
FRAME 1
(NIA FIND SHELL MODIFIER=PAST)

FRAME 2
(SHELL AMOUNTNUM TWO)

FRAME 3
(SHELL COLOR RED)

CONNECTIONS:
FROM=FRAME 2
ROLE=PROPERTY_OF
TO=FRAME 1.OBJECT
FROM=FRAME 3
ROLE=PROPERTY_OF
TO=FRAME 1.OBJECT
```

Where a reviewed convention represents an uncounted plural as
`AMOUNTNUM=MULTIPLE`, do not infer a numeric amount beyond “more than one.”
The normalization from plural morphology to a singular head or `MULTIPLE`
must be supported and aligned with the source. It is not ordinary word copying
and has historically been a weak point for the pointer architecture.

### Noun phrases that contain another relation

Some noun phrases express a relation of their own. If the relation is
supported and reviewed, represent it as a separate CBit rather than fusing it
into the main participant:

```text
English: Oren drew a map of the ravine.

ACT:
ASSERTION

FRAMES:
FRAME 1
(OREN DRAW MAP MODIFIER=PAST)

FRAME 2
(MAP DEPICTS RAVINE)

CONNECTIONS:
FROM=FRAME 2
ROLE=RELATION_OF
TO=FRAME 1.OBJECT
```

This example uses `DEPICTS` because that reading is explicitly represented in
the reviewed example set. Do not translate every English “of” phrase as
`DEPICTS`; identify the expressed relation, and use it only when the mapping
is supported.

### Explicit time expressions

Tense/aspect and an explicit time adjunct are different information. A
supported explicit adjunct may be represented as a `TIME` frame linked to the
event. The event's tense/aspect modifier remains on the event CBit:

```text
English:  Imani gave the scarf yesterday.

FRAME 1
(IMANI GIVE SCARF MODIFIER=PAST)

FRAME 2
(IMANI TIME YESTERDAY)

CONNECTIONS:
FROM=FRAME 2
ROLE=TIME
TO=FRAME 1
```

Other values appearing in reviewed examples include `NOW`, `TOMORROW`,
`SUNRISE`, and `BEFORE_NOON`. Preserve the source's temporal meaning; do not
normalize an unfamiliar expression by analogy without review. Do not add a
time frame when the only temporal information is already expressed by the
verb's supported tense/aspect.

## Adding more than one CBit

Use one frame per proposition. Use a typed connection to express how those
propositions relate. A sentence-level bundle is not one giant CBit, and
connections do not change the components inside either CBit.

### Content clauses

For “Luca told Mira that Ren slept,” the reported proposition is a second
frame:

```text
ACT:
ASSERTION

FRAMES:
FRAME 1
(LUCA TELL MIRA MODIFIER=PAST)

FRAME 2
(REN SLEEP NOTAPPLICABLEPARTCBIT MODIFIER=PAST)

CONNECTIONS:
FROM=FRAME 1
ROLE=CONTENT
TO=FRAME 2
```

### Relative clauses

A relative clause describes a particular noun argument. Link its frame to
that argument rather than to the whole event frame:

```text
English: Mara saw the bird that chased the fish.

ACT:
ASSERTION

FRAMES:
FRAME 1
(MARA SEE BIRD MODIFIER=PAST)

FRAME 2
(BIRD CHASE FISH MODIFIER=PAST)

CONNECTIONS:
FROM=FRAME 2
ROLE=RELATIVE
TO=FRAME 1.OBJECT
```

The endpoint matters: `FRAME 1.OBJECT` says that the relative clause is about
the bird argument of `SEE`. A whole-frame target would omit that attachment
detail.

### Conditionals

A conditional uses an operator frame with both a condition and a result:

```text
English: If the ferry arrives, Niko will open the gate.

ACT:
ASSERTION

FRAMES:
FRAME 1
(FERRY ARRIVE NOTAPPLICABLEPARTCBIT)

FRAME 2
(NIKO OPEN GATE MODIFIER=FUTURE)

FRAME 3
(IF CONDITIONAL NOTAPPLICABLEPARTCBIT)

CONNECTIONS:
FROM=FRAME 3
ROLE=CONDITION
TO=FRAME 1
FROM=FRAME 3
ROLE=RESULT
TO=FRAME 2
```

The current validation requires a `CONDITIONAL` frame to have both
`CONDITION` and `RESULT` links. A partial conditional is not a complete
representation under this convention.

### Coordination

When coordinated clauses express multiple propositions, keep the clauses in
source order and use separate frames. `COORDINATION` is an available link
type, but the exact interpretation and direction must match the reviewed
dataset convention. Do not create a coordination link simply because two
frames occur in one sentence.

### Link references

A link always refers to frames in the same output. In the current syntax:

```text
FROM=FRAME 2
ROLE=PROPERTY_OF
TO=FRAME 1.OBJECT
```

`FROM` is the frame that bears the link role. `TO` is either another whole
frame (`FRAME 1`) or a supported endpoint of a frame (`FRAME 1.SUBJECT`,
`FRAME 1.OBJECT`, or `FRAME 1.FOURTH`). The endpoint is not a persistent ID.

## Connections between frames

The parser knows a finite set of link labels. Their presence in the parser
does not, on its own, establish a complete linguistic policy for every use.
Use links with the meaning and direction documented in reviewed examples.

| Link role | Current convention |
|---|---|
| `CONTENT` | A speaking/thinking/knowing frame relates to the proposition it reports or embeds. |
| `RELATIVE` | A relative-clause frame describes a particular argument of another frame. |
| `COORDINATION` | Connects coordinated propositions; preserve clause order and use the reviewed direction convention. |
| `CAUSE` | Directed from the cause event frame to the effect event frame; use only when an explicit causal operator establishes both endpoints. |
| `BEFORE` | Directed from the earlier event frame to the later event frame; use only when an explicit temporal construction establishes both endpoints. |
| `CONDITION` | Links a conditional operator frame to its antecedent frame. |
| `RESULT` | Links a conditional operator frame to its consequence frame. |
| `TIME` | A `TIME` frame links to the event or proposition it temporally locates. |
| `PROPERTY_OF` | A property frame links to the participant argument it describes. |
| `RELATION_OF` | An additional relation frame links to the participant it elaborates. |

The sentence-level connection role `CAUSE` is distinct from a direct-CBIT
predicate such as `CAUSES`. In translated frame bundles, `FROM` is the cause
event and `TO` is the effect event. For ERG's `_because_x` operator, `ARG1`
identifies the effect and `ARG2` identifies the cause; the translator reverses
those endpoints when emitting the directed `CAUSE` connection. In the terminal
CBIT workspace, `CAUSES` may be asserted explicitly and inspected with `causes`
or `effects`; those commands show only directly supported links and do not
infer transitivity or infer causation from temporal order.


An explicit temporal `BEFORE` connection records ordering, not causation. The current English transfer recognizes the ERG `_before_p_state` and `_after_p_state` operators. In both patterns, the event in the adjunct is ARG2 and the matrix event is ARG1; the adjunct event precedes the matrix event for both constructions (for example, the event after `before` occurs earlier, and the event after `after` is what the matrix event follows). The translator emits `FROM=adjunct-event ROLE=BEFORE TO=matrix-event`. If either endpoint cannot be resolved to a distinct event frame, the sentence remains `NEEDS_REVIEW`.

The direct-CBIT shell also supports bounded **abduction** over a user-registered
one-condition rule. A rule such as
`(?RAIN HAS_PROPERTY HEAVY) => (?RAIN CAUSES FLOOD)` can propose the missing
condition as a `CANDIDATE` hypothesis when the effect is directly supported.
This is not a new fact, proof, or probability estimate. It is not run
automatically, does not learn causal rules from examples, and cannot infer
unstated conditions. See the [interactive guide](INTERACTIVE_RUNTIME_GUIDE.md#3a-speak-cbit-directly)
for the command and its limits.

The `induce [predicate]` command provides a similarly conservative form of
structural induction. It finds a repeated positive individual CBit pattern
from at least two directly supported examples when the predicate, context, and
all but one argument role match. The variable-slot pattern is stored as an
`INDUCTIVE_PATTERN` `CANDIDATE` hypothesis alongside its example proposition
IDs. It is not a universal claim, an inference rule, a confidence estimate, or
an assertion about unobserved instances. Different contexts are never pooled.

The terminal `action` and `plan` commands provide a first bounded planning
slice. Action schemas are explicitly registered positive precondition and
effect templates. An optional `DELETE` list removes matching facts from the
planner's local hypothetical state before the action's add effects are applied;
it does not assert that anything is false. A plan is searched from directly
supported individual CBits in one context and remains a proposal. It neither
executes actions nor inserts hypothetical effects into the canonical
reasoner. Missing conditions are not silently treated as achievable: actions
can only fire when all declared preconditions match the current hypothetical
state. An optional finite, non-negative `COST` can be placed after the action
name; it defaults to `1`. The planner uses bounded uniform-cost search and
prefers the lowest declared-cost plan found within its depth and state limits.
These costs are supplied by the user; they are not learned estimates of real
effort or probability. A `plan max-cost=<number>` prefix can further cap the
sum of action costs; the budget must be finite and non-negative, and plans
exactly at the budget are allowed. A failed search reports whether the cost
budget, depth, or state bound prevented a proposal. Action uncertainty and
real-world grounding are not modeled. See the [interactive
guide](INTERACTIVE_RUNTIME_GUIDE.md#3a-speak-cbit-directly) for syntax and
search limits.

Several grounded targets may be required together by joining them with `AND`:

```text
plan context=quest-1 (MIRA DOOR_OPEN GATE) AND (MIRA HAS LANTERN)
```

Every target must hold simultaneously in the final hypothetical state, under
one context. Achieving only some targets is not a successful plan. If one goal
includes a context prefix, that context applies to the complete goal set.

To compare distinct ways to reach the goal, request several ranked options:

```text
plan max-plans=3 context=quest-1 (MIRA IN ROOM)
```

`max-plans` must be a positive integer and defaults to `1`. The planner returns
up to that many distinct action sequences in nondecreasing declared total cost;
different sequences may reach the same final state. The existing depth, state,
and optional cost bounds still apply, so fewer options than requested may be
returned.

The terminal command uses a maximum depth of `8` and a state limit of `2,000`
by default. A request can override either limit:

```text
plan max-depth=4 max-states=500 context=quest-1 (MIRA IN ROOM)
```

`max-depth` is a non-negative integer, where zero allows only a goal already
supported in the starting state. `max-states` is a positive integer. Raising
these limits may increase search time and still does not guarantee that a plan
exists.

### Endpoint and attachment rules

- Use `TO=FRAME n` when a role relates whole propositions.
- Use a frame endpoint when the attachment is to one participant:
  `SUBJECT`, `OBJECT`, or `FOURTH`.
- A property, relative, or relation frame must point to a specific participant
  endpoint under the current reward validator. Its source subject must match
  the value at that endpoint.
- A `TIME` link originates at a frame whose predicate is `TIME` and targets a
  whole frame.
- `CONDITION` and `RESULT` links originate at a frame whose predicate is
  `CONDITIONAL`, and target whole frames. Both roles are required for each
  conditional frame.
- A frame cannot link to itself. Do not duplicate the same link.
- Do not infer a link just because two frames mention the same label.

Some of these checks are enforced by the current rulebook/reward validation
path; others are review requirements. Parsing a link is not proof that its
linguistic interpretation is correct.

## Worked examples

These examples show the shape and the intended distinctions. They are
illustrative rulebook cases; a new training pair still needs the applicable
review and provenance required by the dataset workflow.

### Simple transitive event

```text
English: Avery reads a book.

ACT:
ASSERTION

FRAMES:
FRAME 1
(AVERY READ BOOK)

CONNECTIONS:
```

No fourth component or modifier is added when none is encoded.

### Passive voice

```text
English: The horse was fed by Frankie.

ACT:
ASSERTION

FRAMES:
FRAME 1
(FRANKIE FEED HORSE MODIFIER=PAST)

CONNECTIONS:
```

The expressed `by` agent is the subject in the semantic tuple; the passive
subject is the object.

### Predicate-dependent recipient

```text
English: Noor gave Arin the folded map.

ACT:
ASSERTION

FRAMES:
FRAME 1
(NOOR GIVE MAP FOURTH=RECIPIENT:ARIN MODIFIER=PAST)

FRAME 2
(MAP STATE FOLDED)

CONNECTIONS:
FROM=FRAME 2
ROLE=PROPERTY_OF
TO=FRAME 1.OBJECT
```

`ARIN` is a recipient of the `GIVE` event. `FOLDED` is an attribute of `MAP`;
they therefore belong in different places in the representation.

### Explicit time plus tense

```text
English: The ferry will arrive before noon.

ACT:
ASSERTION

FRAMES:
FRAME 1
(FERRY ARRIVE NOTAPPLICABLEPARTCBIT MODIFIER=FUTURE)

FRAME 2
(FERRY TIME BEFORE_NOON)

CONNECTIONS:
FROM=FRAME 2
ROLE=TIME
TO=FRAME 1
```

`FUTURE` records the event's tense convention; `BEFORE_NOON` preserves the
separately expressed adjunct.

### Question with quantity and properties

```text
English: Did Kian send three yellow flags to Elia?

ACT:
QUESTION

FRAMES:
FRAME 1
(KIAN SEND FLAG FOURTH=RECIPIENT:ELIA MODIFIER=PAST)

FRAME 2
(FLAG AMOUNTNUM THREE)

FRAME 3
(FLAG COLOR YELLOW)

CONNECTIONS:
FROM=FRAME 2
ROLE=PROPERTY_OF
TO=FRAME 1.OBJECT
FROM=FRAME 3
ROLE=PROPERTY_OF
TO=FRAME 1.OBJECT
```

This reading separates act, event roles, amount, and color. The combination
should only be used where those conventions and labels are in the reviewed
coverage for the training or evaluation task.

## Typed quantity and spatial reasoning

The canonical reasoning API can attach a typed quantity, point, or rectangular
region to a proposition and one piece of evidence for that proposition. These
are evidence-linked semantic records, not extra CBIT components and not
language-to-CBIT translation rules. A number in an utterance must still be
represented by the reviewed CBIT convention for the relevant task; adding
typed metadata does not change the CBIT grammar or assert a fact by itself.

All records are finite numeric values, retain their proposition/evidence IDs,
and are included in semantic-core snapshots. A record can be used by the
developer reasoning API only while its proposition is currently assessed as
`SUPPORTED`. Challenged, conflicting, inferred-only, or unknown propositions
are not treated as settled measurement/location facts by these methods.
Different evidence for the same proposition can retain different values; the
API does not average them or choose a preferred source.

### Measurements and units

Use the `DeveloperInterface` to attach a measurement to direct supporting
evidence:

```python
from eru.dev import CBitInput, DeveloperInterface

api = DeveloperInterface()
cbit, evidence = api.assert_cbit(
    CBitInput("TABLE", "HAS_LENGTH", "LENGTH_VALUE"),
    source="measured:table-1",
)
length = api.record_quantity(cbit.id, str(evidence.id), "125", "cm")
```

The built-in unit table is explicit and finite: dimensionless values and
percent, item counts, length (`MM`, `CM`, `M`, `KM`), mass (`MG`, `G`, `KG`),
time (`S`, `SEC`, `MIN`, `H`, `HR`), and volume (`ML`, `L`). Unit names are
case-insensitive. Unknown units are errors; unlike dimensions cannot be
compared or added. No unstated unit conversion or density/velocity/etc.
derivation is assumed.

Measurements of a compatible dimension can be compared, added, subtracted,
and used to form a ratio:

```python
cbit2, evidence2 = api.assert_cbit(
    CBitInput("SHELF", "HAS_LENGTH", "LENGTH_VALUE"),
    source="measured:shelf-1",
)
shelf_length = api.record_quantity(cbit2.id, str(evidence2.id), "1.5", "m")

comparison = api.compare_quantities(length, shelf_length)
total = api.add_quantities(length, shelf_length)
ratio = api.ratio_quantities(length, shelf_length)
```

Arithmetic converts the right operand into the left operand's unit and
preserves that unit on sums/differences. Ratios are dimensionless and reject a
zero denominator. Results are derived values, not newly asserted propositions.
The comparison result carries both evidence IDs; callers should retain the
input measurements alongside arithmetic results when they need source
provenance.

### Points, distance, and relative direction

A point has two or three coordinates, a nonempty named coordinate frame, and
length units. Frames must match exactly for comparison. Axes are explicitly
frame-relative `X`, `Y`, and `Z`; the API does not assume that positive X is
east, north, or any other real-world direction:

```python
first_cbit, first_evidence = api.assert_cbit(
    CBitInput("ROVER", "LOCATED_AT", "POSITION"),
    source="map:rover",
)
first = api.record_position(
    first_cbit.id,
    str(first_evidence.id),
    frame="SITE_MAP",
    coordinates=("0", "0"),
    unit="m",
)
```

After recording a second supported point in the same frame, call
`compare_positions(first, second)`. The result provides the per-axis
positive/negative/same deltas and Euclidean distance expressed in the first
point's unit. Unit conversion is performed before calculating either.
Different frames or dimensionalities raise an error instead of being guessed
into alignment.

“Near” is deliberately not a fixed global concept. Supply an explicit,
supported length measurement as `near_threshold=` to `compare_positions`;
without it, `near` is `None`. A negative or non-length threshold is invalid.

### Axis-aligned regions

A region is represented by minimum and maximum corners in the same 2D or 3D
frame. Each minimum must be no greater than its matching maximum. Bounds are
inclusive: a point on a boundary is inside, and two regions that only touch
are considered overlapping. The API supports only axis-aligned rectangular
regions; it does not represent arbitrary polygons, rotated shapes, obstacles,
paths, containment in an environment graph, or physical collision.

```python
area_cbit, area_evidence = api.assert_cbit(
    CBitInput("GREENHOUSE", "HAS_REGION", "BOUNDS"),
    source="survey:greenhouse",
)
area = api.record_region(
    area_cbit.id,
    str(area_evidence.id),
    frame="SITE_MAP",
    minimum=("0", "0"),
    maximum=("8", "5"),
    unit="m",
)
```

`point_within_region(point, area)` checks inclusive containment, and
`regions_overlap(area, another_area)` checks axis-aligned overlap. Both require
currently supported records and the same frame and dimensionality. These
checks report geometric relations only; they do not prove that the represented
objects exist or that the map is complete.

### Result role versus property

Compare these two patterns:

```text
English: Sana painted the mural emerald.
CBIT:    (SANA PAINT MURAL FOURTH=RESULT_COLOR:EMERALD MODIFIER=PAST)
```

```text
English: Sana painted the small mural.
Event:   (SANA PAINT MURAL MODIFIER=PAST)
Property: (MURAL SIZE SMALL)
```

An outcome selected by the predicate's result role belongs in the event
tuple's fourth component. An attribute of the participant is represented as
another frame and attached with `PROPERTY_OF`.

### Relative clause attachment

```text
English: Mara saw the bird that chased the fish.

FRAME 1
(MARA SEE BIRD MODIFIER=PAST)

FRAME 2
(BIRD CHASE FISH MODIFIER=PAST)

CONNECTIONS:
FROM=FRAME 2
ROLE=RELATIVE
TO=FRAME 1.OBJECT
```

Attaching the second frame to `FRAME 1.SUBJECT` would change which participant
the relative clause describes, even if both CBits were otherwise correct.

## Reviewing a translation

Use this checklist for hand-authored examples, generated candidates, and
model predictions.

### Meaning

- Does every output component correspond to something expressed by the
  sentence or an explicitly documented normalization?
- Are subject and object roles correct for active and passive voice?
- Is the predicate mapping supported?
- Is a fourth component predicate-dependent, role-labelled where possible,
  and limited to one value?
- Is a modifier supported and distinct from an explicit time adjunct?
- Are attributes, counts, and embedded relations represented only when the
  chosen convention is reviewed?
- Are questions, assertions, and other acts classified correctly?
- Did the translation avoid adding facts, resolving names speculatively, or
  replacing unusual source words with familiar guesses?

### Structure

- Is each CBit in parentheses?
- Does each tuple have three, four, or five components in the documented
  order?
- Is `NOTAPPLICABLEPARTCBIT` used only as the required no-object marker in
  this tuple style, rather than as an invented entity?
- Are frame numbers consecutive and within the model's supported frame limit?
- Does each link have exactly one `FROM`, `ROLE`, and `TO`?
- Do endpoints refer to existing frames and to the intended participant?
- Does each conditional have both required links?
- Are there no self-links or duplicate links?

### Data and provenance

- Are the English sentence and target both reviewed together?
- Are paraphrases and close variants grouped in the same data split?
- Are predicate-contrast examples kept together when needed to prevent
  leakage?
- Is the example in the right split? A held-out evaluation example must not be
  used for supervised or reward training.
- If an example is pending review, has it remained pending rather than being
  treated as a valid training target?
- For reward data, are the reviewer, user authority, and timezone-aware review
  timestamp recorded?

Structural validity is necessary, not sufficient. A syntactically valid
translation can still assign the wrong predicate, participant, modifier, or
connection.

## How the translator works

### Pointer model

The pointer translator predicts a sentence-level set of frames and links. For
copyable values, it selects token spans from the original English and then
normalizes them into labels. Canonical fields such as predicate, act, fourth
role, and modifier are not simply copied as arbitrary text.

The pointer boundary records source-span evidence and validates that the copied
text really came from the sentence. `RulebookAssembler` then checks supported
labels, tuple fields, frame bounds, links, and applicable attachment rules
before serialization. These checks can catch malformed or ungrounded output;
they cannot prove that the neural model understood the sentence.

The current pointer architecture supports up to four frames. Its handling of
some normalized values, including plural count values, has known limitations.
Do not infer quality from parseability alone.

The direct CBIT parser and workbench accept the typed `FREQUENCY` and
`PREVALENCE` fields documented above. The neural English-to-CBIT translators
have not been extended or retrained for these fields, so do not assume they
will generate them from prose.

### FLAN-T5 model

The separate FLAN-T5 path fine-tunes an existing pretrained
`google/flan-t5-small` sequence-to-sequence model with LoRA. It generates the
text representation directly. New targets use parenthesized CBits in the
multi-frame wrapper; older corpora and saved adapters may use named-slot
targets.

Training and validation scores measure performance on their selected data,
not broad English competence. Use held-out reviewed examples and inspect
frame, field, act, and link errors separately. A high score on generated
templates does not establish that the model generalizes to ordinary prose.

### Supervised plus reinforcement learning

The hybrid training path is not RL-only:

1. Supervised fine-tuning teaches output structure and example mappings.
2. The model samples candidate outputs for reviewed reward-training inputs.
3. Structural checks reject malformed or unsupported candidates.
4. Semantic scoring compares a candidate against a separately reviewed target
   for that exact English input.
5. The update combines a sequence-level policy objective with supervised
   reference loss.

In the current implementation, semantic reward is deliberately exact and
reference-based. A structurally valid but different output receives no
semantic reward. An input without an explicitly reviewed reference is
`unknown` and receives zero; the evaluator does not claim general semantic
understanding.

Keep the reviewed evaluation packet held out. Reward references must be
separate examples that have been explicitly reviewed and carry the required
provenance. Passing the parser does not count as semantic approval. A reward
is a translation-training signal; it is not approval to assert propositions,
resolve contradictions, or establish facts.

## What is not represented

The CBit tuple and current sentence wrapper are intentionally narrower than
the complete semantic model. The wider semantic core contains proposition
polarity, scope, quantification, referent IDs, and other metadata. Their
existence in the core does **not** mean this neural tuple serializes them.

Unless a task-specific output contract has been explicitly extended and
reviewed, do not assume the current neural format fully represents:

- arbitrary quantifier scope (`every`, `some`, `no`, and their interactions);
- belief and evidential status;
- all combinations of negation, tense, and aspect;
- complex coordination, causal scope, or discourse relations;
- arbitrary spatial and temporal relations;
- anaphora or cross-sentence identity;
- permanent CBit identifiers;
- truth, confidence, endorsement, or contradiction status.

An unresolved or unsupported construction should remain a review candidate or
be handled by an explicit abstention path. It should not be forced into the
nearest-looking supported tuple.

The direct workbench syntax can record qualitative frequency and prevalence
labels, but it does not define numeric cutoffs, supply an unstated reference
class, or infer between those labels.

The terminal CBIT workspace has a deliberately narrower reasoning extension:
users may explicitly assert event-order CBits such as
`(EVENT_A BEFORE EVENT_B)` and run the opt-in `infercbit before` rule. It chains
only positive, individual `BEFORE` propositions in the same context. This is
not a translator capability, does not infer event order from tense or
`TIME`-frame labels, and never derives `CAUSES` from temporal order. See the
[interactive runtime guide](INTERACTIVE_RUNTIME_GUIDE.md#3a-speak-cbit-directly)
for command syntax and evidence behavior.

## Glossary

| Term | Meaning here |
|---|---|
| CBit | A validated three-to-seven-component view of one proposition. |
| Component | A subject, predicate, object, optional predicate-dependent value, modifier, frequency, or prevalence. |
| Frame | A sentence-local numbered position containing one CBit. |
| Act | The utterance-level communicative type, such as `ASSERTION` or `QUESTION`. |
| Connection | A typed sentence-level link between frames, optionally targeting a frame argument. |
| Endpoint | A frame argument referenced by a connection, such as `.OBJECT`. |
| Fourth component | The one optional predicate-dependent value after the object. |
| Modifier | The one optional supported label after the fourth component. |
| Frequency | A qualitative `FREQUENCY` value such as `SOMETIMES` or `OFTEN`. |
| Prevalence | A qualitative `PREVALENCE` value such as `MOSTLY` for a relevant group. |
| Modality | A typed qualifier describing capability, possibility, probability, recommendation, necessity, obligation, prediction, or intention. |
| Review candidate | A proposed translation awaiting human validation; not an asserted fact. |
| Pointer evidence | Token and character offsets showing where a copied value came from. |
| Reward reference | A separate, explicitly reviewed English-to-CBit pair used by the exact-match reward path. |

## Implementation references

- [Canonical semantic core](../eru/knowledge/core/semantic_core.py) defines
  proposition arguments and the validated three-to-seven-component CBit view.
- [Translator contract](../eru/neural/translator_contract.py) parses the
  single-CBit `CBITS:` syntax, including the parenthesized tuple and legacy
  named slots.
- [Pointer translator](../eru/neural/cbit_pointer.py) parses and serializes
  sentence frames, validates pointer evidence, and assembles frame output.
- [FLAN-T5 trainer](../eru/neural/cbit_flan_t5.py) creates supervised
  targets, formats generated text, and evaluates model outputs.
- [Reward validator](../eru/neural/cbit_rl_reward.py) applies the
  review-gated structural and exact-reference semantic checks.
- [Hybrid trainer](../eru/neural/cbit_flan_t5_rl.py) combines the sampled
  policy objective and supervised replay loss.
- [English-to-CBIT training guide](ENGLISH_TO_CBIT_TRAINING.md) documents
  datasets, experiments, evaluation, and training workflows.

These implementations enforce only part of the rulebook. For a new mapping
or a new construction, review both the actual English/target pair and the
current code path that is supposed to support it.
