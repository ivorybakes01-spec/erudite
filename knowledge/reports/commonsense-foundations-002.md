# Common Sense Foundations 002 — Manual Transcription Report

- **Batch:** `commonsense-foundations-002`
- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Protocol:** Transcriber Protocol v1
- **Status:** Candidate knowledge only; no promotion.

## Scope and counts

| Area | Candidates |
|---|---:|
| Furniture and furniture subtypes | 30 |
| Vehicle classes | 4 |
| Transportation modes | 4 |
| **Total** | **38** |

- Sources: **3**
- Provenance links: **38**
- CandidateEnvelope v2 records: **38**
- Unresolved encoding/scope items: **4**
- Conflict sets: **0**
- Candidate lifecycle records: **38 CANDIDATE**
- Promotions: **0**

## Sources

1. NCERT/PSSCIVE, *Housekeeping Attendant Manual Cleaning — Class IX*, Session 2, furniture classification, printed pages 160–162. This is a government educational textbook.
2. Graham et al., *Modeling Intermodal Transportation Systems: Establishing a Common Language*, vehicle and route definitions, printed pages 11–12.
3. Smithsonian Science Education Center, *Energy! Part 5: Using Energy to Get Around*, light/heavy-duty vehicle groupings, printed pages 143–145.

## Manual decisions

- Thirty furniture entries were individually transcribed from the NCERT/PSSCIVE textbook's explicit furniture, seating, sleeping/lying, table, and storage lists.
- Vehicle and mode entries were individually transcribed from the academic terminology paper's explicit definitions.
- All 38 envelopes preserve ASSERTED, POSITIVE, KIND, EVERY, source-defined context, and NOT_ADJUDICATED truth status.
- The Smithsonian's light-duty/heavy-duty groupings were **not** turned into universal IS_A claims because the source describes typical use. This preserves genericity instead of inflating a typical classification into an exceptionless one.

## Unresolved rather than guessed

1. Furniture functions (seating, reclining, sleeping, storage) need a reviewed purpose/function relation.
2. Furniture materials (wood, bamboo, wicker/rattan, metal, plastic, glass) need a reviewed material relation.
3. Vehicle transport of passengers/cargo needs a reviewed functional relation.
4. Light-duty/heavy-duty vehicle groupings need generic/typical semantics rather than universal IS_A.

## Validation performed

- 38 candidate IDs and 38 CBit strings are unique within the batch.
- Each candidate has one provenance link; each link resolves to one of the three source records and its candidate.
- All 38 candidates use the documented three-component IS_A form.
- All 38 candidate IDs have matching version-2 semantic envelopes.
- No conflicts, promotions, or approved-store writes.

## Validation not performed

- No local Python tests were executed.
- No runtime CandidateEnvelope.from_dict(), CBit parser, or ingestion tests were executed.
- The checks above establish manual record structure and reference integrity, not factual adjudication or runtime acceptance.

**No candidate was promoted.**
