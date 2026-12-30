# Development and testing

Run commands from the repository root. The repository has no package installer
metadata; the optional neural models require the CPU PyTorch dependency listed
in `requirements-neural.txt`.

## Environment

Use an isolated environment. Install optional dependencies only for the subsystem you are working on:

```bash
python3 -m venv .venv

# Optional neural experiments
.venv/bin/python -m pip install -r requirements-neural.txt

# Optional ACE/ERG translation prototype
.venv/bin/python -m pip install -r requirements-translation.txt
```

Core modules use the Python standard library. The ACE/ERG translator also
requires an ACE executable and a separately obtained compiled ERG grammar
image; installing PyDelphin alone does not provide either. The full test suite discovers optional neural tests, but those test modules
skip cleanly when PyTorch is unavailable. Install `requirements-neural.txt`
when working on or validating the neural experiments; it is not required for
the core test suite.

## Tests

Run the full suite:

```bash
.venv/bin/python -m pytest -q
```

The tests use `unittest` cases and can also be discovered through:

```bash
.venv/bin/python -m unittest discover -q
```

There is no repository-wide lint or type-check configuration at present.
Keep static cleanup limited to findings that can be verified against the code
and tests; do not add tooling dependencies as part of routine maintenance.

## Known maintenance boundaries

- The semantic registry, triple reasoner, and bounded reasoning controller
  now keep immutable records in adjacent `*_models.py` modules while retaining
  their historical import paths as compatibility facades. The stateful service
  modules remain substantial; future decomposition should follow cohesive
  responsibilities rather than line counts and must preserve proof/evidence
  behavior.
- `eru/knowledge/core/semantic_dataset.py` remains a large module. Its
  generation, validation, and persistence boundaries should be assessed before
  any split; do not separate code merely to reduce file length.
- `eru.knowledge` exposes a compatibility-preserving lazy public namespace.
  Importing the package alone does not import every knowledge subsystem;
  accessing a public symbol loads its owning module on demand. Keep the
  exported names stable unless a separately reviewed API change is intended.
- The documentation index lists current guides alongside proposals and
  historical experiment reports. A report is not an implementation contract;
  check the code and tests before treating old findings as current behavior.
- `eru/tools/demo.py` is a long, executable walkthrough with embedded
  capability checks. It is not an import-safe library module. Keep it as an
  entry point unless a separate migration is planned for its demonstrations
  and tests.
- `english-wordnet-2025-json/` is indexed through the separate lexical-base
  service. Its provenance and attribution are recorded in
  [DATASETS.md](DATASETS.md) and [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

Run a focused area with a module path, for example:

```bash
.venv/bin/python -m pytest tests/knowledge -q
```

## Entry points

- `python demo.py` or `python -m eru.tools.demo`: fixed demonstration.
- `python interactive.py` or `python -m eru.runtime.interactive`: interactive
  shell.
- `python conversation_demo.py` or
  `python -m eru.runtime.conversation_demo`: proof-driven conversation demo.
  Its default database is the local `conversation.sqlite`; pass
  `--database PATH` to use another database.
- `python -m eru.tools.capability_probe`: read-only capability diagnostic.
- `python -m eru.knowledge.lexical_base import-json`: build the local
  Open English WordNet index; use the `lookup` subcommand to inspect senses.
- `python -m eru.knowledge.native_cbit_dataset`: compile the indexed noun
  taxonomy into the standalone Eru-native CBit dataset.
- `python -m eru.neural.test`: optional neural translator playground.
- `python eru_translate.py SENTENCE --grammar PATH [--ace PATH]`: optional ACE/ERG-backed English-to-CBit draft translator; see [the translation guide](translation/README.md).

## Canonical reasoning workspace

`ReasoningWorkspace` composes the canonical reasoner with separate partial
understanding, rule, comparison, and hypothesis services. Unknown CBit structure
can be preserved without treating it as asserted knowledge:

```python
from eru.knowledge.core.reasoning_workspace import ReasoningWorkspace
from eru.knowledge.core.inference_rules import category_transitivity_rule

workspace = ReasoningWorkspace()
observation = workspace.observe_cbit(
    "ALICE", "GLORP", "BOOK_SPECIFIC",
    fourth_component="CAROL", fourth_role="PARTNER", modifier="PAST",
)
print(observation.understanding.explain())

workspace.promote_text("Every Vorp is a Naru.")
workspace.promote_text("Every Naru is a Keld.")
result = workspace.infer((category_transitivity_rule(predicate="IS_A"),))
assert result.converged
```

`observe_cbit` stores structure only; it does not add evidence. `promote_text`
uses the existing language interpretation and evidence path. Rule builders are
opt-in semantic declarations: no predicate is treated as transitive or
inheritable automatically. `ReasoningWorkspace.to_dict()` and `from_dict()`
round-trip the canonical reasoner and the separate hypothesis registry.

Training, evaluation, dataset generation, and benchmark commands are described
in their focused documents and module help. They may write checkpoint or
dataset artifacts; inspect their arguments before running them.

## Repository hygiene

`.gitignore` excludes Python caches, local virtual environments, and the local
conversation database. The checked-in-style datasets and neural checkpoints
are retained because the current code and experiments use them. No source,
data, or checkpoint files should be removed as cache cleanup without checking
their consumers first.
