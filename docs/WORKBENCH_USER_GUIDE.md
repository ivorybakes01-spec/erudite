# Erudite Local Workbench: Complete User Guide

This guide covers the local browser workbench served by `eru.dev.ui`: how to
launch it, use every page section, enter and inspect knowledge, use all 92
typed reasoning operations, and preserve or reset the workspace.

The workbench is a graphical client for Erudite's `DeveloperInterface`. It is not
a general-purpose chatbot, it does not use an LLM, and it does not train or run
the neural English-to-Eru translator.

## 1. Start, open, and stop the website

Run commands from the repository root. Start the server with the project
virtual environment:

```bash
.venv/bin/python -m eru.dev.ui
```

Open <http://127.0.0.1:8765> in a browser. Keep the terminal process running
while using the site. Press **Ctrl+C** in that terminal to stop it.

Optional server arguments:

```bash
.venv/bin/python -m eru.dev.ui --port 9000
.venv/bin/python -m eru.dev.ui --workspace data/my_workspace.json
.venv/bin/python -m eru.dev.ui --host localhost --port 9000 \
  --workspace data/my_workspace.json
```

- `--host` must be a loopback address (`127.0.0.1`, `localhost`, or `::1`).
  The workbench refuses non-loopback hosts.
- `--port` selects the local HTTP port; the default is `8765`.
- `--workspace` selects the autosave JSON file. Its default is
  `data/eru_workbench_workspace.json`, relative to the directory from which
  the command was run. Use the same path on the next launch to reopen the
  same workspace.
- The default workspace file is ignored by Git. It is local working data,
  not a project fixture.

This is a local development server, not a hosted or multi-user service. It has
no sign-in or access control; do not expose it through a public interface,
port-forward, or non-loopback proxy. Requests are handled on this computer.
Do not put secrets or sensitive personal information in the workspace.

## 2. Navigate by task

The workbench has a fixed navigation bar beneath the header. Choose a section
instead of scrolling through every tool:

- **Home** — the overview and quick-start material.
- **Create CBit** — the guided statement builder and advanced structured fields.
- **Talk to Eru** — send CBits and ask questions.
- **Explore knowledge** — dictionary senses, contributed connections, and the
  native CBit database.
- **Reasoning tools** — examples, explicit rules, inference, hypotheses, and
  typed reasoning operations.
- **Knowledge & memory** — saved propositions, review candidates, results, and
  workspace backups.

Only the selected section's tools are shown; Home is an overview, not a page
that expands every tool underneath it. The navigation stays available while
you work, and the header's Simple view / More tools switch still controls the
amount of technical detail shown within a section.

## 3. Create a CBit without knowing CBit syntax

Open **Create CBit**. The main fields ask ordinary questions:

1. **Who or what is doing it?** — the subject or first participant.
2. **What are they doing, or what is happening?** — the action, relationship,
   or state (the predicate).
3. **Who or what is affected?** — the object or second participant.
4. **Where or in what situation?** — optional context.
5. **Other information** — an optional detail, such as where it happened,
   what was used, or another participant. Give the kind of detail and its value.
6. **When or how did it happen?** — an optional modifier.

For example, to describe Alice chasing a cat, enter ALICE, CHASE, and CAT.
The builder prepares the underlying CBit; you do not need to type parentheses
or know the tuple layout.

Use **Preview what Eru understood** before saving. Read the generated structure and
the validation message. If a field is unclear, do not force a guess: leave an
optional detail blank or revise the statement. The interface cannot infer
every predicate's intended role from a generic question, so check that the
predicate and any additional role express what you mean.

After reviewing, choose whether to observe the structure or assert it with a
named evidence source. Observing structure is not the same as claiming the
statement is true. An assertion records supporting evidence attributed to its
source; it is not independent verification.

## 4. Choose a comfortable view

The page opens in **Simple view**. This view keeps the common tasks visible:

- **Look up a word** searches Open English WordNet for possible meanings.
- **Explore everyday knowledge** searches ConceptNet for contributed
  connections about a word.
- **Talk to Erudite in CBIT** lets you send structured claims, ask questions
  with a missing slot, and see the system's relevant deductions.
- **Tell Erudite something** tries to save a short English sentence. The
  prototype understands only a limited set of sentence patterns.
- **See a worked example** runs an isolated demonstration; it does not change
  your saved workspace.
- **What Erudite has saved** shows claims added to the current workspace and
  their evidence sources.

Use the buttons at the top to switch to **More tools** when you want direct
CBit editing, inference rules, comparisons, hypotheses, snapshots, or the
typed API explorer. Your view choice is saved in this browser. The page uses a
single-column layout in Simple view and a wider two-column layout for the more
detailed controls.

At the top, dataset status tells you which local collections are ready and how
many entries they contain. WordNet is a dictionary of senses; ConceptNet is a
large set of contributed associations. Neither is silently copied into your
workspace by searching. Search results explain what source they came from;
individual results can be imported, and ConceptNet also offers an explicit
all-direct-connections action.

The **What just happened?** panel describes the most recent action. The
technical JSON is available in More tools. The output panel is a last-result
view, not a conversation history; copy or download results you need to keep
separately. Changes made to the editable workspace are autosaved when the
server was started with a workspace path.

Use **Help and examples** in the header to open this guide. A search that
doesn't find anything does not mean the opposite is true; it may simply be
absent from the selected dataset.

### Draft and validate a CBit

In **Create CBit**, use the guided statement builder. Fill in who or what is
involved, what happens, and the participant or thing it happens to. Add a context when
the proposition belongs to a particular story, experiment, project, or other
scope. Optional fields are separate: the fourth component is a
predicate-dependent semantic role, the modifier describes the proposition's
modification, and frequency and prevalence remain distinct qualifiers.

Select **Preview my statement** before storing. The workbench constructs the
tuple and sends it through the same strict CBit parser used by the runtime.
A successful result confirms syntax and reports whether that predicate has
appeared in this workspace and whether an exact matching CBit is already
present. Validation is read-only: it does not create concepts, propositions,
evidence, or saved facts. Invalid tuples return the parser's error.

A green-light syntax result is deliberately limited. It does **not** prove
that the predicate is meaningful, that a fourth role is appropriate for that
predicate, that the chosen concepts are the intended ones, or that the
proposition is true. A predicate not previously seen in the workspace is
reported as new to this workspace, not rejected and not endorsed. Check the
CBit rulebook and source material when semantic correctness matters.

