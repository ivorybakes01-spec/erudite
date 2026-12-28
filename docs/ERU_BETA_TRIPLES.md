# Eru Beta: Recursive Propositions and CBits

This Beta slice provides an ID-bearing subject-predicate-object API on top of
the canonical `SemanticCore` proposition registry. It is an additive API, not
a second statement store and not a replacement for the language parser or
graph-backed runtime.

The same registry now exposes CBits of exactly three supported sizes:

- **TRIPLE**: entity, predicate, entity.
- **QUAD**: entity, predicate, entity, and exactly one modifier or
  predicate-dependent semantic component.
- **PENTA**: entity, predicate, entity, predicate-dependent component,
  modifier, in that order.

The CBit wrapper is a validated view over a single canonical proposition;
it adds no IDs, storage rows, padding, or parallel event object. Existing
`Triple`/`create_triple()` APIs remain two-argument views with their original
IDs. Component roles are persisted as named arguments and nested CBit
references continue to target the whole proposition ID.

The public Beta types are also exported from `eru.knowledge` for convenient
imports; the implementation remains in `eru.knowledge.core`.

## Create and inspect triples

```python
from eru.knowledge.core.triple_reasoner import TripleReasoner

eru = TripleReasoner()
alice = eru.entity("Alice")
mars = eru.entity("Mars")
life = eru.entity("Life")

fact = eru.create_triple(mars, "HAS", life)
belief = eru.create_triple(alice, "BELIEVES", fact)

assert belief.object == fact.id
view = eru.inspect(belief.id)
assert view.predicate == "BELIEVES"
assert view.object.id == fact.id
assert view.object.predicate == "HAS"
```

Subjects and objects may be concepts, events, propositions, or their typed IDs.
Using a proposition as an argument preserves its exact ID as a reference.
Predicates are open strings; this API does not require each predicate to be
registered before a triple can be created.

`SemanticCore.create_triple()` and `Triple` are the corresponding low-level
API and view. `SemanticCore.create_cbit()` and `CBit` provide the extended
shape. They use the same IDs, canonical proposition registry, and snapshot
serialization as the rest of `SemanticCore`.

## Create and inspect CBits

```python
paint = eru.entity("Alice")
canvas = eru.entity("Canvas")
blue = eru.entity("Blue")
past = eru.entity("Past")
eru.register_predicate_definition("PAINT", fourth_component_role="RESULT_COLOR")

fact = eru.create_cbit(
    paint,
    "PAINT",
    canvas,
    fourth_component=blue,
    modifier=past,
)
assert fact.size.value == "PENTA"
assert [component.role for component in fact.components] == [
    "SUBJECT", "PREDICATE", "OBJECT", "RESULT_COLOR", "MODIFIER",
]
```

The optional `fourth_component_role` on a predicate definition supplies the
predicate-specific role. Without it (or an explicit `fourth_role` on
`create_cbit()`), the component is stored with role `PREDICATE_DEPENDENT` and
`fourth_role_ambiguous` is true. No universal entity interpretation is
assumed. `modifier` is always distinct and follows the fourth component.
`query_cbits()` can retrieve whole CBits by size, predicate, component
referent, or role. `inspect()` exposes the ordered component references while
keeping the complete CBit under one proposition ID.

## Storage is not assertion

Creating an inner proposition is necessary to reference its ID, but neither
creating it nor embedding it under `BELIEVES`, `CLAIMS`, `SUPPORTS`, or another
predicate adds evidence to it. Its assessment remains `UNKNOWN` unless evidence
or a derivation is explicitly attached to that exact proposition:

```python
from eru.knowledge.core.semantic_core import EvidenceStance

eru.add_evidence(
    belief.id,
    EvidenceStance.SUPPORTS,
    "source",
    0.9,
)
```

That evidence targets `belief`; it does not support `fact`. Use
`eru.query(..., supported_only=True)` to select propositions whose assessment
is supported or inferred. The default query returns stored triple-shaped
propositions, including embedded content, because those structures must remain
inspectable.

`inspect()` recursively expands proposition-valued objects. `query()` performs
exact referent-ID and predicate matching. `connections()` includes
role-labelled links among components while retaining the same source CBit ID;
it does not assert pairwise facts. The triple rule engine deliberately matches
only TRIPLEs, so a QUAD/PENTA is not silently treated as a triple premise.

