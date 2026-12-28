# External domain knowledge packages

Eru's general reasoner and an external environment's domain knowledge are
separate components.

- **Eru's reasoner** supplies general evidence handling, CBit representation,
  rule execution, explanation, bounded planning, and uncertainty handling.
- **A domain package** supplies the vocabulary, explicit domain rules, and
  action schemas needed to reason inside one environment.
- **An adapter** converts external observations into evidence using the
  vocabulary defined by the package, and converts approved plans into
  environment-specific operations.

A package is declarative JSON. Loading it does not execute code, assert facts,
promote anything to truth, or perform actions. Facts still need evidence from
an observation or an authorized assertion. Inference rules run only over
supported premises and retain their derivation provenance. Action schemas are
hypothetical models; they do not prove that an action is currently possible.

## Package format, schema version 1

A package contains:

- `schema_version`: currently `1`.
- `id`, `name`, `version`, and `description`.
- `concepts`: stable uppercase identifiers with descriptions and optional
  kinds.
- `predicates`: uppercase predicate names, descriptions, named roles, and an
  optional predicate-dependent fourth component role.
- `rules`: serialized `TripleRule` definitions with explicit premises,
  conclusion, safety class, and optional exceptions.
- `actions`: serialized `ActionSchema` definitions with preconditions,
  add effects, delete effects, and costs.

Rules and actions may reference only predicates declared by that package.
Duplicate concept, predicate, rule, and action identifiers are rejected.
Unknown top-level fields and unsupported schema versions are rejected rather
than silently ignored.

Example Python use:

```python
from eru.domains import DomainPackage, DomainRegistry

package = DomainPackage.load("domains/minecraft/domain.json")
registry = DomainRegistry()
registry.register(package)

print(registry.get("minecraft").summary())
```

A package may be loaded independently of any game or runtime. Its rules can
be applied to a reasoner with Eru's existing `TripleRuleEngine`; its action
schemas can be supplied to Eru's existing bounded planner.

## Initial Minecraft package

`domains/minecraft/domain.json` is the first package. It defines the
vocabulary currently emitted by the Minecraft observation adapter and one
conservative rule: an entity is marked visible by type only when the same
sample contains both its position and type reports.

The package deliberately contains no general movement, mining, crafting, or
combat actions yet. The current telemetry does not provide enough validated
mechanics and safety conditions to model those actions reliably. Adding an
action schema is a knowledge claim about its preconditions and effects, not
merely a keyboard binding.

Launch the Minecraft console from the repository root:

```bash
.venv/bin/python -m eru.runtime.minecraft_reasoning
```

The console loads `domains/minecraft/domain.json` by default. Use
`--domain PATH` to load another package. The `domain` command prints the
loaded package vocabulary; `actions` lists its planning actions and any
operator-added actions.

## Knowledge status and learning boundary

A domain package describes a model. It does not automatically make that model
correct. Keep these categories separate:

1. **Declared knowledge** — what the package author says the environment's
   vocabulary, rules, and action models are.
2. **Observed evidence** — what an adapter actually measured, with source,
   timestamp, and context.
3. **Derived conclusions** — what follows from supported evidence and explicit
   rules, with a trace back to premises.
4. **Provisional candidates** — possible rules or action models awaiting
   review; these are not included as executable rules or actions by default.
5. **Approved knowledge** — declarations or candidates explicitly reviewed
   under the project's authority policy.

A future package-learning workflow should propose edits and test them against
counterexamples; it must not silently rewrite a package or promote a hypothesis
to an established fact.

## Current limitations

- Version 1 is JSON-only and has no plugin/code execution hooks.
- Vocabulary definitions are descriptive metadata; they are not yet a universal
  ontology or an automatic natural-language understanding layer.
- Domain packages are loaded by callers; there is not yet a global discovery
  service or dependency resolver.
- A package's action schemas still need a separate adapter binding before any
  external input can be sent.
- The Minecraft package is intentionally an initial telemetry vocabulary, not
  a complete Minecraft simulation or strategy guide.
