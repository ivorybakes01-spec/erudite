# Film, Photography, Anime & Studio Ghibli — Batch 001

## Summary

- **58 candidate CBits**
- **8 source records**
- **58 proposition-level provenance links**
- **1 unresolved encoding gap**
- **0 conflict records**
- **0 promotions**

## Coverage

| Area | Candidate count | Scope |
|---|---:|---|
| Photography | 19 | Historical processes, print types, techniques, and documented roles of photography |
| Film | 9 | Cinematography, editing, transitions, sound categories, screenwriting |
| Anime and studios | 6 | Japanese animation history and animation-studio classifications |
| Studio Ghibli catalogue | 24 | Officially catalogued titles, with a deliberately narrow meaning |

## Important encoding decisions

- All candidates use the documented `IS_A` predicate. No new relation vocabulary was invented.
- Photography process and technique classifications are grounded in MoMA and George Eastman Museum glossaries.
- Film-language classifications use BFI educational material hosted by Screen Scotland; screenwriting is supported by a BFI article.
- Japanese animation history is sourced from the Japan Agency for Cultural Affairs.
- Studio Ghibli's official history supports its classification as an animation studio.
- The Ghibli title candidates mean only that the title appears in the official Studio Ghibli works catalogue. They do **not** claim sole production, ownership, or authorship. This distinction matters for co-productions and works whose production history is more complicated.
- `Nausicaä of the Valley of the Wind` is included because it appears in the official catalogue, but its candidate note and provenance explicitly preserve the official page's statement that it was produced by Topcraft. Catalogue listing is not equated with production by Studio Ghibli.

## Deliberately not encoded

The sources also give us useful named creator-to-work facts: directors, producers, screenwriters, composers, and animation studios. However, the current rulebook does not document the necessary predicates (for example, `DIRECTED_BY`, `PRODUCED_BY`, or `PHOTOGRAPHED_BY`). These were not smuggled into `IS_A` tuples. One unresolved encoding-gap record captures this for schema review.

## Validation

- Candidate/source/provenance records were structurally checked remotely.
- All candidate records have a provenance link; all source and provenance references resolve.
- All CBits use the documented `IS_A` predicate.
- Cross-batch duplicate check against all ten candidate batches: **313 unique candidate IDs and 313 unique CBit strings**; no duplicate propositions or IDs were found.
- **No local Python tests or runtime ingestion/parser tests were run.**

**All records remain CANDIDATE. No approved knowledge was modified.**
