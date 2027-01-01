# SAT Mathematics CBit Smoke Benchmark v1

## Purpose

This is a small, original, manually authored smoke benchmark for Eru's CBit mathematical expression/equation engine. The cases are SAT-style, not copied from official SAT material.

Run it with:

```bash
python -m unittest tests.knowledge.test_cbit_sat_math_smoke_benchmark -v
```

The current set contains 23 cases covering:

- fractions and fraction operations;
- decimals and percent calculations;
- ratios and proportional shares;
- averages;
- perimeter and area arithmetic;
- right-triangle distance;
- slope;
- substitution into expressions;
- powers and order of operations;
- linear equations;
- quadratic equations;
- a higher-degree polynomial with rational roots.

Every case is represented as a supported CBit with typed mathematical data. The benchmark runs the CBit deriver, checks the expected answer, and verifies the persisted derivation.

## What the score means

This smoke set is an implementation regression check, not a statistically representative SAT accuracy estimate. It does not evaluate whether a translator can convert an arbitrary SAT question into correct CBits. It also does not cover systems of equations, inequalities, non-rational higher-degree roots, geometry proofs, graph interpretation, or multi-step word-problem modelling.

The test asserts that all included cases pass (which is stronger than 80% on this tiny set), but that must not be reported as “80% SAT accuracy.” A genuine 80% target requires a larger held-out benchmark with independently reviewed CBit translations, multiple questions per SAT domain, and separate reporting for translation errors, modelling errors, calculation errors, and answer-selection errors.

## Expansion requirements

Add new cases in balanced groups across the SAT Math domains. Keep the held-out evaluation split separate from development examples. Store the source question's provenance and the canonical expected answer. Do not tune the solver against held-out cases after viewing their failures; promote them into development only after the evaluation cycle is closed.