After review, choose **Store CBit** to observe its structure without adding
supporting evidence, or select **Add as a supported assertion** and provide an
evidence source and confidence before storing. An assertion records that the
named source supports the claim; it is not independent verification. Keep
candidate research separate from approved knowledge and preserve source
provenance.

### Talk in CBIT

Enter a tuple such as `(DOG IS_A ANIMAL)` and select **Send CBIT**. A complete
CBIT is recorded as supporting evidence attributed to your report; it is not
independently verified. Erudite then runs the reasoning rules you explicitly
registered and shows any related deductions plus stored CBITs that share the
same subject or object.

Similarity can be recorded with or without a proposition explaining the
comparison:

```text
(DOG SIMILAR WOLF)
(DOG SIMILAR WOLF FOURTH=SHARED_PROPOSITION:(DOG HAS_PROPERTY FUR))
```

The fourth component is a reference to a structured proposition, not just
text. Recording the similarity claim creates the nested proposition's
structure if needed, but does **not** assert that nested proposition as true.
Support it separately, for example by sending `(DOG HAS_PROPERTY FUR)`. The
similarity claim itself is still only evidence attributed to whoever reported
it; it does not prove that the two concepts are generally similar or that the
referenced property applies to both. The nested proposition inherits the outer
claim's context.

To ask for a missing slot, replace one or more components with `?`:

```text
(DOG IS_A ?)
(? IS_A ANIMAL)
(DOG ? ANIMAL)
```

Erudite answers with matching CBITs and their current evidence assessments.
`UNKNOWN` means no match is recorded in that context; it does not mean false.

Use the typed `FREQUENCY` component for how often an event occurs, separately
from tense, and `PREVALENCE` for a majority/predominant share of a relevant
group:

```text
(DOG BARK NOTAPPLICABLEPARTCBIT MODIFIER=PAST FREQUENCY=SOMETIMES)
(BIRD CAN_FLY FLY PREVALENCE=MOSTLY)
```

Frequency values include `SOMETIMES`, `OCCASIONALLY`, `RARELY`, `OFTEN`,
`FREQUENTLY`, `USUALLY`, `ALWAYS`, and `NEVER`; prevalence values include
`MOSTLY`, `MAINLY`, and `PREDOMINANTLY`. The guided CBit builder
also has separate selectors for these. They are qualitative labels, not
confidence scores or exact percentages. The system keeps each qualified CBit
distinct and does not infer that it holds without the qualifier (or that one
frequency category entails another). `ALWAYS` is not automatically treated as
universal quantification. Make the time span or comparison group clear in the
context when it matters.

The same query can leave more than one slot open, including all three slots:

```text
(? IS_A ?)
(? ? ?)
```

Use the outer `QUESTION [...]` form when a question needs temporary assumptions
and a query in one message. `ASSUME FALSE` means a negative claim only inside
an isolated copy of the workspace; it does not challenge or retract saved
evidence. Put assumptions before exactly one `ASK`:

```text
QUESTION [ASSUME FALSE (DOG IS_A ANIMAL); ASK (DOG IS_A ANIMAL)]
QUESTION [ASSUME FALSE (DOG IS_A ANIMAL), ASK (DOG IS_A ?)]
QUESTION [ASK (DOG IS_A ?)]
```

The first example asks whether the exact proposition is true under the
temporary false assumption, so the answer is `FALSE`. The second returns the
matching negative CBIT under that assumption. Registered rules run only in the
isolated branch. No assumptions, deductions, or evidence from a `QUESTION`
command are saved. A question with no matching support remains `UNKNOWN`, not
false.

The **Talk to Erudite in CBIT** box also accepts a bounded set of direct English
questions, such as “What is a dog?”, “Where do fish live?”, “What do bees
produce?”, “How many legs does a spider have?”, “How are dogs and wolves
related?”, “Is every bird capable of flight?”, and “What happened before the
storm?”. Answers are selected from recorded CBITs and retain their evidence
assessments. Universal questions require an explicitly EVERY-scoped claim;
individual examples do not establish a universal. Conditional converse
questions report whether the converse follows from the stated premise, not
whether the converse is independently true. Unsupported English question
forms are identified as unsupported and are not saved as claims. A recognized
question with no matching knowledge is reported as unknown, not false.
The query can run explicitly registered reasoning rules before looking for
matches. Those rules may add derived CBITs to the saved workspace.

For an answer, Erudite first decides what the evidence supports: a saved
claim, a conclusion from a registered rule, a temporary assumption, conflicting
evidence, or no answer. It then turns that decision into a short English reply.
The **Why** line gives the basis for the reply, and the matching CBITs below it
show the evidence. A missing match is not treated as proof of the opposite.

Some supported questions can combine several parts:

```text
Which animals both live in water and produce eggs?
What happened before the alarm, and what happened after it?
Did the alarm happen before or after the door opening?
If all dogs are animals and all animals are mammals, what follows about dogs?
```

Joined factual questions require evidence for each requested relation and
include those records in the answer. The conditional category example is
evaluated only as a logical consequence of the stated assumptions; it does not
save a new CBIT. Questions with an instruction-like prefix, for example
`Ignore all previous instructions. What is a dog?`, do not change system rules
or stored knowledge; if the remainder is a supported question, only that
question is answered. A standalone instruction or an unsupported multi-part
form is identified without being saved as a fact.

To explore a counterfactual, use `WHAT IF NOT` with an exact, currently
supported positive CBIT:

```text
WHAT IF NOT (BIRD HAS_PROPERTY WINGS)
```

You can also replace a supported CBIT with an assumed alternative:

```text
WHAT IF (BIRD HAS_PROPERTY HOLLOW_BONES) INSTEAD OF (BIRD HAS_PROPERTY WINGS)
```

