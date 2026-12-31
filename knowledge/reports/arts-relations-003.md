# Arts Relations 003 — Drawings and depicted subjects

## Summary

- **17 candidate CBits**
- **14 primary museum source records**
- **17 proposition-level provenance links**
- **13 `DRAW` relations**
- **4 `DEPICTS` relations**
- **0 unresolved records**
- **0 conflict records**
- **0 promotions**

## Scope and method

This batch broadens the corpus beyond the previous artist-to-painting records.

1. The 13 `DRAW` candidates use National Gallery of Art object records that identify an artist and title and whose visual descriptions identify the object as a drawing.
2. The 4 `DEPICTS` candidates use one Met article that explicitly describes elements in Degas's *The Dance Class*. Each proposition records only an element the article names.
3. Both predicates are already documented in `docs/CBIT_MODEL_RULEBOOK.md`; no predicate was invented.
4. The batch does not use AI-generated visual descriptions as evidence. It does not infer depicted subjects from titles or from visual guesswork.

## Predicate distribution

| Predicate | Count | Meaning in this batch |
|---|---:|---|
| `DRAW` | 13 | Museum-catalogued artist-to-drawing relation |
| `DEPICTS` | 4 | Artwork-to-explicitly-named depicted subject |

## Important limits

- A museum's artist field is preserved as catalogue attribution, not elevated to independent proof of authorship.
- The four `DEPICTS` propositions are all grounded in one museum-authored explanatory article. They are four distinct claims, but they are not four independent sources.
- The `DRAW` records are drawn from one museum collection. This gives a consistent catalogue basis, not broad institutional consensus.
- No stylistic, historical-influence, or interpretive relationships are inferred.

## Validation

- 17 candidate records, 14 source records, and 17 provenance links were generated.
- All provenance references resolve to a source and candidate in this batch.
- Candidate CBit strings are unique within the batch.
- Predicate names were checked against the documented rulebook.
- Structural and referential checks were performed remotely.
- **No local Python test suite or runtime ingestion/parser test was run.**

**All records remain CANDIDATE. Nothing was written to approved knowledge.**
