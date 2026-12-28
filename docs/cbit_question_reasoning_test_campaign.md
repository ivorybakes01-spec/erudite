# CBit Question Reasoning Test Campaign

**Implementation branch:** `reasoning/inference-safety-audit`  
**Base audited commit:** `cad68db2f80c2a18f2fc302f2d8eda1f5d3adfa8`

## Scope

This campaign adds direct unit coverage around `parse_cbit_question()` and `answer_cbit_question()`, rather than testing the CBit question engine only through the conversation dispatcher.

It targets the actual symbolic CBit path:
- strict QUESTION clause parsing;
- snapshot-isolated temporary assumptions;
- direct positive and negative answers;
- registered multi-premise `TripleRule` inference;
- derivation premise inspection;
- context separation;
- exact triple-versus-extended-CBit matching;
- open-slot result semantics;
- unknown handling;
- inference-budget disclosure.

## Defect corrected: open-slot query epistemics

Previously, open-slot queries accepted every assessment except `UNKNOWN`. That incorrectly allowed a `CHALLENGED` proposition to appear as an answer. It also returned `ANSWERED` when the same fully specified statement had supported positive and negative polarity records.

The open-slot answer path now:
1. Includes only `SUPPORTED`, `INFERRED`, and `CONFLICTING` proposition assessments.
2. Excludes `UNKNOWN` and `CHALLENGED` records from answer results.
3. Compares complete proposition structure—predicate, ordered named arguments, scope, quantification, context, and DATA—while deliberately excluding polarity.
4. Returns `CONFLICTING` when both positive and negative polarity are supported for the same structural statement.
5. Does not call two different statements contradictory merely because one is positive and the other negative.

A pattern query that returns multiple non-conflicting matches remains a result-set answer (`ANSWERED`, with no single Boolean `answer`). This preserves the distinction between asking for values and asking whether one closed proposition is true.

## Added direct tests

`tests/runtime/test_cbit_question.py` adds 23 tests:
- one-ASK grammar and assumption ordering;
- unsupported query remains UNKNOWN;
- original interface snapshot remains unchanged after hypothetical inference;
- temporary TRUE assumption supports an answer;
- temporary FALSE assumption overrides stored positive evidence in the branch only;
- temporary TRUE assumption overrides stored negative evidence in the branch only;
- two-premise rule proof retains both assumption premise IDs and their temporary evidence;
- rule premises from different contexts do not combine;
- a closed triple query does not match a QUAD with an extra role;
- positive and negative support for the same open-query statement is CONFLICTING;
- opposite polarities of different statements are not conflated;
- unsupported observations remain excluded;
- challenged-only propositions are not answers (using a challenge-only proposition and valid 0–1 confidence);
- inference-budget exhaustion remains UNKNOWN and is disclosed as potentially incomplete;
- contradictory temporary assumptions remain conflicting and isolated;
- unrelated manual derivations survive;
- derivations depending on overridden evidence are removed;
- unsupported transitive derivation chains are removed;
- alternate independent derivations preserve conclusions and downstream proofs;
- direct evidence on a conclusion preserves the conclusion while its dependent derivation is removed;
- an independently derived opposing polarity remains and correctly produces CONFLICTING;
- challenged premises do not ground manual derivations;
- unsupported derivation cycles cannot bootstrap after their only root is removed.

## Explicitly not changed

This patch does not expand the set of engines invoked by CBit questions. The question runner still calls the registered `TripleRule` engine; arithmetic, spatial, temporal, quantity, planning, abduction, and other specialized services are not silently pulled into this path.

The snapshot helper's treatment of existing derivations remains a separate review item: its current suppression routine clears the cloned core's derivation list before the registered-rule engine rebuilds its own conclusions. This is isolated from persistent knowledge, but non-registered derivations in the question branch may be lost. A future change should define dependency-aware invalidation before changing that behavior.

## Verification status

The source and tests were committed to the remote branch. No local Python test run was performed by this automation. Run the new module and the existing CBit question/conversation/rule suites locally before treating the campaign as passing.


## Fixture corrections after the first local run

The first local execution exposed two invalid test inputs, not failures in the question engine:
- The contradictory-assumption fixture used a two-component tuple. It now uses the valid three-component statement `(LIBRARY CLOSES_AT EIGHT)` for both polarities.
- The challenged-only fixture previously passed confidence `2.0`, outside the evidence contract. It now creates an observed proposition with challenge-only evidence at confidence `0.75`, producing the intended `CHALLENGED` assessment without invalid evidence.

These corrections preserve the 15-test campaign scope. The corrected suite still requires a fresh local run.


## Dependency-aware hypothetical invalidation

The suppression helper no longer empties the derivation registry. After removing evidence attached to the opposing proposition, it computes the least grounded-support fixed point from remaining active SUPPORTS evidence and derivations whose every premise is already grounded. This prevents unsupported cycles from bootstrapping themselves, removes only derivations with at least one ungrounded premise, and preserves alternate independent derivations. Engine-managed rule derivations are retained only when grounded at this stage; the registered rule engine then performs its ordinary owner-scoped rebuild from the modified branch.

Evidence-linked quantity measurements, quantity states, quantity-change observations, transitions, and derived quantity states are also filtered when their backing evidence or derivation is removed. Spatial measurements remain filtered by their proposition/evidence dependencies. This cleanup occurs only in the cloned question branch.

The new six tests exercise unrelated derivation preservation, direct dependency invalidation, transitive invalidation, alternate-proof survival, direct support on a conclusion, and independent derivation of the overridden polarity. The original interface snapshot remains the isolation boundary.
