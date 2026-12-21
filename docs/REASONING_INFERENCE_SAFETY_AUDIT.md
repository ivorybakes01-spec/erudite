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

### F-03 — Rule-set replacement and stale derivations need verification

TripleRuleEngine.run() documents rebuilding engine conclusions from the supplied rule set. Its implementation calls remove_rule_engine_derivations() with the names of the rules supplied in that run.

**Refined potential defect to test:** With an unrestricted run (`context_scope=None`), SemanticCore removes all engine-managed derivations, so ordinary rule-set replacement appears to be handled. With a context-scoped run, however, removal is filtered to the names of the currently supplied rules. A previously active engine-managed rule omitted from the new scoped rule set may therefore leave stale conclusions in that context. This behavior needs a focused regression test and a clear contract for scoped versus global rule runs.

A regression test should:
1. Run rules A and B to a fixed point.
2. Run again with only A.
3. Check whether B's conclusion and every conclusion depending solely on B are retracted or otherwise explicitly marked stale.
4. Confirm that unrelated manually supported and manually derived records remain intact.

Do not change behavior until the intended lifecycle of registered versus one-shot rules is clarified.

### F-04 — Proof self-evaluation is a trace audit, not yet demonstrated as a rule verifier

TripleReasoner.self_evaluate() checks proposition assessments, cycles, missing evidence/derivations, provisional learning records, and derivation confidence. It does not visibly replay each rule against its premise propositions.

That makes it useful as a conservative provenance audit, but it should not be described as independent proof verification unless the rule application itself is checked.

**Questions to resolve**
- Does the system distinguish “trace is complete” from “inference is valid”?
- Can a derivation with a nonexistent or changed rule still pass self-evaluation?
- Are all premise IDs validated and all premise structures checked against the referenced rule?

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
4. **Proof validity:** valid derivation, wrong premise, wrong role, wrong context, wrong quantifier, missing premise, and cyclic provenance.
5. **Evidence state changes:** supporting evidence challenged, conflicting evidence added, and direct evidence retained alongside a derivation.
6. **Budgets:** stop exactly at the inference budget, exceed it, and resume/recompute without claiming convergence.
7. **Persistence:** restore all proof dependencies and verify old explanations remain reproducible.

## Current status

No reasoning implementation has been changed as part of this preliminary audit. The findings above need focused tests and inspection of the corresponding SemanticCore removal, snapshot, and derivation APIs before any defect is declared or fixed.
