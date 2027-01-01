# Candidate corpus validator v1

## Purpose

The repository has a canonical CBit data model and a separate English language parser. The English parser does not parse stored parenthesized CBit tuple strings. This validator does not mislabel language-parser acceptance as CBit acceptance.

## Validation layers

1. Parse the stored three-component parenthesized CBit tuple form.
2. Validate CandidateEnvelope v2 using the production `CandidateEnvelope.from_dict` loader and production semantic enums.
3. Treat predicate names as open vocabulary. The production `RELATIONS` registry provides optional metadata and inference behavior for known predicates; an unregistered predicate is not invalid.
4. Construct each triple through the production `TripleReasoner.create_cbit` core-model path.
5. Check candidate/envelope ID and CBit alignment.
6. Check batch source and provenance references.
7. Detect exact duplicate CBit strings across all candidate batch directories.
8. Explicitly list legacy candidate batches that do not yet have CandidateEnvelope v2; they are not counted as validated.
9. Continue across invalid batches and report each error rather than stopping at the first failure.

## Scope and limitations

- This is structural and core-model validation, not factual adjudication.
- It does not approve candidates or modify approved knowledge.
- It supports only three-component stored tuple strings. QUAD/PENTA serialization needs an explicit canonical format and parser before being accepted.
- It does not claim that the English parser accepts CBit tuple strings.
- It does not independently verify external source rights or factual claims.
- The corpus command exits non-zero if any legacy batch is skipped, an invalid batch is found, or an exact duplicate is found.

## Tests

