# CBit Linear Systems v1

## Input

A supported CBit may carry `DATA=MATH_SYSTEM` with a JSON object containing
exactly two fields:

- `equations`: an array of equation strings;
- `variables`: an ordered array of unique variable names.

The system must be square: one equation for each variable. The solver supports
up to 32 variables.

Example payload:

```json
{
  "equations": ["2*x + y = 11", "x - y = 1"],
  "variables": ["x", "y"]
}
```

The example has the solution `x = 4`, `y = 3`.

## Method and verification

The solver parses each equation into the existing bounded mathematical
expression tree, converts each side into an affine coefficient row, and uses
Decimal Gaussian elimination with partial pivoting. It substitutes the
candidate solution into every original equation before returning it.

The CBit expression deriver stores the result as a provisional derived CBit,
linked to the supported source CBit. It does not create direct evidence or
promote the result to established knowledge.

## Refusal conditions

The solver refuses nonlinear multiplication, variable denominators, powers,
functions, unbound variables, singular or underdetermined systems,
inconsistent systems, and non-square systems. It does not guess a free
variable or select an arbitrary solution.

This is a bounded linear-system solver, not a general simultaneous-equation
solver. It does not yet solve nonlinear systems or systems with inequalities.


## CBit linear inequalities

A supported CBit may instead carry `DATA=MATH_INEQUALITY` with exactly two
fields:

```json
{"inequality": "-3*x + 6 < 0", "variable": "x"}
```

The v1 solver handles one-variable affine inequalities using `<`, `<=`,
`>`, and `>=`. It isolates the variable, reverses the comparison when
dividing by a negative coefficient, and preserves whether the boundary is
included. The result is stored provisionally as a derived CBit, with the
source evidence and derivation relationship preserved.

It refuses chained comparisons, nonlinear expressions, functions, unbound
variables, and constant inequalities (which require a distinct all-values or
no-values result type). Quadratic and compound inequalities are not yet
supported.
