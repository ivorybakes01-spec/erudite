# Eru User Manual

> **Start here for CBit-first conversation:** [How to have a conversation with Eru](docs/HOW_TO_TALK_TO_ERU.md). That guide is the practical walkthrough for the current native CBit shell. This manual also documents older and separate experimental entry points; do not confuse those with the CBit-first workflow.

This guide explains how to use Eru in simple English. Eru is an experimental knowledge system. It does not use a chatbot language model. It reads a small set of sentence patterns, stores facts, and answers only when it has proof.

## Before you start

Open a terminal in this project folder.

On Linux, use the project Python environment:

```bash
./.venv/bin/python demo.py
```

You can also use your system's `python3` command if it has the project's
dependencies installed.

## Run the three main programs

### 1. See a fixed demonstration

```bash
./.venv/bin/python demo.py
```

This program runs a prepared example. It shows how Eru processes sentences and answers questions. It is the easiest way to see what the project can do.

### 2. Open the interactive shell

```bash
./.venv/bin/python interactive.py
```

The prompt looks like this:

```text
>
```

Type `help` to see the commands. Type `quit` to leave.

### 3. Have a proof-based conversation

```bash
./.venv/bin/python conversation_demo.py
```

Eru then waits for your text:

```text
> A dog is an animal.
Okay. A dog is an animal.
> An animal can breathe.
Okay. An animal can breathe.
> Can a dog breathe?
Yes. A dog can breathe because a dog is an animal, and an animal can breathe.
```

Type `quit` or `exit` to leave.

By default, facts are saved in `conversation.sqlite`. To use another file:

```bash
./.venv/bin/python conversation_demo.py --database my_facts.sqlite
```

## Conversation context

Eru has two different kinds of memory:

- **Saved knowledge** stores facts taught by the user. It can remain after the program closes.
- **Temporary conversation context** remembers people, things, and facts only while a passage is being discussed. It can be reset and does not become permanent knowledge.

The simple `conversation_demo.py` program saves facts, but it does not currently resolve pronouns such as "he", "she", "it", or "they" across separate lines of conversation. For example, it cannot yet understand this as a continued conversation by itself:

```text
A dog entered the house.
It was hungry.
```

Eru's interactive shell has a temporary context feature. Use several sentences in one `discourse` command:

```text
discourse A dog entered the house. The dog was hungry. It ate some food.
```

The shell explains which things or facts were resolved from the context. This context lasts in the current interactive session and can be cleared:

```text
discourse reset
```

More conversational context can be added in the future. The main rule is already built into Eru: context should be separate from permanent facts, and temporary references should not silently become world knowledge.

## Deterministic English-to-CBit prototype

A separate ACE/ERG-backed English-to-CBit prototype is available through
`eru.translation.english_to_cbit` and the compatibility launcher:

```bash
python eru_translate.py "The dog chased the cat." --grammar /path/to/erg.dat
```

This path requires PyDelphin, an ACE executable, and a separately compiled
English Resource Grammar image. It is not the same as the existing interactive
parser or the optional neural experiments. It currently supports only a narrow
set of event structures and returns `NEEDS_REVIEW` when it cannot account for
the sentence's meaning. Its padded draft CBit is not the canonical
role-bearing SemanticCore CBit and must not be treated as stored knowledge.
See [the translation prototype guide](docs/translation/README.md) for setup,
supported constructions, diagnostics, and boundaries.

## CBits and neural translation

An experimental supervised English-to-CBit sequence translator is available
separately from the normal interactive parser. It trains from paired examples
in `data/english_to_cbit_corpus/` (50,475 generated examples) and writes its
checkpoint under `eru/neural/checkpoints/`. Setup, the corpus generator, data
format, and commands are documented in
[the English-to-CBit training guide](docs/ENGLISH_TO_CBIT_TRAINING.md). Its
outputs are candidate interpretations that need review; syntactic validation
does not mean the meaning is correct or that a statement is true.

Eru's canonical semantic core supports three CBit sizes. All begin with an
entity, predicate, and entity:

```text
TRIPLE: ENTITY PREDICATE ENTITY
QUAD:   ENTITY PREDICATE ENTITY FOURTH
PENTA:  ENTITY PREDICATE ENTITY FOURTH MODIFIER
```

The fourth component is either one predicate-dependent semantic value or one
modifier. A PENTA requires both the predicate-dependent component and a
modifier, in that order. A modifier-only QUAD is valid; missing components are
never padded. For example:

```text
(ALICE BORROW BOOK_SPECIFIC)
(ALICE BORROW BOOK_SPECIFIC MODIFIER=PAST)
(ALICE PAINT CANVAS_SPECIFIC FOURTH=RESULT_COLOR:BLUE)
(ALICE PAINT CANVAS_SPECIFIC FOURTH=RESULT_COLOR:BLUE MODIFIER=PAST)
(ALICE BORROW BOOK_SPECIFIC FOURTH=SOURCE:CAROL MODIFIER=PAST)
```

The role of the fourth component depends on its predicate: `PAINT` can use it
for a result color, while `BORROW` can use it for a source/participant. A
registered predicate definition may specify that role. If no role is known,
Eru preserves the value as `PREDICATE_DEPENDENT` and marks it ambiguous instead
of interpreting it as an entity or silently guessing.

CBits are not the only information the network may need to provide. Some
sentences need more information, including:

