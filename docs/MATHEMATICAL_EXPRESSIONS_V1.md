# Mathematical Expression and Equation System v1

## Scope

The expression layer gives Eru one immutable, typed tree representation for
mathematical expressions. It is independent of the semantic quantity layer and
does not require an expression to be evaluated when it is first represented.

A quantity can therefore refer to a symbolic expression such as `sqrt(43)`.
The expression is preserved; numeric evaluation is a separate request.

## Representation

`MathExpression` nodes represent numeric literals, named variables, constants,
unary negation, addition, subtraction, multiplication, division, powers, and
mathematical function calls. `MathEquation` represents equality between two
expressions. These are trees, not executable source code.

`parse_expression` accepts numeric expressions, parentheses, variables,
`pi`, `e`, and allowlisted functions:
- roots and absolute value: `sqrt`, `abs`;
- trigonometry: `sin`, `cos`, `tan`, `asin`, `acos`, `atan`;
- exponentials and logarithms: `exp`, `ln`, `log`;
- integer functions: `floor`, `ceil`, `factorial`;
- two-input functions: `min`, `max`.

Trigonometric, inverse-trigonometric, exponential, and logarithmic numeric
evaluation currently uses Python's standard floating-point math functions and
converts the result back to Decimal. These functions are therefore approximate;
the expression tree retains the original symbolic function.

## Equation solving

`parse_equation` represents equality. `solve_polynomial_equation` currently
solves one-variable real linear and quadratic polynomial equations. It checks
solutions by substituting them back into both sides.

It rejects unsupported degrees, non-polynomial functions, unbound variables,
and equations without a unique finite solution set. Complex roots are not
returned by this initial solver.

## Safety and limits

The parser converts a restricted Python expression syntax into Eru's own tree.
It never evaluates Python source. Function names are allowlisted; attributes,
imports, indexing, comprehensions, and arbitrary calls are rejected. Expression
size and integer-power ranges are bounded.

## Example

```python
from eru.knowledge import parse_expression, parse_equation, solve_polynomial_equation

quantity_expression = parse_expression("sqrt(43)")
approximation = quantity_expression.evaluate()

equation = parse_equation("x^2 - 5*x + 6 = 0")
solution = solve_polynomial_equation(equation, "x")
assert solution.values == (2, 3)
assert solution.verify()
```

## Relationship to other Eru systems

- `Calculator` executes bounded numeric arithmetic and retains operation traces.
- `ArithmeticReasoner` binds named numeric variables to supported
  evidence-backed measurements.
- `MathematicalReasoner` selects among four explicitly supplied quantity
  relationships: total of parts, net change, equal groups, and equal sharing.
- This expression layer represents general symbolic expressions and equations,
  evaluates expressions, and solves linear/quadratic polynomial equations.

These components are complementary, not interchangeable. In particular, this
module does not yet infer the correct mathematical model from arbitrary CBit,
solve arbitrary equations, perform symbolic algebra, differentiate or integrate,
or solve complete SAT problems. A SAT-capable system additionally needs
semantic translation of word problems, broader algebra, geometry, statistics,
probability, data interpretation, and a question-planning / answer-verification
layer. Correctly translated input is a necessary interface, not proof that the
mathematical model is correct.
