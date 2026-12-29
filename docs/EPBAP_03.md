# EPBAP-03 — Generalization, Adversarial Reasoning, and Proof Integrity

EPBAP-03 tests whether explicit rules remain bounded by their premises,
exceptions, evidence, and recorded derivations. All background and test facts
are manually authored CBits. Each case creates an isolated in-memory
`DeveloperInterface`; the assessment does not modify persistent knowledge.

## Run

From the repository root:

    python -m eru.assessment.epbap03
    python -m eru.assessment.epbap03 --non-interactive
    python -m eru.assessment.epbap03 --case G2
    python -m eru.assessment.epbap03 --case G7
    python -m eru.assessment.epbap03 --list

The default run pauses between cases. `--non-interactive` runs all seven.

## Cases

- **G1 — Generalization boundary:** a rule derives conclusions only for
  entities with matching premises; it does not create a conclusion for an
  unmentioned entity.
- **G2 — Local exception:** an explicit exception blocks the matching
  variable binding without blocking an unrelated binding.
- **G3 — Correlation is not a rule:** co-occurring observations do not create
  a causal proposition when no causal rule was supplied.
- **G4 — Counterevidence:** supporting and challenging evidence remain
  attached to a challenged claim; no active rule is silently changed.
- **G5 — Minimum demonstrations:** one example does not satisfy a
  two-demonstration candidate threshold; the candidate remains inactive.
- **G6 — Proof integrity:** a two-step derivation retains links from the final
  conclusion to its intermediate proposition and from that proposition to
  its original premise.
- **G7 — Mixed knowledge-base scale:** 5,000 rules and 1,040 supported facts
  are loaded, while only eight rule predicates match the 40 relevant facts; the remaining 1,000 facts are noise.
  Deterministic operation counts expose the work actually performed.

## Manually authored CBit background examples

The experiment facts include:

    (CAT_A IS_A MAMMAL)
    (DOG_A IS_A MAMMAL)
    (PENGUIN_A IS_A BIRD)
    (PENGUIN_A IS_A PENGUIN)
    (SPARROW_A IS_A BIRD)
    (PLANT_A GROWS_NEAR RIVER_A)
    (PLANT_A HAS_PROPERTY GREEN)
    (ROBOT_A HAS_PROPERTY ALWAYS_RELIABLE)
    (ROBOT_A HAS_EVENT FAILURE_RECORDED)
    (SPARK_A HAS_STATE PRESENT)

The executable rule schemas are written explicitly in Python using
`TriplePattern` and `TripleRule`; literal entity constants are resolved to
referent IDs before rule construction, matching the rule engine's typed API.
No English-to-CBit conversion or automatic semantic rule generation is used.

## Interpretation and limits

A passing case means the tested mechanism behaved as specified on that
controlled input. It does not prove general intelligence, universal
correctness, or human-like understanding.

The scale case reports deterministic operation counts, not elapsed-time
guarantees. Its workload is deliberately mixed but remains one benchmark
shape; dense joins, adversarially broad predicates, and much larger fact sets
need separate measurements.

A structural pattern candidate is not a semantically validated law. Evidence
counts are not probabilities. A challenged hypothesis is not automatically
false, and an approved rule is not thereby proven universally true. The
system still requires explicit adjudication before learned candidates become
active rules.
