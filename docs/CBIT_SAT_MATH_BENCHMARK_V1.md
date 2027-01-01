# CBit SAT-Style Mathematics Benchmarks v1 and v2

## Purpose

These deterministic regression suites measure Eru's existing CBit mathematical execution layer. V1 is the 40-case baseline; V2 is the 58-case extended-difficulty suite and is the default runner target.

- 5 arithmetic expression evaluations
- 10 equation cases (including two expected-refusal checks)
- 6 linear-system cases (including one expected-refusal check)
- 6 linear-inequality cases (including one expected-refusal check)
- 6 quadratic-inequality cases (including one expected-refusal check)
- 7 explicit CBit quantity-relationship cases: totals, net change, equal groups, equal sharing, percentage of, percentage change, and rate
- 5 deliberately unsupported cases that should be refused

Run the extended benchmark from the repository root (v2 is now the default):

```bash
python tools/cbit_sat_math_benchmark.py
```

Run the original baseline explicitly:

```bash
python tools/cbit_sat_math_benchmark.py --dataset v1
```

The extended v2 suite adds multi-step expressions, harder polynomial equations (including quartics with rational roots and repeated roots), three- and four-variable linear systems, compound linear rearrangements, harder quadratic inequalities, and more demanding CBit quantity relationships. The v2 dataset is in `benchmarks/cbit_sat_math_v2.json`.

To print the per-case reasoning trace for all 40 cases:

```bash
python tools/cbit_sat_math_benchmark.py --trace
```

The extended v2 benchmark contains 58 original cases. Trace mode displays the input CBits using readable concept labels (for example, BENCHMARK_M01, RATE, and OPERAND_0). Opaque registry identifiers are shortened and shown only as secondary debugging references. It also displays typed DATA, supporting-evidence references, selected relationship and operand roles, solver method/output, derived CBit and derivation references where available, calculation trace, refusal reason, and replay-verification result. The trace is the engine's inspectable execution record; it is not a natural-language explanation or private internal thought process.

The runner creates a fresh SemanticCore for each case, stores the input as typed CBit DATA or as a relationship CBit plus role-labelled quantity CBits, attaches supporting evidence, invokes the corresponding CBit math reasoner, and checks the exact expected result or refusal. A result only counts as correct if its derivation or calculation replay verifies.

## Metrics

- **Supported-case accuracy**: exact correct results divided by supported cases attempted.
- **Expected-refusal accuracy**: unsupported cases correctly refused divided by unsupported cases.
- **Overall disposition/result accuracy**: correct results plus correct refusals divided by all cases.

A refusal is not counted as a solved problem. This avoids rewarding the system for declining everything.

## Critical scope limitation

This is not yet an end-to-end SAT word-problem benchmark. The input CBits already contain a structured mathematical expression, equation, system, or inequality. It therefore measures symbolic math execution and refusal boundaries—not reading comprehension, translation into CBit, quantity extraction, relationship identification, diagram interpretation, or choosing an operation from a natural-language scenario.

The cases are original and are not copied from official SAT questions. The suite is a visible regression benchmark, not a hidden held-out test set. Passing it does not establish 80% SAT performance. That claim requires a separately authored, held-out set of CBit-translated SAT-style problems that tests semantic setup as well as calculation.
