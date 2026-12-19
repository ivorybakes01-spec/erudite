# CBIT Model Rulebook — How CBITs Work

**Purpose.** This rulebook is a human-readable specification of the CBit representation: what a CBit is, the exact rules for building one, and worked examples across many constructions. It is written so that a future English-to-CBit translator has a fixed, reviewable target.

**It is not a translator.** Do not build a translator from this document alone; this document only defines the target structure. It says nothing about how to parse English, choose labels from text, or rank candidate outputs.

**Structure vs. truth.** A CBit records *what a claim says*, not whether the claim is true, whether a name refers to a real thing, or whether the claim should be stored as knowledge. Recording a CBit is never, by itself, an assertion of fact.

---

## 1. What a CBit is

A CBit is one structured claim with a fixed inside and optional outside metadata.

### Inside the tuple (required core + optional components)

| # | Component | Required? | Meaning | Example |
|---|-----------|-----------|---------|---------|
| 1 | Subject | Yes | The participant the claim is about (the agent or topic) | `ALICE` |
| 2 | Predicate | Yes | The action or relation being asserted | `READ` |
| 3 | Object | Yes | The other participant, property value, or relation target | `BOOK` |
| 4 | Fourth component | No | One predicate-dependent value (recipient, source, result color, etc.) | `FOURTH=RECIPIENT:OREN` |
| 5 | Modifier | No | One supported tense/aspect/polarity label | `MODIFIER=PAST` |
| 6 | Frequency | No | One qualitative "how often" label | `FREQUENCY=SOMETIMES` |
| 7 | Prevalence | No | One qualitative "how many of the group" label | `PREVALENCE=MOSTLY` |

The first three positions form the subject–predicate–object core. Every valid CBit has exactly one subject, exactly one predicate, and exactly one object.

### Outside the tuple (metadata, not CBit components)

- **Polarity:** `POSITIVE` or `NEGATIVE` (whether the claim is stated positively or negatively).
- **Scope:** `INDIVIDUAL` (about one specific thing) or `KIND` (about a kind/category).
- **Quantification:** `NONE` or `GENERIC` (whether the claim generalizes).
- **Context:** an exact scope label supplied by the caller, e.g. `story-17`, `lab-run-3`, `LEXICAL`.
- **Evidence:** a source and a stance (`SUPPORTS` or `CHALLENGES`) plus a confidence value recorded by the caller.
- **Act:** the utterance-level communicative type (`ASSERTION`, `QUESTION`, `CORRECTION`, `EXPLANATION`) — sentence level, not part of the tuple.
- **Frame/connections:** sentence-level grouping and links between multiple CBits — sentence level, not part of the tuple.

---

## 2. Fixed ordering and component limits

Components always appear in this order, and absent components are omitted — never padded:

```
(SUBJECT PREDICATE OBJECT [FOURTH=ROLE:VALUE] [MODIFIER=VALUE] [FREQUENCY=VALUE] [PREVALENCE=VALUE])
```

Hard limits:
- Exactly one `SUBJECT`, exactly one `PREDICATE`, exactly one `OBJECT`.
- At most **one** predicate-dependent fourth component.
- At most one `MODIFIER`, at most one `FREQUENCY`, at most one `PREVALENCE`.
- No role may repeat within a CBit.
- Maximum **7 total components** (subject, predicate, object, fourth, modifier, frequency, prevalence).
- The `PREDICATE` label is a tuple component, never an argument role inside the fourth position.

### The five sizes

| Size | Components | Example |
|------|-----------|---------|
| TRIPLE | subject, predicate, object | `(ALICE READ BOOK)` |
| QUAD | subject, predicate, object, + exactly one optional component | `(ALICE READ BOOK MODIFIER=PAST)` or `(TARIN BORROW KEY FOURTH=SOURCE:IVO)` |
| PENTA | subject, predicate, object, + exactly two optional components (any mix of fourth, modifier, frequency, prevalence) | `(SANA PAINT MURAL FOURTH=RESULT_COLOR:EMERALD MODIFIER=PAST)` |
| HEXA | subject, predicate, object, + exactly three optional components (any mix of fourth, modifier, frequency, prevalence) | `(BIRD FLY SOUTH MODIFIER=PAST FREQUENCY=SOMETIMES PREVALENCE=MOSTLY)` |
| HEPTA | subject, predicate, object, + all four optional components (fourth, modifier, frequency, prevalence) | `(BIRD FLY SOUTH FOURTH=SEASON:WINTER MODIFIER=PAST FREQUENCY=SOMETIMES PREVALENCE=MOSTLY)` |

