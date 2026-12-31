# commonsense-physical-interactions-019

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Why this batch

A first move into practical physical-world common sense: what pushes and pulls are, broad force categories, how forces affect motion and shape, and familiar examples such as pushing a cart, pulling a wagon, kicking a ball, rolling, and falling.

## Counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 24 |
| CandidateEnvelope v2 records | 24 |
| Sources | 7 |
| Provenance links | 24 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [NIST Library — Forces and Motion](https://nist.libguides.com/c.php?g=952602)
2. [New Jersey Department of Education — Physical Sciences standards compilation](https://www.nj.gov/education/standards/science/Docs/UnpackedPhysicalScienceCoreIdeas.pdf)
3. [Science World — Forces](https://www.scienceworld.ca/resource/forces/)
4. [Idaho Public Television — Science Trek: Force and Motion](https://sciencetrek.org/topics/force-and-motion)
5. [Cal Poly Pomona / RESPeCT — Forces and Motion background document](https://www.cpp.edu/respect/resources/documents_3rd/forces/gr3.forces_content_background.pdf)
6. [Carleton College SERC — Forces lesson plans](https://cdn.serc.carleton.edu/files/tides/teaching-materials/physicalscience/forces_lesson_plans_redacted.pdf)
7. [Primary Connections / Australian Academy of Science — Force](https://primaryconnections.org.au/science-content/physical-science-big-ideas/force)

## Encoding decisions

- Used only existing relation names: `IS_A`, `CAUSES`, and `DOES`.
- No new predicates were introduced. No object purpose was forced into `IS_A` or `DOES`.
- Generic source descriptions and illustrative examples are not treated as universal events.
- Force taxonomies vary across educational sources; no broader unification was invented.
- Causal tuples omit some physical boundary conditions; this limitation is recorded for human review.
- Source reuse rights were not independently cleared. The batch remains isolated and DRAFT.

## Validation

- Batch-local structural inspection: 24 candidates, 24 envelopes, 7 sources, 24 provenance links, 4 unresolved items, 0 conflicts.
- Unique candidate IDs/CBits, candidate-envelope alignment, three-field tuple shape, registered relation names, and provenance references checked.
- All candidates remain DRAFT because canonical parser acceptance was not run.
- **Not run:** canonical parser acceptance, local Python tests, corpus-wide duplicate scan, factual adjudication, source-rights clearance.

**No candidate was promoted. Approved knowledge was not modified.**
