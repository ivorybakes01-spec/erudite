# commonsense-animal-groups-006

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Scope and counts

This batch adds source-backed animal-group classifications across selected invertebrate phyla, chordates, and vertebrate groups. It records classifications and explicit examples only; it does not add properties, habitat claims, diets, parts, or causal explanations.

| Record | Count |
|---|---:|
| Candidate propositions | 51 |
| CandidateEnvelope v2 records | 51 |
| Sources | 12 |
| Provenance links | 51 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. OpenStax, [15.2 Sponges and Cnidarians](https://openstax.org/books/concepts-biology/pages/15-2-sponges-and-cnidarians).
2. OpenStax, [15.3 Flatworms, Nematodes, and Arthropods](https://openstax.org/books/concepts-biology/pages/15-3-flatworms-nematodes-and-arthropods).
3. OpenStax, [15.4 Mollusks and Annelids](https://openstax.org/books/concepts-biology/pages/15-4-mollusks-and-annelids).
4. OpenStax, [28.5 Nematodes and Tardigrades](https://openstax.org/books/biology-2e/pages/28-5-superphylum-ecdysozoa-nematodes-and-tardigrades).
5. OpenStax, [28.6 Arthropods](https://openstax.org/books/biology-2e/pages/28-6-superphylum-ecdysozoa-arthropods).
6. OpenStax, [28.7 Deuterostomia](https://openstax.org/books/biology-2e/pages/28-7-superphylum-deuterostomia).
7. OpenStax, [29.1 Chordates](https://openstax.org/books/biology-2e/pages/29-1-chordates).
8. OpenStax, [29.2 Fishes](https://openstax.org/books/biology-2e/pages/29-2-fishes).
9. OpenStax, [29.3 Amphibians](https://openstax.org/books/biology-2e/pages/29-3-amphibians).
10. OpenStax, [29.5 Birds](https://openstax.org/books/biology-2e/pages/29-5-birds).
11. OpenStax, [29.6 Mammals](https://openstax.org/books/biology-2e/pages/29-6-mammals).
12. Smithsonian National Museum of Natural History, [Vertebrate Zoology](https://naturalhistory.si.edu/research/vertebrate-zoology).

## Encoding decisions

- All candidates use documented `IS_A` with exactly three tuple components.
- CandidateEnvelope v2 records use the canonical implementation shape: ASSERTED, POSITIVE, KIND, EVERY, source-defined classification context, and `NOT_ADJUDICATED` truth status.
- No taxonomic transitivity is assumed. Every candidate is directly supported by its own source locator.
- The informal vertebrate/invertebrate division and pedagogical fish grouping are explicitly source-scoped.
- No bird/reptile relationship was asserted because the source discusses the phylogenetic nuance and pedagogical grouping separately.

## Unresolved items

1. Fish is a useful teaching grouping but not a single exclusive clade; phylogenetic representation needs deliberate handling.
2. Vertebrate/invertebrate is an informal division, not two equal formal taxonomic ranks.
3. Bird/reptile lineage treatment requires an explicit phylogenetic-versus-pedagogical ontology policy.
4. Eutherian/placental mammal canonical naming needs a synonym/label policy.

## Validation

- Candidate propositions were compared against the existing corpus before the batch files were created; no exact duplicate CBits were retained.
- Candidate/envelope correspondence, unique IDs, source/provenance references, tuple shape, and documented predicate use were checked.
- All candidate records remain CANDIDATE; no promotions or approved-store writes occurred.
- **Not run:** local Python tests, canonical CBit parser/runtime ingestion tests, or semantic adjudication.

**Approved knowledge was not modified.**