GitHub Actions run [53102284646](https://github.com/ivorybakes01-spec/erudite/actions/runs/53102284646) completed successfully on Python 3.12:

```
Ran 4 tests in 0.001s

OK
```

The four tests cover canonical triple parsing, malformed tuple rejection, CandidateEnvelope/core-model validation, and acceptance of an unregistered but structurally valid predicate.

## Pending validation

- Run the validator against a local full corpus checkout after the envelope migration and predicate review are incorporated.
- Add explicit support for QUAD/PENTA tuple serialization before claiming higher-arity validation.\n- Add predicate-definition/semantic-learning validation separately from structural CBit validity; unknown predicates remain valid but semantically uninterpreted until learned or defined.
- Complete factual and source-rights review independently of structural validation.


## Full corpus beta validation

GitHub Actions run [#53166486731](https://github.com/ivorybakes01-spec/erudite/actions/runs/53166486731) completed successfully on Python 3.12 after the legacy envelope migration and cross-batch provenance correction.

- **40 / 40 candidate batches validated**
- **1,167 / 1,167 candidates matched to CandidateEnvelope v2 records**
- **227 source records validated**
- **1,181 provenance records validated**
- **0 invalid batches**
- **0 batches skipped for missing CandidateEnvelope v2**
- **0 exact duplicate CBit strings across the corpus**
- **5 / 5 focused validator tests passed**

The audit also confirmed that provenance links may legitimately refer to a candidate in another batch. The validator now checks candidate, source, and provenance identifiers against corpus-wide sets rather than incorrectly requiring every provenance link to be batch-local. A dedicated test covers this case.

This is structural and core-model validation only. It does not establish factual truth, source-rights clearance, or human approval. All candidate lifecycle statuses are preserved and all envelopes remain NOT_ADJUDICATED.


## Full beta corpus validation

GitHub Actions run [#53167415272](https://github.com/ivorybakes01-spec/erudite/actions/runs/53167415272) completed successfully on Python 3.12 after integrating the five beta knowledge workstreams.

- **59 / 59 candidate batches structurally validated**
- **1,737 / 1,737 candidates matched to CandidateEnvelope v2 records**
- **282 source records validated**
- **1,751 provenance records validated**
- **0 invalid batches**
- **0 batches skipped for missing CandidateEnvelope v2**
- **8 / 8 focused validator tests passed**
- **2 exact duplicate CBit identities reported for review**

The two duplicate identity groups are:
1. `(PRECIPITATION IS_A WATER_CYCLE_PROCESS)` in `commonsense-cloud-formation-032` and `commonsense-foundations-001`.
2. `(UNBALANCED_FORCE CAUSES CHANGE_IN_MOTION)` in `commonsense-newtonian-motion-laws-040` and `commonsense-physical-interactions-019`.

They remain unchanged because both carry separate source/provenance context. The validator reports them as deduplication-review warnings rather than treating otherwise well-formed CBits as structurally invalid. No automatic merging or lifecycle changes were made.

The tuple parser supports open-vocabulary multiword predicates (for example, `DOES EAT` and `CAN DEVELOP_INTO`) while retaining the three-component subject/predicate/object structure. The 18 species-level aquatic interaction envelopes were corrected from the unsupported `INSTANCE` scope to `KIND`, retaining their `SOME` quantification.

This run establishes structural/core-model readiness for the integrated candidate corpus only. It does not establish factual truth, source-rights clearance, or human approval. All candidate statuses are preserved and all envelopes remain NOT_ADJUDICATED.


## Read-only candidate knowledge integration

The beta integration adds `eru/knowledge/candidate_knowledge.py`, a read-only index over validated candidate/envelope pairs. `ReasoningWorkspace.load_candidate_knowledge(...)` attaches this index separately from the canonical `SemanticCore`.

The index:
- validates each candidate/envelope pair through the production CandidateEnvelope and CBit core model;
- preserves open-vocabulary, multiword predicates;
- retains lifecycle status, scope, quantification, context, qualifiers, source metadata, and provenance IDs;
- returns DRAFT and CANDIDATE records by default;
- excludes NEEDS_REVIEW unless explicitly requested, and never returns REJECTED or SUPERSEDED records as active candidates;
- explains every returned record as NOT_ADJUDICATED;
- never writes candidate propositions into the established SemanticCore or promotes them.

GitHub Actions run [#53170647864](https://github.com/ivorybakes01-spec/erudite/actions/runs/53170647864) passed on Python 3.12:
- **17 / 17 focused tests passed**, including full-corpus candidate-index loading.
- The full index loaded **1,737 candidate records** across the integrated corpus.
- The established SemanticCore remained empty in the isolated integration test, demonstrating that candidate retrieval does not silently promote or assert candidate knowledge.
- The complete corpus validator also passed: 59/59 batches, 1,737/1,737 envelope pairs, 282 sources, 1,751 provenance records, zero invalid batches, zero missing envelopes, and two duplicate identity groups retained for review.

This is read-only candidate retrieval, not yet candidate-aware multi-premise inference. Runtime inference must explicitly preserve candidate status and all premise provenance before any candidate-derived conclusion can be offered.


## Candidate-only inference boundary

The candidate knowledge index now exposes a deliberately narrow inference operation through `ReasoningWorkspace.infer_candidate_knowledge(...)`.

It applies only the existing registered `IS_A` inheritance rule, and only when:
- the requested predicate is explicitly registered as inheritable;
- both premises are active DRAFT/CANDIDATE records (or NEEDS_REVIEW only when explicitly opted in);
- both premises have positive polarity and ASSERTED semantic status;
- scope, quantification, context, and modality match exactly.

The result is an `INFERRED_NOT_ADJUDICATED` candidate carrying both premise candidate IDs and all premise provenance IDs. It is not written to SemanticCore, does not become an established fact, and does not infer behavior for an unregistered/open predicate.

GitHub Actions run [#53170809293](https://github.com/ivorybakes01-spec/erudite/actions/runs/53170809293) passed on Python 3.12:
- **20 / 20 focused tests passed**.
- Full candidate index loading and workspace attachment passed.
- Candidate-only `IS_A` inheritance passed with both premises and provenance retained.
- An unregistered multiword predicate did not acquire inheritance semantics.
- The complete 59-batch corpus validator passed again with 1,737 candidate/envelope pairs, 282 sources, 1,751 provenance records, zero invalid batches, and the same two duplicate identity groups.


## Open predicate syntax correction

The stored CBit tuple parser no longer restricts the predicate field to uppercase identifier tokens. It accepts any non-empty predicate text that does not break the enclosing tuple delimiters, including multiword, lowercase, and punctuation-bearing predicate text. Subject and object retain their current canonical identifier syntax.

Predicate registry membership remains optional metadata only. Unknown predicates are structurally valid and retrievable; they simply receive no automatic inference behavior. Candidate predicate lookup is case-insensitive while the original predicate text is preserved in the record.

GitHub Actions run [#53171049529](https://github.com/ivorybakes01-spec/erudite/actions/runs/53171049529) passed on Python 3.12:
- **22 / 22 focused tests passed**.
- Free-form predicate parsing and lookup tests passed.
- Candidate-only registered inheritance tests passed.
- Full corpus validation passed again: 59/59 batches, 1,737/1,737 candidate/envelope pairs, 282 sources, 1,751 provenance records, zero invalid batches, zero missing envelopes, and two duplicate identity groups retained for review.


## Additional registered candidate inference paths

Candidate-only inference now also supports:
- explicitly registered transitive relations, including temporal `BEFORE`;
- explicitly registered directional implications, including `WILL` → `CAN` and the other declared modal implications.

These rules do not apply to arbitrary predicates. Transitive inference requires two positive ASSERTED candidate premises with exactly matching scope, quantification, context, and modality. Implication inference retains its single premise. Every result retains premise candidate IDs and provenance IDs and remains `INFERRED_NOT_ADJUDICATED`. No inferred result is written to SemanticCore.

GitHub Actions run [#53171237277](https://github.com/ivorybakes01-spec/erudite/actions/runs/53171237277) passed on Python 3.12:
- **25 / 25 focused tests passed**.
- Candidate-only `IS_A` inheritance, temporal transitivity, and modal implication tests passed.
- Context mismatch blocks transitive inference.
- Unregistered free-form predicates remain storable and retrievable but do not gain inferred semantics.
- Full corpus validation passed: 59/59 batches, 1,737/1,737 candidate/envelope pairs, 282 sources, 1,751 provenance records, zero invalid batches, zero missing envelopes, and two duplicate identity groups.


## Registered temporal and modal inference

The candidate-only inference API now composes three bounded rule families:
1. `IS_A` inheritance for registered inheritable predicates.
2. Two-premise transitivity for predicates explicitly marked transitive in relation metadata, including `BEFORE`.
3. One-premise directional implications explicitly declared in relation metadata, including `WILL` → `CAN`.

Every derived candidate remains `INFERRED_NOT_ADJUDICATED`. Two-premise rules require exact agreement on polarity, semantic status, scope, quantification, context, and modality. Arbitrary open predicates remain valid but do not gain automatic inference rules.

GitHub Actions run [#53171237277](https://github.com/ivorybakes01-spec/erudite/actions/runs/53171237277) passed on Python 3.12:
- **25 / 25 focused tests passed**.
- Full candidate corpus loading, workspace attachment, inheritance, transitivity, modal implication, context mismatch rejection, and open-predicate behavior passed.
- Full corpus validation remained 59/59 batches, 1,737 candidates/envelopes, 282 sources, 1,751 provenance records, zero invalid batches, and zero skipped batches.