A QUAD's single optional component may be a fourth component, a modifier, a frequency, or a prevalence — but only one of them. Do not pad a shorter tuple with empty placeholders just to make every tuple the same length.

## 3. Component rules in detail

### 3.1 Subject (required, exactly one)

The subject is the participant assigned to the predicate's subject role. In a straightforward active clause it is usually the grammatical subject; in a passive clause the expressed `by`-agent becomes the subject.

- Do not fill the subject with a likely actor the sentence does not express.
- Do not leave the subject blank. Every CBit must have a subject.

```
English:  Avery reads a book.
CBIT:     (AVERY READ BOOK)

English:  The horse was fed by Frankie.
CBIT:     (FRANKIE FEED HORSE MODIFIER=PAST)      # Frankie (the by-agent) is the subject
```

### 3.2 Predicate (required, exactly one)

The predicate is the action or relation label. Normalize inflection to a supported lemma or documented relation name; do not copy surface inflection mechanically.

| English form | Predicate |
|---|---|
| `drinking`, `drank` | `DRINK` |
| `fed` | `FEED` |
| `is in` | `AT` |
| `painted` | `PAINT` |
| `is a` | `IS_A` |

- Choose a predicate only when the mapping is supported by the corpus or an explicitly reviewed rule.
- If more than one predicate reading is plausible, keep the candidate unresolved for review. Do not repair ambiguity by inventing a likely label.
- Names and unfamiliar words can be copied as labels without claiming the translator knows what they refer to.

### 3.3 Object (required, exactly one)

The object is the participant, property value, or relation target selected by the predicate.

```
English:  Avery reads a book.
CBIT:     (AVERY READ BOOK)
```

For a supported intransitive event (no object expressed), use the structural marker `NOTAPPLICABLEPARTCBIT` as the required third component:

```
English:  The fox ran.
CBIT:     (FOX RUN NOTAPPLICABLEPARTCBIT MODIFIER=PAST)
```

- `NOTAPPLICABLEPARTCBIT` is structural only. It is not a participant, entity, or word asserted to occur in the sentence.
- Do not invent an object for an intransitive clause.
- Do not use `NOTAPPLICABLEPARTCBIT` anywhere except the required no-object marker position.

### 3.4 Fourth component (optional, at most one)

The fourth component holds at most one predicate-dependent value. Include a role when it is known; a bare value is ambiguous.

| Meaning in the clause | Fourth component |
|---|---|
| recipient of a transfer | `FOURTH=RECIPIENT:NAME` |
| source of an item or transfer | `FOURTH=SOURCE:NAME` |
| predicate-specific location (supported examples only) | `FOURTH=LOCATION:PLACE` |
| result color or outcome of a making event | `FOURTH=RESULT_COLOR:COLOR` |
| season or predicate-specific time | `FOURTH=SEASON:WINTER` |

```
English:  Tarin borrowed a copper key from Ivo.
CBIT:     (TARIN BORROW KEY FOURTH=SOURCE:IVO)

English:  Noor gave Arin the folded map.
CBIT:     (NOOR GIVE MAP FOURTH=RECIPIENT:ARIN MODIFIER=PAST)

English:  Sana painted the mural emerald.
CBIT:     (SANA PAINT MURAL FOURTH=RESULT_COLOR:EMERALD MODIFIER=PAST)
```

- Do not put multiple independent values into the fourth component.
- Do not move an ordinary modifier, a property, or a second proposition into the fourth component.
- If the predicate defines a fourth-component role (`PAINT` → `RESULT_COLOR`, `BORROW` → `SOURCE`), use it. If no role is known, store the value under `PREDICATE_DEPENDENT` and mark it ambiguous — never guess an entity interpretation.
- A fourth component and a modifier can coexist (5 components = PENTA). A fourth component alone makes 4 components = QUAD — but so do a modifier alone, a frequency alone, or a prevalence alone. Size is determined by total component count, not by which optional slots are filled.

### 3.5 Modifier (optional, at most one)

The modifier position carries exactly one supported event label:

| Source cue | Modifier |
|---|---|
| explicitly past event (`read`, `yesterday`) | `PAST` |
| `will` / supported future reading | `FUTURE` |
| progressive (`is drinking`, `was being lifted`) | `PROGRESSIVE` |
| explicit negation (reviewed convention) | `NEGATED` |

```
English:  Omar is carrying a brass bowl now.
CBIT:     (OMAR CARRY BOWL MODIFIER=PROGRESSIVE)
```

