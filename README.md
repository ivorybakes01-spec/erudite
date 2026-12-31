# Eru

Eru is an inspectable symbolic-reasoning project. It represents claims,
evidence, rules, uncertainty, and derivations explicitly so that conclusions
can be examined rather than accepted as opaque predictions.

The repository contains related systems at different stages of integration.
Passing component tests does not mean every component is available through one
finished end-user application.

## Quick start — current demonstrations

Run the existing repository demonstrations from the root:

```bash
python demo.py
python interactive.py
python conversation_demo.py
```

These are legacy demonstrations of different project paths. They are not the
finished ERUDITE-ver-B1 application, and some accept ordinary English input.
The intended B1 user communication protocol is CBit-only.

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

## Documentation

**General users should start here:**

- [General User Manual](USER_MANUAL.md) — plain-language explanations, rules,
  examples, FAQ, and troubleshooting.
- [Everyday Examples](docs/USER_EXAMPLES.md) — practical CBit examples.
- [B1 Readiness Audit](docs/B1_READINESS_AUDIT.md) — implemented components
  and integration gaps.

**Developers and contributors:**

- [Documentation index](docs/README.md)
- [CBit rulebook](docs/CBIT_RULEBOOK.md)
- [CBit dialogue protocol](docs/CBIT_DIALOGUE_PROTOCOL_V1.md)
- [Development and testing](docs/DEVELOPMENT.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Developer interface](docs/DEVELOPER_INTERFACE.md)

## Important reasoning boundaries

- Evidence is not automatically truth.
- Unknown, incomplete, ambiguous, and contradicted states are distinct.
- CBit structures retain their role-bearing components; no silent projection.
- Rules are explicit. Co-occurrence or temporal order does not silently
  establish causation or a universal rule.
- Hypotheses remain provisional until the required review and approval steps.
- Memory preserves provenance and does not automatically establish truth.
- Planning is proposal-only unless an explicitly authorised adapter is used.
- The core agent must remain independent of any one environment.

## Scope

Eru is an evolving system, not yet a finished unrestricted assistant. The B1
release goal is one coherent, documented application that communicates through
CBit, integrates the core reasoning and memory systems, and exposes supported
agent capabilities with clear boundaries. See the [B1 readiness audit](docs/B1_READINESS_AUDIT.md).
