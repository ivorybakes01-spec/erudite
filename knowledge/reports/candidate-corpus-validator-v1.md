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