- Use the event predicate itself for the action (`CARRY`); use the modifier only for tense/aspect/polarity.
- Do not represent tense alone as a second `TIME` frame inside the tuple. (An explicit time adjunct such as `yesterday` may be a separate `TIME` frame linked to the event — see section 6.8.)
- Do not combine incompatible or unreviewed tense, aspect, and polarity labels. The current format supports only one modifier value.
- Negation: `MODIFIER=NEGATED` marks reviewed negation at the tuple level. The broader model also has a `NEGATIVE` polarity field (section 4). Do not assume one convention encodes every interaction of negation with tense, scope, or quantifiers.

### 3.6 Frequency (optional, at most one)

Qualitative "how often" label for the event in the relevant context:

```
SOMETIMES, OCCASIONALLY, RARELY, OFTEN, FREQUENTLY, USUALLY, ALWAYS, NEVER
```

```
English:  Dogs sometimes bark at night.
CBIT:     (DOG BARK NOTAPPLICABLEPARTCBIT MODIFIER=PAST FREQUENCY=SOMETIMES)
```

- These are qualitative categories, not calibrated percentages or exact counts.
- `ALWAYS` is not silently converted to universal quantification.
- Frequency labels are not ordered and are not entailed by inference rules.
- Use context to make the relevant time span clear. If the reference class is unknown, the label records the wording but supplies no missing denominator.

### 3.7 Prevalence (optional, at most one)

Qualitative majority/predominant-share label within a relevant comparison group:

```
MOSTLY, MAINLY, PREDOMINANTLY
```

```
English:  Mostly birds fly.
CBIT:     (BIRD CAN_FLY FLY PREVALENCE=MOSTLY)
```

- Prevalence is not a confidence score, not a calibrated probability, and not evidence confidence.
- It does not imply frequency, and frequency does not imply prevalence.
- Make the comparison group clear in context when it matters.

### 3.8 Label spelling and normalization

- Labels are normalized as uppercase symbols: they start with a letter and contain only letters, digits, and underscores.
- Write multiword concepts with underscores: `ICE_CREAM`, `BOOK_SPECIFIC`, `RESULT_COLOR`.
- Do not put an unnormalized multiword phrase containing spaces inside one tuple component.
- Keep the expressed lexical content while normalizing its form. Do not silently replace an unusual source word with a more familiar guess.
- Predicate labels are lemmas where a mapping is supported; participant labels preserve the expressed surface value (normalized in form, not in meaning).

## 4. Metadata that travels with a CBit

### 4.1 Polarity

`POSITIVE` or `NEGATIVE`. It records whether the claim is stated positively or negatively.

- Negative statements are represented as negative polarity on the same proposition frame. Do not invent a fake predicate such as `CANNOT`.
- `NEGATIVE` polarity does not create the matching positive fact.
- At the tuple level, negation can also be marked with `MODIFIER=NEGATED` (a reviewed convention — see section 3.5). The `NOT (...)` notation shown below is from the older interactive shell, not from the CBit tuple format itself.

```
Positive:   (DOG CAN FLY)              polarity = POSITIVE
Negative:   NOT (DOG CAN FLY)          polarity = NEGATIVE   # older shell notation
```

### 4.2 Scope

`INDIVIDUAL` (about one specific thing) or `KIND` (about a kind or category).

```
Individual:  (ROVER IS_A DOG)          scope = INDIVIDUAL
Kind:        (DOG IS_A ANIMAL)         scope = KIND
```

### 4.3 Quantification

`NONE` or `GENERIC`. Whether the claim generalizes over the kind.

```
Generic:     Every dog is an animal.   quantification = GENERIC, scope = KIND
```

### 4.4 Context

An exact scope label supplied by the caller: `story-17`, `lab-run-3`, `LEXICAL`, `user-report:2026-12-05`.

- Context is workspace metadata, not a CBit tuple component.
- Claims in different contexts are not automatically treated as the same situation.
- Do not mix contexts: an unqualified query matches only propositions with no context; a qualified query stays within its exact context.
- Do not pool evidence across contexts.

```
assertcbit context=story-17 (EVENT_A BEFORE EVENT_B)
askcbit      context=story-17 (EVENT_A BEFORE EVENT_C)
```

### 4.5 Typed data (optional, attached to the proposition)

When a value is structured rather than an English label, attach `DATA=TYPE:value` to the proposition. This is metadata on the CBit's evidence record, not an extra tuple component, and it does not change the three relation slots.

| Type | Holds | Example |
|---|---|---|
| `NUMBER` | a finite decimal | `DATA=NUMBER:42` |
| `EQUATION` | an arithmetic expression with one equality | `DATA=EQUATION:"2 * 2 = 4"` |
| `POINT` | two or three coordinates in a named frame and unit | `DATA=POINT:{"frame":"MAP","coordinates":[3,4],"unit":"M"}` |
| `MATRIX` / other uppercase types | canonical JSON for extensible data | `DATA=MATRIX:{"rows":[[1,2],[3,4]]}` |

