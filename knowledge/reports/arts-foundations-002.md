# Batch Report: Arts Foundations 002

- **Batch:** `arts-foundations-002`
- **Branch:** `knowledge/transcriber-protocol-v1`
- **Protocol:** v1
- **Date:** 2026-12-30
- **Status:** Source-backed candidate batch; no approval or promotion.

## Scope and method

This batch expands the initial arts seed into a source-scoped classification across visual works, performing arts, literary genres, and selected subtypes. Each edge is encoded as a three-component CBit using the existing `IS_A` predicate. The batch deliberately avoids inventing predicates for artistic medium, technique, component, or influence relationships.

The Getty AAT is treated as a controlled vocabulary with its own hierarchy, not as a universal ontology. UNESCO's performing-arts grouping and the Poetry Foundation's literary genre grouping are retained as separate source frameworks. Overlap is expected; these hierarchies are not forced into one mutually exclusive tree.

## Sources

1. UNESCO, *Performing arts (such as traditional music, dance and theatre)* — https://ich.unesco.org/en/performing-arts-such-as-traditional-music-dance-and-theatre-00054
2. Getty Research Institute, *Visual Works hierarchy — Art & Architecture Thesaurus* — https://www.getty.edu/research/vocabularies/aat/300179869
3. Getty Research Institute, *Hierarchical Relationships — Getty Vocabulary Editorial Guidelines* — https://www.getty.edu/publications/vocabularies-editorial-guidelines/aat-guidelines/3_editorial_rules/3.1/
4. Getty Research Institute, *Paintings (visual works) — Getty AAT 300033618* — https://www.getty.edu/research/vocabularies/aat/300033618
5. Getty Research Institute, *Sculpture (visual works) — Getty AAT 300047090* — https://www.getty.edu/research/vocabularies/aat/300047090
6. Getty Research Institute, *Photographs — Getty AAT 300046300* — https://www.getty.edu/research/vocabularies/aat/300046300
7. Getty Research Institute, *Prints (visual works) — Getty AAT 300041273* — https://www.getty.edu/research/vocabularies/aat/300041273
8. Getty Research Institute, *Drawing (image-making) — Getty AAT 300054196* — https://www.getty.edu/research/vocabularies/aat/300054196
9. Poetry Foundation, *Genre — Glossary of Poetic Terms* — https://www.poetryfoundation.org/education/glossary/genre

## Candidate inventory

- Registered sources: **9**
- Candidate CBits: **44**
- Two duplicate propositions were consolidated with their additional source links retained on the canonical candidates.
- Proposition-level provenance links: **47**
- Unresolved items: **3**
- Conflict sets: **0**
- Approved/promotion actions: **0**

### Coverage

- Visual works: paintings, sculpture, photographs, prints, drawings, ceramic ware, collages, calligraphy, environmental art, fiber art, video art, and performance art.
- Performing arts: vocal music, instrumental music, dance, theatre, pantomime, and sung verse.
- Literature: fiction, nonfiction, poetry, and drama as broad literary genres; epic, lyric, narrative, satirical, and prose poetry as poetry subgenres.
- Selected visual-work subtypes: painting forms, print/engraving hierarchy, ceramic forms, and sculpture examples.
- Drawing is separately recorded as an image-making process; it is not conflated with drawings as visual objects.

## Interpretation boundaries

1. `PERFORMANCE_ART IS_A VISUAL_WORKS` is the Getty AAT visual-arts classification. It is not equated with UNESCO's wider performing-arts domain.
2. Literary genre membership is non-exclusive and fluid; the source itself warns of overlap and change.
3. Getty AAT's hierarchy is a controlled vocabulary. These candidate edges are not claims that its hierarchy is the only correct taxonomy.
4. The CBit tuple does not carry vocabulary provenance/context internally. The source records and provenance links preserve that distinction externally; any later ingestion must retain them.

## Validation

- Candidate syntax was authored to the documented three-component CBit form.
- `IS_A` is an established predicate in the repository's CBit rulebook.
- Each candidate has at least one provenance link and every provenance link points to a registered source.
- All candidates use the permitted `CANDIDATE` lifecycle state.
- Three scope items remain unresolved.
- **Automated tests were not run.** The GitHub connector used here can commit repository files but cannot execute the local Python test suite or the runtime parser. Do not treat this as a verified ingestion pass.

**Promotion performed: NO.** All propositions remain isolated candidates.