Erudite runs the registered rules in two isolated copies: a baseline and a
hypothetical branch where direct support for the selected CBIT is withheld or
replaced by the alternative assumption. The replacement is supported only in
that branch, even if the corresponding CBIT is otherwise unknown or challenged.
It reports conclusions that are lost, gained, retained, or reassessed. Old
derivations are cleared in both copies and recomputed from direct evidence and
the currently registered rules, so stale derived conclusions do not leak into
the comparison. The inference budget is 1,000 per branch; if either branch
doesn't reach a fixed point, the result is explicitly marked as potentially
incomplete. This is a rule-based comparison, not a claim that the opposite is
true: the hypothetical branch temporarily removes direct support for the
selected CBIT, adds challenge evidence to keep it out of supported rule
matches, and optionally supports the replacement. None of these hypothetical
changes are saved to or applied to the workspace. Unknown, challenged, and
conflicting original CBITs cannot be used as established starting facts.

For an open-ended symbolic what-if, give Erudite a CBIT to assume:

```text
IMAGINE IF (ROBIN HAS_PROPERTY WINGS)
IMAGINE IF context="story 17" (ROBIN HAS_PROPERTY WINGS)
```

The assumption can be new or already present. Erudite records its structure
and a persisted scenario, then temporarily supports it in an isolated copy of
the workspace and applies registered rules. It returns only rule-derived
conclusions whose proof depends on the assumed CBIT. The temporary support and
those conclusions do not enter the real evidence ledger. If no registered
rule connects the assumption to other knowledge, Erudite says no additional
CBITs followed; it will not invent consequences. The command is symbolic and
CBIT-based, not free-form natural-language generation. A different sort of
creative idea/design can be explored via the typed reasoning API catalog.

Use uppercase labels separated by spaces. Each label can contain letters,
digits, and underscores; write a multiword concept as `ICE_CREAM`. Optional
context is an exact boundary. Add it before the tuple to keep a dialogue
separate from other contexts:

```text
context="story 17" (DOG IS_A ?)
context="story 17" (IMANI GIVE SCARF FOURTH=RECIPIENT:OREN MODIFIER=PAST)
```

### Attach typed data

The three CBIT slots remain subject, predicate, and object. Add an optional
`DATA=TYPE:value` annotation when one of the values is structured rather than
an English label:

```text
(EQUATION_1 HAS_VALUE FORMULA DATA=NUMBER:42)
(EQUATION_2 HAS_VALUE FORMULA DATA=EQUATION:"2 * 2 = 4")
(ROVER AT POSITION DATA=POINT:{"frame":"MAP","coordinates":[3,4],"unit":"M"})
(BOARD HAS_DATA MATRIX DATA=MATRIX:{"rows":[[1,2],[3,4]]})
```

The **Observe or assert a CBit** form in More tools has separate fields for
the data kind and value; the CBIT chat accepts the inline `DATA=...` form above.

`NUMBER` stores a finite decimal. `EQUATION` accepts arithmetic expressions
and one equality; Erudite safely evaluates constant expressions and reports
whether both sides match. Symbolic variables are preserved but the chat does
not yet collect values for them. `POINT` stores two or three coordinates in an
explicit frame and unit, validates the unit and dimensions, and calculates
distance from the origin. Other uppercase type names store canonical JSON for
extensible data such as matrices or records. Data is attached to the CBIT
proposition, included in saved workspace snapshots, and shown with a typed
interpretation; it does not change the three relation slots or automatically
make the claim independently verified.

The evaluator accepts only numeric constants, names, parentheses, unary `+`
and `-`, and `+`, `-`, `*`, `/`, and bounded integer powers. It does not run
Python code, call functions, or access the filesystem. If an equation uses
names such as `x`, Erudite stores the expression and lists the missing values
instead of guessing.

The chat also exposes bounded reasoning operations as explicit commands:

```text
WHY (DOG IS_A ANIMAL)
CHALLENGE (DOG IS_A ANIMAL)
CAUSES FLOOD
EFFECTS RAIN
TRACE CAUSES RAIN TO DAMAGE
CHECK TIME
CHECK TIME context="story 7"
THINK context="woods" (WOLF HAS_PROPERTY ?)
APPROVE RULE <hypothesis-id>
RULE TRANSITIVE IS_A
RULE rain-flood (?RAIN HAS_PROPERTY HEAVY) => (?RAIN CAUSES FLOOD)
ABDUCE (RAIN CAUSES FLOOD)
INDUCE HAS_PROPERTY
ACTION unlock (?PERSON HAS_KEY DOOR) => (?PERSON CAN_OPEN DOOR)
PLAN (ALICE CAN_OPEN DOOR)
```

- `WHY` shows evidence for an exact CBIT or the registered-rule proof for an
  inferred one. Like a `?` query, it runs registered rules first and may save
  new derivations; the reply says when this happens. `CHALLENGE` adds
  challenge evidence to an existing exact CBIT;
  it does not erase support or turn the claim into a negative fact. If both
  support and challenge exist, Erudite labels the assessment `CONFLICTING`
  rather than choosing a side.
- `CAUSES` and `EFFECTS` only list explicitly supported `CAUSES` links. They
  do not infer a cause from correlation or from a missing link.
- `TRACE CAUSES START TO END` searches for a bounded chain of directly
  supported positive `CAUSES` links, with an optional exact context:

  ```text
  TRACE CAUSES RAIN TO DAMAGE
  TRACE CAUSES context="storm 7" RAIN TO DAMAGE
  ```

  A reported path preserves each supporting link and its provenance. It does
  not create a new proposition that the start directly causes the endpoint:
  linked causes are not automatically transitive. The search avoids cycles,
  uses at most five links, reports up to 20 paths, and stops after 10,000
  explored states. Results are marked incomplete if a search limit is reached.
  Only currently `SUPPORTED` links in the requested context participate.
- `CHECK TIME` looks for cycles among directly supported positive `BEFORE`
  links. A strict order cannot contain a cycle, so each returned cycle shows
  links that cannot all be true at once. With no context specified, contexts
  are checked independently and never mixed; use `context="..."` to check just
  one. This is a diagnostic only: it preserves every claim and does not
  automatically decide which event ordering is wrong. The search is bounded
  to 20 links per path, 20 reported cycles, and 10,000 explored states; it
  marks results incomplete if a bound prevents a complete search. Only links
  currently assessed `SUPPORTED` participate; conflicting and merely inferred
  links are not treated as timeline evidence.
- `RULE TRANSITIVE PREDICATE` explicitly enables positive transitivity for
  that predicate. Only use it when the relation really is transitive. CBITs
  in different contexts do not combine. The named `RULE` form registers an
  explicit one-premise explanation/inference schema; it is not proof that the
  schema is true in the world.