```
(EQUATION_1 HAS_VALUE FORMULA DATA=NUMBER:42)
(ROVER AT POSITION DATA=POINT:{"frame":"MAP","coordinates":[3,4],"unit":"M"})
```

- Typed data is attached to the proposition, included in snapshots, and shown with a typed interpretation.
- It does not make the claim independently verified, and it does not alter CBit grammar.

### 4.6 Evidence

A CBit can carry supporting or challenging evidence from a named source. Evidence has a stance (`SUPPORTS` or `CHALLENGES`), a confidence value from `0` to `1`, and an origin (`OBSERVATION`, `TESTIMONY`, `DOCUMENT`, `TOOL_OUTPUT`, `HUMAN_REVIEW`, or `UNSPECIFIED`).

- Confidence is caller-supplied metadata, not a system probability that a claim is true.
- Supporting evidence and challenging evidence can coexist. When both exist, the assessment is `CONFLICTING`; the system does not choose a side.
- Adding challenging evidence does not erase support and does not turn a claim into a negative fact.

## 5. Acts, frames, and connections (sentence-level wrapper)

A single sentence can express more than one proposition. The sentence-level wrapper groups numbered CBIt frames, assigns one act to the whole utterance, and records typed connections between frames. None of these wrapper pieces are components inside a CBit tuple.

### 5.1 Act

The act classifies the utterance's communicative type. It is not the event predicate and not a CBit component.

Recognized acts: `ASSERTION`, `QUESTION`, `CORRECTION`, `EXPLANATION`.

```
English: Did Imani give the scarf to Oren?
ACT:     QUESTION
```

A question remains a question even when it concerns the same proposition that could be stated as an assertion.

### 5.2 Frames

```
FRAMES:
FRAME 1
(ALICE READ BOOK)

FRAME 2
(MARY LEAVE NOTAPPLICABLEPARTCBIT MODIFIER=PAST)
```

- There is exactly one act per utterance.
- A frame is numbered from `FRAME 1`, and frame numbers continue consecutively.
- Each frame contains exactly one complete parenthesized CBit.
- Connections follow the frames and refer to frame numbers in this same sentence-level output.
- An output with no connections still has an empty `CONNECTIONS:` section.
- Frame numbers are temporary sentence-local positions, not persistent CBit IDs.
- The current architecture supports at most **four frames per sentence**. Do not emit more frames than the target contract supports.

### 5.3 Connections

A connection is a typed link between frames in the same output:

```
CONNECTIONS:
FROM=FRAME 2
ROLE=PROPERTY_OF
TO=FRAME 1.OBJECT
```

- `FROM` is the frame that bears the link role.
- `TO` is either another whole frame (`FRAME 1`) or a supported endpoint of a frame (`FRAME 1.SUBJECT`, `FRAME 1.OBJECT`, `FRAME 1.FOURTH`).
- Endpoints are not persistent IDs; they describe which participant a frame is about.
- Every link has exactly one `FROM`, one `ROLE`, and one `TO`.
- A frame cannot link to itself. Do not duplicate the same link.
- Do not infer a link just because two frames mention the same label.

Link roles and their conventions:

| Link role | Meaning |
|---|---|
| `CONTENT` | A speaking/thinking/knowing frame relates to the proposition it reports or embeds. |
| `RELATIVE` | A relative-clause frame describes a particular argument of another frame. |
| `COORDINATION` | Connects coordinated propositions; preserve clause order and the reviewed direction convention. |
| `CAUSE` | Reserved for an explicitly expressed causal relation; use only with reviewed examples. |
| `CONDITION` | Links a conditional operator frame to its antecedent frame. |
| `RESULT` | Links a conditional operator frame to its consequence frame. |
| `TIME` | A `TIME` frame links to the event or proposition it temporally locates. |
| `PROPERTY_OF` | A property frame links to the participant argument it describes. |
| `RELATION_OF` | An additional relation frame links to the participant it elaborates. |

The sentence-level `CAUSE` link is distinct from a direct-CBit predicate such as `CAUSES`. `CAUSES` may be asserted explicitly as a CBIt predicate and inspected directly; those commands show only directly supported links and do not infer transitivity or causation from temporal order.

## 6. Worked examples across many constructions

These examples show the intended distinctions. They are rulebook cases; a new training pair still needs review and provenance.

### 6.1 Simple transitive event

