# CBit Mathematical Derivation v1

## Purpose

CBit Mathematical Derivation v1 connects the existing evidence-checked CBit calculator to SemanticCore's derivation registry.

A successful calculation now produces a canonical result proposition represented as a CBit:

`(PROBLEM HAS_MATHEMATICAL_RESULT MATHEMATICAL_RESULT DATA=MATHEMATICAL_RESULT:{...})`

This is a domain predicate convention and typed payload. It does not alter the core CBit grammar.

## Provenance and epistemic state

The result payload records:
- the relationship CBit ID;
- the relationship selected by that CBit;
- the operation selected from the explicit relationship;
- every operand CBit ID;
- each operand proposition ID and supporting evidence ID;
- operand roles, values, and units;
- the result and result unit;
- the calculator expression, variables, ordered operations, and replay result.

A SemanticCore derivation links the result proposition to the relationship CBit and every operand CBit. The rule identifier is `CBIT_MATHEMATICAL_REASONER_V1:<RELATIONSHIP>`.

The result has no fabricated direct evidence. SemanticCore therefore assesses it as `INFERRED`, not `SUPPORTED`. A newly created result receives the explicit `PROVISIONAL` knowledge status. It is never automatically promoted to `ESTABLISHED`; user adjudication remains separate.

## Verification

`DerivedCBitMathematicalResult.verify(core)`:
1. re-runs the original CBit mathematical reasoning against current evidence;
2. checks the result CBit and exact stored payload;
3. checks the derivation conclusion and complete premise list;
4. confirms the result remains assessed as inferred.

If supporting evidence is retracted or a premise no longer supports the calculation, replay fails. A new derivation attempt is refused until the inputs are valid again.

Repeated derivation with unchanged inputs is idempotent: the canonical result proposition and matching derivation are reused.

## Workbench

The existing `POST /api/mathematics/solve-cbit` endpoint now persists the result as a derived CBit and returns `result_cbit_id`, `derivation_id`, `knowledge_assessment`,  `knowledge_status`, and `direct_evidence_count`, in addition to the calculation trace.

## Deliberate limitations

- Only the seven explicit relationships supported by CBit Mathematics v1 plus percentage and rate extensions are calculated: `TOTAL_OF_PARTS`, `NET_CHANGE`, `EQUAL_GROUPS`, `EQUAL_SHARING`, `PERCENT_OF`, `PERCENT_CHANGE`, and `RATE`.
- No relationship is inferred from prose or from the presence of numbers.
- The result CBit is a derived conclusion, not a source observation.
- No direct evidence is created for the result.
- No knowledge status is automatically promoted.
- The result payload schema is versioned as `CBIT_MATHEMATICAL_RESULT_V1`; the core CBit grammar remains unchanged.
