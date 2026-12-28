# Eru

Eru is an inspectable, non-LLM prototype for turning a limited range of
language into structured meaning and cautious, proof-backed responses. Its
language, semantic, knowledge, retrieval, and runtime capabilities are kept
as separate packages so that each representation and responsibility is
visible in the code.

## Run Eru

From the project root:

```bash
python demo.py
python interactive.py
python conversation_demo.py
```

For the unified local reasoning workbench—including CBit experiments,
proof inspection, and the complete typed reasoning API explorer—launch it from
the project root with:

```bash
.venv/bin/python -m eru.dev.ui
```

Then open <http://127.0.0.1:8765>. The workbench autosaves its shared
workspace to `data/eru_workbench_workspace.json`; use `--workspace PATH` to
choose another local snapshot file. It remains bound to loopback. Neural
translation and training are not part of this workbench. See
[the complete workbench user guide](docs/WORKBENCH_USER_GUIDE.md) for all site
controls, workflows, and reasoning operations, and
[docs/DEVELOPER_INTERFACE.md](docs/DEVELOPER_INTERFACE.md) for the Python API.

The existing terminal shell also supports direct CBIT input through
`observecbit`, `assertcbit`, and `askcbit`, plus opt-in `BEFORE` transitivity
within a shared context via `infercbit before`. Explicitly asserted `CAUSES`
links can be inspected with `causes` and `effects`. An explicitly registered
one-condition schema can propose (but not assert) an abductive hypothesis for
a directly supported effect. `induce [predicate]` finds repeated, directly
supported one-role patterns as candidate hypotheses, without asserting a
general rule. `action` and `plan` support bounded proposal-only planning from
explicit action schemas and directly supported facts; optional delete effects
remove facts only from the planner's hypothetical state, and optional declared
costs rank candidate plans and can be capped by a total-cost budget. No actions
are executed and no hypothetical effects are stored. Eru does not infer or
assert causal facts from temporal order. `plan_all()` and the shell's `AND`
goal syntax require multiple goals to hold together in the final state. The
shell can return ranked alternatives using `max-plans=<number>`.
These actions use the canonical reasoning workspace
without translating English; see the
[interactive guide](docs/INTERACTIVE_RUNTIME_GUIDE.md#3a-speak-cbit-directly).
The Python API also supports persisted, caller-prioritized goal agendas,
bounded cost/risk comparison, and explicit replanning against newly supported
facts. Risk is supplied by the caller as additive points; no action is
executed. See [planning and decision-making](docs/DEVELOPER_INTERFACE.md#planning-and-decision-making).
The Python developer API also includes explicit correction feedback,
context-scoped decision outcome summaries, proof-error analysis,
review-only rule/transfer candidates, and prioritized learning-gap reports.
These update auditable workspace records; they do not train a neural model or
silently promote candidates. See
[learning and adaptation](docs/DEVELOPER_INTERFACE.md#learning-and-adaptation).

To build Eru's local Open English WordNet lookup index for broad noun, verb,
adjective, and adverb senses, run:

```bash
.venv/bin/python -m eru.knowledge.lexical_base import-json
```

The browser workbench's **Base lexicon lookup** can then inspect all senses
and noun hypernym paths. The packaged native CBit artifact also covers nouns,
verbs, adjectives, adjective satellites, and adverbs. This lexical reference
is kept separate from asserted world facts; see [the dataset notes](docs/DATASETS.md).
The browser workbench also supports the optional full English ConceptNet
assertion index, with per-assertion attribution and explicit import into the
editable workspace; see [the ConceptNet dataset instructions](docs/DATASETS.md).

These root-level scripts are launchers for the packaged implementations.
Equivalent module commands are:

```bash
python -m eru.tools.demo
python -m eru.runtime.interactive
python -m eru.runtime.conversation_demo
```

Run the optional neural translator playground with:

```bash
python -m eru.neural.test
```

Run its fixed unknown-word evaluation separately with:

```bash
python -m eru.neural.unknown_evaluation
```

Run the broad, diagnostic language-boundary evaluation with:

```bash
python -m eru.neural.massive_evaluation
```

Train the isolated Phase 2 communicative-act classifier from scratch and
evaluate its held-out split with:

```bash
python -m eru.neural.act_experiment
```

Use the trained classifier interactively with:

```bash
python -m eru.neural.act_playground
```

The Phase 2 experiment classifies utterances as ASSERTION, QUESTION, COMMAND,
or OTHER. It is separate from Eru's semantic representation, parser, and
runtime reasoning; see [docs/NEURAL_PHASE_2.md](docs/NEURAL_PHASE_2.md).

The conversation demo stores facts in `conversation.sqlite` by default and
accepts `--database path/to/file.sqlite` to select another SQLite file.
See [USER_MANUAL.md](USER_MANUAL.md) for the user guide and
[docs/INTERACTIVE_RUNTIME_GUIDE.md](docs/INTERACTIVE_RUNTIME_GUIDE.md) for the
interactive and response-layer reference. Run the suite with:

```bash
python -m pytest -q
```

## External domain knowledge

Eru's general reasoning engine can load declarative domain packages containing vocabulary, explicit inference rules, and planning action schemas. These packages describe external environments without hardcoding their mechanics into Eru itself. Loading a package does not assert facts or execute actions. The first package is `domains/minecraft/domain.json`; see [the domain package guide](docs/DOMAIN_PACKAGES.md) for the schema and knowledge-status boundaries.

## Minecraft agent integration

A loopback-only receiver for the Fabric telemetry mod is available through
`python -m eru.runtime.minecraft_agent`. The integrated reasoning console is
available through `python -m eru.runtime.minecraft_reasoning`: it loads the Minecraft domain
package, turns each sample into snapshot-scoped observation evidence, applies
its explicit rules, plans toward explicit CBit goals using registered action
schemas, explains proposed steps, and can execute one separately approved
step before requiring re-observation. Keyboard input is disabled by default.
Use `--domain PATH` to select another package. See [the Minecraft agent guide](docs/MINECRAFT_AGENT.md)
for setup, commands, safety controls, and remaining autonomy limits.

## Architecture

```text
sentence
  -> eru.language        parsing, grammar, morphology, lexical learning
  -> eru.semantics       composed interpretations and extraction boundaries
  -> eru.adapters        explicit conversions between representations
  -> knowledge / retrieval
  -> runtime             discourse, response, and user interfaces
```

The language and semantic layers retain uncertainty rather than turning
unresolved text into an asserted fact. The repository currently has two
knowledge paths: the graph-backed teaching/runtime capabilities and the
SQLite proof-query store. Both persist and retrieve role-preserving CBits;
their legacy triple-pattern inference/query APIs remain conservative and do
not treat a QUAD or PENTA as a triple premise. The canonical in-memory SemanticCore is a separate
knowledge model; its promoter is available as an adapter but is not wired
into either interactive entry point.

The canonical SemanticCore's CBit view supports TRIPLE, QUAD, and PENTA
records. A CBit is stored as one proposition with named arguments: the base
SUBJECT and OBJECT, an optional predicate-dependent component, and an optional
MODIFIER. QUADs contain exactly one optional component; PENTAs contain both.
Predicate definitions can name a predicate's fourth-component role; when no
role is known, the value is retained as `PREDICATE_DEPENDENT` and marked
ambiguous rather than guessed. Existing triple APIs and IDs are unchanged.
See [docs/ERU_BETA_TRIPLES.md](docs/ERU_BETA_TRIPLES.md) for the APIs,
backward-compatibility behavior, and remaining limits of triple-only inference.
For application code, the typed Python developer API is available as
`eru.dev.DeveloperInterface`. The local browser workbench uses this same API;
see [docs/DEVELOPER_INTERFACE.md](docs/DEVELOPER_INTERFACE.md).
The API also exposes evidence-linked quantitative and spatial reasoning:
unit-checked measurements, 2D/3D positions, distance, explicit-threshold
proximity, and axis-aligned region checks. These are bounded services over
supported records, not automatic interpretation of language; see the
[CBIT Rulebook](docs/CBIT_RULEBOOK.md#typed-quantity-and-spatial-reasoning)
for supported units, examples, and limits.

### Output foundation

The project now includes a small output-generation framework in
`eru.runtime.output` that keeps the response model separate from its later
English realization. It contains a structured `ResponseDocument`, a
`ResponseRenderer`, an `OutputRule`/`RuleManager` layer, and an
`OutputPipeline` that validates and records each transformation before and
after application. This is intentionally narrow and extensible: rules are
registered as data + behavior rather than hardcoded into a monolithic text
generator, and the document preserves original text and semantic references
so transformations can be audited or reverted.

Example:

```python
from eru.runtime.output import ResponseBlock, ResponseDocument, OutputRule, OutputPipeline, RuleManager

response = ResponseDocument()
response.add_block(ResponseBlock("claim", "claim", "Alice has an apple."))
rule = OutputRule(
    identifier="insert-before-a",
    description="Insert 1 before lowercase a.",
    kind="text",
    parameters={"target": "a", "insert": "1"},
)
result = OutputPipeline(RuleManager([rule])).apply(response)
print(result.current.render())
# Alice h1as 1an 1apple.
```

The system is intentionally modular: text rules operate on eligible text
segments, structural rules can change ordering or block composition, and the
pipeline keeps a record of validation outcomes so future UI or reasoning
layers can inspect what changed without mutating the original response.

### Package map

```text
eru/
  contracts/             shared query, context, and evidence interfaces
  language/              parser, learned grammars, structure, lexicon,
                         morphology, composition, similarity
  semantics/             interpretation, composition, extraction,
                         comparison, consistency
  knowledge/             canonical/contextual knowledge and query satisfaction
    core/                canonical SemanticCore data model
    graph/               graph facts, relation ontology, bounded inference
    stores/              SQLite fact store and history-oriented memory
  retrieval/             indexes, candidate planning, proof retrieval
                         and evaluation, cold/hot query orchestration
  neural/                optional tiny English ↔ Eru translation experiments
  runtime/               discourse implementation, responses,
                         generation, interactive entry points
  adapters/              graph-to-core and semantic-to-core adapters
  tools/                 demonstrations, capability probe, benchmark

tests/
  language/              parsing and grammar/semantic-composition tests
  semantics/             semantic interpretation and extraction tests
  knowledge/             graph, stores, and canonical-core tests
  retrieval/             indexes, proof, and query tests
  runtime/               discourse, response, and end-to-end tests

docs/
  README.md              documentation index and status guide
  ARCHITECTURE.md        implemented subsystem boundaries
  DEVELOPMENT.md         environment, tests, and entry points
  DATASETS.md            corpus, checkpoint, and local database catalog
  INTERACTIVE_RUNTIME_GUIDE.md  interactive and response-layer reference
  ERU_BETA_TRIPLES.md    canonical knowledge model and CBit behavior
  erumap.md              design notes for the future .erumap format
```

The root launchers (`demo.py`, `interactive.py`, and `conversation_demo.py`)
preserve the familiar commands while implementation modules use package
imports.

The canonical promotion API is
`eru.adapters.semantic_to_core.SemanticCorePromoter`. The earlier
`eru.adapters.semantic_core_adapter` module remains as a compatibility import
for both SemanticCore adapters. Promotion is deliberately conservative: the
canonical `PromotionPolicy` separately checks the acting actor and any optional
approval authority metadata, so a user/system identity and the authority class
used to justify a transition remain explicit and reviewable.

The authority model is intentionally narrow:

- `actor` identifies who performed the approval action.
- `authority` identifies the authority class under which that action was judged valid.
- A policy can allow a subset of actors, a subset of authority labels, or both.
- Promotion still requires evidence and confidence thresholds; a bad actor or an
  unapproved authority class blocks the transition even if the proposition is
  otherwise well supported.

This keeps approval explicit and auditable without conflating the actor doing
an action with the institutional or delegated authority that makes it legitimate.

Revision records can carry optional context and validity intervals. Conflict
summaries use those qualifiers conservatively: claims in disjoint time ranges or
unambiguously different contexts are reported as separate scopes rather than as
definitive contradictions. Concept discovery can propose co-reference candidates from repeated identical
observations through `discover_concepts(...)`; candidates remain separate identities
and are never merged automatically. Graph exploration also offers
`discover_relationships(...)`, which reports shared-neighbor candidates without
creating, inferring, or establishing a relationship claim. predicate usages can be grouped by `discover_predicates(...)` and proposed as
provisional definitions with `propose_predicate_definitions(...)`; no candidate
definition establishes predicate meaning or proposition truth. Structural discoveries
can be converted by `propose_relationship_hypotheses(...)`; these create separate
learning records marked provisional and remain unknown until evidence and approval
are supplied independently. `self_evaluate(...)` audits a conclusion's reasoning
trace and reports whether it follows or whether assessments, cycles, unsupported
premises, low-confidence derivations, or provisional assumptions leave uncertainty.
Learning records can be revised with `revise_learning_record(...)`; revisions
preserve both the prior record and reason for each change in
`learning_revisions(...)` without mutating canonical proposition truth.
The neural boundary is intentionally typed rather than permissive. Corpus translators return symbolic text through `parse_translator_output(...)` or `translate_structured(...)`; malformed acts, missing graphs, and malformed edges are rejected without partial semantic promotion. Canonical triples are CBits, and their immutable proposition IDs are their semantic identity. Collections become inspectable CBytes only when requested as a connected path; `cbyte(...)` returns the shortest path as provenance-bearing traversal steps. `cbranch(...)` constructs a bounded shared-reference neighborhood around a root. Both remain derived structural views and never imply truth. Complete reasoner state can be persisted with `to_dict()` and restored with
`TripleReasoner.from_dict(...)`, including learning records, revision history,
and provisional predicate definitions. Explainability is available through `explainability(...)`, which reports the
assessment, evidence count, derivation provenance, uncertainty, and any
provisional learning assumptions that entered the conclusion.

The approval policy is intentionally conservative at the predicate layer as well:

- `definition_only` (default): approving a predicate definition does not approve
  every proposition using that predicate.
- `dependent_propositions`: the definition can support dependent claims only when
  those claims are separately reviewed under the active promotion policy.
- `explicit_propositions`: each proposition must be promoted individually, even if
  its predicate definition was already approved.

This means predicate learning remains a provisional semantic capability, not an
implicit truth claim. A term can be known enough to represent without becoming
authoritative for every statement built from that term.

The Phase 1 semantic-dataset schema, canonicalization, grading boundaries, and
leakage-safe split contract are documented in
[docs/SEMANTIC_DATASET_PHASE1.md](docs/SEMANTIC_DATASET_PHASE1.md). Dataset
generation is explicit and is not triggered by importing the schema module.

Generate the reproducible Phase 2 semantic corpus explicitly into a new
directory (the command refuses to overwrite an existing output):

```bash
./.venv/bin/python -m eru.knowledge.core.semantic_dataset_generation \
  --output data/eru_semantic_dataset_phase2 \
  --count 20000 \
  --seed 0
```

### Recursive-triple Beta

The canonical SemanticCore also exposes ID-bearing recursive triples for
symbolic inspection and exact-ID queries, plus an opt-in pattern-rule engine
that records derivation provenance. Rules must be supplied explicitly;
embedding a proposition in another triple does not assert or support that
embedded proposition. See [docs/ERU_BETA_TRIPLES.md](docs/ERU_BETA_TRIPLES.md)
for the focused API, examples, and current scope limitations.

See [docs/SEMANTIC_DATASET_PHASE2.md](docs/SEMANTIC_DATASET_PHASE2.md) for
category distributions, output files, validation reports, reproducibility,
and semantic-quality limitations.

## Important boundaries

- `eru.language.lexicon.Lexicon` learns lexical relationships from teaching
  examples. It is distinct from canonical `SemanticCore` Concepts, which
  have explicit IDs and are not lexical entries.
- Canonical `SemanticCore` proposition arguments may refer to Concepts,
  Events, or other Propositions. Proposition references preserve nested
  statement structure; embedding a proposition in a belief, claim, or support
  relation does not itself add evidence for or assert the embedded proposition.
  `SemanticCore.to_dict()` / `from_dict()` preserve these typed references.
- `eru.semantics.semantic.parse_semantic()` produces semantic
  interpretations. `eru.adapters.semantic_core_adapter.SemanticCorePromoter`
  can promote supported propositions to canonical Concepts, Propositions,
  and Evidence. Promotion does not claim objective truth.
- `eru.knowledge.core.triple_rules` supports explicit IF/THEN conditional rules, fixed-point rule runs, provenance-bearing derivations, and conservative nested-pattern matching.
- `eru.knowledge.graph` stores graph-based facts and performs its bounded
  inference. `eru.knowledge.stores.knowledge_store` backs the proof-driven
  conversation path; these are not aliases for SemanticCore.
- `eru.runtime.discourse` holds temporary conversational context. Persistent
  facts and canonical semantic objects live in their respective knowledge
  stores.
- `docs/erumap.md` is a design document only. No `.erumap` reader or writer
  is implemented.
- Approval actors, authority classes, predicate-definition scopes, and conservative contradiction handling are documented in [docs/APPROVAL_CONTRADICTION_POLICY.md](docs/APPROVAL_CONTRADICTION_POLICY.md).
- `eru.neural` is an optional, closed-set language-boundary experiment. It
does not participate in runtime reasoning. Unknown words can be preserved
as unresolved lexical items when a supported structure is recognized.
See [docs/NEURAL_PHASE_3.md](docs/NEURAL_PHASE_3.md) and
[docs/NEURAL_MASSIVE_EVALUATION.md](docs/NEURAL_MASSIVE_EVALUATION.md) for
the unknown-word experiment, broad evaluation, tester commands, and limits.

## Scope

Eru is a constrained prototype, not a general English parser or unrestricted
reasoner. Grammar coverage and proof patterns are intentionally limited.
Unknown, incomplete, or ambiguous interpretations should remain distinct
from negative answers and from unsupported knowledge.


The Minecraft integration now includes conservative, observation-grounded local route previews and guarded one-hop movement. Each hop is translated from world coordinates using camera yaw, requires explicit approval, is capped at 0.25 seconds, and cannot be followed by another hop until fresh telemetry arrives. Unknown blocks remain unsafe. See [Minecraft agent documentation](docs/MINECRAFT_AGENT.md).