```
English: Avery reads a book.

ACT:     ASSERTION

FRAMES:
FRAME 1
(AVERY READ BOOK)

CONNECTIONS:
```

No fourth component or modifier is added when none is encoded.

### 6.2 Passive voice

```
English: The horse was fed by Frankie.

ACT:     ASSERTION

FRAMES:
FRAME 1
(FRANKIE FEED HORSE MODIFIER=PAST)

CONNECTIONS:
```

The expressed `by`-agent (`Frankie`) is the subject; the passive subject (`the horse`) is the object. Semantic roles are preserved instead of blindly using grammatical position.

### 6.3 Intransitive event

```
English: The fox ran.

ACT:     ASSERTION

FRAMES:
FRAME 1
(FOX RUN NOTAPPLICABLEPARTCBIT MODIFIER=PAST)

CONNECTIONS:
```

`NOTAPPLICABLEPARTCBIT` marks "no object." It is not a real participant.

### 6.4 Predicate-dependent fourth component (recipient)

```
English: Noor gave Arin the folded map.

ACT:     ASSERTION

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

`ARIN` is a recipient of the `GIVE` event (fourth component). `FOLDED` is an attribute of `MAP` (a separate property frame). They belong in different places.

### 6.5 Predicate-dependent fourth component (source)

```
English: Tarin borrowed a copper key from Ivo.

ACT:     ASSERTION

FRAMES:
FRAME 1
(TARIN BORROW KEY FOURTH=SOURCE:IVO MODIFIER=PAST)

CONNECTIONS:
```

### 6.6 Predicate-dependent fourth component (result color)

```
English: Sana painted the mural emerald.

ACT:     ASSERTION

FRAMES:
FRAME 1
(SANA PAINT MURAL FOURTH=RESULT_COLOR:EMERALD MODIFIER=PAST)

CONNECTIONS:
```

`EMERALD` is a result role of `PAINT`, not a separate descriptive property of the mural. Contrast with section 6.7.

### 6.7 Attribute as a separate property frame

```
English: Sana painted the small mural.

ACT:     ASSERTION

FRAMES:
FRAME 1
(SANA PAINT MURAL MODIFIER=PAST)

FRAME 2
(MURAL SIZE SMALL)

CONNECTIONS:
FROM=FRAME 2
ROLE=PROPERTY_OF
TO=FRAME 1.OBJECT
```

An attribute of a participant is a separate frame attached with `PROPERTY_OF`. An outcome selected by the predicate's result role belongs in the fourth component (section 6.6).

### 6.8 Explicit time adjunct plus tense

```
English: Imani gave the scarf yesterday.

ACT:     ASSERTION

FRAMES:
FRAME 1
(IMANI GIVE SCARF MODIFIER=PAST)

FRAME 2
(IMANI TIME YESTERDAY)

CONNECTIONS:
FROM=FRAME 2
ROLE=TIME
TO=FRAME 1
```

The tense/aspect modifier (`PAST`) stays on the event CBit. The separately expressed adjunct (`YESTERDAY`) is its own `TIME` frame linked to the event. Do not add a time frame when the only temporal information is already expressed by the verb's modifier.

```
English: The ferry will arrive before noon.

ACT:     ASSERTION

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

`FUTURE` records tense; `BEFORE_NOON` preserves the separately expressed adjunct.

### 6.9 Frequency and prevalence together with tense

```
English: Birds sometimes fly south in winter.

ACT:     ASSERTION

FRAMES:
FRAME 1
(BIRD FLY SOUTH FOURTH=SEASON:WINTER MODIFIER=PAST FREQUENCY=SOMETIMES PREVALENCE=MOSTLY)

CONNECTIONS:
```

This tuple has seven components (subject, predicate, object, fourth, modifier, frequency, prevalence) — a HEPTA. All four optional components can coexist, in the fixed order: fourth, modifier, frequency, prevalence.

### 6.9b Frequency plus prevalence without a fourth component (HEXA example)

```
English: Birds sometimes fly in winter.

ACT:     ASSERTION

FRAMES:
FRAME 1
(BIRD FLY SOUTH MODIFIER=PAST FREQUENCY=SOMETIMES PREVALENCE=MOSTLY)

CONNECTIONS:
```

This tuple has six components (subject, predicate, object, modifier, frequency, prevalence) — a HEXA. Note that adding a fourth component would push it to seven (HEPTA); omitting the modifier would make it five (PENTA). Sizes are determined by total component count, not by which optional slots are filled.

### 6.10 Counts and plural participants

Keep the participant as its normalized singular head and use an `AMOUNTNUM` property frame for the count.