Snapshots before this extension remain readable. CBit sizes are derived from
the existing named `SUBJECT`/`OBJECT` arguments plus optional named semantic
and modifier arguments; no old proposition IDs or references are rewritten.
The graph-backed parser, teaching graph, replay-based MemoryStore, and SQLite
store also retain role-labelled CBits. Their old triple-pattern query and
inference operations remain triple-only; use the explicit CBit query methods
to retrieve extended structures. Existing SQLite databases are upgraded
additively by creating CBit tables; the old `facts` and `negative_facts`
tables are left intact and are never reinterpreted.

## Compare propositions

`compare(first_id, second_id)` distinguishes proposition identity from content
and ignores attached evidence or derivations when comparing structure:

```python
comparison = eru.compare(first.id, second.id)
if not comparison.same_structure:
    for difference in comparison.differences:
        print(difference.path, difference.first_value, difference.second_value)
```

Comparison includes predicate, argument roles and referent identity, polarity,
scope, and quantification. Proposition-valued arguments are compared
recursively, so the report identifies a difference inside a nested statement.
Entity and event references are identity-based; labels alone do not make two
different referents equivalent. This API compares propositions in the same
`SemanticCore`; cross-core identity mapping is not inferred.

## Explore connected triples

The structural `connections()` and `walk()` operations support exploring
connected triples and shared referents without asserting anything new:

```python
for visit in eru.walk(cat.id, max_depth=3, supported_only=True):
    print(visit.referent_id, visit.depth)
    for step in visit.path:
        print(step.triple_id, step.predicate, step.from_role, step.to_role)
```

`walk()` is breadth-first, returns each referent once at its shortest discovered
path, and preserves each step's triple ID, predicate, endpoint roles, and
assessment. By default it traverses stored structure regardless of epistemic
status; `supported_only=True` restricts edges to supported or inferred
propositions. It does not derive conclusions. A nested proposition remains an
ID endpoint rather than being flattened into its parent's relation. Use
`inspect()` or start a separate traversal from that proposition's ID to
examine it.

## Find potential conflicts

The system does not guess which open-ended predicates are opposites. Supply
predicate pairs explicitly to retrieve claims with the same subject and object:

```python
conflicts = eru.find_potential_conflicts(
    {"OWNS": "DOES_NOT_OWN"},
)
```

Each `PotentialConflict` retains both proposition IDs, predicate names,
assessments, and evidence. The method does not delete, merge, or change either
claim, nor does it set either claim's assessment to `CONFLICTING`. It reports a
structural candidate only: conflict detection remains triple-pattern based and
does not compare CBit modifiers or adjudicate differences by time, context, or
perspective. `supported_only=True` restricts candidates to propositions
with support or derivations; otherwise structurally matching stored triples
are returned even when their assessment is `UNKNOWN`.

For an evidence-aware view of the same candidate data, use
`conflict_summary()` to count support-vs-challenge evidence without converting a
structural mismatch into a definitive contradiction:

```python
summary = eru.conflict_summary({"OWNS": "DOES_NOT_OWN"})
assert summary[0].status == "EVIDENCE_CONFLICT"
```

## Explicit recursive rules

Use `TripleRuleEngine.match()` for structural relationship matching without
applying a rule or creating a conclusion:

```python
matches = TripleRuleEngine(eru).match(
    TriplePattern(Variable("who"), "FLORPULATES", Variable("what")),
)
for match in matches:
    print(match.triple_id, match.binding("who"), match.binding("what"))
```

Matching works with unfamiliar predicates and nested patterns. It is
structural only: by default, stored propositions are included regardless of
assessment. Pass `supported_only=True` to restrict matches to supported or
inferred propositions. Reusing the same `Variable` enforces identical referent
IDs across pattern positions. A match does not assert, support, or derive
anything.

Use `substitute()` to fill a pattern with known referent IDs and store the
resulting structure:

```python
statement = TripleRuleEngine(eru).substitute(
    TriplePattern(Variable("person"), "OWNS", Variable("object")),
    {"person": alice.id, "object": bicycle.id},
)
```

Every variable must have a binding, extra bindings are rejected, and all
bindings and literal IDs (including those nested inside patterns) must already
exist in the core. Nested patterns are materialized as propositions and the
outer statement refers to their canonical IDs. Substitution adds no evidence
or derivation; if the same canonical proposition already exists, the core
returns that existing proposition and its existing epistemic status.

The rule engine performs only caller-supplied inference. It has no built-in
assumptions about predicate meaning. Premise patterns match against propositions
that are explicitly supported or previously inferred; a nested proposition is
not independently eligible as a premise merely because another triple refers
to it. Nested patterns may inspect the structure of a supported premise.

## Learn predicate usage without asserting truth

Use `learn_predicate()` to record an observed pattern as a provisional
predicate definition without creating evidence or upgrading the proposition to
an established fact:

```python
example = eru.learn_predicate(
    "OWNS",
    source="observed examples",
    notes="candidate relationship pattern",
)
assert example.status == "PROVISIONAL"
assert example.examples
```

When `examples` is omitted, the method inspects the existing triples with that
predicate and produces a provisional definition from their subject/object
structure. It does not attach evidence to those triples or promote them into a
higher epistemic state.

```python
from eru.knowledge.core.semantic_core import EvidenceStance
from eru.knowledge.core.triple_rules import (
    TriplePattern,
    TripleRule,
    TripleRuleEngine,
    Variable,
)

cat = eru.entity("Cat")
animal = eru.entity("Animal")
can_breathe = eru.entity("Can_Breathe")
is_a = eru.create_triple(cat, "IS_A", animal)
animal_breathes = eru.create_triple(animal, "CAN", can_breathe)
eru.add_evidence(is_a.id, EvidenceStance.SUPPORTS, "source A", 0.9)
eru.add_evidence(animal_breathes.id, EvidenceStance.SUPPORTS, "source B", 0.9)

x, kind, ability = Variable("x"), Variable("kind"), Variable("ability")
inherit_ability = TripleRule(
    "inherit ability across IS_A",
    (
        TriplePattern(x, "IS_A", kind),
        TriplePattern(kind, "CAN", ability),
    ),
    TriplePattern(x, "CAN", ability),
)
results = TripleRuleEngine(eru).apply(inherit_ability)
```

Each conclusion is recorded with its exact premise IDs as a derivation. Applying
the same rule with the same premises does not duplicate that derivation.
Recursive patterns can match a proposition-valued object and preserve its
original ID in the conclusion. This is not a default semantic rule: the caller
chooses the rule, and a derived outer proposition does not automatically add
evidence to a nested proposition.

`TripleRuleEngine.run((rule_a, rule_b), max_rounds=100)` performs ordered
forward-chaining passes until a pass adds no new derivations. Rules later in a
pass may use results from earlier rules in that pass, so rule ordering is
explicit and reproducible. The run result includes the number of passes,
new inferences, and a `converged` flag. If the round limit is reached, it
returns `converged=False`; any conclusions already derived remain in the core
with their provenance. This bound is important because recursive rules can
construct an unbounded sequence of nested propositions.

## Explain an inference

`eru.explain(triple_id)` returns a read-only `ReasoningTrace` containing the
statement structure, direct evidence, and every recorded derivation. Each
derivation includes its rule name, confidence, and recursively expanded premise
traces, so the exact evidence supporting a multi-step conclusion remains
inspectable:

```python
trace = eru.explain(results[0].conclusion.id)
for derivation in trace.derivations:
    print(derivation.rule)
    for premise in derivation.premises:
        print(premise.proposition_id, premise.evidence)
```

The trace reports stored provenance; it does not independently validate
whether a caller-defined rule is sound. If a derivation path repeats a
proposition ID, that node is returned with `cycle=True` and no further
expansion, preventing infinite recursion.

`self_evaluate(proposition_id)` checks whether at least one complete proof
path supports the conclusion. Multiple derivations are alternatives, not a
requirement that every recorded path be valid: one complete path is sufficient,
while a cycle, unsupported premise, low/unknown-confidence derivation, or
provisional learning assumption blocks that path. A derivation with no
premises is not accepted as a proof. The full explanation still displays
alternative derivations so weaker or invalid paths remain inspectable.

No automatic predicate learning, contradiction resolution, rule discovery,
natural-language translation, or unconfigured inference is implemented in
this Beta slice.

## Serialization

Persist snapshots with `SemanticCore.to_dict()` and restore them with
`SemanticCore.from_dict()`. Nested references retain their IDs and are resolved
through the same core:

```python
from eru.knowledge.core.semantic_core import SemanticCore
from eru.knowledge.core.triple_reasoner import TripleReasoner

restored = TripleReasoner(SemanticCore.from_dict(eru.core.to_dict()))
restored_belief = restored.inspect(belief.id)
```

The current model is in-memory; this snapshot interface is serialization, not
a durable database or concurrent multi-process store.

## Validation

Run the focused tests:

```bash
./.venv/bin/python -m unittest tests.knowledge.test_triple_reasoner -q
```

The tests cover identity, recursive inspection, arbitrary depth, query
filtering, evidence boundaries, open predicates, snapshot round trips,
proposition comparison, connected-triple traversal, explicit recursive rules with derivation
provenance, rule chaining, and non-convergence reporting. They also verify
trace-to-evidence traversal and cycle-safe explanation.
