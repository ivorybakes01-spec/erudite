# CBit Question Reasoning: Current Implementation

**Audited branch:** `reasoning/inference-safety-audit`  
**Audited commit:** `429542389e1c2c728df44af601fb9bf8dbd32725`  
**Scope:** CBit parsing, matching, temporary assumptions, registered-rule inference, and CBit answer state. This note deliberately excludes English realization.

## 1. The actual CBit question path

The implemented path is:

1. `ConversationLoop.handle()` dispatches a message whose act is `QUESTION` to `_handle_question()`.
2. `_handle_question()` wraps the content in `QUESTION[...]` when needed and calls `parse_cbit_question()`.
3. `parse_cbit_question()` produces a `CBitQuestion` containing zero or more assumptions and exactly one query.
4. `answer_cbit_question()` clones the complete developer-interface snapshot into a separate interface instance.
5. Assumptions are materialized in that clone as explicitly supported positive or negative propositions.
6. The clone runs `DeveloperInterface.infer()`, which applies the clone's registered `TripleRule` rules.
7. The query is matched against CBits in the clone. The result is classified as `ANSWERED`, `UNKNOWN`, or `CONFLICTING`.
8. The original interface is not modified by the hypothetical branch.

Relevant implementation:
- `eru/runtime/conversation_loop.py`: message dispatch and CBit question orchestration.
- `eru/runtime/cbit_question.py`: parser, branch creation, assumptions, inference, and result classification.
- `eru/runtime/cbit_conversation.py`: CBit tuple parsing, exact matching, open-slot matching, and formatting.
- `eru/contracts/cbit_runtime.py`: the narrow `CBitQuestionView` protocol.
- `eru/dev/interface.py`: snapshots, restoration, evidence attachment, and registered-rule inference.
- `eru/knowledge/core/triple_rules.py`: explicit rule matching and fixed-point execution.

The separate modules `eru/runtime/query_extraction.py`, `eru/runtime/answer.py`, `eru/knowledge/query_satisfaction.py`, and `eru/retrieval/proof_*.py` implement a different information-need/proof-retrieval path. They are **not called by** `answer_cbit_question()`. Do not describe them as the implementation behind this CBit question command.

## 2. CBit question grammar

The parser accepts one outer `QUESTION[...]` command. Its clauses are separated by commas or semicolons at the top level. Parentheses and quoted strings are accounted for when splitting clauses.

Supported clause forms:

- `ASSUME TRUE (SUBJECT PREDICATE OBJECT)`
- `ASSUME FALSE (SUBJECT PREDICATE OBJECT)`
- `ASK (SUBJECT PREDICATE OBJECT)`
- `ASK (SUBJECT PREDICATE ?)`, `ASK (? PREDICATE OBJECT)`, and other three-slot patterns with one or more `?` slots.

All assumptions must precede the one `ASK` clause. Exactly one `ASK` is required. A closed query is parsed as a full `CBitInput`; if that fails, the parser attempts a three-slot `CBitQueryPattern`.

Example of the exact structured form:

```text
QUESTION[
    ASSUME TRUE (DOG IS_A ANIMAL),
    ASSUME TRUE (ANIMAL CAN BREATHE),
    ASK (DOG CAN BREATHE)
]
```

The conversation message act can carry that content as `QUESTION: QUESTION[...]`. A simple query can be sent as `QUESTION: ASK (DOG CAN BREATHE)`.

The CBit tuple parser supports the base subject-predicate-object structure and its implemented optional fields: named `FOURTH=ROLE:VALUE` or shared-proposition fourth component, `MODIFIER=`, `FREQUENCY=`, `PREVALENCE=`, context prefixes, and typed `DATA=` annotations. These are parsed as CBit structure; parsing alone does not establish truth.

## 3. Exact closed-query matching

A closed `ASK (A R B ...)` query uses `find_matching_cbits()`.

The matcher:
- Searches stored CBits; it does not create a proposition merely because a question was asked.
- Requires predicate, context, and structured-data annotation to match.
- Requires the proposition's argument-role set to match the requested CBit shape.
- Matches subject and object referents by their resolved labels.
- Matches a requested fourth component and its role, shared-proposition reference, modifier, frequency, and prevalence when supplied.
- Returns inspected proposition records, including their current assessments and evidence.

Consequences:
- A plain triple query does not silently match a QUAD/PENTA proposition with extra argument roles.
- A query that specifies a modifier or fourth role is shape-sensitive.
- Context is exact: an unscoped query does not automatically search every context.
- The matcher does not use the query as evidence and does not create a missing fact.
- Polarity is not part of the structural key used by this matcher. The answer stage deliberately gathers matching positive and negative propositions so it can classify support or conflict.
- Scope and quantification are not compared by this CBit matcher. This is a current matching boundary, not a claim that those dimensions are irrelevant to proposition identity elsewhere in the semantic core.