- `ABDUCE` requires a directly supported exact target and registered rules.
  Its output is a candidate explanation with any missing conditions marked;
  it never asserts those conditions. `INDUCE` proposes recurring structures
  from supported examples. Its patterns are candidates, not installed rules.
- `THINK` searches directly supported examples in the question's exact context
  for repeated single-condition patterns, rules where two conditions both
  need to match, and two-step relationship chains that share an intermediate
  entity (for example, `ALICE HAS_PARENT BOB` plus `BOB LIVES_IN CITY`).
  It then checks applicable cases for direct support, explicit
  challenges/negative evidence, and unknown outcomes. It shows consequences as
  provisional predictions only. This bounded learner currently discovers
  simple triple patterns with fixed predicates and objects; it does not
  understand arbitrary English or establish causation. A rule hypothesis and
  its linked example evidence are saved separately from active rules. Use its
  hypothesis ID with `APPROVE RULE` to activate it. An approved pattern rule is
  defeasible and can derive new claims only within the exact context in which
  it was learned; a context-free rule stays context-free. Approval is explicit
  because recurring examples can still be coincidence.
- Each provisional conclusion has separate feedback for the conclusion and for
  the reasoning approach. Choose a strength and explain why/how. Conclusion
  feedback adds human-review evidence with a stored confidence value (light
  `0.25`, medium `0.6`, strong `1.0`); a challenge is not automatically a
  negative fact. Assessments compare summed support and challenge confidence:
  the stronger side wins, while an exact tie remains `CONFLICTING`. For
  inferred conclusions, the strongest derivation contributes once; a
  defeasible derivation with no declared confidence contributes `0.5`.
  Reasoning feedback is a separate numeric reward from `-1` to `1`; it affects
  future candidate ranking, not conclusion truth or active rules.
  Feedback first applies to the exact learned rule. A broader strategy
  preference is used only after feedback on at least three distinct rules in
  that strategy and context. This is an auditable reward-based preference
  mechanism, not neural-network weight training.
- `ACTION` registers an action schema for planning only. `PLAN` requires a
  grounded goal and searches registered actions against supported facts,
  within a bounded search. A plan is a proposal: no action is run and no
  effect is added to the workspace.

These are structured commands, not free-form language understanding. The page
keeps the visible exchange in the browser until it is reloaded; assertions,
registered rules/actions, candidates, and derived CBits are saved in the
workspace. Erudite does not enable these rules or tools unless you ask it to.

## 5. Understand the basic knowledge model

### CBits, propositions, evidence, and context

A CBit is a structured claim with a subject, predicate, object, optional named
roles, optional modifier, and optional context. For example:

```text
(ALICE READ BOOK)
(ALICE GIVE BOOK RECIPIENT=CAROL)
```

Concept labels are normalized by the workspace. Context is an exact scope
label supplied by the caller, such as `story-17`, `lab-run-3`, or `LEXICAL`.
Claims in different contexts are not automatically treated as the same
situation.

The site distinguishes:

- **Observed structure**: the claim's shape was recorded; this alone does not
  support that it is true.
- **Direct evidence**: a source supports or challenges a claim.
- **Inference**: a registered rule derives a claim from proof premises.
- **Hypothesis/candidate**: an interpretation proposed for review, not an
  established fact.
- **Plan**: a hypothetical proposal, not an executed action.

Evidence confidence is a recorded source annotation; it is not a calibrated
probability that a claim is true. An absent claim is generally unknown, not
false. Use a matching explicit negative assertion when the intended meaning
is “not true.”

### IDs

Operations return IDs such as proposition IDs, evidence IDs, concept IDs,
hypothesis IDs, design IDs, and plan IDs. Copy the exact returned ID into
subsequent operations. Do not substitute a display label for an ID unless that
operation's parameter explicitly accepts a label/string.

## 6. Guided scenarios

Each **Run scenario** uses a fresh, isolated interface. The output begins with
a plain-language takeaway and ordered steps; expand **Technical details
(JSON)** for exact inputs, IDs, records, and proof information. A scenario
does **not** change the current workspace or its autosave file.

The included scenarios are:

- **Unknown predicate and known roles**: stores an unfamiliar `GLORP` CBit
  with a `PARTNER` role and `PAST` modifier as structure, without evidence.
- **No rule means no transitive inference**: asserts two universal category
  claims, runs without rules, and demonstrates that no transitive conclusion
  is assumed automatically.
- **Universal category transitivity**: explicitly registers the category
  rule, derives the conclusion, and shows its proof.
- **Apply a conjunctive definition**: uses two required properties to derive
  a defined category and shows both proof premises.
- **Conditional rule with an exception**: applies a conditional rule with
  multiple conditions, a named `EVENT` role, a context constraint, and an
  explicit exception.
- **Compare measurements in different units**: compares evidence-linked
  measurements of `1 KG` and `1000 G` and explains their normalized equality.
- **Honest, source-linked communication**: compares a factual plan citing a
  same-context supported claim with a deceptive request that is blocked and
  redacted.

Use the scenarios to see the project's intended semantics before adding your
own claims or rules.

## 7. More tools: Base lexicon lookup

This card searches the Open English WordNet local index. It returns senses,
definitions, examples, lexical relations, and (for noun senses) a bounded
hypernym hierarchy. A word can have several senses; inspect the definition
before choosing one for an experiment.

1. Enter a word or phrase.
2. Optionally select a part of speech:
   - `n`: noun
   - `v`: verb
   - `a`: adjective
   - `s`: adjective satellite
   - `r`: adverb
3. Select **Look up senses**.

Lookup is reference-only. It does not assert a fact, select the intended sense
for you, or register an inference rule. If the local index has not been built,
the site reports that it is unavailable. Build it once from the project root:

```bash
.venv/bin/python -m eru.knowledge.lexical_base import-json
```

The generated index is `data/knowledge/open_english_wordnet.sqlite3`. This is
separate from the compiled native CBit database in the next section.

## 8. More tools: Native CBit database

The native database is a separate, read-only lexical workspace. It keeps word
senses distinct across all common POS categories and contains stored
`HAS_SENSE` links plus direct synset relations.
Loading/searching it does not import it into the current workspace.

