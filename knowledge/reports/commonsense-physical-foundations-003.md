# Common-Sense Physical Foundations 003 — Manual Transcription Report

- **Batch:** `commonsense-physical-foundations-003`
- **Date:** 2026-12-31
- **Branch:** `knowledge/transcriber-protocol-v1`
- **Status:** Isolated candidates only; no promotion.

## Batch contents

| Area | Candidates |
|---|---:|
| States and composition-based classifications of matter | 8 |
| Water states, phase-change categories, causal descriptions, precipitation | 18 |
| Living-things needs, habitat, adaptation, environmental factors | 12 |
| **Total** | **38** |

- Sources: **4**
- Provenance links: **38**
- CandidateEnvelope v2 records: **41**
- Unresolved items: **4**
- Conflict sets: **0**
- Promotions: **0**

## Sources and scope

1. OpenStax, *Chemistry: Atoms First*, section 1.2, for states of matter and composition-based matter classifications.
2. U.S. Geological Survey, *Interactive Water Cycle Diagram for Kids (Beginner)*, for water states, phase changes, precipitation types, and explicit causal descriptions.
3. National Park Service, *Food, Water, Shelter, Space*, for basic survival needs and habitat.
4. National Park Service, *Florida Animal Adaptations*, for adaptation types and environmental factors.

## Predicate and semantic decisions

- The batch uses only documented predicates: `IS_A` and `CAUSES`.
- Three precipitation classifications already present in Common Sense Foundations 001 were detected during cross-batch comparison and omitted here to avoid duplicate CBits.
- Category-membership candidates use KIND + EVERY.
- General causal descriptions use KIND + GENERIC. This preserves defeasible/general causal wording rather than making it exceptionless.
- Every candidate has a matching envelope with POSITIVE polarity and NOT_ADJUDICATED truth status.
- The source's exact scope is retained in provenance and envelope qualifiers.
- The USGS source's descriptions of cloud formation and condensation are represented as source-scoped general causal candidates, not universal physical laws.

## Deliberately unresolved

1. Physical properties of solids, liquids, and gases need reviewed property semantics.
2. Direct water state transitions need reviewed source/result role semantics.
3. The broad survival-needs statements are not expanded into species-specific requirements or sufficiency claims.
4. NPS says environmental factors influence adaptation; influence is not silently strengthened into deterministic causation.

## Validation performed

- Candidate IDs and CBit strings are unique within the batch.
- Every candidate has one provenance link.
- Every provenance link resolves to a registered source and candidate.
- Every candidate has one matching CandidateEnvelope v2 record.
- The cloud-droplet causal label was normalized to the single token `CLOUD_DROPLET_GROWTH` to preserve the CBit label grammar.
- All predicates are documented in the rulebook.
- Causal candidates use GENERIC quantification; classifications use EVERY.
- No conflict, promotion, or approved-store write occurred.

## Validation not performed

- No local Python tests were executed.
- No CandidateEnvelope.from_dict(), CBit parser, SemanticCore, or ingestion runtime tests were run.
- Manual structural validation does not establish factual truth or runtime acceptance.

**No candidate was promoted.**