- whether the sentence is an assertion, question, correction, or explanation;
- positive or negative polarity;
- subject, verb, object, and other argument roles;
- whether the statement is about one thing, some things, or every member of a group;
- unresolved words that need to stay separate from resolved concepts;
- confidence and provenance;
- context, time, and other validity information;
- nested statements, such as a statement quoted inside another statement.

The translator contract accepts legacy graph edges such as
`(DOG)-[:CAN]->(BARK)` and role-typed `CBITS` records. The deterministic English
parser also emits the supported BORROW and PAINT event patterns as complete
TRIPLE/QUAD/PENTA representations. These records are syntax, not truth claims.
The canonical SemanticCore stores them as one proposition with named argument
roles; it does not split a PENTA into unrelated triples.

A normal fact may use the simple path:

```text
Natural English
→ parsed or neural translation output
→ validated TRIPLE / QUAD / PENTA CBit
→ resolved referents
→ evidence and approval checks
→ stored knowledge
```

The graph-backed teaching path and SQLite store preserve CBit components, and
the history-oriented MemoryStore replays their source sentences. Existing
triple-pattern query and inference APIs intentionally match only TRIPLEs;
use the explicit `query_cbit()` / `lookup_cbits()` APIs or role-specific
`InformationNeed` fields to retrieve a QUAD or PENTA. The SemanticCore remains
a separate knowledge model and is not wired into the interactive entry
points. Translation alone does not make a statement true; evidence, context,
and approval remain separate from CBit content.

## Teach the interactive shell facts

Start the interactive shell, then use `teach`:

```text
teach A dog is an animal.
teach An animal can breathe.
teach A dog can bark.
```

Eru stores these statements as short triples such as:

```text
DOG IS_A ANIMAL
ANIMAL CAN BREATHE
DOG CAN BARK
```

## Ask a fact question

Use a complete statement with the triple command:

```text
ask DOG CAN BARK
```

You can also use:

```text
answer DOG CAN BARK
infer DOG CAN BARK
```

`ask` asks Eru what it currently believes. `answer` combines available direct and inferred evidence. `infer` checks the bounded inference rules without saving anything new.

## Useful interactive commands

The interactive shell automatically loads the packaged noun CBit dataset when
it starts. Use `base dog` to inspect matching word forms, separate noun senses,
and their direct CBit links. This is a read-only view into the native CBit
workspace; the `teach`, `learn`, and `ask` commands still use the separate
legacy interactive memory.

| Command | What it does |
|---|---|
| `base <word>` | Searches the packaged native CBit dataset and shows matching concepts and links. |
| `teach <sentence>` | Adds a fact to the graph. |
| `learn <sentence>` | Teaches the fact and also updates language learning. |
| `ask <sentence or triple>` | Checks whether Eru knows or can prove something. |
| `answer <SUBJECT> <RELATION> <OBJECT>` | Checks direct and inferred evidence. |
| `why <SUBJECT> <RELATION> <OBJECT>` | Shows why Eru reached its answer. |
| `memory <word>` | Shows direct, inferred, and uncertain memories for a concept. |
| `concept <word>` | Shows what Eru knows about a word. |
| `similar <sentence> || <sentence>` | Compares how similar two sentences are. |
| `consistent <sentence> || <sentence>` | Checks whether two readings conflict. |
| `conflicts [word]` | Lists competing claims. |
| `retract <SUBJECT> <RELATION> <OBJECT>` | Withdraws a previously taught claim. |
| `dump` | Prints the current session state. |
| `save [path]` | Saves the memory log to a JSON file. |
| `load [path]` | Loads a previously saved memory log. |
| `history <word>` | Shows changes to a concept's memory. |
| `help` | Lists all commands. |
| `quit` | Leaves the shell. |

A sentence with `||` compares two parts, for example:

```text
similar A dog can bark. || A dog is able to bark.
consistent The car is red. || The car is not red.
```

## Save and load facts

To save the interactive shell's current memory:

```text
save
```

The default file is `memory.json`. To choose another file:

```text
save erudite_memory.json
```

To replace the current session with the saved memory:

```text
load erudite_memory.json
```

This is not a backup format for every possible Eru file. It saves the actions Eru can replay in the interactive shell.

## Check answers carefully

The answer may be:

- **SUPPORTED**: Eru found direct or sufficient proof.
- **NOT supported or unknown**: Eru does not have enough proof.
- **No**: Eru has explicit negative evidence.

`Unknown` does not mean that a statement is false. It only means Eru cannot prove it from the knowledge it has now.

## Keep your statements simple

Good examples include:

```text
A dog is an animal.
A dog can bark.
An animal can breathe.
Can a dog breathe?
A dog cannot fly.
```

Avoid long, unusual, or poetic sentences. This is a prototype with a limited grammar. If a sentence is not understood, try breaking it into one short fact per line or sentence.

## Run tests

From the project folder:

```bash
./.venv/bin/python -m pytest -q
```

To run the older unittest suite:

```bash
./.venv/bin/python -m unittest discover -q
```

## What Eru does not do

Eru is not a general chat assistant. It cannot:

- understand every English sentence;
- prove facts outside its limited knowledge rules;
- browse the internet;
- generate opinions or verified current information; or
- replace an LLM for creative writing.

Its purpose is to keep the meaning, evidence, uncertainty, and answer visible.