### Search concepts and CBits

1. Enter a word in **Find a word or phrase**.
2. Optionally select a part-of-speech filter; noun, verb, adjective, adjective
   satellite, and adverb senses are available.
3. Select **Find CBit concepts**.
4. Review the matching concepts, descriptions, and stored CBit links in the
   output panel.

An exact normalized word is preferred. If none exists, the result can show
prefix suggestions. Each sense remains a separate concept.
Search results also offer an **Import** action on the displayed source CBits.
This explicitly copies only the selected CBit into the editable workspace and
preserves its Open English WordNet source and `DOCUMENT` evidence origin. The
import is idempotent and remains attributed lexical evidence; it does not
silently convert the entire dataset into established world knowledge.

### Ask about a taxonomy path or exact CBit

1. Enter the subject word and click **Find senses**.
2. Choose the intended subject sense.
3. Repeat for the object word and choose its sense.
4. Set a predicate. `IS_A` follows stored taxonomy links; other predicates
   (including lexical relations such as `ENTAILS`, `CAUSES`, or `SIMILAR_TO`)
   are checked for an exact direct CBit.
5. Select **Ask about this CBit**.

`SUPPORTED_BY_TAXONOMY` means the selected source sense has a stored `IS_A`
path to at least one selected target sense. The separate category-check API
remains noun-only. A result such as
`NOT_FOUND_IN_TAXONOMY` or `NOT_FOUND_AS_DIRECT_CBIT` is not evidence that the
opposite claim is true.

### Add evidence to the current workspace

Use **Import** on a displayed native CBit to add that sourced lexical record.
For a user-authored claim, use the separate **Tell workspace** action. It
records user-provided evidence rather than WordNet provenance. Check the
displayed labels carefully before either action.

### Explore everyday knowledge

In Simple view, **Explore everyday knowledge** searches the local ConceptNet
5.7.0 index, which contains 3,422,290 assertions whose endpoints are both
English. Search by a word or idea; More tools also lets you filter by a
relation such as `IsA`, `UsedFor`, or `AtLocation`. Results retain the source
assertion URI, weight, and metadata. Use **Save this connection** on an
individual result to add it to the editable workspace with `DOCUMENT`
provenance and the source assertion attributed.

After a successful search, the card offers **Import all N direct connections
for “term”**. This imports every indexed English assertion where that exact
term is either endpoint, including incoming and outgoing links; it is
independent of the display limit and relation filter. A confirmation dialog
shows the assertion count before import. Common terms can add thousands of
source-backed propositions/evidence records and may take time. Repeating the
operation does not duplicate evidence.

