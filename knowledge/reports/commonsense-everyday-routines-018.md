# commonsense-everyday-routines-018

- **Branch:** `knowledge/transcriber-protocol-v1`
- **Date:** 2026-12-31
- **Protocol:** Transcriber Protocol v1
- **Status:** Isolated candidate knowledge only; no promotion or approved-store write.

## Why this batch

This is the first deliberate pivot from anatomy/taxonomy into everyday commonsense actions. It captures ordinary procedures a general reasoner may need to understand: washing hands, handling kitchen items and food, preparing household recyclables, and sending a package.

## Scope and counts

| Record | Count |
|---|---:|
| Candidate propositions (DRAFT) | 39 |
| CandidateEnvelope v2 records | 39 |
| Sources | 4 |
| Provenance links | 39 |
| Unresolved items | 4 |
| Conflict sets | 0 |
| Promotions | 0 |

## Sources

1. [CDC — About Handwashing](https://www.cdc.gov/clean-hands/about/index.html), revised 2024-02-16; five-step handwashing procedure.
2. [FoodSafety.gov — 4 Steps to Food Safety](https://www.foodsafety.gov/keep-food-safe/4-steps-to-food-safety); kitchen cleaning, produce handling, separation practices, thermometer use, and refrigeration actions.
3. [EPA — What You Can Do to Improve the Recycling Rate](https://www.epa.gov/circulareconomy/what-you-can-do-improve-recycling-rate), updated 2026-06-16; household recycling practices.
4. [USPS — How to Prepare & Send a Package](https://www.usps.com/ship/packages.htm); domestic package preparation, protective packaging, sealing, measuring, and addressing.

## Encoding decisions

- All 39 propositions use registered `DOES` in three-field CBit form: `(PERSON DOES ACTION)`.
- The action is represented as an action concept in the object position, consistent with the repository's bare-action relation description.
- Envelopes use KIND scope, GENERIC quantification, `RECOMMENDED_OR_PROCEDURAL_PRACTICE` modality, and `NOT_ADJUDICATED` truth status.
- The generic action relation does **not** assert that every person performs the activity. Recommendation/procedural status is preserved in the envelope and provenance.
- Food-safety numeric thresholds, health outcomes, and medical claims are excluded. Local recycling dependence and USPS service-specific scope are retained.
- The batch does not encode sequence, necessity, or causal effects because the current CBit tuple does not represent those distinctions for these instructions.

## Validation

- Batch-local JSON/structural validation: 39 candidates, 39 envelopes, 4 sources, 39 provenance links, 4 unresolved items, 0 conflicts.
- Candidate/envelope IDs and CBits align; IDs/CBits unique within batch; all provenance/source references resolve; all tuples are three-field registered DOES.
- All 39 records remain DRAFT because canonical CBit parser/runtime acceptance was not run. This follows the lifecycle gate; relation registration and tuple shape alone are insufficient for CANDIDATE status.
- **Not run:** local Python tests, canonical parser/runtime ingestion, corpus-wide duplicate scan, factual adjudication.

**No candidate was promoted. Approved knowledge was not modified.**
