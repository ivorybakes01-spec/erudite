# commonsense-human-heart-anatomy-011

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; all OpenStax-derived records are NEEDS_REVIEW pending source-rights review; no promotion or approved-store write.

## Scope and counts

This batch transcribes 26 explicit whole-to-component relationships from OpenStax Anatomy and Physiology 2e, section 19.1, covering selected chambers, wall layers, septa, valves, auricles, and ventricular internal structures.

| Record | Count |
|---|---:|
| Candidate propositions | 26 |
| CandidateEnvelope v2 records | 26 |
| Sources | 2 |
| Provenance links | 26 |
| Unresolved items | 2 |
| Conflict sets | 0 |
| NEEDS_REVIEW lifecycle records | 26 |
| Promotions | 0 |

## Sources

1. OpenStax, [19.1 Heart Anatomy](https://openstax.org/books/anatomy-and-physiology-2e/pages/19-1-heart-anatomy).
2. OpenStax, [19.1 Heart Anatomy — Chapter Review](https://openstax.org/books/anatomy-and-physiology-2e/pages/19-chapter-review), used as a terminology cross-check.

## Encoding decisions

- Every tuple uses the registered `HAS_PART` predicate in whole-to-component direction.
- The four chambers, three heart-wall layers, three septa, four valves, and cardiac skeleton are represented as heart components where explicitly described.
- Auricles are attached to their respective atria, following the source's description of each as a superficial extension of an atrium.
- Ventricular trabeculae carneae, moderator band, and papillary muscles are scoped to the ventricles in which the source identifies them.
- Generic valve-leaflet and semilunar-cusp component classes are used without inventing named cusp identities or exact counts.
- Envelope quantification is deliberately `UNRESOLVED`: the textbook describes typical human-heart anatomy but does not adjudicate universal invariance across individual anatomical variation.
- Pericardial structures, major vessels, coronary circulation, blood-flow sequences, physiology, pathology, and medical conclusions are excluded.
- The source does not provide an exhaustive inventory; the batch makes no completeness claim.

## Validation

- Generated 26 unique candidate IDs and CBit strings, 26 matching CandidateEnvelope v2 records, 2 source records, and 26 provenance links.
- Every candidate references one provenance link; every provenance link resolves to a candidate and source.
- All CBits are three-field tuples using `HAS_PART`.
- All envelopes preserve the candidate CBit and fixed truth status `NOT_ADJUDICATED`.
- Two unresolved records preserve non-exhaustive scope and the deliberate generic treatment of valve components.
- **Not run:** cross-batch duplicate scan, local Python tests, canonical CBit parser/runtime ingestion tests, or factual adjudication.

**Approved knowledge was not modified.**


## Source-rights hold

OpenStax's page notice states that its material may not be used to train language models or ingested into LLM offerings without prior written permission. All 26 candidates in this batch were derived from an OpenStax source and have been moved to `NEEDS_REVIEW`. This is a precautionary source-rights hold, not a factual rejection. The affected candidates must not be promoted or ingested until written permission is confirmed or their provenance is replaced with sources whose terms permit Erudite's intended use. See unresolved item `commonsense-human-heart-anatomy-011-u003`.
