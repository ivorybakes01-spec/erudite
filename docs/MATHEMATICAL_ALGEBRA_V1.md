# Mathematical Algebra v1

## Purpose

This layer adds exact, symbolic univariate polynomial algebra to the existing
expression tree. It is separate from numeric evaluation and from the
evidence-backed quantity reasoner.

## Supported operations

- Convert a supported expression into a polynomial with exact rational
  coefficients.
- Combine like terms and normalize trailing zero coefficients.
- Add, subtract, multiply, and scale polynomials.
- Raise a polynomial to a bounded non-negative integer power.
- Differentiate polynomials exactly.
- Evaluate a polynomial at an exact rational value using Horner's method.
- Convert a polynomial back into the shared MathExpression tree.
- Extract rational roots using the rational-root theorem, retaining
  multiplicity and an exact residual polynomial.
- Solve higher-degree univariate equations when rational-root extraction
  completely resolves them, with substitution verification.

Coefficients use fractions, not floating-point numbers. Irrational roots are
not approximated or claimed as rational factors.

## Bounds and refusal

Polynomial degree is limited to 32, exponentiation to powers 0 through 16,
coefficient numerator/denominator size to 4096 bits, and rational-root
candidate search to 4096 candidates. Expressions involving functions,
irrational constants, or a non-constant denominator are not rational
polynomials and are rejected. Polynomials in different variables cannot be
combined implicitly.

The rational-root routine extracts rational roots; it is not a complete
factorizer over algebraic or complex numbers. It may return an exact residual
that has no rational roots. The higher-degree equation solver returns only
when all roots are rational and the residual is constant; unresolved residuals
are explicitly refused.

## Example

`(x + 2)(x - 3) = x^2 - x - 6`

`(x - 2)^2(x + 3)` has rational roots `-3, 2, 2`.

## Verification

`RationalFactorization.verify()` reconstructs the original polynomial from
the residual and all extracted linear factors. Exact equality is required.

## Boundaries

This is not yet a general computer algebra system. It does not solve arbitrary
systems, inequalities, transcendental equations, or geometry problems. It
does not infer the correct equation from a translated word problem. Those
require separate semantic modelling and reasoning layers.
