# CBit SAT-Style Mathematics Benchmark v1

## Purpose

This benchmark is a deterministic regression and capability-measurement suite for Eru's existing CBit mathematical execution layer. It contains 30 original, synthetic items:

- 5 arithmetic expression evaluations
- 8 equation-solving cases
- 5 linear systems
- 5 linear inequalities
- 5 quadratic inequalities
- 5 deliberately unsupported cases that should be refused

Run it from the repository root:

```bash
python tools/cbit_sat_math_benchmark.py
```

The runner creates a fresh SemanticCore for each case, stores the input as typed CBit DATA, attaches supporting evidence, invokes the CBit math deriver, and checks the exact expected result or refusal. A result only counts as correct if its derivation replay verifies.

## Metrics

- **Supported-case accuracy**: exact correct results divided by supported cases attempted.
- **Expected-refusal accuracy**: unsupported cases correctly refused divided by unsupported cases.
- **Overall disposition/result accuracy**: correct results plus correct refusals divided by all cases.

A refusal is not counted as a solved problem. This avoids rewarding the system for declining everything.

## Critical scope limitation

This is not yet an end-to-end SAT word-problem benchmark. The input CBits already contain a structured mathematical expression, equation, system, or inequality. It therefore measures symbolic math execution and refusal boundaries—not reading comprehension, translation into CBit, quantity extraction, relationship identification, diagram interpretation, or choosing an operation from a natural-language scenario.

The cases are original and are not copied from official SAT questions. The suite is a visible regression benchmark, not a hidden held-out test set. Passing it does not establish 80% SAT performance. That claim requires a separately authored, held-out set of CBit-translated SAT-style problems that tests semantic setup as well as calculation.
