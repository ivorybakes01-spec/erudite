# CBit semantic dimensions: exploration findings

This document records a second layer of the CBit structure campaign. The
existing exploration tests examine triple/quad/penta shape, named roles,
modifiers, context, typed data, and arithmetic primitives. This layer examines
what the canonical proposition model stores beyond those slots.

## What the current model represents

The canonical `Proposition` model stores:

- **Polarity**: `POSITIVE`, `NEGATIVE`, or `UNRESOLVED`.
- **Scope**: `INDIVIDUAL`, `KIND`, or `UNRESOLVED`.
- **Quantification**: `NONE`, `GENERIC`, `EVERY`, `SOME`, `NO`, or
  `UNRESOLVED`.
- **Context** and optional typed `DATA`.
- Role-labelled arguments.

These are proposition-level dimensions. They do not create extra universal
semantic slots in the CBit relation.

## What the tests establish

`tests/knowledge/test_cbit_semantic_dimensions.py` checks that:

1. Role labels determine argument meaning; argument insertion order does not
   change identity.
2. Predicate, polarity, scope, quantification, context, and typed data are
   each preserved as part of canonical statement identity.
3. Evidence occurrences attach to a statement and do not create a new
   statement identity.
4. Supporting evidence for a negative proposition does not make its polarity
   positive.
5. Challenging evidence for a positive proposition does not make its polarity
   negative.
6. A proposition can have both supporting and challenging evidence and retain
   its original content polarity.
7. Unresolved dimensions are not silently normalized into resolved values.

These tests examine representation and evidence bookkeeping. They do not
establish that the reasoner implements full quantified logic.

## Important input-surface limitation

The current `CBitInput` and tuple-conversation surface does not expose all
polarity, scope, and quantification values as explicit input controls. The
new tests construct propositions directly through the semantic core.

That distinction matters: a field existing in the canonical model is not
proof that users can currently express it through the CBit conversation
format, nor that inference rules interpret it.

## Quantifier semantics are not yet established

Do not infer complete logic from the presence of enum values:

- `EVERY` must not silently imply that at least one instance exists.
- `SOME` must not be converted into a numeric count.
- `NO` must remain distinct from an unresolved or missing claim.
- `GENERIC` must not be treated as `EVERY`.
- Quantified claims need explicit variable binding, scope handling, and
  counterexample behavior before they can drive inference.

No quantified inference rules or surface syntax are added by this test batch.

## Polarity and evidence are independent axes

Polarity describes the proposition being represented. Evidence stance
(`SUPPORTS` or `CHALLENGES`) describes how one source bears on that
proposition. A source can support the proposition that something is not true;
a source can challenge a proposition that something is true. Conflating these
axes would erase useful information.

## Current design direction

Keep these layers distinct:

- CBit relation structure: subject, predicate, object, and at most one
  predicate-dependent fourth semantic role.
- CBit qualifiers: modifier, frequency, prevalence, and typed data.
- Proposition-level dimensions: polarity, scope, quantification, context.
- Evidence and derivation: source occurrences, support/challenge, premises,
  rules, and proof traces.

Do not add a new surface syntax or inference rule just to make the model look
more expressive. First define the semantics, then add tests that demonstrate
both valid inference and required refusal cases.
