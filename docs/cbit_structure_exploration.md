# CBit structure exploration campaign

## Purpose

This campaign uses tests to learn what CBit structure should express. It is not
a benchmark of natural-language understanding: all inputs are explicit CBit
structures or typed Python values, and user-facing English is a separate
realization layer.

The tests expose distinctions that must survive parsing, canonical storage,
matching, arithmetic, and proof construction.

## Current structure map

| Concern | Current representation | What the tests establish |
|---|---|---|
| Basic proposition | SUBJECT, PREDICATE, OBJECT | A triple is the baseline. |
| Predicate-dependent participant/detail | One named fourth role | Roles such as RECIPIENT remain explicit rather than receiving a universal meaning. |
| Modifier | Separate MODIFIER component | A modifier is not a predicate-dependent role. |
| Combined detail and modifier | Fourth role + MODIFIER | This produces a five-component CBit. |
| Frequency / prevalence | Separate qualifiers | These are distinct from modifiers and each other. |
| Context | Context field | Matching can be context-scoped. |
| Typed literal payload | DATA annotation | Numeric/formula/point payload is separate from proposition slots. |
| Shared proposition | Fourth component containing a simple triple | A proposition can be referenced structurally without flattening it. |
| Evidence and truth | Evidence attached to a canonical proposition | Parsing or observing a CBit does not establish its truth. |

## Arithmetic findings to test

There are already two relevant capabilities:

1. `structured_data` validates and evaluates explicit arithmetic equations using supplied variable values.
2. `quantitative_reasoning` adds, subtracts, compares, and takes ratios of evidence-linked `QuantityMeasurement` values with compatible units.

These are useful foundations, but they are not yet a complete symbolic
relationship solver. The current evaluator treats `=` as equality, not assignment. For example,
`3 * JOHN_COUNT = 18` can be evaluated when `JOHN_COUNT` is supplied. A
symbolic relation such as `SUSIE_COUNT = 3 * JOHN_COUNT` is not an assignment
statement in this evaluator: it requires values for both variables to evaluate.
Neither form currently retrieves John's measurement from a CBit, binds it to
`JOHN_COUNT`, derives and stores Susie's measurement, attaches a proof to the
derived claim, or answers a CBit query through the conversation loop.

Therefore the John/Susie scenario must not be marked solved merely because
the standalone equality evaluator can verify that 3 × 6 = 18.

## Test groups

### 1. Shape and role tests
- Triple baseline.
- Quad with one named predicate-dependent role.
- Penta with a named role and modifier.
- Modifier-only structure.
- Ambiguous unlabelled fourth component.
- Shared-proposition fourth component.
- Duplicate/reserved roles and illegal combinations.

### 2. Meaning-preservation tests
- Context remains separate from proposition slots.
- Frequency and prevalence remain distinct.
- DATA does not consume a semantic slot.
- Repeated entity labels reuse referent identity.
- Identical proposition content reuses one canonical proposition ID.
- A meaningful component change changes proposition identity.
- Formatting and reparsing preserve role assignments.

### 3. Query-boundary tests
- Open slots retrieve matching propositions.
- Context-scoped queries do not leak across contexts.
- Unknown remains distinct from false.
- Exact proposition checks remain distinct from value retrieval.
- Unsupported query shapes are rejected rather than guessed.

### 4. Typed quantitative tests
- Exact arithmetic with explicit variable bindings.
- Missing variables remain missing.
- Addition/subtraction/ratio/comparison.
- Unit conversion and dimension mismatch.
- Zero denominator.
- Formula storage does not itself assert variable values.
- Future integration tests must verify measurement-to-variable binding, derived-measurement provenance, and proof traces.

### 5. Inference safety tests
- QUAD/PENTA are not silently projected into triples.
- Predicate names alone do not trigger arithmetic.
- A relationship is not treated as an operation unless the operation and its operands are structurally represented.
- A computed value is not automatically promoted to established truth.
- Derived answers retain premise and rule provenance.
- Contradictions and missing inputs remain visible.

## Reading the results

A passing parser test means only that a structure can be represented. It
does not mean Eru understands the predicate's meaning.

A passing arithmetic-unit test means only that the arithmetic primitive works.
It does not mean the conversation engine can connect stored CBits to operands.

A future end-to-end test is complete only when it checks:

1. CBit input structure and role assignments.
2. Canonical proposition identity and typed measurements.
3. Evidence supporting each input value.
4. The explicit operation and its operands.
5. The derived result and a derivation referencing its premises.
6. A query that retrieves the derived value.
7. Simple-English output that states only what the proof supports.
8. No mutation of established truth unless authorized promotion occurs.

## Important design constraint

Do not solve individual examples by adding increasingly long predicate names
such as `HAS_THREE_TIMES_AS_MANY_APPLES_AS`. A relation should identify its
participants and typed operands; the operation should be explicit and reusable.
Do not commit to a new surface syntax until test results reveal which existing
contracts are reusable and which semantic gaps are real.