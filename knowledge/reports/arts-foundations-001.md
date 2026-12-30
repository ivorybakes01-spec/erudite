# Batch Report: Arts Foundations 001

- **Batch:** `arts-foundations-001`
- **Branch:** `knowledge/transcriber-protocol-v1`
- **Protocol:** v1
- **Date:** 2026-12-30
- **Status:** Initial source-backed candidate batch; not approved knowledge.

## Scope

A first-pass foundation covering performing arts, UNESCO's intangible-cultural-heritage domains, the UNESCO culture/arts framework's expressive modalities, and the scope of the Getty Art & Architecture Thesaurus. This batch deliberately does not attempt an exhaustive art taxonomy.

## Sources consulted

1. UNESCO, *Performing arts (such as traditional music, dance and theatre)* — https://ich.unesco.org/en/performing-arts-00054
2. UNESCO, *Intangible Cultural Heritage* — https://www.unesco.org/en/intangible-cultural-heritage
3. UNESCO, *Framework for Culture and Arts Education* (2024) — https://www.unesco.org/sites/default/files/medias/fichiers/2024/02/WCCAE_UNESCO%20Framework_EN_0.pdf
4. Getty Research Institute, *About the Vocabularies / Art & Architecture Thesaurus* — https://www.getty.edu/research-conservation/tools-databases/vocabularies/about/
5. Baker University Libraries, *HUM 3610: Art Appreciation — What is Art?* — https://guides.baker.edu/HUM3610

## Candidate output

- Sources registered: **5**
- Candidate CBits: **8** (6 CANDIDATE; 2 NEEDS_REVIEW)
- Provenance links: **8**
- Unresolved items: **2**
- Conflict sets: **0** (no direct contradiction was asserted from this limited source set)

The candidate propositions cover music, dance, and theatre as performing arts; performing arts, oral traditions, and traditional craftsmanship as UNESCO intangible-heritage domains; and architecture/decorative arts as concepts within Getty AAT's stated scope.

## Important limitations

The frameworks are not interchangeable. UNESCO's five domains classify intangible cultural heritage, not all artistic disciplines. Getty AAT is a controlled vocabulary with a defined scope, not a universal philosophical taxonomy. Broad art classifications vary, and disciplines overlap. The unresolved records preserve this issue rather than forcing a single hierarchy.

This batch does not cover visual-art subdisciplines in depth, literature, film, photography, digital arts, music theory, art history, aesthetics, art criticism, conservation, or regional/Indigenous traditions. These should become focused follow-on batches.

## Validation

- Candidate tuple form checked against the repository's `docs/CBIT_RULEBOOK.md`.
- The documented canonical CBit shape is three required components with optional named components; this batch uses only simple triples.
- Two proposed Getty AAT scope mappings were downgraded to NEEDS_REVIEW because the source's wording does not clearly warrant the proposed IS_A relation.
- All candidates have provenance links and use the permitted `CANDIDATE` state.
- No tests were run. Runtime ingestion/validator tooling is not yet implemented.
- This is structural transcription review, not factual adjudication.

**Promotion performed: NO.** All propositions remain candidates.
