# General World Knowledge Foundation

Eru now has a broad, deterministic starter catalog in
`eru.knowledge.core.general_knowledge`.

## Contents

The first release contains more than 300 atomic claims across:

- logic, arguments, evidence, and scientific method;
- mathematics, geometry, statistics, and probability;
- physics, mechanics, energy, waves, electricity, and thermodynamics;
- chemistry, atoms, bonding, reactions, and materials;
- biology, cells, genetics, evolution, and ecology;
- human anatomy and physiology;
- Earth science, weather, climate, and oceans;
- astronomy and the Solar System;
- geography, maps, coordinates, and settlements;
- computing, software, networking, and security;
- engineering, structures, machines, sensors, and materials;
- economics, civics, institutions, and communication;
- everyday objects, materials, and physical phenomena;
- time, space, systems, and causal reasoning.

This complements rather than duplicates the much larger Open English WordNet
CBit dataset. WordNet supplies lexical senses and lexical relationships;
this catalog supplies selected general-world propositions.

## Representation

Each entry is one atomic proposition encoded as a CBit input. Related claims
are separate propositions. The dataset does not cram unrelated attributes,
conditions, or events into one CBit. Where an additional predicate-dependent
role is genuinely needed, it is represented explicitly; otherwise the simplest
adequate form is used.

A complicated explanation may require several linked propositions. The catalog
does not invent a hidden event object or flatten a multi-part explanation into
an overloaded CBit.

## Loading

```python
from eru.dev.interface import DeveloperInterface
from eru.knowledge.core.general_knowledge import apply_general_knowledge

interface = DeveloperInterface()
report = apply_general_knowledge(interface)

print(report.total_entries)
print(report.domain_counts)
```

An optional context can scope the imported propositions:

```python
report = apply_general_knowledge(interface, context="science-classroom")
```

The loader is idempotent for the same interface, source, and context. Its
report lists proposition IDs, evidence IDs, and per-domain counts.

## Epistemic boundary

Importing this catalog adds **testimony evidence** from the named curated
source. It does not:

- establish or promote any proposition;
- install executable inference rules;
- infer additional facts;
- turn a definition into a physical-world observation;
- treat the catalog's source confidence as a calibrated probability of truth.

The catalog is an initial reference set, not an unquestionable authority.
Entries may be challenged, revised, scoped, or replaced through the existing
evidence and approval workflows. A proposition should only be used as a
supported premise when Eru's ordinary evidence and status checks permit it.

The source description is intentionally explicit: these are manually curated
introductory statements and need source-specific review before being treated as
established knowledge. The next expansion should add traceable source records
and more specialized subject matter, not silently promote this starter set.
