# CBit Mathematics v1

## Purpose

CBit Mathematics connects the existing typed calculator and mathematical reasoner to explicitly structured, evidence-backed CBits. Eru no longer needs a prewritten algebra equation for the supported arithmetic relationships. It can read the relationship and operand structure from CBits, then choose the corresponding arithmetic operation.

This is a deliberately narrow first bridge. It does not infer mathematical intent from arbitrary prose or from the presence of numeric data.

## CBit representation

A problem is anchored by exactly one supported relationship CBit:

`(PROBLEM_1 MATHEMATICAL_RELATION TOTAL_OF_PARTS)`

Each operand is represented by a CBit with the same subject:

`(PROBLEM_1 HAS_MATH_OPERAND PART_1 FOURTH=PART:APPLES DATA=QUANTITY:{"value":"3","unit":"ITEMS"})`

`(PROBLEM_1 HAS_MATH_OPERAND PART_2 FOURTH=PART:APPLES DATA=QUANTITY:{"value":"4","unit":"ITEMS"})`

The fourth component is predicate-dependent: its named role identifies the operand's mathematical role, while its value identifies the counted/measured concept. The QUANTITY payload is typed JSON with exactly two fields: `value` and `unit`.

The relationship CBit and every operand CBit must have active supporting evidence and currently be assessed as SUPPORTED. The relationship must be one of:

- `TOTAL_OF_PARTS`: two or more `PART` operands; addition.
- `NET_CHANGE`: exactly `BEFORE` and `AFTER`; after minus before.
- `EQUAL_GROUPS`: exactly `GROUPS` and `EACH`; multiplication.
- `EQUAL_SHARING`: exactly `TOTAL` and `GROUPS`; division.

Role names are interpreted explicitly. For ordered relationships, the bridge orders operands by role, not by database insertion order.

## Workbench

In the Mathematics panel, use **Calculate from CBits** and paste the ID of the supported `MATHEMATICAL_RELATION` CBit. Eru follows operand CBits sharing the same subject, reads their typed quantity payloads, binds the quantities to the existing evidence-aware mathematical reasoner, calculates, and returns:

- relationship and selected operation;
- operand roles, values, units, and CBit IDs;
- calculation expression and trace;
- result and result unit;
- source proposition/evidence references;
- a replay verification status.

The API endpoint is `POST /api/mathematics/solve-cbit` with `relationship_cbit_id`.

## Evidence and mutation boundary

The bridge does not create or assert CBits, evidence, or conclusions. It records a typed quantity measurement from an already supported operand CBit's QUANTITY data so the existing mathematical reasoner can enforce its evidence checks. It does not promote any claim or save a calculated result as a fact.

If supporting evidence is absent, challenged, stale, ambiguous, or the relationship/roles/units are unsupported, Eru refuses the calculation.

## Limitations

- Only the four explicit relationships above are supported.
- This version requires quantities to be explicitly encoded in QUANTITY data; it does not infer them from labels or other CBits.
- This version does not yet derive relationships from natural-language problems, arbitrary CBit graphs, temporal events, or unstructured context.
- It does not automatically assert the answer as a new CBit.
- Mathematical expression notation remains an internal mathematical format and is not CBit grammar.
