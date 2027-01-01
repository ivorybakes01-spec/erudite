# CBit Mathematical Expression and Equation Solving v1

## Purpose

This layer gives Eru a CBit-native entry point for evaluating explicit mathematical expressions and solving supported polynomial equations. It complements the quantity-relationship reasoner; it does not replace it.

A source proposition must be supported by active evidence. The CBit's typed data identifies the mathematical task:

- `DATA=MATH_EXPRESSION`: an expression and explicit variable bindings.
- `DATA=MATH_EQUATION`: an equation and the variable to solve for.

The CBit structure supplies the subject, predicate, object, context, and data. The JSON payload is a domain-specific mathematical value, not a change to CBit grammar.

## Payload contracts

Expression payload (exact keys):

```json
{"expression":"(3/4 + 1/2) * 8","variables":{}}
```

Variables are explicit decimal-compatible values. Example:

```json
{"expression":"2*x + y","variables":{"x":"3","y":"4"}}
```

Equation payload (exact keys):

```json
{"equation":"x**2 - 5*x + 6 = 0","variable":"x"}
```

The input CBit can use a domain predicate such as `MATHEMATICAL_EXPRESSION` or `MATHEMATICAL_EQUATION`; the solver relies on the typed data kind, not on a natural-language label.

## Supported mathematics

- Safe expression evaluation with the existing bounded expression parser.
- Addition, subtraction, multiplication, division, powers, unary negation, and allowlisted mathematical functions supported by that parser.
- Explicit variable substitution.
- Real univariate linear and quadratic polynomial equations.
- Higher-degree univariate polynomial equations when exact rational-root extraction resolves every root.

The solver refuses unsupported functions in polynomial equations, unresolved irrational roots, identities with infinitely many solutions, malformed data, unbound variables, and unsafe expression syntax. It does not approximate an unresolved equation into a guessed answer.

## Provenance and verification

`CBitMathExpressionDeriver` requires current supported assessment and active supporting evidence for the source CBit. It then:

1. validates the exact data schema;
2. parses the expression/equation into the bounded mathematical representation;
3. evaluates or solves it;
4. verifies equation solutions by substitution;
5. stores a `HAS_MATHEMATICAL_RESULT` CBit with `DATA=MATH_RESULT`;
6. registers a derivation from the source CBit to the result CBit.

No direct evidence is fabricated for the result. The result is assessed as `INFERRED` and remains `PROVISIONAL` until reviewed. `CBitMathOutcome.verify(core)` re-computes the mathematical result and checks the derivation and epistemic state.

## Workbench endpoint

POST `/api/mathematics/solve-cbit-expression` with:

```json
{"source_cbit_id":"<existing-supported-cbit-id>"}
```

The response includes the result payload, result CBit ID, derivation ID, assessment, status, direct-evidence count, and replay-verification flag.

This endpoint does not translate SAT questions or create source CBits. A CBit representation and its supporting evidence must already exist.

## Current limits

This is a meaningful algebra/expression layer, not full SAT Math coverage. It does not yet infer a mathematical model from a multi-CBit word problem, solve systems of equations, solve inequalities, handle arbitrary irrational polynomial roots, or implement geometry and statistics-specific reasoning. The 80% SAT target must be measured against a held-out, manually reviewed CBit benchmark; no accuracy claim is made until that evaluation exists.
