# CBit Quadratic Inequalities v1

## CBit input

Use a CBit with typed data:

- Data kind: `MATH_QUADRATIC_INEQUALITY`
- JSON payload has exactly two keys: `inequality` and `variable`.
- `inequality` is one comparison using `<`, `<=`, `>`, or `>=`.
- `variable` is the single variable being solved.

Example payload:

```json
{
  "inequality": "x^2 - 5*x + 6 >= 0",
  "variable": "x"
}
```

## Supported reasoning

The solver converts both sides into a degree-two polynomial, calculates real roots, and uses the leading coefficient and comparison direction to determine the solution region. It handles:

- Two distinct real roots: inside or outside intervals.
- One repeated real root: a single boundary point or all real values, depending on the relation and leading coefficient.
- No real roots: all real values or no real values.
- Strict and inclusive comparisons.

The derived result CBit uses `DATA=MATH_RESULT`, kind `QUADRATIC_INEQUALITY`, and includes normalized coefficients, real roots, solution notation, method, and verification status. The source CBit must have active supporting evidence and a current `SUPPORTED` assessment. The result remains provisional and is linked to its source by a derivation.

## Refusal boundaries

The solver refuses expressions that do not reduce to a degree-two polynomial, including cubic inequalities and nonlinear functions. It does not solve systems of inequalities, inequalities with multiple variables, or general polynomial inequalities above degree two. Irrational roots are represented by bounded Decimal approximations; their displayed decimal boundaries are approximations, not exact radicals.

Syntax validity is not evidence of truth. A result is an inference from the supported source CBit, not an independently established fact.