## 4. Open-slot query matching

An open query uses `CBitQueryPattern`, not a full proposition. It supports exactly three main slots: subject, predicate, and object. Each known slot must be an uppercase CBit label; at least one slot must be `?`.

`find_matching_cbit_patterns()`:
- Scans stored CBits without creating a proposition.
- Checks the requested context and whichever of subject, predicate, and object are specified.
- Returns inspected records.

Important current limitation: this matcher does not constrain fourth-component roles, modifiers, frequency, prevalence, or DATA. It also does not explicitly reject a stored CBit merely because it has additional roles. Therefore an open three-slot pattern is a broad main-triple-slot lookup, not a fully shape-constrained query language.

The question runner removes records whose assessment is `UNKNOWN`. It currently treats any remaining pattern matches as `ANSWERED`; unlike the closed-query path, it does not classify positive-versus-negative polarity or explicitly return `CONFLICTING` for a pattern query. This is a concrete semantic gap to address before treating open-slot questions as conflict-aware.

## 5. Temporary assumptions and branch isolation

`answer_cbit_question()` starts with:

```python
hypothetical = interface.restore(interface.snapshot())
```

The original interface is not the object on which assumptions or inference are performed.

For each assumption:
1. The CBit is observed in the hypothetical interface so its structure and referents exist in the branch.
2. The source proposition's structure, context, quantification, and data are used to create a proposition with the assumed polarity.
3. A proposition with the opposite polarity is also created.
4. The opposite-polarity proposition ID is collected for suppression.
5. The assumed-polarity proposition receives supporting evidence with source `question:hypothetical-assumption` and content identifying it as temporary.

Before adding the assumption evidence, `_suppress_opposing_evidence()` removes evidence attached to the opposing-polarity proposition in the branch. It also removes quantity measurements and spatial records tied to that proposition or to the removed evidence. It clears the branch's derivation list so the registered rules can be recomputed under the new assumptions.

This means an assumption is treated as an override inside the hypothetical branch, not as another ordinary observation that must coexist with contrary evidence. The override does not affect the original interface.

After inference, the returned `CBitQuestionAnswer.branch` is the hypothetical branch, which can be inspected by a caller. The original interface remains unchanged.

### Important isolation caveat

The suppression helper clears **all** derivations in the cloned core, not only derivations created by the registered rule engine. The question runner then calls `DeveloperInterface.infer()`, which rebuilds conclusions from the interface's registered `TripleRule` collection. Any non-registered derivation that existed in the snapshot is not necessarily reconstructed in this question branch. This is isolated from persistent knowledge, but it can make the branch's available reasoning narrower than the original workspace.

## 6. What inference actually runs

The question code calls `hypothetical.infer(max_inferences=...)`.

In `DeveloperInterface`, that method selects registered rules from `self._rules` and runs the registered `TripleRuleEngine`. It is not a call to every reasoner or analyzer exposed elsewhere by the developer interface.

The rule engine:
- Matches explicit `TripleRule` premise patterns against the reasoner's supported-only query results.
- Preserves shared variable bindings across premises.
- Requires premises in a multi-premise match to share context.
- Can constrain additional named argument roles, scope, quantification, polarity, and context in rule patterns.
- Checks declared exception patterns.
- Records conclusions with derivation records that identify the rule and premise proposition IDs.
- Repeats rule passes until no new derivations are added or the inference budget is reached.
- Reports whether the run converged.

The CBit question runner defaults to `max_inferences=1000`. A converged run is reported as reaching the registered rules' fixed point. A budget-limited run is explicitly marked as potentially incomplete.

The CBit question runner does **not** call the standalone arithmetic reasoner, quantity-difference reasoner, spatial reasoner, event/situation analyzers, abduction, planning, or the separate proof-retrieval/evaluation modules. Their existence elsewhere in the repository does not make them part of this question path.

## 7. Closed-query answer classification

For a closed query, matching records are filtered to assessments `SUPPORTED` or `INFERRED`.

The answer stage then separates matching positive and negative propositions:
- Positive support only: `ANSWERED` with `TRUE`.
- Negative support only: `ANSWERED` with `FALSE`.
- Both polarities, or a record assessed as `CONFLICTING`: `CONFLICTING`.
- No supported or inferred polarity: `UNKNOWN`.

`UNKNOWN` is explicitly not interpreted as `FALSE`. An observed but unsupported proposition does not answer the question. A proposition's existence or a matching structure alone is insufficient.

## 8. Current verified test coverage

Tests inspected on the audited branch:

- `tests/runtime/test_conversation_loop.py`
  - Direct supported CBit question returns `ANSWERED`.
  - An unsupported/unrecorded question returns `UNKNOWN`, not false.
  - The question act does not depend on a question mark.
- `tests/runtime/test_adversarial_reasoning.py`
  - Open-slot query returns a recorded value rather than inventing another.
  - Unknown personal facts remain unknown.
  - A contradictory pair of temporary assumptions is reported as `CONFLICTING`.
  - A symbolic arithmetic word-problem question is explicitly skipped because the CBit question engine does not yet have an arithmetic word-problem solver.
- `tests/runtime/test_cbit_conversation.py`
  - CBit tuple parsing and formatting.
  - Exact matching, context separation, optional-role matching, nested-proposition references, and open-slot pattern matching.
  - Observing a CBit without evidence leaves it epistemically unknown.
- `tests/knowledge/test_triple_reasoner.py` and the triple-rule tests
  - Evidence assessment, derivation traces, and explicit rule inference behavior.

There is no dedicated `tests/runtime/test_cbit_question.py` in this branch. The current question behavior is covered indirectly by conversation-loop and adversarial tests. The branch should add direct tests for the question parser and answer function rather than relying only on end-to-end message tests.

## 9. Gaps and recommended next tests

These are investigation findings, not claims that the behavior is already implemented:

1. **Branch non-mutation:** snapshot the original interface before and after a question with assumptions and inference; assert byte-for-byte/equality-equivalent state.
2. **Assumption override:** test a stored positive fact followed by `ASSUME FALSE`, and the reverse. Verify that only the branch changes and that the chosen polarity controls branch inference.
3. **Assumption-derived inference:** register a two-premise rule, supply premises as temporary assumptions, ask for the conclusion, and inspect the full derivation back to both assumption evidence records.
4. **Context isolation:** ensure assumptions and rule conclusions do not cross contexts.
5. **QUAD/PENTA exactness:** verify closed queries distinguish base triples from propositions with additional roles and preserve role identity.
6. **Open-query shape:** decide whether open patterns should match extended CBits. If yes, add explicit optional-field filters; if no, reject extended CBits. Do not leave this implicit.
7. **Open-query polarity:** return a conflict state when both polarities are supported, rather than treating any non-unknown match as a generic answer.
8. **Open-query provenance:** test that returned matches preserve all relevant evidence and derivation paths.
9. **Non-rule derivations:** decide whether the hypothetical branch should preserve/rebuild non-registered derivations or explicitly declare them unavailable.
10. **Inference budget:** test both fixed-point convergence and budget exhaustion, and ensure callers cannot mistake an incomplete search for a complete negative result.
11. **Question-specific rule scope:** establish whether registered triple rules are the intended full inference scope for CBit questions or whether additional CBit-native reasoners should be invoked through explicit, proof-preserving adapters.
12. **Arithmetic integration:** keep arithmetic separate until the CBit question path has an explicit representation for quantity operations, evidence-bound inputs, derived measurements, and derivation provenance. The skipped word-problem test correctly marks this as not currently integrated.

## 10. Architectural conclusion

The CBit question system already has a real, inspectable mechanism: strict CBit query parsing, exact or open-slot matching, snapshot-isolated assumptions, registered symbolic triple-rule inference, evidence-aware polarity classification, and an explicit unknown state.

The next step is not to invent another question pipeline. It is to strengthen and test the boundaries of this one—especially branch isolation, proof provenance, open-query semantics, and which reasoning engines are intentionally part of a CBit question.

No English realization behavior is specified by this note.


## Hypothetical question derivation invalidation (latest implementation)

The isolated QUESTION path suppresses evidence for the polarity opposed by each temporary assumption. It now preserves derivations selectively rather than clearing the entire derivation registry. The cloned core computes grounded propositions from the restored core's post-suppression SUPPORTED assessments (including its confidence/provenance rules), then repeatedly adds conclusions whose complete premise sets are grounded. Derivations with unsupported premises are removed; alternate independent derivations and downstream proofs remain when their support is grounded. Unsupported derivation cycles do not establish themselves because the closure starts only from direct active support (or explicit zero-premise derivations).

The registered triple-rule engine subsequently performs its existing owner-scoped rebuild. Evidence-linked quantity and spatial records are cleaned in the hypothetical snapshot when their evidence/derivation dependencies are removed. The original workspace remains unchanged. The implementation is covered by the expanded direct CBit question test module; local verification is still required after pulling the commit.

A proposition with some supporting evidence is not automatically a valid root: the normal SemanticCore assessment is consulted first, so challenged or conflicting propositions cannot ground downstream derivations. The closure is least-fixed-point based and does not allow unsupported cycles to self-support.