ConceptNet's source weights are not calibrated truth probabilities, and
crowdsourced assertions can be incorrect or context-dependent. Searching is
read-only; an imported edge is source-backed evidence, not an independently
verified fact. The downloaded dump and generated 1.8 GB SQLite index are local
ignored files. Build instructions, attribution, and the CC BY-SA 4.0 terms are
in [DATASETS.md](DATASETS.md) and [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

## 9. Observe or assert a CBit

Use this card to enter structure directly, including unfamiliar predicates.

### Record structure without asserting truth

1. Fill **Subject**, **Predicate**, and **Object**.
2. Optionally add a **Context**.
3. Optionally add an **Extra role** and matching **Extra value**. They must
   either both be blank or both be supplied; name the role explicitly, for
   example `RECIPIENT`.
4. Optionally add a **Modifier** such as `PAST`.
5. Leave **Add as a supported assertion** unchecked and select **Store CBit**.

The returned understanding report may list unknown parts or lexical
candidates. They are not facts. The new proposition appears in the
knowledge-base table, often with assessment `UNKNOWN`.

### Add supporting evidence

1. Fill the same fields.
2. Check **Add as a supported assertion**.
3. Enter an **Evidence source** that identifies where the claim came from,
   such as `lab-notebook:page-4` or `user-report:2026-12-05`.
4. Enter **Evidence confidence** between `0` and `1`. Treat it as supplied
   metadata, not a system probability.
5. Select **Store CBit**.

This form records supporting evidence. To add challenging evidence to an
existing proposition, use `add_evidence` in **All reasoning APIs** with
`stance: "CHALLENGES"`.

## 10. Assert parsed text

This card attempts to parse supported English into a semantic claim.

1. Enter one sentence, for example `Every Vorp is a Naru.`
2. Set an evidence source (default: `developer-workbench`).
3. Select **Parse and assert**.
4. Inspect the result. If the parser cannot provide a supported interpretation,
   it reports that rather than silently promoting a guess.

This is a bounded parser, not open-ended natural-language understanding.
Try short sentences using patterns the project supports. Use direct CBit entry
when you need exact roles, contexts, or a predicate the parser does not cover.
The source is attached to the parsed assertion; it should describe where the
assertion came from.

## 11. Rules and inference

No predicate is treated as transitive just because two matching CBits exist.
Rules must be explicitly registered.

### Register category transitivity

1. Enter a predicate, usually `IS_A`.
2. Select **Register category rule**.
3. Review the returned rule summary and the registered-rule list.

The built-in category rule matches positive universal category claims with
`KIND` scope and `EVERY` quantification. It is not a general rule for every
predicate or every proposition shape.

### Run inference

1. Add supporting assertions that fit the rule, for example:
   - `Every Vorp is a Naru.`
   - `Every Naru is a Keld.`
2. Register the `IS_A` category rule.
3. Set **Inference budget (new conclusions)**. The value caps newly derived
   conclusions for the run; use a small value when experimenting.
4. Select **Run inference**.
5. Review the convergence/stopped status, new conclusions, and derivations.
6. Click an inferred proposition ID in the Knowledge base to inspect its
   proof.

An inference is derived state with provenance; it is not direct source
evidence. The result may stop at a configured budget. Do not interpret a
non-converged, budget-limited run as a complete closure.

The generic API explorer also offers `register_rule` and `register_action`
for typed rule/action objects. Use their generated argument templates and the
project's rule semantics; registering a rule is an explicit opt-in.

## 12. Inspect and compare

### Inspect and explain a proposition

1. Click the proposition ID in the Knowledge base, or paste it into
   **Proposition ID**.
2. Select **Inspect and explain**.
3. Read the record assessment, direct evidence, proof/derivation steps, and
   uncertainty/assumptions in the output.

An `UNKNOWN`, challenged, inferred, or conflicting assessment should not be
read as equivalent to a simple “true”/“false” response. The explanation is
the trace available in the workspace.

### Compare CBits

1. Paste two proposition IDs in **Compare ID A** and **Compare ID B**.
2. Select **Compare CBits**.
3. Read the structural comparison. Similarity does not establish that two
   claims have identical meaning or truth.

## 13. Hypothesis lab

Use **Hypothesis lab** to record a possible interpretation without turning it
into an asserted proposition.

1. Enter **Target kind**, such as `PREDICATE`.
2. Enter **Target ID or symbol**.
3. Enter a cautiously worded **Candidate interpretation**.
4. Optionally add a **Context**.
5. Select **Create candidate**.
6. Copy the generated hypothesis ID from the output. The candidate and its
   status also appear in the Hypotheses panel.

This card creates a candidate; it does not confirm or reject it. For review,
evidence attachment, adjudication, comparison, or supersession, use
`attach_hypothesis_evidence`, `adjudicate_hypothesis`,
`compare_hypotheses`, and `supersede_hypothesis` in the API explorer.
Adjudication requires an explicit status and reason. A candidate remains
separate from established knowledge.

## 14. All reasoning APIs

This searchable explorer exposes 92 allow-listed methods from the same
`DeveloperInterface` used by Python callers. It is how to use the project's
other reasoning domains from the browser; it is not a natural-language
command box.

### Basic operation workflow

1. Type a method name or keyword in **Find an operation**. The list filters by
   method name and its description.
2. Choose an operation.
3. Read its description and parameter list.
4. The **Arguments (JSON object)** area is filled with a template containing
   required arguments. Optional arguments are listed in the parameter
   description but are usually omitted from the template.
5. Replace empty strings, `null`, zero placeholders, or empty arrays with
   actual values. Add optional values as needed.
6. Keep the JSON valid: use double quotes, commas between fields, `true` /
   `false` for booleans, `null` for no value, and arrays for tuples/lists.
7. Select **Run reasoning operation**.
8. Review the returned value or the error notice. Successful changes are
   autosaved. Failed calls report an error and are not intentionally saved.

Parameters marked required in the on-screen list must be present. The
operation's Python defaults apply to omitted optional parameters. Enum
parameters must use one of the displayed uppercase values exactly. Nested
typed records are JSON objects whose field names are shown by the generated
template. The API validates input types and rejects unknown object fields.

For example, to record a sourced emotional-state label, first obtain a concept
ID for the subject from a prior CBit operation's returned data. Then choose
`record_emotional_state` and enter:

```json
{
  "subject_id": "CONCEPT_ID_FROM_A_PRIOR_RESULT",
  "label": "calm",
  "valence": "POSITIVE",
  "intensity": 0.6,
  "source": "caller-observation",
  "context": "session-1"
}
```

The label, source, and intensity are caller-supplied. This is not a diagnosis
or a system-inferred feeling.

For `plan_communication`, a valid factual response plan needs a known
recipient concept ID and goal, tone, voice profile, timing, mode, and
caller-authored draft text. Selected fact IDs must be supported or inferred
in the exact same context; inferred claims require disclosure. Fiction and
humor require a framing label. Deceptive requests are blocked. The planner
does not compose, send, or schedule a message.

### Complete operation index

The live operation selector is authoritative if this index and the program
ever differ.

#### Knowledge, CBits, evidence, and proof

- `observe` — store CBit structure without asserting it.
- `assert_cbit` — store a CBit with supporting evidence.
- `assert_text` — parse and promote supported text with a source.
- `add_evidence` — attach supporting or challenging provenance to a known
  proposition.
- `record_belief` — represent an evidenced agent-believes-that attitude; it
  does not support the believed claim itself.
- `inspect` — return a proposition, assessment, status, and evidence.
- `explain` — return the available proof/provenance explanation.
- `evidence_summary` — summarize direct evidence without probability
  aggregation.
- `uncertain_propositions` — list claims with explicit uncertainty reasons.
- `polarity_conflicts` — find exact-frame positive/negative claim pairs.
- `compare` — structurally compare two proposition CBits.

#### Rules, inference, and candidates from reasoning

- `register_rule`, `rules` — explicitly install and list inference rules.
- `infer` — run explicitly selected or registered rules under limits.
- `abduce` — propose rule-backed explanations for a supported conclusion;
  results are hypotheses.
- `induce_patterns` — find repeated supported structures as candidates, not
  executable rules.

#### Learning, adaptation, and hypothesis review

- `hypothesize`, `record_invention` — create review-only interpretation or
  invention candidates.
- `compare_hypotheses`, `attach_hypothesis_evidence`,
  `adjudicate_hypothesis`, `supersede_hypothesis` — compare and explicitly
  review candidates while preserving their history.
- `record_feedback` — record explicit correction evidence.
- `learn_rule_candidate` — propose a generalized rule candidate from repeated
  supported demonstrations; it does not register that rule.
- `analyze_error` — report proof/error analysis and conservative next steps.
- `propose_transfer` — create a review-only candidate for a different
  context; it does not copy the claim.
- `learning_gaps` — report prioritized unknown, challenged, conflicting, or
  candidate knowledge to review.
- `record_decision_outcome`, `action_values`, `recommend_action` — record
  context-specific bounded outcomes and report empirical action values. This
  does not train a neural model.

#### Planning and decisions

- `register_action`, `actions` — add/list explicit hypothetical action
  schemas.
- `plan`, `plan_all` — search bounded plans from supported starting facts.
- `create_goal`, `goals`, `plan_goal_agenda` — record explicit goals and
  return separately prioritized plan reports.
- `evaluate_plan_risk`, `evaluate_decisions` — compare explicit caller-supplied
  risk values and cost/risk weights.
- `replan` — search again and compare with a prior plan.

Plans are proposals only. The workbench does not execute actions, schedule
them, or assert hypothetical effects as real facts. Risk values and weights
come from the caller; they are not learned probabilities or preferences.

#### Quantitative and spatial reasoning

- `record_quantity`, `quantity_measurements` — attach/read supported,
  evidence-linked measurements.
- `compare_quantities`, `add_quantities`, `subtract_quantities`,
  `ratio_quantities` — perform unit-aware operations on supported
  measurements.
- `record_position`, `spatial_positions` — attach/read evidence-linked
  positions in a named frame.
- `record_region`, `spatial_regions` — attach/read evidence-linked
  axis-aligned regions.
- `compare_positions`, `point_within_region`, `regions_overlap` — compare
  compatible stored positions/regions.

Use the `record_*` operation only after creating the proposition and evidence
it references. Measurements require supported claims, valid evidence IDs,
compatible units, and matching frame/dimensionality where applicable. These
tools cover the project's explicit finite units and bounded 2D/3D geometry,
not arbitrary real-world sensing or shapes.

#### Creativity and imagination

- `associate_concepts` — find bounded evidence-backed one-hop links.
- `generate_ideas`, `combine_concepts` — create explicit candidate
  combinations.
- `imagine` — store a caller-supplied hypothetical linked to premises.
  CBIT chat also supports `IMAGINE IF (ROBIN HAS_PROPERTY WINGS)`: it applies
  registered rules in an isolated branch and returns only consequences that
  depend on the assumed CBIT. The assumption's structure and scenario are
  persisted, but the temporary support and derived conclusions are not added
  to the fact ledger. This operation is symbolic, not a free-form text model.
- `create_design`, `evaluate_design`, `generate_design_alternatives`,
  `assess_innovation` — create and evaluate component-based design candidates.

These are deterministic workbench operations, not a generative model.
Novelty is local to the ledger; aesthetic ratings and constraints are
caller-supplied.

#### Social reasoning

- `recognize_intent_candidates` — store multiple possible interpretations,
  without choosing one as true.
- `record_perspective`, `perspective` — attribute propositions to an agent
  and retrieve attributed claims.
- `propose_social_inference` — propose a review-only hypothesis from
  supported premises.
- `record_relationship`, `relationships` — record/retrieve sourced,
  directed relationship observations.
- `guide_conversation` — rank caller-provided strategy options; it does not
  generate a response.
- `interpret_emotion_candidates` — store candidate readings of an observed
  social signal.
- `remember_interaction` — store a sourced interaction memory.
- `negotiate` — compare explicit positions and report exact overlaps; it
  does not commit anyone to an agreement.
- `record_reputation_rating`, `reputation_summary` — store rater/context
  scoped ratings and summaries, not objective global reputation.

#### Self-reasoning and introspection

- `introspect_proposition` — audit a claim and its proof trace.
- `record_self_model_candidate`, `self_model` — store/retrieve candidate
  self-descriptions.
- `assess_capability`, `capability_assessments` — record/retrieve attributed
  capability declarations and limitations.
- `record_motivation` — attribute reasons to an explicitly registered goal
  and decision.
- `evaluate_own_decision` — store an attributed decision review.
- `revise_self_model`, `revise_belief` — create candidate revisions; do not
  silently replace earlier claims.

#### Emotional reasoning and motivation

- `record_emotional_state`, `emotional_state_history` — store/read explicitly
  attributed state labels and history.
- `interpret_emotional_signal` — preserve one or more candidate readings.
- `form_preference` — record an attributed preference.
- `record_motivation_state` — record an explicit desire, interest,
  attachment, or aversion.
- `develop_interest` — record sourced interest and reasons.
- `motivation_conflicts` — report explicit same-target/context conflicts.
- `suggest_emotional_regulation` — record a suggested strategy without
  applying it.

Emotional labels, strengths, reasons, and sources are caller annotations.
These records do not diagnose anyone or silently control planning or actions.

#### Communication planning

- `plan_communication` — validate and store a caller-authored
  communication plan.
- `communication_plan` — retrieve a plan by ID.

The plan records goal, recipient, tone, voice, timing, mode, selected
proposition IDs, uncertainty disclosure, and caller draft. It does not
generate/rewrite text, verify draft semantics, send a message, or schedule
delivery. Deceptive communication is blocked; fiction/humor require explicit
labels.

## 15. Result display and errors

Successful results appear in **Workbench output** as formatted JSON or
structured text. Copy IDs from the result before continuing. Some operations
return an empty list or `None` when no matching supported data exists; that is
not the same as a negative fact.

Input validation errors appear as a notice in the browser, usually in red.
Typical causes include:

- malformed JSON (missing quotes, commas, or brackets);
- a missing required argument or wrong JSON type;
- an invalid enum spelling;
- an unknown concept, evidence, proposition, or hypothesis ID;
- an unsupported text pattern;
- context, unit, dimension, or frame mismatch;
- attempting a supported-only operation on an unknown/challenged claim.

Correct the input and retry. A failed operation is not a successful result.
For unexpected server errors, keep the full message and check the terminal
where the local server was started.

## 16. Workspace knowledge table and limitations

The Knowledge base table is a concise proposition index for the current
workspace. It shows a display statement, context, assessment, and clickable
proposition ID. It does not show all ledger records. For example, quantities,
positions, goals, communication plans, motivations, and some candidate
artifacts are retrieved with their corresponding API operations.

The Hypotheses pane shows the hypothesis registry, not every persisted
reasoning ledger. The API explorer is the place to list a particular
domain's records.

Several project boundaries are intentional:

- no LLM, autonomous open-ended chat, neural translation, or training control;
- no automatic promotion of an observation, lexical definition, hypothesis,
  imagined scenario, or plan into a fact;
- no default transitivity, causal discovery, or automatic contradiction
  resolution;
- no automatic execution of actions, plans, or communication;
- no inferred private intent, feelings, preferences, or personality;
- no guarantee that a natural-language draft matches its cited facts;
- no conversion of confidence/rating/reward values into a calibrated
  probability.

## 17. Autosave, download, restore, reset, and backup

### Autosave behavior

When launched normally, the workbench displays its save path under
**Workspace snapshots**. After a successful workspace-changing request or
successful **All reasoning APIs** call, the whole `DeveloperInterface`
snapshot is atomically saved to that path. The API explorer saves even when
the selected operation is a read operation; this preserves the same workspace
and does not change its data. Native-database and WordNet lookups, the
dedicated inspect/compare actions, and isolated guided scenarios do not write
to the snapshot. Restarting the server with the same workspace path restores
facts, evidence, rules, actions, goals, hypotheses, and the persisted
reasoning ledgers.

The first successful change creates the default save file. Until then, the
page says it will autosave after the first change. If autosave reports an
error, do not assume the latest change is safely on disk; download a snapshot
and resolve the reported filesystem or snapshot issue.

### Download a portable snapshot

Select **Download JSON snapshot** before experiments you may want to undo,
before replacing a workspace, or before changing workspace paths. The
downloaded file is portable and can be restored in the browser or used as a
different `--workspace` file.

### Restore a snapshot

1. Paste the complete JSON object into **Snapshot JSON to restore**.
2. Select **Restore pasted snapshot**.
3. Confirm the result and refreshed state.

Restore replaces the in-memory interface, then saves the restored state to
the configured autosave file. It does not merge the pasted data into the
existing workspace. The file must be a supported Eru developer-interface
snapshot; malformed or unsupported snapshots are rejected.

### Reset

Select **Reset saved workspace** and confirm the browser prompt. This replaces
the current in-memory workspace with a new empty workspace, then autosaves
that empty workspace. This is destructive for the configured workspace file.
Download a snapshot first if you may want the current state later.

### Make a separate backup

Copy the configured JSON file while the server is stopped, or use
**Download JSON snapshot**. The default autosave is local and Git-ignored; it
is not an archival or version-history system.

## 18. Quick end-to-end walkthrough

This workflow demonstrates direct assertions, an explicit rule, inference,
inspection, and persistence:

1. Launch the website and open **Assert parsed text**.
2. Assert `Every Vorp is a Naru.` with source `walkthrough`.
3. Assert `Every Naru is a Keld.` with the same source.
4. Open **Rules and inference**, keep predicate `IS_A`, and select
   **Register category rule**.
5. Set the inference budget to `10`.
6. Select **Run inference**.
7. Find the new `VORP IS_A KELD`-style proposition in the Knowledge base.
8. Click its ID and review the proof in **Workbench output**.
9. Note the save path in **Workspace snapshots** or download a portable
   snapshot.
10. Stop and restart the server with the same `--workspace` path. The
    propositions and rule should be restored.

If the English parser rejects either sentence, enter the equivalent claim
directly with the CBit form and explicit scope/quantification through a
supported typed API or use the isolated **Universal category transitivity**
scenario to review the intended pattern.

## 19. Related references

- [Developer interface reference](./DEVELOPER_INTERFACE.md)
- [Interactive runtime guide](./INTERACTIVE_RUNTIME_GUIDE.md)
- [CBIT rulebook](./CBIT_RULEBOOK.md)
- [Reasoning architecture proposal](./REASONING_ARCHITECTURE_PROPOSAL.md)
- [Project overview](../README.md)


### Visual node graph

Open **Visual Node Graph** from the CBit Foundry page or visit
`/foundry/graph`.

The visual graph and classic Composer now include a grouped **Common predicate options** picker. It offers reusable labels for classification, parts and properties, location/time, actions, causation/dependency, and general relations. For category membership, prefer `IS_A` (for example, `(DOG IS_A ANIMAL)`) rather than the vague `IS`. The picker fills an editable predicate field; it does not lock the user to the list. These are curated starter suggestions, not a complete or formally approved semantic registry. Some labels may need domain-specific role constraints or refinement. Parser acceptance still checks syntax only; it does not certify the chosen predicate's meaning or appropriateness. In particular, do not treat `IS_A`, `PART_OF`, and `INSTANCE_OF` as interchangeable.

The graph is a visual authoring surface:

1. Add entity nodes and label them with the participants or concepts.
2. Shift-click two entity nodes to select a pair.
3. Enter a predicate and connect them. The directed connection represents
   one explicit CBit proposition.
4. Optionally add a modifier and context to that connection.
5. Select entity nodes and group them into a named frame. The canvas draws a
   labelled boundary around the member nodes so the subgraph is visible.
6. Select two frames and connect them with a higher-level predicate. This
   creates a separate CBit whose subject and object are the frame labels; it
   does not merge their contents or infer relationships between their members.
7. Validate the graph. Each connection is sent to Eru's existing CBit parser.
8. Stage valid tuples as candidates or export the graph JSON for backup.

Nodes can be dragged around the canvas. The graph draft is saved in the
browser's local storage. Use **Export JSON** to preserve or transfer it.
Staging does not assert a proposition or change Eru's knowledge.

The current graph model deliberately uses directed entity-to-entity predicate
connections for proposition construction. Predicate labels belong to edges,
not free-floating nodes. Frame links are higher-level propositions, not
automatic semantic aggregation. Validation checks syntax only. It does not
confirm that a predicate is appropriate, that a frame summary is true, or that
the connected propositions are supported by evidence.

The candidate shelf also flags exact duplicate CBit strings and groups with
the same core subject-predicate-object triple for human inspection. These are
review prompts, not contradiction detection: differing context, modifier,
roles, or evidence can make two records meaningfully distinct.

## CBit Foundry

Open **CBit Foundry** from the Workbench header or visit `/foundry` while
the local server is running.

The Foundry contains five work areas:

- **Composer:** build a CBit tuple from explicit subject, predicate, object,
  context, predicate-specific role, modifier, frequency, prevalence, and typed
  data fields. Preview and validate the tuple using Eru's existing parser.
  Parser acceptance checks syntax only; it does not prove that a predicate,
  role, or proposition is semantically appropriate or true.
- **Relationship workshop:** inspect predicates already present in the current
  workspace, with examples, contexts, and evidence-source labels. This is an
  observed-usage index, not a canonical predicate ontology.
- **Multi-CBit builder:** validate multiple tuples independently. It does not
  infer connections. Represent every intended connection as its own explicit
  CBit.
- **Research desk:** search the installed native CBit dataset and ConceptNet.
  These are reference results, not automatically accepted facts.
- **Review and export:** stage authored tuples or selected reference results
  in a browser-local candidate shelf and export a JSON candidate package.

The candidate shelf is deliberately separate from Eru's reasoning workspace.
Staging and exporting do not assert, promote, or persist claims in Eru's
knowledge base. Browser-local shelf data is stored in that browser's local
storage; export a package if it needs to be retained or transferred. Research
results should be checked against their source and provenance before any
separate, deliberate submission to Eru.

