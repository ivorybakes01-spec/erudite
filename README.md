# Eru

Eru is an inspectable symbolic-reasoning prototype. It represents claims,
evidence, rules, uncertainty, and derivations explicitly so that conclusions
can be examined rather than accepted as opaque predictions.

The repository contains several related but distinct systems: the canonical
knowledge model, graph and SQLite knowledge paths, language and semantic
experiments, optional neural language experiments, and runtime interfaces.
They are not all wired into one unrestricted natural-language assistant.

## Quick start

Run the basic demonstrations from the repository root:

```bash
python demo.py
python interactive.py
python conversation_demo.py
```

Launch the local reasoning workbench:

```bash
.venv/bin/python -m eru.dev.ui
```

Then open <http://127.0.0.1:8765>. The workbench is loopback-bound and
autosaves to `data/eru_workbench_workspace.json`; use `--workspace PATH` to
select another snapshot.

Run the test suite:

```bash
.venv/bin/python -m pytest -q
```

See [the development guide](docs/DEVELOPMENT.md) for environment setup,
optional dependencies, and focused test commands.

## Architecture at a glance

```text
CBit message envelope
  -> CBit-native CognitiveRuntime dispatch
  -> existing conversation / learning / agency / mathematics / reasoning services
  -> shared reasoning-cycle and pre-output review
  -> CBit response + optional English readback
```

Main package ownership:

| Package | Responsibility |
| --- | --- |
| `eru/language` | Grammar, lexical learning, morphology, and language structure |
| `eru/semantics` | Semantic interpretation and composition |
| `eru/translation` | Separate ACE/ERG-to-CBit transfer experiment |
| `eru/adapters` | Explicit conversions between representations |
| `eru/knowledge/core` | Canonical SemanticCore and reasoning services |
| `eru/knowledge/graph` | Graph-backed facts and bounded inference |
| `eru/knowledge/stores` | SQLite-backed knowledge and history |
| `eru/retrieval` | Indexes, proof retrieval, and query evaluation |
| `eru/runtime` | Discourse, reasoning orchestration, responses, and interfaces |
| `eru/neural` | Optional neural experiments; not the authority for canonical truth |
| `eru/tools` | Demonstrations, diagnostics, and benchmarks |

For the detailed package relationships and known dependency seams, see
[Architecture](docs/ARCHITECTURE.md).

## Important reasoning boundaries

- Evidence is not automatically truth. Claims, evidence, derivations,
  challenges, approvals, and revisions remain separately inspectable.
- Unknown, incomplete, ambiguous, and contradicted states are not interchangeable.
- A CBit is one proposition with role-preserving arguments. TRIPLE, QUAD, and
  PENTA structures are not silently projected into one another.
- The canonical SemanticCore, graph-backed runtime, and SQLite proof-query
  store are distinct knowledge paths. They must not be treated as aliases.
- Rules are explicit. Co-occurrence, temporal order, or structural discovery
  does not silently establish a causal or general rule.
- Learned patterns and hypotheses remain provisional until the required
  review and approval steps occur.
- Planning and scenario exploration are proposal-only unless an explicitly
  authorized environment adapter is used. Hypothetical effects are not stored
  as observed facts.
- Language interpretation and reasoning are separate responsibilities.
  Translation output is not evidence of truth and must cross a validated
  adapter boundary before it can affect canonical knowledge.

The canonical CBit model and supported inference behavior are described in
[the CBit rulebook](docs/CBIT_RULEBOOK.md) and
[the recursive-propositions reference](docs/ERU_BETA_TRIPLES.md).

## Optional components

Build the local Open English WordNet index:

```bash
.venv/bin/python -m eru.knowledge.lexical_base import-json
```

The workbench can also use an optional ConceptNet assertion index. Dataset
sources, setup, and provenance are documented in
[Datasets](docs/DATASETS.md).

The optional neural translator experiments can be run separately:

```bash
python -m eru.neural.test
python -m eru.neural.unknown_evaluation
python -m eru.neural.massive_evaluation
```

The optional ACE/ERG transfer prototype has its own dependencies and external
grammar requirements. It is not the same pipeline as the existing
`eru.language` / `eru.semantics` path. See
[the translation documentation](docs/translation/README.md).

## Documentation

Start with the [documentation index](docs/README.md). It separates current
implementation guides and specifications from proposals, audits, and
historical experiment reports.

- [Conversation guide](docs/HOW_TO_TALK_TO_ERU.md) — practical CBit-first instructions for talking to Eru.
- [Unified cognitive runtime](docs/COGNITIVE_RUNTIME.md) — CBit dispatch, service orchestration, shared review, and current boundaries.
- [User manual](USER_MANUAL.md)
- [Interactive runtime guide](docs/INTERACTIVE_RUNTIME_GUIDE.md)
- [Workbench guide](docs/WORKBENCH_USER_GUIDE.md)
- [Developer interface](docs/DEVELOPER_INTERFACE.md)
- [Development and testing](docs/DEVELOPMENT.md)
- [Architecture](docs/ARCHITECTURE.md)

## Scope

Eru is a constrained prototype, not a general English parser or unrestricted
reasoner. Grammar coverage, knowledge sources, and proof patterns have defined
limits. Unsupported or ambiguous input should remain unresolved rather than
being converted into a confident claim.
