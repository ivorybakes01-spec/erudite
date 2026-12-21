# Reasoning Inference-Safety and Proof Audit

**Status:** Preliminary audit in progress  
**Branch:** reasoning/inference-safety-audit  
**Base:** architecture/reorganize-translation  
**Scope:** Existing inference rules, derivation provenance, proof traces, and proof self-evaluation.  
**Non-goal:** Redesigning CBits or changing the translator/ELR boundary.

## Audit principles

1. A conclusion must be supported by valid premises and an explicitly applicable rule.
2. A rule's label must not substitute for checking its semantics.
3. A proof must bottom out in direct evidence or explicitly marked assumptions.
4. A cycle cannot prove itself.
5. Removing or invalidating a premise must not leave unsupported downstream conclusions active.
6. Resource limits must report incomplete reasoning rather than imply a complete result.
7. Evidence assessment, derivation validity, and truth/approval status remain separate.

## Preliminary findings

These are code-review findings and questions, not yet confirmed defects. Focused regression tests are required before changing implementation.

### F-01 — Derivations do not appear self-contained enough for independent verification

triple_rules.py records a derivation with a rule name, premise IDs, confidence, and engine-managed marker. The rule definition itself is not visibly embedded in that derivation.

The proof trace can therefore show which rule name was used and which propositions were premises, but independent verification appears to require access to the exact rule definition that was active at inference time.

**Questions to resolve**
- Are rule definitions versioned and durably stored with reasoning snapshots?
- Can a proof be verified after the rule is edited or removed?
- Can two different rules share a name and make an old trace ambiguous?
- Should derivations reference immutable rule IDs and versions, with a canonical rule definition or digest?

### F-02 — DEDUCTIVE safety is currently a caller declaration

RuleSafety.DEDUCTIVE causes the engine to record confidence 1.0; DEFEASIBLE records no confidence. The engine does not appear to prove that a declared deductive rule is logically valid.

This is acceptable only if the declaration is a trusted, reviewed rule-authoring boundary. Otherwise a caller can label an invalid rule deductive and make the resulting derivation look certain.

**Questions to resolve**
- Who is authorized to register a deductive rule?
- What validation contract must a deductive rule satisfy?
- Should rule safety be an approval/review state rather than an unrestricted enum chosen at construction?
- Confidence must not be treated as a substitute for deductive validity.

### F-03 — Context-scoped rule replacement can leave stale derivations

**Confirmed by code inspection; regression test still required.**

`TripleRuleEngine.run()` passes only the names of the rules supplied in the current run to `SemanticCore.remove_rule_engine_derivations()`. In an unrestricted run, the core removes every derivation marked `engine_managed`. In a context-scoped run, the removal predicate instead selects derivations whose rule name is in the current rule-name set. Consequently, a prior engine-managed derivation from a rule omitted from the new scoped rule set is not removed, even when its conclusion is in the selected context.

That conflicts with the run method's stated contract that prior outputs are rebuilt from the current supplied rule set.

Regression tests have been added for omitted-rule retraction and manual-derivation preservation. The implementation now removes engine-managed derivations in the selected context regardless of whether their rule names are still supplied, while preserving non-engine derivations.

**Remaining ownership limitation:** the current derivation model has only an `engine_managed` boolean, not a reasoning-engine/run identity. If multiple independent rule-engine instances share one SemanticCore, a scoped recompute could remove engine-managed derivations created by another instance in the same context. This should be addressed with explicit engine/run ownership before Eru relies on multiple independent inference engines sharing one core.

The tests have been committed but have not yet been executed in a local Python environment.


### F-04 — Self-evaluation checks trace support, not rule validity

**Confirmed by code inspection.**

`TripleReasoner.self_evaluate()` recursively checks the trace's assessments, cycles, missing evidence/derivations, provisional learning records, and derivation confidence. It does not replay a derivation against the rule's premise patterns and conclusion pattern. The derivation trace exposes a rule name, but self-evaluation does not resolve that name to a rule definition and re-run the match.

This makes self-evaluation a useful conservative trace/provenance audit. It does not establish that the inference rule was validly applied. The `follows` field should therefore be interpreted as “the recorded support trace passes these checks,” not “the inference has been independently proved valid.”

A separate verifier should eventually distinguish at least:
- trace completeness and provenance integrity;
- rule identity and availability;
- successful replay of the exact rule against the recorded premises and conclusion;
- evidence and assumption status of the leaves.


### F-06 — Rule-name matching can remove non-engine derivations in scoped runs

**Confirmed by code inspection; regression test still required.**

In a context-scoped call, `remove_rule_engine_derivations()` selects a derivation when its rule name is in the active rule-name set. That part of the predicate is not restricted to `engine_managed=True`. A manually created derivation that uses the same display name as one of the supplied rules can therefore be removed by an inference run, despite the run method documenting that non-engine derivations are preserved.

This also demonstrates why a display name is not a safe provenance identity. Cleanup should be based on derivation ownership/engine identity and the selected context, not merely a potentially colliding human-readable rule name.

A regression test now creates a non-engine derivation whose rule label matches a rule passed to a context-scoped run, then verifies that the manual derivation survives recomputation. It has not yet been run locally.

### F-05 — Confidence threshold semantics need explicit justification

Self-evaluation marks derivations with confidence below 0.5 as uncertain. This is a policy threshold, not a demonstrated probability calibration.

It must not imply that 0.51 is logically sound or that 0.49 is false. Deductive validity, defeasible support, source confidence, and uncertainty should remain separate dimensions.

## Existing safeguards observed

- Rules require at least one premise.
- Conclusion and exception variables must be bound by premise variables.
- Rule matching is role-aware and checks scope, quantification, polarity, and context when specified.
- Rule application uses supported premises.
- Exceptions are explicit supported patterns; absence is not treated as proof of an exception's negation.
- Inference runs have configurable round and inference budgets and expose non-convergence.
- Derivation traces detect repeated propositions on the active path to avoid unbounded recursive explanation.
- Engine-managed derivations are distinguished from non-engine derivations.

These are useful foundations and should be preserved.

## Focused verification plan

1. **Rule identity:** same name/different definition, changed definition, missing definition, and restored snapshot.
2. **Rule safety:** invalid rule marked DEDUCTIVE; DEFEASIBLE rule; rule approval/review state.
3. **Rule-set changes:** remove one rule, remove a premise, add a counterexample/exception, and recompute dependent conclusions.
4. **Scoped cleanup:** omitted rules in scoped recomputation; manual derivation with a colliding rule label; unrelated contexts preserved.
4. **Proof validity:** valid derivation, wrong premise, wrong role, wrong context, wrong quantifier, missing premise, and cyclic provenance.
5. **Evidence state changes:** supporting evidence challenged, conflicting evidence added, and direct evidence retained alongside a derivation.
6. **Budgets:** stop exactly at the inference budget, exceed it, and resume/recompute without claiming convergence.
7. **Persistence:** restore all proof dependencies and verify old explanations remain reproducible.

## Current status

The scoped derivation-cleanup implementation has been changed on this branch, and two focused regression tests have been added. No local test execution has occurred yet, so the change is not verified. The remaining findings are still audit items, not implemented fixes.
