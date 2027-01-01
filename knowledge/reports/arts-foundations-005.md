# Batch Report: Arts Foundations 005

- **Batch:** `arts-foundations-005`
- **Branch:** `knowledge/transcriber-protocol-v1`
- **Protocol:** v1
- **Date:** 2026-12-30
- **Status:** Source-backed candidates; no promotion.

## Scope

This batch adds further visual-work concepts and extends architectural classification using Getty AAT hierarchy records. The batch deliberately distinguishes buildings from institutions and keeps the AAT's cataloguing scope explicit.

## Sources

1. Getty Research Institute, *Mosaics (visual works) — Getty AAT 300015342* — https://www.getty.edu/vow/AATFullDisplay?find=300265019&logic=AND&note=&subjectid=300015342
2. Getty Research Institute, *Micromosaics — Getty AAT 300264561* — https://www.getty.edu/vow/AATFullDisplay?find=ink&logic=AND&note=&subjectid=300264561
3. Getty Research Institute, *Enamelware — Getty AAT 300311497* — https://www.getty.edu/vow/AATFullDisplay?find=&logic=AND&note=&subjectid=300311497
4. Getty Research Institute, *Visual Works hierarchy — Getty AAT* — https://www.getty.edu/research/vocabularies/aat/300179869
5. Getty Research Institute, *Hierarchical Relationships — Single Built Works hierarchy* — https://www.getty.edu/publications/vocabularies-editorial-guidelines/aat-guidelines/3_editorial_rules/3.1/
6. Getty Research Institute, *Churches (buildings) — Getty AAT 300007466* — https://www.getty.edu/research/vocabularies/aat/300007466
7. Getty Research Institute, *Theaters (buildings) — Getty AAT 300007117* — https://www.getty.edu/research/vocabularies/aat/300007117
8. Getty Research Institute, *Libraries (buildings) — Getty AAT 300006824* — https://www.getty.edu/vow/AATFullDisplay?find=&logic=AND&note=&subjectid=300006824
9. Getty Research Institute, *Structures (single built works) — Getty AAT 300004794* — https://www.getty.edu/research/vocabularies/aat/300004794
10. Getty Research Institute, *Truss bridges — Getty AAT 300418009* — https://www.getty.edu/vow/AATFullDisplay?find=&note=work&subjectid=300418009

## Counts

- Sources: **10**
- Candidate CBits: **23**
- Provenance links: **23**
- Unresolved items: **2**
- Conflict sets: **0**
- Promotion performed: **NO**

## Interpretation boundaries

- Mosaics and micromosaics follow the Getty AAT hierarchy.
- Churches and theatres are classified as buildings, not performances or institutions.
- Libraries are explicitly represented as buildings; do not conflate them with library institutions.
- The built-works category includes structures that may not be buildings or artworks in the narrow sense.

## Validation

- All CBits use the existing three-component `IS_A` predicate.
- Every candidate has proposition-level provenance.
- Two scope questions are retained as unresolved.
- **No automated tests or runtime parser validation were run.** Local validation remains required before ingestion.

**Promotion performed: NO.**
