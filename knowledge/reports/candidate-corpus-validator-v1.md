# Candidate corpus validator v1

## Purpose

The repository has a canonical CBit data model and a separate English language parser. The English parser does not parse stored parenthesized CBit tuple strings. This validator therefore does not mislabel language-parser acceptance as CBit acceptance.

## Validation layers

1. Parse the repository's current three-component stored tuple notation.
2. Validate CandidateEnvelope v2 using the production `CandidateEnvelope.from_dict` loader and production semantic enums.
3. Check predicate names against the production `RELATIONS` registry.
4. Construct each triple through the production `TripleReasoner.create_cbit` core-model path.
5. Check candidate/envelope ID and CBit alignment.
6. Check batch source and provenance references.
7. Detect exact duplicate CBit strings across all candidate batch directories.

## Scope and limitations

- This is structural and core-model validation, not factual adjudication.
- It does not approve candidates or modify approved knowledge.
- It supports only three-component stored tuple strings. QUAD/PENTA serialization needs an explicit canonical format and parser before being accepted.
- It does not claim that the English parser accepts CBit tuple strings.
- It does not independently verify external source rights or factual claims.

## Tests

Four unit tests cover tuple parsing, malformed tuple rejection, CandidateEnvelope/core-model validation, and rejection of unregistered predicates. Test execution remains pending until run in a repository environment.