```
English: Nia found two red shells.

ACT:     ASSERTION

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

- Do not infer a numeric amount beyond "more than one" from an uncounted plural (`MULTIPLE`).
- Normalizing plural morphology to a singular head or `MULTIPLE` must be supported and aligned with the source; it is not ordinary word copying.

### 6.11 Noun phrase that contains another relation

If the noun phrase expresses a relation of its own and that relation is supported and reviewed, represent it as a separate CBit rather than fusing it into the main participant.

```
English: Oren drew a map of the ravine.

ACT:     ASSERTION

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

Use `DEPICTS` only because that reading is explicitly represented. Do not translate every English "of" phrase as `DEPICTS`; identify the expressed relation and use it only when the mapping is supported.

### 6.12 Content clause (reported proposition)

```
English: Luca told Mira that Ren slept.

ACT:     ASSERTION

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

The reported proposition is a second frame connected with `CONTENT`. Recording the content frame creates the nested proposition's structure if needed, but does not assert the nested proposition as true. Support it separately.

### 6.13 Relative clause

A relative clause describes a particular noun argument. Link its frame to that argument, using the participant endpoint.

```
English: Mara saw the bird that chased the fish.

ACT:     ASSERTION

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

`FRAME 1.OBJECT` says the relative clause is about the bird argument of `SEE`. Attaching to `FRAME 1.SUBJECT` would change which participant the clause describes.

### 6.14 Conditional

A conditional uses an operator frame with both a `CONDITION` and a `RESULT` link. Both are required.

```
English: If the ferry arrives, Niko will open the gate.

ACT:     ASSERTION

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

A partial conditional (missing `CONDITION` or `RESULT`) is not a complete representation under this convention.

### 6.15 Coordination

When coordinated clauses express multiple propositions, keep the clauses in source order and use separate frames. `COORDINATION` is an available link type, but its exact interpretation and direction must match the reviewed dataset convention. Do not create a coordination link simply because two frames occur in one sentence.

### 6.16 Question with open slots

Replace one or more components with `?` to ask for a missing slot.

```
English: What is a dog?

ACT:     QUESTION

FRAMES:
FRAME 1
(DOG IS_A ?)
```

```
English: Who gave the scarf to Oren?

ACT:     QUESTION

FRAMES:
FRAME 1
(? GIVE SCARF FOURTH=RECIPIENT:OREN MODIFIER=PAST)
```

The same query can leave more than one slot open, including all three:

```
(? IS_A ?)
(? ? ?)
```

`UNKNOWN` means no match is recorded in that context; it does not mean false.

### 6.17 Negation

```
English: A dog cannot fly.

ACT:     ASSERTION

FRAMES:
FRAME 1
(DOG CAN FLY MODIFIER=NEGATED)
```

- Represent negation with `MODIFIER=NEGATED` at the tuple level (reviewed convention), or `NEGATIVE` polarity at the proposition level.
- Do not create a fake predicate such as `CANNOT`, and do not create the positive fact `DOG CAN FLY`.
- `NEGATED`/negative polarity does not assume every interaction of negation with tense, scope, or quantifiers.

### 6.18 Unknown or unfamiliar words and predicates

Names and unfamiliar words can be copied as labels without claiming the translator knows what they refer to.

```
English: A glorp is a naru.

ACT:     ASSERTION

FRAMES:
FRAME 1
(GLORP IS_A NARU)
```

- Preserve the expressed surface value, normalize its spelling/form as required by the output format, and leave semantic resolution to a separate process.
- Do not replace `NARU` with a more familiar word because the translator expects something else.
- If a predicate is unknown and unsupported, store the structure and mark it unresolved for review rather than guessing a likely predicate.

### 6.19 Nested proposition (belief/report)

```
English: Alice believes that Mars has life.

ACT:     ASSERTION

FRAMES:
FRAME 1
(ALICE BELIEVES <prop-id-1>)

FRAME 2
(MARS HAS LIFE)

