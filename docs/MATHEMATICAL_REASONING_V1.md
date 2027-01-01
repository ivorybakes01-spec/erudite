# Mathematical Reasoning v1

## Purpose

The mathematical reasoner sits between semantic understanding and the calculator.
It does not decide that every number should be combined. A caller must provide
an explicit mathematical relationship, and the reasoner checks that the
quantities have active supporting evidence and compatible types before choosing
the operation.

## Supported relationships

| Relationship | Operation | Operand order |
|---|---|---|
| `TOTAL_OF_PARTS` | Addition | Two or more parts |
| `NET_CHANGE` | Subtraction | Before, then after |
| `EQUAL_GROUPS` | Multiplication | Number of groups, then amount per group |
| `EQUAL_SHARING` | Division | Total, then number of groups |

For addition and subtraction, all operands must have the same physical
dimension. Values are converted to the first operand's unit before calculation.
Multiplication and division preserve the unit expression in the result rather
than pretending the result has one of the original units.

## Evidence and verification

Each operand identifies a canonical proposition and the exact evidence record
that supports its typed quantity measurement. Evidence must still be active,
supporting, and part of a currently SUPPORTED proposition. Challenged or stale
inputs are rejected.

Every solved result contains:
- the semantic relationship and selected operation;
- the named role and source value/unit for each operand;
- the exact proposition/evidence premise pairs;
- a calculator trace that can be replayed;
- a verification method that re-runs the reasoning against current SemanticCore.

## Ambiguity

If the relationship is absent, `review()` returns
`AMBIGUOUS_RELATIONSHIP` without calculating. The presence of two numbers does
not distinguish addition from subtraction, multiplication, division, or a
comparison. The caller must supply the semantic relationship from a properly
understood question or world model.

## Existing specialised reasoning

Acquisition transitions continue to use
`AcquisitionQuantityReasoner`, which checks event occurrence, success,
starting inventory, acquired amount, and their evidence before adding. This
new module does not replace that stronger event-specific rule.

## Example

```python
from eru.knowledge import (
    MathematicalProblem,
    MathematicalReasoner,
    MathematicalRelationship,
    QuantityOperand,
)

problem = MathematicalProblem(
    MathematicalRelationship.TOTAL_OF_PARTS,
    (
        QuantityOperand(part_a.proposition_id, part_a.evidence_id, "PART"),
        QuantityOperand(part_b.proposition_id, part_b.evidence_id, "PART"),
    ),
)
review = MathematicalReasoner(core).review(problem)
if review.result is not None:
    print(review.result.result, review.result.result_unit)
    assert review.result.verify(core)
```

This is a bounded first mathematical reasoning layer, not general mathematical
understanding. It does not yet parse arbitrary CBit questions into mathematical
relationships, solve equations, perform symbolic algebra, infer rates or
percentages, or prove that the supplied relationship itself is true. Those
require additional semantic rules and evidence.
