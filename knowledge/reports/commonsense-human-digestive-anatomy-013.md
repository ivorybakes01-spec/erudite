# commonsense-human-digestive-anatomy-013

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Status:** Isolated candidate knowledge only; all OpenStax-derived records are NEEDS_REVIEW pending source-rights review; no promotion or approved-store write.

## Scope and counts

This batch transcribes 47 selected source-explicit structural relationships from OpenStax Anatomy and Physiology 2e sections 23.3–23.6.

| Record | Count |
|---|---:|
| Candidate propositions | 47 |
| CandidateEnvelope v2 records | 47 |
| Sources | 4 |
| Provenance links | 47 |
| Unresolved items | 3 |
| Conflict sets | 0 |
| NEEDS_REVIEW lifecycle records | 47 |
| Promotions | 0 |

## Sources

1. OpenStax, [23.3 The Mouth, Pharynx, and Esophagus](<https://openstax.org/books/anatomy-and-physiology-2e/pages/23-3-the-mouth-pharynx-and-esophagus>).
2. OpenStax, [23.4 The Stomach](<https://openstax.org/books/anatomy-and-physiology-2e/pages/23-4-the-stomach>).
3. OpenStax, [23.5 The Small and Large Intestines](<https://openstax.org/books/anatomy-and-physiology-2e/pages/23-5-the-small-and-large-intestines>).
4. OpenStax, [23.6 Accessory Organs in Digestion: The Liver, Pancreas, and Gallbladder](<https://openstax.org/books/anatomy-and-physiology-2e/pages/23-6-accessory-organs-in-digestion-the-liver-pancreas-and-gallbladder>).

## Encoding decisions

- All CBits use registered `HAS_PART` in whole-to-component direction.
- Coverage includes oral-cavity structures, tongue subdivisions, major salivary glands, tooth structures, esophageal sphincters, stomach regions and selected mucosal structures, small- and large-intestine subdivisions, and selected liver structures.
- Envelope scope is `KIND`; quantification is `UNRESOLVED`; truth status remains `NOT_ADJUDICATED`.
- Optional quadrate and caudate liver-lobe nomenclature is held unresolved because the source qualifies their identification as anatomist-dependent.
- The source sections are not exhaustive anatomical inventories.
- No digestion, secretion, absorption, motility, food-flow, physiological, causal, pathological, diagnostic, treatment, or medical-risk claims are encoded.

## Validation

- Generated 47 unique batch-local candidate IDs and CBit strings, 47 matching CandidateEnvelope v2 records, 4 sources, and 47 provenance links.
- Every candidate has one proposition-level provenance link; each link resolves to a candidate and source.
- Every CBit is a three-field `HAS_PART` tuple.
- Every envelope preserves `NOT_ADJUDICATED` and `UNRESOLVED` quantification.
- Three unresolved records preserve non-exhaustive scope, optional liver-lobe terminology, and excluded relation classes.
- **Not run:** cross-batch duplicate scan, local Python tests, canonical CBit parser/runtime ingestion tests, or factual adjudication.

**Approved knowledge was not modified.**


## Source-rights hold

OpenStax's page notice states that its material may not be used to train language models or ingested into LLM offerings without prior written permission. All 47 candidates in this batch were derived from OpenStax and have been moved to `NEEDS_REVIEW`. This is a precautionary source-rights hold, not a factual rejection. These candidates must not be promoted or ingested until written permission is confirmed or their provenance is replaced with sources whose terms permit Erudite's intended use. See unresolved item `commonsense-human-digestive-anatomy-013-u004`.