CONNECTIONS:
FROM=FRAME 1
ROLE=CONTENT
TO=FRAME 2
```

- `<prop-id-1>` stands for a system-generated proposition ID (the framework uses canonical proposition IDs, not labels like `PROP_1`). A proposition used as an argument preserves its exact proposition ID as a reference.
- Creating or embedding an inner proposition does not add evidence to it. Its assessment stays `UNKNOWN` unless evidence or a derivation is explicitly attached to that exact proposition.
- Embedding a proposition under `BELIEVES`, `CLAIMS`, `SUPPORTS`, or another predicate is not itself evidence for, or an assertion of, the embedded proposition.

## 7. Recording and querying CBits: observe vs. assert vs. ask

The same CBit structure can enter the workspace in different ways. The operation chosen changes what the claim means, not the tuple's shape.

| Operation | What it does | Truth status |
|---|---|---|
| `observecbit` | Stores the tuple's structure without evidence. Reports what is recognized and what remains unresolved. | Structure only; never asserted as true |
| `assertcbit` | Records the tuple as the speaker's explicitly supplied supporting evidence, attributed to a source. | Provenance, not independent verification |
| `askcbit` | Checks for an exact tuple in the workspace and shows its assessment and evidence. | Read-only query; no match = `UNKNOWN` |

```
observecbit (ALICE GLORP BOOK)
assertcbit (ALICE READ BOOK)
askcbit (ALICE READ BOOK)
assertcbit context=story-17 (IMANI GIVE SCARF FOURTH=RECIPIENT:OREN MODIFIER=PAST)
```

- `observecbit` is how a translator candidate or observation first enters as structure.
- `assertcbit` attaches the caller's evidence; the source and confidence stay on the record.
- `askcbit` with no match returns `UNKNOWN`, never a negative answer.
- Optional `context=...` is workspace metadata, not a tuple component. Quote contexts that contain spaces.

### 7.1 Assessment outcomes

| Assessment | Meaning |
|---|---|
| `SUPPORTED` | Direct or sufficient proof exists for the claim. |
| `UNKNOWN` | No support and no challenge recorded. Not false. |
| `CONFLICTING` | Both support and challenge exist; the system does not pick a side. |
| Contradicted / explicit negative | Explicit negative evidence (`NEGATIVE` polarity) exists for the frame. |

- `Unknown` does not mean `false`. Use an explicit negative assertion when the intended meaning is "not true."
- A missing match is not treated as proof of the opposite.

## 8. Inference rules

CBits do not infer by default. Every rule that produces new claims must be explicitly registered.

### 8.1 No automatic transitivity

No predicate is treated as transitive just because two matching CBits exist. For example, from `DOG IS_A ANIMAL` and `ANIMAL IS_A MAMMAL`, nothing follows unless the `IS_A` category rule is explicitly registered.

```
RULE TRANSITIVE IS_A        # registers transitivity for IS_A only
```

Only use a transitivity rule when the relation really is transitive. CBits in different contexts do not combine.

### 8.2 Triple rules match only TRIPLEs

The bounded triple rule engine deliberately matches only TRIPLEs. A QUAD or PENTA is not silently split into triple premises, and frequency qualifiers are not dropped by rule matching.

```
(DOG BARK NOTAPPLICABLEPARTCBIT FREQUENCY=SOMETIMES)   # not matched by (? DOG ?) triple rules
(TARIN BORROW KEY FOURTH=SOURCE:IVO MODIFIER=PAST)     # not fragmented into triple premises
```

Use explicit CBit query methods (`query_cbit`, `lookup_cbits`, role-specific `InformationNeed` fields) to retrieve QUADs and PENTAs.

### 8.3 Explicit conditional rules

Register an explicit one-condition explanation/inference schema:

```
RULE rain-flood (?RAIN HAS_PROPERTY HEAVY) => (?RAIN CAUSES FLOOD)
```

- A registered rule is an inference schema, not proof that the schema is true in the world.
- Rules run under bounds (fixed-point passes, round limit, inference budget). A non-converged, budget-limited run is not a complete closure.
- Each derivation records its premise IDs as provenance. Applying the same rule with the same premises does not duplicate the derivation.

### 8.4 Abduction and induction are candidates only

- `ABDUCE` requires a directly supported exact target and registered rules. Its output is a candidate explanation with missing conditions marked; it never asserts those conditions.
- `INDUCE` proposes recurring structures from supported examples (at least two directly supported examples, same predicate/context, all but one argument role matching). Its patterns are candidates, not installed rules, not universal claims, and not confidence estimates.
- Different contexts are never pooled by induction.

### 8.5 Event-ordering (`BEFORE`)

Event ordering is explicit and opt-in:

```
assertcbit context=story-17 (EVENT_B BEFORE EVENT_C)
infercbit before            # applies positive BEFORE transitivity in one context
askcbit  context=story-17 (EVENT_A BEFORE EVENT_C)
```

- `infercbit before` chains only positive, individually supported `BEFORE` CBits in the same context.
- It does not infer event order from tense or `TIME`-frame labels.
- `BEFORE` never implies `CAUSES`. No causal rule is installed by this command.

### 8.6 Planning is proposal-only

Action schemas are explicitly registered (positive preconditions, hypothetical add effects, optional `DELETE` list, optional non-negative `COST`). `PLAN` searches boundedly from directly supported facts and returns a proposal. No action runs, no effect is stored, and delete effects do not assert negative facts.

## 9. What CBits intentionally do not represent

The CBit tuple is narrower than the full semantic model. Unless a task-specific output contract has been explicitly extended and reviewed, do not assume the format fully represents:

- arbitrary quantifier scope (`every`, `some`, `no`, and their interactions);
- modality, belief, uncertainty, or evidential status beyond polarity/scope/quantification/context;
- all combinations of negation, tense, and aspect;
- complex coordination, causal scope, or discourse relations;
- arbitrary spatial and temporal relations;
- anaphora or cross-sentence identity (pronouns such as "he", "she", "it", "they" across sentences);
- persistent CBit identifiers (frame numbers are temporary sentence-local positions);
- truth, confidence-as-probability, endorsement, or contradiction status.

An unresolved or unsupported construction should remain a review candidate or be handled by an explicit abstention path. It should not be forced into the nearest-looking supported tuple.

The direct workspace also records qualitative frequency and prevalence labels, but it does not define numeric cutoffs, supply an unstated reference class, or infer between those labels.

## 10. Review checklist for translator targets

Use this checklist for hand-authored examples, generated candidates, and model predictions. Structural validity is necessary, not sufficient — a syntactically valid translation can still assign the wrong predicate, participant, modifier, or connection.

### Meaning
- Does every output component correspond to something expressed by the sentence or an explicitly documented normalization?
- Are subject and object roles correct for active and passive voice?
- Is the predicate mapping supported by a corpus entry or an explicitly reviewed rule?
- Is any fourth component predicate-dependent, role-labelled where possible, and limited to one value?
- Is any modifier supported and kept distinct from an explicit time adjunct?
- Are attributes, counts, and embedded relations represented only under a reviewed convention?
- Are the act (`ASSERTION`/`QUESTION`/etc.), polarity, scope, quantification, and context classified correctly?
- Did the translation avoid adding facts, resolving names speculatively, or replacing unusual source words with familiar guesses?

### Structure
- Is each CBit in parentheses?
- Does each tuple have three to seven components in the documented order?
- Are absent components omitted rather than padded with placeholders?
- Is `NOTAPPLICABLEPARTCBIT` used only as the required no-object marker, never as an invented entity?
- Is at most one fourth component present, with at most one each of modifier, frequency, prevalence?
- Are frame numbers consecutive and within the supported limit (at most four frames per sentence)?
- Does each link have exactly one `FROM`, `ROLE`, and `TO`, referring to existing frames and the intended endpoint?
- Does each conditional frame have both `CONDITION` and `RESULT`?
- Are there no self-links or duplicate links?
- Is the tuple spelling uppercase with letters, digits, and underscores only (multiword as `ICE_CREAM`)?

### Data and provenance
- Are the English sentence and target reviewed together?
- Are paraphrases and close variants grouped in the same data split?
- Are predicate-contrast examples kept together when needed to prevent leakage?
- Is a held-out evaluation example kept out of supervised and reward training?
- Is pending review kept pending rather than treated as a valid training target?

## 11. Glossary

| Term | Meaning |
|---|---|
| CBit | A validated three-to-seven-component view of one proposition. |
| Component | Subject, predicate, object, optional predicate-dependent value, modifier, frequency, or prevalence. |
| Frame | A sentence-local numbered position containing one CBit. |
| Act | The utterance-level communicative type, such as `ASSERTION` or `QUESTION`. |
| Connection | A typed sentence-level link between frames, optionally targeting a frame argument. |
| Endpoint | A frame argument referenced by a connection, such as `.OBJECT`. |
| Fourth component | The one optional predicate-dependent value after the object. |
| Modifier | The one optional supported tense/aspect/polarity label after the fourth component. |
| Frequency | A qualitative `FREQUENCY` value such as `SOMETIMES` or `OFTEN`. |
| Prevalence | A qualitative `PREVALENCE` value such as `MOSTLY` for a relevant group. |
| PREDICATE_DEPENDENT | The role used when a fourth component's predicate-specific role is unknown; marked ambiguous. |
| NOTAPPLICABLEPARTCBIT | Structural marker for "no object" in an intransitive event; not a participant. |
| Context | An exact scope label; claims in different contexts do not combine. |
| Review candidate | A proposed translation or interpretation awaiting human validation; not an asserted fact. |
| Observation | A CBit whose structure is recorded without being asserted as true. |
| Assertion | A CBit recorded with the caller's supporting evidence and source. |

