# Mathematics Workbench v1

## Using it

Open the Erudite local workbench and use the **Let Eru do the mathematics** panel. Enter a univariate polynomial equation and the variable to solve for, then choose **Solve and show working**.

Examples:

- `2*x + 7 = 19`
- `x^2 - 5*x + 6 = 0`
- `(x - 2)*(x + 3)*(x - 4) = 0`

The workbench returns the parsed equation, normalized polynomial forms, the equation rearranged to zero form, the selected solving method, solutions, and substitution checks against the original equation.

## Solver boundary

- Linear and quadratic real polynomial equations are supported.
- Higher-degree equations are supported only when exact rational-root extraction resolves every root.
- Unsupported functions, unresolved irrational roots, identities, and unsupported polynomial forms are refused.
- This feature does not yet interpret word problems or infer equations from CBit propositions. It is an explicit-equation mathematics demonstration.
- Mathematical expression notation is an internal mathematical input format, not CBit syntax.

## Verification

Every returned solution is substituted into the original equation. A successful response reports whether all substitution checks passed. The displayed working is generated from the parsed and normalized equation, not a hardcoded example.
