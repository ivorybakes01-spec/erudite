# commonsense-fungi-groups-008

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Scope and counts

This batch adds 19 fungal phyla from a 2024 phylogenomic classification, plus selected source-defined common forms and examples.

| Record | Count |
|---|---:|
| Candidate propositions | 32 |
| CandidateEnvelope v2 records | 32 |
| Sources | 4 |
| Provenance links | 32 |
| Unresolved items | 5 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. Wijayawardene et al., [Classes and phyla of the kingdom Fungi](https://link.springer.com/article/10.1007/s13225-024-00540-z), *Fungal Diversity* (2024).
2. OpenStax, [24.2 Classifications of Fungi](https://openstax.org/books/biology-2e/pages/24-2-classifications-of-fungi).
3. OpenStax, [13.4 Fungi](https://openstax.org/books/concepts-biology/pages/13-4-fungi).
4. NCBI, [Taxonomy Browser: Fungi](https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?name=Fungi).

## Encoding decisions

- The 19 phylum candidates follow the 2024 review's explicit accepted-phylum list.
- All candidates use documented `IS_A` with exactly three tuple components.
- CandidateEnvelope v2 records use ASSERTED, POSITIVE, KIND, EVERY, source-defined classification context, and `NOT_ADJUDICATED` truth status.
- Yeast and mold are recorded only as broad source-defined fungal forms, not as exclusive formal taxa.
- The older Zygomycota and Deuteromycota labels were deliberately excluded from current phylum candidates.
- Lichens were not classified as fungi because the source describes them as symbiotic associations involving a fungus and a photosynthetic partner.

## Unresolved items

1. Historical Zygomycota requires a dated mapping to modern phyla rather than a current phylum assertion.
2. Deuteromycota is a discontinued, polyphyletic form phylum.
3. Yeast and mold are growth-form labels spanning different fungal lineages.
4. The 2024 19-phylum arrangement is a versioned classification; higher-level relationships remain under revision.
5. Lichens are composite symbiotic associations and need more expressive relation semantics than a simple IS_A triple.

## Validation

- The prior corpus contained only the broad `(FUNGI IS_A EUKARYOTE)` classification; none of the 32 new CBits duplicated an existing proposition.
- Candidate/envelope correspondence, unique IDs, source/provenance references, tuple shape, and documented predicate use were checked.
- All candidates remain CANDIDATE; no promotions or approved-store writes occurred.
- **Not run:** local Python tests, canonical CBit parser/runtime ingestion tests, or semantic adjudication.

**Approved knowledge was not modified.**
